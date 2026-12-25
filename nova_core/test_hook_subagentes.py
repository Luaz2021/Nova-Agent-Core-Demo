"""19/12 (Claude): un orquestador y su tester (transcripts inventados: charlas_inventadas.py).

El tester ejecuto `& $env:NOVA_PYTHON -m pytest -q`, salio "No module named pytest", se rindio informando al padre, y el
orquestador cerro con "FALLO DE ENTORNO ... pytest no esta instalado": el Stop dejo pasar (autonomia_ok_error_ajeno) y
nadie le pidio permiso al usuario para instalar pytest. Se comprueba:
  1) nova_autonomia.decidir: con invoke_subagent en el turno, "error"/"no_puedo" ya no sale por ok_error_ajeno /
     ok_ofrece_alternativas (frena con "fallo_hijos"); si el cierre YA pide permiso al usuario, pasa.
  2) atasco dependencia_falta + Stop de un SUBAGENTE (sin USER_INPUT: su turno es toda su conversacion).
  3) stop() entero: freno de autonomia con el transcript real del padre, 1 sola vez por mensaje.
Estado, telemetria y atascos aislados en una carpeta temporal. Ejecutar: python test_hook_subagentes.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_subag_"))
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import charlas_inventadas as ci  # noqa: E402
import nova_atascos as nat  # noqa: E402
import nova_autonomia as na  # noqa: E402
import nova_hook_turno as ht  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
ht.avisar_voz = lambda d: None
ht.informe_orquestador = lambda d, m: None
ht._conf_hooks = lambda: {}
ht.revisar_compilado = lambda d: {}
ht.revisar_verificacion = lambda d: {}
nat.ESTADO = BASE / "atascos_estado.json"

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def decisiones():
    return [e.get("decision") for e in EVENTOS if e.get("decision")]


PADRE = ci.orquestador(BASE / "padre.jsonl")
HIJO = ci.tester_sin_pytest(BASE / "hijo.jsonl")

# ---------------- 1) decidir() con el transcript real del padre ----------------
info = na.analizar_turno(PADRE)
check("padre real: analizar_turno cuenta los invoke_subagent (4)", info["subagentes"] == 4 and not info["subagente"], info)
check("padre real: fallos propios = 0 (los fallos eran de los hijos)", info["fallos"] == 0, info)
t, m = na.decidir(info, "haz la prueba de escalera")
check("padre real: 'FALLO DE ENTORNO' con hijos -> frena (fallo_hijos), ya no ok_error_ajeno", t == "fallo_hijos", (t, m))

info_sin = dict(info, subagentes=0)
t, m = na.decidir(info_sin, "haz la prueba de escalera")
check("mismo cierre SIN subagentes sigue siendo ok_error_ajeno (no se toca el caso normal)",
      t == "" and m == "ok_error_ajeno", (t, m))


def con_final(final, **kw):
    i = dict(info, final=final)
    i.update(kw)
    return i


FALLO = "| TESTER | Hydrogen | corrio pytest | FALLO DE ENTORNO (`No module named pytest`) |"
t, m = na.decidir(con_final(FALLO + "\nNecesito tu permiso para instalar pytest en nova_env: ¿me das el OK?"), "haz")
check("el cierre YA pide permiso al usuario (pregunta) -> pasa (ok_pide_al_usuario)",
      t == "" and m == "ok_pide_al_usuario", (t, m))
t, m = na.decidir(con_final(FALLO + "\nNecesito tu autorizacion para instalar pytest en nova_env."), "haz")
check("el cierre dice 'necesito tu autorizacion' (sin ?) -> pasa", t == "" and m == "ok_pide_al_usuario", (t, m))
t, m = na.decidir(con_final(FALLO + "\nHace falta instalar pytest en nova_env y relanzo al TESTER."), "haz")
check("'hace falta instalar pytest' a secas (no se lo pide) -> frena", t == "fallo_hijos", (t, m))
t, m = na.decidir(con_final(FALLO + "\nPendiente: instalar pytest."), "haz")
check("'Pendiente: instalar pytest' -> frena", t == "fallo_hijos", (t, m))
t, m = na.decidir(con_final("No puedo ejecutar los tests, pero hay otras opciones: unittest en su lugar."), "haz")
check("no_puedo + alternativas CON subagentes -> frena (antes ok_ofrece_alternativas)", t == "fallo_hijos", (t, m))
t, m = na.decidir(con_final("No puedo ejecutar los tests, pero hay otras opciones: unittest en su lugar.", subagentes=0), "haz")
check("no_puedo + alternativas SIN subagentes sigue pasando (ok_ofrece_alternativas)",
      t == "" and m == "ok_ofrece_alternativas", (t, m))
t, m = na.decidir(con_final(FALLO, bloqueos=1), "haz")
check("bloqueo real (hook/regla) en el turno del padre sigue pasando", t == "" and m == "ok_bloqueo_real", (t, m))
t, m = na.decidir(con_final("Todo listo: 2 subagentes OK, 32 casos pasan."), "haz")
check("cierre sin fallo ni excusa con subagentes -> pasa", t == "", (t, m))
check("pide_al_usuario('hace falta instalar X') = False", not na.pide_al_usuario("Hace falta instalar pytest en nova_env."))
check("pide_al_usuario('¿me das permiso...?') = True", na.pide_al_usuario("¿Me das permiso para instalar pytest?"))

# ---------------- 2) subagente: su turno es toda su conversacion ----------------
check("es_subagente(hijo) = True, es_subagente(padre) = False", na.es_subagente(HIJO) and not na.es_subagente(PADRE))
check("es_subagente(archivo que no existe) = False", not na.es_subagente(str(BASE / "no_existe.jsonl")))
ih = na.analizar_turno(HIJO)
check("hijo: analizar_turno cuenta TODA su conversacion (5 llamadas, 1 bloqueo) y se marca subagente",
      ih["subagente"] and ih["llamadas"] == 5 and ih["bloqueos"] == 1, ih)
th, mh = na.decidir(ih, "")
check("hijo real: el cierre 'He informado al agente principal...' no es excusa para autonomia (se cubre con el atasco)",
      th == "", (th, mh))

# ---------------- 3) stop() del subagente: atasco dependencia_falta + Stop ----------------
conv_h = "prueba-sub-tester01-0001"
datos_h = {"transcriptPath": HIJO, "conversationId": conv_h, "lastUserInput": "", "invocationNum": 1}
linea = nat.pre_linea(datos_h, ht.apuntar)
check("hijo: pre_linea inyecta [ATASCO] de dependencia_falta con 'pytest'",
      linea.startswith("[ATASCO]") and "pytest" in linea and "permiso al usuario" in linea, linea[:200])
check("hijo: la linea manda 'BLOQUEO' al orquestador y no instalar a escondidas",
      "BLOQUEO" in linea and "NO la instales a escondidas" in linea, linea[:300])
pend = nat.estado_de(conv_h).get("pendiente") or {}
check("hijo: atasco pendiente tipo 'dependencia' (bloqueante)", pend.get("tipo") == "dependencia" and nat.es_bloqueante(pend), pend)
check("hijo: el atasco NO congela las escrituras (tipos_sin_freno_escritura)",
      nat.deny_entregable(conv_h, "write_file", {"TargetFile": str(BASE / "informe.md")}, None) == "")

EVENTOS.clear()
s = ht.stop(datos_h)
check("hijo: el Stop llega al hook y deja rastro 'stop_subagente' en telemetria", "stop_subagente" in decisiones(), decisiones())
check("hijo: cierra sin pedir permiso -> Stop fuerza 'continue' (atasco sin avisar)",
      s.get("decision") == "continue" and "ATASCO" in s.get("reason", ""), (s, decisiones()))
check("hijo: telemetria atasco_sin_avisar", "atasco_sin_avisar" in decisiones(), decisiones())
EVENTOS.clear()
s = ht.stop(datos_h)
check("hijo: segundo Stop -> deja cerrar (1 sola vez, nunca un bucle)", s == {}, (s, decisiones()))

# subagente que SI pide permiso al cerrar: pasa y limpia el atasco
hijo_ok = BASE / "hijo_pide_permiso.jsonl"
filas = [json.loads(x) for x in Path(HIJO).read_text(encoding="utf-8").splitlines() if x.strip()]
filas.append({"step_index": 99, "type": "PLANNER_RESPONSE", "content":
              "BLOQUEO: falta pytest en nova_env. ¿Me das permiso para instalarlo con pip, el usuario? Espero tu OK."})
hijo_ok.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in filas), encoding="utf-8")
conv_h2 = "prueba-sub-tester01-0002"
d2 = {"transcriptPath": str(hijo_ok), "conversationId": conv_h2, "lastUserInput": "", "invocationNum": 1}
nat.pre_linea(d2, ht.apuntar)
EVENTOS.clear()
s = ht.stop(d2)
check("hijo que cierra pidiendo permiso explicito al usuario -> pasa (atasco_avisado)",
      s == {} and "atasco_avisado" in decisiones(), (s, decisiones()))

# ---------------- 4) stop() entero del padre con el transcript real ----------------
conv_p = "prueba-sub-orquesta-0001"
datos_p = {"transcriptPath": PADRE, "conversationId": conv_p, "lastUserInput": "haz la prueba de escalera"}
EVENTOS.clear()
s = ht.stop(datos_p)
check("padre real: stop() frena (continue) con el mensaje de subagentes",
      s.get("decision") == "continue" and "subagentes" in s.get("reason", "") and "TUYOS" in s.get("reason", ""), (s, decisiones()))
check("padre real: pide pedirselo al usuario de forma explicita y esperar",
      re.search(r"p[ií]deselo a", s.get("reason", "")) and "ESPERA" in s.get("reason", ""), s.get("reason", "")[:300])
ev = [e for e in EVENTOS if e.get("decision") == "autonomia_continue"]
check("padre real: telemetria autonomia_continue tipo fallo_hijos con subagentes=4",
      ev and ev[0].get("tipo") == "fallo_hijos" and ev[0].get("subagentes") == 4, EVENTOS)
EVENTOS.clear()
s = ht.stop(datos_p)
check("padre real: segundo Stop en el mismo mensaje -> deja cerrar (tope 1)", s == {} and "autonomia_soltada" in decisiones(),
      (s, decisiones()))

# padre que, tras el freno, pide permiso: pasa
padre_ok = BASE / "padre_pide_permiso.jsonl"
filas = [json.loads(x) for x in Path(PADRE).read_text(encoding="utf-8").splitlines() if x.strip()]
filas[-1]["content"] += "\n\nNecesito tu permiso para instalar pytest en nova_env: ¿me das el OK?"
padre_ok.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in filas), encoding="utf-8")
EVENTOS.clear()
s = ht.stop({"transcriptPath": str(padre_ok), "conversationId": "prueba-sub-orquesta-0002", "lastUserInput": "haz la prueba"})
check("padre que pide permiso al usuario al cerrar -> stop() deja cerrar", s == {} and "autonomia_ok_pide_al_usuario" in decisiones(),
      (s, decisiones()))

print(f"\n{ok}/{total} OK")
shutil.rmtree(BASE, ignore_errors=True)
sys.exit(0 if ok == total else 1)
