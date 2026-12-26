"""
Auditor SCA de Dependencias a 0 Tokens (Software Composition Analysis).
Inspecciona package.json o requirements.txt buscando vulnerabilidades
y CVEs conocidos con herramientas nativas del ecosistema sin gastar tokens.
Coste: 0 tokens (npm audit / pip-audit / pip).

02/12 (Claude, a pedido del usuario): FAIL-CLOSED. Antes devolvia 0 ("limpio") si pip-audit no estaba o si npm fallaba:
un "todo bien" sin haber mirado nada. Ahora: 0 = revisado y limpio; 1 = vulnerabilidades altas/criticas;
2 = SIN REVISAR (herramienta ausente, error, salida inutil o tiempo agotado). Lo no revisado nunca cuenta como limpio.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SIN_REVISAR = 2  # 02/12: codigo de salida de "no se pudo revisar"


def _pip_audit_cmd() -> list[str] | None:
    """02/12: pip-audit en el PATH o junto al Python que ejecuta esto (nova_env\\Scripts no suele estar en el PATH)."""
    exe = shutil.which("pip-audit")
    if exe:
        return [exe]
    base = Path(sys.executable).resolve().parent
    for d in (base, base / "Scripts"):
        for nombre in ("pip-audit.exe", "pip-audit"):
            if (d / nombre).is_file():
                return [str(d / nombre)]
    if importlib.util.find_spec("pip_audit"):
        return [sys.executable, "-m", "pip_audit"]
    return None


def audit_node(project_dir: Path) -> tuple[int, str]:
    """Ejecuta npm audit y parsea el JSON resultante."""
    pkg_json = project_dir / "package.json"
    if not pkg_json.exists():
        return (0, "[NODE] No se encontro package.json en este directorio.")

    print(f"[SCA NODE] Auditando dependencias en {pkg_json}...")
    try:
        # Intentar ejecucion de npm audit --json
        res = subprocess.run(
            ["npm.cmd", "audit", "--json"] if os.name == "nt" else ["npm", "audit", "--json"],
            cwd=str(project_dir),
            capture_output=True,
            text=True,
            shell=(os.name == "nt"),
            timeout=180,
            encoding="utf-8",
            errors="replace",
        )
        output = res.stdout or res.stderr
        if not output.strip():
            return (SIN_REVISAR, "SIN REVISAR: [NODE] npm audit no devolvio salida.")

        try:
            data = json.loads(output)
        except json.JSONDecodeError:
            # 02/12: salida no JSON (npm ausente, sin lockfile, sin red...) = no se reviso, no "limpio"
            return (SIN_REVISAR, f"SIN REVISAR: [NODE] npm audit no dio JSON valido: {output.strip()[:300]}")

        if data.get("error"):
            err = data["error"]
            msg = err.get("summary") or err.get("code") if isinstance(err, dict) else err
            return (SIN_REVISAR, f"SIN REVISAR: [NODE] npm audit fallo: {str(msg)[:300]}")

        vulns = data.get("metadata", {}).get("vulnerabilities", {})
        critical = vulns.get("critical", 0)
        high = vulns.get("high", 0)
        moderate = vulns.get("moderate", 0)
        low = vulns.get("low", 0)
        total = vulns.get("total", critical + high + moderate + low)

        report = (
            f"[NODE AUDIT] Total: {total} | "
            f"Criticas: {critical} | Altas: {high} | Moderadas: {moderate} | Bajas: {low}"
        )

        if critical > 0 or high > 0:
            return (1, f"ALERTA ROJA: {report}\nAccion: Ejecuta 'npm audit fix' para corregir dependencias inseguras.")
        return (0, f"OK: {report}")

    except Exception as e:
        # 02/12: antes devolvia 0 ("Omitido"): un fallo de npm daba el proyecto por limpio
        return (SIN_REVISAR, f"SIN REVISAR: [NODE] npm no disponible o error al ejecutar ({e})")


def audit_python(project_dir: Path) -> tuple[int, str]:
    """Verifica dependencias en Python con pip-audit."""
    req_file = project_dir / "requirements.txt"
    if not req_file.exists():
        return (0, "[PYTHON] No se encontro requirements.txt.")

    print(f"[SCA PYTHON] Auditando {req_file}...")
    cmd = _pip_audit_cmd()
    if not cmd:
        # 02/12: antes devolvia 0 con una recomendacion; ahora es "SIN REVISAR"
        return (SIN_REVISAR, "SIN REVISAR: [PYTHON] pip-audit no esta instalado (pip install pip-audit): "
                             "las dependencias de Python no se han mirado.")
    try:
        res = subprocess.run(cmd + ["-r", str(req_file), "--format=json"], capture_output=True, text=True,
                             timeout=300, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as e:
        return (SIN_REVISAR, f"SIN REVISAR: [PYTHON] pip-audit no se pudo ejecutar ({e})")
    try:
        datos = json.loads(res.stdout or "")
    except ValueError:
        return (SIN_REVISAR, f"SIN REVISAR: [PYTHON] pip-audit no dio JSON valido (codigo {res.returncode}): "
                             f"{(res.stderr or res.stdout).strip()[-300:]}")
    vulnerables = [d for d in datos.get("dependencies", []) if d.get("vulns")]
    if vulnerables:
        nombres = ", ".join(f"{d.get('name')} {d.get('version', '')}" for d in vulnerables[:10])
        return (1, f"[PYTHON AUDIT ALERTA]: Se detectaron paquetes vulnerables: {nombres}")
    if res.returncode != 0:
        return (SIN_REVISAR, f"SIN REVISAR: [PYTHON] pip-audit termino con codigo {res.returncode} sin resultado util: "
                             f"{res.stderr.strip()[-300:]}")
    return (0, "[PYTHON AUDIT] pip-audit en verde: 0 vulnerabilidades conocidas.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Auditor SCA de dependencias a 0 tokens.")
    parser.add_argument("--path", type=str, default=".", help="Ruta del proyecto a auditar")
    args = parser.parse_args()

    target_dir = Path(args.path).resolve()
    print("=" * 70)
    print(f" [SCA GUARDIAN] INICIANDO AUDITORIA DE DEPENDENCIAS EN: {target_dir}")
    print("=" * 70)

    codigos = []
    for fn in (audit_node, audit_python):
        codigo, msg = fn(target_dir)
        print(msg)
        codigos.append(codigo)

    print("-" * 70)
    if 1 in codigos:
        print("[SCA FALLO] Se detectaron dependencias de alto riesgo que requieren actualizacion.")
        return 1
    if SIN_REVISAR in codigos:
        print("[SCA SIN REVISAR] Parte de las dependencias NO se pudo revisar: no cuenta como limpio.")
        return SIN_REVISAR
    print("[SCA OK] Dependencias revisadas y aprobadas a 0 tokens.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
