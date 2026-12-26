"""22/12 (Claude, OK del usuario): validador de los perfiles de subagente (config/agents/*.md). Solo libreria estandar.

Un nombre de herramienta mal escrito en `tools` puede colgar el subagente: se comprueba contra los nombres vistos en
tool_calls de transcripts reales. Las herramientas de escritura dan AVISO; los errores dan salida 1.

El modelo de cada perfil sale de perfiles_modelos.json (hay que pasarlo como `Model` en invoke_subagent).

CLI: python nova_perfiles.py validar [carpeta]   # por defecto <.gemini>/config/agents
     python nova_perfiles.py modelo <perfil>     # imprime su modelo
     python nova_perfiles.py encargo <archivo>   # dice que campos faltan (salida 1)
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

CARPETA = Path(__file__).resolve().parent.parent / "config" / "agents"
TABLA = Path(__file__).resolve().parent / "perfiles_modelos.json"
SIN_MODELO = frozenset(("asesor",))  # fuera de la cuadrilla: no necesita estar en la tabla
# Campos del encargo (sin tildes). "Guia a leer" es opcional: no se exige.
CAMPOS_ENCARGO = ("Objetivo", "Archivos permitidos", "Herramientas", "Como se comprueba", "Que no se toca",
                  "Ruta del informe")
OPCIONALES_ENCARGO = ("Guia a leer",)
OBLIGATORIOS = ("name", "description", "subagent", "tools")
# Al ver una herramienta nueva en un transcript real, se anade aqui.
CONOCIDAS = frozenset((
    "read_file", "run_command", "edit_file", "write_file", "search_web", "send_message", "manage_task",
    "invoke_subagent", "define_subagent", "manage_subagents", "schedule", "generate_image", "call_mcp_tool",
    "list_resources", "read_resource", "update_steps", "update_focus", "ask_question", "webview_browser",
    "search_marketplace", "list_plugin_accounts",
))
ESCRITURA = frozenset(("run_command", "edit_file", "write_file", "define_subagent"))


def cabecera(texto: str) -> dict | None:
    """Frontmatter minimo: `clave: valor`, `clave: [a, b]` y listas con guiones. None si no hay cabecera cerrada."""
    lineas = texto.lstrip("\ufeff").splitlines()
    if not lineas or lineas[0].strip() != "---":
        return None
    datos: dict = {}
    clave = ""
    for linea in lineas[1:]:
        if linea.strip() == "---":
            return datos
        item = re.match(r"^\s+-\s+(.*)$", linea)
        if item and clave:
            if not isinstance(datos[clave], list):
                datos[clave] = []
            datos[clave].append(item.group(1).strip().strip("\"'"))
            continue
        par = re.match(r"^([A-Za-z_]\w*)\s*:\s*(.*)$", linea)
        if not par:
            continue
        clave, valor = par.group(1), par.group(2).strip()
        if valor.startswith("[") and valor.endswith("]"):
            datos[clave] = [v.strip().strip("\"'") for v in valor[1:-1].split(",") if v.strip()]
        else:
            datos[clave] = valor.strip("\"'")
    return None


def modelos(tabla: Path | None = None) -> dict:
    """Tabla perfil -> modelo. {} si no se puede leer."""
    try:
        datos = json.loads((tabla or TABLA).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def _llano(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if not unicodedata.combining(c)).lower()


def faltan_en_encargo(texto: str) -> list[str]:
    """Campos obligatorios que faltan, estan vacios o siguen con el <hueco> de la plantilla.

    Formato: `Campo: valor` (admite vinetas, # y **); el valor puede seguir en las lineas de debajo.
    """
    nombres = {_llano(c): c for c in CAMPOS_ENCARGO + OPCIONALES_ENCARGO}
    patron = re.compile(r"^[\s#>*-]*(%s)\s*\**\s*(?::\**(.*))?$" % "|".join(nombres))
    valores: dict = {}
    actual = ""
    for linea in texto.lstrip("\ufeff").splitlines():
        m = patron.match(_llano(linea))
        if m and (m.group(2) is not None or linea.lstrip().startswith("#")):
            actual = nombres[m.group(1)]
            valores[actual] = m.group(2) or ""
        elif actual:
            valores[actual] += "\n" + linea
    return [c for c in CAMPOS_ENCARGO
            if not re.sub(r"<[^<>\n]*>", "", valores.get(c, "")).strip(" \t\n*-")]


def encargo(ruta: Path) -> int:
    try:
        faltan = faltan_en_encargo(ruta.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError) as e:
        print(f"ERROR no se puede leer el encargo: {e}")
        return 1
    if faltan:
        print("FALTA en el encargo: " + ", ".join(faltan))
        return 1
    print("OK encargo completo")
    return 0


def revisar(ruta: Path) -> tuple[list[str], list[str]]:
    """(errores, avisos) de un perfil."""
    try:
        datos = cabecera(ruta.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as e:
        return [f"no se puede leer: {e}"], []
    if datos is None:
        return ["sin cabecera --- ... ---"], []
    errores = [f"falta el campo '{c}'" for c in OBLIGATORIOS if not datos.get(c)]
    avisos: list[str] = []
    if datos.get("name") and datos["name"] != ruta.stem:
        errores.append(f"name '{datos['name']}' no coincide con el archivo '{ruta.stem}'")
    herramientas = datos.get("tools") or []
    if not isinstance(herramientas, list):
        errores.append("tools debe ser una lista")
        herramientas = []
    for h in herramientas:
        if h not in CONOCIDAS:
            errores.append(f"herramienta desconocida '{h}'")
    if ruta.stem not in SIN_MODELO and not modelos().get(ruta.stem):
        errores.append(f"'{ruta.stem}' no tiene modelo en {TABLA.name}")
    escribe = [h for h in herramientas if h in ESCRITURA]
    if escribe:
        avisos.append("lleva herramientas de escritura: " + ", ".join(escribe))
    return errores, avisos


def validar(carpeta: Path = CARPETA) -> int:
    perfiles = sorted(carpeta.glob("*.md"))
    if not perfiles:
        print(f"ERROR no hay perfiles en {carpeta}")
        return 1
    malos = 0
    for ruta in perfiles:
        errores, avisos = revisar(ruta)
        malos += bool(errores)
        for e in errores:
            print(f"ERROR {ruta.name}: {e}")
        for a in avisos:
            print(f"AVISO {ruta.name}: {a}")
        if not errores:
            print(f"OK    {ruta.name}")
    print(f"{len(perfiles)} perfiles, {malos} con errores")
    return 1 if malos else 0


def main(args: list[str]) -> int:
    if args[:1] == ["validar"]:
        return validar(Path(args[1]) if len(args) > 1 else CARPETA)
    if args[:1] == ["modelo"] and len(args) == 2:
        nombre = modelos().get(args[1])
        print(nombre or f"ERROR '{args[1]}' no tiene modelo en {TABLA.name}")
        return 0 if nombre else 1
    if args[:1] == ["encargo"] and len(args) == 2:
        return encargo(Path(args[1]))
    print("uso: python nova_perfiles.py validar [carpeta] | modelo <perfil> | encargo <archivo>")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
