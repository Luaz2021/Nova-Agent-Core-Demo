"""Pruebas de nombres_env.py: carpetas temporales y valores inventados."""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import nombres_env as N


class TestNombres(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def poner(self, env: str | None, ejemplo: str | None):
        for nombre, texto in ((".env", env), (".env.example", ejemplo)):
            if texto is not None:
                (self.d / nombre).write_text(texto, encoding="utf-8")

    def correr(self, orden: str) -> tuple[int, str]:
        s = io.StringIO()
        with contextlib.redirect_stdout(s):
            r = N.main([orden, str(self.d)])
        return r, s.getvalue()

    def test_dice_lo_que_falta_sin_valores(self):
        self.poner("A=valorinventado\nVACIA=\nEXTRA=otroinventado\n", "A=\nB=\nVACIA=\n")
        r, s = self.correr("comparar")
        self.assertEqual(r, 1)
        self.assertIn("Faltan en este equipo: B", s)
        self.assertIn("vacias: VACIA", s)
        self.assertIn("EXTRA", s)
        self.assertNotIn("inventado", s)

    def test_un_valor_de_varias_lineas_no_se_cuela(self):
        self.poner('K="uno\nTROZO=dos\ntres"\nP=-----BEGIN X-----\nOTROTROZO==\n-----END X-----\nexport Z=1\n', "")
        self.assertEqual(list(N.nombres(self.d / ".env")), ["K", "P", "Z"])

    def test_apuntar_solo_nombres_y_no_toca_env(self):
        env = "A=1\nNUEVA=valorinventado\n"
        self.poner(env, "# comentario\nA=")
        self.assertEqual(self.correr("apuntar")[0], 0)
        self.assertEqual((self.d / ".env.example").read_text(encoding="utf-8"), "# comentario\nA=\nNUEVA=\n")
        self.assertEqual((self.d / ".env").read_text(encoding="utf-8"), env)
        self.assertEqual(self.correr("comparar")[0], 0)

    def test_proyecto_sin_env(self):
        r, s = self.correr("comparar")
        self.assertEqual(r, 0)
        self.assertIn("nada que comparar", s)


if __name__ == "__main__":
    unittest.main()
