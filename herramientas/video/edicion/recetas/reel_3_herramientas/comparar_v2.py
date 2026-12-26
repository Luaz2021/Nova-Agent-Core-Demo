"""Hojas de comparación referencia / reel v2.

  python comparar_v2.py [VIDEO] [--sufijo _prov]
VIDEO por defecto montaje/reel_v2.mp4. Genera (junto al vídeo, en montaje/):
  comparacion_v2.jpg          t = 0.5, 1.5, ..., 39.5: celda de la referencia (hoja_*.png) + fotograma de v2, 8 parejas por fila
  comparacion_detalle_v2.jpg  fotogramas 1.0, 5.5, 10.5, 11.5, 23.5, 27.5, 34.5, 38.5 a 337x600 (detalle_*.png) + v2
Con --sufijo X los archivos se llaman comparacion_v2X.jpg / comparacion_detalle_v2X.jpg.
"""
import argparse
import io
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

R = Path(__file__).resolve().parents[1]
M = R / "montaje"
REF = R / "referencia"

HOJAS = ["hoja_00.5-07.5.png", "hoja_08.5-15.5.png", "hoja_16.5-23.5.png", "hoja_24.5-31.5.png", "hoja_32.5-39.5.png"]
DETALLES = {  # archivo: (instantes, x de cada fotograma)
    "detalle_01.0_05.5.png": (1.0, 5.5), "detalle_10.5_11.5.png": (10.5, 11.5),
    "detalle_23.5_27.5.png": (23.5, 27.5), "detalle_34.5_38.5.png": (34.5, 38.5)}


def fotograma(video, t):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-ss", "%.3f" % t, "-i", str(video),
                        "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True)
    return Image.open(io.BytesIO(p.stdout)).convert("RGB")


def celda_ref(t):
    i = int((t - 0.5) // 8)
    k = int(round(t - 0.5)) % 8
    hoja = Image.open(REF / HOJAS[i]).convert("RGB")
    x, y = int(round((k % 4) * 171.9)), (k // 4) * 300
    return hoja.crop((x, y, x + 169, y + 300))


def detalle_ref(t):
    for nombre, ts in DETALLES.items():
        if t in ts:
            im = Image.open(REF / nombre).convert("RGB")
            x = 0 if t == ts[0] else 341
            return im.crop((x, 0, x + 337, 600))
    raise KeyError(t)


def rotulo(d, xy, txt, tam=18, color=(255, 255, 255)):
    d.text(xy, txt, font=ImageFont.load_default(tam), fill=color)


def hoja(pares, alto, por_fila, destino, tam_etiqueta):
    """pares = [(t, ref, v2)] ya a la misma altura."""
    wp = pares[0][1].width + pares[0][2].width + 3
    gap, banda = 12, tam_etiqueta + 10
    filas = (len(pares) + por_fila - 1) // por_fila
    W = por_fila * (wp + gap) + gap
    Hh = filas * (alto + banda + gap) + gap
    lienzo = Image.new("RGB", (W, Hh), (18, 18, 22))
    d = ImageDraw.Draw(lienzo)
    for n, (t, ref, v2) in enumerate(pares):
        x = gap + (n % por_fila) * (wp + gap)
        y = gap + (n // por_fila) * (alto + banda + gap)
        rotulo(d, (x + 4, y + 2), "t = %.1f s" % t, tam_etiqueta, (255, 214, 10))
        rotulo(d, (x + wp - 4 - 8 * tam_etiqueta // 2, y + 2), "ref | v2", tam_etiqueta - 4, (150, 150, 160))
        lienzo.paste(ref, (x, y + banda))
        lienzo.paste(v2, (x + ref.width + 3, y + banda))
    lienzo.save(destino, quality=88)
    print(destino, lienzo.size)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video", nargs="?", default=str(M / "reel_v2.mp4"))
    ap.add_argument("--sufijo", default="")
    a = ap.parse_args()
    pares = []
    for k in range(40):
        t = 0.5 + k
        v = fotograma(a.video, t).resize((169, 300), Image.LANCZOS)
        pares.append((t, celda_ref(t), v))
    hoja(pares, 300, 8, M / ("comparacion_v2%s.jpg" % a.sufijo), 20)
    pares = []
    for t in (1.0, 5.5, 10.5, 11.5, 23.5, 27.5, 34.5, 38.5):
        v = fotograma(a.video, t).resize((337, 600), Image.LANCZOS)
        pares.append((t, detalle_ref(t), v))
    hoja(pares, 600, 4, M / ("comparacion_detalle_v2%s.jpg" % a.sufijo), 24)


if __name__ == "__main__":
    sys.exit(main())
