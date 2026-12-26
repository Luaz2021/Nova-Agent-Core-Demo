"""Deja puestas las comprobaciones que Nova hace sola (Windows, macOS y Linux). LO EJECUTA EL USUARIO: es configuracion que
se queda en el equipo. No gasta tokens y nada sale del equipo.

  - Nocturno: una vez al dia, a la hora fija o al iniciar sesion si a esa hora estaba apagado
    (nova_core/nova_nocturno.py --si-falta: seguridad, despliegue y produccion de tus proyectos).
  - Doctor: al iniciar sesion.

    python registrar_nocturno.py [--hora 03:00]
    python registrar_nocturno.py --quitar
    python registrar_nocturno.py --simular      (cuenta lo que haria, sin tocar nada; vale tambien con --quitar)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun  # noqa: E402


def tareas(hora: str) -> list[nova_comun.Tarea]:
    py = nova_comun.python_nova(ventana=False)
    nocturno = (py, nova_comun.NOVA_HOME / "nova_core" / "nova_nocturno.py", "--si-falta")
    return [nova_comun.Tarea("nocturno", nocturno, hora=hora),
            nova_comun.Tarea("nocturno-inicio", nocturno, al_iniciar=True),
            nova_comun.Tarea("doctor", (py, nova_comun.ANTIGRAVITY / "scripts" / "nova_doctor.py", "--reparar"), al_iniciar=True)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Comprobaciones diarias de Nova")
    ap.add_argument("--hora", default="03:00")
    ap.add_argument("--quitar", action="store_true")
    ap.add_argument("--simular", action="store_true")
    a = ap.parse_args(argv)
    try:
        lista = tareas(a.hora)
    except ValueError as e:
        print(f"[NOCTURNO] {e}")
        return 2
    faltan = [] if a.quitar else [str(t.cmd[1]) for t in lista if not Path(t.cmd[1]).is_file()]
    if faltan:
        print(f"[NOCTURNO] Falta {faltan[0]} (lo trae: actualizar_nova.py --force). No he puesto nada.")
        return 1
    mal = 0
    for t in lista:
        cuando = f"cada dia a las {t.hora}" if t.hora else "al iniciar sesion"
        if a.simular:
            print(f"[simulacion] {'quitaria' if a.quitar else 'pondria'} '{t.nombre}' ({cuando}): {' '.join(map(str, t.cmd))}")
        elif a.quitar:
            nova_comun.quitar_tarea(t)
            print(f"[NOCTURNO] quitada '{t.nombre}'")
        else:
            bien, detalle = nova_comun.instalar_tarea(t)
            mal += not bien
            print(f"[NOCTURNO] '{t.nombre}' ({cuando}): {detalle}")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
