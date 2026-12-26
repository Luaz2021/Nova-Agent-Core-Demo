r"""
NOVA · MOLDE "CAPITULOS A SANGRE" (03/12/2026,). Monta la plantilla premium
kit_premium_3d/plantilla_capitulos_a_sangre con el contenido que se le pase (marca, textos, fotos) para que web.py la
monte sola en relojes, joyas y coches de lujo. La plantilla es la UNICA fuente de css/js/servir/cmd; el index.html
se genera aqui (render) y no lleva ninguna marca real.

  es_lujo(pedido)        -> "reloj" | "joya" | "coche" | ""
  MUESTRAS[tipo]         -> contenido de ejemplo (marca ficticia)
  render(c, medios, fotogramas, muestra) -> str (index.html)
  montar(carpeta, c, medios, fotogramas, muestra) -> lista de avisos
  contar_fotogramas(carpeta) -> n de fotogramas/f_*.webp
"""

from __future__ import annotations

import html
import re
import shutil
import unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PLANTILLA = AQUI.parent / "kit_premium_3d" / "plantilla_capitulos_a_sangre"
VERSION_JS = 7  # sube si cambia js/app.js (cache del navegador)
VERSION_CSS = 13

SLOTS = ("montado", "claro", "macro_1", "macro_2", "macro_3", "uso", "video")


# ------------------------------------------------------------------------------------------------ tipo de pedido
def _sin_acentos(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(c) != "Mn")


_RELOJ = re.compile(r"\brelo(?:j|jes|jeria|jerias|jero|jeros)\b")
_JOYA = re.compile(r"\b(?:joya|joyas|joyeria|joyerias|joyero|joyeros)\b")
# coche: SOLO lujo (un "taller de coches" o una "venta de coches" normal va por la biblioteca)
_COCHE = re.compile(r"\bcoch(?:e|es) de lujo\b|\bsuperdeportivos?\b|\bdeportivos? de lujo\b")


def es_lujo(texto: str) -> str:
    t = _sin_acentos(texto)
    for tipo, rx in (("reloj", _RELOJ), ("joya", _JOYA), ("coche", _COCHE)):
        if rx.search(t):
            return tipo
    return ""


# ------------------------------------------------------------------------------------------------ muestras (marca ficticia)
def _m(marca, producto, linea, intro, ficha, manifiesto, firma, claro, macros, ambiente, uso, cierre, alts):
    return {"marca": marca, "producto": producto, "linea": linea,
            "dentro": {"titulo": "Por dentro", "intro": intro, "ficha": ficha},
            "manifiesto": manifiesto, "firma": firma, "claro": claro,
            "macros": [{"titulo": t, "linea": l, "alt": a} for t, l, a in macros],
            "ambiente": ambiente, "uso": uso, "cierre": cierre, "alts": alts}


MUESTRAS = {
    "reloj": _m(
        "Velamar", "Abisal 41", "Automático, 41 mm. Hermético hasta 200 metros.",
        "Baja despacio: el reloj se abre pieza a pieza, en el orden en que se monta al revés.",
        [("Cristal", "Zafiro, antirreflejo"), ("Bisel", "Cerámica, 120 muescas"), ("Agujas y esfera", "Pintura luminiscente"),
         ("Calibre", "Automático, 60 h de reserva"), ("Caja y fondo", "Acero 316L, roscado")],
        ["Un reloj de buceo no se diseña para gustar.", "Se diseña para volver a la superficie."],
        "Con un solo encargo: que el agua se quede fuera.",
        {"titulo": "Acero 316L", "linea": "El acero que resiste la sal, el golpe y los años. Pulido a mano, cepillado a mano."},
        [("Bisel cerámico", "Cerámica de 120 muescas. Gira en un solo sentido.", "Bisel cerámico negro en macro"),
         ("Esfera luminiscente", "Luz propia hasta ocho horas a oscuras.", "Esfera luminiscente brillando en la oscuridad"),
         ("Corona roscada", "Triple junta en la corona. El mar no entra.", "Corona roscada con sus protectores en macro")],
        {"titulo": "200 metros", "linea": "Hermético hasta 200 metros. Cada caja se prueba bajo presión antes de salir."},
        {"titulo": "Para quien venga después", "linea": "No se compra para uno. Se guarda, se usa cada día y se hereda.",
         "alt": "El reloj en la muñeca, apoyada en la borda de un velero al atardecer"},
        {"titulo": "Encuentra el tuyo", "boton": "Pedir cita en la tienda", "enlace": "#"},
        {"montado": "Reloj de buceo de acero con bisel negro, de frente sobre fondo negro",
         "claro": "El reloj de acero con el brazalete abierto, sobre fondo gris claro de estudio"}),
    "joya": _m(
        "Lumbre", "Anillo Brasa", "Oro amarillo de 18 quilates y un diamante de 0,50 quilates.",
        "Baja despacio: la joya se abre pieza a pieza, en el orden en que se monta al revés.",
        [("Piedra", "Diamante talla brillante, 0,50 ct"), ("Engaste", "Cuatro garras de platino"),
         ("Aro", "Oro amarillo de 18 quilates"), ("Pavé", "Veinticuatro diamantes menores"), ("Acabado", "Pulido espejo, a mano")],
        ["Una joya no se hace para llevarla un día.", "Se hace para que alguien la reconozca dentro de cien años."],
        "Cada pieza sale de un solo taller y lleva su número grabado.",
        {"titulo": "Oro de 18 quilates", "linea": "Fundido en el taller, limado y pulido a mano. Sin soldaduras a la vista."},
        [("Engaste", "Cuatro garras de platino sujetan la piedra sin taparla.", "Engaste de garras de platino en macro"),
         ("Talla brillante", "Cincuenta y siete facetas. Cada una devuelve la luz.", "Diamante de talla brillante en macro"),
         ("Grabado", "Número de serie y contraste en el interior del aro.", "Grabado interior del aro en macro")],
        {"titulo": "A contraluz", "linea": "El diamante cambia de color con cada paso. Míralo bajo una luz directa."},
        {"titulo": "Para llevar cada día", "linea": "Pensada para la mano, no para la vitrina. Se lleva, se roza y mejora.",
         "alt": "La joya en una mano apoyada sobre una mesa de madera clara"},
        {"titulo": "Pide la tuya", "boton": "Pedir cita en el taller", "enlace": "#"},
        {"montado": "Anillo de oro amarillo con un diamante, de frente sobre fondo negro",
         "claro": "El anillo de oro sobre fondo gris claro de estudio"}),
    "coche": _m(
        "Cierzo", "GT 600", "V8 biturbo, 600 CV. De 0 a 100 km/h en 3,2 segundos.",
        "Baja despacio: el coche se abre pieza a pieza, en el orden en que se monta al revés.",
        [("Motor", "V8 4.0 biturbo, 600 CV"), ("Cambio", "Doble embrague, 8 marchas"),
         ("Chasis", "Monocasco de fibra de carbono"), ("Frenos", "Carbonocerámicos, 390 mm"), ("Llantas", "Forjadas, 20 pulgadas")],
        ["Un deportivo no se fabrica para aparcarlo.", "Se fabrica para que se acabe el camino antes que las ganas."],
        "Cada unidad se monta a mano en una sola nave, en cuatro semanas.",
        {"titulo": "Fibra de carbono", "linea": "Capó, techo y difusor, tejidos y curados en el mismo taller. Peso total: 1.380 kg."},
        [("Faro", "Led matricial. Ilumina la curva antes de entrar.", "Faro delantero led en macro"),
         ("Llanta", "Forjada de una pieza, nueve kilos menos que una de fundición.", "Llanta forjada con la pinza de freno en macro"),
         ("Freno", "Disco carbonocerámico de 390 mm. Aguanta la vuelta veinte.", "Disco de freno carbonocerámico en macro")],
        {"titulo": "Puerto de montaña", "linea": "Segunda, tercera, cuarta. El motor se oye antes de verse."},
        {"titulo": "Para conducirlo", "linea": "Dos plazas, un volante y nada que sobre. Se hizo para viajar rápido.",
         "alt": "El coche en una carretera de montaña al amanecer"},
        {"titulo": "Prueba el tuyo", "boton": "Pedir una prueba de conducción", "enlace": "#"},
        {"montado": "Coche deportivo negro, de frente sobre fondo negro",
         "claro": "El coche deportivo, de lado, sobre fondo gris claro de estudio"}),
}


# ------------------------------------------------------------------------------------------------ render
def _e(x) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _g(d, k) -> str:
    return (d or {}).get(k) or ""


def render(c: dict, medios: dict, fotogramas: int, muestra: bool) -> str:
    medios = {k: (v or None) for k, v in (medios or {}).items()}
    fotos = [medios[k] for k in SLOTS[:-1] if medios.get(k)]

    def foto(slot: str, orden: int):
        """Foto del hueco; si falta, reutiliza otra disponible (nunca una imagen rota)."""
        if medios.get(slot):
            return medios[slot]
        return fotos[orden % len(fotos)] if fotos else None

    def img(src, alt, extra="", clase="", lazy=True, hueco=""):
        if not src:
            # 03/12: en la MUESTRA sin fotos, un hueco rotulado dice que foto falta (si no, pantallas negras vacias)
            if muestra and hueco:
                cl = f"hueco {clase}".strip()
                return f'<div class="{cl}"{extra} role="img" aria-label="{_e("Foto pendiente: " + hueco)}"><span>Foto pendiente<br>{_e(hueco)}</span></div>'
            return ""
        cl = f' class="{clase}"' if clase else ""
        ld = ' loading="lazy"' if lazy else ""
        return f'<img{cl}{extra} src="{_e(src)}" alt="{_e(alt)}"{ld}>'

    marca, producto = _g(c, "marca"), _g(c, "producto")
    dentro, claro, amb, uso, cie = c.get("dentro") or {}, c.get("claro") or {}, c.get("ambiente") or {}, c.get("uso") or {}, c.get("cierre") or {}
    alts = c.get("alts") or {}
    man = list(c.get("manifiesto") or [])
    macros = list(c.get("macros") or [])
    montado, estudio = foto("montado", 0), foto("claro", 1)
    despiece = int(fotogramas or 0) > 0

    # ficha de piezas
    ficha = "\n".join(f"      <li><b>{_e(p)}</b><span>{_e(d)}</span></li>" for p, d in (dentro.get("ficha") or []))

    # despiece (solo si hay fotogramas)
    sec_despiece = ""
    if despiece:
        sec_despiece = f"""  <!-- el despiece, limpio: solo el producto y una línea de progreso fina -->
  <section class="cap cap--despiece">
    <div class="cap__fijo">
      <canvas id="lienzo" aria-label="El producto se desmonta pieza a pieza al bajar"></canvas>
      <div class="progreso" aria-hidden="true"><span id="progreso"></span></div>
    </div>
  </section>

"""

    # macros
    sec_macros = ""
    for i, m in enumerate(macros[:3]):
        im = img(foto(f"macro_{i + 1}", i + 2), _g(m, "alt"), "", "hueco--sangre" if not fotos else "", hueco=f"macro {i + 1} del detalle")
        sec_macros += f"""  <section class="macro">
    {im}
    <div class="macro__texto revela"><h2 class="nombre nombre--medio">{_e(_g(m, "titulo"))}</h2><p class="linea">{_e(_g(m, "linea"))}</p></div>
  </section>
"""

    # ambiente (agua): vídeo, o la foto como fondo, o nada
    video = medios.get("video")
    fondo_amb = foto("uso", 5) if fotos else None
    sec_agua = ""
    enlace_agua = ""
    if video or fondo_amb:
        if video:
            poster = f' poster="{_e(montado)}"' if montado else ""
            medio = f'<video class="agua__video" src="{_e(video)}"{poster} muted loop playsinline preload="none"></video>'
        else:
            medio = f'<img class="agua__video" src="{_e(fondo_amb)}" alt="" loading="lazy">'
        sec_agua = f"""  <!-- ambiente -->
  <section class="agua" id="agua">
    {medio}
    <div class="macro__texto revela"><h2 class="nombre">{_e(_g(amb, "titulo"))}</h2><p class="linea">{_e(_g(amb, "linea"))}</p></div>
  </section>

"""
        enlace_agua = f'<a href="#agua">{_e(_g(amb, "titulo"))}</a>'

    # en claro / en uso / cierre
    im_claro = img(estudio, alts.get("claro", ""), ' style="--d:.25s"', "claro__reloj revela revela--zoom", hueco="producto sobre gris de estudio")
    im_uso = img(foto("uso", 5), _g(uso, "alt"), "", "revela revela--zoom", hueco="el producto en uso")
    im_cierre = img(montado, "", "", "cierre__reloj revela revela--zoom", hueco="producto de frente")
    im_portada = img(montado, alts.get("montado", ""), ' id="joya"', "joya", lazy=False, hueco="producto de frente sobre negro")

    nota = '\n    <p class="nota">Página de muestra. No es una web oficial.</p>' if muestra else ""
    robots = '\n<meta name="robots" content="noindex">' if muestra else ""
    frase1, frase2 = (man + ["", ""])[:2]
    titulo_doc = f"{producto} · {marca}" if producto and marca else (marca or producto)

    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_e(titulo_doc)}</title>{robots}
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..100,400..800&family=Hanken+Grotesk:wght@300;400;500;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="css/estilo.css?v={VERSION_CSS}">
</head>
<body data-fotogramas="{int(fotogramas or 0)}">
<header class="cabecera">
  <button class="cabecera__menu" type="button" aria-label="Abrir menú"><span></span>Menú</button>
  <a class="cabecera__marca" href="#portada">{_e(marca.upper())}</a>
  <a class="cabecera__enlace" href="#cierre">Encuéntralo</a>
</header>

<main>
  <!-- Capítulo 1 · el producto como joya: empieza en el detalle y se aleja al bajar -->
  <section class="cap cap--joya" id="portada">
    <div class="cap__fijo">
      {im_portada}
      <div class="cap__texto">
        <h1 class="nombre">{_e(producto)}</h1>
        <p class="linea">{_e(_g(c, "linea"))}</p>
      </div>
      <a class="bajar" href="#despiece" aria-label="Bajar al siguiente capítulo"><span aria-hidden="true">↓</span></a>
    </div>
  </section>

  <!-- Capítulo 2 · el título va en SU pantalla (nada de letra encima del despiece) -->
  <section class="titulo-cap" id="despiece">
    <div class="revela">
      <h2 class="nombre nombre--medio">{_e(_g(dentro, "titulo"))}</h2>
      <p class="linea">{_e(_g(dentro, "intro"))}</p>
    </div>
    <ol class="ficha revela-hijos">
{ficha}
    </ol>
  </section>
{sec_despiece}  <!-- Capítulo 3 · manifiesto sobre negro puro: solo texto -->
  <section class="manifiesto">
    <p class="encender">{_e(frase1)}<br>{_e(frase2)}</p>
    <p class="manifiesto__firma revela">{_e(c.get("firma"))}</p>
  </section>

  <!-- Capítulo 4 · en claro: rompe el negro a mitad de la página -->
  <section class="claro" id="acero">
    <h2 class="nombre nombre--claro revela">{_e(_g(claro, "titulo"))}</h2>
    <p class="linea linea--claro revela" style="--d:.15s">{_e(_g(claro, "linea"))}</p>
    {im_claro}
  </section>

  <!-- Capítulo 5 · detalles: una macro por pantalla, a sangre -->
{sec_macros}
{sec_agua}  <!-- Capítulo 7 · en uso: foto a un lado, texto al otro (sin pisarse) -->
  <section class="muneca">
    {im_uso}
    <div class="muneca__texto revela" style="--d:.2s">
      <h2 class="nombre nombre--medio">{_e(_g(uso, "titulo"))}</h2>
      <p class="linea">{_e(_g(uso, "linea"))}</p>
    </div>
  </section>

  <!-- Cierre -->
  <section class="cierre" id="cierre">
    {im_cierre}
    <h2 class="nombre nombre--medio revela" style="--d:.1s">{_e(_g(cie, "titulo"))}</h2>
    <a class="boton revela" style="--d:.25s" href="{_e(cie.get("enlace") or "#")}">{_e(_g(cie, "boton"))}</a>{nota}
  </section>
</main>
<footer class="pie">
  <span>{_e(titulo_doc)}</span>
  <nav><a href="#portada">Arriba</a><a href="#despiece">{_e(_g(dentro, "titulo"))}</a>{enlace_agua}</nav>
</footer>
<script src="https://unpkg.com/lenis@1.1.13/dist/lenis.min.js"></script>
<script src="js/app.js?v={VERSION_JS}"></script>
</body>
</html>
"""


# ------------------------------------------------------------------------------------------------ montar
def contar_fotogramas(carpeta) -> int:
    d = Path(carpeta) / "fotogramas"
    return len(list(d.glob("f_*.webp"))) if d.is_dir() else 0


def montar(carpeta, c: dict, medios: dict, fotogramas: int, muestra: bool) -> list[str]:
    """Copia la plantilla (css/js siempre; servir y .cmd solo si faltan) y escribe index.html. Devuelve avisos."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    for sub in ("css", "js"):  # de plantilla: se sobrescriben
        shutil.copytree(PLANTILLA / sub, carpeta / sub, dirs_exist_ok=True)
    for f in ("servir.py", "ABRIR_WEB.cmd", "CERRAR_WEB.cmd"):
        if not (carpeta / f).exists():
            shutil.copy2(PLANTILLA / f, carpeta / f)
    (carpeta / "index.html").write_text(render(c, medios, fotogramas, muestra), encoding="utf-8")

    avisos = []
    medios = medios or {}
    faltan = [s for s in SLOTS[:-1] if not medios.get(s)]
    if len(faltan) == len(SLOTS) - 1:
        avisos.append("no hay ninguna foto: la web sale solo con texto (pon las fotos del producto en assets/ y repite)")
    elif faltan:
        avisos.append("faltan fotos de: " + ", ".join(faltan) + " (se reutilizan otras)")
    if not medios.get("video"):
        avisos.append("sin vídeo de ambiente: la sección usa una foto de fondo" if any(medios.get(s) for s in SLOTS[:-1])
                      else "sin vídeo ni fotos: no hay sección de ambiente")
    if not fotogramas:
        avisos.append("sin despiece (fotogramas/ vacío): el capítulo del despiece no sale")
    return avisos
