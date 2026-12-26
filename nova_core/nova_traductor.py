"""
TRADUCTOR DE ENCARGOS de Nova (06/12/2026, Claude con el usuario). Determinista: sin IA, sin red, sin tokens.

Problema: el usuario escribe informal ("hazme una web premium para un cortador de jamon"). Nova rellena lo que falta a su
manera (cara de IA) y, sin el prefijo "Modo encargo:", se queda en modo charla y el hook le frena las herramientas.
Este modulo convierte el mensaje en un ENCARGO COMPLETO (plantillas_encargo.json, editable sin tocar codigo).

API
  detectar(mensaje)          -> "web" | "movil" | "escritorio" | "panel" | "software" | None
  analizar(mensaje)          -> {"tipo", "motivo", "texto"}  (el porque de cada None)
  extraer_datos(mensaje, t)  -> {"nivel", "cliente", "negocio", "carpeta", "avisos", "preguntas"}
  traducir(mensaje)          -> texto del encargo ("Modo encargo: ...") o None si no hay que traducir
  traducir_detalle(mensaje)  -> dict con todo (tipo, nivel, cliente, carpeta, preguntas, avisos, encargo, motivo, tecnica)
  inyectar(evento)           -> evento PreInvocation modificado (lastUserInput = encargo) o None. Conectado en nova_hook_turno.py pre() (06/12).
  analizar_tecnica(msg, t)   -> {"aplica", "detectado": {...}, "preguntas": [...]}  (13/12: seccion tecnica, ver abajo)

HEURISTICA (decide si un mensaje ES un encargo de diseno; ante la duda NO se toca, porque una traduccion de mas
arruina una charla y una de menos solo deja a Nova como estaba):
  encargo = VERBO DE PEDIDO (hazme, crea, monta, disena, genera, prepara, necesito, quiero, dame, rehaz...)
          + OBJETO DE DISENO (web, pagina, landing, app, aplicacion, escritorio, flet, dashboard, panel...)
          y NO es charla.
  Es charla (None) si: ya empieza por "Modo encargo:"; empieza por pregunta o peticion de explicacion (que, como,
  por que, explicame, que opinas...); lleva signos de pregunta sin una peticion directa ("hazme", "crea", "puedes
  hacerme"...); dice "quiero saber/entender"; o solo MENCIONA el objeto sin pedirlo ("la web de ayer quedo fea").
  Los verbos de modificar (arregla, cambia, edita, anade, sube...) no cuentan: eso no es un diseno nuevo.
  Un verbo precedido de "no" tampoco cuenta ("no hagas la web").
TIPO si hay varios objetos: gana el que aparece PRIMERO tras el pedido ("una web para mi app" -> web); "app" o
  "aplicacion" a secas -> movil, salvo que se nombre escritorio/windows/flet/pc -> escritorio.
NIVEL (solo palabras explicitas): normal|chill|top|premium. "pro" NO existe: se avisa y se pregunta. Varios niveles
  distintos: se pregunta. En movil/escritorio/panel el nivel es SIEMPRE top (decision del usuario, 06/12).
Lo que falta (nivel en web, cliente, carpeta) NO se inventa: el encargo manda a Nova PREGUNTARLO una sola vez.

13/12/2026 (Claude): nuevo tipo "software" (API, backend, bot, script, servicio, scraper, CRM/ERP, sistema de gestion,
  base de datos...). "app"/"aplicacion" a secas sigue siendo movil/escritorio y "software" a secas sigue siendo
  escritorio (decision de los tests de 06/12); gana el objeto que aparece primero. Nivel top fijo, no se pregunta.
  SECCION TECNICA: todo encargo software, movil, escritorio o panel (y web solo si el mensaje habla de usuarios, pagos,
  base de datos o datos personales) lleva un bloque con el encabezado EXACTO "SECCION TECNICA (construccion segura)":
  lo que el mensaje ya dice (por palabras, determinista), pasos fijos (ARQUITECTURA.md, revisor, revision cruzada) y
  las PREGUNTAS DE ARQUITECTURA (plantillas_encargo.json, "preguntas_tecnicas") que el mensaje NO responde, que se
  preguntan en el mismo bloque PREGUNTA que cliente y carpeta. Nada se inventa.

  CASO B (13/12/2026): PIEZA NUEVA EN UN PROYECTO YA EMPEZADO. detectar_existente(mensaje, carpeta) -> bool, prudente:
  "de/del/al/en/para el proyecto", "este proyecto", "que ya tengo", "ya empezado", "existente", "mi app/programa/api...",
  o una carpeta del mensaje que ya existe en disco con codigo. traducir_detalle devuelve "existente". Si es True: la
  pregunta de carpeta pasa a "carpeta del proyecto" y la SECCION TECNICA suma los pasos de plantillas "existente"
  (leer ARQUITECTURA.md o diagnostico --existente, seguir la organizacion que ya hay, no reorganizar, identidad visual
  de la app). Textos en plantillas_encargo.json, clave "existente".

CLI:  python nova_traductor.py "<mensaje>"      imprime tipo y encargo
      python nova_traductor.py --json "<mensaje>"  salida estructurada
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PLANTILLAS = AQUI / "plantillas_encargo.json"

TIPOS = ("web", "movil", "escritorio", "panel", "software")
TIPOS_TECNICOS = ("software", "movil", "escritorio", "panel")
NIVELES = ("normal", "chill", "top", "premium")
PLATAFORMAS_NO_CLIENTE = {"android", "ios", "iphone", "windows", "mac", "linux", "flet", "google", "python", "excel",
                          "nova", "claude"}
NO_NEGOCIO = {"movil", "telefono", "pc", "ordenador", "escritorio", "windows", "android", "iphone", "ios", "tablet",
              "web", "navegador", "equipo", "trabajo", "mi", "ti", "ella"}


# --------------------------------------------------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------------------------------------------------
def _plano(s: str) -> str:
    """Minusculas y sin tildes, SIN cambiar la longitud (las posiciones valen para el texto original)."""
    s = unicodedata.normalize("NFC", s or "")
    out = []
    for ch in s:
        base = next((c for c in unicodedata.normalize("NFD", ch) if unicodedata.category(c) != "Mn"), ch)
        out.append(base.lower())
    return "".join(out)


RE_ADJUNTO = re.compile(r"\[adjunto local:\s*[^\]\r\n]+?\s*\]")
RE_PREFIJO = re.compile(r"(?i)^\s*(\[voz\]\s*)?(nova\s*[,:]\s*)?")


def _limpiar(mensaje: str) -> str:
    """Quita adjuntos del hook y los prefijos '[voz]' / 'Nova,' para analizar solo lo que dice el usuario."""
    t = RE_ADJUNTO.sub("", mensaje or "")
    return RE_PREFIJO.sub("", t, count=1).strip()


def cargar_plantillas() -> dict:
    d = json.loads(PLANTILLAS.read_text(encoding="utf-8"))
    if os.name != "nt":  # v4.0: en el JSON van con \\ y en macOS y Linux asi no existen
        d["rutas"] = {k: v.replace("\\", "/") for k, v in d["rutas"].items()}
    return d


# --------------------------------------------------------------------------------------------------------------------
# Detectar
# --------------------------------------------------------------------------------------------------------------------
RE_YA_ENCARGO = re.compile(r"^\s*modo\s+encargo\b|\bmodo\s+encargo\s*:")

RE_CHARLA_INICIO = re.compile(
    r"^(que|como|por que|porque|cual|cuales|cuando|donde|quien|cuanto|cuantos|cuantas|explica\w*|expl[ií]came|"
    r"cuenta\w*|cuentame|dime|dices|opinas|sabes|crees|piensas|ayudame a entender|me explicas|tengo una duda|"
    r"una pregunta|oye,? (que|como|por que)|es mejor|se puede|puede ser|hay alguna|existe)\b")
RE_CHARLA_EN_TEXTO = re.compile(
    r"\b(que opinas|que te parece|que piensas|opinas|explicame|cuentame|dime si|que es (una|un)\b|que diferencia|"
    r"para que sirve|ventajas|desventajas|(quiero|necesito|me gustaria) (saber|entender|que me expliques|"
    r"que me cuentes|preguntarte|consultarte))")

_VERBOS_PEDIDO = (
    r"haz|hazme|hazmela|hazmelo|hazlo|hacerme|hagas|hacer|hagamos|hagame|hazmelas|crea|creame|crear|crearme|crees|"
    r"monta|montame|montar|montes|disena|disename|disenar|disenes|genera|generame|generar|prepara|preparame|preparar|"
    r"construye|construyeme|construir|desarrolla|desarrollame|desarrollar|programa|programame|programar|rehaz|rehazme|"
    r"rehace|redisena|redisename|redisenar|necesito|necesitamos|quiero|queremos|quisiera|me gustaria|me hace falta|"
    r"hace falta|dame|ponme|echame|sacame|saca|dibuja|dibujame|maqueta|maquetame|diseno de")
RE_PEDIDO = re.compile(rf"\b({_VERBOS_PEDIDO})\b")
RE_IMPERATIVO = re.compile(
    r"\b(haz|hazme|hazmela|hazmelo|hazlo|crea|creame|monta|montame|disena|disename|genera|generame|prepara|preparame|"
    r"construye|construyeme|desarrolla|desarrollame|programa|programame|rehaz|rehazme|redisena|redisename|necesito|"
    r"necesitamos|quiero|queremos|dame|ponme|maqueta|maquetame|dibuja|dibujame)\b")
RE_CORTES = re.compile(
    r"\b(puedes|podrias|podeis|puedo pedirte|serias capaz de|te importaria|quieres)\b.{0,25}?"
    r"\b(hacer|hacerme|crear|crearme|montar|montarme|disenar|disenarme|generar|prepararme|preparar|programar|"
    r"programarme|construir|construirme|desarrollar)\b|"
    r"\bme\s+(haces|montas|creas|disenas|preparas|generas|programas|desarrollas|construyes)\b")

# Objetos de diseno: (tipo, regex). "app"/"aplicacion" a secas se resuelve aparte.
_OBJETOS = (
    ("panel", re.compile(r"\b(dashboard|cuadros? de mandos?|panel(?! solar)(?! de paneles)( de (control|administracion|"
                         r"admin|gestion|mando|mandos|estadisticas))?|back-?office|intranet)\b")),
    ("web", re.compile(r"\b(web ?app|aplicaciones? web|app web|pagina( web)?s?|paginas web|sitio( web)?|sitios web|"
                       r"web(site)?s?|landing( page)?s?|tienda (online|virtual)|e-?commerce|portfolio|portafolio|"
                       r"blog)\b")),
    ("movil", re.compile(r"\b(app|apps|aplicacion|aplicaciones)\b( \w+){0,2} (movil|moviles|android|ios|iphone|"
                         r"telefono|tablet)\b|\b(app|aplicacion) para (el )?(movil|telefono)\b")),
    ("escritorio", re.compile(r"\b(escritorio|flet|software|tkinter|pyqt|electron|programa (de escritorio|para "
                              r"(windows|pc|ordenador)))\b")),
    ("software", re.compile(r"\b(apis?|rest ?apis?|api rest|backends?|back-?ends?|bots?|scripts?|microservicios?|"
                            r"servicios? (web|rest|backend|de fondo|en segundo plano)|scrapers?|web ?scraping|crawlers?|"
                            r"crm|erp|cruds?|webhooks?|automatizacion(es)?|bases? de datos|fastapi|django|flask|"
                            r"sistemas? de (gestion|inventario|reservas|facturacion|control|stock|citas|pedidos|"
                            r"ventas|turnos|tickets)|app con (datos|base de datos|usuarios))\b")),
)
RE_APP_GENERICA = re.compile(r"\b(app|apps|aplicacion|aplicaciones)\b")
RE_PLATAFORMA_ESCRITORIO = re.compile(r"\b(escritorio|windows|flet|pc|ordenador|tkinter|pyqt|electron|portatil)\b")
RE_ANDROID_SUELTO = re.compile(r"\b(android|ios|iphone)\b")


def _verbo_valido(t: str) -> bool:
    """Hay verbo de pedido que no va negado ('no hagas', 'no quiero')."""
    for m in RE_PEDIDO.finditer(t):
        antes = t[max(0, m.start() - 14):m.start()]
        if re.search(r"\b(no|ni|nunca|jamas)\s+(\w+\s+)?$", antes):
            continue
        return True
    return False


def _objeto(t: str) -> tuple[str | None, int]:
    """Tipo de diseno por el objeto que aparece primero. Devuelve (tipo, posicion)."""
    mejor: tuple[str | None, int] = (None, 10 ** 9)
    for tipo, rx in _OBJETOS:
        m = rx.search(t)
        if m and m.start() < mejor[1]:
            mejor = (tipo, m.start())
    # "app"/"aplicacion" a secas: escritorio si se nombra algo de escritorio, si no movil
    m = RE_APP_GENERICA.search(t)
    if m and m.start() < mejor[1]:
        tipo = "escritorio" if RE_PLATAFORMA_ESCRITORIO.search(t) else "movil"
        mejor = (tipo, m.start())
    if mejor[0] is None:
        m = RE_ANDROID_SUELTO.search(t)
        if m:
            mejor = ("movil", m.start())
    return mejor


def analizar(mensaje: str) -> dict:
    """Decide si el mensaje es un encargo de diseno. {'tipo': str|None, 'motivo': str, 'texto': limpio}."""
    texto = _limpiar(mensaje)
    t = _plano(texto)

    def no(motivo: str) -> dict:
        return {"tipo": None, "motivo": motivo, "texto": texto}

    if not t:
        return no("vacio")
    if RE_YA_ENCARGO.search(t):
        return no("ya_es_encargo: empieza por 'Modo encargo:' (no se traduce dos veces)")
    if RE_CHARLA_INICIO.search(t):
        return no("charla: empieza como pregunta o peticion de explicacion")
    if RE_CHARLA_EN_TEXTO.search(t):
        return no("charla: pide opinion, explicacion o saber algo")
    tipo, _pos = _objeto(t)
    if tipo is None:
        return no("sin objeto de diseno (web, app, panel...): no es un encargo de diseno")
    if not _verbo_valido(t):
        return no("sin verbo de pedido: solo menciona el objeto de pasada")
    if "?" in texto and not RE_IMPERATIVO.search(t) and not RE_CORTES.search(t):
        return no("charla: es una pregunta, no una peticion directa")
    if tipo == "software" and not _RE_SOFTWARE_FUERTE.search(t) and not _senal_de_datos(t):
        # 13/12 (Claude): "hazme un script que renombre fotos" no es un encargo de construccion (6 preguntas de mas).
        return no("software pequeno (script/bot/automatizacion) sin datos, usuarios ni pagos: no se traduce")
    return {"tipo": tipo, "motivo": "pedido de diseno: verbo de pedido + objeto de diseno", "texto": texto}


# 13/12 (Claude): script/bot/automatizacion/scraper/webhook solo son encargo de software si hablan de datos de negocio,
# base de datos, usuarios o pagos. API, backend, CRM, sistema de gestion... siempre lo son.
_RE_SOFTWARE_FUERTE = re.compile(
    r"\b(apis?|rest ?apis?|api rest|backends?|back-?ends?|microservicios?|servicios? (web|rest|backend)|crm|erp|cruds?|"
    r"bases? de datos|fastapi|django|flask|sistemas? de (gestion|inventario|reservas|facturacion|control|stock|citas|"
    r"pedidos|ventas|turnos|tickets)|app con (datos|base de datos|usuarios))\b")
_RE_SENAL_BD = re.compile(r"\b(sqlite|postgres(ql)?|mysql|mariadb|mongodb|supabase|firebase|bases? de datos)\b")


def _senal_de_datos(t: str) -> bool:
    return bool(_RE_SENAL_BD.search(t) or _RE_EXISTENTE.search(t) or _RE_TEC["datos"].search(t) or _RE_TEC["usuarios"].search(t)
                or _RE_TEC["pagos"].search(t))


def detectar(mensaje: str) -> str | None:
    """web | movil | escritorio | panel | software | None (None = no es un encargo de diseno: no se toca)."""
    return analizar(mensaje)["tipo"]


# --------------------------------------------------------------------------------------------------------------------
# Datos
# --------------------------------------------------------------------------------------------------------------------
_RE_NIVELES = {
    "premium": re.compile(r"\bpremium\b"),
    "top": re.compile(r"\btop\b(?!\s*\d)"),
    "chill": re.compile(r"\bchill\b"),
    "normal": re.compile(r"\bnormal(ita)?\b"),
}
RE_PRO = re.compile(r"\bpro\b")
# Sinonimos de nivel NORMAL ("algo sencillito"): solo valen si el usuario no dijo ningun nivel explicito ("premium pero simple" = premium).
_RE_NIVEL_NORMAL_DEBIL = re.compile(r"\b(?:sencill(?:ito|ita|o|a)s?|simples?|basic[oa]s?)\b")

_N = r"[A-ZÁÉÍÓÚÑ][\wÁÉÍÓÚÑáéíóúñ&'’.-]*(?:\s+(?:(?:de|del|la|los|y)\s+)?[A-ZÁÉÍÓÚÑ0-9][\wÁÉÍÓÚÑáéíóúñ&'’.-]*){0,3}"
_RE_CLIENTE = (
    re.compile(rf"(?i:\bcliente|\bclienta)\s*[:\-]?\s*[\"“']?({_N})"),
    re.compile(rf"(?i:\bse\s+llama|\bllamad[oa]|\bde\s+nombre)\s*[:\-]?\s*[\"“']?({_N})"),
    re.compile(rf"(?i:\b(?:para|de)\s+(?:la\s+empresa|el\s+negocio|la\s+marca|el\s+restaurante|la\s+cafeter[ií]a|el\s+bar"
               rf"|la\s+tienda|la\s+cl[ií]nica|el\s+estudio))\s+[\"“']?({_N})"),
    re.compile(rf"(?i:\b(?:peluquer[ií]a|cl[ií]nica|taller|restaurante|cafeter[ií]a|bar|tienda|estudio|bufete|"
               rf"gimnasio|panader[ií]a|pasteler[ií]a)\s+(?:de|del))\s+[\"“']?({_N})"),
    re.compile(rf"\bpara\s+[\"“']?({_N})"),
)
_RE_NEGOCIO = re.compile(
    r"(?i)\b(?:para|pa|de)\s+(?:un|una|unos|unas|el|la|los|las|mi|mis|nuestro|nuestra)\s+(?P<n>[^,.;:!?\n]+?)"
    r"(?=\s+(?:con|que|donde|pero|nivel|de\s+nivel|en\s+la\s+carpeta|en\s+[A-Za-z]:|llamad[oa]|se\s+llama|premium|"
    r"top|chill|normal|pro)\b|[,.;:!?\n]|$)")
_RE_RUTA = re.compile(r"[\"“']((?:[A-Za-z]:\\|~?/)[^\"”'\n]+)[\"”']|(?<![\w\"'])([A-Za-z]:\\[^\s\"'<>|,;]+)"
                      r"|(?<![\w\"'./:])((?:/(?:Users|home|Volumes|mnt|media)/|~/)[^\s\"'<>|,;]+)")
_RE_CARPETA = re.compile(r"(?i:\bcarpeta)\s+(?:(?i:llamada|que\s+se\s+llame)\s+)?[\"“']?([\w.\-\\/]+)")
_CARPETA_BASURA = {"nueva", "de", "del", "la", "el", "que", "en", "para", "con", "y", "donde", "propia", "misma",
                   "aparte", "distinta"}


def _nivel(t: str) -> tuple[list[str], bool]:
    """(niveles explicitos que aparecen, aparece 'pro')."""
    vistos = sorted((m.start(), n) for n, rx in _RE_NIVELES.items() for m in [rx.search(t)] if m)
    if not vistos and _RE_NIVEL_NORMAL_DEBIL.search(t):
        vistos = [(0, "normal")]
    return [n for _, n in vistos], bool(RE_PRO.search(t))


def _primero(rxs, texto: str) -> str:
    for rx in rxs:
        for m in rx.finditer(texto):
            nombre = m.group(1).strip(" .,'’\"”")
            if nombre and _plano(nombre.split()[0]) not in PLATAFORMAS_NO_CLIENTE:
                return nombre
    return ""


def extraer_datos(mensaje: str, tipo: str) -> dict:
    """Nivel, cliente, negocio y carpeta del mensaje. Lo que falta va a 'preguntas' (nunca se inventa)."""
    texto = _limpiar(mensaje)
    t = _plano(texto)
    pl = cargar_plantillas()
    preg = pl["preguntas"]
    avisos: list[str] = []
    preguntas: list[str] = []

    niveles, pro = _nivel(t)
    nivel: str | None = None
    if tipo == "web":
        if len(set(niveles)) == 1:
            nivel = niveles[0]
        elif len(set(niveles)) > 1:
            avisos.append(f"el usuario nombra varios niveles ({', '.join(niveles)}): no se elige uno por el.")
            preguntas.append(preg["nivel_ambiguo"].replace("{NIVELES}", ", ".join(niveles)))
        if pro:
            avisos.append("el usuario ha dicho 'pro': ese nivel NO existe en Nova (solo normal, chill, top, premium).")
            if nivel is None:
                preguntas.append(preg["nivel_pro"])
        if nivel is None and not preguntas:
            preguntas.append(preg["nivel"])
    else:
        nivel = "top"
        otros = [n for n in niveles if n != "top"]
        if otros or pro:
            dicho = ", ".join(otros + (["pro"] if pro else []))
            avisos.append(f"el usuario ha dicho '{dicho}', pero en apps y paneles el nivel es SIEMPRE top "
                          "(decision del usuario, 06/12): se ignora.")

    cliente = _primero(_RE_CLIENTE, texto)
    negocio = ""
    m = _RE_NEGOCIO.search(texto)
    if m:
        cand = m.group("n").strip()[:80]
        if _plano(cand) not in NO_NEGOCIO and _plano(cand.split()[0]) not in NO_NEGOCIO and cand != cliente:
            negocio = cand
    if not cliente:
        preguntas.append(preg["cliente"])

    carpeta = ""
    mr = _RE_RUTA.search(texto)
    if mr:
        carpeta = (mr.group(1) or mr.group(2)).strip().rstrip(".")
    else:
        for mc in _RE_CARPETA.finditer(texto):
            c = mc.group(1).strip(".,")
            if c and _plano(c) not in _CARPETA_BASURA:
                carpeta = c
                break
    if not carpeta:
        preguntas.append(preg["carpeta"])

    return {"nivel": nivel, "cliente": cliente, "negocio": negocio, "carpeta": carpeta, "avisos": avisos,
            "preguntas": preguntas}


# --------------------------------------------------------------------------------------------------------------------
# Seccion tecnica (13/12/2026): lo que el mensaje ya dice sobre datos, usuarios, pagos, stack y despliegue
# --------------------------------------------------------------------------------------------------------------------
ENCABEZADO_TECNICO = "SECCION TECNICA (construccion segura)"  # otro componente lo detecta por este texto exacto

_RE_TEC = {
    "datos": re.compile(r"\b(pedidos?|clientes?|facturas?|reservas?|inventario|productos?|citas?|ventas?|stock|"
                        r"pacientes?|alumnos?|empleados?|tareas?|proveedores?|gastos?|presupuestos?|turnos?|tickets?|"
                        r"albaranes|recibos?|contactos?|usuarios?|articulos?|materiales?|cursos?|socios?)\b"),
    "almacenamiento": re.compile(r"\b(sqlite|postgres(ql)?|mysql|mariadb|mongodb|supabase|firebase|bases? de datos|"
                                 r"excel|csv|json|archivos?|ficheros?)\b"),
    # 13/12: "admin"/"administradores" a secas NO responden quien ve que (un panel de admin debe preguntar roles)
    "usuarios": re.compile(r"\b(login|log-?in|inicio de sesion|iniciar sesion|registro de usuarios|usuarios?|"
                           r"roles?|empleados?|contrasenas?|autenticacion|permisos?|cuentas? de)\b"),
    "pagos": re.compile(r"\b(pagos?|pagar|stripe|tarjetas?|cobros?|cobrar|paypal|bizum|suscripcion(es)?|checkout|"
                        r"pasarela)\b"),
    "personales": re.compile(r"\b(dni|nif|datos personales|rgpd|salud|historial medico|pacientes?|clientes?|"
                             r"emails?|correos? electronicos?|direcci(on|ones)|"
                             r"(?<!para el )(?<!en el )(?<!del )(?<!mi )telefonos?)\b"),
    "stack": re.compile(r"\b(python|flet|fastapi|django|flask|node(js)?|supabase|firebase|sqlite|postgres(ql)?|mysql|"
                        r"mongodb|javascript|typescript|react|telegram|sqlalchemy)\b"),
    "mantenimiento": re.compile(r"\b(mantenimiento|mantener|mantendra|mantengo|mantenga|mantiene|soporte|"
                                r"lo llevo yo|lo llevara|lo lleva)\b"),
    "despliegue": re.compile(r"\b(vps|docker|nube|cloud|localmente|en local|windows|servidor|hosting|railway|"
                             r"render|vercel|heroku|aws|azure|netlify|en mi pc|en mi ordenador|en el pc)\b"),
}
# "sin pagos", "no hay login": la respuesta ya esta dada (es un "no") y no se vuelve a preguntar
_RE_NEGADO = re.compile(r"\b(sin|no (hay|lleva|tiene|habra|quiero|necesito|usa|usara|guarda))\s+(\w+\s+){0,2}$")
_PREGUNTA_DE = {"datos": ("datos", "almacenamiento"), "usuarios": ("usuarios",), "pagos": ("pagos",),
                "personales": ("personales",), "mantenimiento": ("mantenimiento",), "despliegue": ("despliegue",)}
_MISMO_SENTIDO = ("usuarios", "pagos", "personales")


def _negado(t: str, rx: re.Pattern) -> bool:
    """True si TODAS las apariciones van negadas ('sin pagos', 'no hay login')."""
    ms = list(rx.finditer(t))
    return bool(ms) and all(_RE_NEGADO.search(t[max(0, m.start() - 40):m.start()]) for m in ms)


def detectar_tecnica(mensaje: str) -> dict:
    """Lo que el mensaje ya dice, por palabras: {'datos': [...], 'usuarios': [...], ..., 'no_<x>': True si lo niega}."""
    t = _plano(_limpiar(mensaje))
    det: dict = {}
    for clave, rx in _RE_TEC.items():
        vistos: list[str] = []
        for m in rx.finditer(t):
            palabra = m.group(1)
            if palabra not in vistos:
                vistos.append(palabra)
        if not vistos:
            continue
        if clave in _MISMO_SENTIDO and _negado(t, rx):
            det["no_" + clave] = vistos
        else:
            det[clave] = vistos
    return det


def analizar_tecnica(mensaje: str, tipo: str | None) -> dict:
    """{'aplica': bool, 'detectado': {...}, 'preguntas': [...]}. Aplica a software/movil/escritorio/panel y a la web
    solo si habla de usuarios, pagos, base de datos o datos personales. Las preguntas son solo las que NO responde."""
    vacio = {"aplica": False, "detectado": {}, "preguntas": []}
    if tipo is None:
        return vacio
    det = detectar_tecnica(mensaje)
    if tipo == "web":
        fuerte = [p for p in det.get("personales", []) if p not in ("cliente", "clientes")]
        bd = [p for p in det.get("almacenamiento", []) if "base" in p]
        if not (det.get("usuarios") or det.get("pagos") or fuerte or bd):
            return vacio
    elif tipo not in TIPOS_TECNICOS:
        return vacio
    pt = cargar_plantillas().get("preguntas_tecnicas", {})
    preguntas = []
    for clave, respuestas in _PREGUNTA_DE.items():
        contestada = any(r in det or ("no_" + r) in det for r in respuestas)
        if not contestada and pt.get(clave):
            preguntas.append(pt[clave])
    return {"aplica": True, "detectado": det, "preguntas": preguntas}


_ETIQUETAS = (("datos", "Datos que guarda"), ("almacenamiento", "Donde los guarda"), ("usuarios", "Usuarios / roles"),
              ("no_usuarios", "Usuarios / roles (lo niega)"), ("pagos", "Pagos"), ("no_pagos", "Pagos (lo niega)"),
              ("personales", "Datos personales"), ("no_personales", "Datos personales (lo niega)"),
              ("stack", "Lenguaje / stack"), ("mantenimiento", "Quien lo mantiene"), ("despliegue", "Donde se despliega"))


_RE_EXISTENTE = re.compile(
    r"\b((de|del|al|en|para|con) (este|el|ese|nuestro|mi) proyecto|este proyecto|del proyecto|al proyecto|"
    r"para el proyecto|en el proyecto|que ya (tengo|tenemos|existe|esta hecha?o?)|ya empezad[oa]|ya existente|"
    r"existentes?|mi (app|aplicacion|programa|sistema|bot|api|backend|software|proyecto)( \w+)?|"
    r"nuestra (app|aplicacion)|de mi (app|aplicacion|programa|sistema))\b")
_EXT_CODIGO = {".py", ".js", ".ts", ".tsx", ".jsx", ".dart", ".java", ".kt", ".go", ".rs", ".cs", ".php", ".html"}


def _carpeta_con_codigo(ruta: str) -> bool:
    """True si la ruta es una carpeta que ya existe en disco y tiene codigo (hasta 3 niveles). Nunca lanza."""
    try:
        base = Path(ruta)
        if not base.is_dir():
            return False
        n = 0
        for raiz, dirs, archivos in os.walk(base):
            dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "__pycache__", ".venv", "venv"}]
            if Path(raiz).relative_to(base).parts.__len__() >= 3:
                dirs[:] = []
            if any(Path(a).suffix.lower() in _EXT_CODIGO for a in archivos):
                return True
            n += 1
            if n > 300:
                break
    except (OSError, ValueError):
        pass
    return False


def detectar_existente(mensaje: str, carpeta: str = "") -> bool:
    """Caso B: el pedido es una pieza nueva dentro de un proyecto ya empezado (prudente, determinista)."""
    t = _plano(_limpiar(mensaje))
    if _RE_EXISTENTE.search(t):
        return True
    return bool(carpeta) and _carpeta_con_codigo(carpeta)


def _texto_tecnico(tec: dict, valores: dict, existente: bool = False, tipo: str = "") -> str:
    pl = cargar_plantillas()["seccion_tecnica"]
    det = tec["detectado"]
    lineas = [f"- {et}: {', '.join(det[k])}" for k, et in _ETIQUETAS if k in det]
    dicho = "\n".join(lineas) or "- (el mensaje no dice nada tecnico: no lo inventes, mira el bloque PREGUNTA)"
    lineas_pl = list(pl["lineas"])
    if existente:
        ex = cargar_plantillas()["existente"]
        lineas_pl += ex["pasos"] + (ex["pasos_visual"] if tipo in ("movil", "escritorio", "panel") else [])
    return _rellenar("\n".join(lineas_pl), {**valores, "ENCABEZADO": ENCABEZADO_TECNICO, "DETECTADO": dicho})


# --------------------------------------------------------------------------------------------------------------------
# Traducir
# --------------------------------------------------------------------------------------------------------------------
def _rellenar(texto: str, valores: dict) -> str:
    for k, v in valores.items():
        texto = texto.replace("{" + k + "}", v)
    return texto


def traducir_detalle(mensaje: str) -> dict:
    """Todo el resultado: tipo, motivo, datos, preguntas, avisos y el texto del encargo (None si no se traduce)."""
    a = analizar(mensaje)
    base = {"tipo": a["tipo"], "motivo": a["motivo"], "encargo": None, "nivel": None, "cliente": "", "negocio": "",
            "carpeta": "", "preguntas": [], "avisos": [],
            "tecnica": {"aplica": False, "detectado": {}, "preguntas": []}, "existente": False}
    if a["tipo"] is None:
        return base
    tipo = a["tipo"]
    d = extraer_datos(mensaje, tipo)
    pl = cargar_plantillas()
    marco, plantilla = pl["marco"], pl["plantillas"][tipo]

    if tipo == "web":
        nivel_txt = d["nivel"] or "SIN DECIR: PREGUNTAR"
    else:
        nivel_txt = "top (FIJO en apps, paneles y software, decision del usuario 06/12)"
    datos = [
        f"- Tipo: {tipo}",
        f"- Nivel: {nivel_txt}",
        f"- Cliente: {d['cliente'] or 'SIN NOMBRAR: PREGUNTAR (no lo inventes)'}",
        f"- Negocio / tema: {d['negocio'] or 'no lo dice (no lo inventes)'}",
        f"- Carpeta: {d['carpeta'] or 'SIN DECIR: PREGUNTAR (no la inventes)'}",
    ]
    original = (mensaje or "").strip()
    cita = "\n".join("> " + linea for linea in original.splitlines()) or "> (vacio)"
    valores = {**pl["rutas"], "NIVEL": d["nivel"] or "por confirmar"}

    partes = [_rellenar("\n".join(marco["cabecera"]), {
        "TITULO": _rellenar(plantilla["titulo"], valores), "DATOS": "\n".join(datos)})]
    tec = analizar_tecnica(mensaje, tipo)
    existente = detectar_existente(mensaje, d["carpeta"])
    if existente:
        ex = pl["existente"]
        d["preguntas"] = [ex["pregunta_carpeta"] if p == pl["preguntas"]["carpeta"] else p for p in d["preguntas"]]
        d["avisos"] = d["avisos"] + [ex["aviso"]]
    todas = d["preguntas"] + tec["preguntas"]  # cliente y carpeta primero, luego las de arquitectura: UNA sola vez
    if todas:
        partes.append(_rellenar("\n".join(marco["pregunta"]), {"PREGUNTA": "\n".join("- " + p for p in todas)}))
    if d["avisos"]:
        partes.append(_rellenar("\n".join(marco["avisos"]), {"AVISOS": "\n".join("- " + p for p in d["avisos"])}))
    if tec["aplica"]:
        partes.append(_texto_tecnico(tec, valores, existente, tipo))
    partes.append(_rellenar("\n".join(plantilla["lineas"]), valores))
    partes.append(_rellenar("\n".join(marco["pie"]), {"MENSAJE": cita}))
    encargo = _rellenar("\n".join(partes), valores)
    return {**base, **{k: d[k] for k in ("nivel", "cliente", "negocio", "carpeta", "avisos")},
            "preguntas": todas, "existente": existente, "tecnica": {k: tec[k] for k in ("aplica", "detectado", "preguntas")}, "encargo": encargo}


def traducir(mensaje: str) -> str | None:
    """Texto del encargo (empieza por 'Modo encargo:') o None si el mensaje no es un encargo de diseno."""
    return traducir_detalle(mensaje)["encargo"]


# --------------------------------------------------------------------------------------------------------------------
# Hook (conectado en nova_hook_turno.py pre() desde el 06/12; se apaga con "traductor": false)
# --------------------------------------------------------------------------------------------------------------------
def inyectar(evento: dict) -> dict | None:
    """Para nova_hook_turno.pre(): recibe el evento PreInvocation (dict de stdin) y devuelve una COPIA con
    lastUserInput = encargo traducido (+ claves '_traductor' y '_mensaje_original'), o None si no hay que tocar nada.
    Solo actua en el primer paso de cada mensaje del usuario (invocationNum == 0). Nunca lanza excepciones."""
    try:
        if not isinstance(evento, dict) or int(evento.get("invocationNum") or 0) != 0:
            return None
        original = str(evento.get("lastUserInput") or "")
        r = traducir_detalle(original)
        if not r["encargo"]:
            return None
        nuevo = dict(evento)
        nuevo["lastUserInput"] = r["encargo"]
        nuevo["_mensaje_original"] = original
        nuevo["_traductor"] = {k: r[k] for k in ("tipo", "nivel", "cliente", "negocio", "carpeta", "preguntas", "avisos", "tecnica", "existente")}
        return nuevo
    except Exception:  # un traductor roto nunca deja a Nova sin trabajar
        return None


def main(argv: list[str]) -> int:
    for flujo in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, OSError):
            flujo.reconfigure(encoding="utf-8")
    como_json = "--json" in argv
    resto = [a for a in argv if a != "--json"]
    mensaje = " ".join(resto) if resto else sys.stdin.read()
    r = traducir_detalle(mensaje)
    if como_json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif r["encargo"]:
        print(f"TIPO: {r['tipo']}\n")
        print(r["encargo"])
    else:
        print(f"TIPO: None ({r['motivo']})\nNo se traduce: el mensaje pasa tal cual.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
