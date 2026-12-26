r"""
PYTHON SIN ENLACES EN APPDATA (solo Windows). Arregla una fuga de RAM de los programas lanzados desde la app de Claude.

Que pasa: uv guarda sus Python en %APPDATA%\uv\python y llega a ellos por un enlace (junction). Los programas lanzados desde
la app de Claude pierden memoria del nucleo (etiqueta NtFC) cada vez que abren algo por un enlace que este dentro de AppData,
y solo se recupera al REINICIAR. Es un fallo de Windows (bindflt.sys): https://github.com/anthropics/claude-code/issues/96870
Que hace: copia el Python a %USERPROFILE%\pythons\cpython-X.Y.Z y cambia el lanzador y el pyvenv.cfg de cada entorno.
No toca las librerias, no descarga nada y deja copia (*.antes) de cada archivo. NO borres la carpeta pythons: se usa.

Uso:  <PYTHON> nova_python_enlaces.py             solo mira y lo cuenta
      <PYTHON> nova_python_enlaces.py --aplicar   lo arregla
En macOS y Linux no pasa y no hace nada. A quien no use la app de Claude no le afecta.
Codigos: 0 todo bien · 1 hay entornos con enlace (sin --aplicar) o alguno no se pudo arreglar
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun  # noqa: E402

CASA = Path.home()
DESTINO = CASA / "pythons"
LANZADORES = ("python.exe", "pythonw.exe")
PROBAR = ("import sys, importlib.metadata as m; "
          "print(sys.version.split()[0], len(list(m.distributions())), sys.base_prefix, sep='|')")


def entornos() -> list[Path]:
    """Entornos de Nova conocidos: el propio, los de sus herramientas y los programas de uv."""
    fijos = [nova_comun.NOVA_HOME / "nova_env"]
    padres = [CASA / "nova_voz_clon", CASA / "nova_destilador", nova_comun.datos_locales() / "entornos",
              Path(os.environ.get("APPDATA") or CASA / "AppData/Roaming") / "uv" / "tools"]
    varios = [h for p in padres if p.is_dir() for h in sorted(p.iterdir())]
    return [e for e in fijos + varios if (e / "pyvenv.cfg").is_file() and (e / "Scripts" / "python.exe").is_file()]


def leer_home(entorno: Path) -> str:
    m = re.search(r"(?m)^home\s*=\s*(.+?)\s*$", (entorno / "pyvenv.cfg").read_text(encoding="utf-8"))
    return m.group(1) if m else ""


def con_enlace(ruta: str) -> bool:
    """True si la ruta pasa por un enlace que esta dentro de AppData."""
    p = Path(ruta)
    return any("appdata" in str(x).lower() and (os.path.isjunction(x) or x.is_symlink()) for x in [p, *p.parents])


def malo(entorno: Path) -> bool:
    dentro = re.search(rb"[A-Za-z]:\\[^\0\r\n]{0,200}?\\uv\\python\\cpython-3\.\d+-windows[^\\\0]*",
                       (entorno / "Scripts" / "python.exe").read_bytes())
    return con_enlace(leer_home(entorno)) or bool(dentro and con_enlace(dentro.group(0).decode("utf-8", "replace")))


def preguntar(python: Path) -> tuple[str, str, str]:
    r = subprocess.run([str(python), "-c", PROBAR], capture_output=True, text=True, timeout=120, check=True)
    v, n, base = r.stdout.strip().split("|")
    return v, n, base


def copia_fuera(base: str, version: str) -> Path:
    fuera = DESTINO / f"cpython-{version}"
    if not (fuera / "python.exe").is_file():
        DESTINO.mkdir(exist_ok=True)
        medio = DESTINO / f"cpython-{version}.copiando"
        if medio.exists():
            shutil.rmtree(medio)
        shutil.copytree(os.path.realpath(base), medio)
        medio.rename(fuera)
    return fuera


def buscar_uv() -> str:
    uv = shutil.which("uv") or str(CASA / ".local" / "bin" / "uv.exe")
    if not Path(uv).is_file():
        raise RuntimeError("falta uv (lo instala el Doctor)")
    return uv


def arreglar(entorno: Path) -> str:
    version, paquetes, base = preguntar(entorno / "Scripts" / "python.exe")
    fuera = copia_fuera(base, version)
    cfg = entorno / "pyvenv.cfg"
    antes = cfg.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as t:
        limpio = Path(t) / "v"
        subprocess.run([buscar_uv(), "venv", "-q", "--offline", "--python", str(fuera / "python.exe"), str(limpio)],
                       check=True, timeout=120, capture_output=True)
        for f in LANZADORES:
            shutil.copy2(limpio / "Scripts" / f, entorno / "Scripts" / f"{f}.nuevo")
    guardados = []
    try:
        (entorno / "pyvenv.cfg.antes").write_text(antes, encoding="utf-8")
        cfg.write_text(re.sub(r"(?m)^home\s*=.*$", lambda _: f"home = {fuera}", antes), encoding="utf-8")
        for f in LANZADORES:
            viejo = entorno / "Scripts" / f
            if viejo.exists():   # se puede renombrar aunque este en marcha; sobrescribir, no
                os.replace(viejo, viejo.with_name(f"{f}.antes"))
                guardados.append(viejo)
            os.replace(entorno / "Scripts" / f"{f}.nuevo", viejo)
        v2, n2, b2 = preguntar(entorno / "Scripts" / "python.exe")
        if (v2, n2) != (version, paquetes) or con_enlace(b2) or malo(entorno):
            raise RuntimeError(f"no cuadra tras el cambio: {v2}, {n2} paquetes, {b2}")
    except Exception:
        cfg.write_text(antes, encoding="utf-8")
        for viejo in guardados:
            os.replace(viejo.with_name(f"{viejo.name}.antes"), viejo)
        raise
    return f"Python {version}, {paquetes} paquetes, ahora en {fuera}"


def revisar(nota) -> None:
    """Para el Doctor: solo lo dice, no lo cambia."""
    malos = [e for e in entornos() if malo(e)]
    if malos:
        nota("python_enlaces", "OK", f"{len(malos)} Python por un enlace de AppData. Solo importa si lanzas Nova desde la app de Claude y se te "
             "llena la RAM: nova_python_enlaces.py --aplicar")


def main() -> int:
    ap = argparse.ArgumentParser(description="Quita los enlaces de AppData de los Python de Nova (fuga de RAM).")
    ap.add_argument("--aplicar", action="store_true", help="arreglarlo (sin esto solo mira)")
    a = ap.parse_args()
    if os.name != "nt":
        print("Solo hace falta en Windows.")
        return 0
    pendientes = 0
    for e in entornos():
        if not malo(e):
            print(f"OK         {e}")
        elif not a.aplicar:
            pendientes += 1
            print(f"CON ENLACE {e}  ({leer_home(e)})")
        else:
            try:
                print(f"ARREGLADO  {e}  ({arreglar(e)})")
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as x:
                pendientes += 1
                print(f"FALLA      {e}  ({x}); se ha dejado como estaba")
    if pendientes and not a.aplicar:
        print("Para arreglarlo: repite con --aplicar")
    return 1 if pendientes else 0


if __name__ == "__main__":
    sys.exit(main())
