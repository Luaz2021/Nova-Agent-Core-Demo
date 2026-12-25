"""14/12 (QA fase 3b): pruebas de la integracion n3 -> nivel3 (n3/integracion.py + nivel3 --auto/--validar).
Todo en carpetas temporales y con un lanzador falso (no arranca navegadores ni servidores). Ejecutar: python test_n3_integracion.py"""
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_n3i_"))
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida")
os.environ["NOVA_QA_LISTAS"] = str(BASE / "listas")
os.environ.pop("QA_N3_PYTHON", None)
os.environ["QA_N3_ENTORNO"] = str(BASE / "no_existe")  # por defecto: entorno ausente
sys.path.insert(0, str(AQUI))
import nivel3  # noqa: E402
import sistema  # noqa: E402

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


(BASE / "listas").mkdir()
(BASE / "listas" / "web.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
                                       "| WEB-16 | 3 | Accesibilidad | auto: a11y | salida |\n", encoding="utf-8")
(BASE / "listas" / "api_backend.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
                                               "| API-08 | 3 | Sin 500 | auto: contrato | salida |\n", encoding="utf-8")


def proyecto(nombre, cfg):
    r = BASE / nombre
    (r / ".git").mkdir(parents=True)
    (r / "qa.json").write_text(json.dumps(cfg), encoding="utf-8")
    return r


def entorno_falso():
    """Un 'entorno qa-n3' con un Python de mentira (solo se comprueba que exista y que se llame a ese)."""
    e = BASE / "entorno_qa_n3"
    p = sistema.ruta_python(e)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("", encoding="utf-8")
    return e


class Falso:
    """Lanzador falso: apunta cada llamada y devuelve el codigo pedido por herramienta."""

    def __init__(self, codigos=None, jsons=None):
        self.llamadas, self.codigos, self.jsons = [], codigos or {}, jsons or {}

    def __call__(self, cmd, cwd, tope):
        self.llamadas.append(cmd)
        nombre = Path(cmd[1]).stem
        sal = Path(cmd[cmd.index("--salida") + 1])
        sal.mkdir(parents=True, exist_ok=True)
        (sal / f"{nombre}.json").write_text(json.dumps(self.jsons.get(nombre, {"ids": {}, "fallos": []})), encoding="utf-8")
        return self.codigos.get(nombre, 0), f"QA-N3 {nombre.upper()}"


hoy = dt.date.today()
PW = proyecto("pw", {"nombre": "pw", "listas": ["web", "api_backend"], "web": {"url": "http://127.0.0.1:9", "rutas": ["/"]}})
carpeta = Path(os.environ["NOVA_QA_SALIDA"])


def informe_ok():
    """Informe QA_N3 de hoy con los dos ids en OK y su prueba pegada."""
    carpeta.mkdir(parents=True, exist_ok=True)
    f = carpeta / f"QA_N3_{hoy.isoformat()}.md"
    f.write_text("\n".join(["# informe", "", "| id | punto | como | prueba pedida | estado | prueba / motivo |",
                            "|---|---|---|---|---|---|",
                            "| WEB-16 | x | y | salida | OK | ver abajo |", "| API-08 | x | y | salida | OK | ver abajo |", "",
                            "### WEB-16", "```", "salida axe", "```", "### API-08", "```", "salida contrato", "```", ""]),
                 encoding="utf-8")
    return f


def limpiar_auto():
    for p in carpeta.glob("n3_auto_*.json"):
        p.unlink()


# 1) entorno AUSENTE: no revienta, todo NO EJECUTADA, una sola linea de aviso con el instalador y nunca OK
informe_ok()
lz = Falso()
r = nivel3.auto_n3(PW, lanzar=lz)
check("ausente: no se lanza ninguna herramienta", not lz.llamadas, lz.llamadas)
check("ausente: todas NO EJECUTADA", r["herramientas"] and all(h["estado"] == "NO EJECUTADA" for h in r["herramientas"]),
      [h["estado"] for h in r["herramientas"]])
check("ausente: 1 aviso que nombra instalar_entorno.py", len(r["avisos"]) == 1 and "instalar_entorno.py" in r["avisos"][0], r["avisos"])
check("ausente: web y backend planificadas (a11y, rendimiento, capturas, recorrido, flujos, contrato, endpoints, carga)",
      {h["nombre"] for h in r["herramientas"]} == {"a11y", "rendimiento", "capturas", "recorrido", "flujos", "contrato", "endpoints",
                                                   "carga"},
      [h["nombre"] for h in r["herramientas"]])
v = nivel3.validar(PW)
check("ausente: la puerta NO da OK (INCOMPLETO)", v["veredicto"] == "INCOMPLETO", v)
check("ausente: el problema dice NO EJECUTADA", any("NO EJECUTADA" in p for p in v["problemas"]), v["problemas"])
sec = (carpeta / f"QA_N3_{hoy.isoformat()}.md").read_text(encoding="utf-8")
check("ausente: el informe lleva la seccion n3 con NO EJECUTADA", "Herramientas n3" in sec and "NO EJECUTADA" in sec)

# 2) entorno PRESENTE: se llama a cada herramienta con el Python del entorno qa-n3 (no con el de Nova)
limpiar_auto()
env = entorno_falso()
py_env = str(sistema.ruta_python(env))
lz = Falso()
r = nivel3.auto_n3(PW, lanzar=lz, entorno=env, comprobar_entorno=False)
check("presente: se lanzaron las herramientas aplicables (7; capturas sin base queda fuera)", len(lz.llamadas) == 7,
      [Path(c[1]).name for c in lz.llamadas])
check("presente: todas con el Python de qa-n3", lz.llamadas and all(c[0] == py_env for c in lz.llamadas), [c[0] for c in lz.llamadas])
check("presente: ninguna con el Python de Nova/actual", all(c[0] != sys.executable for c in lz.llamadas))
estados = {h["nombre"]: h["estado"] for h in r["herramientas"]}
check("presente: capturas sin base aprobada = NO EJECUTADA, el resto OK",
      estados.pop("capturas") == "NO EJECUTADA" and set(estados.values()) == {"OK"}, estados)
v = nivel3.validar(PW)
check("presente: con capturas sin base sigue sin OK", v["veredicto"] == "INCOMPLETO" and any("capturas" in p for p in v["problemas"]), v)

# 3) todo OK (capturas con base) -> la puerta da OK
limpiar_auto()
base = carpeta / "capturas_aprobadas"
base.mkdir(parents=True, exist_ok=True)
(base / "manifiesto.json").write_text("{}", encoding="utf-8")
lz = Falso()
r = nivel3.auto_n3(PW, lanzar=lz, entorno=env, comprobar_entorno=False)
check("todo OK: 8 herramientas lanzadas", len(lz.llamadas) == 8, len(lz.llamadas))
v = nivel3.validar(PW)
check("todo OK: la puerta da OK", v["veredicto"] == "OK" and not v["problemas"] and not v["fallos"], v)

# 4) una herramienta n3 FALLA -> sin OK (CON_FALLOS con sus ids)
limpiar_auto()
lz = Falso(codigos={"contrato": 1}, jsons={"contrato": {"ids": {"API-08": "FALLA"}, "fallos": [{"id": "API-08", "que": "500 en POST /x"}]}})
r = nivel3.auto_n3(PW, lanzar=lz, entorno=env, comprobar_entorno=False)
v = nivel3.validar(PW)
check("falla n3: veredicto CON_FALLOS (no OK)", v["veredicto"] == "CON_FALLOS", v)
check("falla n3: el id que falla aparece", "API-08" in v["fallos"], v["fallos"])
sec = (carpeta / f"QA_N3_{hoy.isoformat()}.md").read_text(encoding="utf-8")
check("falla n3: el informe cita el fallo", "500 en POST /x" in sec)
check("falla n3: la tabla de ids del informe no se toca (sigue OK ahi)", "| API-08 | x | y | salida | OK | ver abajo |" in sec)

# 5) INCOMPLETO de una herramienta (codigo 2), timeout y codigo raro -> sin OK
for cod, nombre in ((2, "codigo 2"), (None, "timeout"), (9, "codigo raro")):
    limpiar_auto()
    lz = Falso(codigos={"carga": cod})
    r = nivel3.auto_n3(PW, lanzar=lz, entorno=env, comprobar_entorno=False)
    v = nivel3.validar(PW)
    check(f"{nombre}: no hay OK", v["veredicto"] != "OK" and any("n3 carga" in p for p in v["problemas"]), v)

# 6) A5 (15/12): app_flet -> flet_web (sin flet.web.main queda NO EJECUTADA, nunca OK); panel_admin solo -> nada
(BASE / "listas" / "app_flet.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
                                            "| FLE-01 | 3 | Abre | auto: humo | salida |\n", encoding="utf-8")
(BASE / "listas" / "panel_admin.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
                                               "| PAN-01 | 3 | Abre | auto: humo | salida |\n", encoding="utf-8")
PF = proyecto("pf", {"nombre": "pf", "listas": ["app_flet"]})
r = nivel3.auto_n3(PF, lanzar=Falso(), entorno=env)
check("flet sin flet.web.main: flet_web NO EJECUTADA con motivo",
      [(h["nombre"], h["estado"]) for h in r["herramientas"]] == [("flet_web", "NO EJECUTADA")]
      and "flet.web.main" in r["herramientas"][0]["motivo"], r)
PPA = proyecto("ppa", {"nombre": "ppa", "listas": ["panel_admin"]})

# 7) le toca n3 y no hay resultado de hoy -> BLOQUEA; resultado de otro dia -> BLOQUEA; no le toca ninguna -> no se exige
limpiar_auto()
informe_ok()
v = nivel3.validar(PW)
check("toca y falta --auto: bloquea (INCOMPLETO)", v["veredicto"] == "INCOMPLETO" and any("no se han ejecutado" in p for p in v["problemas"]), v)
(carpeta / f"n3_auto_{(hoy - dt.timedelta(days=1)).isoformat()}.json").write_text(
    json.dumps({"fecha": "ayer", "herramientas": []}), encoding="utf-8")
v = nivel3.validar(PW)
check("toca y el resultado es de otro dia: bloquea", v["veredicto"] == "INCOMPLETO" and any("otro dia" in p for p in v["problemas"]), v)
limpiar_auto()
check("aplica(): web, api_backend, app_flet, movil y escritorio si; panel_admin solo no",
      all(nivel3._integracion().aplica([x]) for x in ("web", "api_backend", "app_flet", "movil", "escritorio"))
      and not nivel3._integracion().aplica(["panel_admin"]))
cppa = nivel3._qa().carpeta_qa(PPA)
cppa.mkdir(parents=True, exist_ok=True)
f = cppa / f"QA_N3_{hoy.isoformat()}.md"
f.write_text("| id | punto | como | prueba pedida | estado | prueba / motivo |\n|---|---|---|---|---|---|\n"
             "| PAN-01 | x | y | salida | OK | ver abajo |\n\n### PAN-01\n```\nsalida humo\n```\n", encoding="utf-8")
v = nivel3.validar(PPA)
check("no toca ninguna herramienta n3: no se exige --auto", v["veredicto"] == "OK" and not v["problemas"], v)
informe_ok()

# 8) --solo y --saltar
limpiar_auto()
lz = Falso()
r = nivel3.auto_n3(PW, lanzar=lz, entorno=env, comprobar_entorno=False, solo=["a11y", "contrato"], saltar=["contrato"])
check("--solo/--saltar: a11y corre y contrato queda NO EJECUTADA", [Path(c[1]).stem for c in lz.llamadas] == ["a11y"]
      and {h["nombre"]: h["estado"] for h in r["herramientas"]} == {"a11y": "OK", "contrato": "NO EJECUTADA"}, r)

# 8b) A5 (15/12): plataformas -> ejecutor. movil: android con el Python de Nova; iOS siempre "no cubierto";
# escritorio sin exe -> NO EJECUTADA; plataforma detectada sin su lista -> aviso; el informe acaba en "No cubierto"
integ = nivel3._integracion()
(BASE / "listas" / "movil.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
                                         "| MOV-05 | 3 | Abre | auto: adb install | captura |\n", encoding="utf-8")
(BASE / "listas" / "escritorio.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
                                              "| ESC-04 | 3 | Abre | auto: pywinauto | captura |\n", encoding="utf-8")
PM = proyecto("pm", {"nombre": "pm", "listas": ["movil", "escritorio"], "movil": {"paquete": "com.ejemplo.app", "ios": True}})
(PM / "build" / "apk").mkdir(parents=True)
(PM / "build" / "apk" / "app.apk").write_bytes(b"x")
lz = Falso()
r = nivel3.auto_n3(PM, lanzar=lz, entorno=env, comprobar_entorno=False)
est = {h["nombre"]: h for h in r["herramientas"]}
check("movil: android planificada y lanzada con el Python de Nova",
      "android" in est and any(Path(c[1]).name == "android.py" and c[0] == sys.executable for c in lz.llamadas),
      [(c[0], Path(c[1]).name) for c in lz.llamadas])
check("movil con ios: ios NO EJECUTADA 'no cubierto' con la plantilla de CI",
      est.get("ios", {}).get("estado") == "NO EJECUTADA" and "no cubierto" in est["ios"]["motivo"]
      and "ios_maestro_github.yml" in est["ios"]["motivo"], est.get("ios"))
check("escritorio sin exe: NO EJECUTADA con motivo",
      est.get("escritorio", {}).get("estado") == "NO EJECUTADA" and "escritorio.exe" in est["escritorio"]["motivo"], est.get("escritorio"))
check("plataformas detectadas: android (apk) en el resultado", "android" in r.get("plataformas", []), r.get("plataformas"))
plats, av = integ.detectar_plataformas(PM, ["web"], {"plataformas": ["ios"]})
check("plataforma sin su lista: aviso que nombra la lista", any('"movil"' in a for a in av), av)
sec = integ.seccion_informe(r)
check("seccion n3: acaba con '#### No cubierto' y nombra ios", "#### No cubierto" in sec
      and sec.rstrip().split("#### No cubierto")[-1].count("ios") >= 1, sec)
check("seccion n3: sin cabeceras '### ' (son de ids)", "\n### " not in sec, sec)
lz = Falso(codigos={"android": 2})
r = nivel3.auto_n3(PM, lanzar=lz, entorno=env, comprobar_entorno=False, solo=["android"])
check("android sin dispositivo (codigo 2): INCOMPLETO y la puerta no da OK",
      r["herramientas"][0]["estado"] == "INCOMPLETO" and nivel3.validar(PM)["veredicto"] != "OK", r)

# 9) CLI real con entorno ausente: codigo 2 y una linea clara
rc = nivel3.main(["--proyecto", str(PW), "--auto", "--json"])
check("CLI --auto con entorno ausente: codigo 2", rc == 2, rc)

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
