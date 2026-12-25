"""
20/12 (modos de trabajo): tests de revisar.py --secciones, la pagina completa y las hermanas desiguales.
Sirven un html minimo en local y lanzan Chromium de Playwright; si no esta disponible, se saltan con mensaje.
Uso: PYTHONIOENCODING=utf-8 python test_revisar_secciones.py
"""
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

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as _p:
        _p.chromium.launch().close()
    MOTIVO_SALTO = ""
except Exception as _e:  # noqa: BLE001
    MOTIVO_SALTO = f"Playwright/Chromium no disponible ({str(_e)[:80]}): se saltan los tests de revisar.py"

IMG = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='100'>"
       "<rect width='300' height='100' fill='%23888'/></svg>")


def pagina(flex, fits):
    tarjetas = "".join(
        f'<article class="t" style="flex:{f}"><img src="{IMG}" style="width:100%;height:120px;object-fit:{o}"><p>Tarjeta {i}</p></article>'
        for i, (f, o) in enumerate(zip(flex, fits), 1))
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>t</title>
<style>body{{margin:0;font:16px sans-serif}} section{{min-height:900px;padding:20px}}
.fila{{display:flex;gap:16px}} .t{{min-height:150px;border:1px solid #333;padding:8px;box-sizing:border-box}}</style></head>
<body><main>
<section id="inicio"><h1>Inicio</h1></section>
<section id="medio"><h2>Medio</h2></section>
<section id="tarjetas"><h2>Tarjetas</h2><div class="fila">{tarjetas}</div></section>
</main></body></html>"""


@unittest.skipIf(MOTIVO_SALTO, MOTIVO_SALTO)
class Secciones(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import revisar
        cls.rv = revisar
        cls.tmp = Path(tempfile.mkdtemp(prefix="rev_sec_"))
        cls.web = cls.tmp / "web"
        cls.web.mkdir()
        (cls.web / "rota.html").write_text(pagina((5, 4, 3), ("cover", "contain", "fill")), encoding="utf-8")
        (cls.web / "igual.html").write_text(pagina((1, 1, 1), ("cover", "cover", "cover")), encoding="utf-8")
        (cls.web / "oculta.html").write_text(pagina((1, 1, 1), ("cover",) * 3).replace(
            '<section id="medio">', '<section id="medio" hidden>'), encoding="utf-8")
        cls.salida = cls.tmp / "salida"
        cls.revisar_orig = revisar.SALIDA
        revisar.SALIDA = cls.salida

    @classmethod
    def tearDownClass(cls):
        cls.rv.SALIDA = cls.revisar_orig
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def lanzar(self, *args):
        crudo = io.BytesIO()
        buf = io.TextIOWrapper(crudo, encoding="utf-8", write_through=True)  # main() hace stdout.reconfigure
        argv = sys.argv
        sys.argv = ["revisar.py", str(self.web), *args]
        try:
            with contextlib.redirect_stdout(buf):
                self.rv.main()
        finally:
            sys.argv = argv
        txt = crudo.getvalue().decode("utf-8")
        datos = json.loads(txt.strip().splitlines()[-1])
        return txt, datos

    def test_rota_hermanas_completa_y_secciones(self):
        txt, d = self.lanzar("--paginas", "rota.html", "--secciones")
        self.assertIn("hermanas_desiguales", txt)
        self.assertTrue(d["revision_visual"].startswith("REVISAR"))
        self.assertTrue(any(i["tipo"] == "hermanas_desiguales" for i in d["incidencias"]))
        inc = [i for i in d["incidencias"] if i["tam"] == "pc_1366x768"][0]
        self.assertEqual(len(inc["anchos"]), 3)
        self.assertEqual(sorted(set(inc["object_fit"])), ["contain", "cover", "fill"])
        # captura de la pagina entera con alto > 1500
        completa = [Path(p) for p in d["capturas_completas"] if "pc_1366x768" in p][0]
        self.assertTrue(completa.name.endswith("_pc_1366x768_completa.png"))
        alto = int.from_bytes(completa.read_bytes()[20:24], "big")
        self.assertGreater(alto, 1500)
        # 3 capturas de seccion, con el nombre pedido y existentes
        self.assertEqual(len(d["capturas_secciones"]), 3, d["capturas_secciones"])
        for p in d["capturas_secciones"]:
            self.assertTrue(Path(p).is_file() and Path(p).is_absolute())
            self.assertRegex(Path(p).name, r"^rota__sec_\d+_[\w-]+\.png$")
        self.assertIn("Para cerrar el QA visual abre con read_file estas capturas:", txt)
        informe = Path(d["informe"]).read_text(encoding="utf-8")
        self.assertIn("rota__sec_3_tarjetas.png", informe)
        # el json tambien se guarda junto a las capturas
        js = json.loads((Path(d["informe"]).parent / "capturas" / "revision_visual.json").read_text(encoding="utf-8"))
        self.assertEqual(js["capturas_secciones"], d["capturas_secciones"])

    def test_iguales_sin_incidencia(self):
        txt, d = self.lanzar("--paginas", "igual.html", "--secciones")
        self.assertNotIn("hermanas_desiguales", txt)
        self.assertEqual(d["incidencias"], [])
        self.assertTrue(d["revision_visual"].startswith("OK"), txt)
        self.assertEqual(len(d["capturas_secciones"]), 3)

    def test_seccion_oculta_se_apunta_y_no_se_captura(self):
        txt, d = self.lanzar("--paginas", "oculta.html", "--secciones")
        self.assertEqual(len(d["capturas_secciones"]), 2)
        self.assertIn("oculta (no capturada)", txt)
        informe = Path(d["informe"]).read_text(encoding="utf-8")
        self.assertIn("oculta (no capturada)", informe)

    def test_sin_secciones_no_captura_secciones(self):
        txt, d = self.lanzar("--paginas", "igual.html")
        self.assertEqual(d["capturas_secciones"], [])
        self.assertNotIn("Para cerrar el QA visual", txt)
        self.assertTrue(d["capturas_completas"])

    def test_tocados_html_y_css(self):
        (self.web / "x.css").write_text("body{}", encoding="utf-8")
        (self.web / "conx.html").write_text(
            pagina((1, 1, 1), ("cover",) * 3).replace("</head>", '<link rel="stylesheet" href="x.css?v=2"></head>'), encoding="utf-8")
        try:
            self.assertEqual(self.rv.paginas_de_tocados(self.web, "x.css"), ["conx.html"])
            self.assertEqual(self.rv.paginas_de_tocados(self.web, "rota.html,otra.html"), ["rota.html"])
            self.assertEqual(self.rv.paginas_de_tocados(self.web, "C:\\\\proy\\\\x.css,igual.html"), ["conx.html", "igual.html"])
            txt, d = self.lanzar("--tocados", "x.css", "--secciones")
            self.assertTrue(all(Path(p).name.startswith("conx__sec_") for p in d["capturas_secciones"]))
        finally:
            (self.web / "x.css").unlink()
            (self.web / "conx.html").unlink()


if __name__ == "__main__":
    if MOTIVO_SALTO:
        print(MOTIVO_SALTO)
    unittest.main(verbosity=2)
