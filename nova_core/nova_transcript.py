"""17/12 (Claude): lector unico de transcripts de Antigravity, en sus dos formatos.

- JSONL (lo que recibe el hook, `transcriptPath`): una linea por paso, {"type": "USER_INPUT"|"PLANNER_RESPONSE"|"GENERIC", ...}.
  OJO (17/12 tarde): el hook recibe un TROZO `.../logs/chunks/transcript/NNNNNNNN.jsonl`. Los trozos son cortes de ~100 KB del
  mismo JSONL, **a mitad de linea**: un trozo suelto pierde el USER_INPUT (parece subagente) y tiene lineas cortadas. Por eso
  `eventos()` concatena SIEMPRE todos los trozos hermanos (en bytes) antes de partir en lineas.
- SQLite (actual, `conversations/*.db`): tabla `steps(idx, step_type, step_payload)` con protobuf. step_type 14 = mensaje
  del usuario, 132 = respuesta del planificador (llamadas a herramientas y, en el mismo paso, la salida de run_command).

`eventos(ruta)` devuelve siempre dicts con la forma del JSONL, asi nova_escalera y nova_atascos no distinguen el formato.
Solo lectura (mode=ro). Si el archivo existe pero no se puede leer lanza TranscriptIlegible (el llamador lo apunta).
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

TIPO_USUARIO = 14
TIPO_PLANNER = 132
RE_SALIDA = re.compile(r"^(?:Duration[^\n]*\n)?Command exited with code -?\d+")


class TranscriptIlegible(Exception):
    pass


RX_TROZO = re.compile(r"^\d{8}\.jsonl$")


def trozos(ruta) -> list[Path]:
    """Si `ruta` es un trozo `chunks/<nombre>/NNNNNNNN.jsonl`, todos sus hermanos en orden; si no, []."""
    p = Path(str(ruta))
    if RX_TROZO.match(p.name) and p.parent.parent.name == "chunks":
        return sorted(x for x in p.parent.glob("*.jsonl") if RX_TROZO.match(x.name))
    return []


def formato(ruta) -> str:
    """'db' | 'chunks' | 'jsonl' | 'inexistente'."""
    p = Path(str(ruta))
    if not p.is_file():
        return "inexistente"
    if trozos(p):
        return "chunks"
    if p.suffix.lower() == ".db":
        return "db"
    try:
        with p.open("rb") as f:
            if f.read(15) == b"SQLite format 3":
                return "db"
    except OSError:
        pass
    return "jsonl"


def _varint(b: bytes, i: int):
    r = s = 0
    while True:
        x = b[i]
        i += 1
        r |= (x & 127) << s
        s += 7
        if x < 128:
            return r, i


def _walk(b: bytes, depth: int = 0, maxd: int = 7, pre: str = "") -> list[tuple]:
    """Campos protobuf aplanados: (ruta, 's'|'v'|'b', valor). ValueError si no es protobuf valido."""
    out: list[tuple] = []
    i = 0
    n = len(b)
    while i < n:
        k, i = _varint(b, i)
        w = k & 7  # tipo de cable
        f = pre + str(k >> 3)  # ruta del campo, p. ej. "20.7.3"
        if (k >> 3) == 0:
            raise ValueError("campo 0")
        if w == 0:
            v, i = _varint(b, i)
            out.append((f, "v", v))
        elif w == 2:
            ln, i = _varint(b, i)
            sub = b[i:i + ln]
            i += ln
            if len(sub) != ln:
                raise ValueError("corto")
            if not sub:
                continue
            # primero se intenta como mensaje anidado (parseo exacto): un mensaje cuyos bytes son todos imprimibles
            # (p. ej. {1: "texto"}) tambien se decodifica como texto, y el texto plano casi nunca parsea entero
            if depth < maxd:
                try:
                    hijos = _walk(sub, depth + 1, maxd, f + ".")
                    if hijos:
                        out.extend(hijos)
                        continue
                except (ValueError, IndexError):
                    pass
            try:
                t = sub.decode("utf-8")
                if all(c.isprintable() or c in "\n\r\t" for c in t):
                    out.append((f, "s", t))
                    continue
            except UnicodeDecodeError:
                pass
            out.append((f, "b", len(sub)))
        elif w == 1:
            i += 8
        elif w == 5:
            i += 4
        else:
            raise ValueError("tipo")
    if i != n:
        raise ValueError("resto")
    return out


def _llamadas(campos: list[tuple]) -> list[dict]:
    """Ternas consecutivas de cadenas: 'call_...' + nombre + JSON de args."""
    res = []
    cad = [v for _, k, v in campos if k == "s"]
    for j, v in enumerate(cad):
        if v.startswith("call_") and j + 2 < len(cad) and cad[j + 2][:1] == "{":
            try:
                args = json.loads(cad[j + 2])
            except ValueError:
                args = cad[j + 2]
            res.append({"name": cad[j + 1], "args": args})
    return res


def _salidas(campos: list[tuple]) -> list[str]:
    return [v for _, k, v in campos if k == "s" and RE_SALIDA.match(v)]


def _abrir(ruta: str):
    uri = Path(ruta).resolve().as_uri()
    for modo in ("?mode=ro", "?mode=ro&immutable=1"):
        try:
            c = sqlite3.connect(uri + modo, uri=True, timeout=2)
            c.execute("select count(*) from steps").fetchone()
            return c
        except sqlite3.Error:
            continue
    raise TranscriptIlegible("no se pudo abrir en solo lectura")


def _eventos_db(ruta: str):
    try:
        con = _abrir(ruta)
        filas = con.execute("select idx, step_type, step_payload from steps where step_type in (?, ?) order by idx",
                            (TIPO_USUARIO, TIPO_PLANNER)).fetchall()
        con.close()
    except sqlite3.Error as ex:
        raise TranscriptIlegible(f"sqlite: {ex}") from ex
    for idx, tipo, payload in filas:
        try:
            campos = _walk(bytes(payload or b""))
        except (ValueError, IndexError):
            continue  # un paso raro no tumba la lectura; si TODOS fallan el llamador lo ve por la cuenta de eventos
        if tipo == TIPO_USUARIO:
            textos = [v for _, k, v in campos if k == "s" and len(v) > 3 and not re.fullmatch(r"[0-9a-f-]{20,}", v)]
            yield {"type": "USER_INPUT", "step_index": idx, "content": max(textos, key=len) if textos else ""}
        else:
            llam = _llamadas(campos)
            texto = next((v for p, k, v in campos if k == "s" and p == "20.3"), "")
            if not texto and not llam:  # respuesta sin herramientas: el texto mas largo que no sea un id ni una ruta
                cand = [v for _, k, v in campos if k == "s" and len(v) > 40 and not v.startswith(("file:", "AVISO", "type."))]
                texto = max(cand, key=len) if cand else ""
            if llam or texto:
                yield {"type": "PLANNER_RESPONSE", "step_index": idx, "tool_calls": llam, "content": texto}
            # como en el JSONL: un GENERIC por llamada, en orden. Solo run_command trae su salida en el paso.
            salidas = _salidas(campos)
            for tc in llam:
                s = salidas.pop(0) if tc["name"] == "run_command" and salidas else ""
                yield {"type": "GENERIC", "step_index": idx, "content": s}


def _eventos_jsonl(ruta: str):
    try:
        partes = trozos(ruta) or [Path(ruta)]
        datos = b"".join(p.read_bytes() for p in partes)  # los trozos cortan a mitad de linea: se unen en bytes
    except OSError as ex:
        raise TranscriptIlegible(str(ex)) from ex
    for n, linea in enumerate(datos.decode("utf-8", errors="replace").split("\n"), 1):
        if not linea.strip():
            continue
        try:
            o = json.loads(linea)
        except ValueError:
            continue
        if isinstance(o, dict):
            o.setdefault("step_index", n)
            yield o


def eventos(ruta):
    """Iterador de eventos (forma JSONL) del transcript, sea .db o JSONL. Lanza TranscriptIlegible si no se puede leer."""
    fmt = formato(ruta)
    if fmt == "inexistente":
        raise TranscriptIlegible("no existe")
    return _eventos_db(str(ruta)) if fmt == "db" else _eventos_jsonl(str(ruta))


def ultimo_step(ruta) -> int:
    """Indice del ultimo paso del transcript (db: max(idx); jsonl: numero de lineas). -1 si vacio o ilegible."""
    try:
        if formato(ruta) == "db":
            con = _abrir(str(ruta))
            r = con.execute("select max(idx) from steps").fetchone()[0]
            con.close()
            return -1 if r is None else int(r)
        return max((int(o.get("step_index", 0)) for o in eventos(ruta)), default=-1)
    except (OSError, sqlite3.Error, TranscriptIlegible):
        return -1


def eventos_desde(ruta, desde: int):
    """Eventos cuyo step_index >= desde (para lecturas incrementales de los avisos)."""
    for o in eventos(ruta):
        if int(o.get("step_index", 0)) >= desde:
            yield o


def hay_usuario(ruta) -> bool:
    return any(o.get("type") == "USER_INPUT" for o in eventos(ruta))
