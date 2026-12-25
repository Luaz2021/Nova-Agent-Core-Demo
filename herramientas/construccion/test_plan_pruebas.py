"""Tests de plan_pruebas.py (unittest, sin red). El criterio es el hablado con el usuario el 24/12/2026."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan_pruebas as pp  # noqa: E402

BASE = {"normal": "5", "pico": "15", "datos": "ninguno", "login": "no", "varios_clientes": "no", "reservas": "no",
        "internet": "sí", "fechas": "ninguna"}


def dec(**k) -> dict:
    r = pp.proponer({**BASE, **k})
    assert not r["preguntas"], r["preguntas"]
    return {p["clave"]: p["decision"] for p in r["pruebas"]}


def fila(clave, **k) -> dict:
    return next(p for p in pp.proponer({**BASE, **k})["pruebas"] if p["clave"] == clave)


def apartado(datos=None, filas=None) -> str:
    d = {**BASE, **(datos or {})}
    L = ["# X", "", "## 9. Riesgos", "", "nada", "", "## 10. Plan de pruebas", ""]
    L += [f"- **{et}:** {d[k]}" for k, et, _, _ in pp.CAMPOS]
    L += ["", pp.CABECERA, "|---|---|---|---|---|"]
    L += filas or [f"| {n} | {{{{SÍ / BÁSICA / NO}}}} | {{{{...}}}} | {{{{...}}}} | {{{{...}}}} |" for _, n in pp.PRUEBAS]
    return "\n".join(L + ["", "## 11. Estimación", "", "| Prueba | Horas |", "|---|---|", "| Carga ligera | 3 |", ""])


class TestCriterio(unittest.TestCase):
    def test_web_de_presentacion(self):
        self.assertEqual(dec(), {"carga": "NO", "seguridad": "BÁSICA", "pentest": "NO", "estres": "NO"})
        self.assertEqual(dec(pico="500")["estres"], "BÁSICA")

    def test_app_interna_pequena(self):
        d = dec(login="sí", internet="no")
        self.assertEqual((d["pentest"], d["estres"]), ("NO", "NO"))
        d = dec(login="sí", internet="no", datos="personales")
        self.assertEqual((d["pentest"], d["estres"]), ("SÍ", "NO"))

    def test_tienda_o_reservas_las_dos(self):
        d = dec(reservas="sí", login="sí", datos="personales")
        self.assertEqual((d["pentest"], d["estres"]), ("SÍ", "SÍ"))

    def test_facturas_o_varios_clientes(self):
        for k in ({"datos": "facturas"}, {"varios_clientes": "sí"}):
            d = dec(login="sí", **k)
            self.assertEqual((d["pentest"], d["estres"]), ("SÍ", "NO"), k)
            self.assertEqual(dec(login="sí", pico="21", **k)["estres"], "SÍ")
        self.assertIn("uno no ve lo de otro", fila("pentest", login="sí", varios_clientes="sí")["por_que"])

    def test_pagos_salud_menores_externo(self):
        for x in ("pagos", "datos de salud", "nombres de menores"):
            d = dec(datos=x)
            self.assertEqual((d["pentest"], d["estres"]), ("SÍ", "SÍ"), x)
            self.assertIn("de fuera", fila("pentest", datos=x)["por_que"])
        self.assertNotIn("de fuera", fila("pentest", datos="personales")["por_que"])

    def test_capa_y_repeticion(self):
        f = fila("estres", reservas="sí", fechas="los puentes de mayo")
        self.assertIn("antes de los puentes de mayo", f["repetir"])
        self.assertIn("05", f["capa"])
        for x in ("login", "permisos", "pagos", "subida de archivos", "API nueva"):
            self.assertIn(x, fila("pentest", datos="personales")["repetir"])
        self.assertEqual(fila("estres")["capa"], "-")


class TestDatos(unittest.TestCase):
    def test_lo_que_falta_se_pregunta(self):
        for k, _, _, pregunta in pp.CAMPOS:
            for v in ("", None, "{{...}}", "no sé", "[PENDIENTE]", "¿?"):
                r = pp.proponer({**BASE, k: v})
                self.assertEqual((r["preguntas"], r["pruebas"]), ([pregunta], []), (k, v))
        self.assertEqual(len(pp.proponer({})["preguntas"]), len(pp.CAMPOS))
        self.assertTrue(pp.proponer({**BASE, "normal": 50, "pico": 5})["preguntas"])
        self.assertTrue(pp.proponer({**BASE, "login": "quizá más adelante"})["preguntas"])

    def test_lecturas(self):
        for s, v in (("unos 1.500", 1500), ("10-20", 20), (0, 0), ("muchos", None)):
            self.assertEqual(pp.leer_numero(s), v, s)
        for s, v in (("personales (nombre y teléfono), sin pagos", {"personales"}), ("ninguno", set()),
                     ("no guarda datos personales", set()), ("pagos y personales", {"pagos", "personales"}),
                     ("cosas", None)):
            self.assertEqual(pp.leer_datos(s), v, s)
        for s, v in (("Sí, con roles", True), ("No", False), ("solo dentro de la empresa", False), ("depende", None)):
            self.assertEqual(pp.leer_si_no(s), v, s)


class TestDocumento(unittest.TestCase):
    def test_escribir_y_comprobar(self):
        t = apartado({"reservas": "sí", "datos": "personales"})
        self.assertIn("falta decidir", pp.comprobar(t)[0][0])
        n, preg = pp.escribir(t)
        self.assertEqual(preg, [])
        self.assertEqual(pp.comprobar(n), ([], []))
        self.assertNotIn("{{", n)
        self.assertIn("| Carga ligera | 3 |", n)  # no toca las tablas de otros apartados
        self.assertEqual(pp.escribir(n)[0], n)

    def test_faltas_y_avisos(self):
        self.assertIn("falta la sección", pp.comprobar("# X\n\n## 1. Resumen\n")[0][0])
        t = apartado({"pico": "{{...}}"})
        self.assertIn("en el peor momento", pp.comprobar(t)[0][0])
        self.assertEqual(pp.escribir(t)[0], t)
        cambiado = pp.escribir(apartado())[0].replace("| Pentest | NO |", "| Pentest | SÍ |")
        faltas, avisos = pp.comprobar(cambiado)
        self.assertEqual(faltas, [])
        self.assertIn("decisión del usuario", avisos[0])


class TestPendientes(unittest.TestCase):
    def test_avisa_de_lo_no_hecho_y_enlaza_lo_hecho(self):
        with tempfile.TemporaryDirectory() as d:
            raiz = Path(d)
            qa = raiz / "2_versiones" / "pruebas" / "qa"
            texto = pp.escribir(apartado({"reservas": "sí", "datos": "personales"}))[0]
            self.assertEqual(len([x for x in pp.pendientes(texto, raiz, qa) if "sin hacer" in x]), 4)
            for dia, n, res in (("2026-12-20", "estres", "OK"), ("2026-12-24", "estres", "FALLA"),
                                ("2026-12-24", "carga", "OK"), ("2026-12-24", "gitleaks", "OK"),
                                ("2026-12-24", "semgrep", "FALLA")):
                p = qa / f"n3_{dia}" / n / f"{n}.json"
                p.parent.mkdir(parents=True)
                p.write_text(json.dumps({"resultado": res}), encoding="utf-8")
            (raiz / "docs").mkdir()
            (raiz / "docs" / "ALCANCE_pentest.md").write_text("x", encoding="utf-8")
            r = {k: next(x for x in pp.pendientes(texto, raiz, qa) if n in x) for k, n in pp.PRUEBAS}
            self.assertIn("hecha:", r["carga"])
            self.assertIn("resultado FALLA", r["estres"])
            self.assertIn("n3_2026-12-24", r["estres"])
            self.assertIn("resultado FALLA", r["seguridad"])
            self.assertIn("sin hacer", r["pentest"])  # el alcance no es un informe
            (raiz / "docs" / "INFORME_PENTEST.md").write_text("x", encoding="utf-8")
            self.assertTrue(any("INFORME_PENTEST.md" in x for x in pp.pendientes(texto, raiz, qa)))

    def test_lo_que_no_toca_no_avisa(self):
        with tempfile.TemporaryDirectory() as d:
            av = pp.pendientes(pp.escribir(apartado())[0], d, Path(d) / "qa")
            self.assertEqual(len(av), 1)  # solo la revision basica de seguridad
            self.assertEqual(pp.pendientes("# viejo, sin plan\n", d, d), [])


if __name__ == "__main__":
    unittest.main()
