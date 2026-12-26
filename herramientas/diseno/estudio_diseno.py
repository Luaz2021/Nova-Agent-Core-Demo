r"""
NOVA · ESTUDIO DE DISENO (05/12/2026). Flujo EJECUTABLE para disenar una web como un estudio y no con "cara de IA".
Sin decisiones forzadas el modelo elige lo mas comun: aqui cada paso deja un archivo en <proyecto>\diseno\ y NO se pasa al
siguiente sin que ese archivo este hecho, completo y no generico. El comando dice siempre cual es el siguiente paso.

Uso (python de Nova):
  estudio_diseno.py iniciar   <carpeta> "<pedido>"      (tambien: web.py diseno <carpeta> "<pedido>")
  estudio_diseno.py estado    <carpeta>
  estudio_diseno.py comprobar <carpeta> [--paso X]      valida el paso actual, lo marca y crea la plantilla del siguiente
  estudio_diseno.py capturar  <carpeta> <nombre> <url>  captura 1440x900 de una web de referencia en diseno\refs\<nombre>.png
                                                        (cierra cookies; sale con 5 si hay bloqueo o la captura es uniforme)
  estudio_diseno.py critica   <carpeta> [--puntos 0,25,50,75,100] [--estricto]
                                                        ronda de autocritica (paso 9, hasta 3 rondas); --estricto sale con 5 si hay fallos
  estudio_diseno.py valorar   <carpeta> --nota N --texto "..."   valoracion del usuario (paso 10)
  estudio_diseno.py lamina    <carpeta>                 renderiza diseno\laminas\concepto_N.png de cada concepto (Playwright; el paso eleccion las exige)

METODO: herramientas\diseno\METODO_DISENADOR.md (local) es el criterio con el que se rellena cada archivo. idea.md lleva `Nivel: normal|chill|top|premium`
(los minimos de medios, la firma y el color dependen del nivel) y una seccion `## Brief`. El color se MIDE (paleta_imagenes.py) en construir y critica.

Pasos: 1 idea · 2 referencias · 3 conceptos · 4 eleccion · 5 direccion_arte · 6 lista_planos · 7 momento_firma ·
       8 construir · 9 critica · 10 valoracion.
Codigos de salida: 0 paso valido o estado mostrado · 5 paso incompleto o generico · 6 paso fuera de orden ·
                   7 choque con el registro de webs · 2 mal llamado.
Rutas por entorno: NOVA_DISENO_ALMACEN = carpeta con registro_firmas.json y gusto_usuario.md (por defecto antigravity/almacen/diseno).

Formato de las plantillas: markdown. Encabezados `## Nombre` para cada bloque repetido y lineas `Clave: valor` (el valor puede
seguir en las lineas de debajo). Los comentarios <!-- --> son guia y la validacion los ignora.
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import re
import sys
import threading
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
from comun import AG, _lab, contraste, css_rgb, delta_e, hex_rgb, hls, leer_json, normal, rgb_hex  # noqa: E402
import paleta_imagenes as PI  # noqa: E402  (color medido: paleta de las imagenes frente a la declarada y a la web)
import estudio_piezas as EP  # noqa: E402  22/12: carpetas, marca, estructura, tecnicas y apps
import estudio_visual as EV  # noqa: E402  22/12: elementos fijos, margen en movil y conceptos que arriesgan

# ------------------------------------------------------------------------------------------------ constantes y umbrales
PASOS = ["idea", "referencias", "conceptos", "eleccion", "direccion_arte", "lista_planos", "momento_firma", "construir",
         "critica", "valoracion"]
ARCHIVOS = {"idea": "idea.md", "referencias": "referencias.md", "conceptos": "conceptos.md", "eleccion": "eleccion.md",
            "direccion_arte": "direccion_arte.md", "lista_planos": "lista_planos.md", "momento_firma": "momento_firma.md"}
PY = sys.executable  # el mismo Python que ejecuta el estudio (vale en Windows, macOS y Linux)
COMANDO = f"& \"{PY}\"" if sys.platform == "win32" else f"\"{PY}\""  # PowerShell necesita el & delante de la ruta entre comillas
BIB_REFERENCIAS = AG / "almacen" / "biblioteca_web" / "referencias" / "indice.json"
BIB_FICHAS = AG / "almacen" / "biblioteca_web" / "fichas"
RECETARIO = AG / "almacen" / "biblioteca_web" / "recetario"
GUARDADO = ("panorama", "zona_pruebas", "biblioteca_web/referencias")  # material guardado (ya visto)
CLICHES_INTERFAZ = {"inter", "poppins", "montserrat", "roboto", "open sans", "lato"}
CLICHES = CLICHES_INTERFAZ | {"dm sans", "playfair display", "cormorant garamond",
                              "syne", "space grotesk", "fraunces", "instrument serif", "clash display"}
# 06/12 (prueba vinilos_premium): titulares estrechos en mayusculas tipo Bebas. Salieron en 4 de las 5 ultimas webs del registro:
# en premium son cliche (en el resto de niveles siguen permitidas).
CLICHES_PREMIUM = {"bebas neue", "anton", "oswald", "league gothic", "big shoulders display", "barlow condensed", "antonio",
                   "fjalla one", "teko", "six caps", "archivo narrow", "saira extra condensed", "pathway gothic one"}
TIPOS_FIRMA = ("video", "secuencia", "webgl", "mascara")
MECANICAS = ("objeto-que-se-despieza", "video-scrub", "secuencia-fotogramas", "mascara-revelado", "trazo-que-se-dibuja", "texto-cinetico",
             "galeria-inercia", "particulas-de-producto", "escena-fija-capitulos", "shader-distorsion")
RECIENTES_MECANICA = 5
# 06/12: familia de fondo (oscuro / medio / claro). Si FAMILIA_MAX de las FAMILIA_RECIENTES webs mas recientes del registro ya son
# de la misma familia, el concepto elegido no puede caer otra vez en ella salvo una linea `Repite familia: <por que>` en Criterios.
FAMILIA_RECIENTES, FAMILIA_MAX = 4, 3
L_OSCURO, L_CLARO = 25.0, 70.0
GENERICOS_ESCENA = {"hero", "portada", "inicio", "home", "servicios", "servicio", "contacto", "about", "sobre nosotros", "nosotros", "galeria",
                    "footer", "pie", "header", "cabecera", "equipo", "testimonios", "precios", "faq", "blog", "intro", "introduccion",
                    "seccion", "seccion 1", "seccion 2", "seccion 3", "final", "cierre", "carta", "menu", "reservas", "ubicacion", "productos"}
# imperativos de la lista de prohibidas: solo fallan si abren frase o van en un titular/CTA
IMPERATIVOS = {"descubre", "lleva tu", "eleva tu"}
UNIFORME_STD = 5.0           # desviacion tipica (escala de grises) por debajo de la cual una captura se considera casi uniforme
BLOQUEOS = ("attention required", "just a moment", "access denied", "captcha", "verify you are human")
FICHAS = ("awwwards.com", "godly.website", "siteinspire.com", "land-book.com", "lapa.ninja", "httpster.net", "onepagelove.com",
          "minimal.gallery", "dribbble.com", "behance.net", "designspiration.com", "saaslandingpage.com")
HUECO_VH = 0.6               # franja vacia del viewport (en vh) a partir de la cual es fallo
PARALLAX_PX = 8
ENC = "utf-8-sig"
NIVELES = ("normal", "chill", "top", "premium")
NIVEL_DEFECTO = "normal"
MIN_IMAGENES = {"normal": 4, "chill": 6, "top": 8, "premium": 10}   # imagenes de Flow en la carpeta de medios (METODO_DISENADOR.md, seccion 1)
MIN_VIDEOS = {"normal": 0, "chill": 1, "top": 2, "premium": 3}
NIVELES_CON_FIRMA = ("chill", "top", "premium")                     # momento de firma obligatorio (chill, suave: aprobado el 22/12)
METODO = AQUI / "METODO_DISENADOR.md"
VALORACIONES = "## Valoraciones (las añade `valorar`)"
SUPERLATIVOS = ["el mejor", "los mejores", "la mejor", "las mejores", "lider del sector", "líder del sector", "increible", "increíble",
                "inigualable", "revolucionario", "excepcional", "incomparable", "numero uno", "número uno", "de primera calidad",
                "sin igual", "unico en el mundo", "único en el mundo"]

MIN_REFERENCIAS, MIN_FUERA, MIN_NO_GUARDADAS, MIN_CITAS_GUSTO = 6, 2, 4, 2
MIN_CAPTURA_BYTES = 5 * 1024
DE_FONDOS_ENTRE, DE_ACENTOS_ENTRE = 18.0, 22.0       # distancia de color (CIE76) minima entre los 3 conceptos
DE_FONDO_REGISTRO, DE_ACENTO_REGISTRO = 15.0, 20.0   # fondo Y acento por debajo de esto = misma paleta que una web del registro
JACC_ENTRE, JACC_REGISTRO = 0.35, 0.40               # solapamiento de palabras clave maximo de los momentos de firma
MAX_RONDAS = 3
ANCHOS = [(1440, 900), (800, 900), (390, 844)]
TRAMOS = 8
SENALES = [("tipografia", "Tipografía"), ("color", "Color"), ("composicion", "Composición"), ("movimiento", "Movimiento"),
           ("exceso", "Exceso de efectos"), ("copy", "Copy"), ("fotos", "Fotos"), ("video", "Vídeo")]
PARCIAL_STOP = set("para como pero esta este esto estos estas desde entre sobre cuando donde porque tiene tienen hacia hasta "
                   "cada solo todo toda todos todas otro otra mas muy sus una uno unos unas del los las con por que "
                   "ser son hay han fue sin sus".split())


# ------------------------------------------------------------------------------------------------ almacen (registro y gusto)
def almacen() -> Path:
    return Path(os.environ.get("NOVA_DISENO_ALMACEN") or (AG / "almacen" / "diseno"))


def ruta_registro() -> Path:
    return almacen() / "registro_firmas.json"


def ruta_gusto() -> Path:
    return almacen() / "gusto_usuario.md"


def ruta_metodo() -> Path:
    return METODO


def asegurar_gusto() -> bool:
    """Si gusto_usuario.md no existe, lo crea con lineas de prueba y avisa (el usuario lo sustituye). Devuelve True si lo ha creado."""
    g = ruta_gusto()
    if g.exists():
        return False
    g.parent.mkdir(parents=True, exist_ok=True)
    g.write_text("# Gusto del usuario (ARCHIVO DE PRUEBA creado por estudio_diseno.py: el usuario lo sustituye)\n\n"
                 "- (PRUEBA) Me gustan las webs oscuras con una sola luz calida y mucho aire alrededor del titular.\n"
                 "- (PRUEBA) Prefiero tipografias con caracter y un momento de firma que salga del oficio.\n\n"
                 + VALORACIONES + "\n", encoding="utf-8")
    print(f"[ESTUDIO] AVISO: no existia {g}: creado con lineas de prueba (el usuario lo sustituye).")
    return True


def cargar_registro() -> dict:
    r = leer_json(ruta_registro(), None)
    if isinstance(r, list):
        r = {"webs": r}
    if not isinstance(r, dict):
        r = {"webs": []}
    r.setdefault("webs", [])
    return r


def guardar_registro(r: dict) -> None:
    ruta_registro().parent.mkdir(parents=True, exist_ok=True)
    ruta_registro().write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")


# ------------------------------------------------------------------------------------------------ utilidades de texto
def clave_norm(k: str) -> str:
    return re.sub(r"\s+", " ", normal(k)).strip()


def quitar_comentarios(t: str) -> str:
    return re.sub(r"<!--.*?-->", "", t, flags=re.S)


def parsear(texto: str, claves: set[str]) -> tuple[dict, list[dict]]:
    """Devuelve (campos antes del primer `##`, [ {titulo, campos, bruto(lista de lineas)} ])."""
    pre: dict[str, str] = {}
    secs: list[dict] = []
    actual = None
    campo = None
    for lin in quitar_comentarios(texto).splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", lin)
        if m:
            actual = {"titulo": m[1], "campos": {}, "bruto": []}
            secs.append(actual)
            campo = None
            continue
        if re.match(r"^#\s", lin):
            continue
        destino = actual["campos"] if actual else pre
        if actual:
            actual["bruto"].append(lin)
        m = re.match(r"^\s*(?:[-*]\s+)?\**([^:\n*]{2,40}?)\**\s*:\s*(.*)$", lin)
        if m and clave_norm(m[1]) in claves:
            campo = clave_norm(m[1])
            destino[campo] = m[2].strip()
        elif campo and lin.strip():
            union = "\n" if campo in MULTILINEA else " "
            destino[campo] = (destino.get(campo, "") + union + lin.strip()).strip()
    return pre, secs


def palabras(t: str) -> list[str]:
    return re.findall(r"[a-z0-9]{4,}", normal(t))


def clave_palabras(t: str) -> set[str]:
    return {p for p in palabras(t) if p not in PARCIAL_STOP}


def jaccard(a: str, b: str) -> float:
    sa, sb = clave_palabras(a), clave_palabras(b)
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


def frases_prohibidas() -> list[str]:
    fr = set(SUPERLATIVOS)
    try:
        import web as W  # PROHIBIDAS de la puerta unica
        fr.update(W.PROHIBIDAS)
    except Exception:  # noqa: BLE001
        fr.update(["bienvenid", "siguiente nivel", "experiencia unica", "calidad y confianza", "sin friccion", "pasion por",
                   "lleva tu", "eleva tu", "descubre"])
    try:
        fr.update(leer_json(AG / "herramientas" / "diseno" / "datos" / "reglas.json", {}).get("frases_ia", []))
    except Exception:  # noqa: BLE001
        pass
    return sorted({normal(f) for f in fr if f})


MULTILINEA = {"recorrido"}
RESIDUO = re.compile(r"\bTODO\b|\[rellenar\]|<[^<>\n]{1,40}>|\bXXX\b|(?i:lorem ipsum)|#RRGGBB")
# `...` o `…` solo cuentan si son el valor entero (`Clave: ...`) o la linea entera; dentro de una frase o cita son legitimos
PUNTOS_SOLOS = re.compile(r"^\s*(?:[-*]\s+)?(?:[^:\n]{1,40}:\s*)?(?:\.\.\.|…)\s*$", re.M)


def abre_frase(fr: str, nl: str) -> bool:
    """`fr` (ya normalizada) aparece al principio de una frase, de una linea o de un valor `Clave: `."""
    return bool(re.search(r"(?:^|[.!?:;¡¿«“\"(\[])\s*(?:[-*#>]+\s*)?" + re.escape(fr) + r"(?![a-z])", nl, re.M))


def revisar_texto(texto: str) -> list[tuple[str, str]]:
    """Vacio, restos de plantilla y frases prohibidas sobre el texto SIN comentarios."""
    f: list[tuple[str, str]] = []
    limpio = quitar_comentarios(texto)
    contenido = re.sub(r"^#+\s.*$", "", limpio, flags=re.M).strip()
    if not contenido:
        return [("El archivo está vacío (solo tiene título o comentarios)", "Rellena cada campo de la plantilla con contenido propio de ESTE negocio")]
    for m in sorted({x.group(0) for x in RESIDUO.finditer(limpio)}):
        f.append((f"Resto de plantilla: «{m}»", "Sustituye ese texto por contenido real (quita TODO y marcadores <...>)"))
    if PUNTOS_SOLOS.search(limpio):
        f.append(("Resto de plantilla: «...» como valor o línea entera", "Sustituye los puntos suspensivos por contenido real"))
    nl = normal(limpio)
    for fr in frases_prohibidas():
        if fr in IMPERATIVOS:
            if abre_frase(fr, nl):
                f.append((f"Frase prohibida/genérica: «{fr}» abre frase (imperativo de catálogo)", "Empieza la frase con algo concreto del oficio, no con una orden genérica"))
        elif fr in nl:
            f.append((f"Frase prohibida/genérica: «{fr}»", "Reescríbela con algo concreto del oficio (nada de frases de catálogo)"))
    return f


def v_biblioteca(texto: str) -> list:
    """Si un archivo lleva una seccion `## Biblioteca`, cada elemento (vineta) debe decir QUE se toma (`Tomo:`) y COMO se transforma (`Transformo:`)."""
    f = []
    _, secs = parsear(texto, set())
    for s in secs:
        if not clave_norm(s["titulo"]).startswith("biblioteca"):
            continue
        elementos, actual_ = [], None
        for lin in s["bruto"]:
            if re.match(r"^\s*[-*]\s*\S", lin):
                actual_ = [lin]
                elementos.append(actual_)
            elif actual_ is not None and lin.strip():
                actual_.append(lin)
        if not elementos:
            f.append(("La sección «Biblioteca» no tiene elementos", "Una viñeta por elemento: `- Pieza X | Tomo: qué te llevas | Transformo: cómo lo cambias para este oficio`, o quita la sección"))
        for el in elementos:
            n = normal(" ".join(el))
            nombre = re.sub(r"^\s*[-*]\s*", "", el[0]).split("|")[0].split(":")[0].strip()[:40]
            tomo, transformo = re.search(r"\btomo\s*:\s*(\S.{9,})", n), re.search(r"\btransformo\s*:\s*(\S.{9,})", n)
            if not tomo or not transformo:
                f.append((f"Biblioteca, «{nombre}»: falta " + " y ".join(x for x, ok in (("`Tomo:`", tomo), ("`Transformo:`", transformo)) if not ok)
                          + " (10+ caracteres cada uno)", "Di QUÉ tomas y CÓMO lo transformas para este oficio; si no sabes transformarlo, no lo uses"))
    return f


def pedir(campos: dict, clave: str, etiqueta: str, minimo: int, fallos: list, minpal: int = 0) -> str:
    v = campos.get(clave, "").strip()
    if not v:
        fallos.append((f"Falta el campo «{etiqueta}»", f"Escribe `{etiqueta}: tu texto` (mínimo {minimo} caracteres)"))
    elif len(v) < minimo:
        fallos.append((f"«{etiqueta}» demasiado corto ({len(v)} de {minimo} caracteres)", "Desarróllalo con detalle propio del negocio"))
    elif minpal and len(re.findall(r"\w+", v)) < minpal:
        fallos.append((f"«{etiqueta}» tiene menos de {minpal} palabras", "Escribe una frase completa y concreta"))
    return v


def hexes(v: str) -> list[str]:
    res = []
    for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", v or ""):
        rgb = hex_rgb(h)
        if rgb:
            res.append(rgb_hex(rgb))
    return list(dict.fromkeys(res))


def leer_archivo(ruta: Path) -> tuple[str | None, list]:
    if not ruta.exists():
        return None, [(f"No existe {ruta.name}", f"Crea {ruta} desde la plantilla (la genera el comando)")]
    if ruta.stat().st_size == 0:
        return "", [(f"{ruta.name} está vacío", "Rellena la plantilla")]
    return ruta.read_text(encoding=ENC, errors="replace"), []


CLAVES_IDEA = {"nivel", "soporte", "negocio", "esencia del oficio", "publico", "idea", "real del cliente", "se generaria", "vende", "a quien", "debe sentir", "accion"}


def leer_nivel(texto: str) -> str | None:
    """Nivel (`Nivel: ...` de idea.md) normalizado, o None si falta o no es valido."""
    pre, _ = parsear(texto, CLAVES_IDEA)
    n = clave_norm(pre.get("nivel", "")).strip("`")
    return n if n in NIVELES else None


def nivel_de(carpeta: Path, est: dict | None = None) -> str:
    """Nivel del proyecto: el de idea.md y, si no, el guardado en estado_estudio.json; por defecto `normal`."""
    idea = Path(carpeta) / "diseno" / "idea.md"
    if idea.is_file():
        n = leer_nivel(idea.read_text(encoding=ENC, errors="replace"))
        if n:
            return n
    est = est if est is not None else (cargar_estado(carpeta) or {})
    return est.get("nivel") if est.get("nivel") in NIVELES else NIVEL_DEFECTO


# ------------------------------------------------------------------------------------------------ estado
def d_dir(carpeta: Path) -> Path:
    d = Path(carpeta) / "diseno"
    d.mkdir(parents=True, exist_ok=True)
    return d


def ruta_estado(carpeta: Path) -> Path:
    return Path(carpeta) / "diseno" / "estado_estudio.json"


def cargar_estado(carpeta: Path) -> dict | None:
    return leer_json(ruta_estado(carpeta), None)


def guardar_estado(carpeta: Path, est: dict) -> None:
    d_dir(carpeta)
    ruta_estado(carpeta).write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


def actual(est: dict) -> str:
    for p in PASOS:
        if not est["pasos"].get(p, {}).get("hecho"):
            return p
    return "fin"


def marcar(est: dict, paso: str) -> None:
    est["pasos"][paso] = {"hecho": True, "fecha": time.strftime("%Y-%m-%d %H:%M")}


def estado_final(est: dict) -> str:
    if est.get("estado_final") and not est["pasos"].get("valoracion", {}).get("hecho"):
        return est["estado_final"]
    if est["pasos"].get("valoracion", {}).get("hecho"):
        return "hecho y valorado" + (" (con fallos de crítica sin resolver)" if est.get("estado_final") else "")
    if est["pasos"].get("critica", {}).get("hecho"):
        return "esperando valoración del usuario"
    return "en curso"


# ------------------------------------------------------------------------------------------------ plantillas
def _ref_bloques(n: int) -> str:
    return "\n".join(f"""## Referencia {i}
Tipo:
Fuente:
Captura:
Qué robo:
Qué NO copio:
""" for i in range(1, n + 1))


def _concepto_bloques() -> str:
    return "\n".join(f"""## Concepto {i}
Idea:
Composición:
Recordará:
Imagen:
La foto enseña:
Paleta:
Paleta por qué:
Fondo:
Acento:
Display:
Texto:
Justificación del texto:
Movimiento:
Mecánica:
Firma tipo:
Firma qué es:
Firma por qué:
Recorrido:
""" for i in range(1, 4))


def _plano_bloques() -> str:
    return "\n".join(f"""## Plano P{i}
Qué es:
Tipo:
Medio:
Prompt:
Propuesta:
Sustituto:
Proporción:
Luz:
""" for i in range(1, 5))


PLANTILLAS = {
    "idea": f"""# Paso 1 · Idea
<!-- FORMATO: líneas `Clave: valor` (el valor puede seguir en líneas siguientes). Este comentario se ignora.
MÉTODO: lee ANTES {METODO} (secciones 1 niveles, 2.a brief y 2.b idea): es el criterio con el que se rellena todo el estudio.
NIVEL: `Nivel: normal|chill|top|premium` (lo pacta el usuario; si no lo ha dicho, propón uno justificado por presupuesto de Flow y oficio). `pro` YA NO EXISTE.
El nivel fija los mínimos de imágenes y vídeos de Flow y si el momento de firma es obligatorio (chill, top y premium). Se guarda para el resto de pasos.
SOPORTE: `Soporte: web|movil|escritorio` (movil y escritorio = una APP: la crítica se hace con capturas reales de la app en marcha).
Si la misma app va en los dos, `Soporte: movil, escritorio`: cada uno con su propio diseño y sus propias capturas.
BRIEF: sección `## Brief` con Vende (qué vende de verdad), A quién (quién entra, desde dónde, con qué prisa), Debe sentir (en 10 s) y Acción (UNA acción principal).
PREGUNTAS GUÍA: ¿Qué vende de verdad, a quién y dónde? ¿Qué tiene el OFICIO de físico: el gesto de las manos, la herramienta,
la materia que se toca, el sonido, el olor? ¿Quién entra a la web y qué quiere hacer en 10 segundos?
LA IDEA va en UNA frase de 8 palabras o más y NO puede ser de catálogo (nada de experiencia, calidad, pasión, único, premium).
Ejemplo de buena idea: «El corte de cada loncha se ve y se oye como en la mesa del maestro, con el cuchillo como protagonista».
REAL vs GENERADO: lo real del cliente (su cara, sus manos, su producto) no se inventa; lo que se genera con IA es solo demo. NO hay material del cliente: todo lo
visual lo genera Nova en Google Flow. -->
Nivel:
Soporte: web
Negocio:
Esencia del oficio:
Público:
Idea:
Real del cliente:
Se generaría:

## Brief
Vende:
A quién:
Debe sentir:
Acción:
""",
    "referencias": f"""# Paso 2 · Referencias
<!-- FORMATO: seis bloques `## Referencia N` como mínimo (puedes añadir más copiando el bloque) con las 5 claves de abajo.
Tipo: `web` o `fuera` (cine, foto, arquitectura, editorial, oficio). Mínimo 2 de tipo `fuera`.
Fuente: las de tipo `web` llevan la URL http(s) de la WEB REAL (si es una ficha de awwwards, godly, etc., captura la web premiada y deja la ficha solo como apoyo);
las de tipo `fuera`, URL o descripción. Al menos 4 referencias NO pueden salir del material guardado (biblioteca_web/referencias).
Captura: `refs/archivo.png` relativo a esta carpeta `diseno\\`; el archivo debe EXISTIR, pesar más de 5 KB y no ser casi uniforme (bloqueo o página en blanco).
Para capturar una web: `{COMANDO} "{Path(__file__).resolve()}" capturar "<carpeta del proyecto>" <nombre> <url>`
(1440x900, cierra el banner de cookies y guarda diseno\\refs\\<nombre>.png; si hay bloqueo o captcha sale con 5 y no la guarda).
Qué robo: el principio concreto que te llevas (composición, ritmo, gesto). Qué NO copio: lo que dejas fuera para no clonar.
APOYO (no punto de partida; mira primero la idea y luego busca fuera): índice de referencias guardadas en
{BIB_REFERENCIAS}  (si aún no existe, ignóralo). Una referencia con fuente en esa carpeta cuenta como «guardada».
Al final, la sección `## Gusto del usuario que aplico` con al menos 2 líneas CITADAS tal cual de
{ruta_gusto()} (una por línea, con guion). -->
{_ref_bloques(6)}
## Gusto del usuario que aplico
-
-
""",
    "conceptos": f"""# Paso 3 · Tres conceptos
<!-- FORMATO: tres bloques `## Concepto N`. Paleta: 3-5 colores hex separados por comas; Fondo y Acento (hex) deben estar en la paleta.
Imagen: 1 o 2 imágenes de Flow del concepto (ruta relativa a `diseno\\` o a la carpeta del proyecto, separadas por comas; la primera es la portada de la
lámina). Con ella se genera la LÁMINA (`lamina <carpeta>`): portada a 1440 px con la paleta aplicada, tipografía, nota del efecto y paleta. El usuario elige MIRANDO.
Composición: cómo se coloca la portada. Una de la lista u `otra:<nombre>`; las 3 DISTINTAS y ninguna de las {EV.RECIENTES_COMPOSICION} últimas webs del registro. Cambiar solo color y letra
no hace otro concepto.
{chr(10).join(f"  - {k}: {v}" for k, v in EV.COMPOSICIONES.items())}
Recordará: en una frase, lo que contará a un amigo quien la vea: qué le pasa al PRODUCTO o qué hace el visitante con él. Nada de técnica ni de ambiente.
Ejemplo (heladería): «el helado se derrite por la pantalla si tardas en elegir y tienes que salvarlo con la cuchara».
La foto enseña: mira la imagen y di qué producto se ve. La principal enseña lo que se vende (`Vende` de idea.md): en un salón de té se ve té, no café.
La forma de las fotos (recorte, corte, papel, a sangre...) sale de un objeto del negocio. El arco y el óvalo no son la forma por defecto.
Paleta por qué (opcional pero recomendado): de qué imagen sale cada color; se pinta en la lámina.
Frase de la idea = `Idea`; nota del efecto = `Firma qué es`. Las tres láminas se rehacen si cambia algo de lo que muestran.
Display y Texto: familias de Google Fonts. Las 3 display DISTINTAS entre sí y fuera de la lista cliché por defecto
(DM Sans, Playfair Display, Cormorant Garamond, Syne, Space Grotesk, Fraunces, Instrument Serif, Clash Display — solo
permitidas si en `direccion_arte.md` se escribe `Tipografía por referencia: <id de ficha>` de `almacen\\biblioteca_web\\fichas\\`
que lleve esa familia en `tipografias`). Inter, Poppins, Montserrat, Roboto, Open Sans y Lato siguen prohibidas también con referencia.
Inter como texto solo con `Justificación del texto`.
Mecánica: cómo se cuenta la historia; una de {", ".join(MECANICAS)} u `otra:<nombre>`. Las 3 mecánicas DISTINTAS entre sí y distintas de las
de las 5 webs más recientes del registro (si no, error 7).
Firma tipo: una de {", ".join(TIPOS_FIRMA)} (no las tres iguales; cada concepto elige la suya). Firma qué es: descripción de lo que ocurre en pantalla
(8 palabras o más); las tres descripciones deben diferenciarse. Firma por qué: por qué sale del negocio.
Recorrido: 3 a 5 escenas EN ORDEN, una por línea (`1. ...`), cada una con lo que PASA (qué se ve y se mueve al bajar); no valen nombres de sección
como hero, servicios o contacto. Paletas y fondos claramente distintos (y no los tres claros ni los tres oscuros).
Se compara con el registro de webs ya hechas: si repites display, paleta, mecánica o momento, sale error 7 y rehaces ese concepto. -->
{_concepto_bloques()}""",
    "eleccion": """# Paso 4 · Elección
<!-- FORMATO: `Concepto elegido: 1|2|3`, `Decide: Nova|El usuario`. LO NORMAL es `Decide: Nova` (decisión del usuario 06/12: Nova elige sola, sigue sin parar y el usuario valora al final);
`Decide: El usuario` solo si el usuario eligió de verdad. Con Nova, la sección `## Criterios` con mínimo 3 líneas con guion, ligadas a la idea de idea.md (palabras de tu idea
y de tu oficio), al gusto del usuario (gusto_usuario.md), al registro de firmas (registro_firmas.json) y al nivel de la web: entre las tres líneas deben salir las
palabras «gusto», «registro» y «nivel». Además, una línea `- Riesgo: <cuál era el concepto seguro, por qué no lo eliges y qué hace memorable a este>`:
entre uno correcto y uno que se recuerda, elige el que se recuerda. Al validar se anota la web en el registro como en_curso.
ANTES hacen falta las 3 láminas (`lamina <carpeta>` -> diseno\\laminas\\concepto_N.png): se elige MIRANDO el color, la tipografía y el efecto.
OPCIONAL: `Color del concepto: N` y `Efecto del concepto: M` eligen el color (paleta, fondo, acento) de un concepto y el efecto (mecánica, momento de firma,
recorrido) de otro; sin ellos vale el concepto entero. Si mezclas, rehaz la lámina combinada antes de construir. -->
Concepto elegido:
Decide: Nova
Color del concepto:
Efecto del concepto:

## Criterios
-
-
-
""",
    "direccion_arte": f"""# Paso 5 · Dirección de arte
<!-- FORMATO: líneas `Clave: valor`. Fondo/Texto/Acento en hex (coherentes con el concepto elegido; texto sobre fondo con contraste mínimo 4,5).
Cuándo uso el acento: reglas concretas (¿solo en CTA? ¿solo en el momento de firma?). Escala tipográfica: tamaños reales (display, h2, texto).
Luz y Etalonaje: comunes a todas las imágenes y vídeo. Se mueve / No se mueve: gramática de movimiento con lo que NO se anima.
`## Color` (METODO 2.d): UNA línea por color de la paleta, `- #HEX | Sale de: imagen o referencia | Papel: dónde y para qué | Por qué: línea ligada al oficio`.
3 a 8 colores, nada de blanco, negro ni gris puros; Fondo, Texto y Acento de arriba deben estar entre ellos. Los colores se COMPARAN con las imágenes de Flow
y con marca\\identidad.json al construir y en la crítica (paleta_imagenes.py): un color que no sale de ninguna imagen ni de la marca falla (se regeneran las
imágenes con esa luz o se ajusta la paleta). `Excepciones: #HEX = razón de 20+ caracteres` solo para lo que de verdad hace falta y no sale de las imágenes.
`Prohibidos aceptados: sí` significa que aceptas la lista de prohibidos: misma animación de entrada (fade-up/reveal) en más del 60 % de las secciones,
parallax en la mayoría de las imágenes, 3 o más tarjetas hermanas iguales tras el hero, gradientes morado/violeta o aurora, display cliché,
frases genéricas, cifras o testimonios inventados, una palabra suelta en cursiva dentro de un titular, un velo de color sobre toda la foto.
{EP.AYUDA_ESTRUCTURA} -->
Fondo:
Texto:
Acento:
Cuándo uso el acento:
Escala tipográfica:
Luz:
Etalonaje:
Se mueve:
No se mueve:
Prohibidos aceptados:

## Color
-
-
-
Excepciones:
{EP.PLANTILLA_ESTRUCTURA}""",
    "lista_planos": """# Paso 6 · Lista de planos
<!-- FORMATO: `Luz común:` arriba y un bloque `## Plano Pn` por plano (mínimo 3). Tipo: ia_demo | real_cliente. Medio: imagen | video.
ia_demo: Prompt para Flow (60 caracteres o más) y Proporción (16:9, 9:16, 1:1, 4:5...). real_cliente: lo que es real del oficio (la persona,
sus manos, su herramienta, su producto) va como PROPUESTA (`Propuesta:` qué material real se pedirá al cliente) y NUNCA bloquea:
en `Sustituto:` pon el id de un plano ia_demo (por ejemplo P1) que lo cubre en la demo. Luz: cada plano nombra la luz común.
Los campos que no aplican a un tipo déjalos vacíos. -->
Luz común:

""" + _plano_bloques(),
    "momento_firma": f"""# Paso 7 · Momento de firma
<!-- FORMATO: líneas `Clave: valor`. Técnica: video | secuencia | webgl | mascara (la misma del concepto elegido).
Cómo se construye: pasos técnicos (archivos, librerías, cómo se enlaza con el scroll). Versión móvil, Versión reduced motion (NO es quitarlo todo:
describe qué se ve en su lugar: fotograma fijo, imagen, fundido corto...) y Sin WebGL (o sin vídeo): qué ve quien no puede reproducirlo.
CHILL, TOP Y PREMIUM: `Cambia en la imagen:` qué se ve al empezar el momento, por qué estados pasa y qué se ve al acabar. Cambia la IMAGEN (la luz, el producto, el
fondo, la mesa), no solo un número o una frase, y dura una pantalla de recorrido o más: una escena que se queda fija mientras cambia lo que enseña. En chill es
suave. La crítica lo mide bajando la web con la letra oculta.
PREMIUM: `Portada interactiva:` es OBLIGATORIA. La primera impresión ya es la experiencia: la portada reacciona al puntero, al scroll o a su
estado (canvas, WebGL, vídeo ligado al scroll, objeto que sigue al cursor) y manda ella. Nada de cabecera de plantilla (logo, menú y botón de
color) sobre una foto o un vídeo en bucle: eso es una portada estática y la crítica la tumba.
APOYO: técnicas con código probado en {RECETARIO} (si aún no existe, ignóralo).
{EP.ayuda_tecnicas()} -->
Técnica:
Cambia en la imagen:
Cómo se construye:
Versión móvil:
Versión reduced motion:
Sin WebGL:
Portada interactiva:
{EP.PLANTILLA_TECNICAS}""",
}

GUIAS = {
    "idea": "Lee METODO_DISENADOR.md y rellena idea.md: `Nivel: normal|chill|top|premium`, negocio, esencia del oficio, público, la idea en UNA frase (8+ palabras, nada de catálogo), qué es real frente a qué se genera y la sección `## Brief` (vende, a quién, debe sentir, acción).",
    "referencias": "Reúne 6+ referencias (2+ de fuera de la web, 4+ no guardadas) con captura real en diseno\\refs\\ (`capturar <carpeta> <nombre> <url>`) y cita 2 líneas LITERALES del gusto del usuario.",
    "conceptos": "Escribe 3 conceptos realmente distintos (display, paleta con su imagen de Flow, mecánica, recorrido y momento de firma) y que no choquen con el registro de webs.",
    "eleccion": "Genera las láminas (`lamina <carpeta>`), míralas, y elige TÚ un concepto (o `Color del concepto` y `Efecto del concepto` por separado) con `Decide: Nova` y 3+ criterios ligados a la idea, al gusto del usuario, al registro y al nivel; sigue sola, el usuario valora al final (`Decide: El usuario` solo si él eligió).",
    "direccion_arte": "Fija paleta con función (sección `## Color`: un «sale de / papel / por qué» por color), escala tipográfica, luz, etalonaje y gramática de movimiento; acepta los prohibidos. Antes lee GUIA_ESTRUCTURA_Y_MARCA.md (A y B): con ella rellenas `## Estructura` y la carpeta de marca (estrategia, voz, identidad, logo y negativo, aplicaciones). Se comprueba todo junto.",
    "lista_planos": "Lista cada plano (ia_demo con prompt para Flow, real_cliente como propuesta con sustituto).",
    "momento_firma": "Define cómo se construye el momento de firma, su versión móvil, reduced-motion y sin WebGL. En premium, también la `Portada interactiva:` (a qué reacciona la primera impresión). En `## Técnicas`, las 2-4 técnicas de la web con su porqué (el catálogo está en la plantilla; abre la receta de las que elijas).",
    "construir": "Construye la web en <carpeta>\\index.html (o el proyecto web) con la display elegida; las imágenes y vídeos de Flow en la carpeta de medios (mínimos por nivel) y colores que salgan de ellas (herramientas\\estudio_web\\estudio.py ficha, solo para los datos del negocio).",
    "critica": "Ejecuta `critica` (hasta 3 rondas), rellena critica_rondaN.md y vuelve a `comprobar`.",
    "valoracion": "Pásale la web al usuario y registra su valoración con `valorar --nota N --texto \"...\"`.",
}


def crear_plantilla(carpeta: Path, paso: str) -> Path | None:
    if paso not in ARCHIVOS:
        return None
    ruta = d_dir(carpeta) / ARCHIVOS[paso]
    if not ruta.exists():
        ruta.write_text(PLANTILLAS[paso], encoding=ENC)
        if paso == "referencias":
            (d_dir(carpeta) / "refs").mkdir(exist_ok=True)
        elif paso == "direccion_arte":
            EP.crear_marca(carpeta)
    return ruta


def informar_siguiente(carpeta: Path, est: dict) -> None:
    p = actual(est)
    if p == "fin":
        print(f"[ESTUDIO] Estudio terminado: {estado_final(est)}")
        return
    ruta = crear_plantilla(carpeta, p)
    print(f"[ESTUDIO] SIGUIENTE PASO {PASOS.index(p) + 1}/10: {p}")
    print(f"          {GUIAS[p]}")
    if p == "idea":
        print(f"          Método (léelo entero antes de escribir): {ruta_metodo()}" + ("" if ruta_metodo().exists() else "  [AVISO: no existe]"))
    if ruta:
        print(f"          Plantilla: {ruta}")
    if p == "direccion_arte":
        print(f"          Marca (se comprueba junto con el paso): {EP.dir_marca(carpeta)}")
    if p in EP.AYUDA_PASO_APP and EP.soporte_de(carpeta) != "web":
        print(f"          {EP.AYUDA_PASO_APP[p]}")
    if p in ("construir", "critica") and EP.soporte_de(carpeta) != "web":
        print(f"          Es una APP: {EP.ayuda_app(carpeta, EP.soporte_de(carpeta))}")
    base = f"{COMANDO} \"{Path(__file__).resolve()}\""
    if p == "valoracion":
        print(f"          Al terminar: {base} valorar \"{carpeta}\" --nota N --gusto \"...\" --no-gusto \"...\" --leccion \"...\" [--hecha-por Nova]")
    else:
        print(f"          Al terminar: {base} {'critica' if p == 'critica' else 'comprobar'} \"{carpeta}\"")
    if p == "referencias":
        print("          La biblioteca (referencias y recetario) se abre ahora que la idea está validada: es inspiración, no punto de partida. "
              "Si tomas algo, escribe `## Biblioteca` con `Tomo:` y `Transformo:` por elemento.")
        if not BIB_REFERENCIAS.exists():
            print(f"          (apoyo aún no disponible: {BIB_REFERENCIAS})")
    if p == "eleccion":
        print(f"          Antes de elegir, las láminas: {base} lamina \"{carpeta}\"")
    if p == "momento_firma" and not RECETARIO.exists():
        print(f"          (recetario aún no disponible: {RECETARIO})")


def mostrar_fallos(fallos: list) -> None:
    for msg, arreglo in fallos:
        print(f"[FALLO] {msg}\n        -> {arreglo}")


# ------------------------------------------------------------------------------------------------ validadores por paso
def v_idea(carpeta: Path, d: Path, est: dict):
    texto, f = leer_archivo(d / "idea.md")
    if texto is None or not texto.strip():
        return f, []
    pre, secs = parsear(texto, CLAVES_IDEA)
    f += revisar_texto(texto)
    nv = clave_norm(pre.get("nivel", "")).strip("`")
    if not nv:
        f.append(("Falta el campo «Nivel»", "Escribe `Nivel: normal`, `chill`, `top` o `premium` (METODO_DISENADOR.md, sección 1; lo pacta el usuario)"))
    elif nv == "pro":
        f.append(("El nivel «pro» ya no existe",
                  "Los niveles son normal, chill, top y premium: lo que era pro es normal si el movimiento es discreto y chill si lleva vídeo o efectos suaves "
                  "(METODO_DISENADOR.md, sección 1)"))
    elif nv not in NIVELES:
        f.append((f"Nivel «{pre.get('nivel', '')}» no válido", "Elige uno de: " + ", ".join(NIVELES)))
    else:
        est["nivel"] = nv
    if EP.leer_soporte(texto) is None:
        f.append((f"Soporte «{pre.get('soporte', '')}» no válido", "Elige uno de: " + ", ".join(EP.SOPORTES) + "; o `movil, escritorio` si la app va en los dos"))
    br = next((s for s in secs if clave_norm(s["titulo"]).startswith("brief")), None)
    if not br:
        f.append(("Falta la sección «Brief»", "Añade `## Brief` con Vende, A quién, Debe sentir y Acción (METODO_DISENADOR.md, 2.a)"))
    else:
        pedir(br["campos"], "vende", "Vende", 20, f)
        pedir(br["campos"], "a quien", "A quién", 20, f)
        pedir(br["campos"], "debe sentir", "Debe sentir", 15, f)
        pedir(br["campos"], "accion", "Acción", 12, f)
    if any(clave_norm(s["titulo"]).startswith("biblioteca") for s in secs):
        f.append(("idea.md lleva una sección «Biblioteca»", "La biblioteca se abre DESPUÉS de validar la idea: quita esa sección y úsala más adelante (referencias.md)"))
    pedir(pre, "negocio", "Negocio", 15, f)
    pedir(pre, "esencia del oficio", "Esencia del oficio", 40, f)
    pedir(pre, "publico", "Público", 20, f)
    pedir(pre, "real del cliente", "Real del cliente", 25, f)
    pedir(pre, "se generaria", "Se generaría", 25, f)
    idea = pedir(pre, "idea", "Idea", 30, f, minpal=8)
    if idea and re.search(r"experienc|calidad|pasion|\bunic[oa]s?\b|premium", normal(idea)):
        f.append(("La idea es una frase de catálogo (usa experiencia, calidad, pasión, único o premium)",
                  "Di algo que solo valga para ESTE negocio: qué se ve, qué se hace, qué se toca"))
    return f, []


def ruta_captura(carpeta: Path, d: Path, v: str) -> Path | None:
    v = v.strip().strip("`").replace("\\", "/")
    for base in (d, carpeta):
        p = base / v
        if v and p.is_file():
            return p
    return None


def norm_cita(t: str) -> str:
    """Normaliza espacios y comillas (y acentos/mayusculas) para comparar una cita LITERAL con gusto_usuario.md."""
    t = re.sub(r"[«»“”„‟\"'‘’`*]", "", str(t or ""))
    return re.sub(r"\s+", " ", normal(t)).strip()


def citas_gusto(bruto: list[str]) -> tuple[int, list[str]]:
    g = ruta_gusto()
    gusto = norm_cita(g.read_text(encoding=ENC, errors="replace")) if g.exists() else ""
    ok, malas = [], []
    for lin in bruto:
        c = re.sub(r"^[\s>*\-]+", "", lin).strip()
        nc = norm_cita(c)
        if len(nc) < 3:
            continue
        if len(nc) >= 20 and nc in gusto:  # literal: una paráfrasis nunca es subcadena del archivo
            ok.append(nc)
        else:
            malas.append(c.strip("`\"'«»“”"))
    return len(set(ok)), malas


def std_captura(p: Path) -> float | None:
    """Desviacion tipica de la imagen en grises (None si no se puede abrir). Muy baja = pagina en blanco o de bloqueo."""
    try:
        from PIL import Image, ImageStat
        with Image.open(p) as im:
            g = im.convert("L")
            g.thumbnail((480, 480))
            return float(ImageStat.Stat(g).stddev[0])
    except Exception:  # noqa: BLE001
        return None


def ids_biblioteca() -> set[str]:
    datos = leer_json(BIB_REFERENCIAS, [])
    if isinstance(datos, dict):
        datos = datos.get("referencias", [])
    return {str(x.get("id", "")).lower() for x in datos if isinstance(x, dict) and len(str(x.get("id", ""))) >= 4}


def v_referencias(carpeta: Path, d: Path, est: dict):
    texto, f = leer_archivo(d / "referencias.md")
    if texto is None or not texto.strip():
        return f, []
    asegurar_gusto()
    claves = {"tipo", "fuente", "captura", "que robo", "que no copio"}
    _, secs = parsear(texto, claves)
    f += revisar_texto(texto)
    refs = [s for s in secs if clave_norm(s["titulo"]).startswith("referencia")]
    if len(refs) < MIN_REFERENCIAS:
        f.append((f"Hay {len(refs)} referencias y el mínimo es {MIN_REFERENCIAS}", "Añade bloques `## Referencia N` con las 5 claves"))
    fuera = no_guardadas = 0
    vistas = set()
    for s in refs:
        c, t = s["campos"], s["titulo"]
        tipo = clave_norm(c.get("tipo", ""))
        if tipo not in ("web", "fuera"):
            f.append((f"{t}: Tipo debe ser `web` o `fuera` (es «{c.get('tipo', '')}»)", "Pon `Tipo: web` o `Tipo: fuera`"))
        fuera += tipo == "fuera"
        fu = pedir(c, "fuente", "Fuente", 8, f)
        if fu and not any(m in fu.lower().replace("\\", "/") for m in GUARDADO):
            no_guardadas += 1
        if fu:
            urls = re.findall(r"https?://[^\s)>\]\"'`]+", fu)
            fl = fu.lower().replace("\\", "/")
            en_indice = any(i and i in fl for i in ids_biblioteca())  # fuente de biblioteca_web: su URL vive en indice.json
            if tipo == "web" and not urls and not en_indice:
                f.append((f"{t}: es de tipo `web` y la Fuente no lleva una URL http(s) ({fu[:50]})",
                          "Pon la URL real de la web que se captura: `Fuente: https://...` (o cambia el Tipo a `fuera`)"))
            for u in urls:
                host = urlparse(u).netloc.lower().split(":")[0]
                if any(host == x or host.endswith("." + x) for x in FICHAS):
                    est.setdefault("_avisos", []).append(f"{t}: {u} es una ficha de {host}, captura la web premiada, la ficha solo como apoyo")
        cap = c.get("captura", "").strip()
        p = ruta_captura(carpeta, d, cap) if cap else None
        if not cap:
            f.append((f"{t}: falta la captura", "Guarda la imagen en diseno\\refs\\ y escribe `Captura: refs/archivo.png`"))
        elif p is None:
            f.append((f"{t}: la captura «{cap}» no existe", "Haz la captura de verdad (`capturar <carpeta> <nombre> <url>`) y guárdala en diseno\\refs\\"))
        elif p.stat().st_size <= MIN_CAPTURA_BYTES:
            f.append((f"{t}: la captura «{cap}» pesa {p.stat().st_size} bytes (mínimo 5 KB)", "Es un archivo vacío o de relleno: captura la referencia real"))
        elif str(p) in vistas:
            f.append((f"{t}: repite la captura de otra referencia ({cap})", "Cada referencia lleva su propia captura"))
        else:
            vistas.add(str(p))
            sd = std_captura(p)
            if sd is None:
                f.append((f"{t}: la captura «{cap}» no se puede abrir como imagen", "Vuelve a capturarla con `capturar`"))
            elif sd < UNIFORME_STD:
                f.append((f"{t}: la captura «{cap}» es casi uniforme (desviación típica {sd:.1f} < {UNIFORME_STD:g}): parece un bloqueo o una página en blanco",
                          "Repite la captura con `capturar <carpeta> <nombre> <url>` o usa otra referencia"))
        r1 = pedir(c, "que robo", "Qué robo", 20, f)
        r2 = pedir(c, "que no copio", "Qué NO copio", 20, f)
        if r1 and r1 == r2:
            f.append((f"{t}: «Qué robo» y «Qué NO copio» son idénticos", "Distingue lo que tomas de lo que dejas fuera"))
    if refs and fuera < MIN_FUERA:
        f.append((f"Solo {fuera} referencias de tipo `fuera` (mínimo {MIN_FUERA}: cine, foto, arquitectura, editorial, oficio)", "Busca fuera de las webs"))
    if refs and no_guardadas < MIN_NO_GUARDADAS:
        f.append((f"Solo {no_guardadas} referencias no salen del material guardado (mínimo {MIN_NO_GUARDADAS})",
                  "biblioteca_web/referencias cuenta como guardado: busca referencias nuevas"))
    gs = [s for s in secs if clave_norm(s["titulo"]).startswith("gusto del usuario")]
    if not gs:
        f.append(("Falta la sección «Gusto del usuario que aplico»", "Añade `## Gusto del usuario que aplico` con 2 líneas citadas de gusto_usuario.md"))
    else:
        n, malas = citas_gusto(gs[0]["bruto"])
        if n < MIN_CITAS_GUSTO:
            f.append((f"Solo {n} citas válidas de gusto_usuario.md (mínimo {MIN_CITAS_GUSTO})", f"Copia tal cual dos líneas de {ruta_gusto()}"))
        for m in malas:
            f.append((f"Cita no literal: «{m[:90]}» no aparece tal cual en gusto_usuario.md (¿paráfrasis o texto inventado?)",
                      f"Copia la línea exacta de {ruta_gusto()} (se ignoran espacios y comillas) o bórrala"))
    return f, []


def parse_conceptos(d: Path) -> list[dict]:
    claves = {"idea", "imagen", "paleta", "paleta por que", "fondo", "acento", "display", "texto", "justificacion del texto",
              "tipografia por referencia", "movimiento", "firma tipo",
              "firma que es", "firma por que", "mecanica", "recorrido", "composicion", "recordara", "la foto ensena", "pantalla"}
    texto = (d / "conceptos.md").read_text(encoding=ENC, errors="replace")
    _, secs = parsear(texto, claves)
    return [dict(s["campos"], _titulo=s["titulo"]) for s in secs if clave_norm(s["titulo"]).startswith("concepto")]


def imagenes_concepto(v: str) -> list[str]:
    """Rutas del campo `Imagen:` de un concepto (separadas por comas o punto y coma)."""
    return [x.strip().strip("`\"'") for x in re.split(r"[,;]", v or "") if x.strip().strip("`\"'")]


def fam(v: str) -> str:
    return re.sub(r"\s+", " ", normal(v).replace("+", " ").replace("'", "").replace('"', "")).strip()


def _tipografia_en_ficha(familia: str, ficha_id: str, fichas_dir: Path | None = None) -> bool:
    fid = re.sub(r"[^a-z0-9_]", "", (ficha_id or "").strip().lower())
    f_norm = fam(familia)
    if not fid or not f_norm or f_norm in CLICHES_INTERFAZ:
        return False
    ruta = (fichas_dir or BIB_FICHAS) / f"{fid}.json"
    if not ruta.is_file():
        return False
    datos = leer_json(ruta, None)
    if not isinstance(datos, dict):
        return False
    tips = datos.get("tipografias")
    if isinstance(tips, dict):
        texto = " ".join(str(v) for v in tips.values() if v)
    elif isinstance(tips, list):
        texto = " ".join(str(v) for v in tips if v)
    else:
        texto = str(tips or "")
    return f_norm in fam(texto)


def _refs_tipografia_de_texto(texto: str) -> list[str]:
    refs = []
    for m in re.finditer(r"(?im)^\s*tipograf[ií]a\s+por\s+referencia\s*:\s*([^\r\n#]+)", quitar_comentarios(texto or "")):
        for parte in re.split(r"[,;]", m.group(1)):
            tok = parte.strip().strip("`\"'")
            if tok:
                refs.append(tok)
    return refs


def tipografia_justificada(familia: str, carpeta: Path | None = None, extra_ref: str = "") -> bool:
    f_norm = fam(familia)
    if not f_norm or f_norm in CLICHES_INTERFAZ:
        return False
    candidatos: list[str] = []
    if extra_ref:
        candidatos.extend(x.strip().strip("`\"'") for x in re.split(r"[,;]", extra_ref) if x.strip())
    if carpeta is not None:
        da = Path(carpeta) / "diseno" / "direccion_arte.md"
        if da.is_file():
            candidatos.extend(_refs_tipografia_de_texto(da.read_text(encoding=ENC, errors="replace")))
    return any(_tipografia_en_ficha(f_norm, rid) for rid in candidatos)


def v_conceptos(carpeta: Path, d: Path, est: dict):
    texto, f = leer_archivo(d / "conceptos.md")
    if texto is None or not texto.strip():
        return f, []
    f += revisar_texto(texto)
    cs = parse_conceptos(d)
    if len(cs) != 3:
        f.append((f"Hay {len(cs)} conceptos y deben ser 3", "Un bloque `## Concepto N` por cada uno"))
    info = []
    for c in cs:
        t = c["_titulo"]
        pedir(c, "idea", f"Idea ({t})", 20, f, minpal=5)
        pal = hexes(c.get("paleta", ""))
        fo, ac = hexes(c.get("fondo", "")), hexes(c.get("acento", ""))
        if not 3 <= len(pal) <= 5:
            f.append((f"{t}: la paleta tiene {len(pal)} colores hex (3 a 5)", "`Paleta: #111111, #F2EDE4, #E07A2F`"))
        if not fo:
            f.append((f"{t}: Fondo no es un hex válido", "`Fondo: #0A0807` (uno de la paleta)"))
        elif pal and fo[0] not in pal:
            f.append((f"{t}: el Fondo {fo[0]} no está en la paleta", "Añádelo a la paleta o cámbialo"))
        if not ac:
            f.append((f"{t}: Acento no es un hex válido", "`Acento: #FF6A1A` (uno de la paleta)"))
        elif pal and ac[0] not in pal:
            f.append((f"{t}: el Acento {ac[0]} no está en la paleta", "Añádelo a la paleta o cámbialo"))
        disp = pedir(c, "display", f"Display ({t})", 3, f)
        txt = pedir(c, "texto", f"Texto ({t})", 3, f)
        if disp and fam(disp) in CLICHES:
            if fam(disp) in CLICHES_INTERFAZ:
                f.append((f"{t}: la display «{disp}» es cliché de interfaz genérica",
                          "Inter, Poppins, Montserrat, Roboto, Open Sans y Lato siguen prohibidas también con referencia: elige otra familia"))
            elif not tipografia_justificada(disp, carpeta, c.get("tipografia por referencia", "")):
                f.append((f"{t}: la display «{disp}» es cliché por defecto",
                          "Elige otra familia de Google Fonts o justifícala con `Tipografía por referencia: <id de ficha>` "
                          "(ficha en almacen\\biblioteca_web\\fichas\\ que lleve esa familia en `tipografias`)"))
        elif disp and fam(disp) in CLICHES_PREMIUM and nivel_de(carpeta, est) == "premium":
            f.append((f"{t}: la display «{disp}» (titular estrecho en mayúsculas) es cliché en premium",
                      "Ya salió en casi todas las webs del registro: elige una display con otra anatomía (no " + ", ".join(sorted(x.title() for x in CLICHES_PREMIUM)) + ")"))
        if txt and fam(txt) == "inter" and len(c.get("justificacion del texto", "")) < 30:
            f.append((f"{t}: Inter como texto sin justificar", "Escribe `Justificación del texto:` (30+ caracteres) o elige otra familia"))
        pedir(c, "movimiento", f"Movimiento ({t})", 30, f)
        imgs = imagenes_concepto(c.get("imagen", ""))
        if not imgs:
            f.append((f"{t}: falta el campo «Imagen» (1 o 2 imágenes de Flow del concepto)", "`Imagen: conceptos/c1.png` (relativa a diseno\\ o a la carpeta del proyecto); con ella se genera la lámina"))
        for im in imgs:
            if Path(im).suffix.lower() not in PI.EXT_IMG:
                f.append((f"{t}: la imagen «{im}» no es un archivo de imagen ({', '.join(PI.EXT_IMG)})", "Usa la ruta del png/jpg/webp generado en Flow"))
        tipo = clave_norm(c.get("firma tipo", ""))
        if tipo not in TIPOS_FIRMA:
            f.append((f"{t}: Firma tipo debe ser {', '.join(TIPOS_FIRMA)} (es «{c.get('firma tipo', '')}»)", "Elige uno de la lista"))
        pedir(c, "firma que es", f"Firma qué es ({t})", 40, f, minpal=8)
        pedir(c, "firma por que", f"Firma por qué ({t})", 30, f)
        mec = mecanica_norm(c.get("mecanica", ""))
        if mec is None:
            f.append((f"{t}: Mecánica debe ser una de la lista o `otra:<nombre>` (es «{c.get('mecanica', '')}»)",
                      "Elige una de: " + ", ".join(MECANICAS) + ", otra:<nombre>"))
        f += v_recorrido(c.get("recorrido", ""), t)
        info.append({"titulo": t, "display": fam(disp or ""), "fondo": fo[0] if fo else None, "acento": ac[0] if ac else None,
                     "tipo": tipo, "desc": c.get("firma que es", ""), "mecanica": mec})
    pre_i, sec_i = parsear((d / "idea.md").read_text(encoding=ENC, errors="replace"), {"esencia del oficio", "vende"}) if (d / "idea.md").exists() else ({}, [])
    vende = pre_i.get("vende", "") or next((s["campos"]["vende"] for s in sec_i if s["campos"].get("vende")), "")
    f += EV.faltas_conceptos(cs, vende, pre_i.get("esencia del oficio", ""))
    if len(info) == 3:
        if len({i["display"] for i in info}) < 3:
            f.append(("Las 3 display no son distintas", "Cada concepto necesita su propia familia display"))
        mecs = [i["mecanica"] for i in info if i["mecanica"]]
        if len(mecs) == 3 and len(set(mecs)) < 3:
            rep = sorted({m for m in mecs if mecs.count(m) > 1})
            f.append((f"Los 3 conceptos no tienen mecánicas distintas (se repite: {', '.join(rep)})", "Cada concepto debe contar la historia con una mecánica diferente"))
        for a in range(3):
            for b in range(a + 1, 3):
                A, B = info[a], info[b]
                if A["fondo"] and B["fondo"]:
                    de = delta_e(hex_rgb(A["fondo"]), hex_rgb(B["fondo"]))
                    if de < DE_FONDOS_ENTRE:
                        f.append((f"Fondos casi iguales entre {A['titulo']} ({A['fondo']}) y {B['titulo']} ({B['fondo']}): distancia {de:.1f}, umbral {DE_FONDOS_ENTRE:g}",
                                  f"Cambia uno de los dos fondos de verdad (otro tono o luminosidad; ahora {A['titulo']} usa {A['fondo']} y {B['titulo']} {B['fondo']})"))
                if A["acento"] and B["acento"]:
                    de = delta_e(hex_rgb(A["acento"]), hex_rgb(B["acento"]))
                    if de < DE_ACENTOS_ENTRE:
                        f.append((f"Acentos casi iguales entre {A['titulo']} ({A['acento']}) y {B['titulo']} ({B['acento']}): distancia {de:.1f}, umbral {DE_ACENTOS_ENTRE:g}",
                                  f"Elige otro color de acento (el de {B['titulo']} es {B['acento']})"))
                if jaccard(A["desc"], B["desc"]) >= JACC_ENTRE:
                    f.append((f"Momentos de firma muy parecidos entre {A['titulo']} y {B['titulo']}", "Describe momentos que no compartan ideas ni palabras clave"))
        if len({i["tipo"] for i in info}) == 1 and info[0]["tipo"] in TIPOS_FIRMA:
            f.append(("Los 3 momentos de firma son del mismo tipo", "Usa al menos dos tipos distintos (" + ", ".join(TIPOS_FIRMA) + ")"))
        fondos = [i["fondo"] for i in info if i["fondo"]]
        if len(fondos) == 3:
            ls = [_lab(hex_rgb(h))[0] for h in fondos]
            if all(x > 70 for x in ls):
                est.setdefault("_avisos", []).append(f"Los 3 fondos son claros (L {', '.join(f'{x:.0f}' for x in ls)} > 70): prueba al menos un concepto oscuro")
            elif all(x < 25 for x in ls):
                est.setdefault("_avisos", []).append(f"Los 3 fondos son oscuros (L {', '.join(f'{x:.0f}' for x in ls)} < 25): prueba al menos un concepto claro")
        sat = familia_saturada(EP.nombre_proyecto(carpeta))
        if sat:
            fam_, n_, ult = sat
            cae = [i["titulo"] for i in info if i["fondo"] and familia_fondo(i["fondo"]) == fam_]
            if len(cae) >= 2:
                est.setdefault("_avisos", []).append(
                    f"{len(cae)} de los 3 conceptos tienen fondo {fam_} y {n_} de las {FAMILIA_RECIENTES} últimas webs del registro ya son {fam_}s "
                    f"({', '.join(ult)}): si eliges uno de ellos, la elección falla salvo `Repite familia: <por qué>` en Criterios")
    choques = []
    for c in cs:
        choques += choques_registro(c, EP.nombre_proyecto(carpeta))
    return f, choques


def familia_fondo(h: str) -> str | None:
    """oscuro / medio / claro según la luminosidad (L de Lab) del fondo."""
    rgb = hex_rgb(h or "")
    if not rgb:
        return None
    lum = _lab(rgb)[0]
    return "oscuro" if lum < L_OSCURO else "claro" if lum > L_CLARO else "medio"


def familia_saturada(proyecto: str) -> tuple[str, int, list[str]] | None:
    """(familia, cuantas, proyectos) si FAMILIA_MAX o más de las FAMILIA_RECIENTES webs más recientes del registro (sin este
    proyecto) comparten familia de fondo; None si no."""
    otras = sorted(((w.get("fecha", ""), i, w) for i, w in enumerate(cargar_registro()["webs"])
                    if w.get("proyecto") != proyecto and familia_fondo(w.get("fondo", ""))), key=lambda x: (x[0], x[1]), reverse=True)
    ult = [w for _, _, w in otras[:FAMILIA_RECIENTES]]
    for fam_ in ("oscuro", "claro", "medio"):
        mismas = [w for w in ult if familia_fondo(w.get("fondo", "")) == fam_]
        if len(mismas) >= FAMILIA_MAX:
            return fam_, len(mismas), [f"{w.get('proyecto', '?')} {w.get('fondo', '')}" for w in mismas]
    return None


def v_familia_registro(carpeta: Path, c: dict | None, lineas_criterios: list[str]) -> list:
    """06/12: el fondo elegido no repite la familia (oscuro/claro/medio) que ya domina las últimas webs del registro."""
    if not c:
        return []
    fo = hexes(c.get("fondo", ""))
    sat = familia_saturada(EP.nombre_proyecto(carpeta))
    if not fo or not sat or familia_fondo(fo[0]) != sat[0]:
        return []
    fam_, n_, ult = sat
    just = [ln for ln in lineas_criterios if re.match(r"\s*repite familia\s*:", normal(ln))]
    if just and len(re.sub(r"(?i)^\s*repite familia\s*:\s*", "", just[0])) >= 40:
        return []
    return [(f"El fondo elegido {fo[0]} es {fam_} y {n_} de las {FAMILIA_RECIENTES} últimas webs del registro ya son {fam_}s ({', '.join(ult)})",
             f"Elige un concepto con fondo que no sea {fam_} (o cambia la paleta en conceptos.md). Si repetir es de verdad lo que pide el negocio, "
             "añade en `## Criterios` una línea `- Repite familia: <por qué, 40+ caracteres>`")]


def mecanica_norm(v: str) -> str | None:
    """Mecanica normalizada si es de la lista cerrada o `otra:<nombre>`; None si no vale."""
    n = re.sub(r"\s+", " ", normal(v)).strip().strip("`")
    if n in MECANICAS:
        return n
    m = re.fullmatch(r"otra\s*:\s*(\S.*)", n)
    return "otra:" + m[1].strip() if m else None


def escenas_de(recorrido: str) -> list[str]:
    lineas = [x for x in (recorrido or "").split("\n") if x.strip()]
    if len(lineas) == 1:  # todo en una linea: separado por `;`, flechas o numeracion
        lineas = [x for x in re.split(r"\s*(?:;|→|->|\s\d[.)]\s)\s*", lineas[0]) if x.strip()]
    return [re.sub(r"^\s*(?:[-*•]|\d+\s*[.)]|escena\s*\d+\s*[:.)-]?)\s*", "", x, flags=re.I).strip() for x in lineas]


def v_recorrido(recorrido: str, t: str) -> list:
    """3-5 escenas en orden, cada una con lo que PASA (no el nombre de una seccion generica)."""
    f = []
    if not (recorrido or "").strip():
        return [(f"{t}: falta el campo «Recorrido»", "Escribe 3-5 escenas en orden (una por línea, `1. ...`) con lo que pasa en cada una")]
    esc = [e for e in escenas_de(recorrido) if e]
    if not 3 <= len(esc) <= 5:
        f.append((f"{t}: el Recorrido tiene {len(esc)} escenas y deben ser de 3 a 5", "Una escena por línea: qué ve y qué pasa al bajar"))
    for i, e in enumerate(esc, 1):
        m = re.match(r"^([^:—–\-]{1,40}?)\s*[:—–]\s*(.*)$", e)
        etiqueta, resto = (clave_norm(m[1]), m[2]) if m else ("", e)
        todo = clave_norm(re.sub(r"[^\w\s]", " ", e))
        n_pal = len(re.findall(r"\w+", e))
        if todo in GENERICOS_ESCENA or (etiqueta in GENERICOS_ESCENA and len(re.findall(r"\w+", resto)) < 4) or \
                (n_pal <= 3 and all(w in GENERICOS_ESCENA for w in todo.split())):
            f.append((f"{t}: la escena {i} del Recorrido es un nombre de sección genérico («{e[:40]}»)", "Di qué PASA en esa escena (qué se ve, qué se mueve al bajar), no cómo se llama la sección"))
        elif n_pal < 5:
            f.append((f"{t}: la escena {i} del Recorrido es demasiado corta («{e[:40]}»: {n_pal} palabras, mínimo 5)", "Describe qué pasa en ella"))
    return f


def choques_registro(c: dict, proyecto: str) -> list[tuple[str, str, str]]:
    """(web del registro, concepto, motivo) por cada choque de un concepto con webs ya hechas."""
    res = []
    fo, ac = hexes(c.get("fondo", "")), hexes(c.get("acento", ""))
    registro = cargar_registro()["webs"]
    # las 5 webs mas recientes (sin contar este proyecto): ahi no se puede repetir la mecanica
    otras = sorted(((w.get("fecha", ""), i, w) for i, w in enumerate(registro) if w.get("proyecto") != proyecto), key=lambda t: (t[0], t[1]), reverse=True)
    recientes = {id(w) for _, _, w in otras[:RECIENTES_MECANICA]}
    mec = mecanica_norm(c.get("mecanica", ""))
    for w in registro:
        if w.get("proyecto") == proyecto:
            continue
        nom = w.get("proyecto", "?")
        ficha = f"{nom} · {w.get('fecha', 's/f')} · {w.get('ruta') or w.get('proyecto', '?')}"
        if c.get("display") and fam(c["display"]) == fam(w.get("display", "")) and w.get("display"):
            res.append((ficha, c["_titulo"], f"misma display «{w['display']}» (coincidencia exacta)"))
        wf, wa = hex_rgb(w.get("fondo", "")), hex_rgb(w.get("acento", ""))
        if fo and ac and wf and wa:
            df, da = delta_e(hex_rgb(fo[0]), wf), delta_e(hex_rgb(ac[0]), wa)
            if df < DE_FONDO_REGISTRO and da < DE_ACENTO_REGISTRO:
                res.append((ficha, c["_titulo"], f"paleta casi igual: fondo {fo[0]} vs {w['fondo']} (distancia {df:.1f} < {DE_FONDO_REGISTRO:g}), "
                                                f"acento {ac[0]} vs {w['acento']} (distancia {da:.1f} < {DE_ACENTO_REGISTRO:g})"))
        mom = w.get("momento") or {}
        if clave_norm(c.get("firma tipo", "")) == mom.get("tipo"):
            j = jaccard(c.get("firma que es", ""), mom.get("descripcion", ""))
            if j >= JACC_REGISTRO:
                res.append((ficha, c["_titulo"], f"mismo tipo de momento ({mom.get('tipo')}) con descripción muy parecida (solapamiento {j:.2f} >= {JACC_REGISTRO:g})"))
        co = EV.composicion_norm(c.get("composicion", ""))
        if co and id(w) in {id(x) for _, _, x in otras[:EV.RECIENTES_COMPOSICION]} and co == w.get("composicion"):
            res.append((ficha, c["_titulo"], f"misma composición de portada «{co}» que una de las {EV.RECIENTES_COMPOSICION} webs más recientes"))
        wm = mecanica_norm(w.get("mecanica", ""))
        if mec and wm and id(w) in recientes and mec == wm:
            res.append((ficha, c["_titulo"], f"misma mecánica «{mec}» que una de las {RECIENTES_MECANICA} webs más recientes (coincidencia exacta)"))
    return res


def v_eleccion(carpeta: Path, d: Path, est: dict):
    texto, f = leer_archivo(d / "eleccion.md")
    if texto is None or not texto.strip():
        return f, []
    pre, secs = parsear(texto, {"concepto elegido", "decide", "color del concepto", "efecto del concepto"})
    f += revisar_texto(texto)
    f += v_laminas(d)
    n = re.fullmatch(r"\s*(?:concepto\s*)?([123])\s*", normal(pre.get("concepto elegido", "")))
    if not n:
        f.append((f"Concepto elegido debe ser 1, 2 o 3 (es «{pre.get('concepto elegido', '')}»)", "`Concepto elegido: 2`"))
    partes = {}
    for clave, etiqueta in (("color del concepto", "Color del concepto"), ("efecto del concepto", "Efecto del concepto")):
        v = pre.get(clave, "").strip()
        if v:
            m = re.fullmatch(r"\s*(?:concepto\s*)?([123])\s*", normal(v))
            if m:
                partes[clave] = m[1]
            else:
                f.append((f"{etiqueta} debe ser 1, 2 o 3 (es «{v}»)", f"`{etiqueta}: 3` o deja la línea vacía para usar el concepto entero"))
    if n and partes and any(v != n[1] for v in partes.values()):
        est.setdefault("_avisos", []).append(
            "Color y efecto de conceptos distintos: rehaz la lámina combinada (paleta de uno, efecto de otro) y enséñasela al usuario antes de construir")
    dec = clave_norm(pre.get("decide", "")).removeprefix("el ")
    if dec not in ("usuario", "nova"):
        f.append((f"Decide debe ser el usuario o Nova (es «{pre.get('decide', '')}»)", "`Decide: El usuario` o `Decide: Nova`"))
    if dec == "nova":
        cr = [s for s in secs if clave_norm(s["titulo"]).startswith("criterios")]
        lineas = [re.sub(r"^[\s\-*]+", "", x).strip() for s in cr for x in s["bruto"] if re.match(r"^\s*[-*]\s*\S", x)]
        if len(lineas) < 3:
            f.append((f"Decide Nova y hay {len(lineas)} criterios (mínimo 3)", "Escribe 3 líneas con guion bajo `## Criterios`"))
        f += EV.falta_riesgo(lineas)
        junto = normal(" ".join(lineas))
        for pal, que in (("gusto", "al gusto del usuario (gusto_usuario.md)"), ("registro", "al registro de firmas (registro_firmas.json)"), ("nivel", "al nivel de la web")):
            if lineas and pal not in junto:
                f.append((f"Los criterios no se ligan {que}: no sale la palabra «{pal}»", f"Añade en algún criterio por qué esta elección encaja {que}"))
        idea_txt = (d / "idea.md").read_text(encoding=ENC, errors="replace") if (d / "idea.md").exists() else ""
        base = {p[:5] for p in clave_palabras(quitar_comentarios(idea_txt))}
        for ln in lineas:
            if len(ln) < 25:
                f.append((f"Criterio demasiado corto: «{ln}»", "Mínimo 25 caracteres, explicando por qué elige así"))
            elif base and not ({p[:5] for p in clave_palabras(ln)} & base):
                f.append((f"Criterio no ligado a la idea: «{ln[:50]}»", "Usa palabras de tu idea.md (oficio, materia, público)"))
    cs = parse_conceptos(d) if (d / "conceptos.md").exists() else []
    if n and len(cs) >= int(n[1]):
        est["_elegido"] = cs[int(n[1]) - 1]
        cr = [s for s in secs if clave_norm(s["titulo"]).startswith("criterios")]
        lineas_cr = [re.sub(r"^[\s\-*]+", "", x).strip() for s in cr for x in s["bruto"] if re.match(r"^\s*[-*]\s*\S", x)]
        f += v_familia_registro(carpeta, concepto_elegido(carpeta, d), lineas_cr)
        if rec := EV.esqueletos_recientes(cargar_registro()["webs"], EP.nombre_proyecto(carpeta)):
            est.setdefault("_avisos", []).append("Esqueletos de las últimas webs, para NO repetirlos en `## Estructura`: " + " · ".join(f"{w['proyecto']}: {' > '.join(w['esqueleto'])}" for w in rec))
    return f, []


def _num_concepto(v: str) -> int | None:
    m = re.search(r"[123]", v or "")
    return int(m.group(0)) if m else None


CAMPOS_COLOR = ("paleta", "paleta por que", "fondo", "acento")
CAMPOS_EFECTO = ("movimiento", "mecanica", "firma tipo", "firma que es", "firma por que", "recorrido")


def concepto_elegido(carpeta: Path, d: Path) -> dict | None:
    """Concepto elegido. Con `Color del concepto: N` / `Efecto del concepto: M` se compone: la paleta de N y el efecto de M
    (la tipografia y el resto son los de `Concepto elegido`)."""
    try:
        pre, _ = parsear((d / "eleccion.md").read_text(encoding=ENC), {"concepto elegido", "decide", "color del concepto", "efecto del concepto"})
        n = _num_concepto(pre.get("concepto elegido", ""))
        cs = parse_conceptos(d)
        c = dict(cs[n - 1])
        col, efe = _num_concepto(pre.get("color del concepto", "")), _num_concepto(pre.get("efecto del concepto", ""))
        if col and col <= len(cs):
            c.update({k: cs[col - 1].get(k, "") for k in CAMPOS_COLOR})
        if efe and efe <= len(cs):
            c.update({k: cs[efe - 1].get(k, "") for k in CAMPOS_EFECTO})
        return c
    except Exception:  # noqa: BLE001
        return None


def anotar_registro(carpeta: Path, d: Path, c: dict) -> None:
    ideatxt = (d / "idea.md").read_text(encoding=ENC, errors="replace")
    pre, _ = parsear(ideatxt, {"negocio"})
    r = cargar_registro()
    fila = {"proyecto": EP.nombre_proyecto(carpeta), "fecha": time.strftime("%Y-%m-%d"), "sector": pre.get("negocio", "")[:120],
            "display": c.get("display", ""), "texto": c.get("texto", ""), "fondo": (hexes(c.get("fondo", "")) or [""])[0],
            "acento": (hexes(c.get("acento", "")) or [""])[0],
            "mecanica": mecanica_norm(c.get("mecanica", "")) or "", "composicion": EV.composicion_norm(c.get("composicion", "")) or "",
            "momento": {"tipo": clave_norm(c.get("firma tipo", "")), "descripcion": c.get("firma que es", "")},
            "estructura": [], "tecnica": clave_norm(c.get("firma tipo", "")), "estado": "en_curso"}
    for w in r["webs"]:
        if w.get("proyecto") == EP.nombre_proyecto(carpeta):
            w.update(fila)
            break
    else:
        r["webs"].append(fila)
    guardar_registro(r)


def seccion_color(texto: str) -> dict | None:
    """Seccion `## Color` de direccion_arte.md -> {"colores": [{hex, sale, papel, porque}], "excepciones": {hex: razon}} o None si no existe.
    Cada color: `- #HEX | Sale de: ... | Papel: ... | Por qué: ...`. Excepciones: `Excepciones: #HEX = razón` (o una por línea debajo)."""
    _, secs = parsear(texto, set())
    sec = next((s for s in secs if clave_norm(s["titulo"]).startswith("color")), None)
    if sec is None:
        return None
    colores, exc, modo = [], {}, None

    def exc_de(s: str) -> None:
        for m in re.finditer(r"(#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b)\s*[=:–—-]\s*([^#\n]*)", s):
            h = hexes(m.group(1))
            if h:
                exc[h[0]] = m.group(2).strip()
    for lin in sec["bruto"]:
        s = re.sub(r"^\s*[-*]\s*", "", lin).strip()
        if not s:
            continue
        m = re.match(r"(?i)excepciones\s*:\s*(.*)$", s)
        if m:
            modo = "exc"
            exc_de(m.group(1))
            continue
        if modo == "exc":
            exc_de(s)
            continue
        h = re.match(r"(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})\b", s)
        if h and hexes(h.group(1)):
            partes = [p.strip() for p in s.split("|")]
            campos = {}
            for p in partes[1:]:
                mm = re.match(r"([^:]{2,20}):\s*(.*)$", p)
                if mm:
                    campos[clave_norm(mm.group(1))] = mm.group(2).strip()
            colores.append({"hex": hexes(h.group(1))[0], "sale": campos.get("sale de", ""), "papel": campos.get("papel", ""),
                            "porque": campos.get("por que", ""), "linea": s})
    return {"colores": colores, "excepciones": exc}


def v_color_seccion(texto: str, pre: dict) -> tuple[list, list[str]]:
    """Valida `## Color`: 3-8 colores con sale de / papel / por que, sin neutros puros, e incluye Fondo, Texto y Acento."""
    f, avisos = [], []
    sec = seccion_color(texto)
    if sec is None:
        return [("Falta la sección `## Color`", "Añade `## Color` con una línea por color: `- #HEX | Sale de: imagen o referencia | Papel: ... | Por qué: ...` (METODO_DISENADOR.md, 2.d)")], []
    cols = sec["colores"]
    if not 3 <= len(cols) <= 8:
        f.append((f"`## Color` declara {len(cols)} colores (de 3 a 8)", "Una línea `- #HEX | Sale de: ... | Papel: ... | Por qué: ...` por cada color de la paleta"))
    for c in cols:
        h = c["hex"]
        if len(c["sale"]) < 5 or not re.search(r"imagen|foto|referencia|marca|plano|lamina|concepto|\bp\d|r\d|luz|materia|\.(webp|png|jpe?g|avif|mp4)\b", normal(c["sale"])):
            f.append((f"Color {h}: «Sale de» no dice de qué imagen o referencia sale ({c['sale'][:40] or 'vacío'})", "`Sale de: imagen P1 (la sombra de la mesa)` o una referencia o la marca"))
        if len(c["papel"]) < 3:
            f.append((f"Color {h}: falta el «Papel»", "`Papel: fondo` / `texto` / `acento` / `líneas finas`: dónde se usa"))
        if len(c["porque"]) < 25:
            f.append((f"Color {h}: «Por qué» demasiado corto ({len(c['porque'])} de 25 caracteres)", "Una línea ligada al oficio: de dónde sale y qué cumple (no «transmite elegancia»)"))
        if PI.es_neutro_puro(h):
            f.append((f"Color {h} es un blanco, negro o gris puro", "Usa un neutro con el matiz de las imágenes (el fondo oscuro lleva el tono de la sombra de las fotos)"))
        elif PI.croma_ok(h) > 0.04 and 200 <= PI.tono_ok(h) <= 330:
            avisos.append(f"El color {h} es azul o morado: solo vale si sale de la luz y la materia del oficio (METODO 2.d paso 1)")
    declarados = {c["hex"] for c in cols}
    for clave, etiqueta in (("fondo", "Fondo"), ("texto", "Texto"), ("acento", "Acento")):
        h = hexes(pre.get(clave, ""))
        if h and cols and h[0] not in declarados:
            f.append((f"{etiqueta} {h[0]} no está en la sección `## Color`", f"Añade una línea `- {h[0]} | Sale de: ... | Papel: {etiqueta.lower()} | Por qué: ...`"))
    for h, razon in sec["excepciones"].items():
        if len(razon) < 20:
            f.append((f"Excepción {h}: la razón tiene {len(razon)} caracteres (mínimo 20)", "Explica por qué hace falta un color que no sale de las imágenes"))
    return f, avisos


def v_direccion(carpeta: Path, d: Path, est: dict):
    texto, f = leer_archivo(d / "direccion_arte.md")
    piezas = EP.faltas_estructura(texto or "") + EP.faltas_marca(carpeta, (concepto_elegido(carpeta, d) or {}).get("display", ""))
    if texto is None or not texto.strip():
        return f + piezas, []
    claves = {"fondo", "texto", "acento", "cuando uso el acento", "escala tipografica", "tipografia por referencia", "luz", "etalonaje", "se mueve", "no se mueve",
              "prohibidos aceptados"}
    pre, _ = parsear(texto, claves)
    f += revisar_texto(texto)
    cf, avisos_color = v_color_seccion(texto, pre)
    f += cf
    est.setdefault("_avisos", []).extend(avisos_color)
    col = {}
    for k, e in (("fondo", "Fondo"), ("texto", "Texto"), ("acento", "Acento")):
        h = hexes(pre.get(k, ""))
        if not h:
            f.append((f"«{e}» no es un hex válido (es «{pre.get(k, '')}»)", f"`{e}: #RRGGBB` real"))
        else:
            col[k] = h[0]
    for k, e, m in (("cuando uso el acento", "Cuándo uso el acento", 30), ("escala tipografica", "Escala tipográfica", 40), ("luz", "Luz", 25),
                    ("etalonaje", "Etalonaje", 25), ("se mueve", "Se mueve", 25), ("no se mueve", "No se mueve", 25)):
        pedir(pre, k, e, m, f)
    if clave_norm(pre.get("prohibidos aceptados", "")) not in ("si", "si.", "aceptados", "si, aceptados"):
        f.append(("Falta aceptar la lista de prohibidos", "Escribe `Prohibidos aceptados: sí`"))
    if "fondo" in col and "texto" in col and contraste(hex_rgb(col["texto"]), hex_rgb(col["fondo"])) < 4.5:
        f.append((f"Contraste texto/fondo {contraste(hex_rgb(col['texto']), hex_rgb(col['fondo'])):.1f}:1 (mínimo 4,5:1)", "Aclara u oscurece el texto"))
    c = concepto_elegido(carpeta, d)
    if c:
        for k, e in (("fondo", "fondo"), ("acento", "acento")):
            h = hexes(c.get(k, ""))
            if h and k in col and delta_e(hex_rgb(h[0]), hex_rgb(col[k])) > 8:
                f.append((f"El {e} {col[k]} no coincide con el del concepto elegido ({h[0]})", "Usa los colores del concepto elegido (o cambia la elección)"))
    return f + piezas, []


def parse_planos(d: Path):
    claves = {"sin planos", "luz comun", "que es", "tipo", "medio", "prompt", "propuesta", "sustituto", "proporcion", "luz"}
    pre, secs = parsear((d / "lista_planos.md").read_text(encoding=ENC, errors="replace"), claves)
    planos = [dict(s["campos"], _id=re.sub(r"^plano\s*", "", s["titulo"], flags=re.I).strip()) for s in secs if clave_norm(s["titulo"]).startswith("plano")]
    return pre, planos


def v_planos(carpeta: Path, d: Path, est: dict):
    texto, f = leer_archivo(d / "lista_planos.md")
    if texto is None or not texto.strip():
        return f, []
    f += revisar_texto(texto)
    pre, planos = parse_planos(d)
    if EP.soporte_de(carpeta) != "web" and not EP.MIN_IMAGENES_APP[nivel_de(carpeta, est)] and pre.get("sin planos", "").strip() and not planos:
        pedir(pre, "sin planos", "Sin planos", 30, f)
        return f, []
    comun = pedir(pre, "luz comun", "Luz común", 20, f)
    if len(planos) < 3:
        f.append((f"Hay {len(planos)} planos (mínimo 3)", "Un bloque `## Plano Pn` por plano"))
    ia_ids = {p["_id"] for p in planos if clave_norm(p.get("tipo", "")) == "ia_demo"}
    for p in planos:
        t = f"Plano {p['_id']}"
        pedir(p, "que es", f"Qué es ({t})", 15, f)
        tipo = clave_norm(p.get("tipo", ""))
        if tipo == "ia_demo" and clave_norm(p.get("medio", "")) not in ("imagen", "video"):
            f.append((f"{t}: Medio debe ser imagen o video", "`Medio: imagen`"))
        luz = pedir(p, "luz", f"Luz ({t})", 10, f)
        if luz and comun and not (clave_palabras(luz) & clave_palabras(comun)) and "comun" not in normal(luz):
            f.append((f"{t}: la luz no enlaza con la luz común", "Nombra la luz común o repite sus rasgos"))
        if tipo == "ia_demo":
            pedir(p, "prompt", f"Prompt ({t})", 60, f)
            if not re.fullmatch(r"\d{1,2}\s*:\s*\d{1,2}", p.get("proporcion", "").strip()):
                f.append((f"{t}: Proporción inválida («{p.get('proporcion', '')}»)", "`Proporción: 16:9`"))
        elif tipo == "real_cliente":
            pedir(p, "propuesta", f"Propuesta ({t})", 20, f)
            if p.get("sustituto", "").strip() not in ia_ids:
                f.append((f"{t}: el sustituto «{p.get('sustituto', '')}» no es un plano ia_demo existente", "El plano real_cliente nunca bloquea: señala qué plano ia_demo lo sustituye en la demo"))
        else:
            f.append((f"{t}: Tipo debe ser ia_demo o real_cliente (es «{p.get('tipo', '')}»)", "Elige uno de los dos"))
    return f, []


def actualizar_cambiar(carpeta: Path, d: Path) -> None:
    _, planos = parse_planos(d)
    lin = ["## Estudio de diseño (generado por estudio_diseno.py; se regenera al validar lista_planos)", ""]
    ia = [p for p in planos if clave_norm(p.get("tipo", "")) == "ia_demo"]
    real = [p for p in planos if clave_norm(p.get("tipo", "")) == "real_cliente"]
    lin.append("Recursos generados con IA (demo): sustituir por material real o conservarlos solo si el cliente lo acepta:")
    lin += [f"- [ ] Plano {p['_id']} ({p.get('medio', '')}): {p.get('que es', '')}" for p in ia] or ["- (ninguno)"]
    lin += ["", "Material real propuesto, según acuerdo con el cliente:"]
    lin += [f"- [ ] Plano {p['_id']}: {p.get('propuesta', '')} (en la demo lo sustituye el plano {p.get('sustituto', '')})" for p in real] or ["- (ninguno)"]
    if any(clave_norm(p.get("medio", "")) == "video" for p in ia):
        lin += ["", "- [ ] AVISO art. 50 del Reglamento (UE) 2024/1689 de IA: el vídeo realista generado con IA debe etiquetarse como contenido "
                    "generado artificialmente (y ser detectable como tal) antes de publicarlo."]
    bloque = "<!-- estudio_diseno:inicio -->\n" + "\n".join(lin) + "\n<!-- estudio_diseno:fin -->\n"
    ruta = Path(carpeta) / "CAMBIAR_ANTES_DE_PUBLICAR.md"
    txt = ruta.read_text(encoding=ENC) if ruta.exists() else "# Cambiar antes de publicar\n\n"
    if "<!-- estudio_diseno:inicio -->" in txt:
        txt = re.sub(r"<!-- estudio_diseno:inicio -->.*?<!-- estudio_diseno:fin -->\n?", lambda m: bloque, txt, flags=re.S)
    else:
        txt = txt.rstrip() + "\n\n" + bloque
    ruta.write_text(txt, encoding=ENC)


def v_momento(carpeta: Path, d: Path, est: dict):
    texto, f = leer_archivo(d / "momento_firma.md")
    if texto is None or not texto.strip():
        return f, []
    pre, _ = parsear(texto, {"tecnica", "como se construye", "version movil", "version reduced motion", "sin webgl", "portada interactiva", "cambia en la imagen"})
    f += revisar_texto(texto)
    if nivel_de(carpeta, est) != "normal":
        pedir(pre, "cambia en la imagen", "Cambia en la imagen", 60, f, minpal=12)
    tec = clave_norm(pre.get("tecnica", ""))
    if tec not in TIPOS_FIRMA:
        f.append((f"Técnica debe ser {', '.join(TIPOS_FIRMA)} (es «{pre.get('tecnica', '')}»)", "`Técnica: secuencia`"))
    else:
        c = concepto_elegido(carpeta, d)
        if c and clave_norm(c.get("firma tipo", "")) != tec:
            f.append((f"La técnica «{tec}» no es la del concepto elegido («{clave_norm(c.get('firma tipo', ''))}»)", "Usa la técnica del momento de firma elegido"))
    pedir(pre, "como se construye", "Cómo se construye", 60, f)
    pedir(pre, "version movil", "Versión móvil", 30, f)
    f += EP.faltas_tecnicas(texto, nivel_de(carpeta, est), (d / "idea.md").read_text(encoding=ENC, errors="replace") if (d / "idea.md").exists() else "",
                            app=EP.soporte_de(carpeta) != "web")
    rm = pedir(pre, "version reduced motion", "Versión reduced motion", 40, f)
    if rm:
        n = normal(rm)
        if re.match(r"\s*(quitar|ninguna|nada|sin animacion|se quita|desactivar)", n) or re.search(r"quitar(lo)? todo|se quita todo|sin nada", n):
            f.append(("La versión reduced motion es «quitarlo todo»", "Describe qué se ve en su lugar (fotograma fijo, imagen, fundido corto...)"))
        elif not re.search(r"fotograma|estatic|imagen|poster|frame|fundido|plano|primer|pausa|boton|sustitu|fij", n):
            f.append(("La versión reduced motion no dice qué se muestra en su lugar", "Nombra la alternativa: fotograma fijo, imagen, fundido corto..."))
    pedir(pre, "sin webgl", "Sin WebGL", 30, f)
    if nivel_de(carpeta, est) == "premium":
        pi = pedir(pre, "portada interactiva", "Portada interactiva (obligatoria en premium)", 40, f)
        if pi and not re.search(RE_REACCIONA, normal(pi)):
            f.append(("La portada interactiva no dice a qué reacciona",
                      "Nombra la señal: puntero o cursor, scroll, toque, arrastre o su estado (y qué cambia en la portada al hacerlo)"))
    return f, []


RE_REACCIONA = r"punter|cursor|raton|scroll|desplaz|toque|tact|arrastr|estado|hover|giroscop|inclina"


# ------------------------------------------------------------------------------------------------ construir
def leer_recursos_web(carpeta: Path, index: Path) -> dict:
    """HTML, CSS y JS de la web (enlazados locales + inline), para las comprobaciones por codigo."""
    html = index.read_text(encoding=ENC, errors="replace")
    css, js = [], []
    for m in re.finditer(r"<link[^>]+>", html, re.I):
        h = re.search(r"href=[\"']([^\"']+)", m.group(0))
        if h and "stylesheet" in m.group(0).lower() and not h[1].startswith(("http", "//", "data:")):
            p = (index.parent / h[1].split("?")[0].split("#")[0].lstrip("/")) if h[1].startswith("/") else (index.parent / h[1].split("?")[0])
            if p.is_file():
                css.append(p.read_text(encoding=ENC, errors="replace"))
    for m in re.finditer(r"<script[^>]+src=[\"']([^\"']+)[\"']", html, re.I):
        if not m[1].startswith(("http", "//", "data:")):
            p = index.parent / m[1].split("?")[0].lstrip("/")
            if p.is_file():
                js.append(p.read_text(encoding=ENC, errors="replace"))
    css += re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I)
    js += [s for s in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S | re.I)]
    return {"html": html, "css": "\n".join(css), "js": "\n".join(js)}


def v_construir(carpeta: Path, d: Path, est: dict):
    f = []
    if EP.soporte_de(carpeta) != "web":
        f = EP.faltas_codigo_app(carpeta, (concepto_elegido(carpeta, d) or {}).get("display", ""))
        ff, avisos, _ = control_medios_color(carpeta, d, nivel_de(carpeta, est))
        est.setdefault("_avisos", []).extend(avisos)
        est["_informe_color"] = str(d / "color_informe.md")
        return f + ff, []
    idx = Path(carpeta) / "index.html"
    if not idx.exists() or idx.stat().st_size < 200:
        return [("No existe index.html (o está vacío)", f"Construye la web en {idx}")], []
    c = concepto_elegido(carpeta, d)
    r = leer_recursos_web(carpeta, idx)
    todo = re.sub(r"[^a-z0-9]", "", normal(r["html"] + r["css"] + r["js"]))
    if c and c.get("display"):
        if re.sub(r"[^a-z0-9]", "", normal(c["display"])) not in todo:
            f.append((f"La display elegida «{c['display']}» no aparece en el CSS/HTML", "Carga esa fuente (link de Google Fonts o @font-face) y úsala en los titulares"))
    nivel = nivel_de(carpeta, est)
    if nivel in NIVELES_CON_FIRMA and not detectar_firma(r["html"], r["js"]):
        f.append((f"Nivel {nivel}: no hay momento de firma en el código (<video>, <canvas>, WebGL o secuencia)", "Construye el momento de firma de momento_firma.md"))
    if nivel == "premium":
        arbol = Arbol()
        arbol.feed(r["html"])
        ok_p, senales, cab = portada_interactiva(arbol, r["css"], r["js"])
        if not ok_p:
            f.append((texto_portada_estatica(cab), "Haz que la portada reaccione al puntero, al scroll o a su estado (lo de `Portada interactiva:` en "
                      "momento_firma.md): canvas o WebGL en la portada, vídeo ligado al scroll o un objeto que sigue al cursor, con su JS apuntando a la portada"))
    momento = d / "momento_firma.md"
    if momento.is_file():
        f += EP.faltas_tecnicas_web(momento.read_text(encoding=ENC, errors="replace"), r["html"] + r["js"])
    ff, avisos, _ = control_medios_color(carpeta, d, nivel)
    f += ff
    est.setdefault("_avisos", []).extend(avisos)
    est["_informe_color"] = str(d / "color_informe.md")
    return f, []


def detectar_firma(html: str, js: str) -> bool:
    """Hay codigo de momento de firma: <video>, <canvas>, WebGL o secuencia de fotogramas."""
    todo_js = js + html
    return bool(re.search(r"<video\b", html, re.I) or re.search(r"<canvas\b", html, re.I)
                or re.search(r"getContext\(\s*['\"](?:webgl2?|experimental-webgl)|THREE\.|from\s+['\"][^'\"]*three|new\s+(?:PIXI|OGL)|drawImage\(", todo_js))


RE_ESCUCHA = re.compile(r"pointermove|pointerdown|mousemove|mousedown|touchmove|touchstart|deviceorientation|onscroll|ScrollTrigger|"
                        r"scrollY|pageYOffset|scrollTop|['\"](?:wheel|scroll)['\"]")


def heroe_de(arbol: "Arbol") -> "Nodo | None":
    secs = secciones_de(arbol.raiz)
    return next((s for s in secs if any(n.tag == "h1" for n in s.sub())), secs[0] if secs else None)


def _idents(nodos) -> tuple[set[str], set[str]]:
    ids, clases = set(), set()
    for n in nodos:
        if n.attrs.get("id"):
            ids.add(n.attrs["id"])
        clases.update(n.clases())
    return ids, clases


def cabecera_estandar(arbol: "Arbol", heroe: "Nodo | None") -> bool:
    """Cabecera de plantilla: <header> (o nav/clase cabecera) fuera de la portada, con 3+ enlaces y un botón o enlace con pinta de CTA."""
    dentro = {id(x) for x in heroe.sub()} if heroe is not None else set()
    for n in arbol.raiz.sub():
        if id(n) in dentro:
            continue
        ident = " ".join(n.clases() + [n.attrs.get("id", "")])
        if n.tag == "header" or n.attrs.get("role") == "banner" or re.search(r"cabecera|navbar|site-header|topbar", ident):
            enlaces = [x for x in n.sub() if x.tag in ("a", "button")]
            cta = [x for x in enlaces if re.search(r"cta|btn|boton|button|reserv|primary|principal", " ".join(x.clases()))]
            if len(enlaces) >= 3 and cta:
                return True
    return False


def capas_de_escena(clases, css: str) -> bool:
    """Hermanos apilados uno encima de otro (`position: absolute`) dentro de una escena `sticky`: son los estados de un momento, no tarjetas."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return bool(re.search(r"position\s*:\s*(-webkit-)?sticky", css)) and any(
        re.search(rf"(?:^|[}},])\s*(?:[^{{}},]*\s)?\.{re.escape(c)}\s*(?:,[^{{}}]*)?\{{[^}}]*position\s*:\s*absolute", css) for c in clases)


def portada_interactiva(arbol: "Arbol", css: str, js: str) -> tuple[bool, list[str], bool]:
    """(es_interactiva, señales, cabecera_estandar). Interactiva = la PORTADA (primera sección, la del h1) tiene un <canvas>, o el JS
    apunta a un id o clase propios de la portada y escucha puntero o scroll, o su CSS usa animation-timeline de scroll. Un vídeo en
    bucle o una foto con una cabecera encima NO cuentan (06/12, prueba vinilos_premium)."""
    heroe = heroe_de(arbol)
    cab = cabecera_estandar(arbol, heroe)
    if heroe is None:
        return False, [], cab
    senales = []
    sub = list(heroe.sub())
    if any(n.tag == "canvas" for n in sub):
        senales.append("canvas en la portada")
    dentro = {id(x) for x in sub}
    ids_h, cl_h = _idents(sub)
    ids_f, cl_f = _idents(n for n in arbol.raiz.sub() if id(n) not in dentro)
    ids, clases = ids_h - ids_f, cl_h - cl_f            # solo los que son propios de la portada
    refs = []
    for i in ids:
        if re.search(r"getElementById\(\s*['\"]" + re.escape(i) + r"['\"]|['\"`][^'\"`\n]*#" + re.escape(i) + r"(?![\w-])", js):
            refs.append("#" + i)
    for c in clases:
        if re.search(r"['\"`][^'\"`\n]*\." + re.escape(c) + r"(?![\w-])|getElementsByClassName\(\s*['\"]" + re.escape(c) + r"['\"]", js):
            refs.append("." + c)
    if refs and RE_ESCUCHA.search(js):
        senales.append(f"JS que escucha puntero o scroll y apunta a la portada ({', '.join(sorted(refs)[:3])})")
    sin_coment = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for sel, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", sin_coment):
        if re.search(r"animation-timeline\s*:\s*(?:scroll|view)", cuerpo) and any(
                re.search(r"[.#]" + re.escape(x) + r"(?![\w-])", sel) for x in ids | clases):
            senales.append("animación ligada al scroll (animation-timeline) en la portada")
            break
    return bool(senales), senales, cab


def texto_portada_estatica(cab: bool) -> str:
    return ("OBLIGATORIO (nivel premium): la portada es estática" + (" con cabecera de plantilla (logo, menú y botón de color)" if cab else "")
            + ": no tiene canvas, ni JS que escuche puntero o scroll apuntando a ella, ni animación ligada al scroll. "
            "En premium la primera impresión ya es interactiva")


def control_medios_color(carpeta: Path, d: Path, nivel: str) -> tuple[list[tuple[str, str]], list[str], list[str]]:
    """Minimos de imagenes y videos de Flow por nivel + COLOR MEDIDO (paleta_imagenes.py): declarada frente a imagenes y marca, y colores
    de la web que no salen de ellas. Escribe diseno\\color_informe.md. Devuelve (fallos [(msg, arreglo)], avisos, oks)."""
    f, avisos, oks = [], [], []
    medios = PI.localizar_medios(carpeta)
    es_app = EP.soporte_de(carpeta) != "web"
    min_i, min_v = (EP.MIN_IMAGENES_APP[nivel], 0) if es_app else (MIN_IMAGENES[nivel], MIN_VIDEOS[nivel])
    if medios is None and not min_i:
        pass
    elif medios is None:
        f.append((f"Nivel {nivel}: no hay carpeta de medios con imágenes (public\\media, media...)",
                  f"Genera en Flow al menos {min_i} imágenes (6 puntos cada una) y guárdalas en public\\media (o media\\ si es una web estática)"))
    else:
        cuenta = PI.contar_medios(medios)
        if cuenta["imagenes"] < min_i:
            f.append((f"Nivel {nivel}: hay {cuenta['imagenes']} imágenes de Flow en {medios} y el mínimo es {min_i} (no cuentan posters, logos ni iconos)",
                      f"Genera {min_i - cuenta['imagenes']} más en Flow (lista_planos.md, 6 puntos cada una) o rebaja el nivel con el usuario (`Nivel:` de idea.md)"))
        else:
            oks.append(f"Imágenes de Flow: {cuenta['imagenes']} (mínimo del nivel {nivel}: {min_i})")
        if cuenta["videos"] < min_v:
            f.append((f"Nivel {nivel}: hay {cuenta['videos']} vídeos en {medios} y el mínimo es {min_v}",
                      f"Genera {min_v - cuenta['videos']} más en Flow con Veo Fast (20 puntos; Quality NUNCA sin preguntar al usuario) o rebaja el nivel con el usuario"))
        elif min_v:
            oks.append(f"Vídeos: {cuenta['videos']} (mínimo del nivel {nivel}: {min_v})")
    texto_dir = (d / "direccion_arte.md").read_text(encoding=ENC, errors="replace") if (d / "direccion_arte.md").is_file() else ""
    sec = seccion_color(texto_dir) if texto_dir else None
    pre, _ = parsear(texto_dir, {"fondo", "texto", "acento"}) if texto_dir else ({}, [])
    roles = {}
    for k, e in (("fondo", "Fondo"), ("texto", "Texto"), ("acento", "Acento")):
        for h in hexes(pre.get(k, "")):
            roles[h] = e
    decl = [(c["hex"], roles.get(c["hex"]) or c["papel"][:18]) for c in (sec or {}).get("colores", [])]
    if not decl:
        f.append(("direccion_arte.md no tiene la sección `## Color` con la paleta declarada, no se puede comparar con las imágenes",
                  "Añade `## Color` con `- #HEX | Sale de: ... | Papel: ... | Por qué: ...` por color"))
    if es_app:  # rojo de error, verde de hecho...: en una app son señales, no salen de fotos. Fondo, texto y acento se miden siempre
        exc = (sec or {}).get("excepciones") or {}
        decl = [(h, r) for h, r in decl if h not in exc or h in roles]
    r = PI.auditar([medios] if medios else [], decl, PI.localizar_web(carpeta), EP.paleta_cliente(carpeta), (sec or {}).get("excepciones"))
    if es_app and medios is None:
        r["fallos"] = [(m, "Añádelo a marca\\identidad.json si es de la marca o, si es una señal (error, aviso, hecho), decláralo en `## Color` con "
                           "`Excepciones: #HEX = para qué sirve`") for m, _ in r["fallos"] if not m.startswith("No hay imágenes")]
    f += [x for x in r["fallos"] if not (medios is None and x[0].startswith("No hay imágenes"))]
    avisos += r["avisos"]
    try:
        (d / "color_informe.md").write_text(r["informe"], encoding="utf-8")
    except OSError:
        pass
    if decl and not r["fallos"]:
        oks.append(f"Color medido: {len(decl)} colores declarados casan con las imágenes o la marca y los {len(r['web'])} de la web tienen origen")
    return f, avisos, oks


def anotar_estructura(carpeta: Path) -> None:
    try:
        html = (Path(carpeta) / "index.html").read_text(encoding=ENC, errors="replace")
        ids = re.findall(r"<(?:section|header|footer)[^>]*\bid=[\"']([^\"']+)", html)[:14]
        r = cargar_registro()
        for w in r["webs"]:
            if w.get("proyecto") == EP.nombre_proyecto(carpeta) and ids:
                w["estructura"] = ids
                dir_arte = Path(carpeta) / "diseno" / "direccion_arte.md"
                w["forma"] = EP.forma_relato(dir_arte.read_text(encoding=ENC, errors="replace")) if dir_arte.is_file() else ""
        guardar_registro(r)
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------------------------------------ analisis estatico de la web
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "param"}


class Nodo:
    def __init__(self, tag, attrs, padre):
        self.tag, self.attrs, self.padre, self.hijos, self.texto = tag, dict(attrs), padre, [], []

    def clases(self) -> list[str]:
        return (self.attrs.get("class") or "").lower().split()

    def sub(self):
        yield self
        for h in self.hijos:
            yield from h.sub()

    def texto_total(self) -> str:
        return " ".join(self.texto + [h.texto_total() for h in self.hijos])


class Arbol(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.raiz = Nodo("root", [], None)
        self.cur = self.raiz
        self.fragmentos: list[tuple[str, Nodo]] = []  # (cada nodo de texto, su elemento)

    def handle_starttag(self, tag, attrs):
        n = Nodo(tag, attrs, self.cur)
        self.cur.hijos.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.hijos.append(Nodo(tag, attrs, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.padre
        if n is not None and n.padre is not None:
            self.cur = n.padre

    def handle_data(self, data):
        if self.cur.tag not in ("script", "style"):
            self.cur.texto.append(data)
            if data.strip():
                self.fragmentos.append((data, self.cur))


REVEAL = re.compile(r"fade|reveal|aos|appear|anim-in|slide-in|rise-in|in-view|inview|enter-anim|animate-in")
TITULARES = ("h1", "h2", "h3", "h4", "h5", "h6", "button", "a", "summary")


def en_titular_o_cta(n: Nodo) -> bool:
    while n is not None:
        if n.tag in TITULARES or n.attrs.get("role") == "button":
            return True
        n = n.padre
    return False


def prohibidas_en_web(arbol: Arbol) -> list[str]:
    """Frases prohibidas en el texto visible. Los imperativos («descubre») solo cuentan si abren frase o van en un titular/CTA."""
    todo = normal(arbol.raiz.texto_total())
    malas = []
    for fr in frases_prohibidas():
        if fr in IMPERATIVOS:
            if any(abre_frase(fr, normal(t)) or (en_titular_o_cta(n) and re.search(r"(?<![a-z])" + re.escape(fr) + r"(?![a-z])", normal(t)))
                   for t, n in arbol.fragmentos):
                malas.append(fr)
        elif fr in todo:
            malas.append(fr)
    return malas


def tiene_reveal(n: Nodo) -> bool:
    for x in n.sub():
        if any(REVEAL.search(c) for c in x.clases()) or any(k.startswith(("data-aos", "data-reveal", "data-animate", "data-fade")) for k in x.attrs):
            return True
    return False


def secciones_de(arbol: Nodo) -> list[Nodo]:
    res = []

    def rec(n, dentro):
        if n.tag == "section" and not dentro:
            res.append(n)
            dentro = True
        for h in n.hijos:
            rec(h, dentro)
    rec(arbol, False)
    if len(res) < 2:
        cont = [n for n in arbol.sub() if n.tag in ("main", "body")]
        if cont:
            res = [h for h in cont[-1].hijos if h.tag in ("div", "section", "article", "header", "footer") and h.hijos]
    return res


def familia_primera(v: str) -> str:
    return fam(v.split(",")[0].strip().strip("\"'")) if v else ""


def resolver_vars(valor: str, vars_: dict) -> str:
    for _ in range(3):
        valor = re.sub(r"var\(\s*(--[\w-]+)\s*(?:,[^)]*)?\)", lambda m: vars_.get(m[1], ""), valor)
    return valor


def analizar(carpeta: Path, concepto: dict | None, nivel: str | None = None) -> tuple[list[str], list[str]]:
    """Devuelve (fallos, comprobaciones_ok) por codigo: PROHIBIDOS y OBLIGATORIO (el momento de firma solo es obligatorio en top y premium)."""
    nivel = nivel or nivel_de(carpeta)
    idx = Path(carpeta) / "index.html"
    r = leer_recursos_web(carpeta, idx)
    html, css, js = r["html"], r["css"], r["js"]
    arbol = Arbol()
    arbol.feed(html)
    fallos, oks = [], []
    # --- misma animacion de entrada en mas del 60 % de las secciones
    secs = secciones_de(arbol.raiz)
    n_rev = sum(tiene_reveal(s) for s in secs)
    global_rev = bool(re.search(r"querySelectorAll\(\s*['\"](?:section|main\s*>\s*\*|\.section)", js) and re.search(r"IntersectionObserver|ScrollTrigger", js)
                      and re.search(r"opacity\s*:\s*0", css + js))
    if len(secs) >= 3 and (n_rev / len(secs) > 0.6 or global_rev):
        fallos.append(f"Misma animación de entrada (fade-up/reveal) en {n_rev if not global_rev else len(secs)} de {len(secs)} secciones (máximo 60 %)")
    else:
        oks.append(f"Animación de entrada: {n_rev} de {len(secs)} secciones")
    # (el parallax ya no se detecta con regex: se MIDE en el navegador dentro de `capturar_paginas`)
    # --- 22/12: el tic de IA de la palabra suelta en cursiva en cada titular
    n_cur, n_tit = EP.cursivas_de_adorno(arbol.raiz)
    if n_cur > (1 if nivel == "premium" else 0):   # el premium sereno admite una, y solo una
        fallos.append(f"Una palabra en cursiva de adorno en {n_cur} de {n_tit} titulares: es un tic de web hecha con IA. Quítala y da peso "
                      "a esa palabra con el tamaño, el corte de línea o la composición")
    # --- 3+ tarjetas hermanas justo tras el hero
    hero = next((s for s in secs if any(n.tag == "h1" for n in s.sub())), secs[0] if secs else None)
    if hero is not None and hero in secs and secs.index(hero) + 1 < len(secs):
        sig = secs[secs.index(hero) + 1]
        malo = None
        for p in sig.sub():
            firmas: dict = {}
            for h in p.hijos:
                if len([x for x in h.hijos if x.tag not in ("br",)]) >= 2:
                    k = (h.tag, tuple(h.clases()), tuple(x.tag for x in h.hijos))
                    firmas[k] = firmas.get(k, 0) + 1
            firmas = {k: v for k, v in firmas.items() if not capas_de_escena(k[1], css)}
            if firmas and max(firmas.values()) >= 3:
                malo = max(firmas.values())
                break
        if malo:
            fallos.append(f"{malo} tarjetas hermanas con la misma estructura justo tras el hero")
        else:
            oks.append("Sin 3 tarjetas gemelas tras el hero")
    # --- gradientes morado/violeta o aurora
    fuentes_css = css + "\n" + "\n".join(re.findall(r"style=[\"']([^\"']*)", html))
    morado = aurora = False
    for g in re.findall(r"(?:linear|radial|conic)-gradient\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)", fuentes_css, re.I):
        cols = [hex_rgb(h) for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", g)] + [css_rgb(x) for x in re.findall(r"rgba?\([^)]*\)", g)]
        for c in cols:
            if c:
                h_, l_, s_ = hls(c)
                if 250 <= h_ <= 335 and s_ > 0.25 and 0.12 < l_ < 0.88:
                    morado = True
        if re.search(r"purple|violet|indigo|fuchsia|magenta", g, re.I):
            morado = True
    if re.search(r"aurora", fuentes_css + html, re.I):
        aurora = True
    if morado or aurora:
        fallos.append("Gradiente " + ("morado/violeta" if morado else "") + (" y " if morado and aurora else "") + ("aurora" if aurora else ""))
    else:
        oks.append("Sin gradientes morado/violeta ni aurora")
    # --- display cliche
    vars_ = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+)", css))
    cliches = set()
    quitado = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    extra_ref_c = (concepto or {}).get("tipografia por referencia", "")
    for sel, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", quitado):
        if re.search(r"\bh1\b|\bh2\b|display|titulo|title|headline|hero", sel, re.I):
            for ff in re.findall(r"font-family\s*:\s*([^;]+)", cuerpo):
                p = familia_primera(resolver_vars(ff, vars_))
                if p in CLICHES and not tipografia_justificada(p, carpeta, extra_ref_c):
                    cliches.add(p)
    if concepto and fam(concepto.get("display", "")) in CLICHES:
        disp_c = fam(concepto["display"])
        if not tipografia_justificada(disp_c, carpeta, extra_ref_c):
            cliches.add(disp_c)
    if nivel == "premium":
        for sel, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", quitado):
            if re.search(r"\bh1\b|\bh2\b|display|titulo|title|headline|hero", sel, re.I):
                for ff in re.findall(r"font-family\s*:\s*([^;]+)", cuerpo):
                    p = familia_primera(resolver_vars(ff, vars_))
                    if p in CLICHES_PREMIUM:
                        cliches.add(p + " (estrecha en mayúsculas, cliché en premium)")
        if concepto and fam(concepto.get("display", "")) in CLICHES_PREMIUM:
            cliches.add(fam(concepto["display"]) + " (estrecha en mayúsculas, cliché en premium)")
    if cliches:
        fallos.append(
            f"Display en la lista cliché: {', '.join(sorted(cliches))} "
            "(para usarla, escribe `Tipografía por referencia: <id de ficha>` en direccion_arte.md con una ficha de "
            "almacen\\biblioteca_web\\fichas\\ que lleve esa familia; Inter, Poppins, Montserrat, Roboto, Open Sans y Lato siguen prohibidas)"
        )
    else:
        oks.append("Display fuera de la lista cliché")
    # --- frases genericas
    visible = arbol.raiz.texto_total()
    malas = prohibidas_en_web(arbol)
    if malas:
        fallos.append("Frases genéricas en el texto: " + ", ".join(f"«{m}»" for m in malas[:6]))
    else:
        oks.append("Sin frases genéricas")
    # --- cifras o testimonios con pinta de inventados
    sospechas = []
    for s in arbol.raiz.sub():
        ident = " ".join(s.clases() + [s.attrs.get("id", "")]).lower()
        if s.tag in ("section", "div", "aside") and re.search(r"resena|reseña|testimon|opini|review|clientes-dicen|valoraci", normal(ident)):
            t = s.texto_total()
            nombre = re.search(r"[—–-]\s*[A-ZÁÉÍÓÚ][a-záéíóúñ]+(?:\s[A-ZÁÉÍÓÚ]\.?[a-záéíóúñ]*)+", t)
            comillas = re.search(r"[“\"«][^”\"»]{20,}[”\"»]", t)
            cite = any(x.tag in ("cite", "blockquote") for x in s.sub())
            if (comillas and nombre) or cite:
                sospechas.append("testimonio con comillas y nombre en la sección de reseñas")
                break
    cif = re.search(r"\b\d{1,3}(?:[.,]\d{3})*\+?\s*(?:clientes|clientas|pedidos|reseñas|resenas|usuarios|valoraciones|cafés|cafes)\b", visible, re.I) \
        or re.search(r"\b9\d(?:[.,]\d)?\s*%\s*(?:de\s+)?(?:satisf|clientes|recomi)", visible, re.I) or re.search(r"\b[45][.,]\d\s*(?:★|/\s*5)", visible)
    if cif:
        sospechas.append(f"cifra de aspecto inventado «{cif.group(0).strip()}»")
    if sospechas:
        fallos.append("Cifras o testimonios con pinta de inventados: " + "; ".join(sospechas))
    else:
        oks.append("Sin cifras ni testimonios sospechosos")
    # --- OBLIGATORIO
    firma = detectar_firma(html, js)
    if firma:
        oks.append("Hay momento de firma (video, canvas, WebGL o secuencia)")
    elif nivel in NIVELES_CON_FIRMA:
        fallos.append(f"OBLIGATORIO (nivel {nivel}): no hay <video>, <canvas> ni script de WebGL/secuencia (falta el momento de firma)")
    else:
        oks.append(f"Sin momento de firma (no es obligatorio en el nivel {nivel})")
    if nivel == "premium":
        ok_p, senales, cab = portada_interactiva(arbol, css, js)
        if ok_p:
            oks.append("Portada interactiva (premium): " + "; ".join(senales) + ("; ojo: lleva cabecera de plantilla" if cab else ""))
        else:
            fallos.append(texto_portada_estatica(cab))
    if "prefers-reduced-motion" in css + js + html:
        oks.append("Hay prefers-reduced-motion")
    else:
        fallos.append("OBLIGATORIO: no hay prefers-reduced-motion en CSS ni JS")
    return fallos, oks


# ------------------------------------------------------------------------------------------------ captura en navegador
def servir(carpeta: Path):
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class Q(SimpleHTTPRequestHandler):
        def log_message(self, *a):  # silencio
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Q, directory=str(carpeta)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def hoja_contactos(imgs, ruta: Path) -> None:
    from PIL import Image
    alto = 420
    mini = []
    for im in imgs:
        w = max(1, int(im.width * alto / im.height))
        mini.append(im.resize((w, alto)))
    cols = 4
    filas = [mini[i:i + cols] for i in range(0, len(mini), cols)]
    ancho = max(sum(m.width + 8 for m in fila) + 8 for fila in filas)
    hoja = Image.new("RGB", (ancho, len(filas) * (alto + 8) + 8), (28, 28, 28))
    for j, fila in enumerate(filas):
        x = 8
        for m in fila:
            hoja.paste(m, (x, 8 + j * (alto + 8)))
            x += m.width + 8
    ruta.parent.mkdir(parents=True, exist_ok=True)
    hoja.save(ruta)


JS_MEDIR = r"""() => {
  const vw = innerWidth, vh = innerHeight;
  const T = s => (s || '').replace(/\s+/g, ' ').trim();
  const alfa = c => { if (!c || c === 'transparent') return 0; const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return 1;
    const p = m[1].split(/[\s,\/]+/).filter(Boolean); if (p.length < 4) return 1; const a = p[3]; return a.endsWith('%') ? parseFloat(a) / 100 : parseFloat(a); };
  const opac = el => { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; };
  const recorta = (r, el) => {
    let x1 = Math.max(r.left, 0), y1 = Math.max(r.top, 0), x2 = Math.min(r.right, vw), y2 = Math.min(r.bottom, vh);
    for (let a = el.parentElement; a && a !== document.body && a !== document.documentElement; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') { const b = a.getBoundingClientRect();
        x1 = Math.max(x1, b.left); y1 = Math.max(y1, b.top); x2 = Math.min(x2, b.right); y2 = Math.min(y2, b.bottom); }
    }
    return (x2 - x1 > 1 && y2 - y1 > 1) ? {l: x1, t: y1, r: x2, b: y2} : null;
  };
  // contenedor fijo/sticky con fondo opaco (cubre lo que pasa por debajo; con fondo transparente NO cubre)
  const cubre = el => {
    let fijo = null;
    for (let e = el; e && e !== document.body; e = e.parentElement) { const p = getComputedStyle(e).position; if (p === 'fixed' || p === 'sticky') { fijo = e; break; } }
    if (!fijo || fijo.getBoundingClientRect().height > 0.4 * vh) return null;   // solo cabeceras/barras; una escena fijada a pantalla completa no cuenta
    for (let e = el; e; e = e.parentElement) { if (alfa(getComputedStyle(e).backgroundColor) >= 0.85) return fijo; if (e === fijo) break; }
    return null;
  };
  const NO = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEXTAREA', 'OPTION', 'TITLE']);
  const porEl = new Map();
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = tw.nextNode());) {
    if (!n.nodeValue.trim()) continue;
    const el = n.parentElement; if (!el || NO.has(el.tagName) || el.closest('svg')) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    const rs = [...rg.getClientRects()].filter(r => r.width > 1 && r.height > 1);
    if (!rs.length) continue;
    let it = porEl.get(el); if (!it) { it = {el, text: '', rects: []}; porEl.set(el, it); }
    it.text += ' ' + n.nodeValue; it.rects.push(...rs);
  }
  const textos = [];
  for (const it of porEl.values()) {
    const s = getComputedStyle(it.el);
    if (s.visibility === 'hidden' || s.display === 'none') continue;
    const o = opac(it.el); if (o < 0.05) continue;
    const sinRelleno = alfa(s.color) < 0.05 || alfa(s.webkitTextFillColor) < 0.05;
    if (sinRelleno && !(parseFloat(s.webkitTextStrokeWidth) > 0)) continue;
    const rects = it.rects.map(r => recorta(r, it.el)).filter(Boolean);
    if (!rects.length) continue;
    textos.push({el: it.el, text: T(it.text), rects, fs: parseFloat(s.fontSize) || 0, op: o, aria: !!it.el.closest('[aria-hidden="true"]'), cubre: cubre(it.el), hueco: sinRelleno});
  }
  // un texto cuenta como visible si en algun punto de su caja no lo tapa un elemento opaco ajeno (video, imagen, fondo) ni lo recorta un clip-path
  const rel = (a, b) => a === b || a.contains(b) || b.contains(a);
  const opaco = e => { const s = getComputedStyle(e);
    if (opac(e) < 0.85) return false;
    return /^(IMG|VIDEO|CANVAS|PICTURE|IFRAME)$/.test(e.tagName) || alfa(s.backgroundColor) >= 0.85 || /url\(/.test(s.backgroundImage || ''); };
  const visible = x => {
    const sinEventos = getComputedStyle(x.el).pointerEvents === 'none';
    const pts = [];
    for (const r of x.rects.slice(0, 3)) for (const f of [0.25, 0.5, 0.75]) pts.push([r.l + (r.r - r.l) * f, (r.t + r.b) / 2]);
    for (const [px, py] of pts) {
      const st = document.elementsFromPoint(px, py);
      const i = st.findIndex(e => x.el === e || x.el.contains(e));
      if (i < 0) { if (sinEventos) return true; continue; }
      if (!st.slice(0, i).some(e => !rel(e, x.el) && opaco(e))) return true;
    }
    return false;
  };
  for (const x of textos) x.vis = visible(x);
  // --- textos montados: cajas de texto visibles que se pisan y no son ancestro/descendiente
  const FLUJO = 'h1,h2,h3,h4,h5,h6,p,a,button,li,label,blockquote,figcaption,dt,dd,td,th';
  const montados = [];
  const el_ = textos.filter(x => x.vis && !x.aria && x.op >= 0.35 && x.fs < 120 && !x.hueco);
  for (let i = 0; i < el_.length && montados.length < 12; i++) for (let j = i + 1; j < el_.length; j++) {
    const A = el_[i], B = el_[j];
    if (A.el.contains(B.el) || B.el.contains(A.el)) continue;
    const fa = A.el.closest(FLUJO), fb = B.el.closest(FLUJO); if (fa && fa === fb) continue;   // lineas de un mismo parrafo/titular
    const blq = e => { while (e && e.parentElement && getComputedStyle(e).display.startsWith('inline')) e = e.parentElement; return e; };
    if (blq(A.el) === blq(B.el)) continue;   // 12/12: enlaces/spans en linea dentro del mismo titular (falso positivo: «bodas» vs «mesas privadas»)
    if ((A.cubre || B.cubre) && A.cubre !== B.cubre) continue;                                  // cabecera opaca: tapa lo de debajo
    let hit = false;
    for (const ra of A.rects) { for (const rb of B.rects) {
      const ix = Math.min(ra.r, rb.r) - Math.max(ra.l, rb.l), iy = Math.min(ra.b, rb.b) - Math.max(ra.t, rb.t);
      if (ix > 6 && iy > 3 && iy > 0.4 * Math.min(ra.b - ra.t, rb.b - rb.t)) { hit = true; break; }
    } if (hit) break; }
    if (hit) montados.push({a: A.text.slice(0, 40), b: B.text.slice(0, 40)});
  }
  // --- posibles tapadores: canvas/WebGL y video (cualquier posicion) e imagenes absolutas/fijas que se solapan con un titular o parrafo y estan POR ENCIMA.
  //     Aqui solo se detecta el solape y el orden de apilado; que el canvas sea opaco en esa zona lo mide Python con pixeles (medir_tapados).
  const tapadores = [];
  const TIT = 'h1,h2,h3,h4,h5,h6,p';
  const cands = [...document.querySelectorAll('canvas,video,img,picture')].filter(c => {
    const s = getComputedStyle(c);
    if (s.visibility === 'hidden' || s.display === 'none' || opac(c) < 0.85) return false;
    if (/^(IMG|PICTURE)$/.test(c.tagName) && !/^(absolute|fixed)$/.test(s.position)) return false;
    return true;
  });
  const tit = textos.filter(x => !x.aria && x.op >= 0.35 && !x.hueco && x.el.closest(TIT) && x.text.length > 2);
  const pares = [];
  tit.forEach(x => cands.forEach((c, ci) => {
    if (c.contains(x.el) || x.el.contains(c)) return;
    const rc = recorta(c.getBoundingClientRect(), c); if (!rc) return;
    for (const r of x.rects) {
      const l = Math.max(r.l, rc.l), t = Math.max(r.t, rc.t), rr = Math.min(r.r, rc.r), b = Math.min(r.b, rc.b);
      if (rr - l > 6 && b - t > 6) { pares.push({x, c, ci, l, t, r: rr, b}); return; }
    }
  }));
  if (pares.length) {
    // elementsFromPoint ignora pointer-events:none: se activa un momento en los implicados y se restaura
    const ev = new Map();
    for (const p of pares) for (const e of [p.x.el, p.c]) if (!ev.has(e)) { ev.set(e, e.style.pointerEvents); e.style.pointerEvents = 'auto'; }
    for (const p of pares) {
      if (tapadores.length >= 12) break;
      const px = (p.l + p.r) / 2, py = (p.t + p.b) / 2;
      const st = document.elementsFromPoint(px, py);
      const ic = st.indexOf(p.c), it = st.findIndex(e => p.x.el === e || p.x.el.contains(e));
      if (ic < 0 || (it >= 0 && it < ic)) continue;      // el canvas no esta ahi o el texto esta por encima
      p.c.setAttribute('data-nova-tap', String(p.ci));
      tapadores.push({a: p.x.text.slice(0, 40), tag: p.c.tagName.toLowerCase(), ci: p.ci, l: p.l, t: p.t, r: p.r, b: p.b});
    }
    for (const [e, v] of ev) e.style.pointerEvents = v;
  }
  // --- hueco vacio: franja horizontal del viewport sin texto, imagen, video ni canvas (un fondo liso no cuenta)
  const cajas = [];
  // contenido real: se excluye la palabra gigante decorativa (aria-hidden >= 120 px) y el texto solo con trazo
  for (const x of textos) if (x.op >= 0.05 && x.vis && !x.hueco && !(x.aria && x.fs >= 120)) for (const r of x.rects) cajas.push([r.t, r.b]);
  for (const el of document.querySelectorAll('*')) {
    if (el === document.body || el === document.documentElement) continue;
    const esMedia = el.matches('img,video,canvas,svg,picture,iframe,object,embed');
    if (!esMedia && !(el.closest('svg') === null)) continue;
    const s = getComputedStyle(el);
    if (s.visibility === 'hidden' || s.display === 'none') continue;
    const bg = s.backgroundImage && /url\(/.test(s.backgroundImage);
    if (!esMedia && !bg) continue;
    if (esMedia && el.tagName.toLowerCase() !== 'svg' && el.closest('svg')) continue;
    const r0 = el.getBoundingClientRect(); if (r0.width < 40 || r0.height < 40) continue;
    if (opac(el) < 0.3 || el.closest('[aria-hidden="true"]')) continue;                     // grano, luces y adornos aria-hidden no son contenido
    if (s.position === 'fixed' && s.pointerEvents === 'none') continue;                    // capas superpuestas sin contenido propio
    const r = recorta(r0, el); if (r) cajas.push([r.t, r.b]);
  }
  cajas.sort((a, b) => a[0] - b[0]);
  let cur = 0, maxGap = 0;
  for (const [t, b] of cajas) { if (t > cur) maxGap = Math.max(maxGap, t - cur); cur = Math.max(cur, b); }
  maxGap = Math.max(maxGap, vh - cur);
  const pie = document.querySelector('footer, [role=contentinfo]');
  const pr = pie ? pie.getBoundingClientRect() : null;
  return {montados, tapadores, hueco: maxGap / vh, pie: !!(pr && pr.top < vh && pr.bottom > 0)};
}"""

JS_IMGS = r"""() => [...document.images].map((im, i) => {
  const r = im.getBoundingClientRect(), s = getComputedStyle(im);
  let fijo = false;
  for (let e = im; e && e !== document.documentElement; e = e.parentElement) if (['fixed', 'sticky'].includes(getComputedStyle(e).position)) { fijo = true; break; }  // 07/12: sticky = escena fijada, no parallax
  return {i, top: r.top, y: window.scrollY, fijo,
          vis: r.width >= 40 && r.height >= 40 && r.bottom > 0 && r.top < innerHeight && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity) > 0.05};
})"""


ESPERA_FACTOR = float(os.environ.get("NOVA_DISENO_ESPERA", "1"))   # 12/12: los tests lo bajan (0.2) para que la suite no tarde minutos


def espera(ms: int) -> int:
    """Pausa de captura en ms, escalada por NOVA_DISENO_ESPERA (1 = normal; los tests usan menos)."""
    return max(10, int(ms * ESPERA_FACTOR))


def medir_parallax(pag, total: int, h: int):
    """Mide el parallax de verdad: en varias posiciones de scroll compara cuanto se desplaza cada <img> visible con lo que se ha scrolleado.
    Devuelve (imagenes con parallax, imagenes medidas) o None si la pagina no da para medir."""
    maximo = total - h
    if maximo < 200:
        return None
    medidas, con_par = set(), set()
    for fr in (0.15, 0.35, 0.55, 0.8):
        y0 = int(maximo * fr)
        pag.evaluate(f"window.scrollTo(0,{y0})")
        pag.wait_for_timeout(espera(400))
        a = pag.evaluate(JS_IMGS)
        pag.evaluate(f"window.scrollTo(0,{y0 + 240})")
        pag.wait_for_timeout(espera(500))
        b = pag.evaluate(JS_IMGS)
        if len(a) != len(b):
            continue
        for x, y in zip(a, b, strict=True):
            sc = y["y"] - x["y"]
            if not (x["vis"] and y["vis"]) or x["fijo"] or sc < 100:
                continue
            medidas.add(x["i"])
            if abs((x["top"] - y["top"]) - sc) > PARALLAX_PX:
                con_par.add(x["i"])
    return (len(con_par), len(medidas)) if medidas else None


TAPA_DIF = 24       # diferencia de canal (0-255) para decir que un pixel cambia al quitar el canvas
TAPA_FRAC = 0.4     # fraccion de pixeles de la interseccion que deben cambiar para decir que el canvas es opaco ahi


def fraccion_distinta(a, b) -> float:
    """Fraccion de pixeles que difieren (mas de TAPA_DIF en algun canal) entre dos imagenes PIL del mismo tamano."""
    from PIL import Image, ImageChops
    a, b = a.convert("RGB"), b.convert("RGB")
    if a.size != b.size or not a.size[0] or not a.size[1]:
        return 0.0
    dif = ImageChops.difference(a, b)
    mx = ImageChops.lighter(ImageChops.lighter(*dif.split()[:2]), dif.split()[2])
    hist = mx.histogram()
    return sum(hist[TAPA_DIF + 1:]) / float(a.size[0] * a.size[1])


def medir_tapados(pag, candidatos: list[dict]) -> list[dict]:
    """Para cada canvas/video/imagen que esta POR ENCIMA de un titular o parrafo, muestrea los pixeles de la captura dentro de la interseccion con el
    elemento visible y oculto: si difieren, el elemento es opaco ahi y el texto queda tapado. Devuelve los candidatos confirmados."""
    from io import BytesIO

    from PIL import Image
    vistos, tapados = set(), []
    for c in candidatos:
        k = (c["a"], c["ci"])
        if k in vistos:
            continue
        vistos.add(k)
        clip = {"x": int(c["l"]), "y": int(c["t"]), "width": max(1, int(c["r"] - c["l"])), "height": max(1, int(c["b"] - c["t"]))}
        try:
            con = Image.open(BytesIO(pag.screenshot(clip=clip)))
            pag.evaluate("i => { const e = document.querySelector('[data-nova-tap=\"' + i + '\"]'); if (e) { e.dataset.novaVis = e.style.visibility; e.style.visibility = 'hidden'; } }", c["ci"])
            try:
                pag.wait_for_timeout(espera(80))
                sin = Image.open(BytesIO(pag.screenshot(clip=clip)))
            finally:
                pag.evaluate("i => { const e = document.querySelector('[data-nova-tap=\"' + i + '\"]'); if (e) { e.style.visibility = e.dataset.novaVis || ''; } }", c["ci"])
        except Exception:  # noqa: BLE001
            continue
        fr = fraccion_distinta(con, sin)
        if fr >= TAPA_FRAC:
            tapados.append(dict(c, frac=round(fr, 2)))
    return tapados


def posiciones(total: int, h: int, puntos: list[float] | None) -> list[int]:
    if total <= h:
        return [0]
    if puntos:
        return [round(p / 100 * (total - h)) for p in puntos]
    return [round(i * (total - h) / (TRAMOS - 1)) for i in range(TRAMOS)]


def capturar_paginas(carpeta: Path, salida: Path, base_url: str, puntos: list[float] | None = None, nivel: str = "normal") -> dict:
    """Recorre la web a 1440/800/390: hojas de contactos, scroll horizontal, errores de consola y, en cada tramo, textos montados y huecos vacios.
    Ademas mide el parallax (solo a 1440)."""
    from io import BytesIO

    from PIL import Image
    from playwright.sync_api import sync_playwright
    res = {"anchos": {}, "errores": [], "scroll_x": [], "montados": [], "tapados": [], "cookies": None, "huecos": [], "gaps": [], "parallax": None,
           "fijos": [], "pegados": [], "portada": None, "foto": None, "vida": None, "esqueleto": []}
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        for ia, (w, h) in enumerate(ANCHOS):
            pag = nav.new_page(viewport={"width": w, "height": h})
            errs: list[str] = []

            def on_console(m, errs=errs):
                loc = (m.location or {}).get("url", "")
                if m.type == "error" and "favicon" not in loc and "fonts.g" not in loc:
                    errs.append(m.text[:160])
            pag.on("console", on_console)
            pag.on("pageerror", lambda e, errs=errs: errs.append(str(e)[:160]))
            pag.goto(base_url + "/index.html", wait_until="load", timeout=60000)
            pag.wait_for_timeout(espera(700))
            ck = cerrar_cookies(pag, aceptar=False)   # rechaza las cookies para que el aviso no tape contenido
            if ck and not res["cookies"]:
                res["cookies"] = ck
            total = pag.evaluate("document.documentElement.scrollHeight")
            y, paso, it = 0, int(h * 0.4), 0
            while y < min(total, 60000):  # scroll poco a poco: saltan los ScrollTrigger
                y += paso
                pag.evaluate(f"window.scrollTo(0,{y})")
                pag.wait_for_timeout(espera(60))
                it += 1
                if it % 5 == 0:
                    total = pag.evaluate("document.documentElement.scrollHeight")
            total = pag.evaluate("document.documentElement.scrollHeight")
            if pag.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"):
                res["scroll_x"].append(w)
            pag.evaluate("window.scrollTo(0,0)")
            pag.wait_for_timeout(espera(1200))   # 12/12: las webs con inercia (portadas que se cortan) tardan en volver a su sitio
            if ia == 0:
                res["portada"] = pag.evaluate(EV.JS_PORTADA)
                res["foto"] = EV.medir_foto_portada(pag)
            pos = posiciones(total, h, puntos)
            tiros = []
            for k, p in enumerate(pos):
                pag.evaluate(f"window.scrollTo(0,{p})")
                pag.wait_for_timeout(espera(350))
                m = pag.evaluate(JS_MEDIR)
                for x in m["montados"]:
                    res["montados"].append({"w": w, "tramo": k + 1, "de": len(pos), "a": x["a"], "b": x["b"]})
                for x in medir_tapados(pag, m.get("tapadores", [])):
                    res["tapados"].append({"w": w, "tramo": k + 1, "de": len(pos), "a": x["a"], "tag": x["tag"], "frac": x["frac"]})
                res["gaps"].append((w, k + 1, round(m["hueco"], 2)))
                if m["hueco"] > HUECO_VH and not (k == len(pos) - 1 and m["pie"]):  # el ultimo tramo, si es el pie, no cuenta
                    res["huecos"].append({"w": w, "tramo": k + 1, "de": len(pos), "vh": round(m["hueco"], 2)})
                tiros.append(Image.open(BytesIO(pag.screenshot())).convert("RGB"))
            hoja_contactos(tiros, salida / f"hoja_{w}.png")
            res["anchos"][w] = len(tiros)
            if w != 800:
                m = EV.medir_fijos(pag, w, h, total, espera(45))
                res["fijos"] += m["fijos"]
                res["pegados"] += m["pegados"]
            if ia == 0:
                res["parallax"] = medir_parallax(pag, total, h)
                res["esqueleto"] = pag.evaluate(EV.JS_ESQUELETO)
                if nivel != "normal":
                    res["vida"] = EV.medir_vida(pag, h)
            res["errores"] += [f"{e} ({w}px)" for e in errs]
            pag.close()
        nav.close()
    res["errores"] = list(dict.fromkeys(res["errores"]))
    return res


def fallos_de_captura(cap: dict) -> tuple[list[str], list[str]]:
    """Convierte lo medido en el navegador en (fallos, oks): scroll horizontal, consola, textos montados, huecos vacios y parallax."""
    fallos, oks = [], []
    if cap["scroll_x"]:
        fallos.append(f"OBLIGATORIO: hay scroll horizontal en {', '.join(str(x) + 'px' for x in cap['scroll_x'])}")
    else:
        oks.append("Sin scroll horizontal (1440, 800 y 390)")
    if cap["errores"]:
        fallos.append("Errores de consola: " + " | ".join(cap["errores"][:5]))
    else:
        oks.append("Sin errores de consola")
    vistos = set()
    mont = []
    for x in cap.get("montados", []):
        k = frozenset((x["a"], x["b"]))
        if k not in vistos:
            vistos.add(k)
            mont.append(x)
    for x in mont[:8]:
        fallos.append(f"Textos montados a {x['w']}px (tramo {x['tramo']}/{x['de']}): «{x['a']}» se pisa con «{x['b']}»")
    if len(mont) > 8:
        fallos.append(f"... y {len(mont) - 8} pares de textos montados más")
    if not mont:
        oks.append("Sin textos montados en ningún tramo")
    tap, vt = [], set()
    for x in cap.get("tapados", []):
        if (x["a"], x["tag"]) not in vt:
            vt.add((x["a"], x["tag"]))
            tap.append(x)
    for x in tap[:8]:
        fallos.append(f"texto tapado por canvas a {x['w']}px (tramo {x['tramo']}/{x['de']}): «{x['a']}» queda bajo un <{x['tag']}> opaco ({x['frac']:.0%} de la zona cambia al quitarlo)")
    if len(tap) > 8:
        fallos.append(f"... y {len(tap) - 8} textos tapados por canvas más")
    if not tap:
        oks.append("Ningún canvas, vídeo ni imagen fija tapa un titular o párrafo")
    if cap.get("cookies"):
        oks.append(f"Aviso de cookies rechazado antes de capturar («{cap['cookies']}»)")
    for x in cap.get("huecos", [])[:8]:
        fallos.append(f"Hueco vacío a {x['w']}px (tramo {x['tramo']}/{x['de']}): {x['vh']:.2f} vh seguidos sin texto, imagen, vídeo ni canvas")
    if len(cap.get("huecos", [])) > 8:
        fallos.append(f"... y {len(cap['huecos']) - 8} huecos vacíos más")
    if not cap.get("huecos"):
        oks.append("Sin huecos vacíos en ningún tramo")
    ff, oo = EV.fallos_fijos(cap)
    fallos += ff
    oks += oo
    par = cap.get("parallax")
    if par and par[1] >= 2 and par[0] / par[1] > 0.5:
        fallos.append(f"Parallax medido en la mayoría de las imágenes ({par[0]} de {par[1]} se desplazan distinto al scroll, más de {PARALLAX_PX} px)")
    else:
        oks.append(f"Parallax medido: {par[0]} de {par[1]} imágenes" if par else "Parallax: sin imágenes que medir")
    return fallos, oks


# ------------------------------------------------------------------------------------------------ captura de referencias
COOKIES_RECHAZAR = re.compile(r"^\s*(rechazar|reject|decline|denegar|solo (las )?necesarias|only necessary|necessary only)", re.I)
COOKIES_ACEPTAR = re.compile(r"^\s*(aceptar|accept|agree|entendido|consent|i agree|de acuerdo|got it|allow all|ok\b)", re.I)


def cerrar_cookies(pag, aceptar: bool = True) -> str | None:
    """Intenta cerrar el banner de cookies (primero rechazar y, si `aceptar`, luego aceptar), tambien en iframes de consentimiento. Devuelve el texto pulsado."""
    for patron in (COOKIES_RECHAZAR, COOKIES_ACEPTAR) if aceptar else (COOKIES_RECHAZAR,):
        for fr in pag.frames:
            try:
                loc = fr.get_by_role("button", name=patron)
                for i in range(min(loc.count(), 3)):
                    b = loc.nth(i)
                    if b.is_visible():
                        txt = (b.inner_text(timeout=1000) or "").strip()[:30]
                        b.click(timeout=2500)
                        pag.wait_for_timeout(900)
                        return txt
            except Exception:  # noqa: BLE001
                continue
    return None


def detectar_bloqueo(titulo: str, texto: str) -> str | None:
    t, x = normal(titulo), normal((texto or "")[:800])
    return next((m for m in BLOQUEOS if m in t or m in x), None)


def cmd_capturar_ref(carpeta: Path, nombre: str, url: str) -> int:
    """`capturar`: captura 1440x900 de una web de referencia en diseno\\refs\\<nombre>.png (5 = bloqueo o captura uniforme)."""
    from io import BytesIO

    nombre = re.sub(r"\.png$", "", nombre.strip(), flags=re.I)
    if not re.fullmatch(r"[\w.-]{1,80}", nombre):
        print(f"[CAPTURA] Nombre no válido «{nombre}»: usa letras, números, guion o punto (sin rutas).")
        return 2
    if not re.match(r"https?://", url.strip(), re.I):
        print(f"[CAPTURA] La URL debe empezar por http:// o https:// (es «{url}»).")
        return 2
    refs = d_dir(carpeta) / "refs"
    refs.mkdir(parents=True, exist_ok=True)
    destino = refs / f"{nombre}.png"
    try:
        from PIL import Image
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            nav = pw.chromium.launch()
            try:
                pag = nav.new_page(viewport={"width": 1440, "height": 900})
                resp = pag.goto(url.strip(), wait_until="domcontentloaded", timeout=45000)
                try:
                    pag.wait_for_load_state("networkidle", timeout=8000)
                except Exception:  # noqa: BLE001
                    pass
                pag.wait_for_timeout(1500)
                cookies = cerrar_cookies(pag)
                pag.wait_for_timeout(600)
                estado = resp.status if resp else 0
                titulo = pag.title()
                texto = pag.evaluate("document.body ? document.body.innerText : ''")
                datos = pag.screenshot()
            finally:
                nav.close()
    except Exception as ex:  # noqa: BLE001
        print(f"[CAPTURA] FALLO: no se pudo cargar {url}: {type(ex).__name__}: {str(ex)[:140]}")
        return 5
    im = Image.open(BytesIO(datos)).convert("L")
    im.thumbnail((480, 480))
    from PIL import ImageStat
    sd = float(ImageStat.Stat(im).stddev[0])
    motivo = None
    bloqueo = detectar_bloqueo(titulo, texto)
    if bloqueo:
        motivo = f"página de bloqueo (aparece «{bloqueo}» en el título o el texto: «{titulo[:50]}»)"
    elif estado >= 400:
        motivo = f"la web responde HTTP {estado}"
    elif sd < UNIFORME_STD:
        motivo = f"captura casi uniforme (desviación típica {sd:.1f} < {UNIFORME_STD:g}): página en blanco o bloqueada"
    elif len(datos) <= MIN_CAPTURA_BYTES:
        motivo = f"captura de solo {len(datos)} bytes (mínimo {MIN_CAPTURA_BYTES})"
    if motivo:
        rech = refs / "rechazadas"
        rech.mkdir(exist_ok=True)
        (rech / f"{nombre}.png").write_bytes(datos)
        print(f"[CAPTURA] FALLO: {motivo}. NO se guarda como referencia válida (copia para ver en {rech / (nombre + '.png')}).")
        print("          Usa otra referencia o captúrala a mano; no la des por buena.")
        return 5
    destino.write_bytes(datos)
    print(f"[CAPTURA] OK {destino} ({len(datos) // 1024} KB, desviación típica {sd:.1f}" + (f", cookies: «{cookies}» pulsado" if cookies else ", sin banner de cookies") + ")")
    print(f"          En referencias.md: `Captura: refs/{nombre}.png`")
    return 0


# ------------------------------------------------------------------------------------------------ critica
def plantilla_critica(n: int, fallos: list[str], oks: list[str], hojas: str) -> str:
    cab = f"# Crítica ronda {n}\n<!-- FORMATO: la sección «Resultados automáticos» la escribe el comando (no la toques). Rellena el resto: " \
          "`Referencia A: <número de tu referencias.md>` y `Comparación A:` (qué tiene tu web que no tienen, qué te falta frente a esa referencia), igual con B; " \
          "ocho bloques `## Señal: ...` con `Estado: OK` o `Estado: FALLA` y una `Nota:` honesta de 20+ caracteres; y `Correcciones:` con lo que cambias. " \
          "Si algo es FALLA, la ronda no pasa: corrige la web y ejecuta `critica` otra vez (máximo 3 rondas). -->\n\n"
    auto = "## Resultados automáticos\n" + f"Fallos automáticos: {len(fallos)}\nHojas de contactos: {hojas}\n" \
        + "\n".join(f"- [FALLA] {x}" for x in fallos) + ("\n" if fallos else "") + "\n".join(f"- [OK] {x}" for x in oks) + "\n\n"
    comp = "## Comparación con mis referencias\nReferencia A:\nComparación A:\nReferencia B:\nComparación B:\n\n"
    sen = "".join(f"## Señal: {nombre}\nEstado:\nNota:\n\n" for _, nombre in SENALES)
    return cab + auto + comp + sen + "## Lo que corrijo\nCorrecciones:\n"


def revision_app(carpeta: Path, salida: Path):
    """Critica de una app movil o de escritorio: capturas reales (diseno\\capturas_app), estados, colores que se ven y hoja de contactos."""
    from PIL import Image
    ruta = d_dir(carpeta) / "direccion_arte.md"
    pre, _ = parsear(ruta.read_text(encoding=ENC, errors="replace"), {"fondo", "acento"}) if ruta.is_file() else ({}, [])
    soporte = EP.soporte_de(carpeta)
    fallos, oks, caps = EP.revisar_capturas_app(carpeta, soporte, *[(hexes(pre.get(k, "")) or [""])[0] for k in ("fondo", "acento")])
    ff, av, oo = control_medios_color(carpeta, d_dir(carpeta), nivel_de(carpeta))
    fallos += [f"{m} -> {a}" for m, a in ff]
    oks += oo + [f"AVISO de color: {a}" for a in av]
    for s in soporte.split("+"):
        juego = [p for p in caps if "+" not in soporte or EP._es_vertical(p) == (s == "movil")]
        if juego:
            hoja_contactos([Image.open(p).convert("RGB") for p in juego], salida / f"hoja_{s}.png")
    return fallos, oks, None


def revision_automatica(carpeta: Path, salida: Path, elegido: dict | None, puntos: list[float] | None = None, detector: bool = True,
                        color: bool = True):
    """Parte automatica de la critica: analisis del codigo + navegador (tramos, textos montados, huecos, parallax) [+ detector_ia]
    + minimos de medios del nivel y color medido (`color`; escribe diseno color_informe.md). No toca el estado del estudio. Devuelve (fallos, oks, cap)."""
    if EP.soporte_de(carpeta) != "web":
        return revision_app(carpeta, salida)
    srv = servir(carpeta)
    cap = None
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        fallos, oks = analizar(carpeta, elegido)
        if color:
            try:
                ff, av, oo = control_medios_color(carpeta, d_dir(carpeta), nivel_de(carpeta))
                fallos += [f"{m} -> {a}" for m, a in ff]
                oks += oo + [f"AVISO de color: {a}" for a in av]
            except Exception as ex:  # noqa: BLE001
                fallos.append(f"No se pudo medir el color ni los medios: {type(ex).__name__}: {str(ex)[:120]}")
        try:
            nv = nivel_de(carpeta)
            cap = capturar_paginas(carpeta, salida, base, puntos, nv)
            f2, o2 = fallos_de_captura(cap)
            fallos += f2 + EV.fallo_portada(cap.get("portada"), elegido) + EV.fallo_foto(cap.get("foto")) + EV.falta_vida(cap.get("vida"), nv)
            fallos += EV.esqueleto_repetido(cap.get("esqueleto"), cargar_registro()["webs"], EP.nombre_proyecto(carpeta), nv)
            if cap.get("vida"):
                oks.append("Vida al bajar: {vivos} de {tramos} tramos, el momento dura {seguido} pantallas".format(**cap["vida"]))
            oks += o2
        except Exception as ex:  # noqa: BLE001
            fallos.append(f"No se pudo capturar la web en el navegador: {type(ex).__name__}: {str(ex)[:120]}")
        if detector:
            try:
                import detector_ia as DET
                det = DET.revisar(base + "/index.html", "web", premium=True)
                for x in det["fallas"]:
                    fallos.append(f"Detector de IA · {x['nombre']}: {x['donde']} -> {x['arreglo']}")
                if not det["fallas"]:
                    oks.append(f"Detector de IA sin fallas ({len(det['avisos'])} avisos)")
            except Exception as ex:  # noqa: BLE001
                fallos.append(f"No se pudo ejecutar detector_ia: {type(ex).__name__}: {str(ex)[:120]}")
    finally:
        srv.shutdown()
        srv.server_close()
    return fallos, oks, cap


def cmd_critica(carpeta: Path, puntos: list[float] | None = None, estricto: bool = False) -> int:
    est = cargar_estado(carpeta)
    if not est:
        print("[ESTUDIO] No hay estudio iniciado: usa `iniciar` primero.")
        return 2
    if actual(est) != "critica":
        print(f"[ESTUDIO] FUERA DE ORDEN: el paso actual es «{actual(est)}», no «critica».")
        informar_siguiente(carpeta, est)
        return 6
    n = len(est.get("rondas", [])) + 1
    if n > MAX_RONDAS:
        print(f"[ESTUDIO] Ya hay {MAX_RONDAS} rondas: ejecuta `comprobar` y enséñale la web al usuario con los fallos marcados.")
        return 6
    salida = d_dir(carpeta) / "criticas" / f"ronda{n}"
    salida.mkdir(parents=True, exist_ok=True)
    fallos, oks, cap = revision_automatica(carpeta, salida, concepto_elegido(carpeta, d_dir(carpeta)), puntos, detector=True)
    if cap and cap.get("esqueleto"):
        reg = cargar_registro()
        for w in reg["webs"]:
            if w.get("proyecto") == EP.nombre_proyecto(carpeta):
                w["esqueleto"] = cap["esqueleto"]
        guardar_registro(reg)
    ruta = d_dir(carpeta) / f"critica_ronda{n}.md"
    ruta.write_text(plantilla_critica(n, fallos, oks, str(salida)), encoding=ENC)
    est.setdefault("rondas", []).append({"n": n, "fallos": fallos, "pasa_auto": not fallos, "fecha": time.strftime("%Y-%m-%d %H:%M")})
    if n == MAX_RONDAS and fallos:
        est["estado_final"] = "para enseñar al usuario con fallos marcados"
    guardar_estado(carpeta, est)
    for x in fallos:
        print(f"[FALLA] {x}")
    for x in oks:
        print(f"[OK] {x}")
    print(f"[ESTUDIO] Ronda {n}: {len(fallos)} fallos automáticos. Hojas de contactos en {salida}")
    print(f"          Rellena {ruta} (comparación, ocho señales y correcciones) y ejecuta `comprobar`.")
    if fallos and n < MAX_RONDAS:
        print("          Hay fallos: corrígelos en la web y vuelve a ejecutar `critica` directamente (ronda siguiente, sin pasar por `comprobar`):")
        print(f"          {COMANDO} \"{Path(__file__).resolve()}\" critica \"{carpeta}\"")
    elif not fallos:
        print("          Sin fallos automáticos. Si corriges algo después de rellenar la crítica, puedes repetir `critica` directamente.")
    if estricto and fallos:
        print(f"[ESTUDIO] --estricto: {len(fallos)} fallos automáticos, salgo con 5.")
        return 5
    return 0


def v_critica(carpeta: Path, d: Path, est: dict):
    rondas = est.get("rondas", [])
    if not rondas:
        return [("Aún no hay ninguna ronda de crítica", "Ejecuta `critica`")], []
    r = rondas[-1]
    n = r["n"]
    texto, f = leer_archivo(d / f"critica_ronda{n}.md")
    if texto is None or not texto.strip():
        return f, []
    resto = re.sub(r"## Resultados automáticos.*?(?=\n## )", "", quitar_comentarios(texto), flags=re.S)
    f += revisar_texto(resto)
    claves = {"referencia a", "comparacion a", "referencia b", "comparacion b", "estado", "nota", "correcciones"}
    _, secs = parsear(resto, claves)
    comp = next((s for s in secs if clave_norm(s["titulo"]).startswith("comparacion")), None)
    nrefs = 0
    try:
        _, rs = parsear((d / "referencias.md").read_text(encoding=ENC), {"tipo"})
        nrefs = len([s for s in rs if clave_norm(s["titulo"]).startswith("referencia")])
    except OSError:
        pass
    if not comp:
        f.append(("Falta la sección «Comparación con mis referencias»", "Compara con 2 de tus referencias"))
    else:
        vistos = []
        for k in "ab":
            ref = re.search(r"\d+", comp["campos"].get(f"referencia {k}", ""))
            if not ref or not 1 <= int(ref[0]) <= max(nrefs, 1):
                f.append((f"Referencia {k.upper()} debe ser el número de una referencia de referencias.md (1-{nrefs})", f"`Referencia {k.upper()}: 3`"))
            else:
                vistos.append(ref[0])
            pedir(comp["campos"], f"comparacion {k}", f"Comparación {k.upper()}", 60, f)
        if len(vistos) == 2 and vistos[0] == vistos[1]:
            f.append(("Las dos comparaciones son con la misma referencia", "Compara con 2 referencias distintas"))
    fallan = []
    for clave, nombre in SENALES:
        s = next((x for x in secs if clave_norm(x["titulo"]).startswith("senal") and clave in clave_norm(x["titulo"])), None)
        if not s:
            f.append((f"Falta la señal de IA «{nombre}»", f"Añade `## Señal: {nombre}` con Estado y Nota"))
            continue
        e = s["campos"].get("estado", "").strip().upper()
        if e not in ("OK", "FALLA"):
            f.append((f"Señal «{nombre}»: Estado debe ser OK o FALLA (es «{s['campos'].get('estado', '')}»)", "`Estado: OK` o `Estado: FALLA`"))
        elif e == "FALLA":
            fallan.append(nombre)
        pedir(s["campos"], "nota", f"Nota ({nombre})", 20, f)
    cor = next((s for s in secs if clave_norm(s["titulo"]).startswith("lo que corrijo")), None)
    if not cor:
        f.append(("Falta la sección «Lo que corrijo»", "Añade `## Lo que corrijo` con `Correcciones:`"))
    else:
        pedir(cor["campos"], "correcciones", "Correcciones", 30, f)
    if f:
        return f, []
    extra = []
    if r["fallos"]:
        extra.append((f"La ronda {n} tiene {len(r['fallos'])} fallos automáticos", "Corrige la web y ejecuta `critica` otra vez" if n < MAX_RONDAS else
                      "Es la ronda 3: el estado queda «para enseñar al usuario con fallos marcados»"))
    if fallan:
        extra.append((f"Marcas FALLA en: {', '.join(fallan)}", "Corrige esos puntos y ejecuta `critica` otra vez" if n < MAX_RONDAS else "Es la ronda 3: se enseña al usuario con los fallos marcados"))
    return extra, []


# ------------------------------------------------------------------------------------------------ laminas de concepto
CAMPOS_LAMINA = ("idea", "imagen", "paleta", "paleta por que", "fondo", "acento", "display", "texto", "firma tipo", "firma que es", "mecanica", "composicion", "recordara")
CAMPOS_LAMINA_APP = ("pantalla", "recorrido")


def firma_conceptos(carpeta: Path, d: Path) -> str:
    """Huella de lo que muestra cada lamina (paleta, tipografias, idea, imagen y efecto): si cambia, las laminas hay que rehacerlas."""
    import hashlib
    h = hashlib.sha1()
    for c in parse_conceptos(d):
        for k in CAMPOS_LAMINA + (CAMPOS_LAMINA_APP if EP.soporte_de(carpeta) != "web" else ()):
            h.update(f"{k}={c.get(k, '')}|".encode())
        for im in imagenes_concepto(c.get("imagen", "")):
            p = ruta_captura(carpeta, d, im)
            h.update(f"{im}:{p.stat().st_size if p else 0}|".encode())
    return h.hexdigest()


def v_laminas(d: Path) -> list:
    """El paso eleccion no valida sin las 3 laminas de los conceptos actuales."""
    lam = d / "laminas"
    f = []
    faltan = [n for n in (1, 2, 3) if not (lam / f"concepto_{n}.png").is_file() or (lam / f"concepto_{n}.png").stat().st_size <= MIN_CAPTURA_BYTES]
    if faltan:
        f.append((f"Faltan las láminas de concepto ({', '.join(f'concepto_{n}.png' for n in faltan)}) en {lam}",
                  "Ejecuta `estudio_diseno.py lamina <carpeta>` y MÍRALAS antes de elegir: se elige mirando color, tipografía y efecto"))
        return f
    meta = leer_json(lam / "laminas.json", None)
    try:
        actual_h = firma_conceptos(d.parent, d)
    except OSError:
        actual_h = ""
    if not isinstance(meta, dict) or meta.get("hash") != actual_h:
        f.append(("Las láminas no corresponden a los conceptos actuales (algo de lo que muestran ha cambiado desde que se generaron)",
                  "Rehaz las láminas con `estudio_diseno.py lamina <carpeta>`"))
    return f


def _recortar(t: str, n: int) -> str:
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


def _data_uri(ruta: Path) -> str:
    import base64
    from io import BytesIO

    from PIL import Image
    with Image.open(ruta) as im:
        im = im.convert("RGB")
        im.thumbnail((1800, 1800))
        b = BytesIO()
        im.save(b, "JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def html_lamina(n: int, proyecto: str, c: dict, imgs: list[str], css_fuentes: str, soporte: str = "web") -> str:
    """HTML de la lamina de un concepto: portada con la paleta APLICADA a su imagen de Flow, tipografia, nota del efecto y paleta con su por que."""
    import html as H
    pal = hexes(c.get("paleta", ""))
    fondo, acento = hexes(c.get("fondo", ""))[0], hexes(c.get("acento", ""))[0]
    tinta = max([p for p in pal if p != fondo] or ["#FFFFFF"], key=lambda p: contraste(hex_rgb(p), hex_rgb(fondo)))
    sobre_acento = max((fondo, tinta), key=lambda o: contraste(hex_rgb(o), hex_rgb(acento)))
    disp, txt = c.get("display", "").strip(), c.get("texto", "").strip()
    idea = c.get("idea", "").strip()
    tam = 64 if len(idea) < 60 else 52 if len(idea) < 100 else 42
    e = lambda s: H.escape(s or "")  # noqa: E731
    por_que = _recortar(c.get("paleta por que", ""), 190)
    roles = {fondo: "Fondo", acento: "Acento", tinta: "Texto"}
    muestras = "".join(f'<div class="m"><i style="background:{p}"></i><b>{p}</b><span>{roles.get(p, "")}</span></div>' for p in pal)
    segunda = f'<img class="b" src="{imgs[1]}" alt="">' if len(imgs) > 1 else ""
    if soporte == "web":
        cuadro = f'<img class="a" src="{imgs[0]}" alt=""><div class="cab"><span>{e(proyecto)}</span><span>Concepto {n}</span></div>\n<h1>{e(idea)}</h1><div class="cta">Acción principal</div>'
    else:  # una app se elige viendo su pantalla, no una portada con foto
        cuadro = (f'<div class="cab"><span>{e(proyecto)}</span><span>Concepto {n}</span></div>{EP.html_pantalla_app(c, soporte, tinta, fondo, acento, sobre_acento)}'
                  f'<h1 style="font-size:30px;line-height:1.2;bottom:40px">{e(_recortar(idea, 190))}</h1>')
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">{css_fuentes}<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:1440px;height:900px;overflow:hidden;background:{fondo};color:{tinta};font-family:"{txt}",system-ui,sans-serif}}
.lam{{display:grid;grid-template-columns:900px 540px;height:900px}}
.portada{{position:relative;overflow:hidden}}
.portada img.a{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.portada::after{{content:"";position:absolute;inset:0;background:linear-gradient(to top,{fondo} 0%,{fondo}d9 30%,{fondo}00 66%)}}
.portada.de-app::after{{display:none}}
.cab{{position:absolute;z-index:2;top:34px;left:44px;right:44px;display:flex;justify-content:space-between;font-size:13px;letter-spacing:.16em;text-transform:uppercase}}
.cab span:last-child{{color:{acento};font-weight:700}}
h1{{position:absolute;z-index:2;left:44px;right:70px;bottom:128px;font-family:"{disp}",serif;font-weight:400;font-size:{tam}px;line-height:1.03}}
.cta{{position:absolute;z-index:2;left:44px;bottom:50px;background:{acento};color:{sobre_acento};padding:15px 30px;font-size:16px;font-weight:700;letter-spacing:.04em}}
.lado{{padding:34px 40px;display:flex;flex-direction:column;gap:20px;border-left:1px solid {tinta}40}}
.et{{font-size:12px;letter-spacing:.18em;text-transform:uppercase;opacity:.7;margin-bottom:8px}}
.tipo .aa{{font-family:"{disp}",serif;font-size:92px;line-height:1}}
.tipo p{{font-size:17px;line-height:1.5;margin-top:8px}}
.tipo small{{display:block;margin-top:8px;font-size:13px;opacity:.75}}
.efecto b{{display:block;font-size:19px;margin-bottom:6px;color:{acento}}}
.efecto p{{font-size:15px;line-height:1.5}}
.paleta .fila{{display:flex;gap:10px}}
.m{{flex:1;min-width:0}}
.m i{{display:block;height:58px;border:1px solid {tinta}55}}
.m b{{display:block;font-size:12px;margin-top:6px}}
.m span{{font-size:11px;opacity:.7}}
.paleta p{{font-size:13px;line-height:1.45;margin-top:10px;opacity:.9}}
img.b{{width:100%;height:96px;object-fit:cover;margin-top:auto}}
</style></head><body><div class="lam">
<section class="portada{" de-app" if soporte != "web" else ""}">{cuadro}</section>
<aside class="lado">
<div class="tipo"><div class="et">Tipografía · {e(disp)} + {e(txt)}</div><div class="aa">Aa Gg</div>
<p>{e(_recortar(c.get("movimiento", ""), 150))}</p><small>Display 64 · Título 36 · Texto 17 · Etiqueta 12</small></div>
<div class="efecto"><div class="et">Portada real · {e(c.get("composicion", ""))}</div><p>{e(_recortar(c.get("recordara", ""), 170))}</p></div>
<div class="efecto"><div class="et">Efecto · momento de firma</div><b>{e(clave_norm(c.get("firma tipo", "")))} · {e(c.get("mecanica", ""))}</b>
<p>{e(_recortar(c.get("firma que es", ""), 230))}</p></div>
<div class="paleta"><div class="et">Paleta</div><div class="fila">{muestras}</div>{f"<p>{e(por_que)}</p>" if por_que else ""}</div>
{segunda}
</aside></div></body></html>"""


def cmd_lamina(carpeta: Path) -> int:
    """`lamina`: renderiza diseno\\laminas\\concepto_N.png (1440x900) por concepto con Playwright; tipografias de Google Fonts por nombre."""
    d = Path(carpeta) / "diseno"
    if not (d / "conceptos.md").is_file():
        print(f"[LAMINA] No existe {d / 'conceptos.md'}: escribe antes los 3 conceptos (paso conceptos).")
        return 5
    cs = parse_conceptos(d)
    f: list = []
    if len(cs) != 3:
        f.append((f"Hay {len(cs)} conceptos y deben ser 3", "Un bloque `## Concepto N` por cada uno"))
    datos = []
    for i, c in enumerate(cs[:3], 1):
        t = f"Concepto {i}"
        pal, fo, ac = hexes(c.get("paleta", "")), hexes(c.get("fondo", "")), hexes(c.get("acento", ""))
        if not 3 <= len(pal) <= 5:
            f.append((f"{t}: la paleta tiene {len(pal)} colores hex (3 a 5)", "`Paleta: #111111, #F2EDE4, #E07A2F`"))
        if not fo or not ac:
            f.append((f"{t}: Fondo y Acento deben ser hex válidos", "`Fondo: #0A0807` y `Acento: #FF6A1A` (de la paleta)"))
        for k, e in (("display", "Display"), ("texto", "Texto"), ("idea", "Idea")):
            if not c.get(k, "").strip():
                f.append((f"{t}: falta «{e}»", f"Escribe `{e}: ...` en conceptos.md"))
        rutas = []
        for im in imagenes_concepto(c.get("imagen", "")):
            p = ruta_captura(Path(carpeta), d, im)
            if p is None:
                f.append((f"{t}: la imagen «{im}» no existe", "Genera la imagen en Flow (GUIA_FLOW.md), guárdala y pon su ruta en `Imagen:` (relativa a diseno\\ o al proyecto)"))
            else:
                try:
                    rutas.append(_data_uri(p))
                except Exception:  # noqa: BLE001
                    f.append((f"{t}: la imagen «{im}» no se puede abrir", "Usa un png/jpg/webp válido"))
        if not rutas and c.get("imagen", "").strip() == "":
            f.append((f"{t}: falta «Imagen» (mínimo 1 imagen de Flow)", "`Imagen: conceptos/c1.png`"))
        datos.append((i, c, rutas))
    if f:
        print(f"[LAMINA] No se pueden generar las láminas ({len(f)} fallos):")
        mostrar_fallos(f)
        return 5
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[LAMINA] FALLO: Playwright no está instalado en este Python. Instálalo en el entorno de Nova: `pip install playwright` y `playwright install chromium`.")
        return 5
    fams = list(dict.fromkeys(x for _, c, _ in datos for x in (c["display"].strip(), c["texto"].strip())))
    url, sin_fuente = url_fuentes(fams)
    css = f'<link rel="stylesheet" href="{url}">' if url else ""
    avisos = []
    if sin_fuente:
        avisos.append(f"sin red o no están en Google Fonts: {', '.join(sin_fuente)}. La lámina usa una fuente de sistema en su lugar: NO muestra la tipografía real")
    if EP.soporte_de(carpeta) != "web":
        sin = [str(n) for n, c, _ in datos if c.get("pantalla", "").count("|") < 2]
        if sin:
            avisos.append(f"concepto {', '.join(sin)}: sin `Pantalla: título | fila | fila | botón`; se dibuja con frases del recorrido y se juzga peor")
    lam = d / "laminas"
    lam.mkdir(parents=True, exist_ok=True)
    try:
        with sync_playwright() as pw:
            nav = pw.chromium.launch()
            try:
                for n, c, rutas in datos:
                    cuerpo = html_lamina(n, EP.nombre_proyecto(carpeta), c, rutas, css, EP.soporte_de(carpeta))  # fuera del try: si falla, no hay lámina que dar por buena
                    pag = nav.new_page(viewport={"width": 1440, "height": 900})
                    try:
                        pag.set_content(cuerpo, wait_until="load", timeout=30000)
                    except Exception as ex:  # noqa: BLE001
                        avisos.append(f"concepto {n}: la página no terminó de cargar sus recursos ({type(ex).__name__})")
                    try:
                        pag.evaluate("Promise.race([document.fonts.ready, new Promise(r => setTimeout(r, 6000))]).then(() => true)")
                        cargadas = {x.strip("'\"") for x in pag.evaluate("[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)")}
                    except Exception:  # noqa: BLE001
                        cargadas = set()
                    for fam_ in (c["display"].strip(), c["texto"].strip()):
                        if url and fam_ not in cargadas and fam_ not in sin_fuente:
                            avisos.append(f"concepto {n}: la fuente «{fam_}» no llegó a cargar (¿sin red?): la lámina usa una de sistema")
                    pag.screenshot(path=str(lam / f"concepto_{n}.png"))
                    pag.close()
            finally:
                nav.close()
    except Exception as ex:  # noqa: BLE001
        print(f"[LAMINA] FALLO al renderizar con Playwright: {type(ex).__name__}: {str(ex)[:200]}")
        return 5
    avisos = list(dict.fromkeys(avisos))
    (lam / "laminas.json").write_text(json.dumps({"hash": firma_conceptos(Path(carpeta), d), "fecha": time.strftime("%Y-%m-%d %H:%M"),
                                                  "fuentes_ok": not avisos, "avisos": avisos}, ensure_ascii=False, indent=1), encoding="utf-8")
    for n in (1, 2, 3):
        print(f"[LAMINA] OK {lam / f'concepto_{n}.png'}")
    for a in avisos:
        print(f"[LAMINA] AVISO: {a}")
    print("          MÍRALAS (abre los 3 png) y elige en eleccion.md; el usuario puede elegir color de uno y efecto de otro (`Color del concepto` / `Efecto del concepto`).")
    return 0


def url_fuentes(familias: list[str]) -> tuple[str, list[str]]:
    """URL de Google Fonts de esas familias y las que no se pudieron resolver (sin red o inexistentes). Se aísla para poder sustituirla en tests."""
    from comun import url_google_fonts
    return url_google_fonts(familias)


# ------------------------------------------------------------------------------------------------ comandos
VALIDADORES = {"idea": v_idea, "referencias": v_referencias, "conceptos": v_conceptos, "eleccion": v_eleccion,
               "direccion_arte": v_direccion, "lista_planos": v_planos, "momento_firma": v_momento, "construir": v_construir,
               "critica": v_critica}


def cmd_iniciar(carpeta: Path, pedido: str, forzar: bool = False) -> int:
    carpeta.mkdir(parents=True, exist_ok=True)
    raiz, carpeta = carpeta, EP.preparar_carpetas(carpeta)
    if carpeta != raiz:
        print(f"[ESTUDIO] Proyecto con 3 carpetas (1_legado, 2_versiones, 3_final). La web se hace en: {carpeta}")
    if cargar_estado(carpeta) and not forzar:
        print("[ESTUDIO] Ya hay un estudio iniciado en esta carpeta (usa --forzar para empezar de cero).")
        return cmd_estado(carpeta)
    est = {"proyecto": EP.raiz_proyecto(carpeta).name, "pedido": pedido, "creado": time.strftime("%Y-%m-%d %H:%M"), "pasos": {}, "rondas": [], "estado_final": ""}
    guardar_estado(carpeta, est)
    asegurar_gusto()
    print(f"[ESTUDIO] Estudio iniciado para «{est['proyecto']}»: {pedido}")
    print("          Regla: cada paso deja un archivo en diseno\\ y no se pasa al siguiente sin que esté hecho, completo y no genérico.")
    print(f"          Lee antes {ruta_gusto()} (el gusto del usuario).")
    print(f"          Y el MÉTODO del diseñador (obligatorio, léelo entero): {ruta_metodo()}")
    informar_siguiente(carpeta, est)
    return 0


def cmd_estado(carpeta: Path) -> int:
    est = cargar_estado(carpeta)
    if not est:
        print("[ESTUDIO] No hay estudio iniciado: `iniciar <carpeta> \"<pedido>\"`.")
        return 2
    print(f"[ESTUDIO] {est.get('proyecto')} · {estado_final(est)} · nivel {nivel_de(carpeta, est)}")
    for i, p in enumerate(PASOS, 1):
        hecho = est["pasos"].get(p, {}).get("hecho")
        print(f"  [{'x' if hecho else ' '}] {i:>2}. {p}" + (f"  ({est['pasos'][p]['fecha']})" if hecho else ""))
    if est.get("rondas"):
        print("  Rondas de crítica: " + ", ".join(f"{r['n']} ({len(r['fallos'])} fallos)" for r in est["rondas"]))
    informar_siguiente(carpeta, est)
    return 0


def cmd_comprobar(carpeta: Path, paso: str | None) -> int:
    est = cargar_estado(carpeta)
    if not est:
        print("[ESTUDIO] No hay estudio iniciado: `iniciar <carpeta> \"<pedido>\"`.")
        return 2
    act = actual(est)
    if act == "fin":
        print("[ESTUDIO] Todo el estudio está hecho.")
        return cmd_estado(carpeta)
    if paso and paso != act:
        print(f"[ESTUDIO] FUERA DE ORDEN: intentas «{paso}» pero el paso actual es «{act}».")
        informar_siguiente(carpeta, est)
        return 6
    d = d_dir(carpeta)
    for p in PASOS[:PASOS.index(act)]:
        if p in ARCHIVOS and not (d / ARCHIVOS[p]).exists():
            print(f"[ESTUDIO] FUERA DE ORDEN: falta el archivo del paso «{p}» ({d / ARCHIVOS[p]}).")
            return 6
    if act == "valoracion":
        print("[ESTUDIO] El último paso lo da `valorar` (con la nota del usuario).")
        informar_siguiente(carpeta, est)
        return 0
    if act == "critica" and not est.get("rondas"):
        print("[ESTUDIO] Primero ejecuta `critica` (genera la ronda 1).")
        informar_siguiente(carpeta, est)
        return 5
    if act in ARCHIVOS and (d / ARCHIVOS[act]).exists():
        crudo = (d / ARCHIVOS[act]).read_text(encoding=ENC, errors="replace").replace("\r\n", "\n")
        if crudo.strip() == PLANTILLAS[act].replace("\r\n", "\n").strip():
            print(f"[ESTUDIO] Paso «{act}» sin hacer: rellena la plantilla en {d / ARCHIVOS[act]}")
            if act == "direccion_arte":
                mostrar_fallos(EP.faltas_marca(carpeta))
            return 5
    fallos, choques = VALIDADORES[act](carpeta, d, est)
    if act in ARCHIVOS and (d / ARCHIVOS[act]).exists():
        fallos = list(fallos) + v_biblioteca((d / ARCHIVOS[act]).read_text(encoding=ENC, errors="replace"))
    est.pop("_elegido", None)
    informe_color = est.pop("_informe_color", None)
    for av in est.pop("_avisos", []):
        print(f"[AVISO] {av}")
    if fallos:
        print(f"[ESTUDIO] Paso «{act}» INCOMPLETO o genérico ({len(fallos)} fallos):")
        mostrar_fallos(fallos)
        if act == "critica":
            ult = est["rondas"][-1]
            if ult["n"] >= MAX_RONDAS and (ult["fallos"]):
                print(f"[ESTUDIO] Estado: {est.get('estado_final')}. Enseña la web al usuario con los fallos marcados y usa `valorar`.")
                est["pasos"]["critica"] = {"hecho": False, "cerrada_con_fallos": True, "fecha": time.strftime("%Y-%m-%d %H:%M")}
                guardar_estado(carpeta, est)
    if informe_color:
        print(f"[ESTUDIO] Informe de color: {informe_color}")
    if choques:
        print(f"[ESTUDIO] CHOQUE CON EL REGISTRO ({len(choques)}): ya hay una web hecha con lo mismo. Rehaz ese concepto.")
        for nom, concepto, motivo in choques:
            print(f"[CHOQUE] {concepto} choca con «{nom}»: {motivo}")
        return 7
    if fallos:
        return 5
    # paso valido
    marcar(est, act)
    if act == "eleccion":
        c = concepto_elegido(carpeta, d)
        if c:
            anotar_registro(carpeta, d, c)
            print(f"[ESTUDIO] Registro: «{EP.nombre_proyecto(carpeta)}» anotada como en_curso ({ruta_registro()}).")
    elif act == "lista_planos":
        actualizar_cambiar(carpeta, d)
        print(f"[ESTUDIO] CAMBIAR_ANTES_DE_PUBLICAR.md actualizado en {carpeta}.")
    elif act == "construir":
        anotar_estructura(carpeta)
    guardar_estado(carpeta, est)
    print(f"[ESTUDIO] Paso «{act}» VÁLIDO.")
    informar_siguiente(carpeta, est)
    return 0


def cmd_valorar(carpeta: Path, nota: str, gusto: str = "", no_gusto: str = "", leccion: str = "", hecha_por: str = "Nova",
                texto: str = "") -> int:
    est = cargar_estado(carpeta)
    if not est:
        print("[ESTUDIO] No hay estudio iniciado.")
        return 2
    cerrada = est["pasos"].get("critica", {}).get("cerrada_con_fallos") or est["pasos"].get("critica", {}).get("hecho")
    if not cerrada:
        print(f"[ESTUDIO] FUERA DE ORDEN: aún no se puede valorar (paso actual «{actual(est)}»).")
        informar_siguiente(carpeta, est)
        return 6
    nota = (nota or "").strip().replace(",", ".")
    if not nota:
        print("[ESTUDIO] Falta --nota (un número de 0 a 10 o un texto como «básica»).")
        return 2
    try:
        num = float(nota)
        if not 0 <= num <= 10:
            raise ValueError
        nota_v: float | str = int(num) if num.is_integer() else num
        nota_txt = f"{nota_v}/10"
    except ValueError:
        if re.fullmatch(r"[\d.]+", nota):
            print("[ESTUDIO] La nota numérica va de 0 a 10.")
            return 2
        nota_v, nota_txt = nota, nota
    gusto, no_gusto, texto, leccion = gusto.strip(), no_gusto.strip(), texto.strip(), leccion.strip()
    if texto and not gusto and not no_gusto:
        gusto, no_gusto = f"{texto} (texto libre)", "(texto libre en «Le gustó»)"
    if not gusto and not no_gusto:
        print("[ESTUDIO] Dame lo que dijo el usuario: --gusto, --no-gusto o --texto.")
        return 2
    asegurar_gusto()
    g = ruta_gusto()
    t = g.read_text(encoding=ENC)
    if VALORACIONES not in t:
        t = t.rstrip() + "\n\n" + VALORACIONES + "\n"
    c = concepto_elegido(carpeta, d_dir(carpeta))
    momento = (f"{clave_norm(c.get('firma tipo', ''))}: {c.get('firma que es', '')[:200]}" if c else "(sin concepto elegido registrado)")
    bloque = (f"\n### {time.strftime('%Y-%m-%d')} · {EP.nombre_proyecto(carpeta)} · {nota_txt}\n"
              f"- Ruta/URL: {carpeta} · Hecha por: {hecha_por}\n"
              f"- Le gustó: {gusto or '(sin detalle)'}\n"
              f"- No le gustó: {no_gusto or '(sin detalle)'}\n"
              f"- Momento de firma: {momento}\n"
              f"- Lección para la próxima: {leccion or '(sin lección apuntada)'}\n")
    g.write_text(t.rstrip() + "\n" + bloque, encoding="utf-8")
    r = cargar_registro()
    for w in r["webs"]:
        if w.get("proyecto") == EP.nombre_proyecto(carpeta):
            w["estado"], w["nota"] = "valorada", nota_v
            break
    else:
        r["webs"].append({"proyecto": EP.nombre_proyecto(carpeta), "fecha": time.strftime("%Y-%m-%d"), "estado": "valorada", "nota": nota_v})
    guardar_registro(r)
    est["pasos"]["valoracion"] = {"hecho": True, "fecha": time.strftime("%Y-%m-%d %H:%M"), "nota": nota_v}
    guardar_estado(carpeta, est)
    print(f"[ESTUDIO] Valoración guardada en {g} y en el registro ({EP.nombre_proyecto(carpeta)}: valorada, nota {nota_txt}). Estado: {estado_final(est)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Estudio de diseño de Nova (flujo ejecutable por pasos)")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("iniciar")
    p.add_argument("carpeta")
    p.add_argument("pedido")
    p.add_argument("--forzar", action="store_true")
    sub.add_parser("estado").add_argument("carpeta")
    p = sub.add_parser("critica")
    p.add_argument("carpeta")
    p.add_argument("--puntos", default="", help="porcentajes de scroll de toda la página, p. ej. 0,25,50,75,100 (por defecto 8 tramos)")
    p.add_argument("--estricto", action="store_true", help="sale con 5 si hay fallos automáticos")
    sub.add_parser("lamina", help="renderiza diseno\\laminas\\concepto_N.png de cada concepto").add_argument("carpeta")
    p = sub.add_parser("capturar")
    p.add_argument("carpeta")
    p.add_argument("nombre")
    p.add_argument("url")
    p = sub.add_parser("comprobar")
    p.add_argument("carpeta")
    p.add_argument("--paso", choices=PASOS)
    p = sub.add_parser("valorar")
    p.add_argument("carpeta")
    p.add_argument("--nota", required=True, help="número de 0 a 10 o texto («básica», «cara de IA»)")
    p.add_argument("--gusto", default="", help="lo que le gustó")
    p.add_argument("--no-gusto", dest="no_gusto", default="", help="lo que no le gustó")
    p.add_argument("--leccion", default="", help="lección para la próxima")
    p.add_argument("--hecha-por", dest="hecha_por", default="Nova")
    p.add_argument("--texto", default="", help="texto libre (va en «Le gustó» si no hay --gusto/--no-gusto)")
    a = ap.parse_args(argv)
    carpeta = Path(a.carpeta).resolve()
    if a.orden == "iniciar":
        return cmd_iniciar(carpeta, a.pedido, a.forzar)
    carpeta = EP.resolver(carpeta)  # vale la raiz del proyecto o la carpeta de la version
    if a.orden == "estado":
        return cmd_estado(carpeta)
    if a.orden == "comprobar":
        return cmd_comprobar(carpeta, a.paso)
    if a.orden == "capturar":
        return cmd_capturar_ref(carpeta, a.nombre, a.url)
    if a.orden == "lamina":
        return cmd_lamina(carpeta)
    if a.orden == "critica":
        puntos = None
        if a.puntos.strip():
            try:
                puntos = [float(x) for x in a.puntos.split(",") if x.strip()]
                if not puntos or any(not 0 <= x <= 100 for x in puntos):
                    raise ValueError
            except ValueError:
                print(f"[ESTUDIO] --puntos debe ser una lista de porcentajes de 0 a 100 separados por comas (es «{a.puntos}»).")
                return 2
        return cmd_critica(carpeta, puntos, a.estricto)
    return cmd_valorar(carpeta, a.nota, a.gusto, a.no_gusto, a.leccion, a.hecha_por, a.texto)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
