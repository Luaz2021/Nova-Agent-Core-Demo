"""comun.py - piezas compartidas del arnes multilenguaje: Hallazgo, listado de archivos, comentarios blanqueados.

Solo libreria estandar. Los modulos reglas_*.py reciben un `Proyecto` y llaman a `p.add(...)`.
"""
from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

AQUI = Path(__file__).resolve().parent
GRADOS = ("BLOQUEA", "AVISA", "NOTA")
INFORME_NOMBRE = "INFORME_SEGURIDAD_MULTILENGUAJE.md"

# Carpetas de dependencias, compilados y cache: nunca se miran.
IGNORAR_DIRS = {"node_modules", "vendor", ".git", "target", "bin", "obj", "build", "dist", ".venv", "venv", "env",
                "__pycache__", ".gradle", ".idea", ".next", ".dart_tool", "Pods", ".mypy_cache", ".pytest_cache",
                ".tox", "coverage", ".expo", "site-packages"}
EXT_BIN = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".woff", ".woff2", ".ttf", ".eot", ".mp4", ".mp3",
           ".pdf", ".zip", ".gz", ".exe", ".dll", ".so", ".pyc", ".db", ".sqlite", ".sqlite3", ".bin", ".jar", ".apk",
           ".aab", ".class", ".lock.bin", ".wasm", ".7z", ".tar", ".pdb"}
MAX_BYTES = 1_500_000


@dataclass
class Hallazgo:
    regla: str
    grado: str
    archivo: str
    linea: int
    mensaje: str
    excepcion: str = ""


def ejecutar(cmd: list, cwd: Path | str | None = None, timeout: int = 120, env: dict | None = None):
    """(rc, stdout, stderr); rc None si no se pudo lanzar o se agoto el tiempo (stderr lleva el motivo)."""
    try:
        p = subprocess.run([str(c) for c in cmd], cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=env, stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return None, "", f"tiempo agotado ({timeout} s)"
    except (OSError, ValueError) as e:
        return None, "", f"no se pudo lanzar: {type(e).__name__}"


def buscar_exe(*nombres: str) -> str | None:
    """shutil.which y, si falla, carpetas habituales del usuario (pip --user, winget, Homebrew, cargo, go, dotnet tools)."""
    for n in nombres:
        r = shutil.which(n)
        if r:
            return r
    home = Path.home()
    extra = [home / ".local" / "bin", home / ".cargo" / "bin", home / "go" / "bin", home / ".dotnet" / "tools",
             Path(sys.executable).resolve().parent, Path(sys.executable).resolve().parent / "Scripts",
             Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        extra.append(Path(local) / "Microsoft" / "WinGet" / "Links")
    for d in extra:
        for n in nombres:
            for ext in (".exe", ".cmd", ".bat", ""):
                c = d / f"{n}{ext}"
                if c.is_file():
                    return str(c)
    return None


def es_test(rel: str) -> bool:
    partes = rel.lower().split("/")
    nombre = partes[-1]
    return (any(p in ("tests", "test", "__tests__", "testing") for p in partes[:-1]) or nombre.startswith("test_")
            or "_test." in nombre or ".test." in nombre or ".spec." in nombre or nombre.endswith(("test.java", "tests.cs", "test.kt")))


def listar(carpeta: Path) -> list[str]:
    salida = []
    for dp, dns, fns in os.walk(carpeta):
        dns[:] = [d for d in dns if d not in IGNORAR_DIRS]
        for fn in fns:
            if fn == INFORME_NOMBRE:
                continue
            p = Path(dp) / fn
            if p.suffix.lower() in EXT_BIN:
                continue
            try:
                if p.stat().st_size > MAX_BYTES:
                    continue
            except OSError:
                continue
            salida.append(p.relative_to(carpeta).as_posix())
    return sorted(salida)


# ----------------------------------------------------------------------------------- comentarios
def _blanco(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group())


_RX_C = re.compile(r'''("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|(//[^\n]*|/\*.*?\*/)''', re.S)
_RX_RUST = re.compile(r'''("(?:\\.|[^"\\])*")|(//[^\n]*|/\*.*?\*/)''', re.S)
_RX_PY = re.compile(r'''(?P<doc>^[ \t]*[rRuU]?(?:"""|\'\'\').*?(?:"""|\'\'\'))'''
                    r'''|(?P<s>[rRbBfFuU]{0,2}(?:"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\'|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'))'''
                    r'''|(?P<c>\#[^\n]*)''', re.S | re.M)
_RX_XML = re.compile(r"<!--.*?-->", re.S)
_RX_SH = re.compile(r'''("(?:\\.|[^"\\\n])*"|'[^'\n]*')|(\#[^\n]*)''')


def blanquear(texto: str, ext: str) -> str:
    """Sustituye los comentarios por espacios (conserva saltos de linea, asi la linea sigue valiendo) y deja las cadenas."""
    ext = ext.lower()
    if ext in (".py", ".spec", ".pyw"):
        def f(m):
            return _blanco(m) if (m.group("doc") is not None or m.group("c") is not None) else m.group()
        return _RX_PY.sub(f, texto)
    if ext in (".xml", ".csproj", ".html", ".htm", ".props", ".targets", ".fsproj", ".vbproj"):
        return _RX_XML.sub(_blanco, texto)
    if ext in (".sh", ".ps1", ".bat", ".toml", ".yml", ".yaml", ".cfg", ".ini", ".env"):
        return _RX_SH.sub(lambda m: m.group() if m.group(1) else _blanco(m), texto)
    rx = _RX_RUST if ext == ".rs" else _RX_C
    return rx.sub(lambda m: m.group() if m.group(1) else _blanco(m), texto)


def linea_de(texto: str, pos: int) -> int:
    return texto.count("\n", 0, pos) + 1


def llamada(texto: str, pos_abre: int, maximo: int = 4000) -> str:
    """Texto entre el parentesis que abre en `pos_abre` y su pareja (ignora parentesis dentro de cadenas simples)."""
    prof, i, n = 0, pos_abre, min(len(texto), pos_abre + maximo)
    comilla = ""
    while i < n:
        c = texto[i]
        if comilla:
            if c == "\\":
                i += 1
            elif c == comilla:
                comilla = ""
        elif c in "\"'`":
            comilla = c
        elif c == "(":
            prof += 1
        elif c == ")":
            prof -= 1
            if prof == 0:
                return texto[pos_abre + 1:i]
        i += 1
    return texto[pos_abre + 1:n]


def args_nivel0(cuerpo: str) -> list[str]:
    """Divide los argumentos de una llamada por comas de nivel 0 (respeta (), [], {} y cadenas)."""
    res, prof, comilla, ini, i = [], 0, "", 0, 0
    while i < len(cuerpo):
        c = cuerpo[i]
        if comilla:
            if c == "\\":
                i += 1
            elif c == comilla:
                comilla = ""
        elif c in "\"'`":
            comilla = c
        elif c in "([{":
            prof += 1
        elif c in ")]}":
            prof -= 1
        elif c == "," and prof == 0:
            res.append(cuerpo[ini:i].strip())
            ini = i + 1
        i += 1
    ult = cuerpo[ini:].strip()
    if ult:
        res.append(ult)
    return res


def es_literal(arg: str) -> bool:
    """True si el argumento es una cadena literal sin interpolar ni concatenar."""
    a = arg.strip()
    m = re.fullmatch(r'''[rRbBuU]?(["'`])((?:\\.|(?!\1)[^\\])*)\1''', a, re.S)
    if not m:
        return False
    cuerpo = m.group(2)
    return not (m.group(1) == "`" and "${" in cuerpo)


# ----------------------------------------------------------------------------------- proyecto
class Proyecto:
    def __init__(self, carpeta: Path | str):
        self.carpeta = Path(carpeta).resolve()
        self.archivos = listar(self.carpeta)
        self.hallazgos: list[Hallazgo] = []
        self._vistos: set = set()
        self._cache: dict[str, str] = {}
        self._limpio: dict[str, str] = {}

    def leer(self, rel: str) -> str:
        if rel not in self._cache:
            try:
                self._cache[rel] = (self.carpeta / rel).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                self._cache[rel] = ""
        return self._cache[rel]

    def limpio(self, rel: str) -> str:
        """Texto sin comentarios (misma numeracion de lineas)."""
        if rel not in self._limpio:
            self._limpio[rel] = blanquear(self.leer(rel), Path(rel).suffix)
        return self._limpio[rel]

    def con_ext(self, exts: set[str], incluir_tests: bool = False) -> list[str]:
        return [r for r in self.archivos if Path(r).suffix.lower() in exts and (incluir_tests or not es_test(r))]

    def nombre(self, rel: str) -> str:
        return rel.rsplit("/", 1)[-1]

    def con_nombre(self, *nombres: str) -> list[str]:
        ns = {n.lower() for n in nombres}
        return [r for r in self.archivos if self.nombre(r).lower() in ns]

    def hay_nombre(self, *nombres: str) -> bool:
        return bool(self.con_nombre(*nombres))

    def add(self, regla: str, grado: str, archivo: str, linea: int, msg: str):
        clave = (regla, archivo, linea)
        if clave in self._vistos:
            return
        self._vistos.add(clave)
        self.hallazgos.append(Hallazgo(regla, grado, archivo, linea, msg))


def hits(texto: str, rx: re.Pattern):
    """(linea, match) de cada coincidencia de `rx` en `texto`."""
    for m in rx.finditer(texto):
        yield linea_de(texto, m.start()), m


def glob_coincide(rel: str, glob: str) -> bool:
    nombre = rel.rsplit("/", 1)[-1]
    return fnmatch.fnmatch(rel, glob) or fnmatch.fnmatch(nombre, glob)


# Fragmento de SQL (para detectar consultas armadas con texto)
SQL_FRAG = r"(?:SELECT\s[^\"'`]*?\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)"


def parece_secreto(valor: str) -> bool:
    """Heuristica para no marcar frases ni rutas: >=8 sin espacios, con digito o simbolo, y no un marcador de posicion."""
    v = valor.strip()
    if len(v) < 8 or re.search(r"\s", v):
        return False
    bajo = v.lower()
    if bajo.startswith(("http://", "https://", "process.env", "os.environ", "env.", "${", "<", "{{", "%")):
        return False
    if any(x in bajo for x in ("changeme", "your_", "your-", "xxxx", "placeholder", "todo", "<", "example.")):
        return False
    if re.fullmatch(r"[a-z]+(?:[./:_-][a-z]+)+", v):  # content-type, x-auth-token, a.b.c
        return False
    return bool(re.search(r"\d", v) or re.search(r"[-_!@#$%^&*+/=.]", v) and re.search(r"[A-Z]", v))
