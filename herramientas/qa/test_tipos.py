"""Pruebas del paso "tipos" del QA nivel 1. Ejecutar: python test_tipos.py"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_qa as T  # noqa: E402  (repos y salidas temporales)
import qa  # noqa: E402
import tipos  # noqa: E402

FALLOS = """import json


def f(a, b=1):
    return a


json.dmps({})
"x".uper()
f()
f(1, 2, 3)
f(1, c=2)
(3)()
noesta(1)
"""
RUIDO = """import importlib.util
import noexiste_x

try:
    import opcional_x
except ImportError:
    opcional_x = None


class A:
    pass


a = A()
a.puesto = 1
print(a.puesto, noexiste_x, getattr(a, "z", None))
"""


@unittest.skipUnless(tipos.ejecutable(), "ty no instalado")
class TestTipos(unittest.TestCase):
    def mirar(self, texto, python=None, propios=()):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "m.py"
            f.write_text(texto, encoding="utf-8")
            return tipos.revisar(Path(d), [f], python, set(propios))

    def test_fallos_de_verdad_y_tope_de_cinco(self):
        with mock.patch.object(tipos, "MAX_POR_ARCHIVO", 50):
            _, av = self.mirar(FALLOS)
        self.assertEqual([int(a.split(":")[1].split()[0]) for a in av], [8, 9, 10, 11, 12, 13, 14], av)
        resumen, av = self.mirar(FALLOS)
        self.assertEqual(len(av), 5)
        self.assertIn("y 3 avisos mas", av[-1])
        self.assertIn("7 avisos (solo informa)", resumen)

    def test_ruido_fuera_e_imports_solo_con_entorno(self):
        self.assertEqual(self.mirar(RUIDO)[1], [])
        _, av = self.mirar(RUIDO, Path(sys.executable))
        self.assertEqual(len(av), 1, av)
        self.assertIn("noexiste_x", av[0])
        self.assertEqual(self.mirar(RUIDO, Path(sys.executable), ["noexiste_x"])[1], [])


class TestEnElQA(T.Base):
    def nivel1(self):
        r = T.repo({"mod.py": T.MOD_OK, "test_mod.py": T.TEST_OK}, T.QA_BASE)
        T.tocar(r, "mod.py", T.MOD_OK + "\n\ndef g():\n    return suma(1)\n")
        return qa.nivel1(r)

    @unittest.skipUnless(tipos.ejecutable(), "ty no instalado")
    def test_avisa_y_sigue_ok(self):
        d = self.nivel1()
        self.assertEqual(d["resultado"], "OK", d)
        self.assertTrue([a for a in d["avisos"] if a["paso"] == "tipos" and "missing-argument" in a["mensaje"]], d["avisos"])

    def test_sin_ty_o_roto_sigue_ok_y_lo_dice(self):
        with mock.patch.object(tipos, "ejecutable", return_value=None):
            d = self.nivel1()
        self.assertEqual(d["resultado"], "OK", d)
        self.assertIn("tipos: ty no esta instalado, paso saltado", d["pasos"])
        with mock.patch.object(tipos, "revisar", side_effect=RuntimeError):
            self.assertEqual(self.nivel1()["resultado"], "OK")


if __name__ == "__main__":
    unittest.main()
