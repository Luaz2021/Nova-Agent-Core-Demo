"""Que paginas html de una carpeta usan (directa o indirectamente) unos .css/.js/.mjs tocados.

Lo usa qa.py (paso_web) para no lanzar el humo web sobre todas las paginas cuando solo cambio un css/js.
Solo libreria estandar.
"""
from __future__ import annotations

import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

TOPE_PAGINAS = 12
PROFUNDIDAD = 5

_RE_CSS_IMPORT = re.compile(r"""@import\s+(?:url\(\s*)?["']?([^"')\s;]+)""", re.I)
_RE_JS_IMPORT = (
    re.compile(r"""\bfrom\s*['"]([^'"]+)['"]"""),
    re.compile(r"""\bimport\s*['"]([^'"]+)['"]"""),
    re.compile(r"""\bimport\s*\(\s*['"]([^'"]+)['"]"""),
)
_RE_ESQUEMA = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


class _Refs(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.refs: list[str] = []
        self._en_style = False
        self._en_script = False
        self._script_modulo = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "link" and a.get("href"):
            self.refs.append(a["href"])
        elif tag == "script":
            if a.get("src"):
                self.refs.append(a["src"])
            else:
                self._en_script = True
        elif tag == "style":
            self._en_style = True

    def handle_endtag(self, tag):
        if tag == "style":
            self._en_style = False
        elif tag == "script":
            self._en_script = False

    def handle_data(self, data):
        if self._en_style:
            self.refs.extend(_RE_CSS_IMPORT.findall(data))
        elif self._en_script:
            self.refs.extend(_importes_js(data))


def _importes_js(texto: str) -> list[str]:
    out: list[str] = []
    for rx in _RE_JS_IMPORT:
        out += [m for m in rx.findall(texto) if m.startswith((".", "/"))]
    return out


def _clave(p: Path) -> str:
    try:
        p = p.resolve()
    except OSError:
        pass
    return os.path.normcase(str(p))


def _resolver(ref: str, base: Path, carpeta: Path) -> Path | None:
    ref = ref.strip()
    if not ref or ref.startswith("//") or ref.startswith("#") or _RE_ESQUEMA.match(ref):
        return None
    ref = unquote(re.split(r"[?#]", ref, maxsplit=1)[0])
    if not ref:
        return None
    if ref.startswith("/"):
        return carpeta / ref.lstrip("/")
    return base / ref


def _leer(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _alcanzables(inicial: list[Path], carpeta: Path) -> set[str]:
    """Claves de todos los archivos enlazados + los que importan (css @import, js import), prof. max 5."""
    vistos: set[str] = set()
    pila = [(p, 0) for p in inicial]
    while pila:
        p, nivel = pila.pop()
        k = _clave(p)
        if k in vistos:
            continue
        vistos.add(k)
        if nivel >= PROFUNDIDAD:
            continue
        suf = p.suffix.lower()
        if suf == ".css":
            refs = _RE_CSS_IMPORT.findall(_leer(p))
        elif suf in (".js", ".mjs"):
            refs = _importes_js(_leer(p))
        else:
            continue
        for ref in refs:
            destino = _resolver(ref, p.parent, carpeta)
            if destino is not None:
                pila.append((destino, nivel + 1))
    return vistos


def paginas_afectadas(carpeta: Path, tocados: list[Path], max_muestra: int = 3) -> tuple[list[str], str]:
    carpeta = Path(carpeta)
    paginas = sorted(
        (p for p in carpeta.glob("*") if p.is_file() and p.suffix.lower() in (".html", ".htm")),
        key=lambda p: p.name.lower(),
    )
    if not paginas:
        return [], "sin .html en la carpeta"

    claves = {_clave(Path(t)): Path(t) for t in tocados}
    atribuido: set[str] = set()
    incluyen: list[str] = []
    for pag in paginas:
        parser = _Refs()
        try:
            parser.feed(_leer(pag))
            parser.close()
        except Exception:  # html muy roto: lo que se haya leido vale
            pass
        directos = [d for d in (_resolver(r, pag.parent, carpeta) for r in parser.refs) if d is not None]
        alcance = _alcanzables(directos, carpeta)
        comunes = alcance & claves.keys()
        if comunes:
            incluyen.append(pag.name)
            atribuido |= comunes

    sin_atribuir = sorted(claves[k].name for k in claves if k not in atribuido)
    resultado = list(incluyen)
    notas: list[str] = []
    if len(resultado) > TOPE_PAGINAS:
        notas.append(f"{len(resultado)} paginas enlazan los archivos tocados, reviso solo las {TOPE_PAGINAS} primeras")
        resultado = resultado[:TOPE_PAGINAS]
    elif resultado:
        n = len(resultado)
        notas.append(f"{n} {'pagina enlaza' if n == 1 else 'paginas enlazan'} los css/js tocados")

    if sin_atribuir or not resultado:
        portada = next((p.name for p in paginas if p.name.lower() in ("index.html", "index.htm")), paginas[0].name)
        muestra = [portada] + [p.name for p in paginas if p.name != portada]
        muestra = muestra[: max(1, max_muestra)]
        resultado = sorted(set(resultado) | set(muestra), key=str.lower)
        que = ", ".join(sin_atribuir) if sin_atribuir else "(ningun archivo tocado indicado)"
        notas.append(f"muestreo ({', '.join(muestra)}): ninguna pagina enlaza {que}")
    return sorted(resultado, key=str.lower), "; ".join(notas)
