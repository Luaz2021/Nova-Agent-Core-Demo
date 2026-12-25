"""reglas_front.py - reglas de FRONTEND del revisor de construccion (17/12). Solo libreria estandar.

Las usa la puerta de openrouter (modo escribir) junto a revisor_construccion.revisar(); tambien sirven sueltas:
  python reglas_front.py <carpeta> [archivo1 archivo2 ...]     (sale con 1 si hay hallazgos)

Reglas (todas cuentan como fallo de la puerta, aunque el revisor general las graduase como AVISA):
  XSS_INNERHTML        innerHTML/outerHTML/insertAdjacentHTML/document.write/dangerouslySetInnerHTML/v-html con algo que no es
                       un texto fijo (variable, plantilla con ${}, concatenacion).
  TOKEN_LOCALSTORAGE   token, jwt, sesion, secreto o contrasena guardados en localStorage/sessionStorage.
  CLAVE_EN_JS          clave de API o secreto literal en codigo del navegador.
Nunca se escribe el valor de una clave en el mensaje.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

EXT_FRONT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".html", ".htm", ".vue", ".svelte"}

RX_INNER = re.compile(r"\.(?:innerHTML|outerHTML)\s*\+?=\s*(?P<rhs>[^;\n]+)|\b(?:insertAdjacentHTML|document\.write(?:ln)?)\s*\((?P<arg>[^;\n]*)"
                      r"|dangerouslySetInnerHTML|\bv-html\s*=")
RX_LITERAL = re.compile(r"""^\s*(?:'[^'$\\]*'|"[^"$\\]*"|`[^`$\\]*`)\s*,?\s*\)?\s*$""")
RX_STORAGE = re.compile(r"""(?:local|session)Storage\s*(?:\.setItem\s*\(\s*|\[\s*)['"`][^'"`]*(?:token|jwt|auth|session|secret|passw|apikey|api_key|refresh)[^'"`]*['"`]""", re.I)
RX_CLAVES = [
    re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\b(?:ghp|gho|xox[bp])[_\-][A-Za-z0-9\-]{20,}"),
    re.compile(r"""(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d)\b['"]?\s*[:=]\s*['"][A-Za-z0-9_\-+/=]{20,}['"]"""),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{20,}"),
]
RX_COMENTARIO = re.compile(r"^\s*(?://|\*|/\*|<!--|#)")


def revisar_texto(rel: str, texto: str) -> list[dict]:
    res: list[dict] = []
    for n, linea in enumerate(texto.splitlines(), 1):
        if RX_COMENTARIO.match(linea):
            continue
        for m in RX_INNER.finditer(linea):
            valor = m.group("rhs") if m.groupdict().get("rhs") is not None else m.group("arg")
            if valor is not None and RX_LITERAL.match(valor):
                continue  # texto fijo: no hay dato que inyectar
            res.append({"regla": "XSS_INNERHTML", "archivo": rel, "linea": n,
                        "mensaje": "HTML armado con datos (innerHTML/insertAdjacentHTML/v-html...): usa textContent o escapa"})
            break
        if RX_STORAGE.search(linea):
            res.append({"regla": "TOKEN_LOCALSTORAGE", "archivo": rel, "linea": n,
                        "mensaje": "token/sesion/secreto en localStorage o sessionStorage: usa cookie HttpOnly"})
        if any(rx.search(linea) for rx in RX_CLAVES):
            res.append({"regla": "CLAVE_EN_JS", "archivo": rel, "linea": n,
                        "mensaje": "clave o secreto literal en codigo del navegador (valor omitido)"})
    return res


def revisar(carpeta, archivos: list[str] | None = None) -> list[dict]:
    """Hallazgos en `archivos` (relativos a la carpeta) o en todos los de frontend de la carpeta."""
    base = Path(carpeta)
    if archivos is None:
        rutas = [p for p in base.rglob("*") if p.suffix.lower() in EXT_FRONT and "node_modules" not in p.parts]
    else:
        rutas = [base / a for a in archivos]
    res: list[dict] = []
    for p in rutas:
        if p.suffix.lower() not in EXT_FRONT or not p.is_file():
            continue
        try:
            texto = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        res += revisar_texto(p.relative_to(base).as_posix(), texto)
    return res


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    hall = revisar(argv[0], argv[1:] or None)
    for h in hall:
        print(f"[{h['regla']}] {h['archivo']}:{h['linea']} {h['mensaje']}")
    print(f"{len(hall)} hallazgos de frontend")
    return 1 if hall else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
