"""Instala el entorno del QA nivel 3 (web + backend) en Windows, macOS y Linux. Solo pip y npm oficiales.

Uso:  <PYTHON> instalar_entorno.py [--sin-navegador]
Python: carpeta de entornos de Nova (ver ../sistema.py). Node: n3/node_modules (axe-core y lighthouse). Navegador: Chromium de Playwright.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import sistema  # noqa: E402


def main() -> int:
    entorno = sistema.entornos_dir() / "qa-n3"
    py = sistema.ruta_python(entorno)
    pip = [str(py), "-m", "pip", "install", "--disable-pip-version-check", "-q"]
    try:
        if not py.is_file():
            subprocess.run([sys.executable, "-m", "venv", str(entorno)], check=True)
        subprocess.run([*pip, "--upgrade", "pip"], check=True)
        subprocess.run([*pip, "-r", str(AQUI / "requirements.txt")], check=True)
        if "--sin-navegador" not in sys.argv[1:]:
            subprocess.run([str(py), "-m", "playwright", "install", "chromium"], check=True)
        npm = shutil.which("npm")
        if npm:
            subprocess.run([npm, "install", "--no-audit", "--no-fund", "--loglevel=error"], cwd=AQUI, check=True)
        else:
            print("QA-N3 ENTORNO: falta Node.js (npm): sin el no hay axe-core ni lighthouse; el resto si funciona.")
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"QA-N3 ENTORNO: ERROR, no se pudo instalar: {e}")
        if sys.platform.startswith("linux") and not py.is_file():
            print("En Debian y Ubuntu suele faltar el paquete python3-venv.")
        return 1
    print(f"QA-N3 ENTORNO OK: {py}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
