"""
Tests del tipo "software" y de la SECCION TECNICA del traductor (13/12/2026, Claude).
Ejecutar:  python test_nova_traductor_software.py   (devuelve 1 si algo falla)
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_traductor as nt  # noqa: E402

res: list[bool] = []
ENC = "SECCION TECNICA (construccion segura)"


def check(nombre: str, cond: bool, extra: str = "") -> None:
    res.append(bool(cond))
    print(("OK   " if cond else "FALLO"), nombre, ("" if cond else f"  -> {extra}"))


def det(m: str) -> dict:
    return nt.traducir_detalle(m)


# --- Deteccion software ---------------------------------------------------------------------------------------------
for msg in ("hazme una API para gestionar reservas",
            "créame un bot de telegram que avise de pedidos",
            "necesito un backend en fastapi con usuarios",
            "monta un script que descargue facturas y las guarde en una base de datos",
            "hazme un sistema de gestión de inventario",
            "crea un scraper de precios para mi tienda de productos",
            "quiero un CRM para mi taller",
            "prepara una automatización que envíe correos a los clientes con sus pedidos"):
    check(f"software: {msg}", nt.detectar(msg) == "software", str(nt.detectar(msg)))

for msg in ("¿qué es una API?", "el bot de ayer falla", "explícame cómo va el backend", "arregla el script de facturas",
            "no hagas la API todavía",
            # 13/12 (Claude): software pequeno sin datos/usuarios/pagos no se traduce (prudencia)
            "hazme un script que renombre las fotos de la carpeta", "crea un scraper de precios",
            "prepara una automatización que envíe correos"):
    check(f"charla/no se traduce: {msg}", nt.detectar(msg) is None and det(msg)["encargo"] is None, str(nt.detectar(msg)))

# --- No roba casos actuales -----------------------------------------------------------------------------------------
check("app a secas sigue movil", nt.detectar("quiero una app para gestionar mis pedidos") == "movil")
check("app windows sigue escritorio", nt.detectar("hazme una app para windows de citas") == "escritorio")
check("software a secas sigue escritorio", nt.detectar("crea un software de gestión para la clínica") == "escritorio")
check("programa de escritorio sigue escritorio", nt.detectar("hazme un programa de escritorio para el taller") == "escritorio")
check("web con API sigue web (gana el primero)", nt.detectar("hazme una web que use una API") == "web")
check("API para una web: software (gana el primero)", nt.detectar("hazme una API para mi web") == "software")
check("botón no es bot", nt.detectar("hazme un botón") is None)
check("panel administrativo en flet: panel", nt.detectar("hazme un panel administrativo en flet para gestionar pedidos") == "panel")

# --- Nivel y plantilla ----------------------------------------------------------------------------------------------
d = det("hazme una API para gestionar reservas")
check("software: nivel top fijo, sin pregunta de nivel", d["nivel"] == "top" and not any("nivel" in p.lower() for p in d["preguntas"]), str(d["preguntas"]))
check("software: encargo con titulo propio", d["encargo"].startswith("Modo encargo: software"), d["encargo"][:60])
check("software: sin Flow ni estudio de diseno", "Google Flow" not in d["encargo"] and "{" not in d["encargo"])
check("software: dice claves fuera del codigo", "Ninguna clave" in d["encargo"])

# --- Seccion tecnica: donde aplica ----------------------------------------------------------------------------------
check("software lleva la seccion", ENC in d["encargo"] and d["tecnica"]["aplica"])
check("movil lleva la seccion", ENC in det("quiero una app para movil de reservas")["encargo"])
check("escritorio lleva la seccion", ENC in det("hazme un programa de escritorio para el taller")["encargo"])
check("panel lleva la seccion", ENC in det("hazme un dashboard para mi taller")["encargo"])
check("web normal NO lleva la seccion", ENC not in det("hazme una web premium para una pastelería")["encargo"]
      and not det("hazme una web premium para una pastelería")["tecnica"]["aplica"])
check("web con login SI lleva la seccion", ENC in det("hazme una web con login de usuarios para un gimnasio")["encargo"])
check("web con pagos SI lleva la seccion", ENC in det("hazme una web con pagos con stripe")["encargo"])
check("web con base de datos SI lleva la seccion", ENC in det("hazme una web con base de datos de productos")["encargo"])
check("web con datos personales SI", ENC in det("hazme una web que guarde el DNI y el teléfono")["encargo"])
check("web para clientes (sin mas) NO", ENC not in det("hazme una web para mis clientes del taller")["encargo"])
check("charla: sin seccion, tecnica vacia", det("¿qué es una API?")["tecnica"] == {"aplica": False, "detectado": {}, "preguntas": []})
check("encabezado exacto en su propia linea", ENC in det("hazme una API")["encargo"].splitlines())
check("pasos fijos presentes", all(x in det("hazme una API")["encargo"] for x in
      ("ARQUITECTURA.md", "arquitectura.py", "revisor_construccion.py", "ESTANDAR_CONSTRUCCION.md", "nova-construccion",
       "edit_file", "Revision cruzada")))
check("sin marcas {X} sin rellenar", "{" not in det("hazme una API")["encargo"])

# --- Ejemplo del panel ----------------------------------------------------------------------------------------------
p = det("hazme un panel administrativo en flet para gestionar pedidos")
t = p["tecnica"]
check("panel: tipo panel con seccion", p["tipo"] == "panel" and ENC in p["encargo"])
check("panel: detecta pedidos como dato", "pedidos" in t["detectado"].get("datos", []), str(t["detectado"]))
check("panel: detecta flet como stack", "flet" in t["detectado"].get("stack", []), str(t["detectado"]))
check("panel: NO pregunta que datos", not any("Que datos" in q for q in t["preguntas"]), str(t["preguntas"]))
check("panel: pregunta usuarios y roles", any("usuarios y roles" in q for q in t["preguntas"]))
check("panel: pregunta pagos", any("pagos" in q for q in t["preguntas"]))
check("panel: pregunta datos personales", any("datos personales" in q for q in t["preguntas"]))
check("panel: pregunta mantenimiento", any("mantiene" in q for q in t["preguntas"]))
check("panel: pregunta despliegue", any("despliega" in q for q in t["preguntas"]))
check("panel: 'administrativo' no cuenta como rol dicho", "usuarios" not in t["detectado"])
check("panel: las preguntas tecnicas van en el bloque PREGUNTA junto a cliente y carpeta",
      all(q in p["preguntas"] for q in t["preguntas"]) and any("cliente" in q for q in p["preguntas"])
      and p["encargo"].count("PREGUNTA (UNA sola vez") == 1)
check("panel: cliente y carpeta antes que las tecnicas", p["preguntas"].index(t["preguntas"][0]) >= 2)

# --- Lo dicho no se pregunta ----------------------------------------------------------------------------------------
m = ("hazme una API en fastapi con login y roles de admin, pagos con stripe, guarda el DNI de clientes en postgres, "
     "lo mantengo yo y se despliega en un vps con docker")
t = det(m)["tecnica"]
check("todo dicho: ninguna pregunta tecnica", t["preguntas"] == [], str(t["preguntas"]))
check("todo dicho: detecta usuarios, pagos, personales, stack, mantenimiento, despliegue y almacenamiento",
      all(k in t["detectado"] for k in ("usuarios", "pagos", "personales", "stack", "mantenimiento", "despliegue", "almacenamiento")),
      str(t["detectado"]))
check("stack python/sqlite", {"python", "sqlite"} <= set(det("hazme un script en python con sqlite")["tecnica"]["detectado"]["stack"]))
check("sin pagos: se da por respondido", not any("pagos" in q for q in det("hazme una API sin pagos para reservas")["tecnica"]["preguntas"]))
check("no hay login: se da por respondido", not any("usuarios y roles" in q for q in det("hazme un bot, no hay login")["tecnica"]["preguntas"]))
check("telefono como plataforma no es dato personal", "personales" not in det("quiero una app para el telefono")["tecnica"]["detectado"])
check("datos: base de datos cuenta como respuesta a 'que datos y donde'",
      not any("Que datos" in q for q in det("hazme una API con una base de datos")["tecnica"]["preguntas"]))
check("nada dicho: pregunta las seis", len(det("hazme una API")["tecnica"]["preguntas"]) == 6, str(det("hazme una API")["tecnica"]["preguntas"]))

# --- inyectar -------------------------------------------------------------------------------------------------------
ev = {"conversationId": "c", "invocationNum": 0, "lastUserInput": "hazme una API para gestionar reservas"}
r = nt.inyectar(ev)
check("inyectar incluye tecnica en _traductor", r is not None and "tecnica" in r["_traductor"] and r["_traductor"]["tipo"] == "software")
check("inyectar: charla sigue None", nt.inyectar({"invocationNum": 0, "lastUserInput": "¿qué es una API?"}) is None)

# --- Caso B: pieza nueva en un proyecto ya empezado -----------------------------------------------------------------
import tempfile  # noqa: E402

for msg in ("hazme el panel administrativo de este proyecto",
            "hazme un panel de admin para mi app de pedidos que ya tengo",
            "créame la API del proyecto Cerca",
            "monta un bot para el proyecto Cerca",
            "añade... no: hazme un backend en el proyecto ya empezado"):
    check(f"existente: {msg}", det(msg)["existente"] is True, str(det(msg)))
for msg in ("hazme un panel administrativo en flet para gestionar pedidos",
            "hazme una API para gestionar reservas",
            "hazme una web premium para una pastelería",
            "¿qué es este proyecto?"):
    check(f"no existente: {msg}", det(msg)["existente"] is False)

e = det("hazme el panel administrativo de este proyecto")
check("existente: sigue llevando SECCION TECNICA", ENC in e["encargo"].splitlines() and e["tecnica"]["aplica"])
check("existente: texto de proyecto YA EMPEZADO y diagnostico --existente",
      "Proyecto YA EMPEZADO" in e["encargo"] and "--existente" in e["encargo"] and "arquitectura.py" in e["encargo"])
check("existente: archivos NUEVOS y edit_file en lo existente", "archivos NUEVOS" in e["encargo"] and "lineas imprescindibles" in e["encargo"])
check("existente: no reorganizar sin OK del usuario", "No reorganices ni renombres" in e["encargo"])
check("existente: los pasos van dentro de la seccion tecnica (antes de COMO TRABAJAR)",
      ENC in e["encargo"] and e["encargo"].index(ENC) < e["encargo"].index("Proyecto YA EMPEZADO") < e["encargo"].index("COMO TRABAJAR"))
check("existente panel: identidad visual de la app", "Identidad visual: la que YA tiene la app" in e["encargo"])
check("existente software: sin paso de identidad visual", "Identidad visual" not in det("créame la API del proyecto Cerca")["encargo"])
check("existente: pregunta de carpeta del proyecto, no carpeta nueva",
      any("carpeta del proyecto" in q for q in e["preguntas"]) and not any("carpeta nueva" in q for q in e["preguntas"]), str(e["preguntas"]))
check("no existente: sigue 'carpeta nueva'", any("carpeta nueva" in q for q in det("hazme una API para reservas")["preguntas"]))
check("existente: sin marcas {X} sin rellenar", "{" not in e["encargo"])
check("existente: web de un proyecto existente tambien pregunta carpeta del proyecto",
      any("carpeta del proyecto" in q for q in det("hazme una web para mi app que ya tengo")["preguntas"]))
check("existente en _traductor de inyectar",
      nt.inyectar({"invocationNum": 0, "lastUserInput": "hazme el panel de este proyecto"})["_traductor"]["existente"] is True)
check("charla: existente False", det("¿qué es una API?")["existente"] is False)

with tempfile.TemporaryDirectory() as tmp:
    vacia = Path(tmp) / "vacia"
    vacia.mkdir()
    con = Path(tmp) / "pedidos"
    (con / "app").mkdir(parents=True)
    (con / "app" / "main.py").write_text("print(1)\n", encoding="utf-8")
    check("ruta con codigo en disco -> existente", nt.detectar_existente("hazme un panel", str(con)) is True)
    check("ruta vacia en disco -> no existente", nt.detectar_existente("hazme un panel", str(vacia)) is False)
    check("ruta inexistente -> no existente", nt.detectar_existente("hazme un panel", str(Path(tmp) / "nada")) is False)
    r = det(f'hazme un panel admin en flet en "{con}"')
    check("carpeta del mensaje con codigo -> existente y no pregunta carpeta", r["existente"] is True and r["carpeta"] == str(con)
          and not any("carpeta" in q.lower() for q in r["preguntas"]), str(r["preguntas"]))
    check("carpeta nueva (vacia) -> no existente", det(f'hazme un panel admin en flet en "{vacia}"')["existente"] is False)

fallos = res.count(False)
print(f"\n{len(res) - fallos}/{len(res)} correctos")
sys.exit(1 if fallos else 0)
