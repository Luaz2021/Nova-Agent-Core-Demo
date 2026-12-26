"""orquestador_seguridad.py - revision de seguridad multilenguaje (solo libreria estandar).

Uso:  python orquestador_seguridad.py <carpeta> [--json] [--informe ruta.md] [--sin-externas] [--solo-stack node,go]

Pasos: detectar stack -> reglas propias -> herramientas externas instaladas -> lista de FALTA -> excepciones -> salida.
Salida con el mismo formato literal que revisor_construccion. Codigos: 0 sin BLOQUEA; 1 con BLOQUEA; 2 carpeta inexistente;
3 alguna herramienta dio ERROR y no hay BLOQUEA (no se puede decir "limpio").
Excepciones: .revisor_excepciones en la carpeta, lineas "<ID> <glob> # motivo" (motivo >= 5 letras).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detector_stack  # noqa: E402
import herramientas_stack  # noqa: E402
import reglas_basicas  # noqa: E402
import reglas_node  # noqa: E402
import reglas_python_escritorio  # noqa: E402
from comun import GRADOS, INFORME_NOMBRE, Hallazgo, Proyecto, glob_coincide  # noqa: E402


class Revision:
    def __init__(self, carpeta: Path):
        self.carpeta = carpeta
        self.stacks: list[str] = []
        self.evidencias: dict = {}
        self.hallazgos: list[Hallazgo] = []
        self.excepciones: list[Hallazgo] = []
        self.herramientas: list[tuple[str, str]] = []
        self.faltan: list[tuple[str, str]] = []
        self.informe: Path | None = None

    def n(self, grado: str) -> int:
        return sum(1 for h in self.hallazgos if h.grado == grado)

    def hay_error(self) -> bool:
        return any(e.startswith("ERROR") for _, e in self.herramientas)

    def codigo(self) -> int:
        if self.n("BLOQUEA"):
            return 1
        return 3 if self.hay_error() else 0


def aplicar_excepciones(p: Proyecto, hallazgos: list[Hallazgo]):
    f = p.carpeta / ".revisor_excepciones"
    if not f.is_file():
        return hallazgos, []
    reglas, extra = [], []
    for n, linea in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        s = linea.strip()
        if not s or s.startswith("#"):
            continue
        cuerpo, sep, motivo = s.partition("#")
        partes = cuerpo.split()
        if len(partes) < 2:
            extra.append(Hallazgo("EXCEPCION_SIN_MOTIVO", "AVISA", ".revisor_excepciones", n, f"excepcion mal formada en linea {n} (se espera: ID ruta # motivo)"))
            continue
        if not sep or len(motivo.strip()) < 5:
            extra.append(Hallazgo("EXCEPCION_SIN_MOTIVO", "AVISA", ".revisor_excepciones", n, f"excepcion sin motivo en linea {n}: se ignora"))
            continue
        reglas.append((partes[0], partes[1], motivo.strip()))
    resto, aplicadas = [], []
    for h in hallazgos:
        mot = next((m for rid, g, m in reglas if rid in (h.regla, "*") and glob_coincide(h.archivo, g)), None)
        if mot is None:
            resto.append(h)
        else:
            h.excepcion = mot
            aplicadas.append(h)
    return resto + extra, aplicadas


def _ruta_informe(carpeta: Path, informe: str | None) -> Path:
    if informe:
        return Path(informe)
    pruebas = carpeta / "2_versiones" / "pruebas"
    if pruebas.is_dir():
        return pruebas / INFORME_NOMBRE
    base = Path(tempfile.gettempdir()) / "nova_multilenguaje"
    return base / f"{carpeta.name}_{datetime.now():%Y%m%d_%H%M%S}.md"


def informe_md(rev: Revision) -> str:
    L = [f"# Informe de seguridad multilenguaje: {rev.carpeta.name}", "",
         f"Fecha: {datetime.now():%Y-%m-%d %H:%M}", f"Stack: {', '.join(rev.stacks) or 'ninguno detectado'}", "",
         f"BLOQUEA {rev.n('BLOQUEA')} | AVISA {rev.n('AVISA')} | NOTA {rev.n('NOTA')} | excepciones {len(rev.excepciones)}", "",
         "## Hallazgos", ""]
    if not rev.hallazgos:
        L.append("Sin hallazgos de las reglas propias ni de las herramientas que corrieron.")
    for g in GRADOS:
        for h in [x for x in rev.hallazgos if x.grado == g]:
            L.append(f"- [{g}] `{h.regla}` {h.archivo}:{h.linea} - {h.mensaje}")
    L += ["", "## Herramientas", ""]
    L += [f"- {n}: {e}" for n, e in rev.herramientas]
    if rev.faltan:
        L += ["", "## Faltan (no se instala nada solo)", ""]
        L += [f"- FALTA: {n} - instalar con: {c}" for n, c in rev.faltan]
    if rev.excepciones:
        L += ["", "## Excepciones aplicadas", ""]
        L += [f"- `{h.regla}` {h.archivo}:{h.linea} - {h.excepcion}" for h in rev.excepciones]
    L += ["", "## Evidencias del stack", ""]
    L += [f"- {s}: {'; '.join(e)}" for s, e in rev.evidencias.items()]
    L += ["", "Resultado: " + ("NO ENTREGAR (hay BLOQUEA)" if rev.n("BLOQUEA") else "sin bloqueos"), ""]
    if rev.hay_error():
        L.append("Aviso: alguna herramienta dio ERROR; el resultado no equivale a limpio.")
    return "\n".join(L)


def revisar(carpeta, informe: str | None = None, externas: bool = True, solo_stack: list[str] | None = None,
            escribir_informe: bool = True) -> Revision:
    base = Path(carpeta).resolve()
    rev = Revision(base)
    p = Proyecto(base)
    det = detector_stack.detectar(base, p.archivos)
    stacks = [s for s in det["stacks"] if not solo_stack or s in solo_stack]
    rev.stacks, rev.evidencias = stacks, {s: det["evidencias"][s] for s in stacks}
    st = set(stacks)
    reglas_node.revisar(p, st)
    reglas_python_escritorio.revisar(p, st)
    reglas_basicas.revisar(p, st)
    herr, hall, faltan = herramientas_stack.correr_todas(p, st, externas=externas)
    rev.herramientas, rev.faltan = herr, faltan
    vistos = {(h.regla, h.archivo, h.linea) for h in p.hallazgos}
    for h in hall:
        if (h.regla, h.archivo, h.linea) not in vistos:  # dedup: misma regla+archivo+linea
            vistos.add((h.regla, h.archivo, h.linea))
            p.hallazgos.append(h)
    rev.hallazgos, rev.excepciones = aplicar_excepciones(p, p.hallazgos)
    orden = {g: i for i, g in enumerate(GRADOS)}
    rev.hallazgos.sort(key=lambda h: (orden.get(h.grado, 9), h.archivo, h.linea, h.regla))
    if escribir_informe:
        ruta = _ruta_informe(base, informe)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(informe_md(rev), encoding="utf-8")
        rev.informe = ruta
    return rev


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Revision de seguridad multilenguaje (reglas propias + herramientas externas).")
    ap.add_argument("carpeta", nargs="?")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--informe")
    ap.add_argument("--sin-externas", action="store_true")
    ap.add_argument("--solo-stack", help="lista separada por comas, p. ej. node,go")
    a = ap.parse_args(argv)
    if not a.carpeta or not Path(a.carpeta).is_dir():
        print("Indica una carpeta de proyecto existente.")
        return 2
    solo = [s.strip() for s in a.solo_stack.split(",") if s.strip()] if a.solo_stack else None
    rev = revisar(a.carpeta, a.informe, externas=not a.sin_externas, solo_stack=solo)
    if a.json:
        print(json.dumps({"carpeta": str(rev.carpeta), "stacks": rev.stacks, "bloquea": rev.n("BLOQUEA"), "codigo": rev.codigo(),
                          "hallazgos": [asdict(h) for h in rev.hallazgos], "excepciones": [asdict(h) for h in rev.excepciones],
                          "herramientas": rev.herramientas, "faltan": [{"herramienta": n, "instalar": c} for n, c in rev.faltan],
                          "informe": str(rev.informe)}, ensure_ascii=False, indent=1))
        return rev.codigo()
    print(f"Revision de {rev.carpeta.name}: BLOQUEA {rev.n('BLOQUEA')} | AVISA {rev.n('AVISA')} | NOTA {rev.n('NOTA')} | excepciones {len(rev.excepciones)}")
    for g in ("BLOQUEA", "AVISA"):
        for h in [x for x in rev.hallazgos if x.grado == g]:
            print(f"  [{g}] {h.regla} {h.archivo}:{h.linea} {h.mensaje[:150]}")
    print("Stack: " + (", ".join(rev.stacks) or "ninguno detectado"))
    # en consola solo las que aplican al stack (todas van en el informe)
    print("Herramientas: " + ("; ".join(f"{n} = {e.split(':')[0]}" for n, e in rev.herramientas if not e.startswith("NO APLICA"))
                              or "ninguna aplica"))
    if rev.faltan:
        print("Faltan: " + "; ".join(f"{n} (instalar con: {c})" for n, c in rev.faltan))
    print(f"Informe: {rev.informe}")
    if rev.n("BLOQUEA"):
        print("Resultado: NO ENTREGAR (hay BLOQUEA)")
    else:
        print("Resultado: sin bloqueos")
        if rev.hay_error():
            print("Aviso: alguna herramienta dio ERROR; no es un resultado limpio (codigo 3).")
    return rev.codigo()


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
