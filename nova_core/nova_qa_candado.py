"""14/12 (Claude, QA ligero): CANDADO DEL QA. Funciones puras (sin tocar disco ni estado) que usa nova_hook.py.

El 14/12, en un proyecto real, Nova apago los clics de su qa.json (explorar_clics:0, max_clics:0), el QA dio OK con un
fallo dentro y ademas se puso a "optimizar el QA" lanzando 4 auditorias en construccion. Este modulo aporta:
  - debilita(viejo, nuevo): ese cambio de qa.json, es debilitarlo? (lista de motivos cortos; vacia = no debilita)
  - es_sello(ruta): .qa_sello*.json (solo los escribe qa.py al pasar)
  - tipos_auditoria(comando): que auditorias / QA n2-n3 EJECUTA un comando (no cuenta leer el script)
  - pide_cierre(pedido): el mensaje del usuario pide auditar / cerrar / publicar (entonces no hay tope)
  - parsear(texto) y aplicar_edicion(...): simular el qa.json que quedaria tras una escritura o edicion
Este archivo esta en la ZONA BLINDADA del hook: Nova no lo cambia sin el OK del usuario."""
from __future__ import annotations

import json
import re

# numeros que NO pueden bajar (cuanto menos se prueba, menos vale el OK)
RE_CLAVE_NUM = re.compile(
    r"(?i)clic|click|vista|rol|ruta|pantalla|endpoint|caso|compr|check|paso|flujo|prueba|test|profund|parte")
# claves "invertidas": lo que se pone ahi se SALTA, asi que debilita subirlas / ampliarlas
RE_INVERTIDA = re.compile(r"(?i)ignor|exclu|omit|salt|skip|sin_|desactiv")
# listas de valores sueltos (comandos, urls...) donde cambiar un texto por otro no es quitar nada
RE_CLAVE_VALOR = re.compile(r"(?i)comando|cmd|command|url|script|host|base|puerto|arranque|inicio")
# claves que identifican a un elemento de una lista de objetos (para compararlo aunque cambie otra cosa)
CLAVES_IDENTIDAD = ("id", "nombre", "name", "rol", "role", "ruta", "path", "url", "endpoint", "vista", "clave")

ILEGIBLE = "<qa.json ilegible>"  # lo que devuelve parsear() si el texto no es un JSON de objeto
MAX_MOTIVOS = 6


def parsear(texto: str):
    """Texto -> dict, o ILEGIBLE si no es un JSON valido de objeto."""
    try:
        d = json.loads(str(texto).lstrip("﻿"))
    except (ValueError, TypeError):
        return ILEGIBLE
    return d if isinstance(d, dict) else ILEGIBLE


def _canon(x) -> str:
    return json.dumps(x, sort_keys=True, ensure_ascii=False, default=str)


def _corto(x, n: int = 40) -> str:
    s = x if isinstance(x, str) else _canon(x)
    return s if len(s) <= n else s[: n - 1] + "~"


def _identidad(d: dict):
    for k in CLAVES_IDENTIDAD:
        if isinstance(d.get(k), (str, int)) and not isinstance(d.get(k), bool):
            return (k, str(d[k]))
    return None


def _es_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _comparar(v, n, ruta: str, clave: str, inv: bool, num: bool, out: list) -> None:
    """v = valor viejo, n = valor nuevo. inv/num: la clave (o una de sus madres) es invertida / de las que no deben bajar."""
    if isinstance(v, dict):
        if not isinstance(n, dict):
            out.append(f"{ruta or 'raiz'} deja de ser un objeto")
            return
        for k, vv in v.items():
            sub = f"{ruta}.{k}" if ruta else str(k)
            if k not in n:
                out.append(f"falta {sub}")
                continue
            _comparar(vv, n[k], sub, str(k), inv or bool(RE_INVERTIDA.search(str(k))),
                      num or bool(RE_CLAVE_NUM.search(str(k))), out)
        return
    if isinstance(v, list):
        if not isinstance(n, list):
            out.append(f"{ruta} deja de ser una lista")
            return
        if inv:
            nuevos = [x for x in n if _canon(x) not in {_canon(y) for y in v}]
            if nuevos:
                out.append(f"{ruta}: se salta mas ({_corto(nuevos[0])})")
            return
        canon_n = {_canon(y) for y in n}
        quitados = [x for x in v if _canon(x) not in canon_n]
        if not quitados:
            return
        canon_v = {_canon(y) for y in v}
        anadidos = [y for y in n if _canon(y) not in canon_v]
        valor_suelto = bool(RE_CLAVE_VALOR.search(clave)) and all(isinstance(x, str) for x in quitados)
        if valor_suelto and len(n) >= len(v):
            return  # un comando o una url cambiada, sin perder elementos
        for q in quitados:
            if isinstance(q, dict):  # el mismo elemento (misma identidad) con otros campos: se compara dentro
                ident = _identidad(q)
                par = next((a for a in anadidos if isinstance(a, dict) and ident and _identidad(a) == ident), None)
                if par is not None:
                    anadidos.remove(par)
                    _comparar(q, par, f"{ruta}[{ident[1]}]", clave, inv, num, out)
                    continue
            out.append(f"{ruta}: se quita {_corto(q)}")
        return
    if isinstance(v, bool):
        if isinstance(n, bool):
            if inv and (not v and n):
                out.append(f"{ruta} false->true")
            elif not inv and v and not n:
                out.append(f"{ruta} true->false")
        elif not inv and v:
            out.append(f"{ruta} deja de ser true")
        return
    if _es_num(v):
        if _es_num(n):
            if inv and n > v:
                out.append(f"{ruta} {v}->{n}")
            elif not inv and num and n < v:
                out.append(f"{ruta} {v}->{n}")
        elif (inv or num) and not _es_num(n):
            out.append(f"{ruta} deja de ser un numero")
        return
    # cadenas y null: cambiar un texto (comando, url) no debilita


def debilita(viejo, nuevo) -> list[str]:
    """Motivos (cortos) por los que pasar del qa.json 'viejo' al 'nuevo' lo DEBILITA; [] si no lo debilita.
    viejo: dict del qa.json actual (None = no existia -> crear es libre). nuevo: dict, None (se borra) o cualquier otra
    cosa / ILEGIBLE (no es un JSON de objeto). Quitar claves, bajar numeros de prueba, quitar elementos de listas, apagar
    booleanos y, en las claves 'ignorar/excluir/saltar...', ampliar lo ignorado: debilita. Cambiar textos o anadir: no."""
    if viejo is None:
        return []
    if nuevo is None:
        return ["qa.json borrado"]
    if not isinstance(nuevo, dict):
        return ["qa.json ilegible"]
    if not isinstance(viejo, dict):
        return []
    out: list[str] = []
    _comparar(viejo, nuevo, "", "", False, False, out)
    # 15/12 (Claude, F1 7 capas): bajar el TAMANO (L > M > S) quita puertas de las capas: debilita. Quitar la clave ya
    # sale arriba como "falta tamano"; un valor raro o vacio cuenta como "sin decidir" (= sin puertas).
    orden = {"S": 1, "M": 2, "L": 3}
    t_v = orden.get(str(viejo.get("tamano") or "").strip().upper(), 0)
    t_n = orden.get(str(nuevo.get("tamano") or "").strip().upper(), 0)
    if "tamano" in nuevo and t_n < t_v:
        out.append(f"tamano {viejo.get('tamano')}->{nuevo.get('tamano') or 'sin decidir'}")
    return out[:MAX_MOTIVOS] + ([f"+{len(out) - MAX_MOTIVOS} mas"] if len(out) > MAX_MOTIVOS else [])


# ------------------------------------------------------------------------------------------------ sellos
RE_SELLO = re.compile(r"(?i)^\.qa_sello[\w.\-]*$")


def es_sello(ruta: str) -> bool:
    """True si la ruta es un sello del QA (.qa_sello.json, .qa_sello_n2.json...)."""
    nombre = re.split(r"[\\/]", str(ruta or "").strip().strip("\"'"))[-1]
    return bool(RE_SELLO.match(nombre))


def es_qa_json(ruta: str) -> bool:
    nombre = re.split(r"[\\/]", str(ruta or "").strip().strip("\"'"))[-1]
    return nombre.lower() == "qa.json"


# ------------------------------------------------------------------------------------------------ edicion simulada
def aplicar_edicion(texto: str, pares: list[tuple[str, str]], con_lineas: bool = False):
    """Aplica pares (viejo, nuevo) con str.replace de la primera ocurrencia. Devuelve el texto nuevo o None si no se puede
    simular (un trozo viejo que no aparece, o una edicion por numero de linea). Viejo vacio = todo el archivo."""
    if not pares or con_lineas and any(not v for v, _ in pares):
        return None
    for v, n in pares:
        if not v:
            texto = n
        elif v in texto:
            texto = texto.replace(v, n, 1)
        else:
            return None
    return texto


# ------------------------------------------------------------------------------------------------ auditorias
_RE_EJECUTA = re.compile(r"(?i)python[\w.]*[\"']?|\bpy\b|\buv\s+run|NOVA_PYTHON|PYTHON_NOVA|\bnode\b")
_RE_SOLO_LEE = re.compile(
    r"(?i)^\s*(?:cat|type|get-content|gc|rg|grep|select-string|ls|dir|get-childitem|head|tail|more|less|bat|code|notepad|"
    r"copy|cp|mv|move|rm|del|remove-item|get-item|test-path|git)\b")
_RE_TIPOS = (
    ("seguridad", re.compile(r"(?i)\bnova_seguridad\.py\b")),
    ("auditoria", re.compile(r"(?i)\bnova_auditoria\.py\b")),
    ("qa-n2", re.compile(r"(?i)\bnivel2\.py\b|\bqa\.py[\"']?\s+(?:[^;|\n]*?\s)?nivel[ _-]?2\b")),
    ("qa-n3", re.compile(r"(?i)\bnivel3\.py\b|\bqa\.py[\"']?\s+(?:[^;|\n]*?\s)?nivel[ _-]?3\b")),
)
RE_PIDE_CIERRE = re.compile(
    r"(?i)audit|seguridad|\bqa\b|nivel\s*[23]|cierra|cierre|entrega|publica|sube|push|despliega|deploy")


def tipos_auditoria(comando: str) -> list[str]:
    """Tipos de auditoria / QA n2-n3 que el comando EJECUTA (leer o buscar el script no cuenta)."""
    if not comando:
        return []
    out: list[str] = []
    for trozo in re.split(r";|&&|\n|\|", comando):
        if _RE_SOLO_LEE.match(trozo) or not _RE_EJECUTA.search(trozo):
            continue
        for tipo, rx in _RE_TIPOS:
            if rx.search(trozo) and tipo not in out:
                out.append(tipo)
    return out


def pide_cierre(pedido: str) -> bool:
    """El mensaje del usuario pide auditar, pasar el QA, cerrar o publicar: ahi las auditorias estan permitidas."""
    return bool(RE_PIDE_CIERRE.search(str(pedido or "")))
