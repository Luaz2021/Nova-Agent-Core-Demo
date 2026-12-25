"""15/12 (F1 de las 7 capas): DIAGNOSTICO DE ENTRADA de un proyecto (que capas tiene y por donde seguir).
Engancha el "Caso B" de la cadena de construccion (nova_traductor.detectar_existente / arquitectura.py --existente)
en vez de duplicarlo: este script solo mira que hay y recomienda; la reconstruccion la hace arquitectura.py.

Un proyecto YA EMPEZADO no empieza por la capa 01 como si fuera nuevo: se coteja lo que hay y se sigue por la primera
capa que falte. Solo LEE (nunca escribe en el proyecto). Determinista, 0 tokens, solo libreria estandar.

Capas: 01 requisitos, 02 arquitectura, 03 construccion, 04 QA, 05 despliegue, 06 produccion, 07 operacion.
Tamanos: S (capas 01-05), M (01-05 y de la 06 solo backups), L (las 7). Tamano: el del qa.json si esta fijado; si no,
PROPUESTO por heuristica (y se diagnostican las capas del tamano propuesto).

20/12 (modos de trabajo): INVENTARIO (capa 0) de proyectos que YA existen: que trae el repo (tests y su comando, CI,
linter, docs, Docker/proveedores, migraciones, backups, logs, AGENTS/CLAUDE...) leyendo solo nombres y cabeceras cortas, y
estado de las 7 capas (hecha | heredada | pendiente | no_aplica segun el modo) guardado FUERA del repo en
<proyectos>/<nombre>/capas.json. Lo lee la siguiente conversacion y el hook; nunca monta capas.

Uso:  python diagnostico_capas.py <raiz> [--json]      Exit 0 (informativo), 2 si la ruta no existe.
      python diagnostico_capas.py <raiz> --inventario [--json]   inventario + estado de capas, sin guardar.
      python diagnostico_capas.py <raiz> --guardar [--json]      guarda capas.json, imprime ruta y tabla de 7 lineas.
Funciones publicas: diagnosticar(raiz) -> dict; inventario(raiz) -> dict; estado_capas(raiz, inv=None, modo="") -> dict;
guardar_capas(raiz, modo="") -> Path; leer_capas(raiz) -> dict | None;
capa_actual(capas, tamano="") -> str; al_dia(raiz, datos) -> dict | None; refrescar_capas(raiz) -> dict | None

22/12 (estado unico): capas.json guarda "actual" (primera pendiente o en "revisar" que aplica al tamano) y
"tamano". Una capa sellada (01 PRD, 02 anteproyecto) cuyo documento cambia o falta pasa a "revisar"; las demas no se tocan.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import time
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[2]  # instalada: ~/.gemini/antigravity; repo: la raiz
_NUCLEO = next((d for d in (_RAIZ / "nova_core", _RAIZ.parent / "nova_core") if d.is_dir()), _RAIZ.parent / "nova_core")
_AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(_NUCLEO))

import nova_capas  # noqa: E402
import nova_tamano  # noqa: E402

CAPAS = ["01", "02", "03", "04", "05", "06", "07"]
NOMBRES = {"01": "requisitos", "02": "arquitectura", "03": "construccion", "04": "QA", "05": "despliegue",
           "06": "produccion", "07": "operacion"}
APLICAN = {"S": {"01", "02", "03", "04", "05"}, "M": {"01", "02", "03", "04", "05", "06"}, "L": set(CAPAS)}
TOPE_CODIGO = 500
PLANTILLAS = "estructura-proyectos/plantilla_profesional/docs"
_SIN_DOCS = set(nova_capas.IGNORAR_DIRS) - {"docs"}
_RE_USUARIOS = re.compile(r"\b(login|auth|authenticat\w*|authoriz\w*|roles?|rol|jwt|permisos?|usuarios?)\b", re.I)
_RE_TEST = re.compile(r"(^test_.*\.py$|.*_test\.py$|.*\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs)$|.*\.spec\..*)", re.I)
_EXT_LEER = {".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".php", ".rb", ".go", ".java", ".cs", ".kt"}


# ------------------------------------------------------------------------------------------------ utilidades
def _cargar_comprobador(nombre: str):
    """Carga revisar_<nombre>.py de esta misma carpeta (puede lanzar: quien llama lo captura)."""
    p = _AQUI / f"{nombre}.py"
    spec = importlib.util.spec_from_file_location(f"diag_{nombre}", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rel(p: Path, raiz: Path) -> str:
    try:
        return str(p.relative_to(raiz)).replace("\\", "/")
    except ValueError:
        return str(p)


def _dir_nova(raiz: Path) -> Path | None:
    try:
        return nova_capas._dir_proyecto_nova(raiz)
    except Exception:
        return None


def _escanear(raiz: Path, prof: int = 6, tope: int = 6000) -> dict:
    """Un solo recorrido: tests, sql, modelos, migraciones, openapi, .feature y despliegue en subcarpetas."""
    r = {"tests": [], "sql": [], "modelos": [], "migraciones": [], "prisma": [], "openapi": [], "feature": [],
         "prod": [], "codigo": []}
    base, vistos = len(raiz.parts), 0
    for dp, dirs, files in os.walk(raiz):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in _SIN_DOCS]
        dpp = Path(dp)
        for d in dirs:
            dl = d.lower()
            if dl in ("tests", "test", "__tests__"):
                r["tests"].append(dpp / d)
            elif dl in ("migrations", "alembic"):
                r["migraciones"].append(dpp / d)
            elif dl in ("k8s", "kubernetes", "helm", "terraform"):
                r["prod"].append(dpp / d)
        if len(dpp.parts) - base >= prof:
            dirs[:] = []
        for f in files:
            vistos += 1
            if vistos > tope:
                return r
            fl, p = f.lower(), dpp / f
            if _RE_TEST.match(f):
                r["tests"].append(p)
            if fl.endswith(".sql"):
                r["sql"].append(p)
            elif fl == "models.py":
                r["modelos"].append(p)
            elif fl == "schema.prisma":
                r["prisma"].append(p)
            elif fl in ("openapi.json", "openapi.yaml", "openapi.yml"):
                r["openapi"].append(p)
            elif fl.endswith(".feature"):
                r["feature"].append(p)
            elif fl.endswith(".tf") or fl == "chart.yaml" or "backup" in fl:
                r["prod"].append(p)
            if p.suffix.lower() in nova_capas.EXT_CODIGO:
                r["codigo"].append(p)
    return r


def _modelos_dir(raiz: Path) -> list[Path]:
    return [p for p in raiz.rglob("models") if p.is_dir() and not any(x.startswith(".") or x.lower() in _SIN_DOCS
            for x in p.relative_to(raiz).parts)][:3] if raiz.is_dir() else []


def _estado(hay: list, falta: list) -> str:
    if not falta:
        return "ok"
    return "falta" if not hay else "parcial"


def _doc_en(raiz: Path, nombre: str) -> Path | None:
    for d in nova_capas.carpetas_docs(raiz):
        if (d / nombre).is_file():
            return d / nombre
    return None


def _md_equivalentes(raiz: Path) -> list[Path]:
    """PRD*.md / requisitos*.md en la raiz y en las carpetas docs, y docs/specs/*.md (sin la plantilla 0000)."""
    out: list[Path] = []
    carpetas = [raiz] + nova_capas.carpetas_docs(raiz)
    for c in carpetas:
        if c.is_dir():
            out += [p for p in sorted(c.glob("*.md")) if re.match(r"(prd|requisitos)", p.name, re.I)]
    for d in nova_capas.carpetas_docs(raiz):
        s = d / "specs"
        if s.is_dir():
            out += [p for p in sorted(s.glob("*.md")) if p.name.lower() != "0000-plantilla.md"]
    return out


# ------------------------------------------------------------------------------------------------ tamano
def _hay_despliegue(raiz: Path) -> bool:
    if any((raiz / n).is_file() for n in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml",
                                          "compose.yaml", ".gitlab-ci.yml")):
        return True
    wf = raiz / ".github" / "workflows"
    return wf.is_dir() and any(wf.glob("*.y*ml"))


def _hay_usuarios(codigo: list[Path]) -> str:
    n = 0
    for p in codigo:
        if p.suffix.lower() not in _EXT_LEER or _RE_TEST.match(p.name):
            continue
        n += 1
        if n > 200:
            break
        try:
            if _RE_USUARIOS.search(p.read_text(encoding="utf-8", errors="ignore")[:100000]):
                return p.name
        except OSError:
            continue
    return ""


def proponer_tamano(raiz: Path, n_codigo: int, esc: dict) -> tuple[str, str]:
    """(S|M|L, motivo en una linea)."""
    desp = _hay_despliegue(raiz)
    prod = [x for x in ("06-backups.md", "06-runbooks.md", "07-slo.md") if _doc_en(raiz, x)]
    prod += [_rel(p, raiz) for p in esc["prod"][:3]]
    if desp and prod:
        return "L", f"hay despliegue (Docker/CI) y senales de produccion ({', '.join(prod[:3])})"
    if n_codigo >= 200:
        return "L", f"{n_codigo}+ archivos de codigo"
    arch = _hay_usuarios(esc["codigo"])
    if arch:
        return "M", f"hay usuarios/roles en el codigo ({arch})"
    if n_codigo >= 30:
        return "M", f"{n_codigo}+ archivos de codigo"
    return "S", "sin usuarios/roles ni despliegue de produccion y poco codigo"


# ------------------------------------------------------------------------------------------------ capas
def _capa_01(raiz: Path, esc: dict) -> dict:
    hay, falta = [], []
    prd = nova_capas.ruta_prd(raiz)
    if prd:
        e = nova_capas.estado_prd(raiz)
        if e == "":
            hay.append(f"PRD aprobado ({_rel(prd, raiz)})")
        else:
            hay.append(f"PRD ({_rel(prd, raiz)})")
            falta.append({"sin_aprobar": "aprobacion del PRD (el usuario: 'apruebo el PRD')",
                          "cambiado": "volver a aprobar el PRD (ha cambiado desde la aprobacion)"}.get(e, "aprobacion del PRD"))
    else:
        eq = _md_equivalentes(raiz)
        if eq:
            hay.append(f"requisitos en {_rel(eq[0], raiz)} (equivalente al PRD)")
            falta.append("docs/01-PRD.md aprobado (solo ese PRD se sella; el equivalente no cuenta como aprobado)")
        else:
            falta.append("PRD (docs/01-PRD.md, PRD*.md, requisitos*.md o docs/specs/*.md)")
    acc = _doc_en(raiz, "01-aceptacion.md")
    feat = esc["feature"]
    if acc:
        hay.append(f"aceptacion ({_rel(acc, raiz)})")
    elif feat:
        hay.append(f"aceptacion ({_rel(feat[0], raiz)})")
    else:
        falta.append("criterios de aceptacion (docs/01-aceptacion.md o *.feature)")
    return {"hay": hay, "falta": falta}


def _capa_02(raiz: Path, tam: str, esc: dict) -> dict:
    hay, falta = [], []
    arq = nova_capas.ruta_arquitectura(raiz)
    adrs = []
    for d in nova_capas.carpetas_docs(raiz):
        a = d / "adr"
        if a.is_dir():
            adrs += [p for p in sorted(a.glob("*.md")) if p.name.lower() != "0000-plantilla.md"]
    if arq:
        hay.append(f"arquitectura ({_rel(arq, raiz)})")
    elif adrs:
        hay.append(f"ADR ({_rel(adrs[0], raiz)})")
    else:
        falta.append("ARQUITECTURA.md (arquitectura.py) o ADR en docs/adr/")
    modelo = _doc_en(raiz, "02-modelo-datos.md")
    otro = (esc["migraciones"] or esc["prisma"] or esc["sql"] or esc["modelos"] or _modelos_dir(raiz) or [None])[0]
    if modelo or otro:
        hay.append(f"modelo de datos ({_rel(modelo or otro, raiz)})")
    else:
        falta.append("modelo de datos (docs/02-modelo-datos.md, migrations/, prisma/schema.prisma, *.sql o models.py)")
    api = _doc_en(raiz, "02-contrato-api.md") or (esc["openapi"] or [None])[0]
    if api:
        hay.append(f"contrato de API ({_rel(api, raiz)})")
    else:
        falta.append("contrato de API (docs/02-contrato-api.md u openapi.json|yaml|yml)")
    if tam in ("M", "L"):
        st = _doc_en(raiz, "02-amenazas-STRIDE.md")
        if st:
            hay.append(f"amenazas STRIDE ({_rel(st, raiz)})")
        else:
            falta.append("amenazas STRIDE (docs/02-amenazas-STRIDE.md)")
    return {"hay": hay, "falta": falta}


def _capa_03(raiz: Path, n_codigo: int, esc: dict) -> dict:
    hay, falta = [], []
    if n_codigo >= nova_capas.MIN_CODIGO_EXISTENTE:
        hay.append(f"codigo de la app ({n_codigo}{'+' if n_codigo >= TOPE_CODIGO else ''} archivos)")
    elif n_codigo:
        falta.append(f"codigo de la app (solo {n_codigo} archivo(s))")
    else:
        falta.append("codigo de la app")
    if esc["tests"]:
        hay.append(f"tests ({_rel(esc['tests'][0], raiz)})")
    else:
        falta.append("tests (test_*.py, *.test.js, *.spec.*, tests/)")
    return {"hay": hay, "falta": falta}


def _sellos_qa(raiz: Path) -> list[Path]:
    carpetas = [raiz / "2_versiones" / "pruebas" / "qa", raiz]
    try:
        qa = nova_tamano._qa()
        carpetas.append(qa.proyectos_dir() / qa.nombre_proyecto(raiz) / "pruebas" / "qa")
    except Exception:
        pass
    out: list[Path] = []
    for c in carpetas:
        try:
            if c.is_dir():
                out += [p for p in sorted(c.glob(".qa_sello*.json")) if p not in out]
        except OSError:
            continue
    return out


def _capa_04(raiz: Path) -> dict:
    hay, falta = [], []
    q = nova_tamano.ruta_qa_json(raiz)
    if q:
        hay.append(f"qa.json ({_rel(q, raiz)})")
    else:
        falta.append("qa.json (configuracion del QA)")
    sellos = _sellos_qa(raiz)
    if sellos:
        res = ""
        try:
            d = json.loads(sellos[0].read_text(encoding="utf-8-sig"))
            res = str(d.get("resultado") or "") if isinstance(d, dict) else ""
        except (OSError, ValueError):
            pass
        hay.append(f"sello del QA ({_rel(sellos[0], raiz)})" + (f", resultado: {res}" if res else ""))
    else:
        falta.append("sello del QA (.qa_sello*.json: el QA no se ha pasado)")
    return {"hay": hay, "falta": falta}


def _capa_05(raiz: Path, tam: str, notas: list[str]) -> dict:
    hay = [n for n in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml",
                       ".dockerignore", ".env.example", ".gitlab-ci.yml", "levantar.ps1", "levantar.sh", "Makefile")
           if (raiz / n).is_file()]
    wf = raiz / ".github" / "workflows"
    if wf.is_dir() and any(wf.glob("*.y*ml")):
        hay.append(".github/workflows")
    falta: list[str] = []
    try:
        mod = _cargar_comprobador("revisar_despliegue")
        estado, fallos, _n, _t = mod.revisar(raiz, tam, usar_herramientas=False)
        falta = list(fallos)
        if estado == "ok" and not hay:
            hay = ["despliegue correcto"]
    except Exception as e:
        notas.append(f"comprobador F3 no disponible ({type(e).__name__}); capa 05 por presencia de archivos")
        base = any((raiz / n).is_file() for n in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml",
                                                  "compose.yml", "compose.yaml"))
        if tam == "S":
            if not base:
                falta.append("Dockerfile o docker-compose.yml")
        else:
            if not (raiz / "Dockerfile").is_file():
                falta.append("Dockerfile")
            if not any((raiz / n).is_file() for n in ("docker-compose.yml", "docker-compose.yaml", "compose.yml",
                                                      "compose.yaml")):
                falta.append("docker-compose.yml")
            if not ((wf.is_dir() and any(wf.glob("*.y*ml"))) or (raiz / ".gitlab-ci.yml").is_file()):
                falta.append("CI (.github/workflows o .gitlab-ci.yml)")
    return {"hay": hay, "falta": falta}


def _correlation_id(codigo: list[Path]) -> bool:
    for p in [x for x in codigo if x.suffix.lower() in (".py", ".js", ".ts", ".mjs")][:500]:
        if _RE_TEST.match(p.name):
            continue
        try:
            if "correlation_id" in p.read_text(encoding="utf-8", errors="ignore"):
                return True
        except OSError:
            continue
    return False


def _capas_06_07(raiz: Path, tam: str, esc: dict, notas: list[str]) -> tuple[dict, dict]:
    hay6 = [f"docs/{n}" for n in ("06-backups.md", "06-runbooks.md") if _doc_en(raiz, n) and (tam == "L" or n == "06-backups.md")]
    hay7 = ["docs/07-slo.md"] if tam == "L" and _doc_en(raiz, "07-slo.md") else []
    if tam == "L" and _correlation_id(esc["codigo"]):
        hay6.append("correlation_id en el codigo")
    f6: list[str] = []
    f7: list[str] = []
    try:
        mod = _cargar_comprobador("revisar_produccion")
        fallos = list(mod.revisar_m(raiz))
        if tam == "L":
            fallos += list(mod.revisar_l(raiz))
        for f in fallos:
            (f7 if "07-slo" in f else f6).append(f)
    except Exception as e:
        notas.append(f"comprobador F4 no disponible ({type(e).__name__}); capas 06/07 por presencia de archivos")
        if not _doc_en(raiz, "06-backups.md"):
            f6.append("docs/06-backups.md")
        if tam == "L":
            if not _doc_en(raiz, "06-runbooks.md"):
                f6.append("docs/06-runbooks.md")
            if "correlation_id en el codigo" not in hay6:
                f6.append("logs con correlation_id en el codigo")
            if not _doc_en(raiz, "07-slo.md"):
                f7.append("docs/07-slo.md")
    return {"hay": hay6, "falta": f6}, {"hay": hay7, "falta": f7}


# ------------------------------------------------------------------------------------------------ diagnostico
def diagnosticar(raiz) -> dict:
    raiz = Path(str(raiz)).resolve()
    notas: list[str] = []
    esc = _escanear(raiz)
    n_codigo = nova_capas.archivos_codigo(raiz, tope=TOPE_CODIGO)
    situacion = "existente" if n_codigo >= nova_capas.MIN_CODIGO_EXISTENTE else "nuevo"

    fijado = nova_tamano.tamano(raiz)
    if fijado:
        tam, motivo = fijado, "fijado en qa.json"
    else:
        tam, motivo = proponer_tamano(raiz, n_codigo, esc)

    capas: dict[str, dict] = {
        "01": _capa_01(raiz, esc), "02": _capa_02(raiz, tam, esc), "03": _capa_03(raiz, n_codigo, esc),
        "04": _capa_04(raiz), "05": _capa_05(raiz, tam, notas),
    }
    c6, c7 = _capas_06_07(raiz, tam, esc, notas) if tam in ("M", "L") else ({"hay": [], "falta": []}, {"hay": [], "falta": []})
    capas["06"], capas["07"] = c6, c7
    for c in CAPAS:
        if c not in APLICAN[tam]:
            capas[c] = {"estado": "no_aplica", "hay": [], "falta": []}
        else:
            capas[c]["estado"] = _estado(capas[c]["hay"], capas[c]["falta"])

    faltas = [f"[{c}] {f}" for c in CAPAS if capas[c]["estado"] in ("falta", "parcial") for f in capas[c]["falta"]]
    actual = next((c for c in CAPAS if capas[c]["estado"] in ("falta", "parcial")), None)

    if actual is None:
        reco = f"Todas las capas del tamano {tam} cubiertas."
    elif situacion == "existente" and (capas["01"]["estado"] != "ok" or capas["02"]["estado"] != "ok"):
        reco = ("RECONSTRUIR desde el codigo: PRD corto de lo que ya hace + `arquitectura.py --existente <raiz>`; "
                "mientras, solo arreglos pequenos (el hook deja editar por trozos archivos que ya existen).")
    elif situacion == "nuevo" and actual == "01":
        reco = f"Empieza por la capa 01 con las plantillas ({PLANTILLAS})."
    else:
        reco = f"Sigue por la capa {actual} ({NOMBRES[actual]}): {capas[actual]['falta'][0]}."
    return {
        "raiz": str(raiz), "nombre": raiz.name, "tamano": tam, "tamano_fijado": bool(fijado), "motivo_tamano": motivo,
        "situacion": situacion, "archivos_codigo": n_codigo, "capa_actual": actual, "capas": capas,
        "faltas_ordenadas": faltas, "recomendacion": reco, "notas": notas,
    }


# ------------------------------------------------------------------------------------------------ inventario (capa 0)
# 20/12 (modos de trabajo): INVENTARIO de lo que un proyecto que YA existe trae (tests, CI, linter, docs, despliegue,
# migraciones, backups, logs, otras IA). Solo nombres de archivos y lecturas cortas (cabeceras, package.json, pyproject):
# nunca se lee un archivo de codigo entero ni mas de LEER_MAX bytes de ninguno; el recorrido tiene tope de archivos.
LEER_MAX = 64 * 1024
TOPE_RECORRIDO = 5000
PROVEEDORES_PY = _RAIZ / "almacen" / "skills" / "proveedores-cloud" / "proveedores.py"
_AGENTES = ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md", "GEMINI.md", ".cursorrules", ".windsurfrules",
            ".github/copilot-instructions.md", ".cursor/rules")
_CI_ARCHIVOS = (".gitlab-ci.yml", "azure-pipelines.yml", "Jenkinsfile", "bitbucket-pipelines.yml")
_LINT_EXACTOS = {".flake8": "flake8", ".editorconfig": "editorconfig", "biome.json": "biome", "biome.jsonc": "biome",
                 "ruff.toml": "ruff", ".ruff.toml": "ruff", ".pylintrc": "pylint"}
_LINT_PREFIJOS = ((".eslintrc", "eslint"), ("eslint.config.", "eslint"), (".prettierrc", "prettier"),
                  ("prettier.config.", "prettier"), (".stylelintrc", "stylelint"), ("stylelint.config.", "stylelint"))
_LOG_DEPS = {"winston", "pino", "morgan", "log4js", "bunyan", "loguru", "structlog", "sentry-sdk", "@sentry/node"}
_RE_LOG_REQ = re.compile(r"^\s*(loguru|structlog|sentry-sdk|python-json-logger)\b", re.I | re.M)
_MIGR_DIRS = {"migrations", "alembic", "migrate"}


def _leer_corto(p: Path, n: int = LEER_MAX) -> str:
    """Primeros n bytes de un archivo como texto (nunca lo lee entero)."""
    try:
        with open(p, "rb") as f:
            return f.read(n).decode("utf-8", errors="ignore")
    except OSError:
        return ""


def _json_corto(p: Path) -> dict:
    try:
        if p.stat().st_size > LEER_MAX:
            return {}
        d = json.loads(_leer_corto(p).lstrip("\ufeff"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _toml_corto(p: Path) -> tuple[dict, str]:
    txt = _leer_corto(p)
    try:
        import tomllib
        return tomllib.loads(txt), txt
    except Exception:
        return {}, txt


def _recorrer(raiz: Path, prof: int = 5) -> dict:
    """Un recorrido barato (solo nombres): carpetas y archivos con ruta relativa. Sin carpetas ocultas ni de dependencias."""
    dirs_rel: list[str] = []
    files_rel: list[str] = []
    base, vistos, cortado = len(raiz.parts), 0, False
    for dp, dirs, files in os.walk(raiz):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in _SIN_DOCS)
        dpp = Path(dp)
        if len(dpp.parts) - base >= prof:
            dirs[:] = []
        for d in dirs:
            dirs_rel.append(_rel(dpp / d, raiz))
        for f in sorted(files):
            vistos += 1
            if vistos > TOPE_RECORRIDO:
                cortado = True
                break
            files_rel.append(_rel(dpp / f, raiz))
        if cortado:
            break
    return {"dirs": dirs_rel, "files": files_rel, "cortado": cortado}


def _paquetes(raiz: Path, rec: dict) -> list[tuple[str, dict]]:
    """package.json de la raiz y de subcarpetas de primer/segundo nivel (monorepos), maximo 8."""
    out = []
    for rel in rec["files"]:
        if rel.endswith("package.json") and rel.count("/") <= 2 and len(out) < 8:
            out.append((rel, _json_corto(raiz / rel)))
    return out


def _inv_tests(raiz: Path, rec: dict, pkgs: list, esc: dict) -> dict:
    comandos: list[str] = []
    marcos: list[str] = []
    for rel, pk in pkgs:
        sc = pk.get("scripts") if isinstance(pk.get("scripts"), dict) else {}
        t = str(sc.get("test") or "")
        if t and "no test specified" not in t:
            pref = "" if "/" not in rel else f"(cd {rel.rsplit('/', 1)[0]}) "
            comandos.append(pref + "npm test")
            for m in ("jest", "vitest", "mocha", "playwright", "cypress", "ava"):
                if m in t.lower() and m not in marcos:
                    marcos.append(m)
    pyp, txt_py = _toml_corto(raiz / "pyproject.toml") if (raiz / "pyproject.toml").is_file() else ({}, "")
    tool = pyp.get("tool", {}) if isinstance(pyp.get("tool"), dict) else {}
    if "pytest" in tool or re.search(r"^\[tool\.pytest", txt_py, re.M) or (raiz / "pytest.ini").is_file():
        comandos.append("pytest")
        marcos.append("pytest")
    if (raiz / "tox.ini").is_file():
        comandos.append("tox")
    if (raiz / "setup.cfg").is_file() and "[tool:pytest]" in _leer_corto(raiz / "setup.cfg"):
        comandos.append("pytest")
        marcos.append("pytest")
    for mk in ("Makefile", "makefile", "GNUmakefile"):
        if (raiz / mk).is_file() and re.search(r"^test\s*:", _leer_corto(raiz / mk), re.M):
            comandos.append("make test")
            break
    carpetas = [_rel(p, raiz) for p in esc["tests"] if p.is_dir()][:6]
    archivos = [_rel(p, raiz) for p in esc["tests"] if p.is_file()]
    if archivos and not comandos:
        if any(a.endswith(".py") for a in archivos):
            comandos.append("pytest (inferido por test_*.py, sin configuracion)")
        if any(re.search(r"\.(test|spec)\.", a) for a in archivos) and not any("npm" in c for c in comandos):
            comandos.append("(archivos *.test/*.spec sin script npm test)")
    vistos: list[str] = []
    for c in comandos:
        if c not in vistos:
            vistos.append(c)
    return {"hay": bool(vistos or carpetas or archivos), "comando": vistos[0] if vistos else "", "comandos": vistos,
            "marcos": sorted(set(marcos)), "carpetas": carpetas, "archivos_n": len(archivos), "ejemplos": archivos[:5]}


def _inv_ci(raiz: Path) -> list[dict]:
    out: list[dict] = []
    wf = raiz / ".github" / "workflows"
    if wf.is_dir():
        for p in sorted(wf.glob("*.y*ml"))[:20]:
            txt = _leer_corto(p, 16384).lower()
            out.append({"archivo": _rel(p, raiz), "proveedor": "github-actions",
                        "tests": bool(re.search(r"\b(pytest|npm (run )?test|yarn test|pnpm test|jest|vitest|go test|"
                                                r"mvn test|dotnet test|cargo test|unittest)\b", txt)),
                        "despliegue": bool(re.search(r"\b(deploy|publish|release|docker push|kubectl|terraform apply|"
                                                     r"vercel|netlify|firebase)\b", txt))})
    for n in _CI_ARCHIVOS:
        if (raiz / n).is_file():
            txt = _leer_corto(raiz / n, 16384).lower()
            out.append({"archivo": n, "proveedor": n.split(".")[0].strip("-"),
                        "tests": bool(re.search(r"\b(pytest|npm (run )?test|yarn test|jest|go test|mvn test)\b", txt)),
                        "despliegue": bool(re.search(r"\b(deploy|publish|release|docker push|kubectl)\b", txt))})
    if (raiz / ".circleci").is_dir():
        out.append({"archivo": ".circleci/", "proveedor": "circleci", "tests": False, "despliegue": False})
    return out


def _inv_linter(raiz: Path, pkgs: list) -> list[dict]:
    out: list[dict] = []
    try:
        nombres = sorted(p.name for p in raiz.iterdir())
    except OSError:
        nombres = []
    for n in nombres:
        nl = n.lower()
        if nl in _LINT_EXACTOS:
            out.append({"herramienta": _LINT_EXACTOS[nl], "donde": n})
            continue
        for pref, h in _LINT_PREFIJOS:
            if nl.startswith(pref):
                out.append({"herramienta": h, "donde": n})
                break
    if (raiz / "pyproject.toml").is_file():
        pyp, txt = _toml_corto(raiz / "pyproject.toml")
        tool = pyp.get("tool", {}) if isinstance(pyp.get("tool"), dict) else {}
        for h in ("ruff", "black", "isort", "mypy", "flake8", "pylint"):
            if h in tool or re.search(rf"^\[tool\.{h}", txt, re.M):
                out.append({"herramienta": h, "donde": "pyproject.toml"})
    for rel, pk in pkgs:
        sc = pk.get("scripts") if isinstance(pk.get("scripts"), dict) else {}
        for s in ("lint", "format", "prettier", "typecheck"):
            if s in sc:
                out.append({"herramienta": s, "donde": f"{rel} scripts.{s}"})
        if "eslintConfig" in pk or "prettier" in pk:
            out.append({"herramienta": "eslint/prettier", "donde": f"{rel} (clave de configuracion)"})
    return out


def _inv_docs(raiz: Path, rec: dict) -> dict:
    docs: list[str] = []
    readme = {"archivo": "", "lineas": 0}
    try:
        raiz_nombres = sorted(p.name for p in raiz.iterdir() if p.is_file())
    except OSError:
        raiz_nombres = []
    for n in raiz_nombres:
        nl = n.lower()
        if nl.startswith("readme"):
            docs.append(n)
            if not readme["archivo"]:
                txt = _leer_corto(raiz / n, 16384)
                readme = {"archivo": n, "lineas": len([x for x in txt.splitlines() if x.strip()])}
        elif nl.startswith(("contributing", "changelog", "code_of_conduct", "security", "history", "arquitectura",
                            "architecture", "postmortem", "incident")) or nl.endswith(".md"):
            docs.append(n)
    d = raiz / "docs"
    nombres_docs: list[str] = []
    if d.is_dir():
        docs.append("docs/")
        try:
            nombres_docs = sorted(p.name + ("/" if p.is_dir() else "") for p in d.iterdir())[:60]
        except OSError:
            pass
        docs += [f"docs/{x}" for x in nombres_docs[:40]]
    return {"docs": docs, "readme": readme, "docs_nombres": nombres_docs}


def _inv_agentes(raiz: Path) -> list[str]:
    out = []
    for a in _AGENTES:
        p = raiz / a
        if p.is_file() or (a == ".cursor/rules" and p.is_dir()):
            out.append(a + ("/" if p.is_dir() else ""))
    return out


def _inv_despliegue(raiz: Path) -> dict:
    docker = [n for n in ("Dockerfile", ".dockerignore", "docker-compose.yml", "docker-compose.yaml", "compose.yml",
                          "compose.yaml") if (raiz / n).is_file()]
    try:
        docker += sorted(p.name for p in raiz.iterdir() if p.is_file() and p.name.lower().startswith("docker-compose.")
                         and p.name not in docker)
    except OSError:
        pass
    r: dict = {"docker": docker, "proveedores": {}}
    try:
        spec = importlib.util.spec_from_file_location("diag_proveedores", PROVEEDORES_PY)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        hall, pistas = mod.detectar(raiz)
        r["proveedores"] = {k: v[:3] for k, v in hall.items()}
        r["pistas"] = list(pistas)[:5]
    except Exception as e:
        r["proveedores"] = {"error": f"{type(e).__name__}: {e}"[:200]}
    return r


def inventario(raiz) -> dict:
    """Capa 0: que trae ya el repo. Solo lee nombres y cabeceras cortas. Devuelve un dict serializable."""
    raiz = Path(str(raiz)).resolve()
    rec = _recorrer(raiz)
    esc = _escanear(raiz)
    pkgs = _paquetes(raiz, rec)
    dd = _inv_docs(raiz, rec)
    migr: list[str] = []
    backups: list[str] = []
    logs: list[str] = []
    for rel in rec["dirs"]:
        nl = rel.lower()
        ult = nl.rsplit("/", 1)[-1]
        if ult in _MIGR_DIRS or nl.endswith("prisma/migrations") or nl.endswith("db/migrate"):
            migr.append(rel + "/")
        if "backup" in ult:
            backups.append(rel + "/")
        if ult in ("logs", "log"):
            logs.append(rel + "/")
    for rel in rec["files"]:
        nl = rel.lower()
        if "backup" in nl.rsplit("/", 1)[-1] and not nl.startswith("_backups"):
            backups.append(rel)
    if (raiz / "prisma" / "migrations").is_dir() and "prisma/migrations/" not in migr:
        migr.append("prisma/migrations/")
    if not migr:
        migr += [_rel(p, raiz) for p in esc["sql"] if any(x in _rel(p, raiz).lower() for x in ("migrat", "schema"))][:5]
    deps: set[str] = set()
    for _rel_p, pk in pkgs:
        for k in ("dependencies", "devDependencies"):
            if isinstance(pk.get(k), dict):
                deps |= set(pk[k])
    for rq in ("requirements.txt", "requirements-dev.txt"):
        if (raiz / rq).is_file():
            deps |= {m.group(1).lower() for m in _RE_LOG_REQ.finditer(_leer_corto(raiz / rq))}
    pyp = _toml_corto(raiz / "pyproject.toml")[1] if (raiz / "pyproject.toml").is_file() else ""
    deps |= {m.group(1).lower() for m in _RE_LOG_REQ.finditer(pyp)}
    for lib in sorted(deps & _LOG_DEPS):
        logs.append(f"dependencia: {lib}")
    if any(p.name.lower() in ("logging.conf", "logging.ini", "logging.yaml", "logging.yml") for p in (raiz / n for n in rec["files"])):
        logs.append("configuracion de logging (logging.*)")
    return {
        "raiz": str(raiz), "recorrido_cortado": rec["cortado"],
        "tests": _inv_tests(raiz, rec, pkgs, esc), "ci": _inv_ci(raiz), "linter": _inv_linter(raiz, pkgs),
        "docs": dd["docs"], "readme": dd["readme"], "docs_nombres": dd["docs_nombres"],
        "despliegue": _inv_despliegue(raiz), "migraciones": migr[:10], "backups": backups[:10], "logs": logs[:10],
        "agentes": _inv_agentes(raiz),
    }


# ------------------------------------------------------------------------------------------------ estado de las capas
ESTADOS = ("pendiente", "hecha", "heredada", "no_aplica", "revisar")
SELLADAS = ("01", "02")  # las unicas capas que se cierran con un sello
DOC_ANTE, SELLO_ANTE = "ANTEPROYECTO.md", ".anteproyecto_aprobado.json"


def _modo_de(raiz: Path) -> str:
    try:
        import nova_reales
        return str(getattr(nova_reales, "modo_de", lambda r: "")(raiz) or "")
    except Exception:
        return ""


def _hash_sello(carpetas: list[Path], sello: str) -> tuple[str, str]:
    """(sha256, donde) del primer sello legible `sello` en las carpetas dadas; ('', '') si no hay."""
    for c in carpetas:
        p = c / sello
        d = _json_corto(p) if p.is_file() else {}
        if d.get("sha256"):
            return str(d["sha256"]), f"{p.parent.name}/{sello}"
    return "", ""


def _docs_con(inv: dict, *claves: str) -> str:
    """Primer nombre de la lista de documentos que contiene alguna clave (en minusculas)."""
    for d in inv.get("docs", []):
        if any(k in d.lower() for k in claves):
            return d
    return ""


def _sellada(raiz: Path, capa: str, carpetas: list[Path]) -> dict | None:
    """Capa 01/02 segun su sello: 'hecha' (documento igual al sellado), 'revisar' (ha cambiado o falta) o None (sin sello)."""
    if capa == "01":
        e = nova_capas.estado_prd(raiz)
        prd = nova_capas.ruta_prd(raiz)
        if prd and e == "":
            return {"estado": "hecha", "hash": nova_capas.huella(prd), "donde": _rel(prd, raiz)}
        h, donde = _hash_sello(carpetas, nova_capas.SELLO_PRD)
        if h and e in ("cambiado", "sin_prd"):
            motivo = "el PRD ha cambiado desde que se aprobo" if e == "cambiado" else "falta el PRD que se aprobo"
            return {"estado": "revisar", "motivo": motivo, "hash": h, "donde": _rel(prd, raiz) if prd else donde}
        return None
    for c in carpetas:
        sello = c / SELLO_ANTE
        h = str(_json_corto(sello).get("sha256") or "") if sello.is_file() else ""
        if not h:
            continue
        doc = c / DOC_ANTE
        out = {"hash": h, "donde": f"{c.name}/{SELLO_ANTE}"}
        if not doc.is_file():
            return {"estado": "revisar", "motivo": "falta el anteproyecto que se aprobo", **out}
        if nova_capas.huella(doc) != h:
            return {"estado": "revisar", "motivo": "el anteproyecto ha cambiado desde que se aprobo", **out}
        return {"estado": "hecha", **out}
    return None


def _cerrada_antes(previa, nueva: dict) -> dict:
    """Si la capa estaba sellada (hecha o en revisar) y ahora no hay sello que valga: 'revisar', nunca reabierta de cero."""
    if (not isinstance(previa, dict) or previa.get("estado") not in ("hecha", "revisar")
            or nueva.get("estado") in ("hecha", "revisar", "no_aplica")):
        return nueva
    out = {"estado": "revisar", "motivo": previa.get("motivo") or "estaba cerrada y su sello falta o ya no vale"}
    out.update({k: previa[k] for k in ("donde", "hash") if k in previa})
    return out


def _capas_de(datos, raiz: Path) -> dict:
    """Las capas de un capas.json ya leido ({} si esta roto o es de otra carpeta con el mismo nombre)."""
    if not isinstance(datos, dict) or not isinstance(datos.get("capas"), dict):
        return {}
    r = datos.get("raiz")
    if r and os.path.normcase(os.path.normpath(str(r))) != os.path.normcase(str(raiz)):
        return {}
    return {c: v for c, v in datos["capas"].items()
            if c in CAPAS and isinstance(v, dict) and v.get("estado") in ESTADOS}


def _como_el_freno(raiz: Path, capas: dict, modo: str) -> dict:
    """Mismo criterio que el freno de codigo: si la puerta 01-02 esta cerrada, la capa que pide no cuenta como cerrada
    (p. ej. hay ARQUITECTURA.md pero falta aprobar el anteproyecto). Si la puerta no aplica, no cambia nada."""
    if not nova_capas.freno(raiz, modo=modo):
        return capas
    sin_prd = bool(nova_capas.estado_prd(raiz))
    faltan = nova_capas.faltas(raiz)[1 if sin_prd else 0:]
    for c, falta, motivo in (("01", sin_prd, "falta el PRD aprobado"), ("02", bool(faltan), "; ".join(faltan)[:160])):
        if falta and (capas.get(c) or {}).get("estado") in ("hecha", "heredada"):
            capas[c] = {**capas[c], "estado": "pendiente", "motivo": motivo}
    return capas


def capa_actual(capas: dict, tamano: str = "") -> str:
    """Primera capa pendiente o en 'revisar' que aplica al tamano ('' = todas cerradas). Sin tamano cuentan las 7."""
    aplica = APLICAN.get(tamano, APLICAN["L"])
    return next((c for c in CAPAS if c in aplica and (capas.get(c) or {}).get("estado") in ("pendiente", "revisar")), "")


def al_dia(raiz, datos: dict | None, modo: str | None = None) -> dict | None:
    """Pone al dia un capas.json SIN recorrer el repo: solo las capas selladas (01, 02) y la actual. Sin capas.json util:
    en un proyecto sin codigo devuelve uno "parcial"; en uno que ya existe None (lo hace --guardar, con inventario)."""
    raiz = Path(str(raiz)).resolve()
    modo = _modo_de(raiz) if modo is None else modo
    previas = _capas_de(datos, raiz)
    if previas:
        out = dict(datos)
    else:
        if nova_capas.es_existente(raiz):
            return None
        out = {"version": 1, "proyecto": _destino_capas(raiz).parent.name, "raiz": str(raiz), "parcial": True}
    tam = nova_tamano.tamano(raiz) or str(out.get("tamano") or "")
    carpetas = nova_capas.carpetas_docs(raiz)
    capas: dict[str, dict] = {}
    for c in CAPAS:
        if c not in SELLADAS and c not in previas and not out.get("parcial"):
            continue
        v = dict(previas.get(c) or {"estado": "pendiente"})
        if modo == "prueba":
            v = {"estado": "no_aplica"}
        elif (v["estado"] == "no_aplica" and out.get("modo") in ("prueba", "ticket")  # ha cambiado el modo
              and out["modo"] != modo and not (modo == "ticket" and c in ("06", "07"))):
            v = {"estado": "pendiente"}
        if c in SELLADAS and modo != "prueba":
            s = _sellada(raiz, c, carpetas)
            if s:
                v = s
            else:
                if v["estado"] == "hecha":
                    v = _cerrada_antes(v, {"estado": "pendiente"})
                if not out.get("parcial") and c not in previas:
                    continue  # no se inventan capas que el fichero no tenia
                if c == "02" and tam == "S" and v["estado"] == "pendiente" and nova_capas.ruta_arquitectura(raiz):
                    v = {"estado": "heredada", "donde": _rel(nova_capas.ruta_arquitectura(raiz), raiz)}
        capas[c] = v
    capas = _como_el_freno(raiz, capas, modo)
    out.update(modo=modo, tamano=tam, capas=capas, actual=capa_actual(capas, tam))
    return out


def estado_capas(raiz, inv: dict | None = None, modo: str = "") -> dict:
    """Estado de las capas 01..07: {'01': {'estado': 'hecha|heredada|pendiente|no_aplica', 'donde': ..., 'hash': ...}}.
    hecha = hay sello (PRD aprobado, anteproyecto sellado); heredada = el proyecto lo cubre a su manera; pendiente = falta;
    revisar = se sello pero el documento ha cambiado o falta (con "motivo")."""
    raiz = Path(str(raiz)).resolve()
    inv = inv if inv is not None else inventario(raiz)
    modo = modo or _modo_de(raiz)
    out: dict[str, dict] = {c: {"estado": "pendiente"} for c in CAPAS}
    carpetas = nova_capas.carpetas_docs(raiz)

    s01 = _sellada(raiz, "01", carpetas)
    if s01:
        out["01"] = s01
    elif inv["readme"]["lineas"] >= 8:
        out["01"] = {"estado": "heredada", "donde": inv["readme"]["archivo"]}
    else:
        d = _docs_con(inv, "requisit", "prd", "especific", "spec")
        if d:
            out["01"] = {"estado": "heredada", "donde": d}

    s02 = _sellada(raiz, "02", carpetas)
    arq = nova_capas.ruta_arquitectura(raiz)
    if s02:
        out["02"] = s02
    elif arq:
        out["02"] = {"estado": "heredada", "donde": _rel(arq, raiz)}
    else:
        d = _docs_con(inv, "arquitect", "architect", "adr", "diseno", "design")
        if d:
            out["02"] = {"estado": "heredada", "donde": d}
        elif inv["agentes"]:
            out["02"] = {"estado": "heredada", "donde": inv["agentes"][0]}

    n_codigo = nova_capas.archivos_codigo(raiz, tope=TOPE_CODIGO)
    if n_codigo >= nova_capas.MIN_CODIGO_EXISTENTE:
        out["03"] = {"estado": "heredada", "donde": f"codigo existente ({n_codigo}{'+' if n_codigo >= TOPE_CODIGO else ''} archivos)"}

    ci_tests = next((c["archivo"] for c in inv["ci"] if c.get("tests")), "")
    if inv["tests"]["hay"]:
        out["04"] = {"estado": "heredada", "donde": inv["tests"]["comando"] or (inv["tests"]["carpetas"] or inv["tests"]["ejemplos"] or ["tests"])[0]}
    elif ci_tests:
        out["04"] = {"estado": "heredada", "donde": ci_tests}

    desp = inv["despliegue"]
    prov = {k: v for k, v in desp.get("proveedores", {}).items() if k != "error"}
    ci_desp = next((c["archivo"] for c in inv["ci"] if c.get("despliegue")), "")
    if ci_desp:
        out["05"] = {"estado": "heredada", "donde": ci_desp}
    elif prov:
        out["05"] = {"estado": "heredada", "donde": "proveedor: " + ", ".join(sorted(prov)[:3])}
    elif desp.get("docker"):
        out["05"] = {"estado": "heredada", "donde": desp["docker"][0]}
    elif _docs_con(inv, "despliegue", "deploy"):
        out["05"] = {"estado": "heredada", "donde": _docs_con(inv, "despliegue", "deploy")}

    if inv["backups"] or inv["logs"]:
        out["06"] = {"estado": "heredada", "donde": (inv["backups"] or inv["logs"])[0]}

    d7 = _docs_con(inv, "changelog", "incident", "postmortem", "post-mortem", "history")
    if d7:
        out["07"] = {"estado": "heredada", "donde": d7}

    if modo == "prueba":
        out = {c: {"estado": "no_aplica"} for c in CAPAS}
    elif modo == "ticket":
        out["06"] = {"estado": "no_aplica"}
        out["07"] = {"estado": "no_aplica"}
    return out


def _destino_capas(raiz: Path) -> Path:
    """<proyectos>/<nombre>/capas.json (fuera del repo). Reutiliza _dir_nova; si no, nova_rutas.proyectos_dir()."""
    d = _dir_nova(raiz)
    if d is None:
        sys.path.insert(0, str(_RAIZ / "scripts"))
        import nova_rutas
        d = nova_rutas.proyectos_dir(crear=False) / raiz.name
    return d / "capas.json"


def guardar_capas(raiz, modo: str = "") -> Path:
    """Calcula inventario + estado y escribe capas.json fuera del repo (atomico, utf-8). Devuelve la ruta."""
    raiz = Path(str(raiz)).resolve()
    modo = modo or _modo_de(raiz)
    inv = inventario(raiz)
    capas = estado_capas(raiz, inv, modo)
    previas = _capas_de(leer_capas(raiz), raiz)
    for c in SELLADAS:
        capas[c] = _cerrada_antes(previas.get(c), capas[c])
    capas = _como_el_freno(raiz, capas, modo)
    tam = nova_tamano.tamano(raiz) or proponer_tamano(
        raiz, nova_capas.archivos_codigo(raiz, tope=TOPE_CODIGO), _escanear(raiz))[0]
    datos = {"version": 1, "proyecto": _destino_capas(raiz).parent.name, "raiz": str(raiz), "modo": modo,
             "fecha": time.strftime("%Y-%m-%d %H:%M"), "tamano": tam, "actual": capa_actual(capas, tam), "capas": capas,
             "inventario": {k: v for k, v in inv.items() if k not in ("raiz",)}}
    return _escribir(raiz, datos)


def refrescar_capas(raiz) -> dict | None:
    """Tras un sello (hook de turno): al_dia() y lo escribe. Rapido (no recorre el repo entero). None si no hay que escribir."""
    raiz = Path(str(raiz)).resolve()
    datos = al_dia(raiz, leer_capas(raiz))
    if datos is None:
        return None
    datos["fecha"] = time.strftime("%Y-%m-%d %H:%M")
    _escribir(raiz, datos)
    return datos


def _escribir(raiz: Path, datos: dict) -> Path:
    """Escribe capas.json fuera del repo (atomico, utf-8)."""
    dest = _destino_capas(raiz)
    try:
        dest.resolve().relative_to(raiz)
        raise ValueError(f"capas.json caeria dentro del repo ({dest}); no se escribe")
    except ValueError as e:
        if "caeria" in str(e):
            raise
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, dest)
    return dest


def leer_capas(raiz) -> dict | None:
    """capas.json del proyecto o None si no existe / no se puede leer."""
    try:
        p = _destino_capas(Path(str(raiz)).resolve())
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def texto_capas(est: dict) -> str:
    return "\n".join(f"{c} {NOMBRES[c]:<13} {est[c]['estado']:<9} {est[c].get('donde', '')}".rstrip() for c in CAPAS)


def texto_inventario(inv: dict) -> str:
    t = inv["tests"]
    prov = inv["despliegue"].get("proveedores", {})
    out = [f"INVENTARIO: {Path(inv['raiz']).name}",
           f"- tests: {'si' if t['hay'] else 'no'} ({t['comando'] or 'sin comando'}; {t['archivos_n']} archivos, carpetas {t['carpetas'] or '-'})",
           f"- CI: {', '.join(c['archivo'] for c in inv['ci']) or 'no'}",
           f"- linter/formato: {', '.join(sorted({x['herramienta'] for x in inv['linter']})) or 'no'}",
           f"- docs: {', '.join(inv['docs'][:12]) or 'no'}",
           f"- docker/despliegue: {', '.join(inv['despliegue']['docker']) or 'no'}; proveedores: "
           f"{prov['error'] if 'error' in prov else (', '.join(sorted(prov)) or 'ninguno')}",
           f"- migraciones: {', '.join(inv['migraciones']) or 'no'}",
           f"- backups: {', '.join(inv['backups']) or 'no'}",
           f"- logs: {', '.join(inv['logs']) or 'no'}",
           f"- agentes IA: {', '.join(inv['agentes']) or 'no'}"]
    return "\n".join(out)


def texto(d: dict) -> str:
    t = f"{d['tamano']} ({'fijado' if d['tamano_fijado'] else 'propuesto: ' + d['motivo_tamano']})"
    capa = d["capa_actual"] or "ninguna"
    out = [f"DIAGNOSTICO CAPAS: {d['nombre']} · {d['situacion']} · tamano {t} · capa actual {capa}"]
    if d["faltas_ordenadas"]:
        out.append("Falta, en orden:")
        out += [f"- {f}" for f in d["faltas_ordenadas"][:8]]
        if len(d["faltas_ordenadas"]) > 8:
            out.append(f"- (y {len(d['faltas_ordenadas']) - 8} mas; ver --json)")
    out.append(d["recomendacion"])
    if d["notas"]:
        out.append("Notas: " + "; ".join(d["notas"]))
    return "\n".join(out)


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    como_json = "--json" in a
    inv_cli, guardar = "--inventario" in a, "--guardar" in a
    a = [x for x in a if x not in ("--json", "--inventario", "--guardar")]
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if not a or not Path(a[0]).exists():
        print(f"ERROR: la ruta no existe: {a[0] if a else '(sin ruta)'}", file=sys.stderr)
        return 2
    if inv_cli or guardar:
        if guardar:
            ruta = guardar_capas(a[0])
            datos = leer_capas(a[0]) or {}
            est, inv = datos.get("capas", {}), datos.get("inventario", {})
            if como_json:
                print(json.dumps({"ruta": str(ruta), "capas": est}, indent=2, ensure_ascii=False))
            else:
                print(f"capas.json: {ruta}\n{texto_capas(est)}")
        else:
            inv = inventario(a[0])
            est = estado_capas(a[0], inv)
            if como_json:
                print(json.dumps({"inventario": inv, "capas": est}, indent=2, ensure_ascii=False))
            else:
                print(texto_inventario(inv) + "\n" + texto_capas(est))
        return 0
    d = diagnosticar(a[0])
    print(json.dumps(d, indent=2, ensure_ascii=False) if como_json else texto(d))
    return 0


if __name__ == "__main__":
    sys.exit(main())
