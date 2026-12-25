"""14/12 (Claude, QA fase 3): pruebas de la PUERTA DE QA NIVEL 3 del hook de Stop (nova_hook_turno.revisar_qa_n3).
Listas e informes en carpetas temporales (NOVA_QA_LISTAS / NOVA_QA_SALIDA); estado y telemetria aislados. Sin red.
Ejecutar: python test_hook_qa_n3.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import datetime as dt
import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_qa3_hook_"))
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
# solo se prueba la puerta de nivel 3: el resto de la cadena se anula
for nombre in ("revisar_leccion", "revisar_bufer", "revisar_autonomia", "revisar_visual", "revisar_qa",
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
P = BASE / "proyecto"
(P / ".git").mkdir(parents=True)
(P / "qa.json").write_text(json.dumps({"nombre": "proyecto", "listas": ["panel_admin"]}), encoding="utf-8")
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


def transcript(final) -> str:
    n_conv[0] += 1
    f = BASE / f"t{n_conv[0]}.jsonl"
    filas = [{"type": "USER_INPUT", "step_index": 1, "content": "termina"},
             {"type": "PLANNER_RESPONSE", "content": "Voy a validar."},
             {"type": "PLANNER_RESPONSE", "content": final}]
    f.write_text("\n".join(json.dumps(x) for x in filas), encoding="utf-8")
    return str(f)


def stop(final, conv, ws=None, pedido="termina"):
    return ht.stop({"transcriptPath": transcript(final), "conversationId": conv, "lastUserInput": pedido,
                    "workspacePaths": [str(P)] if ws is None else ws})


def decisiones(conv):
    return [e.get("decision") for e in EVENTOS if str(e.get("conv", "")) == conv[:8]]


COMPLETO = {"PAN-01": ("OK", "ver abajo"), "PAN-02": ("OK", str(CAP))}

# 1) frase afirmativa + informe incompleto -> bloquea
sin_informe()
conv = "prueba-n3-aaaa-1"
s = stop("Todo listo. QA final OK, entrega hecha.", conv)
check("sin informe + 'QA final OK': continue", s.get("decision") == "continue" and "[HOOK NOVA · QA NIVEL 3]" in s.get("reason", ""), s)
check("el motivo trae el comando validar con la raiz", "nivel3.py" in s.get("reason", "") and "--validar" in s.get("reason", "") and P.name in s.get("reason", ""), s)
informe({"PAN-01": ("PENDIENTE", ""), "PAN-02": ("OK", str(CAP))})
s = stop("QA final superado.", "prueba-n3-aaaa-1b")
check("informe con PENDIENTE: continue y lo nombra", s.get("decision") == "continue" and "PAN-01" in s.get("reason", ""), s)
informe({"PAN-01": ("OK", "ver abajo"), "PAN-02": ("FALLA", "el boton sale cortado en movil")})
s = stop("Nivel 3 OK", "prueba-n3-aaaa-1c")
check("informe con FALLA: continue (CON_FALLOS)", s.get("decision") == "continue" and "CON_FALLOS" in s.get("reason", ""), s)

# 2) informe completo -> pasa
informe(COMPLETO)
conv = "completo-prueba"
s = stop("Hecho. QA final OK.", conv)
check("informe completo: pasa", s == {} and "qa3_ok" in decisiones(conv), (s, decisiones(conv)))

# 3) variantes que SI disparan
sin_informe()
for i, frase in enumerate(["QA final aprobado", "El QA final esta completado.", "QA final: OK", "**QA final pasado**",
                           "Nivel 3 OK", "QA nivel 3: superado", "He superado el QA final"]):
    check(f"dispara con: {frase}", stop(frase, f"prueba-n3-v{i}-xxxx").get("decision") == "continue")

# 4) frases parecidas que NO disparan
for i, frase in enumerate(["El QA final esta pendiente.", "Antes del QA final OK hay que probar la captura.",
                           "QA final OK: NO PROBADO: sin entorno", "Cuando pase el QA final OK te aviso.",
                           "Todavia no esta el QA final superado.", "Quedan 2 puntos; el QA nivel 3 no esta completado.",
                           "Voy a empezar el QA final.", "Cambio hecho y QA nivel 1 OK.", "El nivel 2 OK, nada mas.",
                           "No he pasado el QA final.", "Falta el QA final aprobado."]):
    s = stop(frase, f"prueba-n3-n{i}-xxxx")
    check(f"no dispara con: {frase}", s == {}, s)
s = stop("Si ya hubiese terminado, diria QA final OK. Que te parece?", "prueba-n3-q-xxxx")
check("pregunta: no dispara", s == {}, s)

# 5) solo cuenta el ULTIMO mensaje; proyecto sin qa.json o sin proyecto: pasa
n_conv[0] += 1
f = BASE / f"tm{n_conv[0]}.jsonl"
f.write_text("\n".join(json.dumps(x) for x in [
    {"type": "USER_INPUT", "step_index": 1, "content": "x"},
    {"type": "PLANNER_RESPONSE", "content": "QA final OK"},
    {"type": "PLANNER_RESPONSE", "content": "Sigo trabajando en el cambio."}]), encoding="utf-8")
s = ht.stop({"transcriptPath": str(f), "conversationId": "prueba-n3-ult-xxxx", "lastUserInput": "x", "workspacePaths": [str(P)]})
check("la frase no esta en el ultimo mensaje: pasa", s == {}, s)
OTRO = BASE / "sinqa"
(OTRO / ".git").mkdir(parents=True)
s = stop("QA final OK", "prueba-n3-nq-xxxx", ws=[str(OTRO)])
check("proyecto sin qa.json: pasa", s == {}, s)
s = stop("QA final OK", "prueba-n3-ws-xxxx", ws=[])
check("sin proyecto localizable: pasa", s == {}, s)
s = ht.stop({"transcriptPath": transcript("QA final OK"), "conversationId": "prueba-n3-cwd-xx", "lastUserInput": "t", "cwd": str(P)})
check("proyecto por cwd: bloquea", s.get("decision") == "continue", s)

# 6) limite de intentos: 3 bloqueos y luego se suelta
sin_informe()
conv = "limite01-prueba"
r = [stop("QA final OK", conv) for _ in range(5)]
check("3 intentos bloquean", all(x.get("decision") == "continue" for x in r[:3]), r)
check("4o y 5o: se suelta", r[3] == {} and r[4] == {}, r[3:])
check("telemetria: qa3_continue x3 y qa3_puerta_soltada", decisiones(conv).count("qa3_continue") == 3 and "qa3_puerta_soltada" in decisiones(conv), decisiones(conv))
s = stop("QA final OK", conv, pedido="otro mensaje")
check("otro mensaje del usuario: vuelve a bloquear", s.get("decision") == "continue", s)

# 7) interruptor
CONF["qa_puerta_n3"] = False
s = stop("QA final OK", "prueba-n3-int-xxxx")
check("qa_puerta_n3=false: pasa", s == {}, s)
del CONF["qa_puerta_n3"]

# 8) nivel3 no importable -> no bloquea y queda en telemetria
ant = ht._cargar_nivel3


def roto():
    raise ImportError("simulado")


ht._cargar_nivel3 = roto
s = stop("QA final OK", "importa1-prueba")
check("nivel3 no importable: pasa", s == {}, s)
check("... y queda registrado", "qa3_sin_modulo" in decisiones("importa1-prueba"), EVENTOS[-2:])
ht._cargar_nivel3 = ant

# 9) lista inexistente (config invalida): no bloquea
(P / "qa.json").write_text(json.dumps({"nombre": "proyecto", "listas": ["no_existe"]}), encoding="utf-8")
s = stop("QA final OK", "config01-prueba")
check("config invalida: pasa y registra", s == {} and "qa3_config_invalida" in decisiones("config01-prueba"), (s, decisiones("config01-prueba")))
(P / "qa.json").write_text(json.dumps({"nombre": "proyecto", "listas": ["panel_admin"]}), encoding="utf-8")

# 10) problemas largos: maximo 8 resumidos
(BASE / "listas" / "grande.md").write_text("| id | nivel | punto | como | prueba |\n|---|---|---|---|---|\n" +
    "\n".join(f"| GRA-{i:02d} | 3 | p | manual: x | salida |" for i in range(1, 13)) + "\n", encoding="utf-8")
(P / "qa.json").write_text(json.dumps({"nombre": "proyecto", "listas": ["grande"]}), encoding="utf-8")
sin_informe()
n3 = ht._cargar_nivel3()
n3.generar(str(P))
s = stop("QA final OK", "prueba-n3-big-xxxx")
check("mas de 8 problemas: se resumen con '... y N mas'", s.get("decision") == "continue" and "y 4 mas" in s.get("reason", "") and "GRA-09" not in s.get("reason", ""), s)

# 11) agente externo: pasa
os.environ["NOVA_AGENTE_EXTERNO"] = "1"
(BASE / "antigravity-cli").mkdir()
tr = BASE / "antigravity-cli" / "t.jsonl"
tr.write_text(Path(transcript("QA final OK")).read_text(encoding="utf-8"), encoding="utf-8")
s = ht.stop({"transcriptPath": str(tr), "conversationId": "prueba-n3-ext-xxxx", "lastUserInput": "x", "workspacePaths": [str(P)]})
os.environ.pop("NOVA_AGENTE_EXTERNO")
check("agente externo: pasa", s == {}, s)

# 12) transcript inexistente: no rompe
check("transcript inexistente: {}", ht.revisar_qa_n3({"transcriptPath": str(BASE / "no.jsonl"), "conversationId": "x"}) == {})

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
