"""14/12 (Claude, OK del usuario): pruebas de los ajustes (a) y (b) del hook (nova_hook.py).
(a) .env.example / .env.sample / .env.template se pueden escribir SOLO con valores vacios o de ejemplo; los .env reales no.
(b) FRENO DE REESCRITURA y MODO ARREGLO comparten la exencion (pedido de reescribir o archivo creado en esta conversacion).
Todo en proceso con CONFIG/ESTADO/REGISTRO temporales: no toca el estado ni la telemetria reales.
Las claves falsas van troceadas para que el propio guard no bloquee este archivo.
Ejecutar: python test_hook_ajustes_prueba1.py   (codigo 0 si todo OK)"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"

import contextlib
import importlib.util
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_aj1_"))
WS = [str(BASE)]
total = ok = 0


def verifica(nombre, ok_, detalle=""):
    global total, ok
    total += 1
    ok += bool(ok_)
    print(("OK " if ok_ else "MAL"), nombre, "" if ok_ else f"| {detalle[:250]}")


spec = importlib.util.spec_from_file_location("nova_hook_aj1", str(AQUI / "nova_hook.py"))
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "otro" / "telemetria.jsonl"
H.CONFIG = BASE / "config.json"
H.CONFIG.write_text(json.dumps({"modo": "bloqueo"}), encoding="utf-8")

# ---------- (b) exencion comun de los dos frenos ----------
LIN = 60
codigo = "\n".join(f"x{i} = {i}" for i in range(LIN)) + "\n"
ruta_exist = BASE / "existente.py"
ruta_creada = BASE / "creada.py"
ruta_exist.write_text(codigo, encoding="utf-8")
ruta_creada.write_text(codigo, encoding="utf-8")
CONV = "prueba-aj1-conv"
H.apuntar_creado(CONV, str(ruta_creada))


def fila_de(ruta):
    return {"ruta": str(ruta), "reescritura": {"innecesaria": True, "antes": LIN, "cambiadas": 2, "pct": 3.3, "frac": 0.033}}


def frenos(ruta, pedido="", conv=CONV):
    fr = H.freno_reescritura(conv, fila_de(ruta), pedido)
    fm = H.freno_modo_arreglo("write_file", {}, conv, fila_de(ruta), pedido)
    return fr, fm


fr, fm = frenos(ruta_creada)
verifica("archivo creado en la conv: freno_reescritura devuelve ''", fr == "", fr)
verifica("archivo creado en la conv: freno_modo_arreglo devuelve ''", fm == "", fm)
fr, fm = frenos(ruta_exist)
verifica("archivo existente con reescritura innecesaria: freno_reescritura frena", "FRENO DE REESCRITURA" in fr, fr)
verifica("archivo existente: modo arreglo tambien frena", "MODO ARREGLO" in fm, fm)
fr, fm = frenos(ruta_exist, pedido="reescribe el archivo entero")
verifica("pedido 'reescribe el archivo entero': ninguno frena", fr == "" and fm == "", f"{fr!r} {fm!r}")
fr, fm = frenos(ruta_exist, conv="prueba-aj1-otra")
verifica("el mismo archivo en OTRA conversacion sigue frenando los dos", fr != "" and fm != "", f"{fr!r} {fm!r}")
verifica("exento_freno_reescritura: creado -> True, existente -> False, pedido -> True",
         H.exento_freno_reescritura(CONV, str(ruta_creada), "") and not H.exento_freno_reescritura(CONV, str(ruta_exist), "")
         and H.exento_freno_reescritura(CONV, str(ruta_exist), "rehaz el archivo"))

# ---------- (a) .env.example ----------
L = H.env_ejemplo_limpio
OK_TXT = ["", "# comentario\n\nNOMBRE=\nPORT=3000\nDEBUG=true\nAPI_KEY=<tu_clave>\nSECRET=changeme\nTOKEN=tu_token_aqui",
          "URL=http://localhost:8080/api\nHOST=https://example.com\nK=\"your_api_key_here\"", "export A=", "B=xxxxxxxx",
          "DB=${DB_URL}"]
for t in OK_TXT:
    verifica(f"env_ejemplo_limpio acepta {t[:30]!r}", L(t))
MAL_TXT = ["K=" + "sk-" + "Zx8Kq2LmPz7RtVw9YbNc4HjFg", "A=" + "kT9mQ2vLx8pZr4W" + "xY1", "T=" + "ghp_" + "A1" * 20,
           "AKIA_ID=" + "AKI" + "A" + "IOSFODNN7" + "EXAMPLE", "DB=postgres://usuario:pass\x40localhost/db",
           "A=hunter2", "esto no es una variable", "U=https://miapi.com/v1", "A=" + "kT9mQ2vLx8pZr4W" + "example"]
for t in MAL_TXT:
    verifica(f"env_ejemplo_limpio rechaza {t[:30]!r}", not L(t))


def deny_o_no(tool, args):
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": "prueba-aj1-env", "workspacePaths": WS,
         "lastUserInput": ""}
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        sys.stdin = sys.__stdin__
    return json.loads(buf.getvalue())


carp = BASE / "proy"
carp.mkdir()
limpio = "# ejemplo\nAPI_KEY=\nPORT=3000\nSECRET=<tu_secreto>\n"
sucio = "API_KEY=" + "kT9mQ2vLx8pZr4W" + "xY1\n"
for nombre in (".env.example", ".env.sample", ".env.template", ".ENV.EXAMPLE"):
    s = deny_o_no("write_file", {"Path": str(carp / nombre), "Content": limpio})
    verifica(f"write_file {nombre} limpio -> no deny", s.get("decision") != "deny", str(s))
s = deny_o_no("write_file", {"Path": str(carp / ".env.example"), "Content": sucio})
verifica("write_file .env.example con valor real -> deny con mensaje de ejemplo",
         s.get("decision") == "deny" and "En un .env.example solo van nombres" in s.get("reason", ""), str(s))
s = deny_o_no("write_file", {"Path": str(carp / ".env.example"), "Content": "K=" + "sk-" + "Zx8Kq2LmPz7RtVw9YbNc4HjFg\n"})
verifica("write_file .env.example con sk-... -> deny", s.get("decision") == "deny", str(s))
s = deny_o_no("edit_file", {"Path": str(carp / ".env.example"), "Target": "A=", "Replacement": "A=" + "kT9mQ2vLx8pZr4W" + "xY1"})
verifica("edit_file .env.example con reemplazo real -> deny", s.get("decision") == "deny", str(s))
s = deny_o_no("edit_file", {"Path": str(carp / ".env.example"), "Target": "A=", "Replacement": "A=changeme"})
verifica("edit_file .env.example con reemplazo de ejemplo -> no deny", s.get("decision") != "deny", str(s))
for nombre in (".env", ".env.local", ".env.production"):
    s = deny_o_no("write_file", {"Path": str(carp / nombre), "Content": limpio})
    verifica(f"write_file {nombre} (aunque este limpio) -> deny", s.get("decision") == "deny"
             and "solo los toca el usuario" in s.get("reason", ""), str(s))

shutil.rmtree(BASE, ignore_errors=True)
print(f"\n{ok}/{total} pruebas OK")
sys.exit(0 if ok == total else 1)
