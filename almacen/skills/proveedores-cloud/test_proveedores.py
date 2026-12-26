"""Tests de proveedores.py (sin pytest obligatorio: tambien se ejecuta con python)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import proveedores  # noqa: E402

SCRIPT = AQUI / "proveedores.py"
FALLOS = []


def check(nombre, cond):
    print(("OK   " if cond else "FALLA"), nombre)
    if not cond:
        FALLOS.append(nombre)


def cli(*args):
    r = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8",
                       env={"PYTHONIOENCODING": "utf-8", "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")})
    return r.returncode, r.stdout


reg = proveedores.cargar_registro()
check("registro: 24 proveedores con ids unicos", len(reg) == 24)
check("registro: ninguno aprobado (lo decide el usuario)", all(p["estado"] == "investigado" for p in reg.values()))
campos = {"id", "nombre", "estado", "pentest_propio", "aviso_previo", "contacto_aviso", "prohibido", "fecha"}
check("registro: todos con los campos obligatorios", all(campos <= set(p) for p in reg.values()))
check("registro: sin rutas de ningun equipo", ":\\" not in proveedores.REGISTRO.read_text(encoding="utf-8"))

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    (t / "render.yaml").write_text("services: []\n", encoding="utf-8")
    (t / "package.json").write_text(json.dumps({"dependencies": {"@supabase/supabase-js": "^2"}}), encoding="utf-8")
    (t / "src").mkdir()
    (t / "src" / "app.js").write_text("const u = 'https://miapp.vercel.app/api';\n", encoding="utf-8")
    (t / "Dockerfile").write_text("FROM node\n", encoding="utf-8")
    # Debe ignorarse
    (t / "node_modules").mkdir()
    (t / "node_modules" / "x.js").write_text("https://x.koyeb.app", encoding="utf-8")
    h, pistas = proveedores.detectar(t)
    check("detecta render por render.yaml", "render" in h)
    check("detecta supabase por package.json", "supabase" in h)
    check("detecta vercel por URL *.vercel.app", "vercel" in h)
    check("Dockerfile solo es pista", any("Dockerfile" in p for p in pistas) and "docker" not in h)
    check("ignora node_modules", "koyeb" not in h)
    code, out = cli("detectar", str(t))
    check("todo en registro -> codigo 0", code == 0)
    check("salida lista estado de render", "render" in out and "INVESTIGADO" in out)
    check("la salida no vuelca contenido de archivos", "https://miapp" not in out)

with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    (t / "supabase").mkdir()
    (t / "config.py").write_text("DB = 'https://abc.koyeb.app'\nS3 = 'bucket.s3.amazonaws.com'\n", encoding="utf-8")
    code, out = cli("detectar", str(t))
    check("proveedor desconocido -> codigo 1", code == 1)
    check("desconocido marcado para investigar", "DESCONOCIDO: investigar antes de tocar -> koyeb" in out)
    check("carpeta supabase/ detectada", "supabase" in out)
    check("amazonaws detectado como aws", "aws" in out)

with tempfile.TemporaryDirectory() as t:
    code, out = cli("detectar", t)
    check("carpeta vacia -> codigo 0", code == 0 and "Sin proveedores" in out)

check("carpeta inexistente -> codigo 2", cli("detectar", str(AQUI / "no_existe_xyz"))[0] == 2)
check("no existe subcomando aprobar", cli("aprobar", "render")[0] == 2)

print(f"\n{'TODO OK' if not FALLOS else 'FALLOS: ' + str(len(FALLOS))}")
sys.exit(1 if FALLOS else 0)
