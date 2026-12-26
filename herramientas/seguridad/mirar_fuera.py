r"""
MIRAR DESDE FUERA (22/12/2026). WSTG INFO y CONF sobre una app PROPIA arrancada en este equipo.

Solo lee: pide paginas como un visitante sin cuenta y mira cabeceras, versiones, archivos que no deberian estar, errores que
cuentan de mas, metodos, CORS, cookies, TLS, robots.txt y paneles de administracion. Lo cruza con la tabla de permisos_rutas.py.

CANDADO (no hay opcion para saltarselo; apuntar a un sitio real es decision del usuario y necesita autorizacion por escrito):
  - solo localhost, 127.0.0.1, [::1] y dominios .localhost o .test, y ademas tienen que llevar a ESTE equipo;
  - se conecta a la direccion ya comprobada, sin proxy; una redireccion a otro host o puerto se apunta y NO se sigue.
Ojo: el candado no puede saber si tu app local habla por detras con un servicio real. Usa datos de prueba.
Prudencia: solo GET, HEAD, OPTIONS y un TRACE, con pausa y tope (TOPE peticiones). Sin fuerza bruta, sin cargas de ataque y sin
intentar entrar. De un archivo expuesto se dice que existe; su contenido no se lee (se pregunta con HEAD) ni se guarda.

Uso:  <PYTHON> mirar_fuera.py http://127.0.0.1:3000 [--proyecto carpeta] [--salida FUERA.md] [--json]
      o dentro de la auditoria: nova_seguridad.py <carpeta> --url http://127.0.0.1:3000
Codigos: 0 sin CRITICA/ALTA · 1 las hay · 2 direccion rechazada por el candado o carpeta inexistente · 3 la app no contesta o se corta a mitad
"""

from __future__ import annotations

import argparse
import http.client
import ipaddress
import json
import re
import secrets
import socket
import ssl
import sys
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_seguridad_reglas as R  # noqa: E402
import permisos_rutas as PR  # noqa: E402

TOPE, PAUSA, ESPERA, MAX_CUERPO = 90, 0.1, 5, 200_000
AGENTE = "nova-mirar-fuera (revision local)"
ORIGEN_FALSO = "https://otra-web.test"


class Candado(ValueError):
    """La direccion no es de este equipo."""


def comprobar_destino(url: str) -> tuple[str, str, int, str]:
    """(esquema, host, puerto, ip) si la direccion es de este equipo; si no, Candado."""
    if not isinstance(url, str) or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        raise Candado("la direccion lleva espacios o caracteres raros")
    try:
        u = urlsplit(url)
        host, puerto = (u.hostname or "").lower(), u.port
    except ValueError:
        raise Candado("la direccion no se entiende") from None
    if u.scheme not in ("http", "https"):
        raise Candado("solo http o https")
    if "@" in u.netloc:
        raise Candado("la direccion no puede llevar usuario ni contrasena")
    if not (host in ("localhost", "127.0.0.1", "::1") or re.fullmatch(r"(?:[a-z0-9_-]+\.)+(?:localhost|test)", host)):
        raise Candado(f"'{host[:60]}' no es de este equipo: solo localhost, 127.0.0.1, [::1], .localhost o .test")
    puerto = puerto if puerto is not None else 443 if u.scheme == "https" else 80
    if host in ("127.0.0.1", "::1"):
        return u.scheme, host, puerto, host
    if host.endswith("localhost"):
        ips = ["127.0.0.1", "::1"]
    else:
        try:
            ips = sorted({x[4][0] for x in socket.getaddrinfo(host, puerto, type=socket.SOCK_STREAM)})
        except OSError:
            raise Candado(f"'{host[:60]}' no lleva a ningun sitio (falta en el archivo hosts)") from None
        if not all(ipaddress.ip_address(i.split("%")[0]).is_loopback for i in ips):
            raise Candado(f"'{host[:60]}' lleva a otra maquina, no a este equipo")
    for ip in ips:
        try:
            socket.create_connection((ip, puerto), timeout=ESPERA).close()
            return u.scheme, host, puerto, ip
        except OSError:
            continue
    return u.scheme, host, puerto, ips[0]


class SinTope(Exception):
    pass


class Resp:
    def __init__(self, estado: int, cab, cuerpo: str):
        self.estado, self.cab, self.cuerpo = estado, cab, cuerpo
        self.tipo = (cab.get("Content-Type") or "").split(";")[0].strip().lower()
        self.largo = cab.get("Content-Length")


class Cliente:
    def __init__(self, url: str):
        self.esquema, self.host, self.puerto, self.ip = comprobar_destino(url)
        visible = f"[{self.host}]" if ":" in self.host else self.host
        self.autoridad = visible if self.puerto == (443 if self.esquema == "https" else 80) else f"{visible}:{self.puerto}"
        self.base = f"{self.esquema}://{self.autoridad}"
        self.hechas, self.fuera, self.tls = 0, [], {}
        self.tope, self.perdidas = None, 0  # tope propio (None = TOPE) y peticiones sin respuesta
        self.cookies: dict[str, str] = {}

    def _conexion(self):
        crudo = socket.create_connection((self.ip, self.puerto), timeout=ESPERA)  # la ip ya comprobada: nada de volver a preguntar al DNS
        if self.esquema == "https":
            ctx = ssl.create_default_context()
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE  # certificado casero: normal en local, y solo hablamos con este equipo
            try:
                crudo = ctx.wrap_socket(crudo, server_hostname=self.host)
            except (OSError, ssl.SSLError):
                crudo.close()
                raise
            self.tls = {"version": crudo.version()}
        con = http.client.HTTPConnection(self.host, self.puerto, timeout=ESPERA)
        con.sock = crudo
        return con

    def pedir(self, met: str, ruta: str, cab: dict | None = None, leer: bool = True, cuerpo: bytes | None = None) -> Resp | None:
        """None si la app no contesta. HEAD y leer=False nunca leen el cuerpo. No sigue redirecciones."""
        if self.hechas >= (self.tope or TOPE):
            raise SinTope
        self.hechas += 1
        time.sleep(PAUSA)
        con = None
        try:
            con = self._conexion()
            con.request(met, ruta, body=cuerpo, headers={"Host": self.autoridad, "User-Agent": AGENTE, "Accept": "*/*", "Connection": "close", **(cab or {})})
            r = con.getresponse()
            trozos, fin = [], time.monotonic() + ESPERA
            while leer and met != "HEAD" and time.monotonic() < fin and sum(map(len, trozos)) < MAX_CUERPO:  # una respuesta sin fin (SSE) no nos cuelga
                try:
                    trozo = r.read1(16_384)
                except TimeoutError:
                    break
                if not trozo:
                    break
                trozos.append(trozo)
            texto = b"".join(trozos).decode("utf-8", "replace")
            for c in r.headers.get_all("Set-Cookie") or []:
                self.cookies.setdefault(c.split("=", 1)[0].strip(), c)
            return Resp(r.status, r.headers, texto)
        except (OSError, http.client.HTTPException, ValueError):
            self.perdidas += 1
            return None
        finally:
            if con:
                con.close()

    def seguir(self, ruta: str, saltos: int = 3) -> tuple[Resp | None, str]:
        """GET que sigue redirecciones SOLO dentro del mismo host y puerto."""
        r = self.pedir("GET", ruta)
        while r is not None and r.estado in (301, 302, 303, 307, 308) and saltos:
            destino = self.interna(ruta, r.cab.get("Location") or "")
            if destino is None:
                break
            ruta, saltos = destino, saltos - 1
            r = self.pedir("GET", ruta)
        return r, ruta

    def interna(self, desde: str, a: str) -> str | None:
        """Ruta dentro de esta misma app, o None (y se apunta el host) si lleva a otro sitio."""
        try:
            u = urlsplit(urljoin(self.base + desde, a))
            mismo = (u.scheme, (u.hostname or "").lower(), u.port or (443 if u.scheme == "https" else 80)) == (self.esquema, self.host, self.puerto)
        except ValueError:
            return None
        if not mismo or "\\" in a:
            otro = re.sub(r"[^\w.:\[\]-]", "", u.netloc.rpartition("@")[2])[:80]
            if otro and otro not in self.fuera:
                self.fuera.append(otro)
            return None
        return (u.path or "/") + (f"?{u.query}" if u.query else "")


# (ruta, que es, gravedad, CWE). HEAD: nunca se lee el contenido.
ARCHIVOS = [("/.git/HEAD", "la carpeta .git (con ella se reconstruye todo el codigo)", "CRITICA", "CWE-538"),
            ("/.env", "el archivo .env (ahi viven las claves)", "CRITICA", "CWE-538"), ("/.env.local", "el archivo .env.local", "CRITICA", "CWE-538"),
            ("/.env.production", "el archivo .env.production", "CRITICA", "CWE-538"), ("/.env.bak", "una copia del .env", "CRITICA", "CWE-538"),
            ("/backup.zip", "una copia de seguridad", "CRITICA", "CWE-552"), ("/backup.sql", "una copia de la base de datos", "CRITICA", "CWE-552"),
            ("/dump.sql", "un volcado de la base de datos", "CRITICA", "CWE-552"), ("/database.sqlite", "la base de datos", "CRITICA", "CWE-552"),
            ("/.DS_Store", "un .DS_Store (chiva nombres de archivos)", "BAJA", "CWE-538"), ("/package.json", "el package.json del servidor", "BAJA", "CWE-538"),
            ("/composer.lock", "el composer.lock", "BAJA", "CWE-538"), ("/docker-compose.yml", "el docker-compose.yml", "ALTA", "CWE-538"),
            ("/storage/logs/laravel.log", "el registro de errores de Laravel", "ALTA", "CWE-532")]
PANELES = [("/admin", "un panel de administracion"), ("/administrator", "un panel de administracion"), ("/dashboard", "un panel"),
           ("/phpinfo.php", "phpinfo"), ("/server-status", "el estado del servidor"), ("/actuator", "los datos internos de Spring"),
           ("/telescope", "Laravel Telescope"), ("/_debugbar/open", "la barra de depuracion"), ("/swagger.json", "la descripcion de la API"),
           ("/openapi.json", "la descripcion de la API"), ("/docs", "la documentacion de la API")]
RE_ERROR = [("la consola de depuracion de Werkzeug/Flask", r"Werkzeug Debugger|__debugger__", "ALTA"),
            ("la pagina de depuracion de Laravel", r"Whoops, looks like|Ignition|laravel-exceptions", "ALTA"),
            ("la pagina de depuracion de Django", r"You're seeing this error because you have <code>DEBUG = True", "ALTA"),
            ("el error interno de Python (traceback)", r"Traceback \(most recent call last\)", "MEDIA"),
            ("el error interno de Node (stack)", r"(?:^|\n|<br>|\\n)\s*(?:&nbsp;\s*)*at [^\n<]{0,120}\.(?:js|ts|mjs|cjs):\d+", "MEDIA"),
            ("el error interno de PHP", r"(?:Fatal error|Warning|Stack trace)\b[^\n]{0,200}\.php", "MEDIA"),
            ("el error de la base de datos", r"SQLSTATE\[|You have an error in your SQL syntax|sqlite3\.OperationalError|SQLITE_ERROR", "MEDIA")]
RE_ENTRADA = re.compile(r"(?i)type=['\"]?password|iniciar sesi|log ?in|sign ?in")
RE_NO_PEDIR = re.compile(r"(?i)log-?out|salir|sign-?out|delet|borr|elimin|remove|confirm|cancel|enviar|send|reset|verif|activ|unsub|baja|pagar|pay|cron|sync|import|export|seed|migrat|generar|start|stop|run")
RE_SESION_COOKIE = re.compile(r"(?i)sess|sid$|auth|token|jwt|remember|connect\.")


RE_DELICADO = re.compile(r"(?i)/\.(?!well-known)|\.(?:sql|sqlite3?|db|zip|gz|tar|bak|log|pem|key|env)$")


class Mirada:
    def __init__(self, url: str, analisis: dict | None = None):
        self.c = Cliente(url)
        self.analisis = analisis or {"filas": [], "no_probado": []}
        self.hallazgos: list[dict] = []
        self.notas: list[str] = []
        self.no_probado: list[str] = []
        self.cruce: list[dict] = []
        self.sin_ruta: dict[str, Resp | None] = {}
        self.desarrollo = False
        self.cortada = False  # la app dejo de contestar a mitad

    def add(self, sev: str, que: str, ruta: str, prueba: str, arreglo: str, cwe: str) -> None:
        self.hallazgos.append({"herramienta": "mirar_fuera", "sev": sev, "que": que, "donde": self.c.base + ruta, "prueba": prueba[:200], "arreglo": arreglo, "cwe": cwe})

    def _es_relleno(self, r: Resp, met: str) -> bool:
        """La app contesta 200 a todo (paginas de una sola pieza): misma respuesta que una direccion inventada."""
        b = self.sin_ruta.get(met)
        return bool(b and b.estado == r.estado and b.tipo == r.tipo and (met == "HEAD" or b.cuerpo == r.cuerpo or r.tipo == "text/html" and abs(len(b.cuerpo) - len(r.cuerpo)) < 40))

    def todo(self) -> "Mirada":
        portada, final = self.c.seguir("/")
        if portada is None:
            raise ConnectionError
        pasos = [("cabeceras y versiones", lambda: self.cabeceras(portada, final)), ("paginas de error", self.errores), ("archivos expuestos", self.archivos),
                 ("robots.txt", self.robots), ("paneles", self.paneles), ("cruce con la tabla de rutas", self.cruzar), ("CORS", self.cors),
                 ("metodos", self.metodos), ("mapas de codigo", lambda: self.mapas(portada, final)), ("cookies", self.galletas), ("TLS", self.tls)]
        for nombre, fn in pasos:
            try:
                fn()
            except SinTope:
                self.no_probado.append(f"{nombre}: se llego al tope de {TOPE} peticiones")
        if self.c.perdidas:  # vacio no es limpio: lo que no contesto no se ha mirado
            self.no_probado.append(f"{self.c.perdidas} de {self.c.hechas} peticiones se quedaron sin respuesta")
            self.c.tope = self.c.hechas + 1
            self.cortada = self.c.pedir("GET", "/") is None
        if self.c.fuera:
            self.notas.append("La app manda a otros sitios y NO se han seguido: " + ", ".join(self.c.fuera[:8]))
        return self

    def cabeceras(self, r: Resp, ruta: str) -> None:
        self.desarrollo = bool(re.search(r"/@vite/client|/_next/static/[^\"']*(?:development|hmr)|webpack-hmr|react-refresh", r.cuerpo))
        if self.desarrollo:
            self.notas.append("Esto es el servidor de DESARROLLO: los mapas de codigo y parte de los errores son normales aqui. Repetir con la version de produccion.")
        c = r.cab
        if r.tipo == "text/html":
            csp = c.get("Content-Security-Policy") or ""
            faltan = [n for n, ok in (("Content-Security-Policy (que codigo puede correr)", csp), ("X-Content-Type-Options: nosniff", c.get("X-Content-Type-Options")),
                                      ("X-Frame-Options o frame-ancestors (que otra web no la meta en un marco)", c.get("X-Frame-Options") or "frame-ancestors" in csp),
                                      ("Referrer-Policy", c.get("Referrer-Policy"))) if not ok]
            if self.c.esquema == "https" and not c.get("Strict-Transport-Security"):
                faltan.append("Strict-Transport-Security")
            if faltan:
                self.add("MEDIA" if len(faltan) >= 3 else "BAJA", "Faltan cabeceras de seguridad", ruta, "faltan: " + "; ".join(faltan),
                         "anadirlas en la app o en el servidor de delante (helmet, Talisman, nginx). Si las pone el servidor de produccion, descartarlo con su configuracion", "CWE-1021")
        ver = [f"{k}: {v[:60]}" for k in ("Server", "X-Powered-By", "X-AspNet-Version", "X-Generator") if (v := c.get(k)) and (k == "X-Powered-By" or re.search(r"\d", v))]
        if ver:
            self.add("BAJA", "Dice que programa y version usa", ruta, "; ".join(ver), "quitar o acortar esas cabeceras (app.disable('x-powered-by'), server_tokens off, expose_php=Off)", "CWE-497")

    def errores(self) -> None:
        azar = secrets.token_hex(6)
        self.sin_ruta["GET"] = self.c.pedir("GET", f"/nova-no-existe-{azar}")
        self.sin_ruta["HEAD"] = self.c.pedir("HEAD", f"/nova-no-existe-{azar}.zip")
        pruebas = [(f"/nova-no-existe-{azar}", self.sin_ruta["GET"]), ("/%", self.c.pedir("GET", "/%"))]
        for f in [x for x in self.analisis["filas"] if "GET" in x["met"].split("/") and x["ids"] and x["acceso"] == PR.PUBLICA and not RE_NO_PEDIR.search(x["ruta"])][:3]:
            ruta = PR.RE_PARAM.sub("nova-texto", f["ruta"])
            pruebas.append((ruta, self.c.pedir("GET", ruta)))
        vistos = set()
        for ruta, r in pruebas:
            for que, rx, sev in RE_ERROR if r else []:
                if que not in vistos and re.search(rx, r.cuerpo):
                    vistos.add(que)
                    self.add(sev, f"La pagina de error ensena {que}", ruta, f"GET {ruta} -> {r.estado}, con detalles internos (no se copian aqui)",
                             "pagina de error generica para el visitante y el detalle solo en el registro; modo debug apagado", "CWE-489" if sev == "ALTA" else "CWE-209")

    def archivos(self) -> None:
        for ruta, que, sev, cwe in ARCHIVOS:
            met, r = "HEAD", self.c.pedir("HEAD", ruta)
            if r is not None and r.estado in (405, 501):
                met, r = "GET", self.c.pedir("GET", ruta, leer=False)  # solo la cabecera: se cierra sin leer el contenido
            if r is None or r.estado not in (200, 206) or r.tipo == "text/html" or self._es_relleno(r, "HEAD"):
                continue
            self.add(sev, f"Cualquiera puede descargar {que}", ruta, f"{met} {ruta} -> {r.estado} (contenido no leido)",
                     "no publicar esa carpeta o archivo y bloquear en el servidor lo que empieza por punto y las copias; si llevaba claves, cambiarlas", cwe)

    def robots(self) -> None:
        r = self.c.pedir("GET", "/robots.txt")
        if r is None or r.estado != 200 or r.tipo == "text/html":
            return
        chivas = [x for x in re.findall(r"(?im)^\s*disallow:\s*(/\S*)", r.cuerpo) if re.search(r"(?i)admin|panel|backup|copia|privad|priv|secret|interno|internal|config|test", x)]
        if chivas:
            self.add("BAJA", "robots.txt senala rutas delicadas", "/robots.txt", "nombra: " + ", ".join(chivas[:5]), "robots.txt no protege nada: quitar esas lineas y poner sesion en esas rutas", "CWE-497")
        self.extra = [x for x in chivas if "*" not in x and "$" not in x][:4]

    extra: list[str] = []

    def paneles(self) -> None:
        for ruta, que in [*PANELES, *((x, "una ruta que robots.txt queria esconder") for x in self.extra)]:
            r = self.c.pedir("GET", ruta)
            if r is None or r.estado != 200 or self._es_relleno(r, "GET") or RE_ENTRADA.search(r.cuerpo):
                continue
            api = "API" in que
            self.add("BAJA" if api else "ALTA", f"Sin cuenta se ve {que}", ruta, f"GET {ruta} sin sesion -> {r.estado}",
                     "si la API no es publica, quitar su descripcion en produccion" if api else "exigir sesion y rol de administrador, o quitarlo de produccion", "CWE-497" if api else "CWE-862")

    def cruzar(self) -> None:
        """Lo que dice el codigo contra lo que contesta la app a un visitante sin cuenta. Solo GET y sin rutas que hagan algo."""
        vistas = set()
        for f in self.analisis["filas"]:
            if f["acceso"] == PR.NO_PROBADO or f["ruta"] in vistas or RE_DELICADO.search(f["ruta"]):  # lo delicado solo se pregunta con HEAD, en archivos()
                continue
            if "GET" not in f["met"].split("/") or RE_NO_PEDIR.search(f["ruta"]):
                self.cruce.append({"met": f["met"], "ruta": f["ruta"], "codigo": f["acceso"], "fuera": "no se pide (podria cambiar algo)", "cuadra": ""})
                continue
            vistas.add(f["ruta"])
            if len(vistas) > 30:
                self.no_probado.append("cruce con la tabla: solo las 30 primeras rutas de lectura")
                break
            ruta = PR.RE_PARAM.sub("1", f["ruta"])
            r = self.c.pedir("GET", ruta)
            if r is None:
                fuera, cuadra = "no contesta", "?"
            elif r.estado in (401, 403) or (r.estado in (301, 302, 303, 307) and re.search(r"(?i)login|entrar|signin|acceso|auth", r.cab.get("Location") or "")) \
                    or (r.estado == 200 and RE_ENTRADA.search(r.cuerpo) and r.tipo == "text/html" and f["acceso"] != PR.PUBLICA):
                fuera, cuadra = f"cerrada ({r.estado})", "si" if f["acceso"] != PR.PUBLICA else "revisar: el codigo no parecia pedir nada"
            elif r.estado == 200 and not self._es_relleno(r, "GET"):
                fuera, cuadra = "abierta (200)", ("FALLO" if f["sev"] in ("CRITICA", "ALTA", "MEDIA") else "si") if f["acceso"] == PR.PUBLICA else "NO"
            else:
                fuera, cuadra = f"responde {r.estado}", "?"
            self.cruce.append({"met": "GET", "ruta": f["ruta"], "codigo": f["acceso"], "fuera": fuera, "cuadra": cuadra})
            if cuadra == "NO" and f["acceso"] in (PR.SESION, PR.ROL, PR.DUENO):
                self.add("ALTA", f"El codigo parece pedir permiso en {f['ruta'][:60]}, pero desde fuera se abre", ruta, f"GET {ruta} sin sesion -> 200 (segun el codigo: {f['acceso']}, {f['donde']})",
                         "mirar por que la comprobacion no actua (modo de pruebas, orden de los middlewares, excepcion de mas)", "CWE-862")
            elif cuadra == "FALLO":
                f["fuera"] = f"GET {ruta} sin sesion -> 200"

    def cors(self) -> None:
        rutas = ["/"] + [PR.RE_PARAM.sub("1", f["ruta"]) for f in self.analisis["filas"] if f["met"] == "GET" and "/api" in f["ruta"] and not RE_NO_PEDIR.search(f["ruta"])][:3]
        for ruta in rutas:
            r = self.c.pedir("GET", ruta, {"Origin": ORIGEN_FALSO})
            if r is not None and (r.cab.get("Access-Control-Allow-Origin") or "") == ORIGEN_FALSO:
                cred = (r.cab.get("Access-Control-Allow-Credentials") or "").lower() == "true"
                self.add("ALTA" if cred else "BAJA", "Cualquier otra web puede leer la app con la sesion del usuario (CORS)" if cred else "CORS acepta cualquier origen, sin sesion", ruta,
                         f"Origin inventado -> lo acepta{' con credenciales' if cred else ''}", "lista cerrada de origenes permitidos", "CWE-942")
                return

    def metodos(self) -> None:
        r = self.c.pedir("TRACE", "/")
        if r is not None and r.estado == 200 and "nova-mirar-fuera" in r.cuerpo:
            self.add("BAJA", "El servidor acepta el metodo TRACE (devuelve lo que recibe)", "/", "TRACE / -> 200", "desactivar TRACE", "CWE-497")
        r = self.c.pedir("OPTIONS", "/")
        permite = (r.cab.get("Allow") or "") if r is not None else ""
        if permite:
            self.notas.append(f"Metodos que dice aceptar la portada: {permite[:80]}")

    def mapas(self, r: Resp, ruta: str) -> None:
        for src in re.findall(r"<script[^>]+src=['\"]([^'\"]+)", r.cuerpo)[:12]:
            js = self.c.interna(ruta, src)
            if js is None or not js.split("?")[0].endswith(".js"):
                continue
            mapa = js.split("?")[0] + ".map"
            m = self.c.pedir("HEAD", mapa)
            if m is not None and m.estado == 200 and m.tipo != "text/html" and not self._es_relleno(m, "HEAD"):
                self.add("BAJA" if self.desarrollo else "MEDIA", "El mapa de codigo esta publicado (se lee el codigo original)", mapa, f"HEAD {mapa} -> 200",
                         "no publicar los .map en produccion", "CWE-540")
                return

    def galletas(self) -> None:
        for nombre, texto in self.c.cookies.items():
            if not RE_SESION_COOKIE.search(nombre) or re.search(r"(?i)xsrf|csrf", nombre):
                continue
            marcas = {x.strip().split("=")[0].lower() for x in texto.split(";")[1:]}
            faltan = [m for m, k in (("HttpOnly", "httponly"), ("SameSite", "samesite")) if k not in marcas]
            if self.c.esquema == "https" and "secure" not in marcas:
                faltan.append("Secure")
            if faltan:
                self.add("MEDIA" if "HttpOnly" in faltan or "Secure" in faltan else "BAJA", f"La cookie de sesion '{nombre[:30]}' va sin proteger", "/", "le falta: " + ", ".join(faltan) + " (valor no copiado)",
                         "poner HttpOnly, SameSite=Lax y Secure en la cookie de sesion", "CWE-1004" if "HttpOnly" in faltan else "CWE-614" if "Secure" in faltan else "CWE-1275")
        if self.c.cookies and self.c.esquema == "http":
            self.no_probado.append("marca Secure de las cookies: en http local no se puede saber; mirarla en la configuracion de produccion")

    def tls(self) -> None:
        if self.c.esquema == "http":
            self.no_probado.append("TLS y HSTS: la app local va por http; se miran en el despliegue (niveles 9-10)")
        else:
            self.notas.append(f"TLS negociado: {self.c.tls.get('version')}")
            self.no_probado.append("TLS: no se prueba si acepta versiones antiguas ni si el certificado es valido (en local suele ser casero)")


SUELTO = {"FALLO": "**FALLO CONFIRMADO**: no comprueba nada y esta abierta", "si": "cuadra", "NO": "**NO CUADRA**", "?": "no se sabe", "": "-"}


def informe_md(m: Mirada) -> str:
    graves = sorted(m.hallazgos, key=lambda h: {"CRITICA": 0, "ALTA": 1, "MEDIA": 2, "BAJA": 3}[h["sev"]])
    L = ["# Lo que se ve desde fuera", "", f"Se ha mirado `{m.c.base}` como un visitante sin cuenta: {m.c.hechas} peticiones, solo lectura. No se ha intentado entrar en ningun sitio.", ""]
    L += [f"**{len(graves)} cosas que mirar**" if graves else "**INCOMPLETO: la app dejo de contestar a mitad.**" if m.cortada else "**No ha saltado nada.** Eso no quiere decir que la app sea segura: solo que esto en concreto esta en orden.", ""]
    for h in graves:
        L += [f"- **{h['sev']} · {h['que']}** ({h['cwe']})", f"  - Prueba: `{h['prueba'].replace('`', '')}`", f"  - Arreglo: {h['arreglo']}"]
    if m.cruce:
        L += ["", "## Codigo contra realidad", "", "\"Segun el codigo\" sale de la tabla de rutas; \"desde fuera\" es lo que contesta la app sin sesion.", "",
              "| metodo | ruta | segun el codigo | desde fuera | cuadra |", "|---|---|---|---|---|"]
        L += [f"| {x['met']} | `{PR.celda(x['ruta'])}` | {PR.ETIQUETA[x['codigo']]} | {x['fuera']} | {SUELTO.get(x['cuadra'], x['cuadra'])} |" for x in m.cruce]
    if m.notas:
        L += ["", "## Notas", "", *[f"- {x}" for x in m.notas]]
    L += ["", "## NO PROBADO", "", *[f"- {x}" for x in m.no_probado], "- Lo que solo se ve con sesion iniciada, y los permisos entre dos usuarios: hay que probarlo con dos cuentas."]
    return "\n".join(L) + "\n"


def mirar(url: str, analisis: dict | None = None) -> Mirada:
    """Lanza Candado si la direccion no es de este equipo y ConnectionError si la app no contesta."""
    return Mirada(url, analisis).todo()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Mira una app propia desde fuera. Solo en este equipo.")
    ap.add_argument("url")
    ap.add_argument("--proyecto", help="carpeta del codigo, para cruzar con la tabla de rutas")
    ap.add_argument("--salida")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    an = None
    if a.proyecto:
        carpeta = Path(a.proyecto).resolve()
        if not carpeta.is_dir():
            print(f"[FUERA] No existe {carpeta}")
            return 2
        an = PR.analizar(R.leer_proyecto(carpeta), carpeta)
    try:
        m = mirar(a.url, an)
    except Candado as e:
        print(f"[FUERA] RECHAZADO: {e}. Un sitio real solo con autorizacion por escrito y decision del usuario.")
        return 2
    except ConnectionError:
        print("[FUERA] La app no contesta: arrancala primero. NO se ha revisado nada.")
        return 3
    if m.cortada:
        print("[FUERA] INCOMPLETO: la app dejo de contestar a mitad. Lo que no sale abajo NO esta mirado.", file=sys.stderr)
    texto = json.dumps({"cortada": m.cortada, "hallazgos": m.hallazgos, "cruce": m.cruce, "notas": m.notas, "no_probado": m.no_probado}, ensure_ascii=False, indent=1) if a.json else informe_md(m)
    if a.salida:
        Path(a.salida).write_text(texto, encoding="utf-8")
        print(f"[FUERA] {len(m.hallazgos)} cosas que mirar, {m.c.hechas} peticiones · {a.salida}")
    else:
        print(texto)
    return 1 if any(h["sev"] in ("CRITICA", "ALTA") for h in m.hallazgos) else 3 if m.cortada else 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
