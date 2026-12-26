"""19/12 (Claude, ARREGLO 6): python/py/pythonw CON RUTA que no es el de nova_env ni un venv del proyecto -> deny
(caso real 13:52:28, conv 7eb438f9: `& "...\\AppData\\Local\\Python\\bin\\python.exe" -m pytest -q` pasaba como auto_approve).
Ejecutar: python test_hook_python_ruta.py   (codigo 0 si todo OK)"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_hook as h  # noqa: E402

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def dec(cmd, modo="encargo"):
    return h.regla_contenido("run_command", {"CommandLine": cmd}, "prueba-py-ruta", modo, "")


# 20/12 (Claude): rutas por variable, nunca con el usuario de un equipo a fuego (el Doctor las marca como ajenas)
SIS = str(Path.home() / "AppData" / "Local" / "Python" / "bin" / "python.exe")
OTRO = Path.home().parent / "usuario_prueba"  # otro usuario de Windows inventado
NOVA = str(Path.home() / ".gemini" / "nova_env" / "Scripts" / "python.exe")

# ---- se deniegan
d, m = dec(f'& "{SIS}" -m pytest -q')
check("caso real: python del sistema con ruta -> deny", d == "deny", (d, m))
check("el mensaje manda a NOVA_PYTHON y a uv run, y pide permiso", "NOVA_PYTHON" in m and "uv run" in m and "permiso" in m, m)
for nombre, cmd in [
    ("sin &, entre comillas", f'"{SIS}" -m pytest -q'),
    ("comillas simples", f"& '{SIS}' -m pytest -q"),
    ("tras ; ", f'cd C:\\x; & "{SIS}" x.py'),
    ("tras &&", f'cd C:\\x && "{SIS}" x.py'),
    ("pythonw", r'& "C:\Python312\pythonw.exe" x.py'),
    ("py.exe con ruta", r'& "C:\Windows\py.exe" -3 x.py'),
    ("python3.13.exe en Programs", f'& "{OTRO / "AppData" / "Local" / "Programs" / "Python" / "Python313" / "python3.13.exe"}" x.py'),
    ("cmd /c", r'cmd /c "C:\Python312\python.exe" x.py'),
    ("Start-Process", r'Start-Process "C:\Python312\python.exe" -ArgumentList x.py'),
    ("sin comillas ni espacios", r"C:\Python312\python.exe x.py"),
    ("barras /", "& 'C:/Python312/python.exe' x.py"),
]:
    check(f"deny: {nombre}", dec(cmd)[0] == "deny", dec(cmd))
check("tambien en modo charla", dec(f'& "{SIS}" x.py', modo="charla")[0] == "deny")

# ---- se permiten (no deben pasar por este freno)
def no_es_este(cmd):
    d, m = dec(cmd)
    return not (d == "deny" and "no es el de Nova" in m)

for nombre, cmd in [
    ("nova_env con ruta", f'& "{NOVA}" "{Path(__file__).name}"'),
    ("$env:NOVA_PYTHON", '& $env:NOVA_PYTHON "x.py"'),
    ("PYTHON_NOVA del equipo", f'& "{h.PYTHON_NOVA}" x.py'),
    ("uv run", "uv run --with pytest pytest -q"),
    ("uv run con python", "uv run --with-requirements requirements.txt python x.py"),
    (".venv del proyecto", r'& "G:\nube\Proyectos\app\.venv\Scripts\python.exe" -m pytest -q'),
    ("venv relativo", r".\.venv\Scripts\python.exe -m pytest -q"),
    ("venv en LOCALAPPDATA\\venvs", f'& "{OTRO / "AppData" / "Local" / "venvs" / "app" / "Scripts" / "python.exe"}" x.py'),
    ("venv con barras", "& 'C:/work/app/venv/Scripts/python.exe' x.py"),
    ("python.exe solo como argumento (Test-Path)", f'Test-Path "{SIS}"'),
    ("python.exe como argumento de where", r'Get-Command "C:\Python312\python.exe"'),
    ("git status", "git status"),
]:
    check(f"no lo frena este freno: {nombre}", no_es_este(cmd), dec(cmd))
check("python a secas sigue con su mensaje propio", "a secas" in dec("python x.py")[1])
check("python_con_ruta_ajeno('') = ''", h.python_con_ruta_ajeno("") == "")

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
