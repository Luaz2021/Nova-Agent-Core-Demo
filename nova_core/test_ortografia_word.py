"""Corrector de Word (redaccion/ortografia.py): encuentra los fallos y, si Word se pasa de tiempo, ni rompe ni lo deja abierto (23/12)."""
import subprocess
import sys
import unittest
from unittest import mock

from redaccion import ortografia as o


def words() -> set[str]:
    r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq WINWORD.EXE", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace")
    return {ln.split('","')[1] for ln in r.stdout.splitlines() if ln.startswith('"WINWORD')}


def hay_word() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Word.Application"))
        return True
    except OSError:
        return False


@unittest.skipUnless(hay_word(), "sin Word instalado")
class TestWord(unittest.TestCase):
    def test_encuentra_los_fallos_de_varios_parrafos(self):
        malas, _ = o.revisar_texto("La reunion empieza pronto.\n\nEl horno esta averiado y no calienta.\n\nCompramos una lavadoraz nueva.")
        self.assertIn("lavadoraz", malas)
        self.assertIn("reunion", malas)

    def test_las_tildes_llegan_enteras(self):
        self.assertIn("lavadóraz", o.revisar_texto("Compramos una lavadóraz nueva.")[0])
        self.assertEqual(o.revisar_texto("Compramos una lavadóraz nueva.", extra="lavadóraz")[0], [])

    def test_texto_limpio(self):
        self.assertEqual(o.revisar_texto("La casa tiene tres ventanas.")[0], [])

    def test_si_se_pasa_de_tiempo_avisa_y_cierra_su_word(self):
        antes = words()
        texto = "\n".join(f"Palabro{chr(97 + i % 26)}zq xwqz{chr(97 + i // 26)}k rtyqp." for i in range(400))
        with mock.patch.object(o, "LIMITE_S", 12):
            malas, avisos = o.revisar_texto(texto)
        self.assertEqual(malas, [])
        self.assertIn("TimeoutExpired", avisos[0])
        self.assertEqual(words() - antes, set())


if __name__ == "__main__":
    unittest.main()
