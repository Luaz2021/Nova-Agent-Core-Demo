"""
KIT PREMIUM 3D · Estudio de Blender sin ventana (28/11/2026) · sale de la web "Altura" (cafeteria premium).
Coge UN modelo (.glb/.gltf/.obj/.fbx/.blend) y saca, con un estudio oscuro y calido (mesa de piedra, 3 luces de area,
camara con desenfoque):
  - <nombre>_4k.png         plano 3/4 en 4K (Cycles, GPU si hay)
  - <nombre>_cenital_4k.png  plano desde arriba en 4K
  - <nombre>_recorrido.mp4   video 1080p: la camara gira y baja (EEVEE, rapido) -> para la seccion "pelicula con scroll"
  - <nombre>.glb             el modelo listo para Three.js (escala aplicada, centrado, apoyado en el suelo)

Uso (PowerShell):
  "<BLENDER>" --background --python estudio_blender.py -- `
     <modelo> <carpeta_salida> [--nombre taza] [--fondo 0.03,0.02,0.015] [--muestras 160] [--sin-video] [--sin-4k]
     [--hdri <entorno.hdr|.exr>] [--hdri-fuerza 1.0]   (opcional: iluminacion de entorno, p. ej. de polyhaven_cli)

El modelo: modelalo por codigo (mira ejemplo_taza.py: torno + bmesh) o usa uno CC0 (Poly Haven, Sketchfab CC0).
Nada de primitivas sueltas (esfera = grano) en una web premium: eso es lo que hundio la web de Nova.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(args) < 2:
    print("Uso: blender --background --python estudio_blender.py -- <modelo> <carpeta_salida> [--nombre x]")
    sys.exit(2)
MODELO, SALIDA = Path(args[0]).resolve(), Path(args[1]).resolve()
SALIDA.mkdir(parents=True, exist_ok=True)


def opcion(nombre, defecto):
    return args[args.index(nombre) + 1] if nombre in args else defecto


NOMBRE = opcion("--nombre", MODELO.stem)
FONDO = tuple(float(x) for x in opcion("--fondo", "0.03,0.02,0.015").split(","))
MUESTRAS = int(opcion("--muestras", "160"))
HDRI = Path(opcion("--hdri", "")).resolve() if "--hdri" in args else None  # opcional
HDRI_FUERZA = float(opcion("--hdri-fuerza", "1.0"))

# ---- cargar el modelo
if MODELO.suffix.lower() == ".blend":
    bpy.ops.wm.open_mainfile(filepath=str(MODELO))
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = MODELO.suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(MODELO))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(MODELO))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(MODELO))
    else:
        print(f"[ESTUDIO] formato no soportado: {ext}")
        sys.exit(2)
escena = bpy.context.scene
mallas = [o for o in escena.objects if o.type == "MESH"]
if not mallas:
    print("[ESTUDIO] el modelo no tiene mallas")
    sys.exit(1)

# ---- normalizar: alto 1, centrado en X/Y, apoyado en Z=0 (asi la camara y las luces valen para cualquier objeto)
bpy.context.view_layer.update()
esquinas = [o.matrix_world @ Vector(c) for o in mallas for c in o.bound_box]
mn = Vector((min(v.x for v in esquinas), min(v.y for v in esquinas), min(v.z for v in esquinas)))
mx = Vector((max(v.x for v in esquinas), max(v.y for v in esquinas), max(v.z for v in esquinas)))
escala = 1.0 / max(mx.z - mn.z, (mx.x - mn.x) * 0.6, (mx.y - mn.y) * 0.6, 1e-6)
raiz = bpy.data.objects.new("Raiz", None)
escena.collection.objects.link(raiz)
for o in escena.objects:
    if o.parent is None and o is not raiz and o.type in ("MESH", "EMPTY"):
        o.parent = raiz
raiz.location = (-(mn.x + mx.x) / 2 * escala, -(mn.y + mx.y) / 2 * escala, -mn.z * escala)
raiz.scale = (escala,) * 3
bpy.context.view_layer.update()
ALTO = (mx.z - mn.z) * escala
ANCHO = max(mx.x - mn.x, mx.y - mn.y) * escala

# ---- exportar el glb para la web (antes de anadir mesa, luces y camara)
bpy.ops.object.select_all(action="DESELECT")
for o in mallas:
    o.select_set(True)
bpy.context.view_layer.objects.active = mallas[0]
bpy.ops.export_scene.gltf(filepath=str(SALIDA / f"{NOMBRE}.glb"), export_format="GLB", use_selection=True, export_apply=True)
print(f"[ESTUDIO] glb: {SALIDA / f'{NOMBRE}.glb'}  (alto {ALTO:.2f}, ancho {ANCHO:.2f})")


def material(nombre, color, rugosidad):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rugosidad
    return m


# ---- estudio: fondo, mesa de piedra oscura, 3 luces de area apuntando al centro, camara con desenfoque
mundo = bpy.data.worlds.new("Mundo")
escena.world = mundo
mundo.use_nodes = True
mundo.node_tree.nodes["Background"].inputs[0].default_value = (*FONDO, 1)
if HDRI is not None:  # opcional: HDRI de entorno (no cambia nada si no se pasa --hdri)
    if not HDRI.is_file():
        print(f"[ESTUDIO] HDRI no encontrado: {HDRI}")
        sys.exit(2)
    ntw = mundo.node_tree
    env = ntw.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(HDRI))
    fondo_nodo = ntw.nodes["Background"]
    ntw.links.new(env.outputs["Color"], fondo_nodo.inputs["Color"])
    fondo_nodo.inputs["Strength"].default_value = HDRI_FUERZA
    print(f"[ESTUDIO] HDRI de entorno: {HDRI}")
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.001))
bpy.context.active_object.data.materials.append(material("Piedra", (0.018, 0.014, 0.012), 0.6))
bpy.ops.object.empty_add(location=(0, 0, ALTO * 0.55))
centro = bpy.context.active_object
d = max(ALTO, ANCHO * 0.55)  # distancia de camara y luces segun el tamano (objetos anchos: plato, coche)
for loc, energia, tam, color in (((-3.5 * d, -2.5 * d, 3.0 * d), 1400 * d * d, 2.0 * d, (1.0, 0.8, 0.58)),
                                 ((3.0 * d, 1.5 * d, 2.0 * d), 260 * d * d, 2.5 * d, (0.7, 0.78, 1.0)),
                                 ((0.5 * d, 3.5 * d, 1.2 * d), 500 * d * d, 1.5 * d, (1.0, 0.85, 0.7))):
    bpy.ops.object.light_add(type="AREA", location=loc)
    luz = bpy.context.active_object
    luz.data.energy, luz.data.size, luz.data.color = energia, tam, color
    luz.constraints.new("TRACK_TO").target = centro
bpy.ops.object.camera_add(location=(3.4 * d, -4.2 * d, 2.0 * d))
cam = bpy.context.active_object
escena.camera = cam
cam.data.lens = 55
cam.data.dof.use_dof = True
cam.data.dof.focus_object = centro
cam.data.dof.aperture_fstop = 2.2
cam.constraints.new("TRACK_TO").target = centro
escena.view_settings.view_transform = "AgX"

if "--sin-4k" not in args:
    escena.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for dev in prefs.devices:
            dev.use = True
        escena.cycles.device = "GPU"
    except Exception:  # noqa: BLE001 - sin GPU: CPU
        pass
    escena.cycles.samples = MUESTRAS
    escena.cycles.use_denoising = True
    escena.render.resolution_x, escena.render.resolution_y = 3840, 2160
    escena.render.filepath = str(SALIDA / f"{NOMBRE}_4k.png")
    bpy.ops.render.render(write_still=True)
    cam.data.lens = 50
    # cenital: que el objeto quepa en el alto del 16:9 (sensor 36 mm -> 20,25 mm en vertical) con margen
    alto_cam = max(3.4 * d, ALTO + ANCHO * 1.3 * cam.data.lens / (36.0 * 9 / 16))
    cam.location = (0.0, -0.05 * d, alto_cam)
    escena.render.filepath = str(SALIDA / f"{NOMBRE}_cenital_4k.png")
    bpy.ops.render.render(write_still=True)

if "--sin-video" not in args:
    for motor in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            escena.render.engine = motor
            break
        except TypeError:
            continue
    escena.render.resolution_x, escena.render.resolution_y = 1920, 1080
    escena.frame_start, escena.frame_end = 1, 150
    escena.render.fps = 30
    for f, loc, lente in ((1, (3.6, -3.4, 1.6), 50), (60, (1.0, -4.2, 1.3), 55), (110, (-0.8, -1.8, 2.6), 55), (150, (0.0, -0.05, 2.4), 50)):
        cam.location = tuple(v * d for v in loc)
        cam.data.lens = lente
        cam.keyframe_insert("location", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
    if hasattr(escena.render.image_settings, "media_type"):  # Blender 5.x: el video es otro "tipo de medio"
        escena.render.image_settings.media_type = "VIDEO"
    escena.render.image_settings.file_format = "FFMPEG"
    escena.render.ffmpeg.format = "MPEG4"
    escena.render.ffmpeg.codec = "H264"
    escena.render.ffmpeg.constant_rate_factor = "HIGH"
    escena.render.filepath = str(SALIDA / f"{NOMBRE}_recorrido.mp4")
    bpy.ops.render.render(animation=True)

print(f"[ESTUDIO] listo: {SALIDA}")
