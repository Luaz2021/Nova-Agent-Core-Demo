#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Mini servidor de la web trampa: estáticos + unos pocos endpoints POST.

Uso directo:  python servidor.py [puerto]     (0 = puerto libre)
Desde el test: from servidor import arrancar
"""
import json
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent / "sitio"


class Manejador(SimpleHTTPRequestHandler):
    registro = []  # (ruta, cuerpo) de cada POST recibido

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(RAIZ), **k)

    def log_message(self, *a):
        pass

    def _json(self, codigo, obj):
        cuerpo = json.dumps(obj).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        ruta = self.path.split("?")[0]
        if ruta == "/admin.html":  # ruta privada BIEN protegida: redirige al login
            self.send_response(302)
            self.send_header("Location", "/login.html")
            self.end_headers()
            return
        if ruta == "/api/ok":
            return self._json(200, {"ok": True})
        return super().do_GET()

    def do_HEAD(self):
        ruta = self.path.split("?")[0]
        if ruta == "/admin.html":
            self.send_response(302)
            self.send_header("Location", "/login.html")
            self.end_headers()
            return
        return super().do_HEAD()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        cuerpo = self.rfile.read(n).decode("utf-8", "replace") if n else ""
        ruta = self.path.split("?")[0]
        Manejador.registro.append((ruta, cuerpo))
        if ruta == "/api/falla":  # el 500 plantado
            return self._json(500, {"error": "fallo interno plantado"})
        if ruta == "/api/pedido":
            time.sleep(0.15)
        if ruta in ("/api/newsletter", "/api/contacto", "/api/pedido"):
            return self._json(200, {"ok": True})
        return self._json(404, {"error": "no existe"})


def arrancar(puerto=0):
    """Devuelve (servidor, puerto). Corre en un hilo daemon."""
    Manejador.registro.clear()
    srv = ThreadingHTTPServer(("127.0.0.1", puerto), Manejador)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    s, p = arrancar(p)
    print(f"Trampa en http://127.0.0.1:{p}/  (Ctrl+C para parar)")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        s.shutdown()
