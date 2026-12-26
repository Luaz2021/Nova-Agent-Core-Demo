"""Lo que cambia entre Windows, macOS y Linux para la suite de pruebas. Solo libreria estandar: tambien lo usan los scripts
que corren con el Python del proyecto o con el del entorno qa-n3."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path


def entornos_dir() -> Path:
    """Entornos de Python de las pruebas (qa-n3, flet-X.Y.Z): datos de este equipo, nunca en el repositorio."""
    if os.environ.get("NOVA_ENTORNOS"):
        return Path(os.environ["NOVA_ENTORNOS"])
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Nova" / "entornos"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Nova" / "entornos"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "nova" / "entornos"


def ruta_python(entorno) -> Path:
    """Donde esta el Python de un entorno virtual en este sistema (exista o no)."""
    return Path(entorno) / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def python_de(entorno) -> Path | None:
    p = ruta_python(entorno)
    return p if p.is_file() else None


def elegir_python(ruta) -> Path:
    """El `python` de un qa.json: la carpeta del entorno virtual, o su ejecutable aunque este escrito para otro sistema
    (.venv/Scripts/python.exe en macOS y Linux, .venv/bin/python en Windows)."""
    p = Path(ruta)
    if p.is_dir():
        return ruta_python(p)
    if not p.is_file() and p.parent.name in ("Scripts", "bin"):
        return python_de(p.parent.parent) or p
    return p


def grupo_nuevo() -> dict:
    """Argumentos de Popen para que un Ctrl+C de esta consola no llegue al hijo."""
    return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}


def _descendientes(pid: int) -> list[int]:
    """Hijos, nietos... de pid (macOS y Linux), con `ps`."""
    r = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, timeout=15)
    hijos: dict[int, list[int]] = {}
    for ln in r.stdout.splitlines():
        p = ln.split()
        if len(p) == 2 and p[0].isdigit() and p[1].isdigit():
            hijos.setdefault(int(p[1]), []).append(int(p[0]))
    res, cola = [], [pid]
    while cola:
        nuevos = hijos.get(cola.pop(), [])
        res += nuevos
        cola += nuevos
    return res


def matar_arbol(pid: int) -> None:
    """Cierra a la fuerza un proceso y todos sus hijos. Nunca lanza."""
    if not pid or pid <= 0:
        return
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
        return
    try:
        pids = _descendientes(pid)
    except (OSError, subprocess.SubprocessError):
        pids = []
    for p in [pid, *pids]:
        try:
            os.kill(p, signal.SIGKILL)
        except OSError:
            pass
