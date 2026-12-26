"""Capturas de QA de una interfaz web (HTML o app Flet en modo web) a varios anchos y roles.

Parte de GUIA_UX_UI_QA.md (sección 0 y 9). 03/12/2026, Claude PC.

Uso:
  python revisar_interfaz.py --url http://127.0.0.1:8550 --rutas / /perfil --salida capturas_qa
  python revisar_interfaz.py ... --anchos 390 768 1024 1440 --espera 6
  python revisar_interfaz.py ... --estado sesion.json            (capturas como usuario registrado)
  python revisar_interfaz.py --url ... --login-url http://127.0.0.1:8550/acceso --guardar-estado sesion.json
      (abre una ventana visible: haz el login a mano y pulsa Enter en la consola para guardar la sesión)

Qué hace en cada ruta y ancho:
  - Captura PNG (pantalla visible y, en HTML, página entera).
  - Errores de consola y de página del navegador.
  - En HTML: scroll lateral de la página y elementos que se salen del ancho (Flet pinta en canvas: ahí no aplica).
Escribe <salida>/informe_qa.md con la tabla de resultados.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from estudio_piezas import pantalla_rota

ALTO = {360: 780, 390: 844, 768: 1024, 1024: 768, 1280: 800, 1440: 900, 1920: 1080}

JS_DESBORDES = """() => {
  const w = document.documentElement.clientWidth;
  const doc = document.documentElement.scrollWidth;
  const fuera = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    if (r.right > w + 1 || r.left < -1) {
      let p = el.parentElement, ok = false;
      while (p) { const s = getComputedStyle(p); if (/(auto|scroll|hidden)/.test(s.overflowX)) { ok = true; break; } p = p.parentElement; }
      if (!ok) fuera.push((el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
                          (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/)[0] : '')));
    }
    if (fuera.length >= 8) break;
  }
  return {scroll_lateral: doc > w + 1, ancho: w, ancho_doc: doc, fuera: fuera,
          es_flet: !!document.querySelector('flt-glass-pane, flutter-view, flt-scene-host')};
}"""


def nombre_ruta(ruta: str) -> str:
    limpio = re.sub(r"[^A-Za-z0-9]+", "_", ruta.strip("/#")) or "inicio"
    return limpio[:40]


def guardar_estado(url_login: str, destino: Path) -> None:
    with sync_playwright() as p:
        nav = p.chromium.launch(headless=False)
        ctx = nav.new_context(viewport={"width": 1280, "height": 800})
        ctx.new_page().goto(url_login)
        input("Haz el login en la ventana y pulsa Enter aquí para guardar la sesión... ")
        ctx.storage_state(path=str(destino))
        nav.close()
    print(f"Sesión guardada en {destino} (no la subas a git: contiene la sesión).")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True, help="raíz de la app, p. ej. http://127.0.0.1:8550")
    ap.add_argument("--rutas", nargs="*", default=["/"])
    ap.add_argument("--anchos", nargs="*", type=int, default=[390, 1440])
    ap.add_argument("--salida", default="capturas_qa")
    ap.add_argument("--espera", type=float, default=6.0, help="segundos tras cargar (Flet tarda en pintar)")
    ap.add_argument("--estado", help="storage_state de Playwright para el rol registrado")
    ap.add_argument("--rol", help="nombre del rol en los archivos (por defecto: invitado o registrado)")
    ap.add_argument("--login-url", help="con --guardar-estado: página de acceso")
    ap.add_argument("--guardar-estado", help="guarda la sesión tras un login manual y sale")
    a = ap.parse_args()

    if a.guardar_estado:
        guardar_estado(a.login_url or a.url, Path(a.guardar_estado))
        return 0

    rol = a.rol or ("registrado" if a.estado else "invitado")
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    filas, avisos_totales = [], 0
    base = a.url.rstrip("/")

    with sync_playwright() as p:
        nav = p.chromium.launch()
        for ancho in a.anchos:
            alto = ALTO.get(ancho, 900)
            opciones = {"viewport": {"width": ancho, "height": alto}}
            if ancho < 768:
                opciones.update(is_mobile=True, has_touch=True, device_scale_factor=2)
            if a.estado:
                opciones["storage_state"] = a.estado
            ctx = nav.new_context(**opciones)
            for ruta in a.rutas:
                pagina = ctx.new_page()
                consola: list[str] = []
                pagina.on("console", lambda m, c=consola: c.append(f"{m.type}: {m.text[:160]}")
                          if m.type in ("error", "warning") else None)
                pagina.on("pageerror", lambda e, c=consola: c.append(f"pageerror: {str(e)[:160]}"))
                avisos: list[str] = []
                try:
                    pagina.goto(base + ("" if ruta.startswith("/") else "/") + ruta,
                                wait_until="networkidle", timeout=90000)
                except Exception as e:  # noqa: BLE001
                    avisos.append(f"no carga: {str(e)[:120]}")
                pagina.wait_for_timeout(int(a.espera * 1000))
                archivo = salida / f"{nombre_ruta(ruta)}_{ancho}_{rol}.png"
                pagina.screenshot(path=str(archivo))
                with Image.open(archivo) as im:
                    if pantalla_rota(im):
                        avisos.append("LA APP SE HA ROTO: es la pantalla de error de Flet (ábrela: dice qué falla)")
                try:
                    d = pagina.evaluate(JS_DESBORDES)
                except Exception:  # noqa: BLE001
                    d = {"es_flet": True}
                if not d.get("es_flet"):
                    pagina.screenshot(path=str(archivo.with_name(archivo.stem + "_entera.png")), full_page=True)
                    if d.get("scroll_lateral"):
                        avisos.append(f"scroll lateral de la página ({d['ancho_doc']} > {d['ancho']} px)")
                    if d.get("fuera"):
                        avisos.append("se salen del ancho: " + ", ".join(d["fuera"]))
                errores = [c for c in consola if c.startswith(("error", "pageerror"))]
                if errores:
                    avisos.append(f"{len(errores)} error(es) de consola: {errores[0]}")
                avisos_totales += len(avisos)
                filas.append((ruta, ancho, rol, archivo.name, "Flet (canvas)" if d.get("es_flet") else "HTML",
                               "; ".join(avisos) or "sin avisos automáticos"))
                pagina.close()
            ctx.close()
        nav.close()

    informe = salida / "informe_qa.md"
    nuevo = not informe.exists()
    with informe.open("a", encoding="utf-8") as f:
        if nuevo:
            f.write("# Informe de QA de interfaz\n\nGenerado por revisar_interfaz.py. Los avisos automáticos NO "
                    "sustituyen mirar cada captura con la lista 0-E de GUIA_UX_UI_QA.md.\n")
        f.write(f"\n## {datetime.now():%d/%m/%Y %H:%M} · {base} · rol {rol}\n\n"
                "| Ruta | Ancho | Rol | Captura | Tipo | Avisos |\n|---|---|---|---|---|---|\n")
        for fila in filas:
            f.write("| " + " | ".join(str(x) for x in fila) + " |\n")
    print(f"{len(filas)} capturas en {salida} · {avisos_totales} aviso(s) · informe: {informe}")
    for fila in filas:
        if fila[5] != "sin avisos automáticos":
            print(f"  AVISO {fila[0]} @ {fila[1]}: {fila[5]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
