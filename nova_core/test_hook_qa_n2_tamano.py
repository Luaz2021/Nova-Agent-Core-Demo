"""15/12 (Claude, plan de las 7 capas, F2): pruebas de la PUERTA DE QA NIVEL 2 segun el TAMANO del proyecto (nova_hook.puerta_qa_n2).
Clave `qa_puerta_n2` del config: False = apagada; True = en todo proyecto real; ausente/otra cosa = solo si nova_tamano.exige(raiz,"M").
Repos git temporales de verdad (con remoto bare), config temporal (H.CONFIG parcheado), NOVA_QA_SALIDA y NOVA_REALES_PATH temporales. Sin red.
Ejecutar: python test_hook_qa_n2_tamano.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_qa2_tam_"))
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

spec = importlib.util.spec_from_file_location("nova_hook_qa2_tam", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
CONFIG = BASE / "config.json"
H.CONFIG = CONFIG
H.REGISTRO = BASE / "telemetria.jsonl"
H.ESTADO = BASE / "estado.json"

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def git(carpeta, *a):
    return subprocess.run(["git", "-C", str(carpeta), "-c", "user.name=t", "-c", "user.email=t@t.t", *a],
                          check=True, capture_output=True, text=True).stdout


REALES: list[str] = []


def cfg(**kw):
    CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": False, "proyectos_reales": list(REALES), **kw}), encoding="utf-8")
    H._CACHE_REAL.clear()


def nuevo(nombre, tamano=None):
    """Repo real con remoto bare, main publicado y un commit local por delante que toca src/a.py. `tamano` va al qa.json."""
    origen, w = BASE / f"{nombre}_origen.git", BASE / nombre
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origen)], check=True)
    (w / "src").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(w)], check=True)
    (w / "src" / "a.py").write_text("print(1)\n", encoding="utf-8")
    qa = {"nombre": nombre, "partes": [{"nombre": "api", "tipo": "servicio", "carpetas": ["src"]}]}
    if tamano is not None:
        qa["tamano"] = tamano
    (w / "qa.json").write_text(json.dumps(qa), encoding="utf-8")
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "init")
    git(w, "remote", "add", "origin", str(origen))
    git(w, "push", "-q", "origin", "main")
    git(w, "remote", "set-head", "origin", "main")
    (w / "src" / "a.py").write_text("print(2)\n", encoding="utf-8")
    git(w, "commit", "-q", "-am", "cambio")
    REALES.append(str(w))
    return w


def sello(w, resultado="OK", ts=None, parte="api"):
    carp = BASE / "salida" / w.name
    carp.mkdir(parents=True, exist_ok=True)
    (carp / ".qa_sello_n2.json").write_text(json.dumps({
        "proyecto": str(w), "partes": {parte: {"resultado": resultado, "ts": ts if ts is not None else time.time() + 100,
                                               "archivos": {}}}}), encoding="utf-8")


def puerta(w, comando):
    os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida" / w.name)
    (BASE / "salida" / w.name).mkdir(parents=True, exist_ok=True)
    H._CACHE_REAL.clear()
    return H.puerta_qa_n2(comando, {"Cwd": str(w)})


PUSH = "git push origin main"
WM = nuevo("pm", "M")
WL = nuevo("pl", "L")
WS = nuevo("ps", "S")
WN = nuevo("pn")  # sin "tamano"
WX = nuevo("px", "XL")  # valor raro = sin decidir

# --- por defecto (config sin la clave): solo M o L
cfg()
m = puerta(WM, PUSH)
check("M sin sello (config sin la clave): frena", m.startswith("QA NIVEL 2 SIN SELLO") and "api" in m and "'main'" in m, m)
check("L sin sello: frena", puerta(WL, PUSH).startswith("QA NIVEL 2 SIN SELLO"), puerta(WL, PUSH))
check("S: libre", puerta(WS, PUSH) == "", puerta(WS, PUSH))
check("sin tamano (sin decidir): libre", puerta(WN, PUSH) == "", puerta(WN, PUSH))
check("tamano con valor raro: libre", puerta(WX, PUSH) == "", puerta(WX, PUSH))

# --- interruptor
cfg(qa_puerta_n2=False)
check("qa_puerta_n2=False con M: libre", puerta(WM, PUSH) == "", puerta(WM, PUSH))
check("qa_puerta_n2=False con L: libre", puerta(WL, PUSH) == "", puerta(WL, PUSH))
cfg(qa_puerta_n2=True)
check("qa_puerta_n2=True con proyecto sin tamano: frena (compatibilidad)", "QA NIVEL 2 SIN SELLO" in puerta(WN, PUSH), puerta(WN, PUSH))
check("qa_puerta_n2=True con S: frena (True = todo proyecto real)", "QA NIVEL 2 SIN SELLO" in puerta(WS, PUSH), puerta(WS, PUSH))
cfg(qa_puerta_n2="tamano")
check("qa_puerta_n2='tamano': M frena y S libre", "SIN SELLO" in puerta(WM, PUSH) and puerta(WS, PUSH) == "")
cfg(qa_puerta_n2="true")
check("qa_puerta_n2='true' (texto): se comporta como por tamano (S libre, M frena)",
      puerta(WS, PUSH) == "" and "SIN SELLO" in puerta(WM, PUSH))

# --- sello, gh pr create y ramas
cfg()
sello(WM)
check("M con sello n2 OK: libre", puerta(WM, PUSH) == "", puerta(WM, PUSH))
sello(WM, resultado="FALLA")
check("M con sello FALLA: frena", "SIN SELLO" in puerta(WM, PUSH))
sello(WM)
check("gh pr create en M con sello OK: libre", puerta(WM, "gh pr create --base main --fill") == "")
os.remove(BASE / "salida" / WM.name / ".qa_sello_n2.json")
check("gh pr create en M sin sello: frena", "SIN SELLO" in puerta(WM, "gh pr create --base main --fill"),
      puerta(WM, "gh pr create --base main --fill"))
check("gh pr create en S: libre", puerta(WS, "gh pr create --base main --fill") == "")
git(WM, "branch", "nova/x")
check("push a rama no compartida (nova/x) en M: libre", puerta(WM, "git push origin nova/x") == "", puerta(WM, "git push origin nova/x"))
check("comando que no es push en M: libre", puerta(WM, "git status") == "")

# --- no se importa nivel2 si el proyecto es S y no hay clave True (la puerta ni lo mira)
cfg()
H._N2_MOD = None
check("S sin clave: libre y nivel2 sin cargar", puerta(WS, PUSH) == "" and H._N2_MOD is None)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
