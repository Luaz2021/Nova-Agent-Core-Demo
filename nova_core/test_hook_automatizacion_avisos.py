"""15/12 (Claude, A6 bis): en las conversaciones de AUTOMATIZACION (sidecars schedule) pre() no inyecta los avisos del Doctor ni
de sync, y los frenos de PreToolUse siguen. SIDECARS_DIR, estado del Doctor/sync y telemetria aislados en una carpeta temporal.
Ejecutar: python test_hook_automatizacion_avisos.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="nova_auto_avisos_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(TMP / "reales.json")
_os_tp.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_carriles as nc  # noqa: E402
import nova_hook_turno as ht  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = TMP / "turno_estado.json"
ht.MODO_NOVA = TMP / "modo.json"
ht.AUTORIZA_CODIGO = TMP / "autoriza.json"
ht.SYNC_ESTADO = TMP / "sync_estado_no_existe.json"
ht.REGISTRO = TMP / "telemetria.jsonl"
nc.ESTADO = TMP / "carriles.json"
ht.DOCTOR_ESTADO = TMP / "doctor.json"
CONF = {"atascos": False}
ht._conf_hooks = lambda: dict(CONF)

# sidecars falsos
SC = TMP / "sidecars"
WS_AUTO = TMP / "informes"
WS_AUTO.mkdir()
PROMPT = "Eres Nova. Esta es una ejecucion automatica de prueba, en una conversacion nueva. Escribe el informe corto de la semana para el usuario y nada mas."


def sidecar(nombre, builtin, ws, prompt, extra_args=()):
    d = SC / nombre
    d.mkdir(parents=True)
    uri = "file:///" + str(ws).replace("\\", "/").replace(" ", "%20")
    (d / "sidecar.json").write_text(json.dumps({"builtin": builtin, "args": ["CRON_TZ=Europe/Madrid 0 9 * * 1", "agentapi", "new-conversation", *extra_args, "--", prompt],
                                                "agent_permissions": {"workspace_uris": [uri]}}), encoding="utf-8")


sidecar("informe", "schedule", WS_AUTO, PROMPT, ("--reuse-conversation",))
WS_OTRO = TMP / "otra carpeta"
WS_OTRO.mkdir()
sidecar("no_schedule", "heartbeat", WS_OTRO, "Prompt de un sidecar que no es schedule, no cuenta para nada.")
ht.SIDECARS_DIR = SC

(TMP / "doctor.json").write_text(json.dumps({"ok": False, "fecha": "2026-12-15", "fallos": ["Ollama caido", "aduana: falta x"], "avisado": []}), encoding="utf-8")


def reset_avisos():
    (TMP / "doctor.json").write_text(json.dumps({"ok": False, "fecha": "2026-12-15", "fallos": ["Ollama caido", "aduana: falta x"], "avisado": []}), encoding="utf-8")


n = [0]
total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {str(extra)[:400]}")


def pre(texto, ws):
    n[0] += 1
    conv = f"auto-prueba-{n[0]}"
    out = ht.pre({"conversationId": conv, "lastUserInput": texto, "invocationNum": 0, "workspacePaths": [str(w) for w in ws]})
    txt = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
    return conv, txt


def con_avisos(txt):
    return "NOVA DOCTOR" in txt


# 1) funcion
check("workspace igual al del sidecar: automatizacion", ht.es_automatizacion({"workspacePaths": [str(WS_AUTO)]}))
check("workspace con otra barra y mayusculas: automatizacion", ht.es_automatizacion({"workspacePaths": [str(WS_AUTO).upper() + "\\" if os.name == "nt" else str(WS_AUTO) + "/"]}))
check("prompt del sidecar (con envoltorio USER_REQUEST y saltos): automatizacion",
      ht.es_automatizacion({"workspacePaths": [str(WS_OTRO)], "lastUserInput": "<USER_REQUEST>\n" + PROMPT.replace(" ", "  ") + " extra\n</USER_REQUEST>"}))
check("conversacion normal: no", not ht.es_automatizacion({"workspacePaths": [str(WS_OTRO)], "lastUserInput": "hola, arregla esto"}))
check("workspace que solo coincide en parte (subcarpeta): no", not ht.es_automatizacion({"workspacePaths": [str(WS_AUTO / "sub")]}))
check("dos workspaces, uno coincide: no (conjunto distinto)", not ht.es_automatizacion({"workspacePaths": [str(WS_AUTO), str(WS_OTRO)]}))
check("sin workspace ni pedido: no", not ht.es_automatizacion({}))
check("sidecar que no es schedule (su workspace): no", not ht.es_automatizacion({"workspacePaths": [str(WS_OTRO)]}))
check("sidecar que no es schedule (su prompt): no", not ht.es_automatizacion({"lastUserInput": "Prompt de un sidecar que no es schedule, no cuenta para nada."}))
check("datos raros: False sin lanzar", ht.es_automatizacion({"workspacePaths": 5, "lastUserInput": None}) is False)

# 2) pre(): automatizacion sin avisos
reset_avisos()
conv, txt = pre("hola", [WS_AUTO])
check("automatizacion por workspace: sin Doctor", con_avisos(txt) is False, txt[:300])
check("telemetria automatizacion_sin_avisos", any(e.get("decision") == "automatizacion_sin_avisos" and e.get("conv") == conv[:8] for e in EVENTOS), EVENTOS[-3:])
conv, txt = pre(PROMPT, [WS_OTRO])
check("automatizacion por prompt: sin Doctor", con_avisos(txt) is False, txt[:300])
est = json.loads((TMP / "doctor.json").read_text(encoding="utf-8"))
check("no se marco como avisado (el usuario lo recibira despues)", est["avisado"] == [])
conv, txt = pre("hola, que tal", [WS_OTRO])
check("conversacion normal con el mismo estado: SI recibe el Doctor", con_avisos(txt) is True, txt[:300])
check("workspace que solo coincide en parte: SI recibe", con_avisos(pre("hola", [WS_AUTO / "sub"])[1]))
reset_avisos()
CONF["automatizacion_sin_avisos"] = False
check("apagado (automatizacion_sin_avisos=false): la automatizacion SI lo recibe", con_avisos(pre("hola", [WS_AUTO])[1]) is True)
CONF.pop("automatizacion_sin_avisos")

# 3) los frenos siguen en una automatizacion
spec = importlib.util.spec_from_file_location("nova_hook_auto", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
H.CONFIG = TMP / "config.json"
H.CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": False}), encoding="utf-8")
H.ESTADO = TMP / "estado_hook.json"
H.REGISTRO = TMP / "telemetria_hook.jsonl"
H.MODO_NOVA = TMP / "modo_hook.json"
H.AUTORIZA_CODIGO = TMP / "autoriza_hook.json"
H._CACHE_REAL.clear()
d = {"toolCall": {"name": "write_to_file", "args": {"TargetFile": str(WS_AUTO / ".qa_sello.json"), "CodeContent": "{}"}},
     "conversationId": "auto-freno-1", "workspacePaths": [str(WS_AUTO)], "lastUserInput": PROMPT, "transcriptPath": ""}
sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
buf = io.StringIO()
try:
    with contextlib.redirect_stdout(buf):
        H.main()
finally:
    sys.stdin = sys.__stdin__
s = json.loads(buf.getvalue())
check("en la automatizacion, write_to_file de .qa_sello.json sigue en deny", s.get("decision") == "deny", s)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
