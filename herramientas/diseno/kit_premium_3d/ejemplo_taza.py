"""
Blender (sin ventana) · EJEMPLO de modelado por codigo para el kit premium 3D (web "Altura", 28/11/2026, Claude).
Uso: blender --background --python escena_cafe.py -- <carpeta_salida> [--render]
Modela por codigo: taza de ceramica (torno), asa, plato, cafe con crema y un grano de cafe.
Exporta: taza.glb (taza + plato + cafe) y grano.glb para Three.js; con --render, 2 imagenes 4K con Cycles.
"""
import math
import sys
from pathlib import Path

import bmesh
import bpy

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SALIDA = Path(args[0] if args else ".").resolve()
SALIDA.mkdir(parents=True, exist_ok=True)
RENDER = "--render" in args

bpy.ops.wm.read_factory_settings(use_empty=True)
escena = bpy.context.scene


def material(nombre, color, rugosidad=0.4, metal=0.0, capa=0.0, transmision=0.0):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Roughness"].default_value = rugosidad
    p.inputs["Metallic"].default_value = metal
    if "Coat Weight" in p.inputs:
        p.inputs["Coat Weight"].default_value = capa
    if "Transmission Weight" in p.inputs:
        p.inputs["Transmission Weight"].default_value = transmision
    return m


def torno(nombre, perfil, pasos=96, suavizar=2):
    """Pieza de revolucion a partir de un perfil [(radio, altura), ...] (como un torno de alfarero)."""
    me = bpy.data.meshes.new(nombre)
    ob = bpy.data.objects.new(nombre, me)
    escena.collection.objects.link(ob)
    bm = bmesh.new()
    vs = [bm.verts.new((r, 0, z)) for r, z in perfil]
    for a, b in zip(vs, vs[1:]):
        bm.edges.new((a, b))
    bmesh.ops.spin(bm, geom=bm.verts[:] + bm.edges[:], cent=(0, 0, 0), axis=(0, 0, 1), angle=math.tau, steps=pasos, use_duplicate=False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    if suavizar:
        mod = ob.modifiers.new("Suave", "SUBSURF")
        mod.levels = suavizar
        mod.render_levels = suavizar
    return ob


ceramica = material("Ceramica", (0.91, 0.87, 0.8), 0.32, capa=0.35)
cafe_mat = material("Crema", (0.2, 0.09, 0.035), 0.22, capa=0.7)
# crema con textura (ruido -> rampa de color avellana/cafe) para los renders; el glb se queda con el color base
_n = cafe_mat.node_tree.nodes
_ruido = _n.new("ShaderNodeTexNoise"); _ruido.inputs["Scale"].default_value = 3.5; _ruido.inputs["Detail"].default_value = 3.0
_ruido.inputs["Distortion"].default_value = 2.5 if "Distortion" in _ruido.inputs else 0
_rampa = _n.new("ShaderNodeValToRGB")
_rampa.color_ramp.elements[0].color = (0.30, 0.15, 0.06, 1); _rampa.color_ramp.elements[1].color = (0.55, 0.33, 0.15, 1)
_rampa.color_ramp.elements[0].position = 0.3; _rampa.color_ramp.elements[1].position = 0.75
cafe_mat.node_tree.links.new(_ruido.outputs["Fac"], _rampa.inputs["Fac"])
cafe_mat.node_tree.links.new(_rampa.outputs["Color"], _n["Principled BSDF"].inputs["Base Color"])
grano_mat = material("Grano", (0.16, 0.08, 0.04), 0.45, capa=0.2)

# Taza: pared con grosor (perfil exterior y luego interior), base con anillo
perfil_taza = [(0.0, 0.0), (0.30, 0.0), (0.34, 0.03), (0.40, 0.20), (0.46, 0.55), (0.48, 0.70), (0.47, 0.72),
               (0.44, 0.70), (0.42, 0.55), (0.36, 0.22), (0.0, 0.10)]
taza = torno("Taza", perfil_taza)
taza.data.materials.append(ceramica)

# Asa: arco de toro
bpy.ops.mesh.primitive_torus_add(major_radius=0.16, minor_radius=0.035, major_segments=48, minor_segments=16,
                                 location=(0.52, 0, 0.42), rotation=(math.pi / 2, 0, 0))
asa = bpy.context.active_object
asa.name = "Asa"
asa.scale = (0.8, 1.15, 1)
for p in asa.data.polygons:
    p.use_smooth = True
asa.data.materials.append(ceramica)

# Plato
perfil_plato = [(0.0, -0.06), (0.45, -0.06), (0.80, -0.02), (0.92, 0.04), (0.90, 0.05), (0.78, 0.0), (0.46, -0.03), (0.0, -0.03)]
plato = torno("Plato", perfil_plato)
plato.data.materials.append(ceramica)

# Cafe: disco con ligera curvatura (menisco)
cafe = torno("Cafe", [(0.0, 0.64), (0.25, 0.635), (0.43, 0.625)], suavizar=1)
cafe.data.materials.append(cafe_mat)

# Grano de cafe: elipsoide con la hendidura central (dos mitades con un hueco)
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=1, location=(3, 0, 0))
grano = bpy.context.active_object
grano.name = "Grano"
grano.scale = (0.11, 0.075, 0.05)
bm = bmesh.new()
bm.from_mesh(grano.data)
for v in bm.verts:  # hendidura: hundir una franja estrecha en la cara plana
    if abs(v.co.y) < 0.12 and v.co.z > 0:
        v.co.z *= 0.35 + 3.0 * abs(v.co.y)
bm.to_mesh(grano.data)
bm.free()
for p in grano.data.polygons:
    p.use_smooth = True
grano.data.materials.append(grano_mat)

# Exportar GLB (modificadores aplicados)
def exportar(objetos, nombre):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objetos:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objetos[0]
    bpy.ops.export_scene.gltf(filepath=str(SALIDA / nombre), export_format="GLB", use_selection=True, export_apply=True)

exportar([taza, asa, plato, cafe], "taza.glb")
grano.location = (0, 0, 0)
exportar([grano], "grano.glb")
grano.location = (3, 0, 0)

if RENDER:
    # Estudio oscuro y calido: luz de ventana lateral + relleno suave, fondo degradado
    escena.render.engine = "CYCLES"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        escena.cycles.device = "GPU"
    except Exception:
        pass
    escena.cycles.samples = 160
    escena.cycles.use_denoising = True
    escena.render.resolution_x, escena.render.resolution_y = 3840, 2160
    escena.view_settings.view_transform = "AgX"
    mundo = bpy.data.worlds.new("Mundo")
    escena.world = mundo
    mundo.use_nodes = True
    mundo.node_tree.nodes["Background"].inputs[0].default_value = (0.03, 0.02, 0.015, 1)
    # mesa de piedra oscura
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, -0.06))
    mesa = bpy.context.active_object
    mesa.data.materials.append(material("Piedra", (0.018, 0.014, 0.012), 0.6))
    bpy.ops.object.empty_add(location=(0, 0, 0.42))
    centro = bpy.context.active_object
    for loc, energia, tam, color in (((-3.5, -2.5, 3.0), 1400, 2.0, (1.0, 0.8, 0.58)), ((3.0, 1.5, 2.0), 260, 2.5, (0.7, 0.78, 1.0)), ((0.5, 3.5, 1.2), 500, 1.5, (1.0, 0.85, 0.7))):
        bpy.ops.object.light_add(type="AREA", location=loc)
        luz = bpy.context.active_object
        luz.data.energy, luz.data.size, luz.data.color = energia, tam, color
        luz.rotation_euler = (0, 0, 0)
        restr = luz.constraints.new("TRACK_TO")
        restr.target = centro
    bpy.ops.object.camera_add(location=(3.4, -4.2, 2.0))
    cam = bpy.context.active_object
    escena.camera = cam
    cam.data.lens = 55
    cam.data.dof.use_dof = True
    cam.data.dof.focus_object = centro
    cam.data.dof.aperture_fstop = 2.2
    t = cam.constraints.new("TRACK_TO")
    t.target = centro
    escena.render.filepath = str(SALIDA / "render_taza_4k.png")
    bpy.ops.render.render(write_still=True)
    cam.location = (0.0, -0.05, 3.4)  # cenital sobre la crema y el plato
    cam.data.lens = 50
    escena.render.filepath = str(SALIDA / "render_cenital_4k.png")
    bpy.ops.render.render(write_still=True)
    # VIDEO (EEVEE, rapido): la camara gira alrededor de la taza y baja hasta la crema, 5 s a 30 fps, 1080p
    for motor in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
        try:
            escena.render.engine = motor
            break
        except TypeError:
            continue
    escena.render.resolution_x, escena.render.resolution_y = 1920, 1080
    escena.frame_start, escena.frame_end = 1, 150
    escena.render.fps = 30
    pasos = [(1, (3.6, -3.4, 1.6), 50), (60, (1.0, -4.2, 1.3), 55), (110, (-0.8, -1.8, 2.6), 55), (150, (0.0, -0.05, 2.4), 50)]
    for f, loc, lente in pasos:
        cam.location = loc
        cam.data.lens = lente
        cam.keyframe_insert("location", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
    if hasattr(escena.render.image_settings, "media_type"):  # Blender 5.x: el video es otro "tipo de medio"
        escena.render.image_settings.media_type = "VIDEO"
    escena.render.image_settings.file_format = "FFMPEG"
    escena.render.ffmpeg.format = "MPEG4"
    escena.render.ffmpeg.codec = "H264"
    escena.render.ffmpeg.constant_rate_factor = "HIGH"
    escena.render.filepath = str(SALIDA / "taza_recorrido_1080p.mp4")
    bpy.ops.render.render(animation=True)

print("[BLENDER] listo:", SALIDA)
