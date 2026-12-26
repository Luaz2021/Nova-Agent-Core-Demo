"""22/12 (Claude): casos reales del 21-22/12 (Panaderia Demo, guias de laravel/proveedores en un proyecto Python, sandbox en
subagente) y los tres de la regla del usuario (nuevo / ya armado / algo concreto), con lo que DEBE seguir frenando.
Todo aislado en temporales. Ejecutar: python test_hook_casos.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_casos_"))
_os_tp.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
_os_tp.environ["NOVA_CONVPROY_PATH"] = str(BASE / "convproy.json")
_os_tp.environ["NOVA_ALCANCE_TAREA_PATH"] = str(BASE / "alcance.json")
_os_tp.environ["NOVA_QA_PROYECTOS"] = str(BASE / "proyectos")
_os_tp.environ.pop("NOVA_AGENTE_EXTERNO", None)
(BASE / "proyectos").mkdir()
sys.path.insert(0, str(AQUI))

spec = importlib.util.spec_from_file_location("nova_hook_casos", AQUI / "nova_hook.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
import nova_alcance_tarea as A  # noqa: E402
import nova_atascos as AT  # noqa: E402
import nova_hook_turno as HT  # noqa: E402
import nova_lecturas as NL  # noqa: E402
import nova_proyectos_conv as P  # noqa: E402
import nova_reales as R  # noqa: E402

# los repos de prueba viven en %TEMP%: solo aqui se quita esa exclusion
R.SEGMENTOS_NO_PROPIOS = ("zona_pruebas", "scratch", "temporales", "_backups", ".gemini")
HT.apuntar = lambda d: None
HT.ESTADO = BASE / "turno_estado.json"
HT.REGISTRO = BASE / "telemetria_turno.jsonl"
AT.ESTADO = BASE / "atascos.json"
NL.ESTADO = BASE / "lecturas.json"
CONFIG = BASE / "config.json"
CONFIG.write_text(json.dumps({"modo": "bloqueo", "atascos": True, "proyectos_reales": []}), encoding="utf-8")
H.CONFIG = CONFIG
H.ESTADO = BASE / "estado.json"
H.REGISTRO = BASE / "telemetria.jsonl"
H.MODO_NOVA = BASE / "modo.json"
H.AUTORIZA_CODIGO = BASE / "autoriza.json"

total = ok = 0
PREF = "prueba-casos-" + uuid.uuid4().hex[:6]


def chequea(nombre, bien, extra=""):
    global total, ok
    total += 1
    ok += bool(bien)
    print(("OK  " if bien else "MAL "), nombre, "" if bien else f"| {extra}")


def repo(ruta, remoto=None, codigo=4):
    r = BASE / ruta
    (r / "src").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "nova/x", str(r)], check=True)
    for i in range(codigo):
        (r / "src" / f"m{i}.py").write_text(f"v{i} = {i}\n", encoding="utf-8")
    if remoto:
        subprocess.run(["git", "-C", str(r), "remote", "add", "origin", remoto], check=True)
    return r


def llamar(tool, args, ws, conv, transcript=""):
    d = {"toolCall": {"name": tool, "args": args}, "conversationId": conv, "workspacePaths": [str(ws)],
         "lastUserInput": "", "transcriptPath": transcript}
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps(d).encode()), encoding="utf-8")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            H.main()
    finally:
        sys.stdin = sys.__stdin__
    return json.loads(buf.getvalue())


def dice(conv, msg, ws):
    tp = BASE / f"{conv}.jsonl"
    tp.write_text('{"step_index":0,"type":"USER_INPUT","content":"x"}\n', encoding="utf-8")
    d = {"conversationId": conv, "workspacePaths": [str(ws)], "lastUserInput": msg, "invocationNum": 0,
         "transcriptPath": str(tp)}
    return "\n".join(HT.avisos_proyecto_alcance(d)), d


def w(p):
    return {"Path": str(p), "Content": "x = 1\n"}


def nv(t):
    return f"{PREF}-{t}"


# ------------------------------------------------------------------- repos propios
bol = repo("MIS_PROYECTOS/Proyecto_Edificio_Demo/bol", "https://github.com/Usuario-Prueba/bol.git")
ajeno = repo("otros/ajeno", "https://github.com/empresa/x.git")
pruebas = repo("zona_pruebas/p", "https://github.com/Usuario-Prueba/p.git")
copia = repo("_backups/c", "git@github.com:Usuario-Prueba/c.git")
vacio = repo("otros/vacio", "https://github.com/Usuario-Prueba/v.git", codigo=0)
chequea("repo de mis_cuentas_git = real propio en marcha sin decir nada", R.es_real(bol) and R.modo_de(bol) == "propio_en_marcha"
        and R.perfil_de(bol)["tipo"] == "propio", R.perfil_de(bol))
chequea("repo ajeno no es real", not R.es_real(ajeno) and not R.modo_de(ajeno))
chequea("zona_pruebas y _backups no cuentan", not R.es_real(pruebas) and not R.es_real(copia))
chequea("repo propio sin codigo = nuevo (con capas)", R.modo_de(vacio) == "nuevo", R.modo_de(vacio))
R.fijar_modo(str(bol), "repo_compartido")
chequea("el modo que diga el usuario manda sobre el automatico", R.modo_de(bol) == "repo_compartido", R.modo_de(bol))
R.fijar_modo(str(bol), "propio_en_marcha")

# ------------------------------------------------------------------- Panaderia Demo (chat en otro proyecto)
zona = BASE / "MIS_PROYECTOS"
flor = zona / "Panaderia_Demo_Clientes"
solo_nova = zona / "Panel_Que_Se_Inventa_Nova"
c = nv("flor")
x = llamar("write_file", w(flor / "app.py"), bol, c)
chequea("sin pedirlo, Nova no monta en carpeta nueva (pregunta modo y tamaño)",
        x["decision"] == "deny" and "PROYECTO NUEVO" in x["reason"], x)
x = llamar("write_file", w(flor / "ARQUITECTURA.md"), bol, c)
chequea("mientras no conteste, sigue sin montar (mensaje corto)", x["decision"] == "deny" and "sin respuesta" in x["reason"], x)
ln, d = dice(c, "Panaderia Demo Clientes, zona proyectos, 3 en la nube. vale, proyecto nuevo tamaño M", bol)
chequea("respuesta del usuario registra modo y tamaño (sin git)", "registrado" in ln and R.modo_de(flor) == "nuevo"
        and R.es_real(flor), (ln, R.perfil_de(flor)))
chequea("esa respuesta no cambia el modo ni el tamaño del repo del chat",
        HT.aviso_capas(d) == "" and HT.aviso_modo_trabajo({**d, "invocationNum": 1}) == ""
        and R.modo_de(bol) == "propio_en_marcha" and not (bol / "qa.json").exists())
chequea("qa.json con tamaño en la carpeta nueva", json.loads((flor / "qa.json").read_text("utf-8"))["tamano"] == "M")
x = llamar("write_file", w(flor / "PLAN.md"), bol, c)
chequea("la carpeta pedida es zona aunque el chat este en otra", x["decision"] in ("auto_approve", "allow"), x)
x = llamar("write_file", w(flor / "app.py"), bol, c)
chequea("proyecto nuevo M: la puerta de capas SI frena el codigo", x["decision"] == "deny" and "CAPAS" in x["reason"], x)
x = llamar("write_file", w(solo_nova / "a.md"), bol, c)
chequea("carpeta que solo decidio Nova: no es zona", x["decision"] != "auto_approve", x)
x = llamar("write_file", w(zona / "suelto.md"), bol, c)
chequea("MIS_PROYECTOS entera no es zona", x["decision"] == "force_ask", x)
x = llamar("run_command", {"CommandLine": f'Remove-Item -Recurse "{flor}"', "Cwd": str(bol)}, bol, c)
chequea("borrar en la carpeta pedida sigue preguntando", x["decision"] in ("force_ask", "deny"), x)
x = llamar("run_command", {"CommandLine": f'Set-Content "{flor / ".env"}" "API_KEY=valor-de-prueba"',
                           "Cwd": str(flor)}, bol, c)
chequea("las claves siguen frenando en la carpeta pedida", x["decision"] != "auto_approve", x)
(zona / "Otra_Cosa").mkdir()
(zona / "Otra_Cosa" / "a.txt").write_text("x", encoding="utf-8")
dice(nv("neg"), "no toques otra cosa que no sea esto", bol)
x = llamar("write_file", w(zona / "Otra_Cosa" / "b.md"), bol, nv("neg"))
chequea("carpeta mencionada negada no es zona", x["decision"] == "force_ask", x)

# ------------------------------------------------------------------- algo concreto en proyecto armado
c = nv("conc")
(bol / "src" / "panel.js").write_text("a\n", encoding="utf-8")
ln, _ = dice(c, "arregla el boton de entrar, no toques lo demás", bol)
chequea("'solo X' activa el alcance y avisa en una linea", ln.startswith("[ALCANCE]") and "fija" in ln and "\n" not in ln, ln)
x = llamar("write_file", w(bol / "src" / "m0.py"), bol, c)
chequea("sin declarar alcance no edita codigo", x["decision"] == "deny" and "declara" in x["reason"], x)
cli = f'& $env:NOVA_PYTHON "{AQUI / "nova_alcance_tarea.py"}"'
x = llamar("run_command", {"CommandLine": f'{cli} fija "{bol}" --funcion "color del boton" --permitir .', "Cwd": str(bol)}, bol, c)
chequea("alcance = todo el repo: rechazado", x["decision"] == "deny" and "amplio" in x["reason"], x)
x = llamar("run_command", {"CommandLine": f'{cli} fija "{bol}" --funcion "color del boton" --permitir src/m0.py', "Cwd": str(bol)},
           bol, c)
chequea("declarar el alcance pasa sin preguntar (aunque diga 'del')", x["decision"] == "auto_approve", x)
x = llamar("write_file", w(bol / "src" / "m0.py"), bol, c)
chequea("dentro del alcance pasa", x["decision"] == "auto_approve", x)
x = llamar("write_file", w(bol / "tests" / "test_m0.py"), bol, c)
chequea("test de lo tocado cuenta dentro", x["decision"] == "auto_approve", x)
x = llamar("write_file", w(bol / "src" / "nuevo.py"), bol, c)
chequea("crear fuera del alcance: force_ask con archivo y alcance", x["decision"] == "force_ask"
        and "src/nuevo.py" in x["reason"] and "src/m0.py" in x["reason"] and "usuario decide" in x["reason"], x)
x = llamar("write_file", w(bol / "tests" / "test_otra.py"), bol, c)
chequea("test de otra cosa: fuera", x["decision"] == "force_ask", x)
x = llamar("run_command", {"CommandLine": 'Set-Content src\\m1.py "x"', "Cwd": str(bol)}, bol, c)
chequea("escritura por run_command fuera del alcance: force_ask", x["decision"] == "force_ask" and "ALCANCE" in x["reason"], x)
amplia = {"CommandLine": f'{cli} amplia "{bol}" --permitir src/m1.py', "Cwd": str(bol)}
x = llamar("run_command", amplia, bol, c)
chequea("Nova no amplia sola", x["decision"] == "deny" and "confirmacion" in x["reason"], x)
dice(c, "sí, amplía", bol)
x = llamar("run_command", amplia, bol, c)
chequea("con el si del usuario amplia", x["decision"] == "auto_approve", x)
x = llamar("write_file", w(bol / "src" / "m1.py"), bol, c)
chequea("lo ampliado ya pasa", x["decision"] == "auto_approve", x)
hijo = BASE / "hijo.jsonl"
hijo.write_text(json.dumps({"type": "SYSTEM_MESSAGE", "content": "[Message] sender=" + "0" * 8 + "-0000-0000-0000-"
                            + "0" * 12 + " hazlo"}) + "\n", encoding="utf-8")
d = json.loads(A.archivo().read_text("utf-8"))
d["00000000-0000-0000-0000-000000000000"] = d[c]
A.archivo().write_text(json.dumps(d), encoding="utf-8")
x = llamar("write_file", w(bol / "src" / "m2.py"), bol, nv("hijo"), str(hijo))
chequea("un subagente hereda el alcance del padre", x["decision"] == "force_ask" and "ALCANCE" in x["reason"], x)
ln, _ = dice(nv("duda"), "solo quiero mirar como va", bol)
x = llamar("write_file", w(bol / "src" / "m2.py"), bol, nv("duda"))
chequea("sin claridad: aviso una vez, sin freno", ln.startswith("[ALCANCE]") and x["decision"] == "auto_approve", (ln, x))
chequea("...y no se repite", dice(nv("duda"), "solo una duda", bol)[0] == "")
chequea("'no solo construyelo' no activa", A.clasificar("jajaja no solo construyelo, es personal") == "")
chequea("'y nada mas?' en una pregunta no activa", A.clasificar("le conecto el cable y nada mas?") != "concreto")
chequea("'rehaz toda la web' no es concreto", A.clasificar("cambia el diseño de toda la web") == "")

# ------------------------------------------------------------------- lecturas: archivo tocado y stack
cfg = NL.cargar_config()
py = repo("otros/py", "https://github.com/Usuario-Prueba/py.git")
pedido = "es el proyecto de flor, lo desplegamos en un vps con plesk y laravel no, el servidor de render"
for n, f in enumerate(("index.html", "estilos.css", "app.js")):
    tema, mot = NL.comprobar_freno(nv(f"lec{n}"), "edit_file", {"Path": str(py / f)}, pedido)
    chequea(f"proyecto python: editar {f} no pide laravel ni proveedores", "laravel" not in mot and "proveedores" not in mot, mot)
tema, mot = NL.comprobar_freno(nv("lecphp"), "edit_file", {"Path": str(py / "a.php")}, "")
if (NL.NOVA_HOME / "antigravity/almacen/skills/laravel-php/SKILL.md").is_file():  # sin su guia instalada no se pide nada
    chequea("un .php SI pide laravel-php", "laravel-php" in mot, mot)
tema, mot = NL.comprobar_freno(nv("lecren"), "edit_file", {"Path": str(py / "vercel.json")}, "")
if (NL.NOVA_HOME / "antigravity/almacen/skills/proveedores-cloud/SKILL.md").is_file():
    chequea("vercel.json SI pide proveedores", "proveedores-cloud" in mot, mot)
lanza = lambda cmd, t: NL._es_script_del_tema(cmd, [t], cfg)
chequea("nombrar arquitectura.py no es lanzarlo",
        not lanza('Get-ChildItem -Recurse -Include "diagnostico_capas.py","arquitectura.py"', "construccion"))
chequea("lanzar arquitectura.py si", lanza('& $env:NOVA_PYTHON "C:\\x\\arquitectura.py" .', "construccion"))
chequea("npm audit no pide guia", not lanza('Set-Location "x"; npm audit; exit 0', "seguridad_multilenguaje"))
chequea("cargo audit, ffmpeg, php artisan y web.py diseno siguen", all((
    lanza("cargo audit", "seguridad_multilenguaje"), lanza(r'& "C:\bin\ffmpeg.exe" -i a.mp4 b.mp4', "video_edicion"),
    lanza("php artisan migrate", "laravel_php"), lanza("python x/web.py diseno", "web_diseno"),
    lanza("git push heroku main", "proveedores_cloud"))))
chequea("echo de un comando no lo lanza", not lanza('Write-Output "php artisan migrate"', "laravel_php"))

# marca por proyecto y subagentes
home_real = NL.NOVA_HOME
NL.NOVA_HOME = BASE / "guias"
g = NL.NOVA_HOME / "antigravity" / "almacen" / "skills" / "laravel-php" / "SKILL.md"
g.parent.mkdir(parents=True)
g.write_text("a\nb\n", encoding="utf-8")
php = {"Path": str(py / "a.php")}
NL.registrar_lectura(nv("m1"), "read_file", {"Path": str(g)})
chequea("con la guia leida edita", NL.comprobar_freno(nv("m1"), "edit_file", php)[1] == "")
chequea("conversacion nueva, mismo proyecto: no bloquea pero avisa con la ruta",
        NL.comprobar_freno(nv("m2"), "edit_file", php)[1] == "" and str(g) in NL.AVISO_MARCA, NL.AVISO_MARCA)
NL.comprobar_freno(nv("m2"), "edit_file", php)
chequea("el aviso sale una sola vez", NL.AVISO_MARCA == "")
chequea("otro proyecto: se vuelve a pedir", NL.comprobar_freno(nv("m3"), "edit_file", {"Path": str(vacio / "a.php")})[1] != "")
g.write_text("a\nb\nc\n", encoding="utf-8")
chequea("si la guia cambia, se vuelve a pedir", NL.comprobar_freno(nv("m4"), "edit_file", php)[1] != "")
chequea("subagente sin la guia en su encargo: no se le bloquea",
        NL.comprobar_freno(nv("s1"), "edit_file", php, transcript=str(hijo))[1] == "")
h2 = BASE / "hijo2.jsonl"
h2.write_text(json.dumps({"type": "SYSTEM_MESSAGE", "content": "[Message] sender=abc lee la skill laravel-php"}) + "\n",
              encoding="utf-8")
chequea("subagente con la guia en su encargo: si", NL.comprobar_freno(nv("s2"), "edit_file", php, transcript=str(h2))[1] != "")
NL.registrar_lectura(nv("h1"), "read_file", {"Path": str(g)})
llamar("write_file", w(py / "a.php"), py, nv("h1"))
x = llamar("write_file", w(py / "a.php"), py, nv("h2"))
chequea("el aviso de guia ya leida llega en la respuesta del hook", x["decision"] == "auto_approve"
        and "GUIA ya leida" in x.get("reason", ""), x)
x = llamar("run_command", {"CommandLine": f'Get-Content "{zona / "Nada" / "README.md"}" 2>$null', "Cwd": str(bol)}, bol, nv("lee"))
chequea("leer algo de una carpeta que no existe no pregunta por proyecto nuevo", "PROYECTO NUEVO" not in x.get("reason", ""), x)
NL.NOVA_HOME = home_real

# ------------------------------------------------------------------- sandbox en subagente (transcript inventado)
import charlas_inventadas  # noqa: E402

FIX = charlas_inventadas.sandbox_denegado()
BYP = {"CommandLine": '& $env:NOVA_PYTHON -m pytest "G:\\demo\\tests" -q', "BypassSandbox": "true"}


def sandbox(conv, lineas, hijo_nuevo_mensaje=True):
    tp = BASE / f"{conv}.jsonl"
    tp.write_text("".join(lineas), encoding="utf-8")
    if hijo_nuevo_mensaje:
        AT.nuevo_mensaje(conv, str(tp))  # invocationNum 0 al llegar el mensaje del padre
    return AT.deny_bypass(conv, "run_command", BYP, str(tp))


chequea("hijo: bypass tras denegacion (sin haber pasado por el hook) = deny", "SANDBOX" in sandbox(nv("sb1"), FIX[:4]))
tp = BASE / "sb2.jsonl"
tp.write_text("".join(FIX[:3]), encoding="utf-8")
AT.pre_linea({"conversationId": nv("sb2"), "transcriptPath": str(tp)})  # lee la denegacion
chequea("hijo: el mensaje del padre no limpia la denegacion (caso real)", "SANDBOX" in sandbox(nv("sb2"), FIX[:4]))
chequea("hijo sin denegacion previa: bypass = deny (al padre no le toca autorizarlo)", "SANDBOX" in sandbox(nv("sb3"), [FIX[0], FIX[3]]))
normal = ['{"type":"USER_INPUT","content":"x"}\n'] + FIX[1:3]
tp = BASE / "sb4.jsonl"
tp.write_text("".join(normal), encoding="utf-8")
AT.pre_linea({"conversationId": nv("sb4"), "transcriptPath": str(tp)})
chequea("conversacion normal: un mensaje del usuario si limpia (como hoy)", sandbox(nv("sb4"), normal) == "")

# 22/12: el proyecto pedido se recuerda en charlas de mas de 20 mensajes (caso real: 45 permisos en una tarde)
_fdp = str(Path(("G:" if _os_tp.name == "nt" else "") + "/nube/cosas/MIS_PROYECTOS/Panaderia_Demo_Clientes/ui/app.js"))
_cl = nv("larga")
P.turno(_cl, "Panaderia Demo Clientes, zona proyectos, montalo")
chequea("charla larga: recien pedido cuenta como zona", bool(P.confirmadas(_cl, [_fdp])))
for _i in range(30):
    P.turno(_cl, f"mensaje suelto {_i}")
chequea("charla larga: 30 mensajes despues sigue siendo zona", bool(P.confirmadas(_cl, [_fdp])))
chequea("charla larga: otra carpeta que el usuario no pidio, no", not P.confirmadas(_cl, [_fdp.replace("Panaderia_Demo_Clientes", "Otra_Cosa_Web")]))
P.turno(_cl, "ahora no toques panaderia demo clientes")
chequea("charla larga: si el usuario dice que no se toque, deja de ser zona", not P.confirmadas(_cl, [_fdp]))
for _i in range(30):
    P.turno(_cl, f"mensaje suelto {_i}")
chequea("charla larga: el 'no toques' tambien se recuerda", not P.confirmadas(_cl, [_fdp]))

print(f"{ok}/{total}")
import shutil  # noqa: E402

shutil.rmtree(BASE, ignore_errors=True)
sys.exit(0 if ok == total else 1)
