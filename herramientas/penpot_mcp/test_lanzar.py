"""Tests de lanzar.py sin red ni instalar nada (todo en una carpeta temporal)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lanzar  # noqa: E402


class Lanzar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.pk = base / "node_modules" / "@penpot" / "mcp"
        self.pk.mkdir(parents=True)
        for nombre, valor in {"BASE": base, "PK": self.pk, "LOG": base / "servidor.log", "CANDADO": base / ".candado"}.items():
            p = mock.patch.object(lanzar, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def yaml(self, texto):
        (self.pk / "pnpm-workspace.yaml").write_text(texto, encoding="utf-8")
        lanzar.permisos_pnpm()
        return (self.pk / "pnpm-workspace.yaml").read_text(encoding="utf-8")

    def test_da_permiso_a_esbuild_y_sharp(self):
        for antes in ("packages:\n  - a\n", "allowBuilds:\n  esbuild: set this to true or false\n",
                      "allowBuilds:\n  esbuild: set this to true or false\n  sharp: set this to true or false\n"):
            t = self.yaml(antes)
            self.assertIn("  esbuild: true", t)
            self.assertIn("  sharp: true", t)
            self.assertEqual(t.count("allowBuilds:"), 1)

    def test_sin_node_lo_dice_en_el_log_y_suelta_el_candado(self):
        with mock.patch.object(lanzar, "escucha", return_value=False), mock.patch.object(lanzar, "programa", return_value=None):
            self.assertFalse(lanzar.asegurar_servidor())
        self.assertIn("falta Node.js", lanzar.LOG.read_text(encoding="utf-8"))
        self.assertFalse(lanzar.CANDADO.exists())

    def test_si_ya_escucha_no_hace_nada(self):
        with mock.patch.object(lanzar, "escucha", return_value=True):
            self.assertTrue(lanzar.asegurar_servidor())
        self.assertFalse(lanzar.LOG.exists())


if __name__ == "__main__":
    unittest.main()
