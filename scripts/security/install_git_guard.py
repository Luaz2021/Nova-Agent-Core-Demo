"""
Instalador Universal del Hook Fisico de Git (Pre-Commit Guard).
Configura una barrera determinista en .git/hooks/pre-commit que aborta
commits en < 200ms si detecta secretos (entropia de Shannon), archivos .env
o consultas destructivas sin clausula WHERE.
Coste: 0 tokens (Python estandar).
"""

from __future__ import annotations

import argparse
import contextlib
import os
import stat
import sys
from pathlib import Path

# 17/11 (Claude, multiequipo): antes la ruta de la laptop iba escrita a fuego y en el PC no encontraba nada.
# Ahora sale del propio archivo (vale en cualquier equipo y usuario).
# 24/12: el hook ya no se copia aqui (la copia se quedo atrasada respecto al bueno): se instala el mismo que usa el hook global.
HOOK_ORIGEN = Path(__file__).resolve().parents[2] / "almacen" / "skills" / "gemini-git-guardian" / "scripts" / "pre-commit"


def find_git_root(start_path: Path) -> Path | None:
    curr = start_path.resolve()
    while curr != curr.parent:
        if (curr / ".git").is_dir():
            return curr
        curr = curr.parent
    return None


def install_hook(repo_path: Path) -> bool:
    git_dir = repo_path / ".git"
    if not git_dir.is_dir():
        print(f"[ERROR] '{repo_path}' no es la raiz de un repositorio Git.")
        return False

    hooks_dir = git_dir / "hooks"
    hooks_dir.mkdir(parents=True, exist_ok=True)

    hook_file = hooks_dir / "pre-commit"
    with open(hook_file, "w", encoding="utf-8", newline="\n") as f:
        f.write(HOOK_ORIGEN.read_text(encoding="utf-8"))

    # Dar permisos de ejecucion (POSIX)
    with contextlib.suppress(OSError):
        st = os.stat(hook_file)
        os.chmod(hook_file, st.st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

    print(f"[OK] Hook fisico pre-commit instalado en: {hook_file}")
    print("     Protecciones activadas:")
    print("     - Escaner matematico de entropia de Shannon (H >= 4.2)")
    print("     - Bloqueo de archivos .env y claves privadas .pem")
    print("     - Bloqueo de DELETE FROM sin clausula WHERE")
    return True


def uninstall_hook(repo_path: Path) -> bool:
    hook_file = repo_path / ".git" / "hooks" / "pre-commit"
    if hook_file.exists():
        hook_file.unlink()
        print(f"[OK] Hook desinstalado de: {hook_file}")
        return True
    print(f"[INFO] No habia hook en: {hook_file}")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Instala el hook pre-commit guardian de Nova en cualquier repositorio Git."
    )
    parser.add_argument(
        "--repo",
        type=str,
        default=".",
        help="Ruta al repositorio Git (por defecto el directorio actual)",
    )
    parser.add_argument("--uninstall", action="store_true", help="Desinstalar el hook")
    args = parser.parse_args()

    repo_root = find_git_root(Path(args.repo))
    if not repo_root:
        print(
            "[ERROR] No se encontro ninguna carpeta .git en este directorio ni en sus padres."
        )
        return 1

    if args.uninstall:
        return 0 if uninstall_hook(repo_root) else 1
    return 0 if install_hook(repo_root) else 1


if __name__ == "__main__":
    sys.exit(main())
