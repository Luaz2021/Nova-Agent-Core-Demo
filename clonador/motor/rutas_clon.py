"""Donde guarda el clonador lo que genera. El programa se actualiza con Nova; las webs clonadas (cientos de MB) son tuyas.

Se usa la primera que valga:
  1. la carpeta de la variable NOVA_CLONES;
  2. clonador/workspace, si ya tienes clones ahi (versiones anteriores a la 4): se sigue usando donde esta, no se mueve;
  3. ~/clones_web (instalaciones nuevas).

Ejecutado suelto (python rutas_clon.py) escribe la carpeta: lo usan los lanzadores .bat y .sh.
"""

import os
import shutil
import sys
from pathlib import Path

DE_SIEMPRE = Path(__file__).resolve().parent.parent


def _raiz() -> Path:
    if os.environ.get("NOVA_CLONES"):
        return Path(os.environ["NOVA_CLONES"]).expanduser()
    try:
        if any((DE_SIEMPRE / "workspace").iterdir()):
            return DE_SIEMPRE
    except OSError:  # no existe: instalacion nueva
        pass
    return Path.home() / "clones_web"


CLONES = _raiz()
WORKSPACE = CLONES / "workspace"
WORKSPACE.mkdir(parents=True, exist_ok=True)


def cache(nombre: str) -> Path:
    """Cache que el motor va ampliando: arranca de la que hay junto al motor (si hay) y crece con tus clones."""
    destino = WORKSPACE / "_cache" / nombre
    semilla = Path(__file__).resolve().parent / nombre
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        if semilla.exists():
            shutil.copy2(semilla, destino)
    return destino


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(WORKSPACE)
