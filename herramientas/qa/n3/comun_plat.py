# -*- coding: utf-8 -*-
"""Piezas comunes de las herramientas de plataforma de n3 (A5, 15/12): flujos_web.py y flet_web.py.

Va aparte de comun.py / comun_web.py para no pisar a las demas herramientas.
- InformeExt: el Informe de n3 con secciones extra ANTES de "## No cubierto" (que sigue siendo siempre la ultima).
- flujos del qa.json, comprobacion de credenciales y matar un arbol de procesos.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

SECRETO_RE = re.compile(r"(?i)(pass|contrase|clave|secret|token|api.?key|pwd)")
VERBOS = ("ir", "rellenar", "clic", "espera_texto", "espera_url")


class InformeExt(comun.Informe):
    """Informe de n3 + secciones propias (lista de (titulo, [lineas])) antes de '## No cubierto'."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.secciones = []

    def escribir(self, resumen=""):
        d = super().escribir(resumen)
        md = self.salida / f"{self.nombre}.md"
        txt = md.read_text(encoding="utf-8")
        i = txt.rfind("\n## No cubierto")
        extra = ""
        for titulo, lineas in self.secciones:
            extra += f"\n## {titulo}\n\n" + "\n".join(comun.limpiar(x) for x in lineas) + "\n"
        cola = txt[i:].replace("- (nada declarado)", "- nada")
        md.write_text(txt[:i] + extra + cola, encoding="utf-8")
        return d


def flujos_de(qa, tipo, solo=None):
    """Flujos del qa.json del tipo pedido. Lanza ValueError si la config no vale (sin imprimir valores)."""
    flujos = qa.get("flujos") or []
    if not isinstance(flujos, list):
        raise ValueError("'flujos' debe ser una lista")
    out = []
    for f in flujos:
        if not isinstance(f, dict) or str(f.get("tipo", "")).lower() != tipo:
            continue
        if not f.get("nombre"):
            raise ValueError("un flujo no tiene 'nombre'")
        if solo and f["nombre"] not in solo:
            continue
        pasos = f.get("pasos")
        if not isinstance(pasos, list):
            raise ValueError(f"flujo {f['nombre']}: 'pasos' debe ser una lista")
        for n, p in enumerate(pasos, 1):
            if not isinstance(p, dict) or not any(k in p for k in VERBOS):
                raise ValueError(f"flujo {f['nombre']}, paso {n}: sin accion conocida ({', '.join(VERBOS)})")
            if "rellenar" in p and "valor" in p and SECRETO_RE.search(str(p["rellenar"])):
                raise ValueError(f"flujo {f['nombre']}, paso {n}: el campo «{p['rellenar']}» parece secreto: usa valor_env, no valor")
        out.append(f)
    if solo:
        faltan = [s for s in solo if s not in {f["nombre"] for f in out}]
        if faltan:
            raise ValueError(f"--solo pide flujos {tipo} que no existen: {', '.join(faltan)}")
    return out


def variables_que_faltan(flujo):
    return sorted({str(p["valor_env"]) for p in flujo.get("pasos", []) if isinstance(p, dict)
                   and "valor_env" in p and str(p["valor_env"]) not in os.environ})


matar_arbol = comun.sistema.matar_arbol


def nombre_seguro(s):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(s)).strip("_") or "flujo"
