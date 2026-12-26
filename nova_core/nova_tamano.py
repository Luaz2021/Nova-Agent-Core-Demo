"""15/12 (Claude, plan de las 7 capas): TAMANO del proyecto, el contrato comun de las fases F1-F4.

El tamano vive en el qa.json del proyecto (el que encuentra el QA: <raiz>/qa.json o <proyectos>/<nombre>/qa.json),
en la clave "tamano": "S" | "M" | "L".
  S = CRUD o web simple   M = producto con usuarios y roles   L = grande, con produccion real
Sin clave (o valor raro) -> "" = SIN DECIDIR: las puertas nuevas de las 7 capas NO se aplican (comportamiento de hoy).
Nova lo propone al empezar y el usuario lo confirma; bajarlo en un proyecto real es debilitar el qa.json (candado del QA).

Uso:  tamano(raiz) -> "S" | "M" | "L" | ""      exige(raiz, "M") -> True si el tamano es M o L
CLI:  python nova_tamano.py <raiz>
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

VALIDOS = ("S", "M", "L")
_ORDEN = {"S": 1, "M": 2, "L": 3}
_QA_PY = Path.home() / ".gemini" / "antigravity" / "herramientas" / "qa" / "qa.py"
_QA = None


def _qa():
    global _QA
    if _QA is None:
        spec = importlib.util.spec_from_file_location("nova_qa_tamano", _QA_PY)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _QA = mod
    return _QA


def ruta_qa_json(raiz) -> Path | None:
    try:
        return _qa().buscar_qa_json(Path(str(raiz)))
    except Exception:
        return None


def tamano(raiz) -> str:
    """'S' | 'M' | 'L' segun el qa.json del proyecto, o '' si no hay o no se puede leer."""
    p = ruta_qa_json(raiz)
    if not p:
        return ""
    try:
        v = str(json.loads(p.read_text(encoding="utf-8-sig")).get("tamano") or "").strip().upper()
    except Exception:
        return ""
    return v if v in VALIDOS else ""


def exige(raiz, minimo: str) -> bool:
    """True si el proyecto tiene tamano decidido y es >= minimo ('S' < 'M' < 'L')."""
    t = tamano(raiz)
    return bool(t) and _ORDEN[t] >= _ORDEN[minimo.upper()]


if __name__ == "__main__":
    print(tamano(sys.argv[1] if len(sys.argv) > 1 else ".") or "(sin decidir)")
