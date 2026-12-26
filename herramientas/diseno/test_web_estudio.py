"""web.py nueva desvia al estudio de diseno los pedidos premium / con efectos / demo / practica (05/12/2026,)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import web  # noqa: E402


def correr(carpeta: Path, pedido: str, *extra: str):
    r = subprocess.run([sys.executable, str(AQUI / "web.py"), "nueva", str(carpeta), pedido, *extra],
                       capture_output=True, text=True, env={**__import__('os').environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}, encoding="utf-8", errors="replace", timeout=120)
    return r.returncode, r.stdout + r.stderr


class TestDesvio(unittest.TestCase):
    def test_detecta(self):
        for p in ("web premium para un cortador de jamón", "una web con efectos para mi bar", "algo muy vistosa",
                  "tipo Awwwards para un estudio", "demo para una clínica dental", "web de práctica de bicis",
                  "web con WebGL", "web en 3D para una joyería"):
            self.assertTrue(web.pide_estudio(p), p)
        for p in ("web para mi heladería en Valencia", "quiero una web bonita para mi peluquería", "web de un despacho de abogados"):
            self.assertFalse(web.pide_estudio(p), p)

    def test_nueva_premium_sale_4_con_comando(self):
        with tempfile.TemporaryDirectory() as t:
            carpeta = Path(t) / "jamon"
            rc, out = correr(carpeta, "web premium para un cortador de jamón", "--auto")
            self.assertEqual(rc, 4, out)
            self.assertIn("diseno", out)
            self.assertIn(str(carpeta.resolve()), out)
            self.assertIn("cortador de jamón", out)
            self.assertFalse(carpeta.exists(), "no debe crear nada de la biblioteca")

    def test_molde_biblioteca_fuerza_la_basica(self):
        with tempfile.TemporaryDirectory() as t:
            # sin --auto: la biblioteca pide la entrevista (rc 3) -> prueba que NO se desvio al estudio
            rc, out = correr(Path(t) / "x", "demo para una heladería", "--molde", "biblioteca")
            self.assertEqual(rc, 3, out)
            self.assertIn("AVISO: montaje antiguo con --molde biblioteca", out)

    def test_puerta_unica_nueva_ya_no_monta_moldes_por_defecto(self):
        """06/12: TODO encargo (tambien uno normal y con --auto) va al estudio; nada de moldes de la biblioteca."""
        with tempfile.TemporaryDirectory() as t:
            for pedido in ("web para mi heladería en Valencia", "quiero una web bonita para mi peluquería", "web de un despacho de abogados"):
                carpeta = Path(t) / "web_normal"
                rc, out = correr(carpeta, pedido, "--auto")
                self.assertEqual(rc, 4, out)
                self.assertIn("ESTUDIO DE DISENO", out)
                self.assertIn("web.py", out)
                self.assertIn(" diseno ", out)
                self.assertIn(pedido, out)
                self.assertIn("--molde biblioteca", out)       # el montaje antiguo solo con la bandera, y lo dice
                self.assertIn("normal|chill|top|premium", out)
                self.assertFalse(carpeta.exists(), "no debe crear carpeta ni montar nada")

    def test_molde_capitulos_tambien_exige_la_bandera(self):
        with tempfile.TemporaryDirectory() as t:
            rc, out = correr(Path(t) / "reloj", "web para una relojería de lujo", "--auto")
            self.assertEqual(rc, 4, out)
            self.assertFalse((Path(t) / "reloj").exists())

    def test_molde_auto_ya_no_existe(self):
        with tempfile.TemporaryDirectory() as t:
            rc, out = correr(Path(t) / "x", "web para mi heladería", "--molde", "auto")
            self.assertEqual(rc, 2, out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
