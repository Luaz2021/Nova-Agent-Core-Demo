"""15/12 (Claude, plan de las 7 capas, F2): pruebas del RECORDATORIO DE QA NIVEL 3 AL CERRAR en proyectos M/L
(nova_hook_turno.revisar_qa_n3_cierre). Proyectos "reales" temporales (AGENTS.md con **Tipo:** cliente + .git), tamano en su qa.json,
listas e informes en carpetas temporales (NOVA_QA_LISTAS / NOVA_QA_SALIDA); estado y telemetria aislados. Sin red.
Ejecutar: python test_hook_qa_n3_cierre.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_qa3c_hook_"))
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida")
os.environ["NOVA_QA_LISTAS"] = str(BASE / "listas")
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_hook_turno as ht  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
ht.avisar_voz = lambda d: None
ht.informe_orquestador = lambda d, m: None
CONF = {"atascos": False}
ht._conf_hooks = lambda: dict(CONF)
# solo se prueba el recordatorio de nivel 3 al cerrar: el resto de la cadena se anula (incluida la puerta dura revisar_qa_n3)
for nombre in ("revisar_leccion", "revisar_bufer", "revisar_autonomia", "revisar_visual", "revisar_qa", "revisar_qa_n3",
               "revisar_compilado", "revisar_verificacion"):
    setattr(ht, nombre, (lambda *a, **k: {}))

total = ok = 0
n_conv = [0]


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


(BASE / "listas").mkdir()
(BASE / "listas" / "panel_admin.md").write_text(
    "| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n"
    "| PAN-01 | 3 | Entrar con cada rol | auto: qa.py nivel1 | salida |\n"
    "| PAN-02 | 3 | Mirar la pantalla | manual: captura | captura |\n", encoding="utf-8")
SAL = Path(os.environ["NOVA_QA_SALIDA"])
SAL.mkdir()
INFORME = SAL / f"QA_N3_{dt.date.today().isoformat()}.md"
CAP = SAL / "cap.png"
CAP.write_text("x", encoding="utf-8")


def informe(estados):
    filas = ["| id | punto | como | prueba pedida | estado | prueba / motivo |", "|---|---|---|---|---|---|"]
    filas += [f"| {i} | x | y | z | {e} | {p} |" for i, (e, p) in estados.items()]
    INFORME.write_text("\n".join(filas) + "\n\n### PAN-01\n```\nlogin ok\n```\n", encoding="utf-8")


def sin_informe():
    if INFORME.exists():
        INFORME.unlink()


def proyecto(nombre, tamano=None, real=True):
    """Proyecto con .git, qa.json (tamano y listas) y, si real, AGENTS.md con **Tipo:** cliente."""
    p = BASE / nombre
    (p / ".git").mkdir(parents=True)
    (p / "src").mkdir()
    qa = {"nombre": nombre, "listas": ["panel_admin"]}
    if tamano is not None:
        qa["tamano"] = tamano
    (p / "qa.json").write_text(json.dumps(qa), encoding="utf-8")
    if real:
        (p / "AGENTS.md").write_text("# Proyecto\n\n**Tipo:** cliente\n", encoding="utf-8")
    return p


def transcript(final, escribe=None, previo="") -> str:
    """Transcript falso: el usuario pide algo; Nova escribe `escribe` (ruta de codigo) si se da, y cierra con `final`."""
    n_conv[0] += 1
    f = BASE / f"t{n_conv[0]}.jsonl"
    filas = [{"type": "USER_INPUT", "step_index": 1, "content": "haz el cambio"}]
    if escribe is not None:
        filas.append({"type": "PLANNER_RESPONSE", "content": previo or "Voy a escribirlo.",
                      "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": str(escribe), "CodeContent": "x = 1\n"}}]})
    filas.append({"type": "PLANNER_RESPONSE", "content": final})
    f.write_text("\n".join(json.dumps(x) for x in filas), encoding="utf-8")
    return str(f)


def datos(proj, final, conv, pedido="haz el cambio", escribe=True, previo=""):
    return {"transcriptPath": transcript(final, (proj / "src" / "app.py") if escribe else None, previo),
            "conversationId": conv, "lastUserInput": pedido, "workspacePaths": [str(proj)]}


def decisiones(conv):
    return [e.get("decision") for e in EVENTOS if str(e.get("conv", "")) == conv[:8]]


PM, PL, PS = proyecto("pm", "M"), proyecto("pl", "L"), proyecto("ps", "S")
PN, PNR = proyecto("pn"), proyecto("pnoreal", "M", real=False)
CIERRE = "Hecho, el cambio funciona."

# 1) M con codigo, Nova dice "hecho" y sin informe n3: recordatorio una sola vez
sin_informe()
d = datos(PM, CIERRE, "prueba-n3c-m-0001")
s = ht.revisar_qa_n3_cierre(d)
check("M + codigo + 'hecho' + sin informe n3: continue", s.get("decision") == "continue", s)
check("el motivo trae 'NIVEL 3 AL CERRAR', el proyecto, el tamano y NO PROBADO", "NIVEL 3 AL CERRAR" in s.get("reason", "") and "pm" in s.get("reason", "")
      and "NO PROBADO" in s.get("reason", "") and "--auto" in s.get("reason", ""), s)
check("telemetria: qa3_cierre_recuerdo", "qa3_cierre_recuerdo" in decisiones("prueba-n3c-m-0001"), EVENTOS[-2:])
s2 = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-m-0001"))
check("segunda llamada con el mismo mensaje del usuario: {} (solo una vez)", s2 == {}, s2)
check("... y queda 'qa3_cierre_soltado' en la telemetria", "qa3_cierre_soltado" in decisiones("prueba-n3c-m-0001"), decisiones("prueba-n3c-m-0001"))
s3 = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-m-0001", pedido="otro mensaje distinto"))
check("otro mensaje del usuario en la misma conversacion: vuelve a recordar (una vez)", s3.get("decision") == "continue", s3)

# 2) L igual que M
s = ht.revisar_qa_n3_cierre(datos(PL, CIERRE, "prueba-n3c-l-0001"))
check("L: continue con 'NIVEL 3 AL CERRAR'", s.get("decision") == "continue" and "NIVEL 3 AL CERRAR" in s.get("reason", ""), s)

# 3) S, sin tamano, no real: {}
check("S: {}", ht.revisar_qa_n3_cierre(datos(PS, CIERRE, "prueba-n3c-s-0001")) == {})
check("sin tamano (sin decidir): {}", ht.revisar_qa_n3_cierre(datos(PN, CIERRE, "prueba-n3c-n-0001")) == {})
check("proyecto M pero no real: {}", ht.revisar_qa_n3_cierre(datos(PNR, CIERRE, "prueba-n3c-nr-001")) == {})

# 4) M pero Nova no dice cierre
for i, frase in enumerate(["Sigo trabajando en el cambio.", "Aun no esta terminado.", "Falta probarlo todavia.", "Esta hecho? Lo miro?"]):
    s = ht.revisar_qa_n3_cierre(datos(PM, frase, f"prueba-n3c-nc-{i:04d}"))
    check(f"M sin cierre ({frase}): {{}}", s == {}, s)

# 5) NO PROBADO: motivo
s = ht.revisar_qa_n3_cierre(datos(PM, "Hecho el cambio.\nNO PROBADO: no hay entorno para pasar el nivel 3.", "prueba-n3c-np-0001"))
check("M con 'NO PROBADO: motivo': {}", s == {}, s)
check("... y queda 'qa3_cierre_no_probado'", "qa3_cierre_no_probado" in decisiones("prueba-n3c-np-0001"), EVENTOS[-2:])
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-np-0002", previo="NO PROBADO: sin red para semgrep ni osv-scanner."))
check("NO PROBADO en un mensaje anterior del turno: {}", s == {}, s)

# 6) informe n3 OK de hoy: {}
informe({"PAN-01": ("OK", "ver abajo"), "PAN-02": ("OK", str(CAP))})
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-ok-0001"))
check("M con informe n3 OK de hoy: {}", s == {}, s)
informe({"PAN-01": ("PENDIENTE", ""), "PAN-02": ("OK", str(CAP))})
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-ok-0002"))
check("M con informe con PENDIENTE: continue", s.get("decision") == "continue" and "PAN-01" in s.get("reason", ""), s)
sin_informe()

# 7) interruptores
CONF["qa_n3_cierre"] = False
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-off-0001"))
check("qa_n3_cierre=false: {}", s == {}, s)
del CONF["qa_n3_cierre"]
CONF["qa_puerta_n3"] = False
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-off-0002"))
check("qa_puerta_n3=false tambien lo apaga: {}", s == {}, s)
del CONF["qa_puerta_n3"]
CONF["qa_n3_cierre"] = True
check("qa_n3_cierre=true: sigue activo", ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-off-0003")).get("decision") == "continue")
del CONF["qa_n3_cierre"]

# 8) sin codigo escrito
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-sc-0001", escribe=False))
check("M sin codigo escrito: {}", s == {}, s)
n_conv[0] += 1
f = BASE / f"t{n_conv[0]}.jsonl"
f.write_text("\n".join(json.dumps(x) for x in [
    {"type": "USER_INPUT", "step_index": 1, "content": "x"},
    {"type": "PLANNER_RESPONSE", "content": "Voy.", "tool_calls": [{"name": "write_to_file", "args": {"TargetFile": str(PM / "notas.md")}}]},
    {"type": "PLANNER_RESPONSE", "content": CIERRE}]), encoding="utf-8")
s = ht.revisar_qa_n3_cierre({"transcriptPath": str(f), "conversationId": "prueba-n3c-md-0001", "lastUserInput": "x", "workspacePaths": [str(PM)]})
check("solo se escribio un .md (no es codigo): {}", s == {}, s)

# 9) pedido 'sin probar' y transcript inexistente: no rompe
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-sp-0001", pedido="hazlo sin probar"))
check("pedido 'sin probar': {}", s == {}, s)
check("transcript inexistente: {}", ht.revisar_qa_n3_cierre({"transcriptPath": str(BASE / "no.jsonl"), "conversationId": "x"}) == {})

# 10) nivel3 no importable / config invalida: no bloquea
ant = ht._cargar_nivel3


def roto():
    raise ImportError("simulado")


ht._cargar_nivel3 = roto
s = ht.revisar_qa_n3_cierre(datos(PM, CIERRE, "prueba-n3c-rt-0001"))
check("nivel3 no importable: {} y sin romper", s == {}, s)
ht._cargar_nivel3 = ant
PCF = proyecto("pcf", "M")
(PCF / "qa.json").write_text(json.dumps({"nombre": "pcf", "tamano": "M", "listas": ["no_existe"]}), encoding="utf-8")
s = ht.revisar_qa_n3_cierre(datos(PCF, CIERRE, "prueba-n3c-cf-0001"))
check("config de listas invalida: {} y queda en telemetria", s == {} and "qa3_cierre_config_invalida" in decisiones("prueba-n3c-cf-0001"), (s, decisiones("prueba-n3c-cf-0001")))

# 11) agente externo: la cadena `stop` ni se mira
os.environ["NOVA_AGENTE_EXTERNO"] = "1"
(BASE / "antigravity-cli").mkdir()
d = datos(PM, CIERRE, "prueba-n3c-ex-0001")
tr = BASE / "antigravity-cli" / "t.jsonl"
tr.write_text(Path(d["transcriptPath"]).read_text(encoding="utf-8"), encoding="utf-8")
d["transcriptPath"] = str(tr)
s = ht.stop(d)
os.environ.pop("NOVA_AGENTE_EXTERNO")
check("agente externo: stop devuelve {}", s == {}, s)

# 12) la cadena stop completa
sin_informe()
s = ht.stop(datos(PM, CIERRE, "prueba-n3c-st-0001"))
check("cadena stop: M + codigo + 'hecho' + sin informe -> continue con NIVEL 3 AL CERRAR",
      s.get("decision") == "continue" and "NIVEL 3 AL CERRAR" in s.get("reason", ""), s)
s = ht.stop(datos(PM, CIERRE, "prueba-n3c-st-0001"))
check("cadena stop: segunda vez con el mismo mensaje -> {}", s == {}, s)
check("cadena stop: S -> {}", ht.stop(datos(PS, CIERRE, "prueba-n3c-st-0002")) == {})
informe({"PAN-01": ("OK", "ver abajo"), "PAN-02": ("OK", str(CAP))})
check("cadena stop: M con informe n3 OK -> {}", ht.stop(datos(PM, CIERRE, "prueba-n3c-st-0003")) == {})

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
