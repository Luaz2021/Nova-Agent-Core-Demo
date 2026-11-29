"""Recorta el fondo de fotos de producto (rembg, en local) y deja PNG con transparencia, recortado al objeto + margen.
Uso: & $env:NOVA_PYTHON recortar.py <carpeta_assets> nombre1 nombre2 ...   (lee <nombre>.webp, escribe <nombre>.png)
     --todos  recorta todos los .webp de la carpeta que no tengan ya su .png
28/11 (Claude): para webs premium donde el producto FLOTA (sin caja). Primera vez descarga el modelo u2net (~170 MB)."""
import sys
from pathlib import Path

from PIL import Image
from rembg import new_session, remove

args = sys.argv[1:]
if not args:
    print(__doc__)
    sys.exit(2)
carpeta = Path(args[0])
nombres = [a for a in args[1:] if not a.startswith("--")]
if "--todos" in args:
    nombres = [p.stem for p in carpeta.glob("*.webp") if not (carpeta / f"{p.stem}.png").exists()]
sesion = new_session("isnet-general-use")  # bordes mas finos que u2net en comida y vidrio
for n in nombres:
    src, dst = carpeta / f"{n}.webp", carpeta / f"{n}.png"
    if not src.exists():
        print(f"[falta] {src.name}")
        continue
    im = remove(Image.open(src).convert("RGB"), session=sesion, post_process_mask=True)
    caja = im.getchannel("A").point(lambda a: 255 if a > 12 else 0).getbbox()
    if caja:
        m = 24
        im = im.crop((max(caja[0] - m, 0), max(caja[1] - m, 0), min(caja[2] + m, im.width), min(caja[3] + m, im.height)))
    im.save(dst, optimize=True)
    print(f"[ok] {dst.name} {im.size}", flush=True)
