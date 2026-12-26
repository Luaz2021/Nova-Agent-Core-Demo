"""Automatizaciones de Antigravity: copia una plantilla de Nova a config/sidecars con las rutas de ESTE equipo.

LO EJECUTA EL USUARIO (o Nova con su aprobacion): cada automatizacion abre conversaciones solas y gasta cuota de Gemini.
Al copiarla queda EN PAUSA: se activa en el panel de Automatizaciones de Antigravity (/automation).

    python nova_automatizaciones.py                                  que plantillas hay y cuales estan puestas
    python nova_automatizaciones.py poner informe_semanal            [--zona Europe/Madrid] [--cron "0 9 * * 1"]
    python nova_automatizaciones.py quitar informe_semanal           la aparta a antigravity/backups (no la borra)
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS.parents[1] / "nova_core"), str(SCRIPTS.parent / "nova_core")]
import nova_comun  # noqa: E402

SIDECARS = nova_comun.NOVA_HOME / "config" / "sidecars"
BASE = next((d for d in (SCRIPTS.parent / "automatizaciones", nova_comun.ANTIGRAVITY / "automatizaciones") if d.is_dir()),
            nova_comun.ANTIGRAVITY / "automatizaciones")


def plantillas() -> dict[str, Path]:
    return {f.parent.name: f.parent for f in sorted([*BASE.glob("plantillas/*/sidecar.json"), *BASE.glob("prueba_hooks/sidecar.json")])}


def id_sidecar(nombre: str) -> str:
    return "nova-" + nombre.replace("_", "-")


def carpeta_informes() -> Path:
    import nova_nocturno
    return Path(nova_nocturno.carpeta_informes())


def valores() -> dict[str, Path]:
    return {"NOVA": nova_comun.NOVA_HOME, "PYTHON": nova_comun.python_nova(), "INFORMES": carpeta_informes(),
            "PRUEBA": Path(tempfile.gettempdir()).resolve() / "nova_prueba_hooks"}


def rellenar(dato, rutas: dict[str, Path]):
    """<NOVA>/nova_core/x.py -> ruta de este equipo; <PRUEBA_URI> -> file:///...; <EJECUTA> -> '& ' en PowerShell."""
    if isinstance(dato, dict):
        return {k: rellenar(v, rutas) for k, v in dato.items()}
    if isinstance(dato, list):
        return [rellenar(v, rutas) for v in dato]
    if not isinstance(dato, str):
        return dato
    dato = dato.replace("<EJECUTA>", "& " if os.name == "nt" else "")
    for nombre, ruta in rutas.items():
        dato = dato.replace(f"<{nombre}_URI>", ruta.as_uri())
        dato = re.sub(rf"<{nombre}>((?:/[\w.-]*\w)*)", lambda m, r=ruta: str(r.joinpath(*m[1].split("/")[1:])), dato)
    return dato


def preparar(nombre: str, zona: str = "", cron: str = "") -> dict:
    datos = rellenar(json.loads((plantillas()[nombre] / "sidecar.json").read_text(encoding="utf-8")), valores())
    antes_zona, antes_cron = re.fullmatch(r"CRON_TZ=(\S+) (.+)", datos["args"][0]).groups()
    datos["args"][0] = f"CRON_TZ={zona or antes_zona} {cron or antes_cron}"
    return datos


def apartar(destino: Path) -> Path:
    copia = nova_comun.ANTIGRAVITY / "backups" / f"automatizaciones_{datetime.datetime.now():%Y%m%d_%H%M%S_%f}" / destino.name
    copia.parent.mkdir(parents=True)
    shutil.move(str(destino), str(copia))
    return copia


def poner(nombre: str, zona: str = "", cron: str = "") -> Path:
    datos = preparar(nombre, zona, cron)  # antes de tocar nada: si la plantilla esta mal, lo de ahora se queda
    destino = SIDECARS / id_sidecar(nombre)
    if destino.exists():
        apartar(destino)
    destino.mkdir(parents=True)
    (destino / "sidecar.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destino


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pone o quita automatizaciones de Nova en Antigravity.")
    ap.add_argument("orden", nargs="?", choices=("listar", "poner", "quitar"), default="listar")
    ap.add_argument("nombre", nargs="?", choices=tuple(plantillas()))
    ap.add_argument("--zona", default="", help="zona horaria, p. ej. America/Bogota")
    ap.add_argument("--cron", default="", help='"minuto hora dia mes dia-semana"')
    a = ap.parse_args(argv)
    if a.orden != "listar" and not a.nombre:
        ap.error("di cual: " + ", ".join(plantillas()))
    if a.zona and not re.fullmatch(r"[\w+-]+(/[\w+-]+)*", a.zona):
        ap.error("zona horaria no valida (ejemplo: Europe/Madrid)")
    if a.cron and not re.fullmatch(r"[\d*/,-]+( [\d*/,A-Za-z-]+){4}", a.cron):
        ap.error("cron no valido: son 5 campos (minuto hora dia mes dia-semana)")
    if a.orden == "listar":
        for nombre, carpeta in plantillas().items():
            d = json.loads((carpeta / "sidecar.json").read_text(encoding="utf-8"))
            print(f"{'PUESTA ' if (SIDECARS / id_sidecar(nombre)).is_dir() else '-      '} {nombre:24} {d['display_name']}")
        return 0
    if a.orden == "poner":
        print(f"Copiada en {poner(a.nombre, a.zona, a.cron)}\nEsta EN PAUSA: activala en el panel de Automatizaciones de Antigravity "
              "(/automation) y haz una ejecucion de prueba para aprobar sus permisos.")
        return 0
    destino = SIDECARS / id_sidecar(a.nombre)
    if not destino.is_dir():
        print("No estaba puesta.")
        return 1
    print(f"Quitada. Copia en {apartar(destino)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
