# -*- coding: utf-8 -*-
"""Tests de las herramientas de backend de n3 (contrato, endpoints, carga) contra la API trampa (trampa_api/app.py).

  <python de qa-n3> test_api_n3.py            (unittest; tarda un par de minutos: arranca la trampa varias veces)
Cada herramienta arranca y apaga su propio servidor (--proyecto); un test usa ademas --url con un servidor arrancado aqui.
"""
import json
import os
import secrets
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun  # noqa: E402

TRAMPA = AQUI / "trampa_api"
PY = comun.python_n3()
# 14/12: los tokens de prueba se generan al arrancar (un literal largo hacia saltar el escaner de secretos)
ENV_CUENTAS = {"TRAMPA_TOKEN_USUARIO": "tok-usuario-prueba-" + secrets.token_hex(5),
               "TRAMPA_TOKEN_ADMIN": "tok-admin-prueba-" + secrets.token_hex(5),
               "TRAMPA_USUARIO_USUARIO": "ana", "TRAMPA_CLAVE_USUARIO": "ana-clave-qa-11",
               "TRAMPA_USUARIO_ADMIN": "root", "TRAMPA_CLAVE_ADMIN": "root-clave-qa-22"}


def lanzar(herramienta, *args, fallos=False, sin_tokens=False, timeout=420):
    """(codigo, stdout, informe json|None). La salida va a una carpeta temporal nueva."""
    with tempfile.TemporaryDirectory(prefix="qa_n3_api_") as d:
        env = {**os.environ, **ENV_CUENTAS, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1"}
        env.pop("TRAMPA_FALLOS", None)
        if fallos:
            env["TRAMPA_FALLOS"] = "1"
        if sin_tokens:
            env.pop("TRAMPA_TOKEN_USUARIO"), env.pop("TRAMPA_TOKEN_ADMIN")
        r = subprocess.run([PY, str(AQUI / f"{herramienta}.py"), *args, "--salida", d], env=env, capture_output=True, timeout=timeout)
        out = r.stdout.decode("utf-8", "replace")
        j = Path(d) / f"{herramienta}.json"
        return r.returncode, out, (json.loads(j.read_text(encoding="utf-8")) if j.is_file() else None)


def ids_fallo(j):
    return {f["id"] for f in j["fallos"]}


def textos(j, id_):
    return " | ".join(f["que"] for f in j["fallos"] if f["id"] == id_)


class TestLimpio(unittest.TestCase):
    """Modo limpio: las tres herramientas dan OK, sin falsos positivos."""

    @classmethod
    def setUpClass(cls):
        p = ["--proyecto", str(TRAMPA)]
        cls.contrato = lanzar("contrato", *p)
        cls.endpoints = lanzar("endpoints", *p)
        cls.carga = lanzar("carga", *p, "--segundos", "6", "--rate-limit")

    def test_contrato_ok(self):
        rc, out, j = self.contrato
        self.assertEqual((rc, j["resultado"]), (0, "OK"), out)
        self.assertTrue(out.startswith("QA-N3 CONTRATO: OK"))
        self.assertEqual({k: j["ids"][k] for k in ("API-06", "API-08", "API-09", "API-11")}, dict.fromkeys(("API-06", "API-08", "API-09", "API-11"), "OK"))
        self.assertEqual(j["avisos"], [])

    def test_endpoints_ok(self):
        rc, out, j = self.endpoints
        self.assertEqual((rc, j["resultado"]), (0, "OK"), out + json.dumps(j["fallos"]))
        for i in ("API-02", "API-07", "API-09", "API-10", "API-11", "API-12", "API-18", "API-20"):
            self.assertEqual(j["ids"].get(i), "OK", i)
        self.assertEqual(j["avisos"], [])
        self.assertTrue(j["tiempos_ms"])

    def test_carga_ok(self):
        rc, out, j = self.carga
        self.assertEqual((rc, j["resultado"]), (0, "OK"), out)
        self.assertEqual((j["ids"]["API-21"], j["ids"]["API-22"], j["ids"]["API-17"]), ("OK", "OK", "OK"))
        self.assertGreater(j["carga"]["peticiones_total"], 20)

    def test_json_y_salida_sin_secretos(self):
        for rc, out, j in (self.contrato, self.endpoints, self.carga):
            blob = out + json.dumps(j)
            for v in ENV_CUENTAS.values():
                self.assertNotIn(v, blob)


class TestFallos(unittest.TestCase):
    """Modo con fallos plantados F1..F9: cada herramienta caza los suyos."""

    @classmethod
    def setUpClass(cls):
        p = ["--proyecto", str(TRAMPA)]
        cls.contrato = lanzar("contrato", *p, fallos=True)
        cls.endpoints = lanzar("endpoints", *p, fallos=True)
        cls.carga = lanzar("carga", *p, "--segundos", "6", "--p95-ms", "150", "--rate-limit", fallos=True)

    def test_contrato(self):
        rc, out, j = self.contrato
        self.assertEqual((rc, j["resultado"]), (1, "FALLA"), out)
        self.assertTrue({"API-06", "API-08", "API-09", "API-11"} <= ids_fallo(j), j["ids"])
        self.assertIn("/pistas/{pista_id}", textos(j, "API-06"))          # F2
        self.assertIn("/reservas", textos(j, "API-08"))                   # F1
        self.assertIn("PUT /perfil", textos(j, "API-08") + textos(j, "API-11"))   # F5
        self.assertIn("GET /perfil", textos(j, "API-09"))                 # F3
        self.assertIn("curl", textos(j, "API-08"))                        # ejemplo reproducible

    def test_endpoints(self):
        rc, out, j = self.endpoints
        self.assertEqual((rc, j["resultado"]), (1, "FALLA"), out)
        self.assertIn("nota", textos(j, "API-11"))                        # F1 (emoji en nota)
        self.assertIn("GET /perfil", textos(j, "API-09"))                 # F3
        self.assertIn("GET /admin/usuarios", textos(j, "API-10"))         # F4
        self.assertIn("sin telefono", textos(j, "API-12"))                # F5
        self.assertIn("Allow-Credentials", textos(j, "API-18"))           # F6
        self.assertIn("token", textos(j, "API-20"))                       # F9
        self.assertNotIn("tok-usuario-prueba", json.dumps(j))

    def test_carga(self):
        rc, out, j = self.carga
        self.assertEqual((rc, j["resultado"]), (1, "FALLA"), out)
        self.assertIn("/informes/resumen", textos(j, "API-21"))           # F7
        self.assertTrue(any(a["id"] == "API-17" for a in j["avisos"]), j["avisos"])   # F8


class TestOtros(unittest.TestCase):
    def test_carga_url_no_local_codigo_3(self):
        for url in ("http://example.com", "http://192.0.2.10:8000", "https://api.miproyecto.com"):
            rc, out, _ = lanzar("carga", "--url", url, "--proyecto", str(TRAMPA), timeout=60)
            self.assertEqual(rc, 3, (url, out))
            self.assertIn("QA-N3 CARGA: CONFIG", out)

    def test_endpoints_url_no_local_codigo_3(self):
        rc, out, _ = lanzar("endpoints", "--url", "http://example.com", "--proyecto", str(TRAMPA), timeout=60)
        self.assertEqual(rc, 3, out)

    def test_contrato_sin_openapi_incompleto(self):
        with comun.ServidorEstatico(tempfile.mkdtemp(prefix="qa_n3_vacio_")) as url:
            rc, out, j = lanzar("contrato", "--url", url, timeout=120)
        self.assertEqual((rc, j["resultado"]), (2, "INCOMPLETO"), out)
        self.assertEqual([j["ids"][i] for i in ("API-06", "API-08", "API-11")], ["NO APLICA"] * 3)
        self.assertIn("sin OpenAPI: usar endpoints.py", " ".join(j["notas"]))

    def test_config_invalida_codigo_3(self):
        with tempfile.TemporaryDirectory() as d:
            malo = Path(d) / "malo.json"
            malo.write_text(json.dumps({"cuentas": {"usuario": {"token_env": "tok-real-1234"}},
                                        "backend": {"endpoints": [{"metodo": "GET", "ruta": "/x"}]}}), encoding="utf-8")
            rc, out, _ = lanzar("endpoints", "--url", "http://127.0.0.1:9", "--endpoints", str(malo), timeout=60)
        self.assertEqual(rc, 3, out)
        rc, out, _ = lanzar("endpoints", timeout=60)
        self.assertEqual(rc, 3, out)

    def test_endpoints_con_login_sin_token_env(self):
        rc, out, j = lanzar("endpoints", "--proyecto", str(TRAMPA), sin_tokens=True)
        self.assertEqual((rc, j["resultado"]), (0, "OK"), out + json.dumps(j["fallos"]))

    def test_endpoints_con_url_y_servidor_externo(self):
        puerto = comun.puerto_libre()
        env = {**os.environ, **ENV_CUENTAS}
        env.pop("TRAMPA_FALLOS", None)
        srv = subprocess.Popen([PY, "-m", "uvicorn", "app:app", "--port", str(puerto)], cwd=str(TRAMPA), env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        try:
            import time
            import httpx
            for _ in range(80):
                try:
                    if httpx.get(f"http://127.0.0.1:{puerto}/health", timeout=2).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.5)
            rc, out, j = lanzar("endpoints", "--url", f"http://127.0.0.1:{puerto}", "--proyecto", str(TRAMPA))
            self.assertEqual((rc, j["resultado"]), (0, "OK"), out)
            self.assertNotIn("API-20", j["ids"])                      # sin servidor propio no hay log que mirar
            self.assertTrue(any("API-20" in n for n in j["no_cubierto"]))
            rc, out, j = lanzar("carga", "--url", f"http://127.0.0.1:{puerto}", "--proyecto", str(TRAMPA), "--segundos", "4",
                                "--motor", "propio")
            self.assertEqual((rc, j["resultado"]), (0, "OK"), out)
            self.assertEqual(j["carga"]["motor"], "propio")
        finally:
            comun.sistema.matar_arbol(srv.pid)
            srv.wait(timeout=10)


if __name__ == "__main__":
    unittest.main(verbosity=2)
