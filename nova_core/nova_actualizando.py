"""Modo actualizacion y mapa local, vistos desde los hooks. Aqui solo se LEE: los escribe scripts/actualizar_nova.py.

La marca (~/.gemini/antigravity/estado/actualizando.json) solo vale si se cumple TODO:
  - formato conocido, abierta hace menos de 15 minutos y sin fechas del futuro;
  - el proceso que dice sigue vivo, es actualizar_nova.py y nacio antes que la marca (los numeros de proceso se reutilizan);
  - ese programa tiene cogido el candado de la actualizacion: si se puede coger, no hay ninguna en marcha.
En la duda no vale y se frena como siempre. Si el modelo pudiera abrirla se saltaria sus frenos: nova_hook.py no le deja
escribirla, y aunque lo lograra faltarian el proceso y el candado.

Que cambia con la marca puesta: las PREGUNTAS sobre el actualizador, el Doctor y las lecturas de la casa de Nova no salen, y el
cierre del turno no pide nada. Lo que se deniega se sigue denegando (hooks, claves) y borrar o publicar se sigue preguntando.
Sin marca, el coste es mirar si existe un archivo.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

GEMINI = Path.home() / ".gemini"
AG = GEMINI / "antigravity"
MARCA = AG / "estado" / "actualizando.json"
CANDADO = AG / ".nova_actualizacion" / "candado"
MAPA = AG / "mapa_local.json"
PROGRAMA = "antigravity/scripts/actualizar_nova.py"
DURA_S = 900
OFICIALES = {AG / "scripts" / "actualizar_nova.py": {"--check", "--mapa", "--force"},
             AG / "scripts" / "nova_doctor.py": {"--reparar", "--estructura"},
             AG / "scripts" / "nova_reparar.py": set()}
RE_LANZA = re.compile(r"""^\s*&?\s*(?:"(?P<p1>[^"]+)"|(?P<p2>[^\s"']+))\s+(?:"(?P<s1>[^"]+)"|(?P<s2>[^\s"']+))(?P<resto>(?:\s+--[a-z]+)*)\s*$""")


def _orden_de(pid: int) -> tuple[list[str], float] | None:
    """(argumentos, hora a la que nacio) de un proceso; None si no se puede saber."""
    try:
        import psutil
        p = psutil.Process(pid)
        return p.cmdline(), p.create_time()
    except ImportError:
        pass
    except Exception:  # noqa: BLE001  psutil.Error: no esta o no se deja mirar
        return None
    if sys.platform == "win32":
        return None
    try:
        r = subprocess.run(["ps", "-ww", "-o", "etimes=,args=", "-p", str(pid)], capture_output=True, text=True, timeout=3)
        edad, orden = r.stdout.strip().split(None, 1)
        return orden.split(), time.time() - int(edad)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None  # el ps de macOS no tiene etimes: sin psutil la marca no vale


def _candado_cogido() -> bool:
    try:
        f = CANDADO.open("r+b")
    except OSError:
        return False
    with f:
        try:
            if sys.platform == "win32":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
    return False


def en_marcha() -> str:
    """La version a la que se esta actualizando, o '' si no hay una actualizacion de verdad en marcha."""
    if not MARCA.is_file():
        return ""
    try:
        d = json.loads(MARCA.read_text(encoding="utf-8"))
        abierta, caduca, pid = float(d["abierta"]), float(d["caduca"]), int(d["proceso"])
        ahora = time.time()
        if d.get("esquema") != 1 or d.get("programa") != PROGRAMA or not abierta <= ahora + 2 or not ahora < caduca \
                or not 0 < caduca - abierta <= DURA_S or pid <= 0:
            return ""
        orden = _orden_de(pid)
        if not orden or orden[1] > abierta + 2 or not any(Path(a).name == "actualizar_nova.py" for a in orden[0][1:]):
            return ""
        return str(d.get("version") or "nueva")[:20] if _candado_cogido() else ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ""


def _mismo(a: str, b: Path) -> bool:
    return os.path.normcase(os.path.realpath(os.path.expanduser(a))) == os.path.normcase(os.path.realpath(b))


def lanza_oficial(comando: str) -> bool:
    """La orden ENTERA es el Python de Nova con uno de sus programas oficiales instalados y opciones conocidas: nada
    encadenado, y nunca --instalar <carpeta> (pondria los hooks que hubiera en esa carpeta)."""
    m = RE_LANZA.match(comando or "")
    if not m:
        return False
    programa, script = m["p1"] or m["p2"], m["s1"] or m["s2"]
    if not (re.fullmatch(r"(?i)python3?(\.exe)?|py(\.exe)?|\$env:NOVA_PYTHONW?|\$NOVA_PYTHON", programa) or _mismo(programa, Path(sys.executable))
            or os.path.normcase(os.path.abspath(programa)).startswith(os.path.normcase(str(GEMINI / "nova_env")) + os.sep)):
        return False
    return any(_mismo(script, p) and set(m["resto"].split()) <= opciones for p, opciones in OFICIALES.items())


def deja_paso(comando: str, lee: str) -> str:
    """'' o la version, si hay una actualizacion en marcha y esto es parte de ella. comando: orden completa; lee: ruta que una
    herramienta SOLO va a leer (quien llama ya ha descartado las claves)."""
    suyo = lanza_oficial(comando) if comando else bool(lee) and Path(os.path.realpath(lee)).is_relative_to(os.path.realpath(GEMINI))
    return en_marcha() if suyo else ""


def leer_mapa() -> dict:
    """Cabeza del mapa local (version_nova, sistema, piezas...). {} si falta o esta roto: lo rehace actualizar_nova.py --mapa."""
    try:
        d = json.loads(MAPA.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("esquema") == 1 and isinstance(d.get("archivos"), list) else {}
    except (OSError, ValueError):
        return {}
