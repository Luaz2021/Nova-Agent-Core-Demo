"""
Freno de lecturas obligatorias por tema (07/12, encargo de Claude con OK del usuario).

Obliga a Nova a leer ENTERAS las guias .md de un tema (lecturas_obligatorias.json) antes de
crear/editar archivos de trabajo o ejecutar los scripts del tema.

- Estado por conversacion en .nova_hooks_estado.json (clave "lecturas:<conv>"), reutilizando el
  mismo fichero de estado que nova_hook.py.
- "Leida entera" = llamada de lectura sin rango (o con rangos acumulados que cubran 1..N lineas)
  con mtime >= mtime actual del archivo en disco. Si la guia cambia despues, hay que releerla.
- Leer cualquier .md (y escribir .md) nunca se bloquea.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
NOVA_HOME = Path.home() / ".gemini"
CONFIG = AQUI / "lecturas_obligatorias.json"
ESTADO = AQUI / ".nova_hooks_estado.json"
MAX_LINEAS_SIN_RANGO = 800
AVISO_MARCA = ""  # 22/12: aviso (no bloquea) de la ultima comprobacion: guia leida en el proyecto pero en otra conversacion

RE_LEER_ARCHIVO = re.compile(r"^(read_file|view_file|open_file|cat_file)$", re.IGNORECASE)
RE_CUALQUIER_LECTURA = re.compile(
    r"read|view|open_file|cat_file|list_dir|list_files|grep_search|find_by_name", re.IGNORECASE
)
RE_ESCRIBIR = re.compile(r"write|replace|edit|create_file|save_file", re.IGNORECASE)

CLAVES_RUTA = (
    "TargetFile", "targetFile", "AbsolutePath", "absolutePath", "path", "Path",
    "file_path", "filePath", "target_file",
)


def _conf(clave: str) -> bool:
    """Interruptor de nova_hooks_config.json (ausente o ilegible = encendido)."""
    try:
        return json.loads((AQUI / "nova_hooks_config.json").read_text(encoding="utf-8")).get(clave, True) is not False
    except (OSError, ValueError):
        return True


def cargar_config() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"extensiones_trabajo": [], "temas": {}}


def _leer_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _guardar_estado(estado: dict) -> None:
    with contextlib.suppress(OSError):
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:]), ensure_ascii=False), encoding="utf-8")


def _norm(ruta: str | Path) -> str:
    s = str(ruta).strip().strip('"').strip("'")
    try:
        s = str(Path(s).resolve())
    except OSError:
        s = str(Path(s))
    return s.replace("/", "\\").lower()


def _ruta_guia(rel: str) -> Path:
    rel = rel if os.name == "nt" else rel.replace("\\", "/")  # v4.0: en la configuracion van con \\
    p = Path(rel)
    return p if p.is_absolute() else (NOVA_HOME / rel)


def _ruta_de(args: dict) -> str:
    for k in CLAVES_RUTA:
        v = args.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _todas_las_guias(cfg: dict) -> dict[str, Path]:
    """Mapa {ruta_normalizada: Path} de todas las guias declaradas en la configuracion."""
    mapa: dict[str, Path] = {}
    for datos in (cfg.get("temas") or {}).values():
        for rel in datos.get("guias") or []:
            p = _ruta_guia(rel)
            mapa[_norm(p)] = p
    return mapa


def _info_archivo(p: Path) -> tuple[float, int] | None:
    """(mtime, total_lineas) del archivo en disco, o None si no existe."""
    try:
        if not p.is_file():
            return None
        mtime = p.stat().st_mtime
        lineas = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
        return mtime, max(1, lineas)
    except OSError:
        return None


def _fusionar_rangos(rangos: list[list[int]], nuevo: list[int]) -> list[list[int]]:
    todos = sorted([list(r) for r in rangos] + [nuevo], key=lambda x: (x[0], x[1]))
    res: list[list[int]] = []
    for ini, fin in todos:
        if not res or ini > res[-1][1] + 1:
            res.append([ini, fin])
        elif fin > res[-1][1]:
            res[-1][1] = fin
    return res


def _extraer_int(args: dict, claves: tuple[str, ...]) -> int | None:
    for k in claves:
        v = args.get(k)
        if v is not None and str(v).strip() != "":
            try:
                return int(v)
            except (TypeError, ValueError):
                pass
    return None


def detectar_temas(
    mensaje: str = "",
    carriles: list[str] | None = None,
    ruta: str = "",
    comando: str = "",
    cfg: dict | None = None,
) -> list[str]:
    """Temas activados por mensaje del usuario, carriles activos, ruta a editar o comando a ejecutar."""
    cfg = cfg or cargar_config()
    temas_cfg = cfg.get("temas") or {}
    carriles_set = {str(c).lower() for c in (carriles or [])}
    ruta_norm = (ruta or "").replace("/", "\\")
    encontrados: list[str] = []

    for nombre, t in temas_cfg.items():
        activo = False
        if carriles_set and any(str(c).lower() in carriles_set for c in (t.get("carriles") or [])):
            activo = True
        if not activo and mensaje:
            activo = any(re.search(p, mensaje, re.IGNORECASE) for p in (t.get("palabras") or []))
        if not activo and ruta_norm:
            activo = any(re.search(p, ruta_norm, re.IGNORECASE) for p in (t.get("rutas") or []))
        if not activo and comando:
            activo = any(re.search(p, comando, re.IGNORECASE) for p in (t.get("scripts") or []))
        if activo:
            encontrados.append(nombre)
    return encontrados


def _estado_conv(estado: dict, conv: str) -> dict:
    clave = f"lecturas:{conv}"
    c = estado.get(clave)
    if not isinstance(c, dict):
        c = {"temas": [], "leidas": {}, "avisado": [], "hora": time.time()}
        estado[clave] = c
    c.setdefault("temas", [])
    c.setdefault("leidas", {})
    c.setdefault("avisado", [])
    return c


def registrar_lectura(conv: str, nombre: str, args: dict) -> bool:
    """Registra la lectura (completa o por rango) de una guia obligatoria en el estado de la conversacion."""
    if not conv or not RE_LEER_ARCHIVO.match(nombre or ""):
        return False
    ruta = _ruta_de(args)
    if not ruta:
        return False
    cfg = cargar_config()
    guias = _todas_las_guias(cfg)
    clave_ruta = _norm(ruta)
    p = guias.get(clave_ruta)
    if p is None:
        return False
    info = _info_archivo(p)
    if info is None:
        return False
    mtime, total = info

    start = _extraer_int(args, ("StartLine", "start_line", "startLine"))
    end = _extraer_int(args, ("EndLine", "end_line", "endLine"))
    byte_off = _extraer_int(args, ("ByteOffset", "byte_offset", "byteOffset"))

    if start is None and end is None:
        if byte_off and byte_off > 0:
            return False  # lectura parcial desde offset de bytes sin rango de lineas
        ini, fin = 1, min(total, MAX_LINEAS_SIN_RANGO)
    else:
        ini = max(1, start if start is not None else 1)
        fin = min(total, end if end is not None else total)
        if ini > fin:
            return False

    estado = _leer_estado()
    c = _estado_conv(estado, conv)
    reg = c["leidas"].get(clave_ruta)
    # Si el archivo se modifico desde la ultima lectura, empezamos rangos de cero
    if not isinstance(reg, dict) or float(reg.get("mtime", 0)) < mtime - 1e-6:
        rangos = [[ini, fin]]
    else:
        rangos = _fusionar_rangos(reg.get("rangos") or [], [ini, fin])
    c["leidas"][clave_ruta] = {"mtime": mtime, "total": total, "rangos": rangos}
    c["hora"] = time.time()
    _guardar_estado(estado)
    return True


def guia_leida_entera(c: dict, p: Path) -> bool:
    """True si la guia p fue leida entera en esta conversacion y no se modifico despues."""
    info = _info_archivo(p)
    if info is None:
        return True  # si la guia no existe en disco, no bloqueamos en bucle
    mtime, total = info
    reg = (c.get("leidas") or {}).get(_norm(p))
    if not isinstance(reg, dict):
        return False
    if float(reg.get("mtime", 0)) < mtime - 1e-6:
        return False
    rangos = reg.get("rangos") or []
    return bool(rangos) and rangos[0][0] <= 1 and rangos[0][1] >= total


def guias_pendientes(c: dict, temas: list[str], cfg: dict | None = None) -> list[str]:
    """Rutas completas de las guias que faltan por leer enteras para los temas indicados."""
    cfg = cfg or cargar_config()
    temas_cfg = cfg.get("temas") or {}
    faltan: list[str] = []
    vistas: set[str] = set()
    for nombre in temas:
        for rel in (temas_cfg.get(nombre) or {}).get("guias") or []:
            p = _ruta_guia(rel)
            k = _norm(p)
            if k in vistas:
                continue
            vistas.add(k)
            if not guia_leida_entera(c, p):
                faltan.append(str(p))
    return faltan


def aviso_turno(conv: str, mensaje: str, carriles: list[str] | None = None) -> str:
    """Aviso corto (1 linea) para PreInvocation cuando se activa un tema con guias pendientes.
    Solo avisa la primera vez por conversacion o cuando cambia la lista de guias pendientes."""
    if not conv:
        return ""
    cfg = cargar_config()
    nuevos = detectar_temas(mensaje=mensaje, carriles=carriles, cfg=cfg)
    estado = _leer_estado()
    clave = f"lecturas:{conv}"
    if not nuevos and clave not in estado:
        return ""
    c = _estado_conv(estado, conv)
    for t in nuevos:
        if t not in c["temas"]:
            c["temas"].append(t)
    if not c["temas"]:
        return ""
    faltan = guias_pendientes(c, c["temas"], cfg)
    c["hora"] = time.time()
    if not faltan:
        c["avisado"] = []
        _guardar_estado(estado)
        return ""
    firma = sorted(_norm(f) for f in faltan)
    if firma == sorted(c.get("avisado") or []):
        _guardar_estado(estado)
        return ""
    c["avisado"] = firma
    _guardar_estado(estado)
    nombres = ", ".join(Path(f).name for f in faltan)
    temas_txt = ", ".join(c["temas"])
    return f"GUIAS OBLIGATORIAS ({temas_txt}): lee enteras antes de editar/ejecutar cosas de ese tema -> {nombres}."


RE_INTERPRETE = re.compile(r"(?i)^(?:\$env:NOVA_PYTHON|python[\w.]*|py|node|pwsh|powershell)(?:\.exe)?$")


def _lanzamientos(comando: str) -> list[tuple[str, int]]:
    """Por cada tramo del comando: (programa o script que se LANZA con sus argumentos, largo de ese primer elemento).
    "Get-ChildItem ... arquitectura.py" lanza Get-ChildItem: arquitectura.py solo se nombra."""
    out = []
    for tramo in re.split(r"[;\n\r{}]|&&|\|\|?", comando):
        tramo = re.sub(r"^\s*(?:\$\w+\s*=\s*|\$env:\w+\s*=\s*\S+\s*)", "", tramo).strip().lstrip("&").strip()
        toks = re.findall(r"\"[^\"]*\"|'[^']*'|[^\s]+", tramo)
        if not toks:
            continue
        toks = [t.strip("\"'") for t in toks]
        base = re.split(r"[\\/]", toks[0])[-1]
        i = 0
        if RE_INTERPRETE.match(base):
            i = 1
            while i < len(toks) and toks[i].startswith("-"):
                i += 2 if toks[i] in ("-X", "-W") else 1
            if i >= len(toks):
                continue
        elif base.lower() in ("npx", "uv", "poetry", "pipenv") and len(toks) > 1:
            i = 2 if toks[1].lower() == "run" else 1
            if i >= len(toks):
                continue
        primero = toks[i]
        if "/" not in primero and "\\" not in primero:
            primero = base if i == 0 else primero
        out.append((" ".join([primero] + toks[i + 1:]), len(primero)))
    return out


def _es_script_del_tema(comando: str, temas: list[str], cfg: dict) -> list[str]:
    if not comando:
        return []
    if _conf("lecturas_solo_lanzar"):
        lanza = _lanzamientos(comando)
        temas_cfg = cfg.get("temas") or {}
        return [
            t for t in temas
            if any((m := re.search(p, s, re.IGNORECASE)) and m.start() <= n
                   for p in ((temas_cfg.get(t) or {}).get("scripts") or []) for s, n in lanza)
        ]
    temas_cfg = cfg.get("temas") or {}
    return [
        t for t in temas
        if any(re.search(p, comando, re.IGNORECASE) for p in ((temas_cfg.get(t) or {}).get("scripts") or []))
    ]


def _proyecto_de(ruta: str) -> Path | None:
    """Raiz del proyecto del archivo/carpeta: repo git o <MIS_PROYECTOS>/<nombre>. None si no se sabe."""
    try:
        import nova_reales

        r = nova_reales.raiz_git(ruta)
        return r or nova_reales.hijo_zona(ruta)
    except Exception:
        return None


def tema_aplica(tema: str, datos: dict, ruta: str) -> bool:
    """El ARCHIVO es del tema: casa con sus "rutas", o con sus "extensiones" (y, si el tema pide "stack", el proyecto
    tiene alguno de esos ficheros). Una palabra del chat no basta."""
    r = ruta.replace("/", "\\")
    if any(re.search(p, r, re.IGNORECASE) for p in datos.get("rutas") or []):
        return True
    if Path(ruta).suffix.lower() not in [e.lower() for e in datos.get("extensiones") or []]:
        return False
    stack = datos.get("stack")
    if not stack:
        return True
    raiz = _proyecto_de(ruta)
    return bool(raiz) and any((raiz / s).exists() for s in stack)


def _encargo_de(transcript: str) -> str | None:
    """Texto de los mensajes del padre si es un subagente; None si no lo es."""
    try:
        import nova_atascos

        if not nova_atascos.es_subagente(transcript):
            return None
        with open(transcript, encoding="utf-8", errors="replace") as f:
            return "\n".join(x for x in f.read(200_000).splitlines() if "sender=" in x).lower()
    except Exception:
        return None


def _nombre_guia(p: str) -> str:
    q = Path(p)
    return (q.parent.name if q.name.lower() == "skill.md" else q.name).lower()


def _sha(p: str) -> str:
    try:
        return hashlib.sha1(Path(p).read_bytes()).hexdigest()
    except OSError:
        return ""


def _filtrar_por_proyecto(estado: dict, c: dict, raiz: Path | None, faltan: list[str]) -> list[str]:
    """Quita de 'faltan' las guias ya leidas en ESTE proyecto (misma version) y deja el aviso de una sola vez."""
    global AVISO_MARCA
    if not raiz or not _conf("lecturas_marca_proyecto"):
        return faltan
    marca = estado.get(f"guias_proyecto:{_norm(raiz)}") or {}
    ya = [f for f in faltan if marca.get(_norm(f)) and marca[_norm(f)] == _sha(f)]
    nuevas = [f for f in ya if _norm(f) not in c.setdefault("aviso_marca", [])]
    if nuevas:
        c["aviso_marca"] += [_norm(f) for f in nuevas]
        AVISO_MARCA = ("GUIA ya leida en este proyecto en otra conversacion (no la tienes en contexto; abrela si la "
                       f"necesitas): {', '.join(nuevas)}")
        _guardar_estado(estado)
    return [f for f in faltan if f not in ya]


def _marcar_proyecto(estado: dict, c: dict, raiz: Path | None, temas: list[str], cfg: dict) -> None:
    if not raiz or not _conf("lecturas_marca_proyecto"):
        return
    clave = f"guias_proyecto:{_norm(raiz)}"
    marca = dict(estado.get(clave) or {})
    for t in temas:
        for rel in ((cfg.get("temas") or {}).get(t) or {}).get("guias") or []:
            p = _ruta_guia(rel)
            if _info_archivo(p) and guia_leida_entera(c, p):
                marca[_norm(p)] = _sha(str(p))
    if marca and marca != estado.get(clave):
        estado[clave] = marca
        _guardar_estado(estado)


def comprobar_freno(
    conv: str,
    nombre: str,
    args: dict,
    mensaje: str = "",
    carriles: list[str] | None = None,
    transcript: str = "",
) -> tuple[str, str]:
    """PreToolUse: devuelve (tema, motivo_deny) si debe bloquear, o ('', '') si permite."""
    global AVISO_MARCA
    AVISO_MARCA = ""
    if not conv:
        return "", ""
    # Leer archivos (incluidas las guias y cualquier .md) NUNCA se bloquea
    if RE_CUALQUIER_LECTURA.search(nombre or "") and not RE_ESCRIBIR.search(nombre or ""):
        return "", ""

    ruta = _ruta_de(args)
    comando = str(args.get("CommandLine") or args.get("command") or "")
    es_escritura = bool(RE_ESCRIBIR.search(nombre or ""))

    # Editar o crear un .md nunca se bloquea por este freno
    if es_escritura and ruta and Path(ruta).suffix.lower() == ".md":
        return "", ""

    cfg = cargar_config()
    estado = _leer_estado()
    nuevos = detectar_temas(
        mensaje=mensaje,
        carriles=carriles,
        ruta=ruta if es_escritura else "",
        comando=comando,
        cfg=cfg,
    )
    clave = f"lecturas:{conv}"
    if not nuevos and clave not in estado:
        return "", ""

    c = _estado_conv(estado, conv)
    cambio = False
    for t in nuevos:
        if t not in c["temas"]:
            c["temas"].append(t)
            cambio = True
    if cambio:
        c["hora"] = time.time()
        _guardar_estado(estado)

    activos = list(c["temas"])
    if not activos:
        return "", ""

    ext_trabajo = {e.lower() for e in (cfg.get("extensiones_trabajo") or [])}
    debe_comprobar = False
    temas_a_exigir = activos

    if es_escritura and ruta and Path(ruta).suffix.lower() in ext_trabajo:
        debe_comprobar = True
        if _conf("lecturas_por_archivo"):
            temas_cfg = cfg.get("temas") or {}
            temas_a_exigir = [t for t in activos if tema_aplica(t, temas_cfg.get(t) or {}, ruta)]
            debe_comprobar = bool(temas_a_exigir)
    elif comando:
        coinciden = _es_script_del_tema(comando, activos, cfg)
        if coinciden:
            debe_comprobar = True
            temas_a_exigir = coinciden

    if not debe_comprobar:
        return "", ""

    faltan = guias_pendientes(c, temas_a_exigir, cfg)
    raiz = _proyecto_de(ruta if es_escritura and ruta else str(args.get("Cwd") or args.get("cwd") or ""))
    _marcar_proyecto(estado, c, raiz, temas_a_exigir, cfg)
    faltan = _filtrar_por_proyecto(estado, c, raiz, faltan)
    if faltan and transcript and _conf("lecturas_subagentes_libres"):
        encargo = _encargo_de(transcript)
        if encargo is not None:  # subagente: solo las guias que vienen en su encargo
            faltan = [f for f in faltan if _nombre_guia(f) in encargo]
    if not faltan:
        return "", ""

    lista = ", ".join(faltan)
    motivo = (
        f"Antes de seguir, lee estas guías enteras: {lista}. "
        "El freno se suelta solo cuando las hayas leído."
    )
    return temas_a_exigir[0], motivo
