"""La Nova publica no puede llevar datos de nadie ni romperse al importarla fuera de Windows.

1. Datos privados: rutas C:\\Users\\<nombre>, /Users/<nombre> o /home/<nombre>, la unidad de Drive del autor, nombres de
   equipo, carpetas internas del autor y correos que no sean de ejemplo.
   Los NOMBRES propios (clientes, proyectos) no se pueden escribir aqui, porque este archivo se publica: van en una lista
   aparte, un nombre por linea, y se pasa con NOVA_LISTA_PRIVADA=<archivo>. Antes de publicar hay que correrlo con ella.
2. Piezas de Windows (winreg, winsound, ctypes.windll, os.startfile, creationflags...) solo tras mirar el sistema.

    python -m pytest nova_core/test_limpieza.py
    python nova_core/test_limpieza.py herramientas adapters     (mirar otras carpetas del repositorio)
"""

from __future__ import annotations

import ast
import os
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
MIAS = ("nova_core", "scripts", "automatizaciones", "agents", "GEMINI.md")
TEXTO = {".py", ".md", ".json", ".jsonl", ".txt", ".ps1", ".bat", ".cmd", ".vbs", ".sh", ".js", ".yml", ".yaml", ".toml", ".html"}
SALTAR = {"__pycache__", "node_modules", ".git", ".venv", ".pytest_cache", ".ruff_cache"}

# nombres de carpeta de usuario inventados que se usan en ejemplos y tests
DE_EJEMPLO = {"ana", "ana maria", "usuario", "user", "runner", "public", "nombre", "nombre apellido", "x", "yo", "pepe", "tu_usuario", "..."}
RE_CASA = re.compile(r"(?i)(?:\b[a-z]:)?[\\/]+(?:Users|home)[\\/]+([^\\/\"'`<>|*?:;,()\[\]{}\r\n%$]+)(?=[\\/])")
PROHIBIDO = {
    "unidad de Drive del autor": re.compile(r"(?i)\b[a-z]:[\\/]+(?:Mi unidad|My Drive)[\\/]+(?!Antigravity\b)[\w ]"),
    "nombre de equipo de Windows": re.compile(r"\b(?:DESKTOP|LAPTOP)-[A-Z0-9]{7,8}\b"),
    "carpeta interna del autor": re.compile(r"(?i)mapa_nova|nova-arnes|\bnova_trabajo(?!\\\.py)[\\/]|ZONA_PROYECTOS\b(?=[\\/])|Archivos Compartidos|free_subagent"),
}
RE_CORREO = re.compile(r"(?i)\b[a-z0-9._%+-]+@((?:[a-z0-9-]+\.)+[a-z]{2,})\b")
CORREO_DE_EJEMPLO = re.compile(r"(?i)(^|\.)(example(\.\w+)?|ejemplo\.\w+|test|invalid|localhost)$|\.example$|^(github|gitlab)\.com$|^(host|otra)\.es$")
CREDITO = re.compile(r"(?i)creado por|copyright|\bautor\b.*Luaz2021|github\.com/Luaz2021")  # el autor si puede firmar
NO_ES_CORREO = re.compile(r"(?i)\.(png|jpg|svg|js|css|py)$")


def archivos(partes=MIAS):
    for p in partes:
        base = RAIZ / p
        for f in [base] if base.is_file() else base.rglob("*"):
            if f.is_file() and f.suffix.lower() in TEXTO and not SALTAR & set(f.parts) and f != Path(__file__).resolve():
                yield f


def nombres_privados() -> list[str]:
    lista = os.environ.get("NOVA_LISTA_PRIVADA", "")
    if not lista:
        return []
    return [n.strip() for n in Path(lista).read_text(encoding="utf-8-sig").splitlines() if n.strip() and n[0] != "#"]


def datos_privados(texto: str, nombres: list[str] = ()) -> list[str]:
    salida = []
    for n, linea in enumerate(texto.splitlines(), 1):
        for m in RE_CASA.finditer(linea):
            if m[1].strip().lower() not in DE_EJEMPLO:
                salida.append(f"{n}: carpeta de una persona ({m[1]})")
        salida += [f"{n}: {que} ({m[0]})" for que, rx in PROHIBIDO.items() if (m := rx.search(linea))]
        for m in RE_CORREO.finditer(linea):
            if not CORREO_DE_EJEMPLO.search(m[1]) and not NO_ES_CORREO.search(m[1]):
                salida.append(f"{n}: correo ({m[0]})")
        for nombre in () if CREDITO.search(linea) else nombres:
            if re.search(rf"(?i)(?<![a-z0-9]){re.escape(nombre)}(?![a-z0-9])", linea):
                salida.append(f"{n}: nombre privado ({nombre})")
    return salida


# ------------------------------------------------------------------ piezas de Windows
MODULOS_WIN = {"winreg", "winsound", "msvcrt", "_winapi", "win32api", "win32con", "win32gui", "win32com", "pythoncom", "pywintypes"}
ATRIBUTOS_WIN = {"windll", "WinDLL", "oledll", "WINFUNCTYPE", "startfile", "CREATE_NO_WINDOW", "CREATE_NEW_PROCESS_GROUP",
                 "DETACHED_PROCESS", "STARTUPINFO"}
RE_MIRA_SISTEMA = re.compile(r"win32|os\.name|platform\.system|\bWIN\b|ES_WINDOWS|sin_ventana\(")


def sin_proteger(codigo: str) -> list[str]:
    arbol = ast.parse(codigo)
    padre = {h: p for p in ast.walk(arbol) for h in ast.iter_child_nodes(p)}
    salida = []
    for nodo in ast.walk(arbol):
        que, importa = "", False
        if isinstance(nodo, ast.Import):
            que = next((a.name for a in nodo.names if a.name.split(".")[0] in MODULOS_WIN), "")
            importa = True
        elif isinstance(nodo, ast.ImportFrom):
            que = nodo.module if (nodo.module or "").split(".")[0] in MODULOS_WIN else ""
            importa = True
        elif isinstance(nodo, ast.Attribute) and nodo.attr in ATRIBUTOS_WIN:
            que = nodo.attr
        elif isinstance(nodo, ast.keyword) and nodo.arg == "creationflags" and isinstance(nodo.value, ast.Constant) and nodo.value.value:
            que = f"creationflags={nodo.value.value:#x}"  # fuera de Windows, subprocess lanza ValueError
        if que and not _protegido(nodo, padre, codigo, importa):
            salida.append(f"{nodo.lineno if hasattr(nodo, 'lineno') else nodo.value.lineno}: {que}")
    return salida


def _protegido(nodo, padre, codigo: str, importa: bool) -> bool:
    n = nodo
    while n in padre:
        hijo, n = n, padre[n]
        if isinstance(n, (ast.If, ast.IfExp)) and hijo is not n.test and RE_MIRA_SISTEMA.search(ast.get_source_segment(codigo, n.test) or ""):
            return True
        if isinstance(n, ast.Try) and hijo in n.body and (importa or isinstance(nodo, ast.Attribute) and _captura_todo(n)):
            return True
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                "windows" in n.name.lower() or RE_MIRA_SISTEMA.search(ast.get_source_segment(codigo, n) or "")):
            return True
    return False


def _captura_todo(intento: ast.Try) -> bool:
    """El except cubre el AttributeError que da ctypes.windll o os.startfile fuera de Windows."""
    return any(h.type is None or re.search(r"\b(Exception|AttributeError)\b", ast.unparse(h.type)) for h in intento.handlers)


def revisar(partes=MIAS) -> list[str]:
    nombres, salida = nombres_privados(), []
    for f in archivos(partes):
        rel, texto = f.relative_to(RAIZ).as_posix(), f.read_text(encoding="utf-8-sig", errors="replace")
        salida += [f"{rel}:{x}" for x in datos_privados(texto, nombres)]
        if f.suffix == ".py" and not f.name.startswith("test_"):
            try:
                salida += [f"{rel}:{x} sin mirar antes el sistema" for x in sin_proteger(texto)]
            except SyntaxError as e:
                salida.append(f"{rel}:{e.lineno}: no se puede leer ({e.msg})")
    return salida


def test_sin_datos_privados_ni_windows_a_pelo():
    fallos = revisar()
    assert not fallos, "\n" + "\n".join(fallos)


@pytest.mark.parametrize("malo", [
    "C:\\Users\\" + "Fulano Real\\x", "C:/Users/" + "fulano/x", "/home/" + "fulano/x", "G:\\Mi " + "unidad\\Cosas", "DESKTOP-" + "ABC1234",
    "fulano@" + "gmail.com"])
def test_el_detector_ve_lo_privado(malo):
    assert datos_privados(malo)


@pytest.mark.parametrize("bueno", ["C:\\Users\\Ana Maria\\x", "~/.gemini", "%USERPROFILE%\\.gemini", "marta@tienda.example",
                                   "git@github.com:a/b.git", "icono@2x.png", "Creado por Luaz2021"])
def test_el_detector_no_molesta(bueno):
    assert not datos_privados(bueno)


def test_lista_privada(tmp_path, monkeypatch):
    (tmp_path / "l.txt").write_text("# clientes\nPanaderia Inventada\n", encoding="utf-8")
    monkeypatch.setenv("NOVA_LISTA_PRIVADA", str(tmp_path / "l.txt"))
    assert datos_privados("web de panaderia inventada", nombres_privados())


@pytest.mark.parametrize(("codigo", "mal"), [
    ("import winreg", True), ("def f():\n    import winsound", True), ("try:\n    import winreg\nexcept ImportError:\n    pass", False),
    ("import sys\nif sys.platform == 'win32':\n    import winreg", False), ("def _voz_windows():\n    import winsound", False),
    ("run(x, creationflags=0x08000000)", True), ("import ctypes\nctypes.windll.user32", True),
    ("F = 0x08000000 if sys.platform == 'win32' else 0", False)])
def test_detector_de_piezas_de_windows(codigo, mal):
    assert bool(sin_proteger(codigo)) is mal


if __name__ == "__main__":
    encontrados = revisar(sys.argv[1:] or MIAS)
    print("\n".join(encontrados) or "limpio")
    sys.exit(1 if encontrados else 0)
