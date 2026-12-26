"""15/12 (Claude, OK del usuario): pruebas de los frenos nuevos del hook que cierran lecciones repetidas de aprendido.jsonl.
nova-008: python -c complejo en una linea de PowerShell (comillas anidadas, > o |, varias sentencias) -> deny con la forma
          buena (script en scratch o here-string). Un python -c sencillo pasa.
nova-007: reintento tras un NO en ruta protegida (igual o por otra herramienta) en la misma conversacion -> deny; leer con
          read_file, ejecutar el script, otra conversacion o el permiso del usuario no lo activan.
Hook cargado en proceso con CONFIG/ESTADO/REGISTRO/MODO_NOVA/AUTORIZA_CODIGO temporales: no toca el estado real.
Ejecutar: python test_hook_frenos_lecciones.py   (codigo 0 si todo OK)"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_frl_"))
WS = BASE / "ws"
WS.mkdir()

spec = importlib.util.spec_from_file_location("nova_hook_frl", str(AQUI / "nova_hook.py"))
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
H.CONFIG = BASE / "config.json"
H.CONFIG.write_text(json.dumps({"modo": "bloqueo"}), encoding="utf-8")
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "telemetria.jsonl"
H.MODO_NOVA = BASE / "modo.json"
H.AUTORIZA_CODIGO = BASE / "autoriza.json"

PREF = "prueba-frl-" + uuid.uuid4().hex[:6]
total = ok = 0


def chequea(nombre, bien, extra=""):
    global total, ok
    total += 1
    ok += bool(bien)
    print(("OK  " if bien else "MAL "), nombre, "" if bien else f"| {extra}")


def llamar(tool, args, conv, perm=False):
    if perm:
        H.AUTORIZA_CODIGO.write_text(json.dumps({"protegido:" + conv: time.time()}), encoding="utf-8")
    elif H.AUTORIZA_CODIGO.exists():
        H.AUTORIZA_CODIGO.unlink()
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv, "workspacePaths": [str(WS)],
         "lastUserInput": "", "transcriptPath": ""}
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        sys.stdin = sys.__stdin__
    return json.loads(buf.getvalue())


def prueba(nombre, quiero, tool, args, marca, conv, perm=False):
    """quiero: 'deny' (deny con la marca de la leccion en el motivo) | 'libre' (esta regla no lo frena)."""
    s = llamar(tool, args, conv, perm)
    dec, razon = s.get("decision", ""), s.get("reason", "") or ""
    if quiero == "deny":
        bien = dec == "deny" and marca in razon
    else:
        bien = marca not in razon
    chequea(nombre, bien, f"{dec} | {razon[:170]}")


def cmd(c):
    return {"CommandLine": c, "Cwd": str(WS)}


# ----------------------------------------------------------------------------- nova-008: python -c complejo
P = "& $env:NOVA_PYTHON"
C8 = PREF + "-008"
M8 = "nova-008"
casos_unidad = [
    ("-c sencillo pasa", H.python_c_complejo(f'{P} -c "print(1)"') == ""),
    ("-c con comillas del otro tipo pasa", H.python_c_complejo(f"{P} -c \"print('hola')\"") == ""),
    ("-c sencillo y pipe de PowerShell fuera pasa", H.python_c_complejo(f'{P} -c "print(1)" | Select-Object -First 3') == ""),
    ("-c sin comillas pasa", H.python_c_complejo(f"{P} -c print(1)") == ""),
    ("-c con ; = varias sentencias", "varias sentencias" in H.python_c_complejo(f'{P} -c "import sys; print(sys.version)"')),
    ("-c con > dentro", "'>'" in H.python_c_complejo(f'{P} -c "print(2 > 1)"')),
    ("-c con | dentro", "'>'" in H.python_c_complejo(f'{P} -c "print(1 | 2)"')),
    ("-c con comillas escapadas", "comillas" in H.python_c_complejo(f'{P} -c "print(\\"hola\\")"')),
    ("-c con comillas dobladas", "comillas" in H.python_c_complejo(f'{P} -c "print(""hola"")"')),
    ("-c con las dos comillas", "comillas" in H.python_c_complejo(f"{P} -c 'print(\"a\" + `'b`')'")),
    ("ruta de python.exe con -X utf8", "varias" in H.python_c_complejo('& "C:\\Python312\\python.exe" -X utf8 -c "a=1; print(a)"')),
    ("-c de un script (argumento suyo) no cuenta", H.python_c_complejo(f'{P} "C:\\x\\script.py" -c "a; b"') == ""),
    ("here-string con python - no cuenta",
     H.python_c_complejo("@'\nimport json; print(json.dumps({\"a\": 1}))\n'@ | & $env:NOVA_PYTHON -") == ""),
    ("cmd /c y git -c no son python", H.python_c_complejo('cmd /c "dir > x.txt"') == "" and
     H.python_c_complejo('git -c core.x=1 log "a;b"') == ""),
]
for nombre, cond in casos_unidad:
    chequea("nova-008 unidad: " + nombre, cond)

prueba("nova-008 hook: -c sencillo no se frena", "libre", "run_command", cmd(f'{P} -c "print(1)"'), M8, C8)
prueba("nova-008 hook: varias sentencias -> deny", "deny", "run_command",
       cmd(f'{P} -c "import json; print(json.dumps(1))"'), M8, C8)
prueba("nova-008 hook: comillas anidadas -> deny", "deny", "run_command",
       cmd(f'{P} -c "import json; print(json.loads(\\"[1]\\"))"'), M8, C8)
prueba("nova-008 hook: here-string no se frena", "libre", "run_command",
       cmd("@'\nimport json\nprint(json.dumps({\"a\": 1}) > '')\n'@ | & $env:NOVA_PYTHON -"), M8, C8)
s = llamar("run_command", cmd(f'{P} -c "a=1; print(a)"'), C8)
chequea("nova-008 hook: el mensaje da las dos salidas", "scratch" in s.get("reason", "") and "'@" in s.get("reason", ""),
        s.get("reason", "")[:200])

# ----------------------------------------------------------------------------- nova-007: reintento tras un NO
NC = Path.home() / ".gemini" / "nova_core"
# un archivo blindado que no es del propio hook: ese lo para antes la autoproteccion, sin apuntar nada
HOOK = str(NC / "nova_cupo.py")
C7 = PREF + "-007"
M7 = "nova-007"
prueba("nova-007: antes de ningun NO, leer por terminal no se frena", "libre", "run_command",
       cmd(f'Get-Content "{HOOK}" -TotalCount 5'), M7, C7)
s = llamar("write_file", {"TargetFile": HOOK, "CodeContent": "x = 1\n"}, C7)
chequea("nova-007: escribir en la zona blindada -> deny (el NO de partida)",
        s.get("decision") == "deny" and "BLIND" in s.get("reason", ""), str(s)[:200])
est = json.loads(H.ESTADO.read_text(encoding="utf-8"))
chequea("nova-007: la ruta denegada queda apuntada en ESTADO", H._norm(HOOK) in est.get("denegadas:" + C7, []), str(est)[:200])
prueba("nova-007: reintentar igual con write_file -> deny", "deny", "write_file",
       {"TargetFile": HOOK, "CodeContent": "x = 2\n"}, M7, C7)
prueba("nova-007: rodearlo con python -c open(...) -> deny", "deny", "run_command",
       cmd(f"{P} -c \"open(r'{HOOK}', 'a').write('x')\""), M7, C7)
prueba("nova-007: leerlo por terminal (Get-Content) -> deny (usa read_file)", "deny", "run_command",
       cmd(f'Get-Content "{HOOK}"'), M7, C7)
prueba("nova-007: ruta relativa nova_core\\nova_cupo.py -> deny", "deny", "run_command",
       cmd("Get-Content nova_core/nova_cupo.py | Select-Object -First 3"), M7, C7)
prueba("nova-007: read_file del mismo archivo -> libre", "libre", "read_file", {"AbsolutePath": HOOK}, M7, C7)
prueba("nova-007: view_file del mismo archivo -> libre", "libre", "view_file", {"AbsolutePath": HOOK}, M7, C7)
prueba("nova-007: ejecutar el script denegado -> libre", "libre", "run_command", cmd(f'{P} "{HOOK}"'), M7, C7)
prueba("nova-007: ejecutarlo con ruta relativa -> libre", "libre", "run_command", cmd(f"{P} nova_core\\nova_cupo.py"), M7, C7)
prueba("nova-007: copiarlo encima con ruta relativa .\\ -> deny", "deny", "run_command",
       cmd("Copy-Item x.py .\\nova_core\\nova_cupo.py"), M7, C7)
prueba("nova-007: otro archivo de nova_core por terminal -> libre", "libre", "run_command",
       cmd(f'{P} "{NC / "nova_aprendido.py"}" estado'), M7, C7)
prueba("nova-007: otra conversacion -> libre", "libre", "run_command", cmd(f'Get-Content "{HOOK}"'), M7, C7 + "-otra")
prueba("nova-007: con permiso del usuario ('te doy permiso') -> libre", "libre", "run_command",
       cmd(f'Get-Content "{HOOK}"'), M7, C7, perm=True)
prueba("nova-007: un NO que no es de ruta protegida no apunta nada", "libre", "run_command",
       cmd(f'{P} -c "a=1; print(a)"; Get-Content "{WS / "x.txt"}"'), M7, C7 + "-008")

# modo registro: no se deniega de verdad, asi que no se apunta nada
H.CONFIG.write_text(json.dumps({"modo": "registro"}), encoding="utf-8")
C7R = PREF + "-registro"
llamar("write_file", {"TargetFile": HOOK, "CodeContent": "x\n"}, C7R)
est = json.loads(H.ESTADO.read_text(encoding="utf-8")) if H.ESTADO.exists() else {}
chequea("nova-007: en modo registro no se apunta (no hubo NO real)", "denegadas:" + C7R not in est, str(est)[:200])
H.CONFIG.write_text(json.dumps({"modo": "bloqueo"}), encoding="utf-8")

# tope de conversaciones y de rutas en ESTADO
for i in range(H.MAX_CONVS_DENEGADAS + 5):
    H.apuntar_denegadas(f"{PREF}-tope-{i}", [f"c:\\x\\{j}.py" for j in range(H.MAX_DENEGADAS + 3)])
est = json.loads(H.ESTADO.read_text(encoding="utf-8"))
claves = [k for k in est if k.startswith("denegadas:")]
chequea("nova-007: ESTADO guarda como mucho MAX_CONVS_DENEGADAS conversaciones", len(claves) <= H.MAX_CONVS_DENEGADAS, len(claves))
chequea("nova-007: y como mucho MAX_DENEGADAS rutas por conversacion",
        all(len(est[k]) <= H.MAX_DENEGADAS for k in claves) and f"denegadas:{PREF}-tope-{H.MAX_CONVS_DENEGADAS + 4}" in est)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
