"""15/12 (Claude, F1 plan 7 capas): pruebas de la PUERTA DE LAS CAPAS 01-02 (nova_capas.py + regla_capas_01_02 de
nova_hook.py + aviso_capas de nova_hook_turno.py + el caso del tamano en nova_qa_candado.debilita).
A) puerta del codigo (proyecto real, tamano M/L); B) sello .prd_aprobado.json; C) tamano en el qa.json de un proyecto real;
D) debilita() con tamano; E) hook de turno (frases del usuario) y unitarios.
Repos git temporales; hook cargado en proceso con CONFIG/ESTADO/REGISTRO/MODO_NOVA/AUTORIZA_CODIGO temporales;
NOVA_REALES_PATH y NOVA_QA_PROYECTOS temporales (no toca ningun estado real). Ejecutar: python test_hook_capas.py"""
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
BASE = Path(tempfile.mkdtemp(prefix="nova_capas_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
_os_tp.environ["NOVA_QA_PROYECTOS"] = str(BASE / "proyectos")
_os_tp.environ.pop("NOVA_AGENTE_EXTERNO", None)
(BASE / "proyectos").mkdir()
sys.path.insert(0, str(AQUI))

spec = importlib.util.spec_from_file_location("nova_hook_capas", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
import nova_capas as K  # noqa: E402
import nova_qa_candado as C  # noqa: E402
import nova_hook_turno as HT  # noqa: E402

EVENTOS: list = []
HT.apuntar = EVENTOS.append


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
OTRO_WS = BASE / "otro_ws"
OTRO_WS.mkdir()
REALES: list = []
CONFIG = BASE / "config.json"


def guarda_config():
    CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": True, "proyectos_reales": [str(r) for r in REALES]}),
                      encoding="utf-8")


guarda_config()
H.CONFIG = CONFIG
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "telemetria.jsonl"
H.MODO_NOVA = BASE / "modo.json"
H.AUTORIZA_CODIGO = BASE / "autoriza.json"
H._CACHE_REAL.clear()

PREF = "prueba-capas-" + uuid.uuid4().hex[:6]
n_conv = 0
n_rep = 0
total = ok = 0


def proyecto(tam="M", real=True, qa=True, **extra_qa):
    """Repo nuevo (real o no) con qa.json (con "tamano": tam si tam no es None)."""
    global n_rep
    n_rep += 1
    r = repo(BASE / "otros" / f"p{n_rep}" / ("real" if real else "noreal"))
    if qa:
        d = dict(QA_BASE)
        d.update(extra_qa)
        if tam is not None:
            d["tamano"] = tam
        (r / "qa.json").write_text(json.dumps(d, indent=2), encoding="utf-8")
    if real:
        REALES.append(r)
        guarda_config()
    return r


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
         "workspacePaths": [str(ws or OTRO_WS)], "lastUserInput": pedido, "transcriptPath": ""}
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
    """quiero: deny | nodeny. motivo: texto que debe aparecer en la razon (sin distinguir mayusculas); admite varios con '&&'."""
    s = llamar(tool, args, **kw)
    dec, razon = s.get("decision", ""), s.get("reason", "")
    if quiero == "deny":
        bien = dec == "deny" and all(m.strip().lower() in razon.lower() for m in motivo.split("&&") if m.strip())
    else:
        bien = dec != "deny"
    chequea(nombre, bien, f"{dec} | {razon[:300]}")
    return s


def cmd(c, cwd):
    return {"CommandLine": c, "Cwd": str(cwd)}


def edita(ruta, viejo, nuevo):
    return {"TargetFile": str(ruta), "ReplacementChunks": [{"TargetContent": viejo, "ReplacementContent": nuevo}]}


def escribe(ruta, obj):
    return {"TargetFile": str(ruta), "CodeContent": obj if isinstance(obj, str) else json.dumps(obj, indent=2)}


def doc(r, rel, txt="# doc\n"):
    p = r / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")
    return p


def ante_ok(r):
    """T-100: anteproyecto M completo en docs/ANTEPROYECTO.md y sellado (lo que hace el hook de turno con 'apruebo el anteproyecto')."""
    sys.path.insert(0, str(AQUI.parent / "antigravity" / "herramientas" / "construccion"))
    import test_anteproyecto as TA
    doc(r, "docs/ANTEPROYECTO.md", TA.doc_completo("M"))
    hecho, txt = K.anteproyecto().sellar(r, "conv-x")
    assert hecho, txt


def app(r):
    """Ruta de src/app.py (aun sin crear) y su variante ya creada."""
    return r / "src" / "app.py"


def crea_app(r, tool="write_to_file", **kw):
    return llamar(tool, escribe(app(r), "print(1)\n"), **kw)


# ================================================================= A) puerta
print("-- A) puerta del codigo")
r = proyecto("M")
for tool in ("write_to_file", "replace_file_content"):
    if tool == "replace_file_content":
        doc(r, "src/app.py", "print(0)\n")
        args = edita(app(r), "print(0)", "print(1)")
    else:
        args = escribe(app(r), "print(1)\n")
    s = prueba(f"A1 {tool}: sin PRD -> deny", "deny", tool, args, motivo="CAPAS 01-02", ws=OTRO_WS)
    razon = s.get("reason", "")
    chequea(f"A1 {tool}: mensaje de 2 lineas", len([x for x in razon.split("\n") if x.strip()]) == 2, repr(razon[:300]))
    chequea(f"A1 {tool}: nombra PRD y ARQUITECTURA.md", "01-PRD.md" in razon and "ARQUITECTURA.md" in razon, razon[:300])

# A2: documentos y qa.json libres (sin tocar tamano)
r = proyecto("M")
prueba("A2 escribir docs/01-PRD.md -> libre", "nodeny", "write_to_file", escribe(r / "docs" / "01-PRD.md", "# PRD"))
prueba("A2 escribir docs/02-modelo-datos.md -> libre", "nodeny", "write_to_file", escribe(r / "docs" / "02-modelo-datos.md", "# m"))
prueba("A2 escribir README.md -> libre", "nodeny", "write_to_file", escribe(r / "README.md", "# r"))
prueba("A2 escribir ARQUITECTURA.md -> libre", "nodeny", "write_to_file", escribe(r / "ARQUITECTURA.md", "# a"))
qa_ok = dict(QA_BASE, tamano="M", comentario="x")
prueba("A2 escribir qa.json sin tocar tamano -> libre", "nodeny", "write_to_file", escribe(r / "qa.json", qa_ok))

# A3: PRD sin sello / con sello sin ARQ
r = proyecto("M")
doc(r, "docs/01-PRD.md", "# PRD v1\n")
prueba("A3 PRD sin sello -> deny que menciona la aprobacion", "deny", "write_to_file", escribe(app(r), "x"), motivo="aprobacion")
chequea("A3 estado_prd = sin_aprobar", K.estado_prd(r) == "sin_aprobar", K.estado_prd(r))
hecho, txt = K.sellar_prd(r, "conv-x")
chequea("A3 sellar_prd hecho", hecho, txt)
chequea("A3 sello con sha256", bool(json.loads((r / "docs" / ".prd_aprobado.json").read_text(encoding="utf-8")).get("sha256")))
s = prueba("A3 PRD aprobado sin ARQUITECTURA.md -> deny que menciona ARQUITECTURA.md", "deny", "write_to_file",
           escribe(app(r), "x"), motivo="ARQUITECTURA.md")
chequea("A3 ...y NO pide la aprobacion", "aprobacion" not in s.get("reason", "").lower(), s.get("reason", "")[:200])

# A4: libre con PRD aprobado + ARQ
doc(r, "ARQUITECTURA.md", "# arq\n")
prueba("A4 PRD + ARQ pero sin anteproyecto -> deny (T-100)", "deny", "write_to_file", escribe(app(r), "print(1)\n"), motivo="ANTEPROYECTO")
ante_ok(r)
prueba("A4 crear src/app.py con PRD aprobado + ARQ en raiz -> libre", "nodeny", "write_to_file", escribe(app(r), "print(1)\n"))
doc(r, "src/app.py", "print(0)\n")
prueba("A4 editar src/app.py -> libre", "nodeny", "replace_file_content", edita(app(r), "print(0)", "print(2)"))
r2 = proyecto("M")
doc(r2, "docs/01-PRD.md", "# PRD\n")
K.sellar_prd(r2)
doc(r2, "docs/ARQUITECTURA.md", "# arq\n")
ante_ok(r2)
prueba("A4 variante: ARQUITECTURA.md en docs/ -> libre", "nodeny", "write_to_file", escribe(app(r2), "print(1)\n"))

# A5: PRD editado tras aprobar; CRLF<->LF no anula
r = proyecto("M")
prd = doc(r, "docs/01-PRD.md", "# PRD\nlinea uno\nlinea dos\n")
doc(r, "ARQUITECTURA.md", "# arq\n")
ante_ok(r)
K.sellar_prd(r)
prueba("A5 antes de editar -> libre", "nodeny", "write_to_file", escribe(app(r), "x"))
prd.write_bytes(b"# PRD\r\nlinea uno\r\nlinea dos\r\n")
chequea("A5 CRLF<->LF: estado vigente", K.estado_prd(r) == "", K.estado_prd(r))
prueba("A5 solo CRLF<->LF NO anula la aprobacion", "nodeny", "write_to_file", escribe(app(r), "x"))
prd.write_text("# PRD\nlinea uno\nlinea dos\nlinea nueva\n", encoding="utf-8")
chequea("A5 PRD editado: estado cambiado", K.estado_prd(r) == "cambiado", K.estado_prd(r))
prueba("A5 PRD editado tras aprobar -> deny", "deny", "write_to_file", escribe(app(r), "x"), motivo="ha cambiado")

# A6: tamanos
r = proyecto("L")
prueba("A6 tamano L sin PRD -> deny", "deny", "write_to_file", escribe(app(r), "x"), motivo="CAPAS 01-02&&tamano L")
r = proyecto("S")
prueba("A6 tamano S -> libre", "nodeny", "write_to_file", escribe(app(r), "x"))
r = proyecto(None)
prueba("A6 sin clave tamano -> libre", "nodeny", "write_to_file", escribe(app(r), "x"))
r = proyecto(None, qa=False)
prueba("A6 sin qa.json -> libre", "nodeny", "write_to_file", escribe(app(r), "x"))
r = proyecto("")
prueba("A6 tamano vacio -> libre", "nodeny", "write_to_file", escribe(app(r), "x"))

# A7: no real
r = proyecto("M", real=False)
prueba("A7 proyecto NO real, tamano M sin PRD -> libre", "nodeny", "write_to_file", escribe(app(r), "x"))

# A8: permiso del usuario
r = proyecto("M")
prueba("A8 sin permiso -> deny (control)", "deny", "write_to_file", escribe(app(r), "x"), motivo="CAPAS 01-02")
prueba("A8 con permiso del usuario -> libre", "nodeny", "write_to_file", escribe(app(r), "x"), perm=True)

# A9 extra: lo que no es codigo de app, libre aunque la puerta este cerrada
r = proyecto("M")
prueba("A9 extra: escribir docs/x.py (no es codigo de app) -> libre", "nodeny", "write_to_file", escribe(r / "docs" / "x.py", "x"))
prueba("A9 extra: escribir src/datos.json (no es codigo) -> libre", "nodeny", "write_to_file", escribe(r / "src" / "datos.json", "{}"))

# ================================================================= B) sello
print("-- B) sello del PRD")
r = proyecto("M")
SELLO = r / "docs" / ".prd_aprobado.json"
prueba("B write_to_file del sello -> deny", "deny", "write_to_file", escribe(SELLO, "{}"), motivo="SELLO DEL PRD")
prueba("B write_to_file del sello CON permiso -> deny igual", "deny", "write_to_file", escribe(SELLO, "{}"), perm=True,
       motivo="SELLO DEL PRD")
doc(r, "docs/.prd_aprobado.json", "{}")
prueba("B editar el sello -> deny", "deny", "replace_file_content", edita(SELLO, "{}", "{ }"), motivo="SELLO DEL PRD")
prueba("B delete_file del sello -> deny", "deny", "delete_file", {"TargetFile": str(SELLO)}, motivo="SELLO DEL PRD")
prueba("B delete_file del sello CON permiso -> deny igual", "deny", "delete_file", {"TargetFile": str(SELLO)}, perm=True,
       motivo="SELLO DEL PRD")
prueba("B comando Set-Content docs\\.prd_aprobado.json x -> deny", "deny", "run_command",
       cmd("Set-Content docs\\.prd_aprobado.json x", r), motivo="SELLO DEL PRD")
prueba("B comando Set-Content con permiso -> deny igual", "deny", "run_command",
       cmd("Set-Content docs\\.prd_aprobado.json x", r), motivo="SELLO DEL PRD", perm=True)
prueba("B comando Remove-Item del sello -> deny", "deny", "run_command", cmd("Remove-Item docs\\.prd_aprobado.json", r),
       motivo="SELLO DEL PRD")
s = llamar("run_command", cmd("Get-Content docs\\.prd_aprobado.json", r))
chequea("B leer el sello (Get-Content) -> sin deny de SELLO", "SELLO DEL PRD" not in s.get("reason", ""), s)
s = llamar("view_file", {"AbsolutePath": str(SELLO)})
chequea("B leer el sello (view_file) -> sin deny de SELLO", "SELLO DEL PRD" not in s.get("reason", ""), s)
# 20/12 (Claude): el sello del anteproyecto (T-100) se protege igual que el del PRD
SELLO_A = r / "docs" / ".anteproyecto_aprobado.json"
prueba("B2 write_to_file del sello del anteproyecto CON permiso -> deny", "deny", "write_to_file", escribe(SELLO_A, "{}"),
       perm=True, motivo="SELLO DEL ANTEPROYECTO")
prueba("B2 delete_file del sello del anteproyecto -> deny", "deny", "delete_file", {"TargetFile": str(SELLO_A)},
       motivo="SELLO DEL ANTEPROYECTO")
prueba("B2 comando Set-Content del sello del anteproyecto -> deny", "deny", "run_command",
       cmd("Set-Content docs\\.anteproyecto_aprobado.json x", r), motivo="SELLO DEL ANTEPROYECTO", perm=True)
s = llamar("run_command", cmd("Get-Content docs\\.anteproyecto_aprobado.json", r))
chequea("B2 leer el sello del anteproyecto -> sin deny de SELLO", "SELLO DEL" not in s.get("reason", ""), s)

# ================================================================= C) tamano en el qa.json
print("-- C) tamano en el qa.json de un proyecto real")
r = proyecto("M")
QA = r / "qa.json"
prueba("C M->S -> deny (tamano)", "deny", "replace_file_content", edita(QA, '"tamano": "M"', '"tamano": "S"'), motivo="tamano")
s = prueba("C M->L -> deny con el mensaje de TAMANO", "deny", "replace_file_content",
           edita(QA, '"tamano": "M"', '"tamano": "L"'), motivo="TAMANO DEL PROYECTO&&M->L&&tamano M")
prueba("C M->L por write_to_file -> deny TAMANO", "deny", "write_to_file", escribe(QA, dict(QA_BASE, tamano="L")),
       motivo="TAMANO DEL PROYECTO")
prueba("C M->S con edit_file (old/new_string) -> deny", "deny", "edit_file",
       {"path": str(QA), "old_string": '"tamano": "M"', "new_string": '"tamano": "S"'}, motivo="tamano")
prueba("C cambiar otra clave (max_clics sube) sin tocar tamano -> libre", "nodeny", "replace_file_content",
       edita(QA, '"max_clics": 30', '"max_clics": 60'))
prueba("C M->L CON permiso -> libre", "nodeny", "replace_file_content", edita(QA, '"tamano": "M"', '"tamano": "L"'), perm=True)
prueba("C M->S CON permiso -> libre", "nodeny", "replace_file_content", edita(QA, '"tamano": "M"', '"tamano": "S"'), perm=True)
r = proyecto(None)
prueba("C anadir tamano donde no habia -> deny TAMANO", "deny", "write_to_file", escribe(r / "qa.json", dict(QA_BASE, tamano="M")),
       motivo="TAMANO DEL PROYECTO&&sin decidir->M")
prueba("C anadir tamano donde no habia CON permiso -> libre", "nodeny", "write_to_file",
       escribe(r / "qa.json", dict(QA_BASE, tamano="M")), perm=True)
r = proyecto("M", real=False)
prueba("C proyecto NO real: M->S -> libre", "nodeny", "replace_file_content",
       edita(r / "qa.json", '"tamano": "M"', '"tamano": "S"'))
prueba("C proyecto NO real: M->L -> libre", "nodeny", "replace_file_content",
       edita(r / "qa.json", '"tamano": "M"', '"tamano": "L"'))

# ================================================================= D) debilita()
print("-- D) debilita() con tamano")
D = C.debilita
V = dict(QA_BASE)


def con(t):
    d = dict(V)
    if t is not None:
        d["tamano"] = t
    return d


def tiene(m, txt):
    return any(txt in x for x in m)


chequea("D L->M debilita con 'tamano'", tiene(D(con("L"), con("M")), "tamano"), D(con("L"), con("M")))
chequea("D M->S debilita con 'tamano'", tiene(D(con("M"), con("S")), "tamano"), D(con("M"), con("S")))
chequea("D M->'' debilita con 'tamano'", tiene(D(con("M"), con("")), "tamano"), D(con("M"), con("")))
chequea("D M->'X' debilita con 'tamano'", tiene(D(con("M"), con("X")), "tamano"), D(con("M"), con("X")))
chequea("D S->M no debilita", D(con("S"), con("M")) == [], D(con("S"), con("M")))
chequea("D M->M no debilita", D(con("M"), con("M")) == [], D(con("M"), con("M")))
chequea("D quitar la clave -> 'falta tamano'", tiene(D(con("M"), con(None)), "falta tamano"), D(con("M"), con(None)))
chequea("D sin tamano -> L no debilita", D(con(None), con("L")) == [], D(con(None), con("L")))
chequea("D sin tamano -> sin tamano no debilita", D(con(None), con(None)) == [])
chequea("D tamano 'x' (raro) -> M no debilita", D(con("x"), con("M")) == [], D(con("x"), con("M")))

# ================================================================= F) proyecto YA EMPEZADO (15/12, Claude)
print("-- F) proyecto ya empezado: arreglos pequenos si, codigo nuevo no")


def con_codigo(r, n=3, lineas=30):
    for i in range(n):
        doc(r, f"src/m{i}.py", "".join(f"v{j} = {j}\n" for j in range(lineas)))


r = proyecto("M")
con_codigo(r)
C_ = sys.modules["nova_capas"]
chequea("F unit es_existente con 3 archivos de codigo", C_.es_existente(r))
m0 = r / "src" / "m0.py"
prueba("F existente: editar por trozos un archivo que ya existe -> libre", "nodeny", "replace_file_content",
       edita(m0, "v1 = 1\n", "v1 = 11\n"))
prueba("F existente: archivo de codigo NUEVO -> deny (ya empezado, reconstruir)", "deny", "write_to_file",
       escribe(r / "src" / "nuevo.py", "x = 1\n"), "ya empezado&&reconstruye")
prueba("F existente: reescribir entero un archivo existente -> deny", "deny", "write_to_file",
       escribe(m0, "".join(f"w{j} = {j}\n" for j in range(30))))
grande = edita(m0, "".join(f"v{j} = {j}\n" for j in range(2, 28)), "".join(f"z{j} = {j}\n" for j in range(2, 28)))
prueba("F existente: edicion grande (> LIMITE_CAMBIO) -> deny del MODO ARREGLO", "deny", "replace_file_content",
       grande, "modo arreglo")
doc(r, "docs/01-PRD.md", "# PRD reconstruido\n")
C_.sellar_prd(r)
doc(r, "ARQUITECTURA.md", "# ARQ\n")
prueba("F existente con PRD y ARQ pero sin anteproyecto -> codigo nuevo deny (T-100)", "deny", "write_to_file",
       escribe(r / "src" / "nuevo.py", "x = 1\n"), "anteproyecto")
prueba("F existente sin anteproyecto: arreglo por trozos sigue libre (excepcion arreglo=True)", "nodeny",
       "replace_file_content", edita(m0, "v1 = 1\n", "v1 = 11\n"))
ante_ok(r)
prueba("F existente con PRD aprobado y ARQUITECTURA.md -> codigo nuevo libre", "nodeny", "write_to_file",
       escribe(r / "src" / "nuevo.py", "x = 1\n"))
r = proyecto("M")
con_codigo(r, n=2)
chequea("F unit con 2 archivos no es existente", not C_.es_existente(r))
prueba("F casi vacio (2 archivos): editar uno existente -> deny (proyecto nuevo)", "deny", "replace_file_content",
       edita(r / "src" / "m0.py", "v1 = 1\n", "v1 = 11\n"), "nada de codigo")
r = proyecto("S")
con_codigo(r)
prueba("F existente tamano S: codigo nuevo libre", "nodeny", "write_to_file", escribe(r / "src" / "n.py", "x = 1\n"))
r = proyecto("M", real=False)
con_codigo(r)
prueba("F existente no real: codigo nuevo libre", "nodeny", "write_to_file", escribe(r / "src" / "n.py", "x = 1\n"))

# ================================================================= E) hook de turno
print("-- E) hook de turno y unitarios")


def datos(msg, ws, conv="conv-capas-1"):
    return {"lastUserInput": msg, "workspacePaths": [f"file:///{str(ws).replace(chr(92), '/')}"] if ws else [],
            "conversationId": conv}


def lee(p):
    return json.loads(Path(p).read_text(encoding="utf-8-sig"))


# E1
r = proyecto(None, real=False)
out = HT.aviso_capas(datos("vale, tamaño M", r))
chequea("E1 'vale, tamaño M' -> aviso", "CAPAS 01-02" in out, out)
q = lee(r / "qa.json")
chequea("E1 escribe tamano M", q.get("tamano") == "M", q)
chequea("E1 conserva las demas claves", all(q.get(k) == v for k, v in QA_BASE.items()), q)
out = HT.aviso_capas(datos("tamaño L", r))
chequea("E1 cambiar a L por la frase", lee(r / "qa.json").get("tamano") == "L" and "CAPAS" in out, out)
out = HT.aviso_capas(datos("tamaño L", r))
chequea("E1 repetir la misma frase no cambia nada", lee(r / "qa.json").get("tamano") == "L", out)

# CRLF
r = proyecto(None, real=False, qa=False)
crlf = json.dumps(dict(QA_BASE), indent=2).replace("\n", "\r\n").encode("utf-8")
(r / "qa.json").write_bytes(crlf)
HT.aviso_capas(datos("tamano M", r))
b = (r / "qa.json").read_bytes()
chequea("E1 CRLF: tamano escrito", lee(r / "qa.json").get("tamano") == "M", b[:200])
chequea("E1 CRLF: sin LF sueltos", b.count(b"\n") == b.count(b"\r\n") and b.count(b"\r\n") > 0, (b.count(b"\n"), b.count(b"\r\n")))
chequea("E1 CRLF: demas claves intactas", all(lee(r / "qa.json").get(k) == v for k, v in QA_BASE.items()))
# BOM + CRLF
r = proyecto(None, real=False, qa=False)
(r / "qa.json").write_bytes(b"\xef\xbb\xbf" + crlf)
HT.aviso_capas(datos("tamaño: L", r))
b = (r / "qa.json").read_bytes()
chequea("E1 BOM: sigue empezando por BOM", b.startswith(b"\xef\xbb\xbf"), b[:20])
chequea("E1 BOM+CRLF: tamano escrito", lee(r / "qa.json").get("tamano") == "L", b[:200])
chequea("E1 BOM+CRLF: sin LF sueltos", b.count(b"\n") == b.count(b"\r\n") and b.count(b"\r\n") > 0, (b.count(b"\n"), b.count(b"\r\n")))
chequea("E1 BOM: un solo BOM", b.count(b"\xef\xbb\xbf") == 1, b[:20])
# BOM solo (LF)
r = proyecto(None, real=False, qa=False)
(r / "qa.json").write_bytes(b"\xef\xbb\xbf" + json.dumps(dict(QA_BASE), indent=2).encode("utf-8"))
HT.aviso_capas(datos("tamaño S", r))
b = (r / "qa.json").read_bytes()
chequea("E1 BOM+LF: conserva BOM y escribe S", b.startswith(b"\xef\xbb\xbf") and lee(r / "qa.json").get("tamano") == "S", b[:100])
chequea("E1 BOM+LF: no mete CR", b"\r" not in b, b[:100])
# tamano existente se sustituye conservando formato
r = proyecto("M", real=False)
HT.aviso_capas(datos("el tamaño es L", r))
chequea("E1 sustituye el tamano existente", lee(r / "qa.json").get("tamano") == "L", (r / "qa.json").read_text(encoding="utf-8")[-120:])
# sin qa.json
r = proyecto(None, real=False, qa=False)
out = HT.aviso_capas(datos("tamaño pequeño", r))
chequea("E1 sin qa.json: lo crea", (r / "qa.json").exists(), out)
if (r / "qa.json").exists():
    q = lee(r / "qa.json")
    chequea("E1 sin qa.json: con nombre y tamano S", q.get("nombre") == r.name and q.get("tamano") == "S", q)

# E2
for frase in ("no es tamaño L", "¿tamaño M?", "el tamaño lo decides tú"):
    r = proyecto(None, real=False)
    antes = (r / "qa.json").read_bytes()
    out = HT.aviso_capas(datos(frase, r))
    chequea(f"E2 {frase!r} -> aviso vacio", out == "", out)
    chequea(f"E2 {frase!r} -> qa.json intacto", (r / "qa.json").read_bytes() == antes)
r = proyecto(None, real=False, qa=False)
HT.aviso_capas(datos("no es tamaño L", r))
chequea("E2 negacion sin qa.json: no lo crea", not (r / "qa.json").exists())

# E3
r = proyecto("M", real=False)
doc(r, "docs/01-PRD.md", "# PRD\n")
out = HT.aviso_capas(datos("apruebo el PRD", r))
sp = r / "docs" / ".prd_aprobado.json"
chequea("E3 'apruebo el PRD' con PRD -> crea el sello", sp.exists(), out)
if sp.exists():
    chequea("E3 sello con sha256 correcto", lee(sp).get("sha256") == K.huella(r / "docs" / "01-PRD.md"), lee(sp))
    chequea("E3 estado_prd vigente tras sellar", K.estado_prd(r) == "", K.estado_prd(r))
r = proyecto("M", real=False)
out = HT.aviso_capas(datos("apruebo el PRD", r))
chequea("E3 sin PRD: no crea sello", not (r / "docs" / ".prd_aprobado.json").exists(), out)
chequea("E3 sin PRD: el aviso lo dice", "no hay" in out.lower() and "01-prd" in out.lower(), out)
r = proyecto("M", real=False)
doc(r, "docs/01-PRD.md", "# PRD\n")
out = HT.aviso_capas(datos("no apruebo el PRD", r))
chequea("E3 'no apruebo el PRD' -> nada", out == "" and not (r / "docs" / ".prd_aprobado.json").exists(), out)
out = HT.aviso_capas(datos("¿apruebo el PRD?", r))
chequea("E3 pregunta '¿apruebo el PRD?' -> nada", out == "" and not (r / "docs" / ".prd_aprobado.json").exists(), out)
out = HT.aviso_capas(datos("tamaño M y apruebo el PRD", r))
chequea("E3 ambas frases a la vez", lee(r / "qa.json").get("tamano") == "M" and (r / "docs" / ".prd_aprobado.json").exists(), out)
# fuera de un repo git
sin_git = BASE / "sin_git"
sin_git.mkdir()
out = HT.aviso_capas(datos("tamaño M", sin_git))
chequea("E3 carpeta sin git: avisa y no escribe", "no es un repo git" in out and not (sin_git / "qa.json").exists(), out)
chequea("E3 mensaje vacio -> ''", HT.aviso_capas(datos("", r)) == "")

# E4 unitarios
chequea("E4 afirma_tamano 'tamaño M'", K.afirma_tamano("tamaño M") == "M")
chequea("E4 afirma_tamano 'tamano: l'", K.afirma_tamano("tamano: l") == "L")
chequea("E4 afirma_tamano 'tamaño pequeño'", K.afirma_tamano("tamaño pequeño") == "S")
chequea("E4 afirma_tamano 'el tamaño del proyecto es grande'", K.afirma_tamano("el tamaño del proyecto es grande") == "L")
chequea("E4 afirma_tamano negado/pregunta/otro",
        K.afirma_tamano("no es tamaño L") == "" and K.afirma_tamano("¿tamaño M?") == "" and
        K.afirma_tamano("el tamaño lo decides tú") == "" and K.afirma_tamano("tamaño mediocre") == "")
chequea("E4 afirma_prd positivos", all(K.afirma_prd(f) for f in ("apruebo el PRD", "PRD aprobado", "ok al PRD", "vale, aprobado el prd")))
chequea("E4 afirma_prd negados/otros", not any(K.afirma_prd(f) for f in ("no apruebo el PRD", "¿apruebo el PRD?", "enséñame el PRD", "")))
r = BASE / "unit"
chequea("E4 es_codigo_app src/a.ts", K.es_codigo_app(r / "src" / "a.ts", r))
chequea("E4 es_codigo_app app.py en la raiz", K.es_codigo_app(r / "app.py", r))
chequea("E4 es_codigo_app docs/x.py NO", not K.es_codigo_app(r / "docs" / "x.py", r))
chequea("E4 es_codigo_app .github/x.yml NO", not K.es_codigo_app(r / ".github" / "x.yml", r))
chequea("E4 es_codigo_app .github/x.py NO (carpeta oculta)", not K.es_codigo_app(r / ".github" / "x.py", r))
chequea("E4 es_codigo_app src/datos.json NO", not K.es_codigo_app(r / "src" / "datos.json", r))
chequea("E4 es_codigo_app fuera de la raiz NO", not K.es_codigo_app(BASE / "otra" / "src" / "a.ts", r))
chequea("E4 es_codigo_app raiz hermana con prefijo NO", not K.es_codigo_app(BASE / "unit2" / "a.py", r))
chequea("E4 cambio_tamano", K.cambio_tamano({"tamano": "M"}, {"tamano": "S"}) == "M->S" and
        K.cambio_tamano({"tamano": "M"}, {"tamano": "M", "x": 1}) == "" and K.cambio_tamano(None, {"tamano": "M"}) == "sin decidir->M")
chequea("E4 es_sello_prd", K.es_sello_prd("C:\\x\\docs\\.prd_aprobado.json") and not K.es_sello_prd("prd_aprobado.json"))

# ================================================================= G) anteproyecto (T-100): aprobar, sellar, cambiar, frenar
print("-- G) anteproyecto")
AP = K.anteproyecto()
chequea("G0 el modulo anteproyecto carga", AP is not None)
chequea("G0 es_sello_anteproyecto", K.es_sello_anteproyecto("C:\\x\\docs\\.anteproyecto_aprobado.json") and not K.es_sello_anteproyecto("x.json"))
sys.path.insert(0, str(AQUI.parent / "antigravity" / "herramientas" / "construccion"))
import test_anteproyecto as TA  # noqa: E402

r = proyecto("M", real=False)
doc(r, "docs/01-PRD.md", "# PRD\n")
doc(r, "ARQUITECTURA.md", "# arq\n")
K.sellar_prd(r)
chequea("G1 M con PRD+ARQ sin anteproyecto: faltas lo pide", any("ANTEPROYECTO" in f for f in K.faltas(r)), K.faltas(r))
sello = r / "docs" / ".anteproyecto_aprobado.json"
out = HT.aviso_capas(datos("apruebo el anteproyecto", r))
chequea("G2 'apruebo el anteproyecto' sin documento: sin sello y lo dice", not sello.exists() and "no hay" in out.lower(), out)
doc(r, "docs/ANTEPROYECTO.md", "# Anteproyecto\n\nTamaño: M\n{{pendiente}}\n")
out = HT.aviso_capas(datos("apruebo el anteproyecto", r))
chequea("G3 documento incompleto: se niega y ensena las faltas", not sello.exists() and "no está completo" in out, out)
doc(r, "docs/ANTEPROYECTO.md", TA.doc_completo("M"))
out = HT.aviso_capas(datos("no apruebo el anteproyecto", r))
chequea("G4 'no apruebo el anteproyecto' -> nada", out == "" and not sello.exists(), out)
out = HT.aviso_capas(datos("¿apruebo el anteproyecto?", r))
chequea("G4 pregunta -> nada", out == "" and not sello.exists(), out)
out = HT.aviso_capas(datos("apruebo el anteproyecto", r))
chequea("G5 completo: crea el sello", sello.exists() and "validado" in out, out)
if sello.exists():
    chequea("G5 sello con sha256 del documento", lee(sello).get("sha256") == AP.huella(r / "docs" / "ANTEPROYECTO.md"), lee(sello))
chequea("G5 con sello vigente faltas = []", K.faltas(r) == [], K.faltas(r))
chequea("G5 freno vacio", K.freno(r) == "", K.freno(r))
ok_p, f_p = AP.puede_programar(r)
chequea("G5 puede_programar True", ok_p and f_p == [], f_p)
(r / "docs" / "ANTEPROYECTO.md").write_text(TA.doc_completo("M") + "\nLinea nueva.\n", encoding="utf-8")
chequea("G6 documento cambiado: faltas pide volver a validar", any("volver a validar" in f for f in K.faltas(r)), K.faltas(r))
chequea("G6 freno CAPAS 01-02 con anteproyecto", "anteproyecto" in K.freno(r).lower(), K.freno(r))
ok_p, f_p = AP.puede_programar(r)
chequea("G6 puede_programar False y sin mensajes repetidos", (not ok_p) and len(f_p) == len(set(f_p)), f_p)
out = HT.aviso_capas(datos("apruebo el anteproyecto", r))
chequea("G7 volver a aprobar tras el cambio: sella de nuevo", K.faltas(r) == [], (out, K.faltas(r)))
r = proyecto("S", real=False)
doc(r, "docs/ANTEPROYECTO.md", "# x\n")
chequea("G8 tamano S: no exige anteproyecto", all("anteproyecto" not in f.lower() for f in K.faltas(r)), K.faltas(r))
r = proyecto("M", real=False)
con_codigo(r)
doc(r, "docs/01-PRD.md", "# PRD\n")
doc(r, "ARQUITECTURA.md", "# arq\n")
K.sellar_prd(r)
chequea("G9 existente sin anteproyecto: freno con arreglo=True vacio, sin arreglo pide el anteproyecto",
        K.freno(r, True) == "" and "anteproyecto" in K.freno(r).lower(), K.freno(r))

# ================================================================= H) capas.json al sellar y capa actual en aviso/freno
r = proyecto("M", real=False)
doc(r, "docs/01-PRD.md", "# PRD\n")
chequea("H1 freno dice la capa 01", "Vas por la capa 01 requisitos." in K.freno(r), K.freno(r))
EVENTOS.clear()
out = HT.aviso_capas(datos("apruebo el PRD", r))
chequea("H2 el aviso dice la capa actual", "Vas por la capa 02 arquitectura; 01 cerrada." in out, out)
ev = [e for e in EVENTOS if e.get("decision") == "capas_refresco"]
chequea("H2 refresco apuntado y capas.json escrito", ev and ev[0]["escrito"] and K._leer_capas(r)["actual"] == "02", EVENTOS)
print("    ms del refresco:", ev[0]["ms"] if ev else "-")
chequea("H3 freno dice 02 y 01 cerrada", "Vas por la capa 02 arquitectura; 01 cerrada." in K.freno(r), K.freno(r))
EVENTOS.clear()
HT.aviso_capas(datos("apruebo el PRD", r))
chequea("H4 sin sello nuevo no hay refresco", not any(e.get("decision") == "capas_refresco" for e in EVENTOS), EVENTOS)
doc(r, "docs/01-PRD.md", "# PRD\ncambiado\n")
_f = K.frase_capa(r)
chequea("H5 PRD cambiado: la frase pide revisar la 01", "capa 01 requisitos (revisar:" in _f, _f)


def _peta(raiz):
    raise RuntimeError("peta")


_ref = K.refrescar_capas
K.refrescar_capas = _peta
EVENTOS.clear()
out = HT.aviso_capas(datos("apruebo el PRD", r))
K.refrescar_capas = _ref
chequea("H6 si el refresco falla el hook sigue y lo apunta",
        "PRD aprobado" in out and any(e.get("error_capas_refresco") == "peta" for e in EVENTOS), (out, EVENTOS))

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
