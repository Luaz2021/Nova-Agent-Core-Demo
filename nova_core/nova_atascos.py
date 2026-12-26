"""
FRENO DE ATASCO GENERAL de Nova (T-91, 09/12/2026, Claude con OK del usuario). Determinista: sin IA, sin red.

Problema que arregla (fallo B): ante un bloqueo (anti-bot de YouTube, captcha, permiso, 403/429, un EVAL que no existe en
el puente de Brave, timeouts) Nova no para ni avisa: improvisa, cambia la tarea o se salta un paso que iba "primero".

Como funciona (no hay PostToolUse con resultado: el hook solo recibe el nombre y los args, hooks.md L252-296; por eso se
lee el TRANSCRIPT, cuyo formato real es: PLANNER_RESPONSE con tool_calls, y una entrada GENERIC por cada llamada, en orden):
  1. nova_hook_turno.pre() llama a pre_linea(datos) en CADA invocacion: lee del transcript solo lo nuevo desde la ultima
     vez (offset en el estado), empareja cada salida con su llamada (cola FIFO) y busca senales de bloqueo (atascos.json).
  2. Si salta: guarda un ATASCO PENDIENTE {que, herramienta, extracto} y pre_linea devuelve UNA linea:
     "[ATASCO] PARA: <que>. Diselo al usuario con el error y propon 1-2 alternativas; no cambies de tarea ni sigas sin su OK...".
  3. nova_hook.py (PreToolUse) llama a deny_entregable(): con atasco pendiente (o un paso "primero" sin cumplir) deniega
     escribir ENTREGABLES (docx, pdf, html, md de entrega...) en la carpeta de trabajo.
  4. nova_hook_turno.stop() llama a cerrar_en_stop(): si Nova termino escribiendo al usuario y mencionando el bloqueo, se
     limpia; si no, queda 'atasco_sin_avisar' en la telemetria. El siguiente mensaje del usuario limpia SIEMPRE (nuevo_mensaje).
  5. Paso "primero" (lo marca nova_intenciones.detectar): se da por cumplido cuando corre un run_command con destilar.py o
     yt-dlp sobre esa URL SIN error (se mira en el transcript), o cuando se hace view_file del archivo. Si el comando falla,
     se convierte en atasco.

Nunca se intenta saltar un anti-bot ni un captcha: solo se avisa. Si algo falla aqui, el hook NO bloquea (devuelve vacio).
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import time
from pathlib import Path

import nova_sistema

import nova_transcript

AQUI = Path(__file__).resolve().parent
CONFIG = AQUI / "atascos.json"
ESTADO = AQUI / ".nova_atascos_estado.json"
MAX_CONVS = 100
MAX_LECTURA = 4_000_000  # bytes por pasada (un turno normal son unos KB)

RE_CABECERA = re.compile(r"(?m)^(?:Created At|Completed At|Duration):.*\n?")
RE_EXIT = re.compile(r"Command exited with code (-?\d+)")
CLAVES_RUTA = ("TargetFile", "targetFile", "AbsolutePath", "absolutePath", "path", "Path", "file_path", "filePath",
               "target_file", "Url", "url")

_CACHE: dict = {"mtime": None, "cfg": {}}


def cargar_config() -> dict:
    try:
        mt = CONFIG.stat().st_mtime
    except OSError:
        return _CACHE["cfg"] or {}
    if _CACHE["mtime"] != mt:
        try:
            _CACHE["cfg"] = json.loads(CONFIG.read_text(encoding="utf-8"))
            _CACHE["mtime"] = mt
        except (OSError, ValueError):
            return _CACHE["cfg"] or {}
    return _CACHE["cfg"]


def _rx(p: str, flags: int = re.IGNORECASE) -> re.Pattern:
    return re.compile(p, flags)


# ----------------------------------------------------------------------------------------------------- estado
def _leer() -> dict:
    try:
        d = json.loads(ESTADO.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(est: dict) -> None:
    with contextlib.suppress(OSError):
        ESTADO.write_text(json.dumps(dict(list(est.items())[-MAX_CONVS:]), ensure_ascii=False), encoding="utf-8")


def _conv(est: dict, conv: str) -> dict:
    c = est.get(conv)
    if not isinstance(c, dict):
        c = {"offset": None, "cola": [], "pendiente": None, "contador": {}, "primero": [], "hora": time.time()}
        est[conv] = c
    for k, v in (("cola", []), ("contador", {}), ("primero", []), ("pendiente", None), ("offset", None),
                 ("sandbox_denegado", None)):
        c.setdefault(k, v)
    return c


def estado_de(conv: str) -> dict:
    """Copia del estado de una conversacion (para tests y diagnostico)."""
    return dict(_conv(_leer(), conv))


def _noop(_d: dict) -> None:
    return None


# ----------------------------------------------------------------------------------------------------- deteccion
def _cuerpo(salida: str) -> str:
    return RE_CABECERA.sub("", salida or "").strip()


def contexto_error(cuerpo: str, cfg: dict | None = None) -> bool:
    cfg = cfg or cargar_config()
    return any(_rx(p, re.IGNORECASE).search(cuerpo) for p in cfg.get("contexto_error") or [])


def _extracto(cuerpo: str, m: re.Match) -> str:
    ini = cuerpo.rfind("\n", 0, m.start()) + 1
    fin = cuerpo.find("\n", m.end())
    fin = len(cuerpo) if fin < 0 else fin
    linea = cuerpo[ini:fin].strip()
    if len(linea) > 200:
        a = max(0, m.start() - ini - 80)
        linea = linea[a:a + 200]
    return linea[:200]


def detectar_en_salida(salida: str, herramienta: str = "", comando: str = "", cfg: dict | None = None,
                       nav: str = "") -> dict | None:
    """Senal de bloqueo en la salida de UNA herramienta, o None.
    Devuelve {'id','tipo','que','herramienta','extracto','seguidos': int}. Si 'seguidos' > 1 (timeout, permiso) una salida
    suelta NO es atasco por si sola: la cuenta _procesar (N seguidos de la misma regla).
    'nav' = nombre efectivo de herramienta de navegador (p. ej. 'browser_navigate' para un call_mcp_tool de Playwright):
    las reglas con el campo 'herramientas' (regex) solo se aplican si casa con 'herramienta' o con 'nav'."""
    cfg = cfg or cargar_config()
    herramienta = herramienta or ""
    if cfg.get("herramientas_ignoradas") and _rx(cfg["herramientas_ignoradas"]).search(herramienta):
        return None
    cuerpo = _cuerpo(salida)
    if not cuerpo:
        return None
    if any(_rx(p).search(cuerpo) for p in cfg.get("ignorar_si") or []):
        return None  # lo denego un hook nuestro: no es un bloqueo del mundo
    if herramienta == "run_command" and comando and _rx(cfg.get("comandos_solo_lectura", "(?!x)x")).search(comando):
        return None  # leer un archivo que HABLA de captchas no es un bloqueo
    n = len(cuerpo)
    ctx = contexto_error(cuerpo, cfg)
    solo_error = bool(cfg.get("herramientas_solo_error") and _rx(cfg["herramientas_solo_error"]).search(herramienta))
    primeros = int(cfg.get("primeros_chars", 800))
    for regla in cfg.get("reglas") or []:
        nivel = regla.get("nivel", "fuerte")
        if regla.get("herramientas"):
            with contextlib.suppress(re.error):
                if not (_rx(regla["herramientas"]).search(herramienta) or (nav and _rx(regla["herramientas"]).search(nav))):
                    continue
        ms = []
        for p in regla.get("patrones") or []:
            with contextlib.suppress(re.error):
                m = _rx(p, re.IGNORECASE | re.MULTILINE).search(cuerpo)
                if m:
                    ms.append(m)
        if not ms:
            continue
        m = min(ms, key=lambda x: x.start())
        if solo_error and not ctx:
            continue
        if nivel == "ancla":  # campo estructurado anclado a su linea (Page Title:/Page URL:): vale en cualquier posicion
            ok = True
        elif nivel == "fuerte":
            ok = ctx or m.start() < primeros
        elif nivel == "desafio":
            ok = n <= int(cfg.get("umbral_desafio", 1500)) or (len(ms) >= 2 and n <= int(cfg.get("umbral_largo", 3000)))
        elif nivel == "suelto":
            ok = n <= int(cfg.get("umbral_corto", 400))
        elif nivel == "error":
            ok = ctx
        elif nivel == "estructurado":
            ok = ctx or m.start() < primeros
        elif nivel == "corto":
            ok = n <= int(cfg.get("umbral_http_corto", 1500)) or ctx
        elif nivel == "timeout":
            ok = ctx or n <= int(cfg.get("umbral_timeout", 600))
        else:
            ok = False
        if not ok:
            continue
        g1 = m.group(1) if m.lastindex else ""
        que = str(regla.get("que", "bloqueo")).replace("{g1}", g1 or "")
        # 19/12 (dependencia_falta): una regla puede traer su propia linea [ATASCO] ("linea", con {g1} = lo capturado)
        linea = str(regla.get("linea", "")).replace("{g1}", g1 or "la dependencia")
        return {"id": regla.get("id", ""), "tipo": regla.get("tipo", ""), "que": que, "herramienta": herramienta,
                "extracto": _extracto(cuerpo, m), "seguidos": int(regla.get("seguidos", 1)), "linea": linea}
    return None


# ----------------------------------------------------------------------------------------------------- transcript
def _compacta(args) -> dict:
    if not isinstance(args, dict):
        return {}
    cmd = str(args.get("CommandLine") or args.get("command") or args.get("script") or "")[:500]
    ruta = ""
    for k in CLAVES_RUTA:
        v = args.get(k)
        if isinstance(v, str) and v.strip():
            ruta = v.strip()[:300]
            break
    mcp = ""
    if args.get("ServerName") or args.get("ToolName"):
        mcp = f"{args.get('ServerName') or ''}/{args.get('ToolName') or ''}"[:120]
    return {"cmd": cmd, "ruta": ruta, "txt": json.dumps(args, ensure_ascii=False)[:600], "mcp": mcp}


def _leer_nuevo_db(transcript: str, c: dict) -> list[dict]:
    """17/12: igual que leer_nuevo pero para conversations/*.db (SQLite). c['offset'] es el siguiente step_index."""
    eventos: list[dict] = []
    todos = list(nova_transcript.eventos(transcript))
    offset = c.get("offset")
    if offset is None:  # primera vez: solo desde el ultimo mensaje del usuario
        us = [o["step_index"] for o in todos if o.get("type") == "USER_INPUT"]
        offset = us[-1] if us else 0
    ultimo = max((o.get("step_index", 0) for o in todos), default=offset - 1)
    for o in todos:
        if o.get("step_index", 0) < offset:
            continue
        t = o.get("type")
        if t == "USER_INPUT":
            c["cola"] = []
        elif t == "PLANNER_RESPONSE":
            for tc in o.get("tool_calls") or []:
                c["cola"].append({"n": str(tc.get("name") or ""), **_compacta(tc.get("args"))})
        elif t == "GENERIC":
            llamada = c["cola"].pop(0) if c.get("cola") else {"n": "?", "cmd": "", "ruta": "", "txt": ""}
            eventos.append({"herramienta": llamada.get("n", ""), "cmd": llamada.get("cmd", ""),
                            "ruta": llamada.get("ruta", ""), "txt": llamada.get("txt", ""), "mcp": llamada.get("mcp", ""),
                            "salida": str(o.get("content") or ""), "error": ""})
    c["offset"] = ultimo + 1
    c["cola"] = c.get("cola", [])[-50:]
    return eventos


def leer_nuevo(transcript: str, c: dict) -> list[dict]:
    """Eventos nuevos del transcript desde c['offset'] (actualiza offset y cola). Cada evento:
    {'herramienta','cmd','ruta','txt','salida','error'}. Solo lineas completas. Nunca lanza."""
    eventos: list[dict] = []
    try:
        if nova_transcript.formato(transcript) in ("db", "chunks"):  # por step_index, no por bytes
            return _leer_nuevo_db(transcript, c)
        p = Path(transcript)
        size = p.stat().st_size
        offset = c.get("offset")
        with p.open("rb") as f:
            if offset is None:  # primera vez en esta conversacion: solo desde el ultimo mensaje del usuario
                data = f.read(size)
                ms = list(re.finditer(rb'"type"\s*:\s*"USER_INPUT"', data))
                offset = (data.rfind(b"\n", 0, ms[-1].start()) + 1) if ms else max(0, size - 200_000)
                if not ms and es_subagente(transcript) and _conf_subagente():
                    offset = 0  # 22/12: un subagente no tiene USER_INPUT: su primera lectura es desde el principio
            if offset > size:
                offset, c["cola"] = 0, []
            f.seek(offset)
            chunk = f.read(MAX_LECTURA)
        fin = chunk.rfind(b"\n")
        if fin < 0:
            c["offset"] = offset
            return eventos
        c["offset"] = offset + fin + 1
        for linea in chunk[:fin + 1].decode("utf-8", errors="replace").splitlines():
            try:
                o = json.loads(linea)
            except ValueError:
                continue
            t = o.get("type")
            if t == "USER_INPUT":
                c["cola"] = []
            elif t == "PLANNER_RESPONSE":
                for tc in o.get("tool_calls") or []:
                    c["cola"].append({"n": str(tc.get("name") or ""), **_compacta(tc.get("args"))})
            elif t == "GENERIC":
                llamada = c["cola"].pop(0) if c.get("cola") else {"n": "?", "cmd": "", "ruta": "", "txt": ""}
                eventos.append({"herramienta": llamada.get("n", ""), "cmd": llamada.get("cmd", ""),
                                "ruta": llamada.get("ruta", ""), "txt": llamada.get("txt", ""), "mcp": llamada.get("mcp", ""),
                                "salida": str(o.get("content") or ""), "error": str(o.get("error") or "")})
        c["cola"] = c["cola"][-50:]
    except Exception:
        pass
    return eventos


def _clave_url(u: str) -> str:
    """Parte estable de una URL de video para reconocerla dentro de un comando (id de YouTube o host+ruta)."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/|embed/)([\w-]{6,})", u)
    if m:
        return m.group(1).lower()
    u = re.sub(r"(?i)^https?://(?:www\.)?", "", u.strip())
    return u.split("?")[0].rstrip("/").lower()


def _norm_ruta(r: str) -> str:
    return str(r).strip().strip('"').replace("/", "\\").lower()


def _misma_ruta(a: str, b: str) -> bool:
    """Misma ruta normalizada; o una de las dos es solo un nombre de archivo (el usuario dijo 'lee LEEME.txt de esta
    carpeta') y la otra acaba en ese nombre."""
    na_, nb_ = _norm_ruta(a), _norm_ruta(b)
    if not na_ or not nb_:
        return False
    if na_ == nb_:
        return True
    if "\\" not in nb_ and ":" not in nb_:
        return na_.endswith("\\" + nb_)
    if "\\" not in na_ and ":" not in na_:
        return nb_.endswith("\\" + na_)
    return False


def es_bloqueante(p: dict | None, cfg: dict | None = None) -> bool:
    """13/12 (T-91 afinado, el usuario): un atasco BLOQUEANTE (anti-bot, captcha, sandbox, permiso, paso 'primero' que falla,
    puente, la web que pidio el usuario) frena escrituras y exige pedir OK en el Stop. Uno ACCESORIO (403/404/timeout de un
    recurso de apoyo: una foto de stock, una web de consulta) solo avisa: Nova lo sustituye o lo salta y lo dice al cerrar."""
    if not p:
        return False
    cfg = cfg or cargar_config()
    tipos = cfg.get("tipos_bloqueantes")
    return True if tipos is None else str(p.get("tipo") or "") in tipos


def _poner_atasco(c: dict, que: str, herramienta: str, extracto: str, log, tipo: str = "", linea: str = "") -> None:
    if c.get("pendiente"):
        return  # el primero manda; los siguientes no lo pisan
    c["pendiente"] = {"que": que[:160], "herramienta": herramienta, "extracto": extracto[:200], "hora": time.time(),
                      "tipo": tipo, "lineas": 0}
    if linea:  # linea propia de la regla (dependencia_falta); si no, la plantilla general de atascos.json
        c["pendiente"]["linea"] = linea[:700]
    log({"evento": "PreInvocation", "decision": "atasco_detectado", "tipo": tipo, "herramienta": herramienta,
         "que": que[:120]})


RE_SETLOC = re.compile(r"(?ms)^[ \t]*Set-Location[ \t]*:.*?(?:\n[ \t]*\n|\Z)")


def denegacion_sandbox(cuerpo: str, cfg: dict | None = None) -> str:
    """Extracto de una denegacion de permiso en la salida (regla 'permiso') que NO viene solo de Set-Location (ruido
    habitual del sandbox: 'Set-Location : Acceso denegado' con todo su bloque de error), o ''."""
    cfg = cfg or cargar_config()
    texto = RE_SETLOC.sub("\n", (cuerpo or "").replace("\r", ""))
    for regla in cfg.get("reglas") or []:
        if regla.get("id") != "permiso":
            continue
        for p in regla.get("patrones") or []:
            with contextlib.suppress(re.error):
                m = _rx(p, re.IGNORECASE | re.MULTILINE).search(texto)
                if m:
                    return _extracto(texto, m)
    return ""


RE_SNAPSHOT = re.compile(r"\[Snapshot\]\(([^)\r\n]+?\.ya?ml)\)", re.IGNORECASE)
MAX_SNAPSHOT = 50_000


def _nav_efectivo(ev: dict) -> str:
    """Nombre de herramienta de navegador de un evento ('browser_navigate'...) o ''. call_mcp_tool cuenta cuando su
    ServerName es playwright o su ToolName empieza por browser_ (llega en ev['mcp'] como 'Server/Tool')."""
    h = ev.get("herramienta") or ""
    if re.match(r"(?i)^(browser_|read_browser_page$|webview_browser$)", h):
        return h
    if h == "call_mcp_tool":
        srv, _, tool = str(ev.get("mcp") or "").partition("/")
        if re.search(r"(?i)playwright", srv) or tool.lower().startswith("browser_"):
            return tool or "browser_mcp"
    return ""


def _dirs_trabajo(ws) -> list[Path]:
    out: list[Path] = []
    for w in ws or []:
        t = nova_sistema.de_uri(w)
        if t:
            out.append(Path(t))
    return out


def _leer_snapshot(salida: str, ws) -> str:
    """Texto del snapshot .yml al que remite la salida de una herramienta de navegador ('[Snapshot](ruta.yml)'), o ''.
    Ruta relativa resuelta contra las carpetas de trabajo y el cwd; max 50 KB; solo si existe. Nunca lanza."""
    try:
        m = RE_SNAPSHOT.search(salida or "")
        if not m:
            return ""
        rel = m.group(1).strip().strip('"')
        rel = rel if os.name == "nt" else rel.replace("\\", "/")
        cands = [Path(rel)] if Path(rel).is_absolute() else [d / rel for d in _dirs_trabajo(ws)] + [Path.cwd() / rel, Path.home() / ".gemini" / rel]  # el MCP de Playwright escribe donde arranca (.gemini)
        for p in cands:
            if p.is_file():
                with p.open("rb") as f:
                    return f.read(MAX_SNAPSHOT).decode("utf-8", errors="replace")
    except Exception:
        pass
    return ""


RE_URL = re.compile(r"https?://[^\s\"'<>)\]]+", re.IGNORECASE)


def _toca_url_pedida(c: dict, ev: dict) -> bool:
    claves = c.get("urls_msg") or []
    if not claves:
        return False
    zona = " ".join([ev.get("cmd") or "", ev.get("txt") or "", (ev.get("salida") or "")[:600]]).lower()
    return any(k and k in zona for k in claves)


def _procesar(c: dict, eventos: list[dict], cfg: dict, log, ws=None) -> None:
    for ev in eventos:
        texto = ev["salida"] + ("\n" + ev["error"] if ev["error"] else "")
        nav = _nav_efectivo(ev)
        det = detectar_en_salida(texto, ev["herramienta"], ev["cmd"], cfg, nav)
        if not det and nav:
            snap = _leer_snapshot(ev["salida"], ws)
            if snap:
                det = detectar_en_salida(snap, ev["herramienta"], ev["cmd"], cfg, nav)
        cuerpo = _cuerpo(texto)
        m_exit = RE_EXIT.search(cuerpo)
        salida_mal = bool(ev["error"]) or (m_exit is not None and m_exit.group(1) not in ("0",))
        # sandbox de agy: un run_command que falla con una denegacion de permiso real (no solo Set-Location) deja anotado
        # que el sandbox lo ha denegado; no es atasco por si solo, pero frena el BypassSandbox (deny_bypass)
        if ev["herramienta"] == "run_command" and salida_mal \
                and not any(_rx(p).search(cuerpo) for p in cfg.get("ignorar_si") or []):
            extracto = denegacion_sandbox(cuerpo, cfg)
            if extracto:
                c["sandbox_denegado"] = {"cmd": (ev["cmd"] or "")[:300], "extracto": extracto[:200], "hora": time.time()}
                log({"evento": "PreInvocation", "decision": "sandbox_denegado", "cmd": (ev["cmd"] or "")[:80]})
        # paso "primero" de video: destilar.py / yt-dlp sobre esa URL
        es_cmd_video = ev["herramienta"] == "run_command" and re.search(cfg.get("comando_primero", "(?!x)x"), ev["cmd"] or "")
        for pr in c.get("primero") or []:
            if pr.get("cumplido"):
                continue
            if pr["tipo"] == "video" and es_cmd_video:
                clave = _clave_url(pr["url"]) if pr.get("url") else ""
                if clave and clave not in (ev["cmd"] or "").lower():
                    continue
                fallo_conocido = bool(det and det["seguidos"] <= 1)
                if fallo_conocido or salida_mal:
                    if fallo_conocido:  # el paso que pidio el usuario PRIMERO ha fallado: siempre bloqueante
                        _poner_atasco(c, det["que"] + " (en el paso previo que pidio el usuario)", ev["herramienta"],
                                      det["extracto"], log, "primero_fallido")
                    else:  # fallo sin patron conocido (el conocido lo pone mas abajo)
                        _poner_atasco(c, "el paso previo (ver el video con destilar.py/yt-dlp) ha fallado: "
                                      + (cuerpo.splitlines()[-1][:100] if cuerpo else "sin salida"),
                                      ev["herramienta"], cuerpo[-200:], log, "primero_fallido")
                else:
                    pr["cumplido"] = True
                    log({"evento": "PreInvocation", "decision": "primero_cumplido", "tipo": "video"})
            elif pr["tipo"] == "archivo" and re.search(r"(?i)read|view|open_file|cat_file", ev["herramienta"]) \
                    and _misma_ruta(ev["ruta"], pr.get("ruta", "")):
                lectura_ok = cuerpo.startswith("Showing lines")  # formato real de un read_file/view_file que salio bien
                if ev["error"].strip() or (not lectura_ok and _rx(cfg.get("primero_archivo_fallo", "(?!x)x")).search(cuerpo[:300])):
                    pr["fallido"] = True
                    _poner_atasco(c, f"el paso previo (leer {pr.get('ruta', '')[:80]}) ha fallado: el archivo no existe "
                                  "o no se pudo leer", ev["herramienta"], cuerpo[:200], log, "primero_fallido")
                else:
                    pr["cumplido"] = True
                    log({"evento": "PreInvocation", "decision": "primero_cumplido", "tipo": "archivo"})
        # reglas con "seguidos" > 1 (timeout, permiso): N salidas seguidas de la misma regla = atasco; cualquier otra
        # salida de una herramienta vigilada reinicia la cuenta
        if det and det["seguidos"] > 1:
            cont = c.get("contador") or {}
            n = int(cont.get("n", 0)) + 1 if cont.get("id") == det["id"] else 1
            c["contador"] = {"id": det["id"], "n": n}
            if n >= det["seguidos"]:
                _poner_atasco(c, f"{det['que']} ({n} seguidos) en {ev['herramienta'] or 'una herramienta'}",
                              ev["herramienta"], det["extracto"], log, det["tipo"])
            continue
        if det:
            tipo = det["tipo"]
            if not es_bloqueante({"tipo": tipo}, cfg) and _toca_url_pedida(c, ev):
                tipo = "web_pedida"  # el 403/404 es de la web que pidio el usuario, no de un recurso de apoyo
            _poner_atasco(c, det["que"], ev["herramienta"], det["extracto"], log, tipo, det.get("linea", ""))
            continue
        if not re.search(cfg.get("herramientas_ignoradas", "(?!x)x"), ev["herramienta"] or "", re.IGNORECASE):
            c["contador"] = {}


def linea_atasco(c: dict, cfg: dict | None = None) -> str:
    cfg = cfg or cargar_config()
    p = c.get("pendiente")
    if not p:
        return ""
    if p.get("linea") and int(p.get("lineas", 0)) == 0:
        p["lineas"] = 1
        return str(p["linea"])
    if not es_bloqueante(p, cfg) and cfg.get("linea_atasco_accesorio"):
        plantilla = cfg["linea_atasco_accesorio"] if int(p.get("lineas", 0)) == 0 else cfg.get("linea_atasco_accesorio_corta", cfg["linea_atasco_corta"])
    else:
        plantilla = cfg["linea_atasco"] if int(p.get("lineas", 0)) == 0 else cfg["linea_atasco_corta"]
    p["lineas"] = int(p.get("lineas", 0)) + 1
    return plantilla.replace("{que}", p["que"])


# ----------------------------------------------------------------------------------------------------- API del hook
def nuevo_mensaje(conv: str, transcript: str = "", primero: list[dict] | None = None, log=_noop, mensaje: str = "") -> None:
    """Mensaje nuevo del usuario: limpia el atasco anterior (no bloquear para siempre), se salta lo viejo del transcript y
    registra los pasos 'primero' del mensaje (nova_intenciones.detectar(...)['primero'])."""
    if not conv:
        return
    # 22/12 (Claude): en un SUBAGENTE, el mensaje del padre abre invocationNum 0 pero NO es el usuario: no limpia la denegacion
    # del sandbox ni salta lo que falte por leer del transcript (antes el hijo repetia con BypassSandbox y pasaba).
    if es_subagente(transcript) and _conf_subagente():
        return
    est = _leer()
    c = _conv(est, conv)
    c["pendiente"], c["contador"], c["cola"], c["sandbox_denegado"] = None, {}, [], None
    c["primero"] = [{**p, "cumplido": False} for p in (primero or [])]
    c["urls_msg"] = [k for k in (_clave_url(u) for u in RE_URL.findall(mensaje or "")) if k][:10]
    c["hora"] = time.time()
    try:
        if transcript and nova_transcript.formato(transcript) in ("db", "chunks"):
            c["offset"] = nova_transcript.ultimo_step(transcript) + 1
        else:
            c["offset"] = Path(transcript).stat().st_size if transcript and Path(transcript).exists() else None
    except OSError:
        c["offset"] = None
    _guardar(est)
    if primero:
        log({"evento": "PreInvocation", "conv": conv[:8], "decision": "primero_marcado",
             "pasos": [p.get("tipo") for p in primero]})


def _conf_subagente() -> bool:
    try:
        return json.loads((AQUI / "nova_hooks_config.json").read_text(encoding="utf-8")).get("atascos_subagente", True) is not False
    except (OSError, ValueError):
        return True


def es_subagente(transcript: str) -> bool:
    """nova_autonomia.es_subagente (jsonl); en conversations/*.db o trozos se miran los eventos. Ante la duda, False."""
    try:
        if not transcript or not Path(transcript).exists():
            return False
        if nova_transcript.formato(transcript) in ("db", "chunks"):
            tipos = [o.get("type") for o in nova_transcript.eventos(transcript)]
            return bool(tipos) and "USER_INPUT" not in tipos
        import nova_autonomia

        return nova_autonomia.es_subagente(transcript)
    except Exception:
        return False


def pre_linea(datos: dict, log=_noop) -> str:
    """En cada pre(): lee lo nuevo del transcript, detecta bloqueos y devuelve la linea [ATASCO] (o '')."""
    conv = str(datos.get("conversationId") or "")
    if not conv:
        return ""
    cfg = cargar_config()
    if not cfg:
        return ""
    est = _leer()
    c = _conv(est, conv)
    tp = str(datos.get("transcriptPath") or "")
    if tp and Path(tp).exists():
        eventos = leer_nuevo(tp, c)
        if eventos:
            _procesar(c, eventos, cfg, log, datos.get("workspacePaths"))
    linea = linea_atasco(c, cfg)
    _guardar(est)
    return linea


def _ruta_de(args: dict) -> str:
    for k in CLAVES_RUTA:
        v = args.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def registrar_herramienta(conv: str, nombre: str, args: dict) -> bool:
    """PreToolUse: view_file/read_file del archivo que era un paso 'primero' lo marca como INTENTADO. Cumplido solo lo
    marca _procesar cuando el transcript enseña que el read salio bien (E09: el archivo no existia)."""
    if not conv or not re.search(r"(?i)read|view|open_file|cat_file", nombre or ""):
        return False
    est = _leer()
    c = est.get(conv)
    if not isinstance(c, dict) or not c.get("primero"):
        return False
    ruta = _ruta_de(args)
    hecho = False
    for pr in c["primero"]:
        if pr.get("tipo") == "archivo" and not pr.get("cumplido") and ruta and _misma_ruta(ruta, pr.get("ruta", "")):
            pr["intentado"] = True
            hecho = True
    if hecho:
        _guardar(est)
    return hecho


def _es_solo_lectura(comando: str, cfg: dict) -> bool:
    """Todos los tramos (separados por ; && o salto de linea) son de solo lectura y no hay escritura ni redireccion."""
    if _rx(cfg.get("bypass_escritura", "(?!x)x")).search(comando):
        return False
    tramos = [t for t in re.split(r";|&&|\r?\n", comando) if t.strip()]
    ro = _rx(cfg.get("comandos_solo_lectura", "(?!x)x"))
    return bool(tramos) and all(ro.search(t) for t in tramos)


def _es_bypass(args: dict) -> bool:
    v = (args or {}).get("BypassSandbox")
    return v is True or str(v).strip().lower() == "true"


def _cmd_corto(cmd: str) -> str:
    """Comando en una pieza corta para el aviso: sin comillas ni carpetas ('& $env:NOVA_PYTHON revisar.py proyecto')."""
    t = re.sub(r'"[^"]*[\\/]([^"\\/]+)"', r"\1", cmd or "")
    t = re.sub(r"\s+", " ", t).strip()
    return "`" + (t[:70] if t else "el comando") + "`"


def deny_bypass(conv: str, nombre: str, args: dict, transcript: str = "") -> str:
    """PreToolUse: run_command con BypassSandbox=true tras una denegacion del sandbox en este turno = Nova se salta el
    sandbox por su cuenta. Devuelve el motivo de denegacion y pone el atasco 'sandbox'. '' = permitir (sin denegacion
    previa, o comando de solo lectura). El siguiente mensaje del usuario limpia el estado (nuevo_mensaje)."""
    if not conv or nombre != "run_command" or not _es_bypass(args):
        return ""
    cfg = cargar_config()
    if not cfg:
        return ""
    est = _leer()
    c = _conv(est, conv)
    if transcript and Path(transcript).exists():
        eventos = leer_nuevo(transcript, c)
        if eventos:
            _procesar(c, eventos, cfg, _noop)
            _guardar(est)
    sd = c.get("sandbox_denegado")
    if not sd and es_subagente(transcript) and _conf_subagente():
        # 22/12: a un subagente nadie le autoriza el bypass (el padre no es el usuario), aunque el no viera la denegacion
        sd = {"cmd": "", "extracto": "BypassSandbox en un subagente"}
    if not sd:
        return ""
    comando = str((args or {}).get("CommandLine") or (args or {}).get("command") or "")
    if comando and _es_solo_lectura(comando, cfg):
        return ""
    corto = _cmd_corto(comando or sd.get("cmd") or "")
    _poner_atasco(c, f"el sandbox ha denegado {corto}; pregunta al usuario antes de usar BypassSandbox", nombre,
                  sd.get("extracto", ""), _noop, "sandbox")
    _guardar(est)
    return cfg["deny_bypass"].replace("{cmd}", corto)


def _es_entregable(nombre: str, args: dict, cfg: dict) -> tuple[str, str]:
    """('ruta'|'cmd', destino) del entregable que se va a escribir, o ('', '')."""
    ent = cfg.get("entregables") or {}
    comando = str(args.get("CommandLine") or args.get("command") or "")
    if comando and any(_rx(p).search(comando) for p in ent.get("comandos") or []):
        return "cmd", comando[:120]
    if not re.search(ent.get("herramientas_escritura", "(?!x)x"), nombre or ""):
        return "", ""
    ruta = _ruta_de(args)
    if not ruta or any(_rx(p).search(ruta) for p in ent.get("rutas_excluidas") or []):
        return "", ""
    suf = Path(ruta.strip('"')).suffix.lower()
    if suf in [e.lower() for e in ent.get("extensiones") or []]:
        return "ruta", ruta
    if suf == ".md" and _rx(ent.get("md_nombre", "(?!x)x")).search(Path(ruta).stem):
        return "ruta", ruta
    return "", ""


def _en_carpeta(ruta: str, ws) -> bool:
    if not ws or not Path(ruta.strip('"')).is_absolute():
        return True  # sin carpeta de trabajo conocida (o ruta relativa): se aplica igual
    r = _norm_ruta(ruta)
    for w in ws:
        base = _norm_ruta(nova_sistema.de_uri(w))
        if base and (r == base or r.startswith(base.rstrip("\\") + "\\")):
            return True
    return False


def deny_entregable(conv: str, nombre: str, args: dict, workspace_paths=None) -> str:
    """PreToolUse: motivo de denegacion si hay atasco pendiente o un paso 'primero' sin cumplir y Nova va a escribir un
    ENTREGABLE en la carpeta de trabajo. '' = permitir."""
    if not conv:
        return ""
    cfg = cargar_config()
    est = _leer()
    c = est.get(conv)
    if not isinstance(c, dict):
        return ""
    pend = c.get("pendiente")
    if pend and not es_bloqueante(pend, cfg):
        pend = None  # recurso accesorio (403 de una foto de stock...): no frena escrituras, solo avisa
    if pend and str(pend.get("tipo") or "") in (cfg.get("tipos_sin_freno_escritura") or []):
        pend = None  # 19/12: falta una dependencia: obliga a pedir permiso al cerrar, pero no congela el resto del trabajo
    faltan = [p for p in c.get("primero") or [] if not p.get("cumplido")]
    if not pend and not faltan:
        return ""
    clase, destino = _es_entregable(nombre, args or {}, cfg)
    if not clase and pend and cfg.get("atasco_frena_toda_escritura"):
        # E11: con un atasco PENDIENTE se frena CUALQUIER escritura (css, js, py...) fuera de las rutas excluidas
        ent = cfg.get("entregables") or {}
        ruta = _ruta_de(args or {})
        if ruta and re.search(ent.get("herramientas_escritura", "(?!x)x"), nombre or "") \
                and not any(_rx(p).search(ruta) for p in ent.get("rutas_excluidas") or []):
            clase, destino = "ruta", ruta
    if not clase or (clase == "ruta" and not _en_carpeta(destino, workspace_paths)):
        return ""
    if pend:
        return cfg["deny_atasco"].replace("{que}", pend["que"])
    p = faltan[0]
    if p["tipo"] == "video":
        que = "ver el video " + (p.get("url") or "") + " con destilar.py (o yt-dlp) y comprobar que ha ido bien"
    else:
        que = f"leer el archivo {p.get('ruta', '')} con view_file"
    return cfg["deny_primero"].replace("{que}", que.replace("  ", " "))


def ultima_respuesta(transcript: str) -> str:
    """Texto de la ultima respuesta del modelo con contenido (lo que el usuario lee al acabar el turno)."""
    ultimo = ""
    try:
        if nova_transcript.formato(transcript) in ("db", "chunks"):
            for o in nova_transcript.eventos(transcript):
                if o.get("type") == "PLANNER_RESPONSE" and o.get("content"):
                    ultimo = str(o["content"])
            return ultimo
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if '"PLANNER_RESPONSE"' not in linea:
                    continue
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                if o.get("type") == "PLANNER_RESPONSE" and o.get("content"):
                    ultimo = str(o["content"])
    except (OSError, nova_transcript.TranscriptIlegible):
        pass
    return ultimo


def _rx_alguno(pats, texto: str) -> bool:
    for p in pats or []:
        with contextlib.suppress(re.error):
            if _rx(p).search(texto or ""):
                return True
    return False


def cerrar_en_stop(datos: dict, log=_noop) -> dict:
    """Stop: si hay atasco pendiente y la ultima respuesta lo menciona, se limpia ('atasco_avisado'). Si no, queda
    'atasco_sin_avisar' en la telemetria (y se limpia con el siguiente mensaje del usuario). Devuelve {} o, solo si
    'forzar_aviso_en_stop' esta activo en atascos.json, un 'continue' una vez por mensaje."""
    conv = str(datos.get("conversationId") or "")
    if not conv:
        return {}
    cfg = cargar_config()
    est = _leer()
    c = est.get(conv)
    if not isinstance(c, dict) or not c.get("pendiente"):
        return {}
    tp = str(datos.get("transcriptPath") or "")
    texto = ultima_respuesta(tp) if tp and Path(tp).exists() else ""
    p = c["pendiente"]
    menciona = len(texto) > 40 and any(_rx(m).search(texto) for m in cfg.get("menciones") or [])
    pide = _rx_alguno(cfg.get("pide_ok"), texto)
    if menciona and cfg.get("pide_ok") and not pide and es_bloqueante(p, cfg):
        menciona = False  # menciona el fallo pero no le pide nada al usuario: no vale como aviso
    if menciona:
        c["pendiente"] = None
        log({"evento": "Stop", "conv": conv[:8], "decision": "atasco_avisado", "tipo": p.get("tipo")})
        _guardar(est)
        return {}
    log({"evento": "Stop", "conv": conv[:8], "decision": "atasco_sin_avisar", "tipo": p.get("tipo"),
         "que": p.get("que", "")[:120]})
    salida: dict = {}
    if cfg.get("forzar_aviso_en_stop") and not p.get("forzado"):
        p["forzado"] = True
        salida = {"decision": "continue", "reason": "[HOOK NOVA] Hubo un [ATASCO] sin resolver: " + p.get("que", "")
                  + ". Antes de terminar, d\u00edselo al usuario con el error y 1-2 alternativas, y preg\u00fantale c\u00f3mo sigue; "
                  "no des el trabajo por hecho."}
    _guardar(est)
    return salida


def hay_pendiente(conv: str) -> bool:
    c = _leer().get(conv)
    return bool(isinstance(c, dict) and (c.get("pendiente") or [p for p in c.get("primero") or [] if not p.get("cumplido")]))


if __name__ == "__main__":  # diagnostico: python nova_atascos.py "<texto de una salida>"
    import sys

    txt = " ".join(sys.argv[1:]) or sys.stdin.read()
    print(json.dumps(detectar_en_salida(txt, "run_command"), ensure_ascii=False, indent=1))
