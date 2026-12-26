"""resumen_frenos.py (13/12, Claude con OK del usuario): resume los deny/force_ask de la telemetria REAL de los hooks para
medir FALSOS POSITIVOS y bajar de BLOQUEA a AVISA las reglas que mas fallen.
Lee las telemetrias de todos los equipos (nova_rutas.registros_dir, Drive) y la local, excluye conversaciones de prueba
(mismos prefijos que nova_hook.py) y filas "externo", y agrupa por FAMILIA de motivo ("FRENO DE REESCRITURA",
"MODO ARREGLO", "FUERA DE SU ZONA", "BORRAR"...): conteo, % del total, conversaciones distintas, primera/ultima fecha y
cuantas veces la misma herramienta+ruta se repitio justo despues con allow/auto_approve (posible falso positivo: el
freno se salto o se reintento).
Uso: python resumen_frenos.py [--desde AAAA-MM-DD] [--json]"""
from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

RE_PRUEBA = re.compile(r"(?i)^(prueba|zz-|sonda|t9\d+-|test|doctor)")
LOCAL = Path.home() / ".gemini" / "antigravity" / "memory" / "registros" / "telemetria_hooks.jsonl"


def archivos() -> list[Path]:
    rutas: set[Path] = set()  # 24/12: Drive por nova_rutas (vale con cualquier letra)
    try:
        sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
        import nova_rutas

        rutas |= {Path(p) for p in glob.glob(str(nova_rutas.registros_dir(crear=False).parent / "*" / "telemetria_hooks.jsonl"))}
    except Exception:  # noqa: BLE001
        pass
    if LOCAL.is_file():
        rutas.add(LOCAL)
    return sorted(rutas)


def familia(motivo: str) -> str:
    m = re.sub(r"\s*\(lo vigila un hook\)", "", (motivo or "").strip())
    if not m:
        return "(SIN MOTIVO)"
    if m.startswith("SIN_MOTIVO"):
        return "SIN_MOTIVO (hook)"
    cabeza = m.split(":", 1)[0] if ":" in m[:60] else " ".join(m.split()[:5])
    cabeza = re.sub(r"^\S+\.(?:[A-Za-z0-9]{1,5})\b", "<archivo>", cabeza.strip())  # nombre de archivo al inicio
    cabeza = re.sub(r"^\S*(?:\.[a-z]{2,4}|-\d{4})\S*", "<archivo>", cabeza)
    cabeza = re.sub(r"\d+(?:[.,]\d+)?", "N", cabeza)
    return cabeza.upper()[:40]


def leer(desde: str) -> list[dict]:
    filas = []
    for f in archivos():
        try:
            with f.open(encoding="utf-8", errors="replace") as fh:
                for n, linea in enumerate(fh):
                    try:
                        o = json.loads(linea)
                    except ValueError:
                        continue
                    if not isinstance(o, dict) or str(o.get("t", ""))[:10] < desde:
                        continue
                    if o.get("externo") or RE_PRUEBA.match(str(o.get("conv") or "")):
                        continue
                    o["_orden"] = (str(o.get("t", "")), str(f), n)
                    filas.append(o)
        except OSError:
            continue
    filas.sort(key=lambda o: o["_orden"])
    return filas


def resumir(filas: list[dict]) -> list[dict]:
    pre = [o for o in filas if o.get("evento") == "PreToolUse" or "herramienta" in o]
    grupos: dict = defaultdict(lambda: {"n": 0, "convs": set(), "primera": "", "ultima": "", "reintento_allow": 0})
    ultimo_freno: dict = {}  # (conv, herramienta, ruta) -> familia del ultimo freno sin resolver
    for o in pre:
        clave = (o.get("conv"), o.get("herramienta"), o.get("ruta") or o.get("comando"))
        if o.get("decision") in ("deny", "force_ask"):
            fam = familia(o.get("motivo", ""))
            g = grupos[fam]
            g["n"] += 1
            g["convs"].add(o.get("conv"))
            g["primera"] = g["primera"] or o["t"]
            g["ultima"] = o["t"]
            ultimo_freno[clave] = fam
        elif o.get("decision") in ("allow", "auto_approve") and clave in ultimo_freno:
            grupos[ultimo_freno.pop(clave)]["reintento_allow"] += 1
    total = sum(g["n"] for g in grupos.values()) or 1
    return sorted(({"familia": f, "n": g["n"], "pct": round(100 * g["n"] / total, 1), "convs": len(g["convs"]),
                    "primera": g["primera"][:10], "ultima": g["ultima"][:10], "repetido_con_allow": g["reintento_allow"]}
                   for f, g in grupos.items()), key=lambda x: -x["n"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--desde", default="0000-00-00", help="AAAA-MM-DD")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    filas = leer(a.desde)
    res = resumir(filas)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"Filas reales leidas: {len(filas)} | frenos: {sum(r['n'] for r in res)} | desde {a.desde}")
    print(f"{'FAMILIA':<30}{'N':>6}{'%':>7}{'CONVS':>7}  {'PRIMERA':<11}{'ULTIMA':<11}{'REPETIDO+ALLOW':>15}")
    for r in res:
        print(f"{r['familia']:<30}{r['n']:>6}{r['pct']:>7}{r['convs']:>7}  {r['primera']:<11}{r['ultima']:<11}{r['repetido_con_allow']:>15}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
