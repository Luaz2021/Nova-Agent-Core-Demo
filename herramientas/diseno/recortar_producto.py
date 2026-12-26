r"""
RECORTAR PRODUCTO (13/12/2026, Claude). Recorte de foto de producto con calidad de web profesional.
Receta en GUIA_RECORTE_PRODUCTO.md (misma carpeta).

Pasos: BiRefNet (rembg) -> alfa alisado (desenfoque 0,6 px + recorte del halo) -> [--vidrio] transmision: la pared
transparente pasa a alfa parcial gris (modelo 'fondo liso + gris') -> descontaminar color del borde (pymatting) -> luz de borde (solo con --web) -> capa de sombra aparte
-> HOJA DE VERIFICACION (bordes ampliados x4 sobre claro / oscuro / color de la web). Nada se usa sin mirar la hoja.

  <python del entorno de fotos> recortar_producto.py <foto> [<foto> ...] [opciones]
     --salida DIR        carpeta de salida (por defecto, junto a la foto, en .\recortes)
     --web R,G,B         color del fondo de la web: light wrap hacia ese color y columna de la hoja (por defecto, el de la foto)
     --vidrio            paso de TRANSMISION (vaso/botella de plastico o vidrio): la pared transparente deja de llevar el color
                         del fondo viejo. Automatico con guardas; NO va por defecto (si falla, hace agujeros en el producto)
     --vidrio-caja X0,Y0,X1,Y1   igual pero solo dentro de esa caja (p. ej. el aro del vaso); sin el limite del 15 %
     --sin-wrap          sin luz de borde aunque se de --web
     --recorta           recorta el PNG al objeto + margen (por defecto mantiene el encuadre)
     --mascara PNG       usa esta mascara en vez de BiRefNet (pruebas, o mascara retocada a mano)

Salida: 0 bien, 1 alguna foto no se recorta, 3 falta RAM libre para el modelo (no se carga).
Crea <nombre>.png (RGBA), <nombre>_sombra.png (capa de sombra) y <nombre>_hoja.png (verificacion).
Entorno: Python 3.12 con rembg, onnxruntime-gpu, pymatting, opencv-python-headless, scipy (venv aparte; rembg no va en 3.14).
"""
import argparse
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recortar_capas import fondo_modelo  # noqa: E402  fondo liso como superficie suave (admite degradado leve)


# ---------------------------------------------------------------- mascara
_SESIONES = {}


class SinMemoria(RuntimeError):
    """No hay RAM para seguir con el modelo."""


def mascara_birefnet(rgb_u8, modelo="birefnet-general"):
    """Alfa 0-1 de BiRefNet (rembg), en GPU si hay CUDA (~1 s/foto en una RTX 3060; la 1a vez baja ~1 GB de modelo).
    Import perezoso: los tests no necesitan el modelo."""
    if modelo not in _SESIONES:
        # RTX 50: CUDA compila sus nucleos la 1a vez (~4 min) y no caben en la cache de 1 GB por defecto: se repetia en cada foto
        os.environ.setdefault("CUDA_CACHE_MAXSIZE", str(4 * 1024 ** 3))
        import onnxruntime as ort
        try:
            ort.preload_dlls()   # DLL de CUDA/cuDNN de los paquetes nvidia-* de pip
        except Exception:
            pass
        from rembg import new_session
        ses = new_session(modelo, providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
        if "CUDAExecutionProvider" not in ses.inner_session.get_providers():   # CUDA figura pero no ha arrancado
            print("[aviso] el modelo va por CPU: mas lento y con mas RAM (GUIA_RECORTE_PRODUCTO.md, punto 0)", flush=True)
            aviso = freno_ram(ram_libre_gb(), False)
            if aviso:
                raise SinMemoria(aviso)
        _SESIONES[modelo] = ses
    from rembg import remove
    m = remove(Image.fromarray(rgb_u8), session=_SESIONES[modelo], only_mask=True)
    return np.asarray(m).astype(np.float32) / 255


RAM_MIN_GPU, RAM_MIN_CPU = 3.0, 6.0   # GB libres para cargar BiRefNet (~1 GB en disco); la de CPU es una estimacion


def ram_libre_gb():
    """RAM fisica libre en GB; None si no se puede saber."""
    if sys.platform != "win32":
        try:  # Linux; en macOS no existe SC_AVPHYS_PAGES y se prueba con psutil
            return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1024 ** 3
        except (AttributeError, ValueError, OSError):
            try:
                import psutil
                return psutil.virtual_memory().available / 1024 ** 3
            except ImportError:
                return None
    import ctypes

    class Estado(ctypes.Structure):
        _fields_ = [("largo", ctypes.c_ulong), ("carga", ctypes.c_ulong)] + [
            (n, ctypes.c_ulonglong) for n in ("total", "libre", "pag_t", "pag_l", "vir_t", "vir_l", "ext")]
    e = Estado()
    e.largo = ctypes.sizeof(e)
    try:
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e))
    except AttributeError:
        return None
    return e.libre / 1024 ** 3 if ok else None


def freno_ram(libre, con_gpu):
    """Aviso si cargar el modelo puede dejar el equipo colgado; vacio si hay sitio (23/12, equipo con 16 GB de RAM o menos)."""
    minimo = RAM_MIN_GPU if con_gpu else RAM_MIN_CPU
    if libre is None or libre >= minimo:
        return ""
    return (f"solo hay {libre:.1f} GB de RAM libre y el modelo necesita {minimo:.0f} GB ({'GPU' if con_gpu else 'CPU, sin CUDA'}). "
            "No se carga: cierra programas y repite. NO uses otro recorte peor en su lugar: dilo.")


def diagnostico(alfa):
    """Avisos antes de seguir: textura a sangre (nada que recortar) o mascara vacia."""
    cob = float((alfa > 0.5).mean())
    if cob > 0.85:
        return f"la mascara cubre el {cob:.0%} de la foto: parece una textura/fondo a sangre, no un producto. No se recorta."
    if cob < 0.003:
        return "la mascara esta casi vacia: el modelo no ve producto. Revisa la foto."
    return ""


# ---------------------------------------------------------------- alfa
def alisar_alfa(alfa, sigma=0.6, bajo=0.08, alto=0.92):
    """Alisa los escalones de pixel y aprieta el tramo bajo del alfa (donde vive el halo). El interior opaco no se toca.
    13/12: sustituye al guided filter de la receta D (metia motas y engordaba el borde sobre fondo oscuro)."""
    a = ndimage.gaussian_filter(alfa.astype(np.float32), sigma) if sigma > 0 else alfa.astype(np.float32)
    a = np.clip((a - bajo) / (alto - bajo), 0, 1)
    return np.where(alfa > 0.995, 1.0, a).astype(np.float32)


def es_fondo_liso(rgb, tol=0.06):
    """True si el borde de la foto es un color liso (o degradado suave): condicion para el paso de vidrio."""
    bg = fondo_modelo(rgb)
    m = 24
    borde = np.zeros(rgb.shape[:2], bool)
    borde[:m], borde[-m:], borde[:, :m], borde[:, -m:] = True, True, True, True
    err = np.sqrt(((rgb - bg) ** 2).sum(-1))[borde]
    return float(np.percentile(err, 95)) < tol, bg


def ajuste_gris(rgb, bg):
    """Modelo de plastico/vidrio transparente: I = (1-a)*fondo + a*g, con g un gris 0-1 (brillo o sombra neutros).
    Minimos cuadrados por pixel en (a*g, a); si g se sale de [0,1] se fija al limite y se reajusta a.
    Devuelve (a, g, residuo). Residuo pequeno = el pixel 'es fondo visto a traves de algo incoloro'."""
    v = rgb - bg
    one = np.ones(3, np.float32)
    s11 = 3.0
    s12 = -bg.sum(-1)
    s22 = (bg * bg).sum(-1)
    b1 = v.sum(-1)
    b2 = -(v * bg).sum(-1)
    det = s11 * s22 - s12 * s12
    det = np.where(np.abs(det) < 1e-6, 1e-6, det)
    u = (s22 * b1 - s12 * b2) / det
    a = (s11 * b2 - s12 * b1) / det
    seguro = np.where(np.abs(a) > 1e-4, a, 1.0)
    g = np.where(np.abs(a) > 1e-4, u / seguro, 0.5)
    for lim in (1.0, 0.0):
        fuera = (g > 1) if lim == 1.0 else (g < 0)
        d = lim * one - bg
        aa = (v * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-6)
        a = np.where(fuera, aa, a)
        g = np.where(fuera, lim, g)
    pred = a[..., None] * (g[..., None] * one - bg)
    r = np.sqrt(((v - pred) ** 2).sum(-1))
    return a.astype(np.float32), np.clip(g, 0, 1).astype(np.float32), r.astype(np.float32)


def vidrio(rgb, alfa, bg, tol=0.035, max_frac=0.15, caja=None, min_px=40, sigma=1.2, max_hueco=600):
    """TRANSMISION (13/12): BiRefNet mete el plastico transparente como OPACO y con el color del fondo viejo dentro
    (aro azul marino en un vaso sobre azul). Dentro del objeto principal, los pixeles que se explican como
    'fondo + un gris' pasan a alfa parcial con color gris: sobre otro fondo se ve ese fondo a traves del plastico.
    Guardas: solo el objeto mas grande (no fruta suelta), solo zonas que tocan el contorno exterior (no brillos del
    liquido), sin motas, y si la zona supera max_frac del objeto se
    desactiva (producto del mismo tono que el fondo + blanco, p. ej. leche de coco sobre crema).
    Devuelve (alfa, peso 0-1 de la zona de vidrio, F_gris, aviso)."""
    vacio = np.zeros(alfa.shape, np.float32)
    nucleo = alfa > 0.5
    etq, n = ndimage.label(nucleo)
    if not n:
        return alfa, vacio, None, ""
    tam = ndimage.sum(nucleo, etq, range(1, n + 1))
    principal = etq == (int(np.argmax(tam)) + 1)
    a_fit, g, r = ajuste_gris(rgb, bg)
    cand = principal & (r < tol) & (a_fit > -0.05) & (a_fit < 0.9)
    if caja is not None:
        x0, y0, x1, y1 = caja
        dentro = np.zeros_like(cand)
        dentro[y0:y1, x0:x1] = True
        cand &= dentro
    cand = ndimage.binary_opening(cand, iterations=1)
    # el plastico de un vaso llega al contorno exterior; los brillos del liquido son manchas interiores
    contorno = principal & ~ndimage.binary_erosion(principal, iterations=3)
    e2, k = ndimage.label(cand)
    if k:
        t2 = ndimage.sum(cand, e2, range(1, k + 1))
        toca = ndimage.maximum(contorno, e2, range(1, k + 1))
        cand = np.isin(e2, [i for i, (t, c) in enumerate(zip(t2, toca), 1) if t >= min_px and c])
    frac = float(cand.sum()) / max(int(principal.sum()), 1)
    if caja is None and frac > max_frac:
        return alfa, vacio, None, (f"vidrio: la zona 'fondo + gris' es el {frac:.0%} del producto (producto del tono del "
                                   "fondo): paso desactivado. Usa --vidrio-caja para acotarlo o repite la foto sobre fondo contrastado.")
    if not cand.any():
        return alfa, vacio, None, ""
    # alfa y gris suavizados solo con vecinos de la zona (convolucion normalizada): quita el grano del JPEG
    c = cand.astype(np.float32)
    den = np.maximum(ndimage.gaussian_filter(c, sigma), 1e-4)
    a_s = ndimage.gaussian_filter(np.clip(a_fit, 0, 1) * c, sigma) / den
    g_s = ndimage.gaussian_filter(g * c, sigma) / den
    # huecos pequenos dentro de la zona (motas del color del fondo que no encajan): toman el valor del vecino
    huecos = ndimage.binary_fill_holes(cand) & ~cand
    e3, k3 = ndimage.label(huecos)
    if k3:
        t3 = ndimage.sum(huecos, e3, range(1, k3 + 1))
        huecos = np.isin(e3, [i for i, t in enumerate(t3, 1) if t <= max_hueco]) & principal
        if huecos.any():
            idx = ndimage.distance_transform_edt(~cand, return_distances=False, return_indices=True)
            a_s = np.where(huecos, a_s[idx[0], idx[1]], a_s)
            g_s = np.where(huecos, g_s[idx[0], idx[1]], g_s)
            cand = cand | huecos
    w = np.clip(ndimage.gaussian_filter(cand.astype(np.float32), 1.0) * 1.5, 0, 1) * principal
    if caja is not None:   # borde de la caja difuminado: sin corte recto
        x0, y0, x1, y1 = caja
        m = np.zeros(alfa.shape, np.float32)
        m[y0:y1, x0:x1] = 1
        w = w * np.clip(ndimage.gaussian_filter(m, 6) * 2 - 0.5, 0, 1)
    nuevo = alfa * (1 - w) + np.minimum(alfa, a_s) * w
    F_gris = np.repeat(g_s[..., None], 3, axis=2)
    return nuevo.astype(np.float32), w.astype(np.float32), F_gris, ""


def desmezclar(rgb, alfa, bg, zona, F_gris=None):
    """Color del primer plano: pymatting (descontamina el borde); en la zona de vidrio, el gris del modelo."""
    from pymatting import estimate_foreground_ml
    F = estimate_foreground_ml(rgb.astype(np.float64), alfa.astype(np.float64)).astype(np.float32)
    if F_gris is not None and zona.any():
        w = zona.astype(np.float32)[..., None]   # peso 0-1: mezcla suave, sin costura con el liquido
        F = F * (1 - w) + F_gris * w
    return F


def luz_de_borde(F, alfa, color, fuerza=0.18):
    """Light wrap: en la franja del borde entra un poco del color del fondo de destino (evita el 'pegado')."""
    ero = ndimage.minimum_filter(alfa, size=9)
    banda = ndimage.gaussian_filter(alfa, 3) * (1 - alfa) + alfa * (1 - ero)
    banda = np.clip(banda, 0, 1)[..., None] * fuerza
    return F * (1 - banda) + np.asarray(color, np.float32) * banda


def sombra(alfa, desplaz=None, blur=None, opacidad=0.28):
    """Capa de sombra suave aparte (se coloca debajo en la web; o usar CSS filter: drop-shadow)."""
    h, w = alfa.shape
    desplaz = desplaz or int(h * 0.023)
    blur = blur or h * 0.018
    s = ndimage.gaussian_filter(alfa, blur)
    s = np.roll(s, desplaz, axis=0)
    s[:desplaz] = 0
    return np.clip(s * opacidad, 0, 1)


# ---------------------------------------------------------------- hoja de verificacion
def puntos_de_borde(alfa, n=4):
    """Centros para ampliar: izquierda y derecha del objeto principal a media altura, base, y la pieza mas alejada."""
    h, w = alfa.shape
    m = alfa > 0.5
    etq, k = ndimage.label(m)
    if not k:
        return [(w // 2, h // 2)]
    tam = ndimage.sum(m, etq, range(1, k + 1))
    prin = etq == (int(np.argmax(tam)) + 1)
    ys, xs = np.nonzero(prin)
    y0, y1 = ys.min(), ys.max()
    pts = []
    for fy in (0.3, 0.55, 0.8):
        y = int(y0 + (y1 - y0) * fy)
        fila = np.nonzero(prin[y])[0]
        if fila.size:
            pts += [(int(fila.min()), y), (int(fila.max()), y)]
    col = np.nonzero(prin[:, int(xs.mean())])[0]
    if col.size:
        pts.append((int(xs.mean()), int(col.max())))
    # pieza suelta mas grande distinta del principal (fruta, gota)
    if k > 1:
        orden = np.argsort(tam)[::-1]
        for j in orden[1:2]:
            yy, xx = np.nonzero(etq == j + 1)
            pts.append((int(xx.mean()), int(yy.min())))
    return pts[:8]


def mapa_vidrio(rgb, zona, ancho):
    """Foto original con la zona tratada como vidrio en verde: si hay verde en liquido o fruta, es un falso positivo."""
    o = rgb.copy()
    o[zona] = o[zona] * 0.35 + np.array([0, 1, 0], np.float32) * 0.65
    im = Image.fromarray((o * 255).astype(np.uint8))
    im = im.resize((ancho, int(im.height * ancho / im.width)), Image.LANCZOS)
    ImageDraw.Draw(im).text((8, 8), "VERDE = tratado como vidrio. Verde fuera del vaso = falso positivo: usa --vidrio-caja",
                            fill=(255, 255, 0))
    return im


def componer(rgba_u8, color):
    base = Image.new("RGBA", rgba_u8.size, tuple(color) + (255,))
    return Image.alpha_composite(base, rgba_u8).convert("RGB")


def puntos_de_vidrio(zona, n=2):
    """Puntos para ampliar donde actuo el paso de vidrio (las zonas mas grandes): hay que mirarlos siempre."""
    etq, k = ndimage.label(zona)
    if not k:
        return []
    tam = ndimage.sum(zona, etq, range(1, k + 1))
    pts = []
    for j in np.argsort(tam)[::-1][:n]:
        yy, xx = np.nonzero(etq == j + 1)
        i = int(np.argmin(xx))
        pts.append((int(xx[i]) + 20, int(yy[i])))
    return pts


def hoja(variantes, alfa_ref, colores, lado=None, zoom=4, extra=()):
    """variantes: [(etiqueta, Image RGBA)]. Una fila por variante y punto; columnas = fondos. Devuelve Image."""
    w, h = variantes[0][1].size
    lado = lado or max(64, int(min(w, h) * 0.06))
    pts = list(extra) + puntos_de_borde(alfa_ref)
    L = lado * zoom
    filas = [(et, im, p) for p in pts for et, im in variantes]
    cab = 26
    sheet = Image.new("RGB", (len(colores) * (L + 12), len(filas) * (L + cab)), (128, 128, 128))
    d = ImageDraw.Draw(sheet)
    for i, (et, im, (cx, cy)) in enumerate(filas):
        x0 = int(np.clip(cx - lado // 2, 0, w - lado))
        y0 = int(np.clip(cy - lado // 2, 0, h - lado))
        trozo = im.crop((x0, y0, x0 + lado, y0 + lado))
        for j, (nom, c) in enumerate(colores):
            z = componer(trozo, c).resize((L, L), Image.NEAREST if zoom >= 4 else Image.LANCZOS)
            sheet.paste(z, (j * (L + 12), i * (L + cab) + cab))
            d.text((j * (L + 12) + 4, i * (L + cab) + 6), f"{et} / {nom} / ({cx},{cy}) x{zoom}", fill=(255, 255, 0))
    return sheet


def vista_completa(variantes, colores, ancho=520):
    w, h = variantes[0][1].size
    k = ancho / w
    sw, sh = int(w * k), int(h * k)
    s = Image.new("RGB", (sw * len(colores), sh * len(variantes)))
    for i, (_, im) in enumerate(variantes):
        for j, (_, c) in enumerate(colores):
            s.paste(componer(im, c).resize((sw, sh), Image.LANCZOS), (j * sw, i * sh))
    return s


# ---------------------------------------------------------------- tuberia
def a_rgba(F, alfa):
    return Image.fromarray((np.dstack([np.clip(F, 0, 1), np.clip(alfa, 0, 1)]) * 255 + 0.5).astype(np.uint8), "RGBA")


def procesar(rgb, alfa_bruto, web=None, con_vidrio=False, con_wrap=None, caja=None):
    """rgb float 0-1 HxWx3, alfa_bruto float 0-1. Devuelve dict con 'rgba', 'sombra', 'alfa', 'zona_vidrio', 'avisos'."""
    avisos = []
    liso, bg = es_fondo_liso(rgb)
    if con_wrap is None:   # la luz de borde solo tiene sentido si se sabe el fondo final de la web
        con_wrap = web is not None
    if web is None:
        web = tuple(float(v) for v in np.median(bg.reshape(-1, 3), axis=0))
    alfa = alisar_alfa(alfa_bruto)
    zona, F_gris = np.zeros(alfa.shape, np.float32), None
    if con_vidrio:
        if liso:
            alfa, zona, F_gris, av = vidrio(rgb, alfa, bg, caja=caja)
            if av:
                avisos.append(av)
        else:
            avisos.append("fondo no liso: paso de vidrio desactivado")
    F = desmezclar(rgb, alfa, bg, zona, F_gris)
    if con_wrap:
        F = luz_de_borde(F, alfa, web)
    return {"rgba": a_rgba(F, alfa), "sombra": sombra(alfa), "alfa": alfa, "zona_vidrio": zona > 0.05,
            "web": web, "avisos": avisos}


def recortar_caja(im, margen=24):
    caja = im.getchannel("A").point(lambda a: 255 if a > 12 else 0).getbbox()
    if not caja:
        return im
    return im.crop((max(caja[0] - margen, 0), max(caja[1] - margen, 0),
                    min(caja[2] + margen, im.width), min(caja[3] + margen, im.height)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Recorte de producto con hoja de verificacion")
    ap.add_argument("fotos", nargs="+")
    ap.add_argument("--salida")
    ap.add_argument("--web")
    ap.add_argument("--vidrio", action="store_true")
    ap.add_argument("--sin-wrap", action="store_true")
    ap.add_argument("--vidrio-caja")
    ap.add_argument("--recorta", action="store_true")
    ap.add_argument("--mascara")
    a = ap.parse_args(argv)
    web = tuple(int(v) / 255 for v in a.web.split(",")) if a.web else None
    caja = tuple(int(v) for v in a.vidrio_caja.split(",")) if a.vidrio_caja else None
    if not a.mascara:
        import onnxruntime as ort
        aviso = freno_ram(ram_libre_gb(), "CUDAExecutionProvider" in ort.get_available_providers())
        if aviso:
            print(f"[ram] {aviso}")
            return 3
    fallos = 0
    for foto in a.fotos:
        src = Path(foto)
        out = Path(a.salida) if a.salida else src.parent / "recortes"
        out.mkdir(parents=True, exist_ok=True)
        u8 = np.asarray(Image.open(src).convert("RGB"))
        rgb = u8.astype(np.float32) / 255
        if a.mascara:
            alfa_b = np.asarray(Image.open(a.mascara).convert("L")).astype(np.float32) / 255
        else:
            try:
                alfa_b = mascara_birefnet(u8)
            except SinMemoria as e:
                print(f"[ram] {e}")
                return 3
        aviso = diagnostico(alfa_b)
        if aviso:
            print(f"[no] {src.name}: {aviso}")
            fallos += 1
            continue
        r = procesar(rgb, alfa_b, web, a.vidrio or caja is not None, False if a.sin_wrap else None, caja)
        rgba = r["rgba"]
        sh = Image.fromarray((np.dstack([np.zeros(rgb.shape, np.float32), r["sombra"]]) * 255).astype(np.uint8), "RGBA")
        c_web = tuple(int(v * 255) for v in r["web"])
        colores = [("claro", (245, 245, 245)), ("oscuro", (20, 20, 24)), ("web", c_web)]
        crudo = a_rgba(rgb, alfa_b)
        h = hoja([("bruto", crudo), ("final", rgba)], r["alfa"], colores, extra=puntos_de_vidrio(r["zona_vidrio"]))
        v = vista_completa([("final", rgba)], colores)
        partes = [v]
        if r["zona_vidrio"].any():
            partes.append(mapa_vidrio(rgb, r["zona_vidrio"], v.width))
        partes.append(h)
        lienzo = Image.new("RGB", (max(p.width for p in partes), sum(p.height for p in partes)), (128, 128, 128))
        y = 0
        for p in partes:
            lienzo.paste(p, (0, y))
            y += p.height
        if a.recorta:
            rgba = recortar_caja(rgba)
        rgba.save(out / f"{src.stem}.png", optimize=True)
        sh.save(out / f"{src.stem}_sombra.png", optimize=True)
        lienzo.save(out / f"{src.stem}_hoja.png")
        extra = f" vidrio:{int(r['zona_vidrio'].sum())}px" if r["zona_vidrio"].any() else ""
        for av in r["avisos"]:
            print(f"[aviso] {src.name}: {av}")
        print(f"[ok] {src.stem}.png{extra} -> MIRA {src.stem}_hoja.png antes de usarlo", flush=True)
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
