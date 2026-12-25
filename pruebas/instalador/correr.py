"""Pasa las pruebas del instalador, varias a la vez y cada una en su proceso y su carpeta temporal.

    python pruebas/instalador/correr.py            todas
    PRUEBAS_A_LA_VEZ=2 ...                         menos a la vez, si falta memoria (por defecto, 4)
    python pruebas/instalador/correr.py corte 3_4  solo las que lleven alguno de esos textos en el nombre
"""
import hashlib
import os
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def equipo() -> dict[str, str]:
    """Lo que un HOME falso no protege en Windows: variables del usuario, registro de Python, Inicio y tareas. Solo huellas."""
    if sys.platform != "win32":
        return {}
    import winreg
    foto = {}

    def clave(ruta: str, hondo: bool) -> None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta) as k:
                hijas, valores, _ = winreg.QueryInfoKey(k)
                for i in range(valores):
                    nombre, valor, _ = winreg.EnumValue(k, i)
                    foto[f"HKCU\\{ruta}\\{nombre}"] = hashlib.sha256(repr(valor).encode()).hexdigest()
                for h in [winreg.EnumKey(k, i) for i in range(hijas)] if hondo else []:
                    clave(f"{ruta}\\{h}", True)
        except OSError:
            pass

    clave("Environment", False)
    clave(r"Software\Python", True)
    inicio = Path(os.environ["APPDATA"], "Microsoft/Windows/Start Menu/Programs/Startup")
    foto.update({str(f): str(f.stat().st_mtime_ns) for f in inicio.glob("*")})
    tareas = subprocess.run(["schtasks", "/query", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace").stdout
    foto.update({f"tarea {t}": "" for t in {l.split('","')[0].strip('"') for l in tareas.splitlines()} if "nova" in t.lower()})
    return foto


def nombres(grupo) -> list[str]:
    return [n for t in grupo for n in (nombres(t) if isinstance(t, unittest.TestSuite) else [t.id()])]


def uno(nombre: str) -> tuple[str, int, str, float]:
    t = time.time()
    r = subprocess.run([sys.executable, "-m", "unittest", nombre], cwd=AQUI, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    return nombre, r.returncode, r.stdout + r.stderr, time.time() - t


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(AQUI))
    todas = nombres(unittest.defaultTestLoader.discover(str(AQUI)))
    elegidas = [n for n in todas if not sys.argv[1:] or any(x in n for x in sys.argv[1:])]
    mal, saltadas, inicio, antes = 0, 0, time.time(), equipo()
    with ThreadPoolExecutor(int(os.environ.get("PRUEBAS_A_LA_VEZ", 0)) or min(4, os.cpu_count() or 2)) as hilos:
        for nombre, codigo, salida, seg in hilos.map(uno, elegidas):
            salto = codigo in (0, 5) and "skipped=" in salida  # 5 = Python 3.12+ cuando todas se saltan
            mal += codigo != 0 and not salto
            saltadas += salto
            print(f"{'SALTADA' if salto else 'ok' if codigo == 0 else 'FALLA':8}{seg:5.1f}s  {nombre}", flush=True)
            if codigo and not salto:
                print(salida)
    print(f"{len(elegidas)} pruebas, {mal} fallos, {saltadas} saltadas en este sistema ({sys.platform}), {time.time() - inicio:.0f} s")
    despues = equipo()
    tocado = sorted(k for k in {*antes, *despues} if antes.get(k) != despues.get(k))
    if tocado:
        print("[ALTO] Durante las pruebas ha cambiado el equipo de verdad (quiza otro programa):", *tocado, sep="\n  - ")
    return 1 if tocado or mal or not elegidas else 0


if __name__ == "__main__":
    sys.exit(main())
