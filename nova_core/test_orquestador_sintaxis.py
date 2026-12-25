"""22/12 (Claude): un .py que no compila es ERROR del orquestador, no aviso (ruff nuevo lo llama "invalid-syntax").
Ejecutar: python test_orquestador_sintaxis.py"""

import os

os.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import orquestador as o  # noqa: E402


@unittest.skipUnless(o._ruff(), "ruff no instalado")
class TestSintaxis(unittest.TestCase):
    def severidades(self, texto: str) -> list[tuple[str, str]]:
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "mod.py"
            f.write_text(texto, encoding="utf-8")
            _, avisos = o._revisar_python(f, autofix=False)
        return [(a["codigo"], o.severidad(a, ".py")) for a in avisos]

    def test_no_compila_es_error(self):
        s = self.severidades("def f(:\n    pass\n")
        self.assertTrue(s)
        self.assertEqual({x[1] for x in s}, {"error"}, s)

    def test_codigo_fosil_sigue_siendo_aviso(self):
        s = self.severidades("from typing import List\n\nx: List[int] = []\n")
        self.assertTrue(s)
        self.assertEqual({x[1] for x in s}, {"aviso"}, s)


if __name__ == "__main__":
    unittest.main()
