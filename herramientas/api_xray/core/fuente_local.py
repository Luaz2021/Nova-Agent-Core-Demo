"""JSON LOCAL (30/11/2026): escanear un JSON PEGADO o un ARCHIVO .json igual que una URL.

Devuelve lo mismo que probe_endpoint (http, backend, pagination, records...) para que el modelo, el diagnostico,
el SQL y la vista funcionen sin cambios. No hay red: ni metodos, ni CORS, ni rutas relacionadas.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from core.http_probe import _detect_pagination, _extract_records


def _nombre_tabla(nombre: str) -> str:
    base = Path(nombre or "datos").stem or "datos"
    return re.sub(r"[^0-9a-zA-Z_]+", "_", base).strip("_").lower() or "datos"


def probe_json(texto: str, nombre: str = "datos") -> dict[str, Any]:
    """texto = el JSON (pegado o leido de un archivo). Lanza json.JSONDecodeError si no es JSON valido."""
    texto = (texto or "").lstrip("﻿").strip()
    if not texto:
        raise ValueError("No hay JSON: pega el contenido o elige un archivo .json.")
    payload = json.loads(texto)
    origen = f"local://{_nombre_tabla(nombre)}"
    records, root_name, root_shape, list_key = _extract_records(payload, origen)
    if root_shape in ("array", "single_object", "scalar"):
        root_name = _nombre_tabla(nombre)  # sin URL: la tabla se llama como el archivo
    if not records:
        raise ValueError("El JSON no tiene registros (esta vacio).")
    pag = _detect_pagination(payload, len(records))
    return {
        "http": {
            "url": origen,
            "final_url": origen,
            "status": 200,
            "latency_ms": 0,
            "size_bytes": len(texto.encode("utf-8")),
            "headers": {},
            "methods": ["LOCAL"],
            "cors_origin": "No aplica (JSON local)",
        },
        "backend": {
            "kind": "local",
            "label": "JSON local (pegado o archivo)",
            "writes_persist": False,
            "summary": "Datos cargados desde un JSON local: no hay API ni red que consultar.",
        },
        "pagination": {**pag, "pages_fetched": 1, "scanned": len(records)},
        "related_routes": [],
        "root_name": root_name,
        "root_shape": root_shape,
        "wrapper_key": list_key,
        "records": records,
    }
