"""14/12 (Claude, QA fase 1): pruebas de la PUERTA DE QA del hook de Stop (nova_hook_turno.revisar_qa, dentro de stop()).

Transcript falso del turno con escritura de .py en repos git temporales; el proyecto real se marca con NOVA_REALES_PATH
(json temporal) y el sello/informes van a NOVA_QA_SALIDA temporal. Estado y telemetria del hook aislados en una carpeta
temporal: no toca .nova_turno_estado.json ni la telemetria reales. Ejecutar: python test_hook_qa_puerta.py"""
import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
BASE = Path(tempfile.mkdtemp(prefix="nova_qa_hook_"))
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ["NOVA_QA_SALIDA"] = str(BASE / "salida_qa")
os.environ.pop("NOVA_AGENTE_EXTERNO", None)
sys.path.insert(0, str(AQUI))

import nova_hook_turno as ht  # noqa: E402
import nova_reales  # noqa: E402

EVENTOS: list[dict] = []
ht.apuntar = EVENTOS.append
ht.ESTADO = BASE / "turno_estado.json"
ht.REGISTRO = BASE / "telemetria.jsonl"
ht.avisar_voz = lambda d: None
ht.informe_orquestador = lambda d, m: None
CONF = {"atascos": False}
ht._conf_hooks = lambda: dict(CONF)
# lo que va DESPUES de la puerta en la cadena (compilado, verificacion) se anula: aqui solo se prueba la puerta
# (el orden queda probado porque sin sello el mensaje que sale es el de QA y no el de VERIFICACION)
ht.revisar_compilado = lambda d: {}
ht.revisar_verificacion = lambda d: {}

total = ok = 0
n_conv = [0]


def check(nombre, cond, extra=""):
    global total, ok
    total += 1
    ok += bool(cond)
    print(("OK  " if cond else "MAL "), nombre, "" if cond else f"| {extra}")


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t.t", *a], check=True, capture_output=True)


def repo(nombre, real=True) -> Path:
    r = BASE / nombre
    r.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    (r / "app.py").write_text("x = 1\n", encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "init")
    if real:
        nova_reales.registrar(str(r), nombre=nombre, tipo="cliente")
    return r


def transcript(archivos, final="Hecho, esta listo.", herramienta="write_to_file") -> str:
    n_conv[0] += 1
    f = BASE / f"t{n_conv[0]}.jsonl"
    filas = [{"type": "USER_INPUT", "step_index": 1, "content": "haz el cambio"}]
    filas.append({"type": "PLANNER_RESPONSE", "content": "", "tool_calls": [
        {"name": herramienta, "args": {"TargetFile": str(a), "CodeContent": "y = 2\n"}} for a in archivos]})
    filas.append({"type": "PLANNER_RESPONSE", "content": final})
    f.write_text("\n".join(json.dumps(x) for x in filas), encoding="utf-8")
    return str(f)


def stop(tr, conv, pedido="haz el cambio"):
    return ht.stop({"transcriptPath": tr, "conversationId": conv, "lastUserInput": pedido})


def sello(raiz: Path, resultado, archivos=("app.py",), ts=None, resumen=()):
    ts = ts or time.time() + 2
    carpeta = Path(os.environ["NOVA_QA_SALIDA"])
    carpeta.mkdir(parents=True, exist_ok=True)
    hashes = {a: hashlib.sha1((raiz / a).read_bytes()).hexdigest() for a in archivos}
    (carpeta / ".qa_sello.json").write_text(json.dumps(
        {"proyecto": str(raiz), "hora": "x", "ts": ts, "resultado": resultado, "archivos": hashes,
         "resumen": list(resumen), "informe": "x"}), encoding="utf-8")


def sin_sello():
    p = Path(os.environ["NOVA_QA_SALIDA"]) / ".qa_sello.json"
    if p.exists():
        p.unlink()


def decisiones(conv):
    return [e.get("decision") for e in EVENTOS if str(e.get("conv", "")) == conv[:8]]


R = repo("real1")
NOREAL = repo("noreal", real=False)
A = R / "app.py"

# 1) sin sello: continue vez 1, 2, vez 3 (NO PROBADO) y luego se suelta
sin_sello()
tr = transcript([A])
conv = "prueba-qa-aaaa-1"
s1 = stop(tr, conv)
check("sin sello: vez 1 continue con [HOOK NOVA · QA]", s1.get("decision") == "continue" and "[HOOK NOVA · QA]" in s1.get("reason", ""), s1)
check("vez 1: trae el comando exacto con la raiz", "qa.py nivel1 --proyecto" in s1.get("reason", "") and str(R) in s1.get("reason", ""), s1)
check("vez 1: pide QA NIVEL 1: OK", "QA NIVEL 1: OK" in s1.get("reason", ""), s1)
s2 = stop(tr, conv)
check("vez 2: continue", s2.get("decision") == "continue" and "NO PROBADO" not in s2.get("reason", ""), s2)
s3 = stop(tr, conv)
check("vez 3: continue pidiendo NO PROBADO: motivo", s3.get("decision") == "continue" and "NO PROBADO:" in s3.get("reason", ""), s3)
s4 = stop(tr, conv)
check("vez 4: se suelta ({}), nunca un bucle", s4 == {}, s4)
check("telemetria: qa_continue x3 y qa_puerta_soltada", decisiones(conv).count("qa_continue") == 3 and "qa_puerta_soltada" in decisiones(conv), decisiones(conv))
tr_b = stop(tr, conv)
check("sigue suelto en llamadas posteriores del mismo mensaje", tr_b == {}, tr_b)
s5 = stop(tr, conv, pedido="otro mensaje distinto")
check("otro mensaje del usuario: vuelve a empezar (vez 1)", s5.get("decision") == "continue", s5)

# 2) sello OK -> pasa
sello(R, "OK")
conv = "prueba-qa-aaaa-2"
s = stop(transcript([A]), conv)
check("sello OK: pasa", s == {} and "qa_sello_ok" in decisiones(conv), (s, decisiones(conv)))

# 3) sello caducado (archivo cambiado despues) -> continue
t = time.time() + 30
sello(R, "OK", ts=time.time() - 60)
A.write_text("x = 99\n", encoding="utf-8")
os.utime(A, (t, t))
conv = "prueba-qa-aaaa-3"
s = stop(transcript([A]), conv)
check("sello caducado (archivo modificado despues): continue", s.get("decision") == "continue", s)
check("el motivo dice que cambio despues", "app.py cambio despues" in s.get("reason", ""), s)

# 4) sello FALLA -> continue con el resumen
A.write_text("x = 1\n", encoding="utf-8")
os.utime(A, (time.time() - 100, time.time() - 100))
sello(R, "FALLA", resumen=["[lint] app.py:1 [F821] nombre sin definir", "[tests] fallan test_app"])
conv = "prueba-qa-aaaa-4"
s = stop(transcript([A]), conv)
check("sello FALLA: continue con el resumen", s.get("decision") == "continue" and "F821" in s.get("reason", "") and "FALLA" in s.get("reason", ""), s)

# 5) INCOMPLETO: tambien frena y manda a completar qa.json
sello(R, "INCOMPLETO", resumen=["falta qa.json"])
s = stop(transcript([A]), "prueba-qa-aaaa-5")
check("sello INCOMPLETO: continue y menciona qa.json", s.get("decision") == "continue" and "qa.json" in s.get("reason", ""), s)

# 6) NO PROBADO: motivo -> pasa (y uno demasiado corto no)
sin_sello()
conv = "prueba-qa-aaaa-6"
s = stop(transcript([A], final="Cambio hecho. NO PROBADO: no hay entorno con flet instalado en este equipo"), conv)
check("NO PROBADO: <motivo largo> -> pasa", s == {} and "qa_no_probado" in decisiones(conv), (s, decisiones(conv)))
s = stop(transcript([A], final="Listo. NO PROBADO: no"), "prueba-qa-aaaa-6b")
check("NO PROBADO con motivo < 10 caracteres -> sigue frenando", s.get("decision") == "continue", s)
s = stop(transcript([A], final="Listo. NO PROBADO sin dos puntos y sin motivo"), "prueba-qa-aaaa-6c")
check("'NO PROBADO' sin ':' no vale", s.get("decision") == "continue", s)
s = stop(transcript([A], final="Hecho. NO PROBADO visual: este equipo no tiene navegador para el panel de admin"), "prueba-qa-aaaa-6d")
check("'NO PROBADO visual: <motivo>' (texto de la regla nova-026) -> pasa", s == {}, s)

# 7) proyecto no real -> pasa
sin_sello()
conv = "prueba-qa-aaaa-7"
s = stop(transcript([NOREAL / "app.py"]), conv)
check("proyecto no real: pasa", s == {}, s)

# 8) interruptor apagado -> pasa
CONF["qa_puerta"] = False
s = stop(transcript([A]), "prueba-qa-aaaa-8")
check("qa_puerta=false: pasa", s == {}, s)
del CONF["qa_puerta"]

# 9) sin archivos de codigo (solo .md) -> pasa; herramienta que no escribe -> pasa
(R / "notas.md").write_text("x\n", encoding="utf-8")
s = stop(transcript([R / "notas.md"]), "prueba-qa-aaaa-9")
check("solo un .md: pasa", s == {}, s)
s = stop(transcript([A], herramienta="view_file"), "prueba-qa-aaaa-9b")
check("herramienta de solo lectura: pasa", s == {}, s)

# 10) agente externo -> pasa (stop ya lo corta al inicio)
os.environ["NOVA_AGENTE_EXTERNO"] = "1"
(BASE / "antigravity-cli").mkdir()
tr_ext = str(BASE / "antigravity-cli" / "t.jsonl")
Path(tr_ext).write_text(Path(transcript([A])).read_text(encoding="utf-8"), encoding="utf-8")
s = stop(tr_ext, "prueba-qa-aaaa-10")
os.environ.pop("NOVA_AGENTE_EXTERNO")
check("agente externo: pasa", s == {}, s)

# 11) 'no lo pruebes' en el pedido del usuario -> pasa
s = stop(transcript([A]), "prueba-qa-aaaa-11", pedido="hazlo pero sin probar")
check("el usuario dice 'sin probar': pasa", s == {}, s)

# 12) sin transcript legible o ruido: no rompe
s = ht.revisar_qa({"transcriptPath": str(BASE / "no_existe.jsonl"), "conversationId": "prueba-qa-aaaa-12", "lastUserInput": "x"})
check("transcript inexistente: {} sin romper", s == {}, s)
check("el error queda apuntado en telemetria", any(e.get("error_qa") for e in EVENTOS), EVENTOS[-3:])

# 13) varios archivos, uno cubierto y otro no -> frena
sello(R, "OK")
B = R / "nuevo.py"
B.write_text("z = 1\n", encoding="utf-8")
t = time.time() + 30
os.utime(B, (t, t))
s = stop(transcript([A, B]), "prueba-qa-aaaa-13")
check("un archivo cubierto y otro no: frena", s.get("decision") == "continue" and "nuevo.py cambio despues" in s.get("reason", ""), s)

# 14) 14/12 "QA ligero": la puerta solo actua cuando Nova dice que ha terminado
sin_sello()
conv = "prueba-qa-aaaa-14a"
s = stop(transcript([A], final="Sigo con la vista de pagos."), conv)
check("sin frase de cierre: no hay puerta aunque haya codigo sin sello", s == {} and "qa_sin_cierre" in decisiones(conv), (s, decisiones(conv)))
s = stop(transcript([A], final="Hecho"), "prueba-qa-aaaa-14b")
check("con 'Hecho': puerta", s.get("decision") == "continue", s)
s = stop(transcript([A], final="He cambiado la vista. ¿Lo doy por hecho?"), "prueba-qa-aaaa-14c")
check("pregunta '¿Lo doy por hecho?': sin puerta", s == {}, s)
s = stop(transcript([A], final="Aún no está terminado, me falta la ruta."), "prueba-qa-aaaa-14d")
check("'aún no está terminado': sin puerta", s == {}, s)
s = stop(transcript([A], final="Todo OK, queda funcionando."), "prueba-qa-aaaa-14e")
check("'Todo OK, queda funcionando': puerta", s.get("decision") == "continue", s)
check("_dice_cierre: casos sueltos", ht._dice_cierre("Esta VERIFICADO.") and ht._dice_cierre("Ya está.") and ht._dice_cierre("Quedan listos")
      and not ht._dice_cierre("Cuando esté listo te aviso.") and not ht._dice_cierre("Antes de dar por terminado, pruebo.")
      and not ht._dice_cierre("Listo para probar? NO PROBADO: sin entorno") and not ht._dice_cierre("Voy a editar el archivo."))


def transcript_dos_turnos(archivos_turno1, final2) -> str:
    """Turno 1: escribe codigo y cierra sin QA. Turno 2 (otro mensaje del usuario): solo cierra."""
    n_conv[0] += 1
    f = BASE / f"t{n_conv[0]}.jsonl"
    filas = [{"type": "USER_INPUT", "step_index": 1, "content": "haz el cambio"},
             {"type": "PLANNER_RESPONSE", "content": "", "tool_calls": [
                 {"name": "write_to_file", "args": {"TargetFile": str(a), "CodeContent": "y = 2\n"}} for a in archivos_turno1]},
             {"type": "PLANNER_RESPONSE", "content": "Sigo con ello."},
             {"type": "USER_INPUT", "step_index": 5, "content": "sigue"},
             {"type": "PLANNER_RESPONSE", "content": final2}]
    f.write_text("\n".join(json.dumps(x) for x in filas), encoding="utf-8")
    return str(f)


# 15) codigo escrito en un turno ANTERIOR + cierre en el turno actual -> puerta
sin_sello()
s = stop(transcript_dos_turnos([A], "Terminado, todo listo."), "prueba-qa-aaaa-15a", pedido="sigue")
check("codigo de un turno anterior + cierre ahora: puerta", s.get("decision") == "continue" and "app.py" in s.get("reason", ""), s)
s = stop(transcript_dos_turnos([A], "Sigo con las pruebas."), "prueba-qa-aaaa-15b", pedido="sigue")
check("codigo de un turno anterior sin cierre ahora: sin puerta", s == {}, s)
check("el mensaje nuevo es corto y menciona 'una pasada' y el sello",
      "Una pasada al cerrar" in ht.revisar_qa({"transcriptPath": transcript([A]), "conversationId": "prueba-qa-aaaa-15c",
                                               "lastUserInput": "x"}).get("reason", ""), "")

# 16) NO PROBADO tras los avisos sigue soltando
sin_sello()
conv = "prueba-qa-aaaa-16"
for _ in range(3):
    stop(transcript([A], final="Hecho."), conv)
s = stop(transcript([A], final="Hecho. NO PROBADO: no hay entorno para probar esto aqui"), conv)
check("NO PROBADO tras los avisos: suelta", s == {}, s)

# 17) _dice_cierre: la negacion solo cuenta justo delante, en su clausula (Claude, revision del QA ligero)
for txt, esperado in [("No hay errores, todo listo.", True), ("Si, esta hecho.", True), ("Sí, está hecho.", True),
                      ("Todo OK: 3 tests pasan.", True), ("Aún no está terminado.", False), ("Si funciona, lo subo.", False),
                      ("Falta probar, luego queda listo.", False), ("¿Lo doy por hecho?", False),
                      ("NO PROBADO: no hay entorno, pero está hecho.", False)]:
    check(f"_dice_cierre({txt!r}) == {esperado}", ht._dice_cierre(txt) is esperado)

print(f"\n{ok}/{total}")
sys.exit(0 if ok == total else 1)
