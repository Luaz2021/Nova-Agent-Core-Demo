"""Comprueba si este equipo esta listo para mcp-for-blender (version fijada) y, solo con --aplicar, instala su addon.

Uso: python instalar_blender_mcp.py             # solo mira, no cambia nada
     python instalar_blender_mcp.py --aplicar   # instala el addon (con el OK del usuario)
Lee antes mcp_blender_propuesta.json: es un programa de terceros (GPL-3.0) y su socket 9876 no tiene contrasena.
"""

from __future__ import annotations

import argparse
import shutil
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blender_gn_builder import buscar_blender  # noqa: E402

PAQUETE = "mcp-for-blender==2.5.2"


def puerto_abierto(puerto: int = 9876) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Comprueba (y con --aplicar instala) el addon de mcp-for-blender.")
    ap.add_argument("--aplicar", action="store_true", help="instala el addon; pide antes el OK del usuario")
    args = ap.parse_args(argv)
    uvx = shutil.which("uvx")
    if not uvx:
        print("[falta] uvx no esta en el PATH: instala uv antes de seguir.")
        return 1
    print(f"[ok] uvx: {uvx}")
    blender = buscar_blender()
    print(f"[ok] Blender: {blender}" if blender else "[aviso] No se encuentra Blender (variable NOVA_BLENDER si esta en otro sitio).")
    print("[ok] El addon ya escucha en 127.0.0.1:9876" if puerto_abierto()
          else "[info] Puerto 9876 cerrado: es lo normal si Blender no esta abierto con el addon en marcha.")
    orden = [uvx, "--from", PAQUETE, "mcp-for-blender", "install-addon"]
    if not args.aplicar:
        print("[simulacion] No se ha cambiado nada. Con --aplicar se ejecutaria: uvx " + " ".join(orden[1:]))
        return 0
    rc = subprocess.run(orden).returncode
    print("[ok] Addon instalado: en Blender, Edit > Preferences > Add-ons > activa 'MCP for Blender'; tecla N > Start MCP Server."
          if rc == 0 else f"[error] Fallo la instalacion (codigo {rc}).")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
