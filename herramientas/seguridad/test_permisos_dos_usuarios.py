r"""
TEST de permisos_dos_usuarios.py (24/12/2026). Una app de mentira en 127.0.0.1, dentro de este proceso, con rutas que fallan y su pareja
que no falla. Ademas de cazar huecos se comprueba lo contrario: que una sesion rota, un 500 o un token caducado NUNCA salen como DENEGADO.
Usuarios y claves falsos. Uso: <PYTHON> test_permisos_dos_usuarios.py
"""

from __future__ import annotations

import contextlib
import copy
import http.server
import io
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mirar_fuera as MF  # noqa: E402
import nova_seguridad as NS  # noqa: E402
import permisos_dos_usuarios as P  # noqa: E402

MF.PAUSA = 0
TOTAL = FALLOS = 0
CLAVE = "clave" + "DeMentira" + "42"
FICHA = {"ana": "tok-" + "ana-falso", "bruno": "tok-" + "bruno-falso"}
MARCA = "FACTURA-DE-ANA"


def comprueba(nombre: str, cond: bool, detalle="") -> None:
    global TOTAL, FALLOS
    TOTAL += 1
    FALLOS += not cond
    print(("OK  " if cond else "MAL ") + nombre + ("" if cond or not detalle else f" -> {detalle}"))


class App(http.server.BaseHTTPRequestHandler):
    notas: dict = {}
    vistas: list = []
    veces: dict = {}
    apagada = False

    def log_message(self, *a):
        pass

    def quien(self):
        t = self.headers.get("Authorization", "") + ";" + self.headers.get("Cookie", "")
        return next((n for n, f in FICHA.items() if f in t), None)

    def di(self, n, cuerpo="", tipo="application/json", **cab):
        b = (cuerpo if isinstance(cuerpo, str) else json.dumps(cuerpo)).encode()
        self.send_response(n)
        for k, v in {"Content-Type": tipo, "Content-Length": str(len(b)), **{k.replace("_", "-"): v for k, v in cab.items()}}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        q, r = self.quien(), self.path
        App.vistas.append(("GET", r, q))
        App.veces[(r, q)] = App.veces.get((r, q), 0) + 1
        dato, entrar = {"id": 1, "texto": MARCA, "total": 20, "correo": "x"}, "<form><input name='_token' value='a&amp;b1'><input type='password'></form>"
        if r == "/":
            return self.di(200, "<h1>Hola</h1>", "text/html")
        if r == "/login":
            return self.di(200, entrar, "text/html", Set_Cookie="previa=1; Path=/")
        if r == "/api/yo":
            return self.di(200, {"correo": f"{q}@lab.invalid"}) if q else self.di(401, {})
        if r == "/publica":
            return self.di(200, dato)
        if r.startswith("/notas/"):
            t = App.notas.get(r)
            return self.di(200, {"texto": t, "de": "ana"}) if q == "ana" and t else self.di(404, {})
        if q is None:
            if r == "/mal/abierta":
                return self.di(200, dato)
            if r == "/bien/login200":
                return self.di(200, entrar, "text/html")
            return self.di(302, "", Location="/login") if r == "/bien/redirige" else self.di(401, {"error": "no"})
        if q == "ana":
            if r == "/raro/caduca" and App.veces[(r, q)] > 1:
                return self.di(500, "")
            return self.di(200, dato)
        otros = {"/mal/idor": (200, dato), "/mal/abierta": (200, dato), "/mal/403charlatan": (403, {"error": f"no puedes ver {MARCA}"}),
                 "/mal/html": (200, "<p>FACTURA&#45;DE&#45;ANA</p>"), "/mal/unicode": (200, '{"texto": "FACTURA\\u002dDE-ANA"}'),
                 "/bien/lista": (200, [{"id": 2, "texto": "la de bruno"}]), "/raro/aviso200": (200, {"error": "no es tuya"}),
                 "/raro/500": (500, ""), "/raro/sinlista": (200, [{"id": 2}]), "/bien/login200": (403, {})}
        if r == "/raro/unavez":
            return self.di(200, dato) if App.veces[(r, q)] == 1 else self.di(403, {})
        n, c = otros.get(r, (403, {"error": "no"}))
        return self.di(n, c, "text/html" if isinstance(c, str) and c.startswith("<") else "application/json")

    def escribe(self):
        q, r = self.quien(), self.path
        App.vistas.append((self.command, r, q))
        cuerpo = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
        if r == "/api/login":
            d = json.loads(cuerpo)
            n = d["email"].split("@")[0]
            return self.di(200, {"data": {"token": FICHA[n]}}) if d["password"] == CLAVE else self.di(401, {})
        if r == "/login":
            d = {k: v[0] for k, v in parse_qs(cuerpo).items()}
            if d.get("_token") != "a&b1" or "previa=1" not in self.headers.get("Cookie", ""):
                return self.di(419, "Page Expired")
            return self.di(302, "", Location="/", Set_Cookie=f"sesion={FICHA[d['email'].split('@')[0]]}; HttpOnly") if d["password"] == CLAVE else self.di(422, "")
        if r == "/notas/mal":
            App.notas[r] = "cambiado"
            return self.di(200, {})
        if r == "/notas/callada":  # cambia el dato pero contesta que no
            if q:
                App.notas[r] = "cambiado"
            return self.di(403, {})
        if r == "/notas/borra":
            App.notas.pop(r, None) if q else None
            return self.di(204 if q else 401)
        if r == "/notas/csrf":
            return self.di(419, "Page Expired")
        if r == "/notas/ok200":
            return self.di(200, {"ok": True})
        return self.di(403 if q else 401, {})

    do_POST = do_PUT = do_DELETE = do_PATCH = escribe


def receta(url: str, pruebas: list, **bruno) -> dict:
    def u(n):
        return {"cabeceras": {"Authorization": f"Bearer {FICHA[n]}"}, "comprobacion": {"ruta": "/api/yo", "marca": f"{n}@lab.invalid"}}
    return {"url": url, "usuarios": {"ana": u("ana"), "bruno": {**u("bruno"), **bruno}}, "pruebas": pruebas}


def lee(ruta: str, **k) -> dict:
    return {"dueno": "ana", "ruta": ruta, "marca": MARCA, **k}


def nota(que: str, met: str = "PUT", **k) -> dict:
    App.notas[f"/notas/{que}"] = "NOTA-DE-ANA"
    return {"dueno": "ana", "met": met, "ruta": f"/notas/{que}", "leer": f"/notas/{que}", "marca": "NOTA-DE-ANA", "datos": {"texto": "x"}, "creado_para_la_prueba": True, **k}


def rechaza(r) -> bool:
    try:
        P.validar(r)
    except P.Receta:
        return True
    return False


def callado(fn, *a):
    s = io.StringIO()
    with contextlib.redirect_stdout(s):
        return fn(*a), s.getvalue()


def main() -> int:
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), App)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"

    def corre(pruebas, escrituras=False, analisis=None, **b):
        App.veces, App.vistas = {}, []
        return P.probar(receta(url, pruebas, **b), escrituras, analisis)

    def de(p, ruta, v):
        return next(f["resultado"] for f in p.filas if f["ruta"] == ruta and f["visitante"] == v)

    # ---- lecturas: lo que falla y su pareja que no
    malas = ["/mal/idor", "/mal/abierta", "/mal/403charlatan", "/mal/html", "/mal/unicode"]
    p = corre([lee(r) for r in malas])
    for r in malas:
        comprueba(f"HUECO como otro usuario: {r}", de(p, r, "bruno") == P.HUECO, p.filas)
    comprueba("HUECO sin sesion en la abierta y DENEGADO en la que pide entrar", de(p, "/mal/abierta", P.ANONIMO) == P.HUECO and de(p, "/mal/idor", P.ANONIMO) == P.DENEGADO)
    comprueba("con huecos: codigo 1, estado HALLAZGOS y candidatos ALTA", p.codigo == 1 and p.estado == "HALLAZGOS" and {h["sev"] for h in p.hallazgos} == {"ALTA"})
    buenas = [lee("/bien/simple"), lee("/bien/redirige"), lee("/bien/login200"), lee("/bien/lista", lista=True)]
    p = corre(buenas)
    comprueba("app bien hecha: todo DENEGADO, codigo 0, OK", p.codigo == 0 and p.estado == "OK" and p.cuenta(P.DENEGADO) == 8, p.filas)
    p = corre([lee("/publica", publico=True)])
    comprueba("declarado publico: PUBLICO y no HUECO", p.cuenta(P.PUBLICO) == 2 and p.codigo == 0, p.filas)
    comprueba("sin declararlo, lo que se ve sin sesion es HUECO", corre([lee("/publica")]).cuenta(P.HUECO) == 2)

    # ---- vacio no es limpio
    raras = ["/raro/aviso200", "/raro/500", "/raro/sinlista", "/raro/unavez", "/raro/caduca"]
    p = corre([lee(r) for r in raras])
    for r in raras:
        comprueba(f"NO CONCLUYENTE, nunca DENEGADO: {r}", de(p, r, "bruno") == P.NC, p.filas)
    comprueba("sin concluir: codigo 3 y PARCIAL, nunca OK", p.codigo == 3 and p.estado.startswith("PARCIAL") and "INCOMPLETO" in P.informe_md(p))
    p = corre([lee("/bien/simple"), lee("/mal/idor")], cabeceras={"Authorization": "Bearer caducado"})
    comprueba("sesion de bruno rota: NO CONCLUYENTE en todo lo suyo", {f["resultado"] for f in p.filas if f["visitante"] == "bruno"} == {P.NC} and p.codigo == 3, p.filas)
    p = corre([lee("/bien/simple")], cabeceras={"Authorization": f"Bearer {FICHA['ana']}"})
    comprueba("bruno con la sesion de ana: se nota y no cuenta", de(p, "/bien/simple", "bruno") == P.NC, p.filas)
    p = corre([lee("/bien/simple", marca="TEXTO-QUE-NO-SALE")])
    comprueba("marca que el dueno no ve: NO CONCLUYENTE", p.cuenta(P.NC) == 2, p.filas)
    p = corre([lee("/mal/idor", marca="correo")])
    comprueba("marca que el otro tambien tiene en lo suyo: NO CONCLUYENTE", de(p, "/mal/idor", "bruno") == P.NC, p.filas)
    r = receta(url, [lee("/publica", marca="Hola")])
    comprueba("marca que no sale en el dato: no inventa huecos", P.probar(r).cuenta(P.HUECO) == 0)

    # ---- escrituras
    p = corre([nota("mal")])
    comprueba("escrituras sin --escrituras: no se lanza ninguna", p.cuenta(P.NC) == 2 and all(m == "GET" for m, _, _ in App.vistas), App.vistas)
    p = corre([nota("mal", creado_para_la_prueba=False)], True)
    comprueba("ni con --escrituras si el dato no se creo para la prueba", p.cuenta(P.NC) == 2 and all(m == "GET" for m, _, _ in App.vistas))
    p = corre([nota("mal")], True)
    comprueba("escritura sin sesion que cambia el dato: HUECO y CRITICA", de(p, "/notas/mal", P.ANONIMO) == P.HUECO and p.hallazgos[0]["sev"] == "CRITICA", p.filas)
    p = corre([nota("callada"), nota("borra", "DELETE")], True)
    comprueba("contesta 403 pero lo cambia: HUECO", de(p, "/notas/callada", "bruno") == P.HUECO, p.filas)
    comprueba("otro usuario lo borra: HUECO; sin sesion: DENEGADO", de(p, "/notas/borra", "bruno") == P.HUECO and de(p, "/notas/borra", P.ANONIMO) == P.DENEGADO, p.filas)
    p = corre([nota("bien"), nota("csrf"), nota("ok200")], True)
    comprueba("escritura negada y dato igual: DENEGADO", de(p, "/notas/bien", "bruno") == P.DENEGADO and de(p, "/notas/bien", P.ANONIMO) == P.DENEGADO, p.filas)
    comprueba("419 por el token y 200 sin cambio: NO CONCLUYENTE", de(p, "/notas/csrf", "bruno") == de(p, "/notas/ok200", "bruno") == P.NC, p.filas)
    comprueba("el dueno nunca escribe", not any(m != "GET" and q == "ana" for m, _, q in App.vistas))

    # ---- entrar de verdad
    os.environ["CLAVE"] = CLAVE
    casa = {"ruta": "/api/yo", "marca": "bruno@lab.invalid"}
    datos = {"email": "bruno@lab.invalid", "password": "env:CLAVE"}
    for nombre, lg in (("json con token", {"ruta": "/api/login", "datos": datos, "token": "data.token"}), ("formulario con csrf y cookie", {"ruta": "/login", "datos": datos, "tipo": "form", "csrf": "_token"})):
        p = corre([lee("/mal/idor")], cabeceras=None, login=lg, comprobacion=casa)
        comprueba(f"entra por {nombre}", de(p, "/mal/idor", "bruno") == P.HUECO, p.filas)
        t = P.informe_md(p) + json.dumps(p.filas)
        comprueba(f"  y el informe no lleva claves ni tokens ({nombre})", CLAVE not in t and FICHA["bruno"] not in t)
    p = corre([lee("/mal/idor")], cabeceras=None, login={"ruta": "/api/login", "datos": {**datos, "password": "otra"}, "token": "data.token"}, comprobacion=casa)
    comprueba("clave mala: NO CONCLUYENTE", de(p, "/mal/idor", "bruno") == P.NC, p.filas)

    # ---- receta y candado
    buena = receta(url, [lee("/bien/simple")])
    comprueba("receta buena: pasa", not rechaza(buena))
    for nombre, cambio in (("un solo usuario", lambda r: r["usuarios"].pop("bruno")), ("sin comprobacion", lambda r: r["usuarios"]["bruno"].pop("comprobacion")),
                           ("misma marca en los dos", lambda r: r["usuarios"]["bruno"]["comprobacion"].update(marca="ana@lab.invalid")), ("sin marca", lambda r: r["pruebas"][0].pop("marca")),
                           ("marca dentro de la ruta", lambda r: r["pruebas"][0].update(ruta=f"/x/{MARCA}")), ("ruta que sale a otro sitio", lambda r: r["pruebas"][0].update(ruta="//otra.test/x")),
                           ("sin pruebas", lambda r: r.update(pruebas=[])), ("variable de entorno que no existe", lambda r: r["pruebas"][0].update(marca="env:NO_EXISTE_XYZ")),
                           ("escritura sin 'leer'", lambda r: r["pruebas"][0].update(met="PUT"))):
        r = copy.deepcopy(buena)
        cambio(r)
        comprueba(f"receta rechazada: {nombre}", rechaza(r))
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)

        def cli(r, *mas):
            (t / "r.json").write_text(json.dumps(r), encoding="utf-8")
            return callado(P.main, [str(t / "r.json"), *mas])
        cod, out = cli({**buena, "url": "https://ejemplo.com"})
        comprueba("CANDADO: un sitio real se rechaza con codigo 2", cod == 2 and "RECHAZADO" in out, out)
        comprueba("linea de ordenes: codigo 0 con la app bien", cli(buena)[0] == 0)
        # ---- plantilla, cobertura y auditoria
        pr = t / "proy"
        pr.mkdir()
        (pr / "app.js").write_text("const app=require('express')();\napp.get('/mal/:id',(req,res)=>res.json(f[req.params.id]));\napp.get('/clientes/:id',(req,res)=>res.json(c[req.params.id]));\napp.listen(3000);", encoding="utf-8")
        an = P._analizar(str(pr))
        pl = P.plantilla(an)
        comprueba("plantilla: una prueba por ruta con id, y sin rellenar no vale", {x["ruta"] for x in pl["pruebas"]} == {"/mal/:id", "/clientes/:id"} and rechaza(pl), pl["pruebas"])
        p = corre([lee("/mal/idor")], analisis=an)
        comprueba("dice la ruta con id que falta en la receta y no la que esta", any("/clientes/:id" in x for x in p.no_probado) and not any("/mal/:id" in x for x in p.no_probado), p.no_probado)
        est, nr = {}, []
        NS._permisos_en_vivo(None, False, an, 3, t, est, nr)
        comprueba("auditoria nivel 3 sin receta: SIN REVISAR y lo recuerda", est["permisos_dos_usuarios"].startswith("SIN REVISAR") and nr)
        est = {}
        NS._permisos_en_vivo(None, False, an, 2, t, est, [])
        comprueba("auditoria nivel 2: no se pide", not est)
        (t / "r.json").write_text(json.dumps(receta(url, [lee("/mal/idor")])), encoding="utf-8")
        h = NS._permisos_en_vivo(str(t / "r.json"), False, an, 3, t, est, [])
        comprueba("auditoria con receta: HALLAZGOS, candidato y PERMISOS.md", est["permisos_dos_usuarios"] == "HALLAZGOS" and len(h) == 1 and "HUECO" in (t / "PERMISOS.md").read_text(encoding="utf-8"), est)
        viejo, P.TOPE = P.TOPE, 9
        p = corre([lee("/bien/simple"), lee("/bien/redirige")])
        P.TOPE = viejo
        comprueba("al llegar al tope: lo dice y no sale limpio", p.codigo == 3 and any("tope" in x for x in p.no_probado), p.no_probado)
        srv.shutdown()
        srv.server_close()
        cod, out = cli(buena)
        comprueba("app apagada: codigo 3 y dice que no se ha probado nada", cod == 3 and "NO se ha probado nada" in out, out)
        NS._permisos_en_vivo(str(t / "r.json"), False, an, 3, t, est, [])
        comprueba("app apagada en la auditoria: ERROR", est["permisos_dos_usuarios"].startswith("ERROR"), est)
    print(f"{TOTAL - FALLOS}/{TOTAL} comprobaciones bien")
    return 1 if FALLOS else 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
