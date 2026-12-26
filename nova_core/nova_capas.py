"""15/12 (Claude, F1 del plan de las 7 capas): PUERTA DE LAS CAPAS 01 (requisitos) y 02 (arquitectura).
Logica que usan nova_hook.py (PreToolUse: la puerta) y nova_hook_turno.py (mensaje del usuario: tamano y aprobacion).
Este archivo esta en la ZONA BLINDADA del hook: Nova no lo cambia sin el OK del usuario.

- TAMANO (contrato en nova_tamano.py: clave "tamano" del qa.json, S/M/L, "" = sin decidir). Nova lo PROPONE al empezar;
  queda fijado cuando el usuario escribe en el chat "tamano M" (o "tamano: L", "tamano pequeno"...): el hook de turno lo
  escribe en el qa.json. En un proyecto real Nova no cambia esa clave con sus herramientas (ni subirla ni bajarla).
- PRD APROBADO = existe docs/01-PRD.md y, a su lado, el sello .prd_aprobado.json con la huella sha256 de ese PRD.
  El sello solo lo escribe el hook de turno cuando el usuario dice "apruebo el PRD" (o "PRD aprobado", "ok al PRD"...).
  Si el PRD cambia despues, el sello deja de valer hasta que el usuario lo vuelva a aprobar. Nova no escribe el sello.
- PUERTA (solo proyecto REAL con tamano M o L): no se crea ni edita CODIGO de la aplicacion (extensiones de codigo
  fuera de docs/) mientras falten el PRD aprobado o ARQUITECTURA.md. Documentos, qa.json y config: libres.
  Tamano S o sin decidir, o proyecto no real: nada cambia.
Donde se buscan: <raiz>/docs/ y, en proyectos de trabajo (docs fuera del repo), <proyectos>/<nombre>/docs/.
ARQUITECTURA.md (la genera herramientas/construccion/arquitectura.py): en <raiz>/, <raiz>/docs/ o en la carpeta del
proyecto de Nova (<proyectos>/<nombre>/ o su docs/).
Solo libreria estandar (y nova_tamano, que carga qa.py para buscar el qa.json).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import nova_tamano

PRD = "01-PRD.md"
SELLO_PRD = ".prd_aprobado.json"
ARQ = "ARQUITECTURA.md"
EXT_CODIGO = {
    ".py", ".pyw", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".html", ".htm", ".css",
    ".scss", ".sass", ".less", ".java", ".kt", ".kts", ".go", ".rs", ".cs", ".php", ".rb", ".dart", ".swift", ".m",
    ".c", ".h", ".cpp", ".hpp", ".sql", ".sh", ".ps1", ".bat", ".lua", ".ex", ".exs", ".scala", ".groovy",
}
ORDEN = {"S": 1, "M": 2, "L": 3}
PALABRAS_TAMANO = {"s": "S", "m": "M", "l": "L", "pequeno": "S", "mediano": "M", "grande": "L"}

MSG_SELLO_PRD = ("SELLO DEL PRD: .prd_aprobado.json no se escribe, mueve ni borra a mano (ni con permiso): lo escribe el "
                 "hook cuando el usuario dice 'apruebo el PRD'. Ensenale el PRD y pidele que lo apruebe.")
MSG_SELLO_ANTEPROYECTO = ("SELLO DEL ANTEPROYECTO: .anteproyecto_aprobado.json no se escribe, mueve ni borra a mano (ni con permiso): "
                          "lo escribe el hook cuando el usuario dice 'apruebo el anteproyecto'. Ensenale docs/ANTEPROYECTO.md.")
MSG_TAMANO = ("TAMANO DEL PROYECTO: el tamano ({cambio}) lo fija el usuario, no tu. Proponselo en una linea (S, M o L y por "
              "que) y, si esta de acuerdo, que escriba 'tamano M' (o S / L): el hook lo guarda en el qa.json.")


# ------------------------------------------------------------------------------------------------ rutas
def _norm(p) -> str:
    return os.path.normpath(str(p)).lower().rstrip("\\/")


def _nombre(ruta) -> str:
    return re.split(r"[\\/]", str(ruta or "").strip().strip("\"'"))[-1]


def es_sello_prd(ruta) -> bool:
    return _nombre(ruta).lower().startswith(".prd_aprobado")


def es_sello_anteproyecto(ruta) -> bool:
    """T-100: el sello .anteproyecto_aprobado.json se protege igual que el del PRD."""
    return _nombre(ruta).lower().startswith(".anteproyecto_aprobado")


_ANTE = {}


def anteproyecto():
    """T-100: modulo antigravity/herramientas/construccion/anteproyecto.py, o None si no carga (un fallo nunca bloquea)."""
    if "m" not in _ANTE:
        mod = None
        try:
            import importlib

            d = Path(__file__).resolve().parent.parent / "antigravity" / "herramientas" / "construccion"
            if d.is_dir() and str(d) not in sys.path:
                sys.path.append(str(d))
            mod = importlib.import_module("anteproyecto")
        except Exception:
            mod = None
        _ANTE["m"] = mod
    return _ANTE["m"]


def _dir_proyecto_nova(raiz) -> Path | None:
    """<proyectos de Nova>/<nombre> (donde viven los docs de los proyectos de trabajo), o None."""
    try:
        qa = nova_tamano._qa()
        return qa.proyectos_dir() / qa.nombre_proyecto(raiz)
    except Exception:
        return None


def carpetas_docs(raiz) -> list[Path]:
    r = Path(str(raiz))
    out = [r / "docs"]
    pn = _dir_proyecto_nova(r)
    if pn is not None:
        out.append(pn / "docs")
    return out


def ruta_prd(raiz) -> Path | None:
    return next((d / PRD for d in carpetas_docs(raiz) if (d / PRD).is_file()), None)


def ruta_arquitectura(raiz) -> Path | None:
    r = Path(str(raiz))
    cands = [r / ARQ, r / "docs" / ARQ]
    pn = _dir_proyecto_nova(r)
    if pn is not None:
        cands += [pn / ARQ, pn / "docs" / ARQ]
    return next((c for c in cands if c.is_file()), None)


def es_codigo_app(ruta, raiz) -> bool:
    """True si 'ruta' es un archivo de codigo de la aplicacion dentro de 'raiz' (fuera de docs/ y de carpetas ocultas)."""
    try:
        p, r = _norm(ruta), _norm(raiz)
        if not p.startswith(r + os.sep):
            return False
        partes = p[len(r) + 1:].split(os.sep)
        if partes[0] == "docs" or any(x.startswith(".") for x in partes[:-1]):
            return False
        return Path(partes[-1]).suffix.lower() in EXT_CODIGO
    except Exception:
        return False


# ------------------------------------------------------------------------------------------------ PRD y sello
def huella(p: Path) -> str:
    """sha256 del PRD con los fines de linea normalizados (un cambio CRLF<->LF del sync no anula la aprobacion)."""
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n").lstrip(b"\xef\xbb\xbf")).hexdigest()


def estado_prd(raiz) -> str:
    """'' si hay PRD aprobado y vigente; si no, que falta: 'sin_prd' | 'sin_aprobar' | 'cambiado'."""
    prd = ruta_prd(raiz)
    if not prd:
        return "sin_prd"
    try:
        sello = json.loads((prd.parent / SELLO_PRD).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return "sin_aprobar"
    if not isinstance(sello, dict) or not sello.get("sha256"):
        return "sin_aprobar"
    return "" if sello["sha256"] == huella(prd) else "cambiado"


def sellar_prd(raiz, conv: str = "") -> tuple[bool, str]:
    """Lo llama el hook de turno cuando el usuario aprueba el PRD. (hecho, texto corto)."""
    prd = ruta_prd(raiz)
    if not prd:
        return False, f"no hay docs/{PRD}"
    sello = prd.parent / SELLO_PRD
    h = huella(prd)
    try:
        if json.loads(sello.read_text(encoding="utf-8-sig")).get("sha256") == h:
            return False, "ya estaba aprobado"
    except (OSError, ValueError, AttributeError):
        pass
    datos = {"prd": PRD, "sha256": h, "hora": time.strftime("%Y-%m-%d %H:%M:%S"), "origen": "usuario", "conv": conv[:8]}
    tmp = sello.with_name(sello.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, sello)
    return True, f"PRD aprobado ({prd})"


# ------------------------------------------------------------------------------------------------ puerta
def faltas(raiz) -> list[str]:
    out = []
    e = estado_prd(raiz)
    if e == "sin_prd":
        out.append(f"docs/{PRD}")
    elif e == "sin_aprobar":
        out.append("la aprobacion del PRD")
    elif e == "cambiado":
        out.append("volver a aprobar el PRD (ha cambiado desde que el usuario lo aprobo)")
    if not ruta_arquitectura(raiz):
        out.append(ARQ)
    ante = anteproyecto()  # T-100: en M y L tambien el anteproyecto validado (faltas_puerta ya filtra por tamano)
    if ante is not None:
        try:
            out += ante.faltas_puerta(raiz)
        except Exception:
            pass
    return out


IGNORAR_DIRS = {"node_modules", "__pycache__", ".venv", "venv", "env", "dist", "build", "_backups", "target", "vendor",
                "docs"}
MIN_CODIGO_EXISTENTE = 3


def archivos_codigo(raiz, tope: int = MIN_CODIGO_EXISTENTE, prof: int = 6, max_vistos: int = 4000) -> int:
    """Cuantos archivos de codigo de la aplicacion hay (para en 'tope'; sin ocultas ni carpetas de dependencias)."""
    r = Path(str(raiz))
    base, n, vistos = len(r.parts), 0, 0
    for dp, dirs, files in os.walk(r):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in IGNORAR_DIRS]
        if len(Path(dp).parts) - base >= prof:
            dirs[:] = []
        for f in files:
            vistos += 1
            if Path(f).suffix.lower() in EXT_CODIGO:
                n += 1
                if n >= tope:
                    return n
            if vistos >= max_vistos:
                return n
    return n


def es_existente(raiz) -> bool:
    """15/12 (el usuario): proyecto YA EMPEZADO = ya tiene codigo (>= MIN_CODIGO_EXISTENTE archivos de codigo de la app)."""
    try:
        return archivos_codigo(raiz) >= MIN_CODIGO_EXISTENTE
    except OSError:
        return False


def _modo_de(raiz) -> str:
    """20/12 (Claude, modos de trabajo): modo del repo segun nova_reales ('' si no se sabe o no carga)."""
    try:
        import nova_reales

        return str(getattr(nova_reales, "modo_de", lambda r: "")(raiz) or "")
    except Exception:
        return ""


def _modos_sin_freno() -> tuple:
    """Modos en los que las capas que faltan NO frenan: los de proyecto ya existente y 'prueba'."""
    try:
        import nova_reales

        existente = tuple(getattr(nova_reales, "MODOS_EXISTENTE", ()))
    except Exception:
        existente = ()
    return (existente or ("propio_en_marcha", "repo_compartido", "ticket", "arreglo_urgente")) + ("prueba",)


def _segunda_linea(raiz, existente: bool) -> str:
    """20/12 (Claude, punto 14): la 2.a linea del freno pide SOLO lo que falta (no 'apruebo el PRD' con el PRD aprobado
    y vigente, ni 'apruebo el anteproyecto' sin faltas del anteproyecto, ni reconstruir ARQUITECTURA.md si existe)."""
    e = estado_prd(raiz)
    falta_arq = not ruta_arquitectura(raiz)
    ante = anteproyecto()
    try:
        ante_f = list(ante.faltas_puerta(raiz)) if ante is not None else []
    except Exception:
        ante_f = []
    docs = []
    if existente:
        if e or falta_arq:
            docs.append("diagnostico_capas.py <raiz>")
        if falta_arq:
            docs.append("arquitectura.py --existente <raiz>")
        if e == "sin_prd":
            docs.append("un PRD corto de lo que ya hace")
        txt = ("Reconstruyelos DESDE EL CODIGO: " + ", ".join(docs) + ". ") if docs else ""
    else:
        hay_docs = e == "sin_prd" or falta_arq or any(("docs/" in x or "completar" in x) for x in ante_f)
        txt = ("Sigue con los documentos que faltan (plantillas en estructura-proyectos/plantilla_profesional/docs: "
               "01-PRD, 01-aceptacion, 02-*; ARQUITECTURA.md con arquitectura.py). ") if hay_docs else ""
    pide = []
    if e:
        pide.append("'apruebo el PRD'")
    if ante_f:
        pide.append("'apruebo el anteproyecto' (skill nova-anteproyecto)")
    if pide:
        txt += "Pidele al usuario " + " y ".join(pide) + "."
    return txt.strip()


def faltas_capas_existente(raiz) -> list[str]:
    """20/12 (Claude, modos): capas que faltan, en corto, para el aviso de una linea de un proyecto que ya existe. Usa el
    capas.json de diagnostico_capas (capas 'pendiente'); sin capas.json, un resumen de faltas()."""
    d = _capas_al_dia(raiz)
    if isinstance(d, dict) and isinstance(d.get("capas"), dict) and not d.get("parcial"):
        nombres = _nombres_capas()
        return [f"{c} {nombres.get(c, '')}".strip() + (" (revisar)" if d["capas"][c].get("estado") == "revisar" else "")
                for c in sorted(d["capas"])
                if isinstance(d["capas"][c], dict) and d["capas"][c].get("estado") in ("pendiente", "revisar")]
    out = []
    if estado_prd(raiz):
        out.append("01 PRD")
    if not ruta_arquitectura(raiz):
        out.append("02 ARQUITECTURA")
    ante = anteproyecto()
    try:
        if ante is not None and ante.faltas_puerta(raiz):
            out.append("02 anteproyecto")
    except Exception:
        pass
    return out


_DIAG = {}


def _diagnostico():
    """Modulo antigravity/herramientas/proyecto/diagnostico_capas.py (sin tocar sys.path) o None."""
    if "m" not in _DIAG:
        mod = None
        try:
            import importlib.util

            p = Path(__file__).resolve().parent.parent / "antigravity" / "herramientas" / "proyecto" / "diagnostico_capas.py"
            if p.is_file():
                spec = importlib.util.spec_from_file_location("diagnostico_capas_nova", p)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
        except Exception:
            mod = None
        _DIAG["m"] = mod
    return _DIAG["m"]


def _leer_capas(raiz):
    """capas.json del proyecto (dict) o None si no existe o no se puede leer."""
    m = _diagnostico()
    try:
        return m.leer_capas(raiz) if m is not None and hasattr(m, "leer_capas") else None
    except Exception:
        return None


def hay_capas_json(raiz) -> bool:
    """True si hay capas.json con inventario (el "parcial" que deja un sello no cuenta)."""
    d = _leer_capas(raiz)
    return isinstance(d, dict) and not d.get("parcial")


def _capas_al_dia(raiz):
    """capas.json con las capas selladas comprobadas ahora (en memoria); si eso falla, tal como esta; None si no hay."""
    d = _leer_capas(raiz)
    if not isinstance(d, dict):
        return None
    try:
        return _diagnostico().al_dia(raiz, d) or d
    except Exception:
        return d


def refrescar_capas(raiz) -> bool:
    """Lo llama el hook de turno tras escribir un sello. True si ha escrito capas.json. Puede lanzar."""
    return _diagnostico().refrescar_capas(raiz) is not None


def frase_capa(raiz, parcial_vale: bool = True) -> str:
    """"Vas por la capa 02 arquitectura; 01 cerrada." segun capas.json; '' si no hay o no se puede saber."""
    try:
        d = _capas_al_dia(raiz)
        if not d or "actual" not in d or (d.get("parcial") and not parcial_vale):
            return ""
        capas, actual = d["capas"], d["actual"]
        cerradas = [c for c in sorted(capas) if capas[c].get("estado") in ("hecha", "heredada")]
        fin = f"; {', '.join(cerradas)} {'cerrada' if len(cerradas) == 1 else 'cerradas'}" if cerradas else ""
        if not actual:
            return "Todas las capas que aplican estan cerradas."
        motivo = f" (revisar: {capas[actual].get('motivo', '')})" if capas[actual].get("estado") == "revisar" else ""
        return f"Vas por la capa {actual} {_nombres_capas().get(actual, '')}{motivo}{fin}."
    except Exception:
        return ""


def _nombres_capas() -> dict:
    m = _diagnostico()
    n = getattr(m, "NOMBRES", None) if m is not None else None
    return dict(n) if isinstance(n, dict) else {"01": "requisitos", "02": "arquitectura", "03": "construccion", "04": "QA",
                                                "05": "despliegue", "06": "produccion", "07": "operacion"}


def freno(raiz, arreglo: bool = False, modo=None) -> str:
    """Mensaje (2 lineas) si la puerta esta cerrada para el codigo de este proyecto; '' si esta abierta o no aplica.
    20/12 (Claude, modos de trabajo): en un modo de proyecto que ya existe (propio_en_marcha, repo_compartido, ticket,
    arreglo_urgente) o en prueba NO frena nunca; en nuevo o sin modo ('') frena como siempre. modo=None: se calcula.
    arreglo=True: la accion es una edicion por trozos de un archivo de codigo que ya existe. En un proyecto YA EMPEZADO
    eso se permite mientras se reconstruyen el PRD y ARQUITECTURA.md (arreglos pequenos: el MODO ARREGLO del hook ya
    deniega las ediciones que cambian mas del LIMITE_CAMBIO del orquestador y las reescrituras enteras)."""
    if modo is None:
        modo = _modo_de(raiz)
    if modo in _modos_sin_freno():
        return ""
    t = nova_tamano.tamano(raiz)
    if not t or ORDEN[t] < ORDEN["M"]:
        return ""
    f = faltas(raiz)
    if not f:
        return ""
    nombre = Path(str(raiz)).name
    capa = "Vas por la capa 01 requisitos." if estado_prd(raiz) else "Vas por la capa 02 arquitectura; 01 cerrada."
    if es_existente(raiz):
        if arreglo:
            return ""
        return (f"CAPAS 01-02 (proyecto ya empezado {nombre}, tamano {t}): solo arreglos pequenos en archivos que ya "
                f"existen (por trozos) hasta tener {', '.join(f)}. {capa}\n" + _segunda_linea(raiz, True))
    return (f"CAPAS 01-02 (proyecto {nombre}, tamano {t}): nada de codigo todavia; falta {', '.join(f)}. {capa}\n"
            + _segunda_linea(raiz, False))


def _tam(d) -> str:
    if not isinstance(d, dict):
        return ""
    v = str(d.get("tamano") or "").strip().upper()
    return v if v in ORDEN else ""


def cambio_tamano(viejo, nuevo) -> str:
    """'M->S' si la escritura cambia la clave tamano del qa.json ('' si no la cambia). viejo/nuevo: dict o None."""
    a = _tam(viejo)
    b = _tam(nuevo) if isinstance(nuevo, dict) else ""
    if not isinstance(nuevo, dict) and nuevo is not None:
        return ""  # json ilegible: eso lo juzga el candado del QA
    return f"{a or 'sin decidir'}->{b or 'sin decidir'}" if a != b else ""


# ------------------------------------------------------------------------------------------------ frases del usuario
_RE_TAMANO = re.compile(
    r"\btamano\s+(?:del\s+proyecto\s+)?(?:(?:es|sera|va\s+a\s+ser|queda(?:\s+en)?)\s+)?[:=]?\s*(?:un\s+|una\s+)?"
    r"[\"'(]?(s|m|l|pequeno|mediano|grande)(?![\w-])"
    r"|\btamano\s*[:=]\s*[\"'(]?(s|m|l|pequeno|mediano|grande)(?![\w-])")
_RE_PRD = re.compile(
    r"\b(?:apruebo|aprobado|aprobamos|ok|vale|visto\s+bueno)\s+(?:a\s+|al\s+)?(?:el\s+)?prd\b"
    r"|\bprd\s+(?:aprobado|ok|vale|validado)\b")
_RE_NEGACION = re.compile(r"\b(?:no|ni|tampoco|nunca|jamas|todavia\s+no|aun\s+no)\b")


def _sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(s).lower()) if unicodedata.category(c) != "Mn")


def _afirmacion(t: str, m) -> bool:
    clausula = re.split(r"[.;!?\n]", t[:m.start()])[-1]
    if _RE_NEGACION.search(clausula[-25:]):
        return False
    resto = re.split(r"[.;!\n]", t[m.end():], maxsplit=1)[0]
    return "?" not in resto and "?" not in t[max(0, m.start() - 2):m.start()]


def afirma_tamano(texto: str) -> str:
    """'S' | 'M' | 'L' si el mensaje del usuario fija el tamano con claridad (sin negacion ni pregunta); si no, ''."""
    t = _sin_tildes(texto)
    for m in _RE_TAMANO.finditer(t):
        if _afirmacion(t, m):
            return PALABRAS_TAMANO[m.group(1) or m.group(2)]
    return ""


# 20/12 (Claude, modos de trabajo): frases del usuario que fijan el modo. Exigen la forma clara ("modo ticket", "es un
# ticket"): un "ticket de soporte" suelto no basta. Sin tildes; _afirmacion descarta negaciones y preguntas.
_RE_MODOS = (
    ("ticket", re.compile(r"\bmodo\s+ticket\b|\bes\s+un\s+ticket\b")),
    ("nuevo", re.compile(r"\bproyecto\s+nuevo\b|\bmodo\s+nuevo\b")),
    ("propio_en_marcha", re.compile(r"\bmodo\s+propio\b|\bes\s+mio\s+y\s+esta\s+en\s+produccion\b|\bpropio\s+en\s+marcha\b")),
    ("repo_compartido", re.compile(r"\brepo\s+compartido\b|\bmodo\s+compartido\b")),
    ("arreglo_urgente", re.compile(r"\barreglo\s+urgente\b|\bmodo\s+urgente\b")),
    ("prueba", re.compile(r"\bmodo\s+prueba\b|\bes\s+una\s+prueba\b")),
)


def afirma_modo(texto: str) -> str:
    """Modo de trabajo (de nova_reales.MODOS) si el mensaje del usuario lo fija con claridad (sin negacion ni pregunta);
    si no, ''. Con varias frases afirmativas gana la ultima (una correccion posterior)."""
    t = _sin_tildes(texto)
    mejor, pos = "", -1
    for modo, rx in _RE_MODOS:
        for m in rx.finditer(t):
            if m.start() > pos and _afirmacion(t, m):
                mejor, pos = modo, m.start()
    return mejor


def afirma_prd(texto: str) -> bool:
    t = _sin_tildes(texto)
    return any(_afirmacion(t, m) for m in _RE_PRD.finditer(t))


def fijar_tamano(raiz, t: str) -> tuple[bool, str]:
    """Escribe 'tamano' en el qa.json del proyecto (el que encuentra el QA; si no hay, <raiz>/qa.json nuevo). Conserva
    BOM, fines de linea y el formato (solo toca esa clave). Lo llama el hook de turno con la frase del usuario."""
    t = t.upper()
    if t not in ORDEN:
        return False, "tamano no valido"
    p = nova_tamano.ruta_qa_json(raiz) or Path(str(raiz)) / "qa.json"
    if not p.exists():
        texto = json.dumps({"nombre": Path(str(raiz)).name, "tamano": t}, indent=2, ensure_ascii=False) + "\n"
        p.write_text(texto, encoding="utf-8")
        return True, f"tamano {t} (qa.json nuevo en {p.parent})"
    crudo = p.read_bytes()
    bom = crudo.startswith(b"\xef\xbb\xbf")
    txt = crudo.decode("utf-8-sig")
    crlf = "\r\n" in txt
    try:
        d = json.loads(txt)
    except ValueError:
        return False, "el qa.json no es un JSON valido: no se toca"
    if not isinstance(d, dict):
        return False, "el qa.json no es un objeto: no se toca"
    if _tam(d) == t:
        return False, f"ya era {t}"
    rx = re.compile(r'("tamano"\s*:\s*)(?:"[^"\r\n]*"|null)')
    if rx.search(txt):
        nuevo = rx.sub(lambda m: m.group(1) + f'"{t}"', txt, count=1)
    else:
        m = re.match(r"\s*\{([ \t]*\r?\n)?([ \t]*)", txt)
        salto, sangria = (m.group(1) or "", m.group(2) or "") if m else ("", "")
        sep = "," + (salto or " ") + sangria if d else ""
        nuevo = txt[:m.end()] + f'"tamano": "{t}"' + sep + txt[m.end():] if m else ""
    try:
        if _tam(json.loads(nuevo)) != t:
            raise ValueError
    except ValueError:
        d["tamano"] = t
        nuevo = json.dumps(d, indent=2, ensure_ascii=False) + "\n"
        if crlf:
            nuevo = nuevo.replace("\n", "\r\n")
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + nuevo.encode("utf-8"))
    os.replace(tmp, p)
    return True, f"tamano {t} en {p}"
