# -*- coding: utf-8 -*-
"""Piezas comunes de las herramientas del QA nivel 3 (n3).

Convenio de todas las CLI de n3 (igual que qa.py):
  codigo 0 = OK, 1 = FALLA, 2 = INCOMPLETO (no se pudo probar del todo), 3 = config invalida o accion negada.
  Escriben <salida>/<herramienta>.json y <herramienta>.md, y la 1a linea por pantalla es
  "QA-N3 <HERRAMIENTA>: OK|FALLA|INCOMPLETO|CONFIG" seguida de un resumen corto.
  El JSON lleva "ids": {"WEB-16": "OK"|"FALLA"|"INCOMPLETO"|"NO APLICA", ...} para poder volcarlo luego al
  informe de nivel 3, y "no_cubierto": [...] (lo que la herramienta NO ha probado).
"""
import functools
import http.server
import ipaddress
import json
import os
import re
import socket
import sys
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

N3 = Path(__file__).resolve().parent
QA = N3.parent
sys.path.append(str(QA))
import sistema  # noqa: E402  (diferencias entre Windows, macOS y Linux)

CODIGOS = {"OK": 0, "FALLA": 1, "INCOMPLETO": 2, "CONFIG": 3}

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


# ------------------------------------------------------------------ entorno
def python_n3():
    """Python con las dependencias de n3 (pytest, httpx, schemathesis, locust, playwright...)."""
    env = os.environ.get("QA_N3_PYTHON")
    if env and Path(env).exists():
        return env
    return str(sistema.python_de(sistema.entornos_dir() / "qa-n3") or sys.executable)


def node_modulo(*partes):
    """Ruta dentro de n3/node_modules (instalado por instalar_entorno.py)."""
    p = N3.joinpath("node_modules", *partes)
    return p if p.exists() else None


def ruta_axe():
    """axe.min.js local: QA_AXE_PATH > n3/node_modules/axe-core > qa/axe.min.js. Nunca se descarga de la red."""
    for c in (os.environ.get("QA_AXE_PATH", ""), str(N3 / "node_modules" / "axe-core" / "axe.min.js"),
              str(QA / "axe.min.js")):
        if c and Path(c).is_file():
            return Path(c)
    return None


# ------------------------------------------------------------------ hosts
LOCALES = {"localhost", "127.0.0.1", "::1", "[::1]"}


def es_local(url):
    """True solo si la URL apunta a esta maquina (localhost, 127.x, ::1, *.localhost, *.test)."""
    h = (urlparse(url).hostname or "").lower()
    if not h:
        return False
    if h in LOCALES or h.endswith(".localhost") or h.endswith(".test"):
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def es_externo(url, origen):
    """True si la peticion va a otro host distinto del de la web probada."""
    a, b = urlparse(url), urlparse(origen)
    if a.scheme in ("data", "blob", "about", "chrome-extension"):
        return False
    return (a.hostname or "") != (b.hostname or "") or (a.port != b.port)


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _SilencioHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class ServidorEstatico:
    """Sirve una carpeta en 127.0.0.1:<puerto libre> en un hilo. Uso: with ServidorEstatico(carpeta) as url: ..."""

    def __init__(self, carpeta):
        self.carpeta = str(Path(carpeta).resolve())
        self.srv = None

    def __enter__(self):
        h = functools.partial(_SilencioHandler, directory=self.carpeta)
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", puerto_libre()), h)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{self.srv.server_address[1]}"

    def __exit__(self, *a):
        if self.srv:
            self.srv.shutdown()
            self.srv.server_close()


# ------------------------------------------------------------------ qa.json
def leer_qa_json(proyecto):
    """Lee <proyecto>/qa.json (o None). Lanza ValueError si no es JSON valido."""
    p = Path(proyecto) / "qa.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"qa.json invalido: {e}") from e


# ------------------------------------------------------------------ secretos en la salida
def limpiar(s):
    if s is None:
        return s
    s = str(s)
    s = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+", r"\1[oculto]", s)
    s = re.sub(r"(?i)((?:token|key|secret|password|passwd|pwd|clave|apikey|api_key|auth|session|sid)[\"']?\s*[=:]\s*[\"']?)[^&\s\"',}]+",
               r"\1[oculto]", s)
    s = re.sub(r"\beyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+", "[oculto]", s)
    return s


def limpiar_obj(o):
    if isinstance(o, str):
        return limpiar(o)
    if isinstance(o, list):
        return [limpiar_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: limpiar_obj(v) for k, v in o.items()}
    return o


# ------------------------------------------------------------------ informe
class Informe:
    """Acumula hallazgos y escribe <salida>/<nombre>.json + .md con el convenio de n3."""

    def __init__(self, nombre, salida, objetivo=""):
        self.nombre = nombre
        self.salida = Path(salida)
        self.salida.mkdir(parents=True, exist_ok=True)
        self.objetivo = objetivo
        self.fallos, self.avisos, self.no_cubierto, self.notas = [], [], [], []
        self.ids = {}
        self.datos = {}
        self.incompleto = False

    def fallo(self, id_lista, que, **extra):
        self.fallos.append({"id": id_lista, "que": que, **extra})
        self.marcar(id_lista, "FALLA")

    def aviso(self, id_lista, que, **extra):
        self.avisos.append({"id": id_lista, "que": que, **extra})

    def marcar(self, id_lista, estado):
        """Estado por id: FALLA gana a INCOMPLETO, que gana a OK."""
        if not id_lista:
            return
        orden = {"OK": 0, "NO APLICA": 0, "INCOMPLETO": 1, "FALLA": 2}
        prev = self.ids.get(id_lista)
        if prev is None or orden.get(estado, 0) > orden.get(prev, 0):
            self.ids[id_lista] = estado

    def resultado(self):
        if self.fallos:
            return "FALLA"
        if self.incompleto or any(v == "INCOMPLETO" for v in self.ids.values()):
            return "INCOMPLETO"
        return "OK"

    def escribir(self, resumen=""):
        res = self.resultado()
        d = {"herramienta": self.nombre, "resultado": res, "codigo": CODIGOS[res],
             "fecha": datetime.now().isoformat(timespec="seconds"), "objetivo": self.objetivo,
             "resumen": resumen, "ids": self.ids, "fallos": self.fallos, "avisos": self.avisos,
             "no_cubierto": self.no_cubierto, "notas": self.notas, **self.datos}
        d = limpiar_obj(d)
        (self.salida / f"{self.nombre}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        L = [f"# QA nivel 3 - {self.nombre}: {res}", "", f"- Objetivo: {d['objetivo']}", f"- Fecha: {d['fecha']}",
             f"- Resumen: {d['resumen']}", "", "## Por id de lista", ""]
        L += [f"- {k}: {v}" for k, v in sorted(d["ids"].items())] or ["- (ninguno)"]
        L += ["", f"## Fallos ({len(d['fallos'])})", ""]
        L += [f"- [{f['id']}] {f['que']}" for f in d["fallos"]] or ["Ninguno."]
        L += ["", f"## Avisos ({len(d['avisos'])})", ""]
        L += [f"- [{a['id']}] {a['que']}" for a in d["avisos"]] or ["Ninguno."]
        if d["notas"]:
            L += ["", "## Notas", ""] + [f"- {n}" for n in d["notas"]]
        L += ["", "## No cubierto", ""] + ([f"- {n}" for n in d["no_cubierto"]] or ["- (nada declarado)"])
        (self.salida / f"{self.nombre}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
        return d

    def terminar(self, resumen=""):
        """Escribe el informe, imprime el resumen y sale con el codigo del convenio."""
        d = self.escribir(resumen)
        print(f"QA-N3 {self.nombre.upper()}: {d['resultado']}")
        if resumen:
            print(limpiar(resumen))
        for f in d["fallos"][:15]:
            print(f"  FALLA [{f['id']}] {f['que']}")
        for a in d["avisos"][:10]:
            print(f"  aviso [{a['id']}] {a['que']}")
        print(f"Informe: {self.salida / (self.nombre + '.md')}")
        sys.exit(d["codigo"])


def config_invalida(nombre, motivo):
    """Sale con codigo 3 (config invalida o accion negada) sin escribir informe."""
    print(f"QA-N3 {nombre.upper()}: CONFIG")
    print(limpiar(motivo))
    sys.exit(3)
