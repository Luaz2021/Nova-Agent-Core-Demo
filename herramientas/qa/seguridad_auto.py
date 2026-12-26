# -*- coding: utf-8 -*-
"""15/12 (plan 7 capas, F2): LANZADOR REAL de semgrep, gitleaks y osv-scanner para las listas del QA.

Las listas (api_backend, web, movil, escritorio) prometen "auto: semgrep | gitleaks | osv-scanner" en el nivel 3 y hasta hoy
ningun runner los lanzaba. Este lanzador REUTILIZA los tres escaneres de `herramientas/seguridad/nova_seguridad.py`
(_semgrep, _gitleaks, _osv: mismo manejo de Windows, de errores y de codigos de salida) y los traduce al contrato de las
herramientas n3 (`n3/integracion.py`):

  codigo 0 = OK          (limpio, o solo hallazgos MEDIA/BAJA, que se anotan)
  codigo 1 = FALLA       (algun hallazgo ALTA o CRITICA)
  codigo 2 = INCOMPLETO  (la herramienta fallo al ejecutarse: ERROR; nunca cuenta como limpio)
  codigo 3 = NO EJECUTADA (no esta instalada o config invalida; con una linea de COMO INSTALARLA; nunca OK)

Lo llama `nivel3.py --auto` (via integracion.py) una vez por herramienta y tambien se puede lanzar a mano:
  <PYTHON> seguridad_auto.py --proyecto <ruta> [--herramienta semgrep|gitleaks|osv-scanner|todas] [--salida <carpeta>] [--json]
Resultado: <salida>\\<herramienta>\\<herramienta>.json y .md (por defecto en la carpeta del QA del proyecto, n3_<fecha>\\seguridad).
Solo usa la libreria estandar y nova_seguridad: corre con el Python de Nova (no necesita el entorno qa-n3).
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
NS_PY = AQUI.parent / "seguridad" / "nova_seguridad.py"
HERRAMIENTAS = ("semgrep", "gitleaks", "osv-scanner")
HERRAMIENTAS_PHP = ("composer-audit",)  # 17/12: solo entra en "todas" si el proyecto trae composer.lock o composer.json (24/12)
ALTAS = ("CRITICA", "ALTA")
RE_AUTO = re.compile(r"(?i)auto:\s*(semgrep|gitleaks|osv-scanner|composer-audit)")

_WIN, _MAC = sys.platform == "win32", sys.platform == "darwin"
COMO_INSTALAR = {  # con permiso del usuario
    "semgrep": "brew install semgrep (o `uv tool install semgrep`)" if _MAC else "uv tool install semgrep",
    "gitleaks": ("winget install --id Gitleaks.Gitleaks" if _WIN else "brew install gitleaks" if _MAC
                 else "binario de github.com/gitleaks/gitleaks/releases o tu gestor de paquetes"),
    "osv-scanner": ("winget install --id Google.OSVScanner" if _WIN else "brew install osv-scanner" if _MAC
                    else "binario de github.com/google/osv-scanner/releases o tu gestor de paquetes"),
    "composer-audit": "instalar Composer (https://getcomposer.org/download/, con PHP en el PATH); sin el, las dependencias PHP quedan SIN revisar",
}
CODIGO = {"OK": 0, "FALLA": 1, "INCOMPLETO": 2, "NO EJECUTADA": 3}

_NS = None


def _ns():
    """nova_seguridad.py por ruta (no esta en sys.path). Se puede sustituir en los tests (seguridad_auto._NS = modulo falso)."""
    global _NS
    if _NS is None:
        spec = importlib.util.spec_from_file_location("nova_seguridad_qa", NS_PY)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        sys.path.insert(0, str(NS_PY.parent))
        spec.loader.exec_module(mod)
        _NS = mod
    return _NS


# ------------------------------------------------------------------ que listas lo piden
def herramientas_en_listas(nombres_listas, carpeta_listas: Path | None = None) -> dict[str, list[str]]:
    """{herramienta: [ids de las listas que la piden con 'auto: <herramienta>']} para las listas del proyecto."""
    if carpeta_listas is None:
        import os

        carpeta_listas = Path(os.environ.get("NOVA_QA_LISTAS") or (AQUI / "listas"))
    out: dict[str, list[str]] = {}
    for n in nombres_listas or []:
        p = Path(carpeta_listas) / f"{n}.md"
        try:
            texto = p.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        for linea in texto.splitlines():
            m = RE_AUTO.search(linea)
            celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
            if m and celdas and re.fullmatch(r"[A-Za-z]+-\d+", celdas[0]):
                out.setdefault(m.group(1).lower(), []).append(celdas[0])
    return out


# ------------------------------------------------------------------ ejecucion
def _juzgar(nombre: str, candidatos: list[dict], estado: str, notas: list[str]) -> tuple[str, str, list[dict]]:
    """(estado n3, motivo, hallazgos que fallan) a partir de lo que devuelve el escaner de nova_seguridad."""
    est = (estado or "").strip()
    if est.startswith("NO INSTALADO"):
        return "NO EJECUTADA", f"{nombre} no esta instalado: {COMO_INSTALAR[nombre]}", []
    if est.startswith("ERROR"):
        return "INCOMPLETO", est[:200], []
    if est.startswith("SIN REVISAR"):
        return "INCOMPLETO", est[:200], []
    if est.startswith("PARCIAL"):  # p. ej. Semgrep sin red: solo las reglas propias. Un alto sigue fallando; sin altos NO es limpio.
        altos = [c for c in candidatos if c.get("sev") in ALTAS]
        if altos:
            return "FALLA", f"{len(altos)} hallazgo(s) alto(s) o critico(s) (revision parcial: {est[:120]})", altos
        return "INCOMPLETO", est[:200], []
    if not (est.startswith("OK") or est == "HALLAZGOS"):
        return "INCOMPLETO", f"estado desconocido del escaner: {est[:100]!r} (no cuenta como limpio)", []
    altos = [c for c in candidatos if c.get("sev") in ALTAS]
    if altos:
        return "FALLA", f"{len(altos)} hallazgo(s) alto(s) o critico(s)", altos
    bajos = len(candidatos)
    return "OK", (f"limpio de altos/criticos; {bajos} hallazgo(s) medio(s)/bajo(s) anotados" if bajos else ""), []


def correr(raiz, nombre: str, salida: Path) -> dict:
    """Lanza UNA herramienta sobre el proyecto y escribe <salida>/<nombre>.json y .md. Devuelve el dict del resultado."""
    raiz, salida = Path(raiz), Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    ns = _ns()
    try:
        if nombre == "semgrep":
            cand, est, notas = ns._semgrep(raiz)
        elif nombre == "gitleaks":
            cand, est, notas = ns._gitleaks(raiz, salida)
        elif nombre == "osv-scanner":
            cand, est, notas = ns._osv(raiz)
        elif nombre == "composer-audit":
            cand, est, notas = ns._composer(raiz)  # composer audit --locked --no-dev; sin Composer = PARCIAL (INCOMPLETO), nunca OK
        else:
            raise ValueError(f"herramienta desconocida: {nombre}")
        resultado, motivo, altos = _juzgar(nombre, cand, est, notas)
    except Exception as ex:  # una herramienta rota nunca da OK
        cand, est, notas, altos = [], f"ERROR: {type(ex).__name__}: {str(ex)[:150]}", [], []
        resultado, motivo = "INCOMPLETO", est
    listas = herramientas_en_listas(_listas_del_proyecto(raiz)).get(nombre, [])
    d = {"herramienta": nombre, "resultado": resultado, "estado_escaner": est, "motivo": motivo, "fecha": dt.date.today().isoformat(),
         "ids": {i: resultado for i in listas if resultado in ("OK", "FALLA")},
         "fallos": [{"id": (listas[0] if listas else nombre),
                     "que": f"{c.get('que', '')} ({c.get('donde', '')})"[:200]} for c in altos],
         "no_cubierto": ([motivo] if resultado in ("NO EJECUTADA", "INCOMPLETO") else []) + [str(n)[:200] for n in notas],
         "hallazgos": len(cand), "altos": len(altos), "resultado_n3": resultado}
    (salida / f"{nombre}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / f"{nombre}.md").write_text(_markdown(d, cand), encoding="utf-8")
    return d


def _markdown(d: dict, cand: list[dict]) -> str:
    L = [f"# Seguridad automatica: {d['herramienta']} ({d['fecha']})", "", f"- Resultado: **{d['resultado']}**",
         f"- Estado del escaner: {d['estado_escaner']}"]
    if d["motivo"]:
        L.append(f"- Motivo: {d['motivo']}")
    L += [f"- Hallazgos: {d['hallazgos']} (altos o criticos: {d['altos']})", ""]
    for c in sorted(cand, key=lambda x: (x.get("sev") not in ALTAS, x.get("sev", "")))[:50]:
        L.append(f"- [{c.get('sev')}] {c.get('que', '')} — `{c.get('donde', '')}`")
    # 15/12 (prueba en real): convenio de n3, el .md acaba SIEMPRE con "## No cubierto" (vinetas o "- nada")
    L += ["", "## No cubierto", ""] + ([f"- {x}" for x in d.get("no_cubierto") or []] or ["- nada"])
    return "\n".join(L) + "\n"


def _listas_del_proyecto(raiz: Path) -> list[str]:
    try:
        spec = importlib.util.spec_from_file_location("nova_nivel3_sa", AQUI / "nivel3.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return list(mod.listas_del_proyecto(raiz)[0])
    except Exception:
        return []


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="seguridad_auto.py", description="Lanza semgrep, gitleaks y osv-scanner (QA nivel 3).")
    ap.add_argument("--proyecto", required=True)
    ap.add_argument("--herramienta", default="todas", help="semgrep | gitleaks | osv-scanner | composer-audit | todas")
    ap.add_argument("--salida", help="carpeta de salida (por defecto <carpeta QA>\\n3_<fecha>\\seguridad)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    raiz = Path(a.proyecto)
    if not raiz.is_dir():
        print(f"ERROR: no existe la carpeta {raiz}")
        return 3
    if a.herramienta != "todas" and a.herramienta not in HERRAMIENTAS + HERRAMIENTAS_PHP:
        print(f"ERROR: herramienta desconocida {a.herramienta}")
        return 3
    if a.salida:
        base = Path(a.salida)
    else:
        spec = importlib.util.spec_from_file_location("nova_qa_sa", AQUI / "qa.py")
        qa = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(qa)
        base = qa.carpeta_qa(raiz) / f"n3_{dt.date.today().isoformat()}" / "seguridad"
    nombres = (HERRAMIENTAS + (HERRAMIENTAS_PHP if (raiz / "composer.lock").is_file() or (raiz / "composer.json").is_file() else ())) if a.herramienta == "todas" else (a.herramienta,)
    res = []
    for n in nombres:
        # con una sola herramienta y --salida (modo integracion) se escribe directo en --salida; con varias, una subcarpeta cada una
        res.append(correr(raiz, n, base if (a.salida and len(nombres) == 1) else base / n))
    peor = max((CODIGO[r["resultado"]] for r in res), key=lambda c: {0: 0, 2: 1, 3: 2, 1: 3}[c], default=0)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        for r in res:
            print(f"SEGURIDAD {r['herramienta']}: {r['resultado']}" + (f" ({r['motivo']})" if r["motivo"] else ""))
    return peor


if __name__ == "__main__":
    sys.exit(main())
