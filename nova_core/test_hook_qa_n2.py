"""14/12 (Claude, QA fase 2): pruebas de la PUERTA DE QA NIVEL 2 de nova_hook.py (puerta_qa_n2).
Repos git temporales de verdad (con un remoto `origin` bare), registrados como proyecto real con una config temporal
(H.CONFIG parcheado: nunca la config real), NOVA_QA_SALIDA y NOVA_REALES_PATH temporales. Sin red.
Ejecutar: python test_hook_qa_n2.py"""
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
BASE = Path(tempfile.mkdtemp(prefix="nova_qa2_hook_"))
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

spec = importlib.util.spec_from_file_location("nova_hook_qa2", AQUI / "nova_hook.py")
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


def nuevo(nombre, real=True, partes=True, cambia="src/a.py"):
    """Repo con remoto bare, main publicado, origin/HEAD y un commit local por delante que toca `cambia`."""
    origen, w = BASE / f"{nombre}_origen.git", BASE / nombre
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origen)], check=True)
    (w / "src").mkdir(parents=True)
    (w / "docs").mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(w)], check=True)
    (w / "src" / "a.py").write_text("print(1)\n", encoding="utf-8")
    (w / "docs" / "n.md").write_text("n\n", encoding="utf-8")
    qa = {"nombre": nombre}
    if partes:
        qa["partes"] = [{"nombre": "api", "tipo": "servicio", "carpetas": ["src"]}]
    (w / "qa.json").write_text(json.dumps(qa), encoding="utf-8")
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "init")
    git(w, "remote", "add", "origin", str(origen))
    git(w, "push", "-q", "origin", "main")
    git(w, "remote", "set-head", "origin", "main")
    (w / cambia).write_text("print(2)\n", encoding="utf-8")
    git(w, "commit", "-q", "-am", "cambio")
    if real:
        REALES.append(str(w))
    return w


def sello(w, resultado="OK", ts=None, parte="api"):
    carp = BASE / "salida" / w.name
    carp.mkdir(parents=True, exist_ok=True)
    (carp / ".qa_sello_n2.json").write_text(json.dumps({
        "proyecto": str(w), "partes": {parte: {"resultado": resultado, "ts": ts if ts is not None else time.time() + 100,
                                               "archivos": {}}}}), encoding="utf-8")


def usar(w):
    os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida" / w.name)
    (BASE / "salida" / w.name).mkdir(parents=True, exist_ok=True)


def puerta(w, comando):
    usar(w)
    H._CACHE_REAL.clear()
    return H.puerta_qa_n2(comando, {"Cwd": str(w)})


# --- 1) apagada por defecto: ni git ni imports
W1 = nuevo("p1")
cfg()
check("sin clave: no pregunta aunque falte sello", puerta(W1, "git push origin main") == "")
cfg(qa_puerta_n2=False)
check("qa_puerta_n2=false: no pregunta", puerta(W1, "git push origin main") == "")
cfg(qa_puerta_n2="true")
check("solo True exacto enciende (el texto 'true' no)", puerta(W1, "git push origin main") == "")
check("apagada: nivel2.py ni se importo", H._N2_MOD is None)

# --- 2) encendida
cfg(qa_puerta_n2=True)
m = puerta(W1, "git push origin main")
check("push a main sin sello: pregunta con la parte", m.startswith("QA NIVEL 2 SIN SELLO") and "api" in m and "'main'" in m, m)
check("el mensaje trae el comando nivel2 --parte y la frase de aprobacion",
      'nivel2 --proyecto "' in m and "--parte api" in m and "lo apruebe el" in m and "qa.py" in m, m)
check("nivel2.py cargado y cacheado", H._N2_MOD is not None)

sello(W1)
check("con sello OK de la parte: pasa", puerta(W1, "git push origin main") == "")
sello(W1, resultado="FALLA")
check("sello con FALLA: pregunta", "api" in puerta(W1, "git push origin main"))
sello(W1, ts=time.time() - 1000)
m = puerta(W1, "git push origin main")
check("archivo cambiado tras el sello: pregunta", "cambio despues" in m, m)
sello(W1)

# --- 3) ramas y formas del comando
git(W1, "branch", "nova/x")
check("push a nova/x: pasa", puerta(W1, "git push origin nova/x") == "")
check("push -u a nova/x: pasa", puerta(W1, "git push -u origin nova/x") == "")
W1b = nuevo("p1b")
cfg(qa_puerta_n2=True)
usar(W1b)
for c in ("git push -u origin main", "git push --set-upstream origin main", "git push --force-with-lease origin main",
          "git push origin HEAD:main", "git push origin +HEAD:refs/heads/main", "git push", "git push origin",
          f'git -C "{W1b}" push origin main', f'cd "{W1b}"; git push origin main'):
    check(f"pregunta: {c}", "QA NIVEL 2 SIN SELLO" in puerta(W1b, c), puerta(W1b, c))
git(W1b, "checkout", "-q", "-b", "nova/y")
check("git push sin refspec desde nova/y: pasa", puerta(W1b, "git push") == "")
check("git push origin nova/y:main: pregunta", "SIN SELLO" in puerta(W1b, "git push origin nova/y:main"))
check("git push origin HEAD (rama nova/y): pasa", puerta(W1b, "git push origin HEAD") == "")
cfg(qa_puerta_n2=True, qa_ramas_compartidas=["nova/y"])
check("qa_ramas_compartidas propia: nova/y cuenta y main ya no", "SIN SELLO" in puerta(W1b, "git push origin nova/y")
      and puerta(W1b, "git push origin main") == "")
cfg(qa_puerta_n2=True)
check("release/1.0 cuenta como compartida", "SIN SELLO" in puerta(W1b, "git push origin HEAD:release/1.0"))
check("comando que no es push: pasa", puerta(W1b, "git status") == "")
check("git push en un comando posterior (&&): pregunta", "SIN SELLO" in puerta(W1b, "git add -A && git push origin main"))

# --- 4) gh pr create
check("gh pr create --base main: pregunta", "'main'" in puerta(W1b, "gh pr create --base main --fill"))
check("gh pr create -B main: pregunta", "SIN SELLO" in puerta(W1b, "gh pr create -B main --fill"))
check("gh pr create sin --base (origin/HEAD=main): pregunta", "'main'" in puerta(W1b, "gh pr create --fill"))
check("gh pr create --base nova/z (no existe en origin): pregunta igualmente (PR siempre cuenta)",
      "'nova/z'" in puerta(W1b, "gh pr create --base nova/z"))

# --- 5) proyecto no real
W2 = nuevo("p2", real=False)
cfg(qa_puerta_n2=True)
check("proyecto no real: pasa", puerta(W2, "git push origin main") == "")
W2r = BASE / "sin_git"
W2r.mkdir()
check("carpeta sin repo: pasa", H.puerta_qa_n2("git push origin main", {"Cwd": str(W2r)}) == "")

# --- 6) qa.json sin partes / cambios fuera de las partes
W3 = nuevo("p3", partes=False)
cfg(qa_puerta_n2=True)
m = puerta(W3, "git push origin main")
check("qa.json sin partes: pregunta '(sin partes)'", "(sin partes)" in m and "Declara las partes" in m, m)
W4 = nuevo("p4", cambia="docs/n.md")
cfg(qa_puerta_n2=True)
check("solo cambios fuera de las partes: pasa", puerta(W4, "git push origin main") == "")

# --- 7) rama nueva (sin origin/<rama>): contra origin/HEAD; sin remoto: ultimo commit
W5 = nuevo("p5")
git(W5, "checkout", "-q", "-b", "develop")
cfg(qa_puerta_n2=True)
check("rama destino nueva (develop sin origin/develop): usa origin/HEAD y pregunta", "SIN SELLO" in puerta(W5, "git push -u origin develop"))
W6 = BASE / "p6"
(W6 / "src").mkdir(parents=True)
subprocess.run(["git", "init", "-q", "-b", "main", str(W6)], check=True)
(W6 / "src" / "a.py").write_text("print(1)\n", encoding="utf-8")
(W6 / "qa.json").write_text(json.dumps({"partes": [{"nombre": "api", "tipo": "capa", "carpetas": ["src"]}]}), encoding="utf-8")
git(W6, "add", "-A")
git(W6, "commit", "-q", "-m", "init")
REALES.append(str(W6))
cfg(qa_puerta_n2=True)
check("sin remoto origin: usa el ultimo commit y pregunta", "api" in puerta(W6, "git push origin main"))

# --- 8) excepcion interna: pasa y queda en telemetria
cfg(qa_puerta_n2=True)
ant = H._cargar_nivel2


def roto():
    raise ImportError("simulado")


H._cargar_nivel2 = roto
check("nivel2 roto: pasa sin romper", puerta(W1b, "git push origin main") == "")
H._cargar_nivel2 = ant
try:
    filas = [json.loads(x) for x in (BASE / "telemetria.jsonl").read_text(encoding="utf-8").splitlines()]
except OSError:
    filas = []
check("... y queda en la telemetria (qa_n2_error)", any(f.get("decision") == "qa_n2_error" and "ImportError" in f.get("motivo", "")
                                                       for f in filas), filas)

# --- 9) junto con la auditoria: UN solo force_ask con los dos mensajes
W7 = nuevo("p7")
cfg(qa_puerta_n2=True)
usar(W7)
H._CACHE_REAL.clear()
dec, msg = H.regla_contenido("run_command", {"CommandLine": "git push origin main", "Cwd": str(W7)}, "prueba-qa2-comb", "encargo")
check("auditoria + QA n2: un force_ask con los dos mensajes",
      dec == "force_ask" and "PUBLICAR SIN AUDITORIA" in msg and "QA NIVEL 2 SIN SELLO" in msg, (dec, msg[:200]))
cfg()
dec, msg = H.regla_contenido("run_command", {"CommandLine": "git push origin main", "Cwd": str(W7)}, "prueba-qa2-comb", "encargo")
check("puerta apagada: solo el mensaje de la auditoria", dec == "force_ask" and "QA NIVEL 2" not in msg, (dec, msg[:200]))
ant_aud = H.puerta_auditoria
H.puerta_auditoria = lambda c, a: ""
cfg(qa_puerta_n2=True)
dec, msg = H.regla_contenido("run_command", {"CommandLine": "git push origin main", "Cwd": str(W7)}, "prueba-qa2-comb", "encargo")
check("solo QA n2 (auditoria al dia): force_ask solo con el de QA", dec == "force_ask" and msg.startswith("QA NIVEL 2") and "AUDITORIA" not in msg, (dec, msg[:200]))
H.puerta_auditoria = ant_aud

# --- 10) extremo a extremo: el hook como subproceso (stdin JSON -> stdout JSON)
LANZA = ("import importlib.util,sys\nfrom pathlib import Path\n"
         "spec=importlib.util.spec_from_file_location('nova_hook_e2e', sys.argv[1]); H=importlib.util.module_from_spec(spec)\n"
         "sys.path.insert(0, str(Path(sys.argv[1]).parent)); spec.loader.exec_module(H)\n"
         "H.CONFIG=Path(sys.argv[2]); H.REGISTRO=Path(sys.argv[3]); H.ESTADO=Path(sys.argv[4]); H.main()\n")


def e2e(w, comando, ext=False):
    datos = {"toolCall": {"name": "run_command", "args": {"CommandLine": comando, "Cwd": str(w)}},
             "conversationId": "prueba-qa2-e2e", "workspacePaths": [str(w)], "lastUserInput": "sube", "transcriptPath": ""}
    env = {**os.environ, "NOVA_QA_SALIDA": str(BASE / "salida" / w.name), "NOVA_TELEMETRIA_PRUEBAS": "1"}
    if ext:
        env["NOVA_AGENTE_EXTERNO"] = "1"
    r = subprocess.run([sys.executable, "-c", LANZA, str(AQUI / "nova_hook.py"), str(CONFIG), str(BASE / "tele_e2e.jsonl"),
                        str(BASE / "estado_e2e.json")], input=json.dumps(datos), capture_output=True, text=True, env=env,
                       timeout=60, encoding="utf-8")
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception:
        return {"decision": "?", "reason": (r.stdout + r.stderr)[-300:]}


W8 = nuevo("p8")
cfg(qa_puerta_n2=True)
s = e2e(W8, "git push origin main")
check("e2e: git push a main sin sello -> force_ask con QA NIVEL 2", s.get("decision") == "force_ask" and "QA NIVEL 2 SIN SELLO" in s.get("reason", ""), s)
s = e2e(W8, "git push origin main", ext=True)
check("e2e: agente externo -> allow (sin frenos de Nova)", s.get("decision") == "allow", s)
sello(W8)
s = e2e(W8, "git push origin main")
check("e2e: con sello OK ya no menciona QA nivel 2", "QA NIVEL 2" not in s.get("reason", ""), s)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
