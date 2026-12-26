"""13/12 (Claude, OK del usuario): pruebas del MODO ARREGLO del hook (nova_hook.py), del desvio de la telemetria de pruebas
y del SIN_MOTIVO. Subprocesos reales sobre archivos temporales; las pruebas de config apagada y de SIN_MOTIVO cargan
el modulo en proceso con CONFIG/ESTADO/REGISTRO temporales.
Ejecutar: <PYTHON> test_hook_modo_arreglo.py   (codigo 0 si todo OK)"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # las pruebas no ensucian telemetria_hooks.jsonl

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
HOOK = str(AQUI / "nova_hook.py")
ESTADO_REAL = AQUI / ".nova_hooks_estado.json"
BASE = Path(tempfile.mkdtemp(prefix="nova_ma_"))
WS = [str(BASE)]
PREF = "prueba-ma-" + uuid.uuid4().hex[:6]
CONVS = []
total = ok = 0


def cargar_hook():
    spec = importlib.util.spec_from_file_location("nova_hook_ma", HOOK)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


REAL = cargar_hook()
REG_REAL, REG_PRUEBAS = REAL.REGISTRO, REAL.REGISTRO.with_name("telemetria_hooks_pruebas.jsonl")


def llamar(tool, args, pedido="", conv=None, env=None):
    conv = conv or f"{PREF}-{len(CONVS)}"
    CONVS.append(conv)
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv, "workspacePaths": WS, "lastUserInput": pedido}
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(d).encode(), capture_output=True, timeout=60, env=e)
    try:
        return json.loads(r.stdout.decode("utf-8"))
    except Exception as ex:  # noqa: BLE001
        return {"decision": f"SALIDA INVALIDA: {ex}", "reason": r.stderr.decode("utf-8", "replace")[:200]}


def verifica(nombre, ok_, detalle=""):
    global total, ok
    total += 1
    ok += bool(ok_)
    print(("OK " if ok_ else "MAL"), nombre, "" if ok_ else f"| {detalle[:250]}")


def es_deny_ma(s):
    return s.get("decision") == "deny" and "MODO ARREGLO" in s.get("reason", "")


def no_ma(s):
    return "MODO ARREGLO" not in s.get("reason", "") and not s.get("decision", "").startswith("SALIDA")


def codigo(n, pref="x"):
    return "\n".join(f"{pref}{i} = {i}  # linea {i}" for i in range(n)) + "\n"


def tam(p):
    return p.stat().st_size if p.is_file() else 0


carpeta = BASE / "proy"
carpeta.mkdir()
grande = carpeta / "app.py"
VIEJO = codigo(60)
grande.write_text(VIEJO, encoding="utf-8")
lin = VIEJO.splitlines()
n_reg_real, n_reg_prue = tam(REG_REAL), tam(REG_PRUEBAS)

# 1) reescritura completa de 60 lineas -> deny
s = llamar("write_file", {"Path": str(grande), "Content": codigo(60, "n"), "Overwrite": True})
verifica("reescritura completa de archivo existente de 60 lineas -> deny MODO ARREGLO", es_deny_ma(s), str(s))
s = llamar("write_to_file", {"TargetFile": str(grande), "CodeContent": codigo(60, "n")})
verifica("write_to_file completo (CodeContent/TargetFile) -> deny MODO ARREGLO", es_deny_ma(s), str(s))
verifica("el mensaje incluye nombre y lineas", "app.py" in s.get("reason", "") and "60 lineas" in s.get("reason", ""), str(s))

# 2) edicion que cambia el 50 %
s = llamar("edit_file", {"Path": str(grande), "Target": "\n".join(lin[:30]), "Replacement": codigo(30, "n")})
verifica("edicion que cambia el 50 % -> deny 'MODO ARREGLO: arregla solo el fallo'",
         es_deny_ma(s) and s["reason"].startswith("MODO ARREGLO: arregla solo el fallo"), str(s))

# 3) edicion pequena
s = llamar("edit_file", {"Path": str(grande), "Target": lin[5], "Replacement": "a = 1"})
verifica("edicion de 1 linea -> no deny por modo arreglo", no_ma(s), str(s))
s = llamar("edit_file", {"Path": str(grande), "Target": "\n".join(lin[5:7]), "Replacement": "a = 1\nb = 2"})
verifica("edicion de 2 lineas -> no deny por modo arreglo", no_ma(s), str(s))

# 4) archivo nuevo
nuevo = carpeta / "nuevo.py"
s = llamar("write_file", {"Path": str(nuevo), "Content": codigo(80)})
verifica("archivo nuevo (no existe) -> pasa", no_ma(s) and s.get("decision") != "deny", str(s))

# 5) archivo pequeno
peq = carpeta / "peq.py"
peq.write_text(codigo(10), encoding="utf-8")
s = llamar("write_file", {"Path": str(peq), "Content": codigo(10, "n")})
verifica("archivo pequeno (10 lineas) reescrito -> pasa", no_ma(s), str(s))

# 6) OK del usuario
s = llamar("write_file", {"Path": str(grande), "Content": codigo(60, "n")}, pedido="reescribe el archivo entero")
verifica("con 'reescribe el archivo entero' -> pasa", no_ma(s), str(s))

# 7) Edits en lista PascalCase grande
edits = [{"OldText": "\n".join(lin[:30]), "NewText": codigo(30, "z")}]
s = llamar("edit_file", {"Path": str(grande), "Edits": edits})
verifica("edit_file con Edits (OldText/NewText) grande -> deny", es_deny_ma(s), str(s))
edits = [{"Target": "\n".join(lin[:30]), "Replacement": codigo(30, "z")}]
s = llamar("edit_file", {"Path": str(grande), "Edits": edits})
verifica("edit_file con Edits (Target/Replacement) grande -> deny", es_deny_ma(s), str(s))
s = llamar("edit_file", {"Path": str(grande), "Edits": [{"OldText": lin[3], "NewText": "q = 1"}]})
verifica("edit_file con Edits pequeno -> pasa", no_ma(s), str(s))

# 8) creado en la misma conversacion y luego reescrito
conv_c = PREF + "-creado"
mio = carpeta / "mio.py"
s1 = llamar("write_file", {"Path": str(mio), "Content": codigo(60)}, conv=conv_c)
mio.write_text(codigo(60), encoding="utf-8")  # el archivo ya existe en disco (lo escribio la herramienta)
s2 = llamar("write_file", {"Path": str(mio), "Content": codigo(60, "n")}, conv=conv_c)
verifica("archivo creado en esta conversacion y reescrito -> pasa", s1.get("decision") != "deny" and no_ma(s2), f"{s1} {s2}")
s3 = llamar("write_file", {"Path": str(mio), "Content": codigo(60, "n")}, conv=PREF + "-otra")
verifica("... pero en OTRA conversacion el mismo archivo si frena", es_deny_ma(s3), str(s3))

# 9) agente externo
s = llamar("write_file", {"Path": str(grande), "Content": codigo(60, "n")}, env={"NOVA_AGENTE_EXTERNO": "1"})
verifica("NOVA_AGENTE_EXTERNO=1 (CLI) -> pasa", s.get("decision") == "allow" and no_ma(s), str(s))

# 10) config en proceso: activo false, SIN_MOTIVO
H = cargar_hook()
CFG, TMP_REG = BASE / "config.json", BASE / "telemetria_hooks.jsonl"
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "otro" / "telemetria.jsonl"  # nombre distinto: se respeta (sin desvio)
H.CONFIG = CFG


def en_proceso(tool, args, cfg, conv="prueba-ma-proc"):
    CFG.write_text(json.dumps(cfg), encoding="utf-8")
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv, "workspacePaths": WS, "lastUserInput": ""}
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        sys.stdin = sys.__stdin__
    fila = json.loads(H.REGISTRO.read_text(encoding="utf-8").strip().splitlines()[-1])
    return json.loads(buf.getvalue()), fila


args_w = {"Path": str(grande), "Content": codigo(60, "n")}
sal, fila = en_proceso("write_file", args_w, {"modo": "bloqueo"})
verifica("config sin bloque modo_arreglo: activo por defecto, deny", es_deny_ma(sal) and fila.get("modo_arreglo") == "reescritura", str(sal))
verifica("telemetria: modo_arreglo='reescritura' y su %", "modo_arreglo_pct" in fila, str(fila))
sal, fila = en_proceso("edit_file", {"Path": str(grande), "Target": "\n".join(lin[:30]), "Replacement": codigo(30, "n")}, {"modo": "bloqueo"})
verifica("telemetria: modo_arreglo='edicion_grande'", fila.get("modo_arreglo") == "edicion_grande" and fila.get("modo_arreglo_pct", 0) > 30, str(fila))
sal, fila = en_proceso("write_file", args_w, {"modo": "bloqueo", "modo_arreglo": {"activo": False}})
verifica("'activo': false -> pasa", no_ma(sal) and "modo_arreglo" not in fila, str(sal))
sal, fila = en_proceso("write_file", args_w, {"modo": "bloqueo", "modo_arreglo": {"activo": True, "archivo_pequeno_lineas": 100}})
verifica("archivo_pequeno_lineas=100 -> 60 lineas ya es pequeno, pasa", no_ma(sal), str(sal))

H.regla_contenido = lambda *a, **k: ("deny", "")  # deny sin motivo
sal, fila = en_proceso("view_file", {"AbsolutePath": str(grande)}, {"modo": "bloqueo"})
verifica("deny sin motivo -> la fila recibe SIN_MOTIVO(...)", fila.get("decision") == "deny" and str(fila.get("motivo", "")).startswith("SIN_MOTIVO("), str(fila))

# 11) desvio de la telemetria de pruebas (subprocesos de arriba, con conv prueba-ma-*)
d_real, d_prue = tam(REG_REAL) - n_reg_real, tam(REG_PRUEBAS) - n_reg_prue
# 20/12 (Claude): si Nova trabaja a la vez, el registro real crece por ella; solo cuenta si lo nuevo trae filas de la prueba
nuevo_real = b""
if d_real > 0:
    with open(REG_REAL, "rb") as _f:
        _f.seek(n_reg_real)
        nuevo_real = _f.read()
verifica("telemetria de las pruebas NO crece en telemetria_hooks.jsonl", b"prueba-ma-" not in nuevo_real,
         f"+{d_real} bytes, con filas de la prueba")
verifica("telemetria de las pruebas crece en telemetria_hooks_pruebas.jsonl", d_prue > 0, f"+{d_prue} bytes")
ultima = json.loads(REG_PRUEBAS.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1])
verifica("la ultima fila de pruebas es de un conv de prueba", str(ultima.get("conv", "")).startswith("prueba-m"), str(ultima))
# prefijos y variable de entorno
for conv, esperado in [("prueba-x", True), ("zz-test-1", True), ("zz-abc", True), ("sonda-1", True), ("t91-hook", True),
                       ("t9-x", False), ("test-alcance-0000", True), ("doctor", True), ("a1b2c3d4", False), ("", False)]:
    e = os.environ.pop("NOVA_TELEMETRIA_PRUEBAS")
    try:
        r = REAL.es_telemetria_prueba({"conv": conv[:8]})
    finally:
        os.environ["NOVA_TELEMETRIA_PRUEBAS"] = e
    verifica(f"conv {conv!r} {'es' if esperado else 'NO es'} de prueba", r == esperado, str(r))
e = os.environ.pop("NOVA_TELEMETRIA_PRUEBAS")
verifica("conv real y sin variable -> telemetria real", REAL.registro_para({"conv": "a1b2c3d4"}) == REG_REAL)
os.environ["NOVA_TELEMETRIA_PRUEBAS"] = e
verifica("NOVA_TELEMETRIA_PRUEBAS=1 desvia aunque el conv sea real", REAL.registro_para({"conv": "a1b2c3d4"}) == REG_PRUEBAS)

# limpieza
try:
    est = json.loads(ESTADO_REAL.read_text(encoding="utf-8"))
    for k in [k for k in est if any(k.endswith(c) for c in CONVS)]:
        est.pop(k, None)
    ESTADO_REAL.write_text(json.dumps(est), encoding="utf-8")
except (OSError, ValueError):
    pass
shutil.rmtree(BASE, ignore_errors=True)
print(f"\n{ok}/{total} pruebas OK")
sys.exit(0 if ok == total else 1)
