"""arquitectura.py - elige y documenta la arquitectura de un proyecto (0 tokens, determinista).

Dos modos:
  1) Proyecto NUEVO:  arquitectura.py <carpeta> [--respuestas r.json] [--nombre X] [--lenguaje python|js|ts] [--forzar]
     Elige "simple por capas", "monolito modular" (por defecto, Fowler MonolithFirst) o "servicios"
     (solo con equipos separados Y escalado/despliegue muy distinto, con la justificacion escrita).
  2) Proyecto YA EMPEZADO (diagnostico):  arquitectura.py --existente <carpeta>
     Describe el estado ACTUAL (capas por nombre de carpeta, quien importa a quien con ast, donde se lee la
     configuracion, SQL, ficheros sensibles, framework), recomienda por prioridad SIN obligar a reorganizar,
     y genera un contrato import-linter A PARTIR DE LO QUE HAY: las dependencias que ya incumplen van en
     "ignore_imports" (deuda conocida). Solo una violacion nueva salta como "nueva" en el revisor.

Escribe <carpeta>/ARQUITECTURA.md (formato ADR de Nygard) y <carpeta>/.importlinter (Python) o
.dependency-cruiser.cjs (JS/TS). Si ARQUITECTURA.md ya existe NO se pisa: se anade un ADR nuevo al final.
--forzar sustituye el archivo, pero antes mueve el viejo a _backups/ (nunca se borra nada).
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _grafo  # noqa: E402

PREGUNTAS = {
    "datos": "Que datos guarda la aplicacion (y cuales son sensibles)?",
    "usuarios": "Hay usuarios o roles (quien entra y que puede hacer cada uno)?",
    "pagos": "Maneja pagos (con que proveedor)?",
    "datos_personales": "Guarda datos personales (RGPD: plazo de borrado, minimizacion)?",
    "mantiene": "Quien mantiene el proyecto despues de entregarlo?",
    "despliegue": "Donde y como se despliega (escritorio, movil, web, servidor)?",
    "equipos": "Cuantos equipos o personas trabajan en el a la vez?",
    "escalado_distinto": "Hay partes con necesidades de escalado o despliegue muy distintas?",
    "dominios": "Que dominios de negocio hay (por ejemplo pedidos, clientes, inventario)?",
}
NEG = {"", "no", "n", "false", "0", "ninguno", "ninguna", "nada", "none", "-"}

SINONIMOS = {
    "ui": {"ui", "views", "view", "pages", "page", "pantallas", "pantalla", "vistas", "vista", "screens", "screen",
           "gui", "interfaz", "components", "componentes", "widgets", "controles", "frontend",
           # presentacion: lo que habla con el usuario o con el cliente HTTP (api, rutas, handlers, cli...)
           "paginas", "pagina", "flet", "api", "rutas", "ruta", "routes", "route", "handlers", "handler",
           "controllers", "controller", "controladores", "controlador", "web", "cli"},
    "servicios": {"servicios", "services", "service", "servicio", "logica", "logic", "dominio", "domain", "usecases",
                  "casos_uso", "negocio", "business"},
    "datos": {"datos", "data", "db", "database", "models", "modelos", "repositorios", "repositories", "repository",
              "repositorio", "dao", "storage", "persistencia", "orm"},
    "config": {"config", "configuracion", "settings", "conf", "ajustes"},
}
ORDEN = ["ui", "servicios", "datos", "config"]  # "ui" = capa de PRESENTACION (vistas, api, rutas, cli...)
# ui_flet, ui-web, admin_ui... (ui, ui_*, ui-*, *_ui)
RX_NOMBRE_UI = re.compile(r"^(?:ui[_-].+|.+_ui)$", re.I)
# Por contenido, cuando el nombre de la carpeta no basta: el modulo habla con el usuario o con el cliente HTTP.
RX_CONTENIDO_UI = re.compile(
    r"^\s*(?:import|from)\s+(?:flet|fastapi|flask|aiohttp|starlette|django\.views|http\.server)\b|\bBaseHTTPRequestHandler\b", re.M)
RX_IMPORTA_FLET = re.compile(r"^\s*(?:import|from)\s+flet\b", re.M)


def _hay(v):
    """None = sin responder; True/False = respuesta."""
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v > 0
    if isinstance(v, (list, tuple, dict)):
        return len(v) > 0
    return str(v).strip().lower() not in NEG


def _lista(v):
    if v is None:
        return None
    if isinstance(v, str):
        v = re.split(r"[,;]", v)
    return [str(x).strip().lower().replace(" ", "_") for x in v if str(x).strip()]


def _entero(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _ident(s: str) -> str:
    s = re.sub(r"[^a-z0-9_]", "_", s.lower().strip())
    s = re.sub(r"_+", "_", s).strip("_") or "app"
    return "p_" + s if s[0].isdigit() else s


# --------------------------------------------------------------------------- utilidades de ficheros
def _hoy() -> str:
    return datetime.date.today().isoformat()


def _respaldar(carpeta: Path, archivo: Path) -> Path:
    destino = carpeta / "_backups"
    destino.mkdir(exist_ok=True)
    marca = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    d = destino / f"{archivo.name}.{marca}.bak"
    shutil.move(str(archivo), str(d))
    return d


def escribir_adr(carpeta: Path, titulo: str, cuerpo: str, forzar: bool) -> tuple[Path, str]:
    """Escribe ARQUITECTURA.md sin pisar. Devuelve (ruta, accion)."""
    ruta = carpeta / "ARQUITECTURA.md"
    cabecera = (f"# Arquitectura: {carpeta.name}\n\nDecisiones de arquitectura (ADR, formato Nygard). "
                "Los ADR viejos no se borran: se marcan como reemplazados.\n\n")
    if ruta.exists() and not forzar:
        actual = ruta.read_text(encoding="utf-8", errors="ignore")
        if f": {titulo}" in actual:
            return ruta, "ya existia una decision identica; no se anade nada"
        nums = [int(n) for n in re.findall(r"ADR-(\d+)", actual)]
        n = (max(nums) + 1) if nums else 1
        ruta.write_text(actual.rstrip() + "\n\n" + f"## ADR-{n:03d}: {titulo}\n\n{cuerpo}", encoding="utf-8")
        return ruta, f"ADR-{n:03d} anadido al final (el contenido anterior no se toca)"
    accion = "creado"
    if ruta.exists():
        d = _respaldar(carpeta, ruta)
        accion = f"sustituido (el anterior esta en {d.relative_to(carpeta).as_posix()})"
    ruta.write_text(cabecera + f"## ADR-001: {titulo}\n\n{cuerpo}", encoding="utf-8")
    return ruta, accion


def escribir_contrato(carpeta: Path, nombre: str, texto: str, forzar: bool) -> tuple[Path, str]:
    ruta = carpeta / nombre
    if ruta.exists() and not forzar:
        return ruta, "ya existia; no se toca (usa --forzar para sustituirlo, con copia en _backups)"
    accion = "creado"
    if ruta.exists():
        d = _respaldar(carpeta, ruta)
        accion = f"sustituido (copia en {d.relative_to(carpeta).as_posix()})"
    ruta.write_text(texto, encoding="utf-8")
    return ruta, accion


# --------------------------------------------------------------------------- MODO NUEVO
def decidir(r: dict) -> dict:
    dominios = _lista(r.get("dominios"))
    nd = len(dominios) if dominios is not None else None
    usuarios, pagos, pers = _hay(r.get("usuarios")), _hay(r.get("pagos")), _hay(r.get("datos_personales"))
    datos = _hay(r.get("datos"))
    equipos = _entero(r.get("equipos"))
    esc = _hay(r.get("escalado_distinto"))
    razones: list[str] = []
    if equipos is not None and equipos >= 2 and esc and nd is not None and nd >= 2:
        est = "servicios"
        razones.append(f"Hay {equipos} equipos separados Y partes con escalado/despliegue muy distinto: se cumplen las dos "
                       "condiciones que justifican pagar el coste de los servicios (Fowler, MicroservicePremium).")
    elif nd is not None and nd <= 1 and usuarios is False and not pagos and not pers:
        est = "simple"
        razones.append("Un solo dominio, sin usuarios, sin pagos y sin datos personales: basta una estructura simple por capas.")
    else:
        est = "monolito"
        if usuarios or (nd is not None and nd >= 2) or datos:
            razones.append("Hay varios dominios, usuarios o datos que guardar: monolito modular con fronteras por dominio "
                           "(Fowler, MonolithFirst; Shopify).")
        else:
            razones.append("Faltan datos para decidir: se aplica el valor por defecto, monolito modular (Fowler, MonolithFirst).")
        if (equipos or 0) >= 2 and esc and (nd is None or nd < 2):
            razones.append("Hay equipos y escalado distinto, pero con menos de 2 dominios no hay por donde cortar: no se justifican servicios.")
        elif (equipos or 0) >= 2 and not esc:
            razones.append("Hay varios equipos, pero sin escalado ni despliegue muy distinto: los servicios no se justifican (se separa por modulos).")
        elif esc and (equipos or 0) < 2:
            razones.append("Hay partes con escalado distinto, pero un solo equipo: los servicios no se justifican todavia.")
    faltan = [k for k in PREGUNTAS if r.get(k) is None]
    return {"estrategia": est, "razones": razones, "dominios": dominios or [], "faltan": faltan,
            "usuarios": usuarios, "pagos": pagos, "pers": pers, "datos": datos}


TITULOS = {"simple": "Estructura simple por capas",
           "monolito": "Monolito modular con capas ui / servicios / datos / config",
           "servicios": "Servicios separados por dominio"}


def tabla_capas(d: dict, pkg: str) -> str:
    if d["estrategia"] == "servicios":
        f = ["| Servicio | Que hace | Puede hablar con | No puede importar |", "|---|---|---|---|"]
        for x in d["dominios"]:
            f.append(f"| `{pkg}.{x}` (api / servicios / datos) | Servicio de **{x}** | otros servicios solo por su API publica | codigo interno de otros servicios |")
        return "\n".join(f)
    f = ["| Capa o modulo | Que hace | Puede hablar con | No puede importar |", "|---|---|---|---|",
         f"| `{pkg}.ui` | Vistas (Flet o web): solo pinta y llama a servicios | servicios | datos (nunca salta a la base de datos) |",
         f"| `{pkg}.servicios` | Reglas de negocio y permisos (se comprueban aqui, en el servidor) | datos, config | ui |"]
    if d["estrategia"] != "simple" or d["datos"]:
        f.append(f"| `{pkg}.datos` | Repositorios y SQL; unico sitio que habla con la base de datos | config | ui, servicios |")
    f.append(f"| `{pkg}.config` | Lee el entorno (variables de entorno); unico sitio que lo hace | nada del proyecto | todo lo demas |")
    if d["estrategia"] == "monolito" and len(d["dominios"]) > 1:
        for x in d["dominios"]:
            f.append(f"| `{pkg}.servicios.{x}` / `{pkg}.datos.{x}` | Dominio de negocio **{x}** | solo su propia pila | los otros dominios (contrato `independence`) |")
    return "\n".join(f)


def cuerpo_nuevo(d: dict, r: dict, pkg: str, nombre: str, leng: str) -> str:
    est = d["estrategia"]
    ctx = []
    for k, etq in (("datos", "Datos que guarda"), ("usuarios", "Usuarios y roles"), ("pagos", "Pagos"),
                   ("datos_personales", "Datos personales"), ("mantiene", "Quien mantiene"), ("despliegue", "Despliegue"),
                   ("equipos", "Equipos / personas"), ("escalado_distinto", "Escalado muy distinto por partes"),
                   ("dominios", "Dominios de negocio")):
        v = r.get(k)
        ctx.append(f"- {etq}: {'sin responder' if v is None else (', '.join(map(str, v)) if isinstance(v, list) else v)}")
    consec = {
        "simple": ["Pocas piezas y facil de entender.",
                   "Si aparecen mas dominios o usuarios habra que pasar a monolito modular (ADR nuevo)."],
        "monolito": ["Un solo despliegue y una sola base de codigo: facil de probar y de arrancar.",
                     "Las fronteras entre dominios y capas las hace cumplir una herramienta (import-linter / dependency-cruiser), no la buena voluntad.",
                     "Separar un dominio en servicio mas adelante sera posible, pero costara: se decidira con un ADR nuevo."],
        "servicios": ["Cada servicio se despliega y escala por separado.",
                      "Coste: despliegue automatizado, monitorizacion, gestion de fallos y consistencia eventual (Fowler, MicroservicePremium).",
                      "La comunicacion entre servicios es solo por API publica."],
    }[est]
    cred = [
        "- Las credenciales y la configuracion van en **variables de entorno** (Twelve-Factor, factor III); solo la capa `config` las lee.",
        "- El archivo `.env` va en `.gitignore`; en el repo solo hay un `.env.example` con nombres y valores vacios.",
        "- Nada secreto en el cliente (navegador, APK o app Flet instalable): en el cliente solo claves publicas (anon / publishable).",
        "- Las claves de administrador (por ejemplo `service_role`) solo viven en el servidor.",
    ]
    if d["pagos"]:
        cred.append("- Pagos: no se guardan numeros de tarjeta; se delega en el proveedor de pagos.")
    if d["pers"]:
        cred.append("- Datos personales: solo los necesarios y con plazo de borrado (RGPD art. 25); no van a los logs.")
    if d["datos"] is None:
        cred.append("- No se sabe que datos se guardan: ver preguntas sin responder.")
    forma = {"simple": "una estructura simple por capas", "monolito": "un monolito modular",
             "servicios": "servicios separados por dominio"}[est]
    txt = [f"- Estado: propuesta\n- Fecha: {_hoy()}\n- Proyecto: {nombre} ({leng})",
           "### Contexto\n\n" + "\n".join(ctx),
           f"### Decision\n\nVamos a usar **{forma}**.\n\n" + "\n".join(f"- {x}" for x in d["razones"]),
           "### Consecuencias\n\n" + "\n".join(f"- {x}" for x in consec),
           "### Capas y modulos\n\n" + tabla_capas(d, pkg),
           "### Donde viven los datos sensibles y las credenciales\n\n" + "\n".join(cred)]
    if d["faltan"]:
        txt.append("### Preguntas sin responder\n\nNo se ha inventado nada: estas respuestas faltan y pueden cambiar la decision.\n\n"
                   + "\n".join(f"- {PREGUNTAS[k]}" for k in d["faltan"]))
    return "\n\n".join(txt) + "\n"


def contrato_python_nuevo(d: dict, pkg: str) -> str:
    est = d["estrategia"]
    out = ["# Generado por arquitectura.py (contrato de import-linter). Compruebalo con: lint-imports",
           "[importlinter]", f"root_package = {pkg}", ""]
    if est == "servicios":
        for x in d["dominios"]:
            out += [f"[importlinter:contract:capas-{x}]", f"name = Capas del servicio {x}", "type = layers",
                    "layers =", f"    {pkg}.{x}.api", f"    {pkg}.{x}.servicios", f"    {pkg}.{x}.datos", ""]
        out += ["[importlinter:contract:servicios-independientes]", "name = Los servicios no importan codigo interno de otros",
                "type = independence", "modules ="] + [f"    {pkg}.{x}" for x in d["dominios"]] + [""]
        return "\n".join(out)
    tiene_datos = est == "monolito" or bool(d["datos"])
    capas = [f"{pkg}.ui", f"{pkg}.servicios"] + ([f"{pkg}.datos"] if tiene_datos else []) + [f"{pkg}.config"]
    out += ["[importlinter:contract:capas]", "name = Capas: ui -> servicios -> datos -> config", "type = layers", "layers ="]
    out += [f"    {c}" for c in capas] + [""]
    if tiene_datos:
        out += ["[importlinter:contract:ui-no-salta-servicios]", "name = La ui no habla con la capa de datos",
                "type = forbidden", "source_modules =", f"    {pkg}.ui", "forbidden_modules =", f"    {pkg}.datos", ""]
    if est == "monolito" and len(d["dominios"]) > 1:
        for capa in ("servicios", "datos"):
            out += [f"[importlinter:contract:dominios-{capa}]", f"name = Dominios independientes en {capa}",
                    "type = independence", "modules ="]
            out += [f"    {pkg}.{capa}.{x}" for x in d["dominios"]] + [""]
    return "\n".join(out)


def contrato_js_nuevo(d: dict) -> str:
    reglas = [
        ("sin-circulares", "Sin dependencias circulares", "{}", "{ circular: true }"),
        ("ui-no-datos", "La ui no habla con datos: pasa por servicios", "{ path: '^src/ui' }", "{ path: '^src/datos' }"),
        ("servicios-no-ui", "Servicios no dependen de la ui", "{ path: '^src/servicios' }", "{ path: '^src/ui' }"),
        ("datos-no-arriba", "Datos no dependen de servicios ni ui", "{ path: '^src/datos' }", "{ path: '^src/(servicios|ui)' }"),
        ("config-aislada", "config no depende de nada del proyecto", "{ path: '^src/config' }", "{ path: '^src/(ui|servicios|datos)' }"),
    ]
    doms = d["dominios"]
    if len(doms) > 1:
        for a in doms:
            for b in doms:
                if a != b:
                    reglas.append((f"{a}-no-{b}", f"El dominio {a} no importa el dominio {b}",
                                   f"{{ path: '^src/(servicios|datos)/{a}/' }}", f"{{ path: '^src/(servicios|datos)/{b}/' }}"))
    cuerpo = ",\n".join(f"    {{ name: '{n}', comment: '{c}', severity: 'error', from: {f}, to: {t} }}" for n, c, f, t in reglas)
    return ("// Generado por arquitectura.py. Comprobar con: npx depcruise --config .dependency-cruiser.cjs src\n"
            "/** @type {import('dependency-cruiser').IConfiguration} */\nmodule.exports = {\n  forbidden: [\n"
            + cuerpo + "\n  ],\n  options: { doNotFollow: { path: 'node_modules' }, tsPreCompilationDeps: true }\n};\n")


def detectar_paquete(carpeta: Path, nombre: str | None) -> str:
    if nombre:
        return _ident(nombre)
    if carpeta.exists():
        for p in sorted(carpeta.iterdir()):
            if (p.is_dir() and p.name not in _grafo.IGNORAR_DIRS and p.name not in _grafo.DIRS_TEST
                    and (p / "__init__.py").exists()):
                return p.name
    src = carpeta / "src"
    if src.is_dir():
        for p in sorted(src.iterdir()):
            if p.is_dir() and (p / "__init__.py").exists():
                return p.name
    return _ident(carpeta.name)


def detectar_lenguaje(carpeta: Path) -> str:
    if (carpeta / "package.json").exists():
        return "ts" if (carpeta / "tsconfig.json").exists() else "js"
    return "python"


def modo_nuevo(args) -> int:
    carpeta = Path(args.carpeta).resolve()
    carpeta.mkdir(parents=True, exist_ok=True)
    r: dict = {}
    if args.respuestas:
        r = json.loads(Path(args.respuestas).read_text(encoding="utf-8"))
    for k in PREGUNTAS:
        v = getattr(args, k, None)
        if v is not None:
            r[k] = v
    leng = args.lenguaje or detectar_lenguaje(carpeta)
    nombre = args.nombre or carpeta.name
    pkg = detectar_paquete(carpeta, args.nombre)
    d = decidir(r)
    md, acc_md = escribir_adr(carpeta, TITULOS[d["estrategia"]], cuerpo_nuevo(d, r, pkg, nombre, leng), args.forzar)
    if leng == "python":
        cnt, acc_c = escribir_contrato(carpeta, ".importlinter", contrato_python_nuevo(d, pkg), args.forzar)
    else:
        cnt, acc_c = escribir_contrato(carpeta, ".dependency-cruiser.cjs", contrato_js_nuevo(d), args.forzar)
    print(f"Arquitectura elegida: {TITULOS[d['estrategia']]}")
    for x in d["razones"]:
        print(f"  - {x}")
    print(f"ARQUITECTURA.md: {md}  [{acc_md}]")
    print(f"Contrato de capas: {cnt}  [{acc_c}]")
    if d["faltan"]:
        print(f"Preguntas sin responder: {len(d['faltan'])} (estan en ARQUITECTURA.md)")
    return 0


# --------------------------------------------------------------------------- MODO EXISTENTE
def capa_de(modulo: str) -> tuple[str | None, str | None]:
    """(capa, prefijo del modulo que la identifica) segun el nombre de carpeta o archivo."""
    partes = modulo.split(".")
    for i, p in enumerate(partes):
        for capa, nombres in SINONIMOS.items():
            if p.lower() in nombres:
                return capa, ".".join(partes[:i + 1])
        if RX_NOMBRE_UI.match(p):
            return "ui", ".".join(partes[:i + 1])
    return None, None


def capa_mod(info: dict, m: str) -> str | None:
    return info["capa_mod"].get(m, (None, None))[0]


FRAMEWORKS = [("Flet", r"^\s*(?:import|from)\s+flet\b"), ("FastAPI", r"^\s*(?:import|from)\s+fastapi\b"),
              ("Flask", r"^\s*(?:import|from)\s+flask\b"), ("Django", r"^\s*(?:import|from)\s+django\b"),
              ("Streamlit", r"^\s*(?:import|from)\s+streamlit\b"), ("Kivy", r"^\s*(?:import|from)\s+kivy\b"),
              ("PyQt/PySide", r"^\s*(?:import|from)\s+(?:PyQt\d|PySide\d)"), ("Tkinter", r"^\s*(?:import|from)\s+tkinter\b")]
RX_ENTORNO = re.compile(r"os\.environ|os\.getenv|load_dotenv|dotenv_values")
RX_DB_IMPORT = re.compile(r"^\s*(?:import|from)\s+(sqlite3|sqlalchemy|psycopg2?|pymysql|pymongo|supabase|firebase_admin|peewee|tortoise|asyncpg|mysql)\b", re.M)
RX_SQL = re.compile(r"(?i)\b(select\s.+\sfrom|insert\s+into|update\s+\w+\s+set|delete\s+from|create\s+table)\b")
SENSIBLES = [re.compile(r"^\.env(\..+)?$"), re.compile(r".*\.pem$"), re.compile(r"^credentials.*\.json$"),
             re.compile(r"^service[-_]account.*\.json$"), re.compile(r".*\.(db|sqlite3?)$")]
EJEMPLO_ENV = {".env.example", ".env.sample", ".env.template"}


def diagnosticar(carpeta: Path) -> dict:
    g = _grafo.construir(carpeta)
    info: dict = {"grafo": g, "capas": {}, "lineas": {}, "entorno": [], "db": [], "sql": [], "frameworks": [],
                  "sensibles": [], "gitignore_env": False, "tests": False, "viol": [], "saltos": [],
                  "capa_mod": {}, "flet": set(), "carpetas_sin_capa": []}
    for m, p in g.modulos.items():
        txt = p.read_text(encoding="utf-8", errors="ignore")
        rel = p.relative_to(carpeta).as_posix()
        capa, pref = capa_de(m)
        # por contenido, solo dentro de carpetas (un main.py suelto es el arranque, no una capa)
        if capa is None and "." in m and RX_CONTENIDO_UI.search(txt):
            capa, pref = "ui", m
        info["capa_mod"][m] = (capa, pref)
        if RX_IMPORTA_FLET.search(txt):
            info["flet"].add(m)
        if capa is None and "." in m:
            carpeta_m = m if p.name == "__init__.py" else m.rsplit(".", 1)[0]
            if carpeta_m.replace(".", "/") not in info["carpetas_sin_capa"]:
                info["carpetas_sin_capa"].append(carpeta_m.replace(".", "/"))
        info["lineas"][m] = txt.count("\n") + 1
        info["capas"].setdefault(capa or "(sin capa)", []).append(m)
        if RX_ENTORNO.search(txt):
            info["entorno"].append((rel, capa))
        if RX_DB_IMPORT.search(txt):
            info["db"].append((rel, capa))
        if RX_SQL.search(txt) and re.search(r"execute|cursor|query", txt):
            info["sql"].append((rel, capa))
        for nom, rx in FRAMEWORKS:
            if re.search(rx, txt, re.M) and nom not in info["frameworks"]:
                info["frameworks"].append(nom)
    for dp, dns, fns in os.walk(carpeta):
        dns[:] = [x for x in dns if x not in _grafo.IGNORAR_DIRS]
        if any(x in _grafo.DIRS_TEST for x in dns):
            info["tests"] = True
        for fn in fns:
            if fn in EJEMPLO_ENV:
                continue
            if any(rx.match(fn) for rx in SENSIBLES):
                info["sensibles"].append((Path(dp) / fn).relative_to(carpeta).as_posix())
            if fn.startswith("test_") and fn.endswith(".py"):
                info["tests"] = True
    gi = carpeta / ".gitignore"
    if gi.exists():
        info["gitignore_env"] = bool(re.search(r"^\s*/?\.env", gi.read_text(encoding="utf-8", errors="ignore"), re.M))
    for fn in ("package.json", "requirements.txt"):
        f = carpeta / fn
        if f.exists():
            t = f.read_text(encoding="utf-8", errors="ignore").lower()
            for nom, clave in (("Flet", "flet"), ("FastAPI", "fastapi"), ("Flask", "flask"), ("Django", "django"),
                               ("Express", "express"), ("React", "react"), ("Vue", "vue")):
                if re.search(r"(?<![a-z])" + clave + r"(?![a-z])", t) and nom not in info["frameworks"]:
                    info["frameworks"].append(nom)
    pres = [c for c in ORDEN if c in info["capas"]]
    info["presentes"] = pres
    vistos: set = set()
    cm = info["capa_mod"]
    for src, tgt, rel, ln in g.imports:
        (cs, ps), (ct, pt) = cm.get(src, (None, None)), cm.get(tgt, (None, None))
        if cs in ORDEN and ct in ORDEN and (src, tgt) not in vistos:
            # una capa inferior importa una superior, o dos carpetas hermanas de la misma capa (api y ui_flet) se importan
            if ORDEN.index(cs) > ORDEN.index(ct) or (cs == ct and ps != pt):
                vistos.add((src, tgt))
                info["viol"].append((src, tgt, rel, ln))
    vistos = set()
    if all(c in pres for c in ("ui", "servicios", "datos")):
        for src, tgt, rel, ln in g.imports:
            if capa_mod(info, src) == "ui" and capa_mod(info, tgt) == "datos" and (src, tgt) not in vistos:
                vistos.add((src, tgt))
                info["saltos"].append((src, tgt, rel, ln))
    return info


def prefijos_capa(info: dict, capa: str) -> list[str]:
    ps = set()
    for m in info["capas"].get(capa, []):
        c, pref = info["capa_mod"][m]
        if c == capa:
            ps.add(pref)
    return sorted(ps)


def contrato_existente(info: dict) -> str:
    pres = info["presentes"]
    g = info["grafo"]
    raices = g.raices()
    for c in pres:  # un archivo suelto (config.py) que es una capa tambien es raiz para import-linter
        for p in prefijos_capa(info, c):
            if p.split(".")[0] not in raices and p.split(".")[0] in g.modulos:
                raices.append(p.split(".")[0])
    out = ["# Generado por arquitectura.py --existente: capas inferidas de las carpetas REALES del proyecto.",
           "# Las dependencias que ya incumplian al generarlo estan en ignore_imports (deuda conocida):",
           "# no se arreglan ahora, pero el revisor avisa si aparece una NUEVA.",
           "[importlinter]", "root_packages ="]
    out += [f"    {r}" for r in raices] or ["    # (sin paquetes: todo en archivos sueltos; no hay capas que vigilar)"]
    out.append("")
    if len(pres) >= 2:
        out += ["[importlinter:contract:capas]", "name = Capas inferidas: " + " -> ".join(pres), "type = layers", "layers ="]
        out += [f"    {' | '.join(prefijos_capa(info, c))}" for c in pres]
        if info["viol"]:
            out.append("ignore_imports =")
            out += [f"    {s} -> {t}" for s, t, _, _ in info["viol"]]
        out.append("")
    if all(c in pres for c in ("ui", "servicios", "datos")):
        out += ["[importlinter:contract:ui-no-salta-servicios]", "name = La ui no habla directamente con datos",
                "type = forbidden", "source_modules ="] + [f"    {p}" for p in prefijos_capa(info, "ui")]
        out += ["forbidden_modules ="] + [f"    {p}" for p in prefijos_capa(info, "datos")]
        if info["saltos"]:
            out.append("ignore_imports =")
            out += [f"    {s} -> {t}" for s, t, _, _ in info["saltos"]]
        out.append("")
    return "\n".join(out)


def _carpeta_panel(info: dict) -> tuple[str, str, str]:
    """Donde poner el panel admin con los nombres REALES del proyecto (ui_flet/admin, servicios/admin, datos/admin)."""
    def ruta(capa, defecto, preferidas=()):
        ps = prefijos_capa(info, capa)
        for p in ps:
            if p in preferidas:
                return p.replace(".", "/")
        return (ps[0] if ps else defecto).replace(".", "/")
    con_flet = [p for p in prefijos_capa(info, "ui") if any(_grafo.pertenece(m, p) for m in info["flet"])]
    return ruta("ui", "ui", con_flet), ruta("servicios", "servicios"), ruta("datos", "datos")


def recomendaciones(info: dict) -> list[tuple[str, str, str]]:
    rec: list[tuple[str, str, str]] = []
    pres, g = info["presentes"], info["grafo"]
    sens_sin = [s for s in info["sensibles"] if not info["gitignore_env"] and not s.endswith((".db", ".sqlite", ".sqlite3"))]
    if sens_sin:
        rec.append(("alta", f"Ficheros sensibles sin proteger por .gitignore: {', '.join(sens_sin[:5])}.",
                    "un .env o una clave en el repo acaba publicada; anadirlos a .gitignore y rotar las claves si ya se subieron."))
    if info["saltos"]:
        rec.append(("alta", f"{len(info['saltos'])} modulo(s) de presentacion (vistas, api) importan la capa de datos saltandose servicios.",
                    "ahi se cuelan los permisos olvidados; en lo nuevo (panel admin) pasar siempre por servicios, lo viejo queda como deuda."))
    ui_sql = [f for f, c in info["sql"] if c == "ui"]  # (capa de presentacion)
    if ui_sql:
        rec.append(("alta", f"Hay SQL o acceso a base de datos dentro de la ui: {', '.join(ui_sql[:4])}.",
                    "la autorizacion no puede vivir en el cliente Flet; mover esas consultas a datos y llamarlas desde servicios."))
    grandes = [m for m, n in info["lineas"].items() if n > 400]
    if grandes:
        rec.append(("media", f"Archivos muy grandes que mezclan responsabilidades: {', '.join(grandes[:4])}.",
                    "cuesta revisarlos y ahi se esconden los fallos; no hace falta partirlos ya, solo no meter codigo nuevo en ellos."))
    if "servicios" not in pres:
        rec.append(("alta" if info["db"] or info["sql"] else "media", "No hay capa de servicios (reglas de negocio y permisos).",
                    "el panel administrativo necesita un sitio donde comprobar permisos: crear `servicios/` y empezar por lo nuevo."))
    if len(info["entorno"]) > 2:
        rec.append(("media", f"La configuracion y el entorno se leen en {len(info['entorno'])} archivos distintos.",
                    "centralizar en un modulo `config` para que las credenciales entren por un unico sitio (Twelve-Factor)."))
    if not info["tests"]:
        rec.append(("media", "No hay tests.", "antes del panel admin, al menos tests de permisos con dos usuarios (A no ve lo de B)."))
    ui_p, srv_p, dat_p = _carpeta_panel(info)
    rec.append(("media", f"Panel administrativo nuevo: ubicarlo como `{ui_p}/admin/` + `{srv_p}/admin...` + `{dat_p}/admin...`.",
                "asi cumple las capas desde el primer dia y el revisor no suma deuda."))
    rec.append(("baja", "Pasar lint-imports (import-linter) a pre-commit o CI.", "para que las capas las haga cumplir una herramienta."))
    if info["carpetas_sin_capa"]:
        rec.append(("baja", f"Hay modulos en carpetas sin capa clara: {', '.join(f'`{c}/`' for c in info['carpetas_sin_capa'][:6])}.",
                    "decidir a que capa pertenecen cuando se toquen."))
    orden = {"alta": 0, "media": 1, "baja": 2}
    return sorted(rec, key=lambda x: orden[x[0]])


def cuerpo_existente(info: dict, carpeta: Path) -> str:
    g, pres = info["grafo"], info["presentes"]
    lineas = sum(info["lineas"].values())
    fw = ", ".join(info["frameworks"]) or "no detectado"
    t = ["| Capa detectada | Carpetas / modulos | Archivos | Lineas |", "|---|---|---|---|"]
    for c in ORDEN + ["(sin capa)"]:
        ms = info["capas"].get(c)
        if ms:
            pref = prefijos_capa(info, c) if c != "(sin capa)" else sorted({m.split(".")[0] for m in ms})
            t.append(f"| {c} | {', '.join(f'`{p}`' for p in pref[:6])} | {len(ms)} | {sum(info['lineas'][m] for m in ms)} |")
    cols = [c for c in ORDEN + ["(sin capa)"] if c in info["capas"]]
    cnt: dict = {}
    for src, tgt, _, _ in g.imports:
        a, b = capa_mod(info, src) or "(sin capa)", capa_mod(info, tgt) or "(sin capa)"
        if a != b:
            cnt[(a, b)] = cnt.get((a, b), 0) + 1
    m = ["| quien importa \\ a quien | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    for a in cols:
        m.append(f"| {a} | " + " | ".join(str(cnt.get((a, b), "") or ("-" if a == b else "")) for b in cols) + " |")
    deuda = ([f"- `{s}` -> `{tg}` ({rel}:{ln}): " + ("dos carpetas hermanas de la misma capa se importan (deben ser independientes)"
                                                   if capa_mod(info, s) == capa_mod(info, tg) else "una capa inferior importa una superior")
              for s, tg, rel, ln in info["viol"]]
             + [f"- `{s}` -> `{tg}` ({rel}:{ln}): la ui salta servicios y va a datos" for s, tg, rel, ln in info["saltos"]]) \
        or ["- Ninguna: las capas detectadas se respetan."]
    sens = [f"- Archivo sensible: `{s}`" + ("" if info["gitignore_env"] or s.endswith((".db", ".sqlite", ".sqlite3")) else "  (SIN .gitignore para .env)")
            for s in info["sensibles"]] or ["- No hay .env ni ficheros de credenciales en la carpeta."]
    sens += [f"- Lee entorno / credenciales: `{f}`" + (f" (capa {c})" if c else "") for f, c in info["entorno"][:12]]
    dat = [f"- Acceso a datos (libreria): `{f}`" + (f" (capa {c})" if c else "") for f, c in info["db"][:12]] \
        + [f"- SQL en el codigo: `{f}`" + (f" (capa {c})" if c else "") for f, c in info["sql"][:12]]
    rec = recomendaciones(info)
    rt = []
    for prio in ("alta", "media", "baja"):
        items = [x for x in rec if x[0] == prio]
        if items:
            rt.append(f"**Prioridad {prio}**\n\n" + "\n".join(f"- {q} Por que: {p}" for _, q, p in items))
    faltan = ["Quien mantiene el proyecto y donde se despliega (no se puede deducir del codigo).",
              "Que roles tendra el panel administrativo y que datos podra ver o cambiar cada uno."]
    return "\n\n".join([
        f"- Estado: propuesta (descriptiva: no cambia ni reorganiza nada)\n- Fecha: {_hoy()}\n- Proyecto: {carpeta.name}",
        f"### Contexto\n\nProyecto ya empezado: {len(g.modulos)} modulos Python, {lineas} lineas. Framework: {fw}. "
        f"Capas reconocidas por el nombre de carpeta o por lo que importan (ui = presentacion: vistas, api, rutas, cli...): "
        f"{', '.join(pres) or 'ninguna (todo en archivos sueltos)'}.",
        "### Decision\n\nVamos a **documentar el estado actual tal como esta**, a generar un contrato de capas que acepta lo que ya existe "
        "como deuda conocida y a vigilar solo que NO aparezcan dependencias nuevas que rompan las capas. No se reorganiza nada ahora.",
        "### Consecuencias\n\n- Lo nuevo (por ejemplo el panel administrativo) se construye ya respetando las capas.\n"
        "- La deuda conocida queda visible y se puede ir pagando cuando se toque cada archivo.\n"
        "- Si se arregla una dependencia vieja, hay que quitarla de `ignore_imports` en `.importlinter`.",
        "### Capas y modulos detectados\n\n" + "\n".join(t),
        "### Quien importa a quien (numero de imports entre capas)\n\n" + "\n".join(m),
        "### Deuda conocida (dependencias que ya incumplen)\n\n" + "\n".join(deuda),
        "### Donde estan los datos sensibles y las credenciales hoy\n\n" + "\n".join(sens),
        "### Acceso a datos hoy\n\n" + ("\n".join(dat) or "- No se detecta acceso a base de datos en el codigo Python."),
        "### Recomendaciones (priorizadas)\n\n" + "\n\n".join(rt),
        "### Preguntas sin responder\n\n" + "\n".join(f"- {x}" for x in faltan)]) + "\n"


def modo_existente(args) -> int:
    carpeta = Path(args.carpeta).resolve()
    if not carpeta.is_dir():
        print(f"No existe la carpeta {carpeta}")
        return 2
    info = diagnosticar(carpeta)
    md, acc_md = escribir_adr(carpeta, "estado actual (diagnostico)", cuerpo_existente(info, carpeta), args.forzar)
    cnt, acc_c = escribir_contrato(carpeta, ".importlinter", contrato_existente(info), args.forzar)
    rec = recomendaciones(info)
    print(f"Diagnostico de {carpeta.name}: capas {', '.join(info['presentes']) or 'ninguna'}; "
          f"framework {', '.join(info['frameworks']) or 'no detectado'}")
    print(f"  deuda conocida: {len(info['viol']) + len(info['saltos'])} dependencias; recomendaciones: "
          f"{sum(1 for x in rec if x[0] == 'alta')} alta, {sum(1 for x in rec if x[0] == 'media')} media, "
          f"{sum(1 for x in rec if x[0] == 'baja')} baja")
    print(f"ARQUITECTURA.md: {md}  [{acc_md}]")
    print(f"Contrato de capas: {cnt}  [{acc_c}]")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Elige y documenta la arquitectura (ADR + contrato de capas).")
    ap.add_argument("carpeta")
    ap.add_argument("--existente", action="store_true", help="modo diagnostico de un proyecto ya empezado")
    ap.add_argument("--respuestas")
    ap.add_argument("--nombre")
    ap.add_argument("--lenguaje", choices=["python", "js", "ts"])
    ap.add_argument("--forzar", action="store_true")
    for k in PREGUNTAS:
        ap.add_argument("--" + k.replace("_", "-"), dest=k, default=None)
    args = ap.parse_args(argv)
    return modo_existente(args) if args.existente else modo_nuevo(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    sys.exit(main())
