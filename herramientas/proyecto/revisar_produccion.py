"""15/12 (plan de las 7 capas, F4): comprobador de las capas 06 (produccion) y 07 (operacion).

Segun el tamano del proyecto (nova_tamano.tamano):
  M = backups con cifrado y prueba de restauracion + docs/06-backups.md rellenado (RPO y RTO).
  L = lo de M + logs con correlation_id (X-Request-ID) + docs/06-runbooks.md (5xx, latencia, base de datos, disco)
      + docs/07-slo.md (SLI, SLO, presupuesto de errores).
  S o sin tamano = avisa y sale sin fallo (estas capas no aplican).
Plantillas para copiar: antigravity/almacen/skills/estructura-proyectos/plantillas_produccion/

Uso:  python revisar_produccion.py <raiz-del-proyecto>
Salida: una linea si va bien; si no, "FALTA ..." y un punto por cada carencia (exit 1).
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[2]  # instalada: ~/.gemini/antigravity; repo: la raiz
_NOVA_CORE = next((d for d in (_RAIZ / "nova_core", _RAIZ.parent / "nova_core") if d.is_dir()), _RAIZ.parent / "nova_core")
sys.path.insert(0, str(_NOVA_CORE))

IGNORAR = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", "_backups"}
EXT_SCRIPT = {".sh", ".py", ".js", ".ts", ".mjs", ".cjs", ".ps1", ".yml", ".yaml", ".sql"}
EXT_CODIGO = {".py", ".js", ".ts", ".mjs", ".cjs"}  # .cjs: logging_json en proyectos Node ESM
PLANTILLAS = "antigravity/almacen/skills/estructura-proyectos/plantillas_produccion"


def tamano(raiz) -> str:
    import nova_tamano
    return nova_tamano.tamano(raiz)


def _archivos(raiz: Path, exts: set[str], prof: int = 5, tope: int = 4000):
    n = 0
    base = len(raiz.parts)
    for dp, dirs, files in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        if len(Path(dp).parts) - base >= prof:
            dirs[:] = []
        for f in files:
            p = Path(dp) / f
            if p.suffix.lower() in exts:
                n += 1
                if n > tope:
                    return
                yield p


def _leer(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _es_test(p: Path, raiz: Path) -> bool:
    rel = str(p.relative_to(raiz)).lower()
    return bool(re.search(r"(^|[\\/_.-])(test|tests|spec)([\\/_.-]|$)", rel))


def _doc(raiz: Path, nombre: str) -> tuple[str | None, str]:
    """(texto sin lineas de cita `>`, "") o (None, motivo)."""
    p = raiz / "docs" / nombre
    if not p.is_file():
        return None, f"falta docs/{nombre} (plantilla: {PLANTILLAS}/docs/{nombre})"
    util = "\n".join(l for l in _leer(p).splitlines() if not l.lstrip().startswith(">"))
    if "RELLENAR" in util:
        return None, f"docs/{nombre} tiene huecos RELLENAR sin completar"
    return util, ""


def _faltan(texto: str, *palabras: str) -> list[str]:
    bajo = texto.lower()
    return [w for w in palabras if w.lower() not in bajo]


def revisar_m(raiz: Path) -> list[str]:
    fallos = []
    guiones = [(p, _leer(p)) for p in _archivos(raiz, EXT_SCRIPT) if not _es_test(p, raiz)]
    if not any(re.search(r"pg_dump|mariadb-dump|mysqldump", t) and re.search(r"openssl|gpg|\bage\b", t) for _, t in guiones):
        fallos.append("sin script de backup cifrado (pg_dump o mariadb-dump/mysqldump + openssl/gpg); "
                      f"plantillas: {PLANTILLAS}/backups/backup_postgres.sh o backup_mariadb.sh")
    restaura_pg = lambda t: "pg_restore" in t and re.search(r"createdb|create database", t, re.I)
    restaura_my = lambda t: (re.search(r"\bmariadb\b|\bmysql\b", t) and re.search(r"create database|RESTORE_DB", t, re.I)
                             and re.search(r"gzip -dc|gunzip|zcat|openssl enc -d", t))
    if not any(restaura_pg(t) or restaura_my(t) for _, t in guiones):
        fallos.append("sin prueba de restauracion en base temporal (pg_restore + createdb, o cliente mariadb/mysql + "
                      f"create database/RESTORE_DB); plantillas: {PLANTILLAS}/backups/restaurar_prueba.sh o restaurar_prueba_mariadb.sh")
    texto, motivo = _doc(raiz, "06-backups.md")
    if texto is None:
        fallos.append(motivo)
    else:
        falta = _faltan(texto, "RPO", "RTO", "3-2-1")
        if falta:
            fallos.append(f"docs/06-backups.md no menciona {', '.join(falta)}")
    return fallos


def revisar_l(raiz: Path) -> list[str]:
    fallos = []
    codigo = [_leer(p) for p in _archivos(raiz, EXT_CODIGO) if not _es_test(p, raiz)]
    if not any("correlation_id" in t and re.search(r"x-request-id", t, re.I) for t in codigo):
        fallos.append(f"sin logs con correlation_id (cabecera X-Request-ID) en el codigo; plantillas: {PLANTILLAS}/logs/")
    for nombre, palabras in (("06-runbooks.md", ("5xx", "latencia", "base de datos", "disco")),
                             ("07-slo.md", ("SLI", "SLO", "presupuesto"))):
        texto, motivo = _doc(raiz, nombre)
        if texto is None:
            fallos.append(motivo)
        else:
            falta = _faltan(texto, *palabras)
            if falta:
                fallos.append(f"docs/{nombre} no menciona {', '.join(falta)}")
    return fallos


def revisar(raiz) -> tuple[int, str]:
    """(codigo de salida, texto). Sin tamano o S: aviso y 0."""
    raiz = Path(str(raiz)).resolve()
    t = tamano(raiz)
    if t not in ("M", "L"):
        return 0, ("AVISO: proyecto sin tamano decidido (qa.json 'tamano'); capas 06/07 no aplican, nada que revisar."
                   if not t else "AVISO: proyecto S; las capas 06/07 no aplican, nada que revisar.")
    fallos = revisar_m(raiz) + (revisar_l(raiz) if t == "L" else [])
    if not fallos:
        que = "backups con prueba de restauracion" + (", logs con correlation_id, runbooks y SLO" if t == "L" else "")
        return 0, f"OK produccion ({t}): {que}."
    return 1, f"FALTA produccion ({t}): {len(fallos)} cosa(s)\n" + "\n".join(f"  - {f}" for f in fallos)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    codigo, texto = revisar(sys.argv[1] if len(sys.argv) > 1 else ".")
    print(texto)
    sys.exit(codigo)
