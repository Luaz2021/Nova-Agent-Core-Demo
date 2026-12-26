#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Test: qa_cliente.py contra la web trampa (9 fallos plantados + cosas buenas).

Ejecutar:  python test_qa_trampa.py        (PYTHONIOENCODING=utf-8)
"""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI / "trampa"))
import servidor  # noqa: E402

# Cada fallo plantado: categorias aceptadas y texto que debe aparecer en elemento/pagina/ocurrio.
FALLOS_ESPERADOS = [
    {"nombre": "1 boton muerto",          "cats": {"boton_muerto"},       "clave": "#btn-muerto"},
    {"nombre": "2 enlace interno roto",   "cats": {"enlace_roto"},        "clave": "/no-existe.html"},
    {"nombre": "3 imagen rota",           "cats": {"imagen_rota"},        "clave": "#img-rota"},
    {"nombre": "4 error JS al pulsar",    "cats": {"error_js"},           "clave": "#btn-error"},
    {"nombre": "5 form acepta vacio",     "cats": {"formulario_vacio"},   "clave": "#f-vacio"},
    {"nombre": "6 form vulnerable XSS",   "cats": {"xss"},                "clave": "#f-xss"},
    {"nombre": "7 doble envio",           "cats": {"doble_envio"},        "clave": "#f-doble"},
    {"nombre": "8 ruta privada expuesta", "cats": {"privada_expuesta"},   "clave": "/cuenta.html"},
    {"nombre": "9 endpoint 500",          "cats": {"http_5xx"},           "clave": "#f-500"},
]
# Fallos "colaterales" legitimos de lo plantado (mismo defecto visto por otra via): no son falsos positivos.
COLATERALES = [
    {"cats": {"recurso_4xx"}, "clave": "no-hay-foto.png"},      # la imagen rota tambien da 404 de recurso
    {"cats": {"error_consola"}, "clave": "#btn-error"},         # el error JS puede salir tambien en consola
]
# Elementos buenos: ningun fallo funcional puede apuntar a ellos.
BUENOS = ["#btn-menu", "#btn-fetch", "#f-ok", "#img-buena", "#f-login", "logo.svg", "/sobre.html", "#contenido", "/admin.html", "/login.html"]


def texto_fallo(f):
    e = f["elemento"]
    return " ".join([f["pagina"], e.get("selector", ""), e.get("texto", ""), e.get("href", ""), f["ocurrio"]])


def encaja(f, regla):
    return f["categoria"] in regla["cats"] and regla["clave"] in texto_fallo(f)


class TestTrampa(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.puerto = servidor.arrancar(0)
        cls.salida = AQUI / "salidas" / "trampa"
        cmd = [sys.executable, str(AQUI / "qa_cliente.py"), "--url", f"http://127.0.0.1:{cls.puerto}",
               "--rutas", "/", "--rutas-privadas", "/cuenta.html,/admin.html", "--salida", str(cls.salida)]
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        t = time.time()
        cls.proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env, timeout=600)
        cls.dur = time.time() - t
        print("\n--- salida de qa_cliente.py ---\n" + cls.proc.stdout + cls.proc.stderr[-1500:])
        cls.inf = json.loads((cls.salida / "informe.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def test_detecta_los_9_fallos(self):
        faltan = [r["nombre"] for r in FALLOS_ESPERADOS if not any(encaja(f, r) for f in self.inf["fallos"])]
        detectados = len(FALLOS_ESPERADOS) - len(faltan)
        print(f"\nDETECTADOS: {detectados}/{len(FALLOS_ESPERADOS)}  (faltan: {faltan or 'ninguno'})")
        self.assertEqual(faltan, [], f"No detectados: {faltan}")

    def test_cero_falsos_positivos_funcionales(self):
        reglas = FALLOS_ESPERADOS + COLATERALES
        sobrantes = [f for f in self.inf["fallos"] if not any(encaja(f, r) for r in reglas)]
        sobre_buenos = [f for f in self.inf["fallos"] if any(b in " ".join([f["elemento"].get("selector", ""), f["elemento"].get("texto", ""), f["elemento"].get("href", "")]) for b in BUENOS)]
        print(f"FALSOS POSITIVOS FUNCIONALES: {len(sobrantes)} (sobre elementos buenos: {len(sobre_buenos)})")
        for f in sobrantes:
            print("   sobrante:", f["id"], f["categoria"], texto_fallo(f)[:160])
        self.assertEqual(sobrantes, [])
        self.assertEqual(sobre_buenos, [])

    def test_codigo_salida_y_formato(self):
        self.assertEqual(self.proc.returncode, 1)
        self.assertRegex(self.inf["cabecera"], r"^\d+ acciones probadas, \d+ fallos funcionales, \d+ avisos$")
        for f in self.inf["fallos"]:
            for k in ("id", "gravedad", "pagina", "elemento", "pasos", "esperado", "ocurrio"):
                self.assertTrue(f.get(k), f"{f['id']} sin {k}")
            self.assertTrue(f["captura"] and (self.salida / f["captura"]).is_file(), f"{f['id']} sin captura")
        md = (self.salida / "informe_qa_cliente.md").read_text(encoding="utf-8")
        self.assertIn("FALLOS FUNCIONALES", md)
        self.assertIn("AVISOS", md)

    def test_el_doble_envio_llego_al_servidor(self):
        pedidos = [c for r, c in servidor.Manejador.registro if r == "/api/pedido"]
        self.assertGreaterEqual(len(pedidos), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
