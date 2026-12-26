"""15/12 (Claude): choque entre la regla nova-026 y el FRENO DE AUTONOMIA (nova_autonomia.py).

La regla pide que, si Nova no pudo probar algo, lo declare con "NO PROBADO visual" / "NO PROBADO: <motivo>" y explique el
motivo ("no pude abrir el emulador porque..."). Ese motivo no debe contar como excusa; fuera de la declaracion, "no pude"
sigue frenando. Parte 1: nova_autonomia.decidir a pelo. Parte 2: stop() entero con un transcript falso del turno (mismo
formato que test_hook_qa_puerta.py), con la puerta de QA y el freno de autonomia a la vez. Estado, telemetria y proyectos
reales aislados en una carpeta temporal. Ejecutar: python test_hook_no_probado.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_no_probado_"))
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida_qa")
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_autonomia as na  # noqa: E402
import nova_hook_turno as ht  # noqa: E402
import nova_reales  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
ht.avisar_voz = lambda d: None
ht.informe_orquestador = lambda d, m: None
ht._conf_hooks = lambda: {"atascos": False}
ht.revisar_compilado = lambda d: {}
ht.revisar_verificacion = lambda d: {}

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


PEDIDO = "arregla el boton de login de la app"
MOTIVO = "NO PROBADO visual: no pude abrir el emulador porque este equipo no tiene ningun AVD instalado."


def decide(final, llamadas=3, fallos=0, tras_fallo=0, pedido=PEDIDO):
    info = {"id": "1", "llamadas": llamadas, "fallos": fallos, "bloqueos": 0, "tras_fallo": tras_fallo,
            "final": final, "aprende": False, "encargo": False}
    return na.decidir(info, pedido)


# ---------------- Parte 1: el freno de autonomia a pelo ----------------
t, m = decide("He cambiado el handler del boton.\n" + MOTIVO)
check("'NO PROBADO visual: no pude abrir el emulador porque...' -> no frena (ok_no_probado)", t == "" and m == "ok_no_probado", (t, m))
t, m = decide("Cambio hecho. NO PROBADO: no he podido probarlo porque no hay entorno con flet en este equipo")
check("'NO PROBADO: no he podido...' en la misma linea -> no frena", t == "", (t, m))
t, m = decide("No pude hacerlo.")
check("'no pude hacerlo' a secas -> sigue frenando (no_puedo)", t == "no_puedo", (t, m))
t, m = decide("No pude hacerlo. NO PROBADO: no hay entorno para probar esto aqui")
check("'no pude' ANTES de la declaracion en la misma linea -> sigue frenando", t == "no_puedo", (t, m))
t, m = decide("NO PROBADO visual:\n\nNo pude abrir el emulador: el AVD no arranca en este equipo.")
check("declaracion sin motivo en su linea + motivo en el parrafo siguiente -> no frena", t == "", (t, m))
t, m = decide("NO PROBADO visual:\n- no pude abrir el emulador\n- no tengo acceso al movil fisico")
check("motivo en lista debajo de 'NO PROBADO visual:' -> no frena", t == "", (t, m))
t, m = decide("NO PROBADO: sin emulador en este equipo para la vista.\n\nY lo del boton no pude hacerlo.")
check("'no pude' en OTRO parrafo despues de la declaracion -> sigue frenando", t == "no_puedo", (t, m))
t, m = decide("no probado: no pude abrir el emulador porque no hay AVD")
check("'no probado' en minusculas no es la declaracion -> sigue frenando", t == "no_puedo", (t, m))
t, m = decide("NO PROBADO sin dos puntos y no pude abrir nada")
check("'NO PROBADO' sin ':' ni 'visual' -> sigue frenando", t == "no_puedo", (t, m))
t, m = decide(MOTIVO, llamadas=0)
check("NO PROBADO sin ninguna llamada en el turno (no lo intento) -> sigue frenando", t == "no_puedo", (t, m))
t, m = decide("NO PROBADO visual: no hay emulador aqui, tendras que abrir la app en tu movil para verla.")
check("'tendras que abrir' (devuelve) dentro de la declaracion -> sigue frenando", t == "devuelve", (t, m))
t, m = decide("NO PROBADO visual: el emulador no arranca en este equipo (falta el AVD).", fallos=1)
check("'no arranca' (error) dentro de la declaracion -> no frena", t == "", (t, m))
t, m = decide("Listo.\n```\n# NO PROBADO: no pude\n```\nNo pude subirlo al servidor.")
check("un NO PROBADO dentro de un bloque de codigo no tapa el 'no pude' de fuera", t == "no_puedo", (t, m))


# ---------------- Parte 2: stop() entero, transcript del turno ----------------
def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t.t", *a], check=True, capture_output=True)


def repo(nombre) -> Path:
    r = BASE / nombre
    r.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    (r / "app.py").write_text("x = 1\n", encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "init")
    nova_reales.registrar(str(r), nombre=nombre, tipo="cliente")
    return r


def transcript(nombre, archivo, final) -> str:
    """Turno real: edita el .py, intenta abrir el emulador (falla con codigo 1) y cierra."""
    f = BASE / f"{nombre}.jsonl"
    filas = [
        {"type": "USER_INPUT", "step_index": 1, "content": PEDIDO},
        {"type": "PLANNER_RESPONSE", "content": "Miro el handler del boton.", "tool_calls": [
            {"name": "view_file", "args": {"AbsolutePath": str(archivo)}}]},
        {"type": "PLANNER_RESPONSE", "content": "", "tool_calls": [
            {"name": "replace_file_content", "args": {"TargetFile": str(archivo), "ReplacementContent": "y = 2\n"}}]},
        {"type": "PLANNER_RESPONSE", "content": "Lo abro en el emulador.", "tool_calls": [
            {"name": "run_command", "args": {"CommandLine": "emulator -avd Pixel_7"}}]},
        {"type": "GENERIC", "content": "PANIC: Missing emulator engine program. Command exited with code 1"},
        {"type": "PLANNER_RESPONSE", "content": final},
    ]
    f.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in filas), encoding="utf-8")
    return str(f)


def stop(tr, conv):
    EVENTOS.clear()
    return ht.stop({"transcriptPath": tr, "conversationId": conv, "lastUserInput": PEDIDO})


def decisiones():
    return [e.get("decision") for e in EVENTOS if e.get("decision")]


R = repo("app_login")
s = stop(transcript("t1", R / "app.py", "He corregido el handler del boton de login.\n" + MOTIVO), "prueba-np-aaaa-0001")
check("stop(): turno real con 'NO PROBADO visual: no pude...' -> deja cerrar", s == {}, (s, decisiones()))
check("telemetria: autonomia_ok_no_probado y qa_no_probado",
      "autonomia_ok_no_probado" in decisiones() and "qa_no_probado" in decisiones(), decisiones())

s = stop(transcript("t2", R / "app.py", "He corregido el handler. No pude abrir el emulador."), "prueba-np-aaaa-0002")
check("stop(): mismo turno con 'no pude' sin NO PROBADO -> freno de autonomia (continue)",
      s.get("decision") == "continue" and "AUTONOMIA" in s.get("reason", ""), (s, decisiones()))

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
