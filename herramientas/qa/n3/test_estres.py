# -*- coding: utf-8 -*-
"""Tests de estres.py. <python de qa-n3> test_estres.py [TestPuro]
TestPuro no arranca nada. TestReal levanta un servidor propio en 127.0.0.1 que se ahoga con pocos usuarios (~1 min)."""
import contextlib
import http.server
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import comun  # noqa: E402
import estres  # noqa: E402


def e(n, p95=100, err=0.0, pet=50):
    return {"usuarios": n, "p95_ms": p95, "errores_pct": err, "peticiones": pet, "ram_libre_mb": 3000}


class TestPuro(unittest.TestCase):
    def test_escalones(self):
        self.assertEqual(estres.escalones(100), [10, 25, 50, 65, 80, 100])
        self.assertEqual(estres.escalones(100, "80,20,20"), [20, 80])
        self.assertEqual(estres.escalones(9999)[-1], estres.MAX_USUARIOS)
        self.assertEqual(estres.escalones(2)[0], 1)
        for malo in ("a,b", "-5"):
            with self.assertRaises(ValueError):
                estres.escalones(1, malo)

    def test_frases(self):
        r = estres.resumir
        f, v = r([e(80), e(120, 1400)], "tiempo")
        self.assertEqual((f, v), ("Va bien hasta 80 usuarios a la vez; con 120 empieza a ir lenta (tarda 1,4 s).", "OK"))
        self.assertIn("12,5 % de errores", r([e(80), e(120, err=12.5)], "errores")[0])
        self.assertIn("deja de responder", r([e(80), e(120, pet=0)], "errores")[0])
        self.assertEqual(r([e(5, 900)], "tiempo"), ("Ya con 5 usuarios a la vez va lenta (tarda 900 ms).", "FALLA"))
        self.assertEqual(r([e(10), e(20)], "fin")[1], "OK")
        self.assertEqual(r([], "corte")[1], "INCOMPLETO")

    def test_contra_el_pico(self):
        r = estres.resumir
        self.assertEqual(r([e(80), e(120, 1400)], "tiempo", 60)[1], "OK")
        self.assertEqual(r([e(80), e(120, 1400)], "tiempo", 120)[1], "FALLA")
        self.assertEqual(r([e(80), e(120, 1400)], "tiempo", 100)[1], "INCOMPLETO")  # entre 80 y 120 no se sabe
        self.assertEqual(r([e(40)], "fin", 60)[1], "INCOMPLETO")

    def test_parar_por_memoria_o_limite_no_culpa_a_la_app(self):
        for m in ("ram", "429", "corte"):
            f, v = estres.resumir([e(40), e(80)], m)
            self.assertEqual(v, "INCOMPLETO", m)
            self.assertIn("Va bien hasta 40", f)
            self.assertIn("no porque la app", f)

    def test_pico_del_plan(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(estres.pico_del_plan(d))
            (Path(d) / "ANTEPROYECTO.md").write_text(
                "## 10. Plan de pruebas\n\n- **Usuarios a la vez, en el peor momento:** 60\n", encoding="utf-8")
            self.assertEqual(estres.pico_del_plan(d), 60)

    def test_solo_localhost(self):
        for url in ("https://ejemplo.com", "http://192.168.1.10:8000", "http://localhost.ejemplo.com", "http://0.0.0.0:80"):
            out = io.StringIO()
            with mock.patch.object(sys, "argv", ["estres.py", "--url", url, "--rutas", "/"]), \
                    mock.patch.object(estres, "correr") as correr, contextlib.redirect_stdout(out):
                with self.assertRaises(SystemExit) as c:
                    estres.main()
            self.assertEqual(c.exception.code, 3, url)
            correr.assert_not_called()
        self.assertNotIn("permitir-remoto", (AQUI / "estres.py").read_text(encoding="utf-8"))
        self.assertIn("allow_redirects=False", estres.LOCUSTFILE)


class Lento(http.server.BaseHTTPRequestHandler):
    """Atiende de una en una y tarda 0,05 s: aguanta ~20 peticiones por segundo."""
    turno = threading.Lock()

    def do_GET(self):
        with self.turno:
            time.sleep(0.05)
        with contextlib.suppress(OSError):
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


class TestReal(unittest.TestCase):
    def lanzar(self, *args):
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lento)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as d:
                r = subprocess.run([comun.python_n3(), str(AQUI / "estres.py"), "--url", f"http://127.0.0.1:{srv.server_address[1]}",
                                    "--rutas", "/", "--salida", d, "--segundos-escalon", "10", *args], capture_output=True, timeout=150)
                return r.returncode, r.stdout.decode("utf-8", "replace"), json.loads((Path(d) / "estres.json").read_text(encoding="utf-8"))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_encuentra_el_limite_y_para(self):
        rc, out, j = self.lanzar("--escalones", "4,60,90", "--ram-min-mb", "1024")
        s = j["estres"]
        self.assertEqual((rc, s["motivo_parada"]), (0, "tiempo"), out)
        self.assertEqual([x["usuarios"] for x in s["escalones"]], [4, 60])  # no llega a 90
        self.assertIn("Va bien hasta 4 usuarios a la vez; con 60 empieza a ir lenta", out)

    def test_para_por_memoria(self):
        rc, out, j = self.lanzar("--escalones", "2,4", "--ram-min-mb", "9999999")
        self.assertEqual((rc, j["estres"]["motivo_parada"]), (2, "ram"), out)
        self.assertEqual(len(j["estres"]["escalones"]), 1)


if __name__ == "__main__":
    unittest.main()
