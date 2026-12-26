#!/usr/bin/env python3
"""Compila una especificacion JSON limpia en codigo Python bpy para Geometry Nodes (Blender 5.x).

Inspirado en el patron JSON-a-nodos (akillness/jeo-skills, EL4CTEO/blender-skills) para evitar
errores de boilerplate en bpy.data.node_groups al trabajar con Blender MCP.

Que valida y que NO valida:
  - La validacion previa (validar_grafo) solo comprueba la estructura: ids unicos, tipo presente y
    que los enlaces apunten a ids existentes. NO sabe si un tipo de nodo o un socket existen en Blender.
  - La verificacion real es --verificar-blender: ejecuta el script en Blender sin ventana y comprueba
    que todos los nodos, sockets y enlaces se crean, y evalua la malla resultante. Sale con codigo != 0
    si Blender falla.
  - El script generado ya envuelve cada nodo/socket con mensajes claros (que nodo, que socket).

Uso:
  <PYTHON> blender_gn_builder.py --entrada grafo.json [--salida script_gn.py]
  <PYTHON> blender_gn_builder.py --entrada grafo.json --salida script_gn.py --verificar-blender
  <PYTHON> blender_gn_builder.py --entrada grafo.json --verificar-blender "C:\\ruta\\blender.exe"
"""

from __future__ import annotations

import argparse
import json
import shutil
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path



def buscar_blender() -> str:
    """Ruta del programa de Blender: NOVA_BLENDER, PATH o la carpeta normal de cada sistema ('' si no esta)."""
    dicho = os.environ.get("NOVA_BLENDER", "").strip().strip('"')
    if dicho:
        return dicho
    en_path = shutil.which("blender")
    if en_path:
        return en_path
    if sys.platform == "win32":
        base = Path(os.environ.get("ProgramFiles") or "C:/Program Files") / "Blender Foundation"
        halladas = [p for p in base.glob("Blender */blender.exe") if p.is_file()]
    elif sys.platform == "darwin":
        apps = (Path("/Applications"), Path.home() / "Applications")
        halladas = [p for a in apps for p in a.glob("Blender*.app/Contents/MacOS/Blender") if p.is_file()]
    else:
        halladas = [p for p in (Path("/snap/bin/blender"), Path("/var/lib/flatpak/exports/bin/org.blender.Blender")) if p.is_file()]
    numeros = lambda p: [int(n) for n in re.findall(r"\d+", str(p))]  # noqa: E731 - la version mas alta
    return str(max(halladas, key=numeros)) if halladas else ""



def validar_grafo(spec: dict) -> list[str]:
    errores: list[str] = []
    if not spec.get("nombre_grupo"):
        errores.append("Falta 'nombre_grupo'.")
    nodos = spec.get("nodos")
    if not isinstance(nodos, list) or not nodos:
        errores.append("'nodos' debe ser una lista no vacia.")
        return errores
    ids = set()
    for i, nodo in enumerate(nodos):
        if not isinstance(nodo, dict):
            errores.append(f"Nodo #{i} debe ser un objeto JSON.")
            continue
        nid = nodo.get("id")
        tipo = nodo.get("tipo")
        if not nid or not tipo:
            errores.append(f"Nodo #{i} sin 'id' o 'tipo'.")
            continue
        if nid in ids:
            errores.append(f"ID de nodo duplicado: '{nid}'.")
        ids.add(nid)
    for j, enlace in enumerate(spec.get("enlaces", [])):
        if not isinstance(enlace, (list, tuple)) or len(enlace) != 4:
            errores.append(f"Enlace #{j} debe tener [origen_id, socket_out, destino_id, socket_in].")
            continue
        orig, _, dest, _ = enlace
        if orig not in ids:
            errores.append(f"Enlace #{j}: origen '{orig}' no existe en nodos.")
        if dest not in ids:
            errores.append(f"Enlace #{j}: destino '{dest}' no existe en nodos.")
    return errores


def generar_bpy(spec: dict) -> str:
    nombre_grupo = spec["nombre_grupo"]
    objeto = spec.get("objeto", "GN_Objeto")
    lineas = [
        "import bpy",
        "",
        f"NOMBRE_GRUPO = {nombre_grupo!r}",
        f"NOMBRE_OBJETO = {objeto!r}",
        "",
        "# Crear o limpiar grupo de Geometry Nodes",
        "ng = bpy.data.node_groups.get(NOMBRE_GRUPO)",
        "if ng is None:",
        "    ng = bpy.data.node_groups.new(NOMBRE_GRUPO, 'GeometryNodeTree')",
        "else:",
        "    ng.nodes.clear()",
        "    ng.links.clear()",
        "",
        "# Asegurar sockets Geometry de entrada y salida (Blender 4/5 interface API)",
        "if not any(it.in_out == 'INPUT' and it.name == 'Geometry' for it in ng.interface.items_tree):",
        "    ng.interface.new_socket(name='Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')",
        "if not any(it.in_out == 'OUTPUT' and it.name == 'Geometry' for it in ng.interface.items_tree):",
        "    ng.interface.new_socket(name='Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')",
        "",
        "",
        "def _nodo(tipo, nid):",
        "    try:",
        "        n = ng.nodes.new(tipo)",
        "    except Exception as e:",
        "        raise RuntimeError(f\"[gn] Nodo '{nid}': el tipo '{tipo}' no existe o no se pudo crear en esta version de Blender ({e})\") from e",
        "    n.name = nid",
        "    return n",
        "",
        "def _prop(n, nid, attr, val):",
        "    try:",
        "        setattr(n, attr, val)",
        "    except Exception as e:",
        "        raise RuntimeError(f\"[gn] Nodo '{nid}' ({n.bl_idname}): no se pudo poner la propiedad '{attr}'={val!r} ({e})\") from e",
        "",
        "def _entrada(n, nid, sock, val):",
        "    if sock not in n.inputs:",
        "        raise RuntimeError(f\"[gn] Nodo '{nid}' ({n.bl_idname}): no existe la entrada '{sock}'. Disponibles: {[s.name for s in n.inputs]}\")",
        "    try:",
        "        n.inputs[sock].default_value = val",
        "    except Exception as e:",
        "        raise RuntimeError(f\"[gn] Nodo '{nid}': valor no valido {val!r} para la entrada '{sock}' ({e})\") from e",
        "",
        "def _enlace(orig, s_out, dest, s_in):",
        "    a, b = nodos[orig], nodos[dest]",
        "    if s_out not in a.outputs:",
        "        raise RuntimeError(f\"[gn] Enlace {orig}.{s_out} -> {dest}.{s_in}: el nodo '{orig}' ({a.bl_idname}) no tiene la salida '{s_out}'. Disponibles: {[s.name for s in a.outputs]}\")",
        "    if s_in not in b.inputs:",
        "        raise RuntimeError(f\"[gn] Enlace {orig}.{s_out} -> {dest}.{s_in}: el nodo '{dest}' ({b.bl_idname}) no tiene la entrada '{s_in}'. Disponibles: {[s.name for s in b.inputs]}\")",
        "    ng.links.new(a.outputs[s_out], b.inputs[s_in])",
        "",
        "nodos = {}",
    ]
    for nodo in spec["nodos"]:
        nid = nodo["id"]
        tipo = nodo["tipo"]
        x, y = nodo.get("pos", [0, 0])
        lineas.append(f"n = _nodo({tipo!r}, {nid!r})")
        lineas.append(f"n.location = ({x}, {y})")
        for attr, val in nodo.get("props", {}).items():
            lineas.append(f"_prop(n, {nid!r}, {attr!r}, {val!r})")
        for sock, val in nodo.get("inputs", {}).items():
            lineas.append(f"_entrada(n, {nid!r}, {sock!r}, {val!r})")
        lineas.append(f"nodos[{nid!r}] = n")

    lineas.append("")
    lineas.append("# Enlaces entre nodos")
    for orig, s_out, dest, s_in in spec.get("enlaces", []):
        lineas.append(f"_enlace({orig!r}, {s_out!r}, {dest!r}, {s_in!r})")

    lineas.extend(
        [
            "",
            "# Asignar modificador al objeto destino (crea malla vacia si no existe)",
            "obj = bpy.data.objects.get(NOMBRE_OBJETO)",
            "if obj is None:",
            "    mesh = bpy.data.meshes.new(NOMBRE_OBJETO + '_Mesh')",
            "    obj = bpy.data.objects.new(NOMBRE_OBJETO, mesh)",
            "    bpy.context.collection.objects.link(obj)",
            "mod = obj.modifiers.get('GeometryNodes') or obj.modifiers.new('GeometryNodes', 'NODES')",
            "mod.node_group = ng",
            "print(f'[ok] Geometry Nodes {NOMBRE_GRUPO} aplicado a {obj.name}')",
        ]
    )
    return "\n".join(lineas) + "\n"


VERIFICACION = """
# --- Verificacion real (anadida por --verificar-blender) ---
_dg = bpy.context.evaluated_depsgraph_get()
_ev = obj.evaluated_get(_dg)
_me = _ev.to_mesh()
print(f'[verificado] nodos={len(ng.nodes)} enlaces={len(ng.links)} verts={len(_me.vertices)}')
_ev.to_mesh_clear()
"""


def verificar_en_blender(codigo: str, ruta_blender: str, salida: Path | None) -> int:
    """Ejecuta el script (+ comprobacion) en Blender sin ventana. Devuelve el codigo de salida."""
    exe = Path(ruta_blender or buscar_blender() or "blender")
    if not exe.is_file():
        print(f"[error] No se encuentra Blender ({exe}). Instalalo o pon su ruta en la variable NOVA_BLENDER.")
        return 2
    with tempfile.TemporaryDirectory(prefix="gn_verif_") as tmp:
        script = Path(tmp) / "gn_verif.py"
        script.write_text(codigo + VERIFICACION, encoding="utf-8")
        cmd = [str(exe), "-b", "--factory-startup", "--python-exit-code", "1", "--python", str(script)]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            print("[error] Blender no termino en 180 s.")
            return 3
    salida_txt = (res.stdout or "") + (res.stderr or "")
    lineas = [l for l in salida_txt.splitlines() if l.startswith(("[ok]", "[verificado]", "[gn]"))]
    verif = [l for l in lineas if l.startswith("[verificado]")]
    if res.returncode != 0 or not verif:
        print(f"[error] Blender fallo (codigo {res.returncode}). Salida relevante:")
        relevantes = [l for l in salida_txt.splitlines() if "[gn]" in l or "Error" in l or "error" in l]
        for l in (relevantes or salida_txt.splitlines()[-15:])[-15:]:
            print("  " + l)
        return res.returncode or 1
    for l in lineas:
        print(l)
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Compilador JSON -> Python bpy para Geometry Nodes.")
    parser.add_argument("--entrada", default="", help="Archivo JSON del grafo.")
    parser.add_argument("--donde", action="store_true", help="Dice donde esta Blender en este equipo y termina.")
    parser.add_argument("--salida", default="", help="Archivo .py de salida (opcional, stdout si se omite).")
    parser.add_argument(
        "--verificar-blender",
        nargs="?",
        const="",
        default=None,
        metavar="RUTA_BLENDER",
        help="Ejecuta el script en Blender sin ventana y comprueba nodos/enlaces/vertices (ruta opcional).",
    )
    args = parser.parse_args()

    if args.donde:
        ruta = buscar_blender()
        print(ruta or "[error] No se encuentra Blender: instalalo o pon su ruta en la variable NOVA_BLENDER.")
        raise SystemExit(0 if ruta else 2)
    if not args.entrada:
        parser.error("falta --entrada")
    spec = json.loads(Path(args.entrada).read_text(encoding="utf-8"))
    errores = validar_grafo(spec)
    if errores:
        for e in errores:
            print(f"[error] {e}")
        raise SystemExit(1)

    codigo = generar_bpy(spec)
    if args.salida:
        destino = Path(args.salida)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(codigo, encoding="utf-8")
        print(f"[ok] Script bpy generado en {destino} ({len(codigo.splitlines())} lineas)")
    elif args.verificar_blender is None:
        print(codigo)

    if args.verificar_blender is not None:
        raise SystemExit(verificar_en_blender(codigo, args.verificar_blender, None))


if __name__ == "__main__":
    main()
