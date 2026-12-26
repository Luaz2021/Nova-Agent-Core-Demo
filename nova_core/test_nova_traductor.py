"""
Tests del traductor de encargos (nova_traductor.py). 06/12/2026, Claude.
Ejecutar:  python test_nova_traductor.py     (sin dependencias; devuelve 1 si algo falla)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_traductor as nt  # noqa: E402

res: list[bool] = []


def check(nombre: str, cond: bool, extra: str = "") -> None:
    res.append(bool(cond))
    print(("OK   " if cond else "FALLO"), nombre, ("" if cond else f"  -> {extra}"))


def tipo(msg: str):
    return nt.detectar(msg)


# --- Web: pedidos informales ---------------------------------------------------------------------------------------
check("web informal con premium", tipo("hazme una web premium para un cortador de jamón") == "web")
d = nt.traducir_detalle("hazme una web premium para un cortador de jamón")
check("web premium: nivel premium y negocio extraido", d["nivel"] == "premium" and d["negocio"] == "cortador de jamón", str(d["negocio"]))
check("web sin nivel: tipo web", tipo("hazme una web para una pastelería") == "web")
d = nt.traducir_detalle("hazme una web para una pastelería")
check("web sin nivel: nivel None y pregunta de nivel", d["nivel"] is None and any("nivel" in p for p in d["preguntas"]), str(d["preguntas"]))
check("web sin nivel: el encargo dice PREGUNTAR", "PREGUNTA" in d["encargo"] and "SIN DECIR: PREGUNTAR" in d["encargo"])
check("web con nivel top", nt.traducir_detalle("crea una landing top para Café Lumbre")["nivel"] == "top")
check("web con nivel chill", nt.traducir_detalle("monta una web chill para la cafetería")["nivel"] == "chill")
check("web con nivel normal", nt.traducir_detalle("necesito una página web normal para mi academia")["nivel"] == "normal")
check("sin tildes: pagina", tipo("disename una pagina para un restaurante") == "web")
check("con tildes: página", tipo("Diséñame una página para un restaurante") == "web")
check("landing", tipo("quiero una landing para mi gimnasio") == "web")
check("tienda online", tipo("prepárame una tienda online de velas") == "web")

# --- 'pro' ---------------------------------------------------------------------------------------------------------
d = nt.traducir_detalle("hazme una web pro para mi taller")
check("'pro': nivel None", d["nivel"] is None)
check("'pro': avisa de que no existe", any("pro" in a and "NO existe" in a for a in d["avisos"]), str(d["avisos"]))
check("'pro': pregunta cual de los cuatro", any("pro" in p for p in d["preguntas"]), str(d["preguntas"]))
d = nt.traducir_detalle("hazme una web top y premium para mi taller")
check("dos niveles distintos: se pregunta", d["nivel"] is None and any("varios niveles" in a for a in d["avisos"]), str(d["avisos"]))

# --- Apps: siempre top ---------------------------------------------------------------------------------------------
check("app movil", tipo("hazme una app móvil para pedir cita en la peluquería") == "movil")
check("aplicacion android", tipo("crea una aplicación android para mi gimnasio") == "movil")
check("app a secas -> movil", tipo("quiero una app para gestionar mis pedidos") == "movil")
check("escritorio: programa de escritorio", tipo("hazme un programa de escritorio para facturar") == "escritorio")
check("escritorio: flet", tipo("monta una app en flet para controlar el stock") == "escritorio")
check("escritorio: app para windows", tipo("necesito una aplicación para Windows para mi taller") == "escritorio")
check("escritorio: software", tipo("crea un software de gestión para la clínica") == "escritorio")
check("panel: dashboard", tipo("hazme un dashboard de ventas") == "panel")
check("panel: panel de control", tipo("necesito un panel de control para mis reservas") == "panel")
for m, t in (("hazme una app móvil premium para mi gimnasio", "movil"),
             ("hazme un programa de escritorio premium para facturar", "escritorio"),
             ("hazme un dashboard premium de ventas", "panel"),
             ("hazme una app para el taller", "movil")):
    r = nt.traducir_detalle(m)
    check(f"apps siempre top: {t}", r["tipo"] == t and r["nivel"] == "top" and "FIJO" in r["encargo"], str((r["tipo"], r["nivel"])))
check("app + premium: avisa de que se ignora", any("premium" in a and "SIEMPRE top" in a
      for a in nt.traducir_detalle("hazme una app móvil premium para mi gimnasio")["avisos"]))
check("app: nunca pregunta el nivel", not any("nivel" in p.lower() for p in nt.traducir_detalle("hazme una app para el taller")["preguntas"]))
check("web + app: gana la que sale primero", tipo("hazme una web para mi app móvil") == "web")

# --- Charla: no se traduce -----------------------------------------------------------------------------------------
check("charla: la web de ayer quedo fea", tipo("la web de ayer quedó fea") is None)
check("charla: mencion de pasada", tipo("me gusta cómo quedó la landing de la cafetería") is None)
check("charla: que opinas", tipo("¿qué opinas de hacer una web con Next.js?") is None)
check("charla: explicame", tipo("explícame cómo funciona una app móvil") is None)
check("charla: pregunta con web", tipo("¿una web premium cuesta mucho?") is None)
check("charla: por que", tipo("por qué mi web tarda tanto en cargar") is None)
check("charla: quiero saber", tipo("quiero saber qué es una landing") is None)
check("no es diseno nuevo: arreglar", tipo("arregla el botón de la web") is None)
check("negado: no hagas", tipo("no hagas la web todavía") is None)
check("sin objeto: otra cosa", tipo("hazme un resumen de este documento") is None)
check("paneles solares no es panel", tipo("hazme un presupuesto de paneles solares") is None)
check("pedido cortes con ?", tipo("¿puedes hacerme una web para mi tienda?") == "web")
check("charla: motivo explicado", nt.analizar("la web de ayer quedó fea")["motivo"].startswith("sin verbo"))

# --- Ya es encargo -------------------------------------------------------------------------------------------------
check("ya con Modo encargo: no traduce", tipo("Modo encargo: hazme una web premium") is None)
check("ya con Modo encargo (minusculas, tras Nova,)", tipo("Nova, modo encargo: hazme una web premium") is None)
check("ya encargo: traducir devuelve None", nt.traducir("Modo encargo: hazme una web premium") is None)
check("vacio", tipo("   ") is None)

# --- Salida --------------------------------------------------------------------------------------------------------
e = nt.traducir("hazme una web premium para Laura Campos en la carpeta laura_v2")
check("la salida empieza por 'Modo encargo:'", e is not None and e.startswith("Modo encargo:"))
check("cita el mensaje original", "> hazme una web premium para Laura Campos en la carpeta laura_v2" in e)
r = nt.traducir_detalle("hazme una web premium para Laura Campos en la carpeta laura_v2")
check("cliente y carpeta extraidos", r["cliente"] == "Laura Campos" and r["carpeta"] == "laura_v2", str((r["cliente"], r["carpeta"])))
check("con todo dicho no hay preguntas", r["preguntas"] == [], str(r["preguntas"]))
check("falta cliente/carpeta: pide preguntarlo una vez", "UNA sola vez" in nt.traducir("hazme una web top para un dentista"))
r = nt.traducir_detalle('hazme una web top para el dentista en "G:\\nube\\cosas\\zona_pruebas\\dentista_v1"')
check("carpeta con ruta de Windows entre comillas", r["carpeta"].endswith("dentista_v1") and r["carpeta"].startswith("G:\\"), r["carpeta"])
check("plantilla web: puntos clave", all(s in nt.traducir("hazme una web premium para un cortador de jamón") for s in (
    "METODO_DISENADOR.md", "SKILL.md", "web.py", "Google Flow", "3 conceptos", "--sin-vista", "390, 800 y 1440")))
check("plantillas de app: sin premium en la mente de trabajo",
      "Nivel TOP, fijo" in nt.traducir("hazme una app móvil para el taller"))
check("panel cita panel_base.html", "panel_base.html" in nt.traducir("hazme un dashboard de ventas"))
check("el adjunto no rompe la deteccion", tipo("[adjunto local: C:\\x\\foto.png] hazme una web premium para un taller") == "web")
check("prefijo [voz]", tipo("[voz] hazme una web premium para un taller") == "web")

# --- Rutas citadas existen (solo si el equipo tiene Nova) ----------------------------------------------------------
home = Path.home() / ".gemini"
if (home / "antigravity").is_dir():
    rutas = nt.cargar_plantillas()["rutas"]
    faltan = [k for k, v in rutas.items() if not Path(v.replace("<NOVA_HOME>", str(home))).exists()]
    check("todas las rutas de las plantillas existen", not faltan, str(faltan))

# --- Hook: inyectar ------------------------------------------------------------------------------------------------
ev = {"conversationId": "c1", "invocationNum": 0, "lastUserInput": "hazme una web premium para un cortador de jamón",
      "hookEventName": "PreInvocation", "transcriptPath": "x"}
n = nt.inyectar(ev)
check("inyectar: devuelve copia con lastUserInput traducido", n is not None and n["lastUserInput"].startswith("Modo encargo:")
      and ev["lastUserInput"].startswith("hazme"))
check("inyectar: conserva el resto del evento", n["conversationId"] == "c1" and n["_traductor"]["tipo"] == "web"
      and n["_mensaje_original"] == "hazme una web premium para un cortador de jamón")
check("inyectar: pasos > 0 no se toca", nt.inyectar({**ev, "invocationNum": 3}) is None)
check("inyectar: charla -> None", nt.inyectar({**ev, "lastUserInput": "la web de ayer quedó fea"}) is None)
check("inyectar: basura -> None", nt.inyectar(None) is None and nt.inyectar({}) is None)
check("inyectar: idempotente", nt.inyectar(n) is None)
check("json serializable", bool(json.dumps(nt.traducir_detalle("hazme una web top para un taller"), ensure_ascii=False)))

# --- Ronda 2 (E03/E04): extraccion de negocio y sinonimos de nivel normal ---------------------------------------------
E03 = "hazme una web pa una peluqueria de barrio en vallecas, algo sencillito y bonito"
d = nt.traducir_detalle(E03)
check("E03 real: negocio = peluqueria de barrio en vallecas ('pa' vale como 'para')", d["negocio"] == "peluqueria de barrio en vallecas", str(d["negocio"]))
check("E03 real: 'sencillito' = nivel normal (sin pregunta de nivel)", d["nivel"] == "normal" and not any("nivel" in p.lower() for p in d["preguntas"]), str(d["nivel"]))
check("E03 real: sigue preguntando cliente y carpeta (la regla de preguntar no cambia)",
      any("cliente" in p for p in d["preguntas"]) and any("arpeta" in p for p in d["preguntas"]), str(d["preguntas"]))
E04 = "quiero una web premium pa una marca de relojes artesanales, q se vea de agencia de las buenas"
d = nt.traducir_detalle(E04)
check("E04 real: negocio = marca de relojes artesanales (nunca 'buenas')", d["negocio"] == "marca de relojes artesanales" and "buenas" not in d["negocio"], str(d["negocio"]))
check("E04 real: nivel premium", d["nivel"] == "premium", str(d["nivel"]))
for palabra in ("sencillito", "sencillita", "sencillo", "sencilla", "simple", "basica", "basico"):
    dd = nt.traducir_detalle(f"hazme una web {palabra} para un taller")
    check(f"'{palabra}' -> nivel normal", dd["nivel"] == "normal", str(dd["nivel"]))
check("'premium pero simple': manda el nivel explicito (premium), sin pregunta de nivel ambiguo",
      nt.traducir_detalle("hazme una web premium pero simple para un taller")["nivel"] == "premium")
check("'top y sencilla': el explicito gana", nt.traducir_detalle("crea una landing top, sencilla, para Cafe Lumbre")["nivel"] == "top")
check("'una web simple' en movil/panel sigue siendo top fijo", nt.traducir_detalle("hazme un dashboard simple para mi taller")["nivel"] == "top")
check("sin sinonimo ni nivel: sigue preguntando", nt.traducir_detalle("hazme una web bonita para un taller")["nivel"] is None)
check("'pa' sin articulo no inventa negocio", nt.traducir_detalle("hazme una web pa mi")["negocio"] == "")
check("'para un cortador de jamon' sigue igual", nt.traducir_detalle("hazme una web premium para un cortador de jamón")["negocio"] == "cortador de jamón")

fallos = res.count(False)
print(f"\n{len(res) - fallos}/{len(res)} correctos")
sys.exit(1 if fallos else 0)
