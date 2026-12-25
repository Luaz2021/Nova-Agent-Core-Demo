"""19/12 (Claude): aviso de SESIONES de proyecto en nova_hook_turno (PreInvocation: `nova_sesion.py iniciar` en el primer
turno de la conversacion principal; Stop: freno unico si hubo ediciones y no se ejecuto `cerrar`). Repos git temporales.
Estado, telemetria y config aislados. Ejecutar: python test_hook_sesiones.py   (codigo 0 si todo OK)"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_ses_"))
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
sys.path.insert(0, str(AQUI))

import nova_hook_turno as ht  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
CONF: dict = {"atascos": False, "escalera": False, "intenciones": False, "traductor": False}
ht._conf_hooks = lambda: CONF
ht.avisar_voz = lambda d: None
ht.informe_orquestador = lambda d, m: None
ht.es_automatizacion = lambda d: False

total = ok = 0


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {str(extra)[:300]}")


def git(cwd, *a):
    subprocess.run(["git", *a], cwd=str(cwd), capture_output=True, text=True, check=True)


def repo(nombre, plano=True):
    r = BASE / "Mi unidad" / nombre
    r.mkdir(parents=True)
    git(r, "init", "-q", "-b", "main")
    (r / "AGENTS.md").write_text("# agentes\n", encoding="utf-8")
    if plano:
        (r / "PLANO.md").write_text("# PLANO\n```nova-zonas\ndelicada: src/auth/**\n```\n", encoding="utf-8")
        (r / "ESTADO.md").write_text("# ESTADO\n## Fases\n- [ ] F1 base\n", encoding="utf-8")
    git(r, "add", "-A")
    git(r, "-c", "user.name=T", "-c", "user.email=t@t.t", "commit", "-q", "-m", "inicio")
    return r


_n = [0]


def transcript(llamadas=(), usuario=True, modelo="gemini-4-neon-medium"):
    """JSONL con el formato real: USER_INPUT (si usuario) y un PLANNER_RESPONSE con tool_calls [(nombre, args)]."""
    _n[0] += 1
    p = BASE / f"tr{_n[0]}.jsonl"
    L = []
    if usuario:
        L.append({"type": "USER_INPUT", "step_index": 1, "content": "haz esto"})
    L.append({"type": "PLANNER_RESPONSE", "step_index": 2, "model": modelo, "content": "vale",
              "tool_calls": [{"name": n, "args": a} for n, a in llamadas]})
    p.write_text("\n".join(json.dumps(x) for x in L), encoding="utf-8")
    return str(p)


def datos(raiz, conv, tp="", inv=0, msg="vamos"):
    return {"conversationId": conv, "workspacePaths": [str(raiz)], "invocationNum": inv, "lastUserInput": msg, "transcriptPath": tp}


P = repo("Proyecto Con Espacios")
SIN = repo("Sin plano", plano=False)
SOLO_SES = repo("Solo sesiones", plano=False)
(SOLO_SES / "coordinacion" / "sesiones").mkdir(parents=True)

# ---- deteccion del proyecto
check("PLANO.md -> plano", ht.proyecto_con_sesiones(datos(P, "c"))[1] == "plano")
check("coordinacion/sesiones sin PLANO -> plano", ht.proyecto_con_sesiones(datos(SOLO_SES, "c"))[1] == "plano")
check("repo normal sin PLANO ni real -> nada", ht.proyecto_con_sesiones(datos(SIN, "c")) == (None, ""))
check("sin workspace -> nada", ht.proyecto_con_sesiones({"workspacePaths": []}) == (None, ""))
import nova_reales  # noqa: E402
ok_reg, _ = nova_reales.registrar(SIN, origen="prueba")
check("proyecto real con AGENTS.md y sin PLANO -> real_sin_plano", ht.proyecto_con_sesiones(datos(SIN, "c"))[1] == "real_sin_plano", ok_reg)

# ---- PreInvocation, primer turno
t0 = time.time()
a = ht.aviso_sesion(datos(P, "conv-a1", tp=""))
ms = round((time.time() - t0) * 1000)
check("1er turno: pieza con resumen de iniciar", "SESION DE PROYECTO" in a and "NOVA SESION" in a and "F1 base" in a, a)
check("la orden manda leer PLANO.md y ESTADO.md y avisar de DELICADA", "PLANO.md y ESTADO.md" in a and "DELICADA" in a and "al usuario" in a)
check("incluye el resumen de sesiones abiertas (mejora de iniciar)", "Sesiones abiertas" in a, a)
check(f"iniciar tarda poco ({ms} ms, limite 6000)", ms < 6000)
check("telemetria 'sesion' con ms y car", any(e.get("decision") == "sesion" and "ms" in e and e.get("car") for e in EVENTOS), EVENTOS[-3:])
check("2o mensaje de la MISMA conversacion (invocationNum 0): no repite", ht.aviso_sesion(datos(P, "conv-a1")) == "")
check("invocationNum > 0: no avisa", ht.aviso_sesion(datos(P, "conv-a2", inv=3)) == "")
check("conversacion nueva: avisa otra vez", "SESION DE PROYECTO" in ht.aviso_sesion(datos(P, "conv-a3")))
tp_sub = transcript(usuario=False)
check("subagente (transcript sin USER_INPUT): nada", ht.aviso_sesion(datos(P, "conv-a4", tp=tp_sub)) == "")
check("sin mensaje de usuario (no es chat con el usuario): nada", ht.aviso_sesion(datos(P, "conv-a5", msg="")) == "")
check("transcript con USER_INPUT (principal): avisa", "SESION DE PROYECTO" in ht.aviso_sesion(datos(P, "conv-a6", tp=transcript())))
check("proyecto sin PLANO ni real: nada", ht.aviso_sesion(datos(SOLO_SES.parent / "no_existe", "conv-a7")) == "")
r = ht.aviso_sesion(datos(SIN, "conv-a8"))
check("real sin PLANO con AGENTS.md: linea pidiendo crear PLANO/ESTADO con las plantillas (seccion 8)",
      "SIN PLANO.md/ESTADO.md" in r and "estructura-proyectos" in r and "NOVA SESION" not in r, r)
CONF["sesiones"] = False
check("'sesiones': false en la config lo apaga", ht.aviso_sesion(datos(P, "conv-a9")) == "")
CONF.pop("sesiones")

# fallos de iniciar: nunca bloquean
orig = ht._iniciar_sesion
def lento(raiz):
    raise subprocess.TimeoutExpired("x", 8)
ht._iniciar_sesion = lento
check("timeout de iniciar -> '' (no bloquea) y queda en telemetria",
      ht.aviso_sesion(datos(P, "conv-b1")) == "" and any(e.get("decision") == "sesion" and "TimeoutExpired" in str(e.get("error")) for e in EVENTOS))
ht._iniciar_sesion = lambda raiz: (1, "")
check("iniciar con codigo != 0 -> ''", ht.aviso_sesion(datos(P, "conv-b2")) == "")
ht._iniciar_sesion = orig
ht.SESION_PY = BASE / "no_existe.py"
check("nova_sesion.py inexistente -> '' sin romper", ht.aviso_sesion(datos(P, "conv-b3")) == "")
ht.SESION_PY = AQUI.parent / "antigravity" / "herramientas" / "proyectos" / "nova_sesion.py"

# recorte
largo = ("== NOVA SESION: x ==\n\n-- FASES --\n" + "\n".join(f"- [ ] fase {i} " + "x" * 60 for i in range(40))
         + "\n\n-- ULTIMAS 3 SESIONES --\n" + "s" * 900 + "\n\n-- CAMBIOS SIN REGISTRAR --\n* abc1234 2026-12-19 Companero: toca login  [DELICADA]\n    DELICADA: src/auth/login.py\n")
rc_ = ht._recortar_sesion(largo)
check("recorte <= ~1500 car y conserva CAMBIOS SIN REGISTRAR y la DELICADA", len(rc_) <= 1560 and "DELICADA: src/auth/login.py" in rc_ and "CAMBIOS SIN REGISTRAR" in rc_, len(rc_))
check("texto corto no se toca", ht._recortar_sesion("hola\nmundo") == "hola\nmundo")

# ---- pre() entero: pieza "sesion" y tiempo
EVENTOS.clear()
t0 = time.time()
sal = ht.pre(datos(P, "conv-c1", tp=transcript()))
ms_pre = round((time.time() - t0) * 1000)
txt = json.dumps(sal)
check("pre(): inyecta la pieza 'sesion'", any(e.get("decision") == "inyeccion" and "sesion" in e.get("piezas", []) for e in EVENTOS) and "SESION DE PROYECTO" in txt, EVENTOS[-3:])
check(f"pre() con proyecto tarda < 2 s ({ms_pre} ms)", ms_pre < 2000, ms_pre)
EVENTOS.clear()
sal2 = ht.pre(datos(P, "conv-c1", tp=transcript()))
check("pre(): 2o mensaje de la conversacion ya no lleva 'sesion'", "SESION DE PROYECTO" not in json.dumps(sal2))

# ---- Stop
EDIT = ("write_file", {"TargetFile": str(P / "src" / "app.py"), "CodeContent": "x=1"})
CERRAR = ("run_command", {"CommandLine": f'& $env:NOVA_PYTHON "X\\nova_sesion.py" cerrar "{P}" --agente Nova --modelo m --rol r --resumen "r"'})
def stop_d(tp, conv):
    d = datos(P, conv, tp=tp)
    d.pop("lastUserInput")  # el Stop real puede no traerlo
    return ht.revisar_sesion(d)

s = stop_d(transcript([EDIT]), "conv-s1")
check("Stop: ediciones en el proyecto sin cerrar -> continue", s.get("decision") == "continue" and "cerrar" in s.get("reason", ""), s)
check("el motivo trae el modelo real del transcript y el comando", "gemini-4-neon-medium" in s.get("reason", "") and "--tests" in s.get("reason", "") and "--rol" in s.get("reason", ""), s)
tp_s2 = transcript([EDIT])
check("Stop: 1a vez frena", stop_d(tp_s2, "conv-s2").get("decision") == "continue")
check("Stop: 2a vez en el MISMO mensaje no frena (tope 1)", stop_d(tp_s2, "conv-s2") == {})
check("Stop: con `cerrar` ejecutado -> pasa", stop_d(transcript([EDIT, CERRAR]), "conv-s3") == {})
check("Stop: sin ediciones -> pasa", stop_d(transcript([("view_file", {"AbsolutePath": str(P / "PLANO.md")})]), "conv-s4") == {})
check("Stop: edicion fuera del proyecto -> pasa", stop_d(transcript([("write_file", {"TargetFile": str(BASE / "otro" / "a.py")})]), "conv-s5") == {})
check("Stop: solo edita coordinacion/ o PLANO/ESTADO -> pasa",
      stop_d(transcript([("write_file", {"TargetFile": str(P / "coordinacion" / "sesiones" / "x.md")}),
                         ("edit_file", {"TargetFile": str(P / "ESTADO.md")})]), "conv-s6") == {})
check("Stop: subagente (sin USER_INPUT) -> pasa", stop_d(transcript([EDIT], usuario=False), "conv-s7") == {})
check("Stop: proyecto real sin PLANO -> pasa (no hay sesiones que cerrar)",
      ht.revisar_sesion({**datos(SIN, "conv-s8", tp=transcript([("write_file", {"TargetFile": str(SIN / "a.py")})]))}) == {})
CONF["sesiones"] = False
check("Stop: 'sesiones': false lo apaga", stop_d(transcript([EDIT]), "conv-s9") == {})
CONF.pop("sesiones")
# stop() entero: la pieza esta en la cadena
for _f in ("revisar_leccion", "revisar_bufer", "revisar_autonomia", "revisar_visual", "revisar_qa", "revisar_qa_n2_en_curso",
           "revisar_qa_n3", "revisar_qa_n3_cierre", "revisar_produccion", "revisar_compilado", "revisar_verificacion"):
    setattr(ht, _f, lambda d, *a: {})  # aisla la cadena: solo cuenta el freno de sesion
d_full = datos(P, "conv-s10", tp=transcript([EDIT]))
sf = ht.stop(d_full)
check("stop() entero: llega el freno de sesion", sf.get("decision") == "continue" and "SESION" in sf.get("reason", ""), sf)
check("stop() entero: segundo Stop del mismo mensaje no repite", "SESION" not in ht.stop(d_full).get("reason", ""))

print(f"\n{ok}/{total} OK")
sys.exit(0 if ok == total else 1)
