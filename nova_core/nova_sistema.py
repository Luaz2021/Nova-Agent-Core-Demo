"""Piezas comunes de los hooks para Windows, macOS y Linux (v4.0). Solo libreria estandar y sin efectos al importar.

- canon(ruta): forma unica de una ruta para COMPARAR (barras \\ y minusculas) en los tres sistemas.
- de_uri(texto): "file:///C:/x" -> "C:/x" y "file:///Users/ana/x" -> "/Users/ana/x" (con %20 y tildes).
- ajuste(nombre, defecto): lo que cada usuario cambia en nova_hooks_config.json.
- mis_cuentas(): cuentas de GitHub/GitLab del usuario, para distinguir sus repositorios de los ajenos.
- importar_comun(): deja importables nova_comun y nova_rutas (antigravity/scripts).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

AQUI = Path(__file__).resolve().parent
CONFIG = AQUI / "nova_hooks_config.json"


# Rutas absolutas dentro de un texto o un comando, con o sin comillas: C:\\..., /Users/..., /home/..., ~/...
# Cada coincidencia tiene la ruta en su unico grupo no vacio: next(g for g in m.groups() if g).
RE_RUTA = re.compile(
    r'"([A-Za-z]:[\\/][^"]+)"|\'([A-Za-z]:[\\/][^\']+)\'|(?<![\w"\'])([A-Za-z]:[\\/][^\s;|&"\'<>`]+)'
    r'|"((?:/|~/)[^"]+)"|\'((?:/|~/)[^\']+)\'|(?<![\w"\'/.:`])((?:/(?:Users|home|Volumes|mnt|media|opt|tmp|var|private|root)/|~/)'
    r'[^\s;|&"\'<>`]+)')


def canon(x) -> str:
    s = str(x or "").strip().strip('"').strip("'")
    if s.startswith("~"):
        s = str(Path.home()) + s[1:]
    return s.replace("/", "\\").lower()


def de_uri(x) -> str:
    s = str(x or "")
    if not s.lower().startswith("file:"):
        return s
    s = unquote(re.sub(r"(?i)^file:(//(?:localhost)?(?=/))?", "", s))
    if re.match(r"^/+[A-Za-z]:([\\/]|$)", s):  # file:///C:/... (Windows)
        return s.lstrip("/")
    return re.sub(r"^/{2,}", "/", s)


def ajuste(nombre: str, defecto=None):
    try:
        d = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        return d.get(nombre, defecto) if isinstance(d, dict) else defecto
    except (OSError, ValueError):
        return defecto


def mis_cuentas() -> tuple[str, ...]:
    """Cuentas del usuario en minusculas (mis_cuentas_git de nova_hooks_config.json). Vacio = sin configurar."""
    v = ajuste("mis_cuentas_git", [])
    return tuple(str(c).strip().lower() for c in v if str(c).strip()) if isinstance(v, list) else ()


def importar_comun() -> None:
    """En una instalacion los scripts estan en antigravity/scripts; en el repositorio, en scripts/."""
    for d in (AQUI.parent / "antigravity" / "scripts", AQUI.parent / "scripts"):
        if (d / "nova_comun.py").is_file():
            if str(d) not in sys.path:
                sys.path.insert(0, str(d))
            return
