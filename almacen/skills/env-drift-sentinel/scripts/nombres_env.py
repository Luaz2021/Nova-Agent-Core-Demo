"""Compara los NOMBRES de las variables de .env y .env.example (Windows, macOS y Linux). Nunca ensena ni guarda un valor.

    python nombres_env.py comparar <proyecto> [--env .env] [--ejemplo .env.example]    no cambia nada; sale con 1 si falta algo
    python nombres_env.py apuntar  <proyecto>    anade a .env.example, sin valor, los nombres que solo estan en .env
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

RE_LINEA = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


def nombres(ruta: Path) -> dict[str, bool]:
    """{nombre: tiene valor}. Se salta lo de dentro de un valor de varias lineas: ahi un trozo de clave parece un nombre."""
    salida: dict[str, bool] = {}
    if not ruta.is_file():
        return salida
    comilla, en_pem = "", False
    for linea in ruta.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if comilla:
            if comilla in linea:
                comilla = ""
            continue
        if en_pem:
            en_pem = "-----END" not in linea
            continue
        m = RE_LINEA.match(linea)
        if m:
            valor = m.group(2).strip()
            salida[m.group(1)] = bool(valor) and not valor.startswith("#") and valor not in ('""', "''")
            if valor[:1] in ("'", '"', "`") and valor[0] not in valor[1:]:
                comilla = valor[0]
                continue
        en_pem = "-----BEGIN" in linea and "-----END" not in linea
    return salida


def sin_ignorar(proyecto: Path, env: str) -> bool:
    """True solo si git dice con seguridad que ese archivo NO esta ignorado."""
    try:
        r = subprocess.run(["git", "-C", str(proyecto), "check-ignore", "-q", env], capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 1  # 0 = ignorado, 128 = no es un repositorio


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Que variables faltan, solo por nombre.")
    ap.add_argument("orden", choices=("comparar", "apuntar"))
    ap.add_argument("proyecto", type=Path)
    ap.add_argument("--env", default=".env")
    ap.add_argument("--ejemplo", default=".env.example")
    a = ap.parse_args(argv)
    if not a.proyecto.is_dir():
        print(f"[ENV] No existe la carpeta {a.proyecto}")
        return 2
    ruta_env, ruta_ej = a.proyecto / a.env, a.proyecto / a.ejemplo
    if ruta_env.resolve() == ruta_ej.resolve():
        print("[ENV] --env y --ejemplo son el mismo archivo")
        return 2
    if not ruta_env.is_file() and not ruta_ej.is_file():
        print(f"[ENV] Este proyecto no tiene {a.env} ni {a.ejemplo}: no hay nada que comparar.")
        return 0
    mias, pedidas = nombres(ruta_env), nombres(ruta_ej)
    faltan = [n for n in pedidas if n not in mias]
    vacias = [n for n in pedidas if n in mias and not mias[n]]
    sin_apuntar = [n for n in mias if n not in pedidas]
    if sin_ignorar(a.proyecto, a.env):
        print(f"[ENV] CUIDADO: {a.env} no esta en .gitignore y podria acabar subido.")
    if a.orden == "apuntar":
        if sin_apuntar:
            previo = ruta_ej.read_text(encoding="utf-8-sig") if ruta_ej.is_file() else ""
            if previo and not previo.endswith("\n"):
                previo += "\n"
            ruta_ej.write_text(previo + "".join(f"{n}=\n" for n in sin_apuntar), encoding="utf-8", newline="\n")
        print(f"[ENV] Apuntadas en {a.ejemplo}, sin valor: {', '.join(sin_apuntar) or 'ninguna, ya estaban todas'}")
        return 0
    print(f"[ENV] Faltan en este equipo: {', '.join(faltan) or 'ninguna'}")
    if vacias:
        print(f"[ENV] Estan pero vacias: {', '.join(vacias)}")
    if sin_apuntar:
        print(f"[ENV] Sin apuntar en {a.ejemplo} (los otros equipos no sabran que hacen falta): {', '.join(sin_apuntar)}")
    return 1 if faltan or vacias else 0


if __name__ == "__main__":
    sys.exit(main())
