"""Escena del reel v2 (12/12/2026): Pompi (bolita coral) y Tico (robot cubo menta) en el set nocturno.
Blender 5.2 sin ventana:

  blender -b --factory-startup --python escena_v2.py -- --modo set --salida DIR [--still T] [--frames N]
  modos: sin_nada (1080x960, 90 f) | con_las_3 (1080x960, 90 f) | gris (1080x1920, 190 f) |
         set (1080x1920, t_set_ini..t_total) | viewport (still Workbench del set)
  --still T : T = tiempo ABSOLUTO del reel en s; renderiza solo ese fotograma a DIR/still_T.png
  --tiempos : json de tiempos (por defecto tiempos_v2.json junto al script)
Toda la animacion son funciones del tiempo absoluto t (se hornean como keyframes, o se evalua un solo instante en --still).
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy

BASE = Path(__file__).resolve().parents[1]
ASSETS = BASE / "assets"
FPS = 30

# camara de referencia del set (1080x1920): todo el decorado se coloca en funcion de ella
REF = dict(lens=44.0, D=1.0, zc=0.22, sx=0.0, sy=0.11, asp=9 / 16)
SENS = 36.0

# personajes (x del centro, escala)
POMPI_X, POMPI_K = -0.115, 0.92
TICO_X, TICO_K = 0.075, 1.12


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--modo", default="set")
    p.add_argument("--salida", required=True)
    p.add_argument("--still", default=None)
    p.add_argument("--frames", type=int)
    p.add_argument("--muestras", type=int, default=16)
    p.add_argument("--tiempos", default=str(Path(__file__).with_name("tiempos_v2.json")))
    p.add_argument("--blend")
    p.add_argument("--sin_render", action="store_true")
    return p.parse_args(a)


# ---------------------------------------------------------------- utilidades
def coleccion(nombre):
    c = bpy.data.collections.new(nombre)
    bpy.context.scene.collection.children.link(c)
    return c


def mover(obj, col):
    for c in obj.users_collection:
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


def mat_simple(nombre, color, rough=0.5, emision=None, fuerza=0.0, metal=0.0, coat=0.0, spec=None):
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    m.diffuse_color = (*color, 1)
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if coat:
        b.inputs["Coat Weight"].default_value = coat
    if spec is not None:
        b.inputs["Specular IOR Level"].default_value = spec
    if emision:
        b.inputs["Emission Color"].default_value = (*emision, 1)
        b.inputs["Emission Strength"].default_value = fuerza
    return m


def mat_mate(nombre, color):
    """Coral plano: solo difuso, sin brillo ni coat."""
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    m.diffuse_color = (*color, 1)
    nt = m.node_tree
    nt.nodes.clear()
    d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    d.inputs["Color"].default_value = (*color, 1)
    d.inputs["Roughness"].default_value = 1.0
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(d.outputs[0], o.inputs["Surface"])
    return m


def cargar_ph(asset):
    ruta = ASSETS / asset / ("%s_1k.blend" % asset)
    with bpy.data.libraries.load(str(ruta), link=False, relative=False) as (src, dst):
        dst.materials = list(src.materials)
    mats = [m for m in dst.materials if m]
    if not mats:
        raise RuntimeError("sin materiales en %s" % ruta)
    m = mats[0]
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            nombre = Path(n.image.filepath.replace("//", "")).name
            cand = ASSETS / asset / "textures" / nombre
            if cand.exists():
                n.image.filepath = str(cand)
                n.image.reload()
    m.name = "PH_" + asset
    return m


def escala_uv(m, s):
    nt = m.node_tree
    for n in nt.nodes:
        if n.type == "MAPPING":
            n.inputs["Scale"].default_value = (s, s, s)
            return
    coord = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (s, s, s)
    nt.links.new(coord.outputs["UV"], mp.inputs["Vector"])
    for n in nt.nodes:
        if n.type == "TEX_IMAGE":
            nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])


def oscurecer(m, color):
    """Multiplica el color base del Principled por 'color' (para una mesa mas oscura)."""
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    ent = b.inputs["Base Color"]
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    mix.inputs[0].default_value = 1.0
    mix.inputs[7].default_value = (*color, 1)
    if ent.links:
        nt.links.new(ent.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = ent.default_value
    nt.links.new(mix.outputs[2], ent)


def blanquear(m, sat=0.12, val=1.3):
    """Desatura y aclara el color base (el marble_01 de Poly Haven es una piedra beige: lo acercamos a marmol blanco)."""
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    ent = b.inputs["Base Color"]
    hs = nt.nodes.new("ShaderNodeHueSaturation")
    hs.inputs["Saturation"].default_value = sat
    hs.inputs["Value"].default_value = val
    if ent.links:
        nt.links.new(ent.links[0].from_socket, hs.inputs["Color"])
    nt.links.new(hs.outputs["Color"], ent)


def esfera(nombre, r, loc, escala=(1, 1, 1), seg=48):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=loc, segments=seg, ring_count=seg // 2)
    o = bpy.context.object
    o.name = nombre
    o.scale = escala
    bpy.ops.object.shade_smooth()
    return o


def caja_redonda(nombre, dims, loc, bisel=0.03):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.name = nombre
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    md = o.modifiers.new("bisel", "BEVEL")
    md.width, md.segments = bisel, 6
    bpy.ops.object.shade_smooth()
    return o


def caja(nombre, dims, loc, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc, rotation=rot)
    o = bpy.context.object
    o.name = nombre
    o.scale = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return o


def arco(nombre, r, grosor, prof, a0, a1, loc, n=16):
    """Tira curva (arco de circunferencia en el plano XZ, con grosor en Y) para ojos felices y sonrisa."""
    me = bpy.data.meshes.new(nombre)
    bm = bmesh.new()
    cols = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        c, s = math.cos(a), math.sin(a)
        v = []
        for rad in (r - grosor / 2, r + grosor / 2):
            for y in (-prof / 2, prof / 2):
                v.append(bm.verts.new((rad * c, y, rad * s)))
        cols.append(v)  # [in-f, in-b, out-f, out-b]
    for i in range(n):
        p, q = cols[i], cols[i + 1]
        bm.faces.new((p[0], q[0], q[2], p[2]))  # frente (y negativo)
        bm.faces.new((p[3], q[3], q[1], p[1]))  # fondo
        bm.faces.new((p[2], q[2], q[3], p[3]))  # exterior
        bm.faces.new((p[1], q[1], q[0], p[0]))  # interior
    for v in (cols[0], cols[-1]):
        bm.faces.new((v[0], v[1], v[3], v[2]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(nombre, me)
    o.location = loc
    bpy.context.scene.collection.objects.link(o)
    for p in me.polygons:
        p.use_smooth = True
    return o


def padre_local(hijos, p):
    """Padre con transformaciones locales (sin conservar la posicion del mundo)."""
    for h in hijos:
        h.parent = p
        h.matrix_parent_inverse.identity()


def padre(hijos, p):
    bpy.context.view_layer.update()
    for h in hijos:
        h.parent = p
        h.matrix_parent_inverse = p.matrix_world.inverted()


# ---------------------------------------------------------------- camara de referencia y colocacion
def pt(xf, yf, d, cam=REF):
    """Punto del mundo en la pantalla (xf, yf; 0 = arriba/izquierda) a distancia d de la camara."""
    h = SENS / cam["lens"] * d
    w = h * cam["asp"]
    return ((xf - 0.5 + cam["sx"]) * w, -cam["D"] + d, cam["zc"] + h * (cam["sy"] + 0.5 - yf))


def ancho_d(d, cam=REF):
    return SENS / cam["lens"] * d * cam["asp"]


def alto_d(d, cam=REF):
    return SENS / cam["lens"] * d


# ---------------------------------------------------------------- nodos (utilidades)
def op(nt, oper, a, b=None):
    n = nt.nodes.new("ShaderNodeMath")
    n.operation = oper
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def comb(nt, x, y, z):
    n = nt.nodes.new("ShaderNodeCombineXYZ")
    for i, v in enumerate((x, y, z)):
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def ruido(nt, vec):
    n = nt.nodes.new("ShaderNodeTexWhiteNoise")
    n.noise_dimensions = "3D"
    nt.links.new(vec, n.inputs["Vector"])
    return n.outputs["Value"]


def rampa_color(nt, fac, stops, interp="LINEAR"):
    n = nt.nodes.new("ShaderNodeValToRGB")
    n.color_ramp.interpolation = interp
    el = n.color_ramp.elements
    while len(el) < len(stops):
        el.new(0.5)
    for e, (pos, col) in zip(el, stops):
        e.position = pos
        e.color = (*col, 1)
    nt.links.new(fac, n.inputs["Fac"])
    return n.outputs["Color"]


def mezclar(nt, a, b, fac):
    n = nt.nodes.new("ShaderNodeMix")
    n.data_type = "RGBA"
    for i, v in ((6, a), (7, b)):
        if isinstance(v, tuple):
            n.inputs[i].default_value = (*v, 1)
        else:
            nt.links.new(v, n.inputs[i])
    if isinstance(fac, (int, float)):
        n.inputs[0].default_value = fac
    else:
        nt.links.new(fac, n.inputs[0])
    return n.outputs[2]


def multiplicar_color(nt, col, f):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = "SCALE"
    nt.links.new(col, n.inputs[0])
    if isinstance(f, (int, float)):
        n.inputs["Scale"].default_value = f
    else:
        nt.links.new(f, n.inputs["Scale"])
    return n.outputs[0]


def sumar_color(nt, a, b):
    n = nt.nodes.new("ShaderNodeVectorMath")
    n.operation = "ADD"
    nt.links.new(a, n.inputs[0])
    nt.links.new(b, n.inputs[1])
    return n.outputs[0]


def mat_emision(nombre, fn_color, fuerza=1.0, diffuse=(0.2, 0.1, 0.3)):
    """Material emisivo puro; fn_color(nt) devuelve el socket de color."""
    m = bpy.data.materials.new(nombre)
    m.use_nodes = True
    m.diffuse_color = (*diffuse, 1)
    nt = m.node_tree
    nt.nodes.clear()
    col = fn_color(nt)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Strength"].default_value = fuerza
    nt.links.new(col, e.inputs["Color"])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs["Surface"])
    return m


def mat_fachada(nombre):
    """Edificio: fachada morada + rejilla de ventanas cuadradas encendidas al azar (nodos, nitido).
    Por objeto (Object Info > Color): R = columnas/100, G = filas/200, B = semilla, A = columna rosa (fachada iluminada)."""
    def fn(nt):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        gx, gz = sep.outputs[0], sep.outputs[2]
        info = nt.nodes.new("ShaderNodeObjectInfo")
        sc = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(info.outputs["Color"], sc.inputs[0])
        cols = op(nt, "MULTIPLY", sc.outputs[0], 100)
        rows = op(nt, "MULTIPLY", sc.outputs[1], 200)
        seed = op(nt, "MULTIPLY", sc.outputs[2], 97)
        cx, cy = op(nt, "MULTIPLY", gx, cols), op(nt, "MULTIPLY", gz, rows)
        ix, iy = op(nt, "FLOOR", cx), op(nt, "FLOOR", cy)
        fx, fy = op(nt, "FRACT", cx), op(nt, "FRACT", cy)
        n1 = ruido(nt, comb(nt, ix, iy, seed))
        n2 = ruido(nt, comb(nt, iy, op(nt, "ADD", seed, 13.0), ix))
        lit = op(nt, "GREATER_THAN", n1, 0.50)
        m = op(nt, "MULTIPLY", lit, op(nt, "GREATER_THAN", fx, 0.2))
        m = op(nt, "MULTIPLY", m, op(nt, "LESS_THAN", fx, 0.8))
        m = op(nt, "MULTIPLY", m, op(nt, "GREATER_THAN", fy, 0.22))
        m = op(nt, "MULTIPLY", m, op(nt, "LESS_THAN", fy, 0.78))
        tono = rampa_color(nt, n2, [(0.0, (1.0, 0.70, 0.18)), (0.50, (1.0, 0.40, 0.08)), (0.60, (1.0, 0.82, 0.35)),
                                    (0.86, (0.70, 0.85, 1.0))], "CONSTANT")
        brillo = op(nt, "ADD", op(nt, "MULTIPLY", n1, 0.9), 0.5)
        ventanas = multiplicar_color(nt, multiplicar_color(nt, tono, brillo), m)
        rnd = info.outputs["Random"]
        fachada = mezclar(nt, (0.035, 0.014, 0.085), (0.075, 0.03, 0.16), rnd)
        fachada = multiplicar_color(nt, fachada, op(nt, "ADD", 1.55, op(nt, "MULTIPLY", gz, -1.0)))
        rosa = mezclar(nt, (1.0, 0.16, 0.55), (0.42, 0.04, 0.30), op(nt, "MULTIPLY", gz, 1.0))
        pink = info.outputs["Alpha"]
        base = mezclar(nt, fachada, rosa, pink)
        v_final = multiplicar_color(nt, ventanas, op(nt, "SUBTRACT", 1.0, op(nt, "MULTIPLY", pink, 0.55)))
        return sumar_color(nt, base, v_final)
    return mat_emision(nombre, fn, 1.0, (0.10, 0.05, 0.22))


def mat_codigo():
    """Pantalla del portatil: lineas de codigo de colores, emisivas sobre fondo oscuro."""
    def fn(nt):
        tc = nt.nodes.new("ShaderNodeTexCoord")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(tc.outputs["Generated"], sep.inputs[0])
        gx, gz = sep.outputs[0], sep.outputs[2]
        N = 17.0
        cy = op(nt, "MULTIPLY", gz, N)
        row, fr = op(nt, "FLOOR", cy), op(nt, "FRACT", cy)
        linea = op(nt, "MULTIPLY", op(nt, "GREATER_THAN", fr, 0.25), op(nt, "LESS_THAN", fr, 0.78))
        h1 = ruido(nt, comb(nt, row, 1.0, 2.0))
        h2 = ruido(nt, comb(nt, row, 5.0, 9.0))
        sangria = op(nt, "MULTIPLY", op(nt, "FLOOR", op(nt, "MULTIPLY", h1, 3.0)), 0.08)
        largo = op(nt, "ADD", 0.28, op(nt, "MULTIPLY", h2, 0.62))
        ini = op(nt, "ADD", 0.06, sangria)
        dentro = op(nt, "MULTIPLY", op(nt, "GREATER_THAN", gx, ini), op(nt, "LESS_THAN", gx, op(nt, "ADD", ini, largo)))
        pal = op(nt, "FLOOR", op(nt, "MULTIPLY", gx, 30.0))
        h3 = ruido(nt, comb(nt, pal, row, 3.0))
        hueco = op(nt, "GREATER_THAN", h3, 0.22)
        grupo = op(nt, "FLOOR", op(nt, "MULTIPLY", gx, 6.0))
        h4 = ruido(nt, comb(nt, grupo, row, 7.0))
        col = rampa_color(nt, h4, [(0.0, (0.25, 1.0, 0.55)), (0.2, (0.35, 0.85, 1.0)), (0.45, (1.0, 0.65, 0.25)),
                                   (0.65, (1.0, 0.35, 0.65)), (0.82, (0.92, 0.92, 1.0))], "CONSTANT")
        mask = op(nt, "MULTIPLY", op(nt, "MULTIPLY", linea, dentro), hueco)
        texto = multiplicar_color(nt, col, op(nt, "MULTIPLY", mask, 3.0))
        return sumar_color(nt, texto, _rgb(nt, (0.015, 0.03, 0.07)))
    return mat_emision("PantallaCodigo", fn, 1.0, (0.1, 0.4, 0.3))


def _rgb(nt, c):
    n = nt.nodes.new("ShaderNodeRGB")
    n.outputs[0].default_value = (*c, 1)
    return n.outputs[0]


def mat_gradiente_z(nombre, z0, z1, stops, fuerza=1.0, diffuse=(0.2, 0.2, 0.2)):
    """Emision con degradado segun la altura del mundo (z0 -> 0, z1 -> 1)."""
    def fn(nt):
        g = nt.nodes.new("ShaderNodeNewGeometry")
        sep = nt.nodes.new("ShaderNodeSeparateXYZ")
        nt.links.new(g.outputs["Position"], sep.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = z0, z1
        mr.clamp = True
        nt.links.new(sep.outputs[2], mr.inputs["Value"])
        return rampa_color(nt, mr.outputs[0], stops)
    return mat_emision(nombre, fn, fuerza, diffuse)


# ---------------------------------------------------------------- animacion (funciones del tiempo)
def suave(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def lerp(a, b, u):
    return a + (b - a) * u


class Anim:
    def __init__(self, frames, T0, still):
        self.frames, self.T0, self.still = frames, T0, still
        self.canales = []

    def t(self, f):
        return self.T0 + (f - 1) / FPS

    def obj(self, o, path, idx, fn):
        if idx is None:
            setter = lambda v, o=o, path=path: setattr(o, path, v)
            idx = -1
        else:
            setter = lambda v, o=o, path=path, idx=idx: getattr(o, path).__setitem__(idx, v)
        self.canales.append((o, path, idx, fn, setter))

    def nodo(self, mat, nodo, entrada, idx, fn):
        nt = mat.node_tree
        socket = nt.nodes[nodo].inputs[entrada]
        if idx is None:
            setter = lambda v, s=socket: setattr(s, "default_value", v)
            path, i = 'nodes["%s"].inputs["%s"].default_value' % (nodo, entrada), -1
        else:
            setter = lambda v, s=socket, idx=idx: s.default_value.__setitem__(idx, v)
            path, i = 'nodes["%s"].inputs["%s"].default_value' % (nodo, entrada), idx
        self.canales.append((nt, path, i, fn, setter))

    def ejecutar(self):
        for idb, path, idx, fn, setter in self.canales:
            vals = [fn(self.t(f)) for f in self.frames]
            if self.still:
                setter(vals[0])
                continue
            n = len(vals)
            for i, (f, v) in enumerate(zip(self.frames, vals)):
                cambia = (i == 0 or i == n - 1 or not _igual(v, vals[i - 1]) or not _igual(v, vals[i + 1]))
                if cambia:
                    setter(v)
                    idb.keyframe_insert(data_path=path, index=idx, frame=f)


def _igual(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    return abs(a - b) < 1e-6


def intervalo(t, a, b, rampa=0.2):
    """1 entre a y b con rampas suaves de 'rampa' s en los extremos."""
    return suave((t - a) / rampa) * (1 - suave((t - b) / rampa))


def parpadeo(t, periodo, fase, dur=0.17):
    ph = (t - fase) % periodo
    if ph < dur:
        return 1 - abs(ph - dur / 2) / (dur / 2)
    return 0.0


# ---------------------------------------------------------------- personajes (originales)
def pompi(col, mats, x0, k, brillos=True):
    """Bolita coral con orejas, mofletes y patitas (personaje propio)."""
    bpy.ops.object.empty_add(location=(x0, 0, 0))
    raiz = bpy.context.object
    raiz.name = "Pompi"
    cuerpo = esfera("Pompi_cuerpo", 0.095, (x0, 0, 0.095), (1.0, 0.92, 0.95))
    cuerpo.data.materials.append(mats["pompi"])
    piezas = [cuerpo]
    orejas, brazos, ojos, brs = [], [], [], []
    for s in (-1, 1):
        oreja = esfera("Pompi_oreja", 0.035, (x0 + s * 0.06, 0.0, 0.18), (0.8, 0.6, 1.25))
        oreja.rotation_euler = (0, s * 0.45, 0)
        oreja.data.materials.append(mats["pompi"])
        ojo = esfera("Pompi_ojo", 0.019, (x0 + s * 0.034, -0.08, 0.115), (1, 0.6, 1.15))
        ojo.data.materials.append(mats["ojo"])
        moflete = esfera("Pompi_moflete", 0.016, (x0 + s * 0.058, -0.068, 0.085), (1.2, 0.4, 0.7))
        moflete.data.materials.append(mats["moflete"])
        pata = esfera("Pompi_pata", 0.024, (x0 + s * 0.045, -0.02, 0.012), (1.1, 1.3, 0.55))
        pata.data.materials.append(mats["pompi_osc"])
        brazo = esfera("Pompi_brazo", 0.018, (x0 + s * 0.092, -0.025, 0.075), (0.8, 0.8, 1.3))
        brazo.rotation_euler = (0, s * -0.5, 0)
        brazo.data.materials.append(mats["pompi"])
        piezas += [oreja, ojo, moflete, pata, brazo]
        orejas.append(oreja)
        brazos.append(brazo)
        ojos.append(ojo)
        if brillos:
            br = esfera("Pompi_brillo", 0.0055, (x0 + s * 0.034 + 0.005, -0.0895, 0.1225), (1, 0.4, 1), seg=16)
            br.data.materials.append(mats["brillo"])
            piezas.append(br)
            brs.append(br)
    boca = esfera("Pompi_boca", 0.011, (x0, -0.088, 0.093), (1.3, 0.5, 0.7), seg=16)
    boca.data.materials.append(mats["ojo"])
    piezas.append(boca)
    for p in piezas:
        mover(p, col)
    padre(piezas, raiz)
    mover(raiz, col)
    raiz.scale = (k, k, k)
    return dict(raiz=raiz, cuerpo=cuerpo, orejas=orejas, brazos=brazos, ojos=ojos, brillos=brs, x0=x0, k=k,
                centro=(x0, 0, 0.1 * k))


def envolver_pop(personaje, col, x0):
    """Empty 'pop' padre de la raiz: ahi va la escala 1 -> 1.12 -> 1 al cambiar de material."""
    bpy.ops.object.empty_add(location=(x0, 0, 0))
    pop = bpy.context.object
    pop.name = personaje["raiz"].name + "_pop"
    mover(pop, col)
    r = personaje["raiz"]
    r.parent = pop
    r.matrix_parent_inverse = pop.matrix_world.inverted()
    personaje["pop"] = pop


def tico(col, mats, x0, k):
    """Robot cubo menta con pantalla y antena (personaje propio), con ojos LED de varias expresiones."""
    bpy.ops.object.empty_add(location=(x0, 0.01, 0))
    raiz = bpy.context.object
    raiz.name = "Tico"
    y0 = 0.01
    cuerpo = caja_redonda("Tico_cuerpo", (0.15, 0.13, 0.14), (x0, y0, 0.1), 0.035)
    cuerpo.data.materials.append(mats["tico"])
    pantalla = caja_redonda("Tico_pantalla", (0.115, 0.02, 0.085), (x0, -0.055, 0.108), 0.02)
    pantalla.data.materials.append(mats["pantalla"])
    piezas = [cuerpo, pantalla]
    ojos, arcos, cenos = [], [], []
    for s in (-1, 1):
        ojo = caja_redonda("Tico_ojo", (0.02, 0.01, 0.03), (x0 + s * 0.025, -0.066, 0.115), 0.008)
        ojo.data.materials.append(mats["led"])
        arc = arco("Tico_arco", 0.0125, 0.0055, 0.008, math.radians(20), math.radians(160),
                   (x0 + s * 0.025, -0.0665, 0.1075))
        arc.data.materials.append(mats["led"])
        arc.scale = (0.001, 1, 0.001)
        ceno = caja_redonda("Tico_ceno", (0.03, 0.008, 0.0065), (x0 + s * 0.026, -0.0665, 0.139), 0.002)
        ceno.data.materials.append(mats["led"])
        ceno.scale = (0.001, 1, 0.001)
        pierna = caja_redonda("Tico_pierna", (0.03, 0.04, 0.035), (x0 + s * 0.04, 0.01, 0.017), 0.01)
        pierna.data.materials.append(mats["tico_metal"])
        mano = esfera("Tico_mano", 0.02, (x0 + s * 0.088, -0.005, 0.085))
        mano.data.materials.append(mats["tico_metal"])
        piezas += [ojo, arc, ceno, pierna, mano]
        ojos.append(ojo)
        arcos.append(arc)
        cenos.append(ceno)
    sonrisa = arco("Tico_sonrisa", 0.014, 0.0055, 0.008, math.radians(208), math.radians(332), (x0, -0.0665, 0.1005))
    sonrisa.data.materials.append(mats["led"])
    palo = caja_redonda("Tico_antena", (0.006, 0.006, 0.05), (x0, y0, 0.19), 0.002)
    palo.data.materials.append(mats["tico_metal"])
    bola = esfera("Tico_bola", 0.013, (x0, y0, 0.22), seg=24)
    bola.data.materials.append(mats["led_calido"])
    piezas += [sonrisa, palo, bola]
    for p in piezas:
        mover(p, col)
    padre(piezas, raiz)
    mover(raiz, col)
    raiz.scale = (k, k, k)
    return dict(raiz=raiz, cuerpo=cuerpo, ojos=ojos, arcos=arcos, cenos=cenos, sonrisa=sonrisa, x0=x0, k=k,
                centro=(x0, 0.01, 0.12 * k))


def animar_pompi(A, P, fase=0.0, giro=None):
    r = P["raiz"]
    k = P["k"]
    if giro is None:
        A.obj(r, "rotation_euler", 2, lambda t: 0.10 * math.sin(2 * math.pi * (t + fase) / 7.0))
    else:
        A.obj(r, "rotation_euler", 2, giro)
    A.obj(r, "scale", 2, lambda t: k * (1 + 0.03 * math.sin(2 * math.pi * (t + fase) / 2.2)))
    A.obj(r, "scale", 0, lambda t: k * (1 - 0.012 * math.sin(2 * math.pi * (t + fase) / 2.2)))
    A.obj(r, "scale", 1, lambda t: k * (1 - 0.012 * math.sin(2 * math.pi * (t + fase) / 2.2)))
    A.obj(r, "location", 2, lambda t: 0.004 * (1 + math.sin(2 * math.pi * (t + fase) / 2.2)))
    for o in P["ojos"] + P["brillos"]:
        bz = o.scale[2]
        A.obj(o, "scale", 2, lambda t, bz=bz: bz * (1 - 0.92 * parpadeo(t, 2.7, 1.1 + fase)))


def animar_tico(A, T, c, enfadado_desde, contento, fase=0.0):
    r = c["raiz"]
    k = c["k"]
    base_y = r.location.y

    def feliz(t):
        return max([intervalo(t, a, b) for a, b in contento] + [0.0])

    def enf(t):
        return suave((t - enfadado_desde) / 0.25) if enfadado_desde is not None else 0.0

    def cierra(t):
        return parpadeo(t, 3.0, 1.4 + fase)

    A.obj(r, "rotation_euler", 2, lambda t: -0.07 * math.sin(2 * math.pi * (t + fase) / 6.0))
    A.obj(r, "scale", 2, lambda t: k * (1 + 0.012 * math.sin(2 * math.pi * (t + fase) / 2.0)))
    A.obj(r, "location", 2, lambda t: 0.006 * feliz(t) * abs(math.sin(2 * math.pi * t / 0.9)))
    for s, o, arc, ceno in zip((-1, 1), c["ojos"], c["arcos"], c["cenos"]):
        A.obj(o, "scale", 2, lambda t: max(0.001, (1 - 0.4 * enf(t)) * (1 - 0.93 * cierra(t)) * (1 - 0.995 * feliz(t))))
        A.obj(o, "scale", 0, lambda t: max(0.001, (1 + 0.1 * enf(t)) * (1 - 0.995 * feliz(t))))
        A.obj(o, "rotation_euler", 1, lambda t, s=s: -s * 0.5 * enf(t))
        A.obj(arc, "scale", 0, lambda t: max(0.001, feliz(t)))
        A.obj(arc, "scale", 2, lambda t: max(0.001, feliz(t) * (1 - 0.8 * cierra(t))))
        A.obj(ceno, "scale", 0, lambda t: max(0.001, enf(t)))
        A.obj(ceno, "scale", 2, lambda t: max(0.001, enf(t)))
        A.obj(ceno, "rotation_euler", 1, lambda t, s=s: -s * 0.5 * enf(t))
    sn = c["sonrisa"]
    A.obj(sn, "scale", 0, lambda t: lerp(lerp(1.0, 1.7, feliz(t)), 0.9, enf(t)))
    A.obj(sn, "scale", 2, lambda t: max(0.05, lerp(lerp(0.55, 1.5, feliz(t)), 0.12, enf(t))))
    return feliz, enf


def destello(nombre, col, centro, radio, esc=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=radio, location=centro, segments=32, ring_count=16)
    o = bpy.context.object
    o.name = nombre
    o.scale = (0.001,) * 3
    bpy.ops.object.shade_smooth()
    m = bpy.data.materials.new("Destello_" + nombre)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (1, 1, 1, 1)
    e.inputs["Strength"].default_value = 4.0
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mx = nt.nodes.new("ShaderNodeMixShader")
    mx.name = "Mezcla"
    mx.inputs[0].default_value = 0.0
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(e.outputs[0], mx.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        pass
    m.use_backface_culling = False
    o.data.materials.append(m)
    o.hide_select = True
    mover(o, col)
    return o, m


def animar_destello(A, o, m, eventos, radio_ini=0.85, radio_fin=1.3, dur=0.2, pico=0.16):
    def u(t):
        for e in eventos:
            d = t - e
            if 0 <= d < dur:
                return d / dur
        return None

    def esc(t):
        x = u(t)
        return 0.001 if x is None else lerp(radio_ini, radio_fin, suave(x))

    def fac(t):
        x = u(t)
        return 0.0 if x is None else pico * (1 - x) ** 1.3

    for i in range(3):
        A.obj(o, "scale", i, esc)
    A.nodo(m, "Mezcla", "Fac", None, fac)


def animar_pop(A, pop, eventos, dur=0.25, amp=0.12):
    def esc(t):
        for e in eventos:
            d = t - e
            if 0 <= d < dur:
                return 1 + amp * math.sin(math.pi * d / dur)
        return 1.0
    for i in range(3):
        A.obj(pop, "scale", i, esc)


def duplicar(o, mat, col):
    d = o.copy()
    col.objects.link(d)
    d.parent = o.parent
    d.matrix_parent_inverse = o.matrix_parent_inverse.copy()
    d.material_slots[0].link = "OBJECT"
    d.material_slots[0].material = mat
    d.name = o.name + "_" + mat.name
    return d


def anim_materiales(A, piezas, mats_dup, col, tiempos_cambio, t_fin, extra_hide=None):
    """piezas: objetos originales (coral). Por cada material se crean duplicados (mismo mesh, material con link OBJECT)
    que se muestran con keyframes de hide_render/hide_viewport CONSTANT."""
    inicios = list(tiempos_cambio) + [t_fin]
    for o in piezas:
        dups = [duplicar(o, m, col) for m in mats_dup]
        def oculto_orig(t, a=inicios[0], b=inicios[-1]):
            return a <= t < b
        A.obj(o, "hide_render", None, oculto_orig)
        A.obj(o, "hide_viewport", None, oculto_orig)
        for i, d in enumerate(dups):
            def vis(t, a=inicios[i], b=inicios[i + 1]):
                return not (a <= t < b)
            A.obj(d, "hide_render", None, vis)
            A.obj(d, "hide_viewport", None, vis)


# ---------------------------------------------------------------- decorado
def luz(nombre, tipo, loc, rot, energia, color=(1, 1, 1), tam=0.5, col=None):
    d = bpy.data.lights.new(nombre, tipo)
    d.energy = energia
    d.color = color
    if tipo == "AREA":
        d.size = tam
    o = bpy.data.objects.new(nombre, d)
    o.location, o.rotation_euler = loc, rot
    (col or bpy.context.scene.collection).objects.link(o)
    return o


def apunta(o, objetivo):
    from mathutils import Vector
    d = Vector(objetivo) - o.location
    o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def ciudad(col, viewport):
    """Ciudad nocturna pixelada: varias capas de edificios (cajas reales con ventanas por nodos) a distintas profundidades."""
    mf = mat_fachada("Fachada")
    rng = random.Random(7)
    capas = [
        # (d, celda en fraccion de ancho, lista explicita (xc, w, top, rosa))
        (2.3, 0.032, [(-0.05, 0.20, 0.50, 0), (0.12, 0.16, 0.44, 0), (0.27, 0.14, 0.56, 0), (0.40, 0.12, 0.40, 1),
                      (0.53, 0.14, 0.53, 0), (0.66, 0.12, 0.43, 1), (0.79, 0.15, 0.50, 0), (0.95, 0.18, 0.46, 0),
                      (1.10, 0.20, 0.50, 0)]),
        (3.1, 0.022, None),
        (4.3, 0.016, None),
    ]
    rangos = {3.1: (0.20, 0.42, 0.10, 0.18), 4.3: (0.05, 0.28, 0.08, 0.15)}
    solid = {}
    for d, celda, lista in capas:
        if lista is None:
            t0, t1, w0, w1 = rangos[d]
            lista, x = [], -0.2
            while x < 1.25:
                w = rng.uniform(w0, w1)
                lista.append((x + w / 2, w, rng.uniform(t0, t1), 1 if (d == 3.1 and abs(x + w / 2 - 0.30) < 0.07) else 0))
                x += w * rng.uniform(0.85, 1.0)
        W = ancho_d(d)
        for i, (xc, w, top, rosa) in enumerate(lista):
            x, y, ztop = pt(xc, top, d)
            zbot = -0.7
            hh = ztop - zbot
            ww = w * W
            o = caja("Edificio_%.1f_%d" % (d, i), (ww, 0.12 * d, hh), (x, y, zbot + hh / 2))
            cols = max(2, round(w / celda))
            filas = max(4, round(hh / (celda * W)))
            if viewport:
                clave = (rosa, round(rng.random() * 3))
                if clave not in solid:
                    c = (0.55, 0.12, 0.38) if rosa else [(0.17, 0.10, 0.34), (0.13, 0.08, 0.28), (0.21, 0.12, 0.40)][clave[1] % 3]
                    solid[clave] = mat_simple("Solido_%d_%d" % clave, c, 0.9)
                o.data.materials.append(solid[clave])
            else:
                o.color = (cols / 100.0, min(filas, 199) / 200.0, rng.random(), 1.0 if rosa else 0.0)
                o.data.materials.append(mf)
            mover(o, col)
    # franja turquesa baja a la izquierda (fachada iluminada)
    d = 2.2
    x0, y, z0 = pt(-0.15, 0.80, d)
    x1, _, z1 = pt(0.25, 0.69, d)
    m_t = mat_emision("Turquesa", lambda nt: rampa_color(nt, _grad_z(nt, z0, z1), [(0, (0.04, 0.45, 0.50)), (1, (0.12, 0.95, 0.95))]),
                      1.2, (0.1, 0.7, 0.7))
    o = caja("Turquesa", (x1 - x0, 0.1, z1 - z0), ((x0 + x1) / 2, y, (z0 + z1) / 2))
    o.data.materials.append(m_t)
    mover(o, col)
    # cielo: degradado morado-azul (mas rosado abajo)
    d = 8.0
    za, zb = pt(0.5, 0.75, d)[2], pt(0.5, 0.0, d)[2]
    ms = mat_gradiente_z("Cielo", za, zb, [(0.0, (0.24, 0.04, 0.26)), (0.35, (0.10, 0.03, 0.26)), (1.0, (0.025, 0.014, 0.15))],
                         1.0, (0.12, 0.08, 0.30))
    h = alto_d(d)
    cielo = caja("Cielo", (ancho_d(d) * 2.2, 0.1, h * 1.8), (0, -REF["D"] + d, pt(0.5, 0.5, d)[2]))
    cielo.data.materials.append(ms)
    mover(cielo, col)


def _grad_z(nt, z0, z1):
    g = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(g.outputs["Position"], sep.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = z0, z1
    mr.clamp = True
    nt.links.new(sep.outputs[2], mr.inputs["Value"])
    return mr.outputs[0]


def guirnalda(col, viewport):
    d = 1.6
    mb = mat_simple("Bombilla", (1, 0.75, 0.4), 0.3, (1.0, 0.62, 0.25), 30.0)
    halo = None
    if not viewport:
        def fn(nt):
            tc = nt.nodes.new("ShaderNodeTexCoord")
            vm = nt.nodes.new("ShaderNodeVectorMath")
            vm.operation = "DISTANCE"
            nt.links.new(tc.outputs["UV"], vm.inputs[0])
            vm.inputs[1].default_value = (0.5, 0.5, 0)
            return vm.outputs["Value"]
        halo = bpy.data.materials.new("Halo")
        halo.use_nodes = True
        nt = halo.node_tree
        nt.nodes.clear()
        dist = fn(nt)
        r = nt.nodes.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = 0.0, 0.5
        r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (1, 1, 1, 1), (0, 0, 0, 1)
        nt.links.new(dist, r.inputs["Fac"])
        sq = nt.nodes.new("ShaderNodeMath")
        sq.operation = "POWER"
        sq.inputs[1].default_value = 3.0
        nt.links.new(r.outputs["Color"], sq.inputs[0])
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = (1.0, 0.6, 0.22, 1)
        e.inputs["Strength"].default_value = 5.0
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        mx = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(sq.outputs[0], mx.inputs[0])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(e.outputs[0], mx.inputs[2])
        o = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(mx.outputs[0], o.inputs["Surface"])
        try:
            halo.surface_render_method = "BLENDED"
        except Exception:
            pass
    n = 23
    for i in range(n):
        xf = -0.05 + 1.1 * i / (n - 1)
        yf = 0.19 + 0.045 * (1 - ((xf - 0.5) / 0.55) ** 2)
        x, y, z = pt(xf, yf, d)
        b = esfera("Bombilla", 0.0038, (x, y, z), seg=12)
        b.data.materials.append(mb)
        mover(b, col)
        if halo:
            bpy.ops.mesh.primitive_plane_add(size=0.022, location=(x, y + 0.01, z), rotation=(math.pi / 2, 0, 0))
            h = bpy.context.object
            h.name = "Halo"
            h.data.materials.append(halo)
            mover(h, col)


def ventanal(col):
    marco = mat_simple("Marco", (0.004, 0.003, 0.008), 1.0, (0.012, 0.01, 0.03), 1.0, spec=0.0)
    d = 1.9
    W, H = ancho_d(d), alto_d(d)
    x0, y, zm = pt(0.5, 0.5, d)
    for xf in (0.20, 0.80):
        x = pt(xf, 0.5, d)[0]
        m = caja("Montante", (0.04 * W, 0.06, H * 1.6), (x, y, zm))
        m.data.materials.append(marco)
        mover(m, col)
    for yf in (0.13, 0.44):
        z = pt(0.5, yf, d)[2]
        t = caja("Travesano", (W * 1.7, 0.06, 0.022 * H), (0, y, z))
        t.data.materials.append(marco)
        mover(t, col)


def mesa_y_laptop(col, mats_ph, laptop=True):
    madera = mats_ph["wood_table_001"].copy()
    madera.name = "Mesa_madera"
    escala_uv(madera, 1.2)
    oscurecer(madera, (0.42, 0.36, 0.42))
    mesa = caja("Mesa", (3.0, 0.24, 0.3), (0, 0.0, -0.15))
    mesa.data.materials.append(madera)
    mover(mesa, col)
    if not laptop:
        return
    # portatil abierto en el borde derecho, con codigo en pantalla
    carcasa = mat_simple("Portatil", (0.07, 0.07, 0.09), 0.35, metal=0.6)
    x0, z0 = 0.245, 0.0
    ang = math.radians(-24)
    base = caja_redonda("PortatilBase", (0.2, 0.14, 0.008), (0, 0, 0.004), 0.002)
    base.data.materials.append(carcasa)
    tapa = caja_redonda("PortatilTapa", (0.2, 0.008, 0.125), (0, 0, 0), 0.002)
    tapa.data.materials.append(carcasa)
    scr = caja("PortatilPantalla", (0.186, 0.002, 0.112), (0, 0, 0))
    scr.data.materials.append(mat_codigo())
    # bisagra atras; pantalla inclinada hacia atras
    bpy.ops.object.empty_add(location=(0, 0.065, 0.008))
    bis = bpy.context.object
    bis.name = "PortatilBisagra"
    bis.rotation_euler = (math.radians(-12), 0, 0)
    tapa.location = (0, 0, 0.0625)
    scr.location = (0, -0.0055, 0.0625)
    padre_local([tapa, scr], bis)
    bpy.ops.object.empty_add(location=(x0, 0.03, z0))
    raiz = bpy.context.object
    raiz.name = "Portatil"
    raiz.rotation_euler = (0, 0, ang)
    padre_local([base, bis], raiz)
    for o in (base, tapa, scr, bis, raiz):
        mover(o, col)


def luces_set(col):
    luz("Clave", "AREA", (-0.55, -0.85, 0.65), (0, 0, 0), 26, (1.0, 0.76, 0.52), 0.6, col)
    apunta(bpy.data.objects["Clave"], (-0.02, 0, 0.1))
    luz("Contra", "AREA", (0.35, 0.55, 0.55), (0, 0, 0), 38, (0.72, 0.5, 1.0), 0.5, col)
    apunta(bpy.data.objects["Contra"], (0, 0, 0.1))
    luz("Relleno", "AREA", (0.65, -0.6, 0.25), (0, 0, 0), 6, (0.5, 0.65, 1.0), 0.8, col)
    apunta(bpy.data.objects["Relleno"], (0, 0, 0.1))


def fondo_gris(cam, col, top, bot, d=3.0, solid=False):
    """Plano de fondo con degradado vertical (colores display aprox.) sin horizonte."""
    z0, z1 = pt(0.5, 1.0, d, cam)[2], pt(0.5, 0.0, d, cam)[2]
    m = mat_gradiente_z("FondoGris", z0, z1, [(0.0, bot), (1.0, top)], 1.0, bot)
    h = alto_d(d, cam)
    o = caja("FondoGris", (ancho_d(d, cam) * 2, 0.05, h * 1.5), (0, -cam["D"] + d, (z0 + z1) / 2))
    o.data.materials.append(m)
    mover(o, col)


def sombra_blob(nombre, centro, rx, ry, col, alpha=0.95):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(centro[0], centro[1], 0.0008))
    o = bpy.context.object
    o.name = nombre
    o.scale = (rx * 2, ry * 2, 1)
    m = bpy.data.materials.new("Sombra_" + nombre)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vm = nt.nodes.new("ShaderNodeVectorMath")
    vm.operation = "DISTANCE"
    nt.links.new(tc.outputs["UV"], vm.inputs[0])
    vm.inputs[1].default_value = (0.5, 0.5, 0)
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position, r.color_ramp.elements[1].position = 0.0, 0.5
    r.color_ramp.elements[0].color, r.color_ramp.elements[1].color = (alpha, alpha, alpha, 1), (0, 0, 0, 1)
    nt.links.new(vm.outputs["Value"], r.inputs["Fac"])
    sq = nt.nodes.new("ShaderNodeMath")
    sq.operation = "POWER"
    sq.inputs[1].default_value = 1.6
    nt.links.new(r.outputs["Color"], sq.inputs[0])
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0, 0, 0, 1)
    mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(sq.outputs[0], mx.inputs[0])
    nt.links.new(tr.outputs[0], mx.inputs[1])
    nt.links.new(em.outputs[0], mx.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    try:
        m.surface_render_method = "BLENDED"
    except Exception:
        pass
    o.data.materials.append(m)
    mover(o, col)


def crear_camara(lens, sx, sy):
    d = bpy.data.cameras.new("Cam")
    d.sensor_fit = "VERTICAL"
    d.sensor_height = SENS
    d.lens = lens
    d.shift_x, d.shift_y = sx, sy
    d.clip_start, d.clip_end = 0.05, 100
    o = bpy.data.objects.new("Cam", d)
    o.rotation_euler = (math.pi / 2, 0, 0)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.scene.camera = o
    return o


def mundo(color, fuerza=1.0):
    w = bpy.data.worlds.new("Mundo")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (*color, 1)
    bg.inputs["Strength"].default_value = fuerza
    w.color = color


# ---------------------------------------------------------------- main
def main():
    a = args()
    T = json.load(open(a.tiempos, encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    sc = bpy.context.scene
    modo = a.modo
    resol = {"sin_nada": (1080, 960), "con_las_3": (1080, 960)}.get(modo, (1080, 1920))
    sc.render.resolution_x, sc.render.resolution_y = resol
    sc.render.fps = FPS
    sc.render.engine = "BLENDER_WORKBENCH" if modo == "viewport" else "BLENDER_EEVEE"
    if modo != "viewport":
        sc.eevee.taa_render_samples = a.muestras
        try:
            sc.eevee.use_raytracing = True
        except AttributeError:
            pass
    sc.view_settings.view_transform = "Standard" if modo == "viewport" else "AgX"
    sc.view_settings.look = "None" if modo == "viewport" else "AgX - Medium High Contrast"

    T0 = T["t_set_ini"] if modo in ("set", "viewport") else 0.0
    n_def = {"sin_nada": 90, "con_las_3": 90, "gris": 190,
             "set": int(round((T["t_total"] - T["t_set_ini"]) * FPS)) + 1, "viewport": 1}[modo]
    nfr = a.frames or n_def
    sc.frame_start, sc.frame_end = 1, nfr
    if a.still is None and modo == "viewport":
        a.still = "11.5"
    still = a.still is not None
    if still:
        f_still = 1 + int(round((float(a.still) - T0) * FPS))
        f_still = max(1, f_still)
        frames = [f_still]
    else:
        frames = list(range(1, nfr + 1))
    A = Anim(frames, T0, still)

    entorno, hero, anim_col = coleccion("01_Entorno"), coleccion("02_Hero"), coleccion("03_Animacion")
    lc = coleccion("04_Luces")

    # ---- materiales de los personajes
    if modo == "sin_nada":
        mats = {
            "pompi": mat_mate("Pompi", (0.95, 0.20, 0.14)), "pompi_osc": mat_mate("PompiOsc", (0.85, 0.18, 0.13)),
            "ojo": mat_mate("Ojo", (0.012, 0.012, 0.015)), "brillo": None, "moflete": mat_mate("Moflete", (0.95, 0.4, 0.4)),
        }
    else:
        mats = {
            "pompi": mat_simple("Pompi", (0.95, 0.16, 0.13), 0.45, coat=0.15),
            "pompi_osc": mat_simple("PompiOsc", (0.8, 0.2, 0.18), 0.5),
            "ojo": mat_simple("Ojo", (0.01, 0.01, 0.015), 0.08, coat=1.0),
            "brillo": mat_simple("Brillo", (1, 1, 1), 0.2, (1, 1, 1), 4.0),
            "moflete": mat_simple("Moflete", (1.0, 0.45, 0.55), 0.6),
            "tico": mat_simple("Tico", (0.2, 0.85, 0.62), 0.35, coat=0.6),
            "pantalla": mat_simple("Pantalla", (0.01, 0.015, 0.02), 0.15, coat=1.0),
            "led": mat_simple("Led", (0.5, 1, 0.95), 0.3, (0.45, 1.0, 0.95), 6.0),
            "led_calido": mat_simple("LedCalido", (1, 0.8, 0.3), 0.3, (1.0, 0.65, 0.2), 8.0),
            "tico_metal": mat_simple("TicoMetal", (0.55, 0.58, 0.62), 0.3, metal=1.0),
        }
    mats_ph = {}
    if modo in ("set", "viewport", "con_las_3"):
        for n in {"wood_table_001", "marble_01", "denim_fabric", "metal_plate", "curly_teddy_natural", "leather_red_02"}:
            mats_ph[n] = cargar_ph(n)
        for n, s in (("marble_01", 1.0), ("denim_fabric", 4.0), ("metal_plate", 3.0), ("curly_teddy_natural", 3.0),
                     ("leather_red_02", 4.0), ("wood_table_001", 3.0)):
            escala_uv(mats_ph[n], s)
        blanquear(mats_ph["marble_01"])
        if modo in ("set", "viewport"):
            for n, c in (("marble_01", (0.8, 0.8, 0.82)), ("denim_fabric", (0.2, 0.3, 0.55)), ("metal_plate", (0.5, 0.5, 0.5)),
                         ("curly_teddy_natural", (0.9, 0.8, 0.65)), ("leather_red_02", (0.5, 0.1, 0.08)),
                         ("wood_table_001", (0.35, 0.2, 0.1))):
                mats_ph[n].diffuse_color = (*c, 1)

    cam_obj = None
    if modo in ("sin_nada", "con_las_3"):
        # primer plano grande de Pompi, algo girado 3/4 y girando despacio
        yf_c = 0.43 if modo == "sin_nada" else 0.47
        D = 0.9
        lens = 85.0
        cam = dict(lens=lens, D=D, zc=0.1, sx=0.0, sy=yf_c - 0.5, asp=1080 / 960)
        P = pompi(hero, mats, 0.0, 1.0, brillos=(modo != "sin_nada"))
        envolver_pop(P, hero, 0.0)
        cam_obj = crear_camara(lens, 0.0, cam["sy"])
        cam_obj.location = (0, -D, cam["zc"])
        giro = lambda t: math.radians(40 - 30 * t / 3.0)
        animar_pompi(A, P, giro=giro)
        if modo == "sin_nada":
            mundo((0.02, 0.02, 0.02))
            fondo_gris(cam, entorno, (0.052, 0.052, 0.052), (0.080, 0.080, 0.080), d=3.0)
            luz("Sol", "AREA", (-0.5, -0.8, 0.7), (0, 0, 0), 24, (1, 1, 1), 0.7, lc)
            apunta(bpy.data.objects["Sol"], (0, 0, 0.1))
            luz("Relleno", "AREA", (0.6, -0.5, 0.2), (0, 0, 0), 5, (1, 1, 1), 0.8, lc)
            apunta(bpy.data.objects["Relleno"], (0, 0, 0.1))
        else:
            # Pompi de marmol brillante en el set nocturno
            marm = mats_ph["marble_01"]
            for o in [P["cuerpo"]] + P["orejas"] + P["brazos"]:
                o.data.materials.clear()
                o.data.materials.append(marm)
            mundo((0.02, 0.014, 0.05))
            ciudad(entorno, False)
            ventanal(entorno)
            guirnalda(entorno, False)
            mesa_y_laptop(entorno, mats_ph, laptop=False)
            luces_set(lc)
            bpy.data.objects["Clave"].data.energy = 45
        # el primer plano no usa mats_ph de tico
    elif modo == "gris":
        D = 1.04
        cam = dict(REF, D=D, zc=REF["zc"] * D / REF["D"], sx=0.0)
        P = pompi(hero, mats, POMPI_X, POMPI_K)
        C = tico(hero, mats, TICO_X, TICO_K)
        envolver_pop(P, hero, POMPI_X)
        envolver_pop(C, hero, TICO_X)
        cam_obj = crear_camara(REF["lens"], cam["sx"], REF["sy"])
        animar_pompi(A, P)
        animar_tico(A, T, C, None, [])
        mundo((0.02, 0.02, 0.02))
        fondo_gris(cam, entorno, (0.037, 0.037, 0.037), (0.070, 0.070, 0.070), d=2.6)
        sombra_blob("sP", (POMPI_X, -0.01), 0.17, 0.13, entorno)
        sombra_blob("sT", (TICO_X, 0.0), 0.16, 0.13, entorno)
        luz("Clave", "AREA", (-0.5, -0.9, 0.7), (0, 0, 0), 26, (1.0, 0.93, 0.85), 0.7, lc)
        apunta(bpy.data.objects["Clave"], (0, 0, 0.1))
        luz("Relleno", "AREA", (0.7, -0.6, 0.3), (0, 0, 0), 7, (0.8, 0.88, 1.0), 0.9, lc)
        apunta(bpy.data.objects["Relleno"], (0, 0, 0.1))
        luz("Contra", "AREA", (0.2, 0.6, 0.6), (0, 0, 0), 24, (0.8, 0.7, 1.0), 0.6, lc)
        apunta(bpy.data.objects["Contra"], (0, 0, 0.1))
        D_f = lambda t: D * (1 - 0.03 * min(1.0, t / 6.3))
        A.obj(cam_obj, "location", 1, lambda t: -D_f(t))
        A.obj(cam_obj, "location", 2, lambda t: REF["zc"] * D_f(t) / REF["D"])
    else:  # set / viewport
        viewport = modo == "viewport"
        P = pompi(hero, mats, POMPI_X, POMPI_K)
        C = tico(hero, mats, TICO_X, TICO_K)
        envolver_pop(P, hero, POMPI_X)
        envolver_pop(C, hero, TICO_X)
        cam_obj = crear_camara(REF["lens"], REF["sx"], REF["sy"])
        mundo((0.02, 0.014, 0.05))
        ciudad(entorno, viewport)
        ventanal(entorno)
        guirnalda(entorno, viewport)
        mesa_y_laptop(entorno, mats_ph)
        luces_set(lc)
        # --- animaciones
        animar_pompi(A, P)
        feliz, enf = animar_tico(A, T, C, T["tico_enfadado_desde"], [tuple(x) for x in T["tico_contento"]], fase=0.6)
        cambios = [m["t"] for m in T["materiales_pompi"]]
        mats_dup = []
        for m in T["materiales_pompi"]:
            mm = mats_ph[m["asset"]]
            mats_dup.append(mm)
        piezas_p = [P["cuerpo"]] + P["orejas"] + P["brazos"]
        anim_materiales(A, piezas_p, mats_dup, anim_col, cambios, T["t_pompi_vuelve_coral"])
        ev_p = cambios + [T["t_pompi_vuelve_coral"]]
        animar_pop(A, P["pop"], ev_p)
        fp, mfp = destello("DestelloPompi", anim_col, (POMPI_X, 0, 0.1 * POMPI_K + 0.02), 0.15 * POMPI_K + 0.02)
        animar_destello(A, fp, mfp, ev_p)
        # Tico a marmol
        marm = mats_ph["marble_01"]
        d_t = duplicar(C["cuerpo"], marm, anim_col)
        t_m = T["t_tico_marmol"]
        A.obj(C["cuerpo"], "hide_render", None, lambda t: t >= t_m)
        A.obj(C["cuerpo"], "hide_viewport", None, lambda t: t >= t_m)
        A.obj(d_t, "hide_render", None, lambda t: t < t_m)
        A.obj(d_t, "hide_viewport", None, lambda t: t < t_m)
        animar_pop(A, C["pop"], [t_m])
        ft, mft = destello("DestelloTico", anim_col, (TICO_X, 0.01, 0.12 * TICO_K), 0.14 * TICO_K + 0.02)
        animar_destello(A, ft, mft, [t_m])
        # LED rojo al enfadarse
        if T.get("tico_enfadado_desde") is not None:
            te = T["tico_enfadado_desde"]
            led = mats["led"]
            rojo = (1.0, 0.10, 0.04)
            cian = (0.45, 1.0, 0.95)
            for i in range(3):
                A.nodo(led, "Principled BSDF", "Emission Color", i, lambda t, i=i: lerp(cian[i], rojo[i], suave((t - te) / 0.25)))
                A.nodo(led, "Principled BSDF", "Base Color", i, lambda t, i=i: lerp((0.5, 1, 0.95)[i], (0.5, 0.02, 0.01)[i], suave((t - te) / 0.25)))
            A.nodo(led, "Principled BSDF", "Emission Strength", None, lambda t: lerp(6.0, 1.6, suave((t - te) / 0.25)))
        # camara: empuje lento + acercamiento
        t_ini, t_fin = T["t_set_ini"], T["t_total"]
        a0, a1 = T["camara_cerca"]

        def factor(t):
            up = suave((t - a0) / 1.1)
            down = suave((t - (a1 - 1.1)) / 1.1)
            return 1 + 0.15 * (up - down)

        def dist(t):
            base = REF["D"] * (1 - 0.04 * (t - t_ini) / (t_fin - t_ini))
            return base / factor(t)
        A.obj(cam_obj, "location", 1, lambda t: -dist(t))
        A.obj(cam_obj, "location", 2, lambda t: REF["zc"] * dist(t) / REF["D"])
        if viewport:
            sh = sc.display.shading
            sh.light, sh.color_type = "STUDIO", "TEXTURE"
            sh.show_shadows, sh.show_cavity = True, True
            sh.show_object_outline = False
            try:
                sh.cavity_type = "BOTH"
            except Exception:
                pass
    if cam_obj is not None and cam_obj.animation_data is None:
        pass
    A.ejecutar()
    if a.blend:
        bpy.ops.wm.save_as_mainfile(filepath=a.blend)
    if a.sin_render:
        return
    out = Path(a.salida)
    out.mkdir(parents=True, exist_ok=True)
    if still:
        sc.frame_set(frames[0])
        sc.render.filepath = str(out / ("still_%s.png" % a.still))
        bpy.ops.render.render(write_still=True)
    else:
        sc.render.image_settings.file_format = "PNG"
        sc.render.filepath = str(out / "f_")
        bpy.ops.render.render(animation=True)


main()
