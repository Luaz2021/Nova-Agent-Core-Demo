# -*- coding: utf-8 -*-
"""Piezas comunes de las herramientas de BACKEND/API de n3 (contrato, endpoints, carga).

Va aparte de comun.py (que se reutiliza sin tocarlo) para no pisar los cambios de las herramientas web.
Hace: leer la config de backend (qa.json o --endpoints), arrancar y apagar SIEMPRE el servidor del proyecto
(arbol de procesos), resolver los tokens por rol (token_env o login) sin imprimir jamas un valor secreto.
"""
import argparse
import contextlib
import ipaddress
import json
import os
import re
import shlex
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

T_ARRANQUE = 30            # segundos esperando al health
T_PREPARAR = 120
RE_ENV = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
ANONIMOS = ("anonimo", "publico", "")
METODOS_ESCRIBEN = ("POST", "PUT", "PATCH", "DELETE")


# ------------------------------------------------------------------ argumentos
def parser_base(descripcion):
    ap = argparse.ArgumentParser(description=descripcion)
    g = ap.add_argument_group("objetivo")
    g.add_argument("--url", help="Servidor ya arrancado, p. ej. http://127.0.0.1:8000 (endpoints/cuentas: --proyecto o --endpoints)")
    g.add_argument("--proyecto", help="Carpeta con qa.json: sin --url, la herramienta arranca el backend (bloque backend) y lo apaga al acabar")
    g.add_argument("--endpoints", help="JSON con la misma forma que qa.json (o solo el bloque backend) para endpoints, cuentas y login")
    ap.add_argument("--salida", default="salida_n3", help="Carpeta del informe (<herramienta>.json y .md)")
    return ap


# ------------------------------------------------------------------ utilidades
def expandir(texto, **vars_):
    out = str(texto)
    for k, v in vars_.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def lista_cmd(cmd, **vars_):
    """Comando (lista o texto) -> lista de argumentos con {python}, {puerto}... expandidos."""
    if cmd is None:
        return []
    if isinstance(cmd, str):
        cmd = [t.strip('"') for t in shlex.split(cmd, posix=(os.name != "nt"))]
    return [expandir(c, **vars_) for c in cmd]


def python_proyecto(raiz, qa):
    """NOVA_QA_PYTHON > qa.json 'python' > .venv del proyecto > Python de qa-n3."""
    cands = []
    if os.environ.get("NOVA_QA_PYTHON"):
        cands.append(Path(os.environ["NOVA_QA_PYTHON"]))
    if (qa or {}).get("python"):
        p = Path(str(qa["python"]))
        cands.append(comun.sistema.elegir_python(p if p.is_absolute() else Path(raiz) / p))
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python", "venv/Scripts/python.exe", "venv/bin/python"):
        cands.append(Path(raiz) / rel)
    for p in cands:
        if p.is_file():
            return str(p)
    return comun.python_n3()


def loopback_estricto(url):
    """True solo si el host es local por nombre Y todas sus direcciones resueltas son de bucle local."""
    if not comun.es_local(url):
        return False
    h = urlparse(url).hostname or ""
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(h, None)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_loopback for i in infos)


def matar_arbol(proc):
    """Apaga el proceso y todos sus hijos."""
    if proc is None:
        return
    if proc.poll() is None:
        comun.sistema.matar_arbol(proc.pid)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def nombre_env_rol(rol):
    return "QA_N3_TOK_" + re.sub(r"\W", "_", str(rol)).upper()


def es_privada(e, privadas):
    """Ruta privada: el rol anonimo no esta entre sus roles, o la ruta esta en backend.privadas."""
    roles = e.get("roles") or ["anonimo"]
    ruta = str(e.get("ruta", "")).split("?")[0]
    return not any(r in ANONIMOS for r in roles) or ruta in privadas


def esperados(e):
    v = e.get("espera", 200)
    return [int(x) for x in (v if isinstance(v, list) else [v])]


# ------------------------------------------------------------------ config
class Objetivo:
    """Lo que necesitan las herramientas: url base, endpoints, cuentas, tokens por rol y (si se arranco) el log."""

    def __init__(self):
        self.base = ""
        self.qa = {}
        self.backend = {}
        self.endpoints = []
        self.cuentas = {}
        self.privadas = set()
        self.tokens = {}            # rol -> token | None
        self.motivos = {}           # rol -> por que no hay token
        self.secretos = {}          # etiqueta -> valor (SOLO para buscar en logs; nunca se imprime)
        self.arrancado = False
        self.proc = None
        self.log_path = None
        self.raiz = None
        self.notas = []
        self.permitir_remoto = False
        self.error_arranque = None

    @property
    def local(self):
        return comun.es_local(self.base)

    def roles(self):
        """Roles no anonimos que aparecen en endpoints o cuentas, en orden estable."""
        out = []
        for e in self.endpoints:
            for r in e.get("roles") or ["anonimo"]:
                if r not in ANONIMOS and r not in out:
                    out.append(r)
        for r in self.cuentas:
            if r not in ANONIMOS and r not in out:
                out.append(r)
        return out

    def cabeceras(self, rol, extra=None):
        h = dict(extra or {})
        t = self.tokens.get(rol)
        if t:
            h["Authorization"] = f"Bearer {t}"
        return h

    def entorno_tokens(self):
        """Variables de entorno QA_N3_TOK_<ROL> para pasar los tokens a un subproceso (nunca a ficheros)."""
        return {nombre_env_rol(r): t for r, t in self.tokens.items() if t}

    def leer_log(self):
        if not self.log_path:
            return ""
        try:
            return Path(self.log_path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""


def _validar(qa, backend, nombre, opcional=False):
    errores = []
    eps = backend.get("endpoints")
    if eps is None:
        if not opcional:
            errores.append("falta backend.endpoints")
    elif not isinstance(eps, list):
        errores.append("backend.endpoints debe ser una lista")
    else:
        for i, e in enumerate(eps):
            if not isinstance(e, dict) or not str(e.get("ruta", "")).startswith("/"):
                errores.append(f"backend.endpoints[{i}]: necesita 'ruta' que empiece por /")
                continue
            if str(e.get("metodo", "GET")).upper() not in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"):
                errores.append(f"backend.endpoints[{i}]: metodo no valido")
            if "roles" in e and not (isinstance(e["roles"], list) and all(isinstance(r, str) for r in e["roles"])):
                errores.append(f"backend.endpoints[{i}]: roles debe ser una lista de nombres")
    cuentas = qa.get("cuentas") or {}
    if not isinstance(cuentas, dict):
        errores.append("cuentas debe ser un objeto {rol: {usuario_env, clave_env, token_env}}")
        cuentas = {}
    for rol, c in cuentas.items():
        if not isinstance(c, dict):
            errores.append(f"cuentas.{rol}: debe ser un objeto")
            continue
        for k, v in c.items():
            if not k.endswith("_env"):
                errores.append(f"cuentas.{rol}.{k}: solo se admiten claves *_env (nombres de variables de entorno)")
            elif not isinstance(v, str) or not RE_ENV.match(v):
                errores.append(f"cuentas.{rol}.{k}: debe ser el NOMBRE de una variable de entorno, no un valor")
    lg = backend.get("login")
    if lg is not None and not (isinstance(lg, dict) and str(lg.get("ruta", "")).startswith("/") and lg.get("campo_token")):
        errores.append("backend.login necesita 'ruta' (con /) y 'campo_token'")
    return errores


def _cargar_cfg(args, nombre, opcional=False):
    """(qa, raiz|None) desde --endpoints o --proyecto/qa.json; sale con codigo 3 si no hay o es invalida."""
    raiz = None
    qa = None
    if getattr(args, "endpoints", None):
        p = Path(args.endpoints)
        if not p.is_file():
            comun.config_invalida(nombre, f"--endpoints: no existe el archivo {p}")
        try:
            qa = json.loads(p.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            comun.config_invalida(nombre, f"--endpoints: JSON invalido: {e}")
        if isinstance(qa, list):
            qa = {"backend": {"endpoints": qa}}
        elif isinstance(qa, dict) and "backend" not in qa and "endpoints" in qa:
            qa = {"backend": qa, "cuentas": qa.get("cuentas", {})}
    if getattr(args, "proyecto", None):
        raiz = Path(args.proyecto).resolve()
        if not raiz.is_dir():
            comun.config_invalida(nombre, f"--proyecto: no existe la carpeta {raiz}")
        if qa is None:
            try:
                qa = comun.leer_qa_json(raiz)
            except ValueError as e:
                comun.config_invalida(nombre, str(e))
            if qa is None:
                comun.config_invalida(nombre, f"{raiz} no tiene qa.json")
    if qa is None and opcional:
        qa = {}
    if not isinstance(qa, dict):
        comun.config_invalida(nombre, "no hay configuracion de endpoints: usa --proyecto (qa.json) o --endpoints")
    backend = qa.get("backend") or {}
    if not isinstance(backend, dict):
        comun.config_invalida(nombre, "qa.json: backend debe ser un objeto")
    errores = _validar(qa, backend, nombre, opcional)
    if errores:
        comun.config_invalida(nombre, "qa.json invalido: " + "; ".join(errores))
    return qa, raiz


# ------------------------------------------------------------------ tokens
def _en(obj, ruta):
    for k in str(ruta).split("."):
        if isinstance(obj, dict) and k in obj:
            obj = obj[k]
        else:
            return None
    return obj


def _plantilla(valor, **v):
    if isinstance(valor, str):
        return expandir(valor, **v)
    if isinstance(valor, dict):
        return {k: _plantilla(x, **v) for k, x in valor.items()}
    if isinstance(valor, list):
        return [_plantilla(x, **v) for x in valor]
    return valor


def cuerpo_login(login, usuario, clave):
    return _plantilla(login.get("cuerpo") or {"usuario": "{usuario}", "clave": "{clave}"}, usuario=usuario, clave=clave)


def resolver_tokens(obj):
    """Rellena obj.tokens / obj.motivos / obj.secretos. token_env > login. Nunca imprime valores."""
    import httpx
    login = obj.backend.get("login")
    for rol in obj.roles():
        c = obj.cuentas.get(rol) or {}
        tok = None
        env_tok = c.get("token_env")
        if env_tok and os.environ.get(env_tok):
            tok = os.environ[env_tok]
        elif login and c.get("usuario_env") and c.get("clave_env"):
            u, k = os.environ.get(c["usuario_env"]), os.environ.get(c["clave_env"])
            if not (u and k):
                obj.motivos[rol] = f"faltan las variables {c['usuario_env']} / {c['clave_env']}"
            else:
                obj.secretos[f"clave de {rol}"] = k
                try:
                    r = httpx.post(obj.base + login["ruta"], json=cuerpo_login(login, u, k), timeout=15)
                    dato = _en(r.json(), login["campo_token"]) if r.status_code < 300 else None
                    if dato:
                        tok = str(dato)
                    else:
                        obj.motivos[rol] = f"el login devolvio {r.status_code} sin token"
                except (httpx.HTTPError, ValueError) as e:
                    obj.motivos[rol] = f"el login fallo ({e.__class__.__name__})"
        elif env_tok:
            obj.motivos[rol] = f"falta la variable {env_tok}"
        else:
            obj.motivos[rol] = "el rol no declara token_env ni cuenta para login"
        obj.tokens[rol] = tok
        if tok:
            obj.secretos[f"token de {rol}"] = tok
        for k in ("clave_env",):
            if c.get(k) and os.environ.get(c[k]):
                obj.secretos.setdefault(f"clave de {rol}", os.environ[c[k]])


# ------------------------------------------------------------------ arranque del backend
def _esperar_health(base, ruta, proc, segundos=T_ARRANQUE):
    import httpx
    fin = time.time() + segundos
    while time.time() < fin:
        if proc.poll() is not None:
            return False
        try:
            r = httpx.get(base + ruta, timeout=2)
            if r.status_code < 500:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    return False


class ErrorBackend(Exception):
    pass


def arrancar(obj, raiz, qa):
    """Prepara (si hay backend.preparar) y arranca el backend en un puerto libre. Rellena obj.proc/base/log_path."""
    b = obj.backend
    if not b.get("arranque"):
        raise ErrorBackend("qa.json no tiene backend.arranque")
    puerto = comun.puerto_libre()
    py = python_proyecto(raiz, qa)
    vars_ = {"python": py, "puerto": puerto, "proyecto": raiz, "tmp": tempfile.gettempdir(), "fixtures": ""}
    cwd = (raiz / b.get("cwd", ".")).resolve()
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
           "PORT": str(puerto)}
    for fuente in (qa.get("entorno") or {}, b.get("entorno") or {}):
        for k, v in fuente.items():
            if isinstance(v, (str, int, float)):
                env[str(k)] = expandir(v, **vars_)
    if b.get("preparar"):
        cmd = lista_cmd(b["preparar"], **vars_)
        try:
            r = subprocess.run(cmd, cwd=str(cwd), env=env, capture_output=True, timeout=T_PREPARAR)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise ErrorBackend(f"backend.preparar no se pudo ejecutar ({e.__class__.__name__})")
        if r.returncode != 0:
            cola = (r.stderr or r.stdout or b"").decode("utf-8", "replace")[-300:]
            raise ErrorBackend(f"backend.preparar fallo (codigo {r.returncode}): {comun.limpiar(cola)}")
    cmd = lista_cmd(b["arranque"], **vars_)
    fd, ruta_log = tempfile.mkstemp(prefix="nova_qa_n3_backend_", suffix=".log")
    log = os.fdopen(fd, "wb")
    obj.log_path = ruta_log
    try:
        obj.proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT, **comun.sistema.grupo_nuevo())
    except OSError as e:
        log.close()
        raise ErrorBackend(f"no se pudo lanzar el backend: {e}")
    finally:
        log.close()
    obj.base = f"http://127.0.0.1:{puerto}"
    obj.arrancado = True
    if not _esperar_health(obj.base, b.get("health", "/health"), obj.proc):
        cola = obj.leer_log()[-400:]
        matar_arbol(obj.proc)
        raise ErrorBackend(f"el backend no respondio en {T_ARRANQUE} s ({b.get('health', '/health')}): {comun.limpiar(cola)}")


@contextlib.contextmanager
def abrir_objetivo(args, nombre, permitir_remoto=False, solo_local=False, config_opcional=False):
    """Context manager: resuelve la config, arranca el backend si hace falta y lo apaga SIEMPRE al salir.

    Sale con codigo 3 si la config es invalida o la URL no es local sin permiso. Si el backend no arranca,
    sale con INCOMPLETO (2) tras escribir el informe via la funcion que reciba el llamador (ErrorBackend)."""
    if not args.url and not args.proyecto:
        comun.config_invalida(nombre, "indica --url o --proyecto")
    qa, raiz = _cargar_cfg(args, nombre, config_opcional)
    obj = Objetivo()
    obj.qa, obj.backend, obj.raiz = qa, qa.get("backend") or {}, raiz
    obj.endpoints = [{**e, "metodo": str(e.get("metodo", "GET")).upper()} for e in obj.backend.get("endpoints", [])]
    obj.cuentas = qa.get("cuentas") or {}
    obj.privadas = {str(x) for x in (obj.backend.get("privadas") or [])}
    obj.permitir_remoto = bool(permitir_remoto)
    if args.url:
        obj.base = args.url.rstrip("/")
        if not re.match(r"^https?://", obj.base):
            comun.config_invalida(nombre, "--url debe empezar por http:// o https://")
        if solo_local and not loopback_estricto(obj.base):
            comun.config_invalida(nombre, "esta herramienta SOLO se ejecuta contra localhost (nunca produccion); no hay opcion para saltarselo")
        if not comun.es_local(obj.base) and not permitir_remoto:
            comun.config_invalida(nombre, "la URL no es local: usa --permitir-remoto (solo lectura) si de verdad quieres probar otra maquina")
    try:
        if not args.url:
            try:
                arrancar(obj, raiz, qa)
            except ErrorBackend as e:
                obj.error_arranque = str(e)
                yield obj
                return
        obj.error_arranque = None
        resolver_tokens(obj)
        yield obj
    finally:
        matar_arbol(obj.proc)


def terminar_sin_backend(inf, obj):
    """El backend no arranco: informe INCOMPLETO (no es un fallo del proyecto probado, no se puede juzgar)."""
    inf.incompleto = True
    inf.notas.append("backend no arrancado: " + obj.error_arranque)
    inf.no_cubierto.append("todo: " + obj.error_arranque)
    inf.terminar("el backend no arranco; nada probado")


def avisos_tokens(inf, obj):
    """Anota (sin valores) los roles sin token. Devuelve True si falta alguno declarado en algun endpoint."""
    faltan = False
    usados = {r for e in obj.endpoints for r in (e.get("roles") or ["anonimo"]) if r not in ANONIMOS}
    for rol in obj.roles():
        if not obj.tokens.get(rol):
            motivo = obj.motivos.get(rol, "sin token")
            inf.no_cubierto.append(f"rol {rol}: {motivo}")
            if rol in usados:
                faltan = True
    return faltan
