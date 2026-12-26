"""
Test de T-68 (03/12, Claude): recorte de lo que inyecta nova_hook_turno.pre() (avisos de modo, carril y practicas
completos una vez y luego cortos; un unico paso por pre(); telemetria con caracteres y piezas).

Sin dependencias externas. Ejecutar con python directo:  python test_hook_turno_recorte.py
Aisla TODO el estado en una carpeta temporal: nunca toca la telemetria ni los estados reales.
"""

import os as _os_tp
_os_tp.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"  # 13/12: las pruebas no ensucian telemetria_hooks.jsonl
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_carriles as nc  # noqa: E402
import nova_hook_turno as ht  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="t68_"))
EVENTOS: list[dict] = []

# aislar estado y telemetria (modo, autorizaciones, carriles, doctor/sync, aviso por conversacion, registro)
ht.apuntar = EVENTOS.append
ht.ESTADO = TMP / "turno_estado.json"
ht.MODO_NOVA = TMP / "modo.json"
ht.AUTORIZA_CODIGO = TMP / "autoriza.json"
ht.DOCTOR_ESTADO = TMP / "doctor_no_existe.json"
ht.SYNC_AVISO = TMP / "sync_no_existe.json"
ht.SYNC_ESTADO = TMP / "sync_estado_no_existe.json"
ht.REGISTRO = TMP / "telemetria.jsonl"
nc.ESTADO = TMP / "carriles.json"

_conv_n = [0]


def conv_nueva() -> str:
    _conv_n[0] += 1
    return f"prueba-t68-{_conv_n[0]}"


def pre(conv: str, texto: str, inv: int = 0, ws=None) -> tuple[dict, str]:
    d = {"conversationId": conv, "lastUserInput": texto, "invocationNum": inv, "workspacePaths": ws or []}
    out = ht.pre(d)
    pasos = out.get("injectSteps", [])
    txt = "\n".join(p["systemMessage"]["systemMessage"] for p in pasos)
    return out, txt


resultados = []


def caso(nombre: str, ok: bool, detalle: str = "") -> None:
    resultados.append(ok)
    print(("OK  " if ok else "MAL ") + nombre + (f"  [{detalle}]" if detalle and not ok else ""))


# 1. modo completo en el mensaje 1 y corto en el 2
c = conv_nueva()
_, t1 = pre(c, "hola, que tal")
_, t2 = pre(c, "cuentame algo")
caso("modo completo en mensaje 1", "[MODO NOVA: CHARLA]" in t1, t1[:80])
caso("modo corto en mensaje 2 (<= 40 car)", t2.strip() == "Modo: charla (sin cambios)." and len(t2) <= 40, repr(t2))

# 2. modo completo otra vez al cambiar de charla a encargo
_, t3 = pre(c, "trabaja en el proyecto de la tienda")
caso("modo completo al cambiar a encargo", "[MODO NOVA: ENCARGO]" in t3, t3[:80])
_, t4 = pre(c, "sigue con lo anterior")
caso("modo corto tras el cambio", t4.strip() == "Modo: encargo (sin cambios).", repr(t4))

# 3. carril completo una sola vez y corto despues
c = conv_nueva()
_, a1 = pre(c, "/java crea un jframe")
_, a2 = pre(c, "continua con el formulario")
caso("carril completo la primera vez", "CARRIL JAVA" in a1 and "REGLAS DE ORO" in a1, a1[:120])
caso("carril corto despues (sin texto completo)", "CARRIL JAVA (lo detecta" not in a2 and "REGLAS DE ORO" not in a2
     and "java" in a2 and "Kit de carril aun sin leer" in a2, a2[:200])
caso("linea corta de carril <= 150 car", len(nc.mensaje_turno(c, "otra cosa", "")) <= 150)

# 4. carril nuevo -> completo solo el nuevo
_, b1 = pre(c, "ahora hazme una web")
caso("carril nuevo completo solo el nuevo", "CARRIL WEB" in b1 and "CARRIL JAVA" not in b1 and "REGLAS DE ORO" not in b1
     and "java" in b1, b1[:250])

# 5. reinyeccion completa al mensaje 21
c = conv_nueva()
textos = []
for i in range(1, 22):
    _, t = pre(c, "/java crea un jframe" if i == 1 else f"vale {i}")
    textos.append(t)
completos = [i + 1 for i, t in enumerate(textos) if "CARRIL JAVA (lo detecta" in t]
caso("carril completo en mensajes 1 y 21 (no antes)", completos == [1, 21], str(completos))
modo_comp = [i + 1 for i, t in enumerate(textos) if "[MODO NOVA" in t]
caso("modo completo en mensajes 1 y 21 (no antes)", modo_comp == [1, 21], str(modo_comp))

# 5b. carril ya leido: linea corta solo al cambiar el conjunto o cada 20
c = conv_nueva()
orig_kit_leido = nc.kit_leido
nc.kit_leido = lambda transcript, nombre: True
try:
    r = []
    for i in range(1, 23):
        r.append(nc.mensaje_turno(c, "/java x" if i == 1 else "sigue", "transcript-falso"))
finally:
    nc.kit_leido = orig_kit_leido
con = [i + 1 for i, t in enumerate(r) if t]
caso("CARRILES ACTIVOS solo al inicio y al mensaje 21", con == [1, 21], str(con))

# 6. un unico paso por pre() (varios avisos a la vez: modo + carril + permiso)
c = conv_nueva()
out, t = pre(c, "te autorizo a editar lo que haga falta. /java crea un jframe")
caso("un unico paso por pre()", len(out.get("injectSteps", [])) == 1
     and "CARRIL JAVA" in t and "[MODO NOVA" in t and ht.MSG_PERMISO in t, str(len(out.get("injectSteps", []))))
caso("avisos unidos con linea en blanco y mismo orden (modo, permiso, carril)",
     t.index("[MODO NOVA") < t.index(ht.MSG_PERMISO[:30]) < t.index("CARRIL JAVA") and "\n\n" in t)

# 7. MSG_PERMISO completo en cada mensaje con permiso
c = conv_nueva()
ok = True
for i in range(3):
    _, t = pre(c, "te autorizo a editar esto")
    ok = ok and ht.MSG_PERMISO in t
caso("MSG_PERMISO completo en cada mensaje con permiso", ok)

# 8. telemetria: car y piezas
EVENTOS.clear()
c = conv_nueva()
_, t = pre(c, "te autorizo. /java crea un jframe")
ev = [e for e in EVENTOS if e.get("decision") == "inyeccion"]
caso("evento de telemetria con car y piezas", len(ev) == 1 and ev[0]["car"] == len(t)
     and ev[0]["piezas"][:3] == ["modo", "permiso", "carril"] and ev[0].get("evento") == "PreInvocation", str(ev))

# 9. practicas: completo una vez por carpeta y conversacion
c = conv_nueva()
ws = [r"C:\clase\practica_uno"]
_, p1 = pre(c, "mira esto", ws=ws)
_, p2 = pre(c, "y esto otro", ws=ws)
_, p3 = pre(c, "otra carpeta", ws=[r"C:\clase\practica_dos"])
caso("practicas completo una vez por carpeta",
     "MODO PRACTICAS" in p1 and "MODO PRACTICAS" not in p2 and "MODO PRACTICAS" in p3)

# 10. invocationNum > 0 no repite los avisos de mensaje
c = conv_nueva()
pre(c, "/java crea un jframe")
out, t = pre(c, "/java crea un jframe", inv=1)
caso("invocationNum>0 no repite avisos de mensaje", "[MODO" not in t and "CARRIL" not in t and "Modo:" not in t, t[:100])

# 11. el estado de prueba no se ha escrito en los reales
real = Path(ht.AQUI)
caso("estado aislado en carpeta temporal", (TMP / "modo.json").exists() and (TMP / "carriles.json").exists())

print(f"{sum(resultados)}/{len(resultados)}")
sys.exit(0 if all(resultados) else 1)
