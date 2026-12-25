"""19/12 (Claude): atasco "dependencia_falta" (atascos.json + nova_atascos.py). Salidas como `No module named X`,
ModuleNotFoundError, "is not recognized as the name of a cmdlet", "no se reconoce como nombre de un cmdlet" o
"command not found" -> [ATASCO]: falta X, NO la instales a escondidas ni uses otro python; pide permiso al usuario para
instalarla en nova_env; si eres subagente, devuelvelo como BLOQUEO. Ejecutar: python test_nova_atascos_dependencia.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nova_atascos as na  # noqa: E402

BASE = Path(tempfile.mkdtemp(prefix="nova_dep_"))
na.ESTADO = BASE / "estado.json"
total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def det(salida, herr="run_command", cmd="& $env:NOVA_PYTHON -m pytest -q"):
    return na.detectar_en_salida(salida, herr, cmd)


# ---- deteccion: una por una las senales pedidas ----
CASOS = [
    ("python -m", "C:\\x\\nova_env\\Scripts\\python.exe: No module named pytest\r\nEXIT_CODE=1", "pytest"),
    ("ModuleNotFoundError", "Traceback (most recent call last):\n  File \"a.py\", line 1, in <module>\n    import yaml\n"
                            "ModuleNotFoundError: No module named 'yaml'", "yaml"),
    ("submodulo -> paquete raiz", "ModuleNotFoundError: No module named 'requests.adapters'", "requests"),
    ("cmdlet EN", "pytest : The term 'pytest' is not recognized as the name of a cmdlet, function, script file, or "
                  "operable program.", "pytest"),
    ("cmdlet ES", "pytest : El término 'pytest' no se reconoce como nombre de un cmdlet, función, archivo de script "
                  "o programa ejecutable.", "pytest"),
    ("command not found", "bash: line 1: jq: command not found", "jq"),
    ("cmd.exe EN", "'ffmpeg' is not recognized as an internal or external command,", "ffmpeg"),
    ("cmd.exe ES", "'ffmpeg' no se reconoce como un comando interno o externo,", "ffmpeg"),
]
for nombre, salida, pkg in CASOS:
    d = det(salida)
    check(f"detecta {nombre}", d and d["tipo"] == "dependencia" and d["id"] == "dependencia_falta" and f"dependencia {pkg} " in d["que"], d)
    if d:
        check(f"  linea [ATASCO] de {nombre}: nombra {pkg}, NO instalar a escondidas, pedir permiso al usuario, BLOQUEO",
              d["linea"].startswith("[ATASCO]") and f"dependencia {pkg}." in d["linea"] and "NO la instales a escondidas" in d["linea"]
              and "otro python" in d["linea"] and "permiso al usuario" in d["linea"] and "nova_env" in d["linea"]
              and f"-m pip install {pkg}" in d["linea"] and "BLOQUEO" in d["linea"], d["linea"][:300])

# ---- lo que NO es atasco ----
check("salida normal de pytest no salta", det("============ 32 passed in 0.12s ============") is None)
check("leer un archivo que HABLA de 'No module named' (cat/select-string) no salta",
      det("No module named pytest", cmd="Get-Content notas.txt") is None and det("No module named pytest", cmd="Select-String -Path x -Pattern 'No module'") is None)
check("Get-Command (comprobar si existe) no salta", det("The term 'pytest' is not recognized as the name of a cmdlet",
                                                       cmd="Get-Command pytest -ErrorAction SilentlyContinue") is None)
check("view_file/read_file no vigilados", det("No module named pytest", herr="view_file", cmd="") is None)
check("denegado por NUESTRO hook no es atasco (ignorar_si)", det("tool call denied by pre-tool hook: No module named pytest") is None)

# ---- ciclo completo: pre_linea sobre el transcript inventado de un tester, con estado aislado ----
import charlas_inventadas  # noqa: E402

FIX = Path(charlas_inventadas.tester_sin_pytest(BASE / "tester.jsonl"))
conv = "prueba-dep-tester01-0001"
EV: list[dict] = []
linea = na.pre_linea({"conversationId": conv, "transcriptPath": str(FIX)}, EV.append)
check("tester real: [ATASCO] falta pytest en la PRIMERA invocacion tras el fallo",
      linea.startswith("[ATASCO] PARA: falta la dependencia pytest."), linea[:160])
check("tester real: telemetria atasco_detectado tipo dependencia",
      any(e.get("decision") == "atasco_detectado" and e.get("tipo") == "dependencia" for e in EV), EV)
linea2 = na.pre_linea({"conversationId": conv, "transcriptPath": str(FIX)}, EV.append)
check("tester real: la siguiente invocacion lleva la linea CORTA (no repite el parrafo largo)",
      linea2.startswith("[ATASCO] sigue pendiente: falta la dependencia pytest"), linea2[:160])
check("tipo 'dependencia' es bloqueante (exige pedir OK en el Stop) pero no congela escrituras",
      na.es_bloqueante({"tipo": "dependencia"}) and na.deny_entregable(conv, "write_file", {"TargetFile": str(BASE / "x.md")}, None) == "")
check("un atasco bloqueante de otro tipo SI sigue congelando escrituras (no se rompio deny_entregable)",
      "PARA:" in (lambda e: (e.update({"x": {"pendiente": {"que": "captcha", "tipo": "captcha", "hora": 0, "lineas": 1, "extracto": "", "herramienta": ""},
                                                           "offset": 0, "cola": [], "contador": {}, "primero": [], "sandbox_denegado": None}}),
                             na._guardar(e), na.deny_entregable("x", "write_file", {"TargetFile": str(BASE / "y.md")}, None))[-1])({}))

# Stop: sin pedir permiso -> forzado; pidiendo permiso -> se limpia
texto_sin = "He informado al agente principal sobre la ausencia de pytest en el entorno."
texto_con = "BLOQUEO: falta pytest en nova_env. ¿Me das permiso para instalarlo con pip? Espero tu OK."
tp_sin = BASE / "sin.jsonl"
tp_con = BASE / "con.jsonl"
filas = [json.loads(x) for x in FIX.read_text(encoding="utf-8").splitlines() if x.strip()]
for tp, txt in ((tp_sin, texto_sin), (tp_con, texto_con)):
    f2 = filas[:-1] + [dict(filas[-1], content=txt)]
    tp.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in f2), encoding="utf-8")
for etiqueta, tp, esperado in (("sin pedir permiso", tp_sin, "continue"), ("pidiendo permiso", tp_con, "")):
    cv = "prueba-dep-" + etiqueta.split()[0]
    na.pre_linea({"conversationId": cv, "transcriptPath": str(tp)}, EV.append)
    s = na.cerrar_en_stop({"conversationId": cv, "transcriptPath": str(tp)}, EV.append)
    check(f"Stop {etiqueta}: {'fuerza continue' if esperado else 'deja cerrar'}", s.get("decision", "") == esperado, s)

print(f"\n{ok}/{total} OK")
shutil.rmtree(BASE, ignore_errors=True)
sys.exit(0 if ok == total else 1)
