"""Servidor local para ver la web en http://127.0.0.1:8763 (Windows, macOS y Linux). Sin registro: pythonw no tiene consola."""
import functools
import http.server
import os
import sys

sys.stdout = sys.stderr = open(os.devnull, "w")
carpeta = os.path.dirname(os.path.abspath(__file__))
manejador = functools.partial(http.server.SimpleHTTPRequestHandler, directory=carpeta)
http.server.ThreadingHTTPServer(("127.0.0.1", 8763), manejador).serve_forever()
