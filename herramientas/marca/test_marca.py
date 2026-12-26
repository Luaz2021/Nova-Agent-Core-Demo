"""Tests de la agencia de marca (24/12/2026): fases, logo que se ve, letras a trazos y kit. Ejecutar: python test_marca.py"""

import contextlib
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import marca  # noqa: E402
import trazos  # noqa: E402

FUENTES = AQUI.parent / "diseno" / "kits" / "app_marketplace_premium" / "fuentes"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 60">{}</svg>'
BUENO = SVG.format('<rect x="4" y="8" width="44" height="44" fill="#7a1f2b"/><text x="56" y="44" font-family="Barlow Condensed" '
                   'font-weight="700" font-size="42" fill="{}">Añil &amp; Té</text>')


def rellena(p: Path) -> None:
    p.write_text(marca._sin_guia(p).replace(marca.PEND, "dato real de prueba").replace("[nombre]", "Horno"), encoding="utf-8")


class Marca(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="marca_"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.m = self.d / "marca"
        self.corre("nuevo", str(self.d), "Añil")

    def corre(self, *args) -> tuple[int, str]:
        viejo, sys.argv = sys.argv, ["marca.py", *args]
        s = io.StringIO()
        try:
            with contextlib.redirect_stdout(s):
                rc = marca.main()
        finally:
            sys.argv = viejo
        return rc, s.getvalue()

    def aprueba(self, fase):
        return self.corre("aprobar", str(self.d), fase, "--frase", "vale")

    def hasta_visual(self):
        for n in ("briefing", "investigacion", "estrategia", "naming", "voz", "rutas"):
            rellena(self.m / f"{n}.md")
        p = self.m / "investigacion.md"
        p.write_text(p.read_text(encoding="utf-8") + "".join(f"\nhttps://sitio{i}.es/x" for i in range(5)), encoding="utf-8")
        for f in ("briefing", "investigacion", "estrategia", "verbal"):
            rc, s = self.aprueba(f)
            self.assertEqual(rc, 0, s)

    def pon_logos(self, tinta="#7a1f2b"):
        for n in ("logo", "logo_reducido", "logo_1tinta"):
            (self.m / "logo" / f"{n}.svg").write_text(BUENO.format(tinta), encoding="utf-8")
        (self.m / "logo/logo_negativo.svg").write_text(BUENO.format("#ffffff").replace("#7a1f2b", "#ffffff"), encoding="utf-8")
        (self.m / "logo/monograma.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 60 60"><circle cx="30" cy="30" r="26" fill="#7a1f2b"/></svg>', encoding="utf-8")

    def pon_identidad(self):
        (self.m / "identidad.json").write_text(json.dumps({
            "paleta": [{"nombre": "Vino", "hex": "#7a1f2b", "uso": "60"}, {"nombre": "Papel", "hex": "#f4efe6", "uso": "30"},
                       {"nombre": "Tinta", "hex": "#1c1416", "uso": "10"}],
            "fuentes": {"titulares": {"familia": "Barlow Condensed"}, "texto": {"familia": "Hanken Grotesk"}}}), encoding="utf-8")

    # ---------------------------------------------------------------- fases
    def test_no_aprueba_una_fase_vacia(self):
        rc, s = self.aprueba("briefing")
        self.assertEqual(rc, 1)
        self.assertIn("sin rellenar", s)

    def test_borrar_los_huecos_no_cuela(self):
        p = self.m / "briefing.md"
        p.write_text(p.read_text(encoding="utf-8").replace(marca.PEND, ""), encoding="utf-8")
        self.assertIn("vacio o borrado", self.aprueba("briefing")[1])
        p.write_text("# Briefing\nTodo hablado.", encoding="utf-8")
        self.assertEqual(self.aprueba("briefing")[0], 1)

    def test_pendiente_con_motivo_si_pero_no_casi_todo(self):
        p = self.m / "briefing.md"
        t = marca._sin_guia(p)
        p.write_text(t.replace(marca.PEND, "[PENDIENTE: lo mira el cliente]"), encoding="utf-8")
        self.assertIn("menos de la mitad", self.aprueba("briefing")[1])
        p.write_text(t.replace(marca.PEND, "[PENDIENTE: lo mira el cliente]", 2).replace(marca.PEND, "dato real"), encoding="utf-8")
        rc, s = self.aprueba("briefing")
        self.assertEqual(rc, 0, s)
        self.assertIn("lo mira el cliente", (self.m / "estado.json").read_text(encoding="utf-8"))

    def test_investigacion_pide_enlaces(self):
        rellena(self.m / "briefing.md")
        self.aprueba("briefing")
        rellena(self.m / "investigacion.md")
        self.assertIn("0 fuentes", self.aprueba("investigacion")[1])

    def test_nombre_ya_decidido_no_obliga_a_buscar(self):
        (self.m / "naming.md").write_text("# Naming\nSe queda: Añil (decidido por el usuario)\n", encoding="utf-8")
        self.assertEqual(marca.faltas_md(self.m / "naming.md"), [])

    def test_vale_la_etiqueta_acortada(self):
        rellena(self.m / "rutas.md")
        p = self.m / "rutas.md"
        t = p.read_text(encoding="utf-8")
        p.write_text(re.sub(r"- Paleta .*?: ", "- Paleta: ", t), encoding="utf-8")
        self.assertEqual(marca.faltas_md(p), [])
        p.write_text(re.sub(r"- Paleta .*?: .*", "- Paleta:", t), encoding="utf-8")
        self.assertIn("paleta", marca.faltas_md(p)[0])

    def test_visual_pide_dos_rutas_y_las_versiones(self):
        self.hasta_visual()
        self.pon_identidad()
        p = self.m / "rutas.md"
        t = p.read_text(encoding="utf-8")
        p.write_text(re.sub(r"## Ruta B.*?(?=## Ruta elegida)", "", t, flags=re.S), encoding="utf-8")
        s = self.aprueba("visual")[1]
        self.assertIn("2 o 3 rutas", s)
        self.assertIn("falta logo/monograma.svg", s)

    # ---------------------------------------------------------------- logo
    def test_logo_invisible_es_error(self):
        (self.m / "logo/logo.svg").write_text(SVG.format('<rect width="200" height="60" fill="#fff"/><text x="4" y="40" fill="#fdfdfd">Hola</text>'), encoding="utf-8")
        rc, s = self.corre("logo", str(self.d))
        self.assertEqual(rc, 1)
        self.assertIn("NO SE VE", s)

    def test_logo_bueno_pasa_y_negativo_se_mide_sobre_oscuro(self):
        self.pon_logos()
        rc, s = self.corre("logo", str(self.d))
        self.assertEqual(rc, 0, s)
        (self.m / "logo/logo_negativo.svg").write_text(BUENO.format("#1a1a1a").replace("#7a1f2b", "#1a1a1a"), encoding="utf-8")
        self.assertIn("logo_negativo.svg: NO SE VE", self.corre("logo", str(self.d))[1])

    def test_logo_cortado_es_error(self):
        self.pon_logos()
        shutil.copy(FUENTES / "BarlowCondensed-Bold.ttf", self.m / "fuentes")
        (self.m / "logo/logo.svg").write_text(BUENO.format("#7a1f2b").replace("Añil", "Añil y compañía"), encoding="utf-8")
        s = self.corre("logo", str(self.d))[1]
        self.assertIn("logo.svg: el dibujo se sale del viewBox por la derecha", s)
        self.assertNotIn("logo_1tinta.svg: el dibujo", s)
        (self.m / "fuentes/BarlowCondensed-Bold.ttf").unlink()  # sin su fuente la medida no es de fiar: avisa, no acusa
        rc, s = self.corre("logo", str(self.d))
        self.assertEqual(rc, 0, s)
        self.assertIn("falta el .ttf de barlow condensed", s)

    def test_avisa_de_una_parte_casi_invisible(self):
        self.pon_logos(tinta="#f4f4f4")
        self.assertIn("parte casi invisible", self.corre("logo", str(self.d))[1])

    # ---------------------------------------------------------------- trazos y kit
    def test_trazos_clava_tildes_y_falla_claro(self):
        from playwright.sync_api import sync_playwright
        fs = trazos.cargar_fuentes(FUENTES)
        with sync_playwright() as pw:
            nav = pw.chromium.launch()
            nuevo, dif = trazos.convertir(BUENO.format("#123456"), fs, nav)
            self.assertNotIn("<text", nuevo)
            self.assertIn("#123456", nuevo)
            self.assertLess(dif, 0.6)
            for malo, dice in (("Papyrus", "falta en marca"), ("Hanken Grotesk", "grosor 700")):
                with self.assertRaisesRegex(trazos.ErrorTrazos, dice):
                    trazos.convertir(BUENO.format("#000000").replace("Barlow Condensed", malo), fs, nav)
            with self.assertRaisesRegex(trazos.ErrorTrazos, "no tiene la letra"):
                trazos.convertir(BUENO.format("#000000").replace("Añil", "漢"), fs, nav)
            nav.close()

    def test_entrega_completa(self):
        rc, s = self.corre("entrega", str(self.d))
        self.assertIn("fase visual", s)
        self.hasta_visual()
        self.pon_identidad()
        self.pon_logos()
        rc, s = self.aprueba("visual")
        self.assertEqual(rc, 0, s)
        rellena(self.m / "aplicaciones.md")
        self.assertIn("marca.py entrega", self.aprueba("manual")[1])
        rc, s = self.corre("entrega", str(self.d))
        self.assertEqual(rc, 1)
        self.assertIn("falta en marca/fuentes", s)
        for f in FUENTES.glob("*.ttf"):
            shutil.copy(f, self.m / "fuentes")
        rc, s = self.corre("entrega", str(self.d))
        self.assertEqual(rc, 0, s)
        ent = self.m / "entrega"
        self.assertTrue(all("<text" not in p.read_text(encoding="utf-8") for p in (ent / "logos/svg").glob("*.svg")))
        self.assertEqual((ent / "manual/manual.pdf").read_bytes()[:4], b"%PDF")
        rc, s = self.aprueba("manual")
        self.assertEqual(rc, 0, s)
        rc, s = self.corre("entrega", str(self.d))  # la segunda vez guarda la anterior, no la pisa
        self.assertEqual(len(list((self.m / "_backups").iterdir())), 1, s)


class Activacion(unittest.TestCase):
    def test_palabras_del_carril(self):
        c = json.loads((AQUI.parent / "carriles" / "carriles.json").read_text(encoding="utf-8"))
        pal = c.get("carriles", c)["marca"]["palabras"]

        def salta(t):
            return any(re.search(p, t, re.I) for p in pal)
        for t in ("busca un nombre para una cafetería", "haz unas tarjetas de visita", "ponle nombre a mi negocio", "hazme un logo",
                  "renueva la imagen de la empresa", "qué paleta le pega a mi marca"):
            self.assertTrue(salta(t), t)
        for t in ("la agencia de viajes me ha escrito", "busca el nombre de la función", "pon un nombre a esta variable",
                  "borra la imagen de la portada", "marca la casilla", "cambia el nombre del archivo", "paga con la tarjeta"):
            self.assertFalse(salta(t), t)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=1)
