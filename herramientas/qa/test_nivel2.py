"""14/12 (QA fase 2): pruebas de nivel2.py en carpetas temporales, sin red externa. Ejecutar: python test_nivel2.py

Usa un Python con flet 0.28.x para los flujos Flet (NOVA_QA_FLET_PYTHON o el entorno flet-0.28.3 de Nova);
si no hay, esas pruebas se saltan. El flujo web usa Playwright del Python de Nova (nova_env); si no funciona, se salta.
"""
import contextlib
import http.server
import io
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_n2_"))
os.environ["NOVA_QA_LISTAS"] = str(BASE / "listas")
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida_base")
os.environ["NOVA_QA_PROYECTOS"] = str(BASE / "fichas")
sys.path.insert(0, str(AQUI))
import nivel2  # noqa: E402
import sistema  # noqa: E402

total = ok = saltadas = 0
ORDEN_T = ("OK", "INCOMPLETO", "FALLA")


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {str(extra)[:700]}")


def salta(nombre, motivo):
    global saltadas
    saltadas += 1
    print("SKIP", nombre, "|", motivo)


def python_flet():
    cand = [os.environ.get("NOVA_QA_FLET_PYTHON", "")]
    cand.append(str(sistema.ruta_python(sistema.entornos_dir() / "flet-0.28.3")))
    return next((c for c in cand if c and os.path.isfile(c)), None)


PY_FLET = python_flet()
os.environ["NOVA_QA_PYTHON"] = PY_FLET or sys.executable
os.environ["QA_T_CLAVE"] = "ok-clave"

(BASE / "listas").mkdir()
(BASE / "listas" / "lista_t.md").write_text("""# Lista: lista_t (TST)
| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| TST-01 | 1 | Algo de nivel 1 | auto: qa.py nivel1 | salida |
| TST-02 | 2 | Flujo completo por rol | auto: qa.py nivel2 | salida |
| TST-03 | 2 | Pasa el nivel 1 vigente | auto: qa.py nivel1 | salida |
| TST-04 | 2 | Tests del servicio | auto: pytest | salida |
| TST-05 | 2 | Mirar la pantalla a mano | manual: mirar captura | captura |
| TST-06 | 3 | Algo de nivel 3 | manual: probar a mano | captura |
""", encoding="utf-8")


def proyecto(nombre, qa, archivos=None):
    r = BASE / nombre
    (r / ".git").mkdir(parents=True)
    for rel, txt in (archivos or {}).items():
        f = r / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt, encoding="utf-8")
    if qa is not None:
        (r / "qa.json").write_text(json.dumps(qa), encoding="utf-8")
    return r


def correr(r, parte=None, sin_flujos=False):
    """Ejecuta nivel2 con la carpeta de salida propia del proyecto. (resultado dict, carpeta de salida)."""
    sal = BASE / "salida" / r.name
    os.environ["NOVA_QA_SALIDA"] = str(sal)
    return nivel2.nivel2(r, parte, sin_flujos), sal


def cli(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = nivel2.main(argv)
    return rc, buf.getvalue()


def errores(res, parte):
    return [e["mensaje"] for e in res["partes"][parte]["errores"]]


def avisos(res, parte):
    return [e["mensaje"] for e in res["partes"][parte]["avisos"]]


PARTE_FRONT = {"nombre": "front", "tipo": "capa", "carpetas": ["front"]}
SPEC = {
    "openapi": "3.0.0", "info": {"title": "t", "version": "1"},
    "paths": {
        "/api/reservas": {"get": {"responses": {"200": {"content": {"application/json": {"schema": {
            "type": "array", "items": {"$ref": "#/components/schemas/Reserva"}}}}}}},
            "post": {"responses": {"201": {"description": "ok"}}}},
        "/api/reservas/{reserva_id}": {"get": {"responses": {"200": {"content": {"application/json": {"schema": {
            "$ref": "#/components/schemas/Reserva"}}}}}}},
    },
    "components": {"schemas": {
        "Base": {"type": "object", "properties": {"id": {"type": "integer"}}},
        "Reserva": {"allOf": [{"$ref": "#/components/schemas/Base"}, {"type": "object", "properties": {"fecha": {"type": "string"}}}]}}},
}

# ---------------------------------------------------------------------------------------- config invalida
r = proyecto("sin_qa", None, {"a.py": "x = 1\n"})
rc, out = cli(["--proyecto", str(r)])
check("sin qa.json -> 3", rc == 3 and out.startswith("QA NIVEL 2: CONFIG INVALIDA"), out)
r = proyecto("sin_partes", {"nombre": "x"})
rc, out = cli(["--proyecto", str(r)])
check("sin partes -> 3", rc == 3 and "partes" in out, out)
r = proyecto("parte_mala", {"partes": [PARTE_FRONT]}, {"front/a.py": "x = 1\n"})
rc, out = cli(["--proyecto", str(r), "--parte", "nope"])
check("parte inexistente -> 3", rc == 3 and "nope" in out, out)
r = proyecto("secreto", {"partes": [PARTE_FRONT], "flujos": [{"nombre": "f", "rol": "a", "tipo": "web", "url": "/",
             "pasos": [{"rellenar": "Clave", "valor": "abc123"}]}]})
rc, out = cli(["--proyecto", str(r)])
check("secreto en `valor` de un campo contrasena -> 3 y sin imprimir el valor", rc == 3 and "valor_env" in out and "abc123" not in out, out)
r = proyecto("env_valor", {"partes": [PARTE_FRONT], "flujos": [{"nombre": "f", "rol": "a", "tipo": "web", "url": "/",
             "pasos": [{"rellenar": "Correo", "valor_env": "mi clave real"}]}]})
rc, out = cli(["--proyecto", str(r)])
check("valor_env que no es un nombre de variable -> 3", rc == 3, out)
r = proyecto("tipo_malo", {"partes": [{"nombre": "x", "tipo": "otra", "carpetas": ["/abs"]}]})
rc, out = cli(["--proyecto", str(r)])
check("tipo y carpeta absoluta invalidos -> 3", rc == 3 and "tipo" in out and "carpetas" in out, out)
r = proyecto("flujo_desconocido", {"partes": [{**PARTE_FRONT, "flujos": ["no_esta"]}]})
check("parte que cita un flujo no definido -> 3", cli(["--proyecto", str(r)])[0] == 3)

# ---------------------------------------------------------------------------------------- llamadas contra contrato
LLAMADAS_PY = '''import requests

BASE = "http://127.0.0.1:8000"


def lista():
    return requests.get(f"{BASE}/api/reservas")


def una(rid):
    return requests.get(f"{BASE}/api/reservas/{rid}")


def nueva(d):
    return requests.post(BASE + "/api/reservas", json=d)


def mala():
    return requests.get("http://127.0.0.1:8000/api/no_existe")


def dinamica(url):
    return requests.get(url)


def dic(d):
    return d.get("clave")
'''
(BASE / "contratos").mkdir()
(BASE / "contratos" / "openapi.json").write_text(json.dumps(SPEC), encoding="utf-8")
r = proyecto("llamadas", {"partes": [PARTE_FRONT], "contrato": {"openapi": str(BASE / "contratos" / "openapi.json")}},
             {"front/cliente.py": LLAMADAS_PY})
res, sal = correr(r)
e = errores(res, "front")
check("llamada a ruta inexistente: FALLA con archivo:linea", res["resultado"] == "FALLA" and any(
    "front/cliente.py:19" in x and "/api/no_existe" in x for x in e), e)
check("solo la ruta inexistente falla (las que existen pasan, el f-string {rid} casa con {reserva_id})", len(e) == 1, e)
check("ruta no deducible: aviso, no error; dict.get no cuenta", any("front/cliente.py:23" in x and "no se puede deducir" in x for x in avisos(res, "front"))
      and not any("clave" in x for x in avisos(res, "front")), avisos(res, "front"))

r = proyecto("llamadas_ok", {"partes": [PARTE_FRONT], "contrato": {"openapi": str(BASE / "contratos" / "openapi.json")}},
             {"front/cliente.py": LLAMADAS_PY.replace('http://127.0.0.1:8000/api/no_existe', 'http://127.0.0.1:8000/api/reservas?x=1')
              .replace("return requests.get(url)", "return None")})
res, sal = correr(r)
check("todas las llamadas existen: OK", res["resultado"] == "OK" and not errores(res, "front"), (res["resultado"], errores(res, "front")))

JS = '''const a = await fetch(`/api/reservas/${id}`, { method: "POST" });
// fetch("/api/comentada")
const b = await axios.get("/api/falta");
const c = await fetch(urlDinamica);
'''
r = proyecto("llamadas_js", {"partes": [PARTE_FRONT], "contrato": {"openapi": str(BASE / "contratos" / "openapi.json")}},
             {"front/app.js": JS})
res, sal = correr(r)
e = errores(res, "front")
check("JS: fetch POST a ruta sin POST y axios a ruta inexistente fallan con linea; comentario ignorado",
      any("front/app.js:1:" in x and "POST /api/reservas/{p}" in x for x in e) and any("front/app.js:3:" in x and "GET /api/falta" in x for x in e)
      and not any("comentada" in x for x in e), e)
check("JS: fetch(variable) -> aviso", any("front/app.js:4" in x for x in avisos(res, "front")), avisos(res, "front"))

# campos del esquema ($ref, allOf, array de objetos)
base_qa = {"partes": [PARTE_FRONT], "contrato": {"openapi": str(BASE / "contratos" / "openapi.json")}}
r = proyecto("campos_ok", {**base_qa, "llamadas": [{"metodo": "GET", "ruta": "/api/reservas", "campos": ["id", "fecha"], "parte": "front"}]},
             {"front/x.py": "x = 1\n"})
res, sal = correr(r)
check("campos que existen en el esquema (array -> $ref -> allOf): OK", res["resultado"] == "OK", (res["resultado"], errores(res, "front")))
r = proyecto("campos_mal", {**base_qa, "llamadas": [{"metodo": "GET", "ruta": "/api/reservas", "campos": ["id", "precio"], "parte": "front"}]},
             {"front/x.py": "x = 1\n"})
res, sal = correr(r)
check("campo que falta en el esquema: FALLA", res["resultado"] == "FALLA" and any("precio" in x and "esquema" in x for x in errores(res, "front")), errores(res, "front"))
r = proyecto("campos_ruta_mala", {**base_qa, "llamadas": [{"metodo": "GET", "ruta": "/api/otra", "campos": ["id"], "parte": "front"}]},
             {"front/x.py": "x = 1\n"})
res, sal = correr(r)
check("llamada declarada a ruta inexistente: FALLA citando qa.json", any("qa.json" in x or "llamadas[0]" in x for x in errores(res, "front")), errores(res, "front"))

# ---------------------------------------------------------------------------------------- backend de prueba que sirve el contrato
SERVIDOR = '''import json, sys, os
from http.server import BaseHTTPRequestHandler, HTTPServer
SPEC = %s
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _j(self, c, d):
        b = json.dumps(d).encode(); self.send_response(c); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/openapi.json": return self._j(200, SPEC)
        if self.path == "/health": return self._j(200, {"ok": True})
        if self.path == "/api/reservas": return self._j(200, [{"id": 1, "fecha": "2026-12-14"}])
        if self.path == "/api/rota": return self._j(500, {"error": "x"})
        return self._j(404, {})
puerto = int(sys.argv[1])
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "puerto.txt"), "w").write(str(puerto))
HTTPServer(("127.0.0.1", puerto), H).serve_forever()
''' % json.dumps(SPEC)
SPEC_RESP_MAL = json.loads(json.dumps(SPEC))
qa_srv = {"partes": [PARTE_FRONT], "contrato": {"openapi_url": "/openapi.json"},
          "backend": {"arranque": ["{python}", "servidor.py", "{puerto}"], "health": "/health"},
          "llamadas": [{"metodo": "GET", "ruta": "/api/reservas", "campos": ["id", "fecha"], "parte": "front"}]}
r = proyecto("servido", qa_srv, {"servidor.py": SERVIDOR, "front/cliente.py": LLAMADAS_PY.replace("http://127.0.0.1:8000/api/no_existe", "http://x/api/reservas")
                                 .replace("return requests.get(url)", "return None")})
res, sal = correr(r)
check("contrato servido por el backend en /openapi.json: OK y respuesta real comprobada",
      res["resultado"] == "OK" and any("respuestas reales" in p for p in res["partes"]["front"]["pasos"])
      and "OpenAPI servido" in res["partes"]["front"]["contrato"], (res["resultado"], errores(res, "front"), res["partes"]["front"]["pasos"]))
puerto = int((r / "puerto.txt").read_text())
with socket.socket() as s:
    s.settimeout(1)
    cerrado = s.connect_ex(("127.0.0.1", puerto)) != 0
check("el backend arrancado se apaga al terminar", cerrado)
r = proyecto("servido_mal", {**qa_srv, "llamadas": [{"metodo": "GET", "ruta": "/api/reservas", "campos": ["id", "total"], "parte": "front"}]},
             {"servidor.py": SERVIDOR, "front/x.py": "x = 1\n"})
res, sal = correr(r)
e = errores(res, "front")
check("campo que no esta en el esquema ni en la respuesta real: FALLA (los dos avisos)", any("esquema" in x and "total" in x for x in e)
      and any("respuesta real" in x and "total" in x for x in e), e)
r = proyecto("servido_5xx", {**qa_srv, "llamadas": [{"metodo": "GET", "ruta": "/api/rota", "campos": ["id"], "parte": "front"}],
                             "contrato": {"openapi_url": "/openapi.json"}},
             {"servidor.py": SERVIDOR.replace('"/api/reservas": {"get"', '"/api/reservas": {"get"'), "front/x.py": "x = 1\n"})
# /api/rota no esta en el contrato -> error de ruta; lo importante: el 5xx no se confunde con exito
res, sal = correr(r)
check("llamada a ruta fuera del contrato en backend servido: FALLA", res["resultado"] == "FALLA", res["resultado"])
r = proyecto("sin_arranque", {"partes": [PARTE_FRONT], "contrato": {"openapi_url": "/openapi.json"},
                              "backend": {"arranque": ["{python}", "-c", "import sys; sys.exit(3)"], "health": "/health"},
                              "llamadas": [{"metodo": "GET", "ruta": "/api/reservas", "campos": ["id"], "parte": "front"}]},
             {"front/x.py": "x = 1\n"})
t0 = time.time()
res, sal = correr(r)
check("backend que no arranca: INCOMPLETO (no error) y lo dice en no cubierto", res["resultado"] == "INCOMPLETO" and any(
    "backend" in x or "contrato" in x for x in res["partes"]["front"]["no_cubierto"]), (res["resultado"], res["partes"]["front"]["no_cubierto"]))
be = nivel2.Backend(proyecto("be", {"partes": [PARTE_FRONT]}, {"servidor.py": SERVIDOR}), {"backend": {"arranque": ["{python}", "servidor.py", "{puerto}"], "health": "/health"}},
                    Path(sys.executable))
try:
    arr = be.arrancar()
    cod = be.get("/health")[0] if arr else None
finally:
    be.parar()
check("Backend: arranca, responde y al parar deja de responder", arr and cod == 200 and not be.base)

# endpoints declarados como contrato (sin OpenAPI)
r = proyecto("endpoints", {"partes": [PARTE_FRONT], "backend": {"endpoints": [{"metodo": "GET", "ruta": "/pistas"}, {"metodo": "GET", "ruta": "/usuarios/1"}]}},
             {"front/c.py": 'import requests\nrequests.get("/pistas")\nrequests.get(f"/usuarios/{uid}")\nrequests.delete("/pistas")\n'})
res, sal = correr(r)
e = errores(res, "front")
check("backend.endpoints como contrato: DELETE inexistente falla, el id numerico declarado casa con {uid}", len(e) == 1 and "front/c.py:4" in e[0], e)

# ---------------------------------------------------------------------------------------- capas
IL = """[importlinter]
root_packages =
    ui
    datos

[importlinter:contract:capas]
name = ui -> datos
type = layers
layers =
    ui
    datos
%s"""
arch_capas = {"ui/__init__.py": "", "ui/a.py": "x = 1\n", "datos/__init__.py": "", "datos/x.py": "import ui.a\n", "datos/y.py": "import ui.a\n"}
PARTE_DATOS = {"nombre": "datos", "tipo": "capa", "carpetas": ["datos"]}
r = proyecto("capas_nueva", {"partes": [PARTE_DATOS]}, {**arch_capas, ".importlinter": IL % "ignore_imports =\n    datos.x -> ui.a\n"})
res, sal = correr(r)
e = errores(res, "datos")
check("capas: violacion NUEVA -> FALLA con archivo:linea", res["resultado"] == "FALLA" and any("datos/y.py:1" in x and "NUEVA" in x for x in e), (res["resultado"], e))
check("capas: la deuda conocida de la misma parte va como aviso", any("deuda conocida" in x and "datos.x -> ui.a" in x for x in avisos(res, "datos")), avisos(res, "datos"))
r = proyecto("capas_deuda", {"partes": [PARTE_DATOS]}, {**arch_capas, ".importlinter": IL % "ignore_imports =\n    datos.x -> ui.a\n    datos.y -> ui.a\n"})
res, sal = correr(r)
check("capas: solo deuda conocida -> sin error y con aviso", not errores(res, "datos") and any("deuda conocida" in x for x in avisos(res, "datos")),
      (errores(res, "datos"), avisos(res, "datos")))
r = proyecto("capas_otra_parte", {"partes": [{"nombre": "ui", "tipo": "pantalla", "carpetas": ["ui"], "flujos": []}, PARTE_DATOS]},
             {**arch_capas, ".importlinter": IL % ""})
res, sal = correr(r, "ui", sin_flujos=True)
check("capas: una violacion en datos no se le achaca a la parte ui", not errores(res, "ui"), errores(res, "ui"))
r = proyecto("sin_il", {"partes": [PARTE_DATOS]}, {"datos/x.py": "x = 1\n"})
res, sal = correr(r)
check("sin .importlinter: 'no cubierto' con la orden para generarlo", any("sin .importlinter" in x and "arquitectura.py --existente" in x
                                                                        for x in res["partes"]["datos"]["no_cubierto"]), res["partes"]["datos"]["no_cubierto"])

# ---------------------------------------------------------------------------------------- listas, informe y sello
r = proyecto("listas", {"partes": [{**PARTE_FRONT, "listas": ["lista_t"]}, {"nombre": "otra", "tipo": "capa", "carpetas": ["otra"]}]},
             {"front/a.py": "x = 1\n", "otra/b.py": "y = 2\n"})
res, sal = correr(r, "front")
d = res["partes"]["front"]
filas = {f["id"]: f for f in d["listas"]}
check("listas: solo puntos de nivel 2", set(filas) == {"TST-02", "TST-03", "TST-04", "TST-05"}, list(filas))
check("listas: auto qa.py nivel2 -> OK segun lo ejecutado", filas["TST-02"]["estado"] == "OK", filas["TST-02"])
check("listas: nivel1 sin sello -> PENDIENTE 'pasa qa.py nivel1'", filas["TST-03"]["estado"] == "PENDIENTE" and "pasa qa.py nivel1" in filas["TST-03"]["detalle"], filas["TST-03"])
check("listas: otro auto -> PENDIENTE 'auto no integrado: pytest'", filas["TST-04"]["estado"] == "PENDIENTE" and filas["TST-04"]["detalle"] == "auto no integrado: pytest", filas["TST-04"])
check("listas: manual -> PENDIENTE 'prueba manual'", filas["TST-05"]["estado"] == "PENDIENTE" and filas["TST-05"]["detalle"] == "prueba manual", filas["TST-05"])
check("los PENDIENTE no cambian el resultado y se cuentan", d["resultado"] == "OK" and d["pendientes"] == 3, (d["resultado"], d["pendientes"]))
md = Path(d["informe"]).read_text(encoding="utf-8")
check("informe: tabla con cabecera exacta y acaba en '## No cubierto'", "| id | punto | como | estado | detalle |" in md and "## No cubierto" in md
      and md.rstrip().splitlines()[-1].startswith("-") and md.rindex("## No cubierto") > md.rindex("## Puntos de nivel 2"), md[-300:])
check("informe: nombre INFORME_QA_N2_<parte>_<fecha>.md y .json", Path(d["informe"]).name.startswith("INFORME_QA_N2_front_") and Path(d["informe"]).with_suffix(".json").is_file())
q = nivel2._qa()
sello1 = {"proyecto": str(r), "ts": time.time() + 60, "resultado": "OK", "archivos": {}, "hora": "x"}
(sal / ".qa_sello.json").write_text(json.dumps(sello1), encoding="utf-8")
res, sal = correr(r, "front")
check("listas: nivel1 con sello vigente para los archivos de la parte -> OK", {f["id"]: f for f in res["partes"]["front"]["listas"]}["TST-03"]["estado"] == "OK")
# sello por parte, fusionado
s = json.loads((sal / ".qa_sello_n2.json").read_text(encoding="utf-8"))
check("sello: formato por parte con resultado, hora, ts, archivos, pendientes e informe",
      set(s["partes"]["front"]) >= {"resultado", "hora", "ts", "archivos", "pendientes", "informe"} and "front/a.py" in s["partes"]["front"]["archivos"]
      and len(s["partes"]["front"]["archivos"]["front/a.py"]) == 40, s)
ts_front = s["partes"]["front"]["ts"]
res2, sal = correr(r, "otra")
s2 = json.loads((sal / ".qa_sello_n2.json").read_text(encoding="utf-8"))
check("sello: ejecutar otra parte la anade sin pisar la primera", set(s2["partes"]) == {"front", "otra"} and s2["partes"]["front"]["ts"] == ts_front, list(s2["partes"]))
check("sello: ruta_sello_n2 apunta a la carpeta de QA", nivel2.ruta_sello_n2(r) == sal / ".qa_sello_n2.json")

# ---------------------------------------------------------------------------------------- API del hook
r = proyecto("hook", {"partes": [PARTE_FRONT, {"nombre": "otra", "tipo": "capa", "carpetas": ["otra", "front/sub"]}]},
             {"front/a.py": "x = 1\n", "front/sub/c.py": "z = 3\n", "otra/b.py": "y = 2\n", "fuera/z.py": "w = 0\n"})
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida" / "hook")
fa, fc, fb, fz = (str(r / x) for x in ("front/a.py", "front/sub/c.py", "otra/b.py", "fuera/z.py"))
check("leer_partes: normalizadas", [p["nombre"] for p in nivel2.leer_partes(r)] == ["front", "otra"] and nivel2.leer_partes(r)[0]["carpetas"] == ["front"])
check("leer_partes: [] sin qa.json", nivel2.leer_partes(BASE / "sin_qa") == [] and nivel2.leer_partes(BASE / "sin_partes") == [])
pa = nivel2.partes_de_archivos(r, [fa, fc, fb, fz])
check("partes_de_archivos: un archivo en varias partes cuenta en todas; fuera de toda parte no aparece",
      pa == {"front": [fa, fc], "otra": [fc, fb]} and fz not in sum(pa.values(), []), pa)
check("partes_sin_sello: sin archivos -> []", nivel2.partes_sin_sello(r, []) == [])
sin = nivel2.partes_sin_sello(r, [fa, fb, fz])
check("partes_sin_sello: sin sello -> las dos partes tocadas, en orden", [p for p, _ in sin] == ["front", "otra"] and all("sin sello" in m for _, m in sin), sin)
check("partes_sin_sello: archivo fuera de toda parte no pide nada", nivel2.partes_sin_sello(r, [fz]) == [])
correr(r)
check("partes_sin_sello: con sello OK reciente -> []", nivel2.partes_sin_sello(r, [fa, fb, fc]) == [], nivel2.partes_sin_sello(r, [fa, fb, fc]))
time.sleep(0.05)
Path(fa).write_text("x = 99\n", encoding="utf-8")
os.utime(fa, (time.time() + 5, time.time() + 5))
sin = nivel2.partes_sin_sello(r, [fa, fb])
check("partes_sin_sello: archivo cambiado -> solo su parte, con motivo", [p for p, _ in sin] == ["front"] and "a.py" in sin[0][1], sin)
Path(fa).write_text("x = 1\n", encoding="utf-8")
check("partes_sin_sello: mismo contenido (sha1 igual) aunque mtime nuevo -> cubierto", nivel2.partes_sin_sello(r, [fa]) == [])
s = json.loads(nivel2.ruta_sello_n2(r).read_text(encoding="utf-8"))
s["partes"]["otra"]["ts"] = 1.0
s["partes"]["otra"]["archivos"] = {}
nivel2.ruta_sello_n2(r).write_text(json.dumps(s), encoding="utf-8")
check("partes_sin_sello: sello viejo (mtime posterior y sin hash) -> pide la parte", [p for p, _ in nivel2.partes_sin_sello(r, [fb])] == ["otra"])
os.remove(fb)
check("partes_sin_sello: archivo borrado no cuenta", nivel2.partes_sin_sello(r, [fb]) == [])
s["partes"]["front"]["resultado"] = "FALLA"
nivel2.ruta_sello_n2(r).write_text(json.dumps(s), encoding="utf-8")
check("partes_sin_sello: sello de la parte en FALLA no cubre", [m for _, m in nivel2.partes_sin_sello(r, [fa])] == ["el ultimo QA nivel 2 dio FALLA"], nivel2.partes_sin_sello(r, [fa]))
r_sp = proyecto("hook_sin_partes", {"nombre": "x"}, {"src/a.py": "x = 1\n", "README.md": "hola"})
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida" / "hook_sin_partes")
check("partes_sin_sello: codigo sin partes declaradas -> '(sin partes)'", nivel2.partes_sin_sello(r_sp, [str(r_sp / "src/a.py")]) ==
      [("(sin partes)", "qa.json no declara partes de nivel 2")], nivel2.partes_sin_sello(r_sp, [str(r_sp / "src/a.py")]))
check("partes_sin_sello: sin partes y solo un .md -> []", nivel2.partes_sin_sello(r_sp, [str(r_sp / "README.md")]) == [])
check("la API del hook no lanza subprocesos (no hay Popen en esas funciones)", all(
    "subprocess" not in nivel2.__dict__[f].__code__.co_names for f in ("leer_partes", "partes_de_archivos", "partes_sin_sello", "ruta_sello_n2")))

# ---------------------------------------------------------------------------------------- flujos Flet
LOGIN = '''import flet as ft


def vista_login(page):
    usuario = ft.TextField(label="Usuario")
    clave = ft.TextField(label="Clave", password=True)
    msg = ft.Text("")

    def entrar(e):
        msg.value = "Bienvenida " + usuario.value if clave.value == "ok-clave" and usuario.value == "ana" else "Credenciales mal"
        page.update()

    def romper(e):
        raise KeyError("exportar")

    def ir(e):
        page.go("/otra")

    def al_cambiar_ruta(e):
        page.views.clear()
        page.views.append(ft.View("/otra", [ft.Text("Pagina otra"), ft.ElevatedButton("Volver", on_click=lambda _e: None)]))
        page.update()

    page.on_route_change = al_cambiar_ruta
    return ft.View("/", [usuario, clave, ft.ElevatedButton("Entrar", on_click=entrar), ft.ElevatedButton("Romper", on_click=romper),
                          ft.ElevatedButton("Ir a otra", on_click=ir), msg])
'''


def f_flet(nombre, pasos, rol="admin"):
    return {"nombre": nombre, "rol": rol, "tipo": "flet", "vista": "login", "pasos": pasos}


PASOS_OK = [{"rellenar": "Usuario", "valor": "ana"}, {"rellenar": "Clave", "valor_env": "QA_T_CLAVE"}, {"clic": "Entrar"},
            {"espera_texto": "Bienvenida ana"}]
if not PY_FLET:
    salta("flujos flet", "no hay Python con flet 0.28.x (NOVA_QA_FLET_PYTHON)")
else:
    os.environ["QA_T_CLAVE"] = "ok-clave"
    qa_f = {"partes": [{"nombre": f"p_{i}", "tipo": "pantalla", "carpetas": ["pant"], "flujos": [n]} for i, n in
                       enumerate(["f_ok", "f_clic", "f_texto", "f_ruta", "f_env", "f_campo"])],
            "roles": {"admin": {"sesion": {"rol": "admin"}}},
            "rutas_codigo": ["."], "flet": {"vistas": [{"nombre": "login", "modulo": "pant.login", "funcion": "vista_login", "args": ["page"], "roles": ["admin"]}],
                                             "explorar_clics": 0},
            "flujos": [f_flet("f_ok", PASOS_OK),
                       f_flet("f_clic", PASOS_OK[:3] + [{"clic": "Romper"}]),
                       f_flet("f_texto", PASOS_OK[:3] + [{"espera_texto": "Este texto no existe"}]),
                       f_flet("f_ruta", [{"clic": "Ir a otra"}, {"espera_texto": "Pagina otra"}]),
                       f_flet("f_env", [{"rellenar": "Usuario", "valor_env": "QA_T_NO_DEFINIDA"}, {"clic": "Entrar"}]),
                       f_flet("f_campo", [{"rellenar": "Campo que no existe", "valor": "x"}])]}
    r = proyecto("flet_flujos", qa_f, {"pant/__init__.py": "", "pant/login.py": LOGIN})
    res, sal = correr(r)
    P = res["partes"]
    check("flujo Flet correcto (rellenar, valor_env, clic, espera_texto): OK", P["p_0"]["resultado"] == "OK" and P["p_0"]["flujos"][0]["ok"], (P["p_0"]["errores"], P["p_0"]["incompleto"]))
    check("flujo Flet con un clic que revienta: FALLA con el KeyError y su linea", P["p_1"]["resultado"] == "FALLA" and any(
        "KeyError" in e["mensaje"] and "pant/login.py:" in e["mensaje"] and "paso 4" in e["mensaje"] for e in P["p_1"]["errores"]), P["p_1"]["errores"])
    check("flujo Flet con un texto que no aparece: FALLA", P["p_2"]["resultado"] == "FALLA" and any("Este texto no existe" in e["mensaje"] for e in P["p_2"]["errores"]), P["p_2"]["errores"])
    check("flujo Flet con navegacion page.go + on_route_change: OK", P["p_3"]["resultado"] == "OK", (P["p_3"]["errores"], P["p_3"]["flujos"]))
    check("flujo Flet: variable de entorno ausente -> no cubierto + INCOMPLETO, no error",
          P["p_4"]["resultado"] == "INCOMPLETO" and not P["p_4"]["errores"] and any("QA_T_NO_DEFINIDA" in x for x in P["p_4"]["no_cubierto"]), P["p_4"])
    check("flujo Flet: campo inexistente -> FALLA con los campos vistos", P["p_5"]["resultado"] == "FALLA" and any("Usuario" in e["mensaje"] for e in P["p_5"]["errores"]), P["p_5"]["errores"])
    check("el valor de la variable de entorno no sale en ningun informe", "ok-clave" not in "".join(Path(d["informe"]).read_text(encoding="utf-8") for d in P.values())
          and "ok-clave" not in "".join(Path(d["informe"]).with_suffix(".json").read_text(encoding="utf-8") for d in P.values()))
    check("resultado global = el peor de las partes", res["resultado"] == "FALLA")
    res, sal = correr(r, "p_0", sin_flujos=True)
    check("--sin-flujos: INCOMPLETO", res["partes"]["p_0"]["resultado"] == "INCOMPLETO" and any("sin-flujos" in x for x in res["partes"]["p_0"]["incompleto"]), res["partes"]["p_0"])
    rc, out = cli(["--proyecto", str(r), "--parte", "p_0"])
    check("CLI: 1a linea QA NIVEL 2: OK y codigo 0", rc == 0 and out.splitlines()[0] == "QA NIVEL 2: OK" and "- p_0: OK" in out, (rc, out))

r = proyecto("pantalla_sin_flujo", {"partes": [{"nombre": "pan", "tipo": "pantalla", "carpetas": ["pant"]}]}, {"pant/a.py": "x = 1\n"})
res, sal = correr(r)
check("pantalla sin flujo declarado: INCOMPLETO", res["resultado"] == "INCOMPLETO" and "pantalla sin flujo declarado" in res["partes"]["pan"]["incompleto"], res["partes"]["pan"])
rc, out = cli(["--proyecto", str(r)])
check("CLI: INCOMPLETO -> codigo 2", rc == 2 and out.splitlines()[0] == "QA NIVEL 2: INCOMPLETO", (rc, out))
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida" / "pantalla_sin_flujo")
rc, out = cli(["--proyecto", str(r), "--json"])
check("CLI --json: JSON valido con las partes", rc == 2 and "pan" in json.loads(out)["partes"], out[:200])

# ---------------------------------------------------------------------------------------- flujo web (Playwright) contra pagina local
PAGINA = b"""<!doctype html><html><body><h1>Acceso</h1>
<label for=u>Correo</label><input id=u name=u><label for=c>Clave</label><input id=c type=password placeholder="Contrasena">
<button onclick="document.getElementById('r').textContent = 'Hola ' + document.getElementById('u').value">Entrar</button>
<button onclick="fetch('/api/falla')">Romper</button>
<p id=r></p></body></html>"""


class Manejador(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/login"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGINA)
        else:
            self.send_response(404)
            self.end_headers()


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}"
os.environ["QA_T_CORREO"] = "ana"
qa_w = {"partes": [{"nombre": "w_ok", "tipo": "pantalla", "carpetas": ["web"], "flujos": ["w_ok"]},
                   {"nombre": "w_mal", "tipo": "pantalla", "carpetas": ["web"], "flujos": ["w_mal"]},
                   {"nombre": "w_texto", "tipo": "pantalla", "carpetas": ["web"], "flujos": ["w_texto"]}],
        "web": {"url": URL},
        "flujos": [{"nombre": "w_ok", "rol": "admin", "tipo": "web", "url": "/login", "pasos": [
            {"rellenar": "Correo", "valor_env": "QA_T_CORREO"}, {"rellenar": "Contrasena", "valor_env": "QA_T_CLAVE"}, {"clic": "Entrar"}, {"espera_texto": "Hola ana"}]},
            {"nombre": "w_mal", "rol": "admin", "tipo": "web", "url": "/login", "pasos": [{"clic": "Romper"}, {"espera_texto": "Acceso"}]},
            {"nombre": "w_texto", "rol": "admin", "tipo": "web", "url": "/login", "pasos": [{"clic": "Entrar"}, {"espera_texto": "Texto que no sale"}]}]}
r = proyecto("web_flujos", qa_w, {"web/index.html": "<html></html>"})
res, sal = correr(r)
if any("playwright" in x or "Chromium" in x for d in res["partes"].values() for x in d["no_cubierto"]):
    salta("flujo web", [x for d in res["partes"].values() for x in d["no_cubierto"]][:1])
else:
    P = res["partes"]
    check("flujo web correcto: OK", P["w_ok"]["resultado"] == "OK", (P["w_ok"]["errores"], P["w_ok"]["no_cubierto"]))
    check("flujo web: capturas a 390, 768 y 1440 en la carpeta del informe", all((sal / "capturas_n2" / f"w_ok_{w}.png").is_file() for w in (390, 768, 1440)), list((sal / "capturas_n2").glob("*")) if (sal / "capturas_n2").is_dir() else "no hay carpeta")
    check("flujo web: respuesta 404 propia = FALLA", P["w_mal"]["resultado"] == "FALLA" and any("404" in e["mensaje"] for e in P["w_mal"]["errores"]), P["w_mal"]["errores"])
    check("flujo web: texto que no aparece = FALLA", P["w_texto"]["resultado"] == "FALLA" and any("Texto que no sale" in e["mensaje"] for e in P["w_texto"]["errores"]), P["w_texto"]["errores"])
srv.shutdown()

# ---------------------------------------------------------------------------------------- marcador de EN CURSO (A6) y --estado
import subprocess  # noqa: E402

r = proyecto("en_curso", {"partes": [PARTE_FRONT, {"nombre": "back", "tipo": "capa", "carpetas": ["back"]}]},
             {"front/a.py": "x = 1\n", "back/b.py": "y = 1\n"})
sal_ec = BASE / "salida" / r.name
os.environ["NOVA_QA_SALIDA"] = str(sal_ec)
marca_ec = sal_ec / nivel2.NOMBRE_EN_CURSO_N2
check("nombre del marcador", nivel2.NOMBRE_EN_CURSO_N2 == ".qa_sello_n2.en_curso.json")
visto = {}
orig_listas = nivel2.paso_listas


def espia_listas(ctx, res, archivos):
    visto["existe"] = marca_ec.is_file()
    with contextlib.suppress(Exception):
        visto["datos"] = json.loads(marca_ec.read_text(encoding="utf-8"))
        visto["vivo"] = nivel2.n2_en_curso(r)
    return orig_listas(ctx, res, archivos)


nivel2.paso_listas = espia_listas
res, _ = correr(r)
nivel2.paso_listas = orig_listas
d = visto.get("datos") or {}
check("el marcador existe mientras corre", visto.get("existe") is True, visto)
check("contenido: proyecto, pid propio, hora, ts y partes", d.get("pid") == os.getpid() and d.get("partes") == ["front", "back"]
      and d.get("hora") and d.get("ts") and os.path.normcase(d.get("proyecto", "")) == os.path.normcase(str(nivel2._qa().raiz_de(r) or r)), d)
check("n2_en_curso lo ve vivo desde dentro", bool(visto.get("vivo")), visto)
check("el marcador desaparece al acabar", not marca_ec.exists() and nivel2.n2_en_curso(r) is None)
check("el sello normal si queda", (sal_ec / ".qa_sello_n2.json").is_file())
check("sin archivos .tmp del marcador", not list(sal_ec.glob(nivel2.NOMBRE_EN_CURSO_N2 + ".tmp*")))

orig_capas = nivel2.calcular_capas


def revienta(raiz):
    raise RuntimeError("simulado")


nivel2.calcular_capas = revienta
try:
    nivel2.nivel2(r)
    lanzo = False
except RuntimeError:
    lanzo = True
finally:
    nivel2.calcular_capas = orig_capas
check("con excepcion: se propaga y el marcador desaparece", lanzo and not marca_ec.exists())

# segunda pasada con un marcador vivo de otro pid -> 4
hijo = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
try:
    raiz_ec = str(nivel2._qa().raiz_de(r) or r)
    marca_ec.write_text(json.dumps({"proyecto": raiz_ec, "pid": hijo.pid, "hora": "2026-12-15T09:30:00", "ts": time.time(),
                                    "partes": ["front"]}), encoding="utf-8")
    rc, out = cli(["--proyecto", str(r)])
    check("segunda pasada con marcador vivo de otro pid: codigo 4", rc == 4, (rc, out))
    check("imprime `QA NIVEL 2: EN CURSO (otra pasada desde HH:MM, partes ...)`",
          out.startswith("QA NIVEL 2: EN CURSO (otra pasada desde ") and "partes front)" in out, out)
    check("la segunda pasada no toca el marcador ajeno ni escribe informes", json.loads(marca_ec.read_text(encoding="utf-8"))["pid"] == hijo.pid)
    rc, out = cli(["--proyecto", str(r), "--json"])
    check("--json con en curso: codigo 4 y EN_CURSO", rc == 4 and json.loads(out)["resultado"] == "EN_CURSO", out)
    rc, out = cli(["--proyecto", str(r), "--estado"])
    check("--estado con marcador vivo: codigo 4 y una linea", rc == 4 and out.startswith("QA NIVEL 2: EN CURSO desde ")
          and "(partes: front)" in out and len(out.strip().splitlines()) == 1, (rc, out))
finally:
    hijo.kill()
    hijo.wait()
# con el proceso ya muerto, el marcador no cuenta y la siguiente pasada lo pisa
check("marcador de un pid muerto: no cuenta", nivel2.n2_en_curso(r) is None)
res, _ = correr(r)
check("la pasada siguiente corre y quita el marcador muerto", res["resultado"] in ORDEN_T and not marca_ec.exists(), res["resultado"])

# --estado sin ejecutar nada
r2 = proyecto("estado_sin", {"partes": [PARTE_FRONT]}, {"front/a.py": "x = 1\n"})
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida" / r2.name)
rc, out = cli(["--proyecto", str(r2), "--estado"])
check("--estado sin sello: SIN SELLO y codigo 2", rc == 2 and out.strip() == "QA NIVEL 2: SIN SELLO", (rc, out))
check("--estado no ejecuta nada (no crea sello ni informes)", not list((BASE / "salida" / r2.name).glob("*")) if (BASE / "salida" / r2.name).exists() else True)
sel = BASE / "salida" / r2.name
sel.mkdir(parents=True, exist_ok=True)
raiz2 = str(nivel2._qa().raiz_de(r2) or r2)
ts0 = time.time()


def sello_estado(partes):
    (sel / ".qa_sello_n2.json").write_text(json.dumps({"proyecto": raiz2, "partes": {n: {"resultado": x, "ts": ts0, "archivos": {}} for n, x in partes.items()}}), encoding="utf-8")


hm = time.strftime("%H:%M", time.localtime(ts0))
sello_estado({"front": "OK"})
rc, out = cli(["--proyecto", str(r2), "--estado"])
check("--estado con OK: codigo 0", rc == 0 and out.splitlines()[0] == f"QA NIVEL 2: OK (ultimo sello {hm})" and f"- front: OK {hm}" in out, (rc, out))
sello_estado({"front": "OK", "back": "FALLA"})
rc, out = cli(["--proyecto", str(r2), "--estado"])
check("--estado con una FALLA: codigo 1, peor FALLA y una linea por parte", rc == 1 and out.startswith("QA NIVEL 2: FALLA") and "- back: FALLA" in out and "- front: OK" in out, (rc, out))
sello_estado({"front": "OK", "back": "INCOMPLETO"})
rc, out = cli(["--proyecto", str(r2), "--estado"])
check("--estado con INCOMPLETO: codigo 2", rc == 2 and out.startswith("QA NIVEL 2: INCOMPLETO"), (rc, out))
(sel / ".qa_sello_n2.json").write_text(json.dumps({"proyecto": str(BASE / "otro"), "partes": {"front": {"resultado": "OK", "ts": ts0}}}), encoding="utf-8")
rc, out = cli(["--proyecto", str(r2), "--estado"])
check("--estado con el sello de otro proyecto: SIN SELLO", rc == 2 and "SIN SELLO" in out, (rc, out))

print(f"\n{ok}/{total} OK" + (f" ({saltadas} saltadas)" if saltadas else ""))
sys.exit(0 if ok == total else 1)
