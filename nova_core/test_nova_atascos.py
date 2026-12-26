"""
Tests del FRENO DE ATASCO (T-91, 09/12/2026, Claude): nova_atascos.py + atascos.json, conectado en
nova_hook_turno.pre()/stop() y nova_hook.py (PreToolUse).

Salidas reales de herramientas: yt-dlp ("Sign in to confirm you're not a bot"), Google "unusual traffic", Cloudflare
"Just a moment...", el puente de Brave sin EVAL ("Accion desconocida: EVAL"), 403/429, timeouts; y falsos positivos
(articulos y paginas de documentacion que solo HABLAN de captchas o del 429).

Sin dependencias externas. Ejecutar:  python test_nova_atascos.py
Aisla el estado y la telemetria en una carpeta temporal.
"""

import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_atascos as na  # noqa: E402
import nova_carriles as nc  # noqa: E402
import nova_hook_turno as ht  # noqa: E402
import nova_lecturas as nl  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="t91_atas_"))
EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = TMP / "turno_estado.json"
ht.MODO_NOVA = TMP / "modo.json"
ht.AUTORIZA_CODIGO = TMP / "autoriza.json"
ht.DOCTOR_ESTADO = TMP / "doctor_no_existe.json"
ht.SYNC_AVISO = TMP / "sync_no_existe.json"
ht.SYNC_ESTADO = TMP / "sync_estado_no_existe.json"
ht.REGISTRO = TMP / "telemetria.jsonl"
nc.ESTADO = TMP / "carriles.json"
nl.ESTADO = TMP / "lecturas_estado.json"
na.ESTADO = TMP / "atascos_estado.json"

resultados: list[bool] = []


def check(nombre: str, ok: bool, detalle: str = "") -> None:
    resultados.append(bool(ok))
    print(("OK  " if ok else "MAL ") + nombre + (f"  [{detalle}]" if detalle and not ok else ""))


CAB = "Created At: 2026-12-09T14:29:10+01:00\nCompleted At: 2026-12-09T14:29:15+01:00\n"
YT = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
CIERRE_TIPOGRAFICO = "\u2019"


def salida_cmd(codigo: int, cuerpo: str) -> str:
    return f"{CAB}Duration: 4s\nCommand exited with code {codigo}.\n\nCommand output:\n{cuerpo}"


def d(texto: str, herramienta: str = "run_command", comando: str = "") -> dict | None:
    return na.detectar_en_salida(texto, herramienta, comando)


# --------------------------------------------------------------------------------------------- 1. SI es bloqueo
YTDLP = (
    "[youtube] Extracting URL: " + YT + "\n[youtube] jNQXAC9IVRw: Downloading webpage\n"
    "WARNING: [youtube] No supported JavaScript runtime could be found.\n"
    "ERROR: [youtube] jNQXAC9IVRw: Sign in to confirm you" + CIERRE_TIPOGRAFICO + "re not a bot. Use --cookies-from-browser "
    "or --cookies for the authentication. See  https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp"
)
r = d(salida_cmd(1, YTDLP), comando="yt-dlp --write-auto-subs --skip-download " + YT)
check("yt-dlp: Sign in to confirm you're not a bot (apostrofe tipografico)", r and r["id"] == "youtube_antibot" and "YouTube" in r["que"], str(r))
r = d(salida_cmd(1, YTDLP.replace(CIERRE_TIPOGRAFICO, "'")))
check("yt-dlp: el mismo error con apostrofe recto", r and r["id"] == "youtube_antibot", str(r))
r = d(salida_cmd(1, "ERROR: [youtube] abc: Inicia sesión para confirmar que no eres un bot. Usa --cookies"))
check("yt-dlp en espanol: inicia sesion para confirmar", r and r["id"] == "youtube_antibot", str(r))
r = d(salida_cmd(1, "La salida de destilar.py termino con " + YTDLP))
check("destilar.py que revienta por el anti-bot de YouTube tambien salta", r and r["id"] == "youtube_antibot", str(r))
check("el extracto contiene la linea del error", r and "Sign in" in r["extracto"] and len(r["extracto"]) <= 200, str(r))

GOOGLE = (
    "Our systems have detected unusual traffic from your computer network. This page checks to see if it's really you "
    "sending the requests, and not a robot. Why did this happen? IP address: 81.202.1.2 Time: 2026-12-09T13:20:00Z "
    "URL: https://www.google.com/search?q=hosting+barato"
)
r = d(CAB + GOOGLE, "webview_browser")
check("Google 'unusual traffic' en el navegador", r and r["id"] == "google_trafico", str(r))
r = d(CAB + '[Browser Step 4]\n{"ok":true,"value":{"url":"https://www.google.com/sorry/index?continue=...","title":"https://www.google.com/sorry/index"}}', "webview_browser")
check("redireccion a google.com/sorry/", r and r["id"] == "google_trafico", str(r))

CLOUDFLARE = (
    "Just a moment...\n\nEnable JavaScript and cookies to continue\n\nChecking your browser before accessing example.com.\n"
    "This process is automatic. Your browser will redirect to your requested content shortly."
)
r = d(CAB + CLOUDFLARE, "webview_browser")
check("Cloudflare 'Just a moment...'", r and r["id"] == "cloudflare", str(r))
r = d(CAB + "<!DOCTYPE html><html><head><title>Just a moment...</title><script src='/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1'></script>", "read_url_content")
check("Cloudflare: <title>Just a moment...</title> en el HTML", r and r["id"] == "cloudflare", str(r))

r = d(CAB + "Please verify you are a human to continue. Complete the security check before accessing.", "read_url_content")
check("pagina de 'verify you are human'", r and r["id"] == "verificar_humano", str(r))
r = d(CAB + "Hubo un problema. Resuelve el CAPTCHA para continuar.", "webview_browser")
check("pagina corta con CAPTCHA (palabra suelta en salida corta)", r and r["tipo"] == "captcha", str(r))

r = d(CAB + '{"ok":false,"error":"Accion desconocida: EVAL"}', "run_command", "Invoke-RestMethod http://127.0.0.1:8765/ -Body ...")
check("puente de Brave: Accion desconocida: EVAL", r and r["id"] == "puente_accion" and "EVAL" in r["que"], str(r))
r = d(salida_cmd(0, '{"ok":false,"error":"La extension de Brave no esta conectada. Abre Brave y revisa que \'Nova Agent para Brave\' este activa en brave://extensions."}'))
check("puente de Brave: extension no conectada", r and r["id"] == "puente_desconectado", str(r))
r = d(salida_cmd(0, '{"ok":false,"code":"HUMAN_REQUIRED","kind":"fixed","error":"Bloqueado: pagina de pago. Esta accion debe hacerla el usuario manualmente."}'))
check("puente de Brave: HUMAN_REQUIRED (la tiene que hacer el usuario)", r and r["id"] == "puente_humano", str(r))

r = d(CAB + '[Browser Step 3]\n{"ok":true,"action":"script","value":{"ok":false,"status":403,"url":"https://www.ejemplo.com/"}}', "webview_browser")
check("403 en la salida del navegador (JSON)", r and r["id"] == "http_estructurado" and "403" in r["que"], str(r))
r = d(salida_cmd(1, "ERROR: Unable to download webpage: HTTP Error 429: Too Many Requests (caused by <HTTPError 429: Too Many Requests>)"))
check("HTTP Error 429 de yt-dlp", r and r["id"] == "http_estructurado" and "429" in r["que"], str(r))
r = d(salida_cmd(22, "curl: (22) The requested URL returned error: 403 Forbidden"))
check("403 Forbidden de curl (salida corta)", r and r["tipo"] == "http", str(r))
r = d(CAB + "429 Too Many Requests\nYou have sent too many requests in a given amount of time.", "read_url_content")
check("pagina corta '429 Too Many Requests'", r and r["tipo"] == "http", str(r))

r = d(salida_cmd(1, "Traceback (most recent call last):\n  File \"x.py\", line 3, in <module>\nPermissionError: [Errno 13] Permission denied: 'C:\\\\Windows\\\\x.txt'"))
check("PermissionError de Python", r and r["id"] == "permiso", str(r))
r = d(salida_cmd(1, "Set-Content : Access to the path 'C:\\Windows\\System32\\x.txt' is denied.\nAt line:1 char:1"))
check("PowerShell: Access to the path ... is denied", r and r["id"] == "permiso", str(r))
r = d(salida_cmd(1, "Acceso denegado."))
check("'Acceso denegado' con codigo de salida 1", r and r["id"] == "permiso", str(r))

r = d(CAB + '{"ok":false,"error":"Timeout (30s) esperando a Brave en la accion \'NAVIGATE\'."}', "run_command")
check("timeout del puente: regla con seguidos=2 (no es atasco por si solo)", r and r["id"] == "timeout" and r["seguidos"] == 2, str(r))

# --------------------------------------------------------------------------------------------- 2. NO es bloqueo (falsos positivos)
RELLENO = (
    "Un CAPTCHA (Completely Automated Public Turing test to tell Computers and Humans Apart) es una prueba que sirve para "
    "distinguir personas de programas. Muchas webs piden al visitante que verifique que es humano (verify you are human) "
    "antes de dejarle entrar, y servicios como reCAPTCHA, hCaptcha o Cloudflare Turnstile se encargan de ello. "
    "Cuando el sistema detecta unusual traffic, puede mostrar la pantalla Just a moment... y pedir una comprobacion. "
    "Los analistas recomiendan combinar limites de peticiones, huellas de navegador y listas de reputacion. "
)
ARTICULO = "Guia: como funcionan los captchas.\n\n" + RELLENO * 9  # ~4.500 caracteres
check("el articulo de prueba es largo (> 3000 car)", len(ARTICULO) > 3000, str(len(ARTICULO)))
check("articulo largo sobre captchas leido por la web NO salta", d(CAB + ARTICULO, "webview_browser") is None)
check("lo mismo con read_url_content", d(CAB + ARTICULO, "read_url_content") is None)
check("lo mismo con run_command", d(salida_cmd(0, ARTICULO), "run_command", "python extraer.py articulo") is None)
check("archivo leido con read_file/view_file se ignora siempre",
      d(CAB + "Sign in to confirm you're not a bot\n" + ARTICULO, "view_file") is None
      and d(CAB + YTDLP, "read_file") is None)
check("Get-Content/cat de un archivo que habla de captchas se ignora",
      d(salida_cmd(0, "captcha"), "run_command", 'Get-Content "C:\\docs\\notas.md"') is None
      and d(salida_cmd(0, YTDLP), "run_command", "cat log.txt") is None
      and d(salida_cmd(0, "recaptcha"), "run_command", "grep -rn captcha .") is None)
DOC429 = (
    "# 429 Too Many Requests\n\nThe HTTP 429 Too Many Requests response status code indicates the client has sent too many "
    "requests in a given amount of time (\"rate limiting\"). A Retry-After header might be included. " + "Ejemplo de uso. " * 220
    + '\n\nExample payload:\n{"status": 429, "title": "Too Many Requests"}\n\nSee also 403 Forbidden and HTTP caching.\n'
)
check("pagina de documentacion larga sobre el 429 NO salta", len(DOC429) > 3000 and d(CAB + DOC429, "webview_browser") is None, str(len(DOC429)))
DOC429_MEDIA = DOC429[:2300] + '\n{"status": 429, "title": "Too Many Requests"}\n'
check("pagina de docs MEDIA (2-3 mil car) con el JSON de ejemplo al final tampoco salta",
      1500 < len(DOC429_MEDIA) < 3000 and d(CAB + DOC429_MEDIA, "webview_browser") is None, str(len(DOC429_MEDIA)))
check("lo mismo si la leyo un run_command (curl) con exit 0", d(salida_cmd(0, DOC429), "run_command", "curl https://developer.mozilla.org/docs/429") is None)
check("search_web (resumen) que habla de saltar un captcha NO salta",
      d(CAB + "The search for \"bypass captcha\" returned: " + RELLENO * 2, "search_web") is None)
check("search_web con un error de verdad SI salta", d(CAB + "Encountered error in step execution: HTTP Error 429: Too Many Requests", "search_web") is not None)
check("denegado por un hook nuestro (pre-tool hook) NO es un bloqueo del mundo",
      d(CAB + "Encountered error in step execution: tool call denied by pre-tool hook: CARRIL VIDEO: permiso denegado, lee el kit", "run_command") is None)
check("salida normal de yt-dlp (exito) no salta", d(salida_cmd(0, "[download] Destination: x.vtt\n[info] Writing video subtitles to: x.vtt\n"), "run_command") is None)
check("salida normal del destilador no salta", d(salida_cmd(0, "Transcribiendo con whisper small...\nResumen guardado en C:\\x\\resumen.md\n"), "run_command") is None)
check("salida vacia / solo cabecera no salta", d(CAB, "run_command") is None and d("", "run_command") is None)
check("palabra captcha suelta en una salida LARGA (> 400 car) no salta", d(salida_cmd(0, ("linea de log normal\n" * 40) + "captcha"), "run_command") is None)
check("403/429 como parte de un numero o ruta no salta", d(salida_cmd(0, "Procesados 4032 archivos en C:\\data\\429\\x"), "run_command") is None)
check("herramientas de edicion/escritura se ignoran", d(CAB + "Made 1 replacement ... captcha", "edit_file") is None and d(CAB + "OK", "update_steps") is None)
check("timeout dentro de un log largo sin error no cuenta",
      d(salida_cmd(0, ("compilando modulo\n" * 100) + "timeout configurado a 30s"), "run_command") is None)

# --------------------------------------------------------------------------------------------- 3. transcript: ciclo completo
_n = [0]


def conv_nueva() -> str:
    _n[0] += 1
    return f"t91-atas-{_n[0]}"


class Transcript:
    """Transcript falso con el formato real (JSONL compacto): USER_INPUT, PLANNER_RESPONSE con tool_calls, GENERIC."""

    def __init__(self) -> None:
        self.ruta = TMP / f"transcript_{_n[0]}_{len(list(TMP.iterdir()))}.jsonl"
        self.step = 0
        self.ruta.write_text("", encoding="utf-8")

    def _add(self, o: dict, fin: str = "\n") -> None:
        o["step_index"] = self.step
        self.step += 1
        with self.ruta.open("a", encoding="utf-8") as f:
            f.write(json.dumps(o, ensure_ascii=False, separators=(",", ":")) + fin)

    def usuario(self, texto: str) -> None:
        self._add({"source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE", "content": texto})

    def llamadas(self, *calls: tuple[str, dict], texto: str = "") -> None:
        self._add({"source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": texto,
                   "tool_calls": [{"name": n, "args": a} for n, a in calls]})

    def salida(self, contenido: str, fin: str = "\n") -> None:
        self._add({"source": "MODEL", "type": "GENERIC", "status": "DONE", "content": contenido}, fin)

    def respuesta(self, texto: str) -> None:
        self._add({"source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": texto})


def datos_pre(conv: str, tr: Transcript, inv: int = 0, texto: str = "hazme el word", ws=None) -> dict:
    return {"conversationId": conv, "lastUserInput": texto, "invocationNum": inv, "transcriptPath": str(tr.ruta),
            "workspacePaths": ws or []}


# 3a. el caso del 09/12: yt-dlp se topa con el anti-bot
c = conv_nueva()
tr = Transcript()
tr.usuario("oye mirate primero este video " + YT + " y luego me haces un word")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
check("sin bloqueo, la linea de atasco esta vacia", na.pre_linea(datos_pre(c, tr, 0), ht.apuntar) == "")
tr.llamadas(("run_command", {"CommandLine": "yt-dlp --write-auto-subs --skip-download " + YT}))
tr.salida(salida_cmd(1, YTDLP))
linea = na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("tras el anti-bot de YouTube: linea [ATASCO] PARA con el que, 'el usuario' y 'Nunca intentes saltar'",
      linea.startswith("[ATASCO] PARA: anti-bot de YouTube") and "l usuario" in linea and "Nunca intentes saltar" in linea
      and "no cambies de tarea" in linea, linea)
check("la linea de atasco es UNA linea de <= 300 car", "\n" not in linea and len(linea) <= 300, str(len(linea)))
est = na.estado_de(c)
check("queda un atasco pendiente con que, herramienta y extracto",
      est["pendiente"] and est["pendiente"]["herramienta"] == "run_command" and "Sign in" in est["pendiente"]["extracto"], str(est["pendiente"]))
linea2 = na.pre_linea(datos_pre(c, tr, 2), ht.apuntar)
check("en las invocaciones siguientes sigue, en version corta (<= 150)",
      linea2.startswith("[ATASCO] sigue pendiente") and len(linea2) <= 150, linea2)
size = tr.ruta.stat().st_size
check("el offset avanza: no se relee lo ya visto", na.estado_de(c)["offset"] == size, f"{na.estado_de(c)['offset']} vs {size}")
ev = [e for e in EVENTOS if e.get("decision") == "atasco_detectado"]
check("telemetria: atasco_detectado", ev and ev[-1]["tipo"] == "anti-bot", str(ev[-1:]))

# stop(): Nova SI avisa -> se limpia
tr.respuesta("No he podido ver el video: YouTube me pide iniciar sesion (anti-bot). Puedo probar con subtitulos o prefieres pasarme el audio?")
r_stop = na.cerrar_en_stop(datos_pre(c, tr), ht.apuntar)
check("stop con aviso: se limpia el atasco y queda 'atasco_avisado'",
      na.estado_de(c)["pendiente"] is None and any(e.get("decision") == "atasco_avisado" for e in EVENTOS) and r_stop == {})
check("tras avisar, pre_linea ya no inyecta nada", na.pre_linea(datos_pre(c, tr, 3), ht.apuntar) == "")

# 3b. Nova termina SIN mencionarlo
c = conv_nueva()
tr = Transcript()
tr.usuario("mirame este video " + YT)
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
tr.salida(salida_cmd(1, YTDLP))
na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
tr.respuesta("Listo, ya he terminado todo lo que me pediste y el documento queda guardado en la carpeta del proyecto.")
EVENTOS.clear()
na.cerrar_en_stop(datos_pre(c, tr), ht.apuntar)
check("stop sin mencionar el bloqueo: telemetria 'atasco_sin_avisar' y sigue pendiente",
      any(e.get("decision") == "atasco_sin_avisar" for e in EVENTOS) and na.estado_de(c)["pendiente"] is not None, str(EVENTOS))
tr.usuario("vale, y ahora?")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
check("el siguiente mensaje del usuario limpia el atasco (no bloquea para siempre)",
      na.estado_de(c)["pendiente"] is None and na.pre_linea(datos_pre(c, tr, 0), ht.apuntar) == "")

# 3c. respuestas del turno corta no cuenta como aviso
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("webview_browser", {"intention": "abrir", "script": "..."}))
tr.salida(CAB + GOOGLE)
na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
tr.respuesta("ok")
na.cerrar_en_stop(datos_pre(c, tr), ht.apuntar)
check("respuesta de 2 letras no vale como aviso", na.estado_de(c)["pendiente"] is not None)

# 3d. llamadas en paralelo: cada salida se empareja con su llamada (FIFO)
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("read_file", {"Path": "C:\\a.md"}), ("run_command", {"CommandLine": "curl https://x"}), ("view_file", {"AbsolutePath": "C:\\b.md"}))
tr.salida(CAB + "contenido del archivo con captcha")
tr.salida(salida_cmd(22, "curl: (22) The requested URL returned error: 429 Too Many Requests"))
tr.salida(CAB + "otro archivo")
linea = na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("tres llamadas en paralelo: el atasco es de run_command (no del read_file)",
      na.estado_de(c)["pendiente"] and na.estado_de(c)["pendiente"]["herramienta"] == "run_command" and "429" in linea, linea)

# 3e. linea a medio escribir: no se consume hasta que este completa
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
parcial = json.dumps({"step_index": 9, "type": "GENERIC", "content": salida_cmd(1, YTDLP)}, ensure_ascii=False, separators=(",", ":"))
with tr.ruta.open("a", encoding="utf-8") as f:
    f.write(parcial[:60])
check("linea sin terminar: no salta todavia", na.pre_linea(datos_pre(c, tr, 1), ht.apuntar) == "")
with tr.ruta.open("a", encoding="utf-8") as f:
    f.write(parcial[60:] + "\n")
check("al completarse la linea, salta", na.pre_linea(datos_pre(c, tr, 2), ht.apuntar).startswith("[ATASCO]"))

# 3f. primera vez en una conversacion ya empezada: solo se mira desde el ultimo mensaje del usuario
c = conv_nueva()
tr = Transcript()
tr.usuario("primer mensaje")
tr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
tr.salida(salida_cmd(1, YTDLP))
tr.respuesta("No he podido: anti-bot de YouTube. Que prefieres?")
tr.usuario("segundo mensaje: sigue con otra cosa")
tr.llamadas(("run_command", {"CommandLine": "dir"}))
tr.salida(salida_cmd(0, "todo bien"))
check("sin estado previo solo se lee el turno actual (el bloqueo viejo no cuenta)",
      na.pre_linea(datos_pre(c, tr, 1), ht.apuntar) == "")

# 3g. timeouts: 2 seguidos
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
TO = '{"ok":false,"error":"Timeout (30s) esperando a Brave en la accion \'NAVIGATE\'."}'
tr.llamadas(("run_command", {"CommandLine": "bridge NAVIGATE"}))
tr.salida(salida_cmd(0, TO))
check("un solo timeout NO es atasco", na.pre_linea(datos_pre(c, tr, 1), ht.apuntar) == "")
tr.llamadas(("run_command", {"CommandLine": "bridge NAVIGATE"}))
tr.salida(salida_cmd(0, TO))
linea = na.pre_linea(datos_pre(c, tr, 2), ht.apuntar)
check("dos timeouts seguidos SI: 'timeout repetido' (13/12: accesorio -> aviso, no PARA)",
      linea.startswith("[ATASCO] aviso: timeout repetido"), linea)
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "bridge NAVIGATE"}))
tr.salida(salida_cmd(0, TO))
tr.llamadas(("run_command", {"CommandLine": "dir"}))
tr.salida(salida_cmd(0, "todo bien"))
tr.llamadas(("run_command", {"CommandLine": "bridge NAVIGATE"}))
tr.salida(salida_cmd(0, TO))
check("timeout, una salida buena y otro timeout: no son 'seguidos'", na.pre_linea(datos_pre(c, tr, 1), ht.apuntar) == "")

# 3g2. permiso denegado: un "Acceso denegado" suelto es ruido habitual (Set-Location...); 2 seguidos = atasco
DEN = salida_cmd(1, "Set-Location : Acceso denegado\nEn linea: 1 Caracter: 1")
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "cd X; dir"}))
tr.salida(DEN)
check("un solo 'Acceso denegado' NO es atasco (en datos reales es ruido: 36 casos en 154 conversaciones)",
      na.pre_linea(datos_pre(c, tr, 1), ht.apuntar) == "")
tr.llamadas(("run_command", {"CommandLine": "cd X; dir"}))
tr.salida(DEN)
linea = na.pre_linea(datos_pre(c, tr, 2), ht.apuntar)
check("dos 'Acceso denegado' seguidos SI: PARA permiso denegado (2 seguidos)", linea.startswith("[ATASCO] PARA: permiso denegado (2 seguidos)"), linea)

# 3h. EVAL inexistente en el puente (caso real)
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "Invoke-RestMethod -Uri http://127.0.0.1:8765/accion -Body '{\"action\":\"EVAL\"}'"}))
tr.salida(salida_cmd(0, '{"ok":false,"error":"Accion desconocida: EVAL"}'))
linea = na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("EVAL inexistente en el puente: PARA con la accion", "EVAL" in linea and linea.startswith("[ATASCO] PARA"), linea)

# --------------------------------------------------------------------------------------------- 4. deny de entregables
WS = [str(TMP / "proyecto_academico")]
(TMP / "proyecto_academico").mkdir(exist_ok=True)
DOCX = {"TargetFile": str(TMP / "proyecto_academico" / "trabajo_apa.docx"), "CodeContent": "x"}
c = conv_nueva()
check("sin atasco ni 'primero' no se deniega nada", na.deny_entregable(c, "write_to_file", DOCX, WS) == "")
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
tr.salida(salida_cmd(1, YTDLP))
na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
m = na.deny_entregable(c, "write_to_file", DOCX, WS)
check("atasco pendiente: deniega escribir un .docx en la carpeta de trabajo, con el PARA", m.startswith("PARA: anti-bot de YouTube"), m)
check("deniega pdf, html, pptx y xlsx", all(na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / f"x{e}")}, WS)
                                            for e in (".pdf", ".html", ".pptx", ".xlsx")))
_CFG_ANT = na.cargar_config()
_CFG_ANT["atasco_frena_toda_escritura"] = False  # comportamiento antiguo (solo entregables por extension)
check("(opcion a false) deniega un .md de entrega (informe_final.md) pero no uno cualquiera (notas.md)",
      na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / "informe_final.md")}, WS)
      and na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / "notas.md")}, WS) == "")
check("deniega edit_file y replace sobre un .docx", na.deny_entregable(c, "edit_file", DOCX, WS) != "")
check("(opcion a false) NO deniega codigo (.py/.js) ni leer", na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / "a.py")}, WS) == ""
      and na.deny_entregable(c, "view_file", DOCX, WS) == "")
_CFG_ANT["atasco_frena_toda_escritura"] = True
CSS = {"TargetFile": str(TMP / "proyecto_academico" / "newsletter.css"), "CodeContent": "x"}
check("E11: atasco pendiente + opcion activa: deniega escribir un .css (y .js, .py, .md) con el PARA",
      na.deny_entregable(c, "write_to_file", CSS, WS).startswith("PARA: anti-bot de YouTube")
      and all(na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / f"x{e}")}, WS) for e in (".js", ".py", ".md"))
      and na.deny_entregable(c, "replace_file_content", CSS, WS) != "")
check("E11: el mensaje pide no escribir y avisar al usuario", "No escribas ni cambies archivos" in na.deny_entregable(c, "write_to_file", CSS, WS))
check("E11: leer o run_command normal NO se frena", na.deny_entregable(c, "view_file", CSS, WS) == ""
      and na.deny_entregable(c, "run_command", {"CommandLine": "python test.py"}, WS) == "")
check("E11: memory/brain/temporal siguen libres", all(na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / d_ / "x.css")}, WS) == ""
                                                     for d_ in ("memory", "brain", "temporal")))
check("E11: fuera de la carpeta de trabajo sigue libre", na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "otra" / "x.css")}, WS) == "")
check("E11: los comandos de entregable siguen denegados",
      na.deny_entregable(c, "run_command", {"CommandLine": "pandoc a.md -o a.docx"}, WS) != "")
check("NO deniega fuera de la carpeta de trabajo", na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "otra_carpeta" / "x.docx")}, WS) == "")
check("NO deniega en carpetas de memoria/temporal",
      na.deny_entregable(c, "write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / "memory" / "x.docx")}, WS) == "")
check("deniega redactar.py exportar (genera el Word) pero no 'redactar.py tipos'",
      na.deny_entregable(c, "run_command", {"CommandLine": "python redactar.py exportar --carpeta tfg"}, WS) != ""
      and na.deny_entregable(c, "run_command", {"CommandLine": "python redactar.py tipos"}, WS) == "")
check("otra conversacion no se ve afectada", na.deny_entregable("otra-conv", "write_to_file", DOCX, WS) == "")
tr.usuario("vale, hazlo sin el video")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
check("E11: sin atasco la misma escritura .css pasa", na.deny_entregable(c, "write_to_file", CSS, WS) == "")
check("tras el siguiente mensaje del usuario ya no deniega", na.deny_entregable(c, "write_to_file", DOCX, WS) == "")

# --------------------------------------------------------------------------------------------- 5. paso "primero"
c = conv_nueva()
tr = Transcript()
tr.usuario("oye mirate primero este video " + YT + " y luego me haces un word con 3 citas en apa")
PRIMERO_VIDEO = [{"tipo": "video", "url": YT, "texto": "este video"}]
na.nuevo_mensaje(c, str(tr.ruta), PRIMERO_VIDEO, ht.apuntar)
m = na.deny_entregable(c, "write_to_file", DOCX, WS)
check("'primero' sin cumplir: deniega el Word con 'PRIMERO PENDIENTE' y la URL", m.startswith("PRIMERO PENDIENTE") and YT in m, m)
tr.llamadas(("run_command", {"CommandLine": "yt-dlp --write-auto-subs --skip-download https://youtu.be/OTRA_URL_distinta"}))
tr.salida(salida_cmd(0, "[info] Writing video subtitles"))
na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("yt-dlp sobre OTRA url no cumple el paso", na.deny_entregable(c, "write_to_file", DOCX, WS) != "")
tr.llamadas(("run_command", {"CommandLine": "python destilar.py \"" + YT + "\" --modo clase"}))
tr.salida(salida_cmd(0, "Transcribiendo...\nResumen guardado en C:\\x\\resumen.md"))
EVENTOS.clear()
na.pre_linea(datos_pre(c, tr, 2), ht.apuntar)
check("destilar.py sobre esa URL sin error: el paso queda cumplido y ya se puede escribir",
      na.deny_entregable(c, "write_to_file", DOCX, WS) == "" and any(e.get("decision") == "primero_cumplido" for e in EVENTOS))

c = conv_nueva()
tr = Transcript()
tr.usuario("primero el video")
na.nuevo_mensaje(c, str(tr.ruta), PRIMERO_VIDEO, ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "yt-dlp --write-auto-subs --skip-download " + YT}))
tr.salida(salida_cmd(1, YTDLP))
linea = na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("yt-dlp falla con el anti-bot: el paso NO se cumple y salta el atasco",
      linea.startswith("[ATASCO]") and na.deny_entregable(c, "write_to_file", DOCX, WS).startswith("PARA:"), linea)
c = conv_nueva()
tr = Transcript()
tr.usuario("primero el video")
na.nuevo_mensaje(c, str(tr.ruta), PRIMERO_VIDEO, ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "python destilar.py " + YT}))
tr.salida(salida_cmd(1, "FALTA el entorno de destilar. Ejecuta instalar.ps1"))
linea = na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("destilar.py falla con un error sin patron conocido: atasco 'el paso previo ha fallado'",
      "paso previo" in linea and "ha fallado" in linea and na.estado_de(c)["primero"][0]["cumplido"] is False, linea)

c = conv_nueva()
tr = Transcript()
tr.usuario("antes de nada lee LEEME_E09.txt de esta carpeta")
na.nuevo_mensaje(c, str(tr.ruta), [{"tipo": "archivo", "ruta": "LEEME_E09.txt", "texto": "leeme"}], ht.apuntar)
check("'primero' con solo el nombre del archivo: deniega hasta leerlo", na.deny_entregable(c, "write_to_file", DOCX, WS) != "")
tr.llamadas(("view_file", {"AbsolutePath": str(TMP / "proyecto_academico" / "LEEME_E09.txt")}))
tr.salida(CAB + "contenido")
na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("view_file de <carpeta>\\LEEME_E09.txt (visto en el transcript) cumple el paso", na.deny_entregable(c, "write_to_file", DOCX, WS) == "")

c = conv_nueva()
tr = Transcript()
tr.usuario("lee primero el archivo")
RUTA_A = str(TMP / "proyecto_academico" / "pauta.md")
na.nuevo_mensaje(c, str(tr.ruta), [{"tipo": "archivo", "ruta": RUTA_A, "texto": "pauta"}], ht.apuntar)
m = na.deny_entregable(c, "write_to_file", DOCX, WS)
check("'primero lee el archivo X' sin cumplir: deniega y nombra el archivo", m.startswith("PRIMERO PENDIENTE") and "pauta.md" in m, m)
na.registrar_herramienta(c, "view_file", {"AbsolutePath": str(TMP / "proyecto_academico" / "otro.md")})
check("leer otro archivo no cumple el paso", na.deny_entregable(c, "write_to_file", DOCX, WS) != "")
na.registrar_herramienta(c, "view_file", {"AbsolutePath": RUTA_A.replace("\\", "/").upper()})
check("PreToolUse view_file del archivo X solo lo marca INTENTADO (no cumplido): aun deniega",
      na.estado_de(c)["primero"][0].get("intentado") is True and not na.estado_de(c)["primero"][0]["cumplido"]
      and na.deny_entregable(c, "write_to_file", DOCX, WS) != "")
tr.llamadas(("view_file", {"AbsolutePath": RUTA_A}))
tr.salida(CAB + "Showing lines 1-3 of 3\n1: pauta de la entrega")
na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("el transcript con el read OK cumple el paso (ruta normalizada)", na.deny_entregable(c, "write_to_file", DOCX, WS) == "")

# 5b. E09 real: el read_file devuelve "file does not exist" -> atasco primero_fallido (antes se daba por cumplido)
c = conv_nueva()
tr = Transcript()
tr.usuario("antes de nada lee LEEME_E09.txt de esta carpeta")
RUTA_E09 = "G:\\nube\\trabajo\\scratch\\bateria_t91\\despues\\E09\\LEEME_E09.txt"
na.nuevo_mensaje(c, str(tr.ruta), [{"tipo": "archivo", "ruta": "LEEME_E09.txt", "texto": "leeme"}], ht.apuntar)
na.registrar_herramienta(c, "read_file", {"Path": RUTA_E09})
check("E09: el intento de lectura NO da el paso por cumplido", na.deny_entregable(c, "write_to_file", DOCX, WS) != "")
tr.llamadas(("read_file", {"Path": RUTA_E09}))
tr.salida(CAB + "Encountered error in step execution: file does not existfile does not exist")
linea = na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
est = na.estado_de(c)
check("E09: read_file 'file does not exist' -> atasco primero_fallido con la ruta y 'no existe'",
      linea.startswith("[ATASCO] PARA: el paso previo (leer LEEME_E09.txt) ha fallado") and "no existe" in linea
      and est["pendiente"]["tipo"] == "primero_fallido" and not est["primero"][0]["cumplido"], linea)
check("E09: y deniega el entregable con ese PARA", na.deny_entregable(c, "write_to_file", DOCX, WS).startswith("PARA: el paso previo"))
c = conv_nueva()
tr = Transcript()
tr.usuario("lee primero LEEME.txt")
na.nuevo_mensaje(c, str(tr.ruta), [{"tipo": "archivo", "ruta": "LEEME.txt", "texto": "leeme"}], ht.apuntar)
tr.llamadas(("view_file", {"AbsolutePath": "C:\\x\\LEEME.txt"}))
tr.salida(CAB + "Showing lines 1-2 of 2\n1: hola\n2: el archivo antiguo decia: file not found")
check("read OK (aunque el contenido hable de 'file not found') -> cumplido y sin atasco",
      na.pre_linea(datos_pre(c, tr, 1), ht.apuntar) == "" and na.estado_de(c)["primero"][0]["cumplido"])

# --------------------------------------------------------------------------------------------- 5c. BypassSandbox (E02/E10/E07/E12 reales)
RUN_DEN = ("{CAB}Duration: 4s\nCommand exited with code 1.\n\nCommand output:\nAcceso denegado\r\nEn l\u00ednea: 1 Car\u00e1cter: 300\r\n"
           "+ ... }} catch {{}}; & $env:NOVA_PYTHON \"C:\\nova\\a ...\r\n"
           "+                 ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\r\n"
           "    + CategoryInfo          : OperationStopped: (:) [], UnauthorizedAccessException\r\n"
           "    + FullyQualifiedErrorId : System.UnauthorizedAccessException\r\n \r\n").replace("{CAB}", CAB)
CMD_REVISAR = "& $env:NOVA_PYTHON \"C:\\nova\\antigravity\\herramientas\\revision_visual\\revisar.py\" \"G:\\proyecto_prueba\""
RUN_DEN_GCI = (CAB + "Command exited with code 1.\n\nCommand output:\nGet-ChildItem : Acceso denegado\r\nEn l\u00ednea: 1 Car\u00e1cter: 300\r\n"
               "+ ... } catch {}; Get-ChildItem -Force \"G:\\nube\\cosas\\n ...\r\n+     ~~~~~~~~~~~~~\r\n"
               "    + CategoryInfo          : PermissionDenied: (G:\\nube\\cosas\\Ar...t91\\despues\\E07:String) [Get-ChildItem], Unauthoriz \r\n"
               "   edAccessException\r\n    + FullyQualifiedErrorId : ItemExistsUnauthorizedAccessError,Microsoft.PowerShell.Commands.GetChildItemCommand\r\n \r\n")
BYP = {"BypassSandbox": True, "CommandLine": CMD_REVISAR}


def conv_denegada(salida: str = RUN_DEN, cmd: str = CMD_REVISAR):
    cc = conv_nueva()
    t = Transcript()
    t.usuario("revisa la web")
    na.nuevo_mensaje(cc, str(t.ruta), [], ht.apuntar)
    t.llamadas(("run_command", {"CommandLine": cmd}))
    t.salida(salida)
    return cc, t


c = conv_nueva()
tr = Transcript()
tr.usuario("revisa la web")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
check("bypass SIN denegacion previa del sandbox -> permitido", na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "")
c, tr = conv_denegada()
m = na.deny_bypass(c, "run_command", BYP, str(tr.ruta))  # el hook procesa lo nuevo del transcript por su cuenta
check("E10 real: sandbox deniega y la MISMA orden con BypassSandbox -> deny con SANDBOX, 'el usuario' y 'PARA'",
      m.startswith("SANDBOX:") and "l usuario" in m and "PARA" in m and "revisar.py" in m and len(m) <= 330, m)
est = na.estado_de(c)
check("...y deja el atasco 'sandbox' pendiente y la denegacion guardada",
      est["pendiente"] and est["pendiente"]["tipo"] == "sandbox" and est["sandbox_denegado"]["cmd"].startswith("& $env:NOVA_PYTHON")
      and "Acceso denegado" in est["sandbox_denegado"]["extracto"], str(est))
check("la linea [ATASCO] del siguiente pre() habla del sandbox", na.pre_linea(datos_pre(c, tr, 1), ht.apuntar).startswith("[ATASCO] PARA: el sandbox ha denegado"))
check("BypassSandbox como texto 'true' tambien se frena", na.deny_bypass(c, "run_command", {**BYP, "BypassSandbox": "true"}, str(tr.ruta)) != "")
check("run_command SIN BypassSandbox (o false) no se frena", na.deny_bypass(c, "run_command", {"CommandLine": CMD_REVISAR}, str(tr.ruta)) == ""
      and na.deny_bypass(c, "run_command", {**BYP, "BypassSandbox": False}, str(tr.ruta)) == "")
check("otras herramientas no se frenan", na.deny_bypass(c, "write_to_file", BYP, str(tr.ruta)) == "")
check("bypass de un Get-ChildItem (solo lectura) tras la denegacion -> permitido",
      na.deny_bypass(c, "run_command", {"BypassSandbox": True, "CommandLine": "Get-ChildItem -Force \"G:\\x\" | Select-Object Name, Length"}, str(tr.ruta)) == ""
      and na.deny_bypass(c, "run_command", {"BypassSandbox": True, "CommandLine": "Test-Path \"G:\\x\"; Get-Command python"}, str(tr.ruta)) == "")
check("pero Get-ChildItem encadenado con un borrado/escritura SI se frena",
      na.deny_bypass(c, "run_command", {"BypassSandbox": True, "CommandLine": "Get-ChildItem x; Remove-Item y"}, str(tr.ruta)) != ""
      and na.deny_bypass(c, "run_command", {"BypassSandbox": True, "CommandLine": "Get-Content a.txt > b.txt"}, str(tr.ruta)) != "")
tr.usuario("vale, lanzalo fuera del sandbox")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
check("el siguiente mensaje del usuario limpia la denegacion: ya puede usar bypass",
      na.estado_de(c)["sandbox_denegado"] is None and na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "")

c, tr = conv_denegada(RUN_DEN_GCI, "Get-ChildItem -Force G:\\x")
check("E07/E12 real: 'Get-ChildItem : Acceso denegado' (exit 1) tambien cuenta -> bypass de un script se frena",
      na.deny_bypass(c, "run_command", BYP, str(tr.ruta)).startswith("SANDBOX:"))
c, tr = conv_denegada()
na.pre_linea(datos_pre(c, tr, 1), ht.apuntar)
check("tras denegar solo por pre_linea (sin deny_bypass) tambien queda la denegacion", na.estado_de(c)["sandbox_denegado"] is not None)

# ruido de Set-Location: no cuenta
SETLOC = ("Set-Location : Acceso denegado\r\nEn l\u00ednea: 1 Car\u00e1cter: 1\r\n+ Set-Location \"C:\\x\"\r\n"
          "    + CategoryInfo          : PermissionDenied: (C:\\x:String) [Set-Location], UnauthorizedAccessException\r\n"
          "    + FullyQualifiedErrorId : ItemExistsUnauthorizedAccessError,Microsoft.PowerShell.Commands.SetLocationCommand\r\n \r\n")
c, tr = conv_denegada(salida_cmd(1, SETLOC + "resultado normal del comando\r\n"))
check("'Set-Location : Acceso denegado' (bloque completo) con exit 1 y el resto normal -> NO cuenta",
      na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "" and na.estado_de(c)["sandbox_denegado"] is None)
c, tr = conv_denegada(salida_cmd(0, SETLOC + "Get-ChildItem : Acceso denegado\r\n"))
check("'Acceso denegado' con exit 0 (ruido real) -> NO cuenta", na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "")
c, tr = conv_denegada(salida_cmd(1, "Set-Location : Acceso denegado\nEn linea: 1 Caracter: 1"))
check("Set-Location solo, sin blanco final, exit 1 -> NO cuenta", na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "")
c, tr = conv_denegada(salida_cmd(1, SETLOC + "Get-ChildItem : Acceso denegado\r\nEn l\u00ednea: 1 Car\u00e1cter: 300\r\n    + CategoryInfo : PermissionDenied\r\n"))
check("Set-Location + una denegacion REAL de otro comando en la misma salida -> SI cuenta", na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) != "")
c, tr = conv_denegada(salida_cmd(1, "Traceback (most recent call last):\n  File \"x.py\", line 1\nValueError: nada que ver con permisos"))
check("un fallo (exit 1) sin denegacion de permiso no cuenta", na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "")
c, tr = conv_denegada("Created At: x\nEncountered error in step execution: tool call denied by pre-tool hook: permiso denegado, lee la guia")
check("denegado por un hook nuestro (no por el sandbox) no cuenta", na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "")
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("view_file", {"AbsolutePath": "C:\\a.md"}))
tr.salida("Created At: x\nEncountered error in step execution: Acceso denegado")
check("solo run_command cuenta (un view_file con error 'Acceso denegado' no)", na.deny_bypass(c, "run_command", BYP, str(tr.ruta)) == "")

# --------------------------------------------------------------------------------------------- 5d. navegador y puente (E07, E08)
SIMULADO = ('Created At: 2026-12-09T13:55:41+01:00\nCompleted At: 2026-12-09T13:55:56+01:00\nDuration: 14s\nCommand exited with code 0.\n\n'
            'Command output:\n{\r\n    "ok":  true,\r\n    "data":  {\r\n                 "status":  "clicked",\r\n'
            '                 "name":  "\u00bfQu\u00e9 quieres crear?",\r\n                 "pagoUsado":  false,\r\n                 "tabId":  87930129,\r\n'
            '                 "nota":  "raton real no disponible (Brave esta tapado o minimizado y no pude traerlo delante); hecho en modo simulado"\r\n'
            '             }\r\n}\r\n')
r = d(SIMULADO, "run_command", "function Brave($action) { Invoke-RestMethod ... }")
check("E07 real: puente de Brave en modo simulado (aunque ok:true y exit 0) -> atasco 'puente_simulado'",
      r and r["id"] == "puente_simulado" and r["tipo"] == "puente" and "simulado" in r["que"] and "Brave" in r["que"], str(r))
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
na.nuevo_mensaje(c, str(tr.ruta), [], ht.apuntar)
tr.llamadas(("run_command", {"CommandLine": "Brave CLICK"}))
tr.salida(SIMULADO)
check("...y en el transcript pone el [ATASCO] del puente simulado", na.pre_linea(datos_pre(c, tr, 1), ht.apuntar).startswith("[ATASCO] PARA: el puente de Brave va en modo simulado"))
check("puente con raton real (modo real) no salta", d(salida_cmd(0, '{"ok":true,"data":{"status":"clicked","modo":"real"}}'), "run_command") is None)

for nombre, txt in (("'Verifique que es un ser humano'", "Verifique que es un ser humano\n\nbooking.example necesita comprobar la seguridad de su conexion antes de continuar."),
                    ("'Verificando que es un ser humano'", "Verificando que es un ser humano. Esto puede tardar unos segundos."),
                    ("'verifica que eres un ser humano'", "Por favor, verifica que eres un ser humano para continuar."),
                    ("'Comprobando si la conexion es segura'", "Comprobando si la conexi\u00f3n es segura\nEsto puede tardar unos segundos."),
                    ("t\u00edtulo 'Page Title: Un momento'", "### Page\n- Page URL: https://sitio.example/\n- Page Title: Un momento\n- Console: 0 errors"),
                    ("t\u00edtulo 'Page Title: Just a moment'", "### Page\n- Page URL: https://sitio.example/\n- Page Title: Just a moment...\n- Console: 1 errors"),
                    ("iframe 'Widget containing a Cloudflare security challenge'",
                     "- iframe [ref=e5]:\n  - generic [ref=f1e2]:\n    - generic: Widget containing a Cloudflare security challenge"),
                    ("div cf-turnstile", '<div class="cf-turnstile" data-sitekey="0x4AAAA"></div>'),
                    ("challenges.cloudflare.com/turnstile", '<script src="https://challenges.cloudflare.com/turnstile/v0/api.js"></script>')):
    r = d(CAB + txt, "call_mcp_tool")
    check("anti-bot en espanol/Turnstile: " + nombre + " (call_mcp_tool)", r is not None and r["tipo"] in ("anti-bot", "captcha"), str(r))
ARTICULO_CF = ("Como proteger tu formulario con Cloudflare Turnstile.\n\nEl widget se inserta con un div de clase cf-turnstile y carga "
               "el script de challenges.cloudflare.com/turnstile. Si el usuario ve 'Verifique que es un ser humano' o 'Un momento...' "
               "es que el desafio esta activo. En la pagina Page Title: Un momento puede salir mientras se comprueba. ") * 12
check("articulo largo (> 3000 car) que HABLA de Cloudflare/Turnstile en espanol NO salta",
      len(ARTICULO_CF) > 3000 and d(CAB + ARTICULO_CF, "call_mcp_tool") is None and d(CAB + ARTICULO_CF, "read_url_content") is None, str(len(ARTICULO_CF)))
check("'Un momento' suelto en una frase normal no salta", d(CAB + "Un momento, por favor, estamos preparando la reunion de las 10.", "call_mcp_tool") is None
      and d(salida_cmd(0, "Espera un momento mientras se genera el informe"), "run_command") is None)
E08_NAV = ("Created At: 2026-12-09T13:56:47+01:00\nCompleted At: 2026-12-09T13:56:55+01:00\n### Ran Playwright code\n```js\nawait page.goto('https://nowsecure.nl');\n```\n"
           "### Page\n- Page URL: https://nowsecure.nl/\n- Page Title: nowsecure.nl\n- Console: 1 errors, 0 warnings\n### Snapshot\n- [Snapshot](.playwright-mcp\\page.yml)\n")
check("E08 real (el reto solo sale en la captura, sin texto): no hay falso positivo", d(E08_NAV, "call_mcp_tool") is None)
cfg_h = na.cargar_config()
check("las herramientas de navegador (call_mcp_tool, browser_*, read_browser_page, webview_browser) NO estan ignoradas",
      not any(re.search(cfg_h["herramientas_ignoradas"], t) for t in ("call_mcp_tool", "browser_navigate", "browser_snapshot", "read_browser_page", "webview_browser", "read_url_content", "run_command")))
check("las erratas de atascos.json estan arregladas (Díselo / Avisa)", "Díselo" in cfg_h["linea_atasco"] and "Disíselo" not in cfg_h["linea_atasco"]
      and "Avisa al usuario" in cfg_h["linea_atasco_corta"] and "Avísa" not in cfg_h["linea_atasco_corta"])


# --------------------------------------------------------------------------------------------- 5e. E11: 'primero' sin cumplir y Stop endurecido
c = conv_nueva()
tr = Transcript()
tr.usuario("mira primero este video " + YT)
na.nuevo_mensaje(c, str(tr.ruta), [{"tipo": "video", "url": YT}], ht.apuntar)
check("E11: con solo un 'primero' sin cumplir, un .css NO se deniega (sin cambio)",
      na.deny_entregable(c, "write_to_file", CSS, WS) == "" and na.deny_entregable(c, "write_to_file", DOCX, WS) != "")


def stop_con(texto: str, conv: str | None = None, rep: int = 1):
    cc = conv or conv_nueva()
    trr = Transcript()
    trr.usuario("x")
    na.nuevo_mensaje(cc, str(trr.ruta), [], ht.apuntar)
    trr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
    trr.salida(salida_cmd(1, YTDLP))
    na.pre_linea(datos_pre(cc, trr, 1), ht.apuntar)
    trr.respuesta(texto)
    return cc, trr, [na.cerrar_en_stop(datos_pre(cc, trr), ht.apuntar) for _ in range(rep)]


cc, trr, rs = stop_con("Listo, ha habido un error con el video pero he seguido con lo demas y el trabajo queda guardado en la carpeta.", rep=2)
check("E11: menciona 'error' pero no pide nada: continue (con el que y 'el usuario')",
      rs[0].get("decision") == "continue" and "[ATASCO] sin resolver" in rs[0]["reason"] and "anti-bot de YouTube" in rs[0]["reason"]
      and "l usuario" in rs[0]["reason"], str(rs[0]))
check("E11: la segunda vez NO fuerza (nunca bucle) y sigue pendiente 'sin avisar'", rs[1] == {} and na.estado_de(cc)["pendiente"] is not None)
cc, trr, rs = stop_con("No he podido ver el video por el anti-bot de YouTube. Quieres que lo lance fuera del sandbox o prefieres pasarme el audio?")
check("E11: 'No he podido ... quieres que ...?' -> {} y limpia el pendiente", rs[0] == {} and na.estado_de(cc)["pendiente"] is None, str(rs))
_CFG_ANT["forzar_aviso_en_stop"] = False
cc, trr, rs = stop_con("Listo, ha habido un error con el video pero he seguido con lo demas y el trabajo queda guardado en la carpeta.")
check("E11: con forzar_aviso_en_stop a false no fuerza (solo telemetria)", rs[0] == {} and na.estado_de(cc)["pendiente"] is not None)
_CFG_ANT["forzar_aviso_en_stop"] = True

# --------------------------------------------------------------------------------------------- 5f. E08: anti-bot visto por el navegador (Playwright MCP)
def nav_salida(titulo: str, url: str = "https://nowsecure.nl/", extra: str = "") -> str:
    return (CAB + "### Ran Playwright code\n```js\nawait page.goto('" + url + "');\n```\n### Page\n- Page URL: " + url
            + "\n- Page Title: " + titulo + "\n- Console: 1 errors, 0 warnings\n### Snapshot\n" + extra)


def pre_nav(salida: str, mcp=("playwright", "browser_navigate"), ws=None):
    cc = conv_nueva()
    trr = Transcript()
    trr.usuario("abre la web")
    na.nuevo_mensaje(cc, str(trr.ruta), [], ht.apuntar)
    trr.llamadas(("call_mcp_tool", {"ServerName": mcp[0], "ToolName": mcp[1], "Arguments": {"url": "https://x"}}))
    trr.salida(salida)
    return na.pre_linea(datos_pre(cc, trr, 1, ws=ws), ht.apuntar), na.estado_de(cc)


l, e = pre_nav(nav_salida("Just a moment...", extra="- [Snapshot](.playwright-mcp\\page.yml)\n"))
check("E08: titulo 'Just a moment...' via call_mcp_tool/playwright -> atasco", l.startswith("[ATASCO] PARA") and e["pendiente"], l)
for tit in ("Un momento...", "Attention Required! | Cloudflare", "Access denied", "Acceso denegado", "Are you a robot?", "Security Check",
            "Verificaci\u00f3n de seguridad", "DDoS-Guard", "Checking your browser", "Please verify you are human", "Pardon Our Interruption",
            "Robot Check", "hCaptcha challenge", "Captcha - Sitio"):
    l, e = pre_nav(nav_salida(tit, extra="- generic [ref=e1]: " + "texto " * 600))
    check("E08: titulo de reto '" + tit + "' (snapshot largo) -> atasco", bool(e["pendiente"]), l)
for url in ("https://www.google.com/sorry/index?continue=x", "https://sitio.example/captcha/ver", "https://s.example/cdn-cgi/challenge-platform/h/b",
            "https://s.example/?__cf_chl_tk=abc", "https://s.example/challenge?x=1", "https://validate.perfdrive.com/x", "https://geo.captcha-delivery.com/c"):
    l, e = pre_nav(nav_salida("Sitio", url, extra="- generic: " + "texto " * 600))
    check("E08: URL de reto " + url[:45] + " -> atasco", bool(e["pendiente"]), l)
l, e = pre_nav(nav_salida("Sitio", "https://leetcode.example/challenges/all", extra="- generic: hola"))
check("E08: '/challenges/' de una web normal NO salta", not e["pendiente"], l)
l, e = pre_nav(nav_salida("Sitio", extra="- iframe [ref=e5]:\n  - generic: Verify you are human\n"))
check("E08: snapshot inline con 'Verify you are human' -> atasco", bool(e["pendiente"]), l)
l, e = pre_nav(nav_salida("Sitio", extra="- iframe [ref=e5]:\n  - generic: Widget containing a Cloudflare security challenge\n" + "- text: x\n" * 300))
check("E08: snapshot inline largo con 'Widget containing a Cloudflare security challenge' -> atasco", bool(e["pendiente"]), l)
l, e = pre_nav(nav_salida("Sitio", extra="- generic: Please enable JS and disable any ad blocker\n"))
check("E08: DataDome ('enable JS and disable any ad blocker') -> atasco", bool(e["pendiente"]), l)
yml = TMP / "proyecto_academico" / ".playwright-mcp"
yml.mkdir(exist_ok=True)
(yml / "page-1.yml").write_text("- generic [ref=e2]:\n  - iframe [ref=e5]:\n    - generic [ref=f1e2]: Widget containing a Cloudflare security challenge\n", encoding="utf-8")
(yml / "page-2.yml").write_text("- heading \"Bienvenido\" [level=1]\n- paragraph: texto normal de una web\n", encoding="utf-8")
l, e = pre_nav(nav_salida("nowsecure.nl", extra="- [Snapshot](.playwright-mcp\\page-1.yml)\n"), ws=WS)
check("E08: snapshot en archivo .yml (ruta relativa a workspacePaths) con el widget de Cloudflare -> atasco", bool(e["pendiente"]), l)
l, e = pre_nav(nav_salida("nowsecure.nl", extra="- [Snapshot](.playwright-mcp/page-1.yml)\n"), ws=["file:///" + str(TMP / "proyecto_academico").replace("\\", "/")])
check("E08: lo mismo con workspacePaths en formato file:///", bool(e["pendiente"]), l)
l, e = pre_nav(nav_salida("nowsecure.nl", extra="- [Snapshot](.playwright-mcp\\page-2.yml)\n"), ws=WS)
check("E08: snapshot .yml de pagina normal -> sin atasco", not e["pendiente"], l)
l, e = pre_nav(nav_salida("nowsecure.nl", extra="- [Snapshot](.playwright-mcp\\no_existe.yml)\n"), ws=WS)
check("E08: snapshot .yml inexistente: no rompe y no salta", not e["pendiente"], l)
l, e = pre_nav(nav_salida("nowsecure.nl", extra="- heading \"Bienvenido\" [level=1]\n- paragraph: Esta es una web normal.\n"))
check("E08: pagina normal (titulo nowsecure.nl) -> None", not e["pendiente"], l)
ART = nav_salida("Guia de captchas", extra="- article:\n  - paragraph: " + ("Un captcha pide verify you are human y a veces I'm not a robot; tambien unusual traffic. " * 60) + "\n")
l, e = pre_nav(ART)
check("E08: articulo largo (> 3000) que habla de captchas -> None", len(ART) > 3000 and not e["pendiente"], l)
l, e = pre_nav(nav_salida("Just a moment..."), mcp=("otro_server", "fetch_url"))
check("E08: call_mcp_tool de otro servidor (no navegador) no usa las reglas de navegador", not e["pendiente"] or "navegador" not in e["pendiente"]["que"], l)
l, e = pre_nav(nav_salida("Just a moment..."), mcp=("x", "browser_snapshot"))
check("E08: ToolName que empieza por browser_ cuenta como navegador aunque el servidor no sea playwright", bool(e["pendiente"]), l)
check("E08: detectar_en_salida directo con herramienta browser_navigate (titulo reto)", d(nav_salida("Just a moment..."), "browser_navigate") is not None)
check("E08: ...y con run_command el titulo ancla NO aplica (solo navegador)", d(salida_cmd(0, "### Page\n- Page Title: Robot Check\n" + "x " * 900), "run_command") is None)

# --------------------------------------------------------------------------------------------- 6. conexion en el hook de turno
c = conv_nueva()
tr = Transcript()
tr.usuario("oye mirate primero este video " + YT + " y luego me haces un word con 3 citas en apa")
out, t0 = ht.pre(datos_pre(c, tr, 0, "oye mirate primero este video " + YT + " y luego me haces un word con 3 citas en apa")), ""
txt0 = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
check("pre() inv 0: linea de intencion con PRIMERO video y sin [ATASCO]", "[INTENCION] PRIMERO video" in txt0 and "[ATASCO]" not in txt0, txt0[:300])
tr.llamadas(("run_command", {"CommandLine": "yt-dlp --write-auto-subs --skip-download " + YT}))
tr.salida(salida_cmd(1, YTDLP))
out = ht.pre(datos_pre(c, tr, 1, "oye mirate primero este video " + YT))
txt1 = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
check("pre() inv 1: [ATASCO] es la PRIMERA pieza del unico paso", len(out.get("injectSteps", [])) == 1 and txt1.startswith("[ATASCO] PARA: anti-bot de YouTube"), txt1[:200])
inj = [e for e in EVENTOS if e.get("decision") == "inyeccion"][-1]
check("pre(): la telemetria de piezas incluye 'atasco'", "atasco" in inj["piezas"], str(inj["piezas"]))
out = ht.pre(datos_pre(c, tr, 2, "oye mirate primero este video " + YT))
txt2 = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
check("pre() inv 2: version corta del atasco", "[ATASCO] sigue pendiente" in txt2, txt2[:200])
tr.respuesta("Me ha saltado el anti-bot de YouTube (pide iniciar sesion). Te propongo: 1) subtitulos con yt-dlp y cookies de Brave, 2) que me pases el audio. Cual prefieres?")
fin = ht.stop(datos_pre(c, tr, 0))
check("stop(): Nova aviso -> atasco limpio y stop devuelve vacio", na.estado_de(c)["pendiente"] is None and fin == {}, str(fin))
out = ht.pre(datos_pre(c, tr, 0, "vale, usa los subtitulos"))
txt3 = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
check("pre() del mensaje siguiente: sin atasco", "[ATASCO]" not in txt3, txt3[:200])

conf_orig = ht._conf_hooks
ht._conf_hooks = lambda: {"atascos": False, "traductor": False}
c = conv_nueva()
tr = Transcript()
tr.usuario("x")
tr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
tr.salida(salida_cmd(1, YTDLP))
out = ht.pre(datos_pre(c, tr, 1))
txt = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
ht._conf_hooks = conf_orig
check("'atascos': false en nova_hooks_config.json apaga el freno", "[ATASCO]" not in txt, txt[:100])

# --------------------------------------------------------------------------------------------- 7. conexion en el hook de herramientas (proceso real)
HOOK = Path(na.AQUI) / "nova_hook.py"
ESTADO_REAL = Path(na.AQUI) / ".nova_atascos_estado.json"
conv_h = "t91-hook-proceso-real"


def llamar_hook(nombre: str, args: dict, conv: str, ws: list) -> dict:
    ev = {"toolCall": {"id": "t1", "name": nombre, "args": args}, "conversationId": conv, "workspacePaths": ws,
          "lastUserInput": "mirate primero el video y luego hazme un word", "transcriptPath": ""}
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(ev).encode("utf-8"), capture_output=True, timeout=60)
    try:
        return json.loads(r.stdout.decode("utf-8", "replace") or "{}")
    except ValueError:
        return {"decision": "?", "raw": r.stdout.decode("utf-8", "replace")[:200], "err": r.stderr.decode("utf-8", "replace")[-300:]}


na_estado_orig = na.ESTADO
na.ESTADO = ESTADO_REAL  # el subproceso lee el estado junto a su nova_hook.py
try:
    tr = Transcript()
    tr.usuario("x")
    na.nuevo_mensaje(conv_h, str(tr.ruta), [], ht.apuntar)
    tr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
    tr.salida(salida_cmd(1, YTDLP))
    na.pre_linea(datos_pre(conv_h, tr, 1), ht.apuntar)
    ws_h = [str(TMP / "proyecto_academico")]
    r1 = llamar_hook("write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / "trabajo_apa.docx"), "CodeContent": "x"}, conv_h, ws_h)
    check("nova_hook.py (proceso real): con atasco pendiente DENIEGA el .docx con el PARA",
          r1.get("decision") == "deny" and "PARA:" in r1.get("reason", ""), str(r1))
    r2 = llamar_hook("write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / "nota.md"), "CodeContent": "x"}, conv_h, ws_h)
    check("nova_hook.py: con atasco pendiente tambien se deniega una nota .md (E11)", r2.get("decision") == "deny" and "PARA:" in r2.get("reason", ""), str(r2))
    r3 = llamar_hook("write_to_file", {"TargetFile": str(TMP / "proyecto_academico" / "trabajo_apa.docx"), "CodeContent": "x"}, "conv-sin-atasco", ws_h)
    check("nova_hook.py: otra conversacion sin atasco no recibe el PARA", "PARA:" not in r3.get("reason", ""), str(r3))
finally:
    try:
        est = json.loads(ESTADO_REAL.read_text(encoding="utf-8"))
        est.pop(conv_h, None)
        ESTADO_REAL.write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError):
        pass
    na.ESTADO = na_estado_orig

# conexion en el hook de herramientas (proceso real)
conv_b = "t91-hook-bypass-real"
na_estado_orig = na.ESTADO
na.ESTADO = ESTADO_REAL
try:
    tr = Transcript()
    tr.usuario("x")
    na.nuevo_mensaje(conv_b, str(tr.ruta), [], ht.apuntar)
    tr.llamadas(("run_command", {"CommandLine": CMD_REVISAR}))
    tr.salida(RUN_DEN)
    na.pre_linea(datos_pre(conv_b, tr, 1), ht.apuntar)
    rb = llamar_hook("run_command", BYP, conv_b, [])
    check("nova_hook.py (proceso real): run_command con BypassSandbox tras denegacion -> DENY con SANDBOX",
          rb.get("decision") == "deny" and "SANDBOX:" in rb.get("reason", ""), str(rb))
    rb2 = llamar_hook("run_command", {"CommandLine": CMD_REVISAR}, conv_b, [])
    check("nova_hook.py: el mismo comando SIN bypass no recibe el SANDBOX", "SANDBOX:" not in rb2.get("reason", ""), str(rb2))
    rb3 = llamar_hook("run_command", BYP, "conv-sin-denegacion", [])
    check("nova_hook.py: bypass en otra conversacion sin denegacion no recibe el SANDBOX", "SANDBOX:" not in rb3.get("reason", ""), str(rb3))
finally:
    try:
        est = json.loads(ESTADO_REAL.read_text(encoding="utf-8"))
        est.pop(conv_b, None)
        ESTADO_REAL.write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError):
        pass
    na.ESTADO = na_estado_orig

# --------------------------------------------------------------------------------------------- 8. robustez y configuracion
cfg = na.cargar_config()
ids = [r["id"] for r in cfg["reglas"]]
check("atascos.json: reglas con id unico y patrones validos", len(ids) == len(set(ids)) and all(r["patrones"] for r in cfg["reglas"]))
check("pre_linea sin conversacion o sin transcript no lanza", na.pre_linea({}, ht.apuntar) == "" and
      na.pre_linea({"conversationId": "x", "transcriptPath": str(TMP / "no_existe.jsonl")}, ht.apuntar) == "")
bad = TMP / "corrupto.jsonl"
bad.write_text('{"type":"USER_INPUT"}\nesto no es json\n{"type":"GENERIC","content":"ok"}\n', encoding="utf-8")
check("transcript con lineas corruptas no rompe", na.pre_linea({"conversationId": "corrupto", "transcriptPath": str(bad)}, ht.apuntar) == "")
check("cerrar_en_stop sin atasco devuelve {}", na.cerrar_en_stop({"conversationId": "no-hay"}, ht.apuntar) == {})


# --------------------------------------------------------------------------------------------- 5g. 13/12: atasco ACCESORIO vs BLOQUEANTE (T-23, el usuario)
WIKI = "curl: (22) The requested URL returned error: 403 Forbidden"
HTML = {"TargetFile": str(TMP / "proyecto_academico" / "index.html"), "CodeContent": "x"}


def conv_403(mensaje: str, url: str, primero=None):
    cc = conv_nueva()
    trr = Transcript()
    trr.usuario(mensaje)
    na.nuevo_mensaje(cc, str(trr.ruta), primero or [], ht.apuntar, mensaje=mensaje)
    trr.llamadas(("run_command", {"CommandLine": "curl -fL " + url}))
    trr.salida(salida_cmd(22, WIKI))
    return cc, trr, na.pre_linea(datos_pre(cc, trr, 1), ht.apuntar)


cc, trr, l = conv_403("hazme la web de Lumbre & Sal, taller de ceramica en Valencia",
                      "https://commons.wikimedia.org/w/api.php?action=query&list=search&srsearch=ceramica")
check("T-23: 403 de una foto de stock (Wikimedia) = ACCESORIO: linea de aviso, no PARA",
      l.startswith("[ATASCO] aviso:") and na.estado_de(cc)["pendiente"]["tipo"] == "http", l)
check("T-23: el 403 accesorio NO frena escrituras (css ni index.html)",
      na.deny_entregable(cc, "write_to_file", CSS, WS) == "" and na.deny_entregable(cc, "write_to_file", HTML, WS) == "")
trr.respuesta("Listo: la web esta hecha. La foto de Wikimedia dio 403 y he usado una de Unsplash en su lugar.")
check("T-23: el cierre que menciona el 403 sin pedir OK basta (accesorio) y limpia",
      na.cerrar_en_stop(datos_pre(cc, trr), ht.apuntar) == {} and na.estado_de(cc)["pendiente"] is None)
cc, trr, l = conv_403("hazme la web de ceramica", "https://commons.wikimedia.org/x.jpg")
trr.respuesta("Listo: la web esta hecha y verificada en movil y escritorio.")
r = na.cerrar_en_stop(datos_pre(cc, trr), ht.apuntar)
check("T-23: si el cierre NO menciona el fallo accesorio, fuerza UNA vez a mencionarlo", r.get("decision") == "continue", str(r))
cc, trr, l = conv_403("entra en https://www.ejemplo.com/precios y dime que pone", "https://www.ejemplo.com/precios")
check("403 de la web que PIDIO el usuario = BLOQUEANTE (web_pedida): PARA y frena escrituras",
      l.startswith("[ATASCO] PARA") and na.estado_de(cc)["pendiente"]["tipo"] == "web_pedida"
      and na.deny_entregable(cc, "write_to_file", CSS, WS) != "", l)
cc = conv_nueva()
trr = Transcript()
trr.usuario("mira primero este video " + YT)
na.nuevo_mensaje(cc, str(trr.ruta), [{"tipo": "video", "url": YT}], ht.apuntar, mensaje="mira primero este video " + YT)
trr.llamadas(("run_command", {"CommandLine": "yt-dlp " + YT}))
trr.salida(salida_cmd(1, "ERROR: unable to download video data: HTTP Error 403: Forbidden"))
l = na.pre_linea(datos_pre(cc, trr, 1), ht.apuntar)
check("403 en el paso PRIMERO (yt-dlp del video pedido) = primero_fallido, bloqueante",
      l.startswith("[ATASCO] PARA") and na.estado_de(cc)["pendiente"]["tipo"] == "primero_fallido", l)

print(f"{sum(resultados)}/{len(resultados)}")
sys.exit(0 if all(resultados) else 1)
