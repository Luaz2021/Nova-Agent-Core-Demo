r"""
NOVA · FRENO DE VERIFICACION + MODO PROFE (23/11/2026, Claude, a pedido del usuario: "para quedar bien siempre me da la
razon; le digo cosas sin sentido y me dice tienes razon y yo patino, no aprendo nada").

Medido el 23/11 en memory\chat_logs: 27 respuestas de noviembre EMPIEZAN dando la razon ("Tienes toda la razon",
"Exacto", "Diste en el clavo"...), varias sin haber comprobado nada.

Lo usa nova_hook_turno.py:
  - Stop: si la respuesta final EMPIEZA dando la razon y en el turno NO hubo ninguna llamada (no leyo, no ejecuto,
    no busco) -> 1 "continue": comprobarlo de verdad y responder en MODO PROFE.
    Tambien si el usuario pidio verificar ("¿seguro?", "/verifica") y Nova contesto sin ninguna llamada.
  - PreInvocation: si el usuario escribe "¿seguro?" / "/verifica" / "compruebalo" -> aviso de investigar ANTES.
NO frena (pasa):
  - hubo llamadas en el turno (leyo/ejecuto/busco: comprobo algo)
  - El usuario habla de lo que Nova HIZO en esta conversacion ("te dije", "no te pedi", "te pedi solo"): eso se ve
    en el propio chat, no hace falta comprobar nada fuera
  - El usuario da una preferencia o una decision ("prefiero", "me gusta", "quiero que", "hazlo asi"): no hay nada
    que verificar
Una vez por mensaje del usuario (nunca un bucle). Telemetria: verificacion_continue / verificacion_ok_*.
"""

import json
import re
from pathlib import Path

# La respuesta EMPIEZA dando la razon (primeros ~160 caracteres, sin la linea del bufer)
RE_DA_RAZON = re.compile(
    r"(?i)^[\s*_>¡!\"'“«]*(s[ií],?\s+)?(tienes\s+(toda\s+la\s+|mucha\s+|toda\s+)?raz[oó]n|llevas\s+raz[oó]n|exact(o|amente)|"
    r"correct(o|ísimo|isimo)|efectivamente|en\s+efecto|as[ií]\s+es|diste\s+en\s+el\s+clavo|has\s+dado\s+en\s+el\s+clavo|"
    r"buen[ao]\s+(observaci[oó]n|punto|apunte|ojo)|totalmente\s+de\s+acuerdo|de\s+acuerdo\s+contigo|bien\s+visto|"
    r"muy\s+bien\s+visto|cierto)\b"
)
# el usuario habla de lo que Nova hizo en el chat (se comprueba leyendo la conversacion, no hace falta herramienta)
RE_SOBRE_EL_CHAT = re.compile(
    r"(?i)\b(te\s+dije|ya\s+te\s+dije|te\s+ped[ií]|no\s+te\s+ped[ií]|no\s+te\s+he\s+pedido|solo\s+te\s+ped[ií]|"
    r"te\s+he\s+dicho|no\s+te\s+dije|me\s+dijiste|dijiste\s+que|antes\s+dijiste|no\s+me\s+hiciste\s+caso)\b"
)
# Preferencias o decisiones del usuario: no hay verdad que comprobar
RE_PREFERENCIA = re.compile(
    r"(?i)\b(prefiero|me\s+gusta(n|r[ií]a)?|no\s+me\s+gusta|quiero\s+que|quisiera|hazlo\s+as[ií]|d[eé]jalo\s+as[ií]|"
    r"mejor\s+(hazlo|ponlo|d[eé]jalo|qu[ií]talo|usa|pon)|me\s+quedo\s+con|elijo|vamos\s+con)\b"
)
# el usuario pide comprobar
RE_VERIFICA = re.compile(
    r"(?i)(¿\s*seguro\s*\??|^\s*seguro\s*\?|est[aá]s\s+segur[ao]|/verifica\b|verif[ií]ca(lo|la|me)?\b|"
    r"compr[uú]eba(lo|la)?\b|contr[aá]sta(lo|la)?\b|invest[ií]ga(lo)?\s+antes|no\s+me\s+des\s+la\s+raz[oó]n)"
)
RE_SOLO_BUFER = re.compile(r"(?is)^\s*\[(BUFER EN|COMPACTACION AUTOMATICA|LIMITE DE SESION)[^\]]*\][^\n]*\n*")

MODO_PROFE = (
    "MODO PROFE (el usuario quiere APRENDER, no que le des la razon): empieza con ✅ 'Tenias razon' o ❌ 'No exactamente' "
    "(o 🟡 'En parte') segun lo que COMPROBASTE; luego el POR QUE en 2-3 lineas, sin rollo; y al final 'Para "
    "comprobarlo tu:' con el comando, el archivo o la busqueda exacta. Si se equivoca, diselo claro y con respeto."
)
MSG_CONTINUE = (
    "[HOOK NOVA · VERIFICACION] Le has dado la razon al usuario (\"{frase}\") SIN comprobar nada en este turno. "
    "No respondas de memoria para quedar bien. Ahora, sin repetir lo anterior: 1) compruebalo DE VERDAD con tus "
    "herramientas (lee el archivo o el codigo, ejecutalo, o busca la fuente oficial / documentacion); 2) responde en "
    + MODO_PROFE
)
MSG_SIN_VERIFICAR = (
    "[HOOK NOVA · VERIFICA] el usuario te pidio que lo COMPROBARAS y has contestado sin usar ninguna herramienta. "
    "Ahora: investiga de verdad (lee, ejecuta o busca la fuente) y responde en " + MODO_PROFE
)
MSG_PRE_VERIFICA = (
    "[HOOK NOVA · VERIFICA] el usuario pide que lo compruebes: investiga ANTES de responder (lee el archivo, ejecuta, "
    "o busca la fuente oficial). Nada de memoria ni de darle la razon por quedar bien. Responde en " + MODO_PROFE
)


def _limpiar_pedido(texto: str) -> str:
    return re.sub(r"(?s)<ADDITIONAL_METADATA>.*|<USER_SETTINGS_CHANGE>.*|</?USER_REQUEST>", "", texto or "").strip()


def turnos(transcript: str):
    """Genera, por cada mensaje del usuario: {'pedido', 'llamadas', 'final', 'id'}."""
    actual = None
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                tipo = o.get("type")
                if tipo == "USER_INPUT":
                    if actual:
                        yield actual
                    actual = {"pedido": _limpiar_pedido(str(o.get("content") or "")), "llamadas": 0, "final": "",
                              "id": str(o.get("step_index", ""))}
                elif tipo == "PLANNER_RESPONSE" and actual is not None:
                    actual["llamadas"] += len(o.get("tool_calls") or [])
                    # la linea del bufer (la pide otro freno) se quita; si detras hay respuesta, esa cuenta
                    contenido = RE_SOLO_BUFER.sub("", str(o.get("content") or "")).strip()
                    if contenido:
                        actual["final"] = contenido
    except OSError:
        pass
    if actual:
        yield actual


def ultimo_turno(transcript: str) -> dict:
    t = {"pedido": "", "llamadas": 0, "final": "", "id": ""}
    for t in turnos(transcript):
        pass
    return t


def apertura(final: str) -> str:
    return RE_SOLO_BUFER.sub("", final or "").lstrip()[:160]


def decidir(turno: dict, pedido: str = "") -> tuple[str, str]:
    """('sin_comprobar'|'sin_verificar'|'', frase o motivo ok_* para la telemetria)."""
    pedido = pedido or turno.get("pedido", "")
    inicio = apertura(turno.get("final", ""))
    pide_verificar = bool(RE_VERIFICA.search(pedido))
    m = RE_DA_RAZON.search(inicio)
    if not m and not pide_verificar:
        return "", ""
    if turno.get("llamadas"):
        return "", "ok_comprobo"
    if pide_verificar:
        return "sin_verificar", inicio[:120]
    if RE_SOBRE_EL_CHAT.search(pedido):
        return "", "ok_sobre_el_chat"
    if RE_PREFERENCIA.search(pedido):
        return "", "ok_preferencia"
    return "sin_comprobar", inicio[:120]


def mensaje(tipo: str, frase: str) -> str:
    return MSG_SIN_VERIFICAR if tipo == "sin_verificar" else MSG_CONTINUE.format(frase=frase.replace('"', "'")[:100])


# ------------------------------------------------------------------------------------------------------------------
# 23/11 (Claude, regla web-001 de aprendido.jsonl, x5): REVISION VISUAL antes de dar por terminado un cambio de web.
# Si en el turno Nova escribio/edito .html/.css/.js de un proyecto (fuera de .gemini) y cierra diciendo que esta listo
# SIN haber pasado herramientas\revision_visual\revisar.py despues del ultimo cambio -> 1 "continue".
# ------------------------------------------------------------------------------------------------------------------
RE_WEB = re.compile(r"(?i)\.(html?|css|js|jsx|tsx|vue|svelte)$")
RE_ESCRIBE = re.compile(r"(?i)(write|edit|replace|create)")
RE_DICE_LISTO = re.compile(
    r"(?i)\b(listo|list[ao]s|hecho|terminad[oa]|verificad[oa]|comprobad[oa]|ya\s+est[aá]|corregid[oa]|arreglad[oa]|"
    r"solucionad[oa]|funciona|qued[oó]|ya\s+no\s+(se\s+ve|parece|sale)|all\s+\d+\s+pages\s+ok|recarga\s+con)\b")
RE_NO_REVISES = re.compile(r"(?i)\b(no\s+(lo\s+)?revises|sin\s+revis(ar|i[oó]n)|no\s+hace\s+falta\s+(revisar|mirar))\b")
CASA = str(Path.home() / ".gemini").lower()
MSG_REVISION = (
    "[HOOK NOVA · REVISION VISUAL] Has cambiado {archivos} y vas a darlo por terminado SIN MIRARLO como lo ve el usuario "
    "(error web-001, ya van 5). Medir con Playwright o que compile NO es mirar. Ahora: "
    "& $env:NOVA_PYTHON \"<NOVA_HOME>\\antigravity\\herramientas\\revision_visual\\revisar.py\" \"{carpeta}\" "
    "(si es un mockup de movil anade --marco <selector del marco>, p. ej. .phone-frame). Sin InternVL (06/12: nada "
    "local en proyectos reales): las capturas del informe las MIRAS TU. Si sale REVISAR o ves algo mal, arreglalo y "
    "repite. En tu respuesta pon el VEREDICTO, los problemas que viste y la ruta del informe.md."
)

# 20/12 (Claude, modos de trabajo): revisar.py sin --secciones no basta; con --secciones hay que ABRIR las capturas.
MSG_SIN_SECCIONES = (
    "[HOOK NOVA · REVISION VISUAL] Has pasado revisar.py sobre {archivos} pero SIN --secciones: eso solo da la pagina "
    "entera, no cada bloque. Repitelo con: & $env:NOVA_PYTHON \"<NOVA_HOME>\\antigravity\\herramientas\\revision_visual\\"
    "revisar.py\" \"{carpeta}\" --secciones --tocados {tocados} y abre luego con read_file las capturas de seccion que "
    "imprime. En tu respuesta pon el VEREDICTO y los problemas que viste."
)
MSG_CAPTURAS = (
    "[HOOK NOVA · REVISION VISUAL] Abre con read_file estas capturas de las secciones tocadas antes de cerrar: {rutas}. "
    "Mira que las tarjetas hermanas tengan el mismo ancho y tratamiento de imagen."
)


def _ruta_args(args) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return ""
    if not isinstance(args, dict):
        return ""
    for k in ("Path", "TargetFile", "AbsolutePath", "FilePath", "path", "file_path"):
        v = args.get(k)
        if v:
            return _desescapar(str(v))
    return ""


def _desescapar(v: str) -> str:
    """Antigravity guarda cada argumento como texto JSON ("\"g:\\\\Mi unidad...\""): se decodifica para comparar rutas."""
    v = v.strip()
    if v.startswith('"'):
        try:
            v = json.loads(v)
        except ValueError:
            v = v.strip('"')
    v = str(v).strip()
    # solo si envuelven el texto entero: en  qa.py --proyecto 'C:/con espacios'  la del final es de la ruta
    return v[1:-1] if len(v) > 1 and v[0] == v[-1] == "'" else v


def _comando(args) -> str:
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return args
    if not isinstance(args, dict):
        return ""
    return _desescapar(str(args.get("CommandLine") or args.get("command") or ""))


# 20/12 (Claude, modos de trabajo): lo que cuenta como "abrir una captura" (herramientas de ver archivo/imagen)
RE_LEE = re.compile(r"(?i)(view_file|read_file|view_image|open_file|view_media|read_image)")
RE_CAPS_LINEA = re.compile(r"Para cerrar el QA visual abre con read_file estas capturas:\s*(.+)")
RE_PNG = re.compile(r"(?i)[A-Za-z]:[\\/][^\r\n,\"]*?\.png|[^\s,\"'\r\n]+\.png")


def _es_vista(ruta: str) -> bool:
    """20/12 (Claude, modos de trabajo): archivos de BACKEND (server.js, routes/, api/...) no son vista: no piden revision."""
    try:
        import nova_carriles

        return not nova_carriles._es_archivo_servidor(Path(ruta))
    except Exception:  # noqa: BLE001  (si no se puede cargar, se cuenta como vista: mejor frenar de mas que de menos)
        return True


def _norm(ruta: str) -> str:
    return str(ruta).replace("\\", "/").strip().strip("\"'").lower()


def _capturas_de_salida(texto: str) -> tuple[list[str], list[dict]]:
    """Del texto que imprimio revisar.py: (capturas de seccion, incidencias). Mira la linea 'Para cerrar el QA visual...',
    el JSON impreso y, si nada de eso sale, el revision_visual.json de la carpeta 'Informe: ...\\informe.md'."""
    caps: list[str] = []
    incs: list[dict] = []
    for linea in (texto or "").splitlines():
        ls = linea.strip()
        if ls.startswith("{") and "capturas_secciones" in ls:
            try:
                o = json.loads(ls)
                caps += [str(x) for x in o.get("capturas_secciones") or []]
                incs += [x for x in o.get("incidencias") or [] if isinstance(x, dict)]
            except ValueError:
                pass
    if not caps:
        m = RE_CAPS_LINEA.search(texto or "")
        if m:
            caps = [x.strip() for x in m.group(1).split(", ") if x.strip().lower().endswith(".png")]
    if not caps:
        m = re.search(r"Informe:\s*(.+?informe\.md)", texto or "")
        if m:
            try:
                o = json.loads((Path(m.group(1).strip()).parent / "capturas" / "revision_visual.json").read_text(encoding="utf-8"))
                caps = [str(x) for x in o.get("capturas_secciones") or []]
                incs = [x for x in o.get("incidencias") or [] if isinstance(x, dict)]
            except (OSError, ValueError):
                pass
    return list(dict.fromkeys(caps)), incs


def revision_turno(transcript: str) -> dict:
    """Del ultimo mensaje del usuario al final: archivos web (de vista) cambiados, si paso revisar.py despues, si con
    --secciones, que capturas salieron y cuales abrio, y la respuesta final."""
    vacio = {"pedido": "", "web": [], "revisado": False, "final": "", "secciones": False, "caps": [], "incidencias": [],
             "abiertos": [], "tocados_cmd": ""}
    info = dict(vacio)
    leyendo_salida = False
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                try:
                    o = json.loads(linea)
                except ValueError:
                    continue
                if o.get("type") == "USER_INPUT":
                    info = {**{k: (list(v) if isinstance(v, list) else v) for k, v in vacio.items()},
                            "pedido": _limpiar_pedido(str(o.get("content") or ""))}
                    leyendo_salida = False
                elif o.get("type") == "PLANNER_RESPONSE":
                    leyendo_salida = False
                    for tc in o.get("tool_calls") or []:
                        nombre = str(tc.get("name") or "")
                        ruta = _ruta_args(tc.get("args"))
                        cmd = _comando(tc.get("args"))
                        if RE_ESCRIBE.search(nombre) and RE_WEB.search(ruta) and not ruta.lower().startswith(CASA):
                            if _es_vista(ruta):
                                info["web"].append(ruta)
                                info["revisado"] = False  # un cambio despues de revisar obliga a revisar otra vez
                        elif "revision_visual" in cmd and "revisar.py" in cmd:
                            info["revisado"] = True
                            info["secciones"] = "--secciones" in cmd
                            info["tocados_cmd"] = cmd
                            info["caps"], info["incidencias"], info["abiertos"] = [], [], []
                            leyendo_salida = True
                        elif RE_LEE.search(nombre) and ruta.lower().endswith(".png"):
                            info["abiertos"].append(_norm(ruta))
                    contenido = RE_SOLO_BUFER.sub("", str(o.get("content") or "")).strip()
                    if contenido:
                        info["final"] = contenido
                elif leyendo_salida:  # la salida de revisar.py va en el paso siguiente a la llamada
                    caps, incs = _capturas_de_salida(str(o.get("content") or ""))
                    if caps or incs:
                        info["caps"] = list(dict.fromkeys(info["caps"] + caps))
                        info["incidencias"] += incs
                    leyendo_salida = False
    except OSError:
        pass
    return info


def carpeta_web(rutas: list[str]) -> str:
    """La carpeta del proyecto: la mas cercana (subiendo) que tenga .html."""
    p = Path(rutas[-1]).parent
    for d in (p, *p.parents[:3]):
        try:
            if any(d.glob("*.html")):
                return str(d)
        except OSError:
            break
    return str(p)


def _caps_pendientes(info: dict) -> list[str]:
    """20/12 (Claude, modos de trabajo): capturas de seccion de las paginas tocadas de las que NO se ha abierto ninguna.
    Si lo tocado es css/js (no se sabe la pagina) o ninguna captura casa con las paginas tocadas, valen todas."""
    caps = info.get("caps") or []
    abiertos = set(info.get("abiertos") or [])
    paginas = list(dict.fromkeys(Path(r).stem for r in info.get("web", []) if r.lower().endswith((".html", ".htm"))))
    grupos = [[c for c in caps if Path(c.replace("\\", "/")).name.startswith(p + "__sec_")] for p in paginas]
    grupos = [g for g in grupos if g] or [caps]
    pendientes: list[str] = []
    for g in grupos:
        if g and not any(_norm(c) in abiertos or Path(_norm(c)).name in {Path(a).name for a in abiertos} for c in g):
            pendientes += g
    return pendientes


def decidir_revision(info: dict, pedido: str = "") -> tuple[str, str]:
    """('revision_visual'|'revision_sin_secciones'|'revision_capturas', archivos) si hay que frenar; ('', motivo_ok) si no."""
    if not info.get("web"):
        return "", ""
    if RE_NO_REVISES.search(pedido or info.get("pedido", "")):
        return "", "ok_no_revises"
    if not RE_DICE_LISTO.search(info.get("final", "")):
        return "", "ok_no_dice_listo" if not info.get("revisado") else "ok_revisado"
    nombres = ", ".join(list(dict.fromkeys(Path(r).name for r in info["web"]))[:4])
    tipo = ""
    if not info.get("revisado"):
        tipo = "revision_visual"
    elif not info.get("secciones"):
        tipo = "revision_sin_secciones"
    elif info.get("caps") and _caps_pendientes(info):
        tipo = "revision_capturas"
    info["_tipo"] = tipo
    return (tipo, nombres) if tipo else ("", "ok_revisado")


def mensaje_revision(info: dict, archivos: str) -> str:
    tipo = info.get("_tipo") or decidir_revision(info, info.get("pedido", ""))[0]
    if tipo == "revision_sin_secciones":
        tocados = ",".join(dict.fromkeys(Path(r).name for r in info["web"]))
        return MSG_SIN_SECCIONES.format(archivos=archivos, carpeta=carpeta_web(info["web"]), tocados=tocados)
    if tipo == "revision_capturas":
        rutas = ", ".join(_caps_pendientes(info)[:6])
        msg = MSG_CAPTURAS.format(rutas=rutas)
        hd = [i for i in info.get("incidencias") or [] if i.get("tipo") == "hermanas_desiguales"]
        if hd:
            paginas = ", ".join(list(dict.fromkeys(str(i.get("pagina", "?")) for i in hd))[:4])
            msg += f" El informe marca hermanas_desiguales en: {paginas}."
        return msg
    return MSG_REVISION.format(archivos=archivos, carpeta=carpeta_web(info["web"]))
