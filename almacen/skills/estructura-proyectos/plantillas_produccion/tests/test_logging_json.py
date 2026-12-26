"""Tests del modulo de logs en Python. Ejecutar:  python -m unittest tests/test_logging_json.py  (sin dependencias)."""
import asyncio
import io
import json
import logging
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "logs" / "python"))
import logging_json as lj  # noqa: E402


async def app_ok(scope, receive, send):
    await send({"type": "http.response.start", "status": 200, "headers": []})
    await send({"type": "http.response.body", "body": b"ok"})


async def app_5xx(scope, receive, send):
    await send({"type": "http.response.start", "status": 503, "headers": []})
    await send({"type": "http.response.body", "body": b""})


async def app_rota(scope, receive, send):
    raise RuntimeError("fallo con juan@example.com")


def llamar(app, cabeceras=None, path="/pedidos"):
    flujo = io.StringIO()
    lj.configure_logging(flujo=flujo)
    enviados = []

    async def send(m):
        enviados.append(m)

    scope = {"type": "http", "method": "GET", "path": path, "headers": cabeceras or []}
    error = None
    try:
        asyncio.run(lj.LoggingJsonMiddleware(app)(scope, None, send))
    except RuntimeError as e:
        error = e
    lineas = [json.loads(x) for x in flujo.getvalue().splitlines()]
    return lineas, enviados, error


class T(unittest.TestCase):
    def test_propaga_x_request_id(self):
        lineas, env, _ = llamar(app_ok, [(b"x-request-id", b"abc-12345678")])
        self.assertEqual(lineas[0]["correlation_id"], "abc-12345678")
        self.assertIn((b"x-request-id", b"abc-12345678"), env[0]["headers"])
        for k in ("level", "method", "path", "status", "duration_ms", "ts"):
            self.assertIn(k, lineas[0])
        self.assertEqual((lineas[0]["level"], lineas[0]["status"], lineas[0]["path"]), ("INFO", 200, "/pedidos"))

    def test_genera_si_falta_y_si_es_invalido(self):
        for cab in ([], [(b"x-request-id", b"malo\nINYECTADO")]):
            lineas, env, _ = llamar(app_ok, cab)
            cid = lineas[0]["correlation_id"]
            self.assertRegex(cid, r"^[0-9a-f]{32}$")
            self.assertIn((b"x-request-id", cid.encode()), env[0]["headers"])

    def test_niveles_y_excepcion(self):
        self.assertEqual(llamar(app_5xx)[0][0]["level"], "ERROR")
        lineas, _, error = llamar(app_rota)
        self.assertIsNotNone(error)  # se vuelve a lanzar
        self.assertEqual((lineas[0]["level"], lineas[0]["status"]), ("ERROR", 500))
        self.assertNotIn("juan@example.com", json.dumps(lineas))

    def test_no_loguea_query_string(self):
        lineas, _, _ = llamar(app_ok, path="/x")
        self.assertNotIn("?", lineas[0]["path"])

    def test_correlation_id_en_otros_logs(self):
        flujo = io.StringIO()
        lj.configure_logging(flujo=flujo)

        async def app(scope, receive, send):
            logging.getLogger("app").info("dentro")
            await app_ok(scope, receive, send)

        asyncio.run(lj.LoggingJsonMiddleware(app)({"type": "http", "method": "GET", "path": "/", "headers":
                                                  [(b"x-request-id", b"corr-87654321")]}, None, lambda m: asyncio.sleep(0)))
        lineas = [json.loads(x) for x in flujo.getvalue().splitlines()]
        self.assertEqual([l["correlation_id"] for l in lineas], ["corr-87654321"] * 2)

    def test_tacha_datos_personales_y_secretos(self):
        sucio = ("mail ana.lopez@correo.es dni 12345678Z iban ES9121000418450200051332 tarjeta 4111 1111 1111 1111 "
                 "Authorization: Bearer abc.def.ghi password=hunter2 postgres://admin:s3cr3t\x40db/x "
                 "sk" "-abcdefghijklmnopqrstuv ghp_abcdefghijklmnopqrstuvwxyz")
        limpio = lj.tachar(sucio)
        for dato in ("ana.lopez", "12345678Z", "ES9121", "4111", "abc.def.ghi", "hunter2", "s3cr3t", "sk-abcdef", "ghp_abc"):
            self.assertNotIn(dato, limpio, dato)
        self.assertIn(lj.TACHADO, limpio)
        d = lj.tachar({"user": "x", "password": "p", "nested": {"api_key": "k", "nota": "ok"}})
        self.assertEqual((d["password"], d["nested"]["api_key"], d["nested"]["nota"]), (lj.TACHADO, lj.TACHADO, "ok"))

    def test_filtro_tacha_mensaje_de_log(self):
        flujo = io.StringIO()
        lj.configure_logging(flujo=flujo)
        logging.getLogger("app").info("login de %s con token=%s", "luz@x.com", "zzz999")
        linea = flujo.getvalue()
        self.assertNotIn("luz@x.com", linea)
        self.assertNotIn("zzz999", linea)

    def test_apaga_log_de_acceso_de_uvicorn(self):
        # Probado en Docker (15/12/2026): el access log de uvicorn salia en texto y con ?email=... en la URL
        texto = logging.getLogger("uvicorn.access")
        texto.addHandler(logging.StreamHandler(io.StringIO()))
        flujo = io.StringIO()
        lj.configure_logging(flujo=flujo)
        logging.getLogger("uvicorn.access").info('1.2.3.4 - "GET /p?email=ana@ejemplo.test HTTP/1.1" 200')
        logging.getLogger("uvicorn.error").info("Application startup complete.")
        lineas = [json.loads(x) for x in flujo.getvalue().splitlines()]
        self.assertEqual([x["msg"] for x in lineas], ["Application startup complete."])
        self.assertEqual(logging.getLogger("uvicorn.access").handlers, [])


if __name__ == "__main__":
    unittest.main()
