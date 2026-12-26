"""15/12 (Claude, fase A6): pruebas del marcador de QA nivel 2 EN CURSO (nivel2.n2_en_curso) y de las dos puertas que lo
respetan: el Stop (nova_hook_turno.revisar_qa_n2_en_curso) y la publicacion (nova_hook.puerta_qa_n2).
Todo en carpetas temporales (NOVA_QA_SALIDA, config, estado y telemetria aislados). Sin red. Ejecutar: python test_hook_qa_n2_fondo.py"""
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
BASE = Path(tempfile.mkdtemp(prefix="nova_qa2_fondo_"))
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_hook_turno as ht  # noqa: E402

spec = importlib.util.spec_from_file_location("nova_hook_qa2_fondo", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
CONFIG = BASE / "config.json"
H.CONFIG = CONFIG
H.REGISTRO = BASE / "telemetria_hook.jsonl"
H.ESTADO = BASE / "estado_hook.json"
EV_H: list[dict] = []
H.apuntar = EV_H.append

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
ht.avisar_voz = lambda d: None
ht.informe_orquestador = lambda d, m: None
CONF = {"atascos": False}
ht._conf_hooks = lambda: dict(CONF)
# solo se prueba esta puerta: el resto de la cadena se anula
for nombre in ("revisar_leccion", "revisar_bufer", "revisar_autonomia", "revisar_visual", "revisar_qa", "revisar_qa_n3",
               "revisar_qa_n3_cierre", "revisar_compilado", "revisar_verificacion"):
    setattr(ht, nombre, (lambda *a, **k: {}))

total = ok = 0
n_conv = [0]


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {str(extra)[:600]}")


def git(carpeta, *a):
    return subprocess.run(["git", "-C", str(carpeta), "-c", "user.name=t", "-c", "user.email=t@t.t", *a],
                          check=True, capture_output=True, text=True).stdout


def proyecto(nombre):
    p = BASE / nombre
    (p / ".git").mkdir(parents=True)
    (p / "qa.json").write_text(json.dumps({"nombre": nombre, "partes": [{"nombre": "api", "tipo": "servicio", "carpetas": ["src"]}]}), encoding="utf-8")
    return p


def salida(p) -> Path:
    s = BASE / "salida" / Path(p).name
    s.mkdir(parents=True, exist_ok=True)
    os.environ["NOVA_QA_SALIDA"] = str(s)
    return s


def marcador(p, pid=None, ts=None, de=None, partes=("api", "web")):
    """Escribe el marcador de en curso del proyecto `p` (con `de` = otro proyecto, para probar que no cuenta)."""
    ruta = salida(p) / ".qa_sello_n2.en_curso.json"
    ruta.write_text(json.dumps({"proyecto": str(de or p), "pid": os.getpid() if pid is None else pid, "hora": "2026-12-15T10:05:00",
                                "ts": time.time() if ts is None else ts, "partes": list(partes)}), encoding="utf-8")
    return ruta


def quitar(p):
    (salida(p) / ".qa_sello_n2.en_curso.json").unlink(missing_ok=True)


def pid_muerto() -> int:
    h = subprocess.Popen([sys.executable, "-c", "pass"])
    h.wait()
    return h.pid


def transcript(final, comandos=(), codigo=()) -> str:
    n_conv[0] += 1
    f = BASE / f"t{n_conv[0]}.jsonl"
    filas = [{"type": "USER_INPUT", "step_index": 1, "content": "termina"},
             {"type": "PLANNER_RESPONSE", "content": "Voy a validar."}]
    for c in comandos:
        filas.append({"type": "PLANNER_RESPONSE", "content": "", "tool_calls": [{"name": "run_command", "args": c}]})
    for r in codigo:
        filas.append({"type": "PLANNER_RESPONSE", "content": "", "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": r}}]})
    filas.append({"type": "PLANNER_RESPONSE", "content": final})
    f.write_text("\n".join(json.dumps(x) for x in filas), encoding="utf-8")
    return str(f)


def stop(final, conv, ws=None, pedido="termina", **kw):
    return ht.stop({"transcriptPath": transcript(final, **kw), "conversationId": conv, "lastUserInput": pedido,
                    "workspacePaths": [str(P)] if ws is None else ws})


def decisiones(conv):
    return [e.get("decision") for e in EVENTOS if str(e.get("conv", "")) == conv[:8]]


P = proyecto("proyecto")
OTRO = proyecto("otro")
n2 = ht._cargar_nivel2()

# --- 1) el nombre lo cubre el candado de sellos
sys.path.insert(0, str(AQUI))
import nova_qa_candado as C  # noqa: E402
check("es_sello reconoce el nombre del marcador", C.es_sello(n2.NOMBRE_EN_CURSO_N2) and C.es_sello("C:\\x\\" + n2.NOMBRE_EN_CURSO_N2), n2.NOMBRE_EN_CURSO_N2)
check("el nombre es .qa_sello_n2.en_curso.json", n2.NOMBRE_EN_CURSO_N2 == ".qa_sello_n2.en_curso.json")

# --- 2) n2_en_curso: vivo, muerto, caducado, otro proyecto
salida(P)
check("sin marcador: None", n2.n2_en_curso(P) is None)
marcador(P)
m = n2.n2_en_curso(P)
check("marcador vivo (pid propio): lo devuelve", m is not None and m["pid"] == os.getpid() and m["partes"] == ["api", "web"], m)
ruta_m = marcador(P, pid=pid_muerto())
check("pid inexistente: None", n2.n2_en_curso(P) is None)
check("un marcador muerto NO se borra desde el hook", ruta_m.is_file())
marcador(P, ts=time.time() - 4 * 3600)
check("caducado (4 h): None", n2.n2_en_curso(P) is None)
marcador(P, ts=time.time() - 2 * 3600)
check("de hace 2 h con pid vivo: sigue vivo", n2.n2_en_curso(P) is not None)
marcador(P, de=OTRO)
check("marcador de OTRO proyecto: no cuenta", n2.n2_en_curso(P) is None)
ruta_m.write_text("no es json", encoding="utf-8")
check("marcador ilegible: None sin lanzar", n2.n2_en_curso(P) is None)
check("el pid vivo no mata el proceso de prueba (pid propio sigue vivo)", n2._pid_vivo(os.getpid()) is True and n2._pid_vivo(0) is False and n2._pid_vivo("x") is False)

# --- 3) Stop: "hecho" con marcador vivo -> continue
marcador(P)
conv = "fondo-prueba-1"
s = stop("Todo hecho, listo para entregar.", conv)
check("'hecho' con QA n2 vivo: continue", s.get("decision") == "continue" and "[HOOK NOVA · QA]" in s.get("reason", ""), s)
r = s.get("reason", "")
HM = n2._hhmm(n2.n2_en_curso(P))
check("el motivo trae proyecto, partes, hora, EN CURSO y --estado", "proyecto" in r and "api, web" in r and f"desde {HM}" in r
      and "QA nivel 2 EN CURSO" in r and "--estado" in r and "manage_task" in r, r)
check("telemetria qa2_en_curso_continue", "qa2_en_curso_continue" in decisiones(conv), decisiones(conv))
s = stop("Cambio hecho. QA nivel 2 EN CURSO, te aviso al acabar.", "fondo-prueba-2")
check("'QA nivel 2 EN CURSO' (honesto): pasa", s == {} and "qa2_en_curso_avisado" in decisiones("fondo-prueba-2"), (s, decisiones("fondo-prueba-2")))
s = stop("Cambio hecho. QA nivel 2 OK, pero queda EN CURSO la otra parte.", "fondo-prueba-3")
check("'QA nivel 2 OK' + EN CURSO: continue", s.get("decision") == "continue", s)
s = stop("Ya esta, el nivel 2 superado.", "fondo-prueba-3b")
check("'nivel 2 superado' sin cierre explicito: continue", s.get("decision") == "continue", s)
s = stop("Sigo trabajando en el siguiente modulo.", "fondo-prueba-4")
check("sin cierre: {}", s == {}, s)
s = stop("Aun no esta terminado, falta el QA nivel 2.", "fondo-prueba-4b")
check("cierre negado: {}", s == {}, s)

# --- 4) la cuarta vez se suelta
conv = "fondo-prueba-5"
res = [stop("Hecho.", conv, pedido="pedido repetido") for _ in range(4)]
check("3 veces continue y a la cuarta se suelta", [x.get("decision") for x in res] == ["continue"] * 3 + [None] and res[3] == {}, res)
check("telemetria qa2_en_curso_soltada", "qa2_en_curso_soltada" in decisiones(conv), decisiones(conv))
check("otro mensaje del usuario vuelve a frenar", stop("Hecho.", conv, pedido="otro pedido").get("decision") == "continue")

# --- 5) sin marcador / muerto / otro proyecto: {}
quitar(P)
check("sin marcador: {}", stop("Todo hecho.", "fondo-prueba-6") == {})
marcador(P, pid=pid_muerto())
check("marcador muerto: {}", stop("Todo hecho.", "fondo-prueba-7") == {})
marcador(P, de=OTRO)
check("marcador de otro proyecto: {}", stop("Todo hecho.", "fondo-prueba-8") == {})

# --- 6) raices: solo por --proyecto del comando; codigo escrito; cwd
marcador(P)
for i, cmd in enumerate([
        {"CommandLine": json.dumps(f'& $env:NOVA_PYTHON "qa.py" nivel2 --proyecto "{P}" --parte api')},
        json.dumps({"CommandLine": json.dumps(f'& $env:NOVA_PYTHON qa.py nivel2 --proyecto "{P}"')}),
        {"CommandLine": f"python nivel2.py --proyecto {P} --json" if " " not in str(P) else f'python nivel2.py --proyecto "{P}" --json'},
        {"CommandLine": f"python qa.py nivel2 --proyecto '{P}'"}]):
    s = stop("Hecho.", f"fondo-cmd-{i}-xx", ws=[], comandos=[cmd])
    check(f"raiz solo del --proyecto del comando ({i})", s.get("decision") == "continue", s)
s = stop("Hecho.", "fondo-cmd-9-xx", ws=[], comandos=[{"CommandLine": f'python qa.py nivel1 --proyecto "{P}"'}])
check("un comando nivel1 no aporta raiz", s == {}, s)
s = stop("Hecho.", "fondo-cwd-xx", ws=[], codigo=[str(P / "src" / "a.py")])
check("raiz por el codigo escrito en la conversacion", s.get("decision") == "continue", s)
s = ht.stop({"transcriptPath": transcript("Hecho."), "conversationId": "fondo-cwd2-xx", "lastUserInput": "x", "workspacePaths": [], "cwd": str(P)})
check("raiz por cwd", s.get("decision") == "continue", s)
s = stop("Hecho.", "fondo-otra-xx", ws=[str(BASE)])
check("raiz sin marcador (workspace ajeno): {}", s == {}, s)

# --- 7) apagado
CONF["qa_puerta_n2_fondo"] = False
check("qa_puerta_n2_fondo=false: apagada", stop("Todo hecho.", "fondo-off-xx") == {})
CONF.pop("qa_puerta_n2_fondo")
check("sin la clave: activa", stop("Todo hecho.", "fondo-on-xxx").get("decision") == "continue")
check("transcript inexistente: {}", ht.revisar_qa_n2_en_curso({"transcriptPath": str(BASE / "no.jsonl"), "conversationId": "x"}) == {})
quitar(P)

# --- 8) puerta de publicacion
REALES: list[str] = []


def cfg(**kw):
    CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": False, "proyectos_reales": list(REALES), **kw}), encoding="utf-8")
    H._CACHE_REAL.clear()


def nuevo(nombre):
    origen, w = BASE / f"{nombre}_origen.git", BASE / nombre
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origen)], check=True)
    (w / "src").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(w)], check=True)
    (w / "src" / "a.py").write_text("print(1)\n", encoding="utf-8")
    (w / "qa.json").write_text(json.dumps({"nombre": nombre, "partes": [{"nombre": "api", "tipo": "servicio", "carpetas": ["src"]}]}), encoding="utf-8")
    git(w, "add", "-A")
    git(w, "commit", "-q", "-m", "init")
    git(w, "remote", "add", "origin", str(origen))
    git(w, "push", "-q", "origin", "main")
    git(w, "remote", "set-head", "origin", "main")
    (w / "src" / "a.py").write_text("print(2)\n", encoding="utf-8")
    git(w, "commit", "-q", "-am", "cambio")
    REALES.append(str(w))
    return w


def puerta(w, comando):
    salida(w)
    H._CACHE_REAL.clear()
    return H.puerta_qa_n2(comando, {"Cwd": str(w)})


W = nuevo("pub")
cfg(qa_puerta_n2=True)
quitar(W)
m0 = puerta(W, "git push origin main")
check("sin marcador sigue como antes (SIN SELLO)", m0.startswith("QA NIVEL 2 SIN SELLO"), m0)
marcador(W)
HM = n2._hhmm(n2.n2_en_curso(W))
m1 = puerta(W, "git push origin main")
check("marcador vivo: force_ask con el texto acordado",
      m1.startswith(f"QA NIVEL 2 EN CURSO en 'pub' (desde {HM}): espera al aviso de fin de la tarea en segundo plano y comprueba que da OK antes de publicar en 'main'."), m1)
check("telemetria qa_n2_en_curso", any(e.get("decision") == "qa_n2_en_curso" for e in EV_H), EV_H[-3:])
check("gh pr create tambien", "EN CURSO" in puerta(W, "gh pr create --base main --fill"))
check("rama no compartida: pasa", puerta(W, "git push origin nova/x") == "")
cfg(qa_puerta_n2=False)
check("qa_puerta_n2=false: ni marcador vivo pregunta", puerta(W, "git push origin main") == "")
cfg(qa_puerta_n2=True)
marcador(W, pid=pid_muerto())
check("marcador muerto: vuelve al SIN SELLO", puerta(W, "git push origin main").startswith("QA NIVEL 2 SIN SELLO"))
marcador(W, de=OTRO)
check("marcador de otro proyecto: vuelve al SIN SELLO", puerta(W, "git push origin main").startswith("QA NIVEL 2 SIN SELLO"))
quitar(W)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
