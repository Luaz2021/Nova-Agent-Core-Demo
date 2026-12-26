"""22/12 (Claude, OK del usuario): ALCANCE de la TAREA ("solo X, no toques lo demas"). NO es nova_alcance.py (pentest).

En un proyecto que ya existe, si el usuario pide algo concreto, Nova declara al empezar que funcionalidad y que archivos toca:
  nova_alcance_tarea.py fija <raiz> --funcion "..." [--rama r] --permitir a.py,carpeta/
  nova_alcance_tarea.py amplia <raiz> --permitir b.py      (solo con la confirmacion del usuario)
  nova_alcance_tarea.py ver [<raiz>]
Quien ESCRIBE el estado es el hook (PreToolUse, que sabe la conversacion); este script solo lo enseña.
Estado: .nova_alcance_tarea.json (NOVA_ALCANCE_TAREA_PATH en pruebas).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import unicodedata
from pathlib import Path

import nova_sistema

import nova_reales

AQUI = Path(__file__).resolve().parent

_FUERTE = re.compile(
    r"\bno\s+(?:me\s+)?toques?\s+(?:nada\s+mas|(?:lo|los|las)\s+demas|otra\s+cosa)\b|\bsin\s+tocar\s+(?:nada\s+mas|lo\s+demas)\b"
    r"|\b(?:solo|solamente|unicamente)\s+(?:quiero\s+que\s+)?(?:me\s+)?(?:arregl|cambi|toc|modific|corri|ajust|quit|pon|anad|haz|hagas)\w*"
    r"|\b(?:arregl|cambi|corri|ajust|modific|quit|pon|anad)\w*\s+(?:solo|solamente|unicamente)\b"
    r"|\b(?:solo|solamente|unicamente)\s+(?:el|la|los|las|en|ese|esa|este|esta)\b")
_CONCRETO = re.compile(
    r"\b(?:arregla(?:me)?|cambia(?:me)?|corrige(?:me)?|ajusta(?:me)?|quita(?:le)?|pon(?:le)?|anade(?:le)?|modifica|actualiza)"
    r"\s+(?:el|la|los|las|ese|esa|este|esta|un|una)\s+\w{3,}")
_AMPLIO = re.compile(r"\b(?:todo|toda|entero|entera|completo|completa|rehaz\w*|redisen\w*|refactoriz\w*|construye\w*|proyecto nuevo)\b")
_LIBERA = re.compile(r"\b(?:toca\s+lo\s+que\s+(?:haga\s+falta|quieras|necesites)|sin\s+alcance|puedes\s+tocar\s+todo|quita\s+el\s+alcance)\b")
_DEBIL = re.compile(r"\b(?:solo|solamente|unicamente|nada mas)\b")
_AMPLIAR = re.compile(r"^\W*(?:si|vale|ok|okey|dale|adelante|claro|amplia\w*)\b|\b(?:amplia\w*|puedes\s+tocar|toca\s+tambien|tambien\s+toca)\b")
_CMD = re.compile(r"(?i)^\s*&?\s*(?:\$env:NOVA_PYTHON|\"[^\"]*python[\w.]*(?:\.exe)?\"|python[\w.]*|py)\s+"
                  r"(\"[^\"]*nova_alcance_tarea\.py\"|'[^']*nova_alcance_tarea\.py'|\S*nova_alcance_tarea\.py)\s+(fija|amplia|ver)\b((?:(?!\$\()[^;|&`\n>])*)$")
_ESCRIBE_REL = re.compile(
    r"(?i)\b(?:set-content|add-content|out-file|new-item)\s+(?:-(?:path|literalpath|filepath)\s+)?(\"[^\"]+\"|'[^']+'|[^\s;|\-\"'][^\s;|]*)"
    r"|(?<![=<\-])>{1,2}\s*(\"[^\"]+\"|'[^']+'|[^\s;|&>]+)")
_RUTA = nova_sistema.RE_RUTA


def archivo() -> Path:
    return Path(os.environ.get("NOVA_ALCANCE_TAREA_PATH") or (AQUI / ".nova_alcance_tarea.json"))


def _leer() -> dict:
    try:
        d = json.loads(archivo().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _guardar(d: dict) -> None:
    try:
        archivo().write_text(json.dumps(dict(list(d.items())[-200:]), ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def activo() -> bool:
    return nova_reales.conf("alcance_tarea") is not False


def _sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def clasificar(msg: str) -> str:
    """'concreto' | 'libera' | 'dudoso' | ''."""
    t = _sin_tildes(msg)[:1500]
    if _LIBERA.search(t):
        return "libera"
    frases = [f for f in re.split(r"(?<=[.!?\n])", t) if f.strip()]
    for f in frases:
        g = re.sub(r"\bno\s+solo\b", " ", f)
        if _FUERTE.search(g) or ("?" not in g and re.search(r"(?:,|\by)\s*nada\s+mas\b", g)):
            return "concreto"
    if _AMPLIO.search(t):
        return ""
    if _CONCRETO.search(t):
        return "concreto"
    return "dudoso" if _DEBIL.search(re.sub(r"\bno\s+solo\b", " ", t)) else ""


def turno(conv: str, msg: str, existentes: list) -> str:
    """Mensaje nuevo del usuario. existentes = raices de la carpeta del chat en modo de proyecto que ya existe."""
    if not conv or not msg or not activo():
        return ""
    d = _leer()
    c = d.get(conv) or {}
    t = _sin_tildes(msg)
    if c.get("pide_ampliar") and _AMPLIAR.search(t) and not re.match(r"^\W*no\b", t):
        c.update(ampliar_ok=True, pide_ampliar="")
        d[conv] = c
        _guardar(d)
        return "[ALCANCE] el usuario confirma ampliar: repite el comando amplia."
    c.pop("ampliar_ok", None)
    c.pop("pide_ampliar", None)
    if c.get("raices") and re.search(r"\b(?:amplia\w*|puedes\s+tocar|toca\s+tambien|tambien\s+toca)\b", t) \
            and not re.search(r"\b(?:no|ni)\b", t):
        c["ampliar_ok"] = True
        d[conv] = c
        _guardar(d)
        return ""
    tipo = clasificar(msg)
    linea = ""
    if tipo == "libera":
        c.update(activo=False, raices={})
    elif tipo == "concreto":
        c.update(activo=True, frase=msg[:200], raices={}, t=time.time())
        if existentes:
            linea = ("[ALCANCE] el usuario pide algo concreto: antes de editar declara con run_command: & $env:NOVA_PYTHON "
                     f"\"{AQUI / 'nova_alcance_tarea.py'}\" fija \"{existentes[0]}\" --funcion \"...\" --permitir archivo,carpeta/ "
                     "(nada fuera de eso).")
    elif tipo == "dudoso" and existentes and not c.get("avisado"):
        c["avisado"] = True
        linea = "[ALCANCE] Si el usuario quiere solo una parte, no toques nada más y dile qué archivos vas a cambiar."
    if c:
        d[conv] = c
        _guardar(d)
    return linea


def es_comando(comando: str) -> bool:
    return bool(comando and _CMD.match(comando))


def sin_textos(comando: str) -> str:
    """El comando sin el texto libre de --funcion/--rama (para que "color del boton" no parezca un borrado)."""
    return re.sub(r"(--(?:funcion|rama)\s+)(\"[^\"$]*\"|'[^']*'|[^\s\"'$]+)", r"\1x", comando)


def _norm_rel(raiz: str, v: str) -> str:
    v = v.strip().strip("\"'").replace("\\", "/")
    if re.match(r"^(?:[A-Za-z]:)?/", v):
        try:
            v = os.path.relpath(v, raiz).replace("\\", "/")
        except ValueError:
            return ""
    d = v.endswith("/")
    v = os.path.normpath(v).replace("\\", "/").lower() if v else ""
    return v + "/" if d and v else v


def comando(conv: str, cmd: str) -> str:
    """PreToolUse del propio comando: registra fija/amplia. Devuelve el motivo de denegacion o ''."""
    m = _CMD.match(cmd or "")
    if not m or not conv or not activo() or m.group(2).lower() == "ver":
        return ""
    toks = [x.strip("\"'") for x in re.findall(r"\"[^\"]*\"|'[^']*'|[^\s]+", m.group(3))]
    raiz, funcion, rama, permitir, i = "", "", "", [], 0
    while i < len(toks):
        a = toks[i].lower()
        if a in ("--funcion", "--rama", "--permitir") and i + 1 < len(toks):
            if a == "--funcion":
                funcion = toks[i + 1]
            elif a == "--rama":
                rama = toks[i + 1]
            else:
                i += 1  # admite "a.py, b.py" y "a.py b.py"
                while i < len(toks) and not toks[i].startswith("--"):
                    permitir += [x.strip("\"' ") for x in toks[i].split(",") if x.strip("\"' ")]
                    i += 1
                continue
            i += 2
        else:
            raiz = raiz or toks[i]
            i += 1
    if not raiz or not permitir:
        return "ALCANCE: faltan la raiz o --permitir archivo,carpeta/."
    rels = [_norm_rel(raiz, x) for x in permitir]
    if any(not x or x in (".", "./") or x.startswith("..") or "*" in x for x in rels) or len(rels) > 25:
        return "ALCANCE demasiado amplio: di los archivos o carpetas concretos (dentro del repo, sin * ni la raiz)."
    d = _leer()
    c = d.get(conv) or {}
    k = nova_reales._ruta_norm(raiz)
    previo = (c.get("raices") or {}).get(k)
    if previo:
        nuevos = [x for x in rels if not _dentro(x, previo["permitir"])]
        if nuevos:
            if not c.get("ampliar_ok"):
                c["pide_ampliar"] = ", ".join(nuevos)
                d[conv] = c
                _guardar(d)
                return (f"ALCANCE: ampliar a {', '.join(nuevos)[:120]} necesita la confirmacion del usuario: preguntale en "
                        "una linea y para.")
            c.pop("ampliar_ok", None)
        rels = previo["permitir"] + nuevos
        funcion, rama = funcion or previo.get("funcion", ""), rama or previo.get("rama", "")
    c.setdefault("raices", {})[k] = {"funcion": funcion, "rama": rama, "permitir": rels}
    d[conv] = c
    _guardar(d)
    return ""


def _dentro(rel: str, permitidos: list) -> bool:
    return any(rel == p.rstrip("/") or rel.startswith(p.rstrip("/") + "/") for p in permitidos)


def _stem(nombre: str) -> str:
    s = Path(nombre).name.lower().split(".")[0]
    return re.sub(r"^test_|_test$|_spec$", "", s)


def _es_test_de_lo_tocado(rel: str, permitidos: list) -> bool:
    n = Path(rel).name.lower()
    es_test = bool(re.search(r"(?:^|/)(?:tests?|__tests__|spec)/", rel) or re.search(r"^test_|[._](?:test|spec)\.|test\.(?:java|kt)$", n))
    if not es_test:
        return False
    s = re.sub(r"test$", "", _stem(rel)) or _stem(rel)
    return any(_stem(p.rstrip("/")) in (s, _stem(rel)) for p in permitidos)


def objetivos(herramienta_escribe: bool, ruta: str, cmd: str, cwd: str) -> list:
    if not cmd:
        return [ruta] if herramienta_escribe and ruta else []
    limpio = re.sub(r"(?i)\d?>&\d|\d?>\s*\$null|\d?>\s*nul\b", " ", cmd)
    if not re.search(r"(?i)\b(?:set-content|add-content|out-file|new-item|copy-item|move-item|rename-item|remove-item|"
                     r"copy|move|cp|mv|sed\s+-i|tee)\b|>", limpio):
        return []
    out = [next(g for g in m.groups() if g) for m in _RUTA.finditer(limpio)]
    for m in _ESCRIBE_REL.finditer(limpio):
        v = next(g for g in m.groups() if g).strip("\"'")
        if cwd and not re.match(r"^[A-Za-z]:|^[$\\/]", v):
            out.append(os.path.join(cwd.strip("\"'"), v))
    return out


def comprobar(conv: str, herramienta_escribe: bool, ruta: str, cmd: str, cwd: str) -> tuple[str, str]:
    """('', '') | ('deny', declara) | ('force_ask', fuera del alcance)."""
    if not conv or not activo() or (cmd and es_comando(cmd)):
        return "", ""
    c = _leer().get(conv) or {}
    if not c.get("activo"):
        return "", ""
    import nova_capas

    for r in objetivos(herramienta_escribe, ruta, cmd, cwd):
        r = str(r).strip().strip("\"'")
        if Path(r).suffix.lower() not in nova_capas.EXT_CODIGO:
            continue
        raiz = nova_reales.raiz_git(r) or nova_reales.carpeta_registrada(r)
        if not raiz or nova_reales.modo_de(str(raiz)) not in nova_reales.MODOS_EXISTENTE:
            continue
        s = (c.get("raices") or {}).get(nova_reales._ruta_norm(raiz))
        rel = _norm_rel(str(raiz), r)
        if not s:
            return "deny", (f"ALCANCE: el usuario pidió algo concreto; declara primero: & $env:NOVA_PYTHON "
                            f"\"{AQUI / 'nova_alcance_tarea.py'}\" fija \"{raiz}\" --funcion \"...\" --permitir archivo,carpeta/")
        if not _dentro(rel, s["permitir"]) and not _es_test_de_lo_tocado(rel, s["permitir"]):
            return "force_ask", (f"ALCANCE: {rel} está fuera de «{s.get('funcion') or c.get('frase', '')[:60]}» "
                                 f"(permitido: {', '.join(s['permitir'])[:120]}). El usuario decide.")
    return "", ""


def _cli(argv: list) -> int:
    if not argv or argv[0] not in ("fija", "amplia", "ver"):
        print(__doc__)
        return 2
    raiz = argv[1] if len(argv) > 1 and not argv[1].startswith("--") else ""
    k = nova_reales._ruta_norm(raiz) if raiz else ""
    hay = False
    for conv, c in _leer().items():
        for r, s in (c.get("raices") or {}).items():
            if not k or r == k:
                hay = True
                print(f"{conv[:8]} {r} | {s.get('funcion', '')} | rama {s.get('rama') or '-'} | {', '.join(s['permitir'])}")
    if not hay:
        print("Sin alcance declarado.")
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
