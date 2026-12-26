# -*- coding: utf-8 -*-
"""15/12 (QA A5): pruebas de n3/flujos_web.py, n3/flet_web.py, flujo_web.py (--viewport / --captura-por-paso) y humo_flet --modo-web.
Unitarias (sin navegador) y reales (con el Python del entorno qa-n3; si no existe se SALTAN). Ejecutar: python test_plataformas_web.py
Variable opcional QA_FLET_PYTHON: Python con flet y flet-web para el test real de Flet web (si no, se busca en Nova\\entornos\\flet-*)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
QA = AQUI.parent
sys.path.insert(0, str(AQUI))
import comun  # noqa: E402
import comun_plat as cp  # noqa: E402

BASE = Path(tempfile.mkdtemp(prefix="nova_plat_web_"))
total = ok = saltados = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def saltado(nombre, motivo):
    global saltados
    saltados += 1
    print("SALTADO", nombre, "|", motivo)


def correr(py, script, *args, env=None, tope=600):
    e = dict(os.environ, PYTHONIOENCODING="utf-8")
    e.update(env or {})
    r = subprocess.run([py, str(script), *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=tope, env=e)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def proyecto(nombre, qa, archivos=None):
    d = BASE / nombre
    d.mkdir(parents=True, exist_ok=True)
    (d / "qa.json").write_text(json.dumps(qa), encoding="utf-8")
    for rel, txt in (archivos or {}).items():
        (d / rel).write_text(txt, encoding="utf-8")
    return d


FLUJO_WEB = {"nombre": "contacto", "rol": "anonimo", "tipo": "web", "url": "/",
             "pasos": [{"rellenar": "nombre", "valor": "Ana"}, {"clic": "Enviar"}, {"espera_texto": "Cafe Limpio"}]}
FLUJO_FLET = {"nombre": "saludar", "rol": "anonimo", "tipo": "flet", "vista": "inicio",
              "pasos": [{"rellenar": "Nombre", "valor": "Ana"}, {"clic": "Saludar"}, {"espera_texto": "Hola Ana"}]}
PY = sys.executable

# ------------------------------------------------------------------ unitarios (sin navegador)
print("== unitarios ==")
# flujos_de / config de flujos
check("flujos_de filtra por tipo", [f["nombre"] for f in cp.flujos_de({"flujos": [FLUJO_WEB, FLUJO_FLET]}, "web")] == ["contacto"])
check("flujos_de --solo", cp.flujos_de({"flujos": [FLUJO_WEB]}, "web", ["contacto"]) != [])
for malo, nombre in (({"flujos": [{"nombre": "x", "tipo": "web", "pasos": [{"nada": 1}]}]}, "paso sin accion"),
                     ({"flujos": [{"nombre": "x", "tipo": "web", "pasos": "no"}]}, "pasos no es lista")):
    try:
        cp.flujos_de(malo, "web")
        check(f"flujos_de rechaza {nombre}", False, "no lanzo")
    except ValueError:
        check(f"flujos_de rechaza {nombre}", True)
etiqueta = "Cla" + "ve"
try:
    cp.flujos_de({"flujos": [{"nombre": "x", "tipo": "web", "pasos": [{"rellenar": etiqueta, "valor": "x"}]}]}, "web")
    check("flujos_de rechaza valor en campo secreto", False, "no lanzo")
except ValueError as e:
    check("flujos_de rechaza valor en campo secreto (sin imprimir el valor)", "valor_env" in str(e))

# flet_web: leer_config
import flet_web  # noqa: E402
p0 = proyecto("flet_ok", {"flet": {"web": {"main": "src/main.py", "espera_s": 12}}}, {})
(p0 / "src").mkdir(exist_ok=True)
(p0 / "src" / "main.py").write_text("pass\n", encoding="utf-8")
CORTE = ("Exception in callback _ProactorBasePipeTransport._call_connection_lost()\nhandle: <Handle x>\nTraceback (most recent call last):\n"
         "  File \"events.py\", line 94, in _run\nConnectionResetError: [WinError 10054] Se ha forzado la interrupcion\n")
PROPIO = "Traceback (most recent call last):\n  File \"app.py\", line 3\nValueError: precio\n"
check("flet_web: el corte de conexion de Windows al cerrar no es un error de la app", not flet_web.error_en_log(CORTE * 2 + "listo\n"))
check("flet_web: un error propio se ve, solo o entre dos cortes", flet_web.error_en_log(PROPIO) and flet_web.error_en_log(CORTE + PROPIO + CORTE))
check("flet_web: un ConnectionResetError de la propia app SI cuenta",
      flet_web.error_en_log("Traceback (most recent call last):\n  File \"app.py\"\nConnectionResetError: [WinError 10054] x\n"))
m, e = flet_web.leer_config(p0, {"flet": {"web": {"main": "src/main.py", "espera_s": 12}}})
check("flet_web.leer_config: main relativo y espera_s", m == p0 / "src" / "main.py" and e == 12)
check("flet_web.leer_config: espera_s por defecto 40", flet_web.leer_config(p0, {"flet": {"web": {"main": "src/main.py"}}})[1] == 40)
for cfg, nombre in (({"flet": {}}, "sin flet.web"), ({"flet": {"web": {}}}, "sin main"), ({"flet": {"web": {"main": "../x.py"}}}, "main con .."),
                    ({"flet": {"web": {"main": "no_existe.py"}}}, "main inexistente"),
                    ({"flet": {"web": {"main": "src/main.py", "espera_s": "mucho"}}}, "espera_s no numerica")):
    try:
        flet_web.leer_config(p0, cfg)
        check(f"flet_web.leer_config rechaza {nombre}", False, "no lanzo")
    except ValueError:
        check(f"flet_web.leer_config rechaza {nombre}", True)

# CLI: codigos 3
rc, out = correr(PY, AQUI / "flet_web.py", "--proyecto", proyecto("sin_main", {"nombre": "x", "flet": {"web": {}}}), "--salida", BASE / "o1")
check("flet_web sin main -> codigo 3 y 'falta flet.web.main'", rc == 3 and "falta flet.web.main" in out, f"rc={rc} {out[:200]}")
rc, out = correr(PY, AQUI / "flet_web.py", "--proyecto", BASE / "no_hay_carpeta", "--salida", BASE / "o1")
check("flet_web proyecto inexistente -> 3", rc == 3, f"rc={rc}")
remoto = proyecto("remoto", {"nombre": "x", "web": {"url": "http://ejemplo.com"}, "flujos": [FLUJO_WEB]})
rc, out = correr(PY, AQUI / "flujos_web.py", "--proyecto", remoto, "--salida", BASE / "o2")
check("flujos_web URL remota sin permiso -> 3", rc == 3 and "no es local" in out, f"rc={rc} {out[:200]}")
rc, out = correr(PY, AQUI / "flujos_web.py", "--proyecto", proyecto("sin_qa_json_dir", {}), "--salida", BASE / "o2", "--solo", "inexistente")
check("flujos_web --solo con flujo inexistente -> 3", rc == 3, f"rc={rc} {out[:200]}")
secreto = proyecto("secreto", {"nombre": "x", "flujos": [{"nombre": "f", "tipo": "web", "pasos": [{"rellenar": etiqueta, "valor": "x"}]}]})
rc, out = correr(PY, AQUI / "flujos_web.py", "--proyecto", secreto, "--salida", BASE / "o2")
check("flujos_web valor en campo secreto -> 3", rc == 3, f"rc={rc} {out[:200]}")

# INCOMPLETO sin flujos + el .md termina en '## No cubierto'
sin = proyecto("sin_flujos", {"nombre": "x", "web": {"url": "http://127.0.0.1:9"}, "flujos": [FLUJO_FLET]})
rc, out = correr(PY, AQUI / "flujos_web.py", "--proyecto", sin, "--salida", BASE / "o3")
check("flujos_web sin flujos web -> INCOMPLETO (2) y primera linea", rc == 2 and out.splitlines()[0] == "QA-N3 FLUJOS_WEB: INCOMPLETO", f"rc={rc} {out[:120]}")
md = (BASE / "o3" / "flujos_web.md").read_text(encoding="utf-8")
js = json.loads((BASE / "o3" / "flujos_web.json").read_text(encoding="utf-8"))
check("flujos_web sin flujos: no_cubierto dice que gherkin_a_flujos los genera",
      any("sin flujos web en el qa.json (gherkin_a_flujos.py los genera desde docs/01-aceptacion.md)" == x for x in js["no_cubierto"]), js["no_cubierto"])
check("flujos_web: JSON con resultado/ids/fallos/avisos/no_cubierto/capturas",
      all(k in js for k in ("resultado", "ids", "fallos", "avisos", "no_cubierto")) and js["resultado"] == "INCOMPLETO" and js["ids"].get("WEB-12") == "INCOMPLETO")
check("flujos_web: el .md TERMINA con la seccion '## No cubierto'", md.rstrip().splitlines()[md.rstrip().splitlines().index("## No cubierto"):][0] == "## No cubierto"
      and md.rfind("\n## ") == md.rfind("\n## No cubierto"), md[-300:])
check("flujos_web: .md con 'Pasada exploratoria (opcional, Nova con su navegador aislado)'",
      "## Pasada exploratoria (opcional, Nova con su navegador aislado)" in md and md.index("## Pasada exploratoria") < md.index("## No cubierto"))
check("flujos_web: no_cubierto incluye la pasada exploratoria manual",
      "pasada exploratoria con el navegador del agente: manual, no la hace el script" in js["no_cubierto"])

# InformeExt sin nada que declarar -> '- nada'
inf = cp.InformeExt("prueba", BASE / "o4", "x")
inf.escribir("r")
check("InformeExt: sin no_cubierto termina con '- nada'", (BASE / "o4" / "prueba.md").read_text(encoding="utf-8").rstrip().endswith("## No cubierto\n\n- nada"))

# flujo_web.py: interfaz antigua intacta (sin navegador)
mal = BASE / "flujo_malo.json"
mal.write_text("{no es json", encoding="utf-8")
rc, out = correr(PY, QA / "flujo_web.py", "--flujo", mal, "--base", "http://127.0.0.1:9", "--salida", BASE / "fw_mal.json")
d = json.loads((BASE / "fw_mal.json").read_text(encoding="utf-8"))
check("flujo_web sin --viewport: flujo ilegible -> codigo 2 y salida antigua", rc == 2 and set(d) == {"ok", "no_ejecutado", "pasos", "errores", "avisos", "capturas"}, f"rc={rc} {sorted(d)}")
rc, out = correr(PY, QA / "flujo_web.py", "--flujo", mal, "--base", "http://127.0.0.1:9", "--salida", BASE / "fw_mal2.json", "--viewport", "movil", "--captura-por-paso")
check("flujo_web acepta --viewport movil y --captura-por-paso", rc == 2 and (BASE / "fw_mal2.json").is_file(), f"rc={rc} {out[:150]}")
rc, out = correr(PY, QA / "flujo_web.py", "--flujo", mal, "--base", "http://127.0.0.1:9", "--salida", BASE / "fw_mal3.json", "--viewport", "tablet")
check("flujo_web rechaza un --viewport desconocido", rc == 2 and not (BASE / "fw_mal3.json").exists(), f"rc={rc}")
src_n2 = (QA / "nivel2.py").read_text(encoding="utf-8")
check("nivel2.py no pasa --viewport ni --captura-por-paso (llamada intacta)", "--viewport" not in src_n2 and "--captura-por-paso" not in src_n2)

# humo_flet --modo-web sin entorno qa-n3
rc, out = correr(PY, QA / "humo_flet.py", "--modo-web", "--proyecto", BASE, "--salida", BASE / "o5",
                 env={"QA_N3_ENTORNO": str(BASE / "no_existe"), "QA_N3_PYTHON": ""})
check("humo_flet --modo-web sin entorno qa-n3 -> codigo 2 y mensaje claro", rc == 2 and "falta el entorno qa-n3" in out, f"rc={rc} {out[:200]}")
rc, out = correr(PY, QA / "humo_flet.py", "--proyecto", BASE, "--salida", BASE / "o5")
check("humo_flet sin --qa (modo normal) sigue dando 2", rc == 2, f"rc={rc}")

# ------------------------------------------------------------------ reales
print("== reales (Python de qa-n3) ==")
PYN3 = comun.sistema.ruta_python(comun.sistema.entornos_dir() / "qa-n3")
if os.environ.get("QA_N3_PYTHON") and Path(os.environ["QA_N3_PYTHON"]).is_file():
    PYN3 = Path(os.environ["QA_N3_PYTHON"])
if not PYN3.is_file():
    saltado("pruebas reales", f"no existe el entorno qa-n3 ({PYN3})")
else:
    limpia = AQUI / "trampa_web" / "limpia"
    web = BASE / "web_real"
    shutil.copytree(limpia, web)
    (web / "qa.json").write_text(json.dumps({"nombre": "web_real", "web": {"carpeta": "."}, "flujos": [FLUJO_WEB]}), encoding="utf-8")
    rc, out = correr(PYN3, AQUI / "flujos_web.py", "--proyecto", web, "--salida", BASE / "r1")
    check("flujos_web real sobre trampa_web/limpia -> OK (0)", rc == 0 and out.startswith("QA-N3 FLUJOS_WEB: OK"), f"rc={rc} {out[:300]}")
    caps = sorted(p.name for p in (BASE / "r1" / "capturas").glob("*.png"))
    check("flujos_web real: capturas movil y escritorio por paso", any("__movil__p" in c for c in caps) and any("__escritorio__p" in c for c in caps)
          and "contacto__movil__p04.png" in caps, caps)
    js = json.loads((BASE / "r1" / "flujos_web.json").read_text(encoding="utf-8"))
    check("flujos_web real: JSON con WEB-12 OK y capturas existentes", js["ids"].get("WEB-12") == "OK" and js["capturas"] and all(Path(c).is_file() for c in js["capturas"]), js["ids"])
    try:
        from PIL import Image
        w_m = Image.open(BASE / "r1" / "capturas" / "contacto__movil__p04.png").size[0]
        w_e = Image.open(BASE / "r1" / "capturas" / "contacto__escritorio__p04.png").size[0]
        check("flujos_web real: ancho movil 780 px (390 x escala 2) y escritorio 1440", w_m == 780 and w_e == 1440, (w_m, w_e))
    except ImportError:
        saltado("ancho de capturas", "sin pillow")
    md = (BASE / "r1" / "flujos_web.md").read_text(encoding="utf-8")
    check("flujos_web real: .md termina en '## No cubierto'", md.rfind("\n## ") == md.rfind("\n## No cubierto"))

    # un flujo que falla -> FALLA (1) y con captura del paso que falla
    (web / "qa.json").write_text(json.dumps({"nombre": "web_real", "web": {"carpeta": "."}, "flujos": [
        {"nombre": "roto", "rol": "anonimo", "tipo": "web", "url": "/", "pasos": [{"clic": "Boton que no existe"}]}]}), encoding="utf-8")
    rc, out = correr(PYN3, AQUI / "flujos_web.py", "--proyecto", web, "--salida", BASE / "r2")
    check("flujos_web real: flujo que falla -> FALLA (1)", rc == 1 and out.startswith("QA-N3 FLUJOS_WEB: FALLA"), f"rc={rc} {out[:300]}")
    check("flujos_web real: captura del paso que falla", (BASE / "r2" / "capturas" / "roto__movil__p02.png").is_file(), sorted(p.name for p in (BASE / "r2" / "capturas").glob("*")))

    # flujo_web.py sin --viewport: comportamiento antiguo (3 anchos finales, sin capturas por paso)
    (BASE / "f_ant.json").write_text(json.dumps(FLUJO_WEB), encoding="utf-8")
    from comun import ServidorEstatico
    with ServidorEstatico(limpia) as url:
        rc, out = correr(PYN3, QA / "flujo_web.py", "--flujo", BASE / "f_ant.json", "--base", url, "--salida", BASE / "f_ant_sal.json", "--capturas", BASE / "caps_ant")
    d = json.loads((BASE / "f_ant_sal.json").read_text(encoding="utf-8"))
    nombres = sorted(p.name for p in (BASE / "caps_ant").glob("*.png"))
    check("flujo_web real sin --viewport: OK y capturas antiguas contacto_390/768/1440", rc == 0 and d["ok"] and nombres == ["contacto_1440.png", "contacto_390.png", "contacto_768.png"], f"rc={rc} {nombres}")

    # Flet: sin flet en el Python del proyecto -> INCOMPLETO (2), nunca OK
    tf = BASE / "flet_sin_flet"
    shutil.copytree(AQUI / "trampa_flet_web", tf)
    (tf / "qa.json").write_text(json.dumps({"nombre": "t", "python": str(PYN3), "flet": {"web": {"main": "main.py", "espera_s": 30}}, "flujos": [FLUJO_FLET]}), encoding="utf-8")
    rc, out = correr(PYN3, AQUI / "flet_web.py", "--proyecto", tf, "--salida", BASE / "r3")
    check("flet_web con un Python sin flet -> INCOMPLETO (2) y dice que falta", rc == 2 and "QA-N3 FLET_WEB: INCOMPLETO" in out and "no tiene" in out, f"rc={rc} {out[:300]}")

    # Flet web real: hace falta un Python con flet y flet-web
    cands = []
    if os.environ.get("QA_FLET_PYTHON"):
        cands.append(Path(os.environ["QA_FLET_PYTHON"]))
    ent = PYN3.parent.parent.parent
    cands += [comun.sistema.ruta_python(d) for d in sorted(ent.glob("flet-*"))]
    pyflet = next((c for c in cands if c.is_file() and subprocess.run([str(c), "-c", "import flet, flet_web"], capture_output=True).returncode == 0), None)
    if not pyflet:
        saltado("flet_web real contra trampa_flet_web", "ningun Python con flet y flet-web (QA_FLET_PYTHON o Nova\\entornos\\flet-*); no se instala nada")
    else:
        shutil.rmtree(BASE / "flet_real", ignore_errors=True)
        shutil.copytree(AQUI / "trampa_flet_web", BASE / "flet_real")
        qa = json.loads((AQUI / "trampa_flet_web" / "qa.json").read_text(encoding="utf-8"))
        qa["python"] = str(pyflet)
        (BASE / "flet_real" / "qa.json").write_text(json.dumps(qa), encoding="utf-8")
        rc, out = correr(PYN3, AQUI / "flet_web.py", "--proyecto", BASE / "flet_real", "--salida", BASE / "r4", "--tope", 300)
        js = json.loads((BASE / "r4" / "flet_web.json").read_text(encoding="utf-8"))
        if rc == 2 and any("semantica" in x for x in js["no_cubierto"]):
            check("flet_web real: la semantica de Flutter se activa (si no, la herramienta da INCOMPLETO, nunca OK)", False,
                  "SEMANTICA NO ACTIVADA -> INCOMPLETO: " + "; ".join(js["no_cubierto"][:1]))
        else:
            check("flet_web real contra trampa_flet_web -> OK (0)", rc == 0 and out.startswith("QA-N3 FLET_WEB: OK"), f"rc={rc} {out[:400]}")
        caps = {p.name for p in (BASE / "r4" / "capturas").glob("*.png")}
        check("flet_web real: capturas de pantalla inicial y de los pasos (movil y escritorio)",
              {"inicio__movil.png", "inicio__escritorio.png", "saludar__movil__p03.png", "saludar__escritorio__p03.png"} <= caps, sorted(caps))
        check("flet_web real: FLT-15 OK y .md termina en '## No cubierto'", js["ids"].get("FLT-15") == "OK" and
              (BASE / "r4" / "flet_web.md").read_text(encoding="utf-8").rfind("\n## ") == (BASE / "r4" / "flet_web.md").read_text(encoding="utf-8").rfind("\n## No cubierto"), js["ids"])
        # el flujo que no se cumple da FALLA
        qa["flujos"][0]["pasos"][-1] = {"espera_texto": "Hola Pepe"}
        (BASE / "flet_real" / "qa.json").write_text(json.dumps(qa), encoding="utf-8")
        rc, out = correr(PYN3, AQUI / "flet_web.py", "--proyecto", BASE / "flet_real", "--salida", BASE / "r5", "--tope", 300)
        check("flet_web real: texto que no aparece -> FALLA (1)", rc == 1 and "QA-N3 FLET_WEB: FALLA" in out, f"rc={rc} {out[:300]}")
        # 23/12: aviso con el mismo nombre, tarjeta fuera de la pantalla y datos que pasaban de movil a escritorio
        shutil.copytree(AQUI / "trampa_flet_aviso", BASE / "flet_aviso")
        qa2 = json.loads((AQUI / "trampa_flet_aviso" / "qa.json").read_text(encoding="utf-8"))
        (BASE / "flet_aviso" / "qa.json").write_text(json.dumps(dict(qa2, python=str(pyflet))), encoding="utf-8")
        rc, out = correr(PYN3, AQUI / "flet_web.py", "--proyecto", BASE / "flet_aviso", "--salida", BASE / "r7", "--tope", 300)
        check("flet_web real contra trampa_flet_aviso -> OK en movil y escritorio", rc == 0 and out.startswith("QA-N3 FLET_WEB: OK"), f"rc={rc} {out[:500]}")
        # humo_flet --modo-web delega
        rc, out = correr(PY, QA / "humo_flet.py", "--modo-web", "--proyecto", BASE / "flet_real", "--salida", BASE / "r6", "--tope", 300,
                         env={"QA_N3_PYTHON": str(PYN3)})
        check("humo_flet --modo-web delega en flet_web (FALLA = 1, misma salida)", rc == 1 and "QA-N3 FLET_WEB: FALLA" in out, f"rc={rc} {out[:300]}")

print(f"\n{ok}/{total} OK, {saltados} saltado(s)")
shutil.rmtree(BASE, ignore_errors=True)
sys.exit(0 if ok == total else 1)
