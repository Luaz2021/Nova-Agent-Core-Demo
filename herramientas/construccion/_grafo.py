"""Grafo de imports de un proyecto Python (solo libreria estandar, 0 tokens).

Lo usan arquitectura.py (diagnostico y contrato) y revisor_construccion.py
(comprobador de capas), para que los dos vean exactamente lo mismo.
"""
from __future__ import annotations

import ast
import os
from dataclasses import dataclass, field
from pathlib import Path

IGNORAR_DIRS = {".git", "node_modules", ".venv", "venv", "env", "__pycache__", "dist", "build", ".next",
                "site-packages", "_backups", ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".tox", "vendor"}
DIRS_TEST = {"tests", "test", "testing"}


def listar_py(carpeta: Path, incluir_tests: bool = False) -> list[Path]:
    salida: list[Path] = []
    for dp, dns, fns in os.walk(carpeta):
        dns[:] = [d for d in dns if d not in IGNORAR_DIRS and (incluir_tests or d not in DIRS_TEST)]
        for fn in fns:
            if fn.endswith(".py") and (incluir_tests or not fn.startswith("test_")):
                salida.append(Path(dp) / fn)
    return sorted(salida)


def raiz_modulos(carpeta: Path) -> Path:
    src = carpeta / "src"
    if src.is_dir() and listar_py(src):
        return src
    return carpeta


def nombre_modulo(raiz: Path, ruta: Path) -> str:
    partes = list(ruta.relative_to(raiz).with_suffix("").parts)
    if partes and partes[-1] == "__init__":
        partes.pop()
    return ".".join(partes)


@dataclass
class Grafo:
    raiz: Path
    carpeta: Path
    modulos: dict[str, Path] = field(default_factory=dict)
    conocidos: set[str] = field(default_factory=set)
    imports: list[tuple[str, str, str, int]] = field(default_factory=list)  # src, tgt, ruta_rel, linea

    def raices(self) -> list[str]:
        """Paquetes de primer nivel (carpetas), no scripts sueltos."""
        r = set()
        for m, p in self.modulos.items():
            if "." in m or p.name == "__init__.py":
                r.add(m.split(".")[0])
        return sorted(r)


def _resolver(base: str, nombres: list[str], conocidos: set[str]) -> list[str]:
    res = []
    for n in nombres:
        c = f"{base}.{n}" if base else n
        if c in conocidos:
            res.append(c)
    if not res and base in conocidos:
        res.append(base)
    return res


def construir(carpeta: Path) -> Grafo:
    carpeta = carpeta.resolve()
    raiz = raiz_modulos(carpeta)
    g = Grafo(raiz=raiz, carpeta=carpeta)
    for p in listar_py(raiz):
        m = nombre_modulo(raiz, p)
        if not m:
            continue
        g.modulos[m] = p
        partes = m.split(".")
        for i in range(1, len(partes) + 1):
            g.conocidos.add(".".join(partes[:i]))
    for m, p in g.modulos.items():
        try:
            arbol = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
        except SyntaxError:
            continue
        rel = p.relative_to(carpeta).as_posix()
        es_init = p.name == "__init__.py"
        paquete = m if es_init else (m.rsplit(".", 1)[0] if "." in m else "")
        for nodo in ast.walk(arbol):
            objetivos: list[str] = []
            if isinstance(nodo, ast.Import):
                for a in nodo.names:
                    partes = a.name.split(".")
                    for i in range(len(partes), 0, -1):
                        c = ".".join(partes[:i])
                        if c in g.conocidos:
                            objetivos.append(c)
                            break
            elif isinstance(nodo, ast.ImportFrom):
                base = nodo.module or ""
                if nodo.level:
                    pp = paquete.split(".") if paquete else []
                    sub = nodo.level - 1
                    pp = pp[:len(pp) - sub] if sub <= len(pp) else []
                    base = ".".join(pp + ([base] if base else []))
                objetivos = _resolver(base, [a.name for a in nodo.names], g.conocidos)
            for t in objetivos:
                if t != m:
                    g.imports.append((m, t, rel, nodo.lineno))
    return g


def pertenece(modulo: str, prefijo: str) -> bool:
    return modulo == prefijo or modulo.startswith(prefijo + ".")
