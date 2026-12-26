"""plan_pruebas.py - que pruebas necesita cada app, decidido ANTES de programar (24/12/2026, Claude con el usuario).

Vive dentro del anteproyecto (apartado «Plan de pruebas»). proponer() es pura: con los datos de partida dice, para
carga, revision de seguridad, pentest y estres, SI / BASICA / NO, por que, en que capa va y cuando se repite. Si falta un
dato NO propone nada: devuelve las preguntas para el usuario. Sin red, sin IA, solo libreria estandar.

El tipo `plan_pruebas` del redactor es OTRA cosa: el documento formal con los casos (CP-01...) para entregar. Aqui solo
se decide que pruebas grandes tocan; ese documento se escribe a partir de esta decision.

CLI (para tantear sin anteproyecto; con anteproyecto se usa `anteproyecto.py plan <raiz> --escribir`):
  plan_pruebas.py --normal 5 --pico 40 --datos personales --login si --varios-clientes no --reservas si --internet si
                  --fechas "puentes"        (0 = propuesta, 1 = faltan datos y se imprimen las preguntas)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

SI, BASICA, NO = "SÍ", "BÁSICA", "NO"
TOPE_CARGA = 20       # usuarios que cubre la carga ligera (carga.py): por encima solo lo ve la de estres
PICO_WEB_FIJA = 200   # una web que solo ensena no necesita estres hasta aqui

# clave, etiqueta en el documento, prefijo normalizado para leerla, pregunta para el usuario
CAMPOS = [
    ("normal", "Usuarios a la vez, un día normal", "usuarios a la vez, un dia normal",
     "¿Cuánta gente la usará a la vez un día normal?"),
    ("pico", "Usuarios a la vez, en el peor momento", "usuarios a la vez, en el peor momento",
     "¿Y en el peor momento, cuánta gente a la vez?"),
    ("datos", "Datos que guarda", "datos que guarda",
     "¿Qué datos guarda: ninguno, personales, sensibles (salud, menores) o pagos?"),
    ("login", "Login o roles", "login", "¿Hay que iniciar sesión o hay distintos permisos?"),
    ("varios_clientes", "Varios clientes en la misma app", "varios clientes",
     "¿La usarán varios clientes o empresas que no deben ver lo de los demás?"),
    ("reservas", "Se compra o se reserva algo", "se compra o se reserva",
     "¿Se compra o se reserva algo que se pueda agotar?"),
    ("internet", "Expuesta a internet", "expuesta a internet", "¿Estará abierta a internet o solo dentro de la empresa?"),
    ("fechas", "Fechas de mucho uso", "fechas de mucho uso",
     "¿Hay fechas de mucho uso (campañas, puentes, matrículas) o ninguna?"),
]
PRUEBAS = [("carga", "Carga ligera"), ("seguridad", "Revisión de seguridad"), ("pentest", "Pentest"),
           ("estres", "Estrés")]
ORDEN = ("Orden antes de publicar, en una copia con datos falsos: revisión de seguridad, pentest, arreglar, estrés, "
         "publicar.")
CABECERA = "| Prueba | Decisión | Por qué | Capa | Cuándo se repite |"
_NEG = r"\b(?:sin|no|ni|nada de)\s+(?:\w+\s+){0,2}?"
_CLASES = {"pagos": r"\b(?:pagos?|tarjetas?|cobros?)\b",
           "sensibles": r"\b(?:sensibles?|salud|medic\w+|clinic\w+|menores|biometric\w+)\b",
           "personales": r"\b(?:personal(?:es)?|nombres?|telefonos?|correos?|emails?|direccion(?:es)?|dni|facturas?)\b"}


def _norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def _desconocido(s) -> bool:
    t = _norm(s)
    return (not t or "{{" in t or "[pendiente" in t or "?" in t
            or re.match(r"(?:no (?:lo )?se\b|no se sabe|por (?:decidir|confirmar)|pendiente|ns/?nc)", t) is not None)


# ------------------------------------------------------------------------------------------------ leer los datos
def leer_numero(s) -> int | None:
    if isinstance(s, bool):
        return None
    if isinstance(s, int):
        return s if s >= 0 else None
    if _desconocido(s):
        return None
    t = re.sub(r"(?<=\d)[. ](?=\d{3}\b)", "", str(s))
    nums = [int(x) for x in re.findall(r"\d+", t)]
    return max(nums) if nums else None  # "10-20" -> 20


def leer_si_no(s) -> bool | None:
    if isinstance(s, bool):
        return s
    if _desconocido(s):
        return None
    t = _norm(s)
    if re.match(r"(?:no|ningun[oa]?|sin|solo (?:interna|dentro|en la empresa))\b", t):
        return False
    return True if re.match(r"(?:si|con|login|roles?|abierta|publica)\b", t) else None


def leer_datos(s) -> set[str] | None:
    """{'personales', 'sensibles', 'pagos'}; conjunto vacio = no guarda nada; None = no se sabe."""
    if isinstance(s, (set, frozenset, list, tuple)):
        s = ", ".join(s) or "ninguno"
    if _desconocido(s):
        return None
    t = _norm(s)
    afirma = t
    for rx in _CLASES.values():
        afirma = re.sub(_NEG + rx, " ", afirma)
    out = {k for k, rx in _CLASES.items() if re.search(rx, afirma)}
    if out:
        return out
    return set() if re.search(r"\b(?:ningun[oa]?|nada|no|sin)\b", t) else None


def normalizar(datos: dict) -> tuple[dict, list[str]]:
    """(datos limpios, preguntas para el usuario). Un dato que falta o no se entiende se pregunta, no se supone."""
    d = {"normal": leer_numero(datos.get("normal")), "pico": leer_numero(datos.get("pico")),
         "datos": leer_datos(datos.get("datos"))}
    for k in ("login", "varios_clientes", "reservas", "internet"):
        d[k] = leer_si_no(datos.get(k))
    f = datos.get("fechas")
    d["fechas"] = None if _desconocido(f) else (
        "" if re.match(r"(?:no|ningun[oa]?|nunca|sin)\b", _norm(f)) else str(f).strip().rstrip("."))
    preguntas = [p for k, _, _, p in CAMPOS if d[k] is None]
    if d["normal"] is not None and d["pico"] is not None and d["pico"] < d["normal"]:
        preguntas.append(f"El peor momento ({d['pico']}) sale con menos gente que un día normal ({d['normal']}): "
                         "¿cuál es el bueno?")
    return d, preguntas


# ------------------------------------------------------------------------------------------------ la decision
def proponer(datos: dict) -> dict:
    """{'preguntas': [...], 'pruebas': [{clave, nombre, decision, por_que, capa, repetir}]}. PURA. Con preguntas
    pendientes no hay pruebas."""
    d, preguntas = normalizar(datos)
    if preguntas:
        return {"preguntas": preguntas, "pruebas": []}
    guarda, pico = d["datos"], d["pico"]
    delicado = bool(guarda & {"sensibles", "pagos"})
    solo_ensena = not guarda and not (d["login"] or d["varios_clientes"] or d["reservas"])
    que = ("pagos" if "pagos" in guarda else "datos sensibles") if delicado else "datos personales"
    out = {}

    if solo_ensena:
        out["carga"] = (NO, "solo enseña información; la velocidad ya la mira el QA")
        out["seguridad"] = (BASICA, "no guarda datos ni tiene login: basta con lo automático")
        out["pentest"] = (NO, "no hay cuentas ni datos que robar")
    else:
        out["carga"] = (SI, f"comprueba que responde bien con poca gente (hasta {TOPE_CARGA} a la vez)")
        out["seguridad"] = (SI, f"guarda {que}" if guarda else "tiene cuentas o lógica que proteger")
        if delicado:
            out["pentest"] = (SI, f"maneja {que}: mejor que lo haga alguien de fuera")
        elif d["varios_clientes"]:
            out["pentest"] = (SI, "varios clientes en la misma app: hay que probar que uno no ve lo de otro")
        elif guarda:
            out["pentest"] = (SI, "guarda datos personales" + (" y tiene login" if d["login"] else ""))
        elif d["reservas"]:
            out["pentest"] = (SI, "se compra o se reserva: hay que probar que nadie hace trampas")
        elif d["internet"]:
            out["pentest"] = (BASICA, "tiene login y está en internet, pero no guarda datos personales")
        else:
            out["pentest"] = (NO, "app interna sin datos personales")

    if delicado:
        out["estres"] = (SI, f"maneja {que}: no puede caerse a medias")
    elif d["reservas"]:
        out["estres"] = (SI, f"varios pueden pedir lo mismo a la vez (hasta {pico})")
    elif solo_ensena:
        out["estres"] = ((BASICA, f"solo enseña, pero {pico} personas a la vez ya son muchas") if pico >= PICO_WEB_FIJA
                         else (NO, "solo enseña información y no espera mucha gente"))
    elif pico > TOPE_CARGA:
        out["estres"] = (SI, f"espera hasta {pico} usuarios a la vez y la carga ligera solo llega a {TOPE_CARGA}")
    else:
        out["estres"] = (NO, f"como mucho {pico} usuarios a la vez: lo cubre la carga ligera")

    capa = {"carga": "04 QA", "seguridad": "04 QA", "pentest": "05 antes de publicar", "estres": "05 antes de publicar"}
    antes = f"antes de {d['fechas']}" if d["fechas"] else "antes de una campaña"
    repetir = {"carga": "en cada QA final", "seguridad": "en cada versión que se publique",
               "pentest": "al tocar login, permisos, pagos, subida de archivos o una API nueva",
               "estres": f"{antes} o si crecen los usuarios"}
    si_cambia = {"carga": "si empieza a guardar datos o a tener login",
                 "pentest": "revisar si añade login, datos personales, pagos o subida de archivos",
                 "estres": f"revisar {antes} o si crecen los usuarios"}
    pruebas = []
    for clave, nombre in PRUEBAS:
        dec, por = out[clave]
        pruebas.append({"clave": clave, "nombre": nombre, "decision": dec, "por_que": por,
                        "capa": "-" if dec == NO else capa[clave],
                        "repetir": si_cambia[clave] if dec == NO else repetir[clave]})
    return {"preguntas": [], "pruebas": pruebas}


def tabla(pruebas: list[dict]) -> list[str]:
    def c(s) -> str:
        return str(s).replace("|", "/").replace("\n", " ")

    return [CABECERA, "|---|---|---|---|---|"] + [
        f"| {p['nombre']} | {p['decision']} | {c(p['por_que'])} | {p['capa']} | {c(p['repetir'])} |" for p in pruebas]


# ------------------------------------------------------------------------------------------------ el apartado del documento
def rango(lineas: list[str]) -> tuple[int, int] | None:
    """(inicio, fin exclusivo) del apartado «Plan de pruebas», o None."""
    ini = next((i for i, ln in enumerate(lineas)
                if re.match(r"^##\s+(?:\d+[.)]?\s*)?plan de pruebas\s*$", _norm(ln))), None)
    if ini is None:
        return None
    fin = next((j for j in range(ini + 1, len(lineas)) if re.match(r"^##\s", lineas[j])), len(lineas))
    return ini, fin


def leer_apartado(texto: str) -> dict | None:
    """{'datos': {...}, 'decisiones': {clave: 'SÍ'|'BÁSICA'|'NO'|''}} o None si el documento no tiene el apartado."""
    lineas = re.sub(r"<!--.*?-->", "", texto, flags=re.S).splitlines()
    r = rango(lineas)
    if r is None:
        return None
    datos, decisiones = {}, {}
    for ln in lineas[r[0] + 1:r[1]]:
        m = re.match(r"^\s*[-*]\s+\*{0,2}([^:*]+?)\*{0,2}\s*:\s*\*{0,2}\s*(.*)$", ln)
        if m:
            et = _norm(m.group(1))
            for k, _, pref, _ in CAMPOS:
                if et.startswith(pref):
                    datos.setdefault(k, m.group(2).strip())
            continue
        if ln.strip().startswith("|"):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            clave = next((k for k, n in PRUEBAS if _norm(c[0]) == _norm(n)), None)
            if clave and len(c) > 1:
                v = _norm(c[1].strip("*"))
                decisiones[clave] = {"si": SI, "basica": BASICA, "no": NO}.get(v, "")
    return {"datos": datos, "decisiones": decisiones}


def comprobar(texto: str) -> tuple[list[str], list[str]]:
    """(faltas, avisos) del apartado. Quien llama decide si las faltas bloquean (M y L) o solo se recomiendan (S)."""
    ap = leer_apartado(texto)
    if ap is None:
        return ["falta la sección «Plan de pruebas»"], []
    prop = proponer(ap["datos"])
    if prop["preguntas"]:
        return ["plan de pruebas, pregúntale al usuario: " + " ".join(prop["preguntas"])], []
    sin = [n for k, n in PRUEBAS if not ap["decisiones"].get(k)]
    if sin:
        return [f"plan de pruebas: falta decidir (SÍ, BÁSICA o NO) {', '.join(sin)}; "
                "lo rellena `anteproyecto.py plan <raiz> --escribir`"], []
    avisos = [f"plan de pruebas: {p['nombre']} pone {ap['decisiones'][p['clave']]} y con esos datos toca "
              f"{p['decision']} ({p['por_que']}); si es decisión del usuario, déjalo"
              for p in prop["pruebas"] if ap["decisiones"][p["clave"]] != p["decision"]]
    return [], avisos


def escribir(texto: str) -> tuple[str, list[str]]:
    """(texto con la tabla propuesta puesta en el apartado, preguntas). Con preguntas, el texto vuelve igual."""
    ap = leer_apartado(texto)
    if ap is None:
        raise ValueError("el documento no tiene el apartado «Plan de pruebas»")
    prop = proponer(ap["datos"])
    if prop["preguntas"]:
        return texto, prop["preguntas"]
    lineas = texto.split("\n")
    ini, fin = rango(lineas)
    nueva = tabla(prop["pruebas"])
    t0 = next((i for i in range(ini, fin) if _norm(lineas[i]).startswith("| prueba |")), None)
    if t0 is None:
        while fin > ini + 1 and not lineas[fin - 1].strip():
            fin -= 1
        lineas[fin:fin] = [""] + nueva
    else:
        t1 = t0
        while t1 < fin and lineas[t1].strip().startswith("|"):
            t1 += 1
        lineas[t0:t1] = nueva
    return "\n".join(lineas), []


# ------------------------------------------------------------------------------------------------ que falta por hacer
_NO_INFORME = re.compile(r"alcance|guia|autoriza|encargo|permiso|plan|plantilla|reglas", re.I)


def _json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def informes(raiz, carpeta_qa) -> dict[str, tuple[Path, str]]:
    """clave -> (informe mas reciente, resultado). Mira los informes del QA nivel 3 y los archivos con «pentest»."""
    raiz, qa = Path(raiz), Path(carpeta_qa)
    out = {}
    for clave, nombres in (("carga", ("carga",)), ("estres", ("estres",)),
                           ("seguridad", ("semgrep", "gitleaks", "osv-scanner"))):
        hechos = [p for n in nombres for p in qa.glob(f"n3_*/{n}/{n}.json")]
        if hechos:
            dia = max(p.parent.parent.name for p in hechos)
            del_dia = [(p, str(_json(p).get("resultado") or "?")) for p in hechos if p.parent.parent.name == dia]
            p, res = next((x for x in del_dia if x[1] != "OK"), del_dia[0])  # si alguno va mal, ese es el que cuenta
            md = p.with_suffix(".md")
            out[clave] = (md if md.is_file() else p, res)
    vistos = set()
    for base in (raiz / "docs", raiz / "2_versiones" / "pruebas", qa.parent):
        if base.is_dir():
            vistos |= {p for p in base.rglob("*") if "pentest" in p.name.lower() and not _NO_INFORME.search(p.stem)
                       and p.suffix.lower() in (".md", ".pdf", ".docx", ".html") and p.is_file()}
    if vistos:
        out["pentest"] = (max(vistos, key=lambda p: p.stat().st_mtime), "ver informe")
    return out


COMO = {"carga": "qa.py nivel3 --proyecto <raiz> --auto --solo carga",
        "seguridad": "qa.py nivel3 --proyecto <raiz> --auto --solo semgrep,gitleaks,osv-scanner",
        "pentest": "en el laboratorio, con ALCANCE.md y permiso del usuario (REGLAS_PENTEST.md); el informe, en docs con "
                   "«pentest» en el nombre",
        "estres": "qa/n3/estres.py --proyecto <raiz>, con el sí del usuario y en una copia con datos falsos"}


def pendientes(texto: str, raiz, carpeta_qa) -> list[str]:
    """Avisos (nunca bloquean) de lo decidido en el plan que no tiene informe o salió mal. Sin apartado: nada."""
    ap = leer_apartado(texto)
    if ap is None:
        return []
    hechas = informes(raiz, carpeta_qa)
    out = []
    for clave, nombre in PRUEBAS:
        dec = ap["decisiones"].get(clave)
        if dec not in (SI, BASICA):
            continue
        if clave not in hechas:
            out.append(f"plan de pruebas: {nombre} ({dec}) sin hacer. Cómo: {COMO[clave]}")
        else:
            p, res = hechas[clave]
            est = "hecha" if res in ("OK", "ver informe") else f"hecha pero con resultado {res}"
            out.append(f"plan de pruebas: {nombre} {est}: {p}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Que pruebas necesita una app: carga, seguridad, pentest y estres.")
    for k, et, _, _ in CAMPOS:
        ap.add_argument("--" + k.replace("_", "-"), default="", help=et)
    a = ap.parse_args(argv)
    r = proponer(vars(a))
    if r["preguntas"]:
        print("Faltan datos. Pregúntale al usuario:")
        print("\n".join(f"- {x}" for x in r["preguntas"]))
        return 1
    print("\n".join(tabla(r["pruebas"]) + ["", ORDEN]))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
