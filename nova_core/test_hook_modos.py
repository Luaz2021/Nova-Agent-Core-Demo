"""20/12 (Claude, modos de trabajo): pruebas de los MODOS (nova_reales.modo_de/fijar_modo/perfil_de + CLI), de
nova_capas.afirma_modo / freno por modo / mensaje del freno (punto 14) / faltas_capas_existente, de los avisos de turno
(aviso_capas sin repetir, aviso_modo, no_git una vez) y del FRENO TICKET de nova_hook.py.
Repos git temporales; NOVA_REALES_PATH y NOVA_QA_PROYECTOS temporales; estado de turno y telemetria aislados.
Ejecutar: python test_hook_modos.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import contextlib
import sys as _s
_s.stdout.reconfigure(encoding="utf-8", errors="replace")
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
BASE = Path(tempfile.mkdtemp(prefix="nova_modos_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
_os_tp.environ["NOVA_QA_PROYECTOS"] = str(BASE / "proyectos")
_os_tp.environ.pop("NOVA_AGENTE_EXTERNO", None)
(BASE / "proyectos").mkdir()
sys.path.insert(0, str(AQUI))

spec = importlib.util.spec_from_file_location("nova_hook_modos", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
import nova_capas as K  # noqa: E402
import nova_hook_turno as HT  # noqa: E402
import nova_reales as R  # noqa: E402

EVENTOS: list = []
HT.apuntar = EVENTOS.append
HT.ESTADO = BASE / "turno_estado.json"
HT.MODO_NOVA = BASE / "modo_turno.json"
HT.AUTORIZA_CODIGO = BASE / "autoriza_turno.json"
HT.DOCTOR_ESTADO = BASE / "doctor_no_existe.json"
HT.SYNC_AVISO = BASE / "sync_no_existe.json"
HT.SYNC_ESTADO = BASE / "sync_estado_no_existe.json"
HT.REGISTRO = BASE / "telemetria_turno.jsonl"

CONFIG = BASE / "config.json"
CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": True, "proyectos_reales": []}), encoding="utf-8")
H.CONFIG = CONFIG
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "telemetria.jsonl"
H.MODO_NOVA = BASE / "modo.json"
H.AUTORIZA_CODIGO = BASE / "autoriza.json"
H._CACHE_REAL.clear()

OTRO_WS = BASE / "otro_ws"
OTRO_WS.mkdir()
PREF = "prueba-modos-" + uuid.uuid4().hex[:6]
n_conv = n_rep = 0
total = ok = 0


def git(carpeta, *a):
    subprocess.run(["git", "-C", str(carpeta), "-c", "user.name=t", "-c", "user.email=t@t.t", *a],
                   check=True, capture_output=True)


def repo(remoto=None, nombre=None, bajo="otros"):
    """Repo git temporal (con un a.txt) y, si se pide, remoto origin."""
    global n_rep
    n_rep += 1
    r = BASE / bajo / f"p{n_rep}" / (nombre or f"repo{n_rep}")
    r.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "colaborador", str(r)], check=True)
    (r / "a.txt").write_text("x\n", encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "init")
    if remoto:
        git(r, "remote", "add", "origin", remoto)
    return r


def con_codigo(r, n=4):
    (r / "src").mkdir(exist_ok=True)
    for i in range(n):
        (r / "src" / f"m{i}.py").write_text(f"v{i} = {i}\n", encoding="utf-8")
    return r


def doc(r, rel, txt="# doc\n"):
    p = r / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")
    return p


def chequea(nombre, bien, extra=""):
    global total, ok
    total += 1
    ok += bool(bien)
    print(("OK  " if bien else "MAL "), nombre, "" if bien else f"| {extra}")


def reset_registro():
    f = Path(_os_tp.environ["NOVA_REALES_PATH"])
    if f.exists():
        f.unlink()
    R._CACHE["mtime"] = None


def llamar(tool, args, ws=None, perm=False, conv=None):
    global n_conv
    if conv is None:
        n_conv += 1
        conv = f"{PREF}-{n_conv}"
    if perm:
        H.AUTORIZA_CODIGO.write_text(json.dumps({"protegido:" + conv: time.time()}), encoding="utf-8")
    elif H.AUTORIZA_CODIGO.exists():
        H.AUTORIZA_CODIGO.unlink()
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv,
         "workspacePaths": [str(ws or OTRO_WS)], "lastUserInput": "", "transcriptPath": ""}
    H._CACHE_REAL.clear()
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        sys.stdin = sys.__stdin__
    return json.loads(buf.getvalue())


def prueba(nombre, quiero, tool, args, motivo="", **kw):
    s = llamar(tool, args, **kw)
    dec, razon = s.get("decision", ""), s.get("reason", "")
    if quiero == "deny":
        bien = dec == "deny" and all(m.strip().lower() in razon.lower() for m in motivo.split("&&") if m.strip())
    else:
        bien = dec != "deny"
    chequea(nombre, bien, f"{dec} | {razon[:300]}")
    return s


def escribe(ruta, txt="x\n"):
    return {"TargetFile": str(ruta), "CodeContent": txt}


def edita(ruta, viejo, nuevo):
    return {"TargetFile": str(ruta), "ReplacementChunks": [{"TargetContent": viejo, "ReplacementContent": nuevo}]}


def datos(msg, ws, conv="conv-modos-1", inv=0):
    return {"lastUserInput": msg, "workspacePaths": [f"file:///{str(ws).replace(chr(92), '/')}"] if ws else [],
            "conversationId": conv, "invocationNum": inv}


def lee(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


def cli(*args):
    env = dict(_os_tp.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, str(AQUI / "nova_reales.py"), *args], capture_output=True, text=True,
                       encoding="utf-8", env=env)
    return p.returncode, p.stdout.strip()


REG = _os_tp.environ["NOVA_REALES_PATH"]

# ================================================================= A) modo_de por defecto, modos, perfil
print("-- A) modo_de / fijar_modo / perfil_de")
chequea("A0 constantes", R.MODOS == ("nuevo", "propio_en_marcha", "repo_compartido", "ticket", "arreglo_urgente", "prueba")
        and R.MODOS_EXISTENTE == ("propio_en_marcha", "repo_compartido", "ticket", "arreglo_urgente"))
reset_registro()
r = repo("https://github.com/usuario-prueba/mio")
R.registrar(r, tipo="propio")
chequea("A1 tipo propio -> propio_en_marcha", R.modo_de(r) == "propio_en_marcha", R.modo_de(r))
chequea("A1 modo_de desde una subcarpeta del repo", R.modo_de(r / "src" / "x.py") == "propio_en_marcha")
r = repo("https://github.com/cliente/web")
R.registrar(r, tipo="trabajo")
chequea("A2 tipo trabajo -> ticket", R.modo_de(r) == "ticket", R.modo_de(r))
r = repo("https://github.com/cliente/vacio")
R.registrar(r, tipo="cliente")
chequea("A3 cliente sin codigo -> nuevo", R.modo_de(r) == "nuevo", R.modo_de(r))
con_codigo(r)
chequea("A3 cliente con codigo (ya tiene historia) -> propio_en_marcha", R.modo_de(r) == "propio_en_marcha", R.modo_de(r))
r = repo("https://github.com/cliente/otro")
R.registrar(r, tipo="propio", modo="ticket")
chequea("A4 modo explicito del registro gana al tipo", R.modo_de(r) == "ticket", R.modo_de(r))
chequea("A4 el json guarda el modo en la entrada", any(x.get("modo") == "ticket" for x in lee(REG)["repos"]))
r = repo("https://github.com/cliente/modoinvalido")
R.registrar(r, tipo="propio", modo="inventado")
chequea("A4 modo invalido en registrar: no se guarda",
        "modo" not in next(x for x in lee(REG)["repos"] if x["repo"].endswith("modoinvalido")))
r = repo("https://github.com/tercero/lib")
chequea("A5 sin registrar ni modos -> ''", R.modo_de(r) == "" and R.es_real(r) == "")
ok_m, txt = R.fijar_modo(r, "ticket")
chequea("A5 fijar_modo en no registrado -> True", ok_m, txt)
chequea("A5 modo_de lo ve", R.modo_de(r) == "ticket", R.modo_de(r))
chequea("A5 'modos' NO hace real (es_real y es_real_estricto)", R.es_real(r) == "" and R.es_real_estricto(r) == "")
j = lee(REG)
e = next(x for x in j["modos"] if x["repo"] == "github.com/tercero/lib")
chequea("A5 entrada en modos con repo/modo/desde/origen", e["modo"] == "ticket" and e["origen"] == "usuario" and e["desde"], e)
chequea("A5 repos de real no cambia", all(x["repo"] != "github.com/tercero/lib" for x in j["repos"]))
ok_m, txt = R.fijar_modo(r, "ticket")
chequea("A5 mismo modo otra vez -> False 'ya era'", (not ok_m) and "ya era" in txt, txt)
ok_m, txt = R.fijar_modo(r, "prueba")
chequea("A5 cambiar el modo actualiza (sin duplicar)", ok_m and R.modo_de(r) == "prueba" and
        len([x for x in lee(REG)["modos"] if x["repo"] == "github.com/tercero/lib"]) == 1)
ok_m, txt = R.fijar_modo(r, "inventado")
chequea("A5 modo invalido -> False", not ok_m and R.modo_de(r) == "prueba", txt)
ok_m, txt = R.fijar_modo(BASE, "ticket")
chequea("A5 carpeta no repo -> False", not ok_m, txt)
r = repo("https://github.com/usuario-prueba/reg2")
R.registrar(r, tipo="propio")
ok_m, txt = R.fijar_modo(r, "repo_compartido")
j = lee(REG)
chequea("A6 fijar_modo en registrado: escribe en su entrada y no en modos",
        ok_m and next(x for x in j["repos"] if x["repo"].endswith("/reg2"))["modo"] == "repo_compartido"
        and not any(x.get("repo", "").endswith("/reg2") for x in j.get("modos", [])), j)
chequea("A6 sigue siendo real", bool(R.es_real(r)))
# repo sin remoto (rutas)
r = repo()
R.registrar(r, tipo="trabajo")
chequea("A7 sin remoto registrado por ruta: trabajo -> ticket", R.modo_de(r) == "ticket", R.modo_de(r))
ok_m, txt = R.fijar_modo(r, "arreglo_urgente")
chequea("A7 fijar_modo en ruta registrada", ok_m and R.modo_de(r) == "arreglo_urgente" and bool(R.es_real(r)), txt)
r = repo()
R.fijar_modo(r, "ticket")
chequea("A7 sin remoto y no registrado: modos por ruta, no real", R.modo_de(r) == "ticket" and R.es_real(r) == "")
# perfil
r = repo("https://github.com/usuario-prueba/perfil")
R.registrar(r, tipo="propio")
p = R.perfil_de(r)
chequea("A8 perfil registrado por tipo", p["real"] and p["tipo"] == "propio" and p["modo"] == "propio_en_marcha"
        and p["modo_origen"] == "tipo" and p["raiz"] == str(r), p)
R.fijar_modo(r, "ticket")
chequea("A8 perfil con modo del registro", R.perfil_de(r)["modo_origen"] == "registro" and R.perfil_de(r)["modo"] == "ticket")
r = repo("https://github.com/tercero/perfil2")
R.fijar_modo(r, "prueba")
p = R.perfil_de(r)
chequea("A8 perfil de modos: no real, origen frase", (not p["real"]) and p["modo_origen"] == "frase" and p["modo"] == "prueba", p)
p = R.perfil_de(repo("https://github.com/tercero/perfil3"))
chequea("A8 perfil sin nada", p["modo"] == "" and p["modo_origen"] == "" and not p["real"], p)
chequea("A8 perfil fuera de repo", R.perfil_de(BASE)["raiz"] == "" and R.modo_de(BASE) == "")
# cache por mtime: otra escritura externa se ve
r = repo("https://github.com/tercero/cache")
R.fijar_modo(r, "ticket")
f = Path(REG)
j = lee(f)
for x in j["modos"]:
    if x.get("repo") == "github.com/tercero/cache":
        x["modo"] = "prueba"
time.sleep(0.02)
f.write_text(json.dumps(j), encoding="utf-8")
chequea("A9 cache por mtime: cambio externo del json visible", R.modo_de(r) == "prueba", R.modo_de(r))
# _leer conserva modos y _escribir conserva CRLF y el salto final
reset_registro()
f = Path(REG)
f.write_bytes(b'{\r\n "repos": [],\r\n "rutas": [],\r\n "modos": [\r\n  {"repo": "github.com/a/b", "modo": "ticket"}\r\n ]\r\n}\r\n')
r = repo("https://github.com/usuario-prueba/crlf")
R.registrar(r, tipo="propio")
b = f.read_bytes()
chequea("A10 _escribir conserva CRLF y salto final", b.count(b"\r\n") == b.count(b"\n") and b.endswith(b"\r\n"), b[-40:])
chequea("A10 registrar conserva la clave modos", lee(f)["modos"][0]["repo"] == "github.com/a/b")
f.write_bytes(b'{\n "repos": [],\n "rutas": []\n}')
R._CACHE["mtime"] = None
R.fijar_modo(r, "ticket")
b = f.read_bytes()
chequea("A10 archivo LF sin salto final: se queda igual", b"\r\n" not in b and not b.endswith(b"\n"), b[-20:])
# CLI
reset_registro()
r = repo("https://github.com/usuario-prueba/clirepo")
rc, out = cli("marca", str(r), "--tipo", "cliente", "--modo", "ticket")
chequea("A11 CLI marca --modo", rc == 0 and R.modo_de(r) == "ticket", (rc, out))
rc, out = cli("modo", str(r))
chequea("A11 CLI modo <ruta> lo muestra", rc == 0 and "ticket" in out and "registro" in out, (rc, out))
rc, out = cli("modo", str(r), "prueba")
chequea("A11 CLI modo <ruta> <modo> lo fija", rc == 0 and R.modo_de(r) == "prueba", (rc, out))
rc, out = cli("modo", str(r), "raro")
chequea("A11 CLI modo invalido -> error", rc != 0 and R.modo_de(r) == "prueba", (rc, out))
rc, out = cli("marca", str(r), "--modo", "raro")
chequea("A11 CLI marca con modo invalido -> error", rc == 2, (rc, out))
rc, out = cli("marca", str(r), "--modo", "nuevo")
chequea("A11 CLI marca de un repo ya registrado con --modo cambia el modo", rc == 0 and R.modo_de(r) == "nuevo", (rc, out))
rc, out = cli("lista")
chequea("A11 CLI lista muestra el modo efectivo", "modo: nuevo" in out, out)
r2 = repo("https://github.com/tercero/clisuelto")
rc, out = cli("modo", str(r2), "ticket")
rc2, out2 = cli("lista")
chequea("A11 CLI modo en no registrado -> modos y lista lo ensena aparte",
        rc == 0 and "no real" in out2 and R.es_real(r2) == "", (out, out2))
rc, out = cli("modo", str(repo("https://github.com/tercero/sinmodo")))
chequea("A11 CLI modo sin modo fijado -> '(sin modo)'", "(sin modo)" in out, (rc, out))

# ================================================================= B) afirma_modo
print("-- B) afirma_modo")
POS = {"ticket": ["modo ticket", "Es un ticket", "vale, es un ticket del cliente", "trabaja en modo ticket"],
       "nuevo": ["proyecto nuevo", "Es un proyecto nuevo", "modo nuevo"],
       "propio_en_marcha": ["modo propio", "es mío y está en producción", "propio en marcha", "Modo propio, por favor"],
       "repo_compartido": ["repo compartido", "modo compartido"],
       "arreglo_urgente": ["arreglo urgente", "modo urgente"],
       "prueba": ["modo prueba", "es una prueba", "Modo Prueba"]}
for modo, frases in POS.items():
    chequea(f"B1 afirma_modo -> {modo}", all(K.afirma_modo(f) == modo for f in frases),
            [(f, K.afirma_modo(f)) for f in frases])
NEG = ["no es un proyecto nuevo", "¿es modo ticket?", "no es modo ticket", "un ticket de soporte", "el ticket está abierto",
       "¿es un ticket?", "todavía no es una prueba", "hablemos del modo", "", "tengo un proyecto", "nunca modo propio",
       "la prueba del modo de pago"]
chequea("B2 negaciones, preguntas y frases sueltas -> ''", all(K.afirma_modo(f) == "" for f in NEG),
        [(f, K.afirma_modo(f)) for f in NEG if K.afirma_modo(f)])
chequea("B3 correccion: gana la ultima afirmacion", K.afirma_modo("modo propio. Mejor, modo ticket") == "ticket")
chequea("B3 'no modo propio, modo ticket' -> ticket", K.afirma_modo("no, modo propio no; modo ticket") == "ticket",
        K.afirma_modo("no, modo propio no; modo ticket"))

# ================================================================= C) freno de capas por modo + mensaje (punto 14)
print("-- C) freno de capas por modo")
QA = {"nombre": "Real", "explorar_clics": 1, "max_clics": 30, "vistas": ["inicio"], "roles": ["admin"], "ignorar": ["/health"],
      "comprobaciones": {"a11y": True}, "comando": "npm run dev", "url": "http://localhost:3000", "tamano": "M"}


def real_m(modo=None, tipo="cliente", existente=True):
    """Proyecto M registrado como real (modo fijado si se pide), con codigo si existente."""
    r = repo(f"https://github.com/cliente/p{n_rep + 1}")
    (r / "qa.json").write_text(json.dumps(QA, indent=2), encoding="utf-8")
    if existente:
        con_codigo(r)
    R.registrar(r, tipo=tipo, modo=modo or "")
    return r


def nuevo_py(r):
    return escribe(r / "src" / "nuevo.py", "x = 1\n")


for modo in ("propio_en_marcha", "repo_compartido", "ticket", "arreglo_urgente", "prueba"):
    r = real_m(modo)
    chequea(f"C1 {modo}: K.freno vacio", K.freno(r) == "", K.freno(r))
    prueba(f"C1 {modo}: codigo nuevo sin PRD/ARQ/anteproyecto -> no frena", "nodeny", "write_to_file", nuevo_py(r))
    prueba(f"C1 {modo}: editar codigo existente sin capas -> no frena", "nodeny", "replace_file_content",
           edita(r / "src" / "m0.py", "v0 = 0\n", "v0 = 10\n"))
r = real_m("nuevo", existente=False)
chequea("C2 nuevo: freno de capas como hoy", "CAPAS 01-02" in K.freno(r), K.freno(r))
prueba("C2 nuevo: codigo nuevo -> deny", "deny", "write_to_file", nuevo_py(r), "CAPAS 01-02")
r = real_m("nuevo")
prueba("C2 nuevo (aunque tenga codigo): codigo nuevo -> deny", "deny", "write_to_file", nuevo_py(r), "CAPAS 01-02")
prueba("C2 nuevo con codigo: arreglo por trozos sigue libre (hoy)", "nodeny", "replace_file_content",
       edita(r / "src" / "m0.py", "v0 = 0\n", "v0 = 10\n"))
r = real_m()  # cliente con codigo: propio_en_marcha por defecto
chequea("C3 cliente con historia (sin modo) no frena", R.modo_de(r) == "propio_en_marcha" and K.freno(r) == "")
r = real_m(existente=False)
chequea("C3 cliente vacio (sin modo) = nuevo: frena", R.modo_de(r) == "nuevo" and "CAPAS 01-02" in K.freno(r), K.freno(r))
r = real_m("propio_en_marcha")
chequea("C4 freno(modo=...) explicito manda sobre el registro",
        "CAPAS 01-02" in K.freno(r, modo="nuevo") and K.freno(r, modo="ticket") == "")
chequea("C4 freno(modo='') frena como hoy", "CAPAS 01-02" in K.freno(r, modo=""))
# no registrado ni en modos: '' -> como hoy
r = repo("https://github.com/cliente/sinregistro")
(r / "qa.json").write_text(json.dumps(QA), encoding="utf-8")
con_codigo(r)
chequea("C5 sin modo conocido: frena como hoy", "CAPAS 01-02" in K.freno(r), K.freno(r))
R.fijar_modo(r, "ticket")
chequea("C5 con modo fijado en modos: no frena", K.freno(r) == "")
# punto 14: el mensaje pide solo lo que falta
r = repo("https://github.com/cliente/p14")
(r / "qa.json").write_text(json.dumps(QA), encoding="utf-8")
con_codigo(r)
m = K.freno(r, modo="nuevo")
chequea("C6 existente sin PRD: pide reconstruir y aprobar el PRD",
        "arquitectura.py --existente" in m and "apruebo el PRD" in m and "PRD corto" in m, m)
doc(r, "docs/01-PRD.md", "# PRD\n")
K.sellar_prd(r)
m = K.freno(r, modo="nuevo")
chequea("C6 PRD aprobado y vigente: NO menciona 'apruebo el PRD'", "apruebo el PRD" not in m and "PRD corto" not in m, m)
chequea("C6 sigue pidiendo ARQUITECTURA.md y el anteproyecto",
        "arquitectura.py --existente" in m and "apruebo el anteproyecto" in m, m)
doc(r, "ARQUITECTURA.md", "# arq\n")
m = K.freno(r, modo="nuevo")
chequea("C6 ARQUITECTURA.md existe: no pide reconstruirla ni diagnostico",
        "arquitectura.py" not in m and "diagnostico_capas" not in m, m)
chequea("C6 solo falta el anteproyecto: menciona su aprobacion", "apruebo el anteproyecto" in m and "apruebo el PRD" not in m, m)
doc(r, "docs/01-PRD.md", "# PRD cambiado\n")
m = K.freno(r, modo="nuevo")
chequea("C6 PRD cambiado: vuelve a pedir 'apruebo el PRD'", "apruebo el PRD" in m, m)
K.sellar_prd(r)
sys.path.insert(0, str(AQUI.parent / "antigravity" / "herramientas" / "construccion"))
import test_anteproyecto as TA  # noqa: E402
doc(r, "docs/ANTEPROYECTO.md", TA.doc_completo("M"))
K.anteproyecto().sellar(r, "c")
chequea("C6 todo sellado: sin freno", K.freno(r, modo="nuevo") == "", K.freno(r, modo="nuevo"))
r = repo("https://github.com/cliente/p14b")
(r / "qa.json").write_text(json.dumps(QA), encoding="utf-8")
m = K.freno(r, modo="nuevo")
chequea("C7 proyecto nuevo sin nada: pide documentos y las dos aprobaciones",
        "Sigue con los documentos" in m and "apruebo el PRD" in m and "apruebo el anteproyecto" in m, m)
doc(r, "docs/01-PRD.md", "# PRD\n")
doc(r, "ARQUITECTURA.md", "# a\n")
K.sellar_prd(r)
m = K.freno(r, modo="nuevo")
chequea("C7 nuevo con PRD aprobado y ARQ: no repite PRD", "apruebo el PRD" not in m and "apruebo el anteproyecto" in m, m)

# faltas_capas_existente
r = repo("https://github.com/cliente/faltas")
(r / "qa.json").write_text(json.dumps(QA), encoding="utf-8")
sin = K.faltas_capas_existente(r)
chequea("C8 sin capas.json: resumen de faltas()", "01 PRD" in sin and "02 ARQUITECTURA" in sin and "02 anteproyecto" in sin, sin)
chequea("C8 hay_capas_json False", K.hay_capas_json(r) is False)
doc(r, "docs/01-PRD.md", "# PRD\n")
K.sellar_prd(r)
doc(r, "ARQUITECTURA.md", "# a\n")
chequea("C8 resumen sin PRD ni ARQ", K.faltas_capas_existente(r) == ["02 anteproyecto"], K.faltas_capas_existente(r))
_orig = K._leer_capas
K._leer_capas = lambda raiz: {"capas": {"01": {"estado": "heredada"}, "02": {"estado": "pendiente"},
                                         "03": {"estado": "hecha"}, "05": {"estado": "pendiente"},
                                         "06": {"estado": "no_aplica"}}}
chequea("C8 con capas.json: las pendientes con su nombre",
        K.faltas_capas_existente(r) == ["02 arquitectura", "05 despliegue"], K.faltas_capas_existente(r))
chequea("C8 hay_capas_json True", K.hay_capas_json(r) is True)
K._leer_capas = _orig

# ================================================================= D) aviso_capas sin repetir
print("-- D) aviso_capas sin repeticion")
r = repo("https://github.com/cliente/dedupe")
doc(r, "docs/01-PRD.md", "# PRD\n")
salidas = [HT.aviso_capas(datos("apruebo el PRD", r, conv="conv-d", inv=i)) for i in range(10)]
chequea("D1 'apruebo el PRD' y 10 invocaciones -> 1 inyeccion (la primera)",
        sum(1 for s in salidas if s) == 1 and salidas[0], [bool(s) for s in salidas])
chequea("D1 el sello se escribio y vale", K.estado_prd(r) == "")
salidas = [HT.aviso_capas(datos("apruebo el PRD", r, conv="conv-d", inv=i)) for i in range(3)]
chequea("D2 sello ya vigente: invocacion 0 avisa (como hoy), el resto no",
        bool(salidas[0]) and not salidas[1] and not salidas[2], salidas)
(r / "qa.json").write_text(json.dumps({"nombre": "x"}), encoding="utf-8")
out = HT.aviso_capas(datos("tamaño L", r, conv="conv-d", inv=4))
chequea("D3 invocacion > 0 pero accion nueva (tamano) -> si avisa", "L" in out and lee(r / "qa.json")["tamano"] == "L", out)
out = HT.aviso_capas(datos("tamaño L", r, conv="conv-d", inv=5))
chequea("D3 mismo tamano otra vez en invocacion > 0 -> nada", out == "", out)
doc(r, "docs/01-PRD.md", "# PRD v2\n")
out = HT.aviso_capas(datos("apruebo el PRD", r, conv="conv-d", inv=7))
chequea("D4 PRD cambiado y reaprobado en invocacion > 0 -> avisa (algo nuevo)", bool(out) and K.estado_prd(r) == "", out)
sin_git = BASE / "sin_git"
sin_git.mkdir()
chequea("D5 sin repo: inv 0 avisa, inv 3 no",
        bool(HT.aviso_capas(datos("tamaño M", sin_git, inv=0))) and HT.aviso_capas(datos("tamaño M", sin_git, inv=3)) == "")

# ================================================================= E) aviso_modo
print("-- E) aviso_modo")
reset_registro()
r = repo("https://github.com/tercero/cliente-x", nombre="cliente-x")
con_codigo(r)
out = HT.aviso_modo_trabajo(datos("es un ticket", r, conv="conv-e1"))
chequea("E1 frase fija el modo: una linea [MODO]",
        out.startswith("[MODO] cliente-x: ticket (lo ha dicho el usuario)") and "\n" not in out, out)
chequea("E1 guardado en modos y no real", R.modo_de(r) == "ticket" and R.es_real(r) == "")
out2 = HT.aviso_modo_trabajo(datos("es un ticket", r, conv="conv-e1", inv=3))
chequea("E1 misma frase en invocacion > 0 sin cambio -> nada", out2 == "", out2)
out3 = HT.aviso_modo_trabajo(datos("mejor modo propio", r, conv="conv-e1", inv=3))
chequea("E1 cambio de modo en invocacion > 0 -> avisa", "propio_en_marcha" in out3 and R.modo_de(r) == "propio_en_marcha", out3)
out = HT.aviso_modo_trabajo(datos("¿es modo ticket?", r, conv="conv-e1x"))
chequea("E1 pregunta no fija nada", R.modo_de(r) == "propio_en_marcha" and "lo ha dicho" not in out, out)
out = HT.aviso_modo_trabajo(datos("modo ticket", sin_git, conv="conv-e2"))
chequea("E2 frase sin repo: lo dice en una linea", "no es un repo git" in out and "\n" not in out, out)
# pregunta una vez por conversacion y repo
reset_registro()
r = repo("https://github.com/tercero/desconocido", nombre="desconocido")
con_codigo(r)
out = HT.aviso_modo_trabajo(datos("arregla el boton", r, conv="conv-e3"))
chequea("E3 repo sin modo: pregunta",
        "[MODO] desconocido: no sé en qué modo trabajar" in out and "No montes capas hasta saberlo" in out, out)
chequea("E3 propone modo ticket (con codigo y remoto de otro dueno)", "propón modo ticket" in out, out)
chequea("E3 una linea", "\n" not in out, out)
out = HT.aviso_modo_trabajo(datos("sigue", r, conv="conv-e3"))
chequea("E3 la misma conversacion no repite", out == "", out)
out = HT.aviso_modo_trabajo(datos("otra cosa", r, conv="conv-e3", inv=0))
chequea("E3 ni en otro mensaje (invocacion 0) de la misma conversacion", out == "", out)
out = HT.aviso_modo_trabajo(datos("arregla el boton", r, conv="conv-e3b"))
chequea("E3 otra conversacion: vuelve a preguntar", "no sé en qué modo" in out, out)
out = HT.aviso_modo_trabajo(datos("arregla el boton", r, conv="conv-e3c", inv=2))
chequea("E3 invocacion > 0 no pregunta", out == "", out)
# propuestas
r1 = repo(None, nombre="vacio")
r2 = repo(None, nombre="conc")
con_codigo(r2)
r3 = repo("https://github.com/usuario-prueba/suyo", nombre="suyo")
con_codigo(r3)
r4 = repo("https://github.com/tercero/zp", nombre="zp", bajo="zona_pruebas")
con_codigo(r4)
r5 = repo("https://github.com/tercero/tmp", nombre="tmp", bajo="temporal")
chequea("E4 propuesta: sin codigo -> nuevo", HT.propuesta_modo(r1) == "nuevo", HT.propuesta_modo(r1))
chequea("E4 propuesta: con codigo y sin remoto -> propio_en_marcha", HT.propuesta_modo(r2) == "propio_en_marcha", HT.propuesta_modo(r2))
chequea("E4 propuesta: con codigo y remoto propio -> propio_en_marcha", HT.propuesta_modo(r3) == "propio_en_marcha", HT.propuesta_modo(r3))
chequea("E4 propuesta: con codigo y remoto de otro -> ticket", HT.propuesta_modo(r) == "ticket", HT.propuesta_modo(r))
chequea("E4 propuesta: zona_pruebas -> prueba", HT.propuesta_modo(r4) == "prueba", HT.propuesta_modo(r4))
chequea("E4 propuesta: temporal -> prueba", HT.propuesta_modo(r5) == "prueba", HT.propuesta_modo(r5))
out = HT.aviso_modo_trabajo(datos("hola", r1, conv="conv-e4"))
chequea("E4 la pregunta lleva la propuesta del repo vacio", "propón proyecto nuevo" in out, out)
# existente
reset_registro()
r = repo("https://github.com/usuario-prueba/enmarcha", nombre="enmarcha")
con_codigo(r)
(r / "qa.json").write_text(json.dumps(QA), encoding="utf-8")
R.registrar(r, tipo="propio")
out = HT.aviso_modo_trabajo(datos("mira esto", r, conv="conv-e5"))
chequea("E5 modo existente: una linea con modo", out.startswith("[MODO] enmarcha: propio_en_marcha.") and "\n" not in out, out)
chequea("E5 lista capas que faltan, NO se montan ni frenan",
        "Capas que faltan: 01 PRD, 02 ARQUITECTURA, 02 anteproyecto" in out
        and "NO se montan ni frenan; solo si el usuario lo pide" in out and "Haz solo el encargo." in out, out)
chequea("E5 sin capas.json anade el inventario",
        "diagnostico_capas.py" in out and "--guardar (una vez)" in out and "<NOVA_HOME>" in out, out)
out = HT.aviso_modo_trabajo(datos("mira esto", r, conv="conv-e5"))
chequea("E5 una vez por conversacion y repo", out == "", out)
K._leer_capas = lambda raiz: {"capas": {"01": {"estado": "heredada"}, "02": {"estado": "pendiente"}}}
out = HT.aviso_modo_trabajo(datos("mira esto", r, conv="conv-e5b"))
chequea("E5 con capas.json: capas pendientes y sin inventario", "Capas que faltan: 02 arquitectura" in out and "Inventario" not in out, out)
K._leer_capas = lambda raiz: {"capas": {"01": {"estado": "heredada"}}}  # 22/12: "hecha" sin sello pasaria a "revisar"
out = HT.aviso_modo_trabajo(datos("mira esto", r, conv="conv-e5c"))
chequea("E5 si no falta nada: sin la parte de capas",
        "Capas que faltan" not in out and out.startswith("[MODO] enmarcha: propio_en_marcha."), out)
K._leer_capas = _orig
for modo in ("ticket", "repo_compartido", "arreglo_urgente"):
    R.fijar_modo(r, modo)
    out = HT.aviso_modo_trabajo(datos("x", r, conv=f"conv-e6-{modo}"))
    chequea(f"E6 modo {modo} tambien avisa", out.startswith(f"[MODO] enmarcha: {modo}."), out)
R.fijar_modo(r, "nuevo")
chequea("E7 modo nuevo: nada", HT.aviso_modo_trabajo(datos("x", r, conv="conv-e7")) == "")
R.fijar_modo(r, "prueba")
chequea("E7 modo prueba: nada", HT.aviso_modo_trabajo(datos("x", r, conv="conv-e7b")) == "")
chequea("E7 sin workspace: nada", HT.aviso_modo_trabajo(datos("x", None, conv="conv-e7c")) == "")
chequea("E7 carpeta sin repo: nada", HT.aviso_modo_trabajo(datos("x", OTRO_WS, conv="conv-e7d")) == "")
home = Path.home()
chequea("E7 .gemini y nova_core (zona prohibida): nada", HT.aviso_modo_trabajo(datos("x", home / ".gemini", conv="conv-e7e")) == ""
        and HT.aviso_modo_trabajo(datos("x", AQUI, conv="conv-e7f")) == "")
# punto 10: no_git una vez por conversacion
n1 = HT.aviso_proyecto_real(datos("es proyecto real", sin_git, conv="conv-pr"))
n2 = HT.aviso_proyecto_real(datos("es proyecto real", sin_git, conv="conv-pr"))
n3 = HT.aviso_proyecto_real(datos("es proyecto real", sin_git, conv="conv-pr2"))
chequea("E8 no_git: una vez por conversacion", "no es un repo git" in n1 and n2 == "" and "no es un repo git" in n3, (n1, n2, n3))
# integracion con pre()
reset_registro()
r = repo("https://github.com/tercero/integra", nombre="integra")
con_codigo(r)
d = {"conversationId": "prueba-modos-pre-1", "lastUserInput": "hola", "invocationNum": 0, "workspacePaths": [str(r)]}
out = HT.pre(d)
txt = "\n".join(p["systemMessage"]["systemMessage"] for p in out.get("injectSteps", []))
chequea("E9 pre() inyecta la pregunta de modo", "[MODO] integra: no sé en qué modo trabajar" in txt, txt[:300])
d2 = dict(d, lastUserInput="y ahora?")
txt2 = "\n".join(p["systemMessage"]["systemMessage"] for p in HT.pre(d2).get("injectSteps", []))
chequea("E9 pre() no la repite", "[MODO] integra" not in txt2, txt2[:300])
d3 = dict(d, lastUserInput="modo ticket")
txt3 = "\n".join(p["systemMessage"]["systemMessage"] for p in HT.pre(d3).get("injectSteps", []))
chequea("E9 pre() con la frase fija el modo", "[MODO] integra: ticket (lo ha dicho el usuario)" in txt3 and R.modo_de(r) == "ticket", txt3[:300])

# ================================================================= F) freno ticket
print("-- F) freno ticket")
reset_registro()
t = repo("https://github.com/cliente/ticketrepo", nombre="ticketrepo")
con_codigo(t)
R.registrar(t, tipo="trabajo")
chequea("F0 el repo ticket es ticket", R.modo_de(t) == "ticket")
for rel in ("AGENTS.md", "PLANO.md", "ESTADO.md", "ESTADO_PROYECTO.md", "sub/AGENTS.md", "docs/notas.md", "docs/a/b/c.txt"):
    prueba(f"F1 crear {rel} -> deny", "deny", "write_to_file", escribe(t / rel, "# x\n"),
           "MODO TICKET&&nada nuestro&&.git/info/exclude")
prueba("F1 en minusculas (agents.md) tambien", "deny", "write_to_file", escribe(t / "agents.md"), "MODO TICKET")
prueba("F2 codigo normal nuevo en el repo ticket -> libre", "nodeny", "write_to_file", escribe(t / "src" / "nuevo.py", "x = 1\n"))
prueba("F2 README.md nuevo -> libre (no es nuestro)", "nodeny", "write_to_file", escribe(t / "README.md", "# r\n"))
prueba("F2 docsx/nota.md (no es docs/) -> libre", "nodeny", "write_to_file", escribe(t / "docsx" / "nota.md", "# r\n"))
(t / "AGENTS.md").write_text("# existente\n", encoding="utf-8")
prueba("F3 editar un AGENTS.md que ya existe -> pasa", "nodeny", "replace_file_content",
       edita(t / "AGENTS.md", "# existente", "# editado"))
prueba("F3 sobrescribir un AGENTS.md existente -> pasa", "nodeny", "write_to_file", escribe(t / "AGENTS.md", "# otro\n"))
# exclude
(t / ".git" / "info").mkdir(exist_ok=True)
exc = t / ".git" / "info" / "exclude"
exc.write_text("# comentario\nPLANO.md\n/docs/\nESTADO*.md\n", encoding="utf-8")
prueba("F4 PLANO.md en .git/info/exclude -> pasa", "nodeny", "write_to_file", escribe(t / "PLANO.md"))
prueba("F4 sub/PLANO.md (nombre en exclude) -> pasa", "nodeny", "write_to_file", escribe(t / "sub" / "PLANO.md"))
prueba("F4 docs/ en exclude -> docs/x.md pasa", "nodeny", "write_to_file", escribe(t / "docs" / "x.md"))
prueba("F4 glob ESTADO*.md -> ESTADO_PROYECTO.md pasa", "nodeny", "write_to_file", escribe(t / "ESTADO_PROYECTO.md"))
prueba("F4 AGENTS.md nuevo (no listado) sigue denegado", "deny", "write_to_file", escribe(t / "otra" / "AGENTS.md"), "MODO TICKET")
exc.write_text("AGENTS.md\n", encoding="utf-8")
prueba("F4 exclude solo con AGENTS.md: docs/x.md sigue denegado", "deny", "write_to_file", escribe(t / "docs" / "y.md"), "MODO TICKET")
prueba("F5 con permiso del usuario -> pasa", "nodeny", "write_to_file", escribe(t / "docs" / "z.md"), perm=True)
prueba("F5 borrar no lo toca esta regla", "nodeny", "delete_file", {"TargetFile": str(t / "docs" / "nada.md")})
# propio_en_marcha no frena
p = repo("https://github.com/usuario-prueba/propio", nombre="propio")
con_codigo(p)
R.registrar(p, tipo="propio")
for rel in ("AGENTS.md", "PLANO.md", "docs/x.md"):
    prueba(f"F6 propio_en_marcha: crear {rel} -> pasa", "nodeny", "write_to_file", escribe(p / rel))
# no registrado como real pero con modo ticket en 'modos'
q = repo("https://github.com/tercero/soloticket", nombre="soloticket")
con_codigo(q)
R.fijar_modo(q, "ticket")
chequea("F7 repo solo en modos no es real", R.es_real(q) == "")
prueba("F7 ticket solo en modos: AGENTS.md nuevo -> deny", "deny", "write_to_file", escribe(q / "AGENTS.md"), "MODO TICKET")
prueba("F7 ticket solo en modos: docs/x.md -> deny", "deny", "write_to_file", escribe(q / "docs" / "x.md"), "MODO TICKET")
# sin modo conocido
s = repo("https://github.com/tercero/sinmodo2", nombre="sinmodo2")
prueba("F8 repo sin modo: crear AGENTS.md -> pasa", "nodeny", "write_to_file", escribe(s / "AGENTS.md"))
prueba("F8 carpeta que no es repo: crear AGENTS.md -> pasa", "nodeny", "write_to_file", escribe(OTRO_WS / "AGENTS.md"))
s2 = llamar("write_to_file", escribe(q / "ESTADO.md"))
chequea("F9 el mensaje nombra la ficha local del proyecto", "soloticket" in s2.get("reason", ""), s2.get("reason", ""))
# un fallo no bloquea
_orig_raiz = R.raiz_git


def _falla(ruta):
    raise RuntimeError("falla")


R.raiz_git = _falla
try:
    dec, msg = H.regla_ticket_archivos_nova("write_to_file", {}, "", str(q / "AGENTS.md"), False)
finally:
    R.raiz_git = _orig_raiz
chequea("F10 un fallo interno no bloquea", (dec, msg) == ("", ""), (dec, msg))

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
