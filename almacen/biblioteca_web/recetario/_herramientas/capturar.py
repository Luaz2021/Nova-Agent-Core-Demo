"""Captura una demo del recetario con Playwright y comprueba la consola.

Uso:
    python capturar.py <id_demo> [<id_demo> ...]   (desde cualquier carpeta)

Sirve la carpeta recetario/ en 127.0.0.1 y, por cada demo:
  - escritorio 1440x900 y móvil 390x844 (táctil): tramos de scroll -> capturas/pc_NN.png y movil_NN.png
  - prefers-reduced-motion: reduce -> capturas/rm_pc.png y rm_movil.png
  - ?nowebgl=1 (fallback sin WebGL) -> capturas/nowebgl_pc.png
Escribe capturas/informe.json con errores de consola, errores de página y peticiones fallidas.
Sale con código 1 si alguna demo tiene errores.
"""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

RAIZ = Path(__file__).resolve().parent.parent  # recetario/
TRAMOS = 6


def puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def recorrer(page, salida, prefijo, errores):
    page.wait_for_timeout(1800)
    alto = page.evaluate("document.documentElement.scrollHeight - innerHeight")
    for i in range(TRAMOS):
        y = int(alto * i / (TRAMOS - 1)) if alto > 0 else 0
        # rueda real para que Lenis/ScrollTrigger reaccionen; luego se fija la posición
        page.mouse.wheel(0, y - page.evaluate("scrollY"))
        page.wait_for_timeout(900)
        page.evaluate(f"window.scrollTo(0,{y})")
        page.wait_for_timeout(1100)
        page.screenshot(path=str(salida / f"{prefijo}_{i:02d}.png"))
    sx = page.evaluate("document.documentElement.scrollWidth > innerWidth + 2")
    if sx:
        errores.append(f"{prefijo}: scroll horizontal (scrollWidth > ancho)")


def capturar(id_demo, base, pw):
    carpeta = RAIZ / id_demo
    salida = carpeta / "capturas"
    salida.mkdir(exist_ok=True)
    informe = {"demo": id_demo, "consola": [], "pagina": [], "red": [], "avisos": []}
    navegador = pw.chromium.launch(args=["--use-gl=angle", "--enable-webgl", "--ignore-gpu-blocklist"])

    def abrir(ctx_kwargs, query=""):
        ctx = navegador.new_context(**ctx_kwargs)
        page = ctx.new_page()
        page.on("console", lambda m: m.type == "error" and informe["consola"].append(m.text))
        page.on("pageerror", lambda e: informe["pagina"].append(str(e)))
        page.on("requestfailed", lambda r: informe["red"].append(f"{r.url} {r.failure}"))
        page.goto(f"{base}/{id_demo}/demo.html{query}", wait_until="networkidle")
        return ctx, page

    pc = {"viewport": {"width": 1440, "height": 900}}
    movil = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True,
             "device_scale_factor": 2}

    ctx, page = abrir(pc)
    recorrer(page, salida, "pc", informe["avisos"])
    ctx.close()
    ctx, page = abrir(movil)
    recorrer(page, salida, "movil", informe["avisos"])
    ctx.close()
    for nombre, kw in (("rm_pc", pc), ("rm_movil", movil)):
        ctx, page = abrir({**kw, "reduced_motion": "reduce"})
        page.wait_for_timeout(1500)
        page.screenshot(path=str(salida / f"{nombre}.png"))
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight/2)")
        page.wait_for_timeout(800)
        page.screenshot(path=str(salida / f"{nombre}_mitad.png"))
        ctx.close()
    ctx, page = abrir(pc, "?nowebgl=1")
    page.wait_for_timeout(1500)
    page.screenshot(path=str(salida / "nowebgl_pc.png"))
    ctx.close()
    navegador.close()

    peso = sum(f.stat().st_size for f in carpeta.rglob("*") if f.is_file() and "capturas" not in f.parts)
    informe["peso_kb_sin_capturas"] = round(peso / 1024)
    (salida / "informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    malos = informe["consola"] + informe["pagina"] + informe["red"]
    print(f"{id_demo}: {len(malos)} errores, avisos={informe['avisos']}, peso={informe['peso_kb_sin_capturas']} KB")
    for m in malos[:10]:
        print("   ", m[:200])
    return not malos


def main():
    ids = sys.argv[1:]
    if not ids:
        print(__doc__)
        sys.exit(2)
    p = puerto_libre()
    servidor = subprocess.Popen([sys.executable, "-m", "http.server", str(p), "--bind", "127.0.0.1"],
                                cwd=str(RAIZ), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    ok = True
    try:
        with sync_playwright() as pw:
            for i in ids:
                ok = capturar(i, f"http://127.0.0.1:{p}", pw) and ok
    finally:
        servidor.terminate()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
