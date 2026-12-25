"""15/12: paso_web de qa.py con solo css/js pasa --paginas (las que los enlazan) y no --todas.
Ejecutar: python test_qa_paso_web.py"""
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import qa  # noqa: E402


class PasoWeb(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(prefix="qa_paso_web_"))
        (self.raiz / "index.html").write_text('<link rel="stylesheet" href="a.css">', encoding="utf-8")
        (self.raiz / "otra.html").write_text('<script src="b.js"></script>', encoding="utf-8")
        (self.raiz / "tercera.html").write_text("<p>sin nada</p>", encoding="utf-8")
        (self.raiz / "a.css").write_text("body{}", encoding="utf-8")
        (self.raiz / "b.js").write_text("1;", encoding="utf-8")
        self.cmds = []
        self._orig = qa._ejecutar_web
        qa._ejecutar_web = lambda cmd, raiz: (self.cmds.append(list(map(str, cmd))) or (0, "", {}))
        self._clas = qa.clasificar_web
        qa.clasificar_web = lambda out, datos: ([], [])

    def tearDown(self):
        qa._ejecutar_web = self._orig
        qa.clasificar_web = self._clas

    def lanzar(self, nombres):
        if not qa.REVISAR_WEB.is_file():
            self.skipTest("no existe revision_visual/revisar.py")
        tocados = [self.raiz / n for n in nombres]
        r = qa.Res()
        qa.paso_web(self.raiz, tocados, {}, r, nombres)
        self.assertTrue(self.cmds, "no se lanzo el humo")
        return self.cmds[0], r

    def test_solo_css_pasa_paginas_que_lo_enlazan(self):
        cmd, _ = self.lanzar(["a.css"])
        self.assertNotIn("--todas", cmd)
        i = cmd.index("--paginas")
        self.assertEqual(cmd[i + 1].split(","), ["index.html"])

    def test_css_y_js_suman_sus_paginas(self):
        cmd, _ = self.lanzar(["a.css", "b.js"])
        i = cmd.index("--paginas")
        self.assertEqual(sorted(cmd[i + 1].split(",")), ["index.html", "otra.html"])
        self.assertNotIn("tercera.html", cmd[i + 1])

    def test_html_tocado_sigue_como_antes(self):
        cmd, _ = self.lanzar(["otra.html"])
        i = cmd.index("--paginas")
        self.assertEqual(cmd[i + 1], "otra.html")


if __name__ == "__main__":
    unittest.main(verbosity=2)
