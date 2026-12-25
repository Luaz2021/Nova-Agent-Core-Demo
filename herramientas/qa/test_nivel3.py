"""14/12 (QA fase 3): pruebas de nivel3.py con listas propias en tmp. Ejecutar: python test_nivel3.py"""
import datetime as dt
import json
import os
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_n3_"))
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida")
os.environ["NOVA_QA_LISTAS"] = str(BASE / "listas")
sys.path.insert(0, str(AQUI))
import nivel3  # noqa: E402

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


(BASE / "listas").mkdir()
(BASE / "listas" / "panel_admin.md").write_text("""# Lista: panel_admin (PAN)
texto libre | con barras
| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| PAN-01 | 1 | Entrar con cada rol | auto: qa.py nivel1 | salida |
| PAN-02 | 3 | Mirar la pantalla | manual: mirar captura | captura |
| PAN-03 | 3 | Exportar informe | manual: abrir el archivo | archivo |
| xx-1 | 3 | id invalido | manual: x | salida |
| PAN-04 | 3 | prueba rara | manual: x | video |
""", encoding="utf-8")
# 15/12 (A5): app_flet ya exige herramientas n3 (Flet web); estas pruebas de estructura usan una lista sin n3
(BASE / "listas" / "datos_ia.md").write_text("""| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| FLE-01 | 3 | Abre sin errores | auto: humo | salida |
""", encoding="utf-8")


def proyecto(nombre, cfg):
    r = BASE / nombre
    (r / ".git").mkdir(parents=True)
    if cfg is not None:
        (r / "qa.json").write_text(json.dumps(cfg), encoding="utf-8")
    return r


P = proyecto("p1", {"nombre": "p1", "listas": ["panel_admin", "datos_ia"]})
SAL = Path(os.environ["NOVA_QA_SALIDA"])
SAL.mkdir(parents=True, exist_ok=True)
IDS = ["PAN-01", "PAN-02", "PAN-03", "FLE-01"]


def tabla(estados: dict) -> str:
    """estados: id -> (estado, prueba). Los ids que no esten no salen en el informe."""
    out = ["# informe", "", "| id | punto | como | prueba pedida | estado | prueba / motivo |", "|---|---|---|---|---|---|"]
    for i, (e, p) in estados.items():
        out.append(f"| {i} | x | y | z | {e} | {p} |")
    return "\n".join(out)


def informe(texto: str) -> Path:
    SAL.mkdir(parents=True, exist_ok=True)
    f = SAL / f"QA_N3_{dt.date.today().isoformat()}.md"
    f.write_text(texto, encoding="utf-8")
    return f


def borrar():
    for f in SAL.glob("QA_N3_*.md"):
        f.unlink()


def foto(nombre, antiguo=False, ext=".png") -> str:
    p = SAL / (nombre + ext)
    p.write_text("x", encoding="utf-8")
    if antiguo:
        t = time.time() - 2 * 86400
        os.utime(p, (t, t))
    return str(p)


BLOQUE = "\n### PAN-01\n```\nsalida real\n```\n### FLE-01\n```\nok 3 tests\n```\n"
bueno = {"PAN-01": ("OK", "ver abajo"), "PAN-02": ("OK", foto("c1")), "PAN-03": ("OK", foto("a1", ext=".txt")),
         "FLE-01": ("OK", "ver abajo")}

# generar
r = nivel3.generar(P)
txt = Path(r["ruta"]).read_text(encoding="utf-8")
check("generar crea el informe", r["creado"] and Path(r["ruta"]).name == f"QA_N3_{dt.date.today().isoformat()}.md", r)
check("generar: todos los ids de ambas listas en PENDIENTE", all(f"| {i} |" in txt for i in IDS) and txt.count("| PENDIENTE |") == 4, txt)
check("generar: ignora ids invalidos y pruebas raras", "xx-1" not in txt and "PAN-04" not in txt, txt)
r2 = nivel3.generar(P)
check("generar no sobrescribe y avisa", not r2["creado"] and r2["avisos"] and r2["ruta"] == r["ruta"], r2)
v = nivel3.validar(P)
check("informe recien generado: INCOMPLETO por PENDIENTE", v["veredicto"] == "INCOMPLETO" and any("PENDIENTE" in x for x in v["problemas"]), v)

# completo
informe(tabla(bueno) + BLOQUE)
v = nivel3.validar(P)
check("informe completo: OK", v["veredicto"] == "OK" and v["ok_estructura"] and not v["fallos"], v)

# id faltante
d = dict(bueno)
d.pop("PAN-03")
informe(tabla(d) + BLOQUE)
v = nivel3.validar(P)
check("id faltante: INCOMPLETO", v["veredicto"] == "INCOMPLETO" and any("PAN-03: falta" in x for x in v["problemas"]), v)

# id inventado
d = dict(bueno)
d["ZZZ-99"] = ("OK", "ver abajo")
informe(tabla(d) + BLOQUE)
v = nivel3.validar(P)
check("id inventado: aviso, no rompe", v["veredicto"] == "OK" and any("ZZZ-99" in x for x in v["avisos"]), v)

# PENDIENTE y vacio
informe(tabla({**bueno, "PAN-03": ("PENDIENTE", "")}) + BLOQUE)
check("PENDIENTE: problema", any("PAN-03" in x and "PENDIENTE" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla({**bueno, "PAN-03": ("", "")}) + BLOQUE)
check("estado vacio: problema", nivel3.validar(P)["veredicto"] == "INCOMPLETO")
informe(tabla({**bueno, "PAN-03": ("TAL VEZ", "x")}) + BLOQUE)
check("estado desconocido: problema", any("no valido" in x for x in nivel3.validar(P)["problemas"]))

# captura de ayer, inexistente, no imagen, ver abajo
informe(tabla({**bueno, "PAN-02": ("OK", foto("vieja", antiguo=True))}) + BLOQUE)
v = nivel3.validar(P)
check("captura de ayer: problema 'no es de hoy'", any("PAN-02" in x and "no es de hoy" in x for x in v["problemas"]), v)
informe(tabla({**bueno, "PAN-02": ("OK", str(SAL / "no_existe.png"))}) + BLOQUE)
check("captura inexistente: problema", any("PAN-02" in x and "no es un archivo" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla({**bueno, "PAN-02": ("OK", foto("nota", ext=".txt"))}) + BLOQUE)
check("captura que no es imagen: problema", any("PAN-02" in x and "captura" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla({**bueno, "PAN-02": ("OK", "ver abajo")}) + BLOQUE)
check("captura con 'ver abajo': problema", any("PAN-02" in x for x in nivel3.validar(P)["problemas"]))
(SAL / "rel").mkdir(exist_ok=True)
(SAL / "rel" / "c.png").write_text("x", encoding="utf-8")
informe(tabla({**bueno, "PAN-02": ("OK", "rel/c.png")}) + BLOQUE)
check("ruta relativa a la carpeta del informe: vale", nivel3.validar(P)["veredicto"] == "OK", nivel3.validar(P))
informe(tabla({**bueno, "PAN-02": ("OK", "")}) + BLOQUE)
check("OK sin prueba: problema", any("PAN-02" in x for x in nivel3.validar(P)["problemas"]))

# salida pegada
informe(tabla(bueno) + "\n### PAN-01\n```\n\n```\n### FLE-01\n```\nok\n```\n")
check("salida: bloque vacio no vale", any("PAN-01" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla(bueno) + "\n### FLE-01\n```\nok\n```\n")
check("salida: 'ver abajo' sin seccion no vale", any("PAN-01" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla({**bueno, "PAN-01": ("OK", foto("salida", ext=".txt"))}) + BLOQUE)
check("salida: archivo de hoy vale", nivel3.validar(P)["veredicto"] == "OK")
informe(tabla({**bueno, "PAN-01": ("OK", foto("salvieja", antiguo=True, ext=".txt"))}) + BLOQUE)
check("salida: archivo de ayer no vale", any("PAN-01" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla({**bueno, "PAN-03": ("OK", "ver abajo")}) + BLOQUE)
check("archivo pedido con 'ver abajo': no vale", any("PAN-03" in x for x in nivel3.validar(P)["problemas"]))

# FALLA / NO APLICA
informe(tabla({**bueno, "PAN-03": ("FALLA", "roto")}) + BLOQUE)
check("FALLA sin motivo suficiente: problema", any("PAN-03" in x and "10 caracteres" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla({**bueno, "PAN-03": ("NO APLICA", "")}) + BLOQUE)
check("NO APLICA sin motivo: problema", any("PAN-03" in x for x in nivel3.validar(P)["problemas"]))
informe(tabla({**bueno, "PAN-03": ("NO APLICA", "este proyecto no exporta informes")}) + BLOQUE)
check("NO APLICA con motivo: OK", nivel3.validar(P)["veredicto"] == "OK")
informe(tabla({**bueno, "PAN-03": ("FALLA", "el boton exportar da error 500")}) + BLOQUE)
v = nivel3.validar(P)
check("FALLA con motivo: CON_FALLOS", v["veredicto"] == "CON_FALLOS" and v["fallos"] == ["PAN-03"] and v["ok_estructura"], v)

# informe explicito y mas reciente
borrar()
v = nivel3.validar(P)
check("sin informe: INCOMPLETO", v["veredicto"] == "INCOMPLETO" and "no hay informe" in v["problemas"][0], v)
fx = BASE / "otro.md"
fx.write_text(tabla(bueno) + BLOQUE, encoding="utf-8")
check("--informe explicito", nivel3.validar(P, informe=fx)["veredicto"] == "OK")
(SAL / "QA_N3_2020-01-01.md").write_text(tabla({}), encoding="utf-8")
informe(tabla(bueno) + BLOQUE)
check("por defecto el mas reciente", nivel3.validar(P)["informe"].endswith(f"QA_N3_{dt.date.today().isoformat()}.md"))

# listas deducidas de plataformas / config
Q = proyecto("p2", {"nombre": "p2", "plataformas": ["flet", "web"]})
(BASE / "listas" / "app_flet.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n| FLE-01 | 3 | a | manual: b | salida |\n", encoding="utf-8")
(BASE / "listas" / "web.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n| WEB-01 | 3 | a | manual: b | captura |\n", encoding="utf-8")
nombres, filas, avisos = nivel3.cargar_listas(Q)
check("listas deducidas de plataformas + aviso", nombres == ["app_flet", "web"] and avisos and "conviene declararlas" in avisos[0], (nombres, avisos))
S = proyecto("p3", {"nombre": "p3", "listas": ["no_existe"]})
try:
    nivel3.generar(S)
    check("lista inexistente: error", False)
except nivel3.ErrorConfig as ex:
    check("lista inexistente: error claro", "no_existe" in str(ex), ex)
check("CLI: config invalida = 3", nivel3.main(["--proyecto", str(S)]) == 3)
check("CLI: sin qa.json = 3", nivel3.main(["--proyecto", str(proyecto("p4", None))]) == 3)
check("CLI: proyecto inexistente = 3", nivel3.main(["--proyecto", str(BASE / "nada")]) == 3)

# CLI codigos
informe(tabla(bueno) + BLOQUE)
check("CLI validar OK = 0", nivel3.main(["--proyecto", str(P), "--validar"]) == 0)
informe(tabla({**bueno, "PAN-03": ("FALLA", "el boton exportar da error 500")}) + BLOQUE)
check("CLI CON_FALLOS = 1", nivel3.main(["--proyecto", str(P), "--validar", "--json"]) == 1)
informe(tabla({**bueno, "PAN-03": ("PENDIENTE", "")}) + BLOQUE)
check("CLI INCOMPLETO = 2", nivel3.main(["--proyecto", str(P), "--validar"]) == 2)
borrar()
check("CLI generar = 0", nivel3.main(["--proyecto", str(P), "--json"]) == 0)
check("parametro listas_dir", len(nivel3.leer_lista("panel_admin", BASE / "listas")) == 3)

# 24/12: plan de pruebas del anteproyecto -> avisos, sin tocar el veredicto
borrar()
informe(tabla(bueno) + BLOQUE)
check("sin anteproyecto: ningun aviso del plan", not any("plan de pruebas" in x for x in nivel3.validar(P)["avisos"]))
(P / "docs").mkdir(exist_ok=True)
(P / "docs" / "ANTEPROYECTO.md").write_text("## 10. Plan de pruebas\n\n| Prueba | Decisión |\n|---|---|\n| Pentest | SÍ |\n| Estrés | NO |\n",
                                            encoding="utf-8")
v = nivel3.validar(P)
av = [x for x in v["avisos"] if "plan de pruebas" in x]
check("pentest decidido y sin hacer: avisa y sigue OK", v["veredicto"] == "OK" and len(av) == 1 and "Pentest (SÍ) sin hacer" in av[0], v)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
