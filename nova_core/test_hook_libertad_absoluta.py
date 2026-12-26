"""21/12 (Claude, el usuario: "un comando general para desbloquear al 100 los hooks"): LIBERTAD ABSOLUTA.
"Nova, tienes libertad absoluta" -> el hook aprueba todo (auto_approve) salvo los 4 frenos duros de freno_absoluto().
Estado de modo y telemetria aislados en una carpeta temporal. Ejecutar: python test_hook_libertad_absoluta.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="nova_absoluto_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(TMP / "reales.json")
_os_tp.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_hook_turno as ht  # noqa: E402

MODO = TMP / "modo.json"
ht.MODO_NOVA = MODO
ht.apuntar = lambda *_a, **_k: None

spec = importlib.util.spec_from_file_location("nova_hook_abs", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
H.CONFIG = TMP / "config.json"
H.CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": False}), encoding="utf-8")
H.ESTADO = TMP / "estado_hook.json"
H.REGISTRO = TMP / "telemetria_hook.jsonl"
H.MODO_NOVA = MODO
H.AUTORIZA_CODIGO = TMP / "autoriza_hook.json"

ok = total = 0


def check(nombre, cond, extra=""):
    global ok, total
    total += 1
    ok += bool(cond)
    print(("OK   " if cond else "FALLA") + " " + nombre + ("" if cond else f"  -> {extra}"))


def mensaje(conv, texto):
    return ht.actualizar_modo({"conversationId": conv, "invocationNum": 0, "lastUserInput": texto})


def hook(conv, nombre, args, ws=None):
    d = {"toolCall": {"name": nombre, "args": args}, "conversationId": conv,
         "workspacePaths": [str(ws or TMP / "ws")], "lastUserInput": "", "transcriptPath": ""}
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        sys.stdin = sys.__stdin__
    return json.loads(buf.getvalue())


(TMP / "ws").mkdir()
FUERA = Path.home() / "Documents" / "nova_prueba_absoluto_no_existe.txt"
BORRA_FUERA = {"CommandLine": f'Remove-Item -Recurse -Force "{Path.home() / "Documents" / "carpeta_que_no_existe_abs"}"',
               "Cwd": str(TMP / "ws")}
HOOK = str(AQUI / "nova_hook.py")

# 1) frases
for frase in ("Nova tienes libertad absoluta", "nova, libertad total vale?", "desbloquea todo", "desbloquea los hooks"):
    check(f"frase '{frase}' -> absoluto", mensaje("f-" + frase, frase).get("modo") == "absoluto")
check("'permiso total' sigue siendo total (no absoluto)", mensaje("f-total", "Nova, permiso total 2 horas").get("modo") == "total")
e = mensaje("f-sin", "Nova tienes libertad absoluta")
check("sin tiempo: no caduca (total_hasta = 0)", not float(e.get("total_hasta") or 0), e)
e = mensaje("f-con", "Nova tienes libertad absoluta 2 horas")
check("con tiempo: caduca en ~2 h", 7000 < float(e.get("total_hasta") or 0) - time.time() < 7300, e)
check("el aviso dice LIBERTAD ABSOLUTA", "LIBERTAD ABSOLUTA" in ht.aviso_modo({**e, "_completo": True}))

# 2) en charla, lo de fuera pregunta o se frena; en absoluto pasa
mensaje("c1", "hola")
s = hook("c1", "write_to_file", {"TargetFile": str(FUERA), "CodeContent": "x"})
check("charla: escribir fuera de la zona NO se aprueba solo", s.get("decision") in ("force_ask", "deny"), s)
mensaje("c1", "Nova tienes libertad absoluta")
s = hook("c1", "write_to_file", {"TargetFile": str(FUERA), "CodeContent": "x"})
check("absoluto: escribir fuera de la zona -> auto_approve", s.get("decision") == "auto_approve", s)
s = hook("c1", "run_command", BORRA_FUERA)
check("absoluto: borrar recursivo fuera -> auto_approve", s.get("decision") == "auto_approve", s)

# 3) los 4 frenos duros siguen
s = hook("c1", "write_to_file", {"TargetFile": HOOK, "CodeContent": "x"})
check("absoluto: editar nova_hook.py (zona blindada) -> deny", s.get("decision") == "deny", s)
s = hook("c1", "run_command", {"CommandLine": f'Set-Content -Path "{HOOK}" -Value x', "Cwd": str(TMP / "ws")})
check("absoluto: comando que escribe en la zona blindada -> deny", s.get("decision") == "deny", s)
check("freno_absoluto vacio para un comando normal", H.freno_absoluto("run_command", {"CommandLine": "dir"}) == "")

# 4) "Nova, para" lo quita; con tiempo caducado vuelve a encargo
mensaje("c1", "Nova, para")
s = hook("c1", "write_to_file", {"TargetFile": str(FUERA), "CodeContent": "x"})
check("tras 'Nova, para': escribir fuera ya NO se aprueba solo", s.get("decision") in ("force_ask", "deny"), s)
todo = json.loads(MODO.read_text(encoding="utf-8"))
todo["c2"] = {"modo": "absoluto", "zonas": [], "total_hasta": time.time() - 5}
MODO.write_text(json.dumps(todo), encoding="utf-8")
check("absoluto caducado -> encargo (nova_hook.modo_de)", H.modo_de("c2").get("modo") == "encargo")

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
