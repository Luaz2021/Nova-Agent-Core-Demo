r"""Tests de paleta_imagenes.py con imagenes SINTETICAS generadas en el propio test (sin tocar proyectos reales). Ejecutar:
  <PYTHON> "<...>\herramientas\diseno\test_paleta_imagenes.py"      (o python -m unittest test_paleta_imagenes)
"""

from __future__ import annotations

import contextlib
import io
import random
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import paleta_imagenes as PI  # noqa: E402

CALIDOS = ("#1F1710", "#8C2B2F", "#C9A27A")   # sombra de bodega, rubi apagado, madera clara (el mundo de unas fotos de jamon)


def rgb(h: str):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def bandas(ruta: Path, colores, proporciones, lado: int = 160, ruido: int = 2, semilla: int = 5, alfa: bool = False) -> Path:
    """Imagen horizontal de bandas de color (proporciones suman 1) con ruido: la paleta esperada se conoce de antemano."""
    from PIL import Image
    ruta.parent.mkdir(parents=True, exist_ok=True)
    r = random.Random(semilla)
    px, y0 = [], 0
    cortes = []
    acum = 0.0
    for p in proporciones:
        acum += p
        cortes.append(round(acum * lado))
    for y in range(lado):
        i = next(k for k, c in enumerate(cortes) if y < c) if y < cortes[-1] else len(colores) - 1
        base = rgb(colores[i])
        for _ in range(lado):
            px.append(tuple(max(0, min(255, v + r.randint(-ruido, ruido))) for v in base) + ((255,) if alfa else ()))
    im = Image.new("RGBA" if alfa else "RGB", (lado, lado))
    im.putdata(px)
    im.save(ruta)
    return ruta


class TestColor(unittest.TestCase):
    def test_conversion_ida_y_vuelta(self):
        for h in ("#000000", "#FFFFFF", "#8C2B2F", "#7FB3D5", "#1F1710", "#F5F1EA"):
            lab = PI.hex_a_oklab(h)
            self.assertEqual(PI.rgb_a_hex(PI.oklab_a_srgb(lab)), h)

    def test_valores_conocidos_de_oklab(self):
        # referencia publicada de Ottosson: rojo sRGB puro = (0.6280, 0.2249, 0.1258); blanco = (1, 0, 0)
        L, a, b = PI.hex_a_oklab("#FF0000")
        self.assertAlmostEqual(L, 0.628, places=3)
        self.assertAlmostEqual(a, 0.2249, places=3)
        self.assertAlmostEqual(b, 0.1258, places=3)
        L, a, b = PI.hex_a_oklab("#FFFFFF")
        self.assertAlmostEqual(L, 1.0, places=3)
        self.assertAlmostEqual(abs(a) + abs(b), 0.0, places=3)

    def test_distancia(self):
        self.assertEqual(PI.delta_e_ok("#8C2B2F", "#8C2B2F"), 0.0)
        self.assertAlmostEqual(PI.delta_e_ok("#8C2B2F", "#1F1710"), PI.delta_e_ok("#1F1710", "#8C2B2F"))
        # tres puntos de canal casi no se ven (JND ~0.02); un azul frente a un ambar es otro mundo
        self.assertLess(PI.delta_e_ok("#8C2B2F", "#8F2E32"), 0.02)
        self.assertGreater(PI.delta_e_ok("#172A45", "#C9A27A"), 0.3)

    def test_umbral_de_casar_justificado(self):
        """El umbral 0.06 deja pasar el mismo color y las pequeñas variaciones de centroide, y rechaza lo que es otro tono."""
        self.assertEqual(PI.UMBRAL_CASA, 0.06)
        mismos = [("#1B1410", "#241A14"), ("#F5F1EA", "#ECE6DC"), ("#8C2B2F", "#7E2A2C"), ("#F4F1EA", "#F5F1EA"), ("#C9A27A", "#C4A07D")]
        for a, b in mismos:
            self.assertTrue(PI.casan(a, b), (a, b, PI.delta_e_ok(a, b)))
            self.assertLessEqual(PI.delta_e_ok(a, b), PI.UMBRAL_CASA)
        distintos = [("#172A45", "#402B1F"), ("#7FB3D5", "#C7B09B"), ("#2F6F4F", "#8C2B2F"), ("#BAC6D6", "#DFD7CA")]
        for a, b in distintos:
            self.assertFalse(PI.casan(a, b), (a, b, PI.delta_e_ok(a, b)))

    def test_guarda_de_tono_en_sombras(self):
        # En las sombras OKLab comprime las diferencias: el azul marino #101F35 queda a solo ~0.058 del carbon #1E1A17 (menos que el umbral),
        # pero tiene croma azul y el carbon es casi neutro: no casan.
        self.assertLess(PI.delta_e_ok("#101F35", "#1E1A17"), PI.UMBRAL_CASA)
        self.assertFalse(PI.casan("#101F35", "#1E1A17"))
        # dos colores cromaticos de tonos lejanos tampoco casan aunque la distancia sea baja
        self.assertFalse(PI.casan("#6B3A2A", "#3A5A2A", umbral=0.5))

    def test_neutros_puros(self):
        for h in ("#000000", "#FFFFFF", "#808080", "#111111"):
            self.assertTrue(PI.es_neutro_puro(h), h)
        for h in ("#1A1612", "#F3EDE2", "#161311"):
            self.assertFalse(PI.es_neutro_puro(h), h)
        self.assertTrue(PI.es_blanco_negro("#FFFFFF"))
        self.assertTrue(PI.es_blanco_negro("#020202"))
        self.assertFalse(PI.es_blanco_negro("#8C2B2F"))


class TestExtraer(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_paleta_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_tres_bandas_60_30_10(self):
        f = bandas(self.tmp / "a.png", CALIDOS, (0.6, 0.3, 0.1))
        pal = PI.extraer([f])
        self.assertTrue(1 <= len(pal) <= 8)
        for h, pct in zip(CALIDOS, (60, 30, 10), strict=True):
            c = PI.comparar([h], pal)[0]
            self.assertTrue(c["casa"], c)
            self.assertLess(c["distancia"], 0.03)
            fila = next(e for e in pal if e["hex"] == c["mas_cercano"])
            self.assertAlmostEqual(fila["pct"], pct, delta=4)
        self.assertAlmostEqual(sum(e["pct"] for e in pal), 100.0, delta=0.5)
        self.assertEqual(pal, sorted(pal, key=lambda e: -e["pct"]))

    def test_imagen_variada_da_entre_5_y_8_colores(self):
        from PIL import Image
        r = random.Random(2)
        im = Image.new("RGB", (240, 240))
        base = [rgb(h) for h in ("#1F1710", "#402B1F", "#624434", "#8C2B2F", "#AB8B74", "#C7B09B", "#E8D8C6", "#2F3A2A", "#7A1F28")]
        im.putdata([tuple(max(0, min(255, v + r.randint(-6, 6))) for v in base[(x // 27 + y // 80) % len(base)]) for y in range(240) for x in range(240)])
        f = self.tmp / "variada.png"
        im.save(f)
        pal = PI.extraer([f])
        self.assertTrue(5 <= len(pal) <= 8, [e["hex"] for e in pal])

    def test_varias_imagenes_y_carpeta(self):
        bandas(self.tmp / "m" / "a.png", CALIDOS, (0.6, 0.3, 0.1))
        bandas(self.tmp / "m" / "b.png", ("#F3EDE2", "#1A1612", "#2F6F4F"), (0.5, 0.3, 0.2), semilla=9)
        pal = PI.extraer(self.tmp / "m")
        for h in CALIDOS + ("#F3EDE2", "#1A1612", "#2F6F4F"):
            self.assertTrue(PI.comparar([h], pal)[0]["casa"], (h, [e["hex"] for e in pal]))

    def test_reduce_a_200_y_no_se_cae_con_imagenes_grandes(self):
        f = bandas(self.tmp / "grande.png", CALIDOS, (0.5, 0.3, 0.2), lado=900)
        pal = PI.extraer([f], max_lado=200)
        self.assertTrue(PI.comparar([CALIDOS[0]], pal)[0]["casa"])

    def test_pixeles_transparentes_se_ignoran(self):
        from PIL import Image
        im = Image.new("RGBA", (100, 100), (0, 0, 255, 0))   # azul totalmente transparente
        for x in range(100):
            for y in range(50):
                im.putpixel((x, y), (140, 43, 47, 255))
        f = self.tmp / "alfa.png"
        im.save(f)
        pal = PI.extraer([f])
        self.assertFalse(PI.comparar(["#0000FF"], pal)[0]["casa"])
        self.assertTrue(PI.comparar(["#8C2B2F"], pal)[0]["casa"])

    def test_sin_imagenes_devuelve_vacio(self):
        self.assertEqual(PI.extraer([self.tmp]), [])
        (self.tmp / "rota.png").write_bytes(b"no soy un png")
        self.assertEqual(PI.extraer([self.tmp]), [])


class TestComparar(unittest.TestCase):
    PAL = [{"hex": "#1F1710", "pct": 50.0}, {"hex": "#8C2B2F", "pct": 30.0}, {"hex": "#C9A27A", "pct": 20.0}]

    def test_mas_cercano_y_distancia(self):
        r = PI.comparar([("#8F2E32", "Acento"), "#1B1410"], self.PAL)
        self.assertEqual(r[0]["mas_cercano"], "#8C2B2F")
        self.assertEqual(r[0]["rol"], "Acento")
        self.assertTrue(r[0]["casa"])
        self.assertEqual(r[1]["mas_cercano"], "#1F1710")
        self.assertTrue(r[1]["casa"])

    def test_el_azul_ajeno_no_casa(self):
        r = PI.comparar(["#172A45", "#7FB3D5"], self.PAL)
        self.assertFalse(r[0]["casa"])
        self.assertFalse(r[1]["casa"])
        self.assertGreater(r[1]["distancia"], 0.1)

    def test_hex_invalido_se_salta(self):
        self.assertEqual(PI.comparar(["no-es-hex"], self.PAL), [])


class TestColoresWeb(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_cweb_"))
        w = self.tmp / "web"
        (w / "src" / "app").mkdir(parents=True)
        (w / "node_modules" / "x").mkdir(parents=True)
        (w / ".next").mkdir()
        (w / "src" / "app" / "globals.css").write_text(
            ":root{--bg-noche:#172A45;--ink:#F4F1EA;--accent-filo:#7FB3D5;--borde:rgba(244,241,234,0.16)}\n"
            "body{background-color:var(--bg-noche);color:var(--ink)}\n.btn{background:var(--accent-filo)}\n.sec{background:var(--bg-noche)}\n"
            ".hsl{color:hsl(24 60% 40%)}.ok{border-color:oklch(0.5 0.1 30)}\n", encoding="utf-8")
        (w / "src" / "app" / "page.tsx").write_text(
            'export default function P(){return <div style={{backgroundColor:"#8C2B2F"}} className="bg-[#1F1710] text-[#abc]"><svg fill="#fff"/></div>}\n',
            encoding="utf-8")
        (w / "node_modules" / "x" / "i.css").write_text("a{color:#123456}", encoding="utf-8")
        (w / ".next" / "o.js").write_text("var a='#654321'", encoding="utf-8")
        self.web = w

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_encuentra_formatos_y_excluye_carpetas(self):
        cs = {c["hex"]: c for c in PI.colores_web(self.web)}
        for h in ("#172A45", "#F4F1EA", "#7FB3D5", "#8C2B2F", "#1F1710", "#AABBCC", "#FFFFFF"):
            self.assertIn(h, cs, sorted(cs))
        self.assertNotIn("#123456", cs)   # node_modules
        self.assertNotIn("#654321", cs)   # .next
        # hsl(24 60% 40%) y oklch(0.5 0.1 30) tambien se leen
        self.assertTrue(any(c for h, c in cs.items() if h not in ("#172A45", "#F4F1EA", "#7FB3D5", "#8C2B2F", "#1F1710", "#AABBCC", "#FFFFFF")))

    def test_roles_y_uso_a_traves_de_variables(self):
        cs = {c["hex"]: c for c in PI.colores_web(self.web)}
        self.assertIn("fondo", cs["#172A45"]["roles"])
        self.assertGreaterEqual(cs["#172A45"]["usos"], 3)      # definicion + 2 var(--bg-noche)
        self.assertIn("acento", cs["#7FB3D5"]["roles"])
        self.assertIn("texto", cs["#F4F1EA"]["roles"])
        self.assertIn("fondo", cs["#8C2B2F"]["roles"])        # backgroundColor en JSX
        self.assertIn("fondo", cs["#1F1710"]["roles"])        # bg-[#...] de tailwind

    def test_velos_casi_transparentes_no_cuentan(self):
        (self.web / "src" / "app" / "v.css").write_text(".v{background:rgba(10,200,30,0.05)}", encoding="utf-8")
        self.assertNotIn("#0AC81E", {c["hex"] for c in PI.colores_web(self.web)})


class TestAuditar(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_audit_"))
        self.proy = self.tmp / "proy"
        self.medios = self.proy / "web" / "public" / "media"
        for i in range(3):
            bandas(self.medios / f"foto{i}.png", CALIDOS, (0.5, 0.3, 0.2), semilla=i + 1)
        (self.proy / "web" / "src").mkdir(parents=True)
        (self.proy / "web" / "package.json").write_text("{}", encoding="utf-8")
        (self.proy / "marca").mkdir()
        (self.proy / "marca" / "identidad.json").write_text('{"paleta": {"marfil": {"hex": "#F5F1EA"}, "rubi": {"hex": "#7A1F28"}}}', encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def css(self, texto: str):
        (self.proy / "web" / "src" / "globals.css").write_text(texto, encoding="utf-8")

    def auditar(self, declarada=(), excepciones=None):
        return PI.auditar([self.medios], list(declarada), PI.localizar_web(self.proy), PI.paleta_marca(self.proy), excepciones)

    def test_web_coherente_con_las_imagenes_pasa(self):
        self.css(":root{--bg:#1F1710;--acento:#8C2B2F;--papel:#F5F1EA}body{background:var(--bg);color:var(--papel)}.b{background:var(--acento)}")
        r = self.auditar([("#1F1710", "Fondo"), ("#8C2B2F", "Acento")])
        self.assertEqual(r["fallos"], [], r["fallos"])
        self.assertIn("OK", r["informe"])

    def test_desajuste_del_azul_se_detecta(self):
        """El caso real en pequeño: fotos ambar/rubi y una web azul."""
        self.css(":root{--bg-jabugo:#172A45;--accent-filo:#7FB3D5;--ink:#F4F1EA}html{background-color:var(--bg-jabugo);color:var(--ink)}"
                 ".btn{background:var(--accent-filo)}.s{background:var(--bg-jabugo)}")
        r = self.auditar([("#172A45", "Fondo"), ("#7FB3D5", "Acento")])
        msgs = " | ".join(m for m, _ in r["fallos"])
        for esperado in ("#172A45", "#7FB3D5", "no casa con ninguna imagen ni con la marca", "no sale de las imágenes"):
            self.assertIn(esperado, msgs)
        self.assertNotIn("#F4F1EA (", msgs)   # el marfil si sale de la marca: no es un fallo
        arreglos = " ".join(a for _, a in r["fallos"])
        self.assertIn("Regenera las imágenes en Flow", arreglos)
        self.assertIn("Excepciones", arreglos)
        self.assertIn("FALLA", r["informe"])

    def test_excepcion_justificada_levanta_el_fallo_de_la_web(self):
        self.css(":root{--acento:#7FB3D5}.b{background:var(--acento)}")
        self.assertTrue(self.auditar()["fallos"])
        r = self.auditar(excepciones={"#7FB3D5": "El celeste es el color corporativo que exige el ayuntamiento cliente"})
        self.assertEqual(r["fallos"], [], r["fallos"])

    def test_blanco_y_negro_puros_solo_avisan(self):
        self.css("body{background:#000000;color:#ffffff}.a{background:#000}.b{background:#000}")
        r = self.auditar()
        self.assertEqual(r["fallos"], [])
        self.assertTrue(r["avisos"])

    def test_sin_imagenes_falla_claro(self):
        r = PI.auditar([self.tmp / "vacia"], [("#8C2B2F", "")], self.proy / "web", [])
        self.assertTrue(any("No hay imágenes" in m for m, _ in r["fallos"]))

    def test_marca_cuenta_como_origen(self):
        r = self.auditar([("#7A1F28", "Acento")])   # rubi de la marca: casa con la marca aunque no este en las fotos
        self.assertEqual(r["fallos"], [], r["fallos"])


class TestFamiliaDeTono(unittest.TestCase):
    """Criterio de disenador: casar por FAMILIA de tono (<= 30 grados) con luz/croma libres, sin colar neones ni otros mundos."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_fam_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def foto_jamon(self):
        """Marron dominante, negro de letterbox y un rojo vivo pequeno (el jamon): el centroide del rojo se pierde entre marrones."""
        d = self.tmp / "m"
        bandas(d / "j.png", ("#050403", "#6B4A32", "#B3261E", "#C9A27A"), (0.30, 0.38, 0.07, 0.25), lado=200)
        return d

    def test_constantes_documentadas(self):
        self.assertEqual(PI.MAX_DTONO_FAMILIA, 30.0)
        self.assertEqual(PI.CROMA_MATIZ, 0.03)
        self.assertEqual(PI.FACTOR_CROMA, 2.5)
        self.assertEqual(PI.PESO_MIN_FAMILIA, 0.05)

    def test_tonos_saca_el_rojo_pequeno(self):
        fam = PI.tonos([self.foto_jamon()])
        self.assertTrue(fam)
        self.assertTrue(any(PI.dtono(f["tono"], PI.tono_ok("#B3261E")) <= 12 for f in fam), fam)
        self.assertTrue(all(f["peso"] >= 5 for f in fam))

    def test_imagen_calida_y_web_azul_falla(self):
        d = self.tmp / "m2"
        bandas(d / "c.png", CALIDOS, (0.5, 0.3, 0.2))
        fam = PI.familias_de(PI.tonos([d]))
        for h in ("#172A45", "#223B5E", "#7FB3D5", "#101F35", "#BAC6D6"):
            self.assertIsNone(PI.casa_familia(h, fam), h)

    def test_rojo_pequeno_entre_marrones_casa_con_vino_oscuro(self):
        fam = PI.familias_de(PI.tonos([self.foto_jamon()]))
        for h in ("#3B0A14", "#2B0710", "#5A1220", "#FFC4B0"):
            self.assertIsNotNone(PI.casa_familia(h, fam), h)
            r = PI.comparar([h], [e["hex"] for e in PI.extraer([self.foto_jamon()])], familias=fam)[0]
            self.assertTrue(r["casa"], r)
        # sin familias (solo exacto) el vino oscuro NO casa con una paleta de marrones: la familia es lo que lo salva
        self.assertFalse(PI.comparar(["#5A1220"], ["#050403", "#6B4A32", "#C9A27A"])[0]["casa"])

    def test_neon_del_mismo_tono_falla(self):
        # imagen con rojo apagado (croma ~0.08): un rojo-naranja de croma ~0.25 del mismo tono es un neon
        d = self.tmp / "m3"
        bandas(d / "a.png", ("#2A1B14", "#8A4A3E", "#B89A82"), (0.4, 0.3, 0.3))
        fam = PI.familias_de(PI.tonos([d]))
        self.assertTrue(fam)
        apagado = "#8A4A3E"
        neon = "#FF2A00"
        self.assertLess(PI.dtono(PI.tono_ok(neon), PI.tono_ok(apagado)), PI.MAX_DTONO_FAMILIA)
        self.assertGreater(PI.croma_ok(neon), PI.FACTOR_CROMA * max(f["croma_max"] for f in fam))
        self.assertIsNone(PI.casa_familia(neon, fam))
        self.assertIsNotNone(PI.casa_familia("#4A1F18", fam))   # el mismo tono oscurecido si casa

    def test_neutros_y_blanco_negro(self):
        fam = PI.familias_de(PI.tonos([self.foto_jamon()]))
        self.assertIsNotNone(PI.casa_familia("#808080", fam))          # neutro puro-ish
        self.assertIsNone(PI.casa_familia("#9AA6B8", fam))             # casi neutro con matiz azul: no es de esa familia
        d = self.tmp / "m4"
        bandas(d / "c.png", CALIDOS, (0.5, 0.3, 0.2))
        web = self.tmp / "w"
        web.mkdir()
        (web / "a.css").write_text("body{background:#000000;color:#ffffff}.a{background:#000}.b{background:#000}", encoding="utf-8")
        r = PI.auditar([d], [], web, [])
        self.assertEqual(r["fallos"], [])
        self.assertTrue(r["avisos"], "blanco/negro puros siguen siendo AVISO")

    def test_letterbox_negro_no_domina(self):
        from PIL import Image
        im = Image.new("RGB", (200, 200), (0, 0, 0))
        im.paste(Image.new("RGB", (200, 100), (150, 70, 50)), (0, 50))
        d = self.tmp / "m5"
        d.mkdir()
        im.save(d / "l.png")
        pal = PI.extraer([d])
        self.assertGreaterEqual(PI.luz_ok(pal[0]["hex"]), 0.4, pal)
        self.assertGreaterEqual(pal[0]["pct"], 95.0, pal)


class TestMedios(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="test_medios_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_cuenta_imagenes_de_flow_y_videos(self):
        m = self.tmp / "web" / "public" / "media"
        for n in ("a.jpg", "b.png", "c.webp", "hero-poster.jpg", "logo.png", "favicon.png", "icon-512.png"):
            bandas(m / n, CALIDOS, (0.5, 0.3, 0.2), lado=40)
        for n in ("hero.mp4", "hero.webm", "otro.mp4"):
            (m / n).write_bytes(b"\0")
        self.assertEqual(PI.localizar_medios(self.tmp), m)
        c = PI.contar_medios(m)
        self.assertEqual(c["imagenes"], 3)    # sin poster, logo ni iconos
        self.assertEqual(c["videos"], 2)      # hero.mp4 + hero.webm = uno

    def test_localizar_medios_static_y_none(self):
        self.assertIsNone(PI.localizar_medios(self.tmp))
        bandas(self.tmp / "media" / "x.png", CALIDOS, (0.5, 0.3, 0.2), lado=40)
        self.assertEqual(PI.localizar_medios(self.tmp), self.tmp / "media")

    def test_localizar_web(self):
        self.assertEqual(PI.localizar_web(self.tmp), self.tmp)
        (self.tmp / "web").mkdir()
        (self.tmp / "web" / "package.json").write_text("{}", encoding="utf-8")
        self.assertEqual(PI.localizar_web(self.tmp), self.tmp / "web")

    def test_paleta_marca(self):
        self.assertEqual(PI.paleta_marca(self.tmp), [])
        (self.tmp / "marca").mkdir()
        (self.tmp / "marca" / "identidad.json").write_text('{"a": {"hex": "#f5f1ea"}, "b": ["#7A1F28", "#abc"], "c": "no"}', encoding="utf-8")
        self.assertEqual(PI.paleta_marca(self.tmp), ["#F5F1EA", "#7A1F28", "#AABBCC"])


class TestCLI(unittest.TestCase):
    def test_cli_auditar_sale_5_con_desajuste_y_0_sin_el(self):
        tmp = Path(tempfile.mkdtemp(prefix="test_cli_"))
        try:
            medios = tmp / "media"
            bandas(medios / "a.png", CALIDOS, (0.5, 0.3, 0.2))
            (tmp / "index.html").write_text("<style>body{background:#1F1710;color:#C9A27A}</style>", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(PI.main(["auditar", str(tmp), "--informe", str(tmp / "informe.md")]), 0, buf.getvalue())
            self.assertTrue((tmp / "informe.md").exists())
            (tmp / "index.html").write_text("<style>body{background:#172A45;color:#C9A27A}.a{background:#172A45}.b{background:#172A45}</style>", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(PI.main(["auditar", str(tmp), "--declarada", "#172A45"]), 5)
            self.assertIn("#172A45", buf.getvalue())
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(PI.main(["extraer", str(medios)]), 0)
            self.assertRegex(buf.getvalue(), r"#[0-9A-F]{6}\s+\d+\.\d%")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    unittest.main(verbosity=2)
