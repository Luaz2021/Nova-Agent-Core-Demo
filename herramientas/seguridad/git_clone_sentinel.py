"""Git Clone Sentinel: hace el `git clone` y escanea al momento lo descargado (0 tokens), sin abrirlo ni ejecutarlo.

Uso:  <PYTHON> git_clone_sentinel.py clone <url> [carpeta] [opciones de git]     (el resto de ordenes pasan a git tal cual)
Atajo en macOS y Linux (~/.zshrc o ~/.bashrc):
  alias git-safe='python3 ~/.gemini/antigravity/herramientas/seguridad/git_clone_sentinel.py'
En Windows, el mismo atajo lo pone git_clone_sentinel.ps1.
Codigo de salida: el de git si falla; si no, el del escaner (2 = hallazgos).
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ESCANER = Path(__file__).resolve().parent / "nova_repo_scanner.py"
# Opciones de `git clone` que llevan su valor en el argumento siguiente
CON_VALOR = {"-b", "--branch", "-o", "--origin", "-u", "--upload-pack", "--reference", "--reference-if-able", "--depth", "-j", "--jobs",
             "--separate-git-dir", "--template", "-c", "--config", "--filter", "--shallow-since", "--shallow-exclude", "--server-option",
             "--bundle-uri", "--ref-format", "--revision"}


def destino_clone(args: list[str]) -> Path | None:
    """Carpeta en la que `git <args>` deja el repositorio, o None si no es un clone."""
    if not args or args[0] != "clone":
        return None
    sueltos, i, opciones = [], 1, True
    while i < len(args):
        a = args[i]
        if opciones and a == "--":
            opciones = False
        elif opciones and a.startswith("-"):
            i += a in CON_VALOR
        else:
            sueltos.append(a)
        i += 1
    if not sueltos:
        return None
    if len(sueltos) > 1:
        return Path(sueltos[1])
    nombre = re.split(r"[/\\:]", re.sub(r"[/\\]+(\.git)?[/\\]*$", "", sueltos[0]))[-1]
    nombre = nombre.removesuffix(".git")
    return Path(nombre + (".git" if {"--bare", "--mirror"} & set(args) else "")) if nombre else None


def main(args: list[str]) -> int:
    git = shutil.which("git")
    if not git:
        print("[SENTINEL] git no esta instalado o no esta en el PATH.")
        return 127
    rc = subprocess.run([git, *args]).returncode
    destino = destino_clone(args)
    if rc or destino is None:
        return rc
    if not destino.is_dir():
        print(f"[SENTINEL] SIN ESCANEAR: no encuentro la carpeta clonada ({destino}).")
        return 1
    return subprocess.run([sys.executable, str(ESCANER), str(destino)]).returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
