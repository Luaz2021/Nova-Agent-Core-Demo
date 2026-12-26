"""14/12 (Claude, F1b): pruebas de la ESCALERA DE MODELOS (nova_escalera.py + su paso en nova_hook_turno.pre).

Transcripts falsos con el formato real; estado y telemetria aislados en temporal. Ejecutar: python test_hook_escalera.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import os
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_escalera_"))
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_escalera as ne  # noqa: E402
import nova_hook_turno as ht  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
ht._conf_hooks = lambda: {"atascos": False}

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


_n = [0]
PROY = "C:\\proy" if os.name == "nt" else "/proy"
OTRO = "C:\\otro" if os.name == "nt" else "/otro"


class Tr:
    def __init__(self, con_usuario=True):
        _n[0] += 1
        self.ruta = BASE / f"t{_n[0]}.jsonl"
        self.step = 0
        self.ruta.write_text("", encoding="utf-8")
        self.conv = f"conv{_n[0]:04d}-xxxx"
        if con_usuario:
            self._add({"type": "USER_INPUT", "content": "arregla el modulo"})

    def _add(self, o):
        o["step_index"] = self.step
        self.step += 1
        with self.ruta.open("a", encoding="utf-8") as f:
            f.write(json.dumps(o) + "\n")

    def llamadas(self, *calls):
        self._add({"type": "PLANNER_RESPONSE", "content": "", "tool_calls": [{"name": n, "args": a} for n, a in calls]})

    def salida(self, codigo, cuerpo=""):
        self._add({"type": "GENERIC", "content": f"Duration: 1s\nCommand exited with code {codigo}.\n\nCommand output:\n{cuerpo}"})

    # atajos
    def escribe(self, *archivos):
        self.llamadas(*[("write_to_file", {"TargetFile": a, "CodeContent": "x"}) for a in archivos])

    def sub(self, tipo):
        self.llamadas(("invoke_subagent", {"TypeName": tipo, "Prompt": "arregla"}))

    def qa(self, estado, proyecto=PROY):
        self.llamadas(("run_command", {"CommandLine": f'python qa.py nivel1 --proyecto "{proyecto}"'}))
        self.salida(0 if estado == "OK" else 1, f"QA NIVEL 1: {estado} detalle")

    def tests(self, codigo):
        self.llamadas(("run_command", {"CommandLine": "python -m pytest tests"}))
        self.salida(codigo, "resultado")


A, B, C = (os.path.join(PROY, x) for x in ("a.py", "b.py", "c.py"))


def datos(tr, inv=1):
    return {"conversationId": tr.conv, "transcriptPath": str(tr.ruta), "invocationNum": inv, "lastUserInput": "arregla"}


def llama(tr, estado=None, inv=1):
    est = {} if estado is None else estado
    evs = len(EVENTOS)
    return ne.aviso(datos(tr, inv), est, EVENTOS.append), est, EVENTOS[evs:]


# ------------------------------------------------------------------ escalera completa
tr = Tr()
tr.sub("flash"); tr.escribe(A); tr.qa("FALLA")
t, est, _ = llama(tr)
check("1 fallo: sin aviso", t == "", t)
tr.sub("flash"); tr.escribe(A); tr.qa("FALLA")
t, est, evs = llama(tr, est)
check("2 fallos con flash -> sube a pro", t.startswith("ESCALERA (lo vigila un hook):") and "'pro'" in t and "a.py" in t, t)
check("telemetria escalera_aviso pro", any(e.get("decision") == "escalera_aviso" and e.get("objetivo") == "pro" for e in evs))
t2, est, _ = llama(tr, est)
check("el aviso no se repite en la siguiente invocacion", t2 == "", t2)
tr.sub("pro"); tr.escribe(A); tr.qa("FALLA")
t, est, _ = llama(tr, est)
check("3er fallo (1 con pro): aun sin aviso nuevo", t == "", t)
tr.sub("pro"); tr.escribe(A); tr.qa("FALLA")
t, est, _ = llama(tr, est)
check("2 mas con pro -> ventana", "ventana" in t and "Neon" in t, t)
tr.escribe(A); tr.qa("FALLA")
t, est, _ = llama(tr, est)
check("1 fallo en ventana: nada", t == "", t)
tr.escribe(A); tr.qa("FALLA")
t, est, _ = llama(tr, est)
check("2 mas en ventana -> carbon con nova_consulta.py", "nova_consulta.py" in t and "Carbon" in t, t)
tr.escribe(A); tr.qa("FALLA"); tr.escribe(A); tr.qa("FALLA")
t, est, _ = llama(tr, est)
check("carbon no se repite", t == "", t)
check("clave escalera al final del estado", list(est)[-1] == "escalera:" + tr.conv, str(list(est)))

# cierre con QA OK
tr.escribe(A); tr.qa("OK")
t, est, evs = llama(tr, est)
check("QA OK -> linea de vuelve a empezar abajo", "vuelve a empezar abajo" in t and "a.py" in t, t)
pz = [e for e in evs if e.get("decision") == "escalera_pieza"]
check("telemetria escalera_pieza", len(pz) == 1 and pz[0]["fallidas"] == 8 and pz[0]["vueltas"] == 9
      and pz[0]["a_la_primera"] is False and pz[0]["cierre"] == "qa" and pz[0]["peldano"] == "ventana"
      and "a.py" in pz[0]["archivos"], str(pz))
t2, est, evs2 = llama(tr, est)
check("pieza cerrada no se apunta ni avisa otra vez", t2 == "" and not [e for e in evs2 if e.get("decision") == "escalera_pieza"])
tr.escribe(B); tr.qa("FALLA")
t, est, _ = llama(tr, est)
check("pieza nueva empieza de 0", t == "", t)
piezas = ne.analizar(tr.ruta, conv=tr.conv)
check("pieza nueva con 1 fallo", piezas[-1]["fallidas"] == 1 and not piezas[-1]["cerrada"] and piezas[-1]["id"] != piezas[0]["id"])

# ------------------------------------------------------------------ tests rojos, repetir sin cambios
tr = Tr()
tr.sub("flash"); tr.escribe(A); tr.tests(1)
tr.tests(1); tr.tests(1)
p = ne.analizar(tr.ruta, conv=tr.conv)
check("repetir la prueba sin cambios no cuenta", len(p) == 1 and p[0]["fallidas"] == 1 and p[0]["vueltas"] == 1, str(p))
tr.sub("flash"); tr.escribe(A); tr.tests(1)
t, est, _ = llama(tr)
check("tests rojos (exit 1) cuentan como vuelta fallida -> pro", "'pro'" in t, t)
tr.escribe(A); tr.tests(0)
t, est, evs = llama(tr, est)
pz = [e for e in evs if e.get("decision") == "escalera_pieza"]
check("tests verdes cierran con 'tests'", "vuelve a empezar abajo" in t and pz and pz[0]["cierre"] == "tests", t)

# ------------------------------------------------------------------ dos piezas independientes
tr = Tr()
tr.escribe(A); tr.qa("FALLA")
tr.escribe(B); tr.qa("FALLA")
p = ne.analizar(tr.ruta, conv=tr.conv)
check("dos piezas con archivos distintos no se mezclan", len(p) == 2 and all(x["fallidas"] == 1 for x in p), str(p))
t, _, _ = llama(tr)
check("ninguna llega a 2 -> sin aviso", t == "")

# ------------------------------------------------------------------ empezar en ventana -> carbon
tr = Tr()
tr.escribe(C); tr.qa("FALLA"); tr.escribe(C); tr.qa("FALLA")
t, _, _ = llama(tr)
check("empezar en ventana y 2 fallos -> carbon", "nova_consulta.py" in t, t)

# ------------------------------------------------------------------ a la primera
tr = Tr()
tr.escribe(A); tr.qa("OK")
p = ne.analizar(tr.ruta, conv=tr.conv)
t, est, evs = llama(tr)
pz = [e for e in evs if e.get("decision") == "escalera_pieza"]
check("pieza a la primera: a_la_primera True", len(pz) == 1 and pz[0]["a_la_primera"] is True and pz[0]["vueltas"] == 1
      and pz[0]["fallidas"] == 0, str(pz))
check("a la primera sin aviso", t == "")

# openrouter y flash cuentan como peldaño 0; INCOMPLETO no cuenta
tr = Tr()
tr.llamadas(("run_command", {"CommandLine": "python free_ai_router.py ask x"})); tr.salida(0)
tr.escribe(A); tr.qa("INCOMPLETO")
tr.qa("FALLA")
p = ne.analizar(tr.ruta, conv=tr.conv)
check("INCOMPLETO no cuenta; openrouter = peldano 0", p[0]["fallidas"] == 1 and p[0]["vueltas"] == 1
      and p[0]["peldanos"] == ["openrouter"], str(p))

# QA OK sin cambios cierra solo las piezas bajo --proyecto
tr = Tr()
tr.escribe(os.path.join(OTRO, "z.py")); tr.qa("FALLA", proyecto=OTRO)
tr.escribe(A); tr.qa("FALLA", proyecto=PROY)
tr.qa("OK", proyecto=PROY)
p = ne.analizar(tr.ruta, conv=tr.conv)
check("QA OK sin cambios cierra solo la del proyecto", [x["cerrada"] for x in p] == [False, True], str(p))

# id estable entre relecturas
check("id de pieza estable", [x["id"] for x in ne.analizar(tr.ruta, conv=tr.conv)] == [x["id"] for x in p])

# ------------------------------------------------------------------ robustez
t, est, _ = llama(Tr(), {})
check("transcript sin vueltas: nada", t == "")
tr = Tr(); tr.escribe(A); tr.qa("FALLA"); tr.escribe(A); tr.qa("FALLA")
with tr.ruta.open("a", encoding="utf-8") as f:
    f.write("basura {{{\n\n[1,2]\nnull\n")
t, _, _ = llama(tr, {})
check("lineas basura no revientan", "'pro'" not in t and "ESCALERA" not in t or "nova_consulta" in t)
t, est, _ = llama(tr, {"escalera:x": "roto"})
check("estado raro no revienta", isinstance(t, str))
d = datos(tr); d["transcriptPath"] = str(BASE / "no_existe.jsonl")
check("transcript inexistente: sin aviso", ne.aviso(d, {}, EVENTOS.append) == "")
vacio = BASE / "vacio.jsonl"; vacio.write_text("", encoding="utf-8")
d["transcriptPath"] = str(vacio)
check("transcript vacio: sin aviso", ne.aviso(d, {}, EVENTOS.append) == "")
d["transcriptPath"] = ""
check("sin ruta de transcript: sin aviso", ne.aviso(d, {}, EVENTOS.append) == "")
check("subagente (sin USER_INPUT) no recibe aviso", llama(Tr(con_usuario=False))[0] == "")
check("analizar de archivo inexistente -> []", ne.analizar(BASE / "nada.jsonl") == [])

# ------------------------------------------------------------------ resumen CLI
reg = BASE / "reg.jsonl"
hoy = time.strftime("%Y-%m-%d %H:%M:%S")
viejo = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time() - 40 * 86400))
filas = [
    {"t": hoy, "decision": "escalera_pieza", "peldano": "flash", "vueltas": 1, "a_la_primera": True},
    {"t": hoy, "decision": "escalera_pieza", "peldano": "flash", "vueltas": 3, "a_la_primera": False},
    {"t": hoy, "decision": "escalera_pieza", "peldano": "pro", "vueltas": 5, "a_la_primera": False},
    {"t": viejo, "decision": "escalera_pieza", "peldano": "pro", "vueltas": 1, "a_la_primera": True},
    {"t": hoy, "decision": "otra_cosa", "peldano": "flash"},
]
reg.write_text("\n".join(json.dumps(x) for x in filas) + "\nbasura\n", encoding="utf-8")
r = ne.resumen(reg)
lin = {l.split()[0]: l.split() for l in r.splitlines()[1:]}
check("resumen: flash 2 piezas, media 2.0, 50%", lin["flash"][1:4] == ["2", "2.0", "50%"], r)
check("resumen: pro 2 piezas, media 3.0, 50%", lin["pro"][1:4] == ["2", "3.0", "50%"], r)
check("resumen: TOTAL 4 piezas, media 2.5, 50%", lin["TOTAL"][1:4] == ["4", "2.5", "50%"], r)
r30 = ne.resumen(reg, 30)
lin = {l.split()[0]: l.split() for l in r30.splitlines()[1:]}
check("resumen --dias filtra lo viejo", lin["TOTAL"][1] == "3" and lin["pro"][1] == "1", r30)
check("resumen sin datos", ne.resumen(BASE / "nada.jsonl") == "sin piezas registradas")
import subprocess  # noqa: E402
cli = subprocess.run([sys.executable, str(AQUI / "nova_escalera.py"), "resumen", "--registro", str(reg)],
                     capture_output=True, text=True, encoding="utf-8")
check("CLI resumen funciona", cli.returncode == 0 and "TOTAL" in cli.stdout, cli.stdout + cli.stderr)

# ------------------------------------------------------------------ integracion con ht.pre
tr = Tr(); tr.sub("flash"); tr.escribe(A); tr.qa("FALLA"); tr.sub("flash"); tr.escribe(A); tr.qa("FALLA")
d = {"conversationId": tr.conv, "transcriptPath": str(tr.ruta), "invocationNum": 3, "lastUserInput": "arregla",
     "workspacePaths": []}
sal = ht.pre(d)
check("integracion: pre() lleva el paso de escalera", "ESCALERA (lo vigila un hook)" in json.dumps(sal), str(sal)[:300])
est = ht.leer_estado()
check("integracion: estado escrito con la clave de escalera", ("escalera:" + tr.conv) in est)
sal2 = ht.pre(dict(d, invocationNum=4))
check("integracion: segunda invocacion sin repetir", "ESCALERA (lo vigila un hook)" not in json.dumps(sal2))
ht._conf_hooks = lambda: {"atascos": False, "escalera": False}
tr2 = Tr(); tr2.escribe(A); tr2.qa("FALLA"); tr2.escribe(A); tr2.qa("FALLA")
sal3 = ht.pre(dict(d, conversationId=tr2.conv, transcriptPath=str(tr2.ruta)))
check("interruptor escalera:false lo apaga", "ESCALERA (lo vigila un hook)" not in json.dumps(sal3))

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
