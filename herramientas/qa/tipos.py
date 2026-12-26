"""Paso "tipos" del QA nivel 1 (22/12, con ty): mira con `ty` los .py tocados. SOLO INFORMA: nunca da error
ni INCOMPLETO. Sin ty (otro equipo, version publica) se salta y lo dice.

Que se ensena (medido el 22/12 sobre nova_core, scripts y herramientas: 1.512 avisos -> 5, 4 con razon):
- nombre sin definir, argumento que falta, sobra o no existe;
- atributo que no existe SOLO en modulos de la libreria estandar o en tipos basicos (json.dmps, "x".uper): en clases y
  modulos propios casi todo eran atributos puestos al vuelo;
- llamar a lo que no se puede SOLO en tipos basicos (con `object` o None eran falsos: getattr, argparse);
- import que no existe SOLO con entorno propio del proyecto, si no es un modulo suyo ni va dentro de un try.
Fuera el resto (None posible, tipos de argumento, asignaciones...): ruido en codigo sin anotar."""

import ast
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))
import sistema  # noqa: E402

MAX_POR_ARCHIVO = 5
SIEMPRE = {"unresolved-reference", "missing-argument", "too-many-positional-arguments", "unknown-argument"}
RE_LINEA = re.compile(r"^(.+?):(\d+):\d+: \w+\[([a-z-]+)\] (.*)$")
RE_MODULO = re.compile(r"^Module `([\w.]+)` has no member")
RE_BASICO = re.compile(r"^Object of type `(Literal\[|(str|bytes|int|float|list|dict|tuple|set)\b)[^|&]*` (has no attribute|is not callable)")
RE_IMPORT = re.compile(r"^Cannot resolve imported module `\.*([\w]+)")


def ejecutable() -> str | None:
    p = sistema.ruta_python(Path(__file__).resolve().parents[3] / "nova_env").with_name("ty.exe" if sys.platform == "win32" else "ty")
    if p.is_file():
        return str(p)
    return shutil.which("ty")


def _lineas_en_try(archivo: Path) -> set[int]:
    try:
        arbol = ast.parse(archivo.read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, SyntaxError, ValueError):
        return set()
    return {n for t in ast.walk(arbol) if isinstance(t, ast.Try) for x in t.body
            for n in range(x.lineno, (x.end_lineno or x.lineno) + 1)}


def _vale(regla: str, mensaje: str, raiz: Path, archivo: Path, linea: int, con_entorno: bool, propios: set[str]) -> bool:
    if regla in SIEMPRE:
        return True
    if regla in ("missing-attribute", "not-callable"):
        m = RE_MODULO.match(mensaje)
        return bool(RE_BASICO.match(mensaje) or (m and m[1].split(".")[0] in sys.stdlib_module_names))
    if regla == "import-not-found" and con_entorno:
        m = RE_IMPORT.match(mensaje)
        return bool(m and m[1] not in propios and linea not in _lineas_en_try(archivo))
    return False


def revisar(raiz: Path, archivos: list[Path], python: Path | None, propios: set[str], segundos: float = 20) -> tuple[str, list[str]]:
    """(resumen de una linea, avisos). `python` = el del proyecto o None; `propios` = nombres de modulo del proyecto."""
    py = [p for p in archivos if p.suffix.lower() == ".py" and p.is_file()]
    if not py:
        return "tipos: sin .py tocados", []
    exe = ejecutable()
    if not exe:
        return "tipos: ty no esta instalado, paso saltado", []
    orden = [exe, "check", "--output-format", "concise", "--no-progress", "--color", "never", "--exit-zero"]
    if python:
        orden += ["--python", str(python)]
    try:
        r = subprocess.run([*orden, *map(str, py)], cwd=raiz, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=segundos)
    except (OSError, subprocess.TimeoutExpired) as ex:
        return f"tipos: no se pudo mirar ({ex.__class__.__name__})", []
    if r.returncode:
        return f"tipos: ty fallo (codigo {r.returncode})", []
    por_archivo: dict[str, list[str]] = {}
    for m in map(RE_LINEA.match, r.stdout.splitlines()):
        if m and _vale(m[3], m[4], raiz, raiz / m[1], int(m[2]), python is not None, propios):
            por_archivo.setdefault(m[1].replace("\\", "/"), []).append(f"{m[1]}:{m[2]} [{m[3]}] {m[4][:160]}".replace("\\", "/"))
    avisos = []
    for lineas in por_archivo.values():
        avisos += lineas if len(lineas) <= MAX_POR_ARCHIVO else [
            *lineas[: MAX_POR_ARCHIVO - 1], f"{lineas[0].split(':')[0]}: y {len(lineas) - MAX_POR_ARCHIVO + 1} avisos mas"]
    return f"tipos: {len(py)} archivos, {sum(map(len, por_archivo.values()))} avisos (solo informa)", avisos
