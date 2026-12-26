"""nova_auditoria_dependencias.py - enganche T-98 -> T-101 (20/12/2026).

Auditor de dependencias que usa `nova_ciclo_prod.py dependencias` (C9). Llama al orquestador de seguridad multilenguaje
(antigravity/herramientas/seguridad/multilenguaje/orquestador_seguridad.py) y se queda SOLO con lo de dependencias:
los hallazgos VULN_DEPENDENCIA y el estado de las herramientas de dependencias (npm-audit, osv-scanner, govulncheck,
cargo-audit, cargo-deny, dotnet-vulnerable, pip-audit, composer-audit, dependency-check).

Uso:  python nova_auditoria_dependencias.py --proyecto RAIZ [--json]
Codigos: 0 sin hallazgos BLOQUEA/AVISA de dependencias; 1 con ellos; 3 NO PROBADO (ninguna herramienta de dependencias
pudo ejecutarse, o alguna dio ERROR sin hallazgos: no se puede decir "limpio"); 2 uso.
JSON: {"codigo": n, "mensajes": [...], "herramientas": [...]}  (el ultimo mensaje es el resumen).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ORQUESTADOR = AQUI.parent / "antigravity" / "herramientas" / "seguridad" / "multilenguaje" / "orquestador_seguridad.py"
HERRAMIENTAS_DEP = {"npm-audit", "osv-scanner", "govulncheck", "cargo-audit", "cargo-deny", "dotnet-vulnerable",
                    "pip-audit", "composer-audit", "dependency-check"}
REGLA_DEP = "VULN_DEPENDENCIA"
TIMEOUT = 540


def ejecutar_orquestador(raiz: Path) -> dict | None:
    """Lanza el orquestador y devuelve su JSON, o None si no se pudo ejecutar o no dio JSON."""
    informe = Path(tempfile.gettempdir()) / "nova_auditoria_dependencias" / f"{raiz.name}.md"
    cmd = [sys.executable, str(ORQUESTADOR), str(raiz), "--json", "--informe", str(informe)]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    try:
        datos = json.loads(r.stdout.decode("utf-8", "replace"))
    except ValueError:
        return None
    return datos if isinstance(datos, dict) else None


def auditar(raiz, ejecutor=None) -> tuple[int, dict]:
    raiz = Path(raiz)
    if not raiz.is_dir():
        return 2, {"codigo": 2, "mensajes": [f"la carpeta {raiz} no existe"], "herramientas": []}
    datos = (ejecutor or ejecutar_orquestador)(raiz)
    if not datos:
        return 3, {"codigo": 3, "mensajes": ["NO PROBADO: el orquestador de seguridad no se pudo ejecutar"], "herramientas": []}
    herr = [(str(n), str(e)) for n, e in (datos.get("herramientas") or []) if n in HERRAMIENTAS_DEP]
    hall = [h for h in (datos.get("hallazgos") or []) if h.get("regla") == REGLA_DEP and h.get("grado") in ("BLOQUEA", "AVISA")]
    corridas = [n for n, e in herr if not e.startswith(("NO APLICA", "NO INSTALADO", "SIN REVISAR", "PARCIAL", "ERROR"))]
    errores = [n for n, e in herr if e.startswith("ERROR")]
    msgs = [f"[{h.get('grado')}] {h.get('archivo')}: {str(h.get('mensaje', ''))[:150]}" for h in hall]
    if hall:
        codigo = 1
        msgs.append(f"{len(hall)} hallazgo(s) de dependencias")
    elif not corridas or errores:
        codigo = 3
        motivo = ("ninguna herramienta de dependencias se pudo ejecutar" if not corridas
                  else "la herramienta " + ", ".join(errores) + " dio ERROR")
        faltan = [f["herramienta"] for f in datos.get("faltan") or [] if f.get("herramienta") in HERRAMIENTAS_DEP]
        msgs.append(f"NO PROBADO: {motivo}" + (f" (faltan: {', '.join(faltan)})" if faltan else ""))
    else:
        codigo = 0
        msgs.append("sin hallazgos de dependencias (" + ", ".join(corridas) + ")")
    return codigo, {"codigo": codigo, "mensajes": msgs, "herramientas": [{"nombre": n, "estado": e} for n, e in herr]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Auditoria de dependencias (T-98) para nova_ciclo_prod.py dependencias.")
    ap.add_argument("--proyecto", required=True)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    codigo, res = auditar(a.proyecto)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        for m in res["mensajes"]:
            print(m)
    return codigo


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
