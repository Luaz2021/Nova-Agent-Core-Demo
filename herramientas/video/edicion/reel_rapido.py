"""REEL RAPIDO (v1, nivel CapCut basico): una carpeta con clips -> reel vertical listo para subir + proyecto .mlt.

MODO FACIL     python reel_rapido.py CARPETA [--dur 20]
  Mira la carpeta (videos, fotos, musica y voz si las hay) y decide: que trozo de cada clip, encuadre sin bandas negras,
  cortes al ritmo de la musica (lo detecta solo), subtitulos si alguien habla (Whisper local), musica que baja con la voz,
  final fundido, -14 LUFS y revision. Es "voz" el audio que lleva voz/locucion/narracion en el nombre; el resto es musica.
MODO EXACTO    python reel_rapido.py CARPETA --clip a.mp4@2-5.5 --clip "b.mp4@0-3#recorte=30" --fundido 0.4 ...
  Con --clip se respetan el orden, los tiempos y el encuadre tal cual (no se ajustan al ritmo). Lo que se da, manda.

Salida (CARPETA\\reel, reel_2...; nunca pisa): reel.mp4, reel.kdenlive (para retocar), reel.mlt (para melt), subtitulos.srt, hoja.jpg,
plan.json, revision\\. Subtitulos y color van dentro de los dos proyectos como efectos: se cambian o se quitan sin rehacer nada.
Corregir un subtitulo: edita el .srt y repite con --subs ese.srt. Codigo 0 = revisor OK; 1 = el revisor falla; 2 = no se pudo.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kdenlive_mlt as k  # noqa: E402
import nivel1_basico as n1  # noqa: E402
import nivel2_intermedio as n2  # noqa: E402
import proyecto_kdenlive as pk  # noqa: E402
import revisor_video as rv  # noqa: E402
import signos_es  # noqa: E402
from _comun import ff, ffmpeg, sonda  # noqa: E402

EXT_VIDEO = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")
EXT_AUDIO = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")
ES_VOZ = re.compile(r"(?:^|[^a-z])(voz|locucion|locución|narracion|narración|voiceover)", re.I)
SR = 22050
FUENTE_SUBS = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(sys.platform, "DejaVu Sans")  # una letra que ya trae cada sistema
CABE_MIN = 0.30  # menos que un reparto uniforme (0,32) = lo importante esta fuera de la franja vertical: no recortar a pantalla llena


class Aviso(RuntimeError):
    """Problema que se explica al usuario sin traza."""


# ------------------------------------------------------------------ carpeta
def mirar_carpeta(carpeta):
    c = Path(carpeta)
    if not c.is_dir():
        raise Aviso("no existe la carpeta %s" % c)
    visual, musica, voz, raros = [], [], [], []
    orden = lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())]  # noqa: E731  (2 antes que 10)
    for p in sorted((p for p in c.iterdir() if p.is_file()), key=orden):
        e = p.suffix.lower()
        if e in EXT_VIDEO or e in k.EXT_FOTO:
            visual.append(p)
        elif e in EXT_AUDIO:
            (voz if ES_VOZ.search(p.stem) else musica).append(p)
        elif e in (".heic", ".heif", ".gif", ".tif", ".tiff"):
            raros.append(p)
    return visual, musica, voz, raros


# ------------------------------------------------------------------ ritmo
def leer_audio(ruta):
    crudo = subprocess.run([ffmpeg(), "-loglevel", "error", "-i", str(ruta), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                           capture_output=True).stdout
    return np.frombuffer(crudo, dtype=np.float32)


def detectar_ritmo(ruta, max_s=90):
    """(bpm, primer_pulso_s, confianza 0-1, inicio_recomendado_s). bpm None si no hay pulso claro.
    Golpes = subidas de energia en el espectro; el tempo sale de probar rejillas de pulsos sobre los golpes."""
    x = leer_audio(ruta)[:SR * max_s]
    if x.size < SR * 4 or np.abs(x).max() < 1e-4:
        return None, 0.0, 0.0, 0.0
    salto, ven = 220, 1024
    fps = SR / float(salto)
    n = (x.size - ven) // salto
    idx = np.arange(n)[:, None] * salto + np.arange(ven)
    w = np.hanning(ven).astype(np.float32)
    mags = np.concatenate([np.log1p(100 * np.abs(np.fft.rfft(x[i] * w, axis=1))) for i in np.array_split(idx, max(1, n // 1000))])
    sube = np.maximum(0, np.diff(mags, axis=0))
    t0 = (salto + ven / 2.0) / SR

    def golpes(e):
        e = np.maximum(0, e - np.convolve(np.pad(e, 50, mode="edge"), np.ones(101) / 101.0, "valid"))
        return np.convolve(e / (e.std() + 1e-9), [.25, .5, .25], "same")
    graves = golpes(sube[:, 1:8].sum(1))  # hasta ~150 Hz: el bombo marca donde cae el pulso, no el platillo
    env = golpes(sube.sum(1)) + 2 * graves
    if env.max() <= 0:
        return None, 0.0, 0.0, 0.0
    media = env.mean() + 1e-9

    def rejilla(bpm):
        paso = 60.0 * fps / bpm
        fases = np.arange(0, paso, 1.0)
        pos = np.round(fases[:, None] + np.arange(int((env.size - 1 - paso) // paso) + 1) * paso).astype(int)
        v = env[np.minimum(pos, env.size - 1)].mean(1)
        return v.max(), fases[v.argmax()]

    bpms = np.arange(70, 181, 0.25)
    punt = np.array([rejilla(b)[0] for b in bpms]) * np.exp(-0.5 * (np.log2(bpms / 118.0) / 0.9) ** 2)
    b0 = bpms[punt.argmax()]
    finos = np.arange(b0 - 0.5, b0 + 0.5, 0.02)
    v = [rejilla(b) for b in finos]
    mejor = int(np.argmax([a for a, _ in v]))
    bpm, fase = float(finos[mejor]), v[mejor][1]
    conf = float(min(1.0, (v[mejor][0] / media - 1) / 4))
    primer = float(t0 + fase / fps) % (60 / bpm)
    # entrar donde la cancion ya "suena": primer pulso con energia alta (salta intros flojas si sobra musica)
    seg = np.array([np.sqrt(np.mean(x[i * SR:(i + 2) * SR] ** 2)) for i in range(max(1, x.size // SR - 2))])
    s = int(np.argmax(seg >= 0.7 * np.percentile(seg, 90)))
    inicio = primer + np.ceil(max(0, s - primer) / (60 / bpm)) * 60 / bpm
    return (bpm if conf >= 0.3 else None), primer, conf, float(inicio)


# ------------------------------------------------------------------ mirar clips
def _grises(ruta, dur):
    w, h = 96, 54
    rapido = ["-skip_frame", "nokey"] if dur > 90 else []
    fps = 4.0 if dur <= 90 else 1.0
    c = subprocess.run([ffmpeg(), "-loglevel", "error", "-threads", "2", *rapido, "-i", str(ruta), "-an", "-vf",
                        "fps=%g,scale=%d:%d,format=gray" % (fps, w, h), "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(c[:len(c) // (w * h) * w * h], np.uint8).reshape(-1, h, w).astype(np.float32), fps


def barras_incrustadas(g):
    """(arriba, abajo, izquierda, derecha) en fraccion si el propio clip trae bandas negras; None si no."""
    if len(g) < 2:
        return None
    m = g.max(0)

    def par(v):
        oscuro = v < 22
        a = len(v) if oscuro.all() else int(np.argmin(oscuro))
        b = len(v) if oscuro.all() else int(np.argmin(oscuro[::-1]))
        return (a / len(v), b / len(v)) if a and b and abs(a - b) <= 1 and 0.04 < a / len(v) < 0.4 else (0, 0)
    filas, cols = par(m.max(1)), par(m.max(0))
    return filas + cols if any(filas + cols) else None


def foco_vertical(g, ancho, alto, w, h):
    """(foco %, parte del detalle que cabe) de la mejor franja vertical si se recorta el clip a la forma del video."""
    gx = np.abs(np.diff(g, axis=2))[:, :-1, :] + np.abs(np.diff(g, axis=1))[:, :, :-1]
    col = np.maximum(0, gx.mean(0) - np.median(gx)).sum(0)
    n = len(col)
    f = max(1, int(round(n * min(1.0, ancho * h / float(alto * w)))))
    centro = np.exp(-0.5 * (((np.arange(n) + 0.5) / n - 0.5) / 0.2) ** 2)  # lo importante suele ir hacia el centro
    i = int(np.convolve(col * centro, np.ones(f), "valid").argmax())
    return round(100.0 * (i + f / 2.0) / n, 1), float(col[i:i + f].sum() / (col.sum() + 1e-9))


def puntuar(g):
    """Nota por fotograma: nitidez; negros y cambios de plano salen a cero o en negativo."""
    if not len(g):
        return np.zeros(1)
    nit = np.abs(np.diff(g, axis=2)).mean((1, 2)) + np.abs(np.diff(g, axis=1)).mean((1, 2))
    nota = nit / (nit.max() + 1e-6)
    nota[g.mean((1, 2)) < 8] = 0
    if len(g) > 1:
        salto = np.concatenate([[0], np.abs(np.diff(g, axis=0)).mean((1, 2))])
        nota[salto > 45] = -5
    return nota


def mejor_tramo(nota, fps, dur, largo, usados=()):
    """Inicio (s) del mejor trozo libre de `largo` s, o None si no cabe."""
    if largo > dur + 1e-6:
        return None
    mejor = None
    margen = 0.15 if dur - largo > 0.4 else 0.0
    inicios = np.arange(margen, dur - largo - margen + 1e-6, 0.1)
    if largo + 1 < dur < 2 * largo + 2 * margen:  # clip corto: pegado a un extremo, para que quepa otro trozo distinto
        inicios = [margen, dur - largo - margen]
    for t in inicios:
        if any(t < b - 1e-6 and t + largo > a + 1e-6 for a, b in usados):
            continue
        n = nota[int(t * fps):max(int(t * fps) + 1, int(np.ceil((t + largo) * fps)))]
        v = (float(n.mean()) if len(n) else 0.0) - 0.03 * t / dur  # a igualdad, pronto: deja sitio para otro trozo
        if mejor is None or v > mejor[0]:
            mejor = (v, round(float(t), 3))
    return None if mejor is None else mejor[1]


def preparar(p, trabajo, ancho, alto, relleno):
    """Ficha de un clip: ruta a usar (sin bandas incrustadas), duracion, nota por fotograma y encuadre."""
    foto = k.es_foto(p)
    w, h = k.medidas(p)
    d = dict(nombre=p.name, ruta=str(p), foto=foto, dur=1e9 if foto else sonda(str(p))["duracion"], usados=[])
    if foto:
        from PIL import Image, ImageOps
        with Image.open(p) as im:
            g = np.asarray(ImageOps.exif_transpose(im).convert("L").resize((96, 54)), np.float32)[None]
        fps = 1.0
    else:
        g, fps = _grises(p, d["dur"])
        b = barras_incrustadas(g)
        if b:
            a, z, i, r = b
            crop = "crop=floor(iw*%.4f/2)*2:floor(ih*%.4f/2)*2:iw*%.4f:ih*%.4f" % (1 - i - r - (.02 if i else 0), 1 - a - z - (.02 if a else 0),
                                                                                 i + (.01 if i else 0), a + (.01 if a else 0))
            nuevo = trabajo / (p.stem + "_sin_bandas.mp4")
            ff("-i", str(p), "-vf", crop, "-c:v", "libx264", "-crf", "16", "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(nuevo))
            d.update(ruta=str(nuevo), dur=sonda(str(nuevo))["duracion"], bandas_quitadas=True)
            w, h = k.medidas(nuevo)
            g, fps = _grises(nuevo, d["dur"])
    d.update(nota=puntuar(g), fps=fps, ancho=w, alto=h)
    modo, foco = k.elegir_relleno(relleno, w, h, ancho, alto), 50.0
    if modo in ("desenfoque", "recorte") and len(g):
        foco, cabe = foco_vertical(g, ancho, alto, w, h) if w * alto > h * ancho else (50.0, 0)
        d["detalle_en_franja"] = round(cabe, 2)
        if relleno == "auto" and modo == "desenfoque" and True:
            # lo importante cabe en la franja vertical -> pantalla llena; si no, agrandado con fondo desenfocado
            modo = "recorte" if cabe >= CABE_MIN else "medio"
    d.update(relleno=modo, foco=foco if modo in ("recorte", "medio") else 50.0)
    return d


# ------------------------------------------------------------------ plan
def pulsos_por_plano(pulso, plano):
    return min((1, 2, 4, 8, 16), key=lambda n: abs(np.log(n * pulso / plano)))


def planificar(fichas, dur, pulso, plano=2.0, fundido=0.0):
    """Reparte `dur` s en planos de pulsos enteros; cada clip sale una vez antes de repetir y nunca con el mismo trozo.
    fichas con 'habla' = (ini, fin) entran enteras. Devuelve (planos, avisos). plano = dict(ficha, desde, hasta)."""
    avisos, total = [], max(1, int(round(dur / pulso)))
    n = pulsos_por_plano(pulso, plano)
    hablan = [f for f in fichas if f.get("habla")]
    mudos = [f for f in fichas if not f.get("habla")]
    elegidos, gastado = {}, 0
    for f in hablan:
        a, b = f["habla"]
        p = int(np.ceil((b - a) / pulso - 1e-6))
        if elegidos and gastado + p > total:
            avisos.append("%s se queda fuera: no cabe lo que dice en %.0f s" % (f["nombre"], dur))
            continue
        elegidos[id(f)] = dict(ficha=f, desde=a, hasta=min(f["dur"], a + p * pulso))
        gastado += p
    if gastado > total:
        avisos.append("lo que se dice dura mas que lo pedido: el video sale de %.1f s" % (gastado * pulso))
    resto = max(0, total - gastado)
    def hacen_falta(n):  # el ultimo plano puede ser algo mas corto
        return (len(mudos) - 1) * n + max(1, n // 2)
    while mudos and n > 1 and n * pulso / 2 >= 0.7 and hacen_falta(n) > resto:
        n //= 2
    if mudos and hacen_falta(n) > resto:
        caben = resto // n
        for f in mudos[caben:]:
            avisos.append("%s se queda fuera: hay mas clips que sitio" % f["nombre"])
        mudos = mudos[:caben]
    vueltas, repetir = [], False  # planos sin voz, por vueltas
    while resto > 0 and mudos:
        puesto = False
        # mas sitio libre primero en las vueltas de relleno; la primera respeta el orden de la carpeta
        for f in mudos if not vueltas else sorted(mudos, key=lambda f: len(f["usados"])):
            if resto <= 0:
                break
            if f["foto"] and len(f["usados"]) >= 2:
                continue
            if vueltas and vueltas[-1]["ficha"] is f and len(mudos) > 1 and not repetir:
                continue  # nunca dos trozos seguidos del mismo clip si hay otro con sitio
            m = resto if resto - n < max(1, n // 2) else n
            while m >= 1:
                largo = m * pulso + fundido
                t = 0.0 if f["foto"] else mejor_tramo(f["nota"], f["fps"], f["dur"], largo, f["usados"])
                if t is not None and (m * pulso >= 0.6 or m == resto):
                    break
                m, t = m - 1, None
            else:
                t = None
            if t is None:
                continue
            f["usados"].append((t, t + largo))
            vueltas.append(dict(ficha=f, desde=t, hasta=t + largo))
            resto, puesto = resto - m, True
        if not puesto and not repetir and len(mudos) > 1:
            repetir = True
            continue
        if not puesto:
            avisos.append("no hay material para %.0f s: el video sale mas corto (%.1f s)" % (dur, (total - resto) * pulso))
            break
    # primera vuelta en el orden de la carpeta (con los que hablan en su sitio) y despues el resto
    primera, vistos, demas = {}, set(), []
    for p in vueltas:
        (demas.append(p) if id(p["ficha"]) in vistos else primera.__setitem__(id(p["ficha"]), p))
        vistos.add(id(p["ficha"]))
    primera.update(elegidos)
    planos = [primera[id(f)] for f in fichas if id(f) in primera] + demas
    if not planos:
        raise Aviso("no hay clips que quepan en %.0f s" % dur)
    if fundido:  # los extremos no solapan con nadie
        for p, lado in ((planos[0], "desde"), (planos[-1], "hasta")):
            if not p["ficha"].get("habla"):
                p[lado] += fundido / 2 if lado == "desde" else -fundido / 2
    return planos, avisos


def cuadrar(planos, fps, fundido=0.0):
    """Ajusta cada plano a fotogramas enteros SOBRE la linea de tiempo: el redondeo no se acumula y el corte 20 cae a tiempo."""
    ideal, puesto, f = 0.0, 0, int(round(fundido * fps))
    for i, p in enumerate(planos):
        ideal += p["hasta"] - p["desde"] - (fundido if i < len(planos) - 1 else 0)
        n = max(1, int(round(ideal * fps)) - puesto + (f if i < len(planos) - 1 else 0))
        a = int(round(p["desde"] * fps))
        if not p["ficha"]["foto"]:
            a = max(0, min(a, int(p["ficha"]["dur"] * fps) - n))
        p["desde"], p["hasta"] = a / float(fps), (a + n) / float(fps)
        puesto += n - (f if i < len(planos) - 1 else 0)
    return planos


# ------------------------------------------------------------------ subtitulos
FLOJAS = set("a al ante con de del el en es la las lo los mi muy más no o para pero por que qué se si sin su sus tu tus un una unas unos y".split())


def trocear(palabras, max_car=36, max_s=3.0, hueco=0.6):
    """Palabras con tiempos -> subtitulos cortos (max. 2 lineas). Primero corta en pausas y puntuacion; si una frase no cabe,
    la reparte en trozos parecidos, sin dejar una palabra suelta ni acabar en 'la', 'de', 'que'..."""
    frases, act = [], []
    for w in palabras:
        if act and w["ini"] - act[-1]["fin"] > hueco:
            frases.append(act)
            act = []
        act.append(w)
        if re.search(r"[.!?…]$", w["texto"]):
            frases.append(act)
            act = []
    if act:
        frases.append(act)

    def texto(ws):
        return " ".join(w["texto"] for w in ws)

    def cabe(ws):
        return len(ws) == 1 or (len(texto(ws)) <= max_car and ws[-1]["fin"] - ws[0]["ini"] <= max_s)
    subs = []
    for f in frases:
        coste, corte = [0.0] + [1e18] * len(f), [0] * (len(f) + 1)  # reparto de menor coste
        for b in range(1, len(f) + 1):
            for a in range(b):
                t = f[a:b]
                if not cabe(t):
                    continue
                c = coste[a] + 10 + (max_car - len(texto(t))) ** 2 / 60.0
                if b < len(f):
                    ult = t[-1]["texto"]
                    c += 25 if ult.lower().strip("¿¡") in FLOJAS else 0
                    c -= 20 if ult[-1] in ",;:" else 0
                c += 15 if len(t) == 1 and len(f) > 1 else 0
                if c < coste[b]:
                    coste[b], corte[b] = c, a
        trozos, b = [], len(f)
        while b:
            trozos.append(f[corte[b]:b])
            b = corte[b]
        subs += [[t[0]["ini"], t[-1]["fin"], texto(t)] for t in reversed(trozos)]
    for i, s in enumerate(subs):
        tope = subs[i + 1][0] if i + 1 < len(subs) else s[1] + 0.5
        s[1] = round(min(max(s[1] + 0.2, s[0] + 0.7), max(tope, s[0] + 0.2)), 3)
    return [tuple(s) for s in subs]


def dos_lineas(texto, max_linea=20):
    pal = texto.split()
    if len(texto) <= max_linea or len(pal) < 2:
        return texto
    i = min(range(1, len(pal)), key=lambda j: abs(len(" ".join(pal[:j])) - len(" ".join(pal[j:])))
            + (6 if pal[j - 1].lower() in FLOJAS else 0))
    return " ".join(pal[:i]) + "\n" + " ".join(pal[i:])


def _hms(t, sep=","):
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d%s%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, sep, ms % 1000)


def escribir_srt(ruta, subs):
    Path(ruta).write_text("\n".join("%d\n%s --> %s\n%s\n" % (i, _hms(a), _hms(b), dos_lineas(t)) for i, (a, b, t) in enumerate(subs, 1)),
                          encoding="utf-8")


def leer_srt(ruta):
    subs = []
    for bloque in re.split(r"\n\s*\n", Path(ruta).read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()):
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)[^\n]*\n(.+)", bloque, re.S)
        if m:
            v = [int(x) for x in m.groups()[:8]]
            subs.append((v[0] * 3600 + v[1] * 60 + v[2] + v[3] / 1000.0, v[4] * 3600 + v[5] * 60 + v[6] + v[7] / 1000.0,
                         " ".join(m.group(9).split())))
    if not subs:
        raise Aviso("no hay subtitulos validos en %s" % ruta)
    return subs


def escribir_ass(ruta, subs, ancho, alto, estilo="contorno"):
    """Subtitulos grandes, dentro de la zona segura (en vertical: por encima de los botones y el texto de la app)."""
    vertical = alto > ancho
    tam = round(ancho * (0.092 if vertical else 0.046))
    izq, der, abajo = ((round(ancho * .10), round(ancho * .13), round(alto * .24)) if vertical
                       else (round(ancho * .1), round(ancho * .1), round(alto * .09)))
    borde, contorno, fondo = (3, round(tam * .22), "&H30000000") if estilo == "caja" else (1, max(3, round(tam * .085)), "&H80000000")
    color_borde = "&H30000000" if estilo == "caja" else "&H00000000"
    t = ("[Script Info]\nScriptType: v4.00+\nPlayResX: %d\nPlayResY: %d\nLayoutResX: %d\nLayoutResY: %d\nWrapStyle: 0\nScaledBorderAndShadow: yes\n\n"
         "[Kdenlive Extradata]\nMaxLayer: 0\nDefaultStyles: Default\n\n[V4+ Styles]\n"
         "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
         "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
         "Style: Default,%s,%d,&H00FFFFFF,&H00FFFFFF,%s,%s,-1,0,0,0,100,100,0,0,%d,%d,%d,2,%d,%d,%d,1\n\n[Events]\n"
         "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
         % (ancho, alto, ancho, alto, FUENTE_SUBS, tam, color_borde, fondo, borde, contorno, 0 if estilo == "caja" else 2, izq, der, abajo))
    for a, b, txt in subs:
        txt = dos_lineas(txt.replace("{", "(").replace("}", ")").replace("\\", "/")).replace("\n", "\\N")
        t += "Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (_hms(a, ".")[1:-1], _hms(b, ".")[1:-1], txt)
    Path(ruta).write_text(t, encoding="utf-8")


def transcribir(archivos, trabajo, idioma, modelo):
    sal = trabajo / "palabras.json"
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("transcribir_palabras.py")), str(sal), *archivos,
                        "--idioma", idioma, "--modelo", modelo], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise Aviso("sin transcripcion: %s\n(o repite con --subs no, o --subs archivo.srt)" % ((r.stdout + r.stderr).strip()[-600:]))
    return json.loads(sal.read_text(encoding="utf-8"))


def suena(ruta):
    """True si el archivo tiene audio que no es silencio."""
    if not sonda(str(ruta))["tiene_audio"]:
        return False
    v = rv.lufs(str(ruta))
    return v is not None and v > -50


def ganancia(ruta, objetivo):
    v = rv.lufs(str(ruta))
    return 0.0 if v is None or v < -60 else round(max(-24.0, min(24.0, objetivo - v)), 1)


QUE_HACE = {"recorte": "llena la pantalla y pierde los lados", "medio": "agrandado, con su propio fondo desenfocado",
            "desenfoque": "entero, con su propio fondo desenfocado", "bandas": "entero, CON BANDAS NEGRAS"}


def aviso_encuadre(planos, vertical):
    """Una linea por forma de rellenar elegida, con sus clips y como cambiarla."""
    grupos = {}
    for p in planos:
        f = p["ficha"]
        if f["relleno"] and f["nombre"] not in grupos.setdefault(f["relleno"], []):
            grupos[f["relleno"]].append(f["nombre"])
    fuera = ["encuadre '%s' (%s): %s" % (m, QUE_HACE.get(m, "decide solo"), ", ".join(n)) for m, n in grupos.items() if n]
    if fuera and vertical:
        fuera[-1] += ". Para cambiarlo: --relleno recorte o --relleno desenfoque"
    return fuera


def _duracion(planos, fps, fundido):
    """Lo que durara el montaje, contado en fotogramas como lo hace escribir_mlt."""
    n = sum(max(1, k._frames(p["hasta"], fps) - k._frames(p["desde"], fps)) for p in planos)
    return (n - (len(planos) - 1) * k._frames(fundido, fps)) / float(fps)


# ------------------------------------------------------------------ todo junto
def carpeta_salida(carpeta, pedida):
    base = Path(pedida) if pedida else Path(carpeta) / "reel"
    n, d = 2, base
    while d.exists() and any(x.name.lower() != "desktop.ini" for x in d.iterdir()):
        d, n = base.with_name("%s_%d" % (base.name, n)), n + 1
    (d / "trabajo").mkdir(parents=True, exist_ok=True)
    return d.resolve()


def _buscar(carpeta, ruta):
    p = Path(ruta)
    p = p if p.is_absolute() or p.exists() else Path(carpeta) / ruta
    if not p.exists():
        raise Aviso("no encuentro %s" % ruta)
    return p.resolve()


def clips_exactos(carpeta, textos, relleno, ancho, alto, foto_dur, ritmo=None):
    planos = []
    for t in textos:
        resto, modo, foco = k.separar_relleno(t)
        ruta, d, h = k.parsear_clip(resto)
        p = _buscar(carpeta, ruta)
        d, h2, dur = k._tramo(p, d, h, foto_dur)
        if h is not None and dur is not None and h > dur + 0.05:
            raise Aviso("%s dura %.2f s y pides hasta %.2f" % (p.name, dur, h))
        w0, h0 = k.medidas(p)
        f = dict(nombre=p.name, ruta=str(p), foto=k.es_foto(p), dur=dur or 1e9, usados=[],
                 relleno=modo or k.elegir_relleno(relleno, w0, h0, ancho, alto), foco=foco)
        planos.append(dict(ficha=f, desde=d, hasta=h2))
    return planos


def hacer(a, decir=print):
    ancho, alto = [int(v) for v in a.res.lower().split("x")]
    visual, musicas, voces, raros = mirar_carpeta(a.carpeta)
    avisos = ["%s no se usa: formato no admitido (pasalo a jpg)" % p.name for p in raros]
    if not visual and not a.clip:
        raise Aviso("en %s no hay videos ni fotos" % a.carpeta)
    musica = None if a.musica == "no" else _buscar(a.carpeta, a.musica) if a.musica else (musicas[0].resolve() if musicas else None)
    voz = None if a.voz == "no" else _buscar(a.carpeta, a.voz) if a.voz else (voces[0].resolve() if voces else None)
    if musicas[1:] and not a.musica:
        avisos.append("hay varias musicas: uso %s (elige otra con --musica)" % musica.name)
    if voces[1:] and not a.voz:
        avisos.append("hay varias voces: uso %s (elige otra con --voz)" % voz.name)
    srt = _buscar(a.carpeta, a.subs) if a.subs not in ("auto", "no") else None
    if a.color and a.color not in ("calido", "frio", "contraste"):
        a.color = str(_buscar(a.carpeta, a.color))
    sal = carpeta_salida(a.carpeta, a.salida)
    trabajo = sal / "trabajo"

    # 1. ritmo
    bpm, conf, inicio = a.bpm, None, 0.0
    if musica:
        b, primer, conf, inicio = detectar_ritmo(musica)
        if not bpm:
            bpm = b
            if not b:
                avisos.append("la musica no tiene un pulso claro: cortes regulares, sin ritmo (o dalo con --bpm)")
        dm = sonda(str(musica))["duracion"]
        if a.musica_desde is not None:
            inicio = a.musica_desde
        elif not bpm:
            inicio = 0.0
        elif dm - inicio < (a.dur or 20) + 1:
            inicio = primer  # musica corta: desde el principio
        if inicio > 0.02:  # la cancion entra justo en un pulso: el primer corte ya cae a tiempo
            nueva = trabajo / "musica_desde_pulso.wav"
            ff("-ss", "%.3f" % inicio, "-i", str(musica), "-vn", "-ac", "2", "-ar", "48000", str(nueva))
            musica_uso = nueva
        else:
            musica_uso = musica
    pulso = 60.0 / bpm if bpm else 0.5

    # 2. quien habla
    palabras, hablan = {}, []
    if not voz and a.audio_clips != "no":
        fuente = [k.parsear_clip(k.separar_relleno(t)[0])[0] for t in a.clip] if a.clip else visual
        fuente = list(dict.fromkeys(str(_buscar(a.carpeta, p)) for p in fuente))
        hablan = [p for p in fuente if not k.es_foto(p) and suena(p)]
    if a.subs == "auto" and (voz or hablan):
        crudo = transcribir([str(voz)] if voz else hablan, trabajo, a.idioma, a.modelo)
        palabras = {r: w for r, w in crudo.items() if len(w) >= 3}
        if voz and not palabras:
            avisos.append("no se entiende la voz de %s: sale sin subtitulos" % voz.name)
        if a.idioma == "es":
            palabras = {r: signos_es.abrir_signos(w) for r, w in palabras.items()}
            avisos += ["puede ser una pregunta y no lleva signos: \"%s\" (si lo es, corrige el .srt y repite con --subs)" % t
                       for w in palabras.values() for t in signos_es.dudas(w)]
    elif hablan and a.subs == "no" and a.audio_clips == "auto":
        avisos.append("sin transcribir no se si hablan en los clips: su sonido va apagado (--audio-clips si para dejarlo)")

    # 3. plan de planos
    dur = a.dur or 20.0
    if voz:
        dv = sonda(str(voz))["duracion"]
        if a.dur and dv > a.dur:
            avisos.append("la voz dura %.1f s, mas que los %.0f pedidos: manda la voz" % (dv, a.dur))
        if not a.dur or dv > a.dur:
            dur = np.ceil((dv + a.voz_desde + 0.8) / pulso) * pulso
    if a.clip:
        planos = clips_exactos(a.carpeta, a.clip, a.relleno, ancho, alto, a.foto_dur)
        if a.dur:
            avisos.append("con --clip mandan los tiempos de cada clip: --dur no se usa")
    else:
        fichas = []
        for p in visual:
            f = preparar(p.resolve(), trabajo, ancho, alto, a.relleno)
            w = palabras.get(str(p.resolve()))
            if w:
                f["habla"] = (max(0.0, w[0]["ini"] - 0.2), min(f["dur"], w[-1]["fin"] + 0.35))
            fichas.append(f)
        planos, av = planificar(fichas, dur, pulso, a.plano, a.fundido)
        avisos += av
        cuadrar(planos, a.fps, a.fundido)

    # 4. donde cae cada plano y que se oye
    t, tramos_voz, subs, clips = 0.0, [], [], []
    for i, p in enumerate(planos):
        f = p["ficha"]
        w = [] if voz else [x for x in palabras.get(str(Path(f["ruta"]).resolve()), palabras.get(str(_origen(a.carpeta, f)), []))
                            if x["ini"] >= p["desde"] - 0.05 and x["fin"] <= p["hasta"] + 0.15]
        if a.audio_clips != "auto":
            son = a.audio_clips
        else:
            son = "%.1f" % ganancia(f["ruta"], -16.0) if w else "no"
        aqui = [dict(x, ini=x["ini"] - p["desde"] + t, fin=x["fin"] - p["desde"] + t) for x in w]
        subs += trocear(aqui)
        if aqui:
            tramos_voz.append((aqui[0]["ini"], aqui[-1]["fin"]))
        clips.append((f["ruta"], p["desde"], p["hasta"], f["relleno"] or "auto", f["foco"], son))
        p["en"] = round(t, 3)
        t += p["hasta"] - p["desde"] - (a.fundido if i < len(planos) - 1 else 0)
    if voz:
        w = [dict(x, ini=x["ini"] + a.voz_desde, fin=x["fin"] + a.voz_desde) for x in palabras.get(str(voz), [])]
        subs = trocear(w)
        tramos_voz = [(s[0], s[1]) for s in subs] or [(a.voz_desde, a.voz_desde + sonda(str(voz))["duracion"])]
    if srt:
        subs = leer_srt(srt)
        tramos_voz = tramos_voz or ([(s[0], s[1]) for s in subs] if voz or a.audio_clips != "no" and hablan else [])

    # 5. proyecto y render
    av_mlt, mlt = [], sal / "reel.mlt"
    hay_voz = bool(tramos_voz)
    total = _duracion(planos, a.fps, a.fundido)
    subs = [(x, min(y, total), z) for x, y, z in subs if x < total - 0.1]
    ass = cube = None
    if subs:
        escribir_srt(sal / "subtitulos.srt", subs)
        ass = sal / "reel.kdenlive.ass"  # el nombre que espera Kdenlive; lo usan los dos proyectos
        escribir_ass(ass, subs, ancho, alto, a.subs_estilo)
    if a.color:
        cube = sal / "color.cube"
        if a.color.lower().endswith(".cube"):
            cube.write_bytes(Path(a.color).read_bytes())
        else:
            n2.crear_cube(str(cube), a.color)
    total = k.escribir_mlt(mlt, clips, ancho=ancho, alto=alto, fps=a.fps, fundido=a.fundido, foto_zoom=a.foto_zoom,
                           musica=str(musica_uso) if musica else None,
                           musica_db=(a.musica_db if a.musica_db is not None else ganancia(musica, -20.0 if hay_voz else -16.0)) if musica else 0,
                           musica_salida=a.final, negro_final=min(a.final, 0.6) if a.negro else 0.0,
                           voz=str(voz) if voz else None, voz_db=ganancia(voz, -16.0) if voz else 0.0, voz_desde=a.voz_desde,
                           musica_baja=tramos_voz if musica else None, musica_baja_db=a.bajada, avisos=av_mlt,
                           cube=cube, subtitulos=ass)
    kden = pk.convertir(mlt, sal / "reel.kdenlive")
    avisos += [x for x in av_mlt if "ENCIMA" in x] + aviso_encuadre(planos, alto > ancho)
    if voz and sonda(str(voz))["duracion"] + a.voz_desde > total + 0.05:
        avisos.append("la voz es mas larga que el video y se corta: hacen falta mas clips o mas segundos")
    plan = dict(duracion=round(total, 2), bpm=round(bpm, 2) if bpm else None, confianza_ritmo=conf and round(conf, 2),
                musica=musica and musica.name, musica_desde=round(inicio, 2), voz=voz and voz.name, subtitulos=len(subs), avisos=avisos,
                planos=[dict(en=p["en"], clip=p["ficha"]["nombre"], desde=round(p["desde"], 2), hasta=round(p["hasta"], 2),
                             relleno=p["ficha"]["relleno"], foco=p["ficha"]["foco"], habla=bool(p["ficha"].get("habla"))) for p in planos])
    (sal / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    decir("Ritmo: %s | %d planos | %.1f s | %d subtitulos" % ("%.1f bpm" % bpm if bpm else "sin pulso", len(planos), total, len(subs)))
    for p in plan["planos"]:
        decir("  %5.2f s  %s @%.2f-%.2f  %s" % (p["en"], p["clip"], p["desde"], p["hasta"],
                                                 (p["relleno"] or "entero") + (" foco %g" % p["foco"] if p["relleno"] in ("recorte", "medio") else "")))
    for x in avisos:
        decir("AVISO: " + x)
    if a.sin_render:
        decir("Proyecto: %s (sin render)" % kden)
        return 0, plan, sal
    final = sal / "reel.mp4"
    paso = k.renderizar(mlt, str(trabajo / "base.mp4"), crf=18)
    con_audio = sonda(paso)["tiene_audio"] and (rv.lufs(paso) or -99) > -60
    if con_audio:
        n1.normalizar(paso, str(final), a.lufs)
    else:
        ff("-i", paso, "-c", "copy", str(final))
    # 6. revision
    ok, informe, datos = rv.revisar(str(final), sal / "revision", dur_esperada=total, res="%dx%d" % (ancho, alto),
                                    lufs_obj=a.lufs if con_audio else None, tol_lufs=1.0, max_negro=0.8, max_silencio=2.0 if con_audio else 1e9)
    hoja(final, sal / "hoja.jpg", total)
    (sal / "revision" / "informe.txt").write_text(informe, encoding="utf-8")
    decir(informe)
    decir("Video: %s\nKdenlive: %s\nMira con view_file: %s" % (final, kden, sal / "hoja.jpg"))
    return (0 if ok else 1), plan, sal


def _origen(carpeta, ficha):
    p = Path(carpeta) / ficha["nombre"]
    return p.resolve()


def hoja(video, salida, dur, n=12):
    ff("-i", str(video), "-vf", "fps=%.5f,scale=240:-2:out_range=full,format=yuvj420p,tile=6x%d:padding=4" % (n / dur, (n + 5) // 6), "-frames:v", "1", "-q:v", "3", str(salida))


def opciones():
    ap = argparse.ArgumentParser(prog="reel_rapido", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("carpeta")
    ap.add_argument("--dur", type=float, help="segundos (20 por defecto; con voz, lo que dure la voz)")
    ap.add_argument("--salida", help="carpeta de salida (por defecto CARPETA\\reel)")
    ap.add_argument("--musica", help="archivo o 'no'"), ap.add_argument("--voz", help="archivo de locucion o 'no'")
    ap.add_argument("--subs", default="auto", help="auto, no o un .srt")
    ap.add_argument("--subs-estilo", choices=("contorno", "caja"), default="contorno")
    ap.add_argument("--idioma", default="es", help="idioma de la voz (es, en, auto)"), ap.add_argument("--modelo", default="small")
    e = ap.add_argument_group("modo exacto")
    e.add_argument("--clip", action="append", default=[], metavar="RUTA@INI-FIN[#recorte=30]", help="repetible; orden y tiempos exactos")
    e.add_argument("--plano", type=float, default=2.0, help="segundos aproximados por plano en modo facil")
    e.add_argument("--fundido", type=float, default=0.0, help="segundos de fundido entre planos (0 = corte seco)")
    e.add_argument("--bpm", type=float), e.add_argument("--musica-desde", type=float, help="segundo de la cancion en que empieza")
    e.add_argument("--musica-db", type=float, help="dB fijos para la musica"), e.add_argument("--voz-desde", type=float, default=0.0)
    e.add_argument("--bajada", type=float, default=-10.0, help="dB que baja la musica con la voz")
    e.add_argument("--audio-clips", default="auto", help="auto (solo si hablan), si, no o dB")
    e.add_argument("--relleno", choices=k.RELLENOS, default="auto"), e.add_argument("--foto-zoom", type=float, default=6.0)
    e.add_argument("--foto-dur", type=float, default=2.0)
    e.add_argument("--color", help="calido, frio, contraste o un .cube")
    e.add_argument("--final", type=float, default=1.5, help="segundos de apagado final de la musica")
    e.add_argument("--sin-negro", dest="negro", action="store_false", help="no fundir la imagen a negro al final")
    e.add_argument("--lufs", type=float, default=-14.0), e.add_argument("--res", default="1080x1920"), e.add_argument("--fps", type=int, default=30)
    ap.add_argument("--sin-render", action="store_true", help="solo el plan y el .mlt")
    return ap


def main(argv=None):
    ap = opciones()
    a = ap.parse_args(argv)
    if a.audio_clips not in ("auto", "si", "no"):
        try:
            float(a.audio_clips)
        except ValueError:
            ap.error("--audio-clips: auto, si, no o dB")
    if not re.fullmatch(r"\d+x\d+", a.res.lower()) or min(a.dur or 1, a.plano, a.foto_dur, a.bpm or 1) <= 0 or a.fundido < 0:
        ap.error("--res va como 1080x1920 y las duraciones deben ser positivas")
    try:
        return hacer(a)[0]
    except (Aviso, ValueError, FileNotFoundError, RuntimeError) as e:
        print("NO SE PUDO: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
