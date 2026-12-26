"""Captura las pantallas de demo.py en PNG con Playwright: móvil (390x844 @2x) y escritorio (1440x900, sufijo _1440).

    <python del venv> capturar.py                 # todas las capturas en capturas/
    <python del venv> capturar.py ficha chat      # solo algunas (inicio, buscar, ficha, publicar, precio, chat, perfil)

Lanza `demo.py --web PUERTO` en un puerto libre por cada captura, espera a que Flet pinte
(flt-glass-pane + red quieta + margen para fotos y fuentes) y mata el proceso.
Genera `capturas/<pantalla>[_invitado][_oscuro][_1440].png`. Requiere flet y playwright (+ chromium) en el entorno.
"""
from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

KIT = Path(__file__).resolve().parent
SALIDA = KIT / "capturas"
TODAS = [
    ("inicio", False), ("ficha", False), ("publicar", False), ("precio", False),
    ("chat", False), ("perfil", False), ("inicio", True), ("ficha", True), ("buscar", False),
]
INVITADO = ["inicio", "ficha"]  # además, sin sesión a 1440 (LEEME 6b)
ESPERA_PINTADO = 7  # s extra tras glass-pane y red quieta
INTENTOS = 4


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def esperar_servidor(puerto: int, limite: float = 40) -> None:
    fin = time.time() + limite
    while time.time() < fin:
        try:
            with socket.create_connection(("127.0.0.1", puerto), timeout=1):
                return
        except OSError:
            time.sleep(0.4)
    raise TimeoutError(f"el servidor no arrancó en el puerto {puerto}")


def capturar(pw, pantalla: str, oscuro: bool, escritorio: bool = False, invitado: bool = False) -> Path:
    puerto = puerto_libre()
    cmd = [sys.executable, str(KIT / "demo.py"), "--pantalla", pantalla, "--web", str(puerto)]
    if oscuro:
        cmd.append("--oscuro")
    if invitado:
        cmd.append("--invitado")
    proc = subprocess.Popen(cmd, cwd=str(KIT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    nombre = pantalla + ("_invitado" if invitado else "") + ("_oscuro" if oscuro else "") + ("_1440" if escritorio else "")
    destino = SALIDA / f"{nombre}.png"
    tam = {"width": 1440, "height": 900} if escritorio else {"width": 390, "height": 844}
    try:
        esperar_servidor(puerto)
        nav = pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        ctx = nav.new_context(viewport=tam, device_scale_factor=1 if escritorio else 2)
        pag = ctx.new_page()
        errores = []
        pag.on("pageerror", lambda e: errores.append(str(e)))
        pag.goto(f"http://127.0.0.1:{puerto}/", wait_until="networkidle", timeout=60000)
        pag.wait_for_selector("flt-glass-pane", state="attached", timeout=60000)
        try:
            pag.wait_for_load_state("networkidle", timeout=20000)
        except Exception:
            pass
        time.sleep(ESPERA_PINTADO)
        pag.screenshot(path=str(destino), timeout=90000)
        nav.close()
        if errores:
            print(f"  avisos de página ({pantalla}): {errores[:2]}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
    return destino


def main() -> None:
    SALIDA.mkdir(exist_ok=True)
    filtro = set(sys.argv[1:])
    with sync_playwright() as pw:
        lista = [(p, o, esc, False) for p, o in TODAS for esc in (False, True)]
        lista += [(p, False, True, True) for p in INVITADO]
        for pantalla, oscuro, escritorio, invitado in lista:
            if filtro and pantalla not in filtro:
                continue
            for intento in range(1, INTENTOS + 1):
                try:
                    ruta = capturar(pw, pantalla, oscuro, escritorio, invitado)
                    break
                except PlaywrightError as e:  # swiftshader falla a veces al fotografiar (poca memoria)
                    if intento == INTENTOS:
                        raise
                    print(f"  reintento {intento} ({pantalla}): {str(e).splitlines()[0]}", flush=True)
                    time.sleep(10)
            print("OK", ruta.relative_to(KIT), flush=True)


if __name__ == "__main__":
    main()
