"""Carriles por tema (20/11/2026, Claude; el usuario: "debe ser en automatico y saber cuando y donde, asi como lo pensamos
de las web").

Flash no decide que skill leer: el CODIGO decide. Lo usan:
- nova_hook_turno.py (pre): detecta el tema en el mensaje del usuario, activa el carril y manda leer su KIT (una
  ficha corta en herramientas\\carriles\\). El kit queda en la conversacion (cache): no se relee en cada mensaje.
- nova_hook.py (PreToolUse): si el carril es obligatorio y Nova va a escribir un archivo de ese tema SIN haber leido
  el kit, la frena UNA vez ("lee primero el kit"). La segunda vez la deja (nunca un bucle).
Reglas (palabras, atajos, extensiones) en herramientas\\carriles\\carriles.json.
"""

import json
import re
import time
from pathlib import Path

DIR = Path.home() / ".gemini" / "antigravity" / "herramientas" / "carriles"
REGLAS = DIR / "carriles.json"
ESTADO = Path(__file__).resolve().parent / ".nova_carriles.json"
MAX_CONVS = 300


def reglas() -> dict:
    try:
        return json.loads(REGLAS.read_text(encoding="utf-8")).get("carriles", {})
    except (OSError, ValueError):
        return {}


def detectar(texto: str) -> list[str]:
    """Carriles que encajan con el texto (atajo al principio = solo ese carril)."""
    t = (texto or "").strip().lower()
    if not t:
        return []
    rs = reglas()
    for nombre, r in rs.items():
        if any(t.startswith(a) for a in r.get("atajos", [])):
            return [nombre]
    encontrados = []
    for nombre, r in rs.items():
        if any(re.search(p, t) for p in r.get("palabras", [])):
            encontrados.append(nombre)
    try:  # T-91 (09/12): una PREGUNTA sin URL ni peticion ("es mejor el video del hero en mp4 o webm?") no activa el carril
        import nova_intenciones

        encontrados = [n for n in encontrados if not nova_intenciones.suprime_carril(n, texto)]
    except Exception:
        pass
    return encontrados


def kit(nombre: str) -> Path:
    """25/11: el kit puede ser una ficha de carriles\\ o directamente un INDICE de skills ("<NOVA_HOME>/config/...")."""
    k = reglas().get(nombre, {}).get("kit", f"carril_{nombre}.md").replace("\\", "/")  # v3.3: vale en los 3 sistemas
    if k.startswith("<NOVA_HOME>"):
        return Path.home() / ".gemini" / k[len("<NOVA_HOME>"):].lstrip("/")
    return DIR / k


def marca_kit(nombre: str) -> str:
    """Texto que identifica la lectura del kit en el transcript (para un SKILL.md, su carpeta: 'index-java')."""
    p = kit(nombre)
    return p.parent.name if p.name.lower() == "skill.md" else p.name


def por_ruta(ruta_archivo: str) -> list[str]:
    """25/11 (router): carriles cuyo patron 'rutas' encaja con el archivo que se va a escribir (aunque el usuario no
    haya nombrado el tema: una practica de Android se reconoce por res\\layout\\*.xml o .kt)."""
    r = (ruta_archivo or "").replace("/", "\\")
    return [n for n, d in reglas().items() if d.get("rutas") and any(re.search(p, r) for p in d["rutas"])
            and not any(re.search(p, r) for p in d.get("rutas_no", []))]


def leer_estado() -> dict:
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_estado(e: dict) -> None:
    try:
        # 20/12 (Claude, modos de trabajo): las claves internas "_..." (p. ej. "_raices") no cuentan para el recorte
        internas = {k: v for k, v in e.items() if str(k).startswith("_")}
        convs = [(k, v) for k, v in e.items() if not str(k).startswith("_")][-MAX_CONVS:]
        ESTADO.write_text(json.dumps({**internas, **dict(convs)}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def activar(conv: str, texto: str) -> tuple[list[str], list[str]]:
    """(carriles NUEVOS en este mensaje, todos los ACTIVOS de la conversacion)."""
    e = leer_estado()
    c = e.setdefault(conv, {"activos": [], "frenados": [], "hora": 0})
    nuevos = [n for n in detectar(texto) if n not in c["activos"]]
    c["activos"] += nuevos
    c["hora"] = time.time()
    c["n"] = int(c.get("n") or 0) + 1  # 03/12 (Claude, T-68): mensajes del usuario en esta conversacion
    guardar_estado(e)
    return nuevos, list(c["activos"])


def kit_leido(transcript: str, nombre: str) -> bool:
    """True si en la conversacion hay una lectura (read_file/view_file) del kit del carril."""
    archivo = marca_kit(nombre)
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for linea in f:
                if archivo in linea and ('"read_file"' in linea or '"view_file"' in linea):
                    return True
    except OSError:
        pass
    return False


def pendiente_de_leer(conv: str, transcript: str, ruta_archivo: str) -> str | None:
    """Carril obligatorio activo cuyo kit NO se ha leido y que cubre la extension del archivo que se va a escribir.
    Devuelve su nombre la PRIMERA vez (y lo marca como frenado); despues None (nunca un bucle)."""
    e = leer_estado()
    if not ruta_archivo:
        return None
    nuevos_ruta = por_ruta(ruta_archivo)  # 25/11: el archivo activa su carril aunque el mensaje no lo nombrara
    c = e.get(conv)
    if nuevos_ruta:
        c = e.setdefault(conv, {"activos": [], "frenados": [], "hora": time.time()})
        c["activos"] += [n for n in nuevos_ruta if n not in c["activos"]]
        guardar_estado(e)
    if not c:
        return None
    ext = Path(ruta_archivo.strip().strip('"')).suffix.lower()
    rs = reglas()
    for nombre in c.get("activos", []):
        r = rs.get(nombre, {})
        if not r.get("obligatorio") or ext not in r.get("extensiones", []) or nombre in c.get("frenados", []):
            continue
        if transcript and kit_leido(transcript, nombre):
            continue
        c.setdefault("frenados", []).append(nombre)
        guardar_estado(e)
        return nombre
    return None


PASOS_ANTES_DE_CONSTRUIR = ("eleccion", "direccion_arte", "lista_planos", "momento_firma")
EXT_ESTUDIO = (".html", ".css", ".js", ".tsx", ".jsx", ".ts", ".vue", ".svelte")
CARPETAS_SIN_ESTUDIO = ("node_modules", ".next", "dist", "build", "diseno")
RE_SIN_ESTUDIO = re.compile(r"(?i)\bsin\s+(el\s+)?estudio\b")
# 20/12 (Claude, modos de trabajo): "no sin estudio", "nada de sin estudio", "no lo hagas sin estudio" NO liberan
RE_NEGACION_SIN_ESTUDIO = re.compile(r"(?i)\b(no|nada\s+de|nunca|jam[aá]s|ni)\s+(lo\s+|la\s+)?(hagas\s+|hag[aá]is\s+|quiero\s+|pongas\s+)?$")
# 20/12 (Claude, modos de trabajo): archivos y carpetas de BACKEND: no son diseno, no se frenan
CARPETAS_SERVIDOR = ("routes", "api", "server", "backend", "controllers", "middleware", "middlewares", "models",
                     "db", "migrations", "scripts", "tests")
ARCHIVOS_SERVIDOR = ("server.js",)
ARCHIVOS_SERVIDOR_RAIZ = ("app.js", "index.js")  # solo si estan en la raiz de un proyecto con package.json
CARPETAS_PUBLICAS = ("public", "static", "assets", "www", "src", "js", "css", "dist", "build")
MODOS_SIN_FRENO_ESTUDIO = ("ticket", "arreglo_urgente")
HORAS_SIN_ESTUDIO_RAIZ = 12


def pide_sin_estudio(pedido: str) -> bool:
    """True si el texto del usuario pide trabajar 'sin estudio' (y no es una negacion: 'no sin estudio')."""
    texto = pedido or ""
    for m in RE_SIN_ESTUDIO.finditer(texto):
        if not RE_NEGACION_SIN_ESTUDIO.search(texto[max(0, m.start() - 24):m.start()]):
            return True
    return False


def _es_archivo_servidor(ruta: Path) -> bool:
    """True si la ruta es de backend: server.js, app.js/index.js en la raiz de un proyecto con package.json (fuera de
    carpetas publicas) o cualquier cosa bajo routes/, api/, server/, backend/, controllers/, middleware(s)/, models/, db/,
    migrations/, scripts/, tests/ (solo se miran las carpetas por debajo de la zona de proyectos)."""
    nombre = ruta.name.lower()
    if nombre in ARCHIVOS_SERVIDOR:
        return True
    if nombre in ARCHIVOS_SERVIDOR_RAIZ and ruta.parent.name.lower() not in CARPETAS_PUBLICAS and (ruta.parent / "package.json").exists():
        return True
    partes = list(ruta.parts[:-1])
    zonas = [k for k, x in enumerate(partes) if _es_zona(x)]
    desde = zonas[-1] + 1 if zonas else 0
    return any(x.lower() in CARPETAS_SERVIDOR for x in partes[desde:])


def _modo_repo(ruta: Path) -> str:
    try:
        import nova_reales
        return getattr(nova_reales, "modo_de", lambda r: "")(ruta) or ""
    except Exception:  # noqa: BLE001
        return ""


def _es_zona(nombre: str) -> bool:
    """Carpeta que contiene proyectos: las de carpetas_proyectos en nova_hooks_config.json y zona_pruebas."""
    import nova_sistema
    n = nombre.lower()
    zonas = nova_sistema.ajuste("carpetas_proyectos", None)
    zonas = zonas if isinstance(zonas, list) and zonas else ["mis_proyectos"]
    return any(str(z).strip().lower() in n for z in [*zonas, "zona_pruebas"] if str(z).strip())


def _raiz_web(ruta: Path) -> Path:
    """Carpeta MAS CERCANA (subiendo hasta salir de MIS_PROYECTOS/zona_pruebas) con index.html, package.json o diseno\\."""
    for p in ruta.parents:
        if _es_zona(p.name):
            break
        if (p / "index.html").exists() or (p / "package.json").exists() or (p / "diseno").is_dir():
            return p
    return ruta.parent


def estudio_pendiente(conv: str, ruta_archivo: str, pedido: str = "") -> str | None:
    """05/12 (Claude, OK del usuario): freno del estudio de diseno. Al escribir codigo web dentro de MIS_PROYECTOS/zona_pruebas
    sin estudio (o con pasos sin hacer) frena UNA vez por conversacion y raiz. 'sin estudio' del usuario libera (y lo heredan
    los subagentes de la misma raiz 12 h). No frena backend ni repos en modo ticket/arreglo_urgente."""
    if not ruta_archivo or not conv:
        return None
    ruta = Path(ruta_archivo.strip().strip('"'))
    partes = [x.lower() for x in ruta.parts]
    if ruta.suffix.lower() not in EXT_ESTUDIO or any(x in CARPETAS_SIN_ESTUDIO for x in partes[:-1]):
        return None
    if not any(_es_zona(x) for x in ruta.parts[:-1]):
        return None
    raiz = _raiz_web(ruta)
    clave_raiz = str(raiz).lower()
    e = leer_estado()
    c = e.setdefault(conv, {"activos": [], "frenados": [], "hora": time.time()})
    ahora = time.time()
    raices = e.setdefault("_raices", {})
    if pide_sin_estudio(pedido):
        c["sin_estudio"] = True
        # 20/12 (Claude): tambien por RAIZ, para que lo hereden los subagentes (otra conversacion) durante 12 h
        raices[clave_raiz] = {"sin_estudio": True, "hora": ahora}
        guardar_estado(e)
    if c.get("sin_estudio"):
        return None
    r = raices.get(clave_raiz) or {}
    if r.get("sin_estudio") and ahora - float(r.get("hora") or 0) < HORAS_SIN_ESTUDIO_RAIZ * 3600:
        return None
    # 20/12 (Claude, modos de trabajo): backend no se frena; tampoco en repos de ticket/arreglo urgente
    if _es_archivo_servidor(ruta) or _modo_repo(raiz) in MODOS_SIN_FRENO_ESTUDIO:
        return None
    marca = "estudio:" + clave_raiz
    if marca in c.setdefault("frenados", []):
        return None
    est = raiz / "diseno" / "estado_estudio.json"
    msg = None
    if not est.exists():
        msg = (f'Primero el estudio de diseño: web.py diseno "{raiz}" "<pedido>" (skill nova-diseno-estudio). '
               f'Ruta: <NOVA_HOME>\\antigravity\\herramientas\\diseno\\web.py. Si el usuario no quiere estudio, que diga "sin estudio".')
    else:
        try:
            pasos = (json.loads(est.read_text(encoding="utf-8")) or {}).get("pasos", {})
        except (OSError, ValueError):
            pasos = {}
        falta = [p for p in PASOS_ANTES_DE_CONSTRUIR if not (pasos.get(p) or {}).get("hecho")]
        if falta:
            msg = (f"Estudio de diseño sin terminar en {raiz}: falta el paso {falta[0]} "
                   f"(estudio_diseno.py estado). Si el usuario no quiere estudio, que diga \"sin estudio\".")
    if msg:
        c["frenados"].append(marca)
        guardar_estado(e)
    return msg


REINYECTAR_CADA = 20  # 03/12 (Claude, T-68): cada cuantos mensajes se repite el aviso completo (por si hubo compactacion)


def _texto_completo(por_leer: list[str]) -> str:
    """T-03 (2/12, Claude): UN solo aviso para todos los carriles; la etiqueta del hook y el "si no encaja,
    ignora" salen UNA vez; las fichas de la carpeta de carriles comparten la ruta base (se dice una vez)."""
    en_dir = [n for n in por_leer if kit(n).parent == DIR]
    if len(en_dir) > 1:
        lista = [f'en la carpeta "{DIR}": ' + ", ".join(kit(n).name for n in en_dir)]
        lista += [f'"{kit(n)}"' for n in por_leer if n not in en_dir]
        rutas = "; ".join(lista)
    else:
        rutas = " ".join(f'"{kit(n)}"' for n in por_leer)
    # 25/11 (router): las REGLAS DE ORO del carril van en el propio aviso (llegan aunque el modelo no lea nada)
    oro = [f"- {x}" for n in por_leer for x in reglas().get(n, {}).get("oro", [])]
    return (f"CARRIL {', '.join(por_leer).upper()} (lo detecta un hook por el tema; si no encaja con lo que pide el usuario, "
            f"ignora este aviso). ANTES de escribir codigo o documentos lee con read_file, en UNA llamada en paralelo, su "
            f"kit corto: {rutas}. Aplicalo y cumple su 'Definicion de hecho' antes de dar nada por terminado."
            + ("\nREGLAS DE ORO:\n" + "\n".join(oro[:10]) if oro else ""))


def mensaje_turno(conv: str, texto: str, transcript: str) -> str:
    """Aviso para el modelo al empezar un mensaje del usuario (vacio si no hay carril).
    03/12 (Claude, T-68): los pasos systemMessage PERSISTEN en la trayectoria (hooks.md:327-329), asi que el texto
    COMPLETO de un carril se da UNA vez por carril y conversacion (y de nuevo cada REINYECTAR_CADA mensajes, o si
    aparece un carril nuevo: solo el nuevo). Mientras siga sin leer: una linea corta. El freno real de escritura
    sigue en nova_hook.py (pendiente_de_leer)."""
    nuevos, activos = activar(conv, texto)
    if not activos:
        return ""
    e = leer_estado()
    c = e.setdefault(conv, {"activos": list(activos), "frenados": [], "hora": time.time(), "n": 1})
    n = int(c.get("n") or 1)
    completo = c.setdefault("completo", {})
    por_leer = [x for x in activos if not (transcript and kit_leido(transcript, x))]
    if not por_leer:
        # carriles ya leidos: la linea corta solo si cambia el conjunto de activos o pasan REINYECTAR_CADA mensajes
        corto = c.setdefault("corto", {"set": [], "n": -999})
        if sorted(activos) == sorted(corto.get("set") or []) and n - int(corto.get("n", -999)) < REINYECTAR_CADA:
            return ""
        c["corto"] = {"set": list(activos), "n": n}
        guardar_estado(e)
        return f"CARRILES ACTIVOS: {', '.join(activos)} (kits ya leidos: aplicalos y cumple su 'Definicion de hecho')."
    tocan = [x for x in por_leer if x not in completo or n - int(completo[x]) >= REINYECTAR_CADA]
    otros = [x for x in por_leer if x not in tocan]
    partes = []
    if tocan:
        partes.append(_texto_completo(tocan))
        for x in tocan:
            completo[x] = n
    if otros:
        partes.append(f"Kit de carril aun sin leer: {', '.join(otros)}. Leelo antes de escribir."[:150])
    guardar_estado(e)
    return "\n".join(partes)
