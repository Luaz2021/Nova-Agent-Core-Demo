"""22/12 (Claude): pruebas de nova_perfiles.py. Offline, carpetas temporales. Ejecutar: python test_nova_perfiles.py"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_perfiles as np  # noqa: E402

BUENO = """---
name: lector
description: Solo lee.
subagent: true
tools: [read_file, send_message]
---
Cuerpo.
"""


class Perfiles(unittest.TestCase):
    def validar(self, texto: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "lector.md").write_text(texto, encoding="utf-8")
            salida = io.StringIO()
            with contextlib.redirect_stdout(salida):
                codigo = np.main(["validar", tmp])
            return codigo, salida.getvalue()

    def test_bueno(self):
        codigo, salida = self.validar(BUENO)
        self.assertEqual(codigo, 0, salida)
        self.assertNotIn("AVISO", salida)

    def test_nombre_mal_escrito(self):
        codigo, salida = self.validar(BUENO.replace("read_file", "read_flie"))
        self.assertEqual(codigo, 1)
        self.assertIn("read_flie", salida)

    def test_campo_que_falta(self):
        codigo, salida = self.validar(BUENO.replace("description: Solo lee.\n", ""))
        self.assertEqual(codigo, 1)
        self.assertIn("description", salida)

    def test_escritura_avisa_sin_fallar(self):
        codigo, salida = self.validar(BUENO.replace("send_message", "run_command"))
        self.assertEqual(codigo, 0, salida)
        self.assertIn("AVISO", salida)

    def test_lista_con_guiones(self):
        texto = BUENO.replace("tools: [read_file, send_message]", "tools:\n  - read_file\n  - nada")
        codigo, salida = self.validar(texto)
        self.assertEqual(codigo, 1)
        self.assertIn("'nada'", salida)


def correr(args: list[str]) -> tuple[int, str]:
    salida = io.StringIO()
    with contextlib.redirect_stdout(salida):
        codigo = np.main(args)
    return codigo, salida.getvalue()


COMPLETO = """Objetivo: sumar dos numeros
Archivos permitidos:
- C:\\x\\suma.py
Herramientas: read_file
C\u00f3mo se comprueba: pytest
**Qu\u00e9 no se toca:** nada mas
Ruta del informe: ninguna
"""


class Cuadrilla(unittest.TestCase):
    def test_perfil_sin_modelo_falla_y_asesor_no(self):
        for nombre, codigo in (("inventado", 1), ("asesor", 0)):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / f"{nombre}.md").write_text(BUENO.replace("lector", nombre), encoding="utf-8")
                real, salida = correr(["validar", tmp])
                self.assertEqual(real, codigo, salida)

    def test_perfiles_instalados(self):
        codigo, salida = correr(["validar"])
        self.assertEqual(codigo, 0, salida)

    def test_modelo(self):
        esperado = {"lector": "Gemini Hydrogen (Low)", "tester": "Gemini Hydrogen (Low)",
                    "programador": "Gemini Helium (Medium)", "arquitecto": "Gemini Helium (High)",
                    "revisor": "Gemini Helium (High)"}
        for perfil, modelo in esperado.items():
            self.assertEqual(correr(["modelo", perfil]), (0, modelo + "\n"))
        self.assertEqual(correr(["modelo", "asesor"])[0], 1)

    def test_encargo_completo(self):
        self.assertEqual(np.faltan_en_encargo(COMPLETO), [])

    def test_encargo_incompleto_una_linea(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "e.md"
            ruta.write_text(COMPLETO.replace("Herramientas: read_file\n", "").replace("ninguna", ""), encoding="utf-8")
            codigo, salida = correr(["encargo", str(ruta)])
        self.assertEqual(codigo, 1)
        self.assertEqual(salida, "FALTA en el encargo: Herramientas, Ruta del informe\n")

    def test_plantilla_sin_rellenar(self):
        plantilla = (Path(np.__file__).parent / "plantilla_encargo.md").read_text(encoding="utf-8")
        self.assertLess(len(plantilla.splitlines()), 25)
        self.assertEqual(np.faltan_en_encargo(plantilla), list(np.CAMPOS_ENCARGO))


if __name__ == "__main__":
    unittest.main()
