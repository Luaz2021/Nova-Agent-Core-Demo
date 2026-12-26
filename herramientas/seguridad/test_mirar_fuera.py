r"""
TEST de mirar_fuera.py (22/12/2026). Arranca en 127.0.0.1 dos apps trampa de Node (sin instalar nada: llevan un mini-express dentro),
una con fallos y otra limpia, y comprueba aciertos, falsas alarmas, cruce con la tabla de rutas y el CANDADO.
Las claves de la trampa son falsas y se montan al vuelo. Solo para los procesos que arranca el. Uso: <PYTHON> test_mirar_fuera.py
"""

from __future__ import annotations

import http.server
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mirar_fuera as F  # noqa: E402
import nova_seguridad_reglas as R  # noqa: E402
import permisos_rutas as PR  # noqa: E402

TOTAL = FALLOS = 0
SECRETO = "valor" + "Falso" + "DeTrampa" + "123456"


def comprueba(nombre: str, cond: bool, detalle: str = "") -> None:
    global TOTAL, FALLOS
    TOTAL += 1
    FALLOS += not cond
    print(("OK  " if cond else "MAL ") + nombre + ("" if cond or not detalle else f" -> {detalle}"))


MINI = r'''
// mini-express de la trampa: lo justo para que el codigo que se analiza sea el que se ejecuta
const http = require('http');
module.exports = function express() {
  const pila = [];
  const app = { use: (r, ...f) => typeof r === 'string' ? pila.push(['', r, f]) : pila.push(['', '', [r, ...f]]) };
  for (const m of ['get', 'post', 'put', 'delete']) app[m] = (r, ...f) => pila.push([m.toUpperCase(), r, f]);
  app.listen = (p, h) => http.createServer((req, res) => {
    res.status = (n) => { res.statusCode = n; return res; };
    res.json = (o) => { res.setHeader('Content-Type', 'application/json'); res.end(JSON.stringify(o)); };
    res.send = (t) => { if (!res.getHeader('Content-Type')) res.setHeader('Content-Type', 'text/html'); res.end(t); };
    req.path = req.url.split('?')[0];
    const cola = [];
    for (const [m, r, fs] of pila) {
      if (m && m !== req.method && !(m === 'GET' && req.method === 'HEAD')) continue;
      const ns = [];
      const rx = new RegExp('^' + r.replace(/:(\w+)/g, (_, n) => { ns.push(n); return '([^/]+)'; }) + (m ? '$' : ''));
      const c = r ? rx.exec(req.path) : [];
      if (c) for (const f of fs) cola.push(() => { req.params = {}; ns.forEach((n, i) => { req.params[n] = c[i + 1]; }); return f(req, res, sigue); });
    }
    let i = 0;
    const sigue = () => { if (i < cola.length) return cola[i++](); res.status(404).send('<h1>No existe</h1>'); };
    try { sigue(); } catch (e) { app.fallo ? app.fallo(e, res) : res.status(500).send('<h1>Algo ha fallado</h1>'); }
  }).listen(p, h);
  return app;
};
'''

MALA = r'''
const express = require('./express');
const app = express();
const facturas = { 1: { id: 1, total: 20, userId: 7 } };
function requireAuth(req, res, next) {
  if (process.env.SIN_LOGIN === '1') return next();
  if (!req.headers['x-usuario']) return res.status(401).json({ error: 'no' });
  req.user = { id: 1 };
  next();
}
app.use((req, res, next) => {
  res.setHeader('X-Powered-By', 'Express');
  res.setHeader('Set-Cookie', 'session_id=abc; Path=/');
  if (req.headers.origin) { res.setHeader('Access-Control-Allow-Origin', req.headers.origin); res.setHeader('Access-Control-Allow-Credentials', 'true'); }
  decodeURIComponent(req.path);
  next();
});
app.fallo = (e, res) => res.status(500).send('<pre>' + e.stack + '</pre>');
app.get('/', (req, res) => res.send('<html><script src="/app.js"></script><script src="https://cdn.ejemplo.test/x.js"></script></html>'));
app.get('/app.js.map', (req, res) => { res.setHeader('Content-Type', 'application/json'); res.send('{}'); });
app.get('/.git/HEAD', (req, res) => { res.setHeader('Content-Type', 'application/octet-stream'); res.send('ref: refs/heads/main'); });
app.get('/.env', (req, res) => { res.setHeader('Content-Type', 'application/octet-stream'); if (req.method !== 'HEAD') console.log('PELIGRO-ENV-LEIDO'); res.send(process.env.TRAMPA_SECRETO); });
app.get('/robots.txt', (req, res) => { res.setHeader('Content-Type', 'text/plain'); res.send('User-agent: *\nDisallow: /panel-interno\n'); });
app.get('/panel-interno', (req, res) => res.send('<h1>Todos los clientes de la empresa</h1>'));
app.get('/admin', (req, res) => res.send('<h1>Zona de administracion con botones</h1>'));
app.get('/facturas/:id', (req, res) => { res.json(facturas[req.params.id]); });
app.get('/api/pedidos', requireAuth, (req, res) => res.json([{ id: 1 }]));
app.get('/borrar-todo', (req, res) => { console.log('PELIGRO-SE-HA-LLAMADO'); res.send('hecho'); });
app.listen(Number(process.env.PUERTO), '127.0.0.1');
'''

LIMPIA = r'''
const express = require('./express');
const app = express();
const facturas = { 1: { id: 1, total: 20, userId: 7 } };
function requireAuth(req, res, next) {
  if (!req.headers['x-usuario']) return res.status(401).json({ error: 'no' });
  req.user = { id: 1 };
  next();
}
app.use((req, res, next) => {
  res.setHeader('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'");
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('Referrer-Policy', 'same-origin');
  res.setHeader('Set-Cookie', ['session_id=abc; Path=/; HttpOnly; SameSite=Lax', 'XSRF-TOKEN=x; Path=/; SameSite=Lax', 'tema=claro']);
  next();
});
app.get('/', (req, res) => res.send('<html><script src="/app.js"></script>hola</html>'));
app.get('/productos/:id', (req, res) => res.json({ id: req.params.id }));
app.get('/robots.txt', (req, res) => { res.setHeader('Content-Type', 'text/plain'); res.send('User-agent: *\nDisallow: /carrito\n'); });
app.get('/admin', (req, res) => res.send('<form><input type="password" name="p"></form>'));
app.get('/facturas/:id', requireAuth, (req, res) => {
  const factura = facturas[req.params.id];
  if (!factura || factura.userId !== req.user.id) return res.status(404).json({});
  res.json(factura);
});
app.listen(Number(process.env.PUERTO), '127.0.0.1');
'''
# app de una sola pagina: contesta 200 y el mismo HTML a cualquier direccion (la trampa clasica de las falsas alarmas)
UNA_PAGINA = LIMPIA.replace("app.get('/productos/:id'", "app.get('/.*', (req, res) => res.send('<html>la misma pagina siempre</html>'));\napp.get('/productos/:id'").replace(
    "app.get('/', (req, res) => res.send('<html><script src=\"/app.js\"></script>hola</html>'));", "")


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class App:
    def __init__(self, base: Path, nombre: str, codigo: str, node: str):
        self.dir, self.puerto = base / nombre, puerto_libre()
        self.dir.mkdir()
        (self.dir / "express.js").write_text(MINI, encoding="utf-8")
        (self.dir / "server.js").write_text(codigo, encoding="utf-8")
        self.log = open(self.dir / "salida.log", "w", encoding="utf-8")
        self.p = subprocess.Popen([node, "server.js"], cwd=self.dir, stdout=self.log, stderr=self.log,
                                  env={**os.environ, "PUERTO": str(self.puerto), "SIN_LOGIN": "1", "TRAMPA_SECRETO": SECRETO})
        self.url = f"http://127.0.0.1:{self.puerto}"
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", self.puerto), timeout=0.2).close()
                return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError(f"{nombre} no arranca: {(self.dir / 'salida.log').read_text(encoding='utf-8')[-300:]}")

    def cerrar(self) -> str:
        self.p.terminate()
        self.p.wait(10)
        self.log.close()
        return (self.dir / "salida.log").read_text(encoding="utf-8")


def candado() -> None:
    malas = ["https://example.com", "http://127.0.0.1.example.com", "http://localhost.example.com", "http://user@localhost/", "http://127.0.0.1@example.com/", "http://example.com#@localhost",
             "http://127.0.0.1\\@example.com", "http://0.0.0.0:80", "http://192.168.1.10", "http://10.0.0.1", "http://2130706433", "http://127.1", "http://[::ffff:8.8.8.8]", "ftp://localhost",
             "file:///c:/x", "http://", "localhost:3000", "http://localhost:99999", "http://test", "http://evil.com/.test", "http://a.test.evil.com", "http://local host", ""]
    pasan = []
    real = socket.getaddrinfo
    for u in malas:
        try:
            F.comprobar_destino(u)
            pasan.append(u)
        except F.Candado:
            pass
    comprueba(f"candado: rechaza {len(malas)} direcciones de fuera o disfrazadas", not pasan, str(pasan))
    p = puerto_libre()
    buenas = [f"http://localhost:{p}", f"http://127.0.0.1:{p}", f"http://[::1]:{p}", f"http://app.localhost:{p}", f"https://LOCALHOST:{p}/x"]
    comprueba("candado: deja pasar lo de este equipo", all(F.comprobar_destino(u)[3] in ("127.0.0.1", "::1") for u in buenas))
    try:
        F.socket.getaddrinfo = lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 80))]
        try:
            F.comprobar_destino("http://tienda.test")
            ok = False
        except F.Candado:
            ok = True
        comprueba("candado: un .test que apunta a otra maquina se rechaza", ok)
        F.socket.getaddrinfo = lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 80))]
        comprueba("candado: un .test que apunta a este equipo pasa", F.comprobar_destino("http://tienda.test")[3] == "127.0.0.1")
    finally:
        F.socket.getaddrinfo = real
    r = subprocess.run([sys.executable, str(Path(F.__file__)), "https://example.com"], capture_output=True, text=True, encoding="utf-8")
    comprueba("candado: por linea de comandos sale con 2 y lo explica", r.returncode == 2 and "autorizacion por escrito" in r.stdout, r.stdout + r.stderr[-200:])
    ayuda = subprocess.run([sys.executable, str(Path(F.__file__)), "--help"], capture_output=True, text=True, encoding="utf-8").stdout
    comprueba("candado: no hay opcion para saltarselo", not any(x in ayuda.lower() for x in ("forzar", "force", "permitir", "allow", "externo")))


def redirecciones() -> None:
    """Una app que manda a otro puerto (otro sitio): ese otro sitio no recibe NI UNA peticion."""
    golpes = []

    class Otro(http.server.BaseHTTPRequestHandler):
        server_version, sys_version = "trampa", ""

        def do_GET(self):
            golpes.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *a):
            pass

    otro = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Otro)

    class SinFin(Otro):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            try:
                while True:
                    self.wfile.write(b"x")
                    self.wfile.flush()
                    time.sleep(0.05)
            except OSError:
                pass

    class Manda(Otro):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{otro.server_port}/robado")
            self.end_headers()

        do_HEAD = do_OPTIONS = do_TRACE = do_GET

    manda = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manda)
    sinfin = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SinFin)
    sinfin.daemon_threads = True
    for s in (otro, manda, sinfin):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        m = F.mirar(f"http://127.0.0.1:{manda.server_port}")
        comprueba("redireccion a otro sitio: no se sigue y se apunta", not golpes and m.c.fuera == [f"127.0.0.1:{otro.server_port}"], f"{golpes} {m.c.fuera}")
        comprueba("una app que redirige siempre no da falsas alarmas", not m.hallazgos, str([h["que"] for h in m.hallazgos]))
        c, t0 = F.Cliente(f"http://127.0.0.1:{sinfin.server_port}"), time.monotonic()
        r = c.pedir("GET", "/")
        comprueba("una respuesta que no termina nunca no lo cuelga", r is not None and time.monotonic() - t0 < F.ESPERA + 3)
    finally:
        for s in (otro, manda, sinfin):
            s.shutdown()
            s.server_close()


def analisis(app: App) -> dict:
    return PR.analizar(R.leer_proyecto(app.dir), app.dir)


def main() -> int:
    candado()
    node = shutil.which("node")
    if not node:
        comprueba("node esta instalado (hace falta para las apps trampa)", False)
        return 1
    comprueba("prudencia: por defecto hay pausa entre peticiones y un tope", F.PAUSA >= 0.1 and F.TOPE <= 100)
    F.PAUSA = 0.01  # aqui el servidor es la trampa
    base = Path(tempfile.mkdtemp(prefix="nova_fuera_"))
    apps = []
    try:
        for nombre, codigo in (("mala", MALA), ("limpia", LIMPIA), ("una_pagina", UNA_PAGINA)):
            apps.append(App(base, nombre, codigo, node))
        mala, limpia, una = apps
        with ThreadPoolExecutor(4) as ex:  # cada mirada lleva su propia pausa: a la vez no se estorban
            fr = ex.submit(redirecciones)
            m, l, u = ex.map(lambda a: F.mirar(a.url, analisis(a)), apps)
            fr.result()
        tiene = {(h["que"], h["sev"]) for h in m.hallazgos}
        sembrados = {"la carpeta .git": "CRITICA", "el archivo .env (": "CRITICA", "Faltan cabeceras": "MEDIA", "que programa y version": "BAJA", "cookie de sesion 'session_id'": "MEDIA",
                     "Cualquier otra web": "ALTA", "error interno de Node": "MEDIA", "robots.txt senala": "BAJA", "mapa de codigo": "MEDIA", "Sin cuenta se ve un panel": "ALTA",
                     "robots.txt queria esconder": "ALTA", "parece pedir permiso en /api/pedidos": "ALTA"}
        for trozo, sev in sembrados.items():
            comprueba(f"app con fallos: {trozo} ({sev})", any(trozo in q and s == sev for q, s in tiene), str(sorted(tiene)))
        comprueba("app con fallos: no saca nada que no se haya sembrado", len(m.hallazgos) == len(sembrados), str(sorted(tiene)))
        texto = F.informe_md(m) + str(m.hallazgos)
        comprueba("nunca sale el contenido de un archivo expuesto ni el valor de una cookie", SECRETO not in texto and "refs/heads" not in texto and "=abc" not in texto)
        fac = next(f for f in F_filas(m) if f["ruta"] == "/facturas/:id")
        comprueba("cruce: la factura sin sesion queda confirmada desde fuera", fac["sev"] == "ALTA" and "-> 200" in fac.get("fuera", ""), str(fac))
        comprueba("prudencia: no pasa del tope de peticiones", 0 < m.c.hechas <= F.TOPE, str(m.c.hechas))
        for nombre, x in (("app limpia", l), ("app de una sola pagina", u)):
            comprueba(f"{nombre}: 0 falsas alarmas", not x.hallazgos, str([(h["que"], h["prueba"]) for h in x.hallazgos]))
        comprueba("app limpia: lo cerrado en el codigo esta cerrado desde fuera", any(c["ruta"] == "/facturas/:id" and c["cuadra"] == "si" and "401" in c["fuera"] for c in l.cruce), str(l.cruce))
        comprueba("app limpia: el informe no dice 'segura' y cuenta lo NO PROBADO", "no quiere decir que la app sea segura" in F.informe_md(l) and "TLS" in F.informe_md(l))
        guardado, F.TOPE = F.TOPE, 12
        try:
            corto = F.mirar(limpia.url)
        finally:
            F.TOPE = guardado
        comprueba("al llegar al tope para y lo dice como NO PROBADO", corto.c.hechas == 12 and any("tope" in x for x in corto.no_probado), str(corto.no_probado))
        n = sum(1 for t in sembrados if any(t in q for q, _ in tiene))
        print(f"MEDIDA: {n}/{len(sembrados)} fallos sembrados encontrados · {len(l.hallazgos) + len(u.hallazgos)} falsas alarmas en las dos apps limpias")
    finally:
        logs = [a.cerrar() for a in apps]
        shutil.rmtree(base, ignore_errors=True)
    comprueba("prudencia: no llama a una ruta que hace cosas (/borrar-todo) ni pide el contenido del .env", "PELIGRO" not in "".join(logs))
    r = subprocess.run([sys.executable, str(Path(F.__file__)), limpia.url], capture_output=True, text=True, encoding="utf-8")
    comprueba("app apagada: codigo 3 y dice que no se ha revisado nada", r.returncode == 3 and "NO se ha revisado nada" in r.stdout, r.stdout)
    print(f"{TOTAL - FALLOS}/{TOTAL} comprobaciones bien")
    return 1 if FALLOS else 0


def F_filas(m) -> list[dict]:
    return m.analisis["filas"]


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
