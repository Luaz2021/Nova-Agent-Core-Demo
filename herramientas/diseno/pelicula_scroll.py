"""Graba la web bajando como una persona y saca hojas de fotogramas para revisar efectos (solapes, tirones, textos tapados).
Uso: python pelicula_scroll.py <url> <salida_dir> [--ancho 1440 --alto 900 --paso 90 --cada 6 --rapido]
--rapido: ademas hace una pasada brusca (saltos grandes) para cazar animaciones que se pisan.
29/11 (Claude, el usuario: "dale scroll a tu propia web para que veas tus errores con fotogramas")."""
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

a = sys.argv[1:]
url, sal = a[0], Path(a[1]); sal.mkdir(parents=True, exist_ok=True)
op = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d  # noqa: E731
ancho, alto, paso, cada = op("--ancho", 1440), op("--alto", 900), op("--paso", 90), op("--cada", 6)
fotos = []
with sync_playwright() as pw:
    nav = pw.chromium.launch(args=["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"])
    pag = nav.new_page(viewport={"width": ancho, "height": alto})
    errores = []
    pag.on("console", lambda m: errores.append(m.text[:160]) if m.type == "error" else None)
    pag.on("pageerror", lambda e: errores.append(str(e)[:160]))
    pag.goto(url, wait_until="networkidle", timeout=90000)
    pag.wait_for_timeout(3500)
    total = pag.evaluate("document.documentElement.scrollHeight")
    y, i = 0, 0
    while y < total - alto + paso:
        pag.mouse.wheel(0, paso)
        pag.wait_for_timeout(70)
        y += paso; i += 1
        if i % cada == 0:
            pag.wait_for_timeout(250)
            f = sal / f"f{len(fotos):03d}.jpg"
            pag.screenshot(path=str(f), type="jpeg", quality=70)
            fotos.append((f, pag.evaluate("Math.round(scrollY)")))
        total = pag.evaluate("document.documentElement.scrollHeight")
    if "--rapido" in a:
        pag.evaluate("window.scrollTo(0,0)"); pag.wait_for_timeout(800)
        for k in range(6):
            pag.mouse.wheel(0, alto * 2.3); pag.wait_for_timeout(180)
            f = sal / f"r{k:02d}.jpg"; pag.screenshot(path=str(f), type="jpeg", quality=70); fotos.append((f, -1))
    nav.close()
# hojas de 12 fotogramas (4x3)
W, H = 480, int(480 * alto / ancho)
for h in range(0, len(fotos), 12):
    hoja = Image.new("RGB", (W * 4, H * 3), "black")
    for k, (f, yy) in enumerate(fotos[h:h + 12]):
        im = Image.open(f).resize((W, H)); hoja.paste(im, ((k % 4) * W, (k // 4) * H))
        ImageDraw.Draw(hoja).text(((k % 4) * W + 6, (k // 4) * H + 4), f"{f.stem} y={yy}", fill="yellow")
    hoja.save(sal / f"hoja_{h // 12:02d}.jpg", quality=82)
print(f"{len(fotos)} fotogramas, {(len(fotos) + 11) // 12} hojas en {sal}")
print("ERRORES:", errores[:8] if errores else "ninguno")
