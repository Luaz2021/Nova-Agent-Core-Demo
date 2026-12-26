# -*- coding: utf-8 -*-
"""Captura las referencias de indice.json con Playwright (Chromium) y actualiza captura / estado_captura.

Externas: 1440x900, espera 4 s tras cargar, solo rechaza cookies (nunca acepta), JPG q78, y <id>_2.jpg tras bajar un 40 %.
Internas (ruta_local): sirve la carpeta con python -m http.server en 127.0.0.1, captura 1440x900 y 390x844 (<id>_movil.jpg).
Uso:
  python capturar_referencias.py                 # todas
  python capturar_referencias.py --solo hozon,delta_cafes
  python capturar_referencias.py --workers 4
"""
import argparse
import io
import json
import pathlib
import re
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright

RAIZ = pathlib.Path(__file__).resolve().parent.parent
INDICE = RAIZ / "indice.json"
CAPS = RAIZ / "capturas"
LOCK = threading.Lock()
ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
        "--autoplay-policy=no-user-gesture-required"]
RECHAZAR = re.compile(r"^\s*(reject( all)?|decline|deny|refuse|rechazar( todo| todas)?|solo necesarias|only necessary|"
                      r"necessary only|essential only|no,? thanks|continue without accepting|rifiuta( tutti)?|rejeitar( todos)?|"
                      r"reject (&|and) enter|reject cookies|refuser( tout)?)\s*$", re.I)
BLOQUEO = re.compile(r"just a moment|access denied|attention required|verify you are human|captcha|"
                     r"request blocked|are you a robot|enable javascript and cookies", re.I)


def a_jpg(png, destino, calidad=78):
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im.save(destino, "JPEG", quality=calidad, optimize=True)
    return ImageStat.Stat(im.convert("L")).stddev[0]


def rechazar_banners(page):
    """Solo pulsa elementos cuyo texto es un rechazo exacto; nunca 'aceptar'."""
    for fr in page.frames:
        try:
            cand = fr.get_by_text(RECHAZAR)
            for k in range(min(cand.count(), 4)):
                el = cand.nth(k)
                try:
                    if el.is_visible(timeout=300):
                        t = (el.inner_text(timeout=300) or "").strip()
                        el.click(timeout=1500)
                        page.wait_for_timeout(800)
                        return t
                except Exception:
                    continue
        except Exception:
            pass
    return None


def bajar_40(page):
    try:
        alto = page.evaluate("document.documentElement.scrollHeight")
        vh = page.viewport_size["height"]
        if alto < vh * 1.3:
            return False
        objetivo = alto * 0.4
        page.mouse.move(700, 450)
        hecho = 0
        for _ in range(40):
            if hecho >= objetivo:
                break
            page.mouse.wheel(0, 600)
            hecho += 600
            page.wait_for_timeout(120)
        page.wait_for_timeout(1800)
        return True
    except Exception:
        return False


def capturar_url(pw, e, segunda=True):
    id_, url = e["id"], e["url"]
    br = pw.chromium.launch(headless=True, args=ARGS)
    ctx = br.new_context(viewport={"width": 1440, "height": 900}, ignore_https_errors=True)
    page = ctx.new_page()
    r = dict(captura=None, estado="ok", captura_2=None)
    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=30000)
        st = resp.status if resp else None
        page.wait_for_timeout(4000)
        texto = ""
        try:
            texto = page.evaluate("document.body ? document.body.innerText.slice(0,1500) : ''")
        except Exception:
            pass
        if st and st in (401, 403, 429, 503) or BLOQUEO.search(texto or "") and len(texto or "") < 600:
            r["estado"] = "bloqueada: HTTP %s / %s" % (st, (texto or "").strip()[:60].replace("\n", " "))
            return r
        if st and st >= 400:
            r["estado"] = "no_carga: HTTP %s" % st
            return r
        rechazar_banners(page)
        page.wait_for_timeout(1000)
        png = page.screenshot(type="png")
        dev = a_jpg(png, CAPS / (id_ + ".jpg"))
        if dev < 22:  # pantalla de carga o intro: damos 8 s mas y repetimos
            page.wait_for_timeout(8000)
            rechazar_banners(page)
            png = page.screenshot(type="png")
            dev = a_jpg(png, CAPS / (id_ + ".jpg"))
        if dev < 3:
            (CAPS / (id_ + ".jpg")).unlink(missing_ok=True)
            r["estado"] = "no_carga: pantalla en blanco tras 4 s"
            return r
        try:
            vis = page.evaluate("document.body ? document.body.innerText.slice(0,3000) : ''")
        except Exception:
            vis = ""
        if re.search(r"browser is not supported|unsupported browser|navegador no (es )?compatible", vis, re.I):
            (CAPS / (id_ + ".jpg")).unlink(missing_ok=True)
            r["estado"] = "no_carga: el sitio dice 'navegador no soportado' (Chromium headless sin GPU)"
            return r
        r["captura"] = "capturas/%s.jpg" % id_
        if segunda and bajar_40(page):
            a_jpg(page.screenshot(type="png"), CAPS / (id_ + "_2.jpg"))
            r["captura_2"] = "capturas/%s_2.jpg" % id_
    except Exception as ex:
        msg = str(ex).splitlines()[0][:100]
        r["estado"] = ("no_carga: timeout 30 s" if "Timeout" in msg else "no_carga: " + msg)
    finally:
        br.close()
    return r


def puerto_libre():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def capturar_interna(pw, e):
    id_ = e["id"]
    ruta = pathlib.Path(e["ruta_local"])
    puerto = puerto_libre()
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(puerto), "--bind", "127.0.0.1"], cwd=str(ruta),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    r = dict(captura=None, estado="ok", captura_2=None, captura_movil=None)
    br = pw.chromium.launch(headless=True, args=ARGS)
    try:
        for nombre, vw, vh, movil in (("", 1440, 900, False), ("_movil", 390, 844, True)):
            ctx = br.new_context(viewport={"width": vw, "height": vh}, is_mobile=movil, has_touch=movil,
                                 device_scale_factor=1)
            page = ctx.new_page()
            try:
                page.goto("http://127.0.0.1:%d/index.html" % puerto, wait_until="load", timeout=30000)
                page.wait_for_timeout(4000)
                dev = a_jpg(page.screenshot(type="png"), CAPS / (id_ + nombre + ".jpg"))
                if dev < 3:
                    r["estado"] = "no_carga: pantalla en blanco"
                    continue
                if not movil:
                    r["captura"] = "capturas/%s.jpg" % id_
                    if bajar_40(page):
                        a_jpg(page.screenshot(type="png"), CAPS / (id_ + "_2.jpg"))
                        r["captura_2"] = "capturas/%s_2.jpg" % id_
                else:
                    r["captura_movil"] = "capturas/%s_movil.jpg" % id_
            except Exception as ex:
                r["estado"] = "no_carga: " + str(ex).splitlines()[0][:100]
            finally:
                ctx.close()
    finally:
        br.close()
        srv.terminate()
    return r


def trabajo(e):
    with sync_playwright() as pw:
        if e.get("ruta_local"):
            res = capturar_interna(pw, e)
        elif e.get("url"):
            res = capturar_url(pw, e)
        else:
            res = dict(captura=None, estado="no_carga: sin URL (la fuente no la da)", captura_2=None)
    with LOCK:
        datos = json.loads(INDICE.read_text(encoding="utf-8"))
        for d in datos:
            if d["id"] == e["id"]:
                d["captura"] = res["captura"]
                d["estado_captura"] = res["estado"]
                for k in ("captura_2", "captura_movil"):
                    if res.get(k):
                        d[k] = res[k]
                    else:
                        d.pop(k, None)
                if res["estado"].startswith("ok"):
                    if "captura+codigo" not in d.get("fuente_datos", "") and d["origen"] != "interna_claude":
                        pass
        INDICE.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    print(e["id"], "->", res["estado"], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", default="")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args()
    CAPS.mkdir(exist_ok=True)
    datos = json.loads(INDICE.read_text(encoding="utf-8"))
    solo = [s for s in a.solo.split(",") if s]
    cola = [e for e in datos if not solo or e["id"] in solo]
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        list(ex.map(trabajo, cola))


if __name__ == "__main__":
    main()
