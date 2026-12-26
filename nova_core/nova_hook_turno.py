"""
NOVA HOOK DE TURNO (Antigravity: PreInvocation + Stop). Complementa a nova_hook.py (PreToolUse), que solo ve herramientas.

Problema que arregla: Nova pegaba 75-100 lineas de codigo EN EL CHAT (sin herramienta), y eso no lo ve PreToolUse.
  - PreInvocation: si el usuario pide codigo, antes de cada llamada al modelo se inyecta un recordatorio con la regla:
    el codigo va en ARCHIVOS (lo escribe Hydrogen; 30/11 ya no Qwen), nunca pegado en el chat.
    # 03/12 (Claude, T-68): ese recordatorio NO es efimero: los pasos {"systemMessage": ...} de PreInvocation PERSISTEN
    # en la trayectoria entre turnos (hooks.md:327-329). Por eso los avisos largos (modo, carril, practicas) se dan
    # completos UNA vez por conversacion (y cada 20 mensajes, por si hubo compactacion) y despues solo una linea corta,
    # y todos los avisos de un mismo pre() salen en UN unico paso. Los frenos de seguridad no cambian.
  - Stop: al terminar el turno, si la respuesta trae mas de MAX_LINEAS lineas de codigo y el usuario no dijo
    "escribelo tu", obliga a Nova a seguir UNA vez (por mensaje del usuario) para corregirlo y avisarle.

Uso:  python nova_hook_turno.py pre   |   python nova_hook_turno.py stop
Siempre: si algo falla, no bloquea (devuelve {}) y lo apunta en memory/registros/telemetria_hooks.jsonl.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from pathlib import Path


def _w(x) -> str:
    """v3.3: forma canonica de una ruta para COMPARAR en Windows, macOS y Linux (barras \\ y minusculas).
    Las constantes y las rutas que llegan pasan por aqui; asi "\\nova_core\\" encaja tambien en /Users/ana/..."""
    s = str(x or "").strip().strip('"').strip("'")
    if s.startswith("~"):
        s = str(Path.home()) + s[1:]
    return s.replace("/", "\\").lower()

# v3.2: CREATE_NO_WINDOW solo existe en Windows (en macOS/Linux subprocess da ValueError y el hook revienta)
SIN_VENTANA = 0x08000000 if os.name == "nt" else 0

AQUI = Path(__file__).resolve().parent
try:
    sys.path.insert(0, str(AQUI))
    import nova_sistema
except ImportError:  # actualizacion a medias: el hook nunca puede dejar de arrancar (si falla, Antigravity deja pasar todo)
    class nova_sistema:  # noqa: N801
        @staticmethod
        def de_uri(x):
            return re.sub(r"^/(?=[A-Za-z]:)", "", re.sub(r"^file://", "", str(x or "")))

        @staticmethod
        def ajuste(nombre, defecto=None):
            return defecto

        @staticmethod
        def mis_cuentas():
            return ()
ESTADO = AQUI / ".nova_turno_estado.json"
# registros: nova_rutas.registros_dir (NOVA_TRABAJO, si el usuario la puso); si no, la carpeta local
try:
    sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
    import nova_rutas as _nova_rutas_reg

    _REG_DIR = _nova_rutas_reg.registros_dir(crear=True)
except Exception:
    _REG_DIR = Path.home() / ".gemini" / "antigravity" / "memory" / "registros"
REGISTRO = _REG_DIR / "telemetria_hooks.jsonl"
MAX_LINEAS = 150
# La ruta real del scratch sale de nova_rutas (el usuario puede cambiarla con NOVA_TRABAJO). Se calcula al importar.
try:
    sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
    import nova_rutas as _nova_rutas
    SCRATCH_REAL = str(_nova_rutas.scratch_dir(crear=False))
except Exception:  # sin nova_rutas: la carpeta local vieja
    SCRATCH_REAL = str(Path.home() / ".gemini" / "antigravity" / "scratch")
REINYECTAR_CADA = 20  # 03/12 (Claude, T-68): cada cuantos mensajes del usuario se repite un aviso largo completo

# 26/11 (Claude, auditoria de Carbon): antes bastaba UNA palabra suelta ("tengo clase", "en funcion de", "que programa
# usas") y saltaba en cada ronda de herramientas (36 veces en una conversacion). Ahora hace falta VERBO de construir o
# cambiar + algo de codigo, y solo se avisa en el primer paso del mensaje (ver mas abajo: invocationNum == 0).
_VERBO_CODIGO = (r"escr[ií]be(me|lo)?|hazme|haz(lo)?|crea(me|lo)?|genera(me|lo)?|program[ae](me|lo)?|implementa(lo)?|"
                 r"arregla(lo)?|corrige(lo)?|refactoriza(lo)?|modifica(lo)?|edita(lo)?|a[nñ]ade|agrega|cambia|monta(me)?|"
                 r"desarrolla|codifica")
_COSA_CODIGO = (r"script|c[oó]digo|funci[oó]n|m[eé]todo|clase|componente|endpoint|algoritmo|regex|consulta sql|query|"
                r"programa|api|crud|dao|bot|app|python|javascript|typescript|react|html|css|sql|bash|powershell|java|"
                r"kotlin|swift|dart|rust|php|\.py|\.js|\.java|\.html|\.css")
RE_PIDE_CODIGO = re.compile(rf"(?i)\b({_VERBO_CODIGO})\b.{{0,60}}?\b({_COSA_CODIGO})(\b|$)")
RE_AUTORIZA = re.compile(r"(?i)escr[ií]be(lo|melo)\s+t[uú]|hazlo\s+t[uú]|p[eé]ga(lo|melo)\s+(aqu[ií]|en el chat)|en el chat")

RECORDATORIO = (
    "REGLA DE NOVA (ley 14, la vigila un hook): el usuario pide codigo. Lo escribes TU (Hydrogen) con "
    "edit_file/write_file, nunca pegado en el chat, partido en archivos de <= 400 lineas. Una WEB: empieza con "
    "`<PYTHON> <NOVA_HOME>\\antigravity\\herramientas\\diseno\\web.py diseno <carpeta> \"<pedido>\"` (estudio de "
    "diseno) y sigue sus pasos; estudio.py ficha solo se usa dentro del estudio, para los datos del negocio. "
    "Si dice 'escribelo tu', lo escribes como pida. No leas el codigo de los scripts de Nova: solo ejecutalos."
)


def _registro_para(d: dict) -> Path:
    """13/12: las pruebas van a telemetria_hooks_pruebas.jsonl (NOVA_TELEMETRIA_PRUEBAS=1 o conv de prueba), igual que
    en nova_hook.py. Si una suite apunta REGISTRO a un temporal, se respeta."""
    if REGISTRO.name != "telemetria_hooks.jsonl":
        return REGISTRO
    if os.environ.get("NOVA_TELEMETRIA_PRUEBAS") == "1" or re.match(
            r"(?i)^(prueba|zz-|sonda|t9\d+-|test|doctor)", str(d.get("conv") or "")):
        return REGISTRO.with_name("telemetria_hooks_pruebas.jsonl")
    return REGISTRO


def apuntar(d: dict) -> None:
    try:
        with _registro_para(d).open("a", encoding="utf-8") as f:
            f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), **d}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def lineas_de_codigo(texto: str) -> int:
    """Lineas dentro de bloques ``` (si el ultimo bloque quedo sin cerrar por recorte, cuenta hasta el final)."""
    total, dentro = 0, False
    for linea in texto.splitlines():
        if linea.strip().startswith("```"):
            dentro = not dentro
            continue
        if dentro:
            total += 1
    return total


def respuestas_del_turno(transcript: str) -> tuple[str, str]:
    """(id del ultimo mensaje del usuario, texto de las respuestas del modelo desde entonces)."""
    ultimo_id, textos = "", []
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for linea in f:
            try:
                o = json.loads(linea)
            except ValueError:
                continue
            if o.get("type") == "USER_INPUT":
                ultimo_id, textos = str(o.get("step_index", "")), []
            elif o.get("type") == "PLANNER_RESPONSE" and o.get("content"):
                textos.append(str(o["content"]))
    return ultimo_id, "\n".join(textos)


def leer_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------- adjuntos (09/11, Claude, a pedido del usuario)
# Antigravity guarda lo que el usuario pega en brain/<conv>/.user_uploaded/ y nova_puente_capturas.py (cada 2 s) lo
# mueve a temporal/<AAAA-MM>/<fecha>_<nombre> y deja <nombre>.resumen.md (documento) o .vista.md (imagen) leido EN LOCAL.
# Antes Nova contestaba sin esperar y analizaba el original en la nube. Ahora, en la 1a llamada del turno, el hook espera
# a que el .md este listo y le ordena a Nova leer ESE .md. (El hook no puede quitar el adjunto del mensaje: la API de
# Antigravity no lo permite; si Antigravity lee el archivo al llamar al modelo, como el puente ya lo movio, no lo sube.)
DIR_BRAIN = Path.home() / ".gemini" / "antigravity" / "brain"
DIR_TEMPORAL = Path.home() / ".gemini" / "antigravity" / "temporal"
try:  # con NOVA_TRABAJO, la de alli; si no, la local de arriba
    sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
    import nova_rutas as _nr_tmp
    DIR_TEMPORAL = _nr_tmp.temporal_dir(crear=False)
except Exception:
    pass
ESPERA_MAX_S = 45  # InternVL tarda ~15 s por imagen; un PDF corto ~2 s
MAX_CHARS_ADJUNTO = 12000  # ~3k tokens por adjunto como mucho (el puente ya resume con Qwen lo largo)


def _segundos_desde(iso: str) -> float:
    from datetime import datetime, timezone
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso.replace("Z", "+00:00"))).total_seconds()
    except (ValueError, TypeError):
        return 1e9


def adjuntos_del_turno(datos: dict, ventana_s: float = 180) -> list[str]:
    """Nombres de los archivos que el usuario pego en este turno (carpeta .user_uploaded + 'media' del transcript;
    del transcript solo si ese mensaje es reciente, para no repetir el adjunto de un turno anterior)."""
    nombres: list[str] = []
    conv = str(datos.get("conversationId") or "")
    sube = DIR_BRAIN / conv / ".user_uploaded"
    if conv and sube.is_dir():
        nombres += [p.name for p in sube.iterdir() if p.is_file()]
    transcript = datos.get("transcriptPath") or ""
    if transcript and Path(transcript).exists():
        media: list = []
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                if o.get("type") == "USER_INPUT":
                    media = (o.get("media") or []) if _segundos_desde(str(o.get("created_at", ""))) < ventana_s else []
        nombres += [Path(str(m.get("uri", ""))).name for m in media if isinstance(m, dict) and m.get("uri")]
    # Aduana (nova_voz.py + aduana.js): el adjunto no subio; en el mensaje va "[adjunto local: <archivo en temporal>]"
    nombres += RE_ADJUNTO_LOCAL.findall(str(datos.get("lastUserInput") or ""))
    return list(dict.fromkeys(n.strip() for n in nombres if n and n.strip()))


RE_ADJUNTO_LOCAL = re.compile(r"\[adjunto local:\s*([^\]\r\n]+?)\s*\]")


def buscar_md(nombre: str) -> Path | None:
    """El .vista.md / .resumen.md / .nota.md que el puente dejo para ese adjunto (el mas reciente).
    Vale para el nombre original de Antigravity (media_xxx.pdf -> <fecha>_media_xxx.pdf.*.md) y para el nombre exacto
    que pone la aduana (<fecha>_cotizacion.pdf -> <fecha>_cotizacion.pdf.*.md)."""
    if any(c in nombre for c in "*?[]/\\"):
        return None
    hallados = [p for patron in (f"*/*_{nombre}.*.md", f"*/{nombre}.*.md") for p in DIR_TEMPORAL.glob(patron)
                if time.time() - p.stat().st_mtime < 3600]
    return max(hallados, key=lambda p: p.stat().st_mtime) if hallados else None


PUENTE = Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_puente_capturas.py"


def lanzar_puente(conv: str) -> bool:
    """Puente en modo 'una vez' para esta conversacion (mueve + lee en local). Sin ventana; no se espera aqui:
    el bucle de aviso_adjuntos sigue mirando si aparece el .md."""
    import subprocess
    try:
        pyw = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(pyw if pyw.exists() else sys.executable), str(PUENTE), "--mover", "--procesar", "--conv-id", conv],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=SIN_VENTANA)  # CREATE_NO_WINDOW
        return True
    except OSError as e:
        apuntar({"evento": "PreInvocation", "error_lanzar_puente": str(e)})
        return False


def aviso_adjuntos(datos: dict) -> str:
    if int(datos.get("invocationNum") or 0) != 0:  # solo en la primera llamada al modelo del turno
        return ""
    nombres = adjuntos_del_turno(datos)
    if not nombres:
        return ""
    t0 = time.time()
    conv = str(datos.get("conversationId") or "")
    sube = DIR_BRAIN / conv / ".user_uploaded"
    listos: dict[str, Path] = {}
    lanzado = False
    while time.time() - t0 < ESPERA_MAX_S:
        for n in nombres:
            if n not in listos and (md := buscar_md(n)):
                listos[n] = md
        if len(listos) == len(nombres):
            break
        # 09/11: con Antigravity recien abierto el puente (daemon de session_guard) aun no corre y el archivo se queda
        # en .user_uploaded. A los 1,5 s sin moverse, el hook lanza el puente UNA vez para esta conversacion.
        if not lanzado and time.time() - t0 > 1.5 and conv and sube.is_dir() and any(p.is_file() for p in sube.iterdir()):
            lanzado = lanzar_puente(conv)
        time.sleep(0.5)
    faltan = [n for n in nombres if n not in listos]
    apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "adjuntos_local", "adjuntos": len(nombres),
             "listos": len(listos), "espera_s": round(time.time() - t0, 1), "puente_lanzado_por_hook": lanzado})
    # 09/11 v2: Antigravity NO deja a Nova abrir archivos de .gemini\antigravity ("hardcoded system protection
    # boundary"), asi que el contenido del .md va aqui mismo. Ademas ahorra llamadas: cada herramienta reenvia ~20k tokens.
    partes = ["REGLA DE NOVA (adjuntos, la vigila un hook): el usuario ha pegado un adjunto y YA esta leido EN LOCAL "
              "(0 tokens de nube). Su contenido esta AQUI ABAJO. Trabaja SOLO con este texto: NO abras el original, NO "
              "intentes extraerlo con Python/PowerShell ni pidas permisos para hacerlo, y no busques el .md (Antigravity "
              "bloquea esa carpeta)."]
    for n, md in listos.items():
        try:
            texto = md.read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            texto = f"(no se pudo leer {md.name}: {e})"
        if len(texto) > MAX_CHARS_ADJUNTO:
            texto = texto[:MAX_CHARS_ADJUNTO] + "\n[... recortado: es largo. Responde con esto y dile al usuario que hay mas.]"
        partes.append(f"\n===== ADJUNTO {n} =====\n{texto.strip()}\n===== FIN {n} =====")
    if faltan:
        partes.append("Aun procesandose en local: " + ", ".join(faltan) + ". Dile al usuario que lo repita en unos "
                      "segundos; no lo analices tu.")
    partes.append("Si este texto no basta para responder, dile al usuario que falta y por que.")
    return "\n".join(partes)


# ---------------------------------------------------------------- interruptor de MCP (09/11, Claude, a pedido del usuario)
# Playwright (~5.100 tokens) y Postgres (~5.000) viajan en CADA mensaje si estan encendidos. Van apagados y se
# encienden aqui solo si el usuario pide algo que los necesita; session_guard.ps1 los apaga al cerrar Antigravity.
NOVA_MCP = Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_mcp.py"
PIDE_MCP = {  # 09/11 tarde: playwright va FIJO encendido (carga bajo demanda, no cuesta tokens); solo postgres
    "postgres": re.compile(r"(?i)\b(postgres(ql)?|supabase|base(s)? de datos|bbdd|sql|psql)\b"),
    # 22/11 (Claude, N3): codebase-memory-mcp = radiografia de un proyecto de codigo (quien llama a quien, arquitectura)
    "codebase": re.compile(r"(?i)\b(revisa(r)? (todo )?(el|mi|este|ese) (proyecto|c[oó]digo)|(mira|analiza|entiende|"
                           r"explica(me)?) (todo )?(el|mi|este|ese) (proyecto|c[oó]digo)|estructura del (proyecto|c[oó]digo)|"
                           r"arquitectura del (proyecto|c[oó]digo)|qui[eé]n (llama|usa) a|d[oó]nde se (usa|llama)|"
                           r"refactoriz\w*|codebase|radiograf[ií]a del (proyecto|c[oó]digo))\b"),
    # 22/11 (Claude, el usuario usa Penpot para los mockups): @penpot/mcp (herramientas\penpot_mcp)
    "penpot": re.compile(r"(?i)\bpen\s?pot\b"),
}
# 22/11: al encender penpot, lo que tiene que hacer el usuario en el navegador (Nova no puede tocar Brave Shields)
AVISO_PENPOT = (
    "PENPOT: el servidor tarda hasta ~1-2 min la 1a vez en este equipo (se instala solo). Tus herramientas de Penpot "
    "necesitan el archivo abierto en Penpot con el plugin conectado: Plugins -> http://localhost:4400/manifest.json -> "
    "'Connect to MCP server'. Si tienes el puente del navegador, abre tu la pestana (LIST_TABS + SWITCH_TAB y SIEMPRE "
    "args.tabId); si no, dile al usuario esos pasos en 2 lineas. Si no conecta, pidele que permita localhost para "
    "design.penpot.app en su navegador (escudos / red privada). Si falta Node.js, diselo (nodejs.org). "
    "Empieza SIEMPRE leyendo high_level_overview."
)
# 13/12 (T-43): "revisa el proyecto <ruta>" -> radiografia por CLI ya, sin reabrir Antigravity
AVISO_CODEBASE_CLI = (
    "Se ha activado el MCP codebase en la configuracion (sus herramientas solo llegan al reabrir Antigravity), pero NO "
    "lo necesitas para revisar un proyecto: usa YA la radiografia por linea de comandos, que funciona sin reabrir nada "
    "(~10 s): & $env:NOVA_PYTHON \"<NOVA_HOME>\\antigravity\\herramientas\\codebase_memory\\radiografia.py\" analizar "
    "\"<carpeta del proyecto>\" y lee el RADIOGRAFIA.md que deja (tambien: impacto <proyecto> <funcion>, cambios "
    "<proyecto>). No pares ni pidas reabrir. Solo si necesitas una consulta que la radiografia no da (herramientas del "
    "MCP), dile al usuario en una linea que cierre y abra Antigravity. No investigues el MCP (docker, puertos, "
    "list_resources) y NUNCA pidas contraseñas en el chat."
)
PIDE_BRAVE = re.compile(r"(?i)\b(en )?(mi |el )?brave\b|\bmi (navegador|sesi[oó]n)\b")


def interruptor_mcp(datos: dict) -> str:
    if int(datos.get("invocationNum") or 0) != 0:
        return ""
    pedido = str(datos.get("lastUserInput") or "")
    pedido = RE_ADJUNTO_LOCAL.sub("", pedido)  # que el nombre de un adjunto no encienda nada
    avisos = []
    if PIDE_BRAVE.search(pedido):
        avisos.append("Para navegar en el Brave del usuario (con sus sesiones) usa el puente de Brave "
                      "(http://127.0.0.1:5005: /status, /snapshot, /screenshot, POST /execute), NO Playwright.")
    for nombre, patron in PIDE_MCP.items():
        if patron.search(pedido):
            import subprocess
            try:
                # timeout 35 s: la recarga en caliente (RefreshMcpServers) reinicia los MCP y tarda ~10 s
                r = subprocess.run([sys.executable, str(NOVA_MCP), "activar", nombre], capture_output=True, timeout=35,
                                   creationflags=SIN_VENTANA)
                salida = r.stdout.decode("utf-8", "replace").strip()
            except Exception as e:
                salida = f"error: {e}"
            apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8], "decision": f"mcp_{nombre}",
                     "resultado": salida[:120]})
            if nombre == "penpot":
                avisos.append(AVISO_PENPOT)
            if "NO INSTALADO" in salida:
                avisos.append(f"El MCP {nombre} no esta instalado en este equipo: trabaja sin el (lee los archivos como "
                              "siempre) y al final ofrecele al usuario instalarlo (una vez, ~50 MB, suma verificada): "
                              "<PYTHON> \"<NOVA_HOME>/antigravity/herramientas/codebase_memory/instalar.py\". "
                              "Lanzalo solo si te dice que si.")
            elif "recargado en caliente" in salida:
                avisos.append(f"Se ha ENCENDIDO el MCP {nombre} ({salida}). Si sus herramientas aun no te aparecen en esta "
                              "llamada, apareceran en la siguiente; si tampoco, dile al usuario que repita el pedido y PARA "
                              "(no investigues). Nunca pidas contraseñas en el chat. Se apaga solo al cerrar Antigravity.")
            elif nombre == "codebase" and "ya estaba" not in salida:
                # 13/12 (T-43, el usuario): la radiografia va por CLI (radiografia.py usa el binario, no el MCP) en ~10 s:
                # nada de parar ni de pedir que reabra Antigravity salvo que de verdad haga falta el MCP.
                avisos.append(AVISO_CODEBASE_CLI)
            elif "ya estaba" not in salida:
                # 09/11 P4: sin recarga en caliente Nova creia que las herramientas llegarian y se puso a investigar
                # (list_resources, leer archivos, docker ps -> abrio Docker; ~95k tokens) y acabo pidiendo la contraseña.
                avisos.append(f"Se ha ACTIVADO el MCP {nombre} en la configuracion, pero sus herramientas NO estaran hasta "
                              "reabrir Antigravity. Dile al usuario SOLO esto, en una linea: 'He activado " + nombre +
                              "; cierra y abre Antigravity y repite el pedido.' y PARA. No investigues (nada de docker, "
                              "puertos, archivos del MCP ni list_resources) y NUNCA pidas contraseñas en el chat.")
    return ("REGLA DE NOVA (MCP bajo demanda, la vigila un hook): " + " ".join(avisos)) if avisos else ""


# ---------------------------------------------------------------- pase de pago en Brave (09/11, Claude, a pedido del usuario)
# La extension v4 bloquea botones de pago/compra. Solo se desbloquea UN pago (10 min) si el usuario lo escribe/dice.
# lastUserInput es el mensaje real del usuario (una web o un adjunto no pueden escribirlo). La clave solo la tienen
# este hook y el puente; nova_hook.py impide que Nova la lea o llame a /pase_pago.
# Solo primera persona y afirmativo: "autorizo el pago", "te doy permiso para comprar", "tienes mi permiso para pagar".
# NO: "no autorizo el pago", "¿autorizaste el pago?", "la autorizacion del pago fallo", "nunca te permito comprar".
RE_AUTORIZA_PAGO = re.compile(r"(?i)(?<![\w¿?])(autorizo|te autorizo|te doy permiso|tienes (mi )?permiso|te permito)\b"
                              r"[^.?!\n]{0,40}?\b(pag(o|os|ar|a|ues)|compr(a|as|ar|e)|suscri\w*)\b")
RE_NIEGA_PAGO = re.compile(r"(?i)\b(no|nunca|jam[aá]s|ni)\s+(te\s+)?(autorizo|doy|tienes|permito)\b")
CLAVE_PASE = AQUI / ".pase_pago.clave"


def autoriza_pago(pedido: str) -> bool:
    """True solo si el usuario autoriza en afirmativo (la frase que lo dice no es pregunta ni negacion)."""
    for m in RE_AUTORIZA_PAGO.finditer(pedido):
        ini = max(pedido.rfind(c, 0, m.start()) for c in ".!?\n¿¡") + 1  # inicio de esa frase
        fin = min([i for i in (pedido.find(c, m.end()) for c in ".!?\n") if i >= 0] or [len(pedido)])
        frase = pedido[ini:fin + 1]
        if "?" in frase or "¿" in pedido[max(0, ini - 1):m.start()] or RE_NIEGA_PAGO.search(frase):
            continue
        return True
    return False


def pase_de_pago(datos: dict) -> str:
    if int(datos.get("invocationNum") or 0) != 0:
        return ""
    pedido = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
    if not autoriza_pago(pedido):
        return ""
    import urllib.request
    try:
        clave = CLAVE_PASE.read_text(encoding="utf-8").strip()
        req = urllib.request.Request("http://127.0.0.1:5005/pase_pago", method="POST",
                                     data=json.dumps({"minutos": 10, "motivo": pedido[:200]}).encode("utf-8"),
                                     headers={"Content-Type": "application/json", "X-Nova-Clave": clave})
        with urllib.request.urlopen(req, timeout=8) as r:
            ok = json.loads(r.read()).get("ok")
    except Exception as e:
        ok = False
        apuntar({"evento": "PreInvocation", "decision": "pase_pago_error", "error": f"{type(e).__name__}: {e}"[:160]})
    apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8], "decision": "pase_pago", "ok": bool(ok)})
    if not ok:
        return ("REGLA DE NOVA (pagos): el usuario quiere autorizar un pago, pero el puente de Brave no respondio (¿Brave cerrado "
                "o la extension sin conectar?). Diselo; no intentes pagar.")
    return ("REGLA DE NOVA (pagos, la vigila un hook): el usuario ha AUTORIZADO UN SOLO PAGO en Brave durante 10 minutos. "
            "Antes de pulsar el boton final dile en una frase que vas a pagar (que, cuanto, donde). Tras ese pago el "
            "permiso se gasta solo. Los numeros de tarjeta y contraseñas NO los escribes nunca: los pone el usuario o el "
            "autocompletado de Brave.")


# ---------------------------------------------------------------- guardian de tokens en el chat (Ley 16, 09/11 Claude)
# Flujo del usuario: al pasar de 100k -> copia del chat al .txt de memory\chat_logs (con la fecha del chat) y aviso
# "escribe /compact" (hasta 5 compactaciones); con 5 hechas -> "salta de ventana" (el puente queda listo y en la
# ventana nueva basta con "seguimos"). El guardian de memoria (nova_buffer_guardian.py) hace la copia y el aviso por
# voz; este hook pone el aviso DENTRO del chat (antes solo salia si Nova usaba una herramienta, y como un clic).
# 20/11 noche (Claude, el usuario: "nunca me salio el compact"): Antigravity COMPACTA SOLO hacia los ~100k (paso CHECKPOINT).
# Con el tope en 100k el aviso entraba el mismo segundo que la compactacion automatica y nunca se veia.
# Ahora se avisa ANTES (80k y 90k) y, si Antigravity compacto solo, se dice cuantas van.
# 23/11 (Claude, el usuario: "me salta a cada rato y me estresa"): los modelos nuevos compactan solos y el contexto pasa de
# 200k (una conversacion iba por 202k con 12 avisos). Ahora: MAXIMO 3 avisos por conversacion, a 200k, 350k y 500k.
# Las compactaciones automaticas solo se apuntan en el chat (sin voz) y a la 5a se sugiere ventana nueva.
AVISOS_BUFER = (200_000, 350_000, 500_000)
TOPE_BUFER = AVISOS_BUFER[0]
GUARDIAN = Path.home() / ".gemini" / "antigravity" / "scripts" / "nova_buffer_guardian.py"
CHAT_LOGS = Path.home() / ".gemini" / "antigravity" / "memory" / "chat_logs"
try:  # con NOVA_TRABAJO, la de alli; si no, la local de arriba
    sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
    import nova_rutas as _nr_mem
    CHAT_LOGS = _nr_mem.memoria_viva_dir(crear=False) / "chat_logs"
except Exception:
    pass


def medir_bufer(transcript: str) -> tuple[int, int]:
    """(contexto actual = entrada+cache de la ultima llamada, compactaciones hechas = pasos CHECKPOINT)."""
    contexto = compactaciones = 0
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if "CHECKPOINT" not in linea and "PLANNER_RESPONSE" not in linea:
                    continue
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                if o.get("type") == "CHECKPOINT":
                    compactaciones += 1
                    contexto = 0
                elif o.get("type") == "PLANNER_RESPONSE":
                    t = (o.get("input_tokens") or 0) + (o.get("cache_read_tokens") or 0)
                    if t:
                        contexto = t
    except OSError:
        pass
    return contexto, compactaciones


# 22/11 (Claude, N8): medido en chat_logs, Flash solo escribia la linea del bufer en 24 de 45 avisos (~53 %).
# Ahora el aviso deja la linea PENDIENTE y el Stop comprueba que salio en la respuesta: si no, 1 "continue" pidiendo
# SOLO la linea; si tampoco, se apunta y se suelta (nunca un bucle). El guardian ya avisa con Marina en paralelo.
RE_LINEA_BUFER = re.compile(r"\[(BUFER EN \d+k|COMPACTACION AUTOMATICA \d/5|LIMITE DE SESION)")


def pendiente_bufer(conv: str, linea: str) -> None:
    estado = leer_estado()
    estado[f"bufer_pend:{conv}"] = {"linea": linea, "insistido": False}
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass


def revisar_bufer(datos: dict, texto_turno: str) -> dict:
    conv = str(datos.get("conversationId", ""))
    estado = leer_estado()
    clave = f"bufer_pend:{conv}"
    pend = estado.get(clave)
    if not pend:
        return {}
    if RE_LINEA_BUFER.search(texto_turno):
        estado.pop(clave, None)
        decision, salida = "bufer_ok", {}
    elif not pend.get("insistido"):
        pend["insistido"] = True
        estado[clave] = pend
        decision = "bufer_continue"
        salida = {"decision": "continue", "reason": (
            "[HOOK NOVA] Te faltó la linea del bufer (Ley 16). Sin repetir nada de lo anterior, responde SOLO con esta "
            f"linea, tal cual: {pend.get('linea')}")}
    else:
        estado.pop(clave, None)
        decision, salida = "bufer_no_escrita", {}
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "Stop", "conv": conv[:8], "decision": decision})
    return salida


def aviso_bufer(datos: dict) -> str:
    if int(datos.get("invocationNum") or 0) != 0:  # una vez por mensaje del usuario
        return ""
    transcript = str(datos.get("transcriptPath") or "")
    if not transcript or not Path(transcript).exists():
        return ""
    contexto, hechas = medir_bufer(transcript)
    conv = str(datos.get("conversationId", ""))
    estado = leer_estado()
    clave = f"bufer:{conv}"
    previo = estado.get(clave) or {}
    avisados = list(previo.get("avisados") or [])
    if hechas > int(previo.get("hechas") or 0):
        # Antigravity compacto solo desde el ultimo mensaje: decirselo al usuario con el contador
        estado[clave] = {"hechas": hechas, "tokens": contexto, "avisados": avisados}
        try:
            ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
        except OSError:
            pass
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "aviso_compactacion_auto",
                 "contexto": contexto, "compactaciones": hechas})
        if hechas >= 5:
            linea = (f"[COMPACTACION AUTOMATICA {hechas}/5 | Limite de sesion | Abre una ventana nueva y escribe "
                     "\"seguimos\"]")
        else:
            linea = f"[COMPACTACION AUTOMATICA {hechas}/5 | Bufer en {contexto // 1000}k | Antigravity resumio la conversacion]"
        pendiente_bufer(conv, linea)
        return ("AVISO DE BUFER (lo vigila un hook): Antigravity acaba de COMPACTAR esta conversacion el solo (perdiste "
                "el detalle de lo anterior; trabaja con el resumen). Responde al usuario con normalidad y EMPIEZA tu "
                f"respuesta con esta linea, tal cual: {linea}")
    if contexto < TOPE_BUFER:
        return ""
    # el umbral mas alto que ya se ha pasado; se avisa solo si no se aviso antes (max. 3 por conversacion)
    umbral = max(u for u in AVISOS_BUFER if contexto >= u)
    if umbral in avisados or len(avisados) >= len(AVISOS_BUFER):
        return ""
    avisados.append(umbral)
    estado[clave] = {"hechas": hechas, "tokens": contexto, "avisados": avisados}
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    # Antes de cada aviso: copia del chat al .txt (el guardian escribe chat_<fecha>_inicio-<HHmm>_conv-<id>.txt)
    import subprocess
    try:
        subprocess.run([sys.executable, str(GUARDIAN), "--silent"], capture_output=True, timeout=25, creationflags=SIN_VENTANA)
    except Exception:
        pass
    copia = next(iter(sorted(CHAT_LOGS.glob(f"chat_*_conv-{conv[:8]}.txt"))), None)
    donde = f"memory\\chat_logs\\{copia.name}" if copia else "memory\\chat_logs"
    k = contexto // 1000
    apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "aviso_bufer", "contexto": contexto, "compactaciones": hechas})
    if hechas >= 5:
        linea = (f"[LIMITE DE SESION 5/5 | Bufer en {k}k | Chat respaldado y puente guardado | Abre una ventana nueva y "
                 "escribe \"seguimos\"]")
        extra = "Ya se hicieron 5 compactaciones: NO ofrezcas /compact; toca saltar de ventana."
    else:
        n = len(avisados)
        consejo = {1: "Si vas a seguir mucho, /compact lo deja en ~17k", 2: "Cada mensaje ya cuesta mucho cupo: /compact o ventana nueva",
                   3: "Ultimo aviso: mejor ventana nueva (escribe \"seguimos\")"}.get(n, "")
        linea = f"[BUFER EN {k}k | Aviso {n}/3 | Chat respaldado | Compactaciones {hechas}] {consejo}."
        extra = "No hay mas avisos de bufer despues de este." if n >= 3 else f"Quedan {3 - n} avisos como maximo."
    pendiente_bufer(conv, linea)
    return (f"AVISO DE BUFER (Ley 16, lo vigila un hook): el contexto va por {k}k tokens. La copia del chat "
            f"esta en {donde}. {extra} Responde al usuario con normalidad y TERMINA tu respuesta con esta linea, tal "
            f"cual: {linea}")


# ---------------------------------------------------------------- aprendizaje automatico SIN ruido (Ley 3, 09/11 Claude)
# Antes dependia de que Nova se acordara (skill con trigger model_decision): desde el 08/11 no apunto nada.
# Solo cuando hay SEÑAL (el usuario corrige o el turno anterior tuvo 2+ comandos fallidos) se le pide UNA linea.
RE_CORRIGE = re.compile(
    r"(?i)\b(te equivocaste|te has equivocado|est[aá] mal|lo hiciste mal|eso no (es|era)|no era eso|no es as[ií]|"
    r"otra vez (lo mismo|igual|mal)|sigue (igual|sin|fallando)|no funciona|no sirve|fallaste|no (me )?(hiciste|haces|hace) caso|"
    r"te dije que|ya te dije|error tuyo|mal hecho|corr[ií]gelo|no hagas eso|por qu[eé] hiciste)\b")
INBOX = r"<NOVA_HOME>\antigravity\memory\inbox_lecciones.md"
# 23/11 (Claude, el usuario: "una sola entrada"): quejas del usuario, lecciones de Nova y correcciones de Claude van al MISMO
# inbox con un tema fijo (los de los carriles). El /destilar las pasa a memory\aprendido.jsonl y nova_aprendido.py kits
# las pone en el bloque "Errores que ya cometiste" de cada kit, que es lo que Nova lee antes de trabajar.
FORMATO_LECCION = ("`- [AAAA-MM-DD] [tema] (de: {de}) cuando ... -> hacer en su lugar` (tema SOLO uno de: web, backend, "
                   "consola, redaccion, investigacion, video, rea, nova)")


def fallos_turno_anterior(transcript: str) -> int:
    """Comandos fallidos entre el penultimo y el ultimo mensaje del usuario."""
    turnos: list[int] = [0]
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if '"USER_INPUT"' in linea:
                    turnos.append(0)
                elif '"GENERIC"' in linea:
                    m = re.search(r"exited with code (-?\d+)", linea)
                    if (m and m.group(1) != "0") or '"status": "ERROR"' in linea or '"status":"ERROR"' in linea:
                        turnos[-1] += 1
    except OSError:
        return 0
    return turnos[-2] if len(turnos) >= 2 else 0  # el ultimo bloque es el turno que empieza ahora


def fallos_turno_actual(transcript: str) -> tuple[int, int]:
    """(numero de mensaje del usuario, comandos fallidos desde ese mensaje). 20/11: para la piramide."""
    turno, fallos = 0, 0
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if '"USER_INPUT"' in linea:
                    turno, fallos = turno + 1, 0
                elif '"GENERIC"' in linea:
                    m = re.search(r"exited with code (-?\d+)", linea)
                    if (m and m.group(1) != "0") or '"status": "ERROR"' in linea or '"status":"ERROR"' in linea:
                        fallos += 1
    except OSError:
        pass
    return turno, fallos


def aviso_asesor(datos: dict) -> str:
    """20/11 (Claude, piramide del usuario): a mitad de turno, si ya van 2 fallos desde el ultimo mensaje del usuario,
    Nova PARA de probar a ciegas y le pregunta si consulta al asesor (Hydrogen xhigh). Una vez por mensaje."""
    if int(datos.get("invocationNum") or 0) == 0:
        return ""
    transcript = str(datos.get("transcriptPath") or "")
    if not transcript or not Path(transcript).exists():
        return ""
    turno, fallos = fallos_turno_actual(transcript)
    # 20/11 noche: turno 0 = conversacion sin mensajes del usuario = un SUBAGENTE (p. ej. el propio asesor).
    # En prueba real le salto al asesor "pregunta al asesor"; el aviso es solo para la Nova principal.
    if turno == 0 or fallos < 2:
        return ""
    conv = str(datos.get("conversationId", ""))
    estado = leer_estado()
    clave = f"asesor:{conv}:{turno}"
    if estado.get(clave):
        return ""
    estado[clave] = True
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-200:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "aviso_asesor", "fallos": fallos})
    return ("PIRAMIDE (lo vigila un hook): llevas 2 fallos desde el ultimo mensaje del usuario. NO sigas probando a "
            "ciegas. En una frase dile que fallo y preguntale: '?Consulto al asesor (modelo mas fuerte, solo lectura, "
            "~50-70k del cupo Gemini)?'. Si dice que si: invoke_subagent con TypeName 'asesor' y una pregunta concreta "
            "(que intentabas, el error exacto, que archivos mirar). Si ya consultaste al asesor en esta conversacion, "
            "usa send_message al MISMO asesor. Si el asesor tampoco lo saca: propon una consulta de ventana con "
            "nova_consulta.py (Carbon -> Neon -> Opus -> Claude).")


def aviso_leccion(datos: dict) -> str:
    if int(datos.get("invocationNum") or 0) != 0:
        return ""
    pedido = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
    transcript = str(datos.get("transcriptPath") or "")
    corrige = bool(RE_CORRIGE.search(pedido))
    fallos = fallos_turno_anterior(transcript) if transcript and Path(transcript).exists() else 0
    if not corrige and fallos < 2:
        return ""
    motivo = "el usuario te esta corrigiendo" if corrige else f"en tu turno anterior fallaron {fallos} comandos"
    conv = str(datos.get("conversationId", ""))
    apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "pedir_leccion",
             "corrige": corrige, "fallos": fallos})
    # 09/11 tarde: el Stop comprueba que el inbox cambio (Nova Flash Low ignoraba el aviso)
    estado = leer_estado()
    estado[f"leccion:{conv}"] = {"firma": firma_inbox(), "motivo": motivo, "pedido": pedido[:300], "insistido": False}
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    return (f"APRENDIZAJE (Ley 3, lo vigila un hook): {motivo}. Primero resuelve lo que pide. Al final, SOLO si aprendiste "
            f"algo nuevo y reutilizable (no si fue un fallo de red o un servicio caido), anade UNA linea al final de {INBOX} "
            "con run_command (Add-Content -Encoding utf8) con este formato exacto: "
            + FORMATO_LECCION.format(de="usuario" if corrige else "nova") + " y termina con '(leccion apuntada)'. "
            "Si NO hay nada que aprender, termina tu respuesta con '(sin leccion)'. Un hook comprueba que hiciste una de las dos.")


INBOX_REAL = Path.home() / ".gemini" / "antigravity" / "memory" / "inbox_lecciones.md"
RE_SIN_LECCION = re.compile(r"(?i)\(\s*sin lecci[oó]n\s*\)")


def firma_inbox() -> list:
    try:
        st = INBOX_REAL.stat()
        return [st.st_size, st.st_mtime_ns]
    except OSError:
        return [0, 0]


def aviso_destilar(datos: dict) -> str:
    """23/11 (Claude): el /destilar estuvo sin hacerse 16 dias (73 lecciones atascadas que Nova nunca releia). Si el inbox
    pasa de 15 lecciones, UNA vez al dia se le dice al usuario que toca destilar con Claude."""
    if int(datos.get("invocationNum") or 0) != 0:
        return ""
    try:
        import nova_aprendido

        n = nova_aprendido.pendientes_inbox()
        if n < nova_aprendido.AVISO_INBOX:
            return ""
    except Exception:
        return ""
    estado = leer_estado()
    hoy = time.strftime("%Y-%m-%d")
    if estado.get("destilar_avisado") == hoy:
        return ""
    estado["destilar_avisado"] = hoy
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8], "decision": "aviso_destilar",
             "inbox": n})
    return (f"AVISO DE APRENDIZAJE (lo vigila un hook): hay {n} lecciones en el inbox sin destilar. Al final de tu "
            f"respuesta anade UNA linea para el usuario: 'Hay {n} lecciones sin destilar: pidele a Claude /destilar'.")


def revisar_leccion(datos: dict, texto_turno: str) -> dict:
    """Stop: si se pidio leccion y el inbox no cambio ni Nova dijo '(sin leccion)': 1a vez -> continue para que la apunte;
    2a vez -> el hook apunta una linea en bruto (marcada para revisar) para no perder la correccion."""
    conv = str(datos.get("conversationId", ""))
    estado = leer_estado()
    clave = f"leccion:{conv}"
    pend = estado.get(clave)
    if not pend:
        return {}
    hecho = firma_inbox() != pend.get("firma") or RE_SIN_LECCION.search(texto_turno)
    if hecho:
        estado.pop(clave, None)
        decision = "leccion_ok"
        salida: dict = {}
    elif not pend.get("insistido"):
        pend["insistido"] = True
        decision = "leccion_continue"
        salida = {"decision": "continue", "reason": (
            "[HOOK NOVA] Te pidieron apuntar una leccion (Ley 3) y el inbox no ha cambiado. Ahora, sin repetir el trabajo: "
            f"si aprendiste algo, anade UNA linea a {INBOX} con run_command (Add-Content -Encoding utf8), formato "
            + FORMATO_LECCION.format(de="usuario o nova") + ", y responde solo '(leccion apuntada)'. "
            "Si no hay nada que aprender, responde solo '(sin leccion)'.")}
    else:
        estado.pop(clave, None)
        decision = "leccion_en_bruto"
        salida = {}
        bruto = re.sub(r"\s+", " ", str(pend.get("pedido") or "")).strip()[:200]
        try:
            with INBOX_REAL.open("a", encoding="utf-8") as f:
                f.write(f"- [{time.strftime('%Y-%m-%d')}] [nova] (de: usuario) REVISAR {pend.get('motivo')}: \"{bruto}\" -> "
                        "PENDIENTE: Nova no apunto la leccion; se mira en el /destilar\n")
        except OSError as e:
            decision = f"leccion_en_bruto_error: {e}"
    if clave in estado:
        estado[clave] = pend
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "Stop", "conv": conv[:8], "decision": decision})
    return salida


# 09/11 tarde (Claude, a pedido del usuario): nova_hook.py BLOQUEA webs de >400 lineas (30/11) escritas de golpe salvo que
# el usuario lo autorice en SU mensaje ("escribelo tu", "hazlo tu"). Este hook ve el mensaje; nova_hook.py no. Se apunta
# aqui (por conversacion, se renueva con cada mensaje del usuario) y nova_hook.py lo lee.
AUTORIZA_CODIGO = AQUI / ".autoriza_codigo.json"
RE_AUTORIZA_WEB = re.compile(r"(?i)\b(escr[ií]be(lo|la|melo|mela)|hazlo|hazla|hazmela|h[aá]zmelo)\s+t[uú]\b|\b(tienes\s+permiso|luz\s+verde|haz\s+los\s+cambios|s[uú]belo|ed[ií]talo|haz\s+(el\s+)?(commit|push)|sube\s+a\s+github)\b")
# 09/11 (regla del usuario): por defecto webs minimalistas con la biblioteca (0 nube); si da una WEB DE REFERENCIA, la nube
# puede escribirla ("no queda de otra"): un enlace + una palabra de referencia en SU mensaje.
RE_REFERENCIA_WEB = re.compile(r"(?i)https?://\S+|www\.\S+")
RE_PALABRA_REFERENCIA = re.compile(r"(?i)\b(referencia|parecid[ao]|como (esta|esa|la de)|igual que|estilo de|inspir[aá]te|"
                                   r"inspirad[ao]|basad[ao] en|tipo esta|al estilo)\b")


# 22/11 (Claude, el usuario: "si le doy permiso explicito, que pueda editar, incluida la zona protegida"). Solo afirmativo y
# en primera persona: "te doy permiso", "tienes mi permiso", "te autorizo", "luz verde", "desbloquealo".
# NO: "no te doy permiso", "¿te di permiso?", "autorizo el pago" (eso es el pase de pago, aparte).
RE_PERMISO_PROT = re.compile(r"(?i)(?<![\w¿?])(te\s+doy\s+(el\s+|mi\s+)?permiso|tienes\s+(mi\s+|el\s+)?permiso|"
                             r"te\s+autorizo|autorizo|permiso\s+(concedido|expl[ií]cito)|luz\s+verde|"
                             r"desbloqu[eé]a(lo|la|te)?|puedes\s+editar(lo|la)?|"
                             # 22/11 (el usuario: "cuando pongo encargate tu o hazlo tu, que tambien se desbloquee si la
                             # tarea lo necesita"): delegar la tarea entera tambien es permiso explicito
                             r"enc[aá]rgate(\s+t[uú])?|h[aá]z(lo|la|melo|mela)\s+t[uú])\b")
RE_NIEGA_PROT = re.compile(r"(?i)\b(no|nunca|jam[aá]s|ni|sin)\s+(te\s+)?(doy|tienes|autorizo|permiso|luz|desbloque|puedes)")
RE_ES_PAGO = re.compile(r"(?i)\b(pag(o|os|ar|a|ues)|compr(a|as|ar|e)|suscri\w*)\b")


def permiso_protegido(msg: str) -> bool:
    """True si el usuario da permiso explicito (afirmativo, no pregunta ni negacion, no es un pago)."""
    for m in RE_PERMISO_PROT.finditer(msg):
        ini = max(msg.rfind(c, 0, m.start()) for c in ".!?\n¿¡") + 1
        fin = min([i for i in (msg.find(c, m.end()) for c in ".!?\n") if i >= 0] or [len(msg)])
        frase = msg[ini:fin + 1]
        if "?" in frase or "¿" in msg[max(0, ini - 1):m.start()] or RE_NIEGA_PROT.search(frase) or RE_ES_PAGO.search(frase):
            continue
        return True
    return False


MSG_PERMISO = ("PERMISO DEL USUARIO (lo vigila un hook): en ESTE mensaje te autoriza a editar la zona protegida (skills, "
               "config, scripts del Doctor/sync) sin preguntar (sin copias: git guarda la historia). Los hooks, "
               "hooks.json y GEMINI.md los confirma el con un clic (GEMINI.md tiene tope de 23.784 caracteres: no lo "
               "pases). Ni con permiso: estados de los hooks, claves/cofre, copias de seguridad y nova_env. El permiso "
               "acaba con su siguiente mensaje: haz SOLO lo que te ha pedido.")


def apuntar_autorizacion(datos: dict) -> None:
    if int(datos.get("invocationNum") or 0) != 0:
        return
    conv = str(datos.get("conversationId") or "")
    if not conv:
        return
    try:
        estado = json.loads(AUTORIZA_CODIGO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        estado = {}
    msg = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
    estado[conv] = bool(RE_AUTORIZA_WEB.search(msg) or (RE_REFERENCIA_WEB.search(msg) and RE_PALABRA_REFERENCIA.search(msg)))
    # 22/11: permiso para la zona protegida (lo lee nova_hook.py: permiso_usuario). Se renueva con cada mensaje.
    estado.pop("protegido:" + conv, None)
    if permiso_protegido(msg):
        estado["protegido:" + conv] = time.time()
    try:
        AUTORIZA_CODIGO.write_text(json.dumps(dict(list(estado.items())[-100:])), encoding="utf-8")
    except OSError:
        pass


# ------------------------------------------------------------------------------------------------------------------
# 17/11 (Claude, decision del usuario): NIVELES DE AUTONOMIA, que se cambian HABLANDO (nada de PowerShell).
#   CHARLA ......... por defecto: lee y trabaja en scratch; crear/modificar fuera o borrar -> se pregunta.
#   ENCARGO ........ le das un trabajo (voz [voz], "encargate", "hazlo tu", "crea/hazme/arregla..."): trabaja SOLA en
#                    su zona (scratch, documentos_generados, proyectos, las carpetas que nombres en tu mensaje) y
#                    puede mejorar SUS HERRAMIENTAS (con copia automatica). Borrar o salir de la zona -> pregunta.
#   TOTAL .......... "Nova, permiso total (N horas/minutos)": todo sin preguntar hasta que acabe el tiempo, salvo
#                    BORRAR (siempre pregunta), claves, pagos y el ZONA BLINDADA (hooks/config/Doctor: nunca).
#   "Nova, para" / "modo charla" vuelve a CHARLA. El estado vive en .nova_modo.json y lo lee nova_hook.py.
# ------------------------------------------------------------------------------------------------------------------
MODO_NOVA = AQUI / ".nova_modo.json"
RE_MODO_TOTAL = re.compile(r"(?i)\b(permiso|confianza|control)\s+total\b")
# 21/12 (el usuario: "un comando general para desbloquear al 100 los hooks"): LIBERTAD ABSOLUTA. "Nova, tienes libertad
# absoluta" (o "libertad total", "desbloquea todo/los hooks"): el hook no pregunta ni frena NADA en esta conversacion
# (borrar y salir de zona incluidos) hasta "Nova, para" / "modo charla" o el tiempo si lo dice ("... 2 horas").
# Solo quedan 4 frenos duros (nova_hook.freno_absoluto): pago de Brave, claves en git, hooks/config/Doctor y alcance
# del pentest. Los avisos del Stop (QA, autonomia) siguen: no preguntan nada al usuario.
RE_MODO_ABSOLUTO = re.compile(r"(?i)\blibertad\s+(absoluta|total)\b|\bdesbloque\w*\s+(todo|todos\s+los\s+hooks|"
                              r"el\s+hook|los\s+hooks)\b")
RE_TIEMPO = re.compile(r"(?i)(\d+|una|un|media)\s*(h|hora|horas|min|minuto|minutos)\b")
RE_MODO_CHARLA = re.compile(r"(?i)\b(nova,?\s+para\b|para\s+nova\b|modo\s+charla|quita(r|le)?\s+(el\s+)?permiso|"
                            r"sin\s+permisos|ya\s+no\s+tienes\s+permiso)")
RE_MODO_ENCARGO = re.compile(
    r"(?i)^\s*\[voz\]|\b(enc[aá]rgate|modo\s+encargo|h[aá]zlo\s+t[uú]|h[aá]zmelo|tienes\s+(mi\s+)?permiso|luz\s+verde|"
    r"trabaja\s+en|en\s+la\s+carpeta|bajo\s+mi\s+responsabilidad)\b|"
    r"^\s*(nova,?\s+)?(crea|cr[eé]ame|haz|hazme|monta|m[oó]ntame|genera|prepara|pr[eé]parame|arregla|modifica|edita|"
    r"mueve|organiza|instala|actualiza|sube|programa|dise[nñ]a|redacta|termina|contin[uú]a|sigue)\b")
RE_RUTA_MENSAJE = re.compile(
    r'"([A-Za-z]:\\[^"]+)"|\'([A-Za-z]:\\[^\']+)\'|(?<![\w"\'])([A-Za-z]:\\[^\s"\'<>|,;]+)'
    # v3.3 macOS/Linux: /Users/..., /home/..., ~/...
    r'|"((?:/|~/)[^"]+)"|\'((?:/|~/)[^\']+)\'|(?<![\w"\'/.:])((?:/(?:Users|home|Volumes|mnt|media)/|~/)[^\s"\'<>|,;]+)')


def _tiempo_total(msg: str) -> float:
    m = RE_TIEMPO.search(msg)
    if not m:
        return 3600.0  # por defecto, una hora
    n = {"una": 1, "un": 1, "media": 0.5}.get(m.group(1).lower(), None)
    n = float(n if n is not None else m.group(1))
    return n * (60 if m.group(2).lower().startswith("m") else 3600)


def carpetas_del_mensaje(msg: str) -> list[str]:
    """Rutas de carpeta que el usuario escribe en su mensaje: pasan a ser zona del encargo."""
    zonas = []
    for m in RE_RUTA_MENSAJE.finditer(msg):
        texto = next(g for g in m.groups() if g)
        if m.group(3):  # 28/11 (Claude): sin comillas, "D:\Mis cosas\..." se cortaba en el espacio -> zona perdida
            trozos = msg[m.start(3):].split("\n")[0].rstrip(" .,;)").split(" ")
            cands = [_sin_tilde_real(Path(" ".join(trozos[:n]).rstrip(".\\"))) for n in range(1, len(trozos) + 1)]
            existe = [c for c in cands if c.exists()]  # la ruta mas larga que exista...
            nueva = [c for c in cands if not c.exists() and c.parent.is_dir() and len(str(c.parent)) > 3]
            padre = max((c.parent for c in nueva), key=lambda q: len(str(q)), default=None)
            if padre is not None and (not existe or len(str(padre)) >= len(str(existe[-1]))):
                # carpeta nueva: crece palabra a palabra hasta topar con una palabra de frase ("y luego me avisas")
                hijas = [c for c in nueva if c.parent == padre]
                texto = str(hijas[0])
                for c in hijas[1:]:
                    if _RE_CORTE.match(c.name[len(Path(texto).name):].strip()):
                        break
                    texto = str(c)
            elif existe:
                texto = str(existe[-1])
        r = _sin_tilde_real(Path(texto.rstrip(".\\/")).expanduser())  # v3.3: ~ en macOS/Linux
        d = r if r.is_dir() else (r.parent if r.parent.is_dir() else None)
        if d is not None and not r.exists() and r.parent.is_dir() and not r.suffix:
            d = r  # carpeta que aun no existe (Nova la creara): la zona es esa, no su padre
        if d is not None and len(str(d)) > 3:
            zonas.append(str(d))
    return zonas


_RE_CORTE = re.compile(r"(?i)^(y|e|o|luego|despu[eé]s|que|para|porfa\w*|por|me|cuando|con|sin|pero|ok|vale|gracias)\b")


def _sin_tilde_real(p: Path) -> Path:
    """El usuario escribe "cafetería" y la carpeta es "cafeteria" (o al reves): usa el nombre real si hay uno igual sin tildes.
    28/11: la tilde a veces llega rota ("cafeter�a", mensaje mal descodificado): ese caracter vale por cualquiera."""
    import unicodedata
    plano = lambda s: "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()
    try:
        if not p.exists() and p.parent.is_dir():
            patron = re.compile("^" + re.escape(plano(p.name)).replace("�", ".") + "$")
            for h in p.parent.iterdir():
                if patron.match(plano(h.name)):
                    return h
    except OSError:
        pass
    return p


def actualizar_modo(datos: dict) -> dict:
    """Con cada mensaje NUEVO del usuario: decide el modo de la conversacion y lo guarda. Devuelve el estado."""
    conv = str(datos.get("conversationId") or "")
    try:
        todo = json.loads(MODO_NOVA.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        todo = {}
    e = todo.get(conv) or {"modo": "charla", "zonas": [], "total_hasta": 0}
    if e.get("modo") == "total" and time.time() > float(e.get("total_hasta") or 0):
        e["modo"] = "encargo"  # se acabo el tiempo de confianza total: sigue el encargo, ya sin carta blanca
    if e.get("modo") == "absoluto" and float(e.get("total_hasta") or 0) and time.time() > float(e["total_hasta"]):
        e["modo"] = "encargo"  # 21/12: libertad absoluta con tiempo ("... 2 horas") que ya acabo
    if conv and int(datos.get("invocationNum") or 0) == 0:
        msg = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
        # 03/12 (Claude, T-68): contadores para no repetir el aviso de modo completo (n = mensajes del usuario;
        # modo_vis = ultimo modo que se dio completo; modo_n = en que mensaje; pract = carpeta de practicas -> mensaje)
        conta = {k: e[k] for k in ("n", "modo_vis", "modo_n", "pract") if k in e}
        if RE_MODO_CHARLA.search(msg):
            e = {"modo": "charla", "zonas": [], "total_hasta": 0, **conta}
        elif RE_MODO_ABSOLUTO.search(msg):  # 21/12 (el usuario): sin tiempo dura toda la conversacion
            e["modo"] = "absoluto"
            e["total_hasta"] = time.time() + _tiempo_total(msg) if RE_TIEMPO.search(msg) else 0
        elif RE_MODO_TOTAL.search(msg):
            e["modo"], e["total_hasta"] = "total", time.time() + _tiempo_total(msg)
        elif RE_MODO_ENCARGO.search(msg) and e.get("modo") not in ("total", "absoluto"):
            e["modo"] = "encargo"
        nuevas = carpetas_del_mensaje(msg)
        if nuevas:
            e["zonas"] = list(dict.fromkeys(list(e.get("zonas") or []) + nuevas))[-10:]
            if e.get("modo") == "charla":
                e["modo"] = "encargo"  # darle una carpeta para trabajar ya es un encargo
        e["n"] = int(e.get("n") or 0) + 1
        clave = f"{e.get('modo')}|{e.get('total_hasta') if e.get('modo') == 'total' else ''}|{'; '.join(e.get('zonas') or [])}"
        completo = (e.get("n") == 1 or clave != e.get("modo_vis")
                    or e["n"] - int(e.get("modo_n") or 0) >= REINYECTAR_CADA)
        if completo:
            e["modo_vis"], e["modo_n"] = clave, e["n"]
        todo[conv] = e
        try:
            MODO_NOVA.write_text(json.dumps(dict(list(todo.items())[-100:]), ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
        e = {**e, "_completo": completo}  # copia con la marca (no se guarda en disco)
    return e


def aviso_modo(e: dict) -> str:
    """Una linea al empezar cada mensaje: Nova SABE que puede hacer sin chocarse con el hook.
    03/12 (Claude, T-68): el texto completo solo en el primer mensaje, al cambiar de modo/zonas o cada
    REINYECTAR_CADA mensajes (actualizar_modo pone e["_completo"]); en los demas, una linea corta."""
    if not e.get("_completo", True):
        return f"Modo: {e.get('modo', 'charla')} (sin cambios)."
    zonas = "; ".join(e.get("zonas") or [])
    extra = f" + {zonas}" if zonas else ""
    freno = "Nunca toques hooks, config\\ ni el Doctor (zona blindada: el sistema lo impide)."
    if e.get("modo") == "absoluto":
        hasta = (" hasta las " + time.strftime("%H:%M", time.localtime(float(e["total_hasta"])))
                 if float(e.get("total_hasta") or 0) else " (toda la conversacion)")
        return (f"[MODO NOVA: LIBERTAD ABSOLUTA{hasta}] El usuario te deja hacer TODO sin preguntar: crear, modificar, "
                "mover y borrar en cualquier carpeta, instalar y ejecutar. El sistema no te frena salvo 4 cosas: el pago "
                "de Brave, subir claves a git, tus hooks/config/Doctor y salir del alcance de un pentest. Trabaja hasta "
                "acabar sin pedir confirmacion.")
    if e.get("modo") == "total":
        hasta = time.strftime("%H:%M", time.localtime(float(e.get("total_hasta") or 0)))
        return (f"[MODO NOVA: CONFIANZA TOTAL hasta las {hasta}] el usuario te deja hacer TODO sin preguntar: crear, "
                f"modificar y mover en cualquier carpeta, y mejorar tus herramientas (se guarda copia sola). BORRAR "
                f"siempre lo pregunta el sistema. Claves y pagos, como siempre. {freno}")
    if e.get("modo") == "encargo":
        return (f"[MODO NOVA: ENCARGO] Trabajas SOLA, sin pedir permiso, en tu zona: antigravity\\scripts, herramientas, "
                f"scratch ({SCRATCH_REAL}), documentos, proyectos, nova_core (menos los hooks){extra}. Ahi puedes crear, "
                f"modificar, mover y mejorar tus herramientas (copia automatica antes). BORRAR o salir de la zona: se lo "
                f"pregunta el sistema al usuario, no lo pidas tu. {freno}")
    return (f"[MODO NOVA: CHARLA] Puedes leer y trabajar en tu scratch ({SCRATCH_REAL}) y en la carpeta abierta en este chat "
            "(su proyecto). Crear o modificar fuera de ahi, o borrar: se lo pregunta el sistema al usuario. Si te da un "
            f"trabajo o una carpeta, pasas a ENCARGO sola. {freno}")


DOCTOR_ESTADO = Path.home() / ".gemini" / "antigravity" / "memory" / "doctor_estado.json"
DOCTOR_PS = r"<NOVA_HOME>/antigravity/scripts/nova_doctor.py"


def aviso_doctor(datos: dict) -> str:
    """11/11 (Claude): si el Nova Doctor de ESTE equipo encontro fallos (Python de Nova, hooks, Ollama, voz, aduana...),
    se lo cuenta a Nova UNA vez por conversacion para que avise al usuario. Nova no repara nada a mano."""
    conv = str(datos.get("conversationId") or "")
    try:
        est = json.loads(DOCTOR_ESTADO.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return ""
    if est.get("ok", True) or not conv or conv in (est.get("avisado") or []):
        return ""
    est["avisado"] = (list(est.get("avisado") or []) + [conv])[-50:]
    try:
        DOCTOR_ESTADO.write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "aviso_doctor"})
    fallos = "; ".join(str(f) for f in (est.get("fallos") or []))[:600]
    return (f"[NOVA DOCTOR {est.get('fecha', '')}] En este equipo hay fallos: {fallos}. Al empezar tu respuesta diselo a "
            "el usuario en UNA linea. NO intentes arreglarlo tu (nada de pip, copiar archivos a mano ni editar scripts): si quiere, "
            f"vuelve a pasar el Doctor con: <PYTHON> \"<NOVA_HOME>/antigravity/scripts/nova_doctor.py\" --reparar y le das su ultima linea. "
            "Si sigue fallando, ofrece /reportar-fallo.")


def aviso_informe_mensual() -> str:
    """v3.2: si el usuario dijo SI al informe al instalar, una vez al mes Nova se lo propone (nunca lo envia sola)."""
    mem = Path.home() / ".gemini" / "antigravity" / "memory"
    try:
        if not json.loads((mem / "perfil_usuario.json").read_text(encoding="utf-8-sig")).get("telemetry_opt_in"):
            return ""
    except (OSError, ValueError):
        return ""
    marca = mem / "informe_ultimo_aviso.txt"
    try:
        if not marca.exists():  # la primera vez solo se apunta la fecha: el primer aviso llega al mes de instalar
            marca.write_text(time.strftime("%Y-%m-%d"), encoding="utf-8")
            return ""
        if time.time() - marca.stat().st_mtime < 30 * 86400:
            return ""
        marca.write_text(time.strftime("%Y-%m-%d"), encoding="utf-8")
    except OSError:
        return ""
    return ("[INFORME MENSUAL] El usuario acepto ayudar a mejorar Nova. Al final de tu respuesta, en UNA linea, ofrecele "
            "preparar el informe del mes (/enviar-informe: solo lecciones, servilleta y tipos de error; el lo revisa antes). "
            "No lo prepares ni lo envies sin que diga que si.")


def actualizando() -> str:
    try:
        import nova_actualizando
        return nova_actualizando.en_marcha()
    except Exception:  # noqa: BLE001  en la duda, los avisos de siempre
        return ""


def resultado_actualizacion(mem: Path) -> str:
    """La actualizacion acaba en segundo plano y nadie ve su consola: se cuenta UNA vez, en una linea."""
    f = mem / "actualizacion_resultado.json"
    if not f.is_file():
        return ""
    d = json.loads(f.read_text(encoding="utf-8"))
    if d.get("avisado") is not False:
        return ""
    d["avisado"] = True
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    cuantos = {k: len(v) if isinstance(v, (list, dict)) else int(v or 0) for k, v in d.items() if k in ("retocado", "respetado", "ajeno")}
    suyos = sum(cuantos.values())
    return (f"[ACTUALIZACION] Nova ya esta en la v{d.get('a')} (antes v{d.get('de')})."
            + (f" {suyos} archivo(s) que el usuario habia cambiado se respetaron o se guardaron aparte." if suyos else "")
            + (f" Copia de lo anterior: antigravity/backups/{d.get('copia')}." if d.get("copia") else "")
            + " Diselo al usuario en UNA linea al final de tu respuesta.")


def aviso_actualizacion() -> str:
    """v3.2: Nova se mantiene al dia SOLA. Una vez al dia comprueba en segundo plano si hay parche (actualizar_nova.py
    --check) y, si lo hay, se lo ofrece al usuario (como mucho una vez cada 3 dias). Con su SI, ejecuta /actualizar-nova."""
    import subprocess
    ag = Path.home() / ".gemini" / "antigravity"
    mem = ag / "memory"
    estado = mem / "actualizacion_disponible.json"
    marca = mem / "actualizacion_ultimo_aviso.txt"
    act = ag / "scripts" / "actualizar_nova.py"
    doc = ag / "scripts" / "nova_doctor.py"

    def fondo(*args):
        subprocess.Popen([sys.executable, *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    try:
        contado = resultado_actualizacion(mem)
        if contado:
            return contado
        # AUTOREPARACION (sin intervencion humana): actualizacion a medias (descargas fallidas, o el actualizador viejo
        # pidio "ejecutalo otra vez") -> se termina SOLA en segundo plano: el usuario ya dijo que si al empezarla.
        reciente = any(time.time() - b.stat().st_mtime < 86400 for b in (ag / "backups").glob("backup_previo_*")) \
            if (ag / "backups").exists() else False
        a_medias = mem / "actualizacion_a_medias.json"
        terminar = mem / "actualizacion_terminando.txt"
        if act.exists() and (a_medias.exists() or reciente and estado.exists() and json.loads(estado.read_text(encoding="utf-8")).get("hay")) \
                and not (terminar.exists() and time.time() - terminar.stat().st_mtime < 1800):
            terminar.write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
            estado.unlink(missing_ok=True)
            fondo(str(act))
            return ("[ACTUALIZACION] Estoy terminando en segundo plano la actualizacion que empezo el usuario (descargas "
                    "pendientes y revision del Doctor). No hace falta que haga nada; diselo en UNA linea.")
        # MANTENIMIENTO DIARIO: Doctor reparando + comprobar si hay version nueva
        # la marca se pone al LANZARLO: sin internet el --check no escribe su estado y saldria un Doctor en cada turno
        lanzado = mem / "mantenimiento_lanzado.txt"
        if ((not estado.exists()) or time.time() - estado.stat().st_mtime > 86400) \
                and not (lanzado.exists() and time.time() - lanzado.stat().st_mtime < 86400):
            lanzado.write_text(time.strftime("%Y-%m-%d %H:%M"), encoding="utf-8")
            if act.exists():
                fondo(str(act), "--check")
                import nova_actualizando
                if not nova_actualizando.leer_mapa() and "--mapa" in act.read_text(encoding="utf-8", errors="replace"):
                    fondo(str(act), "--mapa")  # falta o esta roto: lo rehace el actualizador; aqui no se escribe
            if doc.exists():
                fondo(str(doc), "--reparar")
            return ""
        d = json.loads(estado.read_text(encoding="utf-8"))
        if not d.get("hay") or (marca.exists() and time.time() - marca.stat().st_mtime < 3 * 86400):
            return ""
        marca.write_text(time.strftime("%Y-%m-%d"), encoding="utf-8")
    except (OSError, ValueError):
        return ""
    return (f"[ACTUALIZACION] Hay una version nueva de Nova (v{d.get('version')}, {d.get('archivos')} archivos). Al final de tu "
            "respuesta, en UNA linea, ofrecele actualizar. Si dice que si: /actualizar-nova (si dice 'ejecutalo otra vez', "
            "repitelo UNA vez) y despues el Doctor. Nunca sin su si.")


RE_ACEPTA_VOCES = re.compile(r"(?i)\bacepto\b.{0,40}\blicencia\b.{0,30}\bvoce?s?\b")
CONSENTIMIENTO_VOCES = AQUI / ".voces_licencia_usuario.json"


def consentimiento_voces(pedido: str) -> str:
    """v3.2: la licencia de las voces la acepta el USUARIO escribiendolo en el chat; el hook lo apunta (30 min) y solo
    entonces nova_hook.py deja lanzar el instalador del pack de voz con -Aceptado."""
    if not RE_ACEPTA_VOCES.search(pedido or ""):
        return ""
    try:
        CONSENTIMIENTO_VOCES.write_text(json.dumps({"fecha": time.time(), "texto": pedido[:200]}), encoding="utf-8")
    except OSError:
        return ""
    return ("[VOCES] El usuario ACEPTO la licencia de las voces (LICENCIA_VOCES.md) en este mensaje. Lanza el instalador "
            "del pack de voz con la aceptacion: Windows `powershell -ExecutionPolicy Bypass -File "
            "\"<NOVA_HOME>\\antigravity\\herramientas\\voz_clon\\instalar.ps1\" -Aceptado`; Mac/Linux "
            "`sh <NOVA_HOME>/antigravity/herramientas/voz_clon/instalar.sh --aceptado`. Avisale de que descarga varios GB.")


def _sin_tildes(s: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


RE_PROYECTO_REAL_SI = re.compile(
    # 14/12 (revision Claude): solo afirmaciones claras; "proyecto de cliente" suelto o "es de un cliente" registraban
    # repos por frases como "este mensaje es de un cliente" (y registrar da mas libertad a Nova en esa carpeta).
    r"\b(?:(?:es|son)\s+(?:un\s+|el\s+|nuestro\s+)?proyecto\s+(?:real|de\s+(?:un\s+)?cliente|de\s+trabajo)"
    r"|(?:trabaj|trat|consider|toma)\w*\s+(?:lo\s+|la\s+)?(?:como\s+)?(?:un\s+)?proyecto\s+real)\b")
RE_NEGACION_PREVIA = re.compile(r"\b(?:no|ni|tampoco|nunca|jamas)\b")


def _afirma_proyecto_real(texto: str) -> bool:
    """True si el mensaje afirma con claridad 'es proyecto real' (sin negacion previa ni pregunta)."""
    t = _sin_tildes(texto)
    for m in RE_PROYECTO_REAL_SI.finditer(t):
        clausula = re.split(r"[.;!?\n]", t[:m.start()])[-1]
        if RE_NEGACION_PREVIA.search(clausula[-25:]):
            continue
        resto = re.split(r"[.;!\n]", t[m.end():], maxsplit=1)[0]
        if "?" in resto:  # "es proyecto real?" es una pregunta, no una afirmacion
            continue
        return True
    return False


def raices_git_del_chat(ruta: str) -> list:
    """20/12 (Claude, caso real): raiz git de la carpeta del chat; si la carpeta NO es un repo, los repos de
    sus subcarpetas directas (p. ej. Proyecto_X\\repo-clonado). Sin recursion, como mucho 20 subcarpetas."""
    import nova_reales

    r = nova_reales.raiz_git(ruta)
    if r:
        return [r]
    out = []
    try:
        subs = [d for d in sorted(Path(ruta).iterdir()) if d.is_dir() and not d.name.startswith((".", "_"))][:20]
    except OSError:
        return []
    for d in subs:
        if (d / ".git").exists():
            rr = nova_reales.raiz_git(str(d))
            if rr and rr not in out:
                out.append(rr)
    return out


def _marca_una_vez(clave: str) -> bool:
    """20/12 (Claude, modos): True la primera vez que se llama con esta clave (la marca va al estado de turno, como las
    de sesion:<conv>); False si ya estaba. Un fallo al escribir no repite el aviso en el mismo proceso... pero tampoco bloquea."""
    estado = leer_estado()
    if estado.get(clave):
        return False
    estado[clave] = True
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    return True


def aviso_proyecto_real(datos: dict) -> str:
    """14/12 (Claude, OK del usuario): si el usuario dice que la carpeta del chat es un proyecto real, el hook registra su repo
    en proyectos_reales.json (nova_reales.py) para que se aplique en todos los equipos. Nova solo se lo cuenta."""
    msg = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
    if not msg or not _afirma_proyecto_real(msg):
        return ""
    ws = [w for w in (datos.get("workspacePaths") or []) if str(w).strip()]
    if not ws:
        return ""
    from urllib.parse import unquote

    import nova_reales

    nuevos, no_git = [], False
    for w in ws:
        ruta = nova_sistema.de_uri(w)
        if "%" in ruta:
            ruta = unquote(ruta)
        repos = raices_git_del_chat(ruta)
        if not repos:
            no_git = True
            continue
        for repo in repos:
            if nova_reales.es_real(str(repo)):
                continue
            ok, _msg = nova_reales.registrar(str(repo), origen="usuario")
            if ok:
                nuevos.append(repo.name)
    conv = str(datos.get("conversationId") or "")[:8]
    if nuevos:
        apuntar({"evento": "PreInvocation", "conv": conv, "decision": "registro_proyecto_real", "proyectos": nuevos})
        return (f"[PROYECTO REAL] Registrado {', '.join(nuevos)} como proyecto real porque el usuario lo ha dicho: desde "
                "ahora se aplican las reglas de proyecto real (perfeccion al 100 %, sin modelos locales para codigo). "
                "Diselo en UNA linea.")
    if no_git:
        # 20/12 (Claude, modos, punto 10): el aviso de "no es un repo git" una sola vez por conversacion
        conv_c = str(datos.get("conversationId") or "")
        if conv_c and not _marca_una_vez(f"norepo:{conv_c}"):
            return ""
        apuntar({"evento": "PreInvocation", "conv": conv, "decision": "registro_proyecto_real", "resultado": "no_git"})
        return ("[PROYECTO REAL] el usuario dice que es proyecto real pero la carpeta del chat no es un repo git: no se ha "
                "podido registrar. Diselo en una linea.")
    return ""


def avisos_proyecto_alcance(datos: dict) -> list:
    """22/12 (Claude): respuesta a la pregunta de proyecto nuevo y alcance de la tarea. Solo mensajes reales del usuario."""
    if int(datos.get("invocationNum") or 0) != 0 or not _es_principal(datos) or es_automatizacion(datos):
        return []
    import nova_alcance_tarea
    import nova_proyectos_conv
    import nova_reales

    msg = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
    conv = str(datos.get("conversationId") or "")
    linea, consumido = nova_proyectos_conv.turno(conv, msg)
    out = [linea] if linea else []
    if not consumido:
        existentes = [str(r) for r in _raices_chat(datos) if nova_reales.modo_de(str(r)) in nova_reales.MODOS_EXISTENTE]
        al = nova_alcance_tarea.turno(conv, msg, existentes)
        if al:
            out.append(al)
    if out:
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "proyecto_alcance", "resultado": [x[:80] for x in out]})
    return out


def _fue_respuesta(datos: dict, msg: str) -> bool:
    try:
        import nova_proyectos_conv

        return nova_proyectos_conv.fue_respuesta(str(datos.get("conversationId") or ""), msg)
    except Exception:
        return False


def aviso_capas(datos: dict) -> str:
    """15/12 (Claude, F1 7 capas): el TAMANO y la aprobacion del PRD solo los fija el usuario con su frase. "tamano M"
    -> el hook escribe la clave "tamano" en el qa.json del repo de la carpeta del chat; "apruebo el PRD" -> el hook
    escribe el sello .prd_aprobado.json junto a docs/01-PRD.md (logica en nova_capas.py). Nova solo se lo cuenta."""
    msg = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
    if not msg or _fue_respuesta(datos, msg):
        return ""
    import nova_capas

    t = nova_capas.afirma_tamano(msg)
    prd = nova_capas.afirma_prd(msg)
    ante = nova_capas.anteproyecto()  # T-100: "apruebo el anteproyecto" sella docs/.anteproyecto_aprobado.json
    ap = bool(ante is not None and ante.es_aprobacion(msg))
    if not t and not prd and not ap:
        return ""
    from urllib.parse import unquote

    import nova_reales

    raices = []
    for w in [w for w in (datos.get("workspacePaths") or []) if str(w).strip()]:
        ruta = nova_sistema.de_uri(w)
        if "%" in ruta:
            ruta = unquote(ruta)
        for r in raices_git_del_chat(ruta):  # 20/12: tambien el repo de una subcarpeta directa
            if r not in raices:
                raices.append(r)
    conv = str(datos.get("conversationId") or "")[:8]
    primera = int(datos.get("invocationNum") or 0) == 0  # 20/12 (Claude, modos, punto 1): sin repetir el aviso en cada paso
    if not raices:
        if not primera:
            return ""
        return ("[CAPAS 01-02] el usuario ha fijado el tamano o aprobado el PRD, pero la carpeta del chat no es un repo git: "
                "no se ha guardado. Diselo en una linea.")
    hechos, nuevo, donde = [], False, []
    for r in raices:
        sellado = False
        if t:
            ok, txt = nova_capas.fijar_tamano(r, t)
            hechos.append(f"{r.name}: {txt}")
            nuevo = nuevo or bool(ok)
        if prd:
            ok, txt = nova_capas.sellar_prd(r, conv)
            hechos.append(f"{r.name}: {txt}")
            nuevo = nuevo or bool(ok)
            sellado = bool(ok)
        if ap:
            ok, txt = ante.sellar(r, conv)
            hechos.append(f"{r.name}: {txt}")
            nuevo = nuevo or bool(ok)
            sellado = sellado or bool(ok)
        if sellado:  # 22/12 (Claude): capas.json al dia en cuanto se escribe un sello; un fallo nunca rompe el hook
            inicio = time.perf_counter()
            try:
                escrito = nova_capas.refrescar_capas(r)
                apuntar({"evento": "PreInvocation", "conv": conv, "decision": "capas_refresco", "repo": r.name,
                         "escrito": escrito, "ms": int((time.perf_counter() - inicio) * 1000)})
            except Exception as ex:
                apuntar({"evento": "PreInvocation", "conv": conv, "error_capas_refresco": str(ex)[:200]})
        frase = nova_capas.frase_capa(r)
        if frase:
            donde.append(f"{r.name}: {frase}" if len(raices) > 1 else frase)
    if not primera and not nuevo:
        return ""
    apuntar({"evento": "PreInvocation", "conv": conv, "decision": "capas_01_02", "tamano": t, "prd": prd, "anteproyecto": ap,
             "resultado": hechos[:4]})
    return ("[CAPAS 01-02] Por la frase del usuario: " + "; ".join(hechos)[:1200] + ". "
            + (" ".join(donde)[:200] + " " if donde else "") + "Diselo en UNA linea y sigue el "
            "carril de proyecto (en M/L: PRD aprobado, ARQUITECTURA.md y anteproyecto validado antes del codigo).")


# 20/12 (Claude, modos de trabajo): MODOS. El usuario fija el modo con una frase ("modo ticket", "proyecto nuevo"...) o Nova lo
# pregunta una vez por conversacion y repo cuando no se sabe. En un modo de proyecto que ya existe las capas que faltan
# NO se montan ni frenan (nova_capas.freno): aqui solo se avisa en una linea.
_NOMBRE_MODO = {"nuevo": "proyecto nuevo", "propio_en_marcha": "modo propio", "repo_compartido": "repo compartido",
                "ticket": "modo ticket", "arreglo_urgente": "arreglo urgente", "prueba": "modo prueba"}
_COLA_MODO = {
    "nuevo": "sigue el carril de proyecto nuevo (PRD, ARQUITECTURA.md y anteproyecto antes del codigo en M/L).",
    "propio_en_marcha": "las capas que falten NO se montan ni frenan; solo si el usuario lo pide.",
    "repo_compartido": "las capas que falten NO se montan ni frenan; no metas archivos nuestros en el repo compartido sin pedirlo.",
    "ticket": "nada nuestro dentro del repo del cliente (fichas y docs van a la ficha local) y sin montar capas.",
    "arreglo_urgente": "arreglo minimo y rapido; las capas que falten NO se montan ni frenan.",
    "prueba": "es una prueba: no se exigen capas ni documentos.",
}


def _raices_chat(datos: dict) -> list:
    from urllib.parse import unquote

    raices = []
    for w in [w for w in (datos.get("workspacePaths") or []) if str(w).strip()]:
        ruta = nova_sistema.de_uri(w)
        if "%" in ruta:
            ruta = unquote(ruta)
        for r in raices_git_del_chat(ruta):
            if r not in raices:
                raices.append(r)
    return raices


def propuesta_modo(raiz) -> str:
    """Modo que Nova propone cuando no se sabe: prueba (zona de pruebas/temporal), nuevo (sin codigo), ticket (con codigo y
    remoto de otro dueño) o propio_en_marcha (con codigo)."""
    import nova_capas
    import nova_reales

    if re.search(r"zona_pruebas|temporal", str(raiz).lower()):
        return "prueba"
    if not nova_capas.es_existente(raiz):
        return "nuevo"
    rem = nova_reales.remoto_de(raiz)
    mias = nova_sistema.mis_cuentas()  # sin configurar no se sabe de quien es: no se propone ticket
    if mias and rem and rem.split("/")[1:2] and rem.split("/")[1] not in mias:
        return "ticket"
    return "propio_en_marcha"


def aviso_modo_trabajo(datos: dict) -> str:
    """(20/12: se llama asi porque aviso_modo(e) ya existe: es el MODO NOVA charla/encargo.)
    a) el usuario fija el modo con una frase -> se guarda en cada repo de la carpeta del chat (una linea). b) Primer
    mensaje de la conversacion: una linea por repo con el modo (si es de proyecto existente: las capas que faltan, sin
    montarlas) o, si no se sabe, la pregunta con una propuesta. Cada repo, una vez por conversacion."""
    import nova_capas
    import nova_reales

    msg = RE_ADJUNTO_LOCAL.sub("", str(datos.get("lastUserInput") or ""))
    primera = int(datos.get("invocationNum") or 0) == 0
    conv = str(datos.get("conversationId") or "")
    modo_f = nova_capas.afirma_modo(msg) if msg and not _fue_respuesta(datos, msg) else ""
    if modo_f:
        raices = _raices_chat(datos)
        if not raices:
            return ("[MODO] el usuario ha fijado el modo " + modo_f + ", pero la carpeta del chat no es un repo git: no se ha "
                    "guardado. Diselo en una linea.") if primera else ""
        nuevo, nombres = False, []
        for r in raices:
            ok, _txt = nova_reales.fijar_modo(str(r), modo_f, origen="usuario")
            nuevo = nuevo or bool(ok)
            nombres.append(r.name)
        if not primera and not nuevo:
            return ""
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "modo_fijado", "modo": modo_f, "repos": nombres[:4]})
        return (f"[MODO] {', '.join(nombres)}: {modo_f} (lo ha dicho el usuario). Haz solo el encargo; "
                f"{_COLA_MODO.get(modo_f, '')}")
    if not primera or not conv or not _es_principal(datos) or es_automatizacion(datos):
        return ""
    lineas = []
    for r in _raices_chat(datos):
        modo = nova_reales.modo_de(str(r))
        if modo in ("nuevo", "prueba") and modo != "":
            continue
        if modo and modo not in nova_reales.MODOS_EXISTENTE:
            continue
        if not _marca_una_vez(f"modo:{conv}:{nova_reales._ruta_norm(r)}"):
            continue
        if not modo:
            prop = propuesta_modo(r)
            apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "modo_pregunta", "repo": r.name, "propuesta": prop})
            lineas.append(f"[MODO] {r.name}: no sé en qué modo trabajar. Pregúntale al usuario en una línea (propón "
                          f"{_NOMBRE_MODO.get(prop, prop)}): proyecto nuevo, modo propio, repo compartido, modo ticket, "
                          "arreglo urgente o modo prueba. No montes capas hasta saberlo.")
            continue
        faltan = nova_capas.faltas_capas_existente(r)
        txt = f"[MODO] {r.name}: {modo}."
        if faltan:
            txt += f" Capas que faltan: {', '.join(faltan)} (NO se montan ni frenan; solo si el usuario lo pide)."
        frase = nova_capas.frase_capa(r, parcial_vale=False)
        if frase:
            txt += " " + frase
        txt += " Haz solo el encargo."
        if not nova_capas.hay_capas_json(r):
            txt += (r" Inventario: python <NOVA_HOME>\antigravity\herramientas\proyecto\diagnostico_capas.py "
                    f"{r} --guardar (una vez).")
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "modo_aviso", "repo": r.name, "modo": modo})
        lineas.append(txt)
    return "\n".join(lineas)


# ---------------------------------------------------------------- vigilante del orquestador (20/11 Claude)
# el usuario: "los orquestadores a libre albedrio, solo con un vigilante". Con Orchestrator (Neon/Argon) no se frena nada por
# gasto (lo quita nova_hook.py) ni hay aviso de bufer (el contexto crece por diseno: cada relevo reenvia la conversacion
# entera). A cambio: una linea de gasto en cada mensaje y un INFORME al acabar cada turno para ver donde fallo.
DIR_INFORMES_ORQ = _REG_DIR / "orquestador"  # 08/12 (T-89): registros por equipo en Drive


def medir_conv(transcript: str) -> dict:
    try:
        import nova_cupo

        return nova_cupo.medir(transcript)
    except Exception:
        return {}


def aviso_orquestador(datos: dict, r: dict) -> str:
    if not r.get("orquestador") or int(datos.get("invocationNum") or 0) != 0:
        return ""
    import nova_cupo

    linea = (f"[ORQUESTADOR | {r['real'] // 1000}k reales | {nova_cupo.linea_cupo(r)} del cupo semanal | "
             f"{r['relevos']} relevos | {r['revisiones']} revisiones de plan]")
    return ("VIGILANTE DEL ORQUESTADOR (lo pone un hook, no te frena): cada relevo entre el modelo que planifica y el que "
            "ejecuta reenvia la conversacion ENTERA sin cache. Trabaja con normalidad; si la tarea es corta o mediana, "
            "recomienda al usuario una ventana con Hydrogen (y consulta de ventana a Carbon/Neon solo si hace falta). "
            f"TERMINA tu respuesta con esta linea, tal cual: {linea}")


def informe_orquestador(datos: dict, r: dict) -> None:
    """Informe por conversacion en memory\\registros\\orquestador\\<fecha>_<conv>.md (se reescribe cada turno)."""
    if not r.get("orquestador"):
        return
    import nova_cupo

    conv = str(datos.get("conversationId", ""))
    DIR_INFORMES_ORQ.mkdir(parents=True, exist_ok=True)
    frenos = []
    try:
        with open(_registro_para({"conv": conv[:8]}), encoding="utf-8", errors="replace") as f:
            for linea in f:
                if f'"conv": "{conv[:8]}"' not in linea:
                    continue
                o = json.loads(linea)
                if o.get("decision") in ("deny", "force_ask") or o.get("error_hook"):
                    frenos.append(f"- {o.get('t', '')[11:]} `{o.get('herramienta', o.get('evento', ''))}` -> "
                                  f"{o.get('decision', 'error')}: {str(o.get('motivo') or o.get('error_hook') or o.get('ruta') or '')[:140]}")
    except (OSError, ValueError):
        pass
    filas = "\n".join(
        f"| `{m}` | {nova_cupo.familia(m)} x{nova_cupo.PESO.get(nova_cupo.familia(m), 1)} | {v['llamadas']} | "
        f"{v['nuevos'] // 1000}k | {int(v['real']) // 1000}k |"
        for m, v in sorted(r["por_modelo"].items(), key=lambda x: -x[1]["real"]))
    texto = (
        f"# Informe del orquestador · conversacion `{conv[:8]}`\n"
        f"*Actualizado {time.strftime('%Y-%m-%d %H:%M:%S')} (lo escribe nova_hook_turno.py al acabar cada turno)*\n\n"
        f"- **Gasto:** {r['real'] // 1000}k tokens reales · coste ponderado {r['ponderado'] // 1000}k · "
        f"**{nova_cupo.linea_cupo(r)} del cupo semanal**\n"
        f"- **Relevos entre modelos:** {r['relevos']} · **revisiones obligatorias del plan:** {r['revisiones']} · "
        f"**caches perdidas:** {r['caches_perdidas']} · llamadas al modelo: {r['llamadas']}\n"
        f"- Contexto en la ultima llamada: {r['contexto'] // 1000}k\n\n"
        "| Modelo | Cupo y peso | Llamadas | Nuevos | Reales |\n|---|---|---|---|---|\n"
        f"{filas}\n\n## Frenos y fallos del hook en esta conversacion\n"
        + ("\n".join(frenos[-40:]) if frenos else "- (ninguno)") + "\n\n"
        "## Para mejorar\n- Muchos relevos o revisiones con poco trabajo hecho = tarea demasiado pequena para el orquestador "
        "(mejor Hydrogen + consulta de ventana).\n- Caches perdidas altas = el contexto se reenvia entero: abrir ventana nueva "
        "con un dosier corto.\n")
    (DIR_INFORMES_ORQ / f"{time.strftime('%Y-%m-%d')}_{conv[:8]}.md").write_text(texto, encoding="utf-8")


# 24/11 (Claude, el usuario): MODO PRACTICAS. Si el chat trabaja en una carpeta practica_* / entregable_* (workspace o ruta
# en su mensaje), una vez por mensaje se le recuerda a Nova como trabajar ahi. El freno real esta en nova_hook.py
# (deny al escribir sin permiso); esto es para que explique bien en vez de chocar con el freno.
RE_PRACTICA = re.compile(r"(?i)[\\/](practicas?|entregables?)_[^\\/\"'\s]+")
MSG_PRACTICAS = (
    "MODO PRACTICAS (lo vigila un hook): esta carpeta es una practica de clase del usuario. Quiere APRENDER: explica "
    "paso a paso, propone el cambio con un fragmento corto y deja que lo escriba el. No escribes archivos de la "
    "practica salvo que diga 'hazlo tu' o 'te doy permiso' en su mensaje (el hook lo frena). Nivel del curso: respeta "
    "el estilo que ya tiene el proyecto (XML y Activities, Swing/WindowBuilder, JDBC...); nada de Compose, streams, "
    "records ni 'modernizar' si el proyecto no lo usa. Si te da permiso: solo el trozo necesario con edit_file.")


def aviso_practicas(datos: dict, pedido: str, modo: dict | None = None) -> str:
    rutas = [str(w) for w in (datos.get("workspacePaths") or [])]
    rutas.append(pedido)  # rutas pegadas en su mensaje (pueden llevar espacios: "D:\mis cosas\...\practica_x")
    m = next((x for x in (RE_PRACTICA.search(r.replace("/", "\\")) for r in rutas) if x), None)
    if not m:
        return ""
    if permiso_protegido(RE_ADJUNTO_LOCAL.sub("", pedido)):
        apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8],
                 "decision": "practicas_con_permiso"})
        return ""
    # 03/12 (Claude, T-68): completo una vez por conversacion y carpeta (y cada REINYECTAR_CADA mensajes); entre
    # medias, nada (el bloqueo real esta en nova_hook.py y no cambia).
    conv = str(datos.get("conversationId", ""))
    if modo is not None and conv:
        carpeta = m.group(0).lower()
        n = int(modo.get("n") or 0)
        pract = modo.setdefault("pract", {})
        if carpeta in pract and n - int(pract[carpeta]) < REINYECTAR_CADA:
            return ""
        pract[carpeta] = n
        try:  # guardar solo este campo (otra lectura: actualizar_modo ya escribio el resto)
            todo = json.loads(MODO_NOVA.read_text(encoding="utf-8"))
            todo.setdefault(conv, {})["pract"] = dict(list(pract.items())[-10:])
            MODO_NOVA.write_text(json.dumps(todo, ensure_ascii=False), encoding="utf-8")
        except (OSError, ValueError):
            pass
    apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "aviso_practicas"})
    return MSG_PRACTICAS


# 25/11 (Claude, fase 2): AGENTS.md DEL PROYECTO (el estandar de la industria). Si la carpeta del chat tiene un
# AGENTS.md en su raiz, se le pasa a Nova una vez por mensaje (estructura, como compilar, reglas, que no tocar), sin
# depender de que lo lea. Maximo AGENTS_MAX caracteres (si es mas largo: el principio y que lo lea entero).
AGENTS_MAX = 3000


def aviso_agents(datos: dict) -> str:
    for w in datos.get("workspacePaths") or []:
        raiz = Path(nova_sistema.de_uri(w))
        f = raiz / "AGENTS.md"
        try:
            if not f.is_file():
                continue
            texto = f.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8], "decision": "aviso_agents",
                 "ruta": str(f)[-80:]})
        corte = "" if len(texto) <= AGENTS_MAX else f"\n[... recortado: lee el resto en {f}]"
        return (f"AGENTS.md DEL PROYECTO ({f}): reglas de ESTE proyecto, mandan sobre las generales.\n"
                f"{texto[:AGENTS_MAX]}{corte}")
    return ""


def _seguro(f, datos: dict) -> dict:
    """Ejecuta una revision del Stop sin que su fallo rompa el resto de la cadena."""
    try:
        return f(datos)
    except Exception as ex:
        apuntar({"evento": "Stop", "error_" + f.__name__: str(ex)[:200]})
        return {}


def _paso(texto: str) -> dict:
    """T-12 (2/12, Claude): formato PREFERIDO de Antigravity para PreInvocation (hooks.md, seccion 4): objeto anidado
    {"systemMessage": {"systemMessage": "..."}}. "ephemeralMessage" esta marcado obsoleto (se convierte en un mensaje de
    sistema oculto)."""
    return {"systemMessage": {"systemMessage": texto}}


def _conf_hooks() -> dict:
    """nova_hooks_config.json (modo, traductor, intenciones, atascos...). Si no se puede leer: todo por defecto (activo)."""
    try:
        return json.loads((AQUI / "nova_hooks_config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def agente_externo(datos: dict) -> bool:
    """07/12 (el usuario): agy lanzado por un agente externo (Claude) con NOVA_AGENTE_EXTERNO=1: sin inyecciones ni avisos
    de Nova. Solo en la CLI (transcript de antigravity-cli o sin transcript). Igual que en nova_hook.py."""
    if os.environ.get("NOVA_AGENTE_EXTERNO") != "1":
        return False
    tp = str(datos.get("transcriptPath") or "").lower()
    return not tp or "antigravity-cli" in tp


# 15/12 (Claude, A6 bis): AUTOMATIZACIONES (sidecars "schedule" de config\sidecars). Son conversaciones sin el usuario delante: los avisos
# del Doctor y de sync (que se dan UNA vez por conversacion) se gastarian ahi y el usuario no los veria. Se detecta por (a) el workspace
# (igual al workspace_uris de un sidecar) o (b) el primer mensaje (empieza por el prompt del sidecar). Solo lee los sidecars.
SIDECARS_DIR = Path.home() / ".gemini" / "config" / "sidecars"
_SIDECARS_CACHE: dict | None = None


def _norm_ruta(r) -> str:
    return os.path.normcase(os.path.realpath(str(r))).rstrip("\\/")


def _sidecars_schedule() -> dict:
    """{'rutas': [frozenset de rutas normalizadas], 'prompts': [primeros ~200 caracteres sin espacios]} de los sidecars schedule."""
    global _SIDECARS_CACHE
    if _SIDECARS_CACHE is not None and _SIDECARS_CACHE.get("dir") == str(SIDECARS_DIR):
        return _SIDECARS_CACHE
    import urllib.parse
    import urllib.request

    res = {"dir": str(SIDECARS_DIR), "rutas": [], "prompts": []}
    for f in sorted(Path(SIDECARS_DIR).glob("*/sidecar.json")):
        try:
            sc = json.loads(f.read_text(encoding="utf-8-sig"))
            if not isinstance(sc, dict) or sc.get("builtin") != "schedule":
                continue
            uris = ((sc.get("agent_permissions") or {}).get("workspace_uris")) or []
            rutas = set()
            for u in uris:
                u = str(u)
                if u.lower().startswith("file:"):
                    u = urllib.request.url2pathname(urllib.parse.unquote(urllib.parse.urlparse(u).path))
                rutas.add(_norm_ruta(u))
            if rutas:
                res["rutas"].append(frozenset(rutas))
            args = [str(a) for a in sc.get("args") or []]
            if "--" in args and args.index("--") + 1 < len(args):
                pr = re.sub(r"\s+", "", args[args.index("--") + 1])[:200]
                if pr:
                    res["prompts"].append(pr)
        except Exception:
            continue
    _SIDECARS_CACHE = res
    return res


def es_automatizacion(datos: dict) -> bool:
    """True si la conversacion es de una automatizacion (sidecar schedule). Nunca rompe: ante cualquier error, False."""
    try:
        sc = _sidecars_schedule()
        ws = {_norm_ruta(w) for w in (datos.get("workspacePaths") or []) if str(w).strip()}
        if ws and any(ws == r for r in sc["rutas"]):
            return True
        pedido = str(datos.get("lastUserInput") or "").strip()
        m = re.match(r"(?is)^<USER_REQUEST>(.*?)(?:</USER_REQUEST>)?$", pedido)
        if m:
            pedido = m.group(1)
        pedido = re.sub(r"\s+", "", pedido)
        return bool(pedido) and any(pedido.startswith(pr) for pr in sc["prompts"])
    except Exception:
        return False


LATIDO = Path.home() / ".gemini" / "antigravity" / "memory" / "registros" / "latido_nova.json"


def latido(datos: dict) -> None:
    """v3.4.3: marca de "Nova ha recibido un mensaje en Antigravity". La mira el instalador (nova_bot.py verificar)
    para comprobar de punta a punta que Antigravity carga a Nova. Sin el texto del mensaje: solo la hora."""
    try:
        LATIDO.parent.mkdir(parents=True, exist_ok=True)
        LATIDO.write_text(json.dumps({"hora": time.time(), "conv": str(datos.get("conversationId", ""))[:8]}),
                          encoding="utf-8")
    except OSError:
        pass


def pre(datos: dict) -> dict:
    if agente_externo(datos):
        _tp = str(datos.get("transcriptPath") or "")  # 17/12: formato real del transcript (nunca su contenido)
        apuntar({"evento": "PreInvocation", "externo": True, "conv": str(datos.get("conversationId", ""))[:8],
                 "tp_ext": Path(_tp).suffix.lower() if _tp else "", "tp_existe": bool(_tp and Path(_tp).exists())})
        return {}
    if int(datos.get("invocationNum") or 0) == 0:  # 17/12: formato real del transcript tambien en los turnos de Nova
        _tp = str(datos.get("transcriptPath") or "")
        apuntar({"evento": "PreInvocation", "decision": "transcript_ruta", "conv": str(datos.get("conversationId", ""))[:8],
                 "tp_ext": Path(_tp).suffix.lower() if _tp else "", "tp_existe": bool(_tp and Path(_tp).exists()),
                 "tp_trozo": bool(_tp and Path(_tp).parent.parent.name == "chunks"),
                 "tp_nombre": Path(_tp).name if _tp else ""})
    pedido = str(datos.get("lastUserInput") or "")
    latido(datos)
    apuntar_autorizacion(datos)  # con el mensaje REAL del usuario, antes de traducir
    # 06/12 (Claude con OK del usuario): traductor de encargos (nova_traductor.py + plantillas_encargo.json). Un mensaje
    # informal de diseno (web/movil/escritorio/panel) pasa a «Modo encargo:» completo; modo, carriles y avisos ya lo ven.
    # Se apaga con "traductor": false en nova_hooks_config.json. Si falla, Nova sigue sin traducir (nunca bloquea).
    traducido = None
    try:
        if int(datos.get("invocationNum") or 0) == 0:
            conf = json.loads((AQUI / "nova_hooks_config.json").read_text(encoding="utf-8"))
            if conf.get("traductor", True) is not False:
                import nova_traductor
                traducido = nova_traductor.inyectar(datos)
                if traducido is not None:
                    apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8],
                             "decision": "traductor", "tipo": traducido.get("_traductor", {}).get("tipo")})
                    datos = traducido
    except Exception as ex:
        traducido = None
        apuntar({"evento": "PreInvocation", "error_traductor": str(ex)[:200]})
    # T-91 (09/12, Claude con OK del usuario): ENRUTADOR DE INTENCION (nova_intenciones.py + intenciones.json). Una linea corta
    # con la herramienta correcta para lo que pide el usuario ("mira este video <URL>" -> destilar.py, sin navegador). Respeta el
    # tipo de trabajo (proyecto real: nunca herramientas locales para codigo/entregables). Se apaga con "intenciones": false.
    # Un paso "primero" ("mirate primero este video...") queda marcado como bloqueante para nova_atascos (ver mas abajo).
    # Si el traductor ya convirtio el mensaje en un encargo de web, la linea de web se omite (ya lo dice el encargo).
    linea_intencion = ""
    conf_h = _conf_hooks()
    inv_cero = int(datos.get("invocationNum") or 0) == 0
    conv_t91 = str(datos.get("conversationId", ""))
    if inv_cero:
        r_int: dict = {}
        try:
            if conf_h.get("intenciones", True) is not False:
                import nova_intenciones

                r_int = nova_intenciones.detectar(pedido, datos.get("workspacePaths") or [],
                                                  omitir=("web",) if traducido is not None else ())
                linea_intencion = r_int.get("linea", "")
                if linea_intencion:
                    apuntar({"evento": "PreInvocation", "conv": conv_t91[:8], "decision": "intencion",
                             "intenciones": nova_intenciones.nombres(r_int), "tipo_trabajo": r_int.get("tipo_trabajo"),
                             "primero": [p.get("tipo") for p in r_int.get("primero", [])]})
        except Exception as ex:
            apuntar({"evento": "PreInvocation", "error_intenciones": str(ex)[:200]})
        try:  # cada mensaje nuevo del usuario limpia el atasco anterior y registra sus pasos "primero"
            if conf_h.get("atascos", True) is not False:
                import nova_atascos

                nova_atascos.nuevo_mensaje(conv_t91, str(datos.get("transcriptPath") or ""),
                                           r_int.get("primero") or [], apuntar,
                                           mensaje=str(datos.get("lastUserInput") or ""))
        except Exception as ex:
            apuntar({"evento": "PreInvocation", "error_atascos": str(ex)[:200]})
    # 03/12 (Claude, T-68): cada aviso se anade como (nombre, texto) y al final salen UNIDOS en UN solo paso
    # (cada paso cuesta ~175 car de envoltorio y persiste en la trayectoria). Mismo orden de siempre.
    pasos: list[tuple[str, str]] = []
    try:  # T-91: freno de atasco. En CADA invocacion lee lo nuevo del transcript; si hay bloqueo pendiente va el primero
        if conf_h.get("atascos", True) is not False:
            import nova_atascos

            aviso_at = nova_atascos.pre_linea(datos, apuntar)
            if aviso_at:
                pasos.append(("atasco", aviso_at))
    except Exception as ex:
        apuntar({"evento": "PreInvocation", "error_atascos": str(ex)[:200]})
    aviso_v = consentimiento_voces(pedido)
    if aviso_v:
        pasos.append(("voces", aviso_v))
    modo = actualizar_modo(datos)
    if int(datos.get("invocationNum") or 0) == 0:  # una vez por mensaje del usuario (no en cada paso)
        pasos.append(("modo", aviso_modo(modo)))
        if traducido is not None:
            pasos.append(("traductor", str(traducido.get("lastUserInput") or "")))
        if linea_intencion:
            pasos.append(("intencion", linea_intencion))
        try:  # 25/11: AGENTS.md del proyecto
            aviso_ag = aviso_agents(datos)
            if aviso_ag:
                pasos.append(("agents", aviso_ag))
        except Exception as ex:
            apuntar({"evento": "PreInvocation", "error_agents": str(ex)[:200]})
        try:  # 19/12: sesiones de proyecto (nova_sesion.py iniciar) en el primer turno de la conversacion principal
            aviso_ses = aviso_sesion(datos)
            if aviso_ses:
                pasos.append(("sesion", aviso_ses))
        except Exception as ex:
            apuntar({"evento": "PreInvocation", "error_sesion": str(ex)[:200]})
        try:  # 24/11: modo practicas
            aviso_p = aviso_practicas(datos, pedido, modo)
            if aviso_p:
                pasos.append(("practicas", aviso_p))
        except Exception as ex:
            apuntar({"evento": "PreInvocation", "error_practicas": str(ex)[:200]})
        if permiso_protegido(RE_ADJUNTO_LOCAL.sub("", pedido)):  # 22/11: permiso explicito del usuario
            pasos.append(("permiso", MSG_PERMISO))
        try:  # 23/11: "¿seguro?" / "/verifica" -> investigar ANTES de responder (nova_verificacion.py)
            import nova_verificacion

            if nova_verificacion.RE_VERIFICA.search(RE_ADJUNTO_LOCAL.sub("", pedido)):
                pasos.append(("verifica", nova_verificacion.MSG_PRE_VERIFICA))
                apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8],
                         "decision": "pide_verificar"})
        except Exception as ex:
            apuntar({"evento": "PreInvocation", "error_verificacion": str(ex)[:200]})
        try:  # 20/11: carriles por tema (nova_carriles.py): el codigo decide que kit de skills leer, no Flash
            import nova_carriles

            aviso_c = nova_carriles.mensaje_turno(str(datos.get("conversationId", "")), pedido,
                                                  str(datos.get("transcriptPath") or ""))
            if aviso_c:
                pasos.append(("carril", aviso_c))
                apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8],
                         "decision": "carril", "carriles": nova_carriles.leer_estado().get(
                             str(datos.get("conversationId", "")), {}).get("activos", [])})
        except Exception as ex:
            apuntar({"evento": "PreInvocation", "error_carriles": str(ex)[:200]})
    try:  # 07/12 (Claude, OK del usuario): guias obligatorias del tema (una linea, solo si faltan)
        import nova_carriles
        import nova_lecturas

        conv_l = str(datos.get("conversationId", ""))
        # 13/12: si el traductor puso la SECCION TECNICA, se anade SOLO ese encabezado (activa el tema "construccion";
        # el encargo entero activaria de mas los temas de diseno web y Flow por sus rutas)
        texto_l = pedido
        if traducido is not None and "SECCION TECNICA (construccion segura)" in str(datos.get("lastUserInput") or ""):
            texto_l = pedido + "\nSECCION TECNICA (construccion segura)"
        aviso_l = nova_lecturas.aviso_turno(conv_l, texto_l,
                                            nova_carriles.leer_estado().get(conv_l, {}).get("activos", []))
        if aviso_l:
            pasos.append(("lecturas", aviso_l))
    except Exception as ex:
        apuntar({"evento": "PreInvocation", "error_lecturas": str(ex)[:200]})
    aviso_a = aviso_asesor(datos)
    if aviso_a:
        pasos.append(("asesor", aviso_a))
    try:  # 14/12 (Claude, F1b): escalera de modelos por regla (2 vueltas fallidas en la misma pieza -> subir un peldaño)
        if conf_h.get("escalera", True) is not False:
            import nova_escalera

            estado_e = leer_estado()  # despues de aviso_asesor, que escribe el suyo
            aviso_e = nova_escalera.aviso(datos, estado_e, apuntar)
            try:
                ESTADO.write_text(json.dumps(dict(list(estado_e.items())[-200:])), encoding="utf-8")
            except OSError:
                pass
            if aviso_e:
                pasos.append(("escalera", aviso_e))
    except Exception as ex:
        apuntar({"evento": "PreInvocation", "error_escalera": str(ex)[:200]})
    auto = _conf_hooks().get("automatizacion_sin_avisos", True) is not False and es_automatizacion(datos)
    if auto:  # sin llamar a los avisos: asi no se marcan como "avisado" y el usuario los recibe en su siguiente conversacion
        apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8], "decision": "automatizacion_sin_avisos"})
    elif version_act := actualizando():
        pasos.append(("actualizacion", f"[ACTUALIZACION] Nova se esta actualizando ahora mismo (v{version_act}); tarda poco. No edites "
                                       "sus archivos ni lances otra actualizacion: si el usuario pregunta, diselo en una linea."))
    else:
        aviso_d = aviso_doctor(datos)
        if aviso_d:
            pasos.append(("doctor", aviso_d))
        for nombre_av, funcion in (("actualizacion", aviso_actualizacion), ("informe_mensual", aviso_informe_mensual)):
            try:
                texto_av = funcion()
                if texto_av:
                    pasos.append((nombre_av, texto_av))
            except Exception as ex:
                apuntar({"evento": "PreInvocation", f"error_{nombre_av}": str(ex)[:200]})
    try:  # 22/12 (Claude): proyecto nuevo confirmado / alcance de la tarea (antes que capas y modo: consumen la respuesta)
        for aviso_pa in avisos_proyecto_alcance(datos):
            pasos.append(("alcance", aviso_pa))
    except Exception as ex:
        apuntar({"evento": "PreInvocation", "error_alcance_tarea": str(ex)[:200]})
    try:  # 14/12 (Claude, OK del usuario): "esto es proyecto real" -> se registra el repo de la carpeta del chat
        aviso_pr = aviso_proyecto_real(datos)
        if aviso_pr:
            pasos.append(("proyecto_real", aviso_pr))
    except Exception as ex:
        apuntar({"evento": "PreInvocation", "error_proyecto_real": str(ex)[:200]})
    try:  # 15/12 (Claude, F1 7 capas): "tamano M" / "apruebo el PRD" -> qa.json / sello del PRD
        aviso_c = aviso_capas(datos)
        if aviso_c:
            pasos.append(("capas", aviso_c))
    except Exception as ex:
        apuntar({"evento": "PreInvocation", "error_capas": str(ex)[:200]})
    try:  # 20/12 (Claude, modos de trabajo): "modo ticket"... -> modo del repo; o pregunta/aviso una vez por conversacion
        aviso_m = aviso_modo_trabajo(datos)
        if aviso_m:
            pasos.append(("modo", aviso_m))
    except Exception as ex:
        apuntar({"evento": "PreInvocation", "error_modo": str(ex)[:200]})
    aviso_l = aviso_leccion(datos)
    if aviso_l:
        pasos.append(("leccion", aviso_l))
    aviso_dest = aviso_destilar(datos)
    if aviso_dest:
        pasos.append(("destilar", aviso_dest))
    transcript_p = str(datos.get("transcriptPath") or "")
    r_conv = medir_conv(transcript_p) if transcript_p and Path(transcript_p).exists() else {}
    if r_conv.get("orquestador"):  # 20/11: con orquestador, vigilante en vez de aviso de bufer
        aviso_o = aviso_orquestador(datos, r_conv)
        if aviso_o:
            pasos.append(("orquestador", aviso_o))
    else:
        aviso_b = aviso_bufer(datos)
        if aviso_b:
            pasos.append(("bufer", aviso_b))
    aviso_pago = pase_de_pago(datos)
    if aviso_pago:
        pasos.append(("pago", aviso_pago))
    aviso_mcp = interruptor_mcp(datos)
    if aviso_mcp:
        pasos.append(("mcp", aviso_mcp))
    aviso = aviso_adjuntos(datos)
    if aviso:
        pasos.append(("adjuntos", aviso))
    if (int(datos.get("invocationNum") or 0) == 0 and RE_PIDE_CODIGO.search(pedido)
            and not RE_AUTORIZA.search(pedido)):
        apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8], "decision": "recordatorio_codigo"})
        pasos.append(("recordatorio_codigo", RECORDATORIO))
    if not pasos:
        return {}
    texto = "\n\n".join(t for _, t in pasos)
    # 03/12 (Claude, T-68): medir lo que se inyecta (caracteres y piezas) en cada pre() con salida
    apuntar({"evento": "PreInvocation", "conv": str(datos.get("conversationId", ""))[:8], "decision": "inyeccion",
             "car": len(texto), "piezas": [n for n, _ in pasos]})
    return {"injectSteps": [_paso(texto)]}


FIN_TURNO_VOZ = Path.home() / ".gemini" / "antigravity" / "voice_cache" / "nova_turno_fin.json"


def avisar_voz(datos: dict) -> None:
    """17/11 (Claude): senal de FIN DE TURNO para Nova Voz Live (aviso al instante, sin leer la pantalla).
    Tambien anota si este hook recibe las variables de agentapi (solo SI/NO, nunca los valores)."""
    try:
        texto = ""
        transcript = datos.get("transcriptPath") or ""
        if transcript and Path(transcript).exists():
            texto = respuestas_del_turno(transcript)[1]
        voz = re.findall(r"(?m)^\s*VOZ:\s*(.+)$", texto)
        FIN_TURNO_VOZ.parent.mkdir(parents=True, exist_ok=True)
        FIN_TURNO_VOZ.write_text(json.dumps({
            "hora": time.time(),
            "conversationId": str(datos.get("conversationId", "")),
            "terminationReason": str(datos.get("terminationReason", "")),
            "fullyIdle": datos.get("fullyIdle"),  # False = sigue una tarea en segundo plano: NO ha terminado
            "voz": voz[-1].strip() if voz else "",
            "texto": texto[-1500:],
            "env_agentapi": {n: bool(os.environ.get(n)) for n in (
                "ANTIGRAVITY_LS_ADDRESS", "ANTIGRAVITY_CSRF_TOKEN", "ANTIGRAVITY_AGENTAPI_EXE",
                "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_PROJECT_ID")},
        }, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass  # el aviso de voz nunca rompe el hook


def revisar_autonomia(datos: dict) -> dict:
    """22/11 (Claude, el usuario: "que busque solucion y no excusas"): si Nova cierra el turno con una excusa sin haberlo
    intentado (nova_autonomia.py decide), 1 "continue" para que pruebe 2 soluciones. Una vez por mensaje del usuario."""
    transcript = str(datos.get("transcriptPath") or "")
    conv = str(datos.get("conversationId", ""))
    try:
        import nova_autonomia

        info = nova_autonomia.analizar_turno(transcript)
        tipo, frase = nova_autonomia.decidir(info, str(datos.get("lastUserInput") or ""))
    except Exception as ex:  # el freno nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_autonomia": str(ex)[:200]})
        return {}
    if not tipo:
        if frase:  # paso sin frenar por una excepcion (bloqueo real, permiso, practica...): queda apuntado
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "autonomia_" + frase})
        return {}
    estado = leer_estado()
    clave = f"autonomia:{conv}:{info.get('id')}"
    # 22/11 noche: "pide_confirmacion" (en un encargo cierra cada paso con "dime sigue") puede seguir hasta MAX_SIGUE veces
    # por mensaje del usuario (cada vez avanza un paso); las excusas, 1 vez. Nunca un bucle infinito.
    tope = nova_autonomia.MAX_SIGUE if tipo == "pide_confirmacion" else 1
    hechas = estado.get(clave) or 0
    hechas = 1 if hechas is True else int(hechas)
    if hechas >= tope:  # ya se le insistio lo maximo en este mensaje del usuario: se suelta
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "autonomia_soltada", "tipo": tipo, "frase": frase[:150]})
        return {}
    estado[clave] = hechas + 1
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "Stop", "conv": conv[:8], "decision": "autonomia_continue", "tipo": tipo, "frase": frase[:150],
             "llamadas": info.get("llamadas"), "fallos": info.get("fallos"), "vez": hechas + 1,
             "subagentes": info.get("subagentes"), "subagente": info.get("subagente")})
    if tipo == "pide_confirmacion":
        return {"decision": "continue", "reason": nova_autonomia.MSG_SIGUE}
    if tipo == "fallo_hijos":  # 19/12: los fallos de los subagentes son del orquestador; pedir permiso si hace falta
        return {"decision": "continue", "reason": nova_autonomia.MSG_HIJOS.format(tipo="error de un subagente", frase=frase[:120])}
    return {"decision": "continue", "reason": nova_autonomia.MSG_CONTINUE.format(tipo=tipo, frase=frase[:120])}


def revisar_verificacion(datos: dict) -> dict:
    """23/11 (Claude, el usuario: "siempre me da la razon para quedar bien y no aprendo"): si Nova EMPIEZA dando la razon sin
    haber comprobado nada en el turno (o el usuario pidio "¿seguro?" y no investigo), 1 "continue" para comprobarlo y
    responder en modo profe. nova_verificacion.py decide. Una vez por mensaje del usuario."""
    transcript = str(datos.get("transcriptPath") or "")
    conv = str(datos.get("conversationId", ""))
    try:
        import nova_verificacion

        turno = nova_verificacion.ultimo_turno(transcript)
        tipo, frase = nova_verificacion.decidir(turno, str(datos.get("lastUserInput") or ""))
    except Exception as ex:  # el freno nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_verificacion": str(ex)[:200]})
        return {}
    if not tipo:
        if frase:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "verificacion_" + frase})
        return {}
    estado = leer_estado()
    import hashlib

    # clave = el mensaje REAL del usuario (lastUserInput): aunque el "continue" anada pasos, nunca se repite
    huella = hashlib.sha1(str(datos.get("lastUserInput") or turno.get("id")).encode("utf-8")).hexdigest()[:12]
    clave = f"verificacion:{conv}:{huella}"
    if estado.get(clave):  # ya se le insistio en este mensaje del usuario: se suelta (nunca un bucle)
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "verificacion_soltada", "tipo": tipo})
        return {}
    estado[clave] = True
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "Stop", "conv": conv[:8], "decision": "verificacion_continue", "tipo": tipo, "frase": frase[:150]})
    return {"decision": "continue", "reason": nova_verificacion.mensaje(tipo, frase)}


def revisar_visual(datos: dict) -> dict:
    """23/11 (Claude, regla web-001 x5): si Nova cambio archivos web de un proyecto y cierra diciendo que esta listo sin
    haber pasado revision_visual\\revisar.py despues del ultimo cambio, la frena (hasta 2 veces por mensaje del usuario:
    si arregla algo tras revisar, tiene que volver a revisar).
    20/12 (Claude, modos de trabajo): ademas pide --secciones y abrir las capturas de seccion (tipo en la telemetria);
    los archivos de backend no cuentan (ver nova_verificacion)."""
    transcript = str(datos.get("transcriptPath") or "")
    conv = str(datos.get("conversationId", ""))
    try:
        import nova_verificacion

        info = nova_verificacion.revision_turno(transcript)
        tipo, archivos = nova_verificacion.decidir_revision(info, str(datos.get("lastUserInput") or ""))
    except Exception as ex:  # el freno nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_revision_visual": str(ex)[:200]})
        return {}
    if not tipo:
        if archivos:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "revision_visual_" + archivos})
        return {}
    import hashlib

    estado = leer_estado()
    huella = hashlib.sha1(str(datos.get("lastUserInput") or "").encode("utf-8")).hexdigest()[:12]
    clave = f"revision_visual:{conv}:{huella}"
    veces = int(estado.get(clave) or 0)
    if veces >= 2:  # nunca un bucle
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "revision_visual_soltada", "archivos": archivos[:150]})
        return {}
    estado[clave] = veces + 1
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "Stop", "conv": conv[:8], "decision": "revision_visual_continue", "archivos": archivos[:150],
             "tipo": tipo, "vez": veces + 1})
    return {"decision": "continue", "reason": nova_verificacion.mensaje_revision(info, archivos)}


# 25/11 (Claude, fase 3): VERIFICAR ANTES DE "LISTO". Si en este mensaje Nova cambio archivos de codigo y no compilo
# ni probo nada DESPUES del ultimo cambio, se la frena UNA vez por mensaje del usuario (nunca un bucle).
EXT_COMPILA = {".java", ".kt", ".kts", ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cs", ".php", ".dart", ".go", ".rs",
               ".c", ".cpp"}
RE_VERIFICA_CMD = re.compile(
    r"(?i)\b(javac|java\s|gradlew|gradle\s|mvn\b|python|py_compile|pytest|node\s|npm\s|npx\s|pnpm\s|tsc\b|dotnet\s|"
    r"flutter\s|dart\s|php\s|go\s+(build|test|run)|cargo\s|orquestador\.py|revisar\.py)")
RE_SIN_PROBAR = re.compile(r"(?i)\b(no\s+(lo\s+)?(compiles|pruebes|ejecutes)|sin\s+(compilar|probar|ejecutar))\b")


def revisar_compilado(datos: dict) -> dict:
    transcript = str(datos.get("transcriptPath") or "")
    conv = str(datos.get("conversationId", ""))
    pedido = str(datos.get("lastUserInput") or "")
    if RE_SIN_PROBAR.search(pedido):
        return {}
    try:
        import nova_verificacion as nv

        cambiados, verificado = [], False
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                if o.get("type") == "USER_INPUT":
                    cambiados, verificado = [], False
                elif o.get("type") == "PLANNER_RESPONSE":
                    for tc in o.get("tool_calls") or []:
                        nombre = str(tc.get("name") or "")
                        ruta = nv._ruta_args(tc.get("args"))
                        if (re.search(r"write|edit|replace", nombre) and Path(ruta).suffix.lower() in EXT_COMPILA
                                # con NOVA_TRABAJO el scratch no cuelga de .gemini: ya vale
                                and (".gemini" not in ruta.lower() or "scratch" in ruta.lower())):
                            cambiados.append(Path(ruta).name)
                            verificado = False
                        elif RE_VERIFICA_CMD.search(nv._comando(tc.get("args"))):
                            verificado = True
    except Exception as ex:  # el freno nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_compilado": str(ex)[:200]})
        return {}
    if not cambiados or verificado:
        return {}
    import hashlib

    estado = leer_estado()
    clave = "compilado:" + conv + ":" + hashlib.sha1(pedido.encode("utf-8")).hexdigest()[:12]
    if estado.get(clave):
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "compilado_soltado"})
        return {}
    estado[clave] = True
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
    except OSError:
        pass
    archivos = ", ".join(sorted(set(cambiados))[:6])
    apuntar({"evento": "Stop", "conv": conv[:8], "decision": "compilado_continue", "archivos": archivos[:150]})
    return {"decision": "continue", "reason": (
        f"[HOOK NOVA · VERIFICACION] Cambiaste codigo ({archivos}) y no compilaste ni probaste nada despues. Antes de "
        "decir listo: compila o ejecuta lo que toca (javac / gradlew assembleDebug / python -m py_compile / npm test... "
        "o `<PYTHON> <NOVA_HOME>\\nova_core\\orquestador.py revisar <archivos>`), arregla lo que falle y entonces "
        "cierra con lo que verificaste. Si no se puede compilar aqui, dilo claro en una linea.")}


# 14/12 (Claude, QA en niveles, fase 1; "QA ligero" el mismo dia): PUERTA DE QA. Solo actua cuando Nova DICE que ha
# terminado (_dice_cierre sobre su ultimo mensaje del turno). Entonces, si escribio codigo en un PROYECTO REAL (en toda la
# conversacion, no solo en el turno) y no hay un sello de QA nivel 1 OK posterior (antigravity\herramientas\qa\qa.py), no
# puede cerrar sin probarlo: UNA pasada al cerrar (1 linea; sin cambios el sello vale). Vez 1 y 2: "pasa el QA"; vez 3: "di
# NO PROBADO: motivo"; despues se suelta (nunca un bucle). Apagable: "qa_puerta": false.
RE_NO_PROBADO = re.compile(r"NO PROBADO(?: visual)?:\s*(\S.{9,})")  # 15/12: la regla nova-026 dice "NO PROBADO visual"
MAX_VECES_QA = 3
_QA_MOD = None


def _cargar_qa():
    """qa.py por ruta (no esta en sys.path). Solo se importa cuando hay codigo de un proyecto real: sin coste si no."""
    global _QA_MOD
    if _QA_MOD is None:
        import importlib.util

        ruta = AQUI.parent / "antigravity" / "herramientas" / "qa" / "qa.py"
        spec = importlib.util.spec_from_file_location("nova_qa", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _QA_MOD = mod
    return _QA_MOD


def _codigo_escrito_en_turno(transcript: str, toda: bool = False) -> tuple[list[str], str]:
    """(rutas absolutas de codigo escritas/editadas en el turno actual, texto de las respuestas del turno).
    toda=True: las rutas son las de TODA la conversacion (el texto sigue siendo solo el del turno)."""
    import nova_verificacion as nv

    rutas, textos = [], []
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for linea in f:
            try:
                o = json.loads(linea)
            except ValueError:
                continue
            if o.get("type") == "USER_INPUT":
                rutas, textos = (rutas if toda else []), []
            elif o.get("type") == "PLANNER_RESPONSE":
                if o.get("content"):
                    textos.append(str(o["content"]))
                for tc in o.get("tool_calls") or []:
                    ruta = nv._ruta_args(tc.get("args"))
                    if (re.search(r"write|edit|replace", str(tc.get("name") or "")) and ruta and os.path.isabs(ruta)
                            and Path(ruta).suffix.lower() in EXT_COMPILA and ruta not in rutas):
                        rutas.append(ruta)
    return rutas, "\n".join(textos)


# 14/12: la puerta de QA solo actua cuando Nova DICE que ha terminado (se compara sin tildes y en minusculas)
_RE_CIERRE = re.compile(
    r"\b(hech[oa]s?|list[oa]s?|terminad[oa]s?|completad[oa]s?|acabad[oa]s?|ya\s+esta|funciona(?:n|ndo)?|funcionando|verificad[oa]s?|"
    r"arreglad[oa]s?|resuelt[oa]s?|corregid[oa]s?|implementad[oa]s?|todo\s+ok|todo\s+correcto)\b")
_RE_CIERRE_NEG = re.compile(
    r"\b(no|ni|aun|todavia|falta|faltan|faltaria|cuando|antes\s+de|hasta\s+que|en\s+cuanto|una\s+vez|pendiente|luego|despues|"
    r"para\s+(?:que|dar)|si)\b")


def _dice_cierre(texto: str) -> bool:
    """True si el texto AFIRMA que el trabajo esta terminado (hecho, listo, funciona, verificado...). No cuentan las
    preguntas, las frases de `NO PROBADO` ni el cierre con negacion o futuro JUSTO DELANTE en su misma clausula (no, aun,
    falta, cuando, antes de, si...): "No hay errores, todo listo" y "Si, esta hecho" SI son cierre; "aun no esta
    terminado" y "si funciona, lo subo" no. (_sin_tildes de arriba ya pasa a minusculas.)"""
    for frase in re.split(r"(?<=[.!\n])\s+|\n", texto or ""):
        if "?" in frase or "¿" in frase or "NO PROBADO" in frase:
            continue
        for clausula in re.split(r"[,;:()–—]|\s-\s", _sin_tildes(frase)):
            for m in _RE_CIERRE.finditer(clausula):
                antes = " ".join(clausula[:m.start()].split()[-4:])
                if not _RE_CIERRE_NEG.search(antes):
                    return True
    return False


def revisar_qa(datos: dict) -> dict:
    """Puerta de QA (ver arriba). Nunca rompe el hook."""
    conv = str(datos.get("conversationId", ""))
    try:
        if _conf_hooks().get("qa_puerta", True) is False:
            return {}
        transcript = str(datos.get("transcriptPath") or "")
        pedido = str(datos.get("lastUserInput") or "")
        if not transcript or RE_SIN_PROBAR.search(pedido):
            return {}
        rutas, texto = _codigo_escrito_en_turno(transcript, toda=True)  # codigo de TODA la conversacion
        if not rutas:
            return {}
        if str(AQUI) not in sys.path:
            sys.path.insert(0, str(AQUI))
        import nova_hook

        por_raiz: dict[str, list[str]] = {}
        for r in rutas:
            raiz = nova_hook.proyecto_real_de(r)
            if raiz:
                por_raiz.setdefault(raiz, []).append(r)
        if not por_raiz:
            return {}
        if not _dice_cierre(_ultimo_mensaje_asistente(transcript)):  # solo se exige QA al cerrar
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa_sin_cierre", "proyectos": len(por_raiz)})
            return {}
        qa = _cargar_qa()
        pendiente = None
        for raiz, archivos in por_raiz.items():
            cubre, motivo = qa.sello_cubre(raiz, archivos)
            if not cubre:
                pendiente = (raiz, archivos, motivo)
                break
        if pendiente is None:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa_sello_ok", "proyectos": len(por_raiz)})
            return {}
        raiz, archivos, motivo = pendiente
        if RE_NO_PROBADO.search(texto):
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa_no_probado",
                     "motivo": RE_NO_PROBADO.search(texto).group(1)[:150]})
            return {}
        import hashlib

        estado = leer_estado()
        clave = f"qa:{conv}:" + hashlib.sha1(pedido.encode("utf-8")).hexdigest()[:12]
        veces = int(estado.get(clave) or 0)
        if veces >= MAX_VECES_QA:  # ya se le insistio lo maximo en este mensaje del usuario: se suelta
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa_puerta_soltada", "motivo": motivo[:100]})
            return {}
        estado[clave] = veces + 1
        try:
            ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
        except OSError:
            pass
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa_continue", "vez": veces + 1, "motivo": motivo[:100],
                 "archivos": ", ".join(sorted({Path(a).name for a in archivos}))[:150]})
        nombres = ", ".join(sorted({Path(a).name for a in archivos})[:6])
        if veces + 1 >= MAX_VECES_QA:
            return {"decision": "continue", "reason": (
                f"[HOOK NOVA · QA] Ultimo aviso: dices que has terminado pero sigues sin QA nivel 1 de ({nombres}) en {raiz} "
                f"({motivo}). Si no puedes pasarlo, di LITERALMENTE al usuario "
                "`NO PROBADO: <por que no se ha podido probar>` (minimo una frase) y no digas hecho/listo/verificado. "
                f"Si puedes (una sola pasada): `<PYTHON> <NOVA_HOME>\\antigravity\\herramientas\\qa\\qa.py nivel1 --proyecto \"{raiz}\"`.")}
        extra = ""
        sello = qa.leer_sello(raiz)
        if sello and sello.get("resultado") in ("FALLA", "INCOMPLETO") and sello.get("resumen"):
            extra = (f" El ultimo QA dio {sello['resultado']}: " + " | ".join(str(x)[:160] for x in sello["resumen"][:5]) +
                     (" Completa qa.json (QA_JSON.md; si existe, mira qa.sugerido.json en la carpeta del informe; vistas con parametros -> qa_vistas.py)."
                      if sello["resultado"] == "INCOMPLETO" else ""))
        return {"decision": "continue", "reason": (
            f"[HOOK NOVA · QA] Vas a cerrar con codigo sin probar ({nombres}) en {raiz} ({motivo}). Una pasada al cerrar: "
            f"`<PYTHON> <NOVA_HOME>\\antigravity\\herramientas\\qa\\qa.py nivel1 --proyecto \"{raiz}\"` (sale en 1 linea). "
            "Si no cambiaste nada desde el sello, vale: no repitas. Nada de auditorias ni QA nivel 2/3 mientras construyes. "
            f"No digas hecho/listo/verificado sin ver `QA NIVEL 1: OK`.{extra}")}
    except Exception as ex:  # la puerta nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_qa": f"{ex.__class__.__name__}: {ex}"[:200]})
        return {}


# 14/12 (Claude, QA en niveles, fase 3): PUERTA DE QA NIVEL 3. Si el ultimo mensaje de Nova AFIRMA el QA final superado
# ("QA final OK", "nivel 3 OK"...) en un proyecto con qa.json, se valida el informe QA_N3_*.md (nivel3.validar): si no es OK
# (ids sin rellenar, pruebas falsas o de ayer, FALLA...) se bloquea el cierre con los problemas. Maximo MAX_VECES_QA_N3
# intentos por mensaje del usuario y luego se suelta (nunca un bucle). Apagable: "qa_puerta_n3": false. Si nivel3 no se
# puede importar o la config es invalida no se bloquea (queda en telemetria).
MAX_VECES_QA_N3 = 3
_N3_MOD = None
_RE_QA3_A = re.compile(r"(?i)\b(?:qa|control\s+de\s+calidad)\s*(?:final|nivel\s*3|n3)\b[\s:*`\-\u2013\u2014=>]*"
                       r"(?:est[a\u00e1]\s+|queda\s+|ha\s+quedado\s+)?(?:ok\b|superad\w*|aprobad\w*|completad\w*|pasad\w*|pasa\b|pas[o\u00f3]\b|"
                       r"verde\b|correct\w*)")
_RE_QA3_B = re.compile(r"(?i)\bnivel\s*3\s*[:\-\u2013\u2014=>]*\s*(?:ok|superad\w*|aprobad\w*|completad\w*|pasad\w*|verde)\b")
_RE_QA3_C = re.compile(r"(?i)\b(?:superad[oa]|aprobad[oa]|completad[oa]|pasad[oa]|supero|apruebo|complete|pase|pas[eo])\s+"
                       r"(?:con\s+exito\s+)?(?:el\s+|la\s+)?(?:qa\s+(?:final|nivel\s*3)|nivel\s*3)\b")
_RE_QA3_NEG = re.compile(r"(?i)\b(?:no|aun|todavia|a\u00fan|todav\u00eda|falta\w*|antes|hasta|cuando|cu\u00e1ndo|si|para|sin|tras|"
                         r"cuanto|quiero|debera|deber\u00e1|hay\s+que|toca|luego|despues|despu\u00e9s|ojala|cuando)\b")


def _afirma_qa3(texto: str) -> bool:
    """True si el texto AFIRMA el QA final/nivel 3 superado (no preguntas, ni futuro, ni negaciones, ni NO PROBADO)."""
    for frase in re.split(r"(?<=[.!\n])\s+|\n", texto or ""):
        if "?" in frase or "NO PROBADO" in frase:
            continue
        for rx in (_RE_QA3_A, _RE_QA3_B, _RE_QA3_C):
            m = rx.search(frase)
            if m and not _RE_QA3_NEG.search(frase[max(0, m.start() - 40):m.start()]):
                return True
    return False


def _ultimo_mensaje_asistente(transcript: str) -> str:
    ultimo = ""
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for linea in f:
            try:
                o = json.loads(linea)
            except ValueError:
                continue
            if o.get("type") == "USER_INPUT":
                ultimo = ""
            elif o.get("type") == "PLANNER_RESPONSE" and o.get("content"):
                ultimo = str(o["content"])
    return ultimo


def _cargar_nivel3():
    global _N3_MOD
    if _N3_MOD is None:
        import importlib.util

        ruta = AQUI.parent / "antigravity" / "herramientas" / "qa" / "nivel3.py"
        spec = importlib.util.spec_from_file_location("nova_nivel3", ruta)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _N3_MOD = mod
    return _N3_MOD


def revisar_qa_n3(datos: dict) -> dict:
    """Puerta de QA nivel 3 (ver arriba). Nunca rompe el hook."""
    conv = str(datos.get("conversationId", ""))
    try:
        if _conf_hooks().get("qa_puerta_n3", True) is False:
            return {}
        transcript = str(datos.get("transcriptPath") or "")
        if not transcript or not Path(transcript).exists():
            return {}
        if not _afirma_qa3(_ultimo_mensaje_asistente(transcript)):
            return {}
        try:
            n3 = _cargar_nivel3()
        except Exception as ex:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_sin_modulo", "error": f"{ex.__class__.__name__}: {ex}"[:150]})
            return {}
        qa = n3._qa()
        cands: list[str] = [str(w) for w in (datos.get("workspacePaths") or []) if str(w).strip()]
        if datos.get("cwd"):
            cands.append(str(datos["cwd"]))
        try:
            cands += _codigo_escrito_en_turno(transcript)[0]
        except Exception:
            pass
        raices: list[Path] = []
        for c in cands:
            try:
                r = qa.raiz_de(c) or (Path(c) if Path(c).is_dir() else None)
                if r and qa.buscar_qa_json(r) and r not in raices:
                    raices.append(r)
            except Exception:
                continue
        if not raices:
            return {}
        problemas: list[str] = []
        raiz_mala = None
        informe = ""
        for r in raices:
            try:
                v = n3.validar(str(r))
            except n3.ErrorConfig as ex:
                apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_config_invalida", "motivo": str(ex)[:150]})
                continue
            if v["veredicto"] != "OK":
                raiz_mala, informe = r, v.get("informe", "")
                problemas = list(v["problemas"]) + [f"{i}: FALLA" for i in v["fallos"] if not any(p.startswith(i) for p in v["problemas"])]
                veredicto = v["veredicto"]
                break
        if raiz_mala is None:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_ok", "proyectos": len(raices)})
            return {}
        import hashlib

        pedido = str(datos.get("lastUserInput") or "")
        estado = leer_estado()
        clave = f"qa3:{conv}:" + hashlib.sha1(pedido.encode("utf-8")).hexdigest()[:12]
        veces = int(estado.get(clave) or 0)
        if veces >= MAX_VECES_QA_N3:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_puerta_soltada", "veredicto": veredicto,
                     "motivo": "; ".join(problemas)[:150]})
            return {}
        estado[clave] = veces + 1
        try:
            ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
        except OSError:
            pass
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_continue", "vez": veces + 1, "veredicto": veredicto,
                 "problemas": len(problemas)})
        resumen = " | ".join(p[:140] for p in problemas[:8]) + (f" | ... y {len(problemas) - 8} mas" if len(problemas) > 8 else "")
        cmd = f"`<PYTHON> <NOVA_HOME>\\antigravity\\herramientas\\qa\\nivel3.py --proyecto \"{raiz_mala}\" --validar`"
        return {"decision": "continue", "reason": (
            f"[HOOK NOVA · QA NIVEL 3] Dices que el QA final esta superado, pero el informe no lo cumple "
            f"(veredicto {veredicto}; {informe or 'sin informe'}): {resumen}. Rellena el informe con pruebas reales de hoy "
            f"(si no existe: `nivel3.py --proyecto \"{raiz_mala}\"` lo genera), arregla lo que FALLE y valida con {cmd} "
            "hasta ver `QA NIVEL 3: OK`. Hasta entonces no digas QA final OK; si no se puede, di `NO PROBADO: <motivo>`.")}
    except Exception as ex:  # la puerta nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_qa3": f"{ex.__class__.__name__}: {ex}"[:200]})
        return {}


# 15/12 (Claude, fase A6): PUERTA DE "HECHO" CON EL QA NIVEL 2 EN SEGUNDO PLANO. Nova lanza `qa.py nivel2` en segundo plano
# (run_command con WaitMsBeforeAsync bajo) y al acabar le llega un aviso. Mientras corre, nivel2.py deja el marcador
# `.qa_sello_n2.en_curso.json` (nivel2.n2_en_curso). Si el ultimo mensaje de Nova AFIRMA el cierre (hecho/listo/...) o el nivel 2
# superado y hay una pasada VIVA en alguno de sus proyectos, se frena (maximo MAX_VECES_QA2_FONDO por mensaje del usuario y luego se
# suelta, nunca un bucle). Decir honestamente `QA nivel 2 EN CURSO` (sin afirmar el nivel 2 superado) se deja pasar.
# Apagable: "qa_puerta_n2_fondo": false. Sin cierre afirmado no se carga ningun modulo.
MAX_VECES_QA2_FONDO = 3
_N2_MOD = None
_RE_QA2_A = re.compile(r"(?i)\b(?:qa|control\s+de\s+calidad)\s*(?:nivel\s*2|n2)\b[\s:*`\-\u2013\u2014=>]*"
                       r"(?:est[a\u00e1]\s+|queda\s+|ha\s+quedado\s+)?(?:ok\b|superad\w*|aprobad\w*|completad\w*|pasad\w*|pasa\b|pas[o\u00f3]\b|"
                       r"verde\b|correct\w*)")
_RE_QA2_B = re.compile(r"(?i)\bnivel\s*2\s*[:\-\u2013\u2014=>]*\s*(?:ok|superad\w*|aprobad\w*|completad\w*|pasad\w*|verde)\b")
_RE_QA2_C = re.compile(r"(?i)\b(?:superad[oa]|aprobad[oa]|completad[oa]|pasad[oa]|supero|apruebo|complete|pase|pas[eo]|pas[e\u00e9])\s+"
                       r"(?:con\s+exito\s+)?(?:el\s+|la\s+)?(?:qa\s+(?:nivel\s*2|n2)|nivel\s*2)\b")
_RE_QA2_NEG = _RE_QA3_NEG


def _afirma_qa2(texto: str) -> bool:
    """True si el texto AFIRMA el QA nivel 2 superado (no preguntas, ni futuro, ni negaciones, ni NO PROBADO)."""
    for frase in re.split(r"(?<=[.!\n])\s+|\n", texto or ""):
        if "?" in frase or "NO PROBADO" in frase:
            continue
        for rx in (_RE_QA2_A, _RE_QA2_B, _RE_QA2_C):
            m = rx.search(frase)
            if m and not _RE_QA2_NEG.search(frase[max(0, m.start() - 40):m.start()]):
                return True
    return False


def _cargar_nivel2():
    """nivel2.py por ruta (perezoso: solo cuando el mensaje afirma un cierre)."""
    global _N2_MOD
    if _N2_MOD is None:
        import importlib.util

        ruta = AQUI.parent / "antigravity" / "herramientas" / "qa" / "nivel2.py"
        spec = importlib.util.spec_from_file_location("nova_nivel2_turno", ruta)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        _N2_MOD = mod
    return _N2_MOD


_RE_CMD_N2 = re.compile(r"(?i)\bqa\.py[\"']?\s+nivel2\b|\bnivel2\.py\b")
_RE_PROYECTO_ARG = re.compile(r"""--proyecto(?:\s+|=)(?:\\?"([^"]+?)\\?"|'([^']+)'|(\S+))""")


def _proyectos_de_comandos_n2(transcript: str) -> list[str]:
    """Rutas `--proyecto` de los run_command de la conversacion que lanzan `qa.py ... nivel2` o `nivel2.py`."""
    import nova_verificacion as nv

    res: list[str] = []
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for linea in f:
            try:
                o = json.loads(linea)
            except ValueError:
                continue
            if o.get("type") != "PLANNER_RESPONSE":
                continue
            for tc in o.get("tool_calls") or []:
                args = tc.get("args")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except ValueError:
                        continue
                if not isinstance(args, dict):
                    continue
                cmd = nv._desescapar(str(args.get("CommandLine") or args.get("command") or ""))
                if not cmd or not _RE_CMD_N2.search(cmd):
                    continue
                for m in _RE_PROYECTO_ARG.finditer(cmd):
                    ruta = (m.group(1) or m.group(2) or m.group(3) or "").strip().strip("\"'")
                    if ruta and ruta not in res:
                        res.append(ruta)
    return res


def revisar_qa_n2_en_curso(datos: dict) -> dict:
    """Puerta de 'hecho' con QA nivel 2 en segundo plano (ver arriba). Nunca rompe el hook."""
    conv = str(datos.get("conversationId", ""))
    try:
        if _conf_hooks().get("qa_puerta_n2_fondo", True) is False:
            return {}
        transcript = str(datos.get("transcriptPath") or "")
        if not transcript or not Path(transcript).exists():
            return {}
        msg = _ultimo_mensaje_asistente(transcript)
        afirma2 = _afirma_qa2(msg)
        if not (_dice_cierre(msg) or afirma2):
            return {}
        qa = _cargar_qa()
        n2 = _cargar_nivel2()
        cands: list[str] = [str(w) for w in (datos.get("workspacePaths") or []) if str(w).strip()]
        if datos.get("cwd"):
            cands.append(str(datos["cwd"]))
        for fuente in (lambda: _codigo_escrito_en_turno(transcript, toda=True)[0], lambda: _proyectos_de_comandos_n2(transcript)):
            try:
                cands += fuente()
            except Exception:
                pass
        vivo = None
        vistas: list[Path] = []
        for c in cands:
            try:
                r = qa.raiz_de(c) or (Path(c) if Path(c).is_dir() else None)
                if not r or r in vistas:
                    continue
                vistas.append(r)
                marca = n2.n2_en_curso(r)
                if marca:
                    vivo = (r, marca)
                    break
            except Exception:
                continue
        if vivo is None:
            return {}
        raiz, marca = vivo
        if "en curso" in msg.lower() and not afirma2:  # honesto: avisa de que sigue corriendo
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa2_en_curso_avisado", "proyecto": Path(raiz).name})
            return {}
        import hashlib

        pedido = str(datos.get("lastUserInput") or "")
        estado = leer_estado()
        clave = f"qa2f:{conv}:" + hashlib.sha1(pedido.encode("utf-8")).hexdigest()[:12]
        veces = int(estado.get(clave) or 0)
        if veces >= MAX_VECES_QA2_FONDO:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa2_en_curso_soltada", "proyecto": Path(raiz).name})
            return {}
        estado[clave] = veces + 1
        try:
            ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
        except OSError:
            pass
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa2_en_curso_continue", "vez": veces + 1, "proyecto": Path(raiz).name})
        partes = ", ".join(str(x) for x in marca.get("partes") or [])
        return {"decision": "continue", "reason": (
            f"[HOOK NOVA · QA] El QA nivel 2 de {Path(raiz).name} (partes {partes}) sigue corriendo en segundo plano desde "
            f"{n2._hhmm(marca)}. No digas hecho/listo ni QA nivel 2 OK hasta ver su resultado: no hagas polling con manage_task; "
            "sigue con otra cosa o termina el turno diciendo `QA nivel 2 EN CURSO` y, cuando llegue el aviso de fin, lee la 1a "
            "linea (`QA NIVEL 2: ...`). Si no quieres esperar: "
            f"`qa.py nivel2 --proyecto \"{raiz}\" --estado`.")}
    except Exception as ex:  # la puerta nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_qa2_fondo": f"{ex.__class__.__name__}: {ex}"[:200]})
        return {}


# 15/12 (Claude, plan de las 7 capas, F2): NIVEL 3 AL CERRAR EN M/L. La puerta de arriba solo mira el informe cuando Nova AFIRMA
# "QA final OK"; en un proyecto M o L (nova_tamano.exige) Nova puede cerrar sin haber pasado nunca el nivel 3. Aqui, cuando
# DICE que ha terminado, hay codigo escrito en un proyecto real M/L con qa.json y el nivel 3 no esta en OK (nivel3.validar:
# informe de hoy + herramientas `--auto` de hoy), se le RECUERDA con un freno SUAVE: UNA sola vez por mensaje del usuario
# ("pasa nivel3 --auto") y luego se suelta. Suave y no duro porque el n3 es lento y depende del entorno (Lighthouse, carga,
# semgrep con red): un bloqueo duro dejaria a Nova en bucle; el recordatorio una vez + la puerta dura de arriba (si afirma
# QA final OK sin informe valido) bastan. S y sin decidir: no se aplica. Va DESPUES del QA nivel 1 (sin sello n1 manda aquel).
# Apagable: "qa_n3_cierre": false. "NO PROBADO: motivo" lo suelta.
MAX_VECES_QA_N3_CIERRE = 1


def revisar_qa_n3_cierre(datos: dict) -> dict:
    """Recordatorio de nivel 3 al cerrar en proyectos M/L (ver arriba). Nunca rompe el hook."""
    conv = str(datos.get("conversationId", ""))
    try:
        cfg = _conf_hooks()
        if cfg.get("qa_n3_cierre", True) is False or cfg.get("qa_puerta_n3", True) is False:
            return {}
        transcript = str(datos.get("transcriptPath") or "")
        pedido = str(datos.get("lastUserInput") or "")
        if not transcript or not Path(transcript).exists() or RE_SIN_PROBAR.search(pedido):
            return {}
        rutas, texto = _codigo_escrito_en_turno(transcript, toda=True)
        if not rutas:
            return {}
        if str(AQUI) not in sys.path:
            sys.path.insert(0, str(AQUI))
        import nova_hook
        import nova_tamano

        raices: list[str] = []
        for r in rutas:
            raiz = nova_hook.proyecto_real_de(r)
            if raiz and raiz not in raices and nova_tamano.exige(raiz, "M"):
                raices.append(raiz)
        if not raices or not _dice_cierre(_ultimo_mensaje_asistente(transcript)):
            return {}
        if RE_NO_PROBADO.search(texto):
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_cierre_no_probado"})
            return {}
        n3 = _cargar_nivel3()
        pendiente = None
        for raiz in raices:
            try:
                v = n3.validar(raiz)
            except n3.ErrorConfig as ex:
                apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_cierre_config_invalida", "motivo": str(ex)[:150]})
                continue
            if v["veredicto"] != "OK":
                pendiente = (raiz, v)
                break
        if pendiente is None:
            return {}
        raiz, v = pendiente
        import hashlib

        estado = leer_estado()
        clave = f"qa3c:{conv}:" + hashlib.sha1(pedido.encode("utf-8")).hexdigest()[:12]
        veces = int(estado.get(clave) or 0)
        if veces >= MAX_VECES_QA_N3_CIERRE:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_cierre_soltado", "veredicto": v["veredicto"]})
            return {}
        estado[clave] = veces + 1
        try:
            ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
        except OSError:
            pass
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "qa3_cierre_recuerdo", "tamano": nova_tamano.tamano(raiz),
                 "veredicto": v["veredicto"], "problemas": len(v["problemas"])})
        cmd = f"`<PYTHON> <NOVA_HOME>\\antigravity\\herramientas\\qa\\nivel3.py --proyecto \"{raiz}\"`"
        return {"decision": "continue", "reason": (
            f"[HOOK NOVA · QA NIVEL 3 AL CERRAR] '{Path(raiz).name}' es un proyecto {nova_tamano.tamano(raiz)} (M o L): antes de decir "
            f"hecho/listo falta el QA nivel 3 de hoy (veredicto {v['veredicto']}: "
            + " | ".join(p[:120] for p in v["problemas"][:4]) + "). Un solo paso: "
            f"1) {cmd} (genera el informe QA_N3 con las listas del proyecto), 2) lo mismo con `--auto` (lanza a11y, contrato, endpoints, "
            "carga y semgrep, gitleaks y osv-scanner; lo que falte sale NO EJECUTADA con como instalarlo, nunca OK), 3) rellena el "
            "informe con pruebas de hoy y valida con `--validar` hasta ver `QA NIVEL 3: OK`. Es un recordatorio unico (no se repite). "
            "Si no se puede pasar aqui, di LITERALMENTE al usuario `NO PROBADO: <motivo>` en vez de hecho/listo.")}
    except Exception as ex:  # la puerta nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_qa3_cierre": f"{ex.__class__.__name__}: {ex}"[:200]})
        return {}


# 16/12 (Claude, kit de producción; decisión del usuario: "leer y checklist"): PUERTA DE PRODUCCION al DECIR. Si el ultimo mensaje
# de Nova AFIRMA que algo esta desplegado/publicado/en produccion y ninguna de las raices del trabajo (workspacePaths, cwd,
# archivos escritos) tiene el checklist de produccion en OK (nova_produccion.sello_valido), no puede cerrar: se le manda a
# PRODUCCION.md y al checklist, o a decir `NO PROBADO: <motivo>`. Maximo MAX_VECES_PROD por mensaje del usuario y luego se
# suelta (nunca un bucle). Apagable: "produccion_puerta": false. Sin modulo o con error no se bloquea (queda en telemetria).
MAX_VECES_PROD = 3
_PROD_MOD = None
_PROD_FIN = r"(?:producci[o\u00f3]n|production)"
_RE_PROD = [re.compile(p, re.I) for p in (
    # desplegado / desplegué / deployed / deploy hecho
    r"\bdesplegad[oa]s?\b", r"\bdespleg(?:u[e\u00e9]|[o\u00f3])\b", r"\bdeployed\b",
    r"\bdeploy\s+(?:hecho|completad[oa]|ok|correcto|terminado|finalizado|exitoso|done|complete\w*)\b",
    r"\bdespliegue\s+(?:hecho|completad[oa]|ok|correcto|terminado|finalizado|exitoso)\b",
    # en produccion con verbo de RESULTADO (revision de Claude 16/12: "esta en produccion" a secas describe, no afirma:
    # "la web que esta en produccion da 500"; vale "queda/ha quedado en produccion" o "ya esta en produccion")
    r"\b(?:qued[ao]n?|ha\s+quedado|han\s+quedado|qued[o\u00f3])\s+(?:\w+\s+){0,2}?en\s+" + _PROD_FIN,
    r"\bya\s+(?:est[a\u00e1]n?\s+)?en\s+" + _PROD_FIN,
    r"\b(?:subid[oa]s?|publicad[oa]s?|pasad[oa]s?|lanzad[oa]s?|puest[oa]s?)\s+(?:a|en)\s+" + _PROD_FIN,
    # publicada / subida en la tienda, el servidor...
    r"\b(?:public(?:ad[oa]s?|[e\u00e9]|[o\u00f3])|sub(?:id[oa]s?|[i\u00ed]))\b[^.\n]{0,40}?\b(?:en|a)\s+"
    r"(?:google\s+play|play\s+store|(?:la\s+)?app\s*store|la\s+tienda|el\s+servidor|el\s+hosting|" + _PROD_FIN + r")",
    # online / en vivo
    r"\b(?:qued[ao]n?|ha\s+quedado|qued[o\u00f3])\s+(?:ya\s+)?(?:online|en\s+vivo|en\s+l[i\u00ed]nea|live)\b",
    r"\bya\s+(?:est[a\u00e1]n?\s+)?(?:online|en\s+vivo|en\s+l[i\u00ed]nea|live)\b",
    # release publicada / subida
    r"\brelease\s+(?:publicad[oa]|subid[oa]|lanzad[oa]|creada)\b",
    r"\bpublic(?:ad[oa]|[e\u00e9]|[o\u00f3])\s+(?:la\s+|una\s+|nueva\s+|el\s+)*release\b",
)]
_RE_PROD_NEG = re.compile(r"(?i)\b(?:no|ni|aun|todavia|a\u00fan|todav\u00eda|falta\w*|antes|hasta|cuando|cu\u00e1ndo|si|para|sin|tras|"
                          r"cuanto|quiero|quieres|quiere|debera|deber\u00e1|deberia|deber\u00eda|hay\s+que|toca|luego|despues|despu\u00e9s|"
                          r"ojala|voy\s+a|vamos\s+a|va\s+a|puedo|podemos|podria|podr\u00eda|necesito|pendiente)\b")
# 16/12 (revision de Claude): "desplegado" de interfaz (menu desplegado, lista desplegada...) no es un despliegue
_RE_PROD_UI = re.compile(r"(?i)\b(?:men[u\u00fa]s?|submen[u\u00fa]s?|listas?|desplegables?|dropdowns?|acorde[o\u00f3]n\w*|"
                         r"panel(?:es)?|caj[o\u00f3]n|sidebar|barras?|selector\w*|combo\w*|opciones)\b")


def _afirma_produccion(texto: str) -> bool:
    """True si el texto AFIRMA que algo esta desplegado/publicado/en produccion (no preguntas, ni futuro, ni negaciones, ni
    NO PROBADO). Mismo estilo que _afirma_qa3: por frases y con una ventana de negacion de ~40 caracteres delante."""
    for frase in re.split(r"(?<=[.!\n])\s+|\n", texto or ""):
        if "?" in frase or "\u00bf" in frase or "NO PROBADO" in frase:
            continue
        for rx in _RE_PROD:
            for m in rx.finditer(frase):
                if _RE_PROD_UI.search(frase[max(0, m.start() - 30):m.start()]):
                    continue
                if not _RE_PROD_NEG.search(frase[max(0, m.start() - 40):m.start()]):
                    return True
    return False


def _cargar_produccion():
    """nova_produccion.py por ruta (esta junto a este archivo). Solo se importa cuando Nova dice que esta desplegado."""
    global _PROD_MOD
    if _PROD_MOD is None:
        import importlib.util

        ruta = AQUI / "nova_produccion.py"
        spec = importlib.util.spec_from_file_location("nova_produccion_turno", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _PROD_MOD = mod
    return _PROD_MOD


def _raiz_produccion(c: str):
    """Raiz git de la ruta c (o la propia carpeta si no hay git); None si no existe nada."""
    try:
        r = _cargar_qa().raiz_de(c)
    except Exception:
        r = None
    if r:
        return Path(r)
    p = Path(c)
    return p if p.is_dir() else None


def revisar_produccion(datos: dict) -> dict:
    """Puerta de produccion al decir (ver arriba). Nunca rompe el hook."""
    conv = str(datos.get("conversationId", ""))
    try:
        cfg = _conf_hooks()
        if cfg.get("produccion_puerta", True) is False:
            return {}
        transcript = str(datos.get("transcriptPath") or "")
        if not transcript or not Path(transcript).exists():
            return {}
        if not _afirma_produccion(_ultimo_mensaje_asistente(transcript)):
            return {}
        try:
            prod = _cargar_produccion()
        except Exception as ex:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "prod_sin_modulo", "error": f"{ex.__class__.__name__}: {ex}"[:150]})
            return {}
        horas = cfg.get("produccion_horas", 24)
        horas = float(horas) if isinstance(horas, (int, float)) and not isinstance(horas, bool) and horas > 0 else 24.0
        cands: list[str] = [str(w) for w in (datos.get("workspacePaths") or []) if str(w).strip()]
        if datos.get("cwd"):
            cands.append(str(datos["cwd"]))
        texto = ""
        try:
            escritos, texto = _codigo_escrito_en_turno(transcript, toda=True)
            cands += escritos
        except Exception:
            pass
        raices: list[Path] = []
        for c in cands:
            try:
                r = _raiz_produccion(c)
                if r and r not in raices:
                    raices.append(r)
            except Exception:
                continue
        primero = None
        for r in raices:
            try:
                valido, motivo = prod.sello_valido(r, horas)
            except Exception as ex:
                valido, motivo = False, f"error: {ex.__class__.__name__}"
            if valido:
                apuntar({"evento": "Stop", "conv": conv[:8], "decision": "prod_sello_ok", "proyecto": r.name})
                return {}
            if primero is None:
                primero = (r, motivo)
        if RE_NO_PROBADO.search(texto):
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "prod_no_probado",
                     "motivo": RE_NO_PROBADO.search(texto).group(1)[:150]})
            return {}
        motivo = primero[1] if primero else "no se ha podido saber de que carpeta es"
        import hashlib

        pedido = str(datos.get("lastUserInput") or "")
        estado = leer_estado()
        clave = f"prod:{conv}:" + hashlib.sha1(pedido.encode("utf-8")).hexdigest()[:12]
        veces = int(estado.get(clave) or 0)
        if veces >= MAX_VECES_PROD:
            apuntar({"evento": "Stop", "conv": conv[:8], "decision": "prod_puerta_soltada", "motivo": str(motivo)[:100]})
            return {}
        estado[clave] = veces + 1
        try:
            ESTADO.write_text(json.dumps(dict(list(estado.items())[-300:])), encoding="utf-8")
        except OSError:
            pass
        apuntar({"evento": "Stop", "conv": conv[:8], "decision": "prod_continue", "vez": veces + 1, "motivo": str(motivo)[:100]})
        donde = f"'{primero[0]}'" if primero else "este proyecto"
        carpeta = f"\"{primero[0]}\"" if primero else "<carpeta>"
        guia = "<NOVA_HOME>\\antigravity\\herramientas\\produccion\\PRODUCCION.md"
        cmd = f"`<PYTHON> \"{AQUI / 'nova_produccion.py'}\" checklist --proyecto {carpeta}`"
        return {"decision": "continue", "reason": (
            f"[HOOK NOVA \u00b7 PRODUCCION] Dices que est\u00e1 desplegado/publicado, pero no hay checklist de producci\u00f3n v\u00e1lido de {donde} "
            f"({motivo}). Lee {guia} y pasa {cmd} marcando cada item OK o 'NO PROBADO: motivo' hasta ver CHECKLIST PRODUCCION: OK. "
            "Si no se ha publicado de verdad o no se puede comprobar, dilo al usuario: `NO PROBADO: <motivo>`.")}
    except Exception as ex:  # la puerta nunca rompe el hook
        apuntar({"evento": "Stop", "conv": conv[:8], "error_produccion": f"{ex.__class__.__name__}: {ex}"[:200]})
        return {}


# ---------------------------------------------------------------- SESIONES de proyecto (19/12, Claude, a pedido del usuario)
# Proyectos con PLANO.md / coordinacion\sesiones (o proyecto real segun nova_reales): al PRIMER turno de la conversacion principal
# se ejecuta `nova_sesion.py iniciar` y su resumen se inyecta como pieza "sesion"; en el Stop, si hubo ediciones en el proyecto y no
# se ha ejecutado `nova_sesion.py cerrar`, se frena UNA vez por mensaje. Los subagentes no reciben nada. Nunca bloquea: si la
# herramienta falla o tarda mas de SESION_TIMEOUT_S, solo queda en telemetria. Se apaga con "sesiones": false en nova_hooks_config.json.
SESION_PY = Path.home() / ".gemini" / "antigravity" / "herramientas" / "proyectos" / "nova_sesion.py"
SESION_TIMEOUT_S = 8
SESION_MAX_CHARS = 1500
RE_SESION_CERRAR = re.compile(r"nova_sesion\S*\s+['\"]?cerrar\b", re.I)


def _rutas_workspace(datos: dict) -> list[Path]:
    from urllib.parse import unquote

    res = []
    for w in datos.get("workspacePaths") or []:
        r = nova_sistema.de_uri(w)
        if "%" in r:
            r = unquote(r)
        if r.strip():
            res.append(Path(r))
    return res


def proyecto_con_sesiones(datos: dict) -> tuple[Path | None, str]:
    """(raiz, tipo) del workspace: 'plano' = hay PLANO.md o coordinacion\\sesiones; 'real_sin_plano' = proyecto real
    (nova_reales) con AGENTS.md pero sin PLANO.md. (None, '') si no es ninguno."""
    for w in _rutas_workspace(datos):
        try:
            for base in (w, w / "2_versiones"):
                coord = base / "coordinacion"
                if (w / "PLANO.md").is_file() or (coord / "PLANO.md").is_file() or (coord / "sesiones").is_dir():
                    return w, "plano"
            import nova_reales

            if nova_reales.es_real(w) and (w / "AGENTS.md").is_file():
                return w, "real_sin_plano"
        except Exception:
            continue
    return None, ""


def _es_principal(datos: dict, exigir_mensaje: bool = True) -> bool:
    """Conversacion con el usuario delante (no un subagente): trae su mensaje (solo en PreInvocation) y su transcript no es de subagente."""
    if exigir_mensaje and not str(datos.get("lastUserInput") or "").strip():
        return False
    tp = str(datos.get("transcriptPath") or "")
    try:
        if tp and Path(tp).exists():
            import nova_autonomia

            return not nova_autonomia.es_subagente(tp)
    except Exception:
        pass
    return True


def _recortar_sesion(txt: str, maximo: int = SESION_MAX_CHARS) -> str:
    """Recorta el resumen de `iniciar` conservando entera (hasta ~800 car) la seccion CAMBIOS SIN REGISTRAR, que es la que
    importa; el resto de secciones se reparte lo que queda."""
    txt = re.sub(r"\x1b\[[0-9;]*m", "", txt).strip()
    if len(txt) <= maximo:
        return txt
    partes = re.split(r"(?m)^(?=-- )", txt)
    cambios = [p for p in partes if p.startswith("-- CAMBIOS")]
    otras = [p for p in partes if not p.startswith("-- CAMBIOS")]
    c = cambios[0].strip() if cambios else ""
    if len(c) > 800:
        c = c[:790].rstrip() + " [...]"
    cupo = max(maximo - len(c) - 10, 200)
    cada = max(cupo // max(len(otras), 1), 120)
    sal = [(o.strip() if len(o.strip()) <= cada else o.strip()[:cada - 6].rstrip() + " [...]") for o in otras]
    return "\n".join(x for x in (*sal, c) if x)[:maximo + 40]


def _python_para_sesion() -> str:
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe")) if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").is_file() else str(exe)


def _iniciar_sesion(raiz: Path) -> tuple[int, str]:
    import subprocess

    p = subprocess.run([_python_para_sesion(), str(SESION_PY), "iniciar", str(raiz)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=SESION_TIMEOUT_S,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return p.returncode, p.stdout or ""


def aviso_sesion(datos: dict) -> str:
    """Primer turno de la conversacion principal en un proyecto con PLANO/sesiones: resumen de `nova_sesion.py iniciar`."""
    if int(datos.get("invocationNum") or 0) != 0 or _conf_hooks().get("sesiones", True) is False:
        return ""
    conv = str(datos.get("conversationId") or "")
    if not conv or not _es_principal(datos) or es_automatizacion(datos):
        return ""
    raiz, tipo = proyecto_con_sesiones(datos)
    if not raiz:
        return ""
    estado, clave = leer_estado(), f"sesion:{conv}"
    if estado.get(clave):
        return ""
    estado[clave] = True
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-200:])), encoding="utf-8")
    except OSError:
        pass
    if tipo == "real_sin_plano":
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "sesion", "tipo": tipo})
        return ("[SESION DE PROYECTO] Proyecto real con AGENTS.md pero SIN PLANO.md/ESTADO.md. Antes de construir algo grande, "
                "crealos con las plantillas de la skill estructura-proyectos (seccion 8: plantilla_profesional\\PLANO.md.plantilla "
                "y ESTADO.md.plantilla) y reparte los roles ahi.")
    t0 = time.time()
    try:
        rc, out = _iniciar_sesion(raiz)
    except Exception as ex:  # timeout, python/git ausentes...: no se bloquea nada
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "sesion", "tipo": tipo,
                 "error": f"{ex.__class__.__name__}: {str(ex)[:120]}", "ms": round((time.time() - t0) * 1000)})
        return ""
    if rc != 0 or not out.strip():
        apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "sesion", "tipo": tipo, "rc": rc,
                 "ms": round((time.time() - t0) * 1000)})
        return ""
    resumen = _recortar_sesion(out)
    apuntar({"evento": "PreInvocation", "conv": conv[:8], "decision": "sesion", "tipo": tipo, "car": len(resumen),
             "ms": round((time.time() - t0) * 1000)})
    return (f"[SESION DE PROYECTO] Este proyecto lleva registro de sesiones (`nova_sesion.py iniciar` ya ejecutado):\n{resumen}\n"
            "ORDEN: lee PLANO.md y ESTADO.md ANTES de tocar nada. Si arriba hay CAMBIOS SIN REGISTRAR en zona DELICADA, "
            "dicselo al usuario antes de seguir.")


def _modelo_de_transcript(transcript: str) -> str:
    m = ""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if '"PLANNER_RESPONSE"' in linea:
                    try:
                        m = str(json.loads(linea).get("model") or m)
                    except ValueError:
                        pass
    except OSError:
        pass
    return m


def _ediciones_y_cierre(transcript: str, raiz: Path) -> tuple[list[str], bool]:
    """(rutas editadas dentro de `raiz` fuera del registro, ejecutado `nova_sesion.py cerrar` en la conversacion)."""
    import nova_verificacion as nv

    base = _norm_ruta(raiz)
    editadas, cerrado = [], False
    with open(transcript, encoding="utf-8", errors="replace") as f:
        for linea in f:
            if '"PLANNER_RESPONSE"' not in linea:
                continue
            try:
                o = json.loads(linea)
            except ValueError:
                continue
            for tc in o.get("tool_calls") or []:
                nombre = str(tc.get("name") or "")
                if nombre == "run_command" and RE_SESION_CERRAR.search(json.dumps(tc.get("args"), ensure_ascii=False)):
                    cerrado = True
                    continue
                ruta = nv._ruta_args(tc.get("args"))
                if not (re.search(r"write|edit|replace", nombre) and ruta and os.path.isabs(ruta)):
                    continue
                n = _norm_ruta(ruta)
                rel = n[len(base):].lstrip("\\/").replace("/", "\\") if n.startswith(base + os.sep) or n.startswith(base + "/") else ""
                if not rel or rel.startswith("coordinacion\\") or "\\coordinacion\\" in rel or Path(rel).name.upper() in ("PLANO.MD", "ESTADO.MD"):
                    continue
                if ruta not in editadas:
                    editadas.append(ruta)
    return editadas, cerrado


def revisar_sesion(datos: dict) -> dict:
    """Stop: ediciones en un proyecto con PLANO/sesiones y sin `nova_sesion.py cerrar` -> UN freno por mensaje."""
    if _conf_hooks().get("sesiones", True) is False:
        return {}
    transcript = str(datos.get("transcriptPath") or "")
    if not transcript or not Path(transcript).exists() or not _es_principal(datos, exigir_mensaje=False):
        return {}
    raiz, tipo = proyecto_con_sesiones(datos)
    if not raiz or tipo != "plano":
        return {}
    editadas, cerrado = _ediciones_y_cierre(transcript, raiz)
    if not editadas or cerrado:
        return {}
    conv = str(datos.get("conversationId", ""))
    ultimo_id, _ = respuestas_del_turno(transcript)
    estado, clave = leer_estado(), f"{conv}:{ultimo_id}:sesion"
    if estado.get(clave):  # una sola vez por mensaje del usuario
        return {}
    estado[clave] = True
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-200:])), encoding="utf-8")
    except OSError:
        pass
    modelo = _modelo_de_transcript(transcript) or "<tu modelo real>"
    apuntar({"evento": "Stop", "conv": conv[:8], "decision": "sesion_sin_cerrar", "ediciones": len(editadas)})
    return {"decision": "continue", "reason": (
        f"[HOOK NOVA · SESION] Has editado {len(editadas)} archivo(s) de este proyecto ({raiz.name}) y no has cerrado la sesion. "
        f"Ahora, antes de terminar: `& $env:NOVA_PYTHON \"{SESION_PY}\" cerrar \"{raiz}\" --agente Nova --modelo \"{modelo}\" "
        "--rol <orquestador|programador|revisor...> --resumen \"<que hiciste, 1-3 frases>\" "
        "--tests \"<comando: resultado REAL>\" --pendiente \"<lo que queda>\"`. Si no ejecutaste tests, dejalo sin --tests "
        "(queda como TESTS: NO EJECUTADOS). Luego dile al usuario en una linea que la sesion quedo registrada.")}


def stop(datos: dict) -> dict:
    if agente_externo(datos):  # 07/12: agy de un agente externo: sin voz ni correcciones de Nova
        return {}
    avisar_voz(datos)
    if actualizando():  # v4.0: con Nova a medio cambiar, el cierre del turno no pide nada; el siguiente vuelve a mirar
        apuntar({"evento": "Stop", "conv": str(datos.get("conversationId", ""))[:8], "decision": "actualizando"})
        return {}
    transcript = datos.get("transcriptPath") or ""
    if not transcript or not Path(transcript).exists():
        return {}
    try:  # 19/12: deja rastro de que el Stop SI llega a un subagente (sin USER_INPUT); antes no se podia saber
        import nova_autonomia

        if nova_autonomia.es_subagente(transcript):
            apuntar({"evento": "Stop", "conv": str(datos.get("conversationId", ""))[:8], "decision": "stop_subagente"})
    except Exception:
        pass
    try:  # 20/11: informe del orquestador (nunca rompe el hook)
        informe_orquestador(datos, medir_conv(transcript))
    except Exception as ex:
        apuntar({"evento": "Stop", "conv": str(datos.get("conversationId", ""))[:8], "error_informe_orq": str(ex)[:200]})
    try:  # T-91: Nova termino el turno: si avisó del atasco se limpia; si no, queda 'atasco_sin_avisar' en la telemetria
        if _conf_hooks().get("atascos", True) is not False:
            import nova_atascos

            forzar = nova_atascos.cerrar_en_stop(datos, apuntar)
            if forzar:
                return forzar
    except Exception as ex:
        apuntar({"evento": "Stop", "conv": str(datos.get("conversationId", ""))[:8], "error_atascos": str(ex)[:200]})
    conv = str(datos.get("conversationId", ""))
    ultimo_id, texto = respuestas_del_turno(transcript)
    n = lineas_de_codigo(texto)
    pedido = str(datos.get("lastUserInput") or "")
    if n <= MAX_LINEAS or RE_AUTORIZA.search(pedido):
        return (revisar_leccion(datos, texto) or revisar_bufer(datos, texto) or revisar_autonomia(datos)
                or revisar_visual(datos) or revisar_qa(datos) or revisar_qa_n2_en_curso(datos) or revisar_qa_n3(datos) or revisar_qa_n3_cierre(datos)
                or revisar_produccion(datos) or revisar_compilado(datos) or revisar_verificacion(datos)
                or _seguro(revisar_sesion, datos))
    estado = leer_estado()
    clave = f"{conv}:{ultimo_id}"
    if estado.get(clave):  # una sola correccion por mensaje del usuario (nunca un bucle)
        return {}
    estado[clave] = True
    try:
        ESTADO.write_text(json.dumps(dict(list(estado.items())[-200:])), encoding="utf-8")
    except OSError:
        pass
    apuntar({"evento": "Stop", "conv": conv[:8], "lineas_codigo_chat": n, "decision": "continue"})
    return {"decision": "continue", "reason": (
        f"[HOOK NOVA] Has escrito unas {n} lineas de codigo en el chat desde la nube: eso incumple la ley 14 (el codigo va "
        "en archivos, no en el chat). Ahora, en un mensaje corto: 1) dile al usuario que te has saltado la regla, "
        "2) ofrecele escribirlo en sus archivos con edit_file/write_file (pregunta la carpeta si no la sabes). "
        "NO vuelvas a pegar el codigo.")}


STOP_LENTO_S, STOP_CASI_CORTADO_S = 1.0, 8.0  # hooks.json corta el Stop a los 10 s


def _stop_medido(datos: dict, t0: float) -> dict:
    """22/12 (P-20): apunta los Stop de mas de 1 s; a los 8 s deja rastro ANTES de que Antigravity lo corte."""
    base = {"evento": "Stop", "conv": str(datos.get("conversationId", ""))[:8]}
    reloj = threading.Timer(STOP_CASI_CORTADO_S, apuntar, [{**base, "decision": "stop_casi_cortado"}])
    reloj.daemon = True
    reloj.start()
    try:
        return stop(datos)
    finally:
        reloj.cancel()
        if time.time() - t0 >= STOP_LENTO_S:
            apuntar({**base, "decision": "stop_lento", "ms": round((time.time() - t0) * 1000)})


def main() -> None:
    t0 = time.time()
    modo = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        datos = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", errors="replace") or "{}")
        # la llamada de prueba del Doctor solo comprueba que arranca: no gasta avisos ni cuenta como mensaje recibido
        salida = {} if datos.get("conversationId") == "doctor" else pre(datos) if modo == "pre" else _stop_medido(datos, t0) if modo == "stop" else {}
    except Exception as ex:  # un hook roto nunca deja a Nova sin trabajar
        apuntar({"evento": modo, "error_hook": f"{ex.__class__.__name__}: {ex}", "ms": round((time.time() - t0) * 1000)})
        salida = {}
    # ASCII puro (í...): la consola de Windows usa cp1252 y un caracter raro del adjunto rompia la salida
    sys.stdout.write(json.dumps(salida, ensure_ascii=True))


if __name__ == "__main__":
    main()
