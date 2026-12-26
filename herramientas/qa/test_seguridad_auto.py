"""15/12 (plan de las 7 capas, F2): pruebas de seguridad_auto.py (lanzador de semgrep, gitleaks y osv-scanner para el QA nivel 3)
y de su enganche en n3/integracion.py (area "seguridad"). Los escaneres REALES no se usan nunca: `nova_seguridad._exe` se sustituye por
ejecutables falsos (en una carpeta temporal) que imprimen el JSON que cada escaner espera y salen con el codigo esperado.
Todo en carpetas temporales. Ejecutar: python test_seguridad_auto.py"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_segauto_"))
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida")
os.environ["NOVA_QA_LISTAS"] = str(BASE / "listas")
os.environ["QA_N3_ENTORNO"] = str(BASE / "no_existe")
os.environ.pop("QA_N3_PYTHON", None)
sys.path.insert(0, str(AQUI))


def cargar(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


SA = cargar("test_seguridad_auto_mod", AQUI / "seguridad_auto.py")
INT = cargar("test_n3_integracion_mod", AQUI / "n3" / "integracion.py")
NS = SA._ns()  # el modulo nova_seguridad que usa SA (se le sustituye _exe)
EXE: dict = {}  # nombre -> ruta del falso | None (ausente)
NS._exe = lambda nombre: EXE.get(nombre)

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


FALSOS = BASE / "falsos"
FALSOS.mkdir()
_n = [0]


def guion(ruta, cuerpo):
    """Ejecutable falso de macOS y Linux."""
    ruta.write_text("#!/bin/sh\n" + cuerpo, encoding="utf-8")
    ruta.chmod(0o755)
    return str(ruta)


def falso(nombre, codigo, contenido=None):
    """Crea un ejecutable falso `nombre`. semgrep/osv-scanner: imprimen `contenido` por stdout. gitleaks: copia `contenido` al informe
    que se le pide con -r (7o argumento) o no escribe nada si es None. Sale con `codigo`. Devuelve su ruta."""
    _n[0] += 1
    dat = FALSOS / f"{nombre}_{_n[0]}.dat"
    cmd = FALSOS / f"{nombre}_{_n[0]}{'.cmd' if os.name == 'nt' else ''}"
    if contenido is not None:
        dat.write_text(contenido if isinstance(contenido, str) else json.dumps(contenido), encoding="utf-8")
    if os.name != "nt":
        orden = "" if contenido is None else f'cp "{dat}" "$7"\n' if nombre == "gitleaks" else f'cat "{dat}"\n'
        return guion(cmd, f"{orden}exit {codigo}\n")
    lineas = ["@echo off"]
    if contenido is not None:
        lineas.append(f'copy /y "{dat}" %7 >nul' if nombre == "gitleaks" else f'type "{dat}"')
    lineas.append(f"exit /b {codigo}")
    cmd.write_text("\r\n".join(lineas) + "\r\n", encoding="ascii")
    return str(cmd)


def semgrep_json(*sev):
    return {"results": [{"check_id": f"regla.{i}", "path": "app.py", "start": {"line": 3 + i},
                         "extra": {"severity": s, "message": f"hallazgo {s}", "lines": "x = 1"}} for i, s in enumerate(sev)],
            "errors": []}


def osv_json(n=1):
    return {"results": [{"source": {"path": "requirements.txt"},
                         "packages": [{"package": {"name": f"paquete{i}", "version": "1.0"},
                                       "vulnerabilities": [{"id": f"GHSA-000{i}", "summary": "problema"}]} for i in range(n)]}]}


GITLEAKS_FUGA = [{"File": "config.py", "RuleID": "generic-api-key", "StartLine": 2}]

PROY = BASE / "proyecto"
PROY.mkdir()
(PROY / "app.py").write_text("x = 1\n", encoding="utf-8")


def salida(n):
    return BASE / "out" / n


def correr(nombre):
    EXE_ant = dict(EXE)
    r = SA.correr(PROY, nombre, salida(f"{nombre}_{_n[0]}"))
    EXE.update(EXE_ant)
    return r


# --- 1) herramienta ausente -> NO EJECUTADA, con la forma de instalarla, nunca OK
for n in SA.HERRAMIENTAS:
    EXE[n] = None
    r = SA.correr(PROY, n, salida(f"aus_{n}"))
    check(f"{n} ausente: NO EJECUTADA", r["resultado"] == "NO EJECUTADA", r)
    check(f"{n} ausente: el motivo trae la linea de instalacion", ("install" in r["motivo"] or "http" in r["motivo"]) and n.split("-")[0] in r["motivo"].lower(), r["motivo"])
    check(f"{n} ausente: nunca OK ni ids OK", r["resultado"] != "OK" and "OK" not in r["ids"].values() and r["resultado_n3"] == "NO EJECUTADA")
    check(f"{n} ausente: sale en no_cubierto", bool(r["no_cubierto"]), r)
with contextlib.redirect_stdout(io.StringIO()):
    cod = SA.main(["--proyecto", str(PROY), "--herramienta", "semgrep", "--salida", str(salida("main_aus"))])
check("main con semgrep ausente: codigo de salida 3", cod == 3, cod)

# --- 2) hallazgos criticos/altos -> FALLA (codigo 1) con ejecutables falsos REALES lanzados via _exe
EXE["semgrep"] = falso("semgrep", 1, semgrep_json("ERROR"))
EXE["gitleaks"] = falso("gitleaks", 1, GITLEAKS_FUGA)
EXE["osv-scanner"] = falso("osv-scanner", 1, osv_json())
for n in SA.HERRAMIENTAS:
    r = SA.correr(PROY, n, salida(f"falla_{n}"))
    check(f"{n} con hallazgo alto: FALLA", r["resultado"] == "FALLA" and r["altos"] >= 1 and r["fallos"], r)
    with contextlib.redirect_stdout(io.StringIO()):
        cod = SA.main(["--proyecto", str(PROY), "--herramienta", n, "--salida", str(salida(f"falla_main_{n}"))])
    check(f"{n} con hallazgo alto: main devuelve 1", cod == 1, cod)
r = SA.correr(PROY, "semgrep", salida("falla_sev"))
check("semgrep severity ERROR se traduce a ALTA (FALLA)", r["resultado"] == "FALLA" and "ERROR" not in r["motivo"] and r["altos"] == 1, r)
EXE["osv-scanner"] = falso("osv-scanner", 1, osv_json(2))
r = SA.correr(PROY, "osv-scanner", salida("falla_osv2"))
check("osv con 2 vulnerabilidades: FALLA con 2 altos", r["resultado"] == "FALLA" and r["altos"] == 2, r)

# --- 3) limpio -> OK (codigo 0)
EXE["semgrep"] = falso("semgrep", 0, semgrep_json())
EXE["gitleaks"] = falso("gitleaks", 0, [])
EXE["osv-scanner"] = falso("osv-scanner", 0, {"results": []})
for n in SA.HERRAMIENTAS:
    r = SA.correr(PROY, n, salida(f"ok_{n}"))
    check(f"{n} limpio: OK sin hallazgos", r["resultado"] == "OK" and r["hallazgos"] == 0 and not r["fallos"], r)
    with contextlib.redirect_stdout(io.StringIO()):
        cod = SA.main(["--proyecto", str(PROY), "--herramienta", n, "--salida", str(salida(f"ok_main_{n}"))])
    check(f"{n} limpio: main devuelve 0", cod == 0, cod)
EXE["osv-scanner"] = falso("osv-scanner", 128)
r = SA.correr(PROY, "osv-scanner", salida("osv128"))
check("osv-scanner codigo 128 (sin dependencias): OK", r["resultado"] == "OK", r)

# --- 4) solo MEDIA/BAJA -> OK pero anotados
EXE["semgrep"] = falso("semgrep", 1, semgrep_json("WARNING", "INFO"))
r = SA.correr(PROY, "semgrep", salida("media"))
check("semgrep solo WARNING/INFO: OK", r["resultado"] == "OK" and r["altos"] == 0 and not r["fallos"], r)
check("... con los 2 hallazgos anotados (hallazgos=2, motivo y .md)", r["hallazgos"] == 2 and "2 hallazgo" in r["motivo"]
      and "hallazgo WARNING" in (salida("media") / "semgrep.md").read_text(encoding="utf-8"), r)
with contextlib.redirect_stdout(io.StringIO()):
    cod = SA.main(["--proyecto", str(PROY), "--herramienta", "semgrep", "--salida", str(salida("media_main"))])
check("... y main devuelve 0", cod == 0, cod)

# --- 5) herramienta que falla -> INCOMPLETO (codigo 2), nunca OK
EXE["semgrep"] = falso("semgrep", 7, "boom")
EXE["gitleaks"] = falso("gitleaks", 9, [])
EXE["osv-scanner"] = falso("osv-scanner", 5, "{}")
for n in SA.HERRAMIENTAS:
    r = SA.correr(PROY, n, salida(f"raro_{n}"))
    check(f"{n} con codigo raro: INCOMPLETO", r["resultado"] == "INCOMPLETO" and r["resultado"] != "OK", r)
    with contextlib.redirect_stdout(io.StringIO()):
        cod = SA.main(["--proyecto", str(PROY), "--herramienta", n, "--salida", str(salida(f"raro_main_{n}"))])
    check(f"{n} con codigo raro: main devuelve 2", cod == 2, cod)
EXE["semgrep"] = falso("semgrep", 0, "esto no es json")
r = SA.correr(PROY, "semgrep", salida("nojson"))
check("semgrep con salida no JSON: INCOMPLETO", r["resultado"] == "INCOMPLETO", r)
EXE["gitleaks"] = falso("gitleaks", 0)  # sin informe
r = SA.correr(PROY, "gitleaks", salida("sininforme"))
check("gitleaks sin informe legible: INCOMPLETO (no 'limpio')", r["resultado"] == "INCOMPLETO", r)
EXE["osv-scanner"] = falso("osv-scanner", 1, {"results": []})
r = SA.correr(PROY, "osv-scanner", salida("osv_incoherente"))
check("osv devuelve 1 sin vulnerabilidades en el JSON: INCOMPLETO", r["resultado"] == "INCOMPLETO", r)

# --- 5b) 15/12 (prueba en real): Semgrep sin red sale con 2 y SIN salida -> INCOMPLETO con un motivo que lo explica
EXE["semgrep"] = falso("semgrep", 2)
r = SA.correr(PROY, "semgrep", salida("sin_red"))
check("semgrep codigo 2 sin salida (sin red): INCOMPLETO y el motivo nombra la red",
      r["resultado"] == "INCOMPLETO" and "sin red" in r["motivo"] and "p/default" in r["motivo"], r)
md = (salida("sin_red") / "semgrep.md").read_text(encoding="utf-8").rstrip()
check("el .md acaba con '## No cubierto' y el motivo", "## No cubierto" in md
      and md.splitlines()[-1].startswith("- ") and "sin red" in md.split("## No cubierto")[-1], md[-300:])

# --- 5c) 16/12: Semgrep lleva ademas las reglas propias (endurecimiento.yml); si p/default falla por red se reintenta SOLO con ellas
#     y el estado es PARCIAL (nunca OK). El falso falla (codigo 2, sin salida) si entre sus argumentos esta p/default.
def falso_semgrep_red(contenido, codigo_ok):
    _n[0] += 1
    dat = FALSOS / f"semgrep_red_{_n[0]}.dat"
    cmd = FALSOS / f"semgrep_red_{_n[0]}{'.cmd' if os.name == 'nt' else ''}"
    args_txt = FALSOS / f"args_{_n[0]}.txt"
    dat.write_text(json.dumps(contenido), encoding="utf-8")
    if os.name != "nt":
        return guion(cmd, f'echo "$*" >> "{args_txt}"\ncase "$*" in *p/default*) exit 2;; esac\ncat "{dat}"\nexit {codigo_ok}\n'), args_txt
    cmd.write_text("\r\n".join(["@echo off", f'echo %* >> "{FALSOS}\\args_{_n[0]}.txt"',
                                 'echo %* | findstr /c:"p/default" >nul && exit /b 2',
                                 f'type "{dat}"', f"exit /b {codigo_ok}"]) + "\r\n", encoding="ascii")
    return str(cmd), args_txt


check("la config local de reglas propias existe", NS.SEMGREP_PROPIAS.is_file() and NS.SEMGREP_PROPIAS.name == "endurecimiento.yml", NS.SEMGREP_PROPIAS)
NS.TMP_SEMGREP = BASE / "tmp_semgrep"  # sin espacios
cmd, args_f = falso_semgrep_red(semgrep_json("WARNING"), 1)
EXE["semgrep"] = cmd
cand, est, notas = NS._semgrep(PROY)
args = args_f.read_text(encoding="utf-8")
lineas = [l for l in args.splitlines() if l.strip()]
check("semgrep: la 1a llamada lleva p/default y la config local", "p/default" in lineas[0] and "endurecimiento.yml" in lineas[0], lineas)
check("semgrep sin red: reintenta solo con la config local (2a llamada sin p/default)",
      len(lineas) == 2 and "p/default" not in lineas[1] and "endurecimiento.yml" in lineas[1], lineas)
check("semgrep sin red: estado PARCIAL (no OK ni HALLAZGOS) y conserva los hallazgos de las reglas propias",
      est.startswith("PARCIAL") and len(cand) == 1, (est, cand))
check("semgrep PARCIAL: la nota dice que solo corrieron las reglas propias",
      any("solo corrieron las reglas propias" in n for n in notas), notas)
check("PARCIAL es un estado conocido: _peor lo pone antes que HALLAZGOS y despues de SIN REVISAR",
      NS._peor(["OK", "HALLAZGOS", "PARCIAL: x"]).startswith("PARCIAL") and NS._peor(["PARCIAL: x", "SIN REVISAR: y"]).startswith("SIN REVISAR")
      and "PARCIAL" in NS.PREFIJOS_ESTADO)
r = SA.correr(PROY, "semgrep", salida("parcial"))
check("seguridad_auto con semgrep PARCIAL y solo media: INCOMPLETO (no cuenta como limpio)", r["resultado"] == "INCOMPLETO" and "PARCIAL" in r["motivo"], r)
cmd, args_f = falso_semgrep_red(semgrep_json("ERROR"), 1)
EXE["semgrep"] = cmd
r = SA.correr(PROY, "semgrep", salida("parcial_alto"))
check("seguridad_auto con semgrep PARCIAL y un alto: FALLA", r["resultado"] == "FALLA" and r["altos"] == 1, r)
# si el reintento tambien falla, sigue siendo ERROR (no PARCIAL)
EXE["semgrep"] = falso("semgrep", 2)
cand, est, notas = NS._semgrep(PROY)
check("semgrep: si el reintento tambien falla, ERROR", est.startswith("ERROR") and not cand, est)
# con red (todo va bien): un solo lanzamiento y estado normal
EXE["semgrep"] = falso("semgrep", 0, semgrep_json())
cand, est, notas = NS._semgrep(PROY)
check("semgrep con p/default disponible: OK normal", est == "OK" and not notas, (est, notas))

# --- 6) ficheros de salida
d = salida("ok_semgrep")
j = json.loads((d / "semgrep.json").read_text(encoding="utf-8"))
check("escribe <salida>\\<herramienta>.json y .md", (d / "semgrep.json").is_file() and (d / "semgrep.md").is_file())
check("el .json trae herramienta, resultado y fecha de hoy", j["herramienta"] == "semgrep" and j["resultado"] == "OK"
      and j["fecha"] == dt.date.today().isoformat(), j)
check("el .md nombra el resultado", "**OK**" in (d / "semgrep.md").read_text(encoding="utf-8"))
EXE["semgrep"] = falso("semgrep", 0, semgrep_json())
EXE["gitleaks"] = falso("gitleaks", 1, GITLEAKS_FUGA)
EXE["osv-scanner"] = None
with contextlib.redirect_stdout(io.StringIO()):
    cod = SA.main(["--proyecto", str(PROY), "--salida", str(salida("todas"))])
check("modo 'todas': una subcarpeta con .json y .md por herramienta",
      all((salida("todas") / n / f"{n}.json").is_file() and (salida("todas") / n / f"{n}.md").is_file() for n in SA.HERRAMIENTAS))
check("modo 'todas' con OK + FALLA + NO EJECUTADA: devuelve 1 (lo peor)", cod == 1, cod)
check("herramienta desconocida: ERROR y codigo 3", SA.main(["--proyecto", str(PROY), "--herramienta", "nada"]) == 3)

# --- 7) herramientas_en_listas
LISTAS = BASE / "listas"
LISTAS.mkdir()
LISTAS_API_TXT = (
    "| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
    "| API-09 | 3 | Codigo inseguro | auto: semgrep | salida |\n"
    "| API-10 | 3 | Secretos | auto: gitleaks | salida |\n"
    "| API-11 | 3 | Dependencias | auto: osv-scanner | salida |\n"
    "| API-12 | 3 | Otra cosa | manual: mirar | captura |\n")
(LISTAS / "api_backend.md").write_text(LISTAS_API_TXT, encoding="utf-8")
(LISTAS / "seg_auto.md").write_text(LISTAS_API_TXT, encoding="utf-8")  # misma tabla, pero sin ser una lista web/api_backend (sin area propia)
(LISTAS / "movil.md").write_text(
    "| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
    "| MOV-05 | 3 | Codigo inseguro | auto: semgrep | salida |\n", encoding="utf-8")
(LISTAS / "solo_manual.md").write_text(
    "| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
    "| MAN-01 | 3 | Mirar | manual: captura | captura |\n", encoding="utf-8")
h = SA.herramientas_en_listas(["api_backend", "movil", "solo_manual", "no_existe"], LISTAS)
check("herramientas_en_listas: detecta las tres herramientas con sus ids", h == {"semgrep": ["API-09", "MOV-05"], "gitleaks": ["API-10"],
                                                                                "osv-scanner": ["API-11"]}, h)
check("herramientas_en_listas: lista sin 'auto: <herramienta>' o inexistente -> {}", SA.herramientas_en_listas(["solo_manual", "no_existe"], LISTAS) == {})
check("herramientas_en_listas: sin carpeta explicita usa NOVA_QA_LISTAS", "semgrep" in SA.herramientas_en_listas(["movil"]))

# --- 8) integracion n3
check("integracion.aplica(['movil']) con 'auto: semgrep' y sin lista web/api_backend: True", INT.aplica(["movil"]) is True)
check("integracion.aplica(['solo_manual']): False", INT.aplica(["solo_manual"]) is False)
check("integracion.aplica(['web']): True (area web de siempre)", INT.aplica(["web"]) is True)


def proyecto_int(nombre, listas):
    r = BASE / nombre
    (r / ".git").mkdir(parents=True)
    (r / "qa.json").write_text(json.dumps({"nombre": nombre, "listas": listas}), encoding="utf-8")
    return r


RI = proyecto_int("pint", ["seg_auto"])
QA_DIR = BASE / "qa_pint"
plan = INT.plan(RI, ["seg_auto"], {}, QA_DIR, QA_DIR / "n3_x")
seg = [p for p in plan if p["area"] == "seguridad"]
check("plan: las tres herramientas de seguridad con area 'seguridad' y --herramienta/--salida",
      [p["nombre"] for p in seg] == ["semgrep", "gitleaks", "osv-scanner"] and all("--herramienta" in p["args"] and "--salida" in p["args"] for p in seg), plan)
check("plan: lista sin 'auto: ' de seguridad -> sin items de seguridad", not [p for p in INT.plan(RI, ["solo_manual"], {}, QA_DIR, QA_DIR / "n3_x") if p["area"] == "seguridad"])


class LanzaRealesFalsos:
    """lanzar falso para ejecutar(): llama en proceso a seguridad_auto.main con el modulo nova_seguridad parcheado (ejecutables falsos)."""

    def __init__(self):
        self.llamadas = []

    def __call__(self, cmd, cwd, tope):
        self.llamadas.append(cmd)
        mod = INT._seguridad()
        mod._NS = NS
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = mod.main(cmd[2:])
        return cod, buf.getvalue()


EXE["semgrep"] = None  # NO EJECUTADA
EXE["gitleaks"] = falso("gitleaks", 1, GITLEAKS_FUGA)  # FALLA
EXE["osv-scanner"] = falso("osv-scanner", 0, {"results": []})  # OK
lz = LanzaRealesFalsos()
hoy = dt.date.today()
res = INT.ejecutar(RI, ["seg_auto"], {}, QA_DIR, lanzar=lz)
estados = {h["nombre"]: h["estado"] for h in res["herramientas"]}
check("ejecutar: semgrep NO EJECUTADA, gitleaks FALLA, osv-scanner OK", estados == {"semgrep": "NO EJECUTADA", "gitleaks": "FALLA", "osv-scanner": "OK"}, estados)
check("ejecutar: lanza con el Python de Nova (sys.executable), sin entorno qa-n3", all(c[0] == sys.executable for c in lz.llamadas) and len(lz.llamadas) == 3)
check("ejecutar: el entorno qa-n3 ausente no genera aviso si solo hay seguridad", res["avisos"] == [] and res["entorno"] == "AUSENTE", res["avisos"])
f = QA_DIR / f"n3_auto_{hoy.isoformat()}.json"
check("deja n3_auto_<fecha>.json con las tres herramientas", f.is_file() and len(json.loads(f.read_text(encoding="utf-8"))["herramientas"]) == 3)
sg = next(h for h in res["herramientas"] if h["nombre"] == "semgrep")
check("semgrep NO EJECUTADA con codigo 3 y ids vacios", sg["codigo"] == 3 and sg["ids"] == {}, sg)
gl = next(h for h in res["herramientas"] if h["nombre"] == "gitleaks")
check("gitleaks FALLA con codigo 1, id de la lista y fallo anotado", gl["codigo"] == 1 and gl["ids"] == {"API-10": "FALLA"} and gl["fallos"], gl)
ov = next(h for h in res["herramientas"] if h["nombre"] == "osv-scanner")
check("osv-scanner OK con id OK", ov["codigo"] == 0 and ov["ids"] == {"API-11": "OK"}, ov)
problemas, fallos = INT.juzgar(res)
check("juzgar: NO EJECUTADA -> problema (con el estado), FALLA -> fallo (id de la lista), OK no aporta nada",
      len(problemas) == 1 and "semgrep" in problemas[0] and "NO EJECUTADA" in problemas[0] and fallos == ["API-10"], (problemas, fallos))
leido, aviso = INT.leer_resultado(QA_DIR)
check("leer_resultado lee el de hoy", leido is not None and aviso == "")

# todo limpio -> sin problemas ni fallos
EXE["semgrep"] = falso("semgrep", 0, semgrep_json("WARNING"))
EXE["gitleaks"] = falso("gitleaks", 0, [])
res = INT.ejecutar(RI, ["seg_auto"], {}, QA_DIR, lanzar=LanzaRealesFalsos())
check("integracion con todo limpio (y un WARNING): las tres OK", {h["estado"] for h in res["herramientas"]} == {"OK"}, res["herramientas"])
check("juzgar con todo OK: sin problemas ni fallos", INT.juzgar(res) == ([], []))

# herramienta rota -> INCOMPLETO, nunca OK
EXE["semgrep"] = falso("semgrep", 9, "")
res = INT.ejecutar(RI, ["seg_auto"], {}, QA_DIR, lanzar=LanzaRealesFalsos())
sg = next(h for h in res["herramientas"] if h["nombre"] == "semgrep")
check("integracion: semgrep roto -> INCOMPLETO (codigo 2) y cuenta como problema", sg["estado"] == "INCOMPLETO" and sg["codigo"] == 2
      and any("semgrep" in p and "INCOMPLETO" in p for p in INT.juzgar(res)[0]), sg)

# --solo filtra
res = INT.ejecutar(RI, ["seg_auto"], {}, QA_DIR, solo=["gitleaks"], lanzar=LanzaRealesFalsos())
check("ejecutar con solo=['gitleaks']: una herramienta", [h["nombre"] for h in res["herramientas"]] == ["gitleaks"])

# --- 8b) 17/12: PHP / Laravel: composer audit --locked --no-dev (parte C del kit Laravel). Sin Composer = PARCIAL = INCOMPLETO, nunca OK.
sys.path.insert(0, str(AQUI.parent / "construccion" / "ejemplos"))
import generar_laravel as GL  # noqa: E402

LAR_LIMPIO = GL.generar_laravel_limpio(BASE / "laravel_limpio")   # trae composer.lock
LAR_MALO = GL.generar_laravel_malo(BASE / "laravel_malo")         # sin composer.lock


def correr_php(raiz, nombre="composer-audit"):
    _n[0] += 1
    return SA.correr(raiz, nombre, salida(f"php_{_n[0]}"))


EXE["composer"] = None
r = correr_php(LAR_LIMPIO)
check("composer-audit: con composer.lock y SIN Composer instalado -> INCOMPLETO (PARCIAL), nunca OK",
      r["resultado"] == "INCOMPLETO" and r["estado_escaner"].startswith("PARCIAL") and r["resultado_n3"] == "INCOMPLETO", r)
check("composer-audit sin Composer: deja el motivo en 'no_cubierto'", any("composer" in x.lower() for x in r["no_cubierto"]), r["no_cubierto"])
r = correr_php(LAR_MALO)
check("composer-audit: composer.json con paquetes y SIN composer.lock -> INCOMPLETO, nunca OK (24/12)", r["resultado"] == "INCOMPLETO" and "falta composer.lock" in r["estado_escaner"], r)
(BASE / "php_sin_paquetes").mkdir()
(BASE / "php_sin_paquetes" / "composer.json").write_text('{"require": {"php": "^8.3"}}', encoding="utf-8")
r = correr_php(BASE / "php_sin_paquetes", "composer-audit")
check("composer-audit: composer.json sin paquetes -> nada que revisar (OK)", r["resultado"] == "OK" and "sin composer.lock" in r["estado_escaner"], r)
AUDIT_VULN = {"advisories": {"laravel/framework": [{"advisoryId": "PKSA-demo", "packageName": "laravel/framework", "affectedVersions": "<12.0.1",
                                                       "title": "Vulnerabilidad de prueba", "cve": "CVE-0000-0000"}]}, "abandoned": {}}
EXE["composer"] = falso("composer", 1, AUDIT_VULN)
r = correr_php(LAR_LIMPIO)
check("composer-audit: con vulnerabilidades (codigo 1) -> FALLA con el paquete anotado", r["resultado"] == "FALLA" and r["altos"] == 1
      and "laravel/framework" in r["fallos"][0]["que"], r)
EXE["composer"] = falso("composer", 0, {"advisories": {}, "abandoned": {}})
r = correr_php(LAR_LIMPIO)
check("composer-audit: sin vulnerabilidades (codigo 0) -> OK", r["resultado"] == "OK", r)
EXE["composer"] = falso("composer", 1, {"advisories": {}})
r = correr_php(LAR_LIMPIO)
check("composer-audit: codigo 1 pero JSON sin avisos -> INCOMPLETO (incoherente), nunca OK", r["resultado"] == "INCOMPLETO", r)
EXE["composer"] = falso("composer", 9, "")
r = correr_php(LAR_LIMPIO)
check("composer-audit: Composer roto (codigo 9) -> INCOMPLETO", r["resultado"] == "INCOMPLETO", r)
EXE["composer"] = falso("composer", 0, "esto no es json")
r = correr_php(LAR_LIMPIO)
check("composer-audit: salida ilegible -> INCOMPLETO", r["resultado"] == "INCOMPLETO", r)
with contextlib.redirect_stdout(io.StringIO()):
    rc_main = SA.main(["--proyecto", str(LAR_LIMPIO), "--herramienta", "composer-audit", "--salida", str(salida("php_main"))])
check("--herramienta composer-audit se acepta y, con salida ilegible, sale con 2 (INCOMPLETO)", rc_main == 2, rc_main)
# 'todas' mete composer-audit SOLO si el proyecto trae composer.lock o composer.json
EXE["semgrep"] = falso("semgrep", 0, semgrep_json())
EXE["gitleaks"] = falso("gitleaks", 0, [])
EXE["osv-scanner"] = falso("osv-scanner", 0, {"results": []})
EXE["composer"] = falso("composer", 0, {"advisories": {}})
for nombre_proy, raiz_proy, esperado in (("limpio", LAR_LIMPIO, {"semgrep", "gitleaks", "osv-scanner", "composer-audit"}),
                                         ("malo", LAR_MALO, {"semgrep", "gitleaks", "osv-scanner", "composer-audit"})):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        SA.main(["--proyecto", str(raiz_proy), "--herramienta", "todas", "--salida", str(salida(f"todas_{nombre_proy}")), "--json"])
    nombres = {x["herramienta"] for x in json.loads(buf.getvalue())}
    check(f"'todas' sobre Laravel {nombre_proy}: herramientas lanzadas = {sorted(esperado)}", nombres == esperado, nombres)

# --- 9) caso extremo a extremo con subproceso real del lanzador por defecto (ejecutable falso real, sin red)
# (se omite: el subproceso cargaria nova_seguridad sin parchear y lanzaria los escaneres REALES instalados en este PC)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)

