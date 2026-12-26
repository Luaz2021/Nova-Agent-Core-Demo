"""22/12 (plan de la cuadrilla, apartados 1, 4, 5 y 6): frenos para que Neon derive el trabajo.

Punto de entrada del hook: revisar(datos, nombre, args, conv) -> (motivo, notas). Los freno_* devuelven '' (nada que
decir) o un motivo de UNA linea; ante cualquier error, ''. Solo ANADEN frenos: nunca aprueban ni relajan nada de la
seguridad. El estado va en un archivo propio (.nova_cuadrilla_estado.json), nunca en el ESTADO comun del hook.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

_AQUI = Path(__file__).resolve().parent
NOVA_CORE = Path.home() / ".gemini" / "nova_core"
TABLA = None  # ruta de perfiles_modelos.json; None = junto al modulo y, si no, en nova_core
CONFIG = None  # ruta de nova_hooks_config.json; None = igual que TABLA
PERFILES_ENCARGO = ("arquitecto", "programador", "tester", "lector", "revisor")
PERFILES_LIGEROS = ("lector", "tester")
DEFECTOS = {"activo": True, "modelo": True, "encargo": True, "informe": True, "derivar": "aviso",
            "max_archivos": 2, "max_lineas": 40, "max_informe": 2000, "gratis": False}
_MEMORIA: dict = {}  # respaldo si no se pasa `estado` (solo dura lo que el proceso: el hook DEBE pasarlo)
_MAX_REGISTRO = 100


# ---------------------------------------------------------------------------------------------- utilidades
def _buscar(nombre: str, fijado) -> Path:
    if fijado:
        return Path(fijado)
    p = _AQUI / nombre
    return p if p.is_file() else NOVA_CORE / nombre


_CACHE_JSON: dict = {}


def _json_de(p: Path):
    """JSON de un archivo de ajustes, releido solo si cambia (abrir cuesta varios ms en Windows)."""
    st = p.stat()
    huella = (st.st_mtime_ns, st.st_size)
    c = _CACHE_JSON.get(p)
    if not c or c[0] != huella:
        c = _CACHE_JSON[p] = (huella, json.loads(p.read_text(encoding="utf-8-sig")))
    return c[1]


def configuracion(extra: dict | None = None) -> dict:
    """Interruptores: clave "cuadrilla" de nova_hooks_config.json sobre los valores por defecto."""
    c = dict(DEFECTOS)
    try:
        d = _json_de(_buscar("nova_hooks_config.json", CONFIG))
        if isinstance(d.get("cuadrilla"), dict):
            c.update(d["cuadrilla"])
    except Exception:
        pass
    c.update(extra or {})
    if not c.get("activo", True):  # interruptor general
        c.update(modelo=False, encargo=False, informe=False, derivar="no")
    return c


def _val(v) -> str:
    """Texto de un argumento; los transcripts reales lo traen como TEXTO JSON ('"lector"')."""
    if v is None:
        return ""
    s = str(v)
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            x = json.loads(s, strict=False)
            if isinstance(x, str):
                return x
        except ValueError:
            return s.strip('"')
    return s


def _json(v):
    """Decodifica listas/dicts que llegan como texto JSON (incluso doblemente codificados)."""
    for _ in range(3):
        if not isinstance(v, str) or v.lstrip()[:1] not in ('"', "[", "{"):
            break
        try:
            v = json.loads(v, strict=False)
        except ValueError:
            break
    return v


def _llamadas(args) -> list[dict]:
    """Subagentes pedidos en una llamada: forma plana o lista `Subagents`."""
    a = _json(args)
    if not isinstance(a, dict):
        return []
    lista = _json(a.get("Subagents"))
    if isinstance(lista, dict):
        lista = [lista]
    if not isinstance(lista, list):
        lista = [a]
    return [{"perfil": _val(x.get("TypeName")).strip().lower(), "modelo": _val(x.get("Model")).strip(),
             "prompt": _val(x.get("Prompt"))} for x in lista if isinstance(x, dict)]


def _llano(t: str) -> str:
    """Minusculas y sin tildes."""
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if not unicodedata.combining(c))


def _memoria(estado, clave: str) -> dict:
    """Entrada propia en `estado`, reinsertada al final (sobrevive al recorte de las ultimas claves)."""
    d = estado if isinstance(estado, dict) else _MEMORIA
    m = d.pop(clave, None)
    d[clave] = m = m if isinstance(m, dict) else {}
    return m


def _anotar(estado, fila: dict) -> None:
    d = estado if isinstance(estado, dict) else _MEMORIA
    d["cuadrilla_registro"] = (list(d.get("cuadrilla_registro") or []) + [fila])[-_MAX_REGISTRO:]
    d.setdefault("_nuevas", []).append(fila)  # lo recoge revisar(); no se guarda


# ---------------------------------------------------------------------------------------------- 1. modelo
FAMILIAS = ("hydrogen", "helium", "neon", "carbon")
ESCALONES = [("hydrogen", ""), ("helium", "medium"), ("helium", "high"), ("neon", "medium"), ("neon", "high"),
             ("carbon", "")]


def tabla_modelos() -> dict:
    """{perfil: modelo}; {} si falta o esta rota."""
    try:
        d = _json_de(_buscar("perfiles_modelos.json", TABLA))
        if isinstance(d.get("perfiles"), dict):
            d = d["perfiles"]
        out = {}
        for k, v in d.items():
            if isinstance(v, dict):
                v = v.get("modelo") or v.get("model") or v.get("Model")
            if isinstance(v, str) and v.strip() and not str(k).startswith("_"):
                out[str(k).strip().lower()] = v.strip()
        return out
    except Exception:
        return {}


def _partes_modelo(m: str) -> tuple[str, str, str, str]:
    """(familia, esfuerzo, version, texto normalizado)."""
    t = " ".join(re.sub(r"[^a-z0-9.]+", " ", _llano(m)).split())
    fam = next((f for f in FAMILIAS if f in t.split()), "")
    esf = next((e for e in ("xhigh", "high", "medium", "low") if e in t.split()), "")
    ver = next((w for w in t.split() if re.fullmatch(r"\d+(\.\d+)?", w)), "")
    return fam, esf, ver, t


def _mismo_modelo(a: str, b: str) -> bool:
    fa, ea, va, ta = _partes_modelo(a)
    fb, eb, vb, tb = _partes_modelo(b)
    if not fa or not fb:
        return ta == tb
    return fa == fb and ea == eb and (not va or not vb or va == vb)


def _rango(m: str) -> int:
    fam, esf, _, _ = _partes_modelo(m)
    if fam in ("hydrogen", "carbon"):
        return 0 if fam == "hydrogen" else 5
    if fam == "helium":
        return 2 if esf in ("high", "xhigh") else 1
    if fam == "neon":
        return 4 if esf in ("high", "xhigh") else 3
    return -1


_RE_NEG = re.compile(r"\b(no|nunca|ni|tampoco|sin)\b")


def _clausulas(mensaje: str) -> list[str]:
    t = re.sub(r"```.*?```", " ", mensaje or "", flags=re.S).lower()
    return [c for c in re.split(r"(?:[.,;:!?¿¡\n]+(?!\d))|\bpero\b|\bsino\b", t) if c.strip()]


def _nombrados(mensaje: str) -> list[tuple[str, str]]:
    """Modelos que el usuario nombra (sin negar) en su mensaje: [(familia, esfuerzo)]."""
    out = []
    for c in _clausulas(mensaje):
        c = _llano(c)
        for m in re.finditer(r"\b(hydrogen|helium|neon|carbon)\b(?:[\s(\-]*(xhigh|high|medium|low)\b)?", c):
            if not _RE_NEG.search(c[: m.start()]):
                out.append((m.group(1), m.group(2) or ""))
    return out


def _ha_fallado_dos(prompt: str, transcript: str, conv: str) -> bool:
    """Reutiliza nova_escalera: pieza abierta con 2+ vueltas fallidas cuyo archivo sale en el encargo."""
    if not transcript:
        return False
    try:
        if str(NOVA_CORE) not in sys.path:
            sys.path.append(str(NOVA_CORE))
        import nova_escalera

        p = _llano(prompt)
        return any(not x["cerrada"] and x["fallidas"] >= 2
                   and any(_llano(Path(a).name) in p for a in x["archivos"])
                   for x in nova_escalera.analizar(transcript, conv))
    except Exception:
        return False


_EXT_ARCHIVO = (r"(?:py|js|ts|jsx|tsx|mjs|cjs|java|kt|kts|html|css|scss|xml|cs|php|dart|sql|vue|svelte|gradle|ps1|sh|go|rs|swift|c|cpp|h|"
        r"json|md|yml|yaml|toml|txt|csv|log)")
_RE_ARCHIVO = re.compile(r"[\w\-./\\:]*[\w\-]\." + _EXT_ARCHIVO + r"\b")


def archivos_del_encargo(prompt: str) -> list[str]:
    """Archivos nombrados en el Prompt, sin contar las frases de "no toques ..."."""
    t = re.sub(_RE_PROHIBIDO + r"[^\n]*?(?=\.\s|\.$|\n|$)", " ", _llano(prompt))
    return sorted({m.group(0).replace("\\", "/").removeprefix("./") for m in _RE_ARCHIVO.finditer(t)})


def _mismo_archivo(a: str, b: str) -> bool:
    return a == b or a.endswith("/" + b) or b.endswith("/" + a)


def _repetido(estado, conv: str, ll: dict) -> bool:
    """True si algun archivo de este encargo ya iba en 2 encargos pasados al mismo perfil."""
    if not isinstance(estado, dict):
        return False
    previos = (estado.get("cuadrilla_peldano:" + conv) or {}).get(ll["perfil"]) or []
    return any(sum(any(_mismo_archivo(f, g) for g in p) for p in previos) >= 2
               for f in archivos_del_encargo(ll["prompt"]))


def _apuntar_encargos(estado: dict, conv: str, args) -> None:
    for ll in _llamadas(args):
        archivos = archivos_del_encargo(ll["prompt"])
        if ll["perfil"] in PERFILES_ENCARGO and archivos:
            mem = _memoria(estado, "cuadrilla_peldano:" + conv)
            mem[ll["perfil"]] = (list(mem.get(ll["perfil"]) or []) + [archivos])[-40:]


def freno_modelo(nombre: str, args, mensaje: str, transcript: str = "", conv: str = "",
                 estado: dict | None = None) -> str:
    try:
        if nombre != "invoke_subagent" or not configuracion()["modelo"]:
            return ""
        tabla = tabla_modelos()
        pedidos = _nombrados(mensaje)
        for ll in _llamadas(args):
            debido = tabla.get(ll["perfil"])
            if not debido:
                continue
            usado = ll["modelo"]
            if usado and _mismo_modelo(usado, debido):
                continue
            if usado:
                fam, esf, _, _ = _partes_modelo(usado)
                if any(f == fam and (not e or e == esf) for f, e in pedidos):
                    continue  # lo ha nombrado el usuario
                base = _rango(debido)
                if base >= 0 and _rango(usado) == base + 1:  # un peldano arriba, nunca dos
                    via = "repetido" if _repetido(estado, conv, ll) else (
                        "escalera" if _ha_fallado_dos(ll["prompt"], transcript, conv) else "")
                    if via:
                        if isinstance(estado, dict):
                            _anotar(estado, {"tipo": "peldano_" + via, "conv": conv[:8], "perfil": ll["perfil"],
                                             "modelo": usado})
                        continue
            return f"{ll['perfil']} va con {debido}; repite la llamada con Model"
        return ""
    except Exception:
        return ""


# ---------------------------------------------------------------------------------------------- 2. encargo
_RE_NO_TOCAR = (r"(?:no (?:lo |la |los |las )?(?:toques|tocar|modifiques|modificar|cambies|cambiar|edites|editar)\b|"
                r"no se toca|sin tocar|intocable|fuera de(?:l)? (?:alcance|encargo)|"
                r"\bsolo (?:puedes )?(?:toca|tocar|edita|editar|modifica|modificar|escribe|escribir)\b|"
                r"do not (?:touch|modify))")
_RE_PROHIBIDO = (r"(?:no (?:lo |la |los |las )?(?:toques|tocar|modifiques|modificar|cambies|cambiar|edites|editar)\b|"
                  r"no se toca|sin tocar|intocable|do not (?:touch|modify))")
_CAMPOS = {
    "objetivo": r"\bobjetivo|\bmision\b|\bmeta\s*:|\btarea\b|\bencargo\s*:|que (tienes que|hay que|debes) hacer|"
                r"\btienes que\b|\bnecesito que\b|\bque hacer\b|\bqu[e] tiene que hacer|\bgoal\b|\btask\b",
    "archivos": r"\barchivos?\b|\bficheros?\b|\brutas?\b|\bcarpetas?\b|\bdirectorio\b|\bfiles?\b|[\w\-/\\]+\." + _EXT_ARCHIVO +
                r"\b|[a-z]:[\\/]\w|(?<![\w.:/])~?/\w[\w.\-]*/\w",
    "como se comprueba": r"compro(b|bar|bacion)|comprueb|verific|\btests?\b|\bpytest\b|\bunittest\b|\bprueb\w+|"
                         r"criterios? de acepta|como se acepta|se acepta (si|cuando)|how to (test|verify)",
    "que no se toca": _RE_NO_TOCAR,
}
_RE_COMANDO = re.compile(r"`[^`\n]+`|\bcomando\b|\bpytest\b|\bnpm (run|test)\b|\bnpx \w|\bgradlew\b|"
                         r"\bpython3? -\w|\bflutter test\b|\bgo test\b|\bcargo test\b")


def faltan_encargo(perfil: str, prompt: str) -> list[str]:
    """Campos que faltan en el encargo (pura)."""
    t = _llano(prompt)
    hay = {k: bool(re.search(v, t)) for k, v in _CAMPOS.items()}
    if perfil in PERFILES_LIGEROS:
        hay["archivos"] = hay["archivos"] or bool(_RE_COMANDO.search(t))
        return [("archivos o comando" if k == "archivos" else k) for k in ("objetivo", "archivos") if not hay[k]]
    return [k for k in _CAMPOS if not hay[k]]


def freno_encargo(nombre: str, args, estado: dict | None = None, conv: str = "") -> str:
    """Una sola devolucion seguida por perfil y conversacion: la siguiente pasa (y se anota) para no hacer bucles."""
    try:
        if nombre != "invoke_subagent" or not configuracion()["encargo"]:
            return ""
        malos = []
        for ll in _llamadas(args):
            if ll["perfil"] in PERFILES_ENCARGO:
                f = faltan_encargo(ll["perfil"], ll["prompt"])
                if f:
                    malos.append((ll["perfil"], f))
        if not malos:
            for ll in _llamadas(args):  # encargo corregido: se rearma
                _memoria(estado, "cuadrilla_encargo:" + conv).pop(ll["perfil"], None)
            return ""
        mem = _memoria(estado, "cuadrilla_encargo:" + conv)
        nuevos = [(p, f) for p, f in malos if not mem.get(p)]
        for p, f in malos:
            if mem.get(p):
                _anotar(estado, {"tipo": "encargo_pasa_incompleto", "conv": conv[:8], "perfil": p, "falta": f})
                mem.pop(p)
            else:
                mem[p] = True
        if not nuevos:
            return ""
        return "encargo incompleto: " + "; ".join(f"a {p} le falta {', '.join(f)}" for p, f in nuevos)
    except Exception:
        return ""


# ---------------------------------------------------------------------------------------------- 2b. gratis primero
# 22/12 (Claude, decision del usuario): lo que se manda a un subagente va PRIMERO a los modelos gratis (1.000 al dia). Solo lo
# que un modelo sin manos puede hacer: leer, opinar, disenar y frontend con --escribir. UNA devolucion por encargo.
TOPE_GRATIS = 950
_EXT_FRONT = (".html", ".css", ".scss", ".jsx", ".tsx", ".vue", ".svelte")
_RE_DELICADO = re.compile(r"\b(seguridad|autentic\w*|login|contrasena\w*|permisos?|pagos?|cobros?|credencial\w*|pentest|vulnerab\w*)\b")


ROUTER = Path.home() / ".gemini" / "antigravity" / "scripts" / "scrapers" / "free_ai_router.py"


def _router_sirve() -> bool:
    """El router instalado entiende los encargos (--tarea). Sin eso, mandar ahi a Nova seria pedirle una orden que falla."""
    try:
        return '"--tarea"' in ROUTER.read_text(encoding="utf-8")
    except OSError:
        return False


def _cupo_gratis() -> bool:
    """False si hoy ya se gasto el cupo (contador local de free_ai_router). Sin dato: hay cupo."""
    try:
        d = _json_de(_importar("nova_rutas").registros_dir() / "free_ai_router_estado.json")
        hoy = time.strftime("%Y-%m-%d", time.gmtime())
        return d.get("fecha") != hoy or int((d.get("usos_hoy") or {}).get("openrouter", 0)) < TOPE_GRATIS
    except Exception:
        return True


def _ajeno(rutas) -> bool:
    """True si alguna ruta es de cliente, trabajo u otro dueno, o si no se puede saber."""
    try:
        reales = _importar("nova_reales")
        for r in rutas:
            if not r:
                continue
            p = Path(r)
            if reales.es_ajeno_estricto(str(p)):
                return True
            for c in (p, *p.parents):
                if (c / ".nova_confidencial").exists():
                    return True
                a = c / "AGENTS.md"
                if a.is_file() and re.search(r"(?i)\*\*Tipo:\*\*\s*(cliente|trabajo)\b", a.read_text(encoding="utf-8", errors="ignore")):
                    return True
        return False
    except Exception:
        return True


def _modo_gratis(ll: dict) -> str:
    """'tarea', 'escribir' o '' (este encargo necesita manos o es delicado)."""
    t = _llano(ll["prompt"])
    if ll["perfil"] == "lector":
        return "tarea"
    if _RE_DELICADO.search(t):
        return ""
    if ll["perfil"] in ("revisor", "arquitecto"):
        return "tarea"
    if ll["perfil"] == "programador":
        arch = archivos_del_encargo(ll["prompt"])
        return "escribir" if arch and all(a.endswith(_EXT_FRONT) for a in arch) else ""
    return ""


def freno_gratis(datos: dict, nombre: str, args, mensaje: str, estado: dict | None, conv: str) -> str:
    try:
        if nombre != "invoke_subagent" or not configuracion().get("gratis") or not isinstance(estado, dict):
            return ""
        if _nombrados(mensaje):  # el usuario ha pedido un modelo concreto
            return ""
        lls = [(ll, _modo_gratis(ll)) for ll in _llamadas(args)]
        lls = [(ll, m) for ll, m in lls if m]
        if not lls or not _router_sirve() or not _cupo_gratis():
            return ""
        rutas = [_val(w) for w in datos.get("workspacePaths") or []]
        for ll, _ in lls:
            rutas += re.findall(r"(?:[A-Za-z]:[\\/]|(?<![\w.:/])~?/)[^\n\"'`<>|*?]+?\.\w{1,6}\b", ll["prompt"])
        if _ajeno(rutas):
            return ""
        mem = _memoria(estado, "cuadrilla_gratis:" + conv)
        nuevos = []
        for ll, m in lls:
            h = hashlib.sha1((ll["perfil"] + "|" + "|".join(archivos_del_encargo(ll["prompt"]) or [_llano(ll["prompt"])[:200]]))
                             .encode("utf-8")).hexdigest()[:12]
            vistos = list(mem.get("vistos") or [])
            if h in vistos:
                _anotar(estado, {"tipo": "gratis_a_nube" if int(mem.get("usos") or 0) else "gratis_sin_probar",
                                 "conv": conv[:8], "perfil": ll["perfil"]})
            else:
                mem["vistos"] = (vistos + [h])[-40:]
                nuevos.append((ll["perfil"], m))
        if not nuevos:
            return ""
        como = "--escribir --proyecto <carpeta>" if all(m == "escribir" for _, m in nuevos) else "--proyecto <carpeta>"
        return (f"primero los modelos gratis ({', '.join(sorted({p for p, _ in nuevos}))}): free_ai_router.py --tarea \"...\" "
                f"--archivos \"a,b\" {como}. Si no sale bien o devuelve FALLBACK_NOVA, QUOTA_EXHAUSTED o ESCALAR, repite esta misma llamada")
    except Exception:
        return ""


# ---------------------------------------------------------------------------------------------- 3. derivar
_RE_HAZLO = re.compile(
    r"\bhaz(?:lo|la|los|las|melo|mela)\s+(?:tu|directamente)\b|\bhaz\s+tú\b|\bencargate\s+tu\b|"
    r"(?:\bque\s+)?\b(?:lo|la|los|las)\s+hagas\s+tu\b|\btu\s+mism[oa]\b|\bsin\s+(?:delegar|subagentes?)\b|"
    r"\bno\s+(?:lo\s+|la\s+|los\s+|las\s+)?delegues\b|\bno\s+(?:uses|lances|mandes)\s+(?:ningun\s+)?subagentes?\b|"
    r"\bpicalo\s+tu\b")


def libera(mensaje: str) -> bool:
    """True si el usuario pide que lo haga el orquestador (las negaciones no cuentan)."""
    for c in _clausulas(mensaje):
        c = c.replace("haz tú", "haz_TU")
        c = _llano(c).replace("haz_tu", "haz tú")
        for m in _RE_HAZLO.finditer(c):
            if not _RE_NEG.search(c[: m.start()]):
                return True
    return False


def _importar(nombre: str):
    if str(NOVA_CORE) not in sys.path:
        sys.path.append(str(NOVA_CORE))
    return __import__(nombre)


def _es_subagente(transcript: str) -> bool:
    return _importar("nova_autonomia").es_subagente(transcript)


def _codigo_gordo(ruta: str, workspaces) -> bool:
    """True si es codigo de la aplicacion de un proyecto real o de tamano M/L."""
    reales, capas, tam = _importar("nova_reales"), _importar("nova_capas"), _importar("nova_tamano")
    real = reales.es_real(ruta)
    if real:
        return capas.es_codigo_app(ruta, real)
    candidatas = [reales.raiz_git(ruta)] + [_val(w) for w in workspaces or []]
    return any(r and capas.es_codigo_app(ruta, r) and tam.exige(r, "M") for r in candidatas)


RE_ESCRIBE = re.compile(r"(?i)^(write_file|write_to_file|create_file|save_file|edit_file|replace_file_content|"
                        r"multi_replace_file_content)$")


def _cambiadas(viejo: str, nuevo: str) -> int:
    a, b = viejo.splitlines(), nuevo.splitlines()
    if len(a) > 4000 or len(b) > 4000:
        return max(len(a), len(b))
    return sum(max(i2 - i1, j2 - j1)
               for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
               if op != "equal")


def _primero(d: dict, claves):
    return next((d[k] for k in claves if isinstance(d.get(k), str)), None)


def _edicion(args: dict, ruta: str) -> int:
    trozos = next((x for x in (_json(args.get(k)) for k in ("ReplacementChunks", "chunks", "edits"))
                   if isinstance(x, list)), None)
    total, hubo = 0, False
    for t in trozos if trozos is not None else [args]:
        if not isinstance(t, dict):
            continue
        nuevo = _primero(t, ("ReplacementContent", "Replacement", "new_string", "new_text", "newText", "NewString",
                             "replacement"))
        if nuevo is None:
            continue
        viejo = _primero(t, ("TargetContent", "Target", "old_string", "old_text", "oldText", "OldString", "target"))
        total, hubo = total + _cambiadas(_val(viejo), _val(nuevo)), True
    if hubo:
        return total
    nuevo = _primero(args, ("CodeContent", "Content", "content", "code"))
    if nuevo is None:
        return 0
    viejo = ""
    try:
        p = Path(ruta)
        if args.get("Append") not in (True, "true") and p.is_file() and p.stat().st_size < 1_500_000:
            viejo = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        pass
    return _cambiadas(viejo, _val(nuevo))


_RUTA_CMD = r"(\"[^\"\n]+\"|'[^'\n]+'|[^\s\"'|;&<>()]+)"
_ESCRITURAS_CMD = [re.compile(p, re.I) for p in (
    r"(?<![=\-<>])>{1,2}\s*" + _RUTA_CMD,
    r"\b(?:set-content|add-content|out-file|new-item)\b(?:\s+-(?:encoding|itemtype|value)\s+\S+|\s+-(?:force|nonewline|append)\b)*"
    r"\s+(?:-(?:literalpath|filepath|path)\s+)?" + _RUTA_CMD,
    r"\b(?:set-content|add-content|out-file|new-item)\b[^\n|;]*?-(?:literalpath|filepath|path)\s+" + _RUTA_CMD,
    r"\btee(?:-object)?\s+(?:-a\s+|-append\s+|-filepath\s+)?" + _RUTA_CMD,
    r"\bsed\s+(?:-\S+\s+)*-i\S*\s+(?:-e\s+)?(?:'[^'\n]*'|\"[^\"\n]*\"|\S+)\s+" + _RUTA_CMD,
    r"\bopen\(\s*r?(\"[^\"\n]+\"|'[^'\n]+')\s*,\s*[\"'][wax]",
    r"\bpath\(\s*r?(\"[^\"\n]+\"|'[^'\n]+')\s*\)\.write_(?:text|bytes)",
    r"::(?:writealltext|writealllines|appendalltext)\(\s*(\"[^\"\n]+\"|'[^'\n]+')",
    r"(?:^|[;&|\n]\s*)(?:cp|mv|copy|move|copy-item|move-item)\s+(?:-\S+\s+)*(?:\"[^\"\n]+\"|'[^'\n]+'|[^\s\"';|&]+)\s+"
    r"(?:-destination\s+)?" + _RUTA_CMD,
)]


def rutas_de_comando(cmd: str, cwd: str = "") -> list[str]:
    """Archivos que un comando escribe de forma visible en su texto (ver CONEXION.md: lo que NO cubre)."""
    out = []
    for rx in _ESCRITURAS_CMD:
        for m in rx.finditer(cmd or ""):
            r = m.group(1).strip("\"'")
            if not r or r.startswith(("$", "&", "-")) or not Path(r).suffix:
                continue
            if not os.path.isabs(r):
                if not cwd:
                    continue
                r = os.path.join(cwd, r)
            r = os.path.normpath(r)
            if r not in out:
                out.append(r)
    return out


def freno_derivar(datos: dict, nombre: str, args, estado: dict, config: dict | None = None) -> str:
    """SOLO orquestador. En modo 'aviso' devuelve '' y deja la nota en estado['cuadrilla_registro']."""
    try:
        cfg = configuracion(config)
        modo = str(cfg["derivar"]).lower()
        if modo not in ("aviso", "bloqueo") or not isinstance(estado, dict):
            return ""
        args = _json(args)
        transcript = str(datos.get("transcriptPath") or "")
        if not isinstance(args, dict) or not transcript or not Path(transcript).is_file() or _es_subagente(transcript):
            return ""
        cwd = _val(args.get("Cwd") or args.get("cwd") or datos.get("cwd"))
        ws = datos.get("workspacePaths") or []
        if nombre == "run_command":
            cmd = _val(args.get("CommandLine") or args.get("command"))
            rutas = rutas_de_comando(cmd, cwd)
            lineas = None
        elif RE_ESCRIBE.match(nombre or ""):
            r = next((_val(args[k]) for k in ("TargetFile", "targetFile", "AbsolutePath", "absolutePath", "Path",
                                              "path", "FilePath", "filePath", "file_path", "target_file")
                      if isinstance(args.get(k), str)), "")
            if r and not os.path.isabs(r) and cwd:
                r = os.path.join(cwd, r)
            rutas = [os.path.normpath(r)] if r else []
            lineas = 0
        else:
            return ""
        rutas = [r for r in rutas if _codigo_gordo(r, ws)]
        if not rutas:
            return ""
        lineas = max(1, cmd.strip().count("\n") + 1) if lineas is None else _edicion(args, rutas[0])
        mensaje = str(datos.get("lastUserInput") or "")
        if libera(mensaje):
            return ""
        conv = str(datos.get("conversationId") or "")
        mem = _memoria(estado, "cuadrilla_derivar:" + conv)
        huella = hashlib.sha1(mensaje.encode("utf-8", "replace")).hexdigest()[:12]
        if mem.get("msg") != huella:
            mem.clear()
            mem.update(msg=huella, archivos=[], lineas=0)
        archivos = list(mem["archivos"])
        archivos += [r for r in (os.path.normcase(x) for x in rutas) if r not in archivos]
        total = mem["lineas"] + lineas
        pasa = len(archivos) > int(cfg["max_archivos"]) or total > int(cfg["max_lineas"])
        if not (pasa and modo == "bloqueo"):  # lo denegado no llega a escribirse: no cuenta
            mem["archivos"], mem["lineas"] = archivos, total
        if not pasa:
            return ""
        motivo = f"esto es para `programador`: pásale el encargo ({len(archivos)} archivos, {total} líneas de código)"
        _anotar(estado, {"tipo": "derivar_" + modo, "conv": conv[:8], "archivos": len(archivos), "lineas": total})
        return motivo if modo == "bloqueo" else ""
    except Exception:
        return ""


# ---------------------------------------------------------------------------------------------- 4. informe
def aviso_informe(texto, estado: dict | None = None, conv: str = "") -> str:
    """Para send_message de un SUBAGENTE al padre (el llamador comprueba que lo es). Una sola vez por conversacion."""
    try:
        cfg = configuracion()
        n = len(_val(texto))
        if not cfg["informe"] or n <= int(cfg["max_informe"]):
            return ""
        mem = _memoria(estado, "cuadrilla_informe:" + conv)
        if mem.get("avisado"):
            _anotar(estado, {"tipo": "informe_largo_pasa", "conv": conv[:8], "caracteres": n})
            return ""
        mem["avisado"] = True
        return (f"informe demasiado largo ({n} caracteres): resúmelo en 10-15 líneas, deja el detalle en un archivo "
                "y da su ruta")
    except Exception:
        return ""


# ---------------------------------------------------------------------------------------------- estado propio y entrada
VARIABLE_ESTADO = "NOVA_CUADRILLA_ESTADO"
ESPERA_CANDADO = 3.0  # segundos; si no se consigue, la cuadrilla no dice nada
CANDADO_VIEJO = 10.0
MAX_CONVS = 40
DIAS_CONV = 7


def ruta_estado() -> Path:
    return Path(os.environ.get(VARIABLE_ESTADO) or _AQUI / ".nova_cuadrilla_estado.json")


def _coger(candado: Path) -> bool:
    fin = time.monotonic() + ESPERA_CANDADO
    while True:
        try:
            os.close(os.open(candado, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            return True
        except OSError:
            try:
                if time.time() - candado.stat().st_mtime > CANDADO_VIEJO:  # proceso muerto
                    candado.unlink()
                    continue
            except OSError:
                pass
        if time.monotonic() >= fin:
            return False
        time.sleep(0.005)


def _leer_estado(f: Path) -> dict:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _foto(d: dict) -> str:
    return json.dumps({k: v for k, v in d.items() if v not in ({}, []) and k != "_t"}, sort_keys=True)


def _podar(d: dict, conv: str) -> None:
    """Fecha la conversacion actual y quita las de mas de DIAS_CONV dias o que sobren de MAX_CONVS."""
    ahora = time.time()
    fechas = d.get("_t") if isinstance(d.get("_t"), dict) else {}
    fechas[conv] = ahora
    vivas = set(sorted((c for c, t in fechas.items() if ahora - t < DIAS_CONV * 86400),
                       key=fechas.get, reverse=True)[:MAX_CONVS])
    d["_t"] = {c: t for c, t in fechas.items() if c in vivas}
    for k in list(d):
        if ":" in k and (k.split(":", 1)[1] not in vivas or d[k] in ({}, [])):
            del d[k]


def _escribir_estado(f: Path, d: dict) -> None:
    tmp = f.with_name(f"{f.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    for intento in range(20):  # Windows: un antivirus puede tener el destino abierto un instante
        try:
            os.replace(tmp, f)
            return
        except PermissionError:
            if intento == 19:
                tmp.unlink()
                raise
            time.sleep(0.01)


def _interesa(datos: dict, nombre: str, args: dict, cfg: dict) -> bool:
    """Descarta sin tocar el disco las llamadas sobre las que no hay nada que decir."""
    if nombre == "invoke_subagent":
        return True
    if nombre == "send_message":
        tp = str(datos.get("transcriptPath") or "")
        return len(_val(args.get("Message"))) > int(cfg["max_informe"]) and bool(tp) and _es_subagente(tp)
    if cfg.get("gratis") and nombre == "run_command" and "free_ai_router" in _val(args.get("CommandLine") or args.get("command")):
        return True
    if str(cfg["derivar"]).lower() not in ("aviso", "bloqueo"):
        return False
    if nombre == "run_command":
        cwd = _val(args.get("Cwd") or args.get("cwd") or datos.get("cwd"))
        return bool(rutas_de_comando(_val(args.get("CommandLine") or args.get("command")), cwd))
    return bool(RE_ESCRIBE.match(nombre or ""))


def revisar(datos: dict, nombre: str, args, conv: str) -> tuple[str, list[dict]]:
    """Todo en orden (modelo, encargo, derivar, informe). (motivo de denegacion o '', notas nuevas). Nunca lanza."""
    try:
        cfg = configuracion()
        args = _json(args)
        conv = str(conv or "")
        if not cfg["activo"] or not isinstance(args, dict) or not _interesa(datos, nombre, args, cfg):
            return "", []
        f = ruta_estado()
        candado = f.with_name(f.name + ".candado")
        if not _coger(candado):
            return "", []
        try:
            estado = _leer_estado(f)
            antes = _foto(estado)
            registro = list(estado.get("cuadrilla_registro") or [])
            if cfg.get("gratis") and nombre == "run_command" and "free_ai_router" in _val(args.get("CommandLine") or args.get("command")):
                mem = _memoria(estado, "cuadrilla_gratis:" + conv)
                mem["usos"] = int(mem.get("usos") or 0) + 1
            gratis = freno_gratis(datos, nombre, args, str(datos.get("lastUserInput") or ""), estado, conv)
            motivo = (freno_modelo(nombre, args, str(datos.get("lastUserInput") or ""),
                                   str(datos.get("transcriptPath") or ""), conv, estado)
                      or freno_encargo(nombre, args, estado, conv)
                      or freno_derivar({**datos, "conversationId": conv}, nombre, args, estado)
                      or (aviso_informe(args.get("Message"), estado, conv) if nombre == "send_message" else ""))
            if gratis:  # un solo mensaje: lo gratis y, si acaba repitiendo la llamada, lo que le falta
                motivo = gratis + (f" (y entonces corrige: {motivo})" if motivo else "")
            notas = estado.pop("_nuevas", [])
            if motivo:  # lo denegado no se anota como peldano admitido
                notas = [n for n in notas if not n["tipo"].startswith("peldano_")]
                estado["cuadrilla_registro"] = (registro + notas)[-_MAX_REGISTRO:]
            elif nombre == "invoke_subagent":
                _apuntar_encargos(estado, conv, args)
            if _foto(estado) != antes:
                _podar(estado, conv)
                _escribir_estado(f, estado)
            return motivo, notas
        finally:
            try:
                candado.unlink()
            except OSError:
                pass
    except Exception:
        return "", []
