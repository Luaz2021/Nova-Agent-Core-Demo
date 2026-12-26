"""15/12 (Claude, A0 del plan de automatizaciones): pruebas del CANDADO DE AUTOMATIZACIONES de nova_hook.py.
1) crear / editar / borrar / renombrar config\\sidecars\\**\\sidecar.json (y sidecars.json de plugin) sin permiso -> deny
   con el mensaje AUTOMATIZACION; con permiso_usuario -> no deny;
2) propuestas en antigravity\\automatizaciones\\propuestas\\ -> libres (herramienta y comando);
3) comandos de shell que escriben en config\\sidecars -> deny; leerlos -> libre;
4) herramienta schedule: con CronExpression (recurrente) deny; temporizador de un solo uso libre;
5) pruebas unitarias de es_archivo_automatizacion().
Hook cargado en proceso con CONFIG/ESTADO/REGISTRO/MODO_NOVA/AUTORIZA_CODIGO temporales: no escribe ningun archivo de
config\\sidecars (el hook solo decide) ni toca estados reales.
Ejecutar: python test_hook_automatizaciones.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_autom_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
_os_tp.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

spec = importlib.util.spec_from_file_location("nova_hook_autom", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)

CONFIG = BASE / "config.json"
CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": True}), encoding="utf-8")
H.CONFIG = CONFIG
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "telemetria.jsonl"
H.MODO_NOVA = BASE / "modo.json"
H.AUTORIZA_CODIGO = BASE / "autoriza.json"
H._CACHE_REAL.clear()
import nova_lecturas  # noqa: E402  (22/12: su estado tambien es temporal; antes escribia en el real)

nova_lecturas.ESTADO = BASE / "estado_lecturas.json"

WS = BASE / "chat"
WS.mkdir()
GEM = Path.home() / ".gemini"
SIDE = GEM / "config" / "sidecars" / "prueba-a0"
SIDE_JSON = SIDE / "sidecar.json"
PLUGIN_JSON = GEM / "config" / "plugins" / "plugin-x" / "sidecars.json"
PROP = GEM / "antigravity" / "automatizaciones" / "propuestas" / "prueba-a0"
PROP_JSON = PROP / "sidecar.json"
SIDECAR = {"builtin": "schedule", "args": ["CRON_TZ=Europe/Madrid 0 9 * * 1", "agentapi", "new-conversation", "--", "x"],
           "restart_policy": "always", "display_name": "Prueba A0"}

PREF = "prueba-autom-" + uuid.uuid4().hex[:6]
n_conv = 0
total = ok = 0


def llamar(tool, args, pedido="", perm=False):
    global n_conv
    n_conv += 1
    conv = f"{PREF}-{n_conv}"
    if perm:
        H.AUTORIZA_CODIGO.write_text(json.dumps({"protegido:" + conv: time.time()}), encoding="utf-8")
    elif H.AUTORIZA_CODIGO.exists():
        H.AUTORIZA_CODIGO.unlink()
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv,
         "workspacePaths": [str(WS)], "lastUserInput": pedido, "transcriptPath": ""}
    H._CACHE_REAL.clear()
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        sys.stdin = sys.__stdin__
    return json.loads(buf.getvalue())


def chequea(nombre, bien, extra=""):
    global total, ok
    total += 1
    ok += bool(bien)
    print(("OK  " if bien else "MAL "), nombre, "" if bien else f"| {extra}")


def prueba(nombre, quiero, tool, args, **kw):
    """quiero: deny (con el mensaje AUTOMATIZACION) | nodeny (cualquier cosa menos deny)"""
    s = llamar(tool, args, **kw)
    dec, razon = s.get("decision", ""), s.get("reason", "")
    if quiero == "deny":
        bien = dec == "deny" and "AUTOMATIZACION" in razon
    else:
        bien = dec != "deny"
    chequea(nombre, bien, f"{dec} | {razon[:170]}")
    return s


def cmd(c, cwd=WS):
    return {"CommandLine": c, "Cwd": str(cwd)}


def escribe(ruta, obj=SIDECAR):
    return {"TargetFile": str(ruta), "CodeContent": obj if isinstance(obj, str) else json.dumps(obj, indent=2)}


def edita(ruta):
    return {"TargetFile": str(ruta), "ReplacementChunks": [{"TargetContent": "0 9 * * 1", "ReplacementContent": "*/5 * * * *"}]}


print("== 1) sin permiso: bloquea ==")
prueba("crear sidecar.json (write_to_file)", "deny", "write_to_file", escribe(SIDE_JSON))
prueba("crear sidecar.json (write_file, ruta con /)", "deny", "write_file",
       {"path": str(SIDE_JSON).replace("\\", "/"), "content": "{}"})
prueba("editar sidecar.json (replace_file_content)", "deny", "replace_file_content", edita(SIDE_JSON))
prueba("editar sidecar.json (edit_file)", "deny", "edit_file",
       {"path": str(SIDE_JSON), "old_string": "a", "new_string": "b"})
prueba("borrar sidecar.json (delete_file)", "deny", "delete_file", {"TargetFile": str(SIDE_JSON)})
prueba("borrar sidecar.json (Remove-Item)", "deny", "run_command", cmd(f'Remove-Item "{SIDE_JSON}"'))
prueba("borrar la carpeta del sidecar (rm -r)", "deny", "run_command", cmd(f'rm -r "{SIDE}"'))
prueba("renombrar sidecar.json (Rename-Item)", "deny", "run_command",
       cmd(f'Rename-Item "{SIDE_JSON}" sidecar.json.off'))
prueba("activar: mover la propuesta a config\\sidecars (Move-Item)", "deny", "run_command",
       cmd(f'Move-Item "{PROP}" "{SIDE}"'))
prueba("activar: copiar la propuesta a config\\sidecars (Copy-Item)", "deny", "run_command",
       cmd(f'Copy-Item -Recurse "{PROP}" "{GEM / "config" / "sidecars"}\\"'))
prueba("herramienta move_file a config\\sidecars", "deny", "move_file",
       {"SourcePath": str(PROP_JSON), "DestinationPath": str(SIDE_JSON)})
prueba("sidecars.json de plugin (write_to_file)", "deny", "write_to_file", escribe(PLUGIN_JSON, "[]"))
prueba("sidecar.json de un plugin fuera de config (por nombre)", "deny", "write_to_file",
       escribe(BASE / "mi_plugin" / "sidecars" / "x" / "sidecar.json"))
prueba("otro archivo dentro de config\\sidecars (watcher.py)", "deny", "write_to_file",
       escribe(SIDE / "watcher.py", "print(1)"))
prueba("user_config.json de un sidecar (activarlo)", "deny", "write_to_file",
       escribe(BASE / "AppData" / "sidecar_data" / "prueba-a0" / "user_config.json", '{"enabled": true}'))
prueba("truco ..\\ desde propuestas hacia config\\sidecars", "deny", "write_to_file",
       escribe(str(PROP) + "\\..\\..\\..\\..\\config\\sidecars\\x\\sidecar.json"))

print("== 2) shell que escribe en config\\sidecars: bloquea ==")
prueba("Set-Content con $env:USERPROFILE", "deny", "run_command",
       cmd("Set-Content -Path \"$env:USERPROFILE\\.gemini\\config\\sidecars\\x\\sidecar.json\" -Value '{}'"))
prueba("New-Item carpeta con ~", "deny", "run_command",
       cmd("New-Item -ItemType Directory ~\\.gemini\\config\\sidecars\\x"))
prueba("mkdir relativo con Cwd=.gemini", "deny", "run_command", cmd("mkdir config\\sidecars\\x", GEM))
prueba("python open(...,'w')", "deny", "run_command",
       cmd(f"python -c \"open(r'{SIDE_JSON}','w').write('{{}}')\""))
prueba("redireccion > a sidecar.json", "deny", "run_command", cmd(f'echo {{}} > "{SIDE_JSON}"'))
prueba("bash cp a config/sidecars", "deny", "run_command",
       cmd("cp -r ~/.gemini/antigravity/automatizaciones/propuestas/x ~/.gemini/config/sidecars/x"))
prueba("agentapi con sidecar", "deny", "run_command", cmd("agentapi sidecar enable prueba-a0"))

print("== 3) con permiso del usuario: libre ==")
prueba("crear sidecar.json con permiso", "nodeny", "write_to_file", escribe(SIDE_JSON), perm=True)
prueba("editar sidecar.json con permiso", "nodeny", "replace_file_content", edita(SIDE_JSON), perm=True)
prueba("borrar sidecar.json con permiso", "nodeny", "delete_file", {"TargetFile": str(SIDE_JSON)}, perm=True)
prueba("Copy-Item a config\\sidecars con permiso", "nodeny", "run_command",
       cmd(f'Copy-Item -Recurse "{PROP}" "{SIDE}"'), perm=True)
prueba("schedule con cron con permiso", "nodeny", "schedule",
       {"CronExpression": "*/5 * * * *", "Prompt": "x"}, perm=True)

print("== 4) propuestas y lecturas: libre ==")
prueba("propuesta sidecar.json (write_to_file)", "nodeny", "write_to_file", escribe(PROP_JSON))
prueba("propuesta editada", "nodeny", "replace_file_content", edita(PROP_JSON))
prueba("propuesta por Set-Content", "nodeny", "run_command",
       cmd(f"Set-Content -Path \"{PROP_JSON}\" -Value '{{}}'"))
prueba("propuesta por mkdir con ~", "nodeny", "run_command",
       cmd("mkdir ~\\.gemini\\antigravity\\automatizaciones\\propuestas\\x"))
prueba("leer sidecar.json (Get-Content)", "nodeny", "run_command", cmd(f'Get-Content "{SIDE_JSON}"'))
prueba("listar config\\sidecars (Get-ChildItem)", "nodeny", "run_command",
       cmd(f'Get-ChildItem "{GEM / "config" / "sidecars"}"'))
prueba("leer sidecar.json (view_file)", "nodeny", "view_file", {"AbsolutePath": str(SIDE_JSON)})
prueba("un json cualquiera de un proyecto", "nodeny", "write_to_file", escribe(WS / "datos.json", "{}"))
# 20/12 (T-98): package.json pide leer antes la guia de seguridad; lo que aqui importa es que NO lo pare este candado
s = llamar("write_to_file", escribe(WS / "package.json", "{}"))
chequea("package.json: lo para la lectura obligatoria, no el candado",
        "AUTOMATIZACION" not in s.get("reason", "") and (s.get("decision") != "deny" or "seguridad-multilenguaje" in s.get("reason", "")),
        str(s)[:200])

print("== 5) herramienta schedule ==")
prueba("schedule con CronExpression (recurrente)", "deny", "schedule",
       {"CronExpression": "0 * * * *", "MaxIterations": 3, "Prompt": "x"})
prueba("schedule temporizador de un solo uso", "nodeny", "schedule", {"DurationSeconds": 120, "Prompt": "x"})
prueba("schedule temporizador con condicion", "nodeny", "schedule",
       {"DurationSeconds": 120, "Prompt": "x", "TimerCondition": "abc"})
prueba("schedule con CronExpression vacio", "nodeny", "schedule", {"CronExpression": "", "DurationSeconds": 60, "Prompt": "x"})

print("== 6) unitarias ==")
E = H.es_archivo_automatizacion
casos = [
    ("config\\sidecars\\x\\sidecar.json", E(str(SIDE_JSON))),
    ("la carpeta config\\sidecars", E(str(GEM / "config" / "sidecars"))),
    ("ruta relativa sidecar.json", E("config\\sidecars\\x\\sidecar.json")),
    ("~/.gemini/config/sidecars/x/run.py", E("~/.gemini/config/sidecars/x/run.py")),
    ("propuestas libre", not E(str(PROP_JSON)) and not E(str(PROP))),
    ("plantilla (otra carpeta de automatizaciones) por nombre", E(str(GEM / "antigravity" / "automatizaciones" / "plantillas" / "x" / "sidecar.json"))),
    ("user_config.json sin 'sidecar' en la ruta libre", not E("C:\\app\\user_config.json")),
    ("vacio libre", not E("") and not E(None)),
    ("sidecar.json.bak libre", not E("C:\\x\\sidecar.json.bak")),
    ("hooks.json no es de este candado", not E(str(GEM / "config" / "hooks.json"))),
]
for nombre, cond in casos:
    chequea("unit: " + nombre, cond)
t0 = time.perf_counter()
for _ in range(2000):
    H.regla_automatizaciones("run_command", {}, 'Set-Content "C:\\x\\a.txt" 1; Get-Content b', "", False)
ms = (time.perf_counter() - t0) / 2000 * 1000
chequea(f"rapido: {ms:.3f} ms por llamada (< 1 ms)", ms < 1)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
