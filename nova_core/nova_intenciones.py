"""
ENRUTADOR DE INTENCION de Nova (T-91, 09/12/2026, Claude con OK del usuario). Determinista: sin IA, sin red, sin tokens.

Problema que arregla (fallo A): Nova elige la herramienta por costumbre (el navegador) y no por lo que el usuario pide,
aunque tenga la herramienta buena (destilar.py para un video, web.py diseno para una web...). Este modulo lee el
mensaje, detecta la INTENCION y devuelve UNA linea corta lista para inyectar en el turno:

    [INTENCION] video (YouTube) -> destilar.py <URL> --modo clase (Ley 17: sin navegador)

Todo lo que se puede ampliar vive en intenciones.json (patrones, dominios, herramientas, lineas). Aqui solo hay logica.

API
  detectar(msg, workspace_paths=None, omitir=()) -> {"intenciones": [...], "linea": str, "primero": [...], "tipo_trabajo": str}
  tipo_trabajo(workspace_paths)       -> 'real' | 'pruebas' | 'desconocido'
  local_permitido(tipo, msg)          -> bool (puede proponerse Ollama/Qwen/Whisper/destilador?)
  suprime_carril(carril, texto)       -> bool (el carril por tema NO debe saltar: es una pregunta sin peticion)
  nombres(resultado)                  -> ["video", "redaccion", ...]

Tipo de trabajo (decidido por el usuario, 09/12): en un proyecto REAL (AGENTS.md con "**Tipo:** cliente|trabajo") nunca se
propone una herramienta local (Ollama/Qwen, InternVL, Whisper, destilador) para codigo ni entregables; solo para
documentos generales (contratos, requisitos, politicas). En pruebas/escuela (zona_pruebas, scratch, practicas, escuela)
es libre.

CLI:  python nova_intenciones.py "<mensaje>"   imprime el resultado en JSON
"""

from __future__ import annotations

import contextlib
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

import nova_sistema

AQUI = Path(__file__).resolve().parent
CONFIG = AQUI / "intenciones.json"

if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

try:  # reusa la normalizacion del traductor (misma longitud, sin tildes)
    from nova_traductor import _plano  # type: ignore
except Exception:  # pragma: no cover - plan B autonomo

    def _plano(s: str) -> str:
        s = unicodedata.normalize("NFC", s or "")
        out = []
        for ch in s:
            base = next((c for c in unicodedata.normalize("NFD", ch) if unicodedata.category(c) != "Mn"), ch)
            out.append(base.lower())
        return "".join(out)


_CACHE: dict = {"mtime": None, "cfg": {}, "rx": {}, "vocab": ()}
RE_URL = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"'\]\)]+")
RE_ADJUNTO = re.compile(r"\[adjunto local:\s*[^\]\r\n]+?\s*\]")
RE_PREFIJO = re.compile(r"(?i)^\s*(\[voz\]\s*)?(nova\s*[,:]\s*)?")
RE_TOKEN = re.compile(r"[a-z0-9]+")
RE_META = re.compile(r"(?is)<ADDITIONAL_METADATA>.*?(?:</ADDITIONAL_METADATA>|\Z)|</?USER_REQUEST>")


def cargar_config() -> dict:
    """intenciones.json con cache por fecha de modificacion (el hook es un proceso nuevo cada vez, pero los tests no)."""
    try:
        mt = CONFIG.stat().st_mtime
    except OSError:
        return _CACHE["cfg"] or {}
    if _CACHE["mtime"] != mt:
        try:
            cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return _CACHE["cfg"] or {}
        _CACHE.update({"mtime": mt, "cfg": cfg, "rx": {}, "vocab": tuple(cfg.get("vocabulario") or [])})
    return _CACHE["cfg"]


def _rx(patron: str) -> re.Pattern:
    c = _CACHE["rx"].get(patron)
    if c is None:
        c = re.compile(patron, re.IGNORECASE)
        _CACHE["rx"][patron] = c
    return c


def _buscar(patrones, texto: str):
    """Primer match de cualquiera de los patrones (o None)."""
    for p in patrones or []:
        try:
            m = _rx(p).search(texto)
        except re.error:
            continue
        if m:
            return m
    return None


# ----------------------------------------------------------------------------------------------- normalizacion
def _limpiar_url(u: str) -> str:
    return u.rstrip(".,;:!?)]}\"'")


def _corregir_token(tok: str, cfg: dict) -> str:
    alias = cfg.get("alias") or {}
    if tok in alias:
        return alias[tok]
    fz = cfg.get("fuzzy") or {}
    vocab = _CACHE["vocab"]
    if len(tok) < int(fz.get("min_len", 6)) or tok in vocab or tok.startswith(("urlx", "archx")) or tok.isdigit():
        return tok
    cand = difflib.get_close_matches(tok, vocab, n=1, cutoff=float(fz.get("cutoff", 0.88)))
    # no se "corrige" una flexion valida (resumen/resume, imagenes/imagen): solo faltas de verdad (invesiga/investiga)
    if cand and cand[0][0] == tok[0] and abs(len(cand[0]) - len(tok)) <= 2             and not tok.startswith(cand[0]) and not cand[0].startswith(tok):
        return cand[0]
    return tok


def normalizar(msg: str, cfg: dict | None = None) -> dict:
    """{'texto': minusculas sin tildes con URLs y archivos como marcadores, 'urls': [...], 'archivos': [...]}."""
    cfg = cfg or cargar_config()
    original = msg or ""
    nombres_adj = [a for a in re.findall(r"\[adjunto local:\s*([^\]\r\n]+?)\s*\]", original)]
    t = RE_ADJUNTO.sub(" ", original)
    t = RE_META.sub(" ", t)  # lo que Antigravity anade al mensaje (hora, etiquetas): no es del usuario
    t = RE_PREFIJO.sub("", t, count=1)
    urls: list[str] = []

    def _u(m: re.Match) -> str:
        urls.append(_limpiar_url(m.group(0)))
        return f" urlx{len(urls) - 1} "

    t = RE_URL.sub(_u, t)
    exts_v = "|".join(cfg.get("archivos_video") or ["mp4"])
    re_arch = re.compile(
        r"(?i)(?:(?:[A-Za-z]:\\|(?<![\w./:])~?/(?=[\w.]))[^\s\"'<>|]+?\.(?:[A-Za-z0-9]{2,5})\b|\"[^\"\r\n]+\.(?:[A-Za-z0-9]{2,5})\"|"
        r"(?<![\w/\\.@])[\w.\-]+\.(?:" + exts_v + r"|md|txt|pdf|docx?|json|csv|xlsx?|pptx?)\b)"
    )
    archivos: list[str] = []

    def _a(m: re.Match) -> str:
        archivos.append(m.group(0).strip('"'))
        return f" archx{len(archivos) - 1} "

    t = re_arch.sub(_a, t)
    for n in nombres_adj:  # adjuntos: el nombre cuenta como archivo mencionado
        archivos.append(n)
    plano = _plano(t)
    plano = RE_TOKEN.sub(lambda m: _corregir_token(m.group(0), cfg), plano)
    return {"texto": plano, "urls": urls, "archivos": archivos}


def es_charla(texto: str, cfg: dict | None = None) -> bool:
    """Empieza como una pregunta o una charla (ver 'charla_inicio'): no es una orden."""
    cfg = cfg or cargar_config()
    return _buscar(cfg.get("charla_inicio"), texto) is not None


# ----------------------------------------------------------------------------------------------- tipo de trabajo
def _ruta_limpia(w) -> Path:
    return Path(nova_sistema.de_uri(w))


def tipo_trabajo(workspace_paths=None) -> str:
    """'real' (AGENTS.md con **Tipo:** cliente|trabajo, en la carpeta o hasta 3 niveles arriba), 'pruebas'
    (AGENTS.md de pruebas, o ruta con zona_pruebas/scratch/practicas/escuela) o 'desconocido'."""
    cfg = cargar_config()
    tt = cfg.get("tipo_trabajo") or {}
    arriba = int(tt.get("niveles_arriba", 3))
    rutas = [_ruta_limpia(w) for w in (workspace_paths or []) if str(w).strip()]
    try:  # 14/12: proyecto registrado por repo remoto o ruta (nova_reales.py)
        import nova_reales  # type: ignore

        if any(nova_reales.es_real(str(b)) for b in rutas):
            return "real"
    except Exception:
        pass
    for base in rutas:
        niveles = [base, *list(base.parents)[:arriba]]
        for d in niveles:
            f = d / "AGENTS.md"
            try:
                if not f.is_file():
                    continue
                txt = f.read_text(encoding="utf-8", errors="replace")[:6000]
            except OSError:
                continue
            if tt.get("agents_real") and _rx(tt["agents_real"]).search(_plano(txt)):
                return "real"
            if tt.get("agents_pruebas") and _rx(tt["agents_pruebas"]).search(_plano(txt)):
                return "pruebas"
    for base in rutas:
        low = _plano(str(base))
        if any(x in low for x in (tt.get("rutas_pruebas") or [])):
            return "pruebas"
    return "desconocido"


def local_permitido(tipo: str, msg: str = "") -> bool:
    """En proyecto REAL solo se permiten herramientas locales para documentos generales (contratos, requisitos,
    politicas...) y nunca si el mensaje habla de codigo o de un entregable."""
    if tipo != "real":
        return True
    cfg = cargar_config()
    t = normalizar(msg, cfg)["texto"]
    if _buscar([cfg.get("generales_real", "(?!x)x")], t) and not _buscar([cfg.get("codigo_o_entregable", "(?!x)x")], t):
        return True
    return False


# ----------------------------------------------------------------------------------------------- intenciones
def _evaluar(nombre: str, d: dict, n: dict, charla: bool, msg: str, cfg: dict) -> dict | None:
    t = n["texto"]
    if _buscar(d.get("no_si"), t):
        return None
    nd = d.get("no_si_destino")  # destino .md/.txt sin hablar de documento formal (word/pdf/apa...): no es esta intencion
    if nd:
        exts = tuple("." + e.lower() for e in nd.get("extensiones") or [])
        if exts and any(a.lower().endswith(exts) for a in n["archivos"]) and not _buscar(nd.get("salvo_si"), t):
            return None
    res = {"nombre": nombre, "carril": d.get("carril", ""), "tema_lecturas": d.get("tema_lecturas", ""),
           "local": bool(d.get("local")), "url": "", "fuente": "", "modo": "clase", "pos": None}
    # a) dominios de URL (valen aunque el mensaje empiece como pregunta: "q dice este tutorial? <url>")
    for i, u in enumerate(n["urls"]):
        for c in d.get("con_url") or []:
            if _rx(c["patron"]).search(u):
                res.update({"url": u, "fuente": c.get("fuente", ""), "modo": c.get("modo", "clase")})
                p = t.find(f"urlx{i}")
                res["pos"] = p if p >= 0 else 0
                break
        if res["pos"] is not None:
            break
    # a2) verbo + URL de pagina web ("abre / entra en / dime que pone en <URL>"), salvo plataformas de video y locales
    vu = d.get("verbo_url")
    if res["pos"] is None and vu:
        for i, u in enumerate(n["urls"]):
            if _buscar(vu.get("excluir"), u):
                continue
            m = _rx(r"(?:" + vu["verbos"] + r")\s+(?:\w+\s+){0,3}urlx" + str(i) + r"\b").search(t)
            if m:
                res.update({"url": u, "fuente": "web"})
                res["pos"] = m.start()
                break
    # b) archivo de video + palabras de ver/transcribir
    if res["pos"] is None and d.get("con_archivo") and not charla:
        exts = tuple("." + e.lower() for e in (cfg.get("archivos_video") or []))
        vid = [a for a in n["archivos"] if a.lower().endswith(exts)]
        m = _buscar([d["con_archivo"].get("y_palabras", "(?!x)x")], t)
        if vid and m:
            res.update({"url": vid[0], "fuente": "archivo"})
            res["pos"] = m.start()
    # c) palabras (no si es charla)
    if res["pos"] is None and not charla:
        m = _buscar(d.get("palabras"), t)
        if m:
            res["pos"] = m.start()
    # d) la web la reconoce tambien el traductor (verbo de pedido + objeto de diseno)
    if res["pos"] is None and not charla and d.get("usa_traductor"):
        with contextlib.suppress(Exception):
            import nova_traductor

            if nova_traductor.detectar(msg) == "web":
                res["pos"] = 0
    if res["pos"] is None:
        return None
    if re.search(r"\b(reel|reels|anuncio|spot|publicidad|referencia|tiktok)\b", t) and res["modo"] == "clase" \
            and nombre == "video":
        res["modo"] = "referencia"
    return res


def detectar_primero(n: dict, encontradas: list[dict], cfg: dict) -> list[dict]:
    """Paso previo bloqueante ('primero mira el video X', 'lo primero lee el archivo Y')."""
    cfg_p = cfg.get("primero") or {}
    t = n["texto"]
    m = None
    for p in cfg_p.get("marcadores") or []:
        mm = _rx(p).search(t)
        if mm and (m is None or mm.start() < m.start()):
            m = mm
    if m is None:
        return []
    resto = t[m.end():]
    corte = len(resto)
    for c in cfg_p.get("conectores") or []:
        mc = _rx(c).search(resto)
        if mc and mc.start() < corte:
            corte = mc.start()
    despues = resto[:corte]
    antes = t[max(0, m.start() - 60):m.start()]
    for c in cfg_p.get("conectores") or []:  # solo la clausula en curso antes del marcador
        for mc in _rx(c).finditer(antes):
            antes = antes[mc.end():]
    video_urls = {u: r for r in encontradas if r["nombre"] == "video" and r["url"] for u in [r["url"]]}
    exts = tuple("." + e.lower() for e in (cfg.get("archivos_video") or []))
    objetivos: list[dict] = []
    for segmento in (despues, antes):
        for mu in re.finditer(r"urlx(\d+)", segmento):
            u = n["urls"][int(mu.group(1))]
            if u in video_urls:
                objetivos.append({"tipo": "video", "url": u, "texto": segmento.strip()[:80]})
        for ma in re.finditer(r"archx(\d+)", segmento):
            idx = int(ma.group(1))
            ruta = n["archivos"][idx] if idx < len(n["archivos"]) else ""
            if not ruta:
                continue
            if ruta.lower().endswith(exts):
                objetivos.append({"tipo": "video", "url": ruta, "texto": segmento.strip()[:80]})
            elif _buscar([cfg_p.get("verbos_leer", "(?!x)x")], segmento) or _buscar([cfg_p.get("verbos_leer", "(?!x)x")], t[:m.start()]):
                objetivos.append({"tipo": "archivo", "ruta": ruta, "texto": segmento.strip()[:80]})
        if objetivos:
            break
    if not objetivos:  # "primero mira el video de la clase" (sin URL): el paso es ver el video con la herramienta
        vd = (cfg.get("intenciones") or {}).get("video") or {}
        if any(r["nombre"] == "video" and not r["url"] for r in encontradas):
            ok = bool(_buscar(vd.get("palabras"), despues))
            if not ok:  # "mira primero este video": el verbo va ANTES del marcador y la frase de video lo envuelve
                for pat in vd.get("palabras") or []:
                    with contextlib.suppress(re.error):
                        ok = ok or any(mm.start() < m.start() < mm.end() for mm in _rx(pat).finditer(t))
            if ok:
                objetivos.append({"tipo": "video", "url": "", "texto": (despues.strip() or t[max(0, m.start() - 30):m.end() + 40].strip())[:80]})
    vistos, unicos = set(), []
    for o in objetivos:
        k = (o["tipo"], o.get("url") or o.get("ruta"))
        if k not in vistos:
            vistos.add(k)
            unicos.append(o)
    return unicos


def _texto_intencion(r: dict, d: dict, tipo: str, local_ok: bool, corta: bool, url_real: bool = True) -> str | None:
    """Texto de una intencion para la linea (None = no proponer su herramienta)."""
    usar_real = tipo == "real" and r["local"] and not local_ok
    if usar_real:
        plantilla = d.get("corta_real" if corta else "linea_real")
        if not plantilla:
            return None
    else:
        plantilla = d.get("corta" if corta else "linea") or d.get("linea", "")
    url = r.get("url") or ""
    url_txt = url if url_real and url and len(url) <= int((cargar_config().get("max_url_en_linea") or 60)) else "<URL>"
    if not (r.get("fuente") or ""):
        plantilla = plantilla.replace(" ({fuente})", "")  # sin URL no hay fuente: nada de "video ()"
    if r.get("nombre") == "video" and not url and not corta:
        plantilla = plantilla.replace("(Ley 17: sin navegador)", "(Ley 17: sin navegador; si no tienes la URL, p\u00eddesela al usuario)")
    return plantilla.replace("{url}", url_txt).replace("{fuente}", r.get("fuente") or "").replace("{modo}", r.get("modo") or "clase")


def _txt_archivo_primero(primero: list[dict], corto: bool = False) -> str:
    """'lee <archivo> con view_file (si no existe o falla: PARA y avisa)' para los pasos primero de archivo ('' si no hay)."""
    rutas = []
    for o in primero:
        if o.get("tipo") == "archivo" and o.get("ruta"):
            r = str(o["ruta"])
            rutas.append(Path(r.replace("\\", "/")).name if (corto or len(r) > 50) else r)
    if not rutas:
        return ""
    return "lee " + " y ".join(rutas[:2]) + " con view_file (si no existe o falla: PARA y avisa)"


def componer_linea(encontradas: list[dict], primero: list[dict], tipo: str, msg: str, cfg: dict) -> str:
    maximo = int(cfg.get("max_linea", 150))
    local_ok = local_permitido(tipo, msg)
    cab = "[INTENCION] "
    prim_tipos = {o["tipo"] for o in primero}
    ordenadas = sorted(encontradas, key=lambda r: (0 if (r["nombre"] in prim_tipos) else 1, r["pos"] or 0))

    def armar(modo_corto_desde: int, url_real: bool = True, con_archivo: bool = True) -> str:
        partes = []
        for i, r in enumerate(ordenadas):
            d = cfg["intenciones"][r["nombre"]]
            txt = _texto_intencion(r, d, tipo, local_ok, corta=i >= modo_corto_desde, url_real=url_real)
            if txt:
                partes.append((r["nombre"], txt))
        arch = _txt_archivo_primero(primero) if con_archivo else ""
        if not partes and not arch:
            return ""
        if arch:  # el archivo que debia leerse primero va delante de todo
            return cab + "PRIMERO " + arch + ("; luego " + "; ".join(p[1] for p in partes) if partes else "")
        if primero and partes[0][0] in prim_tipos and len(partes) > 1:
            cuerpo = "PRIMERO " + partes[0][1] + "; luego " + "; ".join(p[1] for p in partes[1:])
        elif primero and partes[0][0] in prim_tipos:
            cuerpo = "PRIMERO " + partes[0][1]
        else:
            cuerpo = " + ".join(p[1] for p in partes)
        return cab + cuerpo

    for desde, url_real in ((len(ordenadas), True), (len(ordenadas), False), (1, False), (0, False)):
        linea = armar(desde, url_real)
        if linea and len(linea) <= maximo:
            return linea
    linea = armar(0, False)
    if _txt_archivo_primero(primero):  # sigue larga: solo el paso primero (con el nombre del archivo) y sin el resto
        corta = cab + "PRIMERO " + _txt_archivo_primero(primero, corto=True)
        if len(corta) <= maximo:
            return corta
    return linea[: maximo - 3] + "..." if len(linea) > maximo else linea


def detectar(msg: str, workspace_paths=None, omitir: tuple = ()) -> dict:
    """Intenciones del mensaje + linea lista para inyectar + pasos 'primero' + tipo de trabajo. Nunca lanza."""
    vacio = {"intenciones": [], "linea": "", "primero": [], "tipo_trabajo": "desconocido"}
    try:
        cfg = cargar_config()
        if not cfg.get("intenciones"):
            return vacio
        n = normalizar(msg, cfg)
        msg = RE_META.sub(" ", RE_ADJUNTO.sub(" ", msg or ""))  # el traductor y los filtros solo ven lo que dijo el usuario
        charla = es_charla(n["texto"], cfg)
        tipo = tipo_trabajo(workspace_paths)
        encontradas = []
        for nombre, d in cfg["intenciones"].items():
            if nombre in omitir:  # p. ej. "web" cuando el traductor ya la convirtio en un encargo completo
                continue
            r = _evaluar(nombre, d, n, charla, msg, cfg)
            if r:
                encontradas.append(r)
        encontradas.sort(key=lambda r: r["pos"] or 0)
        primero = detectar_primero(n, encontradas, cfg)  # siempre: "primero lee X" vale aunque no haya otra intencion
        local_ok = local_permitido(tipo, msg)
        for r in encontradas:
            r["omitida_por_tipo"] = bool(tipo == "real" and r["local"] and not local_ok
                                         and not cfg["intenciones"][r["nombre"]].get("linea_real"))
        linea = componer_linea(encontradas, primero, tipo, msg, cfg)
        return {"intenciones": encontradas, "linea": linea, "primero": primero, "tipo_trabajo": tipo}
    except Exception as ex:  # nunca rompe el hook
        vacio["error"] = f"{type(ex).__name__}: {ex}"[:200]
        return vacio


def nombres(resultado: dict) -> list[str]:
    return [r["nombre"] for r in resultado.get("intenciones", [])]


def suprime_carril(carril: str, texto: str) -> bool:
    """True si el carril por tema NO debe saltar: el mensaje es una pregunta/charla sin URL ni peticion de ver o
    hacer (ej. 'es mejor el video del hero en mp4 o webm?'). Las reglas viven en intenciones.json (carril_filtros)."""
    try:
        f = (cargar_config().get("carril_filtros") or {}).get(carril)
        if not f:
            return False
        t = _plano(RE_META.sub(" ", RE_ADJUNTO.sub(" ", texto or "")))
        if not _buscar(f.get("suprimir_si"), t):
            return False
        return _buscar(f.get("salvo_si"), t) is None
    except Exception:
        return False


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    msg = " ".join(argv) if argv else sys.stdin.read()
    sys.stdout.write(json.dumps(detectar(msg), ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
