"""Pruebas de arreglar_proyecto.py con carpetas temporales."""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath

import arreglar_proyecto as A


class TestAndroidDrive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def proyecto(self, raiz: str) -> Path:
        p = self.base / raiz / "miapp"
        (p / "app" / "res").mkdir(parents=True)
        (p / "app" / "build").mkdir()
        (p / "settings.gradle.kts").write_text("", encoding="utf-8")
        (p / "build.gradle.kts").write_text("plugins {}\n", encoding="utf-8")
        (p / "app" / "build.gradle.kts").write_text("", encoding="utf-8")
        (p / "app" / "res" / "desktop.ini").write_text("x", encoding="utf-8")
        return p

    def correr(self, p: Path, **k) -> tuple[int, str]:
        s = io.StringIO()
        with contextlib.redirect_stdout(s):
            r = A.analizar_y_aplicar(p, k.get("aplicar", False), k.get("solo_ini", False), k.get("es_drive", False))
        return r, s.getvalue()

    def test_reconoce_drive_en_cada_sistema(self):
        for ruta in (PureWindowsPath(r"G:\Mi unidad\apps\x"), PureWindowsPath(r"H:\My Drive\x"),
                     PurePosixPath("/Users/a/Library/CloudStorage/GoogleDrive-a@example.com/My Drive/x"), PurePosixPath("/home/a/google-drive/x"),
                     PurePosixPath("/home/a/GoogleDrive/x")):
            with self.subTest(ruta=str(ruta)):
                self.assertTrue(A.en_drive(ruta))
        self.assertFalse(A.en_drive(PureWindowsPath(r"C:\Users\a\AndroidStudioProjects\x")))

    def test_fuera_de_drive_lo_dice_y_no_toca_nada(self):
        p = self.proyecto("local")
        r, s = self.correr(p, aplicar=True)
        self.assertEqual(r, 0)
        self.assertIn("no esta en Google Drive", s)
        self.assertTrue((p / "app" / "res" / "desktop.ini").exists())
        self.assertTrue((p / "app" / "build").exists())

    def test_simula_y_luego_aplica(self):
        p = self.proyecto("Mi unidad")
        r, s = self.correr(p)
        self.assertEqual(r, 0)
        self.assertIn("SIMULACION", s)
        self.assertTrue((p / "app" / "build").exists())
        self.assertEqual(self.correr(p, aplicar=True)[0], 0)
        self.assertFalse((p / "app" / "res" / "desktop.ini").exists())
        self.assertFalse((p / "app" / "build").exists())
        self.assertEqual((p / "build.gradle.kts").read_text(encoding="utf-8").count("allprojects"), 1)
        self.assertIn("Todo limpio", self.correr(p, aplicar=True)[1])

    def test_carpeta_de_drive_con_otro_nombre(self):
        self.assertIn("SIMULACION", self.correr(self.proyecto("nube"), es_drive=True)[1])

    def test_carpeta_que_no_existe(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.correr(self.base / "nada")[0], 1)


if __name__ == "__main__":
    unittest.main()
