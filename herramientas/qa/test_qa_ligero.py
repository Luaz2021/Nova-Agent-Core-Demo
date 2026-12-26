"""Pruebas del QA nivel 1 "ligero" (14/12): salida de 1 linea, plazo por pasada, no repetir con el mismo sello.
Repos git temporales; NOVA_QA_SALIDA temporal (como test_qa.py). Ejecutar: python test_qa_ligero.py"""
import contextlib
import io
import os
import sys
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import test_qa as T  # noqa: E402  (reutiliza repo(), tocar(), Base y los temporales de entorno)
import qa  # noqa: E402

DUERME = ["{python}", "-c", "import time; time.sleep(30)"]


def cli(*argv):
    """Ejecuta qa.main(argv) y devuelve (codigo, lineas de stdout)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = qa.main(list(argv))
    return rc, [x for x in buf.getvalue().splitlines() if x.strip()]


def informes(salida: Path):
    return sorted(salida.rglob("INFORME_QA_N1_*.md")) if salida.exists() else []


class TestLigero(T.Base):
    def setUp(self):
        super().setUp()
        os.environ.pop("NOVA_QA_MAX_S", None)

    def tearDown(self):
        os.environ.pop("NOVA_QA_MAX_S", None)
        super().tearDown()

    def _repo_ok(self, qa_extra=None):
        r = T.repo({"mod.py": T.MOD_OK, "test_mod.py": T.TEST_OK}, {**T.QA_BASE, **(qa_extra or {})})
        T.tocar(r, "mod.py", T.MOD_OK + "\n# cambio\n")
        return r

    def test_ok_una_sola_linea(self):
        r = self._repo_ok()
        rc, lineas = cli("nivel1", "--proyecto", str(r))
        self.assertEqual(rc, 0, lineas)
        self.assertEqual(len(lineas), 1, lineas)
        self.assertTrue(lineas[0].startswith("QA NIVEL 1: OK"), lineas[0])
        self.assertLessEqual(len(lineas[0]), 200)
        self.assertIn("tests: 1 archivos OK", lineas[0])

    def test_corte_por_tiempo_no_es_falla(self):
        r = self._repo_ok({"tests": {"comando": DUERME}})
        t = time.time()
        rc, lineas = cli("nivel1", "--proyecto", str(r), "--max-segundos", "2")
        dur = time.time() - t
        self.assertLess(dur, 12, f"tardo {dur:.1f} s")
        self.assertEqual(rc, 2, lineas)
        self.assertEqual(len(lineas), 1, lineas)
        self.assertTrue(lineas[0].startswith("QA NIVEL 1: CORTADO"), lineas[0])
        # en un equipo lento, en 2 s tampoco da tiempo a los pasos de antes: "sin pasar secretos, jdbc, tests"
        self.assertRegex(lineas[0], r"sin pasar (\w+, )*tests\b")
        d = qa.nivel1(str(r), max_segundos=2, forzar=True)
        self.assertEqual(d["resultado"], "INCOMPLETO")
        self.assertTrue(d["cortado"])
        self.assertEqual(d["errores"], [])
        self.assertTrue(any("tiempo agotado (2 s)" in x for x in d["incompleto"]), d["incompleto"])

    def test_no_repetir_con_el_mismo_sello(self):
        r = self._repo_ok()
        rc, l1 = cli("nivel1", "--proyecto", str(r))
        self.assertEqual(rc, 0, l1)
        n = len(informes(self.salida))
        self.assertEqual(n, 1)
        sello1 = qa.leer_sello(qa.raiz_de(r))
        rc, l2 = cli("nivel1", "--proyecto", str(r))
        self.assertEqual(rc, 0, l2)
        self.assertEqual(len(l2), 1, l2)
        self.assertTrue(l2[0].startswith("QA NIVEL 1: OK (sin cambios desde el sello de "), l2[0])
        self.assertIn("no se repite", l2[0])
        self.assertEqual(len(informes(self.salida)), n, "no debe escribir informe nuevo")
        self.assertEqual(qa.leer_sello(qa.raiz_de(r)), sello1, "no debe reescribir el sello")
        self.assertTrue(qa.nivel1(str(r))["repetido"])
        # --forzar: repite
        time.sleep(1.1)  # el nombre del informe lleva segundos
        rc, l3 = cli("nivel1", "--proyecto", str(r), "--forzar")
        self.assertNotIn("no se repite", l3[0])
        self.assertEqual(len(informes(self.salida)), n + 1)
        # cambiar un archivo: repite
        T.tocar(r, "mod.py", T.MOD_OK + "\n# otro cambio\n")
        time.sleep(1.1)
        d = qa.nivel1(str(r))
        self.assertNotIn("repetido", d)
        self.assertEqual(d["resultado"], "OK")
        # cambiar el qa.json: repite
        self.assertTrue(qa.nivel1(str(r))["repetido"])
        T.tocar(r, "qa.json", '{"nombre": "x", "plataformas": [], "notas": "cambio"}')
        time.sleep(1.1)
        d = qa.nivel1(str(r))
        self.assertNotIn("repetido", d)

    def test_sin_humo_distinto_repite(self):
        r = self._repo_ok()
        self.assertEqual(qa.nivel1(str(r))["resultado"], "OK")
        time.sleep(1.1)
        d = qa.nivel1(str(r), sin_humo=True)
        self.assertNotIn("repetido", d)

    def test_precedencia_max_segundos(self):
        os.environ["NOVA_QA_MAX_S"] = "33"
        self.assertEqual(qa._segundos_max(None, None), 33)
        self.assertEqual(qa._segundos_max(None, {"max_segundos": 44}), 44)
        self.assertEqual(qa._segundos_max(5, {"max_segundos": 44}), 5)
        self.assertEqual(qa._segundos_max(None, {"max_segundos": -1}), 33)
        self.assertEqual(qa._segundos_max(None, {"max_segundos": True}), 33)
        os.environ.pop("NOVA_QA_MAX_S")
        self.assertEqual(qa._segundos_max(None, None), 90)
        os.environ["NOVA_QA_MAX_S"] = "basura"
        self.assertEqual(qa._segundos_max(None, None), 90)
        # de extremo a extremo: el max_segundos de qa.json se aplica y el de la CLI lo pisa
        r = self._repo_ok({"tests": {"comando": DUERME}, "max_segundos": 2})
        d = qa.nivel1(str(r), forzar=True)
        self.assertEqual(d["max_segundos"], 2)
        self.assertTrue(d["cortado"])
        d = qa.nivel1(str(r), max_segundos=3, forzar=True)
        self.assertEqual(d["max_segundos"], 3)

    def test_validar_max_segundos(self):
        self.assertEqual(qa.validar_qa({"max_segundos": 30}), [])
        for malo in (0, -5, "30", True, None):
            self.assertTrue(any("max_segundos" in e for e in qa.validar_qa({"max_segundos": malo})), malo)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[1:]], verbosity=1)
