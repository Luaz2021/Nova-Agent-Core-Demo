import tempfile
import unittest
from pathlib import Path

from paginas_web import paginas_afectadas


def _escribe(raiz: Path, rel: str, txt: str = "") -> Path:
    p = raiz / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")
    return p


def _html(cuerpo: str = "") -> str:
    return f"<!doctype html><html><head>{cuerpo}</head><body></body></html>"


class PaginasAfectadas(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.raiz = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_solo_las_que_enlazan(self):
        css = _escribe(self.raiz, "estilos/a.css", "body{}")
        _escribe(self.raiz, "index.html", _html('<link rel="stylesheet" href="estilos/a.css">'))
        _escribe(self.raiz, "b.html", _html('<link rel="stylesheet" href="./estilos/a.css#x">'))
        _escribe(self.raiz, "c.html", _html('<link rel="stylesheet" href="otro.css">'))
        _escribe(self.raiz, "d.html", _html())
        nombres, motivo = paginas_afectadas(self.raiz, [css])
        self.assertEqual(nombres, ["b.html", "index.html"])
        self.assertIn("2 paginas", motivo)

    def test_b_js_con_query_y_ruta_absoluta(self):
        js = _escribe(self.raiz, "js/app.js", "console.log(1)")
        _escribe(self.raiz, "sub.html", _html('<script src="/js/app.js?v=3"></script>'))
        _escribe(self.raiz, "x.html", _html())
        self.assertEqual(paginas_afectadas(self.raiz, [js])[0], ["sub.html"])

    def test_c_css_importado_indirecto(self):
        hijo = _escribe(self.raiz, "css/tema.css", "a{}")
        _escribe(self.raiz, "css/base.css", '@import url("tema.css");')
        _escribe(self.raiz, "uno.html", _html('<link rel="stylesheet" href="css/base.css">'))
        _escribe(self.raiz, "dos.html", _html())
        self.assertEqual(paginas_afectadas(self.raiz, [hijo])[0], ["uno.html"])

    def test_d_modulo_js_importado(self):
        mod = _escribe(self.raiz, "js/util.mjs", "export const a=1")
        _escribe(self.raiz, "js/main.js", "import { a } from './util.mjs';\nimport('./util.mjs');")
        _escribe(self.raiz, "p.html", _html('<script type="module" src="js/main.js"></script>'))
        _escribe(self.raiz, "q.html", _html())
        self.assertEqual(paginas_afectadas(self.raiz, [mod])[0], ["p.html"])

    def test_e_no_enlazado_muestreo(self):
        suelto = _escribe(self.raiz, "dinamico.js", "x")
        for n in ("a", "b", "c", "d", "index"):
            _escribe(self.raiz, f"{n}.html", _html())
        nombres, motivo = paginas_afectadas(self.raiz, [suelto], max_muestra=3)
        self.assertIn("index.html", nombres)
        self.assertLessEqual(len(nombres), 3)
        self.assertIn("muestreo", motivo)
        self.assertIn("dinamico.js", motivo)

    def test_f_sin_html(self):
        css = _escribe(self.raiz, "a.css", "")
        self.assertEqual(paginas_afectadas(self.raiz, [css]), ([], "sin .html en la carpeta"))

    def test_g_css_roto_sigue_detectado(self):
        css = _escribe(self.raiz, "roto.css", "body { color: red; @@@ {{{ ;;; url(")
        _escribe(self.raiz, "pag.html", _html('<link href="roto.css" rel="stylesheet">'))
        _escribe(self.raiz, "otra.html", _html())
        self.assertEqual(paginas_afectadas(self.raiz, [css])[0], ["pag.html"])

    def test_h_externo_no_confunde(self):
        css = _escribe(self.raiz, "a.css", "")
        _escribe(self.raiz, "ext.html", _html(
            '<link rel="stylesheet" href="https://cdn.x.com/a.css">'
            '<script src="//cdn.x.com/a.css"></script><link href="data:text/css,a{}">'))
        _escribe(self.raiz, "ok.html", _html('<link rel="stylesheet" href="a.css">'))
        self.assertEqual(paginas_afectadas(self.raiz, [css])[0], ["ok.html"])

    def test_i_tope_12(self):
        css = _escribe(self.raiz, "a.css", "")
        for i in range(15):
            _escribe(self.raiz, f"p{i:02d}.html", _html('<link rel="stylesheet" href="a.css">'))
        nombres, motivo = paginas_afectadas(self.raiz, [css])
        self.assertEqual(len(nombres), 12)
        self.assertEqual(nombres, [f"p{i:02d}.html" for i in range(12)])
        self.assertIn("15", motivo)

    def test_ciclo_css(self):
        a = _escribe(self.raiz, "a.css", '@import "b.css";')
        _escribe(self.raiz, "b.css", '@import "a.css";')
        _escribe(self.raiz, "i.html", _html('<link href="a.css" rel="stylesheet">'))
        self.assertEqual(paginas_afectadas(self.raiz, [a])[0], ["i.html"])


if __name__ == "__main__":
    unittest.main()
