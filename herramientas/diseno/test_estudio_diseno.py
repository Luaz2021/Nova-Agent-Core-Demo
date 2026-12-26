r"""Tests de estudio_diseno.py (carpetas, registro y gusto TEMPORALES: NOVA_DISENO_ALMACEN). Ejecutar:
  <PYTHON> "<...>\herramientas\diseno\test_estudio_diseno.py"      (o python -m unittest)
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
os.environ.setdefault("NOVA_DISENO_ESPERA", "0.25")   # 12/12: capturas con esperas cortas (la suite tardaba >6 min)
import estudio_diseno as ED  # noqa: E402
import paleta_imagenes as PI  # noqa: E402

REGISTRO_PRUEBA = {"webs": [{
    "proyecto": "webprevia", "fecha": "2026-11-01", "sector": "tostador", "display": "Archivo", "texto": "JetBrains Mono",
    "fondo": "#0A0807", "acento": "#FF6A1A", "mecanica": "particulas-de-producto",
    "momento": {"tipo": "webgl", "descripcion": "brasas tridimensionales de tueste que estallan al bajar por la mezcla de cafe"},
    "estructura": ["portada", "mezcla"], "tecnica": "three", "estado": "publicada"}]}
GUSTO_PRUEBA = """# Gusto de prueba
- Me gustan las webs con una sola luz calida y mucho aire alrededor del titular.
- Prefiero un momento de firma que salga del oficio y no efectos puestos porque si.

## Valoraciones (las añade `valorar`)
"""

IDEA = """# Idea
Nivel: normal
Negocio: Obrador de pan de masa madre en Lavapiés, con venta en mostrador y encargos para el fin de semana.
Esencia del oficio: Las manos que pliegan la masa, el cuenco de madera, el olor del horno a las cinco de la mañana y la harina en el aire.
Público: Vecinos del barrio y gente que busca pan de verdad, con reserva de hogazas para el sábado.
Idea: La masa madre respira y crece frente a la cámara y la web se despierta con ese mismo ritmo lento.
Real del cliente: La panadera, sus manos, el cuenco, el horno de piedra y las hogazas concretas del obrador.
Se generaría: Planos de ambientación con IA para la demo: harina en el aire, masa creciendo y mostrador al amanecer.

## Brief
Vende: Hogazas de masa madre por pieza y encargos para el fin de semana, horneadas cada madrugada en horno de piedra.
A quién: Vecinos de Lavapiés de 30 a 60 años que entran desde el móvil el viernes por la noche para reservar el pan del sábado.
Debe sentir: Que hay una panadera de verdad detrás y que el pan huele a horno antes de abrir.
Acción: Reservar una hogaza para recogerla en el mostrador.
"""


def png(ruta: Path, grande: bool = True) -> None:
    from PIL import Image
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if grande:
        r = random.Random(1)
        im = Image.new("RGB", (160, 160))
        im.putdata([(r.randrange(256), r.randrange(256), r.randrange(256)) for _ in range(160 * 160)])
    else:
        im = Image.new("RGB", (8, 8), (10, 10, 10))
    im.save(ruta)


def imagen_flow(ruta: Path, colores=("#F3EDE2", "#1A1612", "#2F6F4F"), cortes=(0.5, 0.8), variante: int = 0) -> None:
    """Imagen sintetica de Flow: tres bandas de color con un poco de ruido (los cortes varian por imagen para que no sean copias)."""
    from PIL import Image
    ruta.parent.mkdir(parents=True, exist_ok=True)
    r = random.Random(11 + variante)
    w = h = 120
    c1, c2 = int(h * (cortes[0] + 0.02 * variante)), int(h * (cortes[1] + 0.01 * variante))
    rgb = [tuple(int(x[i:i + 2], 16) for i in (1, 3, 5)) for x in colores]
    px = []
    for y in range(h):
        base = rgb[0] if y < c1 else rgb[1] if y < c2 else rgb[2]
        for _ in range(w):
            px.append(tuple(max(0, min(255, v + r.randint(-2, 2))) for v in base))
    im = Image.new("RGB", (w, h))
    im.putdata(px)
    im.save(ruta)


def medios_flow(carpeta: Path, imagenes: int = 4, videos: int = 0, colores=("#F3EDE2", "#1A1612", "#2F6F4F")) -> Path:
    medios = carpeta / "media"
    for i in range(imagenes):
        imagen_flow(medios / f"flow-{i + 1:02d}.png", colores, variante=i)
    for i in range(videos):
        (medios / f"video-{i + 1}.mp4").write_bytes(b"\x00" * 64)
        (medios / f"video-{i + 1}.webm").write_bytes(b"\x00" * 64)  # mismo nombre: cuenta como UN video
    return medios


FUENTES = ["https://www.awwwards.com/sites/obrador-uno", "Fotograma de la película Babette's Feast (cine)",
           "Fotografía de manos amasando de un libro de oficios", "https://www.siteinspire.com/websites/9999",
           "Panorama / zona_pruebas / web_navidad_claude https://example.com/navidad", "Plano de arquitectura de un horno de piedra, revista editorial"]
TIPOS = ["web", "fuera", "fuera", "web", "web", "fuera"]
CITAS = ["- Me gustan las webs con una sola luz calida y mucho aire alrededor del titular.",
         "- Prefiero un momento de firma que salga del oficio y no efectos puestos porque si."]


def referencias_md(d: Path, sin_capturas: bool = False, fuera: int = 3, todas_guardadas: bool = False) -> str:
    out = ["# Referencias"]
    for i in range(6):
        archivo = f"refs/r{i + 1}.png"
        if not sin_capturas:
            png(d / archivo)
        tipo = TIPOS[i] if fuera == 3 else ("fuera" if i < fuera else "web")
        fuente = f"Panorama zona_pruebas {i} https://example.com/{i}" if todas_guardadas else FUENTES[i]
        out.append(f"## Referencia {i + 1}\nTipo: {tipo}\nFuente: {fuente}\nCaptura: {archivo}\n"
                   f"Qué robo: el ritmo lento de la imagen {i + 1} y cómo respira el encuadre antes del corte\n"
                   f"Qué NO copio: su paleta y su tipografía, que no tienen nada que ver con el obrador {i + 1}\n")
    out.append("## Gusto del usuario que aplico\n" + "\n".join(CITAS) + "\n")
    return "\n".join(out)


BASE = [
    {"Composición": "producto-gigante", "Recordará": "El cuchillo parte la hogaza en dos cuando bajas y se ve la miga", "La foto enseña": "una hogaza abierta con la miga a la vista",
     "Idea": "El pan crece despacio como la masa madre en un cuenco de madera", "Paleta": "#1F2A44, #F2C14E, #E9EEF6", "Fondo": "#1F2A44",
     "Acento": "#F2C14E", "Display": "Bricolage Grotesque", "Texto": "Hanken Grotesk", "Movimiento": "Entradas lentas con inercia, nada rebota ni parpadea",
     "Mecánica": "video-scrub",
     "Firma tipo": "video", "Firma qué es": "El cuchillo corta la corteza y el vídeo a pantalla completa avanza con el scroll mostrando la miga abierta",
     "Firma por qué": "El corte de la hogaza es el gesto final del oficio",
     "Recorrido": "\n1. La corteza se abre bajo el cuchillo y se ve la miga\n2. El vídeo avanza con el scroll hasta el horno encendido\n3. La hogaza entera queda sobre la mesa de madera"},
    {"Composición": "carta-portada", "Recordará": "Pasas las hojas del recetario y la masa crece en cada una", "La foto enseña": "masa madre fermentando en el cuenco",
     "Idea": "Un recetario de papel con harina que se pasa hoja a hoja con la mano", "Paleta": "#F3EDE2, #2F6F4F, #1A1612", "Fondo": "#F3EDE2",
     "Acento": "#2F6F4F", "Display": "Young Serif", "Texto": "Manrope", "Movimiento": "Cambios de hoja con curva suave y sombra de contacto real",
     "Mecánica": "secuencia-fotogramas",
     "Firma tipo": "secuencia", "Firma qué es": "Cien fotogramas de masa fermentando sobre canvas que se hincha y respira mientras el visitante baja",
     "Firma por qué": "La fermentación es lo que hace distinto este obrador",
     "Recorrido": "\n1. Una mano pasa la primera hoja y aparece la masa recién hecha\n2. La masa crece fotograma a fotograma mientras baja el visitante\n3. La última hoja muestra el pan ya horneado y la reserva"},
    {"Composición": "escena-a-sangre", "Recordará": "El horno se enciende y las hogazas salen de la oscuridad", "La foto enseña": "hogazas saliendo del horno de piedra",
     "Idea": "Un taller nocturno donde solo se ve la luz del horno y el pan sale de la oscuridad", "Paleta": "#B8860B, #FF3D9A, #2B0F0A", "Fondo": "#B8860B",
     "Acento": "#FF3D9A", "Display": "Bebas Neue", "Texto": "Karla", "Movimiento": "Glitch solo en el pan estrella, el resto quieto y pesado",
     "Mecánica": "shader-distorsion",
     "Firma tipo": "webgl", "Firma qué es": "Una esfera de cristal líquido reacciona al ratón y deja flotar granos de sal alrededor",
     "Firma por qué": "La sal y el agua son los otros dos ingredientes del pan",
     "Recorrido": "\n1. Oscuridad total y un resplandor de brasas que se acerca\n2. La esfera de cristal se deforma al paso del ratón\n3. Los granos de sal flotan hasta posarse sobre el pan"},
]


def conceptos_md(cambios: dict | None = None) -> str:
    cambios = cambios or {}
    out = ["# Conceptos"]
    for i, base in enumerate(BASE):
        c = dict(base)
        c.setdefault("Imagen", f"conceptos/c{i + 1}.png")
        c.update(cambios.get(i, {}))
        out.append(f"## Concepto {i + 1}\n" + "\n".join(f"{k}: {v}" for k, v in c.items()) + "\n")
    return "\n".join(out)


ELECCION = """# Elección
Concepto elegido: 2
Decide: Nova

## Criterios
- Es el único concepto donde la masa y su fermentación son la protagonista de la web y encaja con el gusto del usuario
- La secuencia de fotogramas respira igual que la masa madre del obrador y no repite nada del registro de firmas
- El papel y la harina conectan con el público del barrio que reserva hogazas y dan el nivel que pide la web
- Riesgo: la hogaza en grande era lo seguro; el recetario que se pasa con la mano es lo que se recuerda del obrador
"""

DIRECCION = """# Dirección de arte
Fondo: #F3EDE2
Texto: #1A1612
Acento: #2F6F4F
Cuándo uso el acento: Solo en el botón de reservar y en el número del paso activo, nunca en titulares ni fondos.
Escala tipográfica: Display 9vw en la portada, h2 4vw, texto 18px con interlínea 1,6 y 62 caracteres de línea.
Luz: Luz lateral cálida de ventana al amanecer, sombras suaves y polvo de harina en el aire.
Etalonaje: Tonos crema y verde apagado, negros levantados, grano fino igual en todas las imágenes.
Se mueve: Las hojas del recetario, la masa y el titular de portada con inercia; todo con la misma curva.
No se mueve: Textos de carta, precios, formulario y pie; nada rebota ni parpadea.
Prohibidos aceptados: sí

## Estructura
Forma del relato: Proceso
- ¿Qué pan hacéis hoy? | Sección: la hornada | Maqueta: foto a sangre con la hogaza partida y el nombre encima
- ¿Cómo lo hacéis? | Sección: la masa madre | Maqueta: línea de tiempo vertical con cuatro horas de la noche
- ¿Quién amasa? | Sección: las manos | Maqueta: retrato partido con cita grande a la izquierda
- ¿Cómo reservo una hogaza? | Sección: reservar | Maqueta: formulario corto a media página sobre papel

## Color
- #F3EDE2 | Sale de: imagen P1 (la harina y el papel del mostrador) | Papel: fondo de toda la página | Por qué: es el crema de la harina y el papel de las fotos del obrador
- #1A1612 | Sale de: imagen P2 (la sombra del horno de piedra) | Papel: texto y líneas finas | Por qué: es el casi negro cálido de la boca del horno, no un negro puro
- #2F6F4F | Sale de: imagen P3 (el verde del paño de lino) | Papel: acento del botón de reservar | Por qué: es el único verde de las fotos, el del paño que cubre la masa
"""

PLANOS = """# Planos
Luz común: Luz lateral cálida de ventana al amanecer con sombras suaves y polvo de harina en el aire.

## Plano P1
Qué es: Masa madre creciendo en un cuenco de madera
Tipo: ia_demo
Medio: imagen
Prompt: Primer plano cenital de masa madre hinchada en un cuenco de madera, luz lateral cálida de ventana, polvo de harina flotando
Proporción: 16:9
Luz: Luz lateral cálida de ventana al amanecer

## Plano P2
Qué es: Fermentación acelerada de la masa en vídeo
Tipo: ia_demo
Medio: video
Prompt: Vídeo de fermentación acelerada de una masa de pan en un cuenco de madera, luz lateral cálida de ventana, sombras suaves
Proporción: 9:16
Luz: Luz lateral cálida y sombras suaves de la ventana

## Plano P3
Qué es: Las manos de la panadera plegando la masa
Tipo: real_cliente
Propuesta: Grabar a la panadera plegando la masa en su obrador, según acuerdo con el cliente
Sustituto: P1
Luz: Luz lateral cálida de ventana al amanecer
"""

MOMENTO = """# Momento de firma
Técnica: secuencia
Cambia en la imagen: Empieza con la masa pequeña en el cuenco, crece y se agrieta a cada paso y acaba en la hogaza abierta con la miga a la vista
Cómo se construye: Cien fotogramas webp extraídos con ffmpeg, pintados en un canvas con drawImage según el progreso del scroll con ScrollTrigger.
Versión móvil: 50 fotogramas más ligeros a 720 px de ancho y el canvas ocupa el alto de la pantalla.
Versión reduced motion: Se muestra un fotograma fijo del pan ya crecido y un fundido corto de 200 ms al entrar en la sección.
Sin WebGL: No usa WebGL; si el canvas falla se muestra la imagen estática del último fotograma.

## Técnicas
- T4 | Por qué: el arco es la boca del horno donde se cuece la masa madre del obrador | Dónde: portada | Receta: border-radius: 50% 50% 0 0 / 35% 35% 0 0
- T11 | Por qué: el pan se reserva por la mañana y el botón fijo acompaña a quien baja por la masa | Dónde: toda la página | Receta: una cápsula abajo a la derecha con el producto del momento
"""

WEB_BUENA = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Obrador</title><link href="https://fonts.googleapis.com/css2?family=Young+Serif&family=Manrope&display=swap" rel="stylesheet">
<style>:root{--d:"Young Serif",Georgia,serif}body{margin:0;background:#F3EDE2;color:#1A1612;font-family:"Manrope",system-ui,sans-serif}
h1{font-family:var(--d);font-size:14vw;line-height:.9;margin:0;padding:6vw 4vw}canvas{display:block;width:100%;height:60vh;background:#2F6F4F}#oficio{padding:6vw 4vw}
@media (prefers-reduced-motion:reduce){canvas{display:none}}</style></head><body>
<section id="inicio"><h1 data-tecnica="T11">Masa viva</h1><canvas id="c" data-tecnica="T4"></canvas></section>
<section id="oficio"><h2 style="font-family:var(--d)">Manos y harina</h2><p>Se pliega la masa a las cinco de la mañana.</p></section>
<script>const c=document.getElementById('c'),x=c.getContext('2d');function f(){x.fillStyle='#F3EDE2';x.fillRect(0,0,c.width,c.height);}
if(!matchMedia('(prefers-reduced-motion: reduce)').matches){addEventListener('scroll',f);}</script></body></html>"""

WEB_TRAMPA = """<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Trampa</title>
<style>body{margin:0;font-family:Inter,sans-serif}h1,h2{font-family:Inter,sans-serif}
.hero{background:linear-gradient(135deg,#7c3aed,#c026d3)}.fade-up{opacity:0;transform:translateY(30px)}</style></head><body>
<section class="fade-up hero"><h1>Bienvenidos a una experiencia única</h1></section>
<section class="fade-up"><div class="g"><div class="card"><h3>Uno</h3><p>Texto</p></div><div class="card"><h3>Dos</h3><p>Texto</p></div>
<div class="card"><h3>Tres</h3><p>Texto</p></div></div></section>
<section class="fade-up"><h2>Más cosas</h2><p>Descubre todo.</p></section>
<section class="fade-up"><h2>Contacto</h2><p>Hola</p></section></body></html>"""


SVG_LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 60"><path d="M10 50 L60 10 L110 50 Z" fill="{}"/></svg>'


def marca_buena(m: Path) -> None:
    """Carpeta de marca completa."""
    m.mkdir(parents=True, exist_ok=True)
    (m / "estrategia.md").write_text(
        "Posicionamiento: Para vecinos que quieren pan de verdad, el obrador es la panadería que hornea de noche, a diferencia del pan congelado\n"
        "La verdad del negocio: la misma masa madre desde hace años, alimentada a mano cada tarde\nEs: paciente, honesto, cálido\nNo es: fino, rápido, ruidoso\n",
        encoding="utf-8")
    frases = "\n".join(f"- Frase de prueba número {i} sobre la hogaza" for i in range(5))
    (m / "voz.md").write_text(f"Cómo habla: de tú, frases cortas y con datos del horno\nLema: Pan sin prisa\n\n## Diría\n{frases}\n\n## Nunca diría\n{frases}\n", encoding="utf-8")
    (m / "identidad.json").write_text(json.dumps({
        "origen": "estudio", "paleta": [{"hex": h, "porque": "sale de las fotos del obrador"} for h in ("#F3EDE2", "#1A1612", "#2F6F4F")],
        "fuentes": {"titulares": {"familia": "Young Serif"}, "texto": {"familia": "Manrope"}},
        "fotografia": {"luz": "lateral cálida de ventana", "encuadre": "primer plano"}, "movimiento": "lento como la masa que crece"}), encoding="utf-8")
    (m / "logo.svg").write_text(SVG_LOGO.format("#1A1612"), encoding="utf-8")
    (m / "logo_negativo.svg").write_text(SVG_LOGO.format("#F3EDE2"), encoding="utf-8")
    (m / "aplicaciones.md").write_text("- Web: portada y reservas\n- Bolsa de pan: logo y lema\n- Cartel de la hornada\n", encoding="utf-8")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_estudio_"))
        self.alm = self.tmp / "almacen"
        self.alm.mkdir()
        (self.alm / "gusto_usuario.md").write_text(GUSTO_PRUEBA, encoding="utf-8")
        (self.alm / "registro_firmas.json").write_text(json.dumps(REGISTRO_PRUEBA), encoding="utf-8")
        self._old = os.environ.get("NOVA_DISENO_ALMACEN")
        os.environ["NOVA_DISENO_ALMACEN"] = str(self.alm)
        self.p = self.tmp / "obrador"
        self.d = self.p / "diseno"
        self.d.mkdir(parents=True)  # proyecto que ya existia: el estudio se queda en su carpeta (las 3 carpetas: test_estudio_piezas.py)

    def tearDown(self):
        if self._old is None:
            os.environ.pop("NOVA_DISENO_ALMACEN", None)
        else:
            os.environ["NOVA_DISENO_ALMACEN"] = self._old
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cmd(self, *args) -> tuple[int, str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = ED.main(list(args))
            except SystemExit as e:
                code = int(e.code or 0)
        return code, buf.getvalue()

    def comprobar(self, esperado: int, texto: str = ""):
        code, out = self.run_cmd("comprobar", str(self.p))
        self.assertEqual(code, esperado, out)
        if texto:
            self.assertIn(texto, out)
        return out

    def escribir(self, nombre: str, contenido: str):
        (self.d / nombre).write_text(contenido, encoding="utf-8")
        if nombre == "conceptos.md":  # las imagenes de Flow que cita (`Imagen:`) existen de verdad
            for i, ruta in enumerate(re.findall(r"^Imagen:[ \t]*(\S+)", contenido, re.M)):
                if Path(ruta).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                    imagen_flow(self.d / ruta, variante=i)

    def laminas_falsas(self):
        """3 laminas png y su huella (como las deja `lamina`): para llegar a `eleccion` sin renderizar con Playwright."""
        for n in (1, 2, 3):
            png(self.d / "laminas" / f"concepto_{n}.png")
        (self.d / "laminas" / "laminas.json").write_text(json.dumps({"hash": ED.firma_conceptos(self.p, self.d)}), encoding="utf-8")

    def hasta(self, paso: str):
        """Inicia y valida con datos buenos todos los pasos ANTES de `paso`."""
        self.assertEqual(self.run_cmd("iniciar", str(self.p), "web para un obrador de pan de masa madre")[0], 0)
        for s in ED.PASOS[:ED.PASOS.index(paso)]:
            self.buenos(s)
            self.comprobar(0)

    def buenos(self, s: str):
        if s == "idea":
            self.escribir("idea.md", IDEA)
        elif s == "referencias":
            self.escribir("referencias.md", referencias_md(self.d))
        elif s == "conceptos":
            self.escribir("conceptos.md", conceptos_md())
        elif s == "eleccion":
            self.laminas_falsas()
            self.escribir("eleccion.md", ELECCION)
        elif s == "direccion_arte":
            self.escribir("direccion_arte.md", DIRECCION)
            marca_buena(self.p / "marca")
        elif s == "lista_planos":
            self.escribir("lista_planos.md", PLANOS)
        elif s == "momento_firma":
            self.escribir("momento_firma.md", MOMENTO)
        elif s == "construir":
            (self.p / "index.html").write_text(WEB_BUENA, encoding="utf-8")
            medios_flow(self.p, 4)


class TestPasos(Base):
    def test_paso_fuera_de_orden(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        code, out = self.run_cmd("comprobar", str(self.p), "--paso", "conceptos")
        self.assertEqual(code, 6, out)
        self.assertIn("FUERA DE ORDEN", out)
        self.assertEqual(self.run_cmd("critica", str(self.p))[0], 6)
        self.assertEqual(self.run_cmd("valorar", str(self.p), "--nota", "7", "--texto", "una valoración cualquiera")[0], 6)

    def test_archivo_vacio(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", "")
        self.comprobar(5, "vacío")

    def test_plantilla_sin_tocar(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.comprobar(5, "rellena la plantilla")

    def test_restos_de_plantilla(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA.replace("Público: Vecinos", "Público: TODO ... <texto> Vecinos"))
        out = self.comprobar(5, "Resto de plantilla")
        self.assertIn("TODO", out)

    def test_idea_generica(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA.replace("Idea: La masa madre respira y crece frente a la cámara y la web se despierta con ese mismo ritmo lento.",
                                              "Idea: Ofrecemos una experiencia única de calidad para todos nuestros clientes habituales"))
        self.comprobar(5, "frase de catálogo")
        self.escribir("idea.md", IDEA.replace("Idea: La masa madre respira y crece frente a la cámara y la web se despierta con ese mismo ritmo lento.",
                                              "Idea: Panadería artesanal extraordinaria madrileña"))
        self.comprobar(5, "menos de 8 palabras")

    def test_referencias_capturas_inexistentes(self):
        self.hasta("referencias")
        self.escribir("referencias.md", referencias_md(self.d, sin_capturas=True))
        self.comprobar(5, "no existe")
        png(self.d / "refs/r1.png", grande=False)
        self.escribir("referencias.md", referencias_md(self.d, sin_capturas=True).replace("refs/r1.png", "refs/r1.png"))
        self.comprobar(5, "pesa")

    def test_referencias_pocas_fuera(self):
        self.hasta("referencias")
        self.escribir("referencias.md", referencias_md(self.d, fuera=1))
        self.comprobar(5, "de tipo `fuera`")
        self.escribir("referencias.md", referencias_md(self.d, todas_guardadas=True))
        self.comprobar(5, "no salen del material guardado")

    def test_referencias_cita_inventada(self):
        self.hasta("referencias")
        self.escribir("referencias.md", referencias_md(self.d).replace(CITAS[1], "- Quiero una web con muchos efectos de neón por todas partes"))
        self.comprobar(5, "citas válidas")

    def test_tres_conceptos_misma_display(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Display": "Young Serif"}, 1: {"Display": "Young Serif"}, 2: {"Display": "Young Serif"}}))
        self.comprobar(5, "display no son distintas")

    def test_paletas_casi_iguales(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({1: {"Paleta": "#202B45, #F2C14F, #E9EEF6", "Fondo": "#202B45", "Acento": "#F2C14F"}}))
        out = self.comprobar(5)
        self.assertIn("casi iguales", out)

    def test_display_cliche(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({2: {"Display": "Playfair Display"}}))
        self.comprobar(5, "cliché")

    def test_inter_texto_sin_justificar(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Texto": "Inter"}}))
        self.comprobar(5, "Inter como texto sin justificar")
        self.escribir("conceptos.md", conceptos_md({0: {"Texto": "Inter", "Justificación del texto": "Se usa solo para precios y horarios por su legibilidad en tamaño pequeño"}}))
        self.comprobar(0)

    def test_concepto_choca_con_registro(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Display": "Archivo"}}))
        out = self.comprobar(7, "webprevia")
        self.assertIn("misma display", out)
        # paleta casi igual a la de la web del registro
        self.escribir("conceptos.md", conceptos_md({0: {"Paleta": "#0B0908, #FF6B1B, #F4EEE6", "Fondo": "#0B0908", "Acento": "#FF6B1B"}}))
        self.comprobar(7, "paleta casi igual")
        # mismo tipo de momento con descripcion parecida
        self.escribir("conceptos.md", conceptos_md({2: {"Firma qué es": "Brasas tridimensionales de tueste que estallan al bajar por la mezcla de pan"}}))
        self.comprobar(7, "mismo tipo de momento")

    def test_camino_feliz_hasta_eleccion(self):
        self.hasta("direccion_arte")
        reg = json.loads((self.alm / "registro_firmas.json").read_text(encoding="utf-8"))
        mi = [w for w in reg["webs"] if w["proyecto"] == "obrador"]
        self.assertEqual(len(mi), 1)
        self.assertEqual(mi[0]["estado"], "en_curso")
        self.assertEqual(mi[0]["display"], "Young Serif")
        code, out = self.run_cmd("estado", str(self.p))
        self.assertEqual(code, 0)
        self.assertIn("direccion_arte", out)
        self.assertTrue((self.d / "direccion_arte.md").exists())

    def test_eleccion_nova_sin_criterios_ligados(self):
        self.hasta("eleccion")
        self.escribir("eleccion.md", ELECCION.replace("masa", "cosa").replace("Masa", "Cosa"))
        self.comprobar(5, "no ligado")

    def test_camino_feliz_completo_y_cambiar(self):
        self.hasta("construir")
        self.buenos("construir")
        self.comprobar(0)
        cambiar = (self.p / "CAMBIAR_ANTES_DE_PUBLICAR.md").read_text(encoding="utf-8")
        self.assertIn("Plano P1", cambiar)
        self.assertIn("según acuerdo con el cliente", cambiar)
        self.assertIn("art. 50", cambiar)
        code, out = self.run_cmd("estado", str(self.p))
        self.assertIn("SIGUIENTE PASO 9/10: critica", out)

    def test_construir_sin_la_display(self):
        self.hasta("construir")
        (self.p / "index.html").write_text(WEB_BUENA.replace("Young+Serif", "Georgia").replace("Young Serif", "Georgia"), encoding="utf-8")
        self.comprobar(5, "Young Serif")


class TestCritica(Base):
    def web(self, html: str, nivel: str = "normal") -> None:
        self.d.mkdir(parents=True, exist_ok=True)
        (self.p / "index.html").write_text(html, encoding="utf-8")
        est = {"proyecto": "obrador", "pedido": "x", "pasos": {s: {"hecho": True} for s in ED.PASOS[:8]}, "rondas": [], "estado_final": "",
               "nivel": nivel}
        ED.guardar_estado(self.p, est)
        for nombre in ED.ARCHIVOS.values():
            (self.d / nombre).write_text("# paso hecho\n", encoding="utf-8")
        (self.d / "referencias.md").write_text(referencias_md(self.d), encoding="utf-8")
        (self.d / "direccion_arte.md").write_text(DIRECCION, encoding="utf-8")
        medios_flow(self.p, 4)

    def test_web_trampa_falla(self):
        self.web(WEB_TRAMPA, nivel="top")
        code, out = self.run_cmd("critica", str(self.p))
        self.assertEqual(code, 0, out)
        fallos = ED.cargar_estado(self.p)["rondas"][0]["fallos"]
        texto = " | ".join(fallos)
        for esperado in ("fade-up", "morado", "cliché", "tarjetas", "genéricas", "momento de firma", "prefers-reduced-motion", "mínimo es 8",
                         "no sale de las imágenes"):
            self.assertIn(esperado, texto, texto)
        self.assertTrue((self.d / "criticas" / "ronda1" / "hoja_1440.png").exists())
        self.assertTrue((self.d / "criticas" / "ronda1" / "hoja_390.png").exists())
        self.assertTrue((self.d / "critica_ronda1.md").exists())
        # rellenar no basta: la ronda tiene fallos automáticos
        self.rellenar(1)
        self.comprobar(5, "fallos automáticos")

    def rellenar(self, n: int, estado: str = "OK") -> None:
        ruta = self.d / f"critica_ronda{n}.md"
        t = ruta.read_text(encoding="utf-8")
        t = t.replace("Referencia A:\n", "Referencia A: 1\n").replace("Referencia B:\n", "Referencia B: 2\n")
        t = t.replace("Comparación A:\n", "Comparación A: Frente a la referencia 1 esta web tiene más aire y un ritmo más lento en el encuadre\n")
        t = t.replace("Comparación B:\n", "Comparación B: Frente a la referencia 2 falta contraste de escala en el titular de la portada\n")
        t = t.replace("Estado:\n", f"Estado: {estado}\n").replace("Nota:\n", "Nota: Revisado a mano en las tres hojas de contactos\n")
        t = t.replace("Correcciones:\n", "Correcciones: Ninguna pendiente tras revisar las hojas de contactos.\n")
        ruta.write_text(t, encoding="utf-8")

    def test_web_limpia_pasa_lo_automatico(self):
        self.web(WEB_BUENA)
        for f in ("referencias.md",):
            self.escribir(f, referencias_md(self.d))
        code, out = self.run_cmd("critica", str(self.p))
        self.assertEqual(code, 0, out)
        r = ED.cargar_estado(self.p)["rondas"][0]
        self.assertEqual(r["fallos"], [], out)
        self.comprobar(5, "INCOMPLETO")  # sin rellenar no pasa
        self.rellenar(1)
        self.comprobar(0, "VÁLIDO")
        self.assertEqual(ED.cargar_estado(self.p)["pasos"]["critica"]["hecho"], True)

    def test_tres_rondas_con_fallos(self):
        self.web(WEB_TRAMPA)
        for _ in range(3):
            self.assertEqual(self.run_cmd("critica", str(self.p))[0], 0)
        self.assertEqual(self.run_cmd("critica", str(self.p))[0], 6)
        est = ED.cargar_estado(self.p)
        self.assertEqual(est["estado_final"], "para enseñar al usuario con fallos marcados")
        self.rellenar(3)
        self.comprobar(5, "para enseñar al usuario con fallos marcados")
        self.assertFalse(ED.cargar_estado(self.p)["pasos"]["critica"]["hecho"])


class TestValorar(Base):
    def test_valorar_escribe_gusto_y_registro(self):
        self.hasta("critica")
        est = ED.cargar_estado(self.p)
        ED.marcar(est, "critica")
        ED.guardar_estado(self.p, est)
        code, out = self.run_cmd("valorar", str(self.p), "--nota", "8", "--gusto", "«El pan crece de verdad»", "--no-gusto", "La carta se queda corta",
                                 "--leccion", "Más escenas con la masa en primer plano", "--hecha-por", "Nova")
        self.assertEqual(code, 0, out)
        g = (self.alm / "gusto_usuario.md").read_text(encoding="utf-8")
        self.assertIn("### ", g)
        self.assertIn("· obrador · 8/10", g)
        for linea in ("- Ruta/URL: ", "· Hecha por: Nova", "- Le gustó: «El pan crece de verdad»", "- No le gustó: La carta se queda corta",
                      "- Momento de firma: secuencia: Cien fotogramas", "- Lección para la próxima: Más escenas"):
            self.assertIn(linea, g)
        self.assertTrue(g.index("## Valoraciones") < g.index("### "))
        reg = json.loads((self.alm / "registro_firmas.json").read_text(encoding="utf-8"))
        w = next(x for x in reg["webs"] if x["proyecto"] == "obrador")
        self.assertEqual((w["estado"], w["nota"]), ("valorada", 8))
        self.assertEqual(ED.cargar_estado(self.p)["pasos"]["valoracion"]["hecho"], True)

    def test_valorar_nota_texto_y_solo_texto(self):
        self.hasta("critica")
        est = ED.cargar_estado(self.p)
        ED.marcar(est, "critica")
        ED.guardar_estado(self.p, est)
        self.assertEqual(self.run_cmd("valorar", str(self.p), "--nota", "básica", "--texto", "Se ve con cara de IA y nada profesional")[0], 0)
        g = (self.alm / "gusto_usuario.md").read_text(encoding="utf-8")
        self.assertIn("· obrador · básica\n", g)
        self.assertIn("- Le gustó: Se ve con cara de IA y nada profesional (texto libre)", g)

    def test_sin_valoracion_estado_final(self):
        self.hasta("critica")
        est = ED.cargar_estado(self.p)
        ED.marcar(est, "critica")
        self.assertEqual(ED.estado_final(est), "esperando valoración del usuario")


GIF = "data:image/gif;base64,R0lGODlhAQABAIAAAAUEBAAAACwAAAAAAQABAAACAkQBADs="
CABECERA = '<!doctype html><html lang="es"><head><meta charset="utf-8"><title>t</title>'


def pagina_imgs(script: str) -> str:
    imgs = "".join(f'<img src="{GIF}" alt="" style="display:block;width:400px;height:300px;margin:300px 100px;background:#888">' for _ in range(6))
    return CABECERA + f"<style>body{{margin:0}}</style></head><body>{imgs}<script>{script}</script></body></html>"


PARALLAX_ESTATICO = pagina_imgs("")
PARALLAX_MOVIL = pagina_imgs("addEventListener('scroll',()=>{document.querySelectorAll('img').forEach(i=>{i.style.transform='translateY('+(scrollY*0.4)+'px)'})})")
MONTADOS = CABECERA + """<style>body{margin:0;min-height:2400px;font:20px sans-serif}.a,.b{position:absolute;left:100px;margin:0}.a{top:200px}.b{top:215px}</style></head><body>
<div class="a"><h2>Titular de la masa madre</h2></div><div class="b"><h2>Otro titular que lo pisa</h2></div>
<p style="position:absolute;top:1200px;left:50px">Texto suelto lejos de todo lo demás</p><footer style="position:absolute;top:2300px">Pie</footer></body></html>"""
GIGANTE_DETRAS = CABECERA + """<style>body{margin:0;min-height:2400px;font:20px sans-serif}</style></head><body>
<div aria-hidden="true" style="position:absolute;top:180px;left:0;font-size:200px;line-height:1;color:#ddd">MASA</div>
<div aria-hidden="true" style="position:absolute;top:600px;left:0;font-size:60px;line-height:1;color:#ddd">SAL</div>
<h2 style="position:absolute;top:200px;left:100px;margin:0">Titular de la masa madre</h2>
<p style="position:absolute;top:615px;left:100px;margin:0">Un texto de apoyo sobre la sal</p><footer style="position:absolute;top:2300px">Pie</footer></body></html>"""
HUECO_GRANDE = CABECERA + """</head><body style="margin:0;font:20px sans-serif"><section style="padding:40px"><h1>Portada</h1><p>Texto de inicio de la página con contenido real</p></section>
<section style="height:100vh"></section><section style="padding:40px"><h2>Final</h2><p>Texto de cierre del recorrido</p></section><footer style="padding:20px">Pie</footer></body></html>"""
PAGINA_NORMAL = CABECERA + "</head><body style=\"margin:0;font:20px sans-serif\">" + "".join(
    f'<section style="padding:60px 40px"><h2>Capítulo {i}</h2><p>Aquí pasa algo distinto en el capítulo {i} de la historia.</p></section>' for i in range(6)) \
    + "<footer style=\"padding:20px\">Pie</footer></body></html>"


def png_casi_uniforme(ruta: Path) -> None:
    from PIL import Image
    r = random.Random(3)
    im = Image.new("RGB", (300, 300))
    im.putdata([(120 + r.randrange(2),) * 3 for _ in range(300 * 300)])
    im.save(ruta)


class TestNuevos(Base):
    """Arreglos A-I de la sesion del 05/12 (estudio de diseno tras la prueba en seco)."""

    def registro(self, webs):
        (self.alm / "registro_firmas.json").write_text(json.dumps({"webs": webs}), encoding="utf-8")

    def sitio(self, html: str):
        self.p.mkdir(parents=True, exist_ok=True)
        (self.p / "index.html").write_text(html, encoding="utf-8")
        salida = self.p / "salida"
        salida.mkdir(exist_ok=True)
        return ED.revision_automatica(self.p, salida, None, None, detector=False, color=False)

    # ---- A. referencias
    def test_a_captura_casi_uniforme_rechazada(self):
        self.hasta("referencias")
        self.escribir("referencias.md", referencias_md(self.d))
        png_casi_uniforme(self.d / "refs/r1.png")
        self.assertGreater((self.d / "refs/r1.png").stat().st_size, ED.MIN_CAPTURA_BYTES)
        self.comprobar(5, "casi uniforme")

    def test_a_fuente_web_sin_url_falla_y_ficha_avisa(self):
        self.hasta("referencias")
        md = referencias_md(self.d).replace("https://www.siteinspire.com/websites/9999", "Una web de un estudio de Berlín que vi un día")
        self.escribir("referencias.md", md)
        self.comprobar(5, "no lleva una URL")
        self.escribir("referencias.md", referencias_md(self.d))
        out = self.comprobar(0)
        self.assertIn("captura la web premiada, la ficha solo como apoyo", out)

    def test_a_plantilla_explica_capturar(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.assertIn("capturar", ED.PLANTILLAS["referencias"])

    # ---- B. mensajes
    def test_b_todos_los_fallos_a_la_vez_7_gana_a_5(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Display": "Archivo"}, 1: {"Display": "Syne"}}))
        out = self.comprobar(7)
        self.assertIn("cliché", out)
        self.assertIn("[CHOQUE]", out)
        self.assertIn("webprevia · 2026-11-01", out)

    def test_b_plantilla_sin_tocar_un_solo_mensaje(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        out = self.comprobar(5, "rellena la plantilla en")
        self.assertIn("idea.md", out)
        self.assertNotIn("[FALLO]", out)

    def test_b_distancia_de_color_dice_valor_umbral_y_hex(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({1: {"Paleta": "#202B45, #F2C14F, #E9EEF6", "Fondo": "#202B45", "Acento": "#F2C14F"}}))
        out = self.comprobar(5, "umbral 18")
        self.assertIn("#1F2A44", out)
        self.assertIn("#202B45", out)
        self.assertRegex(out, r"distancia \d+\.\d")

    # ---- C. mecanica y recorrido
    def test_c_mecanicas_repetidas_entre_conceptos(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({1: {"Mecánica": "video-scrub"}}))
        self.comprobar(5, "mecánicas distintas")

    def test_c_mecanica_invalida_y_otra(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Mecánica": "efecto-wow"}}))
        self.comprobar(5, "Mecánica debe ser")
        self.escribir("conceptos.md", conceptos_md({0: {"Mecánica": "otra:amasado-en-camara-lenta"}}))
        self.comprobar(0)

    def test_c_mecanica_choca_con_las_5_mas_recientes(self):
        self.hasta("conceptos")
        webs = [{"proyecto": f"w{i}", "fecha": f"2026-11-0{i + 1}", "mecanica": "video-scrub" if i == 0 else "texto-cinetico"} for i in range(6)]
        self.registro(webs)  # la mas antigua (w0) usa video-scrub: ya no cuenta
        self.escribir("conceptos.md", conceptos_md())
        self.comprobar(0)
        self.setUp_estado_conceptos()
        webs[5]["mecanica"] = "video-scrub"  # una de las 5 recientes
        self.registro(webs)
        out = self.comprobar(7, "misma mecánica")
        self.assertIn("w5 · 2026-11-06", out)

    def setUp_estado_conceptos(self):
        # tras un comprobar(0) el paso conceptos queda hecho; para repetirlo volvemos a dejarlo pendiente
        est = ED.cargar_estado(self.p)
        est["pasos"].pop("conceptos", None)
        for p in ED.PASOS[ED.PASOS.index("eleccion"):]:
            est["pasos"].pop(p, None)
        ED.guardar_estado(self.p, est)

    def test_c_recorrido_generico_o_corto(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Recorrido": "\n1. Hero\n2. Servicios\n3. Contacto"}}))
        self.comprobar(5, "sección genérico")
        self.escribir("conceptos.md", conceptos_md({0: {"Recorrido": "\n1. La masa se abre bajo el cuchillo del maestro\n2. El pan entero queda sobre la mesa"}}))
        self.comprobar(5, "de 3 a 5")
        self.escribir("conceptos.md", conceptos_md({0: {"Recorrido": ""}}))
        self.comprobar(5, "falta el campo «Recorrido»")

    def test_c_fondos_todos_claros_avisa(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Paleta": "#FFFFFF, #F2C14E, #E9EEF6", "Fondo": "#FFFFFF"},
                                                   1: {"Paleta": "#E9C98A, #2F6F4F, #1A1612", "Fondo": "#E9C98A"},
                                                   2: {"Paleta": "#BFD9F2, #FF3D9A, #2B0F0A", "Fondo": "#BFD9F2"}}))
        out = self.comprobar(0)
        self.assertIn("[AVISO] Los 3 fondos son claros", out)

    def test_c_tipo_mascara_valido(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Firma tipo": "mascara"}}))
        self.comprobar(0)

    # ---- D. cliche
    def test_d_display_syne_y_nuevas_rechazadas(self):
        self.hasta("conceptos")
        for fuente in ("Syne", "Space Grotesk", "Fraunces", "Instrument Serif", "Clash Display"):
            self.escribir("conceptos.md", conceptos_md({2: {"Display": fuente}}))
            self.comprobar(5, "cliché")

    # ---- E. citas literales
    def test_e_cita_parafraseada_rechazada_y_comillas_ignoradas(self):
        self.hasta("referencias")
        parafrasis = "- Prefiero un momento de firma que nazca del oficio y no efectos puestos porque sí"
        self.escribir("referencias.md", referencias_md(self.d).replace(CITAS[1], parafrasis))
        self.comprobar(5, "Cita no literal")
        raras = ("- «Me gustan  las webs con una sola luz calida y mucho aire alrededor del titular.»\n"
                 "- “Prefiero un momento de firma que salga del oficio y no efectos puestos porque si.”")
        self.escribir("referencias.md", referencias_md(self.d).replace(CITAS[0] + "\n" + CITAS[1], raras))
        self.comprobar(0)

    # ---- F. falsos positivos
    def test_f_puntos_suspensivos_dentro_de_frase_permitidos(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA.replace("frente a la cámara y", "frente a la cámara... y"))
        self.comprobar(0)
        self.setUp_estado_idea()
        self.escribir("idea.md", IDEA.replace("Público: Vecinos", "Público: ...\nVecinos"))
        self.comprobar(5, "Resto de plantilla")

    def setUp_estado_idea(self):
        est = ED.cargar_estado(self.p)
        est["pasos"].pop("idea", None)
        ED.guardar_estado(self.p, est)

    def test_f_descubre_dentro_de_frase_si_y_al_inicio_no(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA.replace("Las manos que pliegan", "La panadera descubre cada día cómo las manos pliegan"))
        self.comprobar(0)
        self.setUp_estado_idea()
        self.escribir("idea.md", IDEA.replace("Idea: La masa", "Idea: Descubre cómo la masa"))
        self.comprobar(5, "«descubre»")

    def test_f_parallax_medido(self):
        fallos, oks, cap = self.sitio(PARALLAX_ESTATICO)
        self.assertFalse([x for x in fallos if "Parallax" in x], fallos)
        self.assertIsNotNone(cap["parallax"])
        self.assertEqual(cap["parallax"][0], 0)
        fallos, oks, cap = self.sitio(PARALLAX_MOVIL)
        self.assertTrue([x for x in fallos if "Parallax medido" in x], (fallos, cap["parallax"]))

    # ---- G. textos montados y huecos
    def test_g_textos_montados(self):
        fallos, _, cap = self.sitio(MONTADOS)
        mont = [x for x in fallos if "Textos montados" in x]
        self.assertTrue(mont, fallos)
        self.assertIn("Titular de la masa madre", mont[0])
        self.assertIn("tramo", mont[0])

    def test_g_enlaces_en_linea_del_mismo_titular_no_son_montados(self):
        # 12/12: falso positivo real («bodas» vs «mesas privadas» en un h2 con 3 enlaces que salta de linea)
        html = ("<!doctype html><html><head><meta charset=utf-8><style>body{margin:0;font:40px/1.1 serif}h2{width:420px;margin:60px}"
                "a{color:#222}</style></head><body><h2>Marco corta en <a href='#'>bodas</a>, en <a href='#'>empresas</a> y en "
                "<a href='#'>mesas privadas</a>.</h2><p style='height:2000px'>texto</p></body></html>")
        fallos, _, cap = self.sitio(html)
        self.assertFalse([x for x in fallos if "Textos montados" in x], (fallos, cap["montados"]))

    def test_g_palabra_gigante_aria_hidden_no_cuenta(self):
        fallos, _, cap = self.sitio(GIGANTE_DETRAS)
        self.assertFalse([x for x in fallos if "Textos montados" in x], fallos)

    def test_g_hueco_vacio_100vh_falla_y_pagina_normal_pasa(self):
        fallos, _, cap = self.sitio(HUECO_GRANDE)
        huecos = [x for x in fallos if "Hueco vacío" in x]
        self.assertTrue(huecos, fallos)
        self.assertRegex(huecos[0], r"\d\.\d\d vh")
        fallos, _, cap = self.sitio(PAGINA_NORMAL)
        self.assertFalse([x for x in fallos if "Hueco vacío" in x or "Textos montados" in x], fallos)

    # ---- H. critica
    def test_h_puntos_y_estricto(self):
        fallos, _, cap = self.sitio(PAGINA_NORMAL)
        self.assertEqual(cap["anchos"][1440], ED.TRAMOS)
        buf = self.p / "salida2"
        buf.mkdir()
        srv = ED.servir(self.p)
        try:
            cap = ED.capturar_paginas(self.p, buf, f"http://127.0.0.1:{srv.server_address[1]}", [0, 50, 100])
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(cap["anchos"][1440], 3)
        self.assertEqual(self.run_cmd("critica", str(self.p), "--puntos", "0,150")[0], 2)

    def test_h_estricto_sale_con_5(self):
        self.d.mkdir(parents=True, exist_ok=True)
        (self.p / "index.html").write_text(WEB_TRAMPA, encoding="utf-8")
        est = {"proyecto": "obrador", "pedido": "x", "pasos": {s: {"hecho": True} for s in ED.PASOS[:8]}, "rondas": [], "estado_final": ""}
        ED.guardar_estado(self.p, est)
        code, out = self.run_cmd("critica", str(self.p), "--estricto")
        self.assertEqual(code, 5, out)
        self.assertIn("critica", out)
        self.assertIn("directamente", out)

    # ---- I. BOM
    def test_i_plantillas_con_bom_y_lectura_con_bom(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.assertTrue((self.d / "idea.md").read_bytes().startswith(b"\xef\xbb\xbf"))
        (self.d / "idea.md").write_text(IDEA, encoding="utf-8-sig")
        self.comprobar(0)


class TestNivelYBrief(Base):
    """Metodo del disenador (06/12): nivel en idea.md, brief, biblioteca solo tras la idea."""

    def test_iniciar_apunta_al_metodo_local_y_no_nombra_la_biblioteca(self):
        code, out = self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.assertEqual(code, 0, out)
        self.assertIn("METODO_DISENADOR.md", out)
        self.assertIn(str(ED.METODO), out)
        self.assertNotIn("G:\\", out)
        self.assertNotIn("biblioteca", out.lower())
        plantilla = (self.d / "idea.md").read_text(encoding="utf-8-sig")
        self.assertIn("METODO_DISENADOR.md", plantilla)
        self.assertNotIn("biblioteca", plantilla.lower())
        self.assertIn("Nivel:", plantilla)
        self.assertIn("## Brief", plantilla)

    def test_estado_recuerda_el_metodo_y_el_nivel(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        code, out = self.run_cmd("estado", str(self.p))
        self.assertIn("METODO_DISENADOR.md", out)
        self.assertIn("nivel normal", out)

    def test_nivel_obligatorio_y_valido(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA.replace("Nivel: normal\n", ""))
        self.comprobar(5, "Falta el campo «Nivel»")
        self.escribir("idea.md", IDEA.replace("Nivel: normal", "Nivel: ultra"))
        self.comprobar(5, "no válido")

    def test_nivel_pro_rechazado_con_mensaje(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA.replace("Nivel: normal", "Nivel: pro"))
        out = self.comprobar(5, "«pro» ya no existe")
        self.assertIn("normal", out)
        self.assertIn("chill", out)

    def test_nivel_se_guarda_donde_los_demas_pasos_lo_leen(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        for nivel in ED.NIVELES:
            est = ED.cargar_estado(self.p)
            est["pasos"].pop("idea", None)
            ED.guardar_estado(self.p, est)
            self.escribir("idea.md", IDEA.replace("Nivel: normal", f"Nivel: {nivel.upper()}"))
            self.comprobar(0)
            self.assertEqual(ED.cargar_estado(self.p)["nivel"], nivel)
            self.assertEqual(ED.nivel_de(self.p), nivel)
        # sin idea.md valido manda el estado; sin nada, normal
        (self.d / "idea.md").write_text("# x\n", encoding="utf-8")
        self.assertEqual(ED.nivel_de(self.p), "premium")
        self.assertEqual(ED.nivel_de(self.tmp / "otro"), "normal")

    def test_brief_obligatorio_con_sus_cuatro_campos(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA[:IDEA.index("## Brief")])
        self.comprobar(5, "Falta la sección «Brief»")
        for campo, etiqueta in (("Vende", "Vende"), ("A quién", "A quién"), ("Debe sentir", "Debe sentir"), ("Acción", "Acción")):
            md = "\n".join(x for x in IDEA.splitlines() if not x.startswith(campo + ":")) + "\n"
            self.escribir("idea.md", md)
            self.comprobar(5, f"«{etiqueta}»")

    def test_biblioteca_antes_de_la_idea_falla(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        self.escribir("idea.md", IDEA + "\n## Biblioteca\n- Pieza X | Tomo: el ritmo de las secciones | Transformo: lo cambio por el reloj del obrador\n")
        self.comprobar(5, "DESPUÉS de validar la idea")

    def test_biblioteca_exige_tomo_y_transformo_por_elemento(self):
        self.hasta("referencias")
        base = referencias_md(self.d)
        self.escribir("referencias.md", base + "\n## Biblioteca\n- Receta de scroll horizontal | Tomo: la idea de recorrer la mesa de lado a lado\n")
        self.comprobar(5, "falta `Transformo:`")
        self.escribir("referencias.md", base + "\n## Biblioteca\n- Receta de scroll horizontal\n")
        self.comprobar(5, "falta `Tomo:` y `Transformo:`")
        self.escribir("referencias.md", base + "\n## Biblioteca\n")
        self.comprobar(5, "no tiene elementos")
        self.escribir("referencias.md", base + "\n## Biblioteca\n- Receta de scroll horizontal | Tomo: la idea de recorrer la mesa de lado a lado | "
                      "Transformo: lo convierto en una hoja de recetario que se pasa con la mano\n")
        out = self.comprobar(0)
        self.assertIn("SIGUIENTE PASO 3/10: conceptos", out)

    def test_la_biblioteca_se_recomienda_en_referencias_y_no_antes(self):
        self.hasta("referencias")
        code, out = self.run_cmd("estado", str(self.p))
        self.assertIn("biblioteca", out.lower())
        self.assertIn("`Tomo:`", out)


class TestColorDeLaDireccion(Base):
    """`## Color` de direccion_arte.md: paleta declarada con sale de / papel / por que."""

    def direccion(self, quitar: str = "", anadir: str = "", cambios: dict | None = None) -> str:
        md = DIRECCION
        for a, b in (cambios or {}).items():
            md = md.replace(a, b)
        if quitar:
            md = "\n".join(x for x in md.splitlines() if quitar not in x) + "\n"
        return md + anadir

    def test_falta_la_seccion_color(self):
        self.hasta("direccion_arte")
        self.escribir("direccion_arte.md", DIRECCION[:DIRECCION.index("## Color")])
        self.comprobar(5, "Falta la sección `## Color`")

    def test_minimo_de_colores_y_acento_incluido(self):
        self.hasta("direccion_arte")
        self.escribir("direccion_arte.md", self.direccion(quitar="verde del paño"))
        out = self.comprobar(5, "declara 2 colores")
        self.assertIn("Acento #2F6F4F no está en la sección `## Color`", out)

    def test_cada_color_lleva_sale_de_papel_y_por_que(self):
        self.hasta("direccion_arte")
        self.escribir("direccion_arte.md", self.direccion(cambios={"Sale de: imagen P3 (el verde del paño de lino)": "Sale de: "}))
        self.comprobar(5, "«Sale de» no dice de qué imagen")
        self.escribir("direccion_arte.md", self.direccion(cambios={"Papel: acento del botón de reservar": "Papel: "}))
        self.comprobar(5, "falta el «Papel»")
        self.escribir("direccion_arte.md", self.direccion(cambios={"Por qué: es el único verde de las fotos, el del paño que cubre la masa": "Por qué: elegante"}))
        self.comprobar(5, "«Por qué» demasiado corto")

    def test_neutros_puros_rechazados_y_azul_avisa(self):
        self.hasta("direccion_arte")
        extra = "- #000000 | Sale de: imagen P4 (el fondo) | Papel: texto | Por qué: negro de pantalla sin matiz de las fotos del obrador\n"
        self.escribir("direccion_arte.md", self.direccion(anadir=extra).replace("Excepciones:", ""))
        self.comprobar(5, "blanco, negro o gris puro")
        azul = "- #1F3A8A | Sale de: imagen P4 (un paño azul del fondo) | Papel: detalle | Por qué: el paño azul de la mesa aparece en dos de las fotos\n"
        self.escribir("direccion_arte.md", self.direccion(anadir=azul))
        marca_buena(self.p / "marca")
        out = self.comprobar(0)
        self.assertIn("es azul o morado", out)

    def test_excepcion_con_razon_corta_falla(self):
        self.hasta("direccion_arte")
        self.escribir("direccion_arte.md", self.direccion(anadir="Excepciones: #123456 = porque sí\n"))
        self.comprobar(5, "la razón tiene")


class TestMediosYColorAlConstruir(Base):
    """Minimos por nivel y color medido en `construir` y en `critica`."""

    def poner_nivel(self, nivel: str):
        self.escribir("idea.md", IDEA.replace("Nivel: normal", f"Nivel: {nivel}"))

    def construir(self, html: str = WEB_BUENA):
        (self.p / "index.html").write_text(html, encoding="utf-8")

    def test_normal_con_pocas_imagenes_falla_y_con_cuatro_pasa(self):
        self.hasta("construir")
        self.construir()
        medios_flow(self.p, 3)
        out = self.comprobar(5, "el mínimo es 4")
        self.assertIn("Nivel normal", out)
        self.assertIn("Genera 1 más en Flow", out)
        medios_flow(self.p, 4)
        out = self.comprobar(0)
        self.assertTrue((self.d / "color_informe.md").exists())
        self.assertIn("Informe de color", out)

    def test_no_cuentan_posters_ni_logos(self):
        self.hasta("construir")
        self.construir()
        medios_flow(self.p, 3)
        imagen_flow(self.p / "media" / "hero-poster.png")
        imagen_flow(self.p / "media" / "logo.png")
        self.comprobar(5, "hay 3 imágenes")

    def test_sin_carpeta_de_medios(self):
        self.hasta("construir")
        self.construir()
        self.comprobar(5, "no hay carpeta de medios")

    def test_minimos_por_nivel(self):
        esperado = {"normal": (4, 0), "chill": (6, 1), "top": (8, 2), "premium": (10, 3)}
        self.assertEqual({n: (ED.MIN_IMAGENES[n], ED.MIN_VIDEOS[n]) for n in ED.NIVELES}, esperado)
        self.hasta("construir")
        self.construir()
        for nivel, (ni, nv) in esperado.items():
            if nivel == "normal":
                continue
            self.poner_nivel(nivel)
            medios_flow(self.p, ni - 1, nv - 1 if nv else 0)
            out = self.comprobar(5, f"Nivel {nivel}: hay {ni - 1} imágenes")
            self.assertIn(f"el mínimo es {ni}", out)
            self.assertIn(f"hay {nv - 1} vídeos", out)
            shutil.rmtree(self.p / "media")

    def test_chill_con_lo_justo_pasa_y_top_exige_firma_en_el_codigo(self):
        self.hasta("construir")
        self.poner_nivel("chill")
        self.construir()
        medios_flow(self.p, 6, 1)
        self.comprobar(0)
        # top: 8 imagenes y 2 videos pero sin canvas ni video ni webgl -> falta el momento de firma
        est = ED.cargar_estado(self.p)
        est["pasos"].pop("construir", None)
        ED.guardar_estado(self.p, est)
        self.poner_nivel("top")
        shutil.rmtree(self.p / "media")
        medios_flow(self.p, 8, 2)
        self.construir(re.sub(r"<canvas.*?</canvas>|<script>.*?</script>", "", WEB_BUENA, flags=re.S))
        self.comprobar(5, "no hay momento de firma en el código")
        self.construir()
        self.comprobar(0)

    def test_premium_exige_firma_tambien_en_la_critica_pero_normal_no(self):
        html_sin_firma = re.sub(r"<canvas.*?</canvas>|<script>.*?</script>", "", WEB_BUENA, flags=re.S)
        self.p.mkdir(parents=True, exist_ok=True)
        (self.p / "index.html").write_text(html_sin_firma, encoding="utf-8")
        f_normal, o_normal = ED.analizar(self.p, None, "normal")
        f_top, _ = ED.analizar(self.p, None, "top")
        f_premium, _ = ED.analizar(self.p, None, "premium")
        self.assertFalse([x for x in f_normal if "momento de firma" in x], f_normal)
        self.assertTrue([x for x in f_top if "momento de firma" in x and "nivel top" in x])
        self.assertTrue([x for x in f_premium if "momento de firma" in x and "nivel premium" in x])
        self.assertTrue([x for x in o_normal if "no es obligatorio" in x])

    def test_color_declarado_que_no_sale_de_las_imagenes_falla(self):
        self.hasta("construir")
        self.construir()
        medios_flow(self.p, 4)
        azul = ("\n- #172A45 | Sale de: imagen P1 (la sombra) | Papel: fondo oscuro | Por qué: el azul noche de la bodega, lo vi en la referencia 2\n")
        self.escribir("direccion_arte.md", DIRECCION.replace("Excepciones:", "").rstrip("\n") + azul)
        out = self.comprobar(5, "Color declarado #172A45")
        self.assertIn("no casa con ninguna imagen ni con la marca", out)
        self.assertIn("Regenera las imágenes en Flow", out)
        self.assertIn("ajusta la paleta", out)

    def test_color_de_la_web_que_no_sale_de_las_imagenes_falla(self):
        self.hasta("construir")
        medios_flow(self.p, 4)
        web = WEB_BUENA.replace("</style>", "body{background:#172A45}.cta{background:#7FB3D5}.x{border:1px solid #172A45;background:#172A45}</style>")
        self.construir(web)
        out = self.comprobar(5, "Color de la web #172A45")
        self.assertIn("no sale de las imágenes ni de la marca ni de la paleta declarada", out)
        self.assertIn("#7FB3D5", out)
        informe = (self.d / "color_informe.md").read_text(encoding="utf-8")
        self.assertIn("FALLA", informe)
        self.assertIn("#172A45", informe)

    def test_marca_identidad_json_justifica_un_color(self):
        self.hasta("construir")
        medios_flow(self.p, 4)
        (self.p / "marca").mkdir(exist_ok=True)
        (self.p / "marca" / "identidad.json").write_text('{"acento": {"hex": "#7A1F28"}}', encoding="utf-8")
        self.construir(WEB_BUENA.replace("</style>", ".cta{background:#7A1F28}.y{color:#7A1F28}.z{border-color:#7A1F28}</style>"))
        self.comprobar(0)

    def test_excepcion_escrita_justifica_un_color_ajeno(self):
        self.hasta("construir")
        medios_flow(self.p, 4)
        self.construir(WEB_BUENA.replace("</style>", ".cta{background:#7FB3D5}.y{color:#7FB3D5}.z{border-color:#7FB3D5}</style>"))
        self.comprobar(5, "Color de la web #7FB3D5")
        est = ED.cargar_estado(self.p)
        est["pasos"].pop("construir", None)
        ED.guardar_estado(self.p, est)
        self.escribir("direccion_arte.md", DIRECCION + "Excepciones: #7FB3D5 = el celeste del enlace de WhatsApp que exige el cliente en el pie\n")
        self.comprobar(0)

    def test_critica_mide_color_y_medios(self):
        self.d.mkdir(parents=True, exist_ok=True)
        (self.p / "index.html").write_text(WEB_BUENA.replace("</style>", "body{background:#172A45}.a{background:#172A45}.b{background:#172A45}</style>"), encoding="utf-8")
        ED.guardar_estado(self.p, {"proyecto": "obrador", "pedido": "x", "pasos": {s: {"hecho": True} for s in ED.PASOS[:8]}, "rondas": [],
                                   "estado_final": "", "nivel": "chill"})
        (self.d / "direccion_arte.md").write_text(DIRECCION, encoding="utf-8")
        medios_flow(self.p, 4)
        code, out = self.run_cmd("critica", str(self.p))
        self.assertEqual(code, 0, out)
        fallos = " | ".join(ED.cargar_estado(self.p)["rondas"][0]["fallos"])
        self.assertIn("Color de la web #172A45", fallos)
        self.assertIn("Nivel chill: hay 4 imágenes", fallos)
        self.assertIn("hay 0 vídeos", fallos)
        self.assertTrue((self.d / "color_informe.md").exists())


class TestLaminasYEleccion(Base):
    """Laminas de concepto (`lamina`) y eleccion por color / efecto."""

    def llega_a_eleccion(self):
        self.hasta("eleccion")

    def test_lamina_sin_conceptos_falla_claro(self):
        self.run_cmd("iniciar", str(self.p), "web de un obrador de pan")
        code, out = self.run_cmd("lamina", str(self.p))
        self.assertEqual(code, 5, out)
        self.assertIn("conceptos.md", out)

    def test_lamina_con_conceptos_invalidos_o_sin_imagen(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Paleta": "#111111, #222222", "Display": ""}, 1: {"Imagen": ""}}).replace("Imagen: \n", "\n"))
        code, out = self.run_cmd("lamina", str(self.p))
        self.assertEqual(code, 5, out)
        self.assertIn("la paleta tiene 2 colores", out)
        self.assertIn("falta «Display»", out)
        self.assertIn("falta «Imagen»", out)
        self.escribir("conceptos.md", conceptos_md({2: {"Imagen": "conceptos/no_existe.png"}}))
        (self.d / "conceptos" / "no_existe.png").unlink()
        code, out = self.run_cmd("lamina", str(self.p))
        self.assertEqual(code, 5, out)
        self.assertIn("no existe", out)
        self.assertIn("Genera la imagen en Flow", out)
        self.assertFalse((self.d / "laminas" / "concepto_1.png").exists())

    def test_conceptos_sin_campo_imagen_falla_el_paso(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", re.sub(r"^Imagen: .*\n", "", conceptos_md(), flags=re.M))
        self.comprobar(5, "falta el campo «Imagen»")
        self.escribir("conceptos.md", conceptos_md({0: {"Imagen": "conceptos/c1.txt"}}))
        self.comprobar(5, "no es un archivo de imagen")

    def test_lamina_sin_playwright_da_error_claro(self):
        from unittest import mock
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md())
        with mock.patch.dict(sys.modules, {"playwright.sync_api": None}):
            code, out = self.run_cmd("lamina", str(self.p))
        self.assertEqual(code, 5, out)
        self.assertIn("Playwright no está instalado", out)

    def test_lamina_genera_los_tres_png_y_eleccion_los_exige(self):
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            self.skipTest("Playwright no está instalado")
        from unittest import mock

        from PIL import Image
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"Paleta por qué": "El crema sale de la harina de P1 y el azul de la sombra del horno de P2"}}))
        self.comprobar(0)
        # sin red: las fuentes no cargan y la lámina lo dice (no fallar por ello)
        with mock.patch.object(ED, "url_fuentes", return_value=("", ["Bricolage Grotesque", "Hanken Grotesk"])):
            code, out = self.run_cmd("lamina", str(self.p))
        self.assertEqual(code, 0, out)
        self.assertIn("AVISO", out)
        self.assertIn("NO muestra la tipografía real", out)
        for n in (1, 2, 3):
            ruta = self.d / "laminas" / f"concepto_{n}.png"
            self.assertTrue(ruta.exists(), out)
            with Image.open(ruta) as im:
                self.assertEqual(im.size, (1440, 900))
            self.assertGreater(ruta.stat().st_size, 5 * 1024)
        meta = json.loads((self.d / "laminas" / "laminas.json").read_text(encoding="utf-8"))
        self.assertFalse(meta["fuentes_ok"])
        # el paso eleccion ya valida
        self.escribir("eleccion.md", ELECCION)
        self.comprobar(0, "VÁLIDO")

    def test_eleccion_no_valida_sin_laminas_ni_con_laminas_viejas(self):
        self.llega_a_eleccion()
        self.escribir("eleccion.md", ELECCION)
        self.comprobar(5, "Faltan las láminas de concepto")
        self.laminas_falsas()
        self.comprobar(0)
        # cambia un concepto despues de generar las laminas: hay que rehacerlas
        est = ED.cargar_estado(self.p)
        est["pasos"].pop("eleccion", None)
        ED.guardar_estado(self.p, est)
        self.escribir("conceptos.md", conceptos_md({1: {"Display": "Young Serif Alternativa"}}))
        self.comprobar(5, "no corresponden a los conceptos actuales")

    def test_eleccion_mixta_compone_el_concepto(self):
        self.llega_a_eleccion()
        self.laminas_falsas()
        self.escribir("eleccion.md", ELECCION.replace("Decide: Nova", "Color del concepto: 1\nEfecto del concepto: 3\nDecide: Nova"))
        out = self.comprobar(0)
        self.assertIn("rehaz la lámina combinada", out)
        c = ED.concepto_elegido(self.p, self.d)
        self.assertEqual(c["fondo"], "#1F2A44")                 # color: concepto 1
        self.assertEqual(c["acento"], "#F2C14E")
        self.assertEqual(c["firma tipo"], "webgl")              # efecto: concepto 3
        self.assertEqual(c["mecanica"], "shader-distorsion")
        self.assertEqual(c["display"], "Young Serif")           # tipografia: concepto elegido (2)
        reg = json.loads((self.alm / "registro_firmas.json").read_text(encoding="utf-8"))
        w = next(x for x in reg["webs"] if x["proyecto"] == "obrador")
        self.assertEqual((w["fondo"], w["momento"]["tipo"]), ("#1F2A44", "webgl"))

    def test_eleccion_solo_color_o_solo_efecto_y_valores_invalidos(self):
        self.llega_a_eleccion()
        self.laminas_falsas()
        self.escribir("eleccion.md", ELECCION.replace("Decide: Nova", "Color del concepto: 7\nDecide: Nova"))
        self.comprobar(5, "Color del concepto debe ser 1, 2 o 3")
        self.escribir("eleccion.md", ELECCION.replace("Decide: Nova", "Efecto del concepto: 3\nDecide: Nova"))
        self.comprobar(0)
        c = ED.concepto_elegido(self.p, self.d)
        self.assertEqual(c["fondo"], "#F3EDE2")                 # color: el concepto entero (2)
        self.assertEqual(c["firma tipo"], "webgl")

    def test_direccion_de_arte_sigue_el_color_del_concepto_mixto(self):
        self.llega_a_eleccion()
        self.laminas_falsas()
        self.escribir("eleccion.md", ELECCION.replace("Decide: Nova", "Color del concepto: 1\nDecide: Nova"))
        self.comprobar(0)
        # DIRECCION usa el fondo del concepto 2 (#F3EDE2) y ahora el color es el del 1 (#1F2A44): no coincide
        self.escribir("direccion_arte.md", DIRECCION)
        self.comprobar(5, "no coincide con el del concepto elegido")


class TestCapturar(unittest.TestCase):
    """`capturar` contra un http.server local (sin red externa)."""

    NORMAL = ('<!doctype html><html><head><meta charset="utf-8"><title>{titulo}</title><style>body{{margin:0;font:40px sans-serif}}'
              '.a{{height:300px;background:linear-gradient(90deg,#c0392b,#2980b9)}}.b{{height:300px;background:#f1c40f}}'
              '.c{{height:300px;background:#2c3e50;color:#fff}}</style></head><body>{extra}<div class="a"><h1>Estudio Uno de diseño con carácter</h1></div>'
              '<div class="b"></div><div class="c"><p>Texto largo para llenar la pantalla</p></div></body></html>')

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="test_capturar_"))
        web = cls.tmp / "web"
        web.mkdir()
        (web / "normal.html").write_text(cls.NORMAL.format(titulo="Estudio Uno", extra=""), encoding="utf-8")
        (web / "bloqueo.html").write_text(cls.NORMAL.format(titulo="Just a moment...", extra=""), encoding="utf-8")
        (web / "vacia.html").write_text("<!doctype html><html><head><title>Hola</title></head><body style='background:#fff'></body></html>", encoding="utf-8")
        cookies = '<div id="ck" style="position:fixed;inset:0;background:#fff;z-index:9"><button onclick="document.getElementById(\'ck\').remove()">Aceptar todo</button></div>'
        (web / "cookies.html").write_text(cls.NORMAL.format(titulo="Con cookies", extra=cookies), encoding="utf-8")
        cls.srv = ED.servir(web)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def capturar(self, nombre: str, pagina: str):
        carpeta = self.tmp / "proyecto"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ED.main(["capturar", str(carpeta), nombre, f"{self.base}/{pagina}"])
        return code, buf.getvalue(), carpeta / "diseno" / "refs" / f"{nombre}.png"

    def test_pagina_normal_se_guarda_a_1440x900(self):
        from PIL import Image
        code, out, ruta = self.capturar("normal", "normal.html")
        self.assertEqual(code, 0, out)
        self.assertTrue(ruta.exists())
        self.assertEqual(Image.open(ruta).size, (1440, 900))

    def test_bloqueo_por_titulo_sale_5_y_no_guarda(self):
        code, out, ruta = self.capturar("bloq", "bloqueo.html")
        self.assertEqual(code, 5, out)
        self.assertIn("just a moment", out.lower())
        self.assertFalse(ruta.exists())

    def test_captura_uniforme_sale_5(self):
        code, out, ruta = self.capturar("vacia", "vacia.html")
        self.assertEqual(code, 5, out)
        self.assertIn("uniforme", out)
        self.assertFalse(ruta.exists())

    def test_cierra_el_banner_de_cookies(self):
        code, out, ruta = self.capturar("cook", "cookies.html")
        self.assertEqual(code, 0, out)
        self.assertIn("Aceptar todo", out)

    def test_url_no_valida_sale_2(self):
        carpeta = self.tmp / "proyecto"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = ED.main(["capturar", str(carpeta), "x", "ftp://algo"])
        self.assertEqual(code, 2)


CANVAS_BASE = CABECERA + """<style>body{margin:0;min-height:2400px;font:20px sans-serif}h1{position:absolute;top:200px;left:100px;margin:0;font-size:48px}
canvas{position:absolute;top:180px;width:600px;height:120px}</style></head><body>
<h1>Titular de la masa madre</h1>
<canvas id="c" width="600" height="120" style="left:{izq}px"></canvas>
<script>const c=document.getElementById('c').getContext('2d');if({pinta}){c.fillStyle='#c0392b';c.fillRect(0,0,600,120)}</script>
<footer style="position:absolute;top:2300px">Pie</footer></body></html>"""
COOKIES_RECHAZAR_HTML = CABECERA + """<style>body{margin:0;min-height:2400px;font:20px sans-serif}#ck{position:fixed;inset:0;background:#fff;z-index:9}</style></head><body>
<div id="ck"><button onclick="window.__rechazado=1;document.getElementById('ck').remove()">Rechazar todo</button>
<button onclick="window.__aceptado=1;document.getElementById('ck').remove()">Aceptar</button></div>
<h1>Contenido bajo el aviso</h1><footer style="position:absolute;top:2300px">Pie</footer></body></html>"""


class TestMejorasCriticaYEleccion(Base):
    """06/12: la critica ve lo que tapa un canvas, rechaza cookies antes de capturar y Nova elige sola."""

    def sitio(self, html: str):
        self.p.mkdir(parents=True, exist_ok=True)
        (self.p / "index.html").write_text(html, encoding="utf-8")
        salida = self.p / "salida"
        salida.mkdir(exist_ok=True)
        return ED.revision_automatica(self.p, salida, None, None, detector=False, color=False)

    def test_b_canvas_opaco_sobre_titular_falla(self):
        fallos, _, cap = self.sitio(CANVAS_BASE.replace("{izq}", "90").replace("{pinta}", "true"))
        tap = [x for x in fallos if "texto tapado por canvas" in x]
        self.assertTrue(tap, (fallos, cap["tapados"]))
        self.assertIn("Titular de la masa madre", tap[0])

    def test_b_canvas_al_lado_pasa(self):
        fallos, oks, cap = self.sitio(CANVAS_BASE.replace("{izq}", "800").replace("{pinta}", "true"))
        self.assertFalse([x for x in fallos if "texto tapado" in x], fallos)
        self.assertTrue([x for x in oks if "tapa un titular" in x], oks)

    def test_b_canvas_transparente_encima_pasa(self):
        fallos, _, cap = self.sitio(CANVAS_BASE.replace("{izq}", "90").replace("{pinta}", "false"))
        self.assertFalse([x for x in fallos if "texto tapado" in x], (fallos, cap["tapados"]))

    def test_b_fraccion_distinta(self):
        from PIL import Image
        a, b = Image.new("RGB", (20, 20), (10, 10, 10)), Image.new("RGB", (20, 20), (200, 10, 10))
        self.assertEqual(ED.fraccion_distinta(a, a), 0.0)
        self.assertEqual(ED.fraccion_distinta(a, b), 1.0)

    def test_b_cookies_rechazar_se_pulsa_antes_de_capturar(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            nav = pw.chromium.launch()
            try:
                pag = nav.new_page(viewport={"width": 800, "height": 600})
                pag.set_content(COOKIES_RECHAZAR_HTML)
                self.assertEqual(ED.cerrar_cookies(pag, aceptar=False), "Rechazar todo")
                self.assertTrue(pag.evaluate("window.__rechazado === 1 && !window.__aceptado"))
            finally:
                nav.close()
        fallos, oks, cap = self.sitio(COOKIES_RECHAZAR_HTML)
        self.assertEqual(cap["cookies"], "Rechazar todo")
        self.assertTrue([x for x in oks if "cookies rechazado" in x or "cookies" in x.lower()], oks)

    def test_a_plantilla_eleccion_pide_decide_nova_y_criterios(self):
        txt = ED.PLANTILLAS["eleccion"]
        self.assertIn("Decide: Nova", txt)
        self.assertIn("## Criterios", txt)
        self.assertIn("gusto_usuario.md", txt)
        self.assertNotRegex(txt + ED.GUIAS["eleccion"], r"(?i)espera a que|para y espera|parar y esperar|no sigas hasta")

    def test_composicion_repetida_y_foto_ajena(self):
        """22/12: la composicion de una web reciente choca (7), la foto tiene que ensenar lo que se vende."""
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md({0: {"La foto enseña": "un chorro de aceite en la sartén"}}))
        self.assertIn("la foto enseña", self.comprobar(5))
        reg = ED.cargar_registro()
        reg["webs"][0]["composicion"] = "producto-gigante"
        ED.guardar_registro(reg)
        self.escribir("conceptos.md", conceptos_md())
        self.assertIn("misma composición de portada", self.comprobar(7, "webprevia"))

    def test_capas_de_una_escena_fija_no_son_tarjetas(self):
        escena = ".e{position:sticky;top:0} .capa {\n inset:0; position: absolute } .tarjeta{position:relative}"
        self.assertTrue(ED.capas_de_escena(("foto", "capa"), escena))
        self.assertFalse(ED.capas_de_escena(("tarjeta",), escena))
        self.assertFalse(ED.capas_de_escena(("capa",), ".capa{position:absolute}"))          # sin escena fija
        self.assertFalse(ED.capas_de_escena(("capa",), ".e{position:sticky} .capa img{position:absolute}"))   # solo un hijo

    def test_chill_pide_que_cambie_la_imagen_y_normal_no(self):
        self.hasta("momento_firma")
        sin = "\n".join(x for x in MOMENTO.splitlines() if not x.startswith("Cambia en la imagen"))
        self.escribir("momento_firma.md", sin)
        est = ED.cargar_estado(self.p)
        for nivel, pide in (("chill", True), ("normal", False)):
            est["nivel"] = nivel
            (self.d / "idea.md").write_text(IDEA.replace("Nivel: normal", f"Nivel: {nivel}"), encoding="utf-8")
            self.assertEqual(pide, any("Cambia en la imagen" in m for m, _ in ED.v_momento(self.p, self.d, est)[0]), nivel)

    def test_eleccion_sin_riesgo_falla(self):
        self.hasta("eleccion")
        self.laminas_falsas()
        self.escribir("eleccion.md", "\n".join(x for x in ELECCION.splitlines() if "Riesgo:" not in x) + "\n")
        self.assertIn("qué arriesga", self.comprobar(5))

    def test_a_criterios_sin_gusto_registro_o_nivel_fallan(self):
        self.hasta("eleccion")
        self.laminas_falsas()
        sin = ELECCION.replace(" y encaja con el gusto del usuario", "").replace(" y no repite nada del registro de firmas", "").replace(" y dan el nivel que pide la web", "")
        self.escribir("eleccion.md", sin)
        self.comprobar(5, "no se ligan")
        self.escribir("eleccion.md", ELECCION)
        self.comprobar(0)

    def test_a_decide_usuario_sigue_valiendo(self):
        self.hasta("eleccion")
        self.laminas_falsas()
        self.escribir("eleccion.md", ELECCION.replace("Decide: Nova", "Decide: El usuario"))
        self.comprobar(0)


WEB_PLANTILLA = """<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Surco</title>
<style>h1{font-family:"Young Serif",serif}@media (prefers-reduced-motion:reduce){video{display:none}}</style></head><body>
<header class="cabecera"><a href="#" class="logo">SURCO</a><nav><a href="#a">Cabina</a><a href="#b">Oficio</a>
<a href="#c" class="cab-cta">Apartar disco</a></nav></header>
<main><section class="portada"><video autoplay muted loop playsinline src="media/giro.mp4"></video><img src="media/p1.png" alt="Disco">
<h1>Saca el disco</h1><a class="btn-principal" href="#c">Ver cubeta</a></section>
<section id="a"><h2>Cabina</h2><canvas id="cab"></canvas></section><section id="c"><h2>Reserva</h2><p>Apartamos el disco 48 horas.</p></section></main>
<div id="cursor-disco"></div>
<script>const cur=document.getElementById('cursor-disco');addEventListener('pointermove',e=>{cur.style.left=e.clientX+'px'});
const cab=document.getElementById('cab');addEventListener('scroll',()=>cab.getContext('2d'));</script></body></html>"""


class TestPremium0612(Base):
    """06/12 (pruebas reales taller_bicis y vinilos_premium): portada interactiva en premium, familia de fondo frente al
    registro y titulares estrechos en mayúsculas como cliché premium."""

    def web(self, html: str):
        self.p.mkdir(parents=True, exist_ok=True)
        (self.p / "index.html").write_text(html, encoding="utf-8")

    def portada(self, nivel: str = "premium"):
        f, o = ED.analizar(self.p, None, nivel)
        return [x for x in f if "portada" in x.lower()], [x for x in o if "Portada interactiva" in x]

    def test_premium_portada_de_plantilla_falla_y_normal_no(self):
        self.web(WEB_PLANTILLA)
        malos, _ = self.portada("premium")
        self.assertTrue(malos, "la cabecera de plantilla sobre foto/vídeo en bucle debería fallar en premium")
        self.assertIn("portada es estática", malos[0])
        self.assertIn("cabecera de plantilla", malos[0])
        self.assertFalse(self.portada("normal")[0])
        self.assertFalse(self.portada("top")[0])

    def test_cursor_global_y_canvas_fuera_de_la_portada_no_cuentan(self):
        # el cursor escucha pointermove y hay un canvas con scroll, pero nada apunta a la portada
        self.web(WEB_PLANTILLA)
        a = ED.Arbol()
        a.feed(WEB_PLANTILLA)
        ok, senales, cab = ED.portada_interactiva(a, "", re.search(r"<script>(.*?)</script>", WEB_PLANTILLA, re.S)[1])
        self.assertFalse(ok, senales)
        self.assertTrue(cab)

    def test_portada_con_canvas_pasa(self):
        self.web(WEB_BUENA)
        malos, buenos = self.portada()
        self.assertFalse(malos, malos)
        self.assertTrue(buenos and "canvas en la portada" in buenos[0], buenos)

    def test_portada_con_js_de_puntero_que_apunta_a_ella_pasa(self):
        js = "<script>const h=document.querySelector('.portada');h.addEventListener('pointermove',e=>{h.style.setProperty('--x',e.clientX)});</script>"
        self.web(WEB_PLANTILLA.replace("</body>", js + "</body>"))
        malos, buenos = self.portada()
        self.assertFalse(malos, malos)
        self.assertIn(".portada", buenos[0])
        self.assertIn("cabecera de plantilla", buenos[0])  # pasa, pero se avisa

    def test_portada_con_animation_timeline_pasa(self):
        css = ".portada img{animation:sube linear both;animation-timeline:view()}"
        self.web(WEB_PLANTILLA.replace("<style>", "<style>" + css))
        malos, buenos = self.portada()
        self.assertFalse(malos, malos)
        self.assertIn("animation-timeline", buenos[0])

    def test_construir_premium_con_portada_estatica_falla(self):
        self.web(WEB_PLANTILLA)
        (self.d).mkdir(parents=True, exist_ok=True)
        (self.d / "idea.md").write_text(IDEA.replace("Nivel: normal", "Nivel: premium"), encoding="utf-8")
        f, _ = ED.v_construir(self.p, self.d, {})
        self.assertTrue([m for m, _ in f if "portada es estática" in m], f)

    def test_momento_premium_exige_portada_interactiva(self):
        self.hasta("momento_firma")
        self.escribir("idea.md", IDEA.replace("Nivel: normal", "Nivel: premium"))
        self.escribir("momento_firma.md", MOMENTO)
        self.comprobar(5, "Portada interactiva (obligatoria en premium)")
        self.escribir("momento_firma.md", MOMENTO.replace("\n## Técnicas", "Portada interactiva: Una hogaza grande sobre la mesa, sin más gesto que la luz.\n\n## Técnicas"))
        self.comprobar(5, "no dice a qué reacciona")
        self.escribir("momento_firma.md", MOMENTO.replace("\n## Técnicas", "Portada interactiva: La masa en el cuenco se hunde y respira bajo el puntero y se levanta al hacer scroll.\n\n## Técnicas"))
        self.comprobar(0)

    def test_momento_normal_no_pide_portada_interactiva(self):
        self.hasta("momento_firma")
        self.escribir("momento_firma.md", MOMENTO)
        self.comprobar(0)

    def oscuras(self, n=4):
        self.registro([{"proyecto": f"osc{i}", "fecha": f"2026-12-0{i + 1}", "fondo": "#120E0C"} for i in range(n)])

    def test_eleccion_falla_si_repite_la_familia_oscura_del_registro(self):
        self.hasta("eleccion")
        self.laminas_falsas()
        self.oscuras()
        self.escribir("eleccion.md", ELECCION.replace("Concepto elegido: 2", "Concepto elegido: 1"))
        out = self.comprobar(5, "es oscuro y 4 de las 4")
        self.assertIn("Repite familia", out)

    def test_eleccion_con_repite_familia_justificada_pasa(self):
        self.hasta("eleccion")
        self.laminas_falsas()
        self.oscuras()
        just = "- Repite familia: el obrador trabaja de noche y la masa madre sale de la oscuridad del horno de piedra\n"
        self.escribir("eleccion.md", ELECCION.replace("Concepto elegido: 2", "Concepto elegido: 1") + just)
        self.comprobar(0)

    def test_eleccion_clara_tras_webs_oscuras_pasa_y_dos_de_cuatro_no_cuentan(self):
        self.hasta("eleccion")
        self.laminas_falsas()
        self.oscuras()
        self.escribir("eleccion.md", ELECCION)  # concepto 2, fondo claro #F3EDE2
        self.comprobar(0)
        self.registro([{"proyecto": "a", "fecha": "2026-12-01", "fondo": "#120E0C"}, {"proyecto": "b", "fecha": "2026-12-02", "fondo": "#F2EDE4"},
                       {"proyecto": "c", "fecha": "2026-12-03", "fondo": "#120E0C"}, {"proyecto": "d", "fecha": "2026-12-04", "fondo": "#F2EDE4"}])
        self.assertIsNone(ED.familia_saturada("obrador"))

    def test_familia_solo_cuenta_las_4_mas_recientes(self):
        webs = [{"proyecto": f"o{i}", "fecha": f"2026-11-0{i + 1}", "fondo": "#120E0C"} for i in range(4)]
        webs += [{"proyecto": f"c{i}", "fecha": f"2026-12-0{i + 1}", "fondo": "#F2EDE4"} for i in range(2)]
        self.registro(webs)
        self.assertIsNone(ED.familia_saturada("obrador"))
        self.assertEqual(ED.familia_fondo("#1C3024"), "oscuro")
        self.assertEqual(ED.familia_fondo("#EFE8DA"), "claro")

    def test_conceptos_avisan_si_dos_caen_en_la_familia_saturada(self):
        self.hasta("conceptos")
        self.oscuras()
        self.escribir("conceptos.md", conceptos_md({2: {"Paleta": "#2B0F0A, #FF3D9A, #B8860B", "Fondo": "#2B0F0A"}}))
        out = self.comprobar(0)
        self.assertIn("2 de los 3 conceptos tienen fondo oscuro", out)

    def test_bebas_es_cliche_en_premium_y_no_en_normal(self):
        self.hasta("conceptos")
        self.escribir("conceptos.md", conceptos_md())  # el concepto 3 de prueba usa Bebas Neue
        self.comprobar(0)
        self.setUp_estado_conceptos()
        self.escribir("idea.md", IDEA.replace("Nivel: normal", "Nivel: premium"))
        self.comprobar(5, "cliché en premium")

    def test_bebas_en_la_web_premium_falla_en_la_critica(self):
        self.web(WEB_BUENA.replace('h1{font-family:var(--d)', 'h1{font-family:"Bebas Neue",sans-serif'))
        f, _ = ED.analizar(self.p, None, "premium")
        self.assertTrue([x for x in f if "bebas neue" in x], f)
        f, _ = ED.analizar(self.p, None, "normal")
        self.assertFalse([x for x in f if "bebas neue" in x], f)

    def test_cormorant_sin_referencia_falla(self):
        self.web(WEB_BUENA.replace('h1{font-family:var(--d)', 'h1{font-family:"Cormorant Garamond",serif'))
        f, _ = ED.analizar(self.p, None, "normal")
        cliche = [x for x in f if "cormorant garamond" in x]
        self.assertTrue(cliche, f)
        self.assertIn("Tipografía por referencia:", cliche[0])

    def test_cormorant_con_ficha_de_referencia_pasa(self):
        from unittest import mock
        fichas = self.p.parent / f"{self.p.name}_fichas"
        fichas.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, fichas, ignore_errors=True)
        (fichas / "floristeria_prueba.json").write_text(json.dumps(
            {"tipografias": {"display": "Cormorant Garamond, 500", "ui": "Inter, 14 px"}}), encoding="utf-8")
        parche = mock.patch.object(ED, "BIB_FICHAS", fichas)
        parche.start()
        self.addCleanup(parche.stop)
        self.d.mkdir(parents=True, exist_ok=True)
        self.escribir("direccion_arte.md", "Tipografía por referencia: floristeria_prueba\n")
        self.web(WEB_BUENA.replace('h1{font-family:var(--d)', 'h1{font-family:"Cormorant Garamond",serif'))
        f, _ = ED.analizar(self.p, None, "normal")
        self.assertFalse([x for x in f if "cormorant garamond" in x], f)
        # Inter sigue prohibida aunque aparezca en la ficha
        self.web(WEB_BUENA.replace('h1{font-family:var(--d)', 'h1{font-family:"Inter",sans-serif'))
        f_inter, _ = ED.analizar(self.p, None, "normal")
        self.assertTrue([x for x in f_inter if "inter" in x], f_inter)

    def registro(self, webs):
        (self.alm / "registro_firmas.json").write_text(json.dumps({"webs": webs}), encoding="utf-8")

    def setUp_estado_conceptos(self):
        est = ED.cargar_estado(self.p)
        for p in ED.PASOS[ED.PASOS.index("conceptos"):]:
            est["pasos"].pop(p, None)
        ED.guardar_estado(self.p, est)


class TestWebPy(unittest.TestCase):
    def test_web_py_diseno_delega_en_iniciar(self):
        tmp = Path(tempfile.mkdtemp(prefix="test_estudio_web_"))
        try:
            (tmp / "alm").mkdir()
            (tmp / "alm" / "gusto_usuario.md").write_text(GUSTO_PRUEBA, encoding="utf-8")
            env = dict(os.environ, NOVA_DISENO_ALMACEN=str(tmp / "alm"), PYTHONIOENCODING="utf-8")
            r = subprocess.run([sys.executable, str(AQUI / "web.py"), "diseno", str(tmp / "p"), "web de un obrador"], capture_output=True, text=True,
                               encoding="utf-8", env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((tmp / "p" / "2_versiones" / "v1_web" / "diseno" / "estado_estudio.json").exists())
            self.assertIn("SIGUIENTE PASO 1/10: idea", r.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
