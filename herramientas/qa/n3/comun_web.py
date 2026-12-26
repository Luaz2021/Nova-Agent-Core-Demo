# -*- coding: utf-8 -*-
"""Piezas comunes de las herramientas WEB de n3 (a11y, rendimiento, capturas, recorrido).

Va aparte de comun.py para no pisar los cambios de las herramientas de backend.
"""
import argparse
import contextlib
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

TIMEOUT_NAV_MS = 30000
TIMEOUT_LOAD_MS = 15000
TIMEOUT_IDLE_MS = 3000


def parser_objetivo(descripcion, rutas_def="/"):
    """ArgumentParser con --carpeta/--url/--rutas/--salida (objetivo web)."""
    ap = argparse.ArgumentParser(description=descripcion)
    anadir_objetivo(ap, rutas_def)
    return ap


def anadir_objetivo(ap, rutas_def="/"):
    g = ap.add_argument_group("objetivo")
    g.add_argument("--carpeta", help="Carpeta con la web estatica (se sirve en local)")
    g.add_argument("--url", help="URL base de la web ya en marcha")
    g.add_argument("--rutas", default=rutas_def, help='Rutas separadas por comas (def. "/")')
    ap.add_argument("--salida", default="salida_qa_n3", help="Carpeta de salida del informe")


def lista_csv(s):
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def normaliza_ruta(r):
    r = r.strip()
    if re.match(r"^https?://", r):
        return r
    return r if r.startswith("/") else "/" + r


def rutas_de(args_rutas):
    out = [normaliza_ruta(r) for r in lista_csv(args_rutas)]
    return out or ["/"]


def anchos_de(s, defecto):
    try:
        v = [int(x) for x in lista_csv(s)] or list(defecto)
    except ValueError:
        return None
    return v if all(100 <= a <= 5000 for a in v) else None


def url_ruta(base, ruta):
    if re.match(r"^https?://", ruta):
        return ruta
    return urljoin(base.rstrip("/") + "/", ruta.lstrip("/"))


def nombre_ruta(ruta):
    """Nombre de archivo seguro y estable para una ruta: '/' -> 'inicio', '/a/b.html' -> 'a_b.html'."""
    p = urlparse(ruta)
    s = (p.path or "/").strip("/")
    if p.query:
        s += "_" + p.query
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")
    return s or "inicio"


@contextlib.contextmanager
def objetivo(args, nombre):
    """Valida --carpeta/--url y entrega la URL base (sirviendo la carpeta si hace falta)."""
    if bool(args.carpeta) == bool(args.url):
        comun.config_invalida(nombre, "Indica exactamente una de --carpeta o --url.")
    if args.url:
        if not re.match(r"^https?://[^/\s]+", args.url):
            comun.config_invalida(nombre, f"URL no valida: {args.url}")
        yield args.url.rstrip("/")
    else:
        c = Path(args.carpeta)
        if not c.is_dir():
            comun.config_invalida(nombre, f"La carpeta no existe: {args.carpeta}")
        with comun.ServidorEstatico(c) as base:
            yield base


def hay_playwright():
    try:
        import playwright.sync_api  # noqa: F401
        return True
    except Exception:
        return False


def esperar_carga(page):
    """load con tope y un networkidle breve; nunca lanza por tiempo."""
    for estado, t in (("load", TIMEOUT_LOAD_MS), ("networkidle", TIMEOUT_IDLE_MS)):
        try:
            page.wait_for_load_state(estado, timeout=t)
        except Exception:
            pass


class Navegador:
    """Chromium de Playwright con cierre RAPIDO.

    En esta maquina browser.close() de Playwright tarda 40-100 s (el Chromium tarda en salir). Aqui se usa un
    perfil temporal propio (launch_persistent_context) y, al terminar, se mata el arbol del driver y se borra
    el perfil. Uso: with Navegador(viewport={...}, reduced_motion='reduce') as ctx: pagina = ctx.new_page()
    """

    def __init__(self, **ctx_opts):
        self.opts = ctx_opts
        self.pw = None
        self.ctx = None
        self.perfil = None

    def __enter__(self):
        import tempfile
        from playwright.sync_api import sync_playwright
        self.perfil = tempfile.mkdtemp(prefix="n3prof_")
        self.pw = sync_playwright().start()
        try:
            self.ctx = self.pw.chromium.launch_persistent_context(self.perfil, **self.opts)
        except Exception:
            self._matar()
            raise
        return self.ctx

    def __exit__(self, *a):
        self._matar()

    def _matar(self):
        import os
        import shutil
        import subprocess
        import time
        pid = None
        try:
            pid = self.pw._impl_obj._connection._transport._proc.pid
        except Exception:
            pass
        if pid:
            comun.sistema.matar_arbol(pid)
        if not pid:   # sin pid del driver: cierre normal (lento pero correcto)
            try:
                if self.ctx:
                    self.ctx.close()
                self.pw.stop()
            except Exception:
                pass
        for _ in range(8):
            shutil.rmtree(self.perfil, ignore_errors=True)
            if not os.path.exists(self.perfil):
                break
            time.sleep(0.5)


def ir(page, url, intentos=2):
    """goto con un reintento si se agota el tiempo (maquina cargada). Devuelve la respuesta o lanza la ultima excepcion."""
    ultimo = None
    for _ in range(intentos):
        try:
            return page.goto(url, wait_until="domcontentloaded", timeout=TIMEOUT_NAV_MS)
        except Exception as e:
            ultimo = e
            if "Timeout" not in str(e):
                break
    raise ultimo
