# -*- coding: utf-8 -*-
"""15/12 (QA A5): pruebas de android.py y escritorio.py. Todo con ejecutables FALSOS (adb, maestro, emulator) en una
carpeta temporal al principio del PATH y un adaptador falso de pywinauto: no se toca ningun movil, emulador ni ventana.
Ejecutar: python n3/test_plataformas_movil.py (sale 1 si algo falla)."""
import base64
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


BASE = Path(tempfile.mkdtemp(prefix="nova_plat_"))
_n = [0]

TXT_SIN_MOVIL = "no cubierto: conecta el m\u00f3vil por USB con depuraci\u00f3n USB activada"
SECRETO = "dato_prueba_123"        # valor de una variable de entorno que NUNCA debe aparecer en los archivos de salida


def png():
    """PNG de 2x1 pixeles de colores distintos (valido, para el comprobador de capturas)."""
    def trozo(t, d):
        c = t + d
        return len(d).to_bytes(4, "big") + c + (zlib.crc32(c) & 0xFFFFFFFF).to_bytes(4, "big")
    raw = b"\x00" + b"\xff\x00\x00" + b"\x00\x00\xff"
    return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", (2).to_bytes(4, "big") + (1).to_bytes(4, "big") + b"\x08\x02\x00\x00\x00") \
        + trozo(b"IDAT", zlib.compress(raw)) + trozo(b"IEND", b"")


FAKE_PY = r'''
import base64, json, os, sys
nombre, a = sys.argv[1], sys.argv[2:]
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"n": nombre, "a": a}) + "\n")
if nombre in ("emulator", "avdmanager"):
    open(os.environ["FAKE_MARCA"], "w").write("llamado")
    sys.exit(0)
esc = json.load(open(os.environ["FAKE_ESC"], encoding="utf-8"))
def salir(txt, code=0):
    sys.stdout.write(txt)
    sys.stdout.flush()
    sys.exit(code)
if nombre == "maestro":
    m = esc.get("maestro", {})
    sal = a[a.index("--output") + 1]
    open(sal, "w", encoding="utf-8").write(m.get("junit", ""))
    # una herramienta "con fugas": repite en su salida los valores de -e
    eco = " ".join(a[i + 1] for i, x in enumerate(a) if x == "-e")
    salir("maestro corriendo " + eco + "\n", m.get("code", 0))
if a[:1] == ["-s"]:
    a = a[2:]
if a[:1] == ["devices"]:
    salir(esc["devices"])
if a[:2] == ["logcat", "-c"]:
    salir("")
if a[:2] == ["logcat", "-d"]:
    salir(esc.get("logcat", ""))
if a[:1] == ["install"]:
    i = esc.get("install", {})
    salir(i.get("out", "Success\n"), i.get("code", 0))
if a[:3] == ["shell", "getprop", "ro.product.model"]:
    salir(esc.get("model", "Pixel Falso") + "\n")
if a[:2] == ["shell", "monkey"]:
    salir("Events injected: 1\n")
if a[:2] == ["shell", "dumpsys"]:
    salir(esc.get("dumpsys", ""))
if a[:2] == ["shell", "pidof"]:
    salir(esc.get("pidof", ""))
if a[:1] == ["exec-out"]:
    sys.stdout.buffer.write(base64.b64decode(esc["png"]))
    sys.exit(0)
sys.stderr.write("fake: comando no previsto %r\n" % (a,))
sys.exit(1)
'''


def preparar_bin(herramientas):
    """Carpeta con ejecutables falsos para las herramientas pedidas. Devuelve la ruta."""
    _n[0] += 1
    d = BASE / f"bin{_n[0]}"
    d.mkdir()
    (d / "fake.py").write_text(FAKE_PY, encoding="utf-8")
    for h in herramientas:
        if os.name == "nt":
            (d / f"{h}.cmd").write_text(f'@"{sys.executable}" "{d / "fake.py"}" {h} %*\r\n', encoding="utf-8")
        else:
            (d / h).write_text(f'#!/bin/sh\nexec "{sys.executable}" "{d / "fake.py"}" {h} "$@"\n', encoding="utf-8")
            (d / h).chmod(0o755)
    return d


def escenario(**over):
    e = {"devices": "List of devices attached\nR58M123\tdevice\n\n", "model": "Pixel Falso",
         "dumpsys": "    mResumedActivity: ActivityRecord{1 u0 com.demo.app/.MainActivity t5}\n",
         "png": base64.b64encode(png()).decode(), "logcat": "I/ActivityManager: Start proc com.demo.app\n"}
    e.update(over)
    return e


JUNIT_OK = '<testsuites><testsuite name="s" tests="1"><testcase name="entrar" classname="entrar"/></testsuite></testsuites>'
JUNIT_MAL = ('<testsuites><testsuite name="s" tests="1" failures="1"><testcase name="entrar" classname="entrar">'
             '<failure message="Assertion is false: Hola is visible"/></testcase></testsuite></testsuites>')


def proyecto(movil=None, yamls=True, apk=True):
    _n[0] += 1
    p = BASE / f"proy{_n[0]}"
    p.mkdir()
    cfg = {"apk": "app.apk", "paquete": "com.demo.app", "maestro": "qa_maestro", "espera_s": 0}
    cfg.update(movil or {})
    (p / "qa.json").write_text(json.dumps({"nombre": "demo", "movil": cfg}), encoding="utf-8")
    if apk:
        (p / "app.apk").write_bytes(b"PK-falso")
    if yamls:
        (p / "qa_maestro").mkdir()
        (p / "qa_maestro" / "entrar.yaml").write_text(
            "appId: com.demo.app\n---\n- launchApp\n- tapOn: \"Correo\"\n- inputText: ${QA_USUARIO}\n- assertVisible: \"Hola\"\n",
            encoding="utf-8")
        (p / "qa_maestro" / "config.yaml").write_text('flows:\n  - "*"\n', encoding="utf-8")
    return p


def android(herramientas, esc, proy, extra=None, env_extra=None, con_path_real=False):
    """Lanza android.py como proceso con PATH = falsos + System32. Devuelve (codigo, salida_dir, json, md, llamadas, marca)."""
    b = preparar_bin(herramientas)
    _n[0] += 1
    sal = BASE / f"sal{_n[0]}"
    log = BASE / f"log{_n[0]}.jsonl"
    marca = BASE / f"marca{_n[0]}.txt"
    escf = BASE / f"esc{_n[0]}.json"
    escf.write_text(json.dumps(esc), encoding="utf-8")
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    sistema = f"{sysroot}\\System32;{sysroot}" if os.name == "nt" else "/usr/bin:/bin"
    env = dict(os.environ)
    for k in ("ANDROID_HOME", "ANDROID_SDK_ROOT", "QA_USUARIO"):
        env.pop(k, None)
    env.update(PATH=f"{b}{os.pathsep}{sistema}", FAKE_LOG=str(log), FAKE_MARCA=str(marca), FAKE_ESC=str(escf),
               PYTHONIOENCODING="utf-8")
    env.update(env_extra or {})
    cmd = [sys.executable, str(AQUI / "android.py"), "--proyecto", str(proy), "--salida", str(sal), "--tope", "120"] + (extra or [])
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
    j = json.loads((sal / "android.json").read_text(encoding="utf-8")) if (sal / "android.json").exists() else None
    md = (sal / "android.md").read_text(encoding="utf-8") if (sal / "android.md").exists() else ""
    llamadas = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return r.returncode, sal, j, md, llamadas, marca, r.stdout


def termina_en_no_cubierto(md):
    cab = [ln for ln in md.splitlines() if ln.startswith("## ")]
    return bool(cab) and cab[-1] == "## No cubierto"


def todo_texto(carpeta):
    return "\n".join(f.read_text(encoding="utf-8", errors="replace") for f in Path(carpeta).rglob("*")
                     if f.is_file() and f.suffix in (".json", ".md", ".txt", ".log", ".xml"))


marcas = []
TODAS = ["adb", "emulator", "avdmanager"]

# ---- 1. sin adb
c, sal, j, md, ll, marca, out = android(["emulator"], escenario(), proyecto())
check("android: sin adb -> codigo 2", c == 2, out)
check("android: sin adb -> no cubierto exacto", j and "no cubierto: sin adb" in j["no_cubierto"], j and j["no_cubierto"])
check("android: sin adb -> ids INCOMPLETO", j and all(j["ids"].get(i) == "INCOMPLETO" for i in ("MOV-05", "MOV-06", "MOV-07")))
check("android: sin adb -> md termina en No cubierto", termina_en_no_cubierto(md))
marcas.append(marca)

# ---- 2. sin dispositivo
c, sal, j, md, ll, marca, out = android(TODAS, escenario(devices="List of devices attached\n\n"), proyecto())
check("android: sin dispositivo -> codigo 2", c == 2, out)
check("android: sin movil -> texto exacto nuevo", j and TXT_SIN_MOVIL in j["no_cubierto"], j and j["no_cubierto"])
check("android: sin movil -> el md trae los pasos de la depuracion USB", "7 veces" in md and "adb devices" in md)
check("android: sin movil -> nunca se instala ni se abre", not any(x["a"][:1] in (["install"],) for x in ll))
check("android: sin movil -> md termina en No cubierto", termina_en_no_cubierto(md))
marcas.append(marca)

# ---- 3. unauthorized
c, sal, j, md, ll, marca, out = android(TODAS, escenario(devices="List of devices attached\nR58M123\tunauthorized\n"), proyecto())
check("android: unauthorized -> codigo 2 y aviso de aceptar la depuracion",
      c == 2 and j and any("unauthorized" in a["que"] and "acepta la depuraci\u00f3n USB" in a["que"] for a in j["avisos"]), out)
marcas.append(marca)

# ---- 4. install falla
c, sal, j, md, ll, marca, out = android(TODAS, escenario(install={"code": 1, "out": "Failure [INSTALL_FAILED_OLDER_SDK]\n"}), proyecto())
check("android: install falla -> FALLA MOV-05, codigo 1", c == 1 and j and j["ids"].get("MOV-05") == "FALLA", out)
check("android: install falla -> no se abre la app", not any(x["a"][-3:-1] == ["-c", "android.intent.category.LAUNCHER"] or "monkey" in x["a"] for x in ll))
marcas.append(marca)

# ---- 5. todo bien, sin maestro
c, sal, j, md, ll, marca, out = android(TODAS, escenario(), proyecto())
check("android: sin maestro -> MOV-05 y MOV-06 OK, MOV-07 INCOMPLETO",
      j and j["ids"].get("MOV-05") == "OK" and j["ids"].get("MOV-06") == "OK" and j["ids"].get("MOV-07") == "INCOMPLETO", j and j["ids"])
check("android: sin maestro -> codigo 2 y texto exacto", c == 2 and j and "no cubierto: sin maestro (instalarlo en el PC)" in j["no_cubierto"])
check("android: captura inicio.png y logcat.txt existen", (sal / "capturas" / "inicio.png").is_file() and (sal / "logcat.txt").is_file())
check("android: el md lista modelo, APK y termina en No cubierto", "Pixel Falso" in md and "app.apk" in md and termina_en_no_cubierto(md))
check("android: install -r con el serial elegido", any(x["a"][:3] == ["-s", "R58M123", "install"] for x in ll))
marcas.append(marca)

# ---- 6. sin YAML
c, sal, j, md, ll, marca, out = android(TODAS + ["maestro"], escenario(), proyecto(yamls=False))
check("android: sin YAML -> no cubierto de flujos Maestro", j and any("sin flujos Maestro" in x for x in j["no_cubierto"]) and j["ids"].get("MOV-07") == "INCOMPLETO")
marcas.append(marca)

# ---- 7. maestro con fallo + variables
e = escenario(maestro={"junit": JUNIT_MAL, "code": 1})
c, sal, j, md, ll, marca, out = android(TODAS + ["maestro"], e, proyecto(), env_extra={"QA_USUARIO": SECRETO})
check("android: maestro con fallo -> FALLA MOV-07, codigo 1", c == 1 and j and j["ids"].get("MOV-07") == "FALLA", out)
mae = [x for x in ll if x["n"] == "maestro"]
check("android: maestro recibe -e NOMBRE=valor", mae and "-e" in mae[0]["a"] and f"QA_USUARIO={SECRETO}" in mae[0]["a"], mae)
check("android: maestro usa --device y --format junit", mae and mae[0]["a"][:3] == ["--device", "R58M123", "test"] and "junit" in mae[0]["a"])
check("android: el valor de la variable no esta en NINGUN archivo de salida (aunque maestro lo repita)", SECRETO not in todo_texto(sal) and SECRETO not in out)
check("android: en el informe solo el nombre de la variable", "QA_USUARIO" in md and j and j.get("variables_pasadas") == ["QA_USUARIO"])
marcas.append(marca)

# ---- 8. maestro bien
c, sal, j, md, ll, marca, out = android(TODAS + ["maestro"], escenario(maestro={"junit": JUNIT_OK, "code": 0}), proyecto(),
                                        env_extra={"QA_USUARIO": SECRETO})
check("android: todo OK con maestro -> codigo 0 y MOV-07 OK", c == 0 and j and j["ids"] == {"MOV-05": "OK", "MOV-06": "OK", "MOV-07": "OK"}, (c, j and j["ids"], out))
check("android: sin FALLA el md sigue terminando en No cubierto", termina_en_no_cubierto(md))
marcas.append(marca)

# ---- 9. variable sin definir
c, sal, j, md, ll, marca, out = android(TODAS + ["maestro"], escenario(maestro={"junit": JUNIT_OK}), proyecto())
check("android: variable sin definir -> flujo INCOMPLETO y maestro no se lanza",
      j and j["ids"].get("MOV-07") == "INCOMPLETO" and not any(x["n"] == "maestro" for x in ll) and any("QA_USUARIO" in a["que"] for a in j["avisos"]), j and j["avisos"])
marcas.append(marca)

# ---- 10. FATAL EXCEPTION y ANR
crash = ("E/AndroidRuntime: FATAL EXCEPTION: main\nE/AndroidRuntime: Process: com.demo.app, PID: 123\n"
         "E/AndroidRuntime: java.lang.RuntimeException: boom\nAuthorization: Bearer abcdef123456\n")
c, sal, j, md, ll, marca, out = android(TODAS, escenario(logcat=crash), proyecto())
check("android: FATAL EXCEPTION -> FALLA MOV-06, codigo 1", c == 1 and j and j["ids"].get("MOV-06") == "FALLA", out)
check("android: logcat.txt redacta el Bearer", "abcdef123456" not in (sal / "logcat.txt").read_text(encoding="utf-8"))
c, sal, j, md, ll, marca, out = android(TODAS, escenario(logcat="E/ActivityManager: ANR in com.demo.app (com.demo.app/.Main)\n"), proyecto())
check("android: ANR in <paquete> -> FALLA MOV-06", j and j["ids"].get("MOV-06") == "FALLA")
marcas.append(marca)

# ---- 11. movil fisico + emulador -> el fisico
c, sal, j, md, ll, marca, out = android(
    TODAS, escenario(devices="List of devices attached\nemulator-5554\tdevice\nR58M123\tdevice\n"), proyecto())
inst = [x for x in ll if "install" in x["a"]]
check("android: fisico + emulator conectados -> usa el fisico", inst and inst[0]["a"][:2] == ["-s", "R58M123"], inst)
check("android: con el AVD abierto y permitir_avd apagado hay aviso",
      j and any("AVD abierto pero permitir_avd est\u00e1 desactivado" in a["que"] for a in j["avisos"]), j and j["avisos"])
marcas.append(marca)

# ---- 12. solo emulador, sin permitir -> INCOMPLETO
c, sal, j, md, ll, marca, out = android(TODAS, escenario(devices="List of devices attached\nemulator-5554\tdevice\n"), proyecto())
check("android: solo emulator sin permitir_avd -> INCOMPLETO con el texto nuevo",
      c == 2 and j and TXT_SIN_MOVIL in j["no_cubierto"] and not any("install" in x["a"] for x in ll), (c, j and j["no_cubierto"]))
check("android: solo emulator sin permitir_avd -> aviso", j and any("permitir_avd est\u00e1 desactivado" in a["que"] for a in j["avisos"]))
marcas.append(marca)

# ---- 13. solo emulador, con permitir_avd (qa.json y flag)
for etiqueta, proy, extra in (("qa.json", proyecto({"permitir_avd": True}), None), ("--permitir-avd", proyecto(), ["--permitir-avd"])):
    c, sal, j, md, ll, marca, out = android(TODAS, escenario(devices="List of devices attached\nemulator-5554\tdevice\n"), proy, extra)
    inst = [x for x in ll if "install" in x["a"]]
    check(f"android: solo emulator con permitir_avd ({etiqueta}) -> lo usa", inst and inst[0]["a"][:2] == ["-s", "emulator-5554"] and j["ids"].get("MOV-05") == "OK", (inst, j and j["ids"]))
    marcas.append(marca)

# ---- 14. jamas se llama a emulator
check("android: jamas se llama a emulator ni avdmanager (ninguna marca)", not any(m.exists() for m in marcas), [str(m) for m in marcas if m.exists()])

# ---- escritorio (adaptador falso)
import escritorio  # noqa: E402


class UiFalsa:
    """Adaptador falso de pywinauto. `ausentes`: controles que no existen; `cierra`: si el proceso termina al cerrar."""
    ultimo = None

    def __init__(self, ausentes=(), cierra=True):
        self.ausentes, self.cierra = set(ausentes), cierra
        self.eventos, self.matado = [], False
        UiFalsa.ultimo = self

    def abrir(self, exe, args, titulo, espera_s):
        self.eventos.append(("abrir", exe))

    def _hay(self, t):
        if t in self.ausentes:
            raise escritorio.ControlNoEncontrado(f"control \u00ab{t}\u00bb no encontrado")

    def clic(self, t):
        self._hay(t)
        self.eventos.append(("clic", t))

    def rellenar(self, t, v):
        self._hay(t)
        self.eventos.append(("rellenar", t, v))

    def espera_texto(self, t, s):
        self._hay(t)
        self.eventos.append(("texto", t))

    def capturar(self, ruta):
        Path(ruta).write_bytes(png())

    def redimensionar(self, w, h):
        self.eventos.append(("tam", w, h))

    def cerrar_y_esperar(self, max_s):
        self.eventos.append(("cerrar",))
        return self.cierra

    def matar(self):
        self.matado = True


def proyecto_esc(extra=None):
    _n[0] += 1
    p = BASE / f"esc_proy{_n[0]}"
    (p / "dist").mkdir(parents=True)
    (p / "dist" / "app.exe").write_bytes(b"MZ")
    cfg = {"exe": "dist/app.exe", "titulo": ".*App.*", "espera_s": 5,
           "pantallas": [{"nombre": "inicio", "pasos": []},
                         {"nombre": "ajustes", "pasos": [{"clic": "Ajustes"}, {"rellenar": "Correo", "valor_env": "QA_USUARIO"},
                                                         {"espera_texto": "Preferencias"}]}],
           "tamanos": [[1280, 800], [1920, 1080]]}
    cfg.update(extra or {})
    (p / "qa.json").write_text(json.dumps({"nombre": "demo", "escritorio": cfg}), encoding="utf-8")
    return p


def escritorio_run(proy, fabrica, env=None):
    _n[0] += 1
    sal = BASE / f"esc_sal{_n[0]}"
    viejo = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    buf = io.StringIO()
    codigo = None
    try:
        with contextlib.redirect_stdout(buf):
            try:
                escritorio.main(["--proyecto", str(proy), "--salida", str(sal), "--tope", "120"], fabrica=fabrica)
            except SystemExit as e:
                codigo = e.code
    finally:
        for k, v in viejo.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    j = json.loads((sal / "escritorio.json").read_text(encoding="utf-8")) if (sal / "escritorio.json").exists() else None
    md = (sal / "escritorio.md").read_text(encoding="utf-8") if (sal / "escritorio.md").exists() else ""
    return codigo, sal, j, md, buf.getvalue()


# OK
c, sal, j, md, out = escritorio_run(proyecto_esc(), UiFalsa, {"QA_USUARIO": SECRETO})
ids = j["ids"] if j else {}
check("escritorio: todo OK -> codigo 0 y ESC-04/06/07/09 OK", c == 0 and ids == {"ESC-04": "OK", "ESC-06": "OK", "ESC-07": "OK", "ESC-09": "OK"}, (c, ids, out))
check("escritorio: capturas de inicio, de cada pantalla y de cada tamano",
      all((sal / "capturas" / f).is_file() for f in ("inicio.png", "inicio.png", "ajustes.png", "inicio_1280x800.png", "ajustes_1920x1080.png")))
check("escritorio: el proceso se mata siempre", UiFalsa.ultimo.matado)
check("escritorio: el valor de la variable no sale en ningun informe", SECRETO not in todo_texto(sal) and SECRETO not in out)
check("escritorio: md termina en No cubierto y dice que ESC-09 es manual", termina_en_no_cubierto(md) and "manual" in md.split("## No cubierto")[-1].lower() or "valora" in md)

# control que no aparece
c, sal, j, md, out = escritorio_run(proyecto_esc(), lambda: UiFalsa(ausentes={"Ajustes"}), {"QA_USUARIO": SECRETO})
check("escritorio: control ausente -> FALLA ESC-06, codigo 1", c == 1 and j and j["ids"].get("ESC-06") == "FALLA", (c, j and j["ids"]))
check("escritorio: control ausente -> aun asi cierra y mata", UiFalsa.ultimo.matado and ("cerrar",) in UiFalsa.ultimo.eventos)
check("escritorio: control ausente -> md termina en No cubierto", termina_en_no_cubierto(md))

# el proceso no cierra
c, sal, j, md, out = escritorio_run(proyecto_esc(), lambda: UiFalsa(cierra=False), {"QA_USUARIO": SECRETO})
check("escritorio: proceso que no cierra -> FALLA ESC-07, codigo 1 y se mata",
      c == 1 and j and j["ids"].get("ESC-07") == "FALLA" and UiFalsa.ultimo.matado, (c, j and j["ids"]))

# sin pywinauto


def sin_pywinauto():
    raise ImportError("No module named 'pywinauto'")


c, sal, j, md, out = escritorio_run(proyecto_esc(), sin_pywinauto)
check("escritorio: sin pywinauto -> INCOMPLETO (2) con el texto", c == 2 and j and
      "sin pywinauto: reinstala el entorno con qa/n3/instalar_entorno.py" in j["no_cubierto"], (c, j and j["no_cubierto"]))
check("escritorio: sin pywinauto -> md termina en No cubierto", termina_en_no_cubierto(md))

# variable de entorno sin definir y config invalida
c, sal, j, md, out = escritorio_run(proyecto_esc(), UiFalsa, {})
check("escritorio: variable sin definir -> INCOMPLETO en ESC-06 (no FALLA)", c == 2 and j and j["ids"].get("ESC-06") == "INCOMPLETO", (c, j and j["ids"]))
c, sal, j, md, out = escritorio_run(proyecto_esc({"pantallas": [{"nombre": "x", "pasos": [{"pulsar": "A"}]}]}), UiFalsa)
check("escritorio: paso desconocido -> config invalida (3)", c == 3, c)

print(f"{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
