#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""humo_flet.py - humo de pantallas Flet SIN navegador y SIN red real.

Solo stdlib + flet (0.28.x). No importa nada de Nova. Se lanza con el Python DEL PROYECTO
(el que tiene flet), normalmente desde qa.py como subproceso:

    python humo_flet.py --qa qa.json --proyecto <raiz> --salida humo.json
                        [--vistas a,b] [--roles x,y] [--fixtures <carpeta>]
    python humo_flet.py --qa qa.json --proyecto <raiz> --salida flujo.json --flujo <flujo.json>
      (QA nivel 2: un flujo corto por rol: rellenar / clic / espera_texto sobre la vista inicial; ver main_flujo)

    python humo_flet.py --modo-web --proyecto <raiz> --salida <carpeta> [--tope S]
      (A5: NO hace el humo sin navegador: delega en n3/flet_web.py, la app Flet en modo web con Playwright, con el Python
       del entorno qa-n3; --salida es una CARPETA. Sin entorno qa-n3: mensaje claro y codigo 2.)

Codigo de salida: 0 sin errores, 1 con errores, 2 configuracion invalida.

Que hace por cada vista x rol (ver LEEME.md / el informe del encargo):
  - Construye una ft.Page REAL de Flet con una Connection falsa (registra comandos y devuelve
    ids). page.update(), page.open(dialogo)... pasan por el serializador real
    (Control.build_update_commands / _build_add_commands) y ademas se hace json.dumps de los
    comandos con el CommandEncoder de Flet (lo que haria el socket real).
  - Red falsa: parchea requests.Session.request y httpx (Client/AsyncClient.send). Sin regla:
    se lanza ConnectionError/ConnectError (documentado) y hallazgo `red_sin_mock` (aviso).
    socket.connect / getaddrinfo a cualquier host no loopback queda bloqueado.
  - Intercepta page.run_task / page.run_thread / Thread.start lanzados desde codigo del proyecto
    (los aplaza y los ejecuta tras montar). Durante la construccion es `carrera_montaje`.
  - Recorre el arbol (View + overlay + dialogos abiertos) con reglas de maquetacion que en
    Flutter revientan en el CLIENTE (L1, L2, L3) y busca textos de error pintados.
  - Explorador de clics: rehace la vista desde cero por cada camino de clics (BFS).
"""
import sys
import os

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import argparse
import asyncio
import collections
import concurrent.futures
import contextlib
import copy
import importlib
import inspect
import io
import ipaddress
import json
import logging
import math
import shutil
import socket
import tempfile
import threading
import traceback
import types

SELF = os.path.normcase(os.path.abspath(__file__)).replace("\\", "/")
TIMEOUT_TAREA = 10.0
TEXTOS_ERROR_BASE = ["Traceback", "has no attribute", "object is not", "not subscriptable",
                     "KeyError", "TypeError", "AttributeError", "NoneType"]
EXCLUIDOS = ("/site-packages/", "/.venv/", "/venv/", "/__pycache__/", "/dist-packages/")

# ---------------------------------------------------------------- estado global
RAIZ = ""            # ruta real de la raiz del proyecto
RAIZ_N = ""          # normalizada, con "/" final
FIXTURES = ""
E = None             # Ejecucion actual (la usan los parches)
_cache_norm = {}


class ConfigInvalida(Exception):
    pass


def _norm(p):
    r = _cache_norm.get(p)
    if r is None:
        r = os.path.normcase(os.path.abspath(p)).replace("\\", "/")
        _cache_norm[p] = r
    return r


def es_proyecto(path):
    if not path or not RAIZ_N or path.startswith("<"):
        return False
    p = _norm(path)
    if not p.startswith(RAIZ_N) or p == SELF:
        return False
    return not any(x in p for x in EXCLUIDOS)


def rel(path):
    try:
        return os.path.relpath(path, RAIZ).replace("\\", "/")
    except ValueError:
        return str(path).replace("\\", "/")


def pila_proyecto(skip=1, maxn=3):
    """Hasta maxn frames de codigo del proyecto, del mas interno al mas externo."""
    out = []
    try:
        f = sys._getframe(skip)
    except ValueError:
        return out
    while f is not None and len(out) < maxn:
        fn = f.f_code.co_filename
        if es_proyecto(fn):
            out.append("%s:%d" % (rel(fn), f.f_lineno))
        f = f.f_back
    return out


# ---------------------------------------------------------------- flet
try:
    import flet as ft
    from flet.core.connection import Connection
    from flet.core.protocol import CommandEncoder
except Exception as _e:  # pragma: no cover
    ft = None
    Connection = object
    CommandEncoder = None
    _FLET_ERR = "%s: %s" % (type(_e).__name__, _e)
else:
    _FLET_ERR = ""


def flet_version():
    if ft is None:
        return ""
    try:
        import importlib.metadata as md
        return md.version("flet")
    except Exception:
        return getattr(ft, "version", "") or getattr(ft, "__version__", "") or ""


class ConexionFalsa(Connection):
    """Connection de Flet que no habla con nadie: registra comandos y devuelve ids."""

    def __init__(self):
        super().__init__()
        self.n = 0
        self.comandos = []

    def _nuevo_id(self):
        self.n += 1
        return "_%d" % self.n

    def send_command(self, session_id, command):
        self.comandos.append(command)
        return types.SimpleNamespace(result="", error="")

    def send_commands(self, session_id, commands):
        results = []
        for c in commands:
            self.comandos.append(c)
            if c.name == "add":
                ids = []
                for sub in c.commands:
                    i = sub.attrs.get("id") if isinstance(sub.attrs, dict) else None
                    ids.append(i if isinstance(i, str) and i else self._nuevo_id())
                results.append(" ".join(ids))
            elif c.name == "get":
                results.append("")
        # lo que haria el servidor real al enviar al cliente: serializar a JSON
        json.dumps(commands, cls=CommandEncoder)
        return types.SimpleNamespace(results=results, error="")


# ---------------------------------------------------------------- utilidades de arbol
def finito(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def infinito(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isinf(x)


def tiene_expand(c):
    e = getattr(c, "expand", None)
    return e not in (None, False, 0)


def scroll_activo(v):
    if v is None or v is False:
        return False
    return str(getattr(v, "value", v)).lower() not in ("none", "false", "")


def _cls(c):
    return type(c).__name__


def es_scroll_v(c):
    if isinstance(c, ft.View):
        return scroll_activo(getattr(c, "scroll", None))
    if isinstance(c, ft.Column):
        return scroll_activo(c.scroll)
    if isinstance(c, (ft.ListView, ft.GridView)):
        return not getattr(c, "horizontal", False)
    return False


def es_scroll_h(c):
    if isinstance(c, ft.Row):
        return scroll_activo(c.scroll)
    if isinstance(c, (ft.ListView, ft.GridView)):
        return bool(getattr(c, "horizontal", False))
    return False


def primer_texto(c, prof=0):
    if prof > 6:
        return ""
    if isinstance(c, ft.Text):
        return str(c.value or "")
    try:
        hijos = c._get_children()
    except Exception:
        return ""
    for h in hijos:
        if isinstance(h, ft.Control):
            t = primer_texto(h, prof + 1)
            if t:
                return t
    return ""


def etiqueta(c):
    for a in ("text", "label", "tooltip"):
        try:
            v = getattr(c, a, None)
        except Exception:
            v = None
        if isinstance(v, str) and v.strip():
            return v.strip()[:40]
    t = primer_texto(c)
    if t.strip():
        return t.strip()[:40]
    ic = getattr(c, "icon", None)
    if ic:
        return str(getattr(ic, "value", ic))[:40]
    return _cls(c)


_CONTENEDORES = ("Row", "Column", "ListView", "GridView", "View", "Stack", "ResponsiveRow")


def desc(c):
    e = _cls(c) if _cls(c) in _CONTENEDORES else etiqueta(c)
    return "%s «%s»" % (_cls(c), e) if e != _cls(c) else _cls(c)


def origen(c):
    o = getattr(c, "_qa_origen", None)
    if o:
        return o[0], list(o)
    return "?", []


# ---------------------------------------------------------------- red / sockets / hilos
def _es_loopback(host):
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    host = str(host)
    if host in ("", "localhost", "ip6-localhost"):
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def _cuerpo_regla(regla):
    if "json_archivo" in regla:
        p = os.path.join(FIXTURES, regla["json_archivo"])
        with open(p, "rb") as f:
            return f.read(), "application/json"
    if "json" in regla:
        return json.dumps(regla["json"]).encode("utf-8"), "application/json"
    if "texto" in regla:
        return str(regla["texto"]).encode("utf-8"), "text/plain"
    return b"{}", "application/json"


def _buscar_regla(metodo, url):
    e = E
    if e is None:
        return None
    for r in e.reglas_red:
        m = r.get("metodo")
        if m and str(m).upper() != str(metodo).upper():
            continue
        u = r.get("url_contiene")
        if u and u not in url:
            continue
        return r
    return None


_instalados = False


def instalar_parches():
    global _instalados
    if _instalados:
        return
    _instalados = True

    # --- sockets: nada sale de loopback
    o_connect = socket.socket.connect
    o_connect_ex = socket.socket.connect_ex
    o_getaddrinfo = socket.getaddrinfo

    def _bloquear(host):
        if E is not None:
            E.add("red_sin_mock", "aviso",
                  "conexion directa a '%s' BLOQUEADA (el humo nunca sale de loopback)" % (host,),
                  (pila_proyecto(2) or ["?"])[0])

    def _host_de(sock, address):
        if getattr(sock, "family", None) == getattr(socket, "AF_UNIX", -1):
            return None
        if isinstance(address, tuple) and address:
            return address[0]
        return None

    def connect(self, address):
        h = _host_de(self, address)
        if h is not None and not _es_loopback(h):
            _bloquear(h)
            raise ConnectionRefusedError("humo_flet: conexion a %r bloqueada" % (h,))
        return o_connect(self, address)

    def connect_ex(self, address):
        h = _host_de(self, address)
        if h is not None and not _es_loopback(h):
            _bloquear(h)
            return 10061
        return o_connect_ex(self, address)

    def getaddrinfo(host, *a, **k):
        if host is not None and not _es_loopback(host):
            try:
                ipaddress.ip_address(str(host))
            except ValueError:
                _bloquear(host)
                raise socket.gaierror("humo_flet: resolucion de %r bloqueada" % (host,))
        return o_getaddrinfo(host, *a, **k)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.getaddrinfo = getaddrinfo

    # --- requests
    try:
        import requests

        o_request = requests.Session.request

        def request(self, method, url, params=None, **kw):
            full = str(url)
            if params:
                try:
                    from urllib.parse import urlencode
                    full += ("&" if "?" in full else "?") + urlencode(params, doseq=True)
                except Exception:
                    pass
            if E is None:
                return o_request(self, method, url, params=params, **kw)
            regla = _buscar_regla(method, full)
            if regla is None:
                E.add("red_sin_mock", "aviso",
                      "llamada de red sin regla: %s %s (respondida con ConnectionError)" % (str(method).upper(), full[:200]),
                      (pila_proyecto(2) or ["?"])[0])
                raise requests.exceptions.ConnectionError("humo_flet: sin mock para %s %s" % (method, full))
            body, ctype = _cuerpo_regla(regla)
            E.n_mock += 1
            r = requests.Response()
            r.status_code = int(regla.get("estado", 200))
            r.url = full
            r.reason = "QA"
            r._content = body
            r.encoding = "utf-8"
            r.headers["Content-Type"] = ctype
            return r

        requests.Session.request = request
    except Exception:
        pass

    # --- httpx
    try:
        import httpx

        def _resp_httpx(self_req, regla):
            body, ctype = _cuerpo_regla(regla)
            return httpx.Response(int(regla.get("estado", 200)), content=body,
                                  headers={"content-type": ctype}, request=self_req)

        def _decidir(request):
            full = str(request.url)
            regla = _buscar_regla(request.method, full)
            if regla is None:
                E.add("red_sin_mock", "aviso",
                      "llamada httpx sin regla: %s %s (respondida con ConnectError)" % (request.method, full[:200]),
                      (pila_proyecto(3) or ["?"])[0])
                raise httpx.ConnectError("humo_flet: sin mock para %s %s" % (request.method, full), request=request)
            E.n_mock += 1
            return _resp_httpx(request, regla)

        o_send = httpx.Client.send
        o_asend = httpx.AsyncClient.send

        def send(self, request, **kw):
            if E is None:
                return o_send(self, request, **kw)
            return _decidir(request)

        async def asend(self, request, **kw):
            if E is None:
                return await o_asend(self, request, **kw)
            return _decidir(request)

        httpx.Client.send = send
        httpx.AsyncClient.send = asend
    except Exception:
        pass

    # --- hilos lanzados desde codigo del proyecto: se aplazan
    o_start = threading.Thread.start

    def start(self):
        e = E
        if e is not None and e.activo:
            try:
                fr = sys._getframe(1)
            except ValueError:
                fr = None
            if fr is not None and es_proyecto(fr.f_code.co_filename):
                if e.fase == "construir":
                    e.add("carrera_montaje", "error",
                          "la vista lanza un hilo (Thread.start) antes de devolver/montar la View; "
                          "cargar antes de devolverla o lanzarla tras montarla",
                          "%s:%d" % (rel(fr.f_code.co_filename), fr.f_lineno))
                e.pend.append(("hilo", self.run, (), {}, None))
                return None
        return o_start(self)

    threading.Thread.start = start

    # --- invocaciones al cliente: no hay cliente
    if ft is not None:
        async def _noop_async(self, *a, **k):
            return None

        ft.Page._invoke_method = lambda self, *a, **k: None
        ft.Page._invoke_method_async = _noop_async

        # origen (archivo:linea del proyecto) de cada control, para localizar hallazgos
        o_init = ft.Control.__init__

        def init(self, *a, **k):
            o_init(self, *a, **k)
            try:
                if getattr(self, "_qa_origen", None) is None:
                    self._qa_origen = pila_proyecto(2)
            except Exception:
                pass

        ft.Control.__init__ = init

        # control que revienta al serializar (before_update, asserts de TextField...): la excepcion nace
        # dentro de flet sin ningun marco del proyecto; se marca el control para apuntar a su origen
        o_build = ft.Control._build_command

        def build_command(self, update=False):
            try:
                return o_build(self, update)
            except Exception as ex:
                if getattr(ex, "_qa_ctl", None) is None:
                    try:
                        ex._qa_ctl = self
                    except Exception:
                        pass
                raise

        ft.Control._build_command = build_command

    # --- logging
    class Capturador(logging.Handler):
        def emit(self, rec):
            e = E
            if e is None or not e.activo or rec.levelno < logging.WARNING:
                return
            try:
                msg = rec.getMessage()
            except Exception:
                msg = str(rec.msg)
            e.mensajes_log.append(msg)
            donde = None
            if rec.exc_info and rec.exc_info[2] is not None:
                fr = [f for f in traceback.extract_tb(rec.exc_info[2]) if es_proyecto(f.filename)]
                if fr:
                    donde = "%s:%d" % (rel(fr[-1].filename), fr[-1].lineno)
                msg += " [%s: %s]" % (rec.exc_info[0].__name__, rec.exc_info[1])
            if donde is None:
                donde = "%s:%d" % (rel(rec.pathname), rec.lineno) if es_proyecto(rec.pathname) else (
                    (pila_proyecto(1) or ["?"])[0])
            e.add("log", "error" if rec.exc_info else "aviso",
                  "%s %s: %s" % (rec.levelname, rec.name, msg[:400]), donde)

    logging.getLogger().addHandler(Capturador(logging.WARNING))


# ---------------------------------------------------------------- ejecucion de un caso
class Resultado:
    def __init__(self):
        self.hallazgos = []
        self.clickables = []
        self.modulo = ""
        self.n_mock = 0


class Ejecucion:
    def __init__(self, cfg, vista, rol):
        self.cfg = cfg
        self.vista = vista
        self.rol = rol
        self.hallazgos = []
        self._vistos = set()
        self.accion = "construir"
        self.fase = "construir"
        self.activo = False
        self.pend = []
        self.page = None
        self.view = None
        self.loop = None
        self.montado = False
        self.tmp = ""
        self.modulo_de = ""
        self.mensajes_log = []
        self.n_mock = 0
        self.reglas_red = []
        self.nodos_cache = []
        self.modo_page = False
        self._auditando = False
        self.flujo_activo = False

    # -- hallazgos
    def add(self, tipo, gravedad, mensaje, donde="?", accion=None, pila=None):
        k = (tipo, mensaje, donde)
        if k in self._vistos:
            return
        self._vistos.add(k)
        h = {"tipo": tipo, "gravedad": gravedad, "mensaje": mensaje, "donde": donde,
             "accion": accion or self.accion}
        if pila:
            h["pila"] = pila
        self.hallazgos.append(h)

    def excepcion(self, e, accion=None):
        frames = traceback.extract_tb(e.__traceback__)
        idx_ser = [i for i, f in enumerate(frames) if f.name in ("_build_add_commands", "build_update_commands")]
        proj = [(i, f) for i, f in enumerate(frames) if es_proyecto(f.filename)]
        ser = bool(idx_ser) and not any(i > idx_ser[-1] for i, _ in proj)
        if proj:
            # el marco mas profundo del proyecto (no el adaptador si hay uno mas hondo)
            donde = "%s:%d" % (rel(proj[-1][1].filename), proj[-1][1].lineno)
        elif frames:
            donde = "%s:%d" % (frames[-1].filename, frames[-1].lineno)
        else:
            donde = "?"
        msg = ("%s: %s" % (type(e).__name__, e))[:500]
        # pila completa, del marco mas interno al mas externo (proyecto con ruta relativa)
        pila = []
        for f in reversed(frames):
            pila.append("%s:%d (%s)" % (rel(f.filename) if es_proyecto(f.filename) else
                                         "/".join(f.filename.replace("\\", "/").split("/")[-3:]), f.lineno, f.name))
        pila = pila[:40] or None
        if ser:
            ctl = getattr(e, "_qa_ctl", None)
            o = origen(ctl)[0] if isinstance(ctl, ft.Control) else "?"
            if o != "?":
                msg += " | control %s creado en %s" % (_cls(ctl), o)
                donde = o
            else:
                culpable = self.buscar_hijo_invalido()
                if culpable:
                    msg += " | %s" % culpable[0]
                    donde = culpable[1]
        self.add("serializacion" if ser else "excepcion", "error", msg, donde, accion, pila)
        if ser and not self._auditando:
            self.auditar_serializacion(accion)

    def auditar_serializacion(self, accion):
        """Tras un fallo del serializador (que aborta en el primer control malo), serializa cada control por
        separado para que salgan TODOS los controles invalidos, cada uno con la linea del proyecto que lo creo."""
        self._auditando = True
        try:
            raices = [self.page] if self.page is not None and self.modo_page else (
                [self.view] if self.view is not None else [])
            if self.page is not None and not self.modo_page:
                raices += list(self.page.overlay or [])
            vistos = set()
            pila = list(raices)

            def ya(frag):
                return any(h["tipo"] == "serializacion" and frag in h["mensaje"] for h in self.hallazgos)

            while pila:
                c = pila.pop()
                if id(c) in vistos or not isinstance(c, ft.Control):
                    continue
                vistos.add(id(c))
                d, ch = origen(c)
                try:
                    c._build_command(False)
                except Exception as ex:
                    frag = "control %s creado en %s" % (_cls(c), d)
                    if d != "?" and not (ya(frag) and ya("%s: %s" % (type(ex).__name__, ex))):
                        self.add("serializacion", "error", ("%s: %s" % (type(ex).__name__, ex))[:500] + " | " + frag,
                                 d, accion, ch[1:] or None)
                try:
                    hijos = c._get_children()
                except Exception:
                    continue
                for h in hijos:
                    if not isinstance(h, ft.Control):
                        frag = "%s tiene un hijo que no es Control" % _cls(c)
                        if not (ya(frag) and any(h2["donde"] == d for h2 in self.hallazgos)):
                            self.add("serializacion", "error",
                                     "%s (%s: %r); p.ej. str en lugar de ft.dropdown.Option" % (frag, type(h).__name__, h),
                                     d, accion, ch[1:] or None)
                    else:
                        pila.append(h)
        except Exception:
            pass
        finally:
            self._auditando = False

    def buscar_hijo_invalido(self):
        """Tras un fallo del serializador: control cuyo _get_children contiene algo que no es Control."""
        try:
            raices = [self.view] if self.view is not None else ([self.page] if self.page is not None else [])
            vistos = set()
            pila = list(raices)
            while pila:
                c = pila.pop()
                if id(c) in vistos or not isinstance(c, ft.Control):
                    continue
                vistos.add(id(c))
                try:
                    hijos = c._get_children()
                except Exception:
                    continue
                for h in hijos:
                    if not isinstance(h, ft.Control):
                        d, _ = origen(c)
                        return ("%s tiene un hijo que no es Control (%s: %r); p.ej. str en lugar de ft.dropdown.Option"
                                % (_cls(c), type(h).__name__, h), d)
                    pila.append(h)
            for ctl in self.page.overlay if self.page is not None else []:
                pila.append(ctl)
            while pila:
                c = pila.pop()
                if id(c) in vistos or not isinstance(c, ft.Control):
                    continue
                vistos.add(id(c))
                for h in c._get_children():
                    if not isinstance(h, ft.Control):
                        return ("%s tiene un hijo que no es Control (%s: %r)" % (_cls(c), type(h).__name__, h), origen(c)[0])
                    pila.append(h)
        except Exception:
            pass
        return None

    # -- parches de la Page (instancia)
    def _run_task(self, handler, *a, **k):
        if not inspect.iscoroutinefunction(handler):
            raise AssertionError("page.run_task exige una funcion async (como en Flet real)")
        fut = concurrent.futures.Future()
        if self.fase == "construir":
            self.add("carrera_montaje", "error",
                     "la vista lanza una carga asincrona (page.run_task) antes de devolver/montar la View; "
                     "cargar antes de devolverla o lanzarla tras montarla",
                     (pila_proyecto(2) or ["?"])[0])
        self.pend.append(("task", handler, a, k, fut))
        return fut

    def _run_thread(self, handler, *a, **k):
        if self.fase == "construir":
            self.add("carrera_montaje", "error",
                     "la vista lanza un hilo (page.run_thread) antes de devolver/montar la View; "
                     "cargar antes de devolverla o lanzarla tras montarla",
                     (pila_proyecto(2) or ["?"])[0])
        self.pend.append(("hilo", handler, a, k, None))

    def _go(self, route, skip_route_change_event=False, **k):
        self.page._set_attr("route", route, False)
        if self.flujo_activo and not skip_route_change_event:
            # modo flujo (nivel 2): como el page.go real, lanza on_route_change (se ejecuta al vaciar las tareas pendientes)
            try:
                ev = ft.ControlEvent("page", "route_change", route, self.page, self.page)
                self.pend.append(("task", self.page._Page__on_route_change.get_handler(), (ev,), {}, None))
            except Exception as e:
                self.excepcion(e)

    # -- contexto
    @contextlib.contextmanager
    def contexto(self):
        global E
        cfg = self.cfg
        rol = self.rol
        self.tmp = tempfile.mkdtemp(prefix="humo_flet_")
        env_ant = {}
        sys_path_ant = list(sys.path)
        err = io.StringIO()
        out = io.StringIO()
        try:
            self.reglas_red = list((cfg["roles"].get(rol) or {}).get("red") or []) + list(cfg["flet"].get("red_falsa") or [])
            self.reglas_red = [self.sub(r) for r in self.reglas_red]
            for k, v in (cfg.get("entorno") or {}).items():
                env_ant[k] = os.environ.get(k)
                os.environ[k] = str(self.sub(v))
            for i, r in enumerate(cfg["rutas_codigo_abs"]):
                sys.path.insert(i, r)
            importlib.invalidate_caches()
            purgar_modulos()
            E = self
            self.activo = True
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                yield
        finally:
            self.activo = False
            E = None
            txt = err.getvalue().strip()
            if txt:
                ya = [m[:50] for m in self.mensajes_log if m]
                if not any(m and m in txt for m in ya):
                    self.add("log", "aviso", "stderr durante el humo: " + txt[-500:], "?", "cargar")
            try:
                if self.loop is not None:
                    pend = [t for t in asyncio.all_tasks(self.loop) if not t.done()]
                    for t in pend:
                        t.cancel()
                    if pend:
                        self.loop.run_until_complete(asyncio.gather(*pend, return_exceptions=True))
                    self.loop.close()
                asyncio.set_event_loop(None)
            except Exception:
                pass
            sys.path[:] = sys_path_ant
            for k, v in env_ant.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            purgar_modulos()
            shutil.rmtree(self.tmp, ignore_errors=True)

    def sub(self, v):
        if isinstance(v, str):
            return (v.replace("{proyecto}", RAIZ.replace("\\", "/")).replace("{fixtures}", FIXTURES.replace("\\", "/"))
                    .replace("{tmp}", self.tmp.replace("\\", "/")).replace("{rol}", self.rol))
        if isinstance(v, dict):
            return {k: self.sub(x) for k, x in v.items()}
        if isinstance(v, list):
            return [self.sub(x) for x in v]
        return v

    # -- pasos
    def preparar(self):
        for p in self.cfg["flet"].get("preparar") or []:
            if not isinstance(p, dict) or "copiar" not in p or "a" not in p:
                continue
            origen_f = os.path.join(FIXTURES, p["copiar"])
            destino = self.sub(p["a"])
            os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
            shutil.copyfile(origen_f, destino)

    def crear_page(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.conn = ConexionFalsa()
        if self.flujo_activo:  # page.go -> page.query() necesita una URL de pagina
            self.conn.page_url = "http://127.0.0.1:8550"
        page = ft.Page(self.conn, "qa-sesion", self.loop, None)
        props = {"route": "/", "pwa": "false", "web": "false", "debug": "false", "platform": "windows",
                 "platformBrightness": "light", "width": "1280", "height": "800", "windowWidth": "1280",
                 "windowHeight": "800", "windowTop": "0", "windowLeft": "0", "clientIP": "127.0.0.1",
                 "clientUserAgent": "humo_flet"}
        pag = self.cfg["flet"].get("pagina") or {}
        ren = {"ancho": ("width", "windowWidth"), "alto": ("height", "windowHeight"), "web": ("web",),
               "platform": ("platform",)}
        for k, v in pag.items():
            for dest in ren.get(k, (k,)):
                props[dest] = str(v).lower() if isinstance(v, bool) else str(v)
        for k, v in props.items():
            page._set_attr(k, v, False)
        page.run_task = self._run_task
        page.run_thread = self._run_thread
        page.go = self._go
        self.page = page
        page.update()  # alta inicial: asigna ids a View por defecto y Offstage, como al abrir una sesion
        return page

    def args(self, lista):
        res = []
        for a in lista:
            if a == "page":
                res.append(self.page)
            elif a == "sesion":
                res.append(copy.deepcopy(self.sesion))
            elif a == "rol":
                res.append(self.rol)
            elif isinstance(a, str):
                res.append(self.sub(a))
            else:
                res.append(a)
        return res

    def construir(self):
        v = self.vista
        self.accion = "construir"
        self.fase = "construir"
        try:
            mod = importlib.import_module(v["modulo"])
            self.modulo_de = os.path.abspath(getattr(mod, "__file__", "") or "")
            if self.modulo_de and not es_proyecto(self.modulo_de):
                self.add("config", "aviso",
                         "el modulo '%s' se cargo de %s, FUERA de rutas_codigo/proyecto (revisa .pth o instalacion)"
                         % (v["modulo"], self.modulo_de), "?")
            fn = getattr(mod, v["funcion"])
            kw = {k: x for k, x in zip((v.get("kwargs") or {}).keys(), self.args(list((v.get("kwargs") or {}).values())))}
            lista = v.get("args")
            if lista is None:
                lista = ["page", "sesion"][:n_posicionales(fn)]
            res = fn(*self.args(list(lista)), **kw)
            if inspect.iscoroutine(res):
                res = self.loop.run_until_complete(asyncio.wait_for(res, TIMEOUT_TAREA))
        except Exception as e:
            self.excepcion(e)
            return None
        finally:
            self.fase = "montar"
        self.modo_page = False
        if res is None:
            # patron main(page): la funcion anade controles a la pagina y no devuelve nada
            if pagina_con_contenido(self.page):
                self.modo_page = True
                return self.page
            self.add("excepcion", "error",
                     "la funcion de la vista devolvio None y no anadio nada a la pagina (page.add / page.controls / "
                     "page.views / page.appbar...): no hay nada que probar. Devuelve una ft.View o monta la UI en `page`",
                     "%s:%s" % (v["modulo"], v["funcion"]))
            return None
        if not isinstance(res, ft.View):
            self.add("excepcion", "error", "la funcion de la vista devolvio %s en lugar de ft.View" % type(res).__name__,
                     "%s:%s" % (v["modulo"], v["funcion"]))
            if isinstance(res, ft.Control):
                res = ft.View(route="/qa", controls=[res])
            else:
                return None
        self.view = res
        return res

    def montar(self):
        self.accion = "montar"
        try:
            if not self.modo_page:
                self.page.views.clear()
                self.page.views.append(self.view)
            self.page.update()
            self.montado = True
        except Exception as e:
            self.montado = False
            self.excepcion(e)

    def actualizar(self, accion):
        try:
            self.page.update()
        except Exception as e:
            self.excepcion(e, accion)

    def pendientes(self, accion):
        self.fase = "cargar"
        for _ in range(30):
            if not self.pend:
                break
            items, self.pend = self.pend, []
            for tipo, fn, a, k, fut in items:
                try:
                    if tipo == "task":
                        r = self.loop.run_until_complete(asyncio.wait_for(fn(*a, **k), TIMEOUT_TAREA))
                        if fut is not None:
                            fut.set_result(r)
                    else:
                        r = fn(*a, **k)
                        if inspect.iscoroutine(r):
                            self.loop.run_until_complete(asyncio.wait_for(r, TIMEOUT_TAREA))
                except (asyncio.TimeoutError, TimeoutError):
                    self.add("excepcion", "aviso",
                             "tarea asincrona sin terminar en %ds (cancelada; bucle de refresco?)" % TIMEOUT_TAREA,
                             (pila_proyecto(1) or ["?"])[0], accion)
                except Exception as e:
                    self.excepcion(e, accion)
        self.actualizar(accion)

    # -- recorrido
    def nodos(self):
        raices = []
        if self.montado:
            try:
                raices = list(self.page._get_children())
            except Exception:
                raices = []
        if not raices and self.view is not None:
            raices = [self.view]
        elif not raices and self.modo_page and self.page is not None:
            raices = [self.page]
        out = []
        vistos = set()

        def rec(c, anc):
            if not isinstance(c, ft.Control) or id(c) in vistos:
                return
            vistos.add(id(c))
            try:
                if getattr(c, "visible", True) is False:
                    return
                if getattr(c, "open", None) is False:
                    return
            except Exception:
                pass
            out.append((c, anc))
            try:
                hijos = c._get_children()
            except Exception:
                hijos = []
            sub = anc + (c,)
            for h in hijos:
                rec(h, sub)

        for r in raices:
            rec(r, ())
        return out

    def analizar(self, accion):
        nodos = self.nodos()
        self.nodos_cache = nodos
        txt_pat = TEXTOS_ERROR_BASE + list(self.cfg["flet"].get("textos_error") or [])

        def hallazgo_maq(c, regla, texto):
            d, pila = origen(c)
            self.add("maquetacion", "error", "[%s] %s" % (regla, texto), d, accion, pila[1:] or None)

        for c, anc in nodos:
            # L1: wrap + hijos con expand
            if isinstance(c, (ft.Row, ft.Column)) and getattr(c, "wrap", False):
                for h in getattr(c, "controls", []) or []:
                    if isinstance(h, ft.Control) and tiene_expand(h) and getattr(h, "visible", True) is not False:
                        hallazgo_maq(c, "L1", "%s con wrap=True y un hijo con expand (%s): Flutter no admite Expanded dentro de Wrap"
                                     % (_cls(c), desc(h)))
                        break
            # L3a: hijo con expand dentro de contenedor que hace scroll en el mismo eje
            if es_scroll_v(c) and not isinstance(c, ft.View) or es_scroll_h(c):
                for h in getattr(c, "controls", []) or []:
                    if isinstance(h, ft.Control) and tiene_expand(h) and getattr(h, "visible", True) is not False:
                        hallazgo_maq(c, "L3", "hijo con expand (%s) dentro de %s que hace scroll en su eje: altura/anchura sin limite"
                                     % (desc(h), _cls(c)))
                        break
            # L3b: scroll+expand anidado en otro scroll del mismo eje
            if tiene_expand(c) and not isinstance(c, ft.View):
                for esc, dim, eje in ((es_scroll_v, "height", "vertical"), (es_scroll_h, "width", "horizontal")):
                    if not esc(c):
                        continue
                    for a in reversed(anc):
                        if finito(getattr(a, dim, None)):
                            break
                        if esc(a):
                            hallazgo_maq(c, "L3", "%s con scroll+expand anidado dentro de %s que ya hace scroll %s: viewport sin limite"
                                         % (desc(c), _cls(a), eje))
                            break
            # L2: ancho/alto infinito
            for dim, tipo_pad, nombre in (("width", ft.Row, "Row"), ("height", ft.Column, "Column")):
                if not infinito(getattr(c, dim, None)):
                    continue
                cadena = [c]
                for a in reversed(anc):
                    if isinstance(a, tipo_pad):
                        if not (any(finito(getattr(n, dim, None)) for n in cadena[1:]) or tiene_expand(cadena[-1])):
                            hallazgo_maq(c, "L2", "%s infinito (%s=inf) dentro de %s sin ancestro de %s finito ni hijo con expand: "
                                         "en Flutter da %s infinito" % ("ancho" if dim == "width" else "alto", dim, nombre,
                                                                         dim, "ancho" if dim == "width" else "alto"))
                        break
                    if isinstance(a, ft.ResponsiveRow):
                        break
                    cadena.append(a)
                    if finito(getattr(a, dim, None)):
                        break
            # textos de error pintados
            if isinstance(c, ft.Text):
                partes = [str(c.value or "")]

                def spans(sp):
                    for s in sp or []:
                        partes.append(str(getattr(s, "text", "") or ""))
                        spans(getattr(s, "spans", None))
                spans(getattr(c, "spans", None))
                s = " ".join(partes)
                for p in txt_pat:
                    if p and p in s:
                        d, pila = origen(c)
                        self.add("texto_error", "error", "texto de error pintado en pantalla: %r (coincide con '%s')" % (s[:200], p),
                                 d, accion, pila[1:] or None)
                        break
        return nodos

    # -- clickables y clics
    def clickables(self, nodos):
        cambio_t = tuple(getattr(ft, n) for n in ("Tabs", "Dropdown", "RadioGroup", "Switch", "Checkbox", "NavigationBar")
                         if hasattr(ft, n))
        cont = collections.Counter()
        out = []
        for c, anc in nodos:
            try:
                if getattr(c, "disabled", False) or any(getattr(a, "disabled", False) for a in anc):
                    continue
                kind = None
                if isinstance(c, cambio_t) and callable(getattr(c, "on_change", None)):
                    kind = "cambio"
                elif callable(getattr(c, "on_click", None)) or callable(getattr(c, "on_tap", None)):
                    kind = "clic"
                if not kind:
                    continue
                lab = etiqueta(c)
                kc = (kind, _cls(c), lab)
                n = cont[kc]
                cont[kc] += 1
                if n >= 2:
                    continue
                out.append(((kind, _cls(c), lab, n), c))
            except Exception:
                continue
        return out

    def valor_distinto(self, c, nodos_desc):
        """Devuelve (aplicar, dato) para disparar on_change con un valor distinto, o None."""
        if isinstance(c, ft.Tabs):
            n = len(c.tabs or [])
            if n < 2:
                return None
            i = ((c.selected_index or 0) + 1) % n
            return (lambda: setattr(c, "selected_index", i)), str(i)
        if isinstance(c, ft.NavigationBar):
            n = len(c.destinations or [])
            if n < 2:
                return None
            i = ((c.selected_index or 0) + 1) % n
            return (lambda: setattr(c, "selected_index", i)), str(i)
        if isinstance(c, ft.Dropdown):
            for o in c.options or []:
                if isinstance(o, ft.dropdown.Option):
                    v = o.key if o.key is not None else o.text
                    if v is not None and v != c.value:
                        return (lambda v=v: setattr(c, "value", v)), str(v)
            return None
        if isinstance(c, ft.RadioGroup):
            vals = [d.value for d in nodos_desc if isinstance(d, ft.Radio) and d.value != c.value]
            if not vals:
                return None
            return (lambda v=vals[0]: setattr(c, "value", v)), str(vals[0])
        if isinstance(c, (ft.Switch, ft.Checkbox)):
            nv = not bool(c.value)
            return (lambda: setattr(c, "value", nv)), str(nv).lower()
        return None

    def descendientes(self, c):
        out = []
        pila = [c]
        while pila:
            x = pila.pop()
            try:
                for h in x._get_children():
                    if isinstance(h, ft.Control):
                        out.append(h)
                        pila.append(h)
            except Exception:
                pass
        return out

    def disparar(self, c, kind, accion):
        try:
            if kind == "cambio":
                vd = self.valor_distinto(c, self.descendientes(c))
                if vd is None:
                    return
                aplicar, dato = vd
                aplicar()
                h = c.on_change
                ev = ft.ControlEvent(c.uid or "", "change", dato, c, self.page)
            else:
                h = getattr(c, "on_click", None) or getattr(c, "on_tap", None)
                ev = ft.ControlEvent(c.uid or "", "click", "", c, self.page)
            r = h(ev)
            if inspect.iscoroutine(r):
                self.loop.run_until_complete(asyncio.wait_for(r, TIMEOUT_TAREA))
        except (asyncio.TimeoutError, TimeoutError):
            self.add("excepcion", "aviso", "handler asincrono sin terminar en %ds" % TIMEOUT_TAREA,
                     (pila_proyecto(1) or ["?"])[0], accion)
        except Exception as e:
            self.excepcion(e, accion)

    # -- flujos cortos (QA nivel 2): rellenar / clic / espera_texto
    @staticmethod
    def _nt(s):
        import unicodedata
        t = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
        return " ".join(t.casefold().split())

    def _puntua(self, objetivo, candidatos):
        """2 = coincide exacto con algun candidato, 1 = lo contiene, 0 = no."""
        o = self._nt(objetivo)
        if not o:
            return 0
        cs = [self._nt(c) for c in candidatos if isinstance(c, str) and c.strip()]
        if o in cs:
            return 2
        return 1 if any(o in c for c in cs) else 0

    def _elegir(self, candidatos, objetivo):
        """candidatos: [(control, [textos])] en orden del arbol. Primero uno exacto; si no, el primero que lo contenga."""
        for nivel in (2, 1):
            for c, textos in candidatos:
                if self._puntua(objetivo, textos) == nivel:
                    return c
        return None

    def _campos_de_texto(self):
        out = []
        for c, anc in self.nodos():
            if not isinstance(c, ft.TextField) or getattr(c, "disabled", False) or any(getattr(a, "disabled", False) for a in anc):
                continue
            textos = [getattr(c, "label", None), getattr(c, "hint_text", None), getattr(c, "helper_text", None),
                      c.key if isinstance(getattr(c, "key", None), str) else None]
            if anc:  # el Text que va justo antes del campo en su contenedor (patron "etiqueta arriba")
                try:
                    hermanos = list(anc[-1]._get_children())
                    i = next(k for k, h in enumerate(hermanos) if h is c)
                    if i > 0 and isinstance(hermanos[i - 1], ft.Text):
                        textos.append(str(hermanos[i - 1].value or ""))
                except Exception:
                    pass
            out.append((c, textos))
        return out

    def _pulsables(self):
        out = []
        for c, anc in self.nodos():
            try:
                if getattr(c, "disabled", False) or any(getattr(a, "disabled", False) for a in anc):
                    continue
                if not (callable(getattr(c, "on_click", None)) or callable(getattr(c, "on_tap", None))):
                    continue
                textos = [getattr(c, "text", None), getattr(c, "label", None), getattr(c, "tooltip", None),
                          c.key if isinstance(getattr(c, "key", None), str) else None, primer_texto(c)]
                out.append((c, textos))
            except Exception:
                continue
        return out

    def textos_visibles(self):
        res = []
        for c, _anc in self.nodos():
            try:
                if isinstance(c, ft.Text):
                    res.append(str(c.value or ""))
                    for sp in getattr(c, "spans", None) or []:
                        res.append(str(getattr(sp, "text", "") or ""))
                    continue
                for a in ("text", "label", "tooltip", "hint_text", "helper_text", "error_text", "title", "subtitle"):
                    v = getattr(c, a, None)
                    if isinstance(v, str) and v.strip():
                        res.append(v)
            except Exception:
                continue
        return res

    def ejecutar_paso(self, n, paso):
        """Un paso del flujo. Devuelve {"n","paso","ok","detalle"}; el valor de un rellenar NUNCA se escribe en la salida."""
        accion = "flujo paso %d" % n
        self.accion = accion
        self.fase = "clic"
        antes = len(self.hallazgos)
        clave = next((k for k in ("rellenar", "clic", "espera_texto") if k in paso), None)
        desc_p = "%s «%s»" % (clave, paso.get(clave)) if clave else "paso desconocido"
        detalle = ""
        try:
            if clave is None:
                raise PasoFalla("paso sin accion conocida (rellenar, clic o espera_texto)")
            if clave == "rellenar":
                if "valor_env" in paso:
                    nombre = str(paso["valor_env"])
                    if nombre not in os.environ:
                        raise PasoFalla("la variable de entorno %s no esta definida" % nombre)
                    valor = os.environ[nombre]
                    desc_p += " (valor de la variable %s)" % nombre
                else:
                    valor = str(paso.get("valor", ""))
                campo = self._elegir(self._campos_de_texto(), paso["rellenar"])
                if campo is None:
                    vistos = [t for _c, ts in self._campos_de_texto() for t in ts if isinstance(t, str) and t.strip()]
                    raise PasoFalla("no hay ningun campo de texto visible «%s» (etiquetas/hints vistos: %s)"
                                    % (paso["rellenar"], ", ".join(vistos[:8]) or "ninguno"))
                campo.value = valor
                h = getattr(campo, "on_change", None)
                if callable(h):
                    r = h(ft.ControlEvent(campo.uid or "", "change", valor, campo, self.page))
                    if inspect.iscoroutine(r):
                        self.loop.run_until_complete(asyncio.wait_for(r, TIMEOUT_TAREA))
            elif clave == "clic":
                ctl = self._elegir(self._pulsables(), paso["clic"])
                if ctl is None:
                    vistos = [ts[0] if ts[0] else next((t for t in ts if t), "") for _c, ts in self._pulsables()]
                    raise PasoFalla("no hay ningun control pulsable visible «%s» (pulsables vistos: %s)"
                                    % (paso["clic"], ", ".join(str(v) for v in vistos[:10] if v) or "ninguno"))
                self.disparar(ctl, "clic", accion)
            self.actualizar(accion)
            self.pendientes(accion)
            if clave == "espera_texto":
                vistos = self.textos_visibles()
                if self._puntua(paso["espera_texto"], vistos) == 0:
                    raise PasoFalla("el texto «%s» no aparece en pantalla (textos visibles: %s)"
                                    % (paso["espera_texto"], " | ".join(t.strip()[:30] for t in vistos if t.strip())[:300]))
            self.analizar(accion)
        except PasoFalla as e:
            detalle = str(e)
        except Exception as e:
            self.excepcion(e, accion)
        nuevos = [h for h in self.hallazgos[antes:] if h["gravedad"] == "error"]
        if nuevos:
            extra = "; ".join("%s [%s]" % (h["mensaje"][:160], h["donde"]) for h in nuevos[:3])
            detalle = (detalle + " | " if detalle else "") + extra
        return {"n": n, "paso": desc_p, "ok": not detalle, "detalle": detalle}


class PasoFalla(Exception):
    pass


def n_posicionales(fn):
    """Cuantos argumentos posicionales acepta fn (99 si lleva *args o no se puede saber)."""
    try:
        ps = list(inspect.signature(fn).parameters.values())
    except (TypeError, ValueError):
        return 2
    if any(p.kind == p.VAR_POSITIONAL for p in ps):
        return 2
    return min(2, sum(1 for p in ps if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)))


def pagina_con_contenido(page):
    """True si main(page) anadio algo a la pagina (controles, vistas extra, appbar, overlay...)."""
    try:
        if len(page.views) > 1 or page.overlay:
            return True
        for v in page.views:
            if v.controls:
                return True
            for a in ("appbar", "bottom_appbar", "navigation_bar", "drawer", "end_drawer", "floating_action_button"):
                if getattr(v, a, None) is not None:
                    return True
        for a in ("appbar", "bottom_appbar", "navigation_bar", "drawer", "end_drawer", "floating_action_button",
                  "banner", "snack_bar", "dialog", "bottom_sheet"):
            if getattr(page, a, None) is not None:
                return True
    except Exception:
        return True
    return False


def purgar_modulos():
    for n, m in list(sys.modules.items()):
        try:
            f = getattr(m, "__file__", None)
            if f:
                if es_proyecto(f):
                    del sys.modules[n]
                continue
            ps = getattr(m, "__path__", None)
            if ps is not None:
                for p in list(ps):
                    if es_proyecto(os.path.join(p, "x.py")):
                        del sys.modules[n]
                        break
        except Exception:
            continue


def correr(cfg, vista, rol, camino):
    """Una pasada completa: construir, montar, cargar y repetir los clics de `camino`."""
    ej = Ejecucion(cfg, vista, rol)
    ej.sesion = copy.deepcopy(((cfg.get("roles") or {}).get(rol) or {}).get("sesion") or {})
    ej.sesion = ej.sub(ej.sesion)
    res = Resultado()
    try:
        with ej.contexto():
            ej.preparar()
            ej.crear_page()
            v = ej.construir()
            if v is not None:
                ej.montar()
                ej.pendientes("cargar")
                ej.accion = "cargar"
                nodos = ej.analizar("cargar")
                clicks = ej.clickables(nodos)
                labels = []
                for paso in camino:
                    objetivo = next((c for k, c in clicks if k == paso), None)
                    if objetivo is None:
                        clicks = []
                        break
                    labels.append(paso[2])
                    accion = "clic:" + " > ".join(labels)
                    ej.accion = accion
                    ej.fase = "clic"
                    ej.disparar(objetivo, paso[0], accion)
                    ej.actualizar(accion)
                    ej.pendientes(accion)
                    nodos = ej.analizar(accion)
                    clicks = ej.clickables(nodos)
                res.clickables = [k for k, _ in clicks]
    except Exception as e:  # fallo del propio humo: se reporta, no se traga
        ej.add("excepcion", "error", "fallo interno de humo_flet: %s: %s" % (type(e).__name__, e),
               "humo_flet.py", "construir")
        sys.stderr.write(traceback.format_exc())
    res.hallazgos = ej.hallazgos
    res.modulo = ej.modulo_de
    res.n_mock = ej.n_mock
    return res


def explorar(cfg, vista, rol):
    base = correr(cfg, vista, rol, [])
    hall = list(base.hallazgos)
    vistos = {(h["tipo"], h["mensaje"], h["donde"]) for h in hall}
    prof_max = int(cfg["flet"].get("explorar_clics", 2) or 0)
    max_clics = int(cfg["flet"].get("max_clics", 80) or 0)
    clics = 0
    cola = collections.deque()
    if prof_max > 0:
        for k in base.clickables:
            cola.append(([k], set(base.clickables)))
    while cola and clics < max_clics:
        camino, previos = cola.popleft()
        r = correr(cfg, vista, rol, camino)
        clics += 1
        for h in r.hallazgos:
            k = (h["tipo"], h["mensaje"], h["donde"])
            if k not in vistos:
                vistos.add(k)
                hall.append(h)
        if len(camino) < prof_max:
            ahora = set(r.clickables)
            for k in r.clickables:
                if k not in previos:
                    cola.append((camino + [k], ahora))
    return {"vista": vista["nombre"], "rol": rol, "ok": not any(h["gravedad"] == "error" for h in hall),
            "modulo_cargado_de": base.modulo, "clics": clics, "hallazgos": hall}


def correr_flujo(cfg, vista, rol, flujo):
    """Flujo corto de nivel 2: construye la vista inicial con la sesion del rol y ejecuta los pasos (rellenar, clic,
    espera_texto) hasta el primer fallo. Devuelve {"flujo","vista","rol","ok","pasos","hallazgos"}."""
    ej = Ejecucion(cfg, vista, rol)
    ej.sesion = ej.sub(copy.deepcopy(((cfg.get("roles") or {}).get(rol) or {}).get("sesion") or {}))
    ej.flujo_activo = True
    pasos = []
    try:
        with ej.contexto():
            ej.preparar()
            ej.crear_page()
            v = ej.construir()
            if v is None:
                pasos.append({"n": 0, "paso": "construir la vista «%s»" % vista["nombre"], "ok": False,
                              "detalle": "la vista no se pudo construir: " + "; ".join(
                                  h["mensaje"][:160] for h in ej.hallazgos if h["gravedad"] == "error")[:400]})
            else:
                ej.montar()
                ej.pendientes("cargar")
                ej.accion = "cargar"
                ej.analizar("cargar")
                previos = [h for h in ej.hallazgos if h["gravedad"] == "error"]
                if previos:
                    pasos.append({"n": 0, "paso": "abrir la vista «%s»" % vista["nombre"], "ok": False,
                                  "detalle": "; ".join("%s [%s]" % (h["mensaje"][:160], h["donde"]) for h in previos[:3])})
                else:
                    pasos.append({"n": 0, "paso": "abrir la vista «%s»" % vista["nombre"], "ok": True, "detalle": ""})
                    for i, paso in enumerate(flujo.get("pasos") or [], 1):
                        r = ej.ejecutar_paso(i, paso if isinstance(paso, dict) else {})
                        pasos.append(r)
                        if not r["ok"]:
                            for j, resto in enumerate((flujo.get("pasos") or [])[i:], i + 1):
                                pasos.append({"n": j, "paso": "(omitido tras el fallo)", "ok": None, "detalle": ""})
                            break
    except Exception as e:
        ej.add("excepcion", "error", "fallo interno de humo_flet: %s: %s" % (type(e).__name__, e), "humo_flet.py", "flujo")
        pasos.append({"n": len(pasos), "paso": "fallo interno", "ok": False, "detalle": "%s: %s" % (type(e).__name__, e)})
        sys.stderr.write(traceback.format_exc())
    return {"flujo": flujo.get("nombre", "flujo"), "vista": vista["nombre"], "rol": rol,
            "ok": all(p["ok"] is not False for p in pasos) and not any(h["gravedad"] == "error" for h in ej.hallazgos),
            "pasos": pasos, "hallazgos": ej.hallazgos}


def main_flujo(args):
    """--flujo <json>: {"nombre","rol","vista","pasos":[...]}. Salida: {"ok","flet_version","flujos":[...]}. Codigos 0/1/2."""
    try:
        cfg = cargar_config(args)
        try:
            with open(args.flujo, "r", encoding="utf-8-sig") as f:
                flujo = json.load(f)
        except (OSError, ValueError) as e:
            raise ConfigInvalida("--flujo ilegible: %s" % e)
        if not isinstance(flujo, dict) or not isinstance(flujo.get("pasos"), list) or not flujo["pasos"]:
            raise ConfigInvalida("--flujo: falta la lista de pasos")
        vista = next((v for v in cfg["flet"]["vistas"] if v["nombre"] == flujo.get("vista")), None)
        if vista is None:
            raise ConfigInvalida("--flujo: la vista '%s' no existe en flet.vistas ni en qa_vistas.py (vista_<nombre>)" % flujo.get("vista"))
    except ConfigInvalida as e:
        sys.stderr.write("humo_flet: configuracion invalida: %s\n" % e)
        with contextlib.suppress(OSError):
            with open(args.salida, "w", encoding="utf-8") as f:
                json.dump({"ok": False, "config_invalida": str(e), "flujos": [], "no_cubierto": []}, f, ensure_ascii=False, indent=2)
        return 2
    instalar_parches()
    rol = flujo.get("rol") or (vista.get("roles") or ["default"])[0]
    res = correr_flujo(cfg, vista, rol, flujo)
    out = {"ok": res["ok"], "flet_version": flet_version(), "python": sys.version.split()[0], "flujos": [res],
           "no_cubierto": [x for x in NO_CUBIERTO if not x.startswith("page.go no ejecuta")]}
    os.makedirs(os.path.dirname(os.path.abspath(args.salida)), exist_ok=True)
    with open(args.salida, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("[humo_flet] flujo %s: %s" % (res["flujo"], "OK" if res["ok"] else "FALLA"))
    return 0 if res["ok"] else 1


# ---------------------------------------------------------------- CLI
def descubrir_qa_vistas(ruta):
    """Funciones publicas `vista_*` de qa_vistas.py que aceptan `page` (analisis estatico: no se importa nada)."""
    import ast
    try:
        with open(ruta, "r", encoding="utf-8-sig") as f:
            arbol = ast.parse(f.read(), ruta)
    except (OSError, SyntaxError, ValueError) as e:
        raise ConfigInvalida("qa_vistas.py ilegible o con errores de sintaxis: %s" % e)
    vistas = []
    for n in arbol.body:
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not n.name.startswith("vista_") or len(n.name) <= 6:
            continue
        a = n.args
        if not (a.posonlyargs or a.args or a.vararg):
            continue
        vistas.append({"nombre": n.name[len("vista_"):], "modulo": "qa_vistas", "funcion": n.name, "args": ["page"],
                       "archivos": ["qa_vistas.py"]})
    return vistas


def cargar_config(args):
    global RAIZ, RAIZ_N, FIXTURES
    if ft is None:
        raise ConfigInvalida("flet no es importable con este Python (%s): %s" % (sys.executable, _FLET_ERR))
    if not os.path.isdir(args.proyecto):
        raise ConfigInvalida("--proyecto no es una carpeta: %s" % args.proyecto)
    try:
        with open(args.qa, "r", encoding="utf-8-sig") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        raise ConfigInvalida("qa.json ilegible o invalido: %s" % e)
    if not isinstance(cfg, dict):
        raise ConfigInvalida("qa.json debe ser un objeto JSON")
    fl = cfg.get("flet")
    if fl is None:
        fl = cfg["flet"] = {}
    descubierta = False
    if isinstance(fl, dict) and not fl.get("vistas") and os.path.isfile(os.path.join(args.proyecto, "qa_vistas.py")):
        fl["vistas"] = descubrir_qa_vistas(os.path.join(args.proyecto, "qa_vistas.py"))
        descubierta = bool(fl["vistas"])
    if not isinstance(fl, dict) or not isinstance(fl.get("vistas"), list) or not fl["vistas"]:
        raise ConfigInvalida("qa.json: falta flet.vistas (lista no vacia) y no hay qa_vistas.py con funciones vista_*")
    for v in fl["vistas"]:
        if not isinstance(v, dict) or not all(isinstance(v.get(k), str) and v.get(k) for k in ("nombre", "modulo", "funcion")):
            raise ConfigInvalida("cada vista necesita nombre, modulo y funcion (cadenas)")
        if "args" in v and not isinstance(v["args"], list):
            raise ConfigInvalida("vista %s: args debe ser una lista" % v["nombre"])
    if not isinstance(cfg.get("roles", {}), dict) or not isinstance(cfg.get("entorno", {}), dict):
        raise ConfigInvalida("roles y entorno deben ser objetos")
    RAIZ = os.path.abspath(args.proyecto)
    RAIZ_N = _norm(RAIZ) + "/"
    FIXTURES = os.path.abspath(args.fixtures) if args.fixtures else os.path.join(
        os.path.dirname(os.path.abspath(args.qa)), "qa_fixtures")
    rutas = cfg.get("rutas_codigo") or ["."]
    cfg["rutas_codigo_abs"] = [r if os.path.isabs(r) else os.path.join(RAIZ, r) for r in rutas]
    if descubierta and RAIZ not in cfg["rutas_codigo_abs"]:
        cfg["rutas_codigo_abs"].insert(0, RAIZ)  # qa_vistas.py vive en la raiz y debe poder importarse
    cfg.setdefault("roles", {})
    cfg.setdefault("entorno", {})
    return cfg


def _python_qa_n3():
    """(python del entorno qa-n3, "") o (None, motivo). Misma busqueda que n3/integracion.python_qa_n3 (no cae al Python de Nova)."""
    cands = []
    if os.environ.get("QA_N3_PYTHON"):
        cands.append(os.environ["QA_N3_PYTHON"])
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    import sistema
    base = os.environ.get("QA_N3_ENTORNO") or str(sistema.entornos_dir() / "qa-n3")
    cands.append(str(sistema.ruta_python(base)))
    for c in cands:
        if os.path.isfile(c):
            return c, ""
    return None, "falta el entorno qa-n3 (%s); se instala con `qa/n3/instalar_entorno.py`" % base


def main_modo_web(args):
    """--modo-web: delega en n3/flet_web.py con el Python de qa-n3 y devuelve su codigo (2 sin entorno)."""
    import subprocess
    py, motivo = _python_qa_n3()
    if not py:
        sys.stderr.write("humo_flet --modo-web: %s\n" % motivo)
        return 2
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "n3", "flet_web.py")
    if not os.path.isfile(script):
        sys.stderr.write("humo_flet --modo-web: no existe %s\n" % script)
        return 2
    cmd = [py, script, "--proyecto", args.proyecto, "--salida", args.salida]
    if args.tope:
        cmd += ["--tope", str(args.tope)]
    try:
        return subprocess.call(cmd)
    except OSError as e:
        sys.stderr.write("humo_flet --modo-web: no se pudo lanzar flet_web.py: %s\n" % e)
        return 2


def main(argv=None):
    ap = argparse.ArgumentParser(description="Humo de pantallas Flet sin navegador ni red")
    ap.add_argument("--qa", default="")
    ap.add_argument("--proyecto", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--modo-web", dest="modo_web", action="store_true")
    ap.add_argument("--tope", default="")
    ap.add_argument("--vistas", default="")
    ap.add_argument("--roles", default="")
    ap.add_argument("--fixtures", default="")
    ap.add_argument("--flujo", default="")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if args.modo_web:
        return main_modo_web(args)
    if not args.qa:
        sys.stderr.write("humo_flet: falta --qa\n")
        return 2
    if args.flujo:
        return main_flujo(args)
    try:
        cfg = cargar_config(args)
        filtro_v = [x.strip() for x in args.vistas.split(",") if x.strip()]
        filtro_r = [x.strip() for x in args.roles.split(",") if x.strip()]
        casos = []
        for v in cfg["flet"]["vistas"]:
            if filtro_v and v["nombre"] not in filtro_v:
                continue
            roles = v.get("roles") or list(cfg["roles"].keys()) or ["default"]
            for r in roles:
                if filtro_r and r not in filtro_r:
                    continue
                casos.append((v, r))
        if not casos:
            raise ConfigInvalida("ninguna vista x rol tras aplicar --vistas/--roles")
    except ConfigInvalida as e:
        sys.stderr.write("humo_flet: configuracion invalida: %s\n" % e)
        try:
            with open(args.salida, "w", encoding="utf-8") as f:
                json.dump({"ok": False, "config_invalida": str(e), "vistas": [], "no_cubierto": []}, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
        return 2

    instalar_parches()
    vistas = []
    for v, r in casos:
        res = explorar(cfg, v, r)
        vistas.append(res)
        ne = sum(1 for h in res["hallazgos"] if h["gravedad"] == "error")
        print("[humo_flet] %s/%s: %d errores, %d avisos, %d clics" % (
            v["nombre"], r, ne, len(res["hallazgos"]) - ne, res["clics"]))
    out = {
        "ok": all(x["ok"] for x in vistas),
        "flet_version": flet_version(),
        "python": sys.version.split()[0],
        "vistas": vistas,
        "no_cubierto": NO_CUBIERTO,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.salida)), exist_ok=True)
    with open(args.salida, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return 0 if out["ok"] else 1


NO_CUBIERTO = [
    "Render real de Flutter: las reglas L1/L2/L3 son heuristicas sobre el arbol de controles, no medidas de layout; "
    "pueden dejar pasar casos (p.ej. ListView sin height ni expand en una Column) o, raramente, dar falsos positivos.",
    "Cliente Flutter: eventos reales, temas, overflow de pixeles, imagenes/fuentes y animaciones no se ejecutan.",
    "page.go no ejecuta on_route_change (las vistas se construyen llamando a su funcion); launch_url, window.*, "
    "client_storage/session invocados al cliente son no-op (devuelven None).",
    "Red: solo requests y httpx; aiohttp, urllib directo y librerias con red en C (gRPC/Firebase Admin) no se interceptan "
    "(sockets Python a hosts no loopback si se bloquean).",
    "Hilos: los Thread.start desde codigo del proyecto se aplazan y se ejecutan en linea (un join() sobre un hilo aplazado fallaria).",
    "Handlers sincronos que se cuelgan no tienen timeout (solo las corrutinas: 10 s).",
    "El explorador solo dispara on_click/on_tap y on_change de Tabs/Dropdown/RadioGroup/Switch/Checkbox/NavigationBar; "
    "no escribe en TextField ni arrastra, y limita ordinales repetidos a 2 por tipo+etiqueta.",
]


if __name__ == "__main__":
    sys.exit(main())
