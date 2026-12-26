"""anteproyecto.py - paso de ANTEPROYECTO de Nova (0 tokens, determinista, sin red, solo libreria estandar).

Va DESPUES del PRD aprobado y ANTES de ARQUITECTURA.md y del codigo. La fuente de verdad del formato es la plantilla
plantillas/ANTEPROYECTO.md (bloques `<!-- tam: M L -->` ... `<!-- /tam -->` que se filtran por tamano S/M/L).

Que hace:
  A) generar()    esqueleto docs/ANTEPROYECTO.md filtrado por tamano y prellenado desde el PRD (y el encargo).
  B) tamano_de()  tamano S/M/L (argumento > linea "Tamano: X" del documento > qa.json via nova_tamano).
  C) comprobar()  completitud: secciones, tablas, pendientes ({{...}}, [PENDIENTE], EJEMPLO) y diagramas por tamano.
                  Ademas devuelve "coherencia": avisos (no bloquean) de campos y estados que no cuadran entre secciones.
  D) validar_mermaid() / validar_plantuml(): con mermaid-cli / jar de PlantUML si existen; si no, comprobacion
     sintactica basica y se dice que NO se han validado. mermaid-cli se usa via plantillas/anteproyecto_render.mjs
     (un solo navegador para todos, sin pasar por mmdc.cmd, que falla con rutas raras); lo ya validado se recuerda.
  E) exportar_diagramas()  bloques a diagramas/NN_<tipo>.mmd (+ .png con mmdc). Nombre = CONTRATO con el redactor.
  F) puerta "anteproyecto validado por el usuario" (sello .anteproyecto_aprobado.json con huella sha256), como la del PRD.

CLI:
  anteproyecto.py nuevo <raiz> --tamano S|M|L [--nombre X] [--prd ruta] [--encargo texto|ruta] [--forzar]
  anteproyecto.py comprobar <raiz|archivo.md> [--tamano S|M|L] [--json]     (0 = completo, 1 = no)
  anteproyecto.py estado <raiz>                                              (0 = se puede programar, 1 = no)
  anteproyecto.py diagramas <archivo.md> [--salida dir]
  anteproyecto.py plan <raiz|archivo.md> [--escribir]     que pruebas tocan (plan_pruebas.py); 1 = faltan datos del usuario
El sello NO se expone en la CLI: solo lo escribe el hook de turno cuando el usuario dice "apruebo el anteproyecto".
Variables de entorno: NOVA_HOME (carpeta .gemini), NOVA_MMDC (ruta de mmdc; vacio = desactivado),
NOVA_PLANTUML_JAR (jar de PlantUML; necesita java), NOVA_NAVEGADOR (chrome/edge para mermaid-cli),
NOVA_CACHE_MERMAID (archivo de la cache de diagramas ya validados).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

import plan_pruebas

DOC = "ANTEPROYECTO.md"
SELLO = ".anteproyecto_aprobado.json"
PLANTILLA = Path(__file__).resolve().parent / "plantillas" / "ANTEPROYECTO.md"
TAMANOS = ("S", "M", "L")
TIMEOUT_MMDC = 60  # margen base de una tanda de diagramas (+10 s por diagrama)
PLAZO_SELLO = 40  # el hook de turno que sella tiene 60 s en total
RENDER = Path(__file__).resolve().parent / "plantillas" / "anteproyecto_render.mjs"
_ORDEN_TAM = {"S": 1, "M": 2, "L": 3}

# Diagramas obligatorios por tamano (tipo del marcador "diagrama: <tipo>").
DIAGRAMAS_S = ["c4_contexto", "er", "actividad"]
DIAGRAMAS_M = ["c4_contexto", "c4_contenedores", "er", "casos_uso", "clases", "secuencia", "actividad", "estados",
               "despliegue"]
DIAGRAMAS_L = DIAGRAMAS_M + ["c4_componentes"]
OBLIGATORIOS = {"S": DIAGRAMAS_S, "M": DIAGRAMAS_M, "L": DIAGRAMAS_L}
MIN_SECUENCIAS_L = 2

# Tipos de Mermaid aceptados por tipo de diagrama del marcador.
TIPOS_ACEPTADOS = {
    "casos_uso": {"flowchart", "graph", "usecase", "usecase-beta"},
    "clases": {"classDiagram"},
    "secuencia": {"sequenceDiagram"},
    "actividad": {"flowchart", "graph", "stateDiagram", "stateDiagram-v2"},
    "estados": {"stateDiagram", "stateDiagram-v2"},
    "despliegue": {"flowchart", "graph", "architecture-beta", "C4Deployment"},
    "er": {"erDiagram"},
    "c4_contexto": {"C4Context", "flowchart", "graph"},
    "c4_contenedores": {"C4Container", "flowchart", "graph"},
    "c4_componentes": {"C4Component", "flowchart", "graph"},
}

TIPOS_MERMAID = (
    "flowchart-elk", "flowchart", "graph", "sequenceDiagram", "classDiagram-v2", "classDiagram", "stateDiagram-v2",
    "stateDiagram", "erDiagram", "C4Context", "C4Container", "C4Component", "C4Dynamic", "C4Deployment",
    "usecase-beta", "usecase", "architecture-beta", "gantt", "pie", "journey", "mindmap", "timeline", "gitGraph",
    "quadrantChart", "requirementDiagram", "sankey-beta", "xychart-beta", "block-beta",
)
RX_TIPO_MERMAID = re.compile(r"^(" + "|".join(re.escape(t) for t in TIPOS_MERMAID) + r")(?![\w-])")
DIRECCIONES = {"TB", "TD", "BT", "RL", "LR"}
MACROS_C4 = {
    "Person", "Person_Ext", "System", "System_Ext", "SystemDb", "SystemDb_Ext", "SystemQueue", "Container",
    "Container_Ext", "ContainerDb", "ContainerDb_Ext", "ContainerQueue", "Component", "Component_Ext",
    "ComponentDb", "ComponentQueue", "Boundary", "System_Boundary", "Container_Boundary", "Enterprise_Boundary",
    "Deployment_Node", "Node", "Rel", "BiRel", "Rel_U", "Rel_D", "Rel_L", "Rel_R", "Rel_Up", "Rel_Down", "Rel_Left",
    "Rel_Right", "Rel_Back", "UpdateElementStyle", "UpdateRelStyle", "UpdateLayoutConfig",
}

RX_TAM_ABRE = re.compile(r"^\s*<!--\s*tam:\s*([SML\s]+?)\s*-->\s*$")
RX_TAM_CIERRA = re.compile(r"^\s*<!--\s*/tam\s*-->\s*$")
RX_FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+-]*)")
RX_TITULO = re.compile(r"^(#{2,3})\s+(.+?)\s*#*\s*$")
RX_PENDIENTE_LLAVES = re.compile(r"\{\{[^}\n]*\}?\}?")
RX_MARCA_MERMAID = re.compile(r"^\s*%%\s*diagrama:\s*(\w+)")
RX_MARCA_PUML = re.compile(r"^\s*'\s*diagrama:\s*(\w+)")
RX_EJEMPLO_MERMAID = re.compile(r"^\s*%%\s*EJEMPLO")
RX_EJEMPLO_PUML = re.compile(r"^\s*'\s*EJEMPLO")
RX_TAMANO_DOC = re.compile(r"Tama[nñ]o:\s*([SML])\b")

_CACHE: dict = {}


# ------------------------------------------------------------------------------------------------ utilidades
def _norm(s: str) -> str:
    """minusculas y sin tildes."""
    s = unicodedata.normalize("NFD", str(s))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def _nova_core() -> Path:
    home = os.environ.get("NOVA_HOME")
    if home:
        return Path(home) / "nova_core"
    raiz = Path(__file__).resolve().parents[2]  # antigravity/ ya instalada, o la raiz del repositorio
    return raiz / "nova_core" if (raiz / "nova_core").is_dir() else raiz.parent / "nova_core"


def _importar(nombre: str):
    """Importa un modulo de nova_core; None si no se puede (un fallo nunca rompe nada)."""
    if nombre in _CACHE:
        return _CACHE[nombre]
    mod = None
    try:
        nc = _nova_core()
        if nc.is_dir() and str(nc) not in sys.path:
            sys.path.append(str(nc))
        mod = importlib.import_module(nombre)
    except Exception:
        mod = None
    _CACHE[nombre] = mod
    return mod


def _escribir_atomico(destino: Path, texto: str) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + f".tmp{os.getpid()}")
    tmp.write_text(texto, encoding="utf-8", newline="\n")
    os.replace(tmp, destino)


def _mover_a_backups(origen: Path, raiz: Path) -> Path:
    """Mueve (nunca borra) un archivo a <raiz>/_backups/ANTEPROYECTO_<fecha-hora>.md."""
    dest_dir = raiz / "_backups"
    dest_dir.mkdir(parents=True, exist_ok=True)
    base = f"ANTEPROYECTO_{datetime.datetime.now():%Y%m%d-%H%M%S}"
    dest = dest_dir / (base + ".md")
    n = 1
    while dest.exists():
        n += 1
        dest = dest_dir / f"{base}_{n}.md"
    shutil.move(str(origen), str(dest))
    return dest


# ------------------------------------------------------------------------------------------------ rutas y tamano
def _carpetas_docs(raiz) -> list[Path]:
    r = Path(str(raiz))
    out = [r / "docs"]
    capas = _importar("nova_capas")
    if capas is not None:
        try:
            out = [Path(p) for p in capas.carpetas_docs(r)]
        except Exception:
            pass
    return out + [r]


def ruta_doc(raiz) -> Path | None:
    """<raiz>/docs/ANTEPROYECTO.md o <raiz>/ANTEPROYECTO.md (el que exista; None si ninguno)."""
    return next((d / DOC for d in _carpetas_docs(raiz) if (d / DOC).is_file()), None)


def _raiz_de_doc(p: Path) -> Path:
    return p.parent.parent if p.parent.name.lower() == "docs" else p.parent


def tamano_de(raiz, doc_texto: str | None = None, arg: str | None = None) -> str | None:
    """Tamano S/M/L: argumento > linea "Tamano: X" del documento > nova_tamano.tamano(raiz) > None."""
    if arg and str(arg).strip().upper() in TAMANOS:
        return str(arg).strip().upper()
    if doc_texto is None:
        p = ruta_doc(raiz)
        if p is not None:
            try:
                doc_texto = p.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                doc_texto = None
    if doc_texto:
        m = RX_TAMANO_DOC.search(doc_texto)
        if m:
            return m.group(1)
    nt = _importar("nova_tamano")
    if nt is not None:
        try:
            t = nt.tamano(raiz)
            if t in TAMANOS:
                return t
        except Exception:
            pass
    return None


def _tamano_qa(raiz) -> str | None:
    """Tamano del qa.json del proyecto (lo fija el usuario), o None."""
    nt = _importar("nova_tamano")
    if nt is not None:
        try:
            t = nt.tamano(raiz)
            if t in TAMANOS:
                return t
        except Exception:
            pass
    return None


def _tamano_puerta(raiz) -> str | None:
    """Para la PUERTA manda el qa.json (lo fija el usuario); la linea "Tamano" del documento solo vale si no hay qa.json,
    para que editar el documento no sirva para saltarse la puerta."""
    return _tamano_qa(raiz) or tamano_de(raiz)


# ------------------------------------------------------------------------------------------------ A) generar
def _filtrar_plantilla(texto: str, tam: str) -> list[str]:
    """Quita los bloques `<!-- tam: ... -->` que no incluyen el tamano (pueden anidarse) y las lineas marcador."""
    out: list[str] = []
    pila: list[set] = []
    for ln in texto.splitlines():
        m = RX_TAM_ABRE.match(ln)
        if m:
            pila.append(set(re.findall(r"[SML]", m.group(1))))
            continue
        if RX_TAM_CIERRA.match(ln):
            if pila:
                pila.pop()
            continue
        if all(tam in s for s in pila):
            out.append(ln)
    return out


def _renumerar_y_compactar(lineas: list[str]) -> list[str]:
    """Renumera `## N. Titulo` correlativamente y reduce las rachas de lineas vacias a una (fuera de bloques)."""
    out: list[str] = []
    n = 0
    fence = None
    for ln in lineas:
        m = RX_FENCE.match(ln)
        if fence is None and m:
            fence = m.group(1)
        elif fence is not None and ln.strip().startswith(fence) and not ln.strip().strip(fence[0]):
            fence = None
            out.append(ln)
            continue
        if fence is None:
            mm = re.match(r"^##\s+\d+\.\s+(.*)$", ln)
            if mm:
                n += 1
                ln = f"## {n}. {mm.group(1)}"
            if not ln.strip() and out and not out[-1].strip():
                continue
        out.append(ln)
    return out


def _sin_comentarios_html(texto: str) -> str:
    return re.sub(r"<!--.*?-->", "", texto, flags=re.S)


def _tiene_llaves(s: str) -> bool:
    return "{{" in s or "}}" in s


def _secciones_prd(texto: str) -> dict[str, list[str]]:
    secs: dict[str, list[str]] = {}
    actual = None
    for ln in _sin_comentarios_html(texto).splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", ln)
        if m:
            actual = _norm(m.group(1))
            secs[actual] = []
        elif actual is not None:
            secs[actual].append(ln)
    return secs


def _seccion(secs: dict, prefijo: str) -> list[str]:
    return next((v for k, v in secs.items() if k.startswith(prefijo)), [])


def _celdas(linea: str) -> list[str]:
    return [c.strip() for c in linea.strip().strip("|").split("|")]


def _es_separador(linea: str) -> bool:
    c = _celdas(linea)
    return bool(c) and all(re.fullmatch(r":?-{2,}:?", x) for x in c)


def _tabla(lineas: list[str]) -> tuple[list[str], list[list[str]]]:
    """Primera tabla markdown de 'lineas': (cabecera normalizada, filas)."""
    for i, ln in enumerate(lineas[:-1]):
        if ln.strip().startswith("|") and _es_separador(lineas[i + 1]):
            cab = [_norm(c) for c in _celdas(ln)]
            filas = []
            for fl in lineas[i + 2:]:
                if not fl.strip().startswith("|"):
                    break
                filas.append(_celdas(fl))
            return cab, filas
    return [], []


def _col(cab: list[str], *claves: str) -> int | None:
    for i, c in enumerate(cab):
        if any(c.startswith(k) for k in claves):
            return i
    return None


def _cel(fila: list[str], i: int | None) -> str:
    return fila[i] if i is not None and i < len(fila) else ""


def _esc(s: str) -> str:
    return s.replace("|", "\\|").replace("\n", " ").strip()


def _escenarios(prd: Path) -> dict[str, str]:
    """RF-NN -> nombre del primer escenario que lo menciona, leido de 01-aceptacion.md (junto al PRD)."""
    out: dict[str, str] = {}
    f = prd.parent / "01-aceptacion.md"
    if not f.is_file():
        return out
    try:
        texto = _sin_comentarios_html(f.read_text(encoding="utf-8-sig", errors="replace"))
    except OSError:
        return out
    pend: list[str] = []
    for ln in texto.splitlines():
        m = re.match(r"^\s*Escenario:\s*(.+?)\s*$", ln)
        if m:
            titulo = m.group(1)
            if not _tiene_llaves(titulo):
                for rf in pend + re.findall(r"RF-\d+", titulo):  # etiqueta encima (@RF-01) o en el propio titulo
                    out.setdefault(rf, titulo)
            pend = []
        else:
            pend += re.findall(r"RF-\d+", ln)
    return out


def _leer_prd(prd: Path) -> dict:
    """Datos aprovechables del PRD (ignora todo valor que aun tenga {{...}})."""
    d: dict = {"nombre": None, "actores": [], "rfs": [], "rnfs": [], "fuera": [], "problema": "", "dudas": []}
    texto = prd.read_text(encoding="utf-8-sig", errors="replace")
    m = re.search(r"^#\s+PRD\s*[·\-:]\s*(.+?)\s*$", texto, flags=re.M)
    if m:
        n = re.sub(r"\s*\((?:S|M|L)\)\s*$", "", m.group(1)).strip()
        if n and not _tiene_llaves(n):
            d["nombre"] = n
    secs = _secciones_prd(texto)
    # actores
    cab, filas = _tabla(_seccion(secs, "usuarios"))
    for f in filas:
        if len(f) >= 1 and f[0] and not any(_tiene_llaves(c) for c in f):
            d["actores"].append([f[0], _cel(f, 1) or "—", _cel(f, 2) or "—"])
    # requisitos funcionales
    esc = _escenarios(prd)
    for ln in _seccion(secs, "requisitos funcionales"):
        m = re.match(r"^\s*[-*]\s*(RF-\d+)\s*[:.\-]\s*(.+?)\s*$", ln)
        if m and not _tiene_llaves(m.group(2)):
            d["rfs"].append((m.group(1), m.group(2), esc.get(m.group(1), "{{escenario}}")))
    # requisitos no funcionales
    sec_rnf = _seccion(secs, "requisitos no funcionales")
    cab, filas = _tabla(sec_rnf)
    if filas:
        ci, cr, cu = _col(cab, "id"), _col(cab, "requisito"), _col(cab, "umbral")
        for f in filas:
            if f and not any(_tiene_llaves(c) for c in f):
                d["rnfs"].append((_cel(f, ci), _cel(f, cr), _cel(f, cu)))
    else:
        for ln in sec_rnf:
            m = re.match(r"^\s*[-*]\s*(RNF-\d+)\s*[:.\-]\s*(.+?)\s*$", ln)
            if m and not _tiene_llaves(m.group(2)):
                d["rnfs"].append((m.group(1), m.group(2), "—"))
    # fuera de alcance
    for ln in _seccion(secs, "fuera de alcance"):
        m = re.match(r"^\s*[-*]\s*(.+?)\s*$", ln)
        if m and not _tiene_llaves(m.group(1)):
            d["fuera"].append(m.group(1))
    # problema
    prob = " ".join(x.strip() for x in _seccion(secs, "problema") if x.strip())
    if prob and not _tiene_llaves(prob):
        d["problema"] = prob
    # riesgos y dudas
    cab, filas = _tabla(_seccion(secs, "riesgos"))
    if filas:
        ct, ci, cq, ce = _col(cab, "riesgo"), _col(cab, "impacto"), _col(cab, "quien"), _col(cab, "estado")
        for f in filas:
            if f and f[0] and not any(_tiene_llaves(c) for c in f):
                extra = [x for x in (f"impacto {_cel(f, ci)}" if _cel(f, ci) else "",
                                     f"lo resuelve {_cel(f, cq)}" if _cel(f, cq) else "",
                                     f"estado {_cel(f, ce)}" if _cel(f, ce) else "") if x]
                d["dudas"].append(_cel(f, ct or 0) + (f" ({'; '.join(extra)})" if extra else ""))
    return d


def _leer_encargo(valor: str | None) -> str:
    if not valor:
        return ""
    try:
        p = Path(valor)
        if len(valor) < 400 and "\n" not in valor and p.is_file():
            return p.read_text(encoding="utf-8-sig", errors="replace").strip()
    except (OSError, ValueError):
        pass
    return str(valor).strip()


def _traducir(texto: str) -> str | None:
    mod = _importar("nova_traductor")
    if mod is None:
        return None
    try:
        r = mod.traducir(texto)
        return str(r).strip() if r else None
    except Exception:
        return None


def _cita(texto: str) -> list[str]:
    return ["> " + ln if ln.strip() else ">" for ln in texto.strip().splitlines()]


def _aplicar_prd(lineas: list[str], d: dict, cita: list[str]) -> list[str]:
    out: list[str] = []
    for ln in lineas:
        s = ln.strip()
        if s.startswith("| {{rol}}") and d["actores"]:
            out += ["| " + " | ".join(_esc(c) for c in a) + " |" for a in d["actores"]]
        elif s.startswith("| {{RF-01}}") and d["rfs"]:
            out += [f"| {i} | {_esc(t)} | {{{{prioridad}}}} | {_esc(e)} |" for i, t, e in d["rfs"]]
        elif s.startswith("| {{RNF-01}}") and d["rnfs"]:
            out += [f"| {_esc(i)} | {_esc(r)} | {_esc(u)} |" for i, r, u in d["rnfs"]]
        elif s.startswith("- **Fuera del alcance:**") and d["fuera"]:
            out.append("- **Fuera del alcance:** " + "; ".join(x.rstrip(" .") for x in d["fuera"]) + ".")
        elif s.startswith("- **Encargo de partida:**"):
            out.append("- **Encargo de partida:** " + d["problema"] if d["problema"] else ln)
            if cita:
                out += [""] + cita
        elif s.startswith("- {{Duda que tiene") and d["dudas"]:
            out += ["- " + x for x in d["dudas"]]
        else:
            out.append(ln)
    return out


def generar(raiz, tamano: str, nombre: str | None = None, prd: str | os.PathLike | None = None,
            encargo: str | None = None, forzar: bool = False) -> Path:
    """Crea <raiz>/docs/ANTEPROYECTO.md filtrado por tamano y prellenado desde el PRD. Devuelve la ruta."""
    tam = str(tamano or "").strip().upper()
    if tam not in TAMANOS:
        raise ValueError(f"tamaño no válido: {tamano!r} (usa S, M o L)")
    r = Path(str(raiz))
    previo = ruta_doc(r)
    if previo is not None and not forzar:
        raise FileExistsError(f"ya existe {previo}: no se pisa (usa --forzar para moverlo a _backups y regenerar)")
    if not PLANTILLA.is_file():
        raise FileNotFoundError(f"falta la plantilla {PLANTILLA}")

    lineas = _filtrar_plantilla(PLANTILLA.read_text(encoding="utf-8-sig"), tam)
    lineas = _renumerar_y_compactar(lineas)

    # PRD (docs/01-PRD.md por defecto)
    ruta_prd = Path(str(prd)) if prd else r / "docs" / "01-PRD.md"
    datos = None
    if ruta_prd.is_file():
        datos = _leer_prd(ruta_prd)
    # encargo
    cita: list[str] = []
    txt = _leer_encargo(encargo)
    if txt:
        cita = _cita(_traducir(txt) or txt)
    if datos is not None or cita:
        base = datos or {"actores": [], "rfs": [], "rnfs": [], "fuera": [], "problema": "", "dudas": [],
                         "nombre": None}
        if tam == "S":
            base = dict(base, rnfs=[])  # en S la plantilla no tiene tabla de RNF
        lineas = _aplicar_prd(lineas, base, cita)

    nom = nombre or (datos or {}).get("nombre") or r.resolve().name
    if ruta_prd.is_file():
        try:
            prd_txt = ruta_prd.resolve().relative_to(r.resolve()).as_posix()
        except ValueError:
            prd_txt = str(ruta_prd)
    else:
        prd_txt = "sin PRD"
    texto = "\n".join(lineas) + "\n"
    for k, v in (("{{proyecto}}", nom), ("{{fecha}}", datetime.date.today().isoformat()), ("{{tamano}}", tam),
                 ("{{prd}}", prd_txt)):
        texto = texto.replace(k, v)

    if previo is not None:
        _mover_a_backups(previo, r)
    destino = r / "docs" / DOC
    _escribir_atomico(destino, texto)
    return destino


# ------------------------------------------------------------------------------------------------ analisis del documento
def _analizar(texto: str) -> dict:
    """Separa el documento: lineas sin comentarios HTML (mismas posiciones), marca de bloques de codigo, bloques y
    secciones. Los comentarios HTML solo se quitan fuera de bloques de codigo."""
    originales = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    limpias: list[str] = []
    en_f: list[bool] = []
    bloques: list[dict] = []
    fence = None
    en_com = False
    for i, ln in enumerate(originales, 1):
        if fence is not None:
            s = ln.strip()
            limpias.append(ln)
            en_f.append(True)
            if s.startswith(fence["m"]) and not s.strip(fence["m"][0]):
                fence["fin"] = i
                bloques.append(fence)
                fence = None
            else:
                fence["cuerpo"].append(ln)
            continue
        if not en_com:
            m = RX_FENCE.match(ln)
            if m:
                fence = {"m": m.group(1), "lang": m.group(2).lower(), "ini": i, "cuerpo": [], "fin": None}
                limpias.append(ln)
                en_f.append(True)
                continue
        # quitar comentarios HTML de esta linea
        out, resto = "", ln
        while resto:
            if en_com:
                k = resto.find("-->")
                if k < 0:
                    resto = ""
                else:
                    en_com = False
                    resto = resto[k + 3:]
            else:
                k = resto.find("<!--")
                if k < 0:
                    out += resto
                    resto = ""
                else:
                    out += resto[:k]
                    en_com = True
                    resto = resto[k + 4:]
        limpias.append(out)
        en_f.append(False)
    if fence is not None:
        bloques.append(fence)
    secciones = []
    for i, ln in enumerate(limpias):
        if en_f[i]:
            continue
        m = RX_TITULO.match(ln)
        if m:
            titulo = m.group(2).strip()
            sin_num = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", titulo)
            secciones.append({"nivel": len(m.group(1)), "titulo": titulo, "norm": _norm(sin_num).strip(" *_:"),
                              "i": i})
    return {"orig": originales, "limpias": limpias, "en_f": en_f, "bloques": bloques, "secciones": secciones}


def _fin_seccion(a: dict, idx: int) -> int:
    """Indice (exclusivo) donde acaba la seccion/subseccion idx: la siguiente de su mismo nivel o superior."""
    sec = a["secciones"][idx]
    for s in a["secciones"][idx + 1:]:
        if s["nivel"] <= sec["nivel"]:
            return s["i"]
    return len(a["limpias"])


def _contenido(a: dict, i0: int, i1: int) -> bool:
    for j in range(i0 + 1, i1):
        if a["en_f"][j]:
            return True
        s = a["limpias"][j].strip()
        if s and not s.startswith("#"):
            return True
    return False


def _cabeceras_tabla(a: dict, i0: int, i1: int) -> list[list[str]]:
    out = []
    lim = a["limpias"]
    for j in range(i0 + 1, i1 - 1):
        if not a["en_f"][j] and lim[j].strip().startswith("|") and _es_separador(lim[j + 1]):
            out.append([_norm(c) for c in _celdas(lim[j])])
    return out


def _buscar_seccion(a: dict, cond, nivel: int = 2):
    for idx, s in enumerate(a["secciones"]):
        if s["nivel"] == nivel and cond(s["norm"]):
            return idx
    return None


# (clave, nombre humano, condicion sobre el titulo normalizado, tamanos)
SECCIONES = [
    ("resumen", "Resumen", lambda t: t.startswith("resumen"), "SML"),
    ("negocio", "Lógica de negocio", lambda t: t.startswith("logica de negocio"), "SML"),
    ("requisitos", "Requisitos", lambda t: t.startswith("requisitos"), "SML"),
    ("stack", "Recomendación de stack", lambda t: "stack" in t, "SML"),
    ("arquitectura", "Arquitectura", lambda t: t == "arquitectura", "SML"),
    ("datos", "Modelo de datos", lambda t: t.startswith("modelo de datos"), "SML"),
    ("uml", "Diagramas UML", lambda t: t.startswith("diagramas uml"), "ML"),
    ("analitica", "Arquitectura de data analytics", lambda t: "analytics" in t or "analitica" in t, "SML"),
    ("riesgos", "Riesgos", lambda t: t.startswith("riesgos"), "SML"),
    ("estimacion", "Estimación", lambda t: t.startswith("estimacion"), "SML"),
    ("decisiones", "Decisiones abiertas y validación",
     lambda t: t.startswith("decisiones") or "validacion" in t, "SML"),
]
SUBSECCIONES_NEGOCIO = [
    ("Actores", lambda t: t.startswith("actores"), "SML"),
    ("Procesos", lambda t: t.startswith("procesos"), "SML"),
    ("Reglas de negocio", lambda t: t.startswith("reglas"), "SML"),
    ("Casos límite", lambda t: t.startswith("casos limite"), "SML"),
    ("Glosario", lambda t: t.startswith("glosario"), "ML"),
]


def _resumen(res: dict) -> str:
    """TODO lo que falta en una sola linea corta (lo repetido se agrupa), para arreglarlo de una vez."""
    grupos = [(r"^línea (\d+): (?:pendiente «.*» sin rellenar|marcado como \[PENDIENTE\])$",
               "pendientes por rellenar en las líneas {}"),
              (r"^línea (\d+): diagrama de ejemplo sin sustituir", "diagramas de ejemplo sin sustituir en las líneas {}"),
              (r"^falta el diagrama «(\w+)»", "faltan los diagramas {}"),
              (r"^falta la sección «(.+)»", "faltan las secciones {}")]
    juntos: list[list[str]] = [[] for _ in grupos]
    sueltos: list[str] = []
    for x in _problemas(res):
        for k, (rx, _) in enumerate(grupos):
            m = re.match(rx, x)
            if m:
                juntos[k].append(m.group(1))
                break
        else:
            sueltos.append(x)
    return " | ".join(sueltos + [txt.format(", ".join(v)) for v, (_, txt) in zip(juntos, grupos) if v])


def _problemas(res: dict) -> list[str]:
    out = list(res["faltas"])
    for d in res["diagramas"]:
        for e in d["errores"]:
            out.append(f"diagrama «{d['tipo'] or 'sin tipo'}»: {e}")
    return out


# ------------------------------------------------------------------------------------------------ coherencia (AVISA)
RX_CAMPO_ER = re.compile(r'^\s*[\w\-\(\)\[\],]+\s+(\w+)\s*(?:(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*)?\s*(?:"([^"]*)")?\s*$')
RX_ENTIDAD_ER = re.compile(r"^\s*(\w+)\s*(?:\[[^\]]*\])?\s*\{\s*$")
RX_TABLA_PUNTO_CAMPO = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b")
RX_TABLA_PAREN = re.compile(r"`(\w+)`\s*\(([^)]*)\)")
RX_PARTICIPIO = r"\w+(?:ad|id)[oa]s?"
RX_ESTADO_COMO = re.compile(r"\bcomo\s+((?:no\s+)?" + RX_PARTICIPIO + r")\b", re.IGNORECASE)
RX_ESTADO_EN = re.compile(r"\bestado\s+(?:de\s+)?[«\"`]?((?:no\s+)?" + RX_PARTICIPIO + r")\b", re.IGNORECASE)
RX_ESTADO_NO_SUJETO = re.compile(
    r"\b(?:citas?|[oó]rdenes|orden|reservas?|presupuestos?|pedidos?|turnos?)\s+(no\s+" + RX_PARTICIPIO + r")\b",
    re.IGNORECASE)


def _clave_estado(s: str) -> str:
    """Normaliza un estado: minusculas, sin tildes, CamelCase -> snake_case, espacios y guiones -> _."""
    s = re.sub(r"(?<=[a-z0-9áéíóúñ])(?=[A-ZÁÉÍÓÚÑ])", "_", str(s).strip(" «»\"`'*"))
    s = _norm(s)
    return re.sub(r"[\s\-_]+", "_", s).strip("_")


def _raiz_estado(clave: str) -> str:
    """Para comparar textos libres: sin plural ni genero (rechazada/rechazado/rechazados -> rechazad)."""
    c = clave[:-1] if clave.endswith("s") and len(clave) > 3 else clave
    return c[:-1] if c.endswith(("o", "a")) and len(c) > 3 else c


def _primera_util(cuerpo: list[str]) -> str:
    for ln in cuerpo:
        t = ln.strip()
        if t and not t.startswith("%%"):
            return t
    return ""


def _modelo_er(a: dict) -> tuple[dict[str, dict], list[dict]]:
    """Del/los erDiagram: ({clave_tabla: {"nombre": N, "campos": {campo_lower: linea}}}, enumerados).
    enumerado = {"tabla", "campo", "valores": [claves], "linea"} para campos con comentario «a|b|c»."""
    tablas: dict[str, dict] = {}
    enums: list[dict] = []
    for b in a["bloques"]:
        if b["lang"] != "mermaid" or not _primera_util(b["cuerpo"]).startswith("erDiagram"):
            continue
        actual = None
        for j, ln in enumerate(b["cuerpo"]):
            nlin = b["ini"] + 1 + j
            m = RX_ENTIDAD_ER.match(ln)
            if m:
                actual = m.group(1)
                tablas.setdefault(_clave_estado(actual).replace("_", ""), {"nombre": actual, "campos": {}})
                continue
            if actual is None:
                continue
            if ln.strip() == "}":
                actual = None
                continue
            m = RX_CAMPO_ER.match(ln)
            if not m:
                continue
            tablas[_clave_estado(actual).replace("_", "")]["campos"][m.group(1).lower()] = nlin
            if m.group(2) and "|" in m.group(2):
                vals = [_clave_estado(v) for v in m.group(2).split("|") if v.strip()]
                enums.append({"tabla": actual, "campo": m.group(1), "valores": vals, "linea": nlin})
    return tablas, enums


def _estados_diagrama(a: dict) -> dict[str, int]:
    """Estados (claves normalizadas -> linea) de los stateDiagram-v2. Ignora [*], choice/fork y lo que no sea una
    transicion «A --> B»."""
    out: dict[str, int] = {}
    for b in a["bloques"]:
        if b["lang"] != "mermaid" or not _primera_util(b["cuerpo"]).startswith("stateDiagram"):
            continue
        especiales = {m.group(1) for ln in b["cuerpo"] if (m := re.match(r"^\s*state\s+(\w+)\s*<<", ln))}
        for j, ln in enumerate(b["cuerpo"]):
            if "-->" not in ln:
                continue
            izq, _, der = ln.partition("-->")
            for trozo in (izq, der.split(":", 1)[0]):
                nombre = trozo.strip()
                if not re.fullmatch(r"\w+", nombre) or nombre in especiales:
                    continue
                out.setdefault(_clave_estado(nombre), b["ini"] + 1 + j)
    return out


def _filas_kpi(a: dict) -> list[tuple[int, list[str], int | None, int | None]]:
    """Filas (linea, celdas, col_kpi, col_fuente) de las tablas con cabecera «KPI» y «Fuente», fuera de bloques."""
    lim, en_f = a["limpias"], a["en_f"]
    filas = []
    for j in range(len(lim) - 1):
        if en_f[j] or not lim[j].strip().startswith("|") or not _es_separador(lim[j + 1]):
            continue
        cab = [_norm(c) for c in _celdas(lim[j])]
        ck, cf = _col(cab, "kpi"), _col(cab, "fuente")
        if ck is None or cf is None:
            continue
        k = j + 2
        while k < len(lim) and not en_f[k] and lim[k].strip().startswith("|"):
            filas.append((k + 1, _celdas(lim[k]), ck, cf))
            k += 1
    return filas


def _coherencia(a: dict) -> list[str]:
    """Avisos de coherencia entre secciones (NIVEL AVISA: no bloquea ni cambia «completo»). Criterio, conservador:
      1) Campos: en la tabla de KPI (cabeceras «KPI» y «Fuente»), la columna Fuente que cite `TABLA.campo` o
         `tabla` (`campo`, `otro`) debe tener ese campo en el erDiagram. Sin distinguir mayusculas ni guiones bajos
         en el nombre de tabla. Si la tabla NO esta en el erDiagram (vista, herramienta externa) no se avisa.
      2) Estados del diagrama frente al modelo: de los campos del erDiagram con enumerado «a|b|c» y nombre «estado*»
         se elige el que mas coincide con el stateDiagram-v2 (minimo 2 coincidencias, si no no se compara) y se avisa
         de cada estado que este en uno y no en el otro (comparacion exacta tras normalizar).
      3) Estados citados en texto: solo en las secciones «Reglas» y «Casos limite» y en las filas de KPI, y solo con
         formas muy claras: «como <participio>», «estado <participio>» y «citas|ordenes|reservas... no <participio>».
         Se avisa si el estado (sin genero ni plural) no esta en el stateDiagram ni en ningun enumerado del modelo.
      Si no hay erDiagram o stateDiagram, la parte correspondiente se omite."""
    avisos: list[str] = []
    tablas, enums = _modelo_er(a)
    estados = _estados_diagrama(a)
    lim, en_f = a["limpias"], a["en_f"]

    # 1) campos citados en la fuente de los KPI
    if tablas:
        vistos: set[tuple[int, str, str]] = set()
        for nlin, celdas, ck, cf in _filas_kpi(a):
            if cf >= len(celdas):
                continue
            kpi = celdas[ck].strip("*` ") if ck < len(celdas) else "?"
            fuente = celdas[cf]
            citas = [(t, c) for t, c in RX_TABLA_PUNTO_CAMPO.findall(fuente.replace("`", ""))]
            for t, resto in RX_TABLA_PAREN.findall(fuente):
                citas += [(t, c) for c in re.findall(r"`(\w+)`", "`" + resto.replace(",", "` `") + "`")]
            for t, c in citas:
                ent = tablas.get(_clave_estado(t).replace("_", ""))
                if ent is None or c.lower() in ent["campos"] or (nlin, t.lower(), c.lower()) in vistos:
                    continue
                vistos.add((nlin, t.lower(), c.lower()))
                avisos.append(f"línea {nlin}: el KPI «{kpi}» cita {t}.{c} pero el modelo de datos no tiene "
                              f"el campo «{c}» en {ent['nombre']}")

    # 2) estados del diagrama frente al enumerado del modelo
    valores_modelo: set[str] = set()
    for e in enums:
        valores_modelo.update(e["valores"])
    if estados and enums:
        cand = [e for e in enums if "estado" in _norm(e["campo"])]
        mejor = max(cand, key=lambda e: len(set(e["valores"]) & set(estados)), default=None)
        if mejor and len(set(mejor["valores"]) & set(estados)) >= 2:
            donde = f"{mejor['tabla']}.{mejor['campo']}"
            for est, nlin in estados.items():
                if est not in mejor["valores"]:
                    avisos.append(f"línea {nlin}: el estado «{est}» del diagrama de estados no está en el "
                                  f"enumerado de {donde} (línea {mejor['linea']})")
            for est in mejor["valores"]:
                if est not in estados:
                    avisos.append(f"línea {mejor['linea']}: el estado «{est}» de {donde} no está en el "
                                  f"diagrama de estados")

    # 3) estados citados en texto (reglas, casos limite, KPI)
    if estados or valores_modelo:
        conocidos = {_raiz_estado(x) for x in set(estados) | valores_modelo}
        kpi_lineas = {n for n, *_ in _filas_kpi(a)}
        seccion = ""
        sec_en = {s["i"]: s["norm"] for s in a["secciones"]}
        citados: dict[str, tuple[int, str]] = {}
        for j, ln in enumerate(lim):
            if j in sec_en:
                seccion = sec_en[j]
            if en_f[j]:
                continue
            if not (seccion.startswith(("reglas", "casos limite")) or (j + 1) in kpi_lineas):
                continue
            for rx in (RX_ESTADO_COMO, RX_ESTADO_EN, RX_ESTADO_NO_SUJETO):
                for m in rx.finditer(ln):
                    clave = _clave_estado(m.group(1))
                    raiz = _raiz_estado(clave)
                    if raiz not in conocidos and raiz not in citados:
                        citados[raiz] = (j + 1, clave)
        for nlin, clave in citados.values():
            avisos.append(f"línea {nlin}: se cita el estado «{clave}» pero no está en el diagrama de estados "
                          f"ni en el modelo de datos")
    return avisos


def comprobar(ruta_doc: str | os.PathLike, tamano: str | None = None, rapido: bool = False,
              plazo: float | None = None, exigir_plan: bool = True) -> dict:
    """Comprueba la completitud de un anteproyecto. rapido=True valida los diagramas SIEMPRE con el validador basico
    (sin lanzar mmdc): lo usan estado()/freno(), que se llaman muchas veces. plazo = segundos maximos para mermaid-cli.
    El tamano del qa.json (lo fija el usuario) manda sobre la linea "Tamaño" del documento.
    24/12: el «Plan de pruebas» es obligatorio en M y L; en S solo se recomienda. exigir_plan=False: documentos que el usuario
    valido antes de que existiera el apartado."""
    p = Path(str(ruta_doc))
    texto = p.read_text(encoding="utf-8-sig", errors="replace")
    avisos: list[str] = []
    tam = None
    if not (tamano and str(tamano).strip().upper() in TAMANOS):
        tam = _tamano_qa(_raiz_de_doc(p))
        m = RX_TAMANO_DOC.search(texto)
        if tam and m and m.group(1) != tam:
            avisos.append(f"el documento dice «Tamaño: {m.group(1)}» pero el qa.json dice {tam}: manda el qa.json")
    tam = tam or tamano_de(_raiz_de_doc(p), doc_texto=texto, arg=tamano)
    if tam is None:
        tam = "M"
        avisos.append("no se pudo determinar el tamaño; se comprueba como M (usa --tamano o escribe «Tamaño: X»)")
    faltas: list[str] = []
    a = _analizar(texto)
    lim, en_f = a["limpias"], a["en_f"]

    # --- secciones obligatorias
    for clave, nombre, cond, tams in SECCIONES:
        if tam not in tams:
            continue
        idx = _buscar_seccion(a, cond)
        if idx is None:
            faltas.append(f"falta la sección «{nombre}»")
            continue
        sec = a["secciones"][idx]
        i0, i1 = sec["i"], _fin_seccion(a, idx)
        if not _contenido(a, i0, i1):
            faltas.append(f"línea {i0 + 1}: la sección «{sec['titulo']}» está vacía")
            continue
        cabs = _cabeceras_tabla(a, i0, i1)
        planos = [" ".join(c) for c in cabs]
        if clave == "stack" and not any("por que" in c for c in planos):
            faltas.append(f"línea {i0 + 1}: la tabla de stack necesita una columna «Por qué»")
        if clave == "riesgos":
            for col in ("probabilidad", "impacto"):
                if not any(col in c for c in planos):
                    faltas.append(f"línea {i0 + 1}: la tabla de riesgos necesita la columna «{col.capitalize()}»")
        if clave == "estimacion" and tam in ("M", "L"):
            cuerpo = _norm("\n".join(lim[i0 + 1:i1]))
            for col in ("optimista", "pesimista"):
                if col not in cuerpo:
                    faltas.append(f"línea {i0 + 1}: la estimación (PERT) necesita la columna «{col.capitalize()}»")
        if clave == "negocio":
            for sub_nombre, sub_cond, sub_tams in SUBSECCIONES_NEGOCIO:
                if tam not in sub_tams:
                    continue
                k = None
                for kk in range(idx + 1, len(a["secciones"])):
                    s2 = a["secciones"][kk]
                    if s2["i"] >= i1:
                        break
                    if s2["nivel"] == 3 and sub_cond(s2["norm"]):
                        k = kk
                        break
                if k is None:
                    faltas.append(f"falta la subsección «{sub_nombre}» dentro de «{sec['titulo']}»")
                elif not _contenido(a, a["secciones"][k]["i"], _fin_seccion(a, k)):
                    faltas.append(f"línea {a['secciones'][k]['i'] + 1}: la subsección «{sub_nombre}» está vacía")

    # --- plan de pruebas (24/12): en S, y en lo ya validado sin el, solo aviso
    f_plan, a_plan = plan_pruebas.comprobar(texto)
    avisos += a_plan
    r_plan = plan_pruebas.rango(lim) if tam == "S" else None
    if tam != "S" and (exigir_plan or plan_pruebas.leer_apartado(texto) is not None):
        faltas += f_plan
    elif tam == "S":
        avisos += [f"recomendado, no bloquea: {x}" for x in f_plan]

    # --- pendientes (con numero de linea)
    for i, ln in enumerate(lim):
        if en_f[i] or (r_plan and r_plan[0] <= i < r_plan[1]):
            continue
        m = RX_PENDIENTE_LLAVES.search(ln)
        if m:
            faltas.append(f"línea {i + 1}: pendiente «{m.group(0)[:50]}» sin rellenar")
        elif re.search(r"\[PENDIENTE", ln, flags=re.I):
            faltas.append(f"línea {i + 1}: marcado como [PENDIENTE]")

    # --- diagramas
    mermaid = [b for b in a["bloques"] if b["lang"] == "mermaid"]
    resultados, motivo = ([], "") if rapido else _render_validar(["\n".join(b["cuerpo"]) for b in mermaid], plazo)
    diagramas: list[dict] = []
    contados: dict[str, int] = {}
    n_mer = n_puml = 0
    for b in a["bloques"]:
        lang = b["lang"]
        if b["fin"] is None:
            faltas.append(f"línea {b['ini']}: bloque de código sin cerrar")
        if lang not in ("mermaid", "plantuml"):
            continue
        codigo = "\n".join(b["cuerpo"])
        rx_m, rx_e = (RX_MARCA_MERMAID, RX_EJEMPLO_MERMAID) if lang == "mermaid" else (RX_MARCA_PUML, RX_EJEMPLO_PUML)
        tipo = None
        for ln in b["cuerpo"]:
            m = rx_m.match(ln)
            if m:
                tipo = m.group(1)
                break
        if lang == "mermaid":
            n_mer += 1
            n = n_mer
            real = resultados[n - 1] if resultados else None
            errores = _errores_mermaid(codigo, b["ini"], real)
        else:
            n_puml += 1
            n = n_puml
            errores = validar_plantuml(codigo, linea_base=b["ini"], usar_jar=not rapido)
            real = None
        diagramas.append({"n": n, "lenguaje": lang, "tipo": tipo, "linea": b["ini"], "errores": errores,
                          "validado": real is not None})
        for j, ln in enumerate(b["cuerpo"]):
            if rx_e.match(ln):
                faltas.append(f"línea {b['ini'] + 1 + j}: diagrama de ejemplo sin sustituir ({ln.strip()[:40]})")
        if tipo is None:
            avisos.append(f"línea {b['ini']}: bloque {lang} sin marcador «diagrama: <tipo>»: no cuenta")
            continue
        if tipo not in TIPOS_ACEPTADOS:
            faltas.append(f"línea {b['ini']}: tipo de diagrama desconocido «{tipo}» "
                          f"(válidos: {', '.join(sorted(TIPOS_ACEPTADOS))})")
            continue
        if lang == "mermaid":
            tm = tipo_mermaid(codigo)
            if tm not in TIPOS_ACEPTADOS[tipo]:
                faltas.append(f"línea {b['ini']}: el diagrama «{tipo}» no puede ser de tipo Mermaid «{tm}» "
                              f"(admite: {', '.join(sorted(TIPOS_ACEPTADOS[tipo]))})")
                continue
        contados[tipo] = contados.get(tipo, 0) + 1
    for t in OBLIGATORIOS[tam]:
        if contados.get(t, 0) == 0:
            faltas.append(f"falta el diagrama «{t}» (bloque con la marca «diagrama: {t}»)")
    if tam == "L" and 0 < contados.get("secuencia", 0) < MIN_SECUENCIAS_L:
        faltas.append(f"en tamaño L hacen falta al menos {MIN_SECUENCIAS_L} diagramas de secuencia "
                      f"(hay {contados.get('secuencia', 0)})")

    completo = not faltas and all(not d["errores"] for d in diagramas)
    hechos = sum(1 for x in resultados if x is not None)
    validados = bool(mermaid) and hechos == len(mermaid)
    if not rapido and mermaid and not validados:
        avisos.append(f"{len(mermaid) - hechos} de {len(mermaid)} diagramas NO se han validado con mermaid-cli "
                      f"({motivo or 'sin respuesta'}): solo revisión básica, pueden no dibujarse")
    return {"tamano": tam, "faltas": faltas, "avisos": avisos, "coherencia": _coherencia(a), "diagramas": diagramas,
            "validador": "mmdc" if hechos else "basico", "diagramas_validados": validados, "completo": completo}


# ------------------------------------------------------------------------------------------------ D) validacion de diagramas
def _mmdc() -> str | None:
    v = os.environ.get("NOVA_MMDC")
    if v is not None:
        v = v.strip()
        if v.lower() in ("", "0", "no", "off"):
            return None
        return shutil.which(v) or (v if Path(v).is_file() else None)
    return shutil.which("mmdc")


def _paquete_mmdc() -> Path | None:
    """Carpeta del paquete @mermaid-js/mermaid-cli al que apunta mmdc (no se ejecuta el .cmd: cmd.exe rompe las
    rutas con «&», «^»...)."""
    exe = _mmdc()
    if not exe:
        return None
    p = Path(exe)
    candidatos = [p.parent / "node_modules" / "@mermaid-js" / "mermaid-cli",
                  p.parent.parent / "lib" / "node_modules" / "@mermaid-js" / "mermaid-cli"]
    try:
        candidatos += list(p.resolve().parents)[:3]
    except OSError:
        pass
    return next((c for c in candidatos if (c / "src" / "index.js").is_file()), None)


def _navegador() -> str | None:
    """Chrome o Edge ya instalado, por si puppeteer no tiene su navegador."""
    v = os.environ.get("NOVA_NAVEGADOR")
    if v and Path(v).is_file():
        return v
    for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        for rel in ("Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe"):
            if os.environ.get(base) and (Path(os.environ[base]) / rel).is_file():
                return str(Path(os.environ[base]) / rel)
    if sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium"):
            for base in (Path("/Applications"), Path.home() / "Applications"):
                exe = base / f"{app}.app" / "Contents" / "MacOS" / app
                if exe.is_file():
                    return str(exe)
    nombres = ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable", "microsoft-edge", "brave-browser")
    return next((e for e in map(shutil.which, nombres) if e), None)


def _matar_arbol(pr: subprocess.Popen) -> None:
    """Mata el node que hemos lanzado y sus navegadores hijos."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pr.pid)], capture_output=True, timeout=15)
        else:
            os.killpg(pr.pid, signal.SIGKILL)  # se lanzo como jefe de su propio grupo
        pr.kill()
        pr.wait(timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def _lanzar_render(paquete: Path, items: list[dict], formato: str, plazo: float | None,
                   navegador: str | None = None) -> tuple[dict, str]:
    """Ejecuta anteproyecto_render.mjs. ({id: respuesta}, motivo si no se pudo completar)."""
    node = shutil.which("node")
    if not node:
        return {}, "no encuentro node"
    motivo = ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        enc, sal = Path(d) / "encargo.json", Path(d) / "salida.jsonl"
        enc.write_text(json.dumps({"paquete": str(paquete), "formato": formato, "items": items,
                                   "navegador": navegador}), encoding="utf-8")
        try:
            with open(sal, "wb") as f:  # a archivo, no a tuberia: los hijos del navegador la dejarian abierta
                pr = subprocess.Popen([node, str(RENDER), str(enc)], stdout=f, stderr=subprocess.DEVNULL,
                                      stdin=subprocess.DEVNULL, start_new_session=os.name != "nt")
                limite = TIMEOUT_MMDC + 10 * len(items)
                limite = min(limite, plazo) if plazo else limite
                try:
                    pr.wait(timeout=limite)
                except subprocess.TimeoutExpired:
                    motivo = f"mermaid-cli no ha terminado en {int(limite)} s"
                    _matar_arbol(pr)
            res: dict = {}
            for ln in sal.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if "fatal" in r:
                    motivo = "mermaid-cli no arranca: " + " ".join(str(r["fatal"]).split())[:200]
                elif "id" in r:
                    res[r["id"]] = r
        except OSError as e:
            return {}, f"no se pudo lanzar mermaid-cli ({type(e).__name__})"
    return res, motivo


def _renderizar(paquete: Path, items: list[dict], formato: str, plazo: float | None) -> tuple[dict, str]:
    res, motivo = _lanzar_render(paquete, items, formato, plazo)
    if not res and "no arranca" in motivo and _navegador():  # puppeteer sin navegador: Chrome/Edge instalado
        res, motivo = _lanzar_render(paquete, items, formato, plazo, _navegador())
    return res, motivo


def _ruta_cache() -> Path:
    return Path(os.environ.get("NOVA_CACHE_MERMAID") or Path(tempfile.gettempdir()) / "nova_mermaid_ok.json")


def _render_validar(codigos: list[str], plazo: float | None = None) -> tuple[list, str]:
    """Valida de verdad. Por cada diagrama: '' (se dibuja), texto del error, o None (NO validado). + motivo."""
    out: list = [None] * len(codigos)
    if not codigos:
        return out, ""
    paquete = _paquete_mmdc()
    if paquete is None:
        return out, "mermaid-cli no está instalado" if not _mmdc() else "no encuentro el paquete de mermaid-cli"
    try:
        version = json.loads((paquete / "package.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        version = "?"
    claves = [hashlib.sha256(f"{version}\n{c}".encode("utf-8")).hexdigest() for c in codigos]
    try:
        cache = [x for x in json.loads(_ruta_cache().read_text(encoding="utf-8")) if isinstance(x, str)]
    except (OSError, ValueError, TypeError):
        cache = []
    buenos = set(cache)
    pendientes = []
    for i, c in enumerate(codigos):
        if claves[i] in buenos:
            out[i] = ""
        else:
            pendientes.append({"id": i, "codigo": c})
    if not pendientes:
        return out, ""
    res, motivo = _renderizar(paquete, pendientes, "svg", plazo)
    for i, r in res.items():
        out[i] = "" if r.get("ok") else str(r.get("error") or "error de mermaid")
        if r.get("ok"):
            cache.append(claves[i])
    try:
        _escribir_atomico(_ruta_cache(), json.dumps(cache[-500:]))
    except OSError:
        pass
    return out, motivo


def _mensaje_mermaid(error: str, codigo: str, base: int) -> str:
    """Error de mermaid en una linea, sin trazas y con la linea del documento."""
    utiles = []
    for ln in error.splitlines():
        if re.match(r"^\s*(at\s|Parser\.|Object\.|\w+ \(https?:|-+\^)", ln):
            continue
        utiles.append(ln.strip())
    txt = " ".join(x for x in utiles if x)
    txt = re.sub(r"\s*\w+(?:\.\w+)? \(https?://\S.*$", "", txt)
    m = re.search(r"(?:on|at) line (\d+)", txt)
    linea = base
    if m:  # mermaid cuenta sin las lineas de comentario
        reales = [i for i, ln in enumerate(codigo.splitlines()) if not ln.strip().startswith("%%")]
        k = int(m.group(1)) - 1
        if 0 <= k < len(reales):
            linea = base + reales[k] + 1
        txt = re.sub(r"\s*(?:on|at) line \d+", "", txt)
    return f"línea {linea}: mermaid: {txt[:300]}"


def _errores_mermaid(codigo: str, base: int, real: str | None) -> list[str]:
    """Junta el resultado de mermaid-cli (real) con la comprobacion basica. mermaid-cli traga diagramas C4 rotos,
    asi que en C4 la basica tambien cuenta."""
    if real:
        return [_mensaje_mermaid(real, codigo, base)]
    if real == "" and not str(tipo_mermaid(codigo)).startswith("C4"):
        return []
    return _validar_mermaid_basico(codigo, base)


def _utiles(lineas: list[str]) -> list[tuple[int, str]]:
    """(indice, texto) de las lineas con contenido: sin vacias, frontmatter, comentarios `%%` ni directivas `%%{..}%%`."""
    n = len(lineas)
    i = 0
    j = 0
    while j < n and not lineas[j].strip():
        j += 1
    if j < n and lineas[j].strip() == "---":
        k = j + 1
        while k < n and lineas[k].strip() != "---":
            k += 1
        if k < n:
            i = k + 1
    out: list[tuple[int, str]] = []
    en_dir = False
    for idx in range(i, n):
        s = lineas[idx].strip()
        if en_dir:
            if s.endswith("}%%"):
                en_dir = False
            continue
        if not s:
            continue
        if s.startswith("%%{"):
            if not s.endswith("}%%"):
                en_dir = True
            continue
        if s.startswith("%%"):
            continue
        out.append((idx, s))
    return out


def tipo_mermaid(codigo: str) -> str | None:
    """Palabra de tipo de la primera linea util del bloque (flowchart, erDiagram...), o None."""
    ut = _utiles(codigo.splitlines())
    if not ut:
        return None
    m = RX_TIPO_MERMAID.match(ut[0][1])
    return m.group(1) if m else None


_CARD = r"(?:\|o|o\||\|\||\}o|o\{|\}\||\|\{)"
_ENT = r'(?:[\w\-]+|"[^"]+")'
RX_ER_REL = re.compile(rf"^{_ENT}\s+{_CARD}(?:--|\.\.){_CARD}\s+{_ENT}\s*:\s*\S.*$")
RX_ER_ENTIDAD = re.compile(r'^[\w\-]+(?:\["[^"]*"\])?\s*\{$')
RX_ER_ATRIB = re.compile(r'^[\w\-]+(?:\([\d,\s]*\))?(?:\[\])?\s+[\w\-]+(?:\s+(?:PK|FK|UK)(?:\s*,\s*(?:PK|FK|UK))*)?'
                         r'(?:\s+"[^"]*")?$')
_FLECHA = r"(?:-->>|->>|-->|->|--x|-x|--\)|-\))"
RX_SEC_FLECHA = re.compile(rf"""^[\w .\-"']+?\s*{_FLECHA}\s*[+\-]?\s*[\w .\-"']+?\s*:.*$""")
RX_SEC_BLOQUE = re.compile(r"^(alt|opt|loop|par|critical|break|rect|box)\b", re.I)
RX_SEC_MEDIO = re.compile(r"^(else|and|option)\b", re.I)
RX_SEC_PALABRA = re.compile(r"^(participant|actor|note|activate|deactivate|autonumber|title|link|links|create|destroy|"
                            r"accTitle|accDescr)\b", re.I)
RX_C4_MACRO = re.compile(r"^(\w+)\s*\((.*)\)\s*(\{)?\s*$")
MAX_ERRORES = 12


def _validar_mermaid_basico(codigo: str, base: int) -> list[str]:
    lineas = codigo.splitlines()
    err: list[str] = []

    def E(idx: int, msg: str) -> None:
        if len(err) < MAX_ERRORES:
            err.append(f"línea {base + idx + 1}: {msg}")

    ut = _utiles(lineas)
    if not ut:
        return ["el diagrama está vacío"]
    i0, primera = ut[0]
    m = RX_TIPO_MERMAID.match(primera)
    if not m:
        E(i0, f"tipo de diagrama desconocido «{primera.split()[0]}»")
        return err
    tipo = m.group(1)
    resto = primera[m.end():].strip().rstrip(";").strip()
    if tipo in ("flowchart", "graph", "flowchart-elk") and resto and resto.split()[0] not in DIRECCIONES:
        E(i0, f"dirección «{resto.split()[0]}» no válida (usa TB, TD, BT, RL o LR)")

    # comillas pares por linea
    for idx, s in ut:
        if s.count('"') % 2:
            E(idx, "comillas dobles sin cerrar")

    # parentesis / corchetes / llaves equilibrados (ignorando lo que va entre comillas dobles)
    pila: list[tuple[str, int]] = []
    pares = {")": "(", "]": "[", "}": "{"}
    for idx, s in ut:
        if tipo == "erDiagram" and RX_ER_REL.match(s):
            continue  # las cardinalidades (}o, o{...) llevan llaves sueltas
        t = s
        if tipo == "sequenceDiagram":
            pre, sep, post = t.partition(":")
            t = re.sub(r"--?\)", "", pre) + sep + post
        elif tipo in ("flowchart", "graph", "flowchart-elk"):
            t = re.sub(r"(?<=\w)>(?=[^\]\n]*\])", "[", t)  # forma asimetrica id>texto]
        inq = False
        for ch in t:
            if ch == '"':
                inq = not inq
            elif inq:
                continue
            elif ch in "([{":
                pila.append((ch, idx))
            elif ch in ")]}":
                if not pila:
                    E(idx, f"«{ch}» sin abrir")
                else:
                    if pila[-1][0] != pares[ch]:
                        E(idx, f"«{ch}» no cierra «{pila[-1][0]}» abierto en la línea {base + pila[-1][1] + 1}")
                    pila.pop()
    for ch, idx in pila:
        E(idx, f"«{ch}» sin cerrar")

    cuerpo = ut[1:]
    if tipo in ("flowchart", "graph", "flowchart-elk"):
        prof: list[int] = []
        for idx, s in cuerpo:
            if re.match(r"^subgraph\b", s):
                prof.append(idx)
            elif re.fullmatch(r"end\s*;?", s):
                if prof:
                    prof.pop()
                else:
                    E(idx, "«end» sin «subgraph»")
        for idx in prof:
            E(idx, "«subgraph» sin «end»")

    elif tipo == "sequenceDiagram":
        bloques: list[tuple[str, int]] = []
        for idx, s in cuerpo:
            mb = RX_SEC_BLOQUE.match(s)
            if mb:
                bloques.append((mb.group(1), idx))
            elif re.fullmatch(r"end\s*;?", s, flags=re.I):
                if bloques:
                    bloques.pop()
                else:
                    E(idx, "«end» sin bloque abierto (alt/opt/loop/par...)")
            elif RX_SEC_MEDIO.match(s):
                if not bloques:
                    E(idx, f"«{s.split()[0]}» fuera de un bloque")
            elif RX_SEC_PALABRA.match(s) or RX_SEC_FLECHA.match(s):
                continue
            else:
                E(idx, f"línea de secuencia no reconocida «{s[:50]}»")
        for nombre, idx in bloques:
            E(idx, f"bloque «{nombre}» sin «end»")

    elif tipo == "erDiagram":
        dentro = False
        for idx, s in cuerpo:
            if dentro:
                if s == "}":
                    dentro = False
                elif not RX_ER_ATRIB.match(s):
                    E(idx, f"atributo ER mal escrito «{s[:50]}» (esperado: tipo nombre [PK|FK|UK] [\"comentario\"])")
            elif RX_ER_REL.match(s):
                continue
            elif RX_ER_ENTIDAD.match(s):
                dentro = True
            elif re.fullmatch(r'[\w\-]+|direction\s+\w+|title\s+.+', s):
                continue
            else:
                E(idx, f"relación ER mal escrita «{s[:50]}» (esperado: A ||--o{{ B : etiqueta)")
        if dentro:
            E(ut[-1][0], "entidad sin cerrar con «}»")

    elif tipo.startswith("C4"):
        for idx, s in cuerpo:
            if s == "}" or re.match(r"^title\b", s):
                continue
            mm = RX_C4_MACRO.match(s)
            if not mm:
                E(idx, f"línea C4 no reconocida «{s[:50]}»")
            elif mm.group(1) not in MACROS_C4 and not re.match(r"^(LAYOUT_\w+|SHOW_LEGEND)$", mm.group(1)):
                E(idx, f"macro C4 desconocida «{mm.group(1)}»")
    return err


def validar_mermaid(codigo: str, linea_base: int = 0, usar_mmdc: bool = True) -> list[str]:
    """Errores de un bloque Mermaid (lista vacia = sin errores). Con mermaid-cli valida de verdad; si no, sintaxis
    basica (comprobar() avisa entonces de que NO se ha validado).
    linea_base = numero de linea (en el documento) de la linea ``` de apertura, para dar lineas del documento."""
    real = _render_validar([codigo])[0][0] if usar_mmdc else None
    return _errores_mermaid(codigo, linea_base, real)


def validar_plantuml(codigo: str, linea_base: int = 0, usar_jar: bool = True) -> list[str]:
    """Errores de un bloque PlantUML. Basico: @startuml/@enduml presentes y en orden. Con java y NOVA_PLANTUML_JAR,
    ademas `java -jar jar -syntax` por stdin."""
    lineas = codigo.splitlines()
    ini = next((i for i, ln in enumerate(lineas) if ln.strip().lower().startswith("@startuml")), None)
    fin = next((i for i, ln in enumerate(lineas) if ln.strip().lower().startswith("@enduml")), None)
    err: list[str] = []
    if ini is None:
        err.append("falta @startuml")
    if fin is None:
        err.append("falta @enduml")
    if ini is not None and fin is not None and fin < ini:
        err.append(f"línea {linea_base + fin + 1}: @enduml aparece antes que @startuml")
    if err:
        return err
    jar = os.environ.get("NOVA_PLANTUML_JAR")
    java = shutil.which("java")
    if usar_jar and jar and java and Path(jar).is_file():
        try:
            r = subprocess.run([java, "-jar", jar, "-syntax"], input=codigo, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=TIMEOUT_MMDC)
            sal = (r.stdout or "").strip().splitlines()
            if r.returncode != 0 or (sal and sal[0].strip().upper() == "ERROR"):
                return ["plantuml: " + " ".join(sal[1:4] or [(r.stderr or "error de sintaxis").strip()[:200]])]
        except (subprocess.TimeoutExpired, OSError) as e:
            return [f"plantuml: no se pudo validar ({type(e).__name__})"]
    return []


# ------------------------------------------------------------------------------------------------ E) exportar
def exportar_diagramas(ruta_doc: str | os.PathLike, salida: str | os.PathLike | None = None) -> list[dict]:
    """Escribe cada bloque mermaid como <salida>/NN_<tipo>.mmd (NN = orden de los bloques mermaid del documento) y,
    si hay mmdc, NN_<tipo>.png. CONTRATO: el redactor busca diagramas/NN_<tipo>.png junto al .md.
    Los bloques plantuml no se exportan."""
    p = Path(str(ruta_doc))
    a = _analizar(p.read_text(encoding="utf-8-sig", errors="replace"))
    dest = Path(str(salida)) if salida else p.parent / "diagramas"
    dest.mkdir(parents=True, exist_ok=True)
    out: list[dict] = []
    items: list[dict] = []
    n = 0
    for b in a["bloques"]:
        if b["lang"] != "mermaid":
            continue
        n += 1
        tipo = "diagrama"
        for ln in b["cuerpo"]:
            m = RX_MARCA_MERMAID.match(ln)
            if m:
                tipo = m.group(1)
                break
        base = f"{n:02d}_{tipo}"
        mmd = dest / (base + ".mmd")
        codigo = "\n".join(b["cuerpo"]) + "\n"
        mmd.write_text(codigo, encoding="utf-8", newline="\n")
        out.append({"n": n, "tipo": tipo, "mmd": str(mmd), "png": None, "error": None})
        items.append({"id": n - 1, "codigo": codigo, "salida": str((dest / (base + ".png")).resolve())})
    paquete = _paquete_mmdc()
    if not items or paquete is None:
        return out
    res, motivo = _renderizar(paquete, items, "png", None)
    for k, item in enumerate(out):
        r = res.get(k)
        png = Path(items[k]["salida"])
        if r and r.get("ok") and png.is_file():
            item["png"] = str(png)
        else:
            item["error"] = " ".join(str((r or {}).get("error") or motivo or "no se dibujó").split())[:300]
    return out


# ------------------------------------------------------------------------------------------------ F) puerta
def huella(p: Path) -> str:
    """sha256 del documento con los fines de linea normalizados (un cambio CRLF<->LF del sync no anula la validacion)."""
    return hashlib.sha256(Path(p).read_bytes().replace(b"\r\n", b"\n").lstrip(b"\xef\xbb\xbf")).hexdigest()


def _leer_sello(doc: Path) -> dict | None:
    try:
        d = json.loads((doc.parent / SELLO).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("sha256") else None


def estado(raiz) -> str:
    """'' si el anteproyecto esta validado y vigente; si no: 'sin_anteproyecto' | 'incompleto' | 'sin_aprobar' |
    'cambiado'. ('incompleto' si comprobar() no da completo y no hay sello vigente.)"""
    doc = ruta_doc(raiz)
    if doc is None:
        return "sin_anteproyecto"
    sello = _leer_sello(doc)
    h = huella(doc)
    if sello and sello["sha256"] == h:
        # validado como S y ahora el qa.json dice M/L: solo vale si tambien esta completo para el tamano nuevo
        pide = _ORDEN_TAM.get(_tamano_qa(raiz), 0)
        if pide <= _ORDEN_TAM.get(sello.get("tamano"), 3) or comprobar(doc, rapido=True, exigir_plan=False)["completo"]:
            return ""
    try:
        completo = comprobar(doc, rapido=True)["completo"]
    except OSError:
        return "sin_anteproyecto"
    if not completo:
        return "incompleto"
    return "cambiado" if sello else "sin_aprobar"


def sellar(raiz, conv: str = "", origen: str = "usuario") -> tuple[bool, str]:
    """SOLO la llama el hook de turno cuando el usuario escribe "apruebo el anteproyecto". (hecho, texto corto)."""
    doc = ruta_doc(raiz)
    if doc is None:
        return False, f"no hay docs/{DOC}"
    h = huella(doc)
    previo = _leer_sello(doc)
    if previo and previo["sha256"] == h:
        return False, "ya estaba validado"
    res = comprobar(doc, plazo=PLAZO_SELLO)
    if not res["completo"]:
        return False, "el anteproyecto no está completo: " + _resumen(res)
    datos = {"anteproyecto": DOC, "sha256": h, "tamano": res["tamano"], "hora": time.strftime("%Y-%m-%d %H:%M:%S"),
             "origen": origen, "conv": str(conv)[:8], "diagramas_validados": res["diagramas_validados"]}
    destino = doc.parent / SELLO
    tmp = destino.with_name(destino.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, destino)
    nota = "" if res["diagramas_validados"] else " (OJO: diagramas NO validados con mermaid-cli)"
    return True, f"anteproyecto validado{nota} ({doc})"


def _aplica(raiz) -> str | None:
    t = _tamano_puerta(raiz)
    return t if t in ("M", "L") else None


def faltas_puerta(raiz) -> list[str]:
    """Mensajes humanos de lo que falta del anteproyecto para poder programar (solo tamaño M y L)."""
    if _aplica(raiz) is None:
        return []
    e = estado(raiz)
    if e == "":
        return []
    if e == "sin_anteproyecto":
        return [f"docs/{DOC} (se genera con anteproyecto.py nuevo)"]
    if e == "incompleto":
        doc = ruta_doc(raiz)
        txt = _resumen(comprobar(doc, rapido=True)) if doc else ""
        return ["completar el anteproyecto" + (f" ({txt})" if txt else "")]
    if e == "sin_aprobar":
        return ["la validación del anteproyecto por el usuario (que escriba «apruebo el anteproyecto»)"]
    return ["volver a validar el anteproyecto (ha cambiado desde que el usuario lo validó)"]


def freno(raiz) -> str:
    """Mensaje (2 lineas) si no se puede pasar a codigo por el anteproyecto; '' si esta validado o no aplica (S)."""
    t = _aplica(raiz)
    f = faltas_puerta(raiz)
    if not t or not f:
        return ""
    nombre = Path(str(raiz)).name
    return (f"FRENO DEL ANTEPROYECTO ({nombre}, tamaño {t}): todavía no se puede escribir código; falta: "
            f"{'; '.join(f)}.\n"
            f"Muéstrale al usuario docs/{DOC} y, cuando esté de acuerdo, que escriba «apruebo el anteproyecto».")


def puede_programar(raiz) -> tuple[bool, list[str]]:
    """Combina la puerta del PRD (nova_capas.faltas) y la del anteproyecto. Las entradas que empiezan por
    'aviso:' no bloquean."""
    if _aplica(raiz) is None:
        return True, []
    out: list[str] = []
    capas = _importar("nova_capas")
    if capas is None:
        out.append("aviso: no se pudo cargar nova_capas; solo se comprueba la puerta del anteproyecto")
    else:
        try:
            out += list(capas.faltas(raiz))
        except Exception as e:
            out.append(f"aviso: la puerta del PRD falló ({type(e).__name__})")
    out += [x for x in faltas_puerta(raiz) if x not in out]  # capas.faltas ya las incluye ( cableado)
    return not any(not x.startswith("aviso:") for x in out), out


# Para el hook de turno. Se aplica sobre el texto normalizado (minusculas, sin tildes), p. ej. con es_aprobacion().
RE_APROBAR = re.compile(
    r"\b(?:apruebo\s+el\s+anteproyecto|anteproyecto\s+(?:aprobado|validado)|v[aá]lido\s+el\s+anteproyecto|"
    r"ok\s+al\s+anteproyecto|visto\s+bueno\s+al\s+anteproyecto)\b", re.I)
RX_NEGACION = re.compile(r"\b(?:no|ni|nunca|jamas|tampoco)\b")


def es_aprobacion(texto: str) -> bool:
    """True si el mensaje del usuario aprueba el anteproyecto ("apruebo el anteproyecto", "anteproyecto aprobado"...).
    Las negaciones ("no apruebo...", "todavia no valido...") y las preguntas no cuentan."""
    t = _norm(texto or "")
    for m in RE_APROBAR.finditer(t):
        clausula = re.split(r"[,.;:!?¡¿\n]", t[:m.start()])[-1]
        if RX_NEGACION.search(" ".join(clausula.split()[-4:])):
            continue
        cola = re.split(r"[.;!\n]", t[m.end():])[0]
        if "?" in cola:
            continue
        return True
    return False


# ------------------------------------------------------------------------------------------------ CLI
def _resolver_doc(destino: str) -> Path | None:
    p = Path(destino)
    if p.is_dir():
        return ruta_doc(p)
    return p if p.is_file() else None


def _cmd_nuevo(args) -> int:
    try:
        ruta = generar(args.raiz, args.tamano, nombre=args.nombre, prd=args.prd, encargo=args.encargo,
                       forzar=args.forzar)
    except (FileExistsError, FileNotFoundError, ValueError) as e:
        print(f"ERROR: {e}")
        return 2
    print(f"Creado {ruta}")
    return 0


def _cmd_comprobar(args) -> int:
    doc = _resolver_doc(args.destino)
    if doc is None:
        print(f"ERROR: no encuentro el anteproyecto en {args.destino}")
        return 2
    res = comprobar(doc, tamano=args.tamano)
    if args.json:
        print(json.dumps(dict(res, archivo=str(doc)), ensure_ascii=False, indent=1))
        return 0 if res["completo"] else 1
    print(f"Anteproyecto: {doc} (tamaño {res['tamano']}, validador {res['validador']})")
    if res["faltas"]:
        print(f"FALTAS ({len(res['faltas'])}):")
        for x in res["faltas"]:
            print(f"  - {x}")
    for x in res["avisos"]:
        print(f"AVISO: {x}")
    if res.get("coherencia"):
        print(f"Coherencia ({len(res['coherencia'])} avisos, no bloquean):")
        for x in res["coherencia"]:
            print(f"  ! {x}")
    print("Diagramas:")
    for d in res["diagramas"] or []:
        marca = "ERROR" if d["errores"] else ("ok" if d["validado"] else "NO VALIDADO (solo revisión básica)")
        print(f"  {d['n']:02d} {d['lenguaje']} {d['tipo'] or '(sin tipo)'} (línea {d['linea']}): {marca}")
        for e in d["errores"]:
            print(f"      {e}")
    if not res["diagramas"]:
        print("  (ninguno)")
    sin = "" if res["diagramas_validados"] or not res["diagramas"] else " (diagramas NO validados con mermaid-cli)"
    print(("COMPLETO" if res["completo"] else "INCOMPLETO") + sin)
    return 0 if res["completo"] else 1


_TXT_ESTADO = {
    "": "validado por el usuario y vigente",
    "sin_anteproyecto": "no hay anteproyecto",
    "incompleto": "incompleto (faltan cosas por rellenar)",
    "sin_aprobar": "completo, pendiente de que el usuario lo valide",
    "cambiado": "ha cambiado desde que el usuario lo validó: hay que volver a validarlo",
}


def _cmd_estado(args) -> int:
    e = estado(args.raiz)
    print(f"Anteproyecto: {_TXT_ESTADO.get(e, e)}  [{e or 'validado'}]")
    ok, faltas = puede_programar(args.raiz)
    print("Se puede programar: " + ("sí" if ok else "no"))
    for x in faltas:
        print(f"  - {x}")
    return 0 if ok else 1


def _cmd_diagramas(args) -> int:
    doc = Path(args.archivo)
    if not doc.is_file():
        print(f"ERROR: no existe {doc}")
        return 2
    res = exportar_diagramas(doc, args.salida)
    for r in res:
        extra = f" + {Path(r['png']).name}" if r["png"] else (f" (PNG no generado: {r['error']})" if r["error"] else "")
        print(f"  {Path(r['mmd']).name}{extra}")
    if not res:
        print("No hay bloques mermaid.")
    elif not _paquete_mmdc():
        print("Aviso: mermaid-cli no está instalado; solo se han escrito los .mmd (diagramas NO validados).")
    return 1 if any(r["error"] for r in res) else 0


def _cmd_plan(args) -> int:
    """24/12: propone que pruebas necesita la app con los datos del apartado «Plan de pruebas»; --escribir pone la tabla."""
    doc = _resolver_doc(args.destino)
    if doc is None:
        print(f"ERROR: no encuentro el anteproyecto en {args.destino}")
        return 2
    texto = doc.read_text(encoding="utf-8-sig")
    try:
        nuevo, preguntas = plan_pruebas.escribir(texto)
    except ValueError as e:
        print(f"ERROR: {e}")
        return 2
    if preguntas:
        print("Faltan datos. Pregúntale al usuario:")
        for x in preguntas:
            print(f"  - {x}")
        return 1
    print("\n".join(plan_pruebas.tabla(plan_pruebas.proponer(plan_pruebas.leer_apartado(texto)["datos"])["pruebas"])))
    if args.escribir and nuevo != texto:
        if (_leer_sello(doc) or {}).get("sha256") == huella(doc):
            print("NO escrito: El usuario ya ha validado este anteproyecto y cambiarlo anularía su validación. Pregúntale.")
            return 2
        _escribir_atomico(doc, nuevo)
        print(f"Escrito en {doc}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Paso de anteproyecto: esqueleto, comprobación y diagramas.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("nuevo", help="genera docs/ANTEPROYECTO.md")
    n.add_argument("raiz")
    n.add_argument("--tamano", required=True, type=str.upper, choices=list(TAMANOS))
    n.add_argument("--nombre")
    n.add_argument("--prd", help="ruta del PRD (por defecto docs/01-PRD.md)")
    n.add_argument("--encargo", help="texto del encargo o ruta de un archivo con él")
    n.add_argument("--forzar", action="store_true", help="mueve el anteproyecto actual a _backups y regenera")
    n.set_defaults(fn=_cmd_nuevo)
    c = sub.add_parser("comprobar", help="comprueba la completitud (0 = completo, 1 = no)")
    c.add_argument("destino", help="raíz del proyecto o archivo .md")
    c.add_argument("--tamano", type=str.upper, choices=list(TAMANOS))
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=_cmd_comprobar)
    e = sub.add_parser("estado", help="estado del anteproyecto y si se puede programar (0 = sí, 1 = no)")
    e.add_argument("raiz")
    e.set_defaults(fn=_cmd_estado)
    d = sub.add_parser("diagramas", help="exporta los bloques mermaid a archivos")
    d.add_argument("archivo")
    d.add_argument("--salida")
    d.set_defaults(fn=_cmd_diagramas)
    p = sub.add_parser("plan", help="propone que pruebas necesita la app (1 = faltan datos del usuario)")
    p.add_argument("destino", help="raíz del proyecto o archivo .md")
    p.add_argument("--escribir", action="store_true", help="pone la tabla en el apartado «Plan de pruebas»")
    p.set_defaults(fn=_cmd_plan)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
