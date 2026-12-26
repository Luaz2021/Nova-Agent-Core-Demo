r"""
ANDROID DRIVE · Puente Android/Gradle para proyectos guardados en Google Drive (Windows, macOS y Linux).

Solo hace falta si tu proyecto Android esta en Google Drive. Si no lo esta, lo dice y termina bien, sin tocar nada.
Resuelve los problemas tipicos de abrir y compilar proyectos de Android Studio en Drive:
  1. Elimina los archivos desktop.ini que inyecta Google Drive (rompen aapt2 en res/ y Gradle).
  2. Redirige layout.buildDirectory al disco local (<tu carpeta>/.android-builds/<proyecto>/<modulo>)
     parcheando el build.gradle(.kts) raiz si aun no tiene la configuracion.
  3. Limpia carpetas build/ antiguas que hubieran quedado dentro de Drive.
  4. Comprueba si sdk.dir en local.properties existe en este equipo y avisa si no (pasa al cambiar de equipo).

Uso:
  <PYTHON> arreglar_proyecto.py <ruta_proyecto_o_carpeta> [--aplicar] [--solo-ini] [--es-drive]

Sin --aplicar solo cuenta lo que haria. --es-drive: tu carpeta de Drive tiene otro nombre y no la reconoce.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import re
import shutil
import sys
from pathlib import Path

MARCA = ".android-builds"
# Nombres de la carpeta de Google Drive: Windows (G:\Mi unidad), macOS (CloudStorage/GoogleDrive-correo) y montajes de Linux
RE_DRIVE = re.compile(r"(?i)^(mi unidad|my drive|unidades compartidas|shared drives|google[ -]?drive([- ].*)?|\.shortcut-targets-by-id)$")

BLOQUE_GRADLE = """

// Las carpetas build/ se generan en el disco local (carpeta .android-builds de tu usuario)
// y no en Google Drive: Drive bloquea archivos y mete desktop.ini, y eso rompe el build.
allprojects {
    layout.buildDirectory.set(
        file("${System.getProperty("user.home")}/.android-builds/${rootProject.name}/${project.name}")
    )
}
"""


def en_drive(ruta: Path) -> bool:
    return any(RE_DRIVE.match(parte) for parte in ruta.parts)


def _quitar_atributos_windows(ruta: Path) -> None:
    """Quita atributos oculto/sistema/solo lectura antes de borrar en Windows."""
    if os.name != "nt":
        return
    FILE_ATTRIBUTE_NORMAL = 0x80
    ctypes.windll.kernel32.SetFileAttributesW(str(ruta), FILE_ATTRIBUTE_NORMAL)


def _buscar_proyectos_gradle(raiz: Path, prof_max: int = 4) -> list[Path]:
    """Localiza carpetas raiz de proyectos Gradle (settings.gradle o settings.gradle.kts)."""
    proyectos: list[Path] = []
    raiz_partes = len(raiz.parts)
    for actual, dirs, archivos in os.walk(raiz):
        p_actual = Path(actual)
        prof = len(p_actual.parts) - raiz_partes
        dirs[:] = [d for d in dirs if d not in {"build", ".gradle", ".git", ".idea"}]
        if "settings.gradle.kts" in archivos or "settings.gradle" in archivos:
            proyectos.append(p_actual)
            dirs[:] = []
            continue
        if prof >= prof_max:
            dirs[:] = []
    return sorted(set(proyectos))


def _buscar_desktop_ini(raiz: Path) -> list[Path]:
    """Busca recursivamente todos los desktop.ini bajo la ruta dada."""
    encontrados: list[Path] = []
    for actual, _, archivos in os.walk(raiz):
        for nombre in archivos:
            if nombre.lower() == "desktop.ini":
                encontrados.append(Path(actual) / nombre)
    return sorted(encontrados)


def _gradle_raiz(proyecto: Path) -> Path | None:
    for nombre in ("build.gradle.kts", "build.gradle"):
        cand = proyecto / nombre
        if cand.is_file():
            return cand
    return None


def _builds_viejos(proyecto: Path) -> list[Path]:
    """Detecta carpetas build/ en raiz y submodulos Gradle dentro de Drive."""
    candidatos = [proyecto / "build"]
    for hijo in proyecto.iterdir():
        if not hijo.is_dir():
            continue
        if (hijo / "build.gradle.kts").is_file() or (hijo / "build.gradle").is_file():
            candidatos.append(hijo / "build")
    return [c for c in candidatos if c.is_dir()]


def _revisar_local_properties(proyecto: Path) -> str | None:
    """Devuelve aviso si local.properties apunta a un Android SDK inexistente en este equipo."""
    lp = proyecto / "local.properties"
    if not lp.is_file():
        return None
    for linea in lp.read_text(encoding="utf-8", errors="replace").splitlines():
        linea = linea.strip()
        if not linea.startswith("sdk.dir="):
            continue
        valor = linea.split("=", 1)[1].replace("\\\\", "\\").replace("\\:", ":")
        if valor and not Path(valor).exists():
            return f"sdk.dir en local.properties no existe en este equipo: {valor}"
    return None


def _aplicar_en_proyecto(
    inis: list[Path],
    a_parchear: list[Path],
    builds: list[Path],
) -> tuple[int, int, int, list[str]]:
    errores: list[str] = []
    inis_ok = 0
    for ini in inis:
        try:
            _quitar_atributos_windows(ini)
            ini.unlink()
            inis_ok += 1
        except OSError as exc:
            errores.append(f"No pude borrar {ini}: {exc}")

    parches_ok = 0
    for gradle in a_parchear:
        try:
            actual = gradle.read_text(encoding="utf-8")
            if MARCA not in actual:
                gradle.write_text(actual.rstrip() + BLOQUE_GRADLE, encoding="utf-8", newline="\n")
                parches_ok += 1
        except OSError as exc:
            errores.append(f"No pude parchear {gradle}: {exc}")

    builds_ok = 0
    for bdir in builds:
        try:
            shutil.rmtree(bdir)
            builds_ok += 1
        except OSError as exc:
            errores.append(f"No pude borrar {bdir}: {exc}")

    return inis_ok, parches_ok, builds_ok, errores


def analizar_y_aplicar(ruta: Path, aplicar: bool, solo_ini: bool, es_drive: bool = False) -> int:
    if not ruta.is_dir():
        print(f"[ERROR] No existe la carpeta: {ruta}", file=sys.stderr)
        return 1
    if not es_drive and not en_drive(ruta):
        print(f"[ANDROID DRIVE] {ruta} no esta en Google Drive: no hace falta arreglar nada y no he tocado nada.")
        print("Si esa carpeta si es de Drive pero tiene otro nombre, repite con --es-drive.")
        return 0

    inis = _buscar_desktop_ini(ruta)
    proyectos = [] if solo_ini else _buscar_proyectos_gradle(ruta)

    a_parchear: list[Path] = []
    builds: list[Path] = []
    avisos_sdk: list[str] = []

    for proy in proyectos:
        gradle = _gradle_raiz(proy)
        if gradle:
            contenido = gradle.read_text(encoding="utf-8", errors="replace")
            if MARCA not in contenido:
                a_parchear.append(gradle)
        builds.extend(_builds_viejos(proy))
        aviso = _revisar_local_properties(proy)
        if aviso:
            avisos_sdk.append(f"{proy.name}: {aviso}")

    print(f"[ANDROID DRIVE] Carpeta: {ruta}")
    print(f"Proyectos Gradle: {len(proyectos)}")
    for proy in proyectos:
        print(f"  - {proy}")
    print(f"desktop.ini detectados: {len(inis)}")
    print(f"build.gradle(.kts) a parchear: {len(a_parchear)}")
    for g in a_parchear:
        print(f"  - {g}")
    print(f"Carpetas build/ en Drive a limpiar: {len(builds)}")
    for b in builds:
        print(f"  - {b}")
    for aviso in avisos_sdk:
        print(f"[AVISO SDK] {aviso}")

    if not inis and not a_parchear and not builds:
        print("[OK] Todo limpio y configurado para compilar fuera de Drive.")
        return 0

    if not aplicar:
        print("[SIMULACION] Sin cambios. Ejecuta con --aplicar para limpiar y parchear.")
        return 0

    inis_ok, parches_ok, builds_ok, errores = _aplicar_en_proyecto(inis, a_parchear, builds)
    print(
        f"[APLICADO] desktop.ini borrados: {inis_ok}/{len(inis)} | "
        f"Gradle parcheados: {parches_ok}/{len(a_parchear)} | "
        f"build/ borrados: {builds_ok}/{len(builds)}"
    )
    if errores:
        for err in errores:
            print(f"[ERROR] {err}", file=sys.stderr)
        return 1

    if parches_ok or builds_ok:
        print("Siguiente paso en Android Studio: Sync Project with Gradle Files y Run.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Limpia desktop.ini de Google Drive y saca build/ de Android/Gradle a disco local."
    )
    parser.add_argument("ruta", type=Path, help="Ruta del proyecto Android o carpeta contenedora.")
    parser.add_argument("--aplicar", action="store_true", help="Aplica los cambios (por defecto solo simula).")
    parser.add_argument("--solo-ini", action="store_true", help="Solo busca/borra desktop.ini sin tocar Gradle.")
    parser.add_argument("--es-drive", action="store_true", help="La carpeta es de Google Drive aunque no lo parezca por el nombre.")
    args = parser.parse_args()
    ruta = Path(os.path.abspath(args.ruta.expanduser()))  # sin resolve(): un enlace a Drive perderia el nombre que lo identifica
    return analizar_y_aplicar(ruta, aplicar=args.aplicar, solo_ini=args.solo_ini, es_drive=args.es_drive)


if __name__ == "__main__":
    raise SystemExit(main())
