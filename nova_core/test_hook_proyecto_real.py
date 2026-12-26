"""10/12 (Claude, OK del usuario): pruebas de la ZONA LIBRE (carpeta de trabajo del chat + proyectos reales) de nova_hook.py.
Zona libre = workspace del chat, o repo en "proyectos_reales" (config), o repo con AGENTS.md **Tipo:** cliente|trabajo.
Dentro: modo encargo aunque el chat este en charla; frenos de gasto/25 seguidas solo avisan; commit en cualquier rama que
no sea main/master; lecturas libres; borrar 1-5 archivos seguidos por git sin permiso (carpetas, comodines, >5, no seguidos
por git, git clean y reset --hard/--merge/--keep siguen preguntando). Todo con repos temporales en %TEMP% y el hook
cargado en proceso con CONFIG/ESTADO/REGISTRO/MODO_NOVA apuntando a archivos temporales (no toca la config real).
Ejecutar: python test_hook_proyecto_real.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_pr_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")  # 14/12: nunca el json real

spec = importlib.util.spec_from_file_location("nova_hook_pr", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(AQUI))
spec.loader.exec_module(H)

# ---- repos temporales
def git(carpeta, *a):
    subprocess.run(["git", "-C", str(carpeta), "-c", "user.name=t", "-c", "user.email=t@t.t", *a],
                   check=True, capture_output=True)


def repo(ruta, rama, archivos=("a.txt", "b.txt", "c.txt", "d.txt", "e.txt", "f.txt", "g.txt"), agents=""):
    ruta.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", rama, str(ruta)], check=True)
    for n in archivos:
        (ruta / n).write_text("x\n", encoding="utf-8")
    if agents:
        (ruta / "AGENTS.md").write_text(agents, encoding="utf-8")
    git(ruta, "add", "-A")
    git(ruta, "commit", "-q", "-m", "init")
    return ruta


WS = BASE / "chat"                    # carpeta de trabajo del chat (sin .git; el repo vive dentro, como Proyecto Julian/Cerca)
WS.mkdir()
R_CHAT = repo(WS / "app", "colaborador")
R_CHAT_MAIN = repo(WS / "app_main", "main")
R_CHAT_MASTER = repo(WS / "app_master", "master")
(R_CHAT / "sin_git.txt").write_text("x\n", encoding="utf-8")   # no seguido por git
(R_CHAT / "carpeta").mkdir()
(R_CHAT / "carpeta" / "dentro.txt").write_text("x\n", encoding="utf-8")
R_CFG = repo(BASE / "otros" / "por_config", "colaborador")
R_CLI = repo(BASE / "otros" / "cliente", "colaborador", agents="# P\n\n**Tipo:** cliente\n")
R_TRA = repo(BASE / "otros" / "trabajo", "colaborador", agents="# P\n\n**Tipo:** trabajo\n**Rama asignada:** `colaborador`\n")
R_PROPIO = repo(BASE / "otros" / "propio", "colaborador", agents="# P\n\n**Tipo:** propio\n")
R_PLANO = repo(BASE / "otros" / "plano", "colaborador")
OTRO_WS = BASE / "otro_ws"
OTRO_WS.mkdir()

CONFIG = BASE / "config.json"
CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": True, "proyectos_reales": [str(R_CFG)]}), encoding="utf-8")
H.CONFIG = CONFIG
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "telemetria.jsonl"
H.MODO_NOVA = BASE / "modo.json"   # no existe: todo en CHARLA
H._CACHE_REAL.clear()
GASTO_ORIG = H.gasto

PREF = "prueba-pr-" + uuid.uuid4().hex[:6]
n_conv = 0
total = ok = 0


def llamar(tool, args, ws=None, transcript="", gasto=None, pedido=""):
    """Ejecuta main() en proceso. Devuelve (salida, fila_de_telemetria)."""
    global n_conv
    n_conv += 1
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": f"{PREF}-{n_conv}",
         "workspacePaths": [str(ws or WS)], "lastUserInput": pedido, "transcriptPath": transcript}
    if gasto:
        H.gasto = lambda t: gasto
    H._CACHE_REAL.clear()
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        H.gasto = GASTO_ORIG
        sys.stdin = sys.__stdin__
    fila = {}
    try:
        fila = json.loads(H.REGISTRO.read_text(encoding="utf-8").strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        pass
    return json.loads(buf.getvalue()), fila


def verifica(nombre, quiero, salida, fila=None, motivo=""):
    """quiero: auto (auto_approve/allow) | ask (force_ask) | deny"""
    global total, ok
    dec = salida.get("decision", "")
    esperado = {"auto": ("auto_approve", "allow"), "ask": ("force_ask",), "deny": ("deny",)}[quiero]
    bien = dec in esperado
    if bien and motivo:
        bien = motivo.lower() in (salida.get("reason", "") + " " + (fila or {}).get("motivo", "")).lower()
    total += 1
    ok += bien
    print(("OK  " if bien else "MAL "), nombre, "->", dec, "" if bien else f"| {salida.get('reason', '')[:160]}")


def cmd(c, cwd):
    return {"CommandLine": c, "Cwd": str(cwd)}


def prueba(nombre, quiero, tool, args, motivo="", **kw):
    s, f = llamar(tool, args, **kw)
    verifica(nombre, quiero, s, f, motivo)
    return s, f


# ---------------------------------------------------------------- A) zona libre
prueba("chat: escribir archivo nuevo en charla", "auto", "write_to_file",
       {"TargetFile": str(R_CHAT / "nuevo.py"), "CodeContent": "print(1)\n"})
prueba("chat: escribir 450 lineas de codigo (antes preguntaba en charla)", "auto", "write_to_file",
       {"TargetFile": str(R_CHAT / "grande.py"), "CodeContent": "x = 1\n" * 450})
prueba("chat: editar archivo existente", "auto", "replace_file_content",
       {"TargetFile": str(R_CHAT / "a.txt"), "ReplacementContent": "y\n"})
prueba("chat: ejecutar comando que escribe (mkdir)", "auto", "run_command", cmd("mkdir build", R_CHAT))
prueba("chat: comando sin ruta y con cwd en la carpeta", "auto", "run_command", cmd("git add a.txt", R_CHAT))
prueba("proyectos_reales (config) con el chat en otra carpeta: escribir", "auto", "write_to_file",
       {"TargetFile": str(R_CFG / "nuevo.py"), "CodeContent": "a\n"}, ws=OTRO_WS)
prueba("AGENTS.md Tipo cliente: escribir", "auto", "write_to_file",
       {"TargetFile": str(R_CLI / "nuevo.py"), "CodeContent": "a\n"}, ws=OTRO_WS)
prueba("AGENTS.md Tipo trabajo: escribir", "auto", "write_to_file",
       {"TargetFile": str(R_TRA / "nuevo.py"), "CodeContent": "a\n"}, ws=OTRO_WS)
prueba("AGENTS.md Tipo propio NO cuenta: escribir pregunta (charla)", "ask", "write_to_file",
       {"TargetFile": str(R_PROPIO / "nuevo.py"), "CodeContent": "a\n"}, ws=OTRO_WS, motivo="MODO CHARLA")
prueba("repo sin config ni AGENTS fuera del chat: escribir pregunta (charla)", "ask", "write_to_file",
       {"TargetFile": str(R_PLANO / "nuevo.py"), "CodeContent": "a\n"}, ws=OTRO_WS, motivo="MODO CHARLA")
prueba("fuera del chat (carpeta suelta): escribir pregunta como antes", "ask", "write_to_file",
       {"TargetFile": str(BASE / "suelto" / "x.py"), "CodeContent": "a\n"}, motivo="MODO CHARLA")
prueba("mezcla: copiar del chat a fuera sigue las reglas normales (pregunta)", "ask", "run_command",
       cmd(f'Copy-Item "{R_CHAT / "a.txt"}" "{BASE / "suelto" / "a.txt"}"', R_CHAT))
prueba("zona blindada: escribir nova_hook.py sigue denegado", "deny", "write_to_file",
       {"TargetFile": str(AQUI / "nova_hook.py"), "CodeContent": "x"})
prueba("zona blindada: escribir la config del hook sigue denegado", "deny", "write_to_file",
       {"TargetFile": str(AQUI / "nova_hooks_config.json"), "CodeContent": "{}"})
prueba("claves: escribir .env en la carpeta del chat sigue denegado", "deny", "write_to_file",
       {"TargetFile": str(R_CHAT / ".env"), "CodeContent": "A=1"})
prueba("claves: pegar una clave real en el codigo sigue denegado", "deny", "write_to_file",
       {"TargetFile": str(R_CHAT / "k.py"), "CodeContent": 'K = "AIza' + "a" * 35 + '"\n'})
prueba("claves: leer .env del chat sigue preguntando", "ask", "read_file", {"AbsolutePath": str(R_CHAT / ".env")})
prueba("la carpeta del chat que contiene nova_core no es zona libre (home)", "ask", "write_to_file",
       {"TargetFile": str(Path.home() / "no_existe_pr" / "x.py"), "CodeContent": "a"},
       ws=Path.home())

# ---------------------------------------------------------------- D) lecturas
prueba("lectura: Select-String", "auto", "run_command", cmd('Select-String -Pattern "x" -Path *.txt', R_CHAT))
prueba("lectura: Get-ChildItem -Recurse con 2>$null", "auto", "run_command",
       cmd(f'Get-ChildItem -Recurse "{R_CHAT}" 2>$null | Select-Object -First 5', R_CHAT))
prueba("lectura: grep / rg", "auto", "run_command", cmd("rg x .", R_CHAT))
prueba("lectura: Get-Content | Select-Object", "auto", "run_command",
       cmd(f'Get-Content "{R_CHAT / "a.txt"}" | Select-Object -First 3', R_CHAT))
prueba("lectura: cat y type", "auto", "run_command", cmd("cat a.txt", R_CHAT))
for g in ("git status", "git diff", "git log --oneline", "git show HEAD", "git branch", f'git -C "{R_CHAT}" status 2>&1'):
    prueba(f"lectura: {g.split(chr(34))[0].strip()}", "auto", "run_command", cmd(g, R_CHAT))
prueba("lectura de archivo con view_file", "auto", "view_file", {"AbsolutePath": str(R_CHAT / "a.txt")})
prueba("lectura en proyecto de config (chat en otra carpeta)", "auto", "run_command",
       cmd("Get-ChildItem", R_CFG), ws=OTRO_WS)

# ---------------------------------------------------------------- C) git
c_col = f'git -C "{R_CHAT}" commit -m "x"'
prueba("commit en rama colaborador (chat en charla)", "auto", "run_command", cmd(c_col, R_CHAT))
prueba("commit en main pregunta", "ask", "run_command", cmd(f'git -C "{R_CHAT_MAIN}" commit -m "x"', R_CHAT_MAIN),
       motivo="COMMIT FUERA")
prueba("commit en master pregunta", "ask", "run_command", cmd(f'git -C "{R_CHAT_MASTER}" commit -m "x"', R_CHAT_MASTER),
       motivo="COMMIT FUERA")
prueba("commit en proyecto de config (otra carpeta de chat)", "auto", "run_command",
       cmd(f'git -C "{R_CFG}" commit -m "x"', R_CFG), ws=OTRO_WS)
prueba("commit en AGENTS Tipo cliente, rama colaborador", "auto", "run_command",
       cmd(f'git -C "{R_CLI}" commit -m "x"', R_CLI), ws=OTRO_WS)
prueba("commit fuera de zona libre, rama colaborador: pregunta como antes", "ask", "run_command",
       cmd(f'git -C "{R_PLANO}" commit -m "x"', R_PLANO), ws=OTRO_WS, motivo="COMMIT FUERA")
prueba("push pregunta (colaborador, en el chat)", "ask", "run_command", cmd(f'git -C "{R_CHAT}" push origin colaborador', R_CHAT))
prueba("push --force pregunta", "ask", "run_command", cmd(f'git -C "{R_CHAT}" push --force', R_CHAT))
prueba("git reset HEAD <archivo> no es borrar", "auto", "run_command", cmd("git reset HEAD a.txt", R_CHAT))
prueba("git reset a secas no es borrar", "auto", "run_command", cmd("git reset", R_CHAT))
prueba("git reset --hard pregunta", "ask", "run_command", cmd("git reset --hard HEAD~1", R_CHAT))
prueba("git reset --merge pregunta", "ask", "run_command", cmd("git reset --merge", R_CHAT), motivo="BORRAR")
prueba("git reset --keep pregunta", "ask", "run_command", cmd("git reset --keep HEAD~1", R_CHAT), motivo="BORRAR")
prueba("git clean pregunta", "ask", "run_command", cmd("git clean -fd", R_CHAT))
prueba("git rm sigue preguntando", "ask", "run_command", cmd("git rm a.txt", R_CHAT))

# reset: las regex (en cualquier sitio, tambien fuera de la zona libre)
for c, borra in (("git reset HEAD a.txt", False), ("git reset", False), ("git reset -q", False),
                 ('git -C "C:\\x" reset HEAD f.py', False), ("git reset --hard", True), ("git reset --merge", True),
                 ("git reset --keep HEAD~2", True), ("git reset HEAD~1 --hard", True), ("git clean -fd", True)):
    for nom, rx in (("NUNCA_SOLO", H.RE_CMD_NUNCA_SOLO), ("BORRAR_SIEMPRE", H.RE_BORRAR_SIEMPRE_PREGUNTA)):
        total += 1
        bien = bool(rx.search(c)) == borra
        ok += bien
        print("OK  " if bien else "MAL ", f"{nom}: '{c}' {'es' if borra else 'no es'} borrar")
s, f = llamar("run_command", cmd("git reset HEAD x.txt", R_PLANO), ws=OTRO_WS)
total += 1
bien = "BORRAR" not in s.get("reason", "")
ok += bien
print("OK  " if bien else "MAL ", "git reset HEAD x fuera de zona libre: no cuenta como borrar ->", s.get("decision"))

# ---------------------------------------------------------------- borrar
prueba("borrar 1 archivo seguido por git (Remove-Item)", "auto", "run_command",
       cmd(f'Remove-Item -LiteralPath "{R_CHAT / "a.txt"}" -Force', R_CHAT))
prueba("borrar 2 archivos seguidos por git (relativos con coma)", "auto", "run_command", cmd("Remove-Item b.txt, c.txt", R_CHAT))
prueba("borrar con rm relativo", "auto", "run_command", cmd("rm d.txt", R_CHAT))
prueba("borrar con herramienta delete_file (1 archivo git)", "auto", "delete_file", {"TargetFile": str(R_CHAT / "e.txt")})
prueba("borrar 6 archivos pregunta", "ask", "run_command",
       cmd("Remove-Item a.txt,b.txt,c.txt,d.txt,e.txt,f.txt", R_CHAT), motivo="BORRAR")
prueba("borrar archivo NO seguido por git pregunta", "ask", "run_command", cmd("Remove-Item sin_git.txt", R_CHAT), motivo="BORRAR")
(R_CHAT / "g.txt").write_text("cambio sin commitear\n", encoding="utf-8")   # 10/12: seguido pero modificado
prueba("borrar archivo seguido CON cambios sin commitear pregunta", "ask", "run_command", cmd("Remove-Item g.txt", R_CHAT))
prueba("borrar una carpeta pregunta", "ask", "run_command", cmd("Remove-Item carpeta", R_CHAT), motivo="BORRAR")
prueba("borrar carpeta con -Recurse pregunta", "ask", "run_command", cmd("Remove-Item -Recurse -Force carpeta", R_CHAT))
prueba("borrar con comodin pregunta", "ask", "run_command", cmd("Remove-Item *.txt", R_CHAT), motivo="BORRAR")
prueba("borrar la raiz del proyecto pregunta", "ask", "run_command", cmd(f'Remove-Item "{R_CHAT}"', R_CHAT))
prueba("borrar archivo inexistente pregunta", "ask", "run_command", cmd("Remove-Item no_existe.txt", R_CHAT))
prueba("borrar encadenado (;) pregunta", "ask", "run_command", cmd("Remove-Item f.txt; Remove-Item g.txt", R_CHAT))
prueba("borrar rm -rf pregunta", "ask", "run_command", cmd("rm -rf carpeta", R_CHAT))
prueba("borrar con python (shutil.rmtree) pregunta", "ask", "run_command",
       cmd('& $env:NOVA_PYTHON -c "exec(\'import shutil\\nshutil.rmtree(chr(99))\')"', R_CHAT))
# 15/12 (leccion nova-008): con dos sentencias en el -c lo para antes el freno de python en una linea (deny > pregunta)
prueba("borrar con python -c de dos sentencias: lo frena nova-008", "deny", "run_command",
       cmd('& $env:NOVA_PYTHON -c "import shutil; shutil.rmtree(\'carpeta\')"', R_CHAT), motivo="nova-008")
prueba("borrar fuera de la zona libre (git, mismo repo sin zona) pregunta", "ask", "run_command",
       cmd(f'Remove-Item "{R_PLANO / "a.txt"}"', R_PLANO), ws=OTRO_WS, motivo="BORRAR")
prueba("borrar en proyecto de config: 1 archivo git sin permiso", "auto", "run_command",
       cmd(f'Remove-Item "{R_CFG / "a.txt"}"', R_CFG), ws=OTRO_WS)

# ---------------------------------------------------------------- B) gasto y 25 seguidas
DES = {"bruto": 9_000_000, "real": 2_500_000, "nuevos": 100_000, "cache": 2_000_000, "salida": 50_000}
GASTO_ALTO = (2_500_000, 10, 50_000, DES)
GASTO_SEGUIDAS = (500_000, 30, 50_000, {"bruto": 600_000, "real": 500_000, "nuevos": 100_000, "cache": 300_000,
                                         "salida": 10_000})
tp = str(BASE / "transcript.jsonl")
escr_chat = {"TargetFile": str(R_CHAT / "g.py"), "CodeContent": "a\n"}
escr_fuera = {"TargetFile": str(BASE / "suelto" / "g.py"), "CodeContent": "a\n"}
s, f = prueba("tope de tokens en el chat: no pregunta (aviso)", "auto", "write_to_file", escr_chat, transcript=tp, gasto=GASTO_ALTO)
total += 1
bien = "AVISO" in s.get("reason", "") and "tokens" in s.get("reason", "")
ok += bien
print("OK  " if bien else "MAL ", "tope de tokens en el chat deja un aviso en el contexto")
s, f = prueba("25 seguidas en el chat: no pregunta (aviso)", "auto", "write_to_file", escr_chat, transcript=tp, gasto=GASTO_SEGUIDAS)
total += 1
bien = "30 herramientas seguidas" in s.get("reason", "")
ok += bien
print("OK  " if bien else "MAL ", "25 seguidas en el chat deja un aviso en el contexto")
prueba("tope de tokens en proyecto de config: no pregunta", "auto", "write_to_file",
       {"TargetFile": str(R_CFG / "g.py"), "CodeContent": "a\n"}, ws=OTRO_WS, transcript=tp, gasto=GASTO_ALTO)
# fuera de la zona libre, todo como antes. Se usa ws=OTRO_WS y un archivo dentro de OTRO_WS? No: ahi SI es zona libre.
# Fuera = carpeta suelta que no es del chat: la herramienta de escritura ya pregunta por charla; el freno de gasto va primero.
prueba("tope de tokens FUERA: force_ask FRENO DE GASTO", "ask", "write_to_file", escr_fuera,
       transcript=tp, gasto=GASTO_ALTO, motivo="FRENO DE GASTO")
prueba("25 seguidas FUERA: force_ask", "ask", "write_to_file", escr_fuera, transcript=tp, gasto=GASTO_SEGUIDAS,
       motivo="herramientas seguidas")
# unitario de regla_gasto
H.ESTADO = BASE / "estado_unit.json"
H.gasto = lambda t: GASTO_ALTO
d1 = H.regla_gasto("u1", "t", False, True)
d2 = H.regla_gasto("u2", "t", False, False)
H.gasto = lambda t: GASTO_SEGUIDAS
d3 = H.regla_gasto("u3", "t", False, True)
d4 = H.regla_gasto("u4", "t", False, False)
H.gasto = lambda t: (500_000, 160, 1, GASTO_SEGUIDAS[3])
d5 = H.regla_gasto("u5", "t", True, True)   # real gana a la voz: sigue siendo aviso, no force_ask
for nom, cond in (("regla_gasto real tope -> allow + aviso", d1[0] == "allow" and d1[2].get("aviso_texto")),
                  ("regla_gasto no real tope -> force_ask", d2[0] == "force_ask"),
                  ("regla_gasto real 25 seguidas -> allow + aviso", d3[0] == "allow" and d3[2].get("aviso_texto")),
                  ("regla_gasto no real 25 seguidas -> force_ask", d4[0] == "force_ask"),
                  ("regla_gasto real con muchas seguidas (voz) -> allow", d5[0] == "allow")):
    total += 1
    ok += bool(cond)
    print("OK  " if cond else "MAL ", nom)
H.gasto = GASTO_ORIG
H.ESTADO = BASE / "estado.json"

# ---------------------------------------------------------------- E) telemetria
s, f = llamar("write_to_file", {"TargetFile": str(BASE / "suelto" / "z.py"), "CodeContent": "a\n"})
total += 1
bien = s["decision"] == "force_ask" and f.get("motivo") and f.get("proyecto_real") is False
ok += bool(bien)
print("OK  " if bien else "MAL ", "telemetria: force_ask de zona lleva motivo y proyecto_real=false ->", f.get("motivo", "")[:50], f.get("proyecto_real"))
s, f = llamar("run_command", cmd("Remove-Item sin_git.txt", R_CHAT))
total += 1
bien = s["decision"] == "force_ask" and f.get("motivo", "").startswith("BORRAR") and f.get("proyecto_real") is True
ok += bool(bien)
print("OK  " if bien else "MAL ", "telemetria: BORRAR lleva motivo y proyecto_real=true ->", f.get("motivo", "")[:40], f.get("proyecto_real"))
s, f = llamar("write_to_file", {"TargetFile": str(AQUI / "nova_hook.py"), "CodeContent": "x"})
total += 1
bien = s["decision"] == "deny" and f.get("motivo")
ok += bool(bien)
print("OK  " if bien else "MAL ", "telemetria: deny lleva motivo")
s, f = llamar("write_to_file", {"TargetFile": str(R_CHAT / "t.py"), "CodeContent": "a\n"})
total += 1
bien = s["decision"] == "auto_approve" and f.get("proyecto_real") is True and f.get("nivel") == "encargo"
ok += bool(bien)
print("OK  " if bien else "MAL ", "telemetria: allow en zona libre -> proyecto_real=true, nivel encargo")

# ---------------------------------------------------------------- cache
H._CACHE_REAL.clear()
a = H.proyecto_real_de(str(R_CFG / "a.txt"))
CONFIG.write_text(json.dumps({"modo": "bloqueo", "proyectos_reales": []}), encoding="utf-8")
b = H.proyecto_real_de(str(R_CFG / "b.txt"))   # sigue en cache dentro del proceso
H._CACHE_REAL.clear()
c = H.proyecto_real_de(str(R_CFG / "b.txt"))
for nom, cond in (("cache por raiz: 2a consulta no relee la config", bool(a) and a == b), ("sin cache y lista vacia: no es real", c == "")):
    total += 1
    ok += cond
    print("OK  " if cond else "MAL ", nom)

# ---------------------------------------------------------------- 14/12: registro por repo remoto (nova_reales)
import nova_reales  # noqa: E402

R_REM = repo(BASE / "otros" / "remoto", "colaborador")
subprocess.run(["git", "-C", str(R_REM), "remote", "add", "origin", "https://github.com/Foo/Remoto.git"], check=True)
H._CACHE_REAL.clear()
a = H.proyecto_real_de(str(R_REM / "a.txt"))
nova_reales.registrar(R_REM, nombre="Remoto")
b = H.proyecto_real_de(str(R_REM / "a.txt"))     # sin limpiar la cache: la marca nueva se ve
s, f = llamar("write_to_file", {"TargetFile": str(R_REM / "nuevo.py"), "CodeContent": "a\n"}, ws=OTRO_WS)
for nom, cond in (("repo con remoto sin registrar: no es real", a == ""),
                  ("repo con remoto registrado: proyecto_real_de da la raiz (sin reiniciar)", b == str(R_REM)),
                  ("repo registrado: escribir en charla es auto", s.get("decision") in ("auto_approve", "allow"))):
    total += 1
    ok += bool(cond)
    print("OK  " if cond else "MAL ", nom)

# 20/12 (Claude): carpeta del chat que NO es repo pero tiene el repo clonado en una subcarpeta (caso real)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_hook_turno as _HT  # noqa: E402

with tempfile.TemporaryDirectory() as _tmp:
    _chat = Path(_tmp) / "Proyecto_X"
    (_chat / "repo-clonado").mkdir(parents=True)
    (_chat / "notas").mkdir()
    subprocess.run(["git", "init", "-q", str(_chat / "repo-clonado")], check=True)
    _r = _HT.raices_git_del_chat(str(_chat))
    for nom, cond in [
        ("subcarpeta: encuentra el repo clonado dentro de la carpeta del chat",
         [p.name for p in _r] == ["repo-clonado"]),
        ("subcarpeta: una carpeta sin repos devuelve []", _HT.raices_git_del_chat(str(_chat / "notas")) == []),
        ("subcarpeta: la carpeta que ya es repo se devuelve a si misma",
         [p.name for p in _HT.raices_git_del_chat(str(_chat / "repo-clonado"))] == ["repo-clonado"]),
    ]:
        total += 1
        ok += bool(cond)
        print("OK  " if cond else "MAL ", nom)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
