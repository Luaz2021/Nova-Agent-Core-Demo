"""22/12 (Claude, OK del usuario): proyectos PEDIDOS en una conversacion (caso real: chat abierto en otra carpeta).

- La carpeta <...>/MIS_PROYECTOS/<nombre> que el usuario NOMBRA (o confirma) cuenta como zona de trabajo de esa conversacion.
  Solo esa carpeta; una que solo haya decidido Nova, no. Borrar, claves, zona blindada, pago, publicar y pentest no cambian.
- Carpeta NUEVA ahi: se pregunta UNA vez modo y tamaño; hasta que el usuario conteste no se monta nada. Con su respuesta se
  registra en proyectos_reales.json (con o sin git).
Solo libreria estandar. Estado en .nova_proyectos_conv.json (NOVA_CONVPROY_PATH en pruebas).
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from pathlib import Path

import nova_sistema

import nova_reales

AQUI = Path(__file__).resolve().parent
RE_CREA = re.compile(r"(?i)(?:^|[;&|\n{(])\s*(?:new-item|mkdir|md|set-content|add-content|out-file|copy-item|git\s+(?:init|clone))\b"
                     r"|\|\s*(?:set-content|out-file)\b|(?<![=\-])>")
RE_RUIDO = re.compile(r"(?i)\d?>&\d|\d?>\s*\$null|\d?>\s*nul\b")
RE_RUTA = nova_sistema.RE_RUTA
RE_ACEPTA = re.compile(r"^\W*(?:si|vale|ok|okey|dale|adelante|perfecto|claro|correcto)\b")
RE_ORDEN = re.compile(r"\b(?:construye\w*|montalo|hazlo|adelante|ponte con (?:ello|el))\b")


def archivo() -> Path:
    return Path(os.environ.get("NOVA_CONVPROY_PATH") or (AQUI / ".nova_proyectos_conv.json"))


def _leer() -> dict:
    try:
        d = json.loads(archivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    d.setdefault("convs", {})
    d.setdefault("pendientes", {})
    return d


def _guardar(d: dict) -> None:
    d["convs"] = dict(list(d["convs"].items())[-200:])
    d["pendientes"] = dict(list(d["pendientes"].items())[-100:])
    try:
        archivo().write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _conv(d: dict, conv: str) -> dict:
    c = d["convs"].setdefault(conv, {})
    c.setdefault("dicho", [])
    c.setdefault("zonas", [])
    return c


def norm(t: str) -> str:
    t = "".join(x for x in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(x) != "Mn")
    return re.sub(r"[ \t_\-]+", " ", t)


def clave(p) -> str:
    return norm(os.path.normpath(str(p))).rstrip("\\/")


def padre_de(transcript: str) -> str:
    """Conversacion del padre de un subagente (sender=<uuid> de su primer encargo), o ''."""
    try:
        with open(transcript, encoding="utf-8", errors="replace") as f:
            cabeza = f.read(60_000)
        if '"USER_INPUT"' in cabeza:
            return ""
        m = re.search(r"\[Message\][^\n]{0,80}?sender=([0-9a-f]{8}-[0-9a-f-]{27})", cabeza)
        return m.group(1) if m else ""
    except (OSError, TypeError):
        return ""


def mencion(nombre: str, dicho: list) -> bool | None:
    """Ultima mencion de la carpeta en los mensajes del usuario: True pedida, False negada ("no toques X"), None sin mencion."""
    t = norm(nombre).split()
    while t and t[0] in ("proyecto", "poryecto"):
        t = t[1:]
    if not t:
        return None
    if len(t) >= 2:
        rx = r"\b" + r"\s+".join(map(re.escape, t)) + r"\b"
    elif len(t[0]) >= 4:
        rx = r"\b(?:proyecto|carpeta|web|app|repo)\s+(?:de\s+)?" + re.escape(t[0]) + r"\b"
    else:
        return None
    res = None
    for msg in dicho:
        n = norm(msg)
        for m in re.finditer(rx, n):
            clausula = re.split(r"[.,;!?\n]", n[:m.start()])[-1][-30:]
            res = not re.search(r"\b(?:no|ni|sin|tampoco)\b", clausula)
    return res


def nombrado(nombre: str, dicho: list) -> bool:
    return mencion(nombre, dicho) is True


def confirmadas(conv: str, rutas: list, transcript: str = "") -> list:
    """Carpetas de proyecto (de entre las tocadas por 'rutas') que el usuario ha pedido o confirmado en esta conversacion."""
    if nova_reales.conf("zona_proyecto_pedido") is False:
        return []
    hijos = [h for h in (nova_reales.hijo_zona(r) for r in rutas) if h]
    if not hijos:
        return []
    d = _leer()
    conv = padre_de(transcript) or conv
    c = d["convs"].get(conv)
    if not c:
        return []
    out, zonas = [], list(c.get("zonas", []))
    for h in hijos:
        k, m = clave(h), mencion(h.name, c.get("dicho", []))
        if m is False:  # lo ultimo que dijo el usuario de esa carpeta es que no se toque: manda sobre lo confirmado antes
            zonas = [z for z in zonas if z != k]
            continue
        if m and k not in zonas:
            zonas.append(k)  # 22/12: se recuerda; "dicho" solo guarda 20 mensajes y en charlas largas se olvidaba
        if k in zonas:
            out.append(str(h))
    if zonas != c.get("zonas", []):
        c["zonas"] = zonas
        _guardar(d)
    return out


def _nueva(h: Path) -> bool:
    if nova_reales.es_real(str(h)) or nova_reales.modo_de(str(h)):
        return False
    try:
        return not h.exists() or not any(h.iterdir())
    except OSError:
        return False


def _tam_propuesto(dicho: list) -> str:
    n = norm(" ".join(dicho))
    return "M" if re.search(r"\b(?:panel|app|aplicacion|login|tienda|base de datos|api|usuarios|backend)\b", n) else "S"


def _modo_y_tam(msg: str) -> tuple[str, str]:
    import nova_capas

    n = norm(msg)
    tam = str(nova_capas.afirma_tamano(msg) or "").upper()
    if not tam:
        m = re.search(r"\btamano\s*([sml])\b", n) or (len(n) < 30 and re.match(r"^\W*(?:(?:si|vale|ok)\W+)?([sml])\b", n))
        tam = m.group(1).upper() if m else ""
    return nova_capas.afirma_modo(msg) or "", tam


def _registrar(h: Path, modo: str, tam: str) -> str:
    ok, _txt = nova_reales.registrar_carpeta(h, modo=modo, tamano=tam)
    if not ok:
        return ""
    if modo == "nuevo" and tam:
        try:
            import nova_capas

            h.mkdir(parents=True, exist_ok=True)
            nova_capas.fijar_tamano(h, tam)
        except Exception:
            pass
    return f"[PROYECTO NUEVO] {h.name} registrado (lo ha confirmado el usuario): {modo}, tamaño {tam}. Capas en orden según el tamaño."


def turno(conv: str, msg: str) -> tuple[str, bool]:
    """Mensaje nuevo del usuario (nunca de un padre a su subagente). (linea, consumido) - consumido = contestaba a la pregunta."""
    if not conv or not msg:
        return "", False
    d = _leer()
    c = _conv(d, conv)
    c["dicho"] = (c["dicho"] + [msg[:600]])[-20:]
    lineas, consumido = [], False
    n = norm(msg)
    for k, p in list(d["pendientes"].items()):
        if p.get("estado") != "preguntado" or p.get("conv") not in ("", conv):
            continue
        modo, tam = _modo_y_tam(msg)
        acepta = (len(n) < 40 and RE_ACEPTA.search(n)) or RE_ORDEN.search(n)
        if modo or tam or acepta:
            linea = _registrar(Path(p["ruta"]), modo or "nuevo", tam or p.get("tam", "S"))
            consumido = True
            del d["pendientes"][k]
            if k not in c["zonas"]:
                c["zonas"].append(k)
            if linea:
                lineas.append(linea)
        elif re.match(r"^\W*no\b", n):
            p["estado"] = "descartado"
            consumido = True
    if consumido:
        c["consumido"] = msg[:600]
    _guardar(d)
    return "\n".join(lineas), consumido


def fue_respuesta(conv: str, msg: str) -> bool:
    """True si ese mensaje contestaba a la pregunta del proyecto nuevo (su tamaño/modo NO es para el repo del chat)."""
    return bool(msg) and (_leer()["convs"].get(conv) or {}).get("consumido") == msg[:600]


def pregunta_nuevo(conv: str, herramienta: str, ruta: str, comando: str, es_escritura: bool, subagente: bool = False) -> str:
    """Motivo de denegacion si se va a montar algo en una carpeta de proyecto nueva sin confirmar; '' si no."""
    if not conv or nova_reales.conf("proyecto_nuevo_pregunta") is False:
        return ""
    if comando:
        if not RE_CREA.search(RE_RUIDO.sub(" ", comando)):
            return ""
        rutas = [next(g for g in m.groups() if g) for m in RE_RUTA.finditer(comando)]
    else:
        rutas = [ruta] if es_escritura and ruta else []
    for h in (nova_reales.hijo_zona(r) for r in rutas):
        if not h:
            continue
        d = _leer()
        k = clave(h)
        p = d["pendientes"].get(k)
        if p and p.get("estado") == "descartado":
            continue
        if p:
            if nova_reales.es_real(str(h)):
                continue
        elif not _nueva(h):
            continue
        c = _conv(d, conv)
        modo_d, tam_d = "", ""
        for m in c["dicho"]:
            a, b = _modo_y_tam(m)
            modo_d, tam_d = a or modo_d, b or tam_d
        if not p and modo_d == "nuevo" and tam_d and nombrado(h.name, c["dicho"]):
            _registrar(h, modo_d, tam_d)
            c["zonas"].append(k)
            _guardar(d)
            continue
        tam = tam_d or _tam_propuesto(c["dicho"])
        d["pendientes"][k] = {"ruta": str(h), "conv": "" if subagente else conv, "estado": "preguntado", "tam": tam,
                              "t": time.time(), "veces": (p or {}).get("veces", 0) + 1}
        _guardar(d)
        if p:
            return f"PROYECTO NUEVO {h.name}: sin respuesta del usuario todavía; no montes nada ahí."
        return (f"PROYECTO NUEVO {h.name}: antes de montar nada, pregunta al usuario en una línea «¿{h.name}: proyecto nuevo, "
                f"tamaño {tam}? (S/M/L u otro modo)» y espera su respuesta.")
    return ""
