#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""flujo_web.py - flujo corto por rol en una web real (QA nivel 2), con Playwright (Chromium headless).

Se lanza desde nivel2.py con el Python de Nova (el que tiene playwright):

    python flujo_web.py --flujo flujo.json --base http://127.0.0.1:8000 --salida salida.json [--capturas <carpeta>]
                        [--viewport movil|escritorio] [--captura-por-paso]

flujo.json: {"nombre", "rol", "url": "/login" | "http://...", "pasos": [...]}. Pasos (un solo verbo por paso):
  {"ir": "/ruta"}                       navega (relativa a la base o absoluta)
  {"rellenar": "Correo", "valor": "x"}  campo por label, placeholder, nombre/id o selector CSS; `valor_env` = NOMBRE de
                                        variable de entorno (el valor nunca se escribe en la salida)
  {"clic": "Entrar"}                    boton, enlace o texto visible; o selector CSS
  {"espera_texto": "Reservas"}          el texto aparece visible (5 s)
  {"espera_url": "/panel"}              la URL contiene ese trozo (5 s)
Al final (si hay carpeta de capturas) saca PNG a 390, 768 y 1440 px de ancho.
Opciones del nivel 3 (n3/flujos_web.py; sin ellas todo funciona como antes):
  --viewport movil|escritorio   movil = 390x844 (is_mobile, has_touch, escala 2); escritorio = 1440x900
  --captura-por-paso            (con --capturas) una PNG por paso, `<flujo>__<viewport>__pNN.png` (viewport = "base" si no se
                                da --viewport), tambien del paso que falla; en ese modo no se sacan las capturas finales a 3 anchos

Error: paso que no encuentra su control/texto, error de consola o de pagina, respuesta 4xx/5xx del mismo origen.
Aviso: recursos de otros origenes que fallan por red (no es culpa del proyecto).
Salida JSON: {"ok", "pasos": [{"n","paso","ok","detalle"}], "errores": [...], "avisos": [...], "capturas": [...]}.
Codigos: 0 sin errores, 1 con errores, 2 no se pudo ejecutar (sin playwright / sin navegador / config).
"""
import argparse
import json
import os
import re
import sys
from urllib.parse import urljoin, urlparse

ANCHOS = (390, 768, 1440)
ESPERA_MS = 5000


def _salida(args, datos):
    os.makedirs(os.path.dirname(os.path.abspath(args.salida)), exist_ok=True)
    with open(args.salida, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)


def _origen(u):
    p = urlparse(u)
    return (p.scheme, p.netloc)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--flujo", required=True)
    ap.add_argument("--base", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--capturas", default="")
    ap.add_argument("--viewport", choices=("movil", "escritorio"), default="")
    ap.add_argument("--captura-por-paso", dest="captura_por_paso", action="store_true")
    args = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        with open(args.flujo, "r", encoding="utf-8-sig") as f:
            flujo = json.load(f)
    except (OSError, ValueError) as e:
        _salida(args, {"ok": False, "no_ejecutado": "flujo ilegible: %s" % e, "pasos": [], "errores": [], "avisos": [], "capturas": []})
        return 2
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except Exception as e:
        _salida(args, {"ok": False, "no_ejecutado": "playwright no es importable con este Python: %s" % e,
                       "pasos": [], "errores": [], "avisos": [], "capturas": []})
        return 2

    base = args.base.rstrip("/") + "/"
    origen_base = _origen(base)
    pasos, errores, avisos, capturas = [], [], [], []

    def abs_url(u):
        return u if re.match(r"^[a-z]+://", u or "") else urljoin(base, (u or "").lstrip("/") if not (u or "").startswith("//") else u)

    try:
        pw_ctx = sync_playwright().start()
    except Exception as e:
        _salida(args, {"ok": False, "no_ejecutado": "no arranca playwright: %s" % e, "pasos": [], "errores": [], "avisos": [], "capturas": []})
        return 2
    try:
        try:
            nav = pw_ctx.chromium.launch(headless=True)
        except Exception as e:
            _salida(args, {"ok": False, "no_ejecutado": "no se pudo lanzar Chromium: %s" % str(e)[:200],
                           "pasos": [], "errores": [], "avisos": [], "capturas": []})
            return 2
        if args.viewport == "movil":
            ctx = nav.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
        else:
            ctx = nav.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()

        def on_console(m):
            if m.type == "error":
                txt = (m.text or "")[:200]
                # "Failed to load resource" lo cubre on_response / on_failed (con la URL); aqui solo errores de JS
                if "Failed to load resource" not in txt:
                    errores.append("error de consola: %s" % txt)

        def on_pageerror(e):
            errores.append("excepcion en la pagina: %s" % str(e)[:200])

        def on_response(r):
            try:
                if r.status >= 400 and _origen(r.url) == origen_base and not r.url.endswith("/favicon.ico"):
                    errores.append("respuesta %d de %s" % (r.status, r.url[:150]))
                elif r.status >= 400 and _origen(r.url) != origen_base:
                    avisos.append("recurso externo con %d: %s" % (r.status, r.url[:120]))
            except Exception:
                pass

        def on_failed(r):
            try:
                if _origen(r.url) == origen_base:
                    errores.append("peticion fallida a %s (%s)" % (r.url[:150], (r.failure or "")[:60]))
                else:
                    avisos.append("recurso externo que falla por red (no cuenta como error): %s" % r.url[:120])
            except Exception:
                pass

        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("response", on_response)
        page.on("requestfailed", on_failed)
        page.set_default_timeout(ESPERA_MS)
        page.set_default_navigation_timeout(20000)

        def campo(clave):
            for loc in (page.get_by_label(clave, exact=False), page.get_by_placeholder(clave, exact=False),
                        page.locator('[name="%s"], [id="%s"]' % (clave.replace('"', ""), clave.replace('"', "")))):
                try:
                    if loc.count() > 0:
                        return loc.first
                except Exception:
                    continue
            try:
                loc = page.locator(clave)
                if loc.count() > 0:
                    return loc.first
            except Exception:
                pass
            return None

        def pulsable(clave):
            for loc in (page.get_by_role("button", name=clave, exact=False), page.get_by_role("link", name=clave, exact=False),
                        page.get_by_text(clave, exact=False)):
                try:
                    if loc.count() > 0:
                        return loc.first
                except Exception:
                    continue
            try:
                loc = page.locator(clave)
                if loc.count() > 0:
                    return loc.first
            except Exception:
                pass
            return None

        def paso(n, p):
            clave = next((k for k in ("ir", "rellenar", "clic", "espera_texto", "espera_url") if k in p), None)
            if clave is None:
                return "paso sin accion conocida", "paso desconocido"
            desc = "%s «%s»" % (clave, p[clave])
            if clave == "ir":
                page.goto(abs_url(str(p["ir"])), wait_until="load")
            elif clave == "rellenar":
                if "valor_env" in p:
                    nombre = str(p["valor_env"])
                    if nombre not in os.environ:
                        return "la variable de entorno %s no esta definida" % nombre, desc
                    valor = os.environ[nombre]
                    desc += " (valor de la variable %s)" % nombre
                else:
                    valor = str(p.get("valor", ""))
                c = campo(str(p["rellenar"]))
                if c is None:
                    return "no encuentro el campo «%s» (label, placeholder, name/id o selector)" % p["rellenar"], desc
                c.fill(valor)
            elif clave == "clic":
                c = pulsable(str(p["clic"]))
                if c is None:
                    return "no encuentro un boton, enlace o texto «%s»" % p["clic"], desc
                c.click()
                try:
                    page.wait_for_load_state("load", timeout=ESPERA_MS)
                except PWTimeout:
                    pass
            elif clave == "espera_texto":
                try:
                    page.get_by_text(str(p["espera_texto"]), exact=False).first.wait_for(state="visible", timeout=ESPERA_MS)
                except PWTimeout:
                    return "el texto «%s» no aparece en %d s" % (p["espera_texto"], ESPERA_MS // 1000), desc
            elif clave == "espera_url":
                try:
                    page.wait_for_url("**%s**" % str(p["espera_url"]).replace("*", ""), timeout=ESPERA_MS)
                except PWTimeout:
                    return "la URL no contiene «%s» (esta en %s)" % (p["espera_url"], page.url[:120]), desc
            return "", desc

        lista = list(flujo.get("pasos") or [])
        inicial = flujo.get("url")
        if inicial and not (lista and "ir" in lista[0]):
            lista.insert(0, {"ir": inicial})
        fallo = False
        por_paso = bool(args.captura_por_paso and args.capturas)
        nombre_f = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(flujo.get("nombre", "flujo")))
        if por_paso:
            os.makedirs(args.capturas, exist_ok=True)

        def captura_paso(i):
            ruta = os.path.join(args.capturas, "%s__%s__p%02d.png" % (nombre_f, args.viewport or "base", i))
            try:
                page.screenshot(path=ruta, full_page=True)
                capturas.append(ruta)
            except Exception as e:
                avisos.append("captura del paso %d no hecha: %s" % (i, str(e)[:100]))

        for i, p in enumerate(lista, 1):
            if fallo:
                pasos.append({"n": i, "paso": "(omitido tras el fallo)", "ok": None, "detalle": ""})
                continue
            antes = len(errores)
            desc = "%s «%s»" % next(iter(p.items())) if isinstance(p, dict) and p else "paso"
            try:
                detalle, desc = paso(i, p if isinstance(p, dict) else {})
            except Exception as e:
                detalle = "%s: %s" % (type(e).__name__, (str(e).splitlines() or [""])[0][:200])
            nuevos = errores[antes:]
            if nuevos:
                detalle = (detalle + " | " if detalle else "") + "; ".join(nuevos[:3])
            pasos.append({"n": i, "paso": desc, "ok": not detalle, "detalle": detalle})
            if por_paso:
                captura_paso(i)
            if detalle:
                fallo = True
        if args.capturas and not por_paso:
            os.makedirs(args.capturas, exist_ok=True)
            nombre = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(flujo.get("nombre", "flujo")))
            for w in ANCHOS:
                try:
                    page.set_viewport_size({"width": w, "height": 900})
                    ruta = os.path.join(args.capturas, "%s_%d.png" % (nombre, w))
                    page.screenshot(path=ruta, full_page=True)
                    capturas.append(ruta)
                except Exception as e:
                    avisos.append("captura a %d px no hecha: %s" % (w, str(e)[:100]))
        errores_unicos = list(dict.fromkeys(errores))
        ok = not errores_unicos and all(p["ok"] is not False for p in pasos)
        _salida(args, {"ok": ok, "flujo": flujo.get("nombre", "flujo"), "rol": flujo.get("rol", ""), "pasos": pasos,
                       "errores": errores_unicos, "avisos": list(dict.fromkeys(avisos)), "capturas": capturas})
        print("[flujo_web] %s: %s" % (flujo.get("nombre", "flujo"), "OK" if ok else "FALLA"))
        return 0 if ok else 1
    finally:
        try:
            pw_ctx.stop()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
