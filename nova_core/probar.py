"""Ejecuta los tests de Nova sobre una instalacion de mentira, en Windows, macOS y Linux.

Copia el repositorio a un HOME temporal con la misma forma que una instalacion (~/.gemini/nova_core, antigravity/scripts...)
y lanza alli cada archivo de tests, varios a la vez. Nunca toca la Nova instalada: HOME, USERPROFILE, APPDATA,
LOCALAPPDATA, TEMP y las carpetas XDG apuntan al temporal.

    python nova_core/probar.py                       (todo)
    python nova_core/probar.py nova_hook limpieza    (solo los archivos cuyo nombre lleve eso)
    python nova_core/probar.py --dejar               (no borra el temporal, para mirarlo)
Con NOVA_PROBAR_HERRAMIENTAS=<carpeta> (o _SCRIPTS, _SKILLS...) esa carpeta se coge de otra copia del repositorio.
Hace falta pytest en el Python que lo lanza.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
A_DONDE = {"nova_core": "nova_core", "scripts": "antigravity/scripts", "automatizaciones": "antigravity/automatizaciones", "herramientas": "antigravity/herramientas",
           "agents": "config/agents", "skills": "config/skills", "clonador": "antigravity/clonador", "almacen": "antigravity/almacen"}
A_LA_VEZ = max(2, min(8, (os.cpu_count() or 2) // 2))
LENTOS = ("reescritura_ramas", "ciclo_prod", "ortografia_word", "redactar_inventados", "hook_modos", "proyecto_real", "hook_casos",
          "atascos", "qa_candado", "modo_arreglo", "qa_n2", "produccion", "alcance", "redactar")  # primero, para no acabar esperandolos
TOPE_ARCHIVO = 150_000  # cada test copia su HOME: lo pesado de herramientas/ y almacen/ no hace falta
TOPE_S = 300
INICIO = time.time()
# Cambian el Windows de verdad aunque el HOME sea de mentira (variables de usuario, Inicio, accesos directos, procesos): el
# hook de turno lanza el Doctor en segundo plano y este, a nova_doctor.ps1. En la copia de pruebas quedan vacios.
FUERA_DEL_HOME = ("nova_doctor.ps1", "nova_python.ps1", "session_guard.ps1", "nova_ollama_modelos.ps1")


def variables_usuario() -> dict:
    """Las variables de usuario de Windows, para comprobar que los tests no las tocan. Se comparan; nunca se imprimen los valores."""
    if sys.platform != "win32":
        return {}
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        return {n: v for n, v, _ in (winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1]))}


def cerrar_restos(base: Path) -> None:
    """Lo que un test dejo en segundo plano: solo procesos que llevan ESTA carpeta temporal en su orden."""
    try:
        import psutil
    except ImportError:
        return
    for p in psutil.process_iter(["create_time"]):  # solo los nacidos con la bateria: leer la orden de todos tarda mucho
        try:
            if p.pid != os.getpid() and (p.info["create_time"] or 0) >= INICIO and base.name in " ".join(p.cmdline()):
                p.kill()
        except psutil.Error:
            pass


def borrar(base: Path) -> None:
    """Borra el temporal entero: los objetos de git son de solo lectura y en Windows rmtree los dejaba (carpetas acumuladas)."""
    def forzar(accion, ruta, _error):
        try:
            os.chmod(ruta, 0o700)
            accion(ruta)
        except OSError:
            pass
    larga = "\\\\?\\" + str(base) if sys.platform == "win32" else str(base)  # rutas de mas de 260 caracteres
    shutil.rmtree(larga, **({"onexc": forzar} if sys.version_info >= (3, 12) else {"onerror": forzar}))


def ligero(carpeta: str, nombres: list[str]) -> set[str]:
    fuera = set()
    for n in nombres:
        p = Path(carpeta, n)
        if n in ("__pycache__", "node_modules", ".git") or p.is_file() and n != "panel_base.html" and (
                p.stat().st_size > TOPE_ARCHIVO and p.suffix != ".py" or p.suffix.lower() in (".png", ".jpg", ".webp", ".html", ".css", ".svg")):
            fuera.add(n)
    return fuera


def montar(casa: Path) -> Path:
    gemini = casa / ".gemini"
    for origen, destino in A_DONDE.items():
        desde = Path(os.environ.get(f"NOVA_PROBAR_{origen.upper()}") or RAIZ / origen)
        if desde.is_dir():
            shutil.copytree(desde, gemini / destino, ignore=ligero if origen != "nova_core" else shutil.ignore_patterns("__pycache__"))
    (gemini / "config").mkdir(exist_ok=True)
    for f in ("GEMINI.md", "AYUDA.md"):
        if (RAIZ / f).is_file():
            shutil.copy2(RAIZ / f, gemini / "config" / f)
    for d in ("antigravity/memory/registros", "antigravity/scratch", "antigravity/temporal", "antigravity/documentos_generados",
              "antigravity/proyectos"):
        (gemini / d).mkdir(parents=True, exist_ok=True)
    guiones = gemini / "antigravity/scripts"
    for f in [*(guiones / n for n in FUERA_DEL_HOME), *guiones.glob("*.vbs")]:
        if f.is_file():
            f.write_text("", encoding="utf-8")
    doctor = guiones / "nova_doctor.py"
    if doctor.is_file():  # uno falso: ningun test lanza el de verdad (test_doctor_aislado lo coge de NOVA_REPO)
        doctor.write_text("# Doctor falso de las pruebas: no repara nada\n", encoding="utf-8")
    # mantenimiento diario ya hecho: si no, cada turno de prueba lanzaria un Doctor reparando
    (gemini / "antigravity/memory/actualizacion_disponible.json").write_text('{"hay": false}', encoding="utf-8")
    return gemini


def entorno(casa: Path, tmp: Path) -> dict:
    e = {k: v for k, v in os.environ.items() if not re.match(r"(?i)(NOVA|GEMINI|GOOGLE|GROQ|OPENROUTER|GAMMA|TRELLO)_", k) or k == "NOVA_LISTA_PRIVADA"}
    tmp.mkdir(parents=True, exist_ok=True)
    e.update(HOME=str(casa), USERPROFILE=str(casa), APPDATA=str(casa / "AppData/Roaming"), LOCALAPPDATA=str(casa / "AppData/Local"),
             XDG_CONFIG_HOME=str(casa / ".config"), XDG_DATA_HOME=str(casa / ".local/share"), TEMP=str(tmp), TMP=str(tmp),
             TMPDIR=str(tmp), PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", NOVA_PYTHON=sys.executable, NOVA_DOCTOR_SIN_PS="1",
             GIT_CONFIG_GLOBAL=str(casa / ".gitconfig"), GIT_CONFIG_NOSYSTEM="1")
    # el navegador de Playwright es del equipo, no del HOME: solo se lee
    navegadores = {"win32": Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright", "darwin": Path.home() / "Library/Caches/ms-playwright"}
    e.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(navegadores.get(sys.platform, Path.home() / ".cache/ms-playwright")))
    # sin esto, con LOCALAPPDATA de mentira, `py` y uv no ven ningun Python, descargan uno y lo apuntan en el registro de verdad
    e.update(PYTHON_MANAGER_AUTOMATIC_INSTALL="false", UV_PYTHON_DOWNLOADS="never", UV_PYTHON_INSTALL_REGISTRY="0", NOVA_PRUEBAS="1", NOVA_REPO=str(RAIZ),
             PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""))
    if os.name == "nt":
        e["HOMEDRIVE"], e["HOMEPATH"] = os.path.splitdrive(str(casa))
    return e


def uno(archivo: Path, base: Path, plantilla: Path) -> tuple[Path, int, str, float]:
    """Cada archivo de tests con su propio HOME: los estados que escriben no se pisan entre si."""
    casa = base / archivo.stem / "casa"
    shutil.copytree(plantilla, casa)
    t = time.time()
    # unos son de pytest y otros, programas que imprimen OK/MAL y salen con 1 si algo falla
    de_pytest = re.search(r"(?m)^(?:def test_|class \w+\(.*TestCase)", (casa / archivo).read_text(encoding="utf-8-sig"))
    cmd = ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short"] if de_pytest else []
    try:
        r = subprocess.run([sys.executable, *cmd, str(casa / archivo)],
                           cwd=casa, env=entorno(casa, base / archivo.stem / "tmp"), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=TOPE_S)
        salida = r.stdout + r.stderr
        if not de_pytest:
            malos = re.findall(r"(?m)^(?:MAL|FALLO|FAIL)\b.*", salida)
            bien = len(re.findall(r"(?m)^OK\b", salida))
            codigo = r.returncode or bool(malos)
            salida += f"\n{bien} passed, {len(malos) or int(bool(codigo))} failed" if codigo else f"\n{bien} passed"
            return archivo, int(codigo), ("\n".join(malos) + "\n" + salida[-1500:]) if codigo else salida, time.time() - t
        return archivo, r.returncode, salida, time.time() - t
    except subprocess.TimeoutExpired:
        return archivo, 1, f"mas de {TOPE_S} s", time.time() - t


def main() -> int:
    filtros = [a for a in sys.argv[1:] if not a.startswith("--")]
    antes = variables_usuario()
    base = Path(tempfile.mkdtemp(prefix="nova_tests_")).resolve()  # sin nombres cortos 8.3 (ANAMAR~1)
    try:
        gemini = montar(base / "plantilla")
        (base / "plantilla/.gitconfig").write_text("[user]\n\tname = Prueba\n\temail = prueba@example.com\n[init]\n\tdefaultBranch = main\n",
                                                   encoding="utf-8")
        tests = sorted(f.relative_to(base / "plantilla") for d in ("nova_core", "antigravity/scripts") for f in (gemini / d).rglob("test_*.py")
                       if f.name != "test_limpieza.py" and (not filtros or any(x in f.name for x in filtros)))
        tests.sort(key=lambda f: next((n for n, x in enumerate(LENTOS) if x in f.name), 99))
        conf = gemini / "nova_core/nova_hooks_config.json"  # lo que un usuario pondria para encender lo apagado de fabrica
        conf.write_text(json.dumps(json.loads(conf.read_text(encoding="utf-8")) | {"mis_cuentas_git": ["usuario-prueba"], "agente_externo": True}),
                        encoding="utf-8")
        mal, total = [], {}
        with ThreadPoolExecutor(A_LA_VEZ) as ex:
            for archivo, codigo, salida, seg in ex.map(lambda a: uno(a, base, base / "plantilla"), tests):
                resumen = next((x for x in reversed(salida.splitlines()) if re.search(r"\d+ (passed|failed|error|skipped)|no tests ran", x)), salida[-200:])
                print(f"{'OK ' if codigo == 0 else 'MAL'} {archivo.name:46} {seg:5.1f}s  {resumen.strip('= ')}", flush=True)
                for n, que in re.findall(r"(\d+) (passed|failed|error|skipped)", resumen):
                    total[que] = total.get(que, 0) + int(n)
                if codigo:
                    mal.append((archivo, salida))
        if not filtros or any(x in "test_limpieza.py" for x in filtros):  # mira el repositorio, no la instalacion
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short", str(RAIZ / "nova_core/test_limpieza.py")],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TOPE_S)
            print(("OK " if r.returncode == 0 else "MAL") + " test_limpieza.py", r.stdout.strip().splitlines()[-1])
            if r.returncode:
                mal.append((Path("test_limpieza.py"), r.stdout))
        ahora = variables_usuario()
        if tocadas := sorted(n for n in antes.keys() | ahora.keys() if antes.get(n) != ahora.get(n)):
            mal.append((Path("variables de usuario"), f"han cambiado durante los tests: {', '.join(tocadas)}"))
        for archivo, salida in mal:
            print(f"\n######## {archivo.name}\n{salida[:6000]}")
        print(f"\n{sys.platform}: {total} · archivos mal: {len(mal)}", flush=True)
        return 1 if mal else 0
    finally:
        cerrar_restos(base)
        if "--dejar" in sys.argv:
            print("temporal:", base)
        else:
            borrar(base)


if __name__ == "__main__":
    sys.exit(main())
