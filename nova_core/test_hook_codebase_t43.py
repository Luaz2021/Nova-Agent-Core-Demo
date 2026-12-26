# -*- coding: utf-8 -*-
"""T-43 (13/12/2026, Claude): al encender 'codebase' por "revisa el proyecto <ruta>", el aviso del hook manda usar
radiografia.py por CLI (funciona sin reabrir Antigravity) y NO manda parar ni pedir reabrir. subprocess.run simulado:
no toca la configuracion de MCP de verdad."""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_hook_turno as ht  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="t43_"))
ht.apuntar = lambda *_a, **_k: None
resultados: list[bool] = []


def check(nombre: str, ok: bool, detalle: str = "") -> None:
    resultados.append(bool(ok))
    print(("OK  " if ok else "MAL ") + nombre + ("" if ok else f"  [{detalle[:300]}]"))


class _R:
    def __init__(self, txt: str):
        self.stdout = txt.encode("utf-8")


def aviso(pedido: str, salida_mcp: str) -> str:
    orig = subprocess.run
    subprocess.run = lambda *a, **k: _R(salida_mcp)
    try:
        return ht.interruptor_mcp({"invocationNum": 0, "lastUserInput": pedido, "conversationId": "t43-prueba"})
    finally:
        subprocess.run = orig


a = aviso(r"revisa el proyecto C:\proyectos\reservas_mini", "codebase activado (reabre Antigravity)")
check("T-43: el aviso manda usar radiografia.py analizar", "radiografia.py" in a and "analizar" in a, a)
check("T-43: el aviso dice que NO pare ni pida reabrir", "No pares ni pidas reabrir" in a, a)
check("T-43: ya no manda decir 'cierra y abre Antigravity y repite el pedido' y PARA",
      "repite el pedido" not in a and "y PARA" not in a, a)
check("T-43: reabrir solo si hace falta el MCP", "Solo si necesitas" in a and "cierre y abra Antigravity" in a, a)
b = aviso("me revisas el postgres de la base de datos", "postgres activado (reabre Antigravity)")
check("otro MCP (postgres) sin recarga: sigue el aviso de siempre (reabrir y PARA)", "repite el pedido" in b and "PARA" in b, b)
c = aviso(r"revisa el proyecto C:\x", "codebase ya estaba activo")
check("codebase ya activo: sin aviso de reabrir", "reabr" not in c.lower(), c)
d = aviso(r"revisa el proyecto C:\x", "codebase NO INSTALADO")
check("codebase no instalado: trabaja sin el y ofrece instalarlo", "no esta instalado" in d and "instalar" in d, d)

print(f"{sum(resultados)}/{len(resultados)}")
sys.exit(0 if all(resultados) else 1)
