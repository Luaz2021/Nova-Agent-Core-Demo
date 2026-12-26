"""Rótulos animados por fotograma del reel v2 (PIL, sin PNG fijos ni overlay de ffmpeg).

Cada rótulo es una `Capa`: un intervalo [ini, fin) + una función que dibuja su sprite RGBA según el estado en ese instante
(letras escritas, contador, relleno de la barra...). Entrada = escala 0,9->1 y opacidad 0->1 en ~0,25 s con ease-out;
salida = fundido de ~0,15 s. Los sprites se cachean por estado, así que solo se redibuja lo que cambia.

Uso:  caps = construir()           # lista de Capa con los tiempos del guion (palabras_v2.json + tiempos_v2.json)
      componer(imagen_rgb, t, caps)  # pinta sobre un fotograma PIL RGB (modifica la imagen)
"""
import difflib
import json
import math
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

R = Path(__file__).resolve().parents[1]
W, H, FPS = 1080, 1920, 30
T_TOTAL = 41.0
INICIOS = [0.30, 2.60, 5.60, 12.70, 18.90, 25.50, 26.25, 27.50, 28.75, 30.00, 31.25, 32.50, 33.40, 37.70]

# ------------------------------------------------------------------ estilo
AMAR = (255, 214, 10)
BLANCO = (255, 255, 255)
VIDRIO = (30, 22, 60, 184)       # rgba(30,22,60,0.72)
BORDE = (255, 255, 255, 84)
CARPETAS = {"win32": (Path.home() / "AppData/Local/Microsoft/Windows/Fonts", Path(r"C:\Windows\Fonts")),
            "darwin": (Path.home() / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts"))}.get(
    sys.platform, (Path.home() / ".local/share/fonts", Path("/usr/share/fonts"), Path("/usr/local/share/fonts")))


def _buscar_fuente(*nombres):
    for n in nombres:
        for base in CARPETAS:
            if (base / n).exists():
                return str(base / n)
            hallada = next(base.rglob(n.replace("[", "[[]")), None) if base.is_dir() else None
            if hallada:
                return str(hallada)
    raise FileNotFoundError("Falta una de estas letras: %s. Instala Nunito (Google Fonts) o cambia los nombres aqui." % (nombres,))


# Si no está Nunito, se usan letras que ya trae cada sistema (Windows, macOS, Linux)
NEGRA = _buscar_fuente("Nunito-ExtraBold.ttf", "Nunito-Black.ttf", "Nunito[wght].ttf", "seguibl.ttf", "Arial Black.ttf", "DejaVuSans-Bold.ttf")
BOLD = _buscar_fuente("Nunito-Bold.ttf", "segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf")
REG = _buscar_fuente("segoeui.ttf", "Arial.ttf", "DejaVuSans.ttf")
MONO = _buscar_fuente("consola.ttf", "CascadiaMono.ttf", "Menlo.ttc", "DejaVuSansMono.ttf")
MONOB = _buscar_fuente("consolab.ttf", "CascadiaMono.ttf", "Menlo.ttc", "DejaVuSansMono-Bold.ttf")
EMOJI = _buscar_fuente("seguiemj.ttf", "Apple Color Emoji.ttc", "NotoColorEmoji.ttf")


@lru_cache(None)
def F(ruta, tam):
    return ImageFont.truetype(ruta, int(tam))


def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def ease_out(u):
    u = clamp(u)
    return 1 - (1 - u) ** 3


# ------------------------------------------------------------------ primitivas de dibujo
@lru_cache(None)
def rrect(w, h, r, fill=(255, 255, 255, 255), borde=None, bw=2):
    """Rectángulo redondeado con antialiasing (supersampling x3)."""
    ss = 3
    im = Image.new("RGBA", (w * ss, h * ss), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), r * ss, fill=fill, outline=borde,
                                         width=bw * ss if borde else 0)
    return im.resize((w, h), Image.LANCZOS)


@lru_cache(None)
def vidrio(w, h, r, fill=VIDRIO, borde=BORDE, brillo=22):
    """Tarjeta de 'cristal': morado translúcido + brillo suave arriba + borde fino claro."""
    m = rrect(w, h, r).getchannel("A")
    base = Image.new("RGBA", (w, h), fill[:3] + (0,))
    base.putalpha(m.point(lambda v: v * fill[3] // 255))
    if brillo:
        grad = Image.linear_gradient("L").resize((w, h)).transpose(Image.FLIP_TOP_BOTTOM)  # blanco arriba
        ga = grad.point(lambda v: int(brillo * max(0.0, (v / 255.0 - 0.45) / 0.55)))
        ga = ImageChops.multiply(ga, m)
        luz = Image.new("RGBA", (w, h), (255, 255, 255, 0))
        luz.putalpha(ga)
        base = Image.alpha_composite(base, luz)
    if borde:
        base = Image.alpha_composite(base, rrect(w, h, r, None, borde, 2))
    return base


@lru_cache(None)
def circ(d, fill):
    ss = 4
    im = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((0, 0, d * ss - 1, d * ss - 1), fill=fill)
    return im.resize((d, d), Image.LANCZOS)


@lru_cache(None)
def icono_check(d):
    ss = 4
    im = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
    g = ImageDraw.Draw(im)
    g.ellipse((0, 0, d * ss - 1, d * ss - 1), fill=(48, 209, 88, 255))
    p = [(0.27, 0.52), (0.44, 0.69), (0.74, 0.33)]
    g.line([(x * d * ss, y * d * ss) for x, y in p], fill=(255, 255, 255, 255), width=int(d * ss * 0.12), joint="curve")
    for x, y in (p[0], p[2]):
        r = d * ss * 0.06
        g.ellipse((x * d * ss - r, y * d * ss - r, x * d * ss + r, y * d * ss + r), fill=(255, 255, 255, 255))
    return im.resize((d, d), Image.LANCZOS)


@lru_cache(None)
def icono_flecha(d):
    ss = 4
    im = Image.new("RGBA", (d * ss, d * ss), (0, 0, 0, 0))
    g = ImageDraw.Draw(im)
    g.ellipse((0, 0, d * ss - 1, d * ss - 1), fill=AMAR + (255,))
    c, k = d * ss / 2, d * ss / 100.0
    oscuro = (30, 24, 8, 255)
    g.polygon([(c - 22 * k, c - 2 * k), (c, c - 24 * k), (c + 22 * k, c - 2 * k)], fill=oscuro)
    g.rounded_rectangle((c - 6 * k, c - 8 * k, c + 6 * k, c + 24 * k), 3 * k, fill=oscuro)
    return im.resize((d, d), Image.LANCZOS)


def con_sombra(img, rad=12, alfa=130, dy=5, cut=True):
    """Devuelve (sprite con sombra suave, pad). La sombra se recorta bajo el propio objeto (no oscurece el cristal)."""
    pad = rad * 3
    ow, oh = img.width + 2 * pad, img.height + 2 * pad
    a = Image.new("L", (ow, oh), 0)
    a.paste(img.getchannel("A"), (pad, pad))
    sh = Image.new("L", (ow, oh), 0)
    sh.paste(img.getchannel("A"), (pad, pad + dy))
    sh = sh.filter(ImageFilter.GaussianBlur(rad)).point(lambda v: v * alfa // 255)
    if cut:
        sh = ImageChops.multiply(sh, ImageChops.invert(a))
    out = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
    out.putalpha(sh)
    out.alpha_composite(img, (pad, pad))
    return out, pad


def sp(img, x, y, rad=12, alfa=130, dy=5, cut=True):
    out, pad = con_sombra(img, rad, alfa, dy, cut)
    return out, int(x - pad), int(y - pad)


def texto_partes(d, x, y, partes, fuente, ancla="lm"):
    """Escribe [(txt, color)] seguidos desde x. Devuelve x final."""
    for t, c in partes:
        d.text((x, y), t, font=fuente, fill=c + (255,) if len(c) == 3 else c, anchor=ancla)
        x += fuente.getlength(t)
    return x


def ancho_partes(partes, fuente):
    return sum(fuente.getlength(t) for t, _ in partes)


# ------------------------------------------------------------------ guion y tiempos
PANTALLA = {
    0: "Pompi y Tico salieron de **Claude.**",
    1: "¿El secreto? **Tres herramientas gratis.**",
    2: "Uno: el **MCP de Blender.** Le da **manos:** abre Blender, coloca cada pieza y revisa cómo ha quedado.",
    3: "Dos: una **skill de Blender.** Le da **oficio:** sabe dónde va la luz y cómo rematar cada acabado.",
    4: "Tres: **Poly Haven.** Le da **material:** unos **2.400** recursos, todos **gratis.**",
    5: "¡Fíjate!",
    6: "Madera", 7: "Mármol", 8: "Vaquero", 9: "Metal", 10: "Lana", 11: "Cuero",
    12: "Y tú solo se lo pides: «hazlo de **mármol**»... ¡a Tico, no a mí!",
    13: "**Sígueme** para más trucos... antes de que me toque a mí.",
}


def norm(w):
    s = unicodedata.normalize("NFD", w.lower())
    return "".join(c for c in s if c.isalnum())


def tokens_pantalla(texto):
    chars, flags, on = [], [], False
    for parte in texto.split("**"):
        for c in parte:
            chars.append(c)
            flags.append(on)
        on = not on
    toks, cur, fl = [], "", False
    for c, f in zip(chars, flags):
        if c.isspace():
            if cur:
                toks.append([cur, fl])
            cur, fl = "", False
        else:
            cur += c
            fl = fl or (f and c.isalnum())
    if cur:
        toks.append([cur, fl])
    return toks


def alinear(toks, oidas, base):
    """Alinea las palabras del guion (pantalla) con las oídas por Whisper (difflib). Devuelve [{txt, flag, ini, fin}]
    en segundos absolutos."""
    a = [norm(t[0]) for t in toks]
    b = [norm(o["w"]) for o in oidas]
    res = [None] * len(a)
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    prev_fin = 0.0
    ops = sm.get_opcodes()
    for k, (tag, i1, i2, j1, j2) in enumerate(ops):
        if tag == "insert":
            prev_fin = oidas[j2 - 1]["fin"]
            continue
        if tag == "equal":
            for q in range(i2 - i1):
                res[i1 + q] = (oidas[j1 + q]["ini"], oidas[j1 + q]["fin"])
            prev_fin = oidas[j2 - 1]["fin"]
            continue
        if j2 > j1:
            t0, t1 = oidas[j1]["ini"], oidas[j2 - 1]["fin"]
            prev_fin = t1
        else:  # palabras del guion sin equivalente oído: se reparten entre las vecinas
            sig = next((oidas[o[3]]["ini"] for o in ops[k + 1:] if o[4] > o[3]), prev_fin + 0.3)
            t0, t1 = prev_fin, max(sig, prev_fin + 0.1)
        n, m = i2 - i1, j2 - j1
        for q in range(n):
            if n == m:
                res[i1 + q] = (oidas[j1 + q]["ini"], oidas[j1 + q]["fin"])
            else:
                res[i1 + q] = (t0 + (t1 - t0) * q / n, t0 + (t1 - t0) * (q + 1) / n)
    return [{"txt": t[0], "flag": t[1], "ini": base + r[0], "fin": base + r[1]} for t, r in zip(toks, res)]


def cargar_tiempos():
    datos = json.loads((R / "audio" / "palabras_v2.json").read_text(encoding="utf-8"))
    seg = {}
    for d in datos:
        i = d["seg"]
        seg[i] = alinear(tokens_pantalla(PANTALLA[i]), d["palabras"], INICIOS[i])
        for tk in seg[i]:
            tk["seg"] = i
    tv = json.loads((R / "blender" / "tiempos_v2.json").read_text(encoding="utf-8"))
    for m in tv["materiales_pompi"]:
        if "Ã" in m["nombre"]:  # el JSON está guardado con doble codificación
            m["nombre"] = m["nombre"].encode("latin-1").decode("utf-8")
    return seg, tv


def buscar(seg, i, palabra):
    p = norm(palabra)
    for tk in seg[i]:
        if norm(tk["txt"]) == p:
            return tk["ini"]
    raise KeyError((i, palabra))


FIN_PUNT = re.compile(r"[.,:;?!…]$")
FUNC = {"y", "de", "la", "el", "a", "que", "un", "una", "los", "las", "se", "lo", "me", "en", "con", "por", "para",
        "del", "al", "o"}


def trozos(tokens):
    """Trozos de 2-4 palabras (hasta 5 si hace falta) que cortan en puntuación. Devuelve [[tokens]]."""
    frases, act = [], []
    for tk in tokens:
        act.append(tk)
        if FIN_PUNT.search(tk["txt"]):
            frases.append(act)
            act = []
    if act:
        frases.append(act)
    fus = []
    for fr in frases:  # una palabra suelta ("Uno:") se une a la frase siguiente si cabe
        if fus and len(fus[-1]) == 1 and len(fus[-1]) + len(fr) <= 5:
            fus[-1] = fus[-1] + fr
        else:
            fus.append(fr)
    out = []
    for fr in fus:
        n = len(fr)
        if n <= 5:
            out.append(fr)
            continue
        k = math.ceil(n / 4.0)
        tam = math.ceil(n / k)
        trs = [list(fr[q:q + tam]) for q in range(0, n, tam)]
        for q in range(len(trs) - 1):  # no acabar un trozo en palabra vacía ("y", "de"...)
            while len(trs[q]) > 2 and norm(trs[q][-1]["txt"]) in FUNC:
                trs[q + 1].insert(0, trs[q].pop())
        out.extend(trs)
    return out


# ------------------------------------------------------------------ la capa animada
_CACHE = {}
_UID = [0]


class Capa:
    def __init__(self, nombre, ini, fin, estado, dibujar, ent=0.25, sal=0.15, esc0=0.9):
        _UID[0] += 1
        self.uid, self.nombre = _UID[0], nombre
        self.ini, self.fin = ini, fin
        self.estado, self.dibujar = estado, dibujar
        self.ent, self.sal, self.esc0 = ent, sal, esc0
        self._ult = None

    def pintar(self, img, t):
        if not (self.ini <= t < self.fin):
            return
        est = self.estado(t)
        key = (self.uid, est)
        spr = _CACHE.get(key)
        if spr is None:
            spr = _CACHE[key] = self.dibujar(est)
        rgba, x, y = spr
        e = 1.0 if self.ent <= 0 else ease_out((t - self.ini) / self.ent)
        op = e * (1.0 if self.sal <= 0 else clamp((self.fin - t) / self.sal))
        esc = self.esc0 + (1 - self.esc0) * e if self.ent > 0 else 1.0
        if op >= 0.999 and esc >= 0.999:
            if self._ult is None or self._ult[0] is not rgba:
                self._ult = (rgba, rgba.convert("RGB"), rgba.getchannel("A"))
            _, rgb, a = self._ult
            img.paste(rgb, (x, y), a)
            return
        if esc < 0.999:
            nw, nh = max(1, round(rgba.width * esc)), max(1, round(rgba.height * esc))
            x += (rgba.width - nw) // 2
            y += (rgba.height - nh) // 2
            rgba = rgba.resize((nw, nh), Image.BILINEAR)
        a = rgba.getchannel("A")
        if op < 0.999:
            a = a.point(lambda v: int(v * op))
        img.paste(rgba.convert("RGB"), (x, y), a)


def componer(img, t, capas):
    for c in capas:
        c.pintar(img, t)


# ------------------------------------------------------------------ dibujos de cada rótulo
def d_sub(partes, tam, yc):
    """partes = ((txt, amarillo), ...)"""
    while True:
        f = F(NEGRA, tam)
        esp = f.getlength(" ")
        tot = sum(f.getlength(t) for t, _ in partes) + esp * (len(partes) - 1)
        if tot <= 1000 or tam < 30:
            break
        tam -= 2
    w, h = int(tot) + 40, int(tam * 1.6)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(im)
    x = 20
    for t, amar in partes:
        g.text((x, h / 2), t, font=f, fill=(AMAR if amar else BLANCO) + (255,), anchor="lm")
        x += f.getlength(t) + esp
    return sp(im, (W - w) // 2, yc - h // 2, rad=7, alfa=215, dy=3, cut=False)


def d_barra(est):
    n, fills = est
    w, h = 854, 102
    im = vidrio(w, h, 51).copy()
    g = ImageDraw.Draw(im)
    fn, f3 = F(NEGRA, 64), F(NEGRA, 34)
    g.text((38, 74), str(n), font=fn, fill=AMAR + (255,), anchor="ls")
    g.text((38 + fn.getlength(str(n)) + 3, 74), "/3", font=f3, fill=BLANCO + (255,), anchor="ls")
    x0, gap = 166, 14
    tw = (w - x0 - 40 - 2 * gap) // 3
    for i, et in enumerate(("manos", "oficio", "material")):
        bx = x0 + i * (tw + gap)
        im.alpha_composite(rrect(tw, 16, 8, (255, 255, 255, 64)), (bx, 24))
        fw = int(tw * fills[i] / 10.0)
        if fw > 0:
            barra = rrect(tw, 16, 8, AMAR + (255,)).crop((0, 0, fw, 16))
            im.alpha_composite(barra, (bx, 24))
        col = AMAR + (255,) if fills[i] >= 5 else (255, 255, 255, 215)
        g.text((bx + tw / 2, 66), et, font=F(NEGRA, 25), fill=col, anchor="mm")
    return sp(im, 108, 250, rad=16, alfa=120, dy=7)


def d_titulo(txt):
    w, h = 1000, 130
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((w / 2, h / 2), txt, font=F(NEGRA, 80), fill=BLANCO + (255,), anchor="mm")
    return sp(im, (W - w) // 2, 425 - h // 2, rad=9, alfa=190, dy=4, cut=False)


def d_pildora(clave):
    w, h = 445, 75
    im = vidrio(w, h, 37).copy()
    f = F(NEGRA, 42)
    partes = [("le da ", BLANCO), (clave, AMAR)]
    x = (w - ancho_partes(partes, f)) / 2
    texto_partes(ImageDraw.Draw(im), x, h / 2 + 1, partes, f)
    return sp(im, (W - w) // 2, 505, rad=11, alfa=120, dy=5)


def d_comando(est, txt, y):
    n, chk = est
    w, h = 464, 55
    im = vidrio(w, h, 27).copy()
    g = ImageDraw.Draw(im)
    f = F(MONOB, 29)
    g.text((22, h / 2 + 1), "› ", font=f, fill=AMAR + (255,), anchor="lm")
    g.text((22 + f.getlength("› "), h / 2 + 1), txt[:n], font=f, fill=BLANCO + (255,), anchor="lm")
    if chk > 0:
        d = int(34 * (0.55 + 0.45 * ease_out(chk / 4.0)))
        ic = icono_check(d)
        im.alpha_composite(ic, (w - 20 - 34 + (34 - d) // 2, (h - d) // 2))
    return sp(im, (W - w) // 2, y, rad=9, alfa=110, dy=4)


def d_cuenta(v):
    w, h = 900, 260
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    g = ImageDraw.Draw(im)
    s = ("{:,}".format(v)).replace(",", ".")
    g.text((w / 2, 82), s, font=F(NEGRA, 124), fill=AMAR + (255,), anchor="mm")
    f = F(NEGRA, 40)
    partes = [("recursos ", BLANCO), ("gratis", AMAR)]
    texto_partes(g, (w - ancho_partes(partes, f)) / 2, 175, partes, f)
    return sp(im, (W - w) // 2, 600 - 10, rad=10, alfa=200, dy=4, cut=False)


@lru_cache(None)
def tile_base(ruta):
    im = Image.open(ruta).convert("RGB")
    s = min(im.size)
    im = im.crop(((im.width - s) // 2, (im.height - s) // 2, (im.width + s) // 2, (im.height + s) // 2))
    return im.resize((220, 220), Image.LANCZOS)


def d_tile(est, ruta, xc, yc):
    act = est / 6.0
    s = int(round(134 * (1 + 0.15 * act)))
    cuerpo = tile_base(ruta).resize((s, s), Image.LANCZOS).convert("RGBA")
    ap = 1 - act
    cuerpo = Image.blend(cuerpo, Image.new("RGBA", (s, s), (24, 18, 46, 255)), 0.22 * ap)
    r = max(10, int(s * 0.16))
    m = rrect(s, s, r).getchannel("A")
    t = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    t.paste(cuerpo, (0, 0), m)
    if act > 0:
        b = AMAR + (int(255 * act),)
        t = Image.alpha_composite(t, rrect(s, s, r, None, b, 5))
    t = Image.alpha_composite(t, rrect(s, s, r, None, (255, 255, 255, int(70 * ap + 25)), 2))
    return sp(t, xc - s // 2, yc - s // 2 - int(8 * act), rad=9, alfa=130, dy=5)


def d_etiqueta(idx, mats):
    m = mats[idx]
    w, h = 750, 58
    im = vidrio(w, h, 29).copy()
    g = ImageDraw.Draw(im)
    fb, fm = F(NEGRA, 29), F(MONOB, 23)
    partes = [(m["nombre"], AMAR)]
    resto = [("  ·  %s  ·  Poly Haven  ·  CC0" % m["asset"], BLANCO)]
    tot = ancho_partes(partes, fb) + ancho_partes(resto, fm)
    x = (w - tot) / 2
    x = texto_partes(g, x, h / 2 + 1, partes, fb)
    texto_partes(g, x, h / 2 + 1, resto, fm)
    return sp(im, (W - w) // 2, 550, rad=10, alfa=110, dy=4)


def d_chat(est, txt):
    n, cur, env = est
    w, h = 897, 120
    im = vidrio(w, h, 60).copy()
    g = ImageDraw.Draw(im)
    d = 78
    im.alpha_composite(circ(d, (255, 149, 10, 255)), (22, (h - d) // 2))
    g.text((22 + d / 2, h / 2 + 1), "Tú", font=F(NEGRA, 31), fill=BLANCO + (255,), anchor="mm")
    f = F(NEGRA, 42)
    x = 22 + d + 28
    if n > 0:
        s = txt[:n]
        g.text((x, h / 2 + 1), s, font=f, fill=BLANCO + (255,), anchor="lm")
        xc = x + f.getlength(s) + 4
    else:
        g.text((x, h / 2 + 1), "Pídele algo a Claude…", font=f, fill=(176, 172, 196, 255), anchor="lm")
        xc = x
    if cur:
        g.rounded_rectangle((xc, h / 2 - 25, xc + 4, h / 2 + 25), 2, fill=(255, 255, 255, 235))
    k = 1.0 if env < 0 else 1 - 0.22 * math.sin(math.pi * clamp(env / 6.0))
    bd = int(80 * k)
    im.alpha_composite(icono_flecha(bd), (w - 22 - 80 + (80 - bd) // 2, (h - bd) // 2))
    return sp(im, 86, 560, rad=12, alfa=120, dy=6)


def d_etiqueta_tico():
    w, h = 290, 50
    im = vidrio(w, h, 25).copy()
    ImageDraw.Draw(im).text((w / 2, h / 2 + 1), "Poly Haven · marble_01", font=F(MONOB, 21), fill=BLANCO + (255,),
                            anchor="mm")
    return sp(im, 610, 1108, rad=8, alfa=110, dy=4)


def d_resumen_card():
    w, h = 886, 450
    im = vidrio(w, h, 44).copy()
    g = ImageDraw.Draw(im)
    f = F(NEGRA, 29)
    tw = int(f.getlength("3 HERRAMIENTAS GRATIS")) + 44
    im.alpha_composite(rrect(tw, 50, 25, AMAR + (255,)), (30, 26))
    g.text((30 + tw / 2, 26 + 25), "3 HERRAMIENTAS GRATIS", font=f, fill=(30, 22, 8, 255), anchor="mm")
    return sp(im, 97, 300, rad=16, alfa=130, dy=7)


FILAS = (("✋", "manos", "MCP de Blender"), ("💡", "oficio", "una skill de Blender"), ("🧱", "material", "Poly Haven"))


@lru_cache(None)
def emoji_img(ch, tam=44):
    grande = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(grande).text((10, 4), ch, font=F(EMOJI, 109), embedded_color=True)
    bb = grande.getbbox()
    grande = grande.crop(bb)
    k = tam / max(grande.size)
    return grande.resize((max(1, round(grande.width * k)), max(1, round(grande.height * k))), Image.LANCZOS)


def d_fila(i):
    ch, clave, resto = FILAS[i]
    w, h = 830, 92
    im = rrect(w, h, 26, (255, 255, 255, 34), (255, 255, 255, 60), 2).copy()
    e = emoji_img(ch, 46)
    im.alpha_composite(e, (30 + (46 - e.width) // 2, (h - e.height) // 2))
    g = ImageDraw.Draw(im)
    partes = [(clave, AMAR), ("  ·  " + resto, BLANCO)]
    texto_partes(g, 106, h / 2 + 1, partes, F(NEGRA, 40))
    return sp(im, 97 + 28, 300 + 100 + i * 108, rad=7, alfa=70, dy=3)


def d_seguir():
    w, h = 218, 70
    im = Image.new("RGBA", (w, h + 40), (0, 0, 0, 0))
    # pie oscuro (cartelito sobre la mesa): cuello + base
    g = ImageDraw.Draw(im)
    g.rectangle((w // 2 - 7, h - 4, w // 2 + 7, h + 16), fill=(24, 22, 30, 255))
    im.alpha_composite(rrect(96, 14, 7, (24, 22, 30, 255)), (w // 2 - 48, h + 14))
    im.alpha_composite(rrect(w, h, 20, (56, 151, 240, 255), (255, 255, 255, 70), 2), (0, 0))
    ImageDraw.Draw(im).text((w / 2, h / 2 + 1), "Seguir", font=F(NEGRA, 40), fill=BLANCO + (255,), anchor="mm")
    return sp(im, 97, 1570, rad=9, alfa=140, dy=5, cut=False)


def d_partido():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((0, 957, W, 962), fill=(255, 255, 255, 235))
    return im.crop((0, 940, W, 980)), 0, 940


def d_pill_partido(txt, amar, y):
    f = F(NEGRA, 28)
    w, h = int(f.getlength(txt)) + 56, 58
    if amar:
        im = rrect(w, h, 29, AMAR + (255,)).copy()
        col = (30, 22, 8, 255)
    else:
        im = vidrio(w, h, 29, (40, 40, 46, 225), (255, 255, 255, 70), 12).copy()
        col = BLANCO + (255,)
    ImageDraw.Draw(im).text((w / 2, h / 2 + 1), txt, font=f, fill=col, anchor="mm")
    return sp(im, 55, y, rad=8, alfa=120, dy=4)


# ---- tarjeta de Blender con la captura del visor + paneles dibujados
def _fondo_still():
    for c in (R / "render" / "v2_viewport" / "still.png", R / "render" / "viewport" / "still.png"):
        if c.exists():
            return Image.open(c).convert("RGB")
    return Image.new("RGB", (1080, 1920), (50, 50, 55))


def d_blender():
    w, h = 950, 555
    im = vidrio(w, h, 34, (22, 19, 40, 238), (255, 255, 255, 80), 16).copy()
    g = ImageDraw.Draw(im)
    # barra de título
    for i, c in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        im.alpha_composite(circ(18, c + (255,)), (26 + i * 28, 19))
    g.text((120, 28), "Blender · escena.blend", font=F(MONOB, 24), fill=(232, 230, 244, 255), anchor="lm")
    star = 24
    ft = F(MONOB, 24)
    txt = "revisa el resultado · MCP"
    tx = w - 32 - ft.getlength(txt)
    g.text((tx, 28), txt, font=ft, fill=AMAR + (255,), anchor="lm")
    cx, cy = tx - 26, 28   # estrella ✦ de 4 puntas
    g.polygon([(cx, cy - 12), (cx + 3.5, cy - 3.5), (cx + 12, cy), (cx + 3.5, cy + 3.5), (cx, cy + 12),
               (cx - 3.5, cy + 3.5), (cx - 12, cy), (cx - 3.5, cy - 3.5)], fill=AMAR + (255,))
    # cuerpo
    bx, by, bw, bh = 14, 60, w - 28, h - 74
    im.alpha_composite(rrect(bw, bh, 16, (38, 38, 42, 255)), (bx, by))
    menu_h, tl_h, out_w, pr_w = 26, 46, 150, 176
    mid_y, mid_h = by + menu_h, bh - menu_h - tl_h
    # menú superior
    g.rectangle((bx + 10, by + 2, bx + bw - 10, by + menu_h - 2), fill=(30, 30, 33, 255))
    fm = F(REG, 14)
    xm = bx + 18
    for et in ("File", "Edit", "Render", "Window", "Help", "   Layout", "Modeling", "Sculpting", "Shading"):
        g.text((xm, by + menu_h / 2), et, font=fm, fill=(205, 205, 210, 255), anchor="lm")
        xm += fm.getlength(et) + 14
    # outliner
    ox = bx + 8
    g.rectangle((ox, mid_y, ox + out_w, mid_y + mid_h), fill=(44, 44, 48, 255))
    g.rectangle((ox, mid_y, ox + out_w, mid_y + 24), fill=(34, 34, 37, 255))
    g.text((ox + 10, mid_y + 12), "Esquema", font=F(REG, 14), fill=(220, 220, 225, 255), anchor="lm")
    filas = (("Escena", 0, (150, 150, 160)), ("Colección", 0, (230, 230, 235)), ("Pompi", 1, (255, 150, 90)),
             ("Tico", 1, (110, 220, 190)), ("Mesa", 1, (200, 150, 100)), ("Ventanal", 1, (130, 170, 230)),
             ("Portátil", 1, (170, 170, 180)), ("Guirnalda", 1, (255, 215, 90)), ("Cámara", 1, (150, 200, 150)),
             ("Luz_set", 1, (255, 235, 150)), ("Ciudad", 1, (170, 140, 230)))
    fo = F(REG, 15)
    for i, (nom, nivel, col) in enumerate(filas):
        yy = mid_y + 30 + i * 24
        if nom == "Pompi":
            g.rectangle((ox + 2, yy - 2, ox + out_w - 2, yy + 20), fill=(58, 96, 150, 255))
        g.rounded_rectangle((ox + 10 + nivel * 16, yy + 4, ox + 20 + nivel * 16, yy + 14), 2, fill=col + (255,))
        g.text((ox + 26 + nivel * 16, yy + 9), nom, font=fo, fill=(228, 228, 232, 255), anchor="lm")
    # visor 3D (captura real recortada)
    vx, vw = ox + out_w + 6, bw - 16 - out_w - pr_w - 12
    still = _fondo_still()
    sw, sh = still.size
    ch = int(sw * mid_h / vw)
    y1 = int(sh * 0.83)
    cap = still.crop((0, max(0, y1 - ch), sw, min(sh, y1))).resize((vw, mid_h), Image.LANCZOS)
    im.paste(cap, (vx, mid_y))
    g.rectangle((vx, mid_y, vx + vw - 1, mid_y + mid_h - 1), outline=(18, 18, 20, 255), width=2)
    fv = F(REG, 13)
    g.text((vx + 10, mid_y + 12), "Perspectiva de usuario", font=fv, fill=(255, 255, 255, 215), anchor="lm")
    g.text((vx + 10, mid_y + 28), "(1) Colección | Pompi", font=fv, fill=(255, 255, 255, 170), anchor="lm")
    gx, gy = vx + vw - 44, mid_y + 44    # gizmo de ejes
    for dx, dy, col, let in ((22, 0, (230, 70, 70), "X"), (0, -22, (130, 200, 60), "Y"), (-12, 14, (70, 130, 230), "Z")):
        g.line((gx, gy, gx + dx, gy + dy), fill=col + (255,), width=2)
        im.alpha_composite(circ(16, col + (255,)), (gx + dx - 8, gy + dy - 8))
        g.text((gx + dx, gy + dy), let, font=F(BOLD, 11), fill=(20, 20, 20, 255), anchor="mm")
    # propiedades
    px = vx + vw + 6
    g.rectangle((px, mid_y, px + pr_w, mid_y + mid_h), fill=(44, 44, 48, 255))
    g.rectangle((px, mid_y, px + 26, mid_y + mid_h), fill=(34, 34, 37, 255))
    for i in range(7):
        g.rounded_rectangle((px + 6, mid_y + 10 + i * 30, px + 20, mid_y + 24 + i * 30), 3,
                            fill=((255, 150, 60) if i == 4 else (110, 110, 120)) + (255,))
    fp = F(REG, 14)
    g.text((px + 36, mid_y + 16), "Material", font=F(BOLD, 14), fill=(235, 235, 240, 255), anchor="lm")
    y0 = mid_y + 40
    for i, (et, val) in enumerate((("Color base", 0.0), ("Metálico", 0.12), ("Rugosidad", 0.62), ("IOR", 0.45),
                                   ("Alfa", 1.0), ("Emisión", 0.0), ("Escala", 0.5))):
        yy = y0 + i * 40
        g.text((px + 36, yy), et, font=fp, fill=(190, 190, 196, 255), anchor="lm")
        bw2 = pr_w - 46
        g.rounded_rectangle((px + 36, yy + 10, px + 36 + bw2, yy + 28), 5, fill=(70, 70, 76, 255))
        if i == 0:
            g.rounded_rectangle((px + 36, yy + 10, px + 36 + bw2, yy + 28), 5, fill=(240, 130, 100, 255))
        elif val > 0:
            g.rounded_rectangle((px + 36, yy + 10, px + 36 + max(10, int(bw2 * val)), yy + 28), 5,
                                fill=(70, 120, 200, 255))
    # línea de tiempo
    ty = mid_y + mid_h
    g.rectangle((bx + 8, ty + 4, bx + bw - 8, ty + tl_h - 2), fill=(34, 34, 37, 255))
    for i in range(0, 25):
        xx = bx + 140 + i * 31
        g.line((xx, ty + 12, xx, ty + 20 if i % 2 else ty + 26), fill=(120, 120, 128, 255))
        if i % 4 == 0:
            g.text((xx + 3, ty + 34), str(i * 10), font=F(REG, 11), fill=(160, 160, 168, 255), anchor="lm")
    for i in range(4):
        g.rounded_rectangle((bx + 20 + i * 24, ty + 13, bx + 36 + i * 24, ty + 31), 3, fill=(80, 80, 88, 255))
    g.rectangle((bx + 140 + 9 * 31 - 1, ty + 8, bx + 140 + 9 * 31 + 1, ty + tl_h - 4), fill=(255, 140, 40, 255))
    return sp(im, 65, 365, rad=18, alfa=140, dy=8)


# ------------------------------------------------------------------ construcción de la línea de rótulos
def _tile_ruta(asset):
    carpeta = R / "assets" / asset / "textures"
    for pat in ("*_diff_1k.jpg", "*_diff_1k.png", "*_col*1k.png", "*_col*1k.jpg"):
        r = sorted(carpeta.glob(pat))
        if r:
            return str(r[0])
    raise FileNotFoundError(str(carpeta))


def construir():
    seg, tv = cargar_tiempos()
    mats = tv["materiales_pompi"]
    caps = []
    S = INICIOS
    t_le = {i: buscar(seg, i, "le") for i in (2, 3, 4)}
    t_revisa = buscar(seg, 2, "revisa")
    T_CARD_FIN = 12.6
    T_MUESTRAS, T_MUESTRAS_FIN = 25.4, 33.3
    T_CHAT, T_CHAT_FIN = 33.4, 37.5
    T_ENVIO = 35.3
    T_HAZLO = buscar(seg, 12, "hazlo")
    T_TECLA_FIN = 35.2
    T_RES = 37.7

    # plano partido
    caps.append(Capa("partido_linea", 0, 2.5, lambda t: 0, lambda e: d_partido(), ent=0, sal=0.1))
    caps.append(Capa("sin_nada", 0, 2.5, lambda t: 0, lambda e: d_pill_partido("SIN NADA", False, 800), ent=0, sal=0.1))
    caps.append(Capa("con_las_3", 0, 2.5, lambda t: 0, lambda e: d_pill_partido("CON LAS 3", True, 1000), ent=0, sal=0.1))

    # barra de progreso (0/3 -> 3/3), llega hasta la fila de muestras y se va con la caja de chat
    cambios = [5.6, 12.7, 18.9]

    def est_barra(t):
        n = sum(1 for c in cambios if t >= c)
        fills = tuple(int(round(10 * ease_out((t - c) / 0.4))) if t >= c else 0 for c in cambios)
        return (n, fills)
    caps.append(Capa("barra", 4.2, T_MUESTRAS_FIN, est_barra, d_barra))

    # titulos, píldoras y comandos de cada herramienta
    caps.append(Capa("titulo1", 5.6, t_revisa, lambda t: 0, lambda e: d_titulo("MCP de Blender")))
    caps.append(Capa("titulo2", 12.7, 18.8, lambda t: 0, lambda e: d_titulo("una skill de Blender")))
    caps.append(Capa("titulo3", 18.9, T_MUESTRAS, lambda t: 0, lambda e: d_titulo("Poly Haven")))
    caps.append(Capa("pild1", t_le[2], t_revisa, lambda t: 0, lambda e: d_pildora("manos")))
    caps.append(Capa("pild2", t_le[3], 18.8, lambda t: 0, lambda e: d_pildora("oficio")))
    caps.append(Capa("pild3", t_le[4], T_MUESTRAS, lambda t: 0, lambda e: d_pildora("material")))

    def comando(nombre, txt, ini, fin, y):
        def est(t):
            n = int(len(txt) * clamp((t - ini - 0.05) / 0.45) + 0.0001)
            chk = int(clamp((t - ini - 0.55) / 0.2) * 4) if t >= ini + 0.55 else 0
            return (n, chk)
        caps.append(Capa(nombre, ini, fin, est, lambda e: d_comando(e, txt, y)))
    comando("cmd1a", "abre Blender", buscar(seg, 2, "abre"), t_revisa, 610)
    comando("cmd1b", "coloca cada pieza", buscar(seg, 2, "coloca"), t_revisa, 690)
    comando("cmd2a", "dónde va la luz", buscar(seg, 3, "sabe"), 18.8, 610)
    comando("cmd2b", "rematar cada acabado", buscar(seg, 3, "cómo"), 18.8, 690)

    # tarjeta de Blender
    caps.append(Capa("blender", t_revisa, T_CARD_FIN, lambda t: 0, lambda e: d_blender()))

    # contador
    t_unos = buscar(seg, 4, "unos")

    def est_cuenta(t):
        return int(round(2400 * ease_out((t - t_unos) / 1.5)))
    caps.append(Capa("contador", t_unos, T_MUESTRAS, est_cuenta, d_cuenta))

    # fila de muestras
    tms = [m["t"] for m in mats]
    xs = [103 + 67 + 148 * i for i in range(6)]
    for i, m in enumerate(mats):
        ruta = _tile_ruta(m["asset"])

        def est(t, i=i):
            a = 1.0 if i == 0 else clamp((t - tms[i]) / 0.15)
            if i < 5:
                a *= 1 - clamp((t - tms[i + 1]) / 0.15)
            return int(round(a * 6))
        caps.append(Capa("tile%d" % i, T_MUESTRAS + 0.08 * i, T_MUESTRAS_FIN, est,
                         lambda e, ruta=ruta, i=i: d_tile(e, ruta, xs[i], 452)))

    def est_et(t):
        return max([0] + [i for i, tt in enumerate(tms) if t >= tt])
    caps.append(Capa("etiqueta_mat", T_MUESTRAS + 0.5, T_MUESTRAS_FIN, est_et, lambda e: d_etiqueta(e, mats)))

    # caja de chat
    TXT = "hazlo de mármol"

    def est_chat(t):
        if t < T_ENVIO:
            n = int(len(TXT) * clamp((t - T_HAZLO) / (T_TECLA_FIN - T_HAZLO)) + 0.0001) if t >= T_HAZLO else 0
            env = -1
            cur = True if 0 < n < len(TXT) else int(t / 0.5) % 2 == 0
        else:
            n, cur = 0, int(t / 0.5) % 2 == 0
            env = int(clamp((t - T_ENVIO) / 0.3) * 6)
            if env >= 6:
                env = -1
        return (n, cur, env)
    caps.append(Capa("chat", T_CHAT, T_CHAT_FIN, est_chat, lambda e: d_chat(e, TXT)))
    caps.append(Capa("etiqueta_tico", 35.4, T_CHAT_FIN, lambda t: 0, lambda e: d_etiqueta_tico()))

    # resumen y botón Seguir
    caps.append(Capa("resumen", T_RES, T_TOTAL + 1, lambda t: 0, lambda e: d_resumen_card(), sal=0))
    for i in range(3):
        caps.append(Capa("fila%d" % i, 37.8 + 0.15 * i, T_TOTAL + 1, lambda t: 0, lambda e, i=i: d_fila(i), sal=0))
    caps.append(Capa("seguir", 37.9, T_TOTAL + 1, lambda t: 0, lambda e: d_seguir(), sal=0))

    # subtítulos
    for i in (0, 1, 2, 3, 4, 5, 12, 13):
        chunks = trozos(seg[i])
        for k, ch in enumerate(chunks):
            ini = ch[0]["ini"]
            if k + 1 < len(chunks):
                fin = chunks[k + 1][0]["ini"]
            else:
                fin = ch[-1]["fin"] + 0.25
            fin = max(fin, ini + 0.3)
            yc = 1110 if ini < 2.5 else 960
            partes = tuple((tk["txt"], tk["flag"]) for tk in ch)
            caps.append(Capa("sub_%d_%d" % (i, k), ini, fin, lambda t: 0,
                             lambda e, partes=partes, yc=yc: d_sub(partes, 54, yc), ent=0.09, sal=0.08, esc0=0.94))
    for j, i in enumerate(range(6, 12)):  # nombre del material, grande y amarillo, hasta el siguiente
        ini = seg[i][0]["ini"]
        fin = seg[i + 1][0]["ini"] if i < 11 else 33.35
        nom = mats[j]["nombre"]
        caps.append(Capa("nombre_%d" % i, ini, fin, lambda t: 0,
                         lambda e, nom=nom: d_sub(((nom, True),), 72, 960), ent=0.12, sal=0.08, esc0=0.88))
    return caps
