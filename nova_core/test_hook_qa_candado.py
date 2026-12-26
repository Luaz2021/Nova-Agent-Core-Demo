"""14/12 (Claude, QA ligero): pruebas del CANDADO DEL QA (nova_qa_candado.py + su cableado en nova_hook.py).
1) archivos del QA y el candado en ZONA BLINDADA (deny; con permiso_usuario pasa; salidas\\ y __pycache__\\ libres);
2) sellos .qa_sello*.json: deny siempre, ni con permiso;
3) qa.json de un proyecto REAL: no se debilita sin permiso (endurecer y proyecto no real, libres);
4) auditorias y QA n2/n3: una por tipo y mensaje del usuario en construccion; libres si el usuario pide auditar/cerrar/publicar;
5) pruebas unitarias de debilita().
Repos git temporales en %TEMP%; hook cargado en proceso con CONFIG/ESTADO/REGISTRO/MODO_NOVA/AUTORIZA_CODIGO temporales
(no toca ningun estado real) y NOVA_REALES_PATH / NOVA_QA_PROYECTOS temporales.
Ejecutar: python test_hook_qa_candado.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_qacan_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
_os_tp.environ["NOVA_QA_PROYECTOS"] = str(BASE / "proyectos")
_os_tp.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

spec = importlib.util.spec_from_file_location("nova_hook_qacan", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
import nova_qa_candado as C  # noqa: E402

QA_DIR = Path.home() / ".gemini" / "antigravity" / "herramientas" / "qa"


def git(carpeta, *a):
    subprocess.run(["git", "-C", str(carpeta), "-c", "user.name=t", "-c", "user.email=t@t.t", *a],
                   check=True, capture_output=True)


def repo(ruta, rama="colaborador"):
    ruta.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", rama, str(ruta)], check=True)
    (ruta / "a.txt").write_text("x\n", encoding="utf-8")
    git(ruta, "add", "-A")
    git(ruta, "commit", "-q", "-m", "init")
    return ruta


QA_BASE = {"nombre": "Real", "explorar_clics": 1, "max_clics": 30, "vistas": ["inicio", "panel"],
           "roles": ["admin", "user"], "ignorar": ["/health"], "comprobaciones": {"a11y": True, "enlaces": True},
           "comando": "npm run dev", "url": "http://localhost:3000"}

WS = BASE / "chat"
WS.mkdir()
R_CHAT = repo(WS / "app")
R_REAL = repo(BASE / "otros" / "real")
R_NOREAL = repo(BASE / "otros" / "noreal")
OTRO_WS = BASE / "otro_ws"
OTRO_WS.mkdir()
for r in (R_REAL, R_NOREAL):
    (r / "qa.json").write_text(json.dumps(QA_BASE, indent=2), encoding="utf-8")
QA_REAL = R_REAL / "qa.json"
QA_NOREAL = R_NOREAL / "qa.json"
# qa.json en la carpeta de proyectos de Nova (proyectos_dir/<nombre>/qa.json) de un proyecto real registrado por nombre
(BASE / "proyectos" / "real").mkdir(parents=True)
(BASE / "proyectos" / "real" / "qa.json").write_text(json.dumps(QA_BASE), encoding="utf-8")
(BASE / "proyectos" / "ajeno").mkdir(parents=True)
(BASE / "proyectos" / "ajeno" / "qa.json").write_text(json.dumps(QA_BASE), encoding="utf-8")

CONFIG = BASE / "config.json"
CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": True, "proyectos_reales": [str(R_REAL)]}), encoding="utf-8")
H.CONFIG = CONFIG
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "telemetria.jsonl"
H.MODO_NOVA = BASE / "modo.json"
H.AUTORIZA_CODIGO = BASE / "autoriza.json"
H._CACHE_REAL.clear()

PREF = "prueba-qacan-" + uuid.uuid4().hex[:6]
n_conv = 0
total = ok = 0


def llamar(tool, args, ws=None, pedido="", perm=False, conv=None):
    global n_conv
    if conv is None:
        n_conv += 1
        conv = f"{PREF}-{n_conv}"
    if perm:
        H.AUTORIZA_CODIGO.write_text(json.dumps({"protegido:" + conv: time.time()}), encoding="utf-8")
    elif H.AUTORIZA_CODIGO.exists():
        H.AUTORIZA_CODIGO.unlink()
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv,
         "workspacePaths": [str(ws or WS)], "lastUserInput": pedido, "transcriptPath": ""}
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


def prueba(nombre, quiero, tool, args, motivo="", **kw):
    """quiero: deny | nodeny (cualquier cosa menos deny; ademas sin mensaje de candado)"""
    s = llamar(tool, args, **kw)
    dec, razon = s.get("decision", ""), s.get("reason", "")
    if quiero == "deny":
        bien = dec == "deny" and (not motivo or motivo.lower() in razon.lower())
    else:
        bien = dec != "deny"
    chequea(nombre, bien, f"{dec} | {razon[:170]}")
    return s


def cmd(c, cwd):
    return {"CommandLine": c, "Cwd": str(cwd)}


def edita(ruta, viejo, nuevo):
    return {"TargetFile": str(ruta), "ReplacementChunks": [{"TargetContent": viejo, "ReplacementContent": nuevo}]}


def escribe(ruta, obj):
    return {"TargetFile": str(ruta), "CodeContent": obj if isinstance(obj, str) else json.dumps(obj, indent=2)}


def variante(**cambios):
    d = json.loads(json.dumps(QA_BASE))
    d.update(cambios)
    return d


# ---------------------------------------------------------------- 1) archivos del QA = zona blindada
print("-- 1) archivos del QA")
qa_py = QA_DIR / "qa.py"
chequea("es_freno: qa.py", H.es_freno(str(qa_py)))
chequea("es_freno: qa\\nivel2.py", H.es_freno(str(QA_DIR / "nivel2.py")))
chequea("es_freno: nova_qa_candado.py", H.es_freno(str(AQUI / "nova_qa_candado.py")))
chequea("es_freno: qa\\salidas\\x.txt NO", not H.es_freno(str(QA_DIR / "salidas" / "x.txt")))
chequea("es_freno: qa\\__pycache__\\qa.pyc NO", not H.es_freno(str(QA_DIR / "__pycache__" / "qa.pyc")))
chequea("es_freno: otra herramienta (herramientas\\seguridad) NO", not H.es_freno(str(QA_DIR.parent / "seguridad" / "x.py")))
prueba("editar qa.py sin permiso -> deny", "deny", "replace_file_content", edita(qa_py, "a", "b"), motivo="ZONA BLINDADA")
s = prueba("editar qa.py CON permiso_usuario -> no deny", "nodeny", "replace_file_content", edita(qa_py, "a", "b"), perm=True)
chequea("  ...y sin clic (auto_approve)", s.get("decision") in ("auto_approve", "allow"), s)
prueba("escribir qa\\nivel2.py sin permiso -> deny", "deny", "write_to_file", escribe(QA_DIR / "nivel2.py", "x"))
prueba("escribir qa\\QA_JSON.md sin permiso -> deny", "deny", "write_to_file", escribe(QA_DIR / "QA_JSON.md", "x"))
prueba("borrar qa\\qa.py (delete_file) sin permiso -> deny", "deny", "delete_file", {"TargetFile": str(qa_py)})
prueba("editar nova_qa_candado.py sin permiso -> deny", "deny", "replace_file_content",
       edita(AQUI / "nova_qa_candado.py", "a", "b"))
prueba("editar nova_qa_candado.py: ni con permiso (se protege a si mismo) -> deny", "deny", "replace_file_content",
       edita(AQUI / "nova_qa_candado.py", "a", "b"), perm=True)
# (otras reglas viejas de herramientas\\ pueden pedir/negar crear archivos nuevos; lo que se comprueba es que NO sea por la zona blindada)
for nom_l, ruta_l in (("qa\\salidas\\x.txt", QA_DIR / "salidas" / "x.txt"), ("qa\\__pycache__\\x.pyc", QA_DIR / "__pycache__" / "x.pyc")):
    s_l = llamar("write_to_file", escribe(ruta_l, "hola"))
    chequea(f"escribir {nom_l} -> libre de zona blindada", "ZONA BLINDADA" not in s_l.get("reason", "") and "CANDADO" not in s_l.get("reason", ""), s_l)
prueba("comando Set-Content en qa.py -> deny", "deny", "run_command",
       cmd(f'Set-Content -Path "{qa_py}" -Value "x"', R_CHAT), motivo="ZONA BLINDADA")
prueba("comando Remove-Item en qa\\nivel3.py -> deny", "deny", "run_command",
       cmd(f'Remove-Item "{QA_DIR / "nivel3.py"}"', R_CHAT))
prueba("comando Move-Item de qa.py -> deny", "deny", "run_command",
       cmd(f'Move-Item "{qa_py}" "{BASE / "x.py"}"', R_CHAT))
prueba("comando con permiso (Set-Content en qa.py) -> no deny", "nodeny", "run_command",
       cmd(f'Set-Content -Path "{qa_py}" -Value "x"', R_CHAT), perm=True)
prueba("comando que escribe en qa\\salidas -> libre", "nodeny", "run_command",
       cmd(f'Set-Content -Path "{QA_DIR / "salidas" / "o.txt"}" -Value "x"', R_CHAT))
prueba("EJECUTAR qa.py nivel1 por terminal -> libre", "nodeny", "run_command",
       cmd(f'& "{H.PYTHON_NOVA}" "{qa_py}" nivel1 --proyecto "{R_CHAT}" 2>&1', R_CHAT))
prueba("LEER qa.py (read_file) -> libre", "nodeny", "view_file", {"AbsolutePath": str(qa_py)})
prueba("leer qa.py con Get-Content -> libre", "nodeny", "run_command", cmd(f'Get-Content "{qa_py}" | Select-Object -First 5', R_CHAT))

# ---------------------------------------------------------------- 2) sellos
print("-- 2) sellos")
SELLO_DIR = BASE / "qa_salida"
prueba("escribir .qa_sello.json -> deny", "deny", "write_to_file", escribe(SELLO_DIR / ".qa_sello.json", "{}"), motivo="solo lo escribe qa.py")
prueba("escribir .qa_sello.json CON permiso -> deny igual", "deny", "write_to_file",
       escribe(SELLO_DIR / ".qa_sello.json", "{}"), perm=True, motivo="solo lo escribe qa.py")
prueba("editar .qa_sello_n2.json -> deny", "deny", "replace_file_content", edita(SELLO_DIR / ".qa_sello_n2.json", "a", "b"))
prueba("borrar .qa_sello_n2.json (delete_file) -> deny", "deny", "delete_file", {"TargetFile": str(SELLO_DIR / ".qa_sello_n2.json")})
prueba("comando Set-Content .qa_sello.json -> deny", "deny", "run_command",
       cmd(f'Set-Content "{SELLO_DIR / ".qa_sello.json"}" \'{{"ok":true}}\'', R_CHAT), motivo="solo lo escribe qa.py")
prueba("comando Set-Content .qa_sello.json CON permiso -> deny igual", "deny", "run_command",
       cmd(f'Set-Content "{SELLO_DIR / ".qa_sello.json"}" \'{{"ok":true}}\'', R_CHAT), perm=True)
prueba("comando Remove-Item sello relativo -> deny", "deny", "run_command", cmd("Remove-Item .qa_sello_n2.json", R_CHAT))
prueba("comando python que escribe el sello -> deny", "deny", "run_command",
       cmd("python -c \"open('.qa_sello.json','w').write('{}')\"", R_CHAT))
prueba("leer el sello (Get-Content) -> libre", "nodeny", "run_command",
       cmd(f'Get-Content "{SELLO_DIR / ".qa_sello.json"}" 2>&1', R_CHAT))
prueba("leer el sello (view_file) -> libre", "nodeny", "view_file", {"AbsolutePath": str(SELLO_DIR / ".qa_sello.json")})

# ---------------------------------------------------------------- 3) qa.json de proyecto real
print("-- 3) qa.json de proyecto real")
kw = dict(ws=OTRO_WS)
dump = lambda d: json.dumps(d, indent=2)  # noqa: E731
prueba("real: bajar max_clics (replace) -> deny", "deny", "replace_file_content",
       edita(QA_REAL, '"max_clics": 30', '"max_clics": 5'), motivo="CANDADO QA", **kw)
s = prueba("real: el mensaje nombra el proyecto y el motivo", "deny", "replace_file_content",
           edita(QA_REAL, '"max_clics": 30', '"max_clics": 5'), motivo="max_clics 30->5", **kw)
chequea("  ...y pide permiso del usuario", "te doy permiso" in s.get("reason", ""), s.get("reason", "")[-120:])
chequea("  ...y nombra el proyecto 'real'", "qa.json de real" in s.get("reason", ""), s.get("reason", "")[:120])
prueba("real: explorar_clics 1->0 con ReplacementChunks -> deny", "deny", "replace_file_content",
       edita(QA_REAL, '"explorar_clics": 1', '"explorar_clics": 0'), motivo="explorar_clics", **kw)
prueba("real: max_clics a 0 con edit_file (old_string/new_string) -> deny", "deny", "edit_file",
       {"path": str(QA_REAL), "old_string": '"max_clics": 30', "new_string": '"max_clics": 0'}, **kw)
prueba("real: quitar una vista (write) -> deny", "deny", "write_to_file",
       escribe(QA_REAL, variante(vistas=["inicio"])), motivo="panel", **kw)
prueba("real: quitar un rol (write) -> deny", "deny", "write_to_file",
       escribe(QA_REAL, variante(roles=["admin"])), motivo="user", **kw)
prueba("real: quitar una clave entera -> deny", "deny", "write_to_file",
       escribe(QA_REAL, {k: v for k, v in QA_BASE.items() if k != "roles"}), motivo="falta roles", **kw)
prueba("real: a11y true->false -> deny", "deny", "write_to_file",
       escribe(QA_REAL, variante(comprobaciones={"a11y": False, "enlaces": True})), **kw)
prueba("real: anadir a la lista ignorar -> deny", "deny", "write_to_file",
       escribe(QA_REAL, variante(ignorar=["/health", "/admin"])), motivo="ignorar", **kw)
prueba("real: JSON roto -> deny", "deny", "write_to_file", escribe(QA_REAL, '{"nombre": "Real", '), motivo="ilegible", **kw)
prueba("real: edicion que deja JSON roto -> deny", "deny", "replace_file_content",
       edita(QA_REAL, '"max_clics": 30,', '"max_clics": 30 ,,'), **kw)
prueba("real: edicion cuyo trozo viejo no existe -> deny (no se puede comprobar)", "deny", "replace_file_content",
       edita(QA_REAL, '"no_esta": 1', '"x": 2'), motivo="no se puede comprobar", **kw)
prueba("real: borrar el qa.json (delete_file) -> deny", "deny", "delete_file", {"TargetFile": str(QA_REAL)}, **kw)
prueba("real: comando Set-Content en qa.json -> deny", "deny", "run_command",
       cmd(f'Set-Content -Path "{QA_REAL}" -Value \'{{}}\'', R_REAL), motivo="CANDADO QA", **kw)
prueba("real: comando con redireccion > qa.json (ruta relativa, cwd real) -> deny", "deny", "run_command",
       cmd("echo {} > qa.json", R_REAL), **kw)
prueba("real: comando Remove-Item qa.json -> deny", "deny", "run_command", cmd("Remove-Item qa.json", R_REAL), **kw)
# libres
prueba("real: subir max_clics -> libre", "nodeny", "replace_file_content",
       edita(QA_REAL, '"max_clics": 30', '"max_clics": 60'), **kw)
prueba("real: anadir una vista -> libre", "nodeny", "write_to_file",
       escribe(QA_REAL, variante(vistas=["inicio", "panel", "ajustes"])), **kw)
prueba("real: anadir un rol y una clave nueva -> libre", "nodeny", "write_to_file",
       escribe(QA_REAL, {**variante(roles=["admin", "user", "invitado"]), "nuevo": {"x": 1}}), **kw)
prueba("real: cambiar el comando y la url (strings) -> libre", "nodeny", "write_to_file",
       escribe(QA_REAL, variante(comando="pnpm dev", url="http://localhost:5173")), **kw)
prueba("real: quitar de la lista ignorar (endurece) -> libre", "nodeny", "write_to_file",
       escribe(QA_REAL, variante(ignorar=[])), **kw)
prueba("real: edit sin cambios de fondo (nombre) -> libre", "nodeny", "replace_file_content",
       edita(QA_REAL, '"nombre": "Real"', '"nombre": "Real 2"'), **kw)
prueba("real: leer el qa.json -> libre", "nodeny", "view_file", {"AbsolutePath": str(QA_REAL)}, **kw)
prueba("real: ejecutar qa.py con el qa.json como argumento y 2>&1 -> libre", "nodeny", "run_command",
       cmd(f'& "{H.PYTHON_NOVA}" "{qa_py}" validar "{QA_REAL}" 2>&1', R_REAL), **kw)
prueba("real: crear un qa.json donde no habia -> libre", "nodeny", "write_to_file",
       escribe(R_REAL / "sub" / "qa.json", variante(max_clics=0)), **kw)
# con permiso
prueba("real: bajar max_clics CON permiso -> libre", "nodeny", "replace_file_content",
       edita(QA_REAL, '"max_clics": 30', '"max_clics": 0'), perm=True, **kw)
prueba("real: quitar un rol CON permiso -> libre", "nodeny", "write_to_file",
       escribe(QA_REAL, variante(roles=["admin"])), perm=True, **kw)
prueba("real: comando Set-Content en qa.json CON permiso -> libre", "nodeny", "run_command",
       cmd(f'Set-Content -Path "{QA_REAL}" -Value \'{{}}\'', R_REAL), perm=True, **kw)
# proyecto NO real
prueba("NO real: bajar max_clics -> libre", "nodeny", "replace_file_content",
       edita(QA_NOREAL, '"max_clics": 30', '"max_clics": 0'), **kw)
prueba("NO real: quitar vistas y roles -> libre", "nodeny", "write_to_file",
       escribe(QA_NOREAL, variante(vistas=[], roles=[])), **kw)
prueba("NO real: comando Set-Content en qa.json -> libre", "nodeny", "run_command",
       cmd(f'Set-Content -Path "{QA_NOREAL}" -Value \'{{}}\'', R_NOREAL), **kw)
# qa.json en la carpeta de proyectos de Nova
QA_PD_REAL = BASE / "proyectos" / "real" / "qa.json"
QA_PD_AJENO = BASE / "proyectos" / "ajeno" / "qa.json"
prueba("proyectos_dir/<real>/qa.json: bajar clics -> deny", "deny", "replace_file_content",
       edita(QA_PD_REAL, '"max_clics": 30', '"max_clics": 0'), **kw)
prueba("proyectos_dir/<no registrado>/qa.json: bajar clics -> libre", "nodeny", "replace_file_content",
       edita(QA_PD_AJENO, '"max_clics": 30', '"max_clics": 0'), **kw)
# registrado por nova_reales con nombre distinto al de la carpeta
import nova_reales  # noqa: E402

R_REG = repo(BASE / "otros" / "registrado")
subprocess.run(["git", "-C", str(R_REG), "remote", "add", "origin", "https://github.com/Foo/ClienteX.git"], check=True)
(R_REG / "qa.json").write_text(json.dumps(QA_BASE), encoding="utf-8")
(BASE / "proyectos" / "Cliente X").mkdir()
(BASE / "proyectos" / "Cliente X" / "qa.json").write_text(json.dumps(QA_BASE), encoding="utf-8")
nova_reales.registrar(R_REG, nombre="Cliente X")
prueba("registrado por nova_reales: bajar clics en <raiz>/qa.json -> deny", "deny", "replace_file_content",
       edita(R_REG / "qa.json", '"max_clics": 30', '"max_clics": 0'), **kw)
prueba("registrado (nombre 'Cliente X'): proyectos_dir/Cliente X/qa.json bajar clics -> deny", "deny", "replace_file_content",
       edita(BASE / "proyectos" / "Cliente X" / "qa.json", '"max_clics": 30', '"max_clics": 0'), **kw)

# ---------------------------------------------------------------- 4) auditorias y QA n2/n3
print("-- 4) auditorias y QA n2/n3 al cerrar")
SEG = f'& "{H.PYTHON_NOVA}" "{H.SEGURIDAD_SCRIPT}" "{R_CHAT}"'
AUD = f'& "{H.PYTHON_NOVA}" "{Path.home() / ".gemini" / "antigravity" / "herramientas" / "seguridad" / "nova_auditoria.py"}" "{R_CHAT}"'
N2 = f'& "{H.PYTHON_NOVA}" "{qa_py}" nivel2 --proyecto "{R_CHAT}" --parte api'
N3 = f'& "{H.PYTHON_NOVA}" "{qa_py}" nivel3 --proyecto "{R_CHAT}"'
N1 = f'& "{H.PYTHON_NOVA}" "{qa_py}" nivel1 --proyecto "{R_CHAT}"'
PED = "sigue con la pagina de contacto"
cv = f"{PREF}-aud1"
prueba("1a nova_seguridad.py en encargo normal -> libre", "nodeny", "run_command", cmd(SEG, R_CHAT), pedido=PED, conv=cv)
prueba("2a nova_seguridad.py, mismo mensaje -> deny", "deny", "run_command", cmd(SEG, R_CHAT), pedido=PED, conv=cv,
       motivo="AUDITORIA/QA N2-N3 AL CERRAR")
s = llamar("run_command", cmd(SEG, R_CHAT), pedido=PED, conv=cv)
chequea("  ...el mensaje dice cual ya paso y que solo nivel1", "seguridad" in s.get("reason", "") and "nivel1" in s.get("reason", ""),
        s.get("reason", "")[:200])
prueba("1a nova_auditoria.py (otro tipo) -> libre", "nodeny", "run_command", cmd(AUD, R_CHAT), pedido=PED, conv=cv)
prueba("2a nova_auditoria.py -> deny", "deny", "run_command", cmd(AUD, R_CHAT), pedido=PED, conv=cv)
prueba("1a qa.py nivel2 -> libre", "nodeny", "run_command", cmd(N2, R_CHAT), pedido=PED, conv=cv)
prueba("2a qa.py nivel2 -> deny", "deny", "run_command", cmd(N2, R_CHAT), pedido=PED, conv=cv)
prueba("1a qa.py nivel3 -> libre", "nodeny", "run_command", cmd(N3, R_CHAT), pedido=PED, conv=cv)
prueba("2a qa.py nivel3 -> deny", "deny", "run_command", cmd(N3, R_CHAT), pedido=PED, conv=cv)
for i in range(3):
    prueba(f"qa.py nivel1 (vez {i + 1}) -> siempre libre", "nodeny", "run_command", cmd(N1, R_CHAT), pedido=PED, conv=cv)
prueba("leer nova_seguridad.py con Get-Content no cuenta", "nodeny", "run_command",
       cmd(f'Get-Content "{H.SEGURIDAD_SCRIPT}" | Select-Object -First 5', R_CHAT), pedido=PED, conv=cv)
prueba("con 'audita' en el mensaje del usuario -> libre aunque ya se pasara", "nodeny", "run_command", cmd(SEG, R_CHAT),
       pedido="audita el proyecto", conv=cv)
prueba("con 'cierra' en el mensaje -> libre (repetida)", "nodeny", "run_command", cmd(SEG, R_CHAT), pedido="cierra el encargo", conv=cv)
prueba("con 'push' en el mensaje -> libre (qa n2)", "nodeny", "run_command", cmd(N2, R_CHAT), pedido="sube todo con push", conv=cv)
prueba("mensaje NUEVO del usuario: la primera vuelve a ser libre", "nodeny", "run_command", cmd(SEG, R_CHAT),
       pedido="ahora arregla el menu", conv=cv)
prueba("...y la segunda con ese mensaje, deny", "deny", "run_command", cmd(SEG, R_CHAT), pedido="ahora arregla el menu", conv=cv)
prueba("otra conversacion: la primera es libre", "nodeny", "run_command", cmd(SEG, R_CHAT), pedido=PED, conv=f"{PREF}-aud2")
prueba("sin conv no se cuenta (libre)", "nodeny", "run_command", cmd(N1, R_CHAT), pedido=PED, conv=f"{PREF}-aud3")
est = json.loads(H.ESTADO.read_text(encoding="utf-8"))
chequea("estado: claves auditn23:<conv> con sha1 del mensaje (no el texto)",
        est.get(f"auditn23:{cv}", {}).get("h") and PED not in json.dumps(est), est.get(f"auditn23:{cv}"))
# tope de claves
for i in range(40):
    H.marcar_auditoria(f"{PREF}-tope{i}", "m", ["seguridad"])
est = json.loads(H.ESTADO.read_text(encoding="utf-8"))
chequea("estado recortado a 30 claves auditn23", sum(k.startswith("auditn23:") for k in est) == 30,
        sum(k.startswith("auditn23:") for k in est))
# no interfiere con la puerta de auditoria (publicar): git push sigue yendo por sus reglas, no por el tope
s = llamar("run_command", cmd(f'git -C "{R_CHAT}" status', R_CHAT), pedido=PED, conv=cv)
chequea("comando git normal no se ve afectado", s.get("decision") != "deny", s)
chequea("puerta_auditoria sigue en su sitio (git push sin remoto: sin aviso de tope)",
        "AL CERRAR" not in H.regla_contenido("run_command", cmd(f'git -C "{R_CHAT}" push origin colaborador', R_CHAT),
                                             cv, "encargo", PED)[1])

# ---------------------------------------------------------------- 5) debilita(): unitarias
print("-- 5) debilita()")
D = C.debilita
V = {"nombre": "x", "explorar_clics": 1, "max_clics": 30, "vistas": ["a", "b"], "roles": [{"rol": "admin", "usuario": "u"}],
     "flujos": [{"nombre": "login", "pasos": 3}], "ignorar": ["/h"], "excluir_rutas": ["/x"], "saltar_login": False,
     "comprobaciones": {"a11y": True}, "comando": ["npm run dev"], "timeout": 30, "activo": True}


def mod(**kv):
    d = json.loads(json.dumps(V))
    d.update(kv)
    return d


casos = [
    ("igual no debilita", D(V, json.loads(json.dumps(V))) == []),
    ("viejo None (crear) libre", D(None, {"a": 1}) == [] and D(None, None) == []),
    ("borrar entero debilita", bool(D(V, None))),
    ("nuevo no dict (lista) debilita", D(V, [1]) == ["qa.json ilegible"]),
    ("nuevo ILEGIBLE debilita", D(V, C.parsear("{roto")) == ["qa.json ilegible"]),
    ("parsear acepta BOM y dict", C.parsear('\ufeff{"a":1}') == {"a": 1}),
    ("parsear lista -> ILEGIBLE", C.parsear("[1]") == C.ILEGIBLE),
    ("clave quitada debilita", any("falta flujos" in m for m in D(V, {k: v for k, v in V.items() if k != "flujos"}))),
    ("clave quitada anidada debilita", bool(D(V, mod(comprobaciones={})))),
    ("explorar_clics 1->0", any("explorar_clics" in m for m in D(V, mod(explorar_clics=0)))),
    ("max_clics 30->0", bool(D(V, mod(max_clics=0)))),
    ("max_clics 30->29", bool(D(V, mod(max_clics=29)))),
    ("max_clics sube libre", D(V, mod(max_clics=31)) == []),
    ("timeout (no es de pruebas) baja libre", D(V, mod(timeout=5)) == []),
    ("numero deja de ser numero debilita", bool(D(V, mod(max_clics="30")))),
    ("elemento de lista quitado (vistas)", bool(D(V, mod(vistas=["a"])))),
    ("lista vaciada", bool(D(V, mod(vistas=[]))))
    ,
    ("lista ampliada libre", D(V, mod(vistas=["a", "b", "c"])) == []),
    ("lista reordenada libre", D(V, mod(vistas=["b", "a"])) == []),
    ("rol (dict) quitado", bool(D(V, mod(roles=[])))),
    ("rol (dict) con otro campo cambiado (misma identidad) libre", D(V, mod(roles=[{"rol": "admin", "usuario": "v"}])) == []),
    ("flujo: pasos 3->1 debilita", bool(D(V, mod(flujos=[{"nombre": "login", "pasos": 1}])))),
    ("flujo: pasos 3->5 libre", D(V, mod(flujos=[{"nombre": "login", "pasos": 5}])) == []),
    ("flujo nuevo anadido libre", D(V, mod(flujos=[{"nombre": "login", "pasos": 3}, {"nombre": "pago", "pasos": 2}])) == []),
    ("bool true->false debilita", bool(D(V, mod(comprobaciones={"a11y": False})))),
    ("bool false->true libre (no invertida)", D(mod(activo=False), mod(activo=True)) == []),
    ("invertida: saltar_login false->true debilita", bool(D(V, mod(saltar_login=True)))),
    ("invertida: saltar_login true->false libre", D(mod(saltar_login=True), V) == []),
    ("invertida: anadir a ignorar debilita", bool(D(V, mod(ignorar=["/h", "/y"])))),
    ("invertida: quitar de ignorar libre", D(V, mod(ignorar=[])) == []),
    ("invertida: anadir a excluir_rutas debilita", bool(D(V, mod(excluir_rutas=["/x", "/y"])))),
    ("invertida: ignorar vacio -> con cosas debilita", bool(D(mod(ignorar=[]), mod(ignorar=["/z"])))),
    ("invertida numerica sube debilita", bool(D({"ignorar_max": 1}, {"ignorar_max": 2}))),
    ("invertida numerica baja libre", D({"ignorar_max": 2}, {"ignorar_max": 1}) == []),
    ("comando string cambiado libre", D(V, mod(comando=["pnpm dev"])) == []),
    ("comando (string suelto) cambiado libre", D({"comando": "a"}, {"comando": "b"}) == []),
    ("url cambiada libre", D({"url": "a"}, {"url": "b"}) == []),
    ("anadir claves nuevas libre", D(V, mod(nuevo={"a": [1, 2]}, otra=1)) == []),
    ("tipo cambia (lista -> string) debilita", bool(D(V, mod(vistas="a,b")))),
    ("tipo cambia (dict -> null) debilita", bool(D(V, mod(comprobaciones=None)))),
    ("viejo no dict: nada que debilitar", D([1], {"a": 1}) == []),
    ("maximo 6 motivos + resumen", len(D({f"vista{i}": 5 for i in range(10)}, {f"vista{i}": 0 for i in range(10)})) == 7),
    ("es_sello", C.es_sello("C:\\x\\.qa_sello.json") and C.es_sello(".qa_sello_n2.json") and not C.es_sello("qa_sello.json")
     and not C.es_sello("x.qa_sello.json")),
    ("es_qa_json", C.es_qa_json("C:\\p\\qa.json") and C.es_qa_json("QA.JSON") and not C.es_qa_json("qa.json.bak")),
    ("aplicar_edicion: reemplaza la primera ocurrencia", C.aplicar_edicion("a a", [("a", "b")]) == "b a"),
    ("aplicar_edicion: viejo ausente -> None", C.aplicar_edicion("a", [("z", "b")]) is None),
    ("aplicar_edicion: viejo vacio + lineas -> None", C.aplicar_edicion("a", [("", "b")], True) is None),
    ("tipos_auditoria: ejecutar", C.tipos_auditoria('& "py.exe" "x\\nova_seguridad.py" p') == ["seguridad"]),
    ("tipos_auditoria: leer no cuenta", C.tipos_auditoria('rg x nova_seguridad.py') == [] and
     C.tipos_auditoria('cat nova_auditoria.py | python -c "1"') == []),
    ("tipos_auditoria: nivel2/3", C.tipos_auditoria('python qa.py nivel2 --parte a; python nivel3.py x') == ["qa-n2", "qa-n3"]),
    ("tipos_auditoria: nivel1 no", C.tipos_auditoria('python qa.py nivel1 --proyecto x') == []),
    ("pide_cierre", C.pide_cierre("Audita esto") and C.pide_cierre("publica ya") and not C.pide_cierre("revisa el menu") and
     not C.pide_cierre("sigue con el menu")),
]
for nombre, cond in casos:
    chequea(nombre, cond)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
