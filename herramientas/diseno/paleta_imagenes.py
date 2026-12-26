r"""
NOVA · PALETA DE LAS IMAGENES (06/12/2026). Mide el color de verdad: extrae la paleta de las imagenes de Flow, la compara con la
declarada en direccion_arte.md y con la marca, y busca en el codigo de la web los colores que no salen de ninguna imagen.
Es la comprobacion del METODO_DISENADOR.md (seccion 2.d, pasos 3 y 5): "nunca se entrega una web con colores que no salen en sus imagenes"
(salir = misma familia de tono, ver criterio abajo).

Todo en OKLab (Ottosson): la distancia euclidea es una diferencia de color perceptual (deltaE OK). Sin dependencias nuevas: Pillow + numpy.

CRITERIO DE COLOR "DE DISENADOR" (06/12/2026, familia de tono). Un disenador no copia el hex de la foto: toma la FAMILIA de tono de las
imagenes y la oscurece, aclara o satura (vino oscuro #3B0A14 sale del rojo del jamon). Medirlo literal daba falsos positivos. Un color de
la web o declarado CASA si cumple UNA de estas vias:
  A) Via rapida, exacta: deltaE OK <= UMBRAL_CASA (0.06), croma que no difiere mas de 0.03 y, si los dos son cromaticos, tonos a <= 40 grados.
     (0.02 es la diferencia minima visible, JND en OKLab; un color y "el mismo de la foto" quedan a 0.00-0.04; otro tono queda a 0.09-0.45.
     Las guardas de croma/tono existen porque en sombras OKLab comprime: el azul #101F35 esta a 0.058 del carbon calido #1E1A17.)
  B) Familia de tono: el color tiene croma >= CROMA_MATIZ (0.03, "tiene matiz") y su tono (hue OKLCH) esta a <= MAX_DTONO_FAMILIA (30 grados)
     de una FAMILIA SIGNIFICATIVA de las imagenes o de un color cromatico de la marca. La luminosidad y el croma varian libremente, salvo que
     el croma no puede pasar de FACTOR_CROMA (2.5) veces el croma maximo (percentil 98) de esa familia en las imagenes: asi no cuelan neones.
     30 grados es lo que separa rojo/vino/rosado/salmon (misma familia) de ambar u azul (otro mundo); el azul del cortador queda a 100+ grados.
  C) Casi neutro (croma < CROMA_MATIZ): casa si es neutro puro-ish (croma < CROMA_NEUTRO 0.012) o si su leve matiz cae en una familia de las
     imagenes (<= 30 grados). Blanco y negro puros no fallan nunca: solo AVISO (es_blanco_negro).
FAMILIAS DE TONO de las imagenes (tonos()): histograma de tono (hue OKLCH, 72 casillas de 5 grados) solo con pixeles de croma >= CROMA_MIN_TONO
(0.04) y luminosidad 0.10-0.97, ponderado por croma x area; se toma la ventana de +-10 grados mas pesada, se retira y se repite; cuenta como
familia la que pesa >= PESO_MIN_FAMILIA (5 %) del peso cromatico total. Asi el rojo vivo del jamon sale como familia aunque el centroide del
k-means sea un marron. Para que dominen los tonos reales, extraer() y tonos() quitan los bordes planos casi negros/blancos (letterbox) y
pesan poco (PESO_EXTREMO 0.1) los pixeles casi negros (L < 0.12) o casi blancos (L > 0.97).

Uso (CLI):
  paleta_imagenes.py extraer  <imagen|carpeta> [...]            paleta (5-8 colores con % de area)
  paleta_imagenes.py web      <carpeta_web>                     colores usados en CSS/TSX/JSX/HTML con rol y peso
  paleta_imagenes.py auditar  <proyecto> [--web DIR] [--medios DIR] [--declarada "#hex,#hex"] [--informe RUTA.md]
                                                                 informe completo (sale con 5 si hay desajuste)
"""

from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

UMBRAL_CASA = 0.06            # deltaE OK maximo para decir que dos colores "casan" (ademas, guardas de croma y tono)
MAX_DCROMA = 0.03             # diferencia maxima de croma OK entre dos colores que casan
MAX_DTONO = 40.0              # diferencia maxima de tono (grados) cuando los dos son cromaticos (croma >= 0.03)
CROMA_MATIZ = 0.03            # croma OK desde el que un color "tiene matiz" (por debajo es casi neutro)
CROMA_NEUTRO = 0.012          # por debajo es neutro puro-ish: casa con cualquier imagen
MAX_DTONO_FAMILIA = 30.0      # grados de tono (OKLCH) para decir que dos colores son de la misma familia
FACTOR_CROMA = 2.5            # el croma de un color no puede pasar de 2.5 x el croma maximo de su familia (anti-neon)
CROMA_MIN_TONO = 0.04         # solo pixeles con este croma entran en el histograma de tonos
PESO_MIN_FAMILIA = 0.05       # una familia de tono debe pesar >= 5 % del peso cromatico total
PESO_EXTREMO = 0.1            # peso de los pixeles casi negros (L<0.12) o casi blancos (L>0.97)
L_NEGRO, L_BLANCO = 0.12, 0.97
UMBRAL_FUSION = 0.03          # centroides de k-means mas cerca que esto se funden en uno
MAX_LADO = 200                # las imagenes se reducen a 200x200 como maximo antes de agrupar
K_MAX = 8
EXT_IMG = (".jpg", ".jpeg", ".png", ".webp", ".avif", ".bmp")
EXT_VIDEO = (".mp4", ".webm", ".mov", ".m4v")
EXT_CODIGO = (".css", ".scss", ".tsx", ".jsx", ".ts", ".js", ".mjs", ".html", ".htm", ".vue", ".svelte")
EXCLUIR_DIRS = {"node_modules", ".next", "dist", "build", "out", ".git", ".turbo", ".vercel", "coverage", "diseno", "__pycache__", ".cache"}
NO_FLOW = re.compile(r"poster|favicon|logo|icon|sprite|og[-_]|opengraph|apple-touch", re.I)   # no cuentan como imagen de Flow
CARPETAS_MEDIOS = ("public/media", "web/public/media", "media", "assets/media", "public/images", "web/public/images", "public/img",
                   "assets", "images", "img", "public", "web/public")


# ------------------------------------------------------------------------------------------------ color: sRGB <-> OKLab
def _necesita_numpy() -> None:
    if np is None:
        raise RuntimeError("Falta numpy (python de Nova: nova_env). Instalalo con: pip install numpy")


def hex_a_rgb(h: str) -> tuple[int, int, int] | None:
    h = (h or "").strip().lstrip("#")
    if len(h) in (3, 4):
        h = "".join(c * 2 for c in h[:3])
    elif len(h) == 8:
        h = h[:6]
    if not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return None
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_a_hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(max(0, min(255, int(round(float(c))))) for c in rgb)


def _lin(c):
    c = np.asarray(c, dtype=np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _gam(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055) * 255.0


def srgb_a_oklab(rgb):
    """rgb (..., 3) con valores 0-255 -> OKLab (..., 3)."""
    _necesita_numpy()
    lin = _lin(rgb)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    l_ = np.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = np.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = np.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return np.stack([0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
                     1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
                     0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_], axis=-1)


def oklab_a_srgb(lab):
    """OKLab (..., 3) -> rgb (..., 3) 0-255 (recortado al gamut sRGB)."""
    _necesita_numpy()
    lab = np.asarray(lab, dtype=np.float64)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    lin = np.stack([4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
                    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
                    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s], axis=-1)
    return _gam(lin)


def hex_a_oklab(h: str):
    rgb = hex_a_rgb(h)
    return None if rgb is None else srgb_a_oklab(np.array(rgb, dtype=np.float64))


def delta_e_ok(a, b) -> float:
    """Distancia perceptual deltaE OK (euclidea en OKLab; 0.02 ~ diferencia minima visible). Acepta hex u OKLab."""
    la = hex_a_oklab(a) if isinstance(a, str) else np.asarray(a, dtype=np.float64)
    lb = hex_a_oklab(b) if isinstance(b, str) else np.asarray(b, dtype=np.float64)
    return float(np.linalg.norm(la - lb))


def croma_ok(h: str) -> float:
    lab = hex_a_oklab(h)
    return float(np.hypot(lab[1], lab[2]))


def luz_ok(h: str) -> float:
    return float(hex_a_oklab(h)[0])


def tono_ok(h: str) -> float:
    lab = hex_a_oklab(h)
    return float(np.degrees(np.arctan2(lab[2], lab[1])) % 360)


def es_neutro_puro(h: str) -> bool:
    """Blanco, negro o gris sin matiz (METODO 2.d paso 4: nada de #000, #FFF ni gris puro)."""
    return croma_ok(h) < 0.004


def es_blanco_negro(h: str) -> bool:
    return croma_ok(h) < 0.02 and (luz_ok(h) > 0.97 or luz_ok(h) < 0.10)


def casan(a: str, b: str, umbral: float | None = None) -> bool:
    """True si dos colores (hex) son "el mismo" para el ojo: deltaE OK <= umbral y misma familia (croma y tono parecidos)."""
    umbral = UMBRAL_CASA if umbral is None else umbral
    if delta_e_ok(a, b) > umbral:
        return False
    ca, cb = croma_ok(a), croma_ok(b)
    if abs(ca - cb) > MAX_DCROMA:
        return False
    if ca >= 0.03 and cb >= 0.03:
        dt = abs(tono_ok(a) - tono_ok(b)) % 360
        if min(dt, 360 - dt) > MAX_DTONO:
            return False
    return True


def dtono(a: float, b: float) -> float:
    d = abs(a - b) % 360
    return min(d, 360 - d)


def familias_de(tonos_img: list[dict] | None, marca: list[str] | None = None) -> list[dict]:
    """Familias de tono contra las que se casa por familia: las de las imagenes y los colores cromaticos de la marca."""
    fam = [{**t, "origen": "imagen"} for t in (tonos_img or [])]
    for h in (marca or []):
        if hex_a_rgb(h) and croma_ok(h) >= CROMA_MATIZ:
            fam.append({"tono": tono_ok(h), "peso": None, "croma_max": croma_ok(h), "origen": "marca"})
    return fam


def casa_familia(h: str, familias: list[dict]) -> dict | None:
    """Via B/C del criterio (ver cabecera): devuelve la familia con la que casa por tono o None."""
    c = croma_ok(h)
    if c < CROMA_NEUTRO:
        return {"tono": None, "origen": "neutro"}
    t = tono_ok(h)
    for f in sorted(familias, key=lambda f: dtono(t, f["tono"])):
        if dtono(t, f["tono"]) > MAX_DTONO_FAMILIA:
            break
        if c >= CROMA_MATIZ and c > FACTOR_CROMA * max(f["croma_max"], CROMA_MIN_TONO):
            continue   # demasiado saturado para esa familia: neon
        return f
    return None


# ------------------------------------------------------------------------------------------------ extraer
def _pixeles(ruta: Path, max_lado: int):
    from PIL import Image
    with Image.open(ruta) as im:
        im = im.convert("RGBA")
        im.thumbnail((max_lado, max_lado))
        a = np.asarray(im, dtype=np.float64)
    a = _sin_letterbox(a)
    pix = a[..., :3].reshape(-1, 3)
    vis = a[..., 3].reshape(-1) >= 128
    return pix[vis]


def _sin_letterbox(a):
    """Quita filas/columnas de los bordes que son planas y casi negras o casi blancas (barras de letterbox). Si quedara menos del
    25 % de la imagen en alguna dimension, no se toca (una imagen oscura de verdad no es letterbox)."""
    def borde(v):   # v: (n, 4) fila o columna
        rgb = v[:, :3][v[:, 3] >= 128]
        if len(rgb) == 0 or rgb.std(axis=0).max() > 4:
            return False
        m = rgb.mean(axis=0)
        return bool(m.max() < 30 or m.min() > 235)
    h, w = a.shape[:2]
    t, b, i, d = 0, h, 0, w
    while t < b - 1 and borde(a[t, i:d]):
        t += 1
    while b - 1 > t and borde(a[b - 1, i:d]):
        b -= 1
    while i < d - 1 and borde(a[t:b, i]):
        i += 1
    while d - 1 > i and borde(a[t:b, d - 1]):
        d -= 1
    if (b - t) < 0.25 * h or (d - i) < 0.25 * w:
        return a
    return a[t:b, i:d]


def _kmeans(x, w, k: int, iteraciones: int = 30):
    """k-means ponderado con inicializacion k-means++ determinista."""
    rng = np.random.default_rng(7)
    n = len(x)
    cent = [x[rng.choice(n, p=w / w.sum())]]
    for _ in range(1, k):
        d2 = np.min(((x[:, None, :] - np.array(cent)[None, :, :]) ** 2).sum(-1), axis=1) * w
        if d2.sum() <= 0:
            break
        cent.append(x[rng.choice(n, p=d2 / d2.sum())])
    cent = np.array(cent)
    for _ in range(iteraciones):
        d = ((x[:, None, :] - cent[None, :, :]) ** 2).sum(-1)
        et = d.argmin(1)
        nuevo = cent.copy()
        for j in range(len(cent)):
            m = et == j
            if m.any():
                nuevo[j] = (x[m] * w[m, None]).sum(0) / w[m].sum()
        if np.allclose(nuevo, cent, atol=1e-5):
            cent = nuevo
            break
        cent = nuevo
    et = ((x[:, None, :] - cent[None, :, :]) ** 2).sum(-1).argmin(1)
    area = np.array([w[et == j].sum() for j in range(len(cent))]) / w.sum()
    return cent, area


def archivos_imagen(imagenes) -> list[Path]:
    """Rutas de imagen de una lista de archivos y/o carpetas (recursivo)."""
    archivos: list[Path] = []
    for i in ([imagenes] if isinstance(imagenes, (str, Path)) else list(imagenes)):
        p = Path(i)
        if p.is_dir():
            archivos += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() in EXT_IMG)
        elif p.is_file():
            archivos.append(p)
    return archivos


def _cargar(imagenes, max_lado: int = MAX_LADO):
    """(x OKLab, w) de todas las imagenes: cada imagen pesa lo mismo y los pixeles casi negros/blancos pesan PESO_EXTREMO."""
    xs, ws = [], []
    for f in archivos_imagen(imagenes):
        try:
            pix = _pixeles(f, max_lado)
        except Exception:  # noqa: BLE001  (imagen rota o formato no soportado: se salta)
            continue
        if len(pix):
            lab = srgb_a_oklab(pix)
            fac = np.where((lab[:, 0] < L_NEGRO) | (lab[:, 0] > L_BLANCO), PESO_EXTREMO, 1.0)
            w = fac / len(pix)
            xs.append(lab)
            ws.append(w)
    if not xs:
        return None, None
    return np.concatenate(xs), np.concatenate(ws)


def tonos(imagenes, max_lado: int = MAX_LADO) -> list[dict]:
    """Familias de tono significativas de las imagenes: [{"tono" (grados OKLCH), "peso" (% del peso cromatico), "croma_max" (p98)}],
    de mayor a menor peso. Histograma de tono de los pixeles con croma >= CROMA_MIN_TONO, ponderado por croma x area."""
    _necesita_numpy()
    x, w = _cargar(imagenes, max_lado)
    if x is None:
        return []
    c = np.hypot(x[:, 1], x[:, 2])
    m = (c >= CROMA_MIN_TONO) & (x[:, 0] >= 0.10) & (x[:, 0] <= L_BLANCO)
    if not m.any():
        return []
    h = np.degrees(np.arctan2(x[m, 2], x[m, 1])) % 360
    pw, cc = c[m] * w[m], c[m]
    total = pw.sum()
    nb = 72
    bins = (h // 5).astype(int) % nb
    hist = np.bincount(bins, weights=pw, minlength=nb)
    libre = np.ones(nb, dtype=bool)
    res = []
    while True:
        suma = np.array([sum(hist[(j + o) % nb] for o in range(-2, 3) if libre[(j + o) % nb]) for j in range(nb)])
        j = int(suma.argmax())
        if suma[j] / total < PESO_MIN_FAMILIA:
            break
        idx = [(j + o) % nb for o in range(-2, 3) if libre[(j + o) % nb]]
        # tono medio circular de la ventana
        sel = np.isin(bins, idx)
        ang = np.radians(h[sel])
        tono = float(np.degrees(np.arctan2((pw[sel] * np.sin(ang)).sum(), (pw[sel] * np.cos(ang)).sum())) % 360)
        res.append({"tono": round(tono, 1), "peso": round(float(suma[j] / total) * 100, 1), "croma_max": round(float(np.percentile(cc[sel], 98)), 3)})
        for i2 in idx:
            libre[i2] = False
    return res


def extraer(imagenes, k: int = K_MAX, max_lado: int = MAX_LADO) -> list[dict]:
    """Paleta de las imagenes: k-means en OKLab sobre pixeles reducidos (max 200x200), ponderado por area.
    Cada imagen pesa lo mismo (un pixel pesa 1/pixeles de su imagen; casi negros/blancos y letterbox casi no cuentan). Devuelve de 5 a 8 colores (menos solo si las imagenes no dan mas)
    como [{"hex", "pct" (% de area), "oklab"}] ordenados por area. `imagenes`: rutas de archivo o carpetas."""
    _necesita_numpy()
    x, w = _cargar(imagenes, max_lado)
    if x is None:
        return []
    # colores distintos: si hay pocos, k no puede ser mayor
    distintos = len(np.unique(np.round(x, 3), axis=0))
    k = max(1, min(k, distintos))
    cent, area = _kmeans(x, w, k)
    # fundir centroides casi iguales (un mismo color partido en dos)
    grupos: list[list[int]] = []
    for j in np.argsort(-area):
        for g in grupos:
            if np.linalg.norm(cent[g[0]] - cent[j]) < UMBRAL_FUSION:
                g.append(j)
                break
        else:
            grupos.append([j])
    res = []
    for g in grupos:
        a = area[g].sum()
        c = (cent[g] * area[g, None]).sum(0) / a
        res.append({"hex": rgb_a_hex(oklab_a_srgb(c)), "pct": round(float(a) * 100, 1), "oklab": tuple(float(v) for v in c)})
    res.sort(key=lambda r: -r["pct"])
    return res


# ------------------------------------------------------------------------------------------------ comparar
def comparar(declarada, extraida, umbral: float = UMBRAL_CASA, familias: list[dict] | None = None) -> list[dict]:
    """Para cada color declarado (hex o (hex, rol)), el extraido mas cercano y su distancia.
    `extraida`: salida de extraer() o lista de hex. `familias` (familias_de()): activa ademas el casamiento por familia de tono.
    Devuelve [{"declarado", "rol", "mas_cercano", "distancia", "casa", "via" ("exacto"|"familia"|"neutro"|"")}]."""
    cand = [(e["hex"] if isinstance(e, dict) else e) for e in extraida]
    res = []
    for d in declarada:
        h, rol = (d if isinstance(d, (tuple, list)) else (d, ""))
        if hex_a_rgb(h) is None:
            continue
        h = rgb_a_hex(hex_a_rgb(h))
        mejor, dist, casa = None, None, False
        for c in cand:
            if hex_a_rgb(c) is None:
                continue
            c = rgb_a_hex(hex_a_rgb(c))
            dd, ok = delta_e_ok(h, c), casan(h, c, umbral)
            if (ok and not casa) or (ok == casa and (dist is None or dd < dist)):
                mejor, dist, casa = c, dd, ok
        via = "exacto" if casa else ""
        if not casa and familias is not None and casa_familia(h, familias):
            casa, via = True, ("neutro" if croma_ok(h) < CROMA_NEUTRO else "familia")
        res.append({"declarado": h, "rol": rol, "mas_cercano": mejor, "distancia": None if dist is None else round(dist, 3), "casa": casa, "via": via})
    return res


# ------------------------------------------------------------------------------------------------ colores de la web
HEX_RE = re.compile(r"(?<![\w&#])#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![\w-])")
RGB_RE = re.compile(r"rgba?\(\s*([\d.]+%?)[\s,]+([\d.]+%?)[\s,]+([\d.]+%?)(?:\s*[,/]\s*([\d.]+%?))?\s*\)", re.I)
HSL_RE = re.compile(r"hsla?\(\s*([\d.]+)(?:deg)?[\s,]+([\d.]+)%[\s,]+([\d.]+)%(?:\s*[,/]\s*([\d.]+%?))?\s*\)", re.I)
OKLCH_RE = re.compile(r"oklch\(\s*([\d.]+%?)\s+([\d.]+%?)\s+([\d.]+)(?:deg)?(?:\s*/\s*([\d.]+%?))?\s*\)", re.I)
VAR_DEF = re.compile(r"(--[\w-]+)\s*:\s*([^;}\n]+)")
VAR_USO = re.compile(r"var\(\s*(--[\w-]+)")


def _num(v: str, escala: float = 1.0) -> float:
    return float(v[:-1]) / 100.0 * escala if v.endswith("%") else float(v)


def _alfa(v: str | None) -> float:
    if not v:
        return 1.0
    return _num(v) if not v.endswith("%") else float(v[:-1]) / 100.0


def _oklch_hex(L: float, C: float, h: float) -> str:
    lab = (L, C * np.cos(np.radians(h)), C * np.sin(np.radians(h)))
    return rgb_a_hex(oklab_a_srgb(lab))


def colores_en_texto(texto: str):
    """Genera (hex, posicion_inicio, alfa) de cada color literal del texto (hex, rgb(), hsl(), oklch())."""
    _necesita_numpy()
    for m in HEX_RE.finditer(texto):
        h = m.group(0)
        rgb = hex_a_rgb(h)
        if rgb:
            al = int(h[7:9], 16) / 255 if len(h) == 9 else (int(h[4] * 2, 16) / 255 if len(h) == 5 else 1.0)
            yield rgb_a_hex(rgb), m.start(), al
    for m in RGB_RE.finditer(texto):
        try:
            r, g, b = (_num(m.group(i), 255) for i in (1, 2, 3))
            yield rgb_a_hex((r, g, b)), m.start(), _alfa(m.group(4))
        except ValueError:
            continue
    for m in HSL_RE.finditer(texto):
        try:
            h, s, li = float(m.group(1)) % 360 / 360, float(m.group(2)) / 100, float(m.group(3)) / 100
            r, g, b = colorsys.hls_to_rgb(h, li, s)
            yield rgb_a_hex((r * 255, g * 255, b * 255)), m.start(), _alfa(m.group(4))
        except ValueError:
            continue
    for m in OKLCH_RE.finditer(texto):
        try:
            yield _oklch_hex(_num(m.group(1)), _num(m.group(2), 0.4), float(m.group(3))), m.start(), _alfa(m.group(4))
        except ValueError:
            continue


def rol_de(contexto: str) -> str:
    """Rol de un color segun la propiedad o variable que lo recibe (lo que hay antes en la linea)."""
    t = contexto.lower()
    m = re.search(r"\b([a-z]+)-\[$", t)  # tailwind: bg-[#...], text-[#...]
    prop = m.group(1) if m else ""
    if not prop:
        ms = re.findall(r"(--[\w-]+|[a-z][\w-]*)\s*[:=]\s*[\"'`{(\w\s,.%()/-]*$", t)
        prop = ms[-1] if ms else ""
    if re.search(r"shadow|glow", prop):
        return "sombra"
    if re.search(r"border|outline|stroke|divider|rule|line|ring", prop):
        return "borde"
    if re.search(r"accent|primary|brand|acento|highlight|cta", prop):
        return "acento"
    if re.search(r"background|(^|-)bg|fill|surface|fondo|canvas|^from$|^to$|^via$", prop):
        return "fondo"
    if re.search(r"^color$|text|ink|foreground|(^|-)fg|caret", prop):
        return "texto"
    return "otro"


def _archivos_codigo(raiz: Path):
    raiz = Path(raiz)
    if raiz.is_file():
        yield raiz
        return
    for p in sorted(raiz.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in EXT_CODIGO or p.name.endswith((".min.js", ".min.css")) or p.name == "package-lock.json":
            continue
        if any(part in EXCLUIR_DIRS for part in p.relative_to(raiz).parts[:-1]):
            continue
        if p.stat().st_size > 2_000_000:
            continue
        yield p


def colores_web(carpeta_web) -> list[dict]:
    """Colores literales usados en CSS/TSX/JSX/HTML (sin node_modules, .next, dist...). Devuelve, por color y ordenados por uso:
    {"hex", "usos" (veces, contando las de var(--x)), "roles" (fondo/acento/texto/borde/sombra/otro), "archivos"}."""
    raiz = Path(carpeta_web)
    defs: dict[str, tuple[str, str]] = {}      # --var -> (hex, rol de la definicion)
    reg: dict[str, dict] = {}
    usos_var: dict[str, int] = {}
    roles_var: dict[str, set] = {}

    def anotar(h: str, rol: str, archivo: str, n: int = 1):
        e = reg.setdefault(h, {"hex": h, "usos": 0, "roles": set(), "archivos": set()})
        e["usos"] += n
        e["roles"].add(rol)
        e["archivos"].add(archivo)

    textos = []
    for f in _archivos_codigo(raiz):
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = str(f.relative_to(raiz)) if raiz.is_dir() else f.name
        textos.append((rel, t))
        for h, pos, al in colores_en_texto(t):
            if al < 0.35:
                continue  # velos casi transparentes: no son un color de la web
            ini = t.rfind("\n", 0, pos) + 1
            ctx = t[max(ini, pos - 140):pos]
            rol = rol_de(ctx)
            md = re.search(r"(--[\w-]+)\s*:\s*[^;{}\n]*$", ctx)
            if md:
                defs[md.group(1)] = (h, rol)
            anotar(h, rol, rel)
        for mu in VAR_USO.finditer(t):
            ini = t.rfind("\n", 0, mu.start()) + 1
            usos_var[mu.group(1)] = usos_var.get(mu.group(1), 0) + 1
            roles_var.setdefault(mu.group(1), set()).add(rol_de(t[max(ini, mu.start() - 140):mu.start()]))
    for v, (h, _rol) in defs.items():
        if v in usos_var and h in reg:
            reg[h]["usos"] += usos_var[v]
            reg[h]["roles"] |= roles_var.get(v, set())
            reg[h]["roles"].add(rol_de(v))
    res = []
    for e in reg.values():
        res.append({"hex": e["hex"], "usos": e["usos"], "roles": sorted(e["roles"]), "archivos": sorted(e["archivos"])[:4]})
    res.sort(key=lambda r: (-r["usos"], r["hex"]))
    return res


# ------------------------------------------------------------------------------------------------ medios y marca
def _es_imagen_flow(p: Path) -> bool:
    return p.suffix.lower() in EXT_IMG and not NO_FLOW.search(p.stem)


def contar_medios(carpeta_medios: Path) -> dict:
    """Imagenes de Flow (sin posters, logos ni iconos) y videos (un .webm y un .mp4 con el mismo nombre cuentan como uno)."""
    imgs = [p for p in Path(carpeta_medios).rglob("*") if p.is_file() and _es_imagen_flow(p)]
    vids = {p.stem.lower() for p in Path(carpeta_medios).rglob("*") if p.is_file() and p.suffix.lower() in EXT_VIDEO}
    return {"imagenes": len(imgs), "videos": len(vids), "lista_imagenes": sorted(str(p.name) for p in imgs)}


def localizar_medios(carpeta: Path) -> Path | None:
    """Carpeta de medios del proyecto: public\\media o similar (la primera que tenga imagenes o videos)."""
    carpeta = Path(carpeta)
    for rel in CARPETAS_MEDIOS:
        p = carpeta / rel
        if p.is_dir() and any(x.suffix.lower() in EXT_IMG + EXT_VIDEO for x in p.rglob("*") if x.is_file()):
            return p
    for p in sorted(carpeta.rglob("*")):
        if p.is_dir() and p.name.lower() in ("media", "medios") and not any(x in EXCLUIR_DIRS for x in p.relative_to(carpeta).parts):
            return p
    return None


def localizar_web(carpeta: Path) -> Path:
    """Raiz del codigo de la web: <carpeta>\\web si es un proyecto de framework (package.json), si no la propia carpeta."""
    carpeta = Path(carpeta)
    for rel in ("web", "app", "site", "frontend"):
        if (carpeta / rel / "package.json").exists():
            return carpeta / rel
    return carpeta


def paleta_marca(carpeta: Path) -> list[str]:
    """Todos los hex de marca\\identidad.json (da igual su estructura)."""
    for rel in ("marca/identidad.json", "identidad.json", "diseno/marca/identidad.json"):
        p = Path(carpeta) / rel
        if p.is_file():
            try:
                t = p.read_text(encoding="utf-8-sig", errors="replace")
                json.loads(t)
            except (OSError, ValueError):
                continue
            return list(dict.fromkeys(rgb_a_hex(hex_a_rgb(h)) for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", t) if hex_a_rgb(h)))
    return []


# ------------------------------------------------------------------------------------------------ auditoria completa
ARREGLO_A = ("Regenera las imágenes en Flow con esa luz y esa paleta en el prompt (en palabras de materia: «warm tungsten light, oak wood, "
             "muted ruby», no hex) o ajusta la paleta declarada a lo que las imágenes realmente tienen")
ARREGLO_B = ("Quita ese color del código, sustitúyelo por uno de la paleta extraída de las imágenes o de la marca, o regenera las imágenes con ese "
             "color; si de verdad hace falta, justifícalo en `## Color` (línea `Excepciones: #HEX = razón de 20+ caracteres`)")


def auditar(imagenes, declarada, web_dir, marca: list[str] | None = None, excepciones: dict | None = None) -> dict:
    """Comprobacion completa. `declarada`: [(hex, rol)] de `## Color`; `marca`: hex de identidad.json; `excepciones`: {hex: razon}.
    Falla si (a) un color declarado no casa con ninguna imagen ni con la marca, (b) un color relevante de la web no sale de las imagenes,
    la marca ni la paleta declarada (que ya paso (a)) ni esta justificado. Devuelve {"fallos": [(msg, arreglo)], "avisos": [str], "informe": str, ...}."""
    marca = marca or []
    excepciones = excepciones or {}
    pal = extraer(imagenes) if imagenes else []
    fams = familias_de(tonos(imagenes) if imagenes else [], marca)
    fallos: list[tuple[str, str]] = []
    avisos: list[str] = []
    if not pal:
        fallos.append(("No hay imágenes de las que extraer la paleta (carpeta de medios vacía o ilegible)",
                       "Genera las imágenes en Flow y guárdalas en public\\media (o la carpeta de medios de la web)"))
    origen = [(e["hex"], f"imagen ({e['pct']}% del área)") for e in pal] + [(h, "marca") for h in marca]
    comp = []
    for d in comparar(declarada, [h for h, _ in origen], familias=fams):
        comp.append(d)
        if d["mas_cercano"] is None or d["casa"]:
            continue
        im = comparar([d["declarado"]], pal)[0] if pal else {"mas_cercano": "-", "distancia": 0}
        mc = comparar([d["declarado"]], marca)[0] if marca else None
        txt = f"imágenes: {im['mas_cercano']} a {im['distancia']}" + (f"; marca: {mc['mas_cercano']} a {mc['distancia']}" if mc else "; sin marca")
        fallos.append((f"Color declarado {d['declarado']}{' (' + d['rol'] + ')' if d['rol'] else ''} no casa con ninguna imagen ni con la marca "
                       f"(lo más cercano, {txt}; umbral {UMBRAL_CASA} y sin familia de tono a <= {MAX_DTONO_FAMILIA:g}°)", ARREGLO_A))
    declarados_ok = [d["declarado"] for d in comp if d["casa"]]
    web = colores_web(web_dir) if web_dir and Path(web_dir).exists() else []
    filas = []
    for c in web:
        h = c["hex"]
        relevante = bool({"fondo", "acento"} & set(c["roles"])) or c["usos"] >= 3
        ref = [x for x, _ in origen] + declarados_ok
        cerca = comparar([h], ref, familias=fams)[0] if ref else {"mas_cercano": None, "distancia": None, "casa": False}
        justificado = any(casan(h, e) for e in excepciones)
        if cerca["casa"] and not (cerca.get("via") == "neutro" and es_blanco_negro(h)):
            estado = "casa"
        elif es_blanco_negro(h):
            estado = "neutro"
            if relevante:
                avisos.append(f"{h} es blanco o negro puro en la web ({c['usos']} usos): mejor un neutro con el matiz de las imágenes")
        elif justificado:
            estado = "justificado"
        elif relevante:
            estado = "FALLA"
            rol = "/".join(r for r in c["roles"] if r != "otro") or "uso general"
            fallos.append((f"Color de la web {h} ({rol}, {c['usos']} usos en {', '.join(c['archivos'][:2])}) no sale de las imágenes ni de la marca "
                           f"ni de la paleta declarada (lo más cercano: {cerca['mas_cercano']} a {cerca['distancia']}, umbral {UMBRAL_CASA}; sin familia de tono a <= {MAX_DTONO_FAMILIA:g}°)", ARREGLO_B))
        else:
            estado = "poco peso"
        filas.append({**c, "estado": estado, "cerca": cerca})
    return {"fallos": fallos, "avisos": avisos, "paleta": pal, "comparacion": comp, "web": filas, "marca": marca, "familias": fams,
            "informe": informe_md(pal, comp, filas, marca, fallos, avisos, fams=fams, imagenes_n=len(archivos_imagen(imagenes)) if imagenes else 0)}


def informe_md(pal, comp, filas, marca, fallos, avisos, imagenes_n: int = 0, fams=None) -> str:
    L = ["# Informe de color (paleta_imagenes.py)", "",
         f"Distancia: deltaE OK (OKLab). Casan si deltaE <= **{UMBRAL_CASA}** (0.02 = diferencia mínima visible) o si son de la misma familia de tono (<= {MAX_DTONO_FAMILIA:g}°).", "",
         f"## Paleta extraída de {imagenes_n} imágenes (k-means en OKLab, ponderada por área)"]
    L += [f"- {e['hex']}  {e['pct']}%" for e in pal] or ["- (sin imágenes)"]
    L += ["", "## Familias de tono de las imágenes (hue OKLCH, croma x área; casa por familia a <= %g grados)" % MAX_DTONO_FAMILIA]
    L += [f"- {f['tono']:.0f}°  {f['peso']}% del peso cromático  (croma máx {f['croma_max']})" for f in (fams or []) if f["origen"] == "imagen"] or ["- (ninguna)"]
    L += ["", "## Marca (identidad.json)", ", ".join(marca) if marca else "(sin marca\\identidad.json)", "",
          "## Declarada frente a extraída (cada color declarado y el más cercano de imágenes + marca)"]
    L += [f"- {d['declarado']}{' ' + d['rol'] if d['rol'] else ''} -> {d['mas_cercano']} a {d['distancia']}: {('CASA (' + d.get('via', '') + ')') if d['casa'] else 'NO CASA'}" for d in comp] \
        or ["- (no hay paleta declarada)"]
    L += ["", "## Colores usados en la web (por uso)"]
    L += [f"- {f['hex']}  {f['usos']} usos · {'/'.join(f['roles'])} · {f['estado']}"
          + (f" (más cercano {f['cerca']['mas_cercano']} a {f['cerca']['distancia']})" if f["estado"] in ("FALLA", "poco peso") and f["cerca"]["mas_cercano"] else "")
          + f" · {', '.join(f['archivos'][:2])}" for f in filas[:40]] or ["- (no se encontraron colores en el código)"]
    L += ["", "## Veredicto", f"{'FALLA' if fallos else 'OK'}: {len(fallos)} fallos, {len(avisos)} avisos"]
    L += [f"- [FALLA] {m} -> {a}" for m, a in fallos] + [f"- [AVISO] {a}" for a in avisos]
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Paleta de las imágenes de Flow frente a la declarada y a la web")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("extraer")
    p.add_argument("imagenes", nargs="+")
    p = sub.add_parser("web")
    p.add_argument("carpeta_web")
    p = sub.add_parser("auditar")
    p.add_argument("proyecto")
    p.add_argument("--web", default="")
    p.add_argument("--medios", default="")
    p.add_argument("--declarada", default="", help="hex separados por comas (la paleta de `## Color`)")
    p.add_argument("--informe", default="", help="ruta del informe .md (por defecto solo se imprime)")
    a = ap.parse_args(argv)
    if a.orden == "extraer":
        for e in extraer(a.imagenes):
            print(f"{e['hex']}  {e['pct']:5.1f}%")
        return 0
    if a.orden == "web":
        for c in colores_web(a.carpeta_web):
            print(f"{c['hex']}  {c['usos']:4d} usos  {'/'.join(c['roles']):<20} {', '.join(c['archivos'][:2])}")
        return 0
    proy = Path(a.proyecto)
    medios = Path(a.medios) if a.medios else localizar_medios(proy)
    web = Path(a.web) if a.web else localizar_web(proy)
    decl = [(h, "") for h in re.findall(r"#[0-9a-fA-F]{6}\b", a.declarada)]
    r = auditar([medios] if medios else [], decl, web, paleta_marca(proy))
    print(f"[COLOR] medios: {medios} · web: {web}")
    for m, ar in r["fallos"]:
        print(f"[FALLA] {m}\n        -> {ar}")
    for x in r["avisos"]:
        print(f"[AVISO] {x}")
    if a.informe:
        Path(a.informe).parent.mkdir(parents=True, exist_ok=True)
        Path(a.informe).write_text(r["informe"], encoding="utf-8")
        print(f"[COLOR] informe en {a.informe}")
    return 5 if r["fallos"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
