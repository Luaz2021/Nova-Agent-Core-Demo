"""17/12 (Claude): la ESCALERA y los ATASCOS leen transcripts SQLite (.db, protobuf) ademas de JSONL.

Los .db se generan aqui con el MISMO esquema que Antigravity (tablas steps, trajectory_meta...) y datos inventados.
Ejecutar: python test_escalera_db.py"""
import os as _os
_os.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
BASE = Path(tempfile.mkdtemp(prefix="nova_esc_db_"))

import nova_atascos as na  # noqa: E402
import nova_escalera as ne  # noqa: E402
import nova_transcript as nt  # noqa: E402

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


# ---- codificador protobuf minimo (solo lo que usa el lector)
def vi(n):
    out = bytearray()
    while True:
        b = n & 127
        n >>= 7
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)


def s(campo, texto):
    d = texto.encode("utf-8")
    return vi(campo << 3 | 2) + vi(len(d)) + d


def m(campo, *partes):
    d = b"".join(partes)
    return vi(campo << 3 | 2) + vi(len(d)) + d


def v(campo, n):
    return vi(campo << 3) + vi(n)


ESQUEMA = [
    "CREATE TABLE `trajectory_meta` (`trajectory_id` text,`cascade_id` text,`trajectory_type` integer,`source` integer,PRIMARY KEY (`trajectory_id`))",
    "CREATE TABLE `steps` (`idx` integer,`step_type` integer NOT NULL DEFAULT 0,`status` integer NOT NULL DEFAULT 0,`has_subtrajectory` numeric NOT NULL DEFAULT false,`metadata` blob,`error_details` blob,`permissions` blob,`task_details` blob,`render_info` blob,`step_payload` blob,`step_format` integer NOT NULL DEFAULT 0,PRIMARY KEY (`idx`))",
    "CREATE TABLE `gen_metadata` (`idx` integer,`data` blob,`size` integer NOT NULL DEFAULT 0,PRIMARY KEY (`idx`))",
]


class Db:
    def __init__(self, con_usuario=True, nombre=None):
        self.ruta = BASE / (nombre or f"c{len(list(BASE.iterdir()))}.db")
        self.con = sqlite3.connect(self.ruta)
        for q in ESQUEMA:
            self.con.execute(q)
        self.idx = 0
        if con_usuario:
            self._paso(14, m(19, s(2, "arregla el modulo de prueba")))

    def _paso(self, tipo, payload):
        self.con.execute("insert into steps(idx, step_type, step_payload) values (?,?,?)", (self.idx, tipo, payload))
        self.con.commit()
        self.idx += 1

    def llamada(self, nombre, args, salida=None):
        cuerpo = m(5, m(4, s(1, f"call_{self.idx}"), s(2, nombre), s(3, json.dumps(args))))
        if salida is not None:
            cuerpo += m(140, m(2, s(1, salida)))
        self._paso(132, v(1, 132) + cuerpo)

    def cierra(self):
        self.con.close()
        return self.ruta


def sal(codigo):
    return f"Duration: 1s\nCommand exited with code {codigo}.\n\nCommand output:\nx"


PY = "C:\\proy\\mod.py" if os.name == "nt" else "/proy/mod.py"
CMD = {"CommandLine": "python -m pytest tests"}

# ---- 1. formato y lector
d = Db()
d.llamada("write_to_file", {"TargetFile": PY})
d.llamada("run_command", CMD, sal(1))
d.llamada("write_to_file", {"TargetFile": PY})
d.llamada("run_command", CMD, sal(1))
d.llamada("write_to_file", {"TargetFile": PY})
d.llamada("run_command", CMD, sal(0))
r = d.cierra()
check("formato .db reconocido por contenido y extension", nt.formato(r) == "db")
ev = list(nt.eventos(r))
check("lee USER_INPUT, PLANNER_RESPONSE y GENERIC", {e["type"] for e in ev} == {"USER_INPUT", "PLANNER_RESPONSE", "GENERIC"}, str({e["type"] for e in ev}))
check("hay_usuario", nt.hay_usuario(r))
check("el lector no deja escrito nada en el .db (solo lectura)", not list(BASE.glob("*.db-journal")))
piezas = ne.analizar(r, conv="cx")
check("escalera .db: 1 pieza cerrada con 2 fallos", len(piezas) == 1 and piezas[0]["cerrada"] and piezas[0]["fallidas"] == 2,
      str([(p["cerrada"], p["fallidas"]) for p in piezas]))

# ---- 2. mismo caso en JSONL: mismo resultado
j = BASE / "j.jsonl"
filas = [{"type": "USER_INPUT", "content": "hola"}]
for cod in (1, 1, 0):
    filas.append({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": PY}}]})
    filas.append({"type": "GENERIC", "content": ""})
    filas.append({"type": "PLANNER_RESPONSE", "tool_calls": [{"name": "run_command", "args": CMD}]})
    filas.append({"type": "GENERIC", "content": sal(cod)})
j.write_text("\n".join(json.dumps(f) for f in filas), encoding="utf-8")
pj = ne.analizar(j, conv="cx")
check("escalera JSONL: igual resultado que el .db", len(pj) == 1 and pj[0]["fallidas"] == 2 and pj[0]["cerrada"], str(pj))
check("formato jsonl", nt.formato(j) == "jsonl")

# ---- 3. sin usuario (subagente) y .db corrupto
sub = Db(con_usuario=False)
sub.llamada("run_command", CMD, sal(0))
rs = sub.cierra()
check("db sin mensajes del usuario: hay_usuario False", not nt.hay_usuario(rs))
malo = BASE / "malo.db"
malo.write_bytes(b"esto no es sqlite")
try:
    list(nt.eventos(malo))
    check("transcript ilegible lanza TranscriptIlegible", False)
except nt.TranscriptIlegible:
    check("transcript ilegible lanza TranscriptIlegible", True)

# ---- 4. aviso(): registra pieza, registra transcript_info y sin_parsear
EV: list[dict] = []
estado: dict = {}
ne.aviso({"transcriptPath": str(r), "conversationId": "convdb-0001"}, estado, EV.append)
check("aviso registra escalera_pieza desde un .db", any(e.get("decision") == "escalera_pieza" for e in EV), str(EV))
check("aviso registra transcript_info con la extension (no el contenido)",
      any(e.get("decision") == "transcript_info" and e.get("tp_ext") == ".db" for e in EV))
EV.clear()
ne.aviso({"transcriptPath": str(malo), "conversationId": "convdb-0002"}, {}, EV.append)
check("transcript existente e ilegible -> evento escalera_sin_parsear",
      any(e.get("decision") == "escalera_sin_parsear" for e in EV), str(EV))

# ---- 5. resumen: externo aparte y usos gratis como peldano 1
reg = BASE / "reg.jsonl"
reg.write_text("\n".join(json.dumps(x) for x in [
    {"t": "2999-01-01 00:00:00", "decision": "escalera_pieza", "peldano": "ventana", "vueltas": 2, "a_la_primera": False, "externo": False},
    {"t": "2999-01-01 00:00:00", "decision": "escalera_pieza", "peldano": "pro", "vueltas": 1, "a_la_primera": True, "externo": True},
    {"t": "2999-01-01 00:00:00", "evento": "PreInvocation", "externo": True, "conv": "abc"},
    {"t": "2999-01-01 00:00:00", "evento": "FreeSubagent", "decision": "escalera_uso_gratis", "peldano": "openrouter",
     "proveedor": "openrouter", "modelo": "modelo-a:free"},
    {"t": "2999-01-01 00:00:00", "decision": "escalera_sin_parsear"},
]), encoding="utf-8")
txt = ne.resumen(reg)
check("resumen: la pieza externa no entra en la tabla de Nova", "pro " not in txt.split("agy externo")[0] and "ventana" in txt, txt)
check("resumen: lineas de externo, uso gratis y sin parsear",
      "agy externo" in txt and "modelo-a:free" in txt and "no se pudieron leer" in txt, txt)
check("resumen: openrouter sale como peldano con 1 uso", any(l.startswith("openrouter") and l.rstrip().endswith("1") for l in txt.splitlines()), txt)

# ---- 6. reconstruir (rellena historico) es idempotente
carp = BASE / "convs"
carp.mkdir()
(carp / "uno.db").write_bytes(r.read_bytes())
reg2 = BASE / "reg2.jsonl"
c1 = ne.reconstruir(reg2, carpetas=[carp])
c2 = ne.reconstruir(reg2, carpetas=[carp])
check("reconstruir apunta la pieza una vez", c1[1] == 1 and c2[1] == 0, f"{c1} {c2}")
check("resumen sobre lo reconstruido devuelve piezas", "ventana" in ne.resumen(reg2) or "flash" in ne.resumen(reg2), ne.resumen(reg2))

# ---- 7. atascos: leer_nuevo con .db
d2 = Db()
d2.llamada("run_command", {"CommandLine": "echo uno"}, sal(0))
d2.llamada("view_file", {"AbsolutePath": "C:\\proy\\leeme.txt"})
d2.llamada("run_command", {"CommandLine": "echo dos"}, sal(3))
r2 = d2.cierra()
c = {"cola": [], "offset": None}
evs = na.leer_nuevo(str(r2), c)
check("atascos .db: un evento por llamada, salida bien emparejada",
      [e["herramienta"] for e in evs] == ["run_command", "view_file", "run_command"] and "code 3" in evs[2]["salida"]
      and "code 0" in evs[0]["salida"] and evs[1]["salida"] == "", str(evs))
check("atascos .db: offset avanza y la segunda lectura no repite", na.leer_nuevo(str(r2), c) == [] and c["offset"] == 4, str(c.get("offset")))

# ---- 8. JSONL REAL: el hook recibe un TROZO (chunks/transcript/NNNNNNNN.jsonl, cortes de bytes a mitad de linea)
TROZ = BASE / "brain" / "c1" / ".system_generated" / "logs" / "chunks" / "transcript"
TROZ.mkdir(parents=True)
filas = [{"type": "USER_INPUT", "step_index": 0, "content": "hola"}]
for cod in (1, 1, 0):  # los argumentos reales son TEXTO JSON ('"valor"')
    filas.append({"type": "PLANNER_RESPONSE", "step_index": len(filas),
                  "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": json.dumps(PY)}}]})
    filas.append({"type": "GENERIC", "step_index": len(filas), "content": ""})
    filas.append({"type": "PLANNER_RESPONSE", "step_index": len(filas),
                  "tool_calls": [{"name": "run_command", "args": {"CommandLine": json.dumps(CMD["CommandLine"])}}]})
    filas.append({"type": "GENERIC", "step_index": len(filas), "content": sal(cod)})
bruto = ("\n".join(json.dumps(f) for f in filas) + "\n").encode("utf-8")
corte = [0, len(bruto) // 3 + 7, 2 * len(bruto) // 3 + 3, len(bruto)]  # cortes que parten lineas
for i in range(3):
    (TROZ / f"{i:08d}.jsonl").write_bytes(bruto[corte[i]:corte[i + 1]])
ultimo = TROZ / "00000002.jsonl"
check("formato 'chunks' para un trozo", nt.formato(ultimo) == "chunks")
check("el ULTIMO trozo, que no tiene USER_INPUT por si solo, se lee entero (hay_usuario)", nt.hay_usuario(ultimo))
check("trozos con lineas cortadas: 13 eventos completos", len(list(nt.eventos(ultimo))) == len(filas), str(len(list(nt.eventos(ultimo)))))
pz = ne.analizar(ultimo, conv="cz")
check("escalera con trozos y args en texto JSON: 1 pieza, 2 fallos, cerrada", len(pz) == 1 and pz[0]["fallidas"] == 2 and pz[0]["cerrada"], str(pz))
EV.clear()
ne.aviso({"transcriptPath": str(ultimo), "conversationId": "convchunk-1"}, {}, EV.append)
check("aviso desde un trozo intermedio registra la pieza", any(e.get("decision") == "escalera_pieza" for e in EV), str(EV))
cc = {"cola": [], "offset": None}
check("atascos: leer_nuevo sobre trozos va por step_index", len(na.leer_nuevo(str(TROZ / "00000000.jsonl"), cc)) > 0 and cc["offset"] == len(filas))

# ---- 9. subagentes con argumentos en texto JSON
for args, esperado in (({"TypeName": '"pro"', "Model": '"pro"'}, "pro"), ({"TypeName": '"research"', "Model": '"flash"'}, "flash"),
                       ({"TypeName": '"image-generator"'}, "")):
    check(f"peldano de invoke_subagent {args}", ne._peldano_de_llamada("invoke_subagent", args) == esperado)

print(f"{ok}/{total}")
sys.exit(0 if ok == total else 1)
