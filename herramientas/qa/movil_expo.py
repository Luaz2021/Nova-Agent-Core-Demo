r"""
QA DE FRONT CON EXPO / REACT NATIVE (24/12/2026). Sin emulador ni movil y sin instalar nada.

Busca las carpetas con Expo (vale un monorepo: p. ej. en mobile/) y pasa lo que el propio proyecto ya trae instalado:
  tipos  tsc --noEmit          lint  eslint          tests  jest --ci
Vacio no es limpio: sin node_modules, sin tests o sin tsconfig sale INCOMPLETO, nunca OK.
qa.py nivel1 lo llama solo cuando se toca el front (y pasa solo los tests relacionados con lo tocado).

Uso:  <PYTHON> movil_expo.py <carpeta del proyecto> [--cobertura 60] [--json]
Codigos: 0 OK · 1 FALLA · 2 INCOMPLETO · 3 no hay ningun proyecto Expo
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IGNORAR = {"node_modules", ".git", "android", "ios", ".expo", "dist", "build", "coverage", "vendor", ".venv", "venv"}
EXT = {".ts", ".tsx", ".js", ".jsx"}
TOPE = 240


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def es_expo(pkg: Path) -> bool:
    d = _json(pkg)
    deps = {**(d.get("dependencies") or {}), **(d.get("devDependencies") or {})}
    return bool({"expo", "react-native"} & set(deps))


def carpetas(raiz: Path, hondo: int = 3) -> list[Path]:
    """Carpetas con un package.json de Expo o React Native."""
    out = []
    for dp, dirs, files in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in IGNORAR] if len(Path(dp).relative_to(raiz).parts) < hondo else []
        if "package.json" in files and es_expo(Path(dp) / "package.json"):
            out.append(Path(dp))
    return sorted(out)


def _correr(cmd: list[str], cwd: Path, tope: float) -> tuple[int | None, str]:
    env = {**os.environ, "CI": "1", "NO_COLOR": "1", "FORCE_COLOR": "0", "EXPO_NO_TELEMETRY": "1"}
    try:
        r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, timeout=tope, env=env)
        return r.returncode, (r.stdout + b"\n" + r.stderr).decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return None, f"agoto el tiempo ({tope:.0f} s)"
    except OSError as e:
        return -1, f"no se pudo lanzar: {e}"


def _bin(carpeta: Path, paquete: str, nombre: str) -> Path | None:
    """El ejecutable js de un paquete instalado (sin npx: npx podria descargarlo). Mira tambien las carpetas de arriba (monorepo)."""
    for base in (carpeta, *list(carpeta.parents)[:3]):
        p = base / "node_modules" / paquete
        b = _json(p / "package.json").get("bin")
        ruta = b.get(nombre) if isinstance(b, dict) else b
        if ruta and (p / ruta).is_file():
            return (p / ruta).resolve()
    return None


def _corto(t: str, n: int = 260) -> str:
    return " ".join(t.split())[-n:]


def _tests(carpeta: Path) -> list[Path]:
    out = []
    for dp, dirs, files in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        out += [Path(dp) / f for f in files if re.search(r"\.(?:test|spec)\.[jt]sx?$", f) or (Path(dp).name == "__tests__" and Path(f).suffix in EXT)]
    return out


def revisar(carpeta: Path, tocados: list[Path] | None = None, cobertura: float | None = None, correr=_correr, node: str | None = None) -> list[dict]:
    """[{que, estado: OK|FALLA|INCOMPLETO, detalle}]. Con tocados: lint y tests solo de eso."""
    node = node or shutil.which("node")
    res = []

    def pon(que, estado, detalle=""):
        res.append({"que": que, "estado": estado, "detalle": detalle})
    if not node:
        pon("node", "INCOMPLETO", "Node no esta instalado")
        return res
    if not (carpeta / "node_modules").is_dir() and not _bin(carpeta, "typescript", "tsc"):
        pon("dependencias", "INCOMPLETO", f"falta node_modules: ejecutar npm ci en {carpeta.name}")
        return res
    codigo = [p for p in tocados or [] if p.suffix.lower() in EXT]

    # ---- tipos
    tsc = _bin(carpeta, "typescript", "tsc")
    if not (carpeta / "tsconfig.json").is_file():
        pon("tipos", "INCOMPLETO", "no hay tsconfig.json")
    elif not tsc:
        pon("tipos", "INCOMPLETO", "TypeScript no esta instalado")
    else:
        rc, out = correr([node, str(tsc), "--noEmit", "--pretty", "false"], carpeta, TOPE)
        errores = re.findall(r"(?m)^.+?\(\d+,\d+\): error TS\d+: .*$", out)
        if rc == 0:
            pon("tipos", "OK")
        elif rc is None:
            pon("tipos", "INCOMPLETO", out)
        elif errores:
            pon("tipos", "FALLA", f"{len(errores)} errores: " + " | ".join(x[:170] for x in errores[:3]))
        else:
            pon("tipos", "FALLA", _corto(out))

    # ---- lint
    esl = _bin(carpeta, "eslint", "eslint")
    if not esl or not any((carpeta / f"eslint.config.{e}").is_file() for e in ("js", "mjs", "cjs", "ts")):
        pon("lint", "INCOMPLETO", "ESLint no esta instalado o no tiene eslint.config")
    else:
        rc, out = correr([node, str(esl), "--format", "json", "--no-warn-ignored", *([str(p) for p in codigo] or ["."])], carpeta, TOPE)
        try:
            d = json.loads(out[out.index("["):out.rindex("]") + 1])
            err, avi = sum(x["errorCount"] for x in d), sum(x["warningCount"] for x in d)
        except (ValueError, KeyError, TypeError):
            pon("lint", "INCOMPLETO", _corto(out))
        else:
            malos = [f"{Path(x['filePath']).name}:{m.get('line', '?')} {m.get('ruleId')}" for x in d for m in x["messages"] if m.get("severity") == 2]
            if err:
                pon("lint", "FALLA", f"{err} errores: " + " | ".join(malos[:4]))
            elif not d:
                pon("lint", "INCOMPLETO", "ESLint no ha mirado ningun archivo")
            else:
                pon("lint", "OK", f"{len(d)} archivos" + (f", {avi} avisos" if avi else ""))

    # ---- tests
    jest = _bin(carpeta, "jest", "jest")
    if not _tests(carpeta):
        pon("tests", "INCOMPLETO", "no hay ningun test")
    elif not jest:
        pon("tests", "INCOMPLETO", "Jest no esta instalado")
    else:
        with tempfile.TemporaryDirectory() as t:
            sal = Path(t) / "jest.json"
            cmd = [node, str(jest), "--ci", "--json", f"--outputFile={sal}"]
            if cobertura is not None:
                cmd += ["--coverage", "--coverageReporters=json-summary", f"--coverageDirectory={t}"]
            if codigo:
                cmd += ["--passWithNoTests", "--findRelatedTests", *[str(p) for p in codigo]]
            rc, out = correr(cmd, carpeta, TOPE)
            d, cob = _json(sal), _json(Path(t) / "coverage-summary.json")
        total, mal = d.get("numTotalTests"), (d.get("numFailedTests") or 0) + (d.get("numRuntimeErrorTestSuites") or 0)
        if rc is None or total is None:
            pon("tests", "INCOMPLETO" if rc is None else "FALLA", _corto(out))
        elif mal or rc != 0:
            nombres = [a["fullName"] for s in d.get("testResults") or [] for a in s.get("assertionResults") or [] if a.get("status") == "failed"]
            pon("tests", "FALLA", f"{mal} de {total} fallan: " + (" | ".join(nombres[:4]) or _corto(out)))
        elif not total:
            pon("tests", "INCOMPLETO", "ningun test toca lo que se ha cambiado" if codigo else "Jest no ha ejecutado ningun test")
        else:
            saltados = (d.get("numPendingTests") or 0) + (d.get("numTodoTests") or 0)
            pon("tests", "OK" if saltados < total else "INCOMPLETO", f"{total - saltados} bien" + (f", {saltados} saltados" if saltados else ""))
        if cobertura is not None:
            pct = ((cob.get("total") or {}).get("lines") or {}).get("pct")
            if not isinstance(pct, (int, float)):
                pon("cobertura", "INCOMPLETO", "Jest no ha dado la cobertura")
            else:
                pon("cobertura", "OK" if pct >= cobertura else "FALLA", f"{pct} % de lineas (se pide {cobertura:g} %)")
    return res


def resultado(filas: list[dict]) -> str:
    e = {f["estado"] for f in filas}
    return "FALLA" if "FALLA" in e else "INCOMPLETO" if "INCOMPLETO" in e or not e else "OK"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tipos, lint y tests del front con Expo / React Native")
    ap.add_argument("proyecto")
    ap.add_argument("--cobertura", type=float, metavar="PCT", help="exige ese %% de lineas cubiertas")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    raiz = Path(a.proyecto).resolve()
    cs = carpetas(raiz) if raiz.is_dir() else []
    if not cs:
        print(f"[EXPO] No hay ningun proyecto Expo o React Native en {raiz}")
        return 3
    todo = {c.relative_to(raiz).as_posix(): revisar(c, cobertura=a.cobertura) for c in cs}
    final = resultado([f for fs in todo.values() for f in fs])
    if a.json:
        print(json.dumps({"resultado": final, "carpetas": todo}, ensure_ascii=False, indent=1))
    else:
        for c, fs in todo.items():
            for f in fs:
                print(f"[EXPO] {c} · {f['que']}: {f['estado']}" + (f" · {f['detalle']}" if f["detalle"] else ""))
        print(f"[EXPO] {final}")
    return {"OK": 0, "FALLA": 1, "INCOMPLETO": 2}[final]


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
