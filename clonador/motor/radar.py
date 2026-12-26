import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
# -*- coding: utf-8 -*-
"""
RADAR DE REFERENCIAS (C8) · mide con CÓDIGO (sin IA) qué hay en una web antes de elegirla como referencia o de clonarla.

  python motor/radar.py <url> [<url2> ...] [--salida=<carpeta>]

  Por defecto escribe en clones_web/radar/<AAAAMMDD>/<web>/ ; con --salida=<proyecto>/diseno/referencias escribe ahí.
  (--directo: escribe en la carpeta de --salida SIN subcarpeta por web; lo usa clonar.py --radar.)

Por web (escritorio 1920x1080 y móvil 393x852): carga, espera, baja hasta el final y mide canvas, vídeo, iframes,
librerías, shadow DOM, fuentes, escenas de scroll, móvil con JS, bloqueos, paleta y orden de secciones.
Salida por web: radar.json (todo), radar.md (una página para Nova), captura_escritorio.jpg y captura_movil.jpg.
Con varias URLs, además resumen.md en la raíz de la salida.

NO aprueba un clon: sirve para elegir referencias y avisar de lo que no se clona bien (canvas, WebGL, vídeo, iframes).
La "nota esperada" es una ESTIMACIÓN por reglas (ver NOTA_REGLAS), no una medida.
"""
import hashlib
import json
import re
import time
from datetime import date
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.dont_write_bytecode = True

# Reutiliza lo que ya existe (no se duplica): JS de tecnología y de especiales de diseccionar, y la preparación
# de página, el móvil, las fuentes y los helpers de extraer.
from diseccionar import JS_ESPECIALES, JS_TECNOLOGIA  # noqa: E402
from extraer import (BLOQUEO, ESCRITORIO, JS_MEDIR, JS_SECCIONES, LOCALE, MAX_SECCIONES, MOVIL,  # noqa: E402
                     NAV_ARGS, PaginaVacia, _preparar, capturar, carruseles_primera, comprobar_pagina, es_de_sistema,
                     esta_en_google, fuente_google, nombre_web, opciones_movil)
from rutas_clon import WORKSPACE  # noqa: E402

TIMEOUT_WEB = 300          # segundos máximos por web (si se pasa, se omiten las fases que faltan y se anota)
ALTO_MAX_FOTO = 40000      # px máximos de la captura completa (la página se mide entera igualmente)
CALIDAD_JPG = 72

# ---------------------------------------------------------------- reglas de la "nota esperada"
# Parte de 98 (el techo conseguido hoy, 03/12) y resta por señal. Calibrado con la nota ACTUAL medida de 3 webs reales:
#   apple.com/es/mac 98 (Next+React, SF Pro de pago, 1 vídeo) · python.org 98 (carrusel FlexSlider congelado, Flux de pago,
#   jQuery) · webstudiomarketing.es 98 (WordPress, 1 vídeo de fondo).  => un vídeo de fondo, 1-2 fuentes de pago y un
#   carrusel con librería conocida (el motor lo congela en la diapositiva 1) NO restan. Lo demás son estimaciones.
NOTA_BASE = 98
NOTA_REGLAS = {
    "canvas WebGL grande o de fondo": -35,
    "canvas WebGL pequeño": -6,
    "canvas 2D grande o de fondo": -20,
    "canvas 2D pequeño": -3,
    "librería 3D (Three/Pixi/Babylon/Spline/Unity/Rive) con canvas": -10,
    "escena de scroll (cada una, máx. -12)": -4,
    "elemento sticky grande (cada uno, máx. -6)": -2,
    "iframe de app/pago grande": -25,
    "iframe de otro tipo grande (vídeo, mapa, formulario...)": -3,
    "iframe pequeño (cada uno, máx. -4)": -2,
    "vídeo de fondo: 0 hasta 2; cada uno de más (máx. -6)": -2,
    "vídeo en streaming (blob:/m3u8, no descargable)": -3,
    "fuente de pago: 0 hasta 2 familias; cada una de más (máx. -4)": -1,
    "carrusel con librería conocida": 0,
    "carrusel por scroll horizontal sin librería conocida": -2,
    "shadow DOM: de 5 a 14 / 15 o más": "-2 / -8",
    "móvil con JS (DOM distinto entre escritorio y móvil)": -3,
    "animación por scroll (ScrollTrigger, Lenis, Lottie)": -2,
    "página de más de 25.000 px": -2,
    "bloqueo / captcha": "nota fija 10",
}

# ---------------------------------------------------------------- JavaScript propio (lo que diseccionar no mide)
JS_FIRMA_CARGA = r"""
() => { const d = document; const cl = (e) => (e && typeof e.className === 'string' ? e.className : '').split(/\s+/).filter(Boolean).sort();
  return { htmlClases: cl(d.documentElement), bodyClases: cl(d.body), nodos: d.querySelectorAll('*').length,
           texto: ((d.body && d.body.innerText) || '').length }; }
"""

JS_RADAR = r"""
(CMP) => {
  const d = document, vw = innerWidth, vh = innerHeight;
  const cargadas = [...new Set([...d.fonts].filter(f => f.status === 'loaded').map(f => f.family.replace(/["']/g, '')))];
  const uso = {}; let n = 0;
  for (const e of d.querySelectorAll('body *')) { if (++n > 4000) break; let t = 0;
    for (const c of e.childNodes) if (c.nodeType === 3) t += c.textContent.trim().length;
    if (!t) continue; const f = getComputedStyle(e).fontFamily.split(',')[0].replace(/["']/g, '').trim(); uso[f] = (uso[f] || 0) + t; }
  const sticky = []; n = 0;
  for (const e of d.querySelectorAll('body *')) { if (++n > 6000) break;
    if (getComputedStyle(e).position !== 'sticky') continue; const r = e.getBoundingClientRect();
    if (r.width < vw * 0.5 || r.height < vh * 0.5) continue;
    sticky.push({ tag: e.tagName.toLowerCase(), clase: ((typeof e.className === 'string' ? e.className : '') + ' ' + (e.id || '')).trim().slice(0, 60),
                  alto: Math.round(r.height), ancho: Math.round(r.width) }); }
  let cookie = null;
  try { const e = d.querySelector(CMP); if (e) cookie = (e.id || (typeof e.className === 'string' ? e.className : '') || 'gestor de consentimiento').slice(0, 40); } catch (e) {}
  if (!cookie) { n = 0; for (const e of d.querySelectorAll('body *')) { if (++n > 5000) break;
      const s = getComputedStyle(e); if (s.position !== 'fixed' && s.position !== 'sticky') continue;
      const r = e.getBoundingClientRect(); if (r.height < 40 || r.width < 200) continue;
      if (/cookie|consent|rgpd|gdpr/i.test(((e.innerText || '').slice(0, 500)) + ' ' + e.id + ' ' + (typeof e.className === 'string' ? e.className : ''))) { cookie = 'aviso fijo con texto de cookies'; break; } } }
  return { fuentesCargadas: cargadas, fuentesUsadas: uso, sticky, cookies: cookie,
           alto: Math.max(d.documentElement.scrollHeight, d.body ? d.body.scrollHeight : 0), titulo: d.title, lang: d.documentElement.lang || '' };
}
"""

CMP_SELECTORES = (
    "#onetrust-consent-sdk,#onetrust-banner-sdk,#CybotCookiebotDialog,#usercentrics-root,#didomi-host,.qc-cmp2-container,"
    "[id^=sp_message_container],#truste-consent-track,#cmplz-cookiebanner-container,.cky-consent-container,#cookie-law-info-bar,"
    "#iubenda-cs-banner,#axeptio_overlay,#tarteaucitronRoot,.osano-cm-window,.cc-window,#cookie-notice,#cookie-banner,.cookie-banner"
)

# ---------------------------------------------------------------- utilidades
GENERICAS = {"sans-serif", "serif", "monospace", "system-ui", "ui-sans-serif", "ui-serif", "ui-monospace", "cursive", "fantasy",
             "inherit", "initial", "-apple-system", "blinkmacsystemfont", "emoji", "math", "helvetica", "helvetica neue", "arial",
             "roboto", "san francisco", "menlo", "monaco", "courier", "lucida grande", "apple color emoji", "segoe ui emoji",
             "segoe ui symbol", "noto color emoji"}
ICONOS = re.compile(r"icon|awesome|glyph|symbol|material|fontello|dashicons|eicons|swiper|slick|elementor|woocommerce|"
                    r"genericons|ionicons|themify|linearicons|\bfa\b|fa-", re.IGNORECASE)


def normalizar_fuente(nombre):
    """Quita comillas y el sufijo de next/font (__Inter_a1b2c3 -> Inter). Devuelve None si es una 'Fallback' sintética."""
    n = (nombre or "").strip().strip("\"'")
    m = re.match(r"^__(.+?)_[0-9a-f]{5,8}$", n)
    if m:
        n = m.group(1).replace("_", " ")
    if not n or re.search(r"fallback", n, re.IGNORECASE):
        return None
    # variantes de una misma familia (SourceSansProBold, Flux-Reg, Flux-Bold) -> una sola familia (Source Sans Pro, Flux)
    if " " not in n:
        n = re.sub(r"([a-z])([A-Z])", r"\1 \2", n)
    n = re.sub(r"[-_]", " ", n)
    n = re.sub(r"\s+(Regular|Reg|Bold|Italic|Light|Medium|Semi ?Bold|Black|Thin|Heavy|Book|Roman|Oblique|Demi|Extra ?Bold)\b.*$",
               "", n, flags=re.IGNORECASE)
    return n.strip() or None


def clasificar_fuentes(cargadas, usadas):
    """sistema / Google / de pago (sin sustituta exacta) / icono. Solo las CARGADAS (webfonts) pueden ser de pago o Google."""
    out, vistas = [], set()
    for crudo in cargadas:
        n = normalizar_fuente(crudo)
        if not n or n.lower() in vistas:
            continue
        vistas.add(n.lower())
        if ICONOS.search(n):
            tipo = "icono"
        elif n.lower() in GENERICAS or es_de_sistema(n):
            tipo = "sistema"
        elif esta_en_google(n):
            tipo = "Google"
        else:
            tipo = "de pago"
        out.append({"familia": n, "tipo": tipo, "peso_uso": 0, "sustituta": fuente_google(n) if tipo == "de pago" else None})
    por_nombre = {f["familia"].lower(): f for f in out}
    for crudo, chars in sorted(usadas.items(), key=lambda kv: -kv[1]):
        n = normalizar_fuente(crudo)
        if not n:
            continue
        if n.lower() in por_nombre:
            por_nombre[n.lower()]["peso_uso"] += chars
        elif n.lower() not in vistas:   # usada pero no cargada como webfont: pila de sistema
            vistas.add(n.lower())
            out.append({"familia": n, "tipo": "sistema", "peso_uso": chars, "sustituta": None})
    return sorted(out, key=lambda f: -f["peso_uso"])


def _hex_a_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def paleta(secciones):
    """5-8 colores dominantes: fondos (peso = % del área de página) y textos (peso = % de la 'masa' de texto: letras x px)."""
    fondos, textos = {}, {}
    for s in secciones:
        if s.get("fondo"):
            fondos[s["fondo"]] = fondos.get(s["fondo"], 0) + s["ancho"] * s["alto"]
        for t in s.get("textos", []):
            if t.get("color"):
                textos[t["color"]] = textos.get(t["color"], 0) + len(t["t"]) * t["px"]

    def top(d, rol, k):
        total = sum(d.values()) or 1
        fusion = []   # colores casi iguales (distancia < 14) se funden en el más pesado
        for h, v in sorted(d.items(), key=lambda kv: -kv[1]):
            for f in fusion:
                if sum(abs(a - b) for a, b in zip(_hex_a_rgb(h), _hex_a_rgb(f["hex"]))) < 14:
                    f["peso"] += v
                    break
            else:
                fusion.append({"hex": h, "peso": v})
        return [{"hex": f["hex"], "rol": rol, "peso": round(100 * f["peso"] / total, 1)} for f in fusion[:k]]

    return top(fondos, "fondo", 4) + top(textos, "texto", 4)


def tipo_seccion(s, i, n, vh, ya_heroe=False):
    """Tipo aproximado por reglas sencillas (no sustituye a mirar la captura)."""
    chars = sum(len(t["t"]) for t in s.get("textos", []))
    imgs = len(s.get("imagenes", []))
    if s["tag"] in ("header", "nav") or (s["y"] <= 5 and s["alto"] <= 220):
        return "cabecera"
    if s["tag"] == "footer" or (i == n - 1 and s["alto"] < vh and chars > 0 and imgs <= 2):
        return "pie"
    if s.get("carrusel"):
        return "carrusel"
    if s["alto"] < 120:
        return "banda"
    if not ya_heroe and s["y"] < vh * 1.2 and s["alto"] >= 300 and (imgs or chars):
        return "héroe"
    if s.get("columnas", 1) >= 3:
        return "rejilla"
    if chars >= 200 and imgs <= 1:
        return "texto"
    if chars < 80:
        return "medios"
    return "bloque mixto"


def vacia_firma():
    return {"htmlClases": [], "bodyClases": [], "nodos": 0, "texto": 0}


# ---------------------------------------------------------------- medición de un viewport
def bajar(page, limite):
    """Scroll hasta abajo en pasos para que carguen perezosos (releyendo el alto: crece al cargar)."""
    y = 0
    while y < min(page.evaluate("document.documentElement.scrollHeight"), ALTO_MAX_FOTO + 25000) and time.time() < limite:
        page.evaluate(f"window.scrollTo(0, {y})")
        page.wait_for_timeout(90)
        y += 700
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(700)


def guardar_jpg(page, destino, ancho, alto):
    from PIL import Image
    png = destino.with_suffix(".tmp.png")
    capturar(page, png, ancho, min(int(alto), ALTO_MAX_FOTO))
    Image.open(png).convert("RGB").save(destino, "JPEG", quality=CALIDAD_JPG, optimize=True)
    png.unlink(missing_ok=True)


def medir_viewport(pw, nav, url, movil, carpeta, limite):
    """Mide una web en un viewport. Nunca lanza: los fallos quedan en el campo 'error'/'avisos'."""
    v = {"viewport": "movil" if movil else "escritorio", "avisos": [], "error": None, "bloqueo": None}
    ancho, alto_vp = MOVIL if movil else ESCRITORIO
    ctx = nav.new_context(**opciones_movil(pw)) if movil else nav.new_context(viewport={"width": ancho, "height": alto_vp}, locale=LOCALE)
    page = ctx.new_page()
    page.set_default_timeout(30000)
    t0 = time.time()
    try:
        # --- carga
        estado, resp = None, None
        for intento in range(3):   # los fallos de red sueltos (ERR_NETWORK_CHANGED, timeout de conexión) se reintentan
            try:
                resp = page.goto(url, wait_until="domcontentloaded", timeout=40000)
                estado = resp.status if resp else None
                break
            except Exception as ex:
                if "net::ERR" in str(ex) or "NS_ERROR" in str(ex):
                    if intento < 2 and not re.search(r"NAME_NOT_RESOLVED|INVALID|CERT", str(ex)):
                        v["avisos"].append(f"reintento de carga {intento + 1}: {str(ex).splitlines()[0][:80]}")
                        page.wait_for_timeout(3000)
                        continue
                    raise
                v["avisos"].append("la carga no terminó a tiempo (timeout); se mide lo que haya")
                break
        try:
            page.wait_for_load_state("networkidle", timeout=8000)
        except Exception:
            pass
        page.wait_for_timeout(2500)
        v["estado_http"] = estado
        cadena = []
        if resp:
            req = resp.request
            while req.redirected_from:
                req = req.redirected_from
                cadena.insert(0, req.url)
        v["url_final"] = page.url
        if cadena:
            cadena.append(page.url)
        elif page.url.rstrip("/") != url.rstrip("/") and not page.url.startswith("about:"):
            cadena = [url, page.url]
        v["redirecciones"] = cadena
        v["cabeceras_cloudflare"] = bool(resp and "cf-ray" in {k.lower() for k in resp.headers})

        # --- bloqueos (comprobar_pagina espera hasta ~20 s si la página llega vacía)
        try:
            comprobar_pagina(page, estado)
        except PaginaVacia as ex:
            v["bloqueo"] = str(ex)
        if estado in (401, 403, 429, 503) and not v["bloqueo"]:
            v["bloqueo"] = f"la web respondió con error {estado} (bloqueo anti-bots)"
        v["firma"] = page.evaluate(JS_FIRMA_CARGA)

        # --- scroll hasta abajo y mediciones SIN tocar la página (antes de JS_LIMPIAR, que oculta avisos e iframes)
        bajar(page, limite)
        v["tec"] = page.evaluate(JS_TECNOLOGIA)
        v["esp"] = page.evaluate(JS_ESPECIALES)
        v["radar"] = page.evaluate(JS_RADAR, CMP_SELECTORES)
        v["alto_total"] = v["radar"]["alto"]
        if v["bloqueo"] is None and BLOQUEO.search((v["radar"]["titulo"] or "")) and v["firma"]["texto"] < 1500:
            v["bloqueo"] = f'título de bloqueo/verificación: "{v["radar"]["titulo"][:80]}"'

        # --- limpieza del motor, carruseles quietos, secciones y captura
        if time.time() < limite and not v["bloqueo"]:
            try:
                _preparar(page)
                v["carruseles_lib"] = carruseles_primera(page)
                if not movil:
                    page.evaluate(JS_SECCIONES, MAX_SECCIONES)
                    v["medida"] = page.evaluate(JS_MEDIR)
                    v["alto_total"] = max(v["alto_total"], v["medida"]["alto_total"])
                else:
                    v["alto_total"] = max(v["alto_total"], page.evaluate("document.documentElement.scrollHeight"))
            except Exception as ex:
                v["avisos"].append(f"preparar/secciones falló: {str(ex)[:120]}")
        elif not v["bloqueo"]:
            v["avisos"].append("tiempo agotado: sin secciones ni captura completa")
        try:
            destino = carpeta / f"captura_{v['viewport']}.jpg"
            if v["bloqueo"] or time.time() >= limite:
                page.screenshot(path=str(destino), type="jpeg", quality=CALIDAD_JPG)
            else:
                guardar_jpg(page, destino, ancho, v["alto_total"])
            v["captura"] = destino.name
        except Exception as ex:
            v["avisos"].append(f"captura falló: {str(ex)[:120]}")
    except Exception as ex:
        v["error"] = str(ex).splitlines()[0][:300]
    finally:
        v["segundos"] = round(time.time() - t0, 1)
        try:
            ctx.close()
        except Exception:
            pass
    return v


# ---------------------------------------------------------------- análisis y semáforo
def _nombres(v, cat=None):
    return [e["nombre"] for e in (v.get("tec") or {}).get("evidencias", []) if cat is None or e["cat"] == cat]


def librerias(v):
    """Las librerías que pide el encargo (d), con nombre corto."""
    nombres = _nombres(v)
    claves = [("GSAP", "GSAP"), ("ScrollTrigger", "GSAP ScrollTrigger"), ("Lottie", "Lottie"), ("Three.js", "Three.js"), ("Rive", "Rive"),
              ("Lenis", "Lenis"), ("Swiper", "Swiper"), ("Slick", "Slick"), ("FlexSlider", "FlexSlider"), ("React", "React"),
              ("Next.js", "Next.js"), ("Vue", "Vue"), ("Nuxt", "Nuxt"), ("WordPress", "WordPress"), ("jQuery", "jQuery"),
              ("Pixi", "PixiJS"), ("Babylon", "Babylon.js"), ("Spline", "Spline"), ("Unity", "Unity WebGL"), ("Locomotive", "Locomotive Scroll"),
              ("Splide", "Splide"), ("Flickity", "Flickity"), ("Owl", "Owl")]
    out = []
    for n in nombres:
        for clave, etiqueta in claves:
            if clave.lower() in n.lower() and etiqueta not in out:
                out.append(etiqueta)
    if v.get("tec") and "flexslider" in json.dumps(v.get("tec")).lower() and "FlexSlider" not in out:
        out.append("FlexSlider")
    return out


def proveedor_iframe(f):
    """El tipo de JS_ESPECIALES dice 'vídeo' a secas: aquí se afina con el proveedor (youtube, vimeo...) mirando la dirección."""
    src = (f.get("src") or "").lower()
    for clave, nombre in (("youtube", "youtube"), ("youtu.be", "youtube"), ("vimeo", "vimeo"), ("wistia", "wistia"), ("loom", "loom")):
        if clave in src and f.get("tipo") == "vídeo":
            return nombre
    return f.get("tipo")


def evaluar(esc, mov):
    """Semáforo + motivos + nota esperada (estimación). esc/mov = medidas de escritorio/móvil (mov puede faltar)."""
    for x in (esc, mov or {}):
        for f in (x.get("esp") or {}).get("iframes", []):
            f["tipo"] = proveedor_iframe(f)
    rojos, ambar, descuentos = [], [], []

    def r(txt):
        rojos.append(txt)

    def a(txt):
        ambar.append(txt)

    def dsc(pts, txt):
        if pts:
            descuentos.append({"puntos": pts, "motivo": txt})

    e = esc.get("esp") or {}
    libs = librerias(esc)
    vh = ESCRITORIO[1]
    # --- bloqueo
    if esc.get("bloqueo"):
        r(f"Bloqueo o pantalla de verificación: {esc['bloqueo']}")
    # --- canvas
    lienzos = e.get("lienzos", [])
    hay_canvas_3d = False
    peor = None
    for c in lienzos:
        grande = c["pantalla"] >= 30
        fondo = c["fijo"] and c["pantalla"] >= 15
        webgl = c["contexto"].startswith("webgl")
        hay_canvas_3d = hay_canvas_3d or webgl
        etiqueta = f'{c["contexto"]} {c["w"]}x{c["h"]} ({c["pantalla"]} % de la pantalla{", fijo" if c["fijo"] else ""})'
        if grande or fondo:
            r(f"Canvas {etiqueta}: " + ("WebGL, no se clona con HTML" if webgl else "dibujo 2D grande o de fondo, no se clona con HTML"))
            peor = ("webgl_g" if webgl else "2d_g") if peor not in ("webgl_g",) else peor
        else:
            a(f"Canvas pequeño {etiqueta}")
            peor = peor or ("webgl_p" if webgl else "2d_p")
    dsc({"webgl_g": -35, "2d_g": -20, "webgl_p": -6, "2d_p": -3}.get(peor, 0),
        {"webgl_g": "canvas WebGL grande o de fondo", "2d_g": "canvas 2D grande o de fondo", "webgl_p": "canvas WebGL pequeño",
         "2d_p": "canvas 2D pequeño"}.get(peor, ""))
    if len(lienzos) > 1:
        dsc(-min(len(lienzos) - 1, 4), f"{len(lienzos)} canvas visibles (uno extra por cada canvas de más, máx. -4)")
    libs3d = [x for x in libs if x in ("Three.js", "Rive", "PixiJS", "Babylon.js", "Spline", "Unity WebGL")]
    if libs3d:
        if lienzos or e.get("canvas"):
            r(f"Librería 3D/animación con canvas: {', '.join(libs3d)}")
            dsc(-10, "librería 3D con canvas: " + ", ".join(libs3d))
        else:
            a(f"Librería 3D detectada sin canvas visible: {', '.join(libs3d)} (puede ser un falso positivo del nombre del script)")
    # --- iframes
    ifr_esc = [f for f in e.get("iframes", []) if f["visible"] or f["w"] * f["h"] > 0]
    ifr_mov = (mov or {}).get("esp", {}).get("iframes", []) if mov and not mov.get("error") else None
    iframes_info = []
    for f in ifr_esc:
        area = 100 * min(f["w"], ESCRITORIO[0]) * min(f["h"], vh) / (ESCRITORIO[0] * vh)
        if f["tipo"] in ("captcha", "vacío/dinámico") and area < 5:
            continue   # la insignia de reCAPTCHA o un iframe de seguimiento vacío no cuentan
        desaparece = None
        if ifr_mov is not None and f["src"]:
            desaparece = not any(m["src"] == f["src"] and m["visible"] for m in ifr_mov)
        iframes_info.append({**f, "pantalla": round(area), "desaparece_movil": desaparece})
        txt = f'iframe {f["tipo"]} {f["w"]}x{f["h"]}' + (f' ({f["src"][:60]})' if f["src"] else "") + (", desaparece en móvil" if desaparece else "")
        grande = area >= 20
        if f["tipo"] in ("pago", "misma web (app embebida)", "externo") and grande:
            r("Iframe de app/pago grande: " + txt)
            dsc(-25, "iframe de app/pago grande")
        elif grande:
            a("Iframe grande: " + txt)
            dsc(-3, f'iframe {f["tipo"]} grande')
        else:
            a("Iframe pequeño: " + txt)
            dsc(-2, f'iframe {f["tipo"]} pequeño')
    esc["iframes_info"] = iframes_info
    # --- vídeo
    vids = e.get("videos", [])
    fondos = [x for x in vids if x["fondo"]]
    if fondos:
        a(f"Vídeo de fondo ({len(fondos)})" + (": streaming blob:/m3u8" if any(x["streaming"] for x in fondos) else ""))
        dsc(-min(max(len(fondos) - 2, 0) * 2, 6), "vídeos de fondo de más (0 hasta 2, calibrado con apple y wsm)")
    elif vids:
        a(f"Vídeo ({len(vids)}) que no es de fondo")
    if any(x["streaming"] for x in vids):
        dsc(-3, "vídeo en streaming (blob:/m3u8): no se puede descargar")
    # --- shadow DOM
    sombras = e.get("shadowRoots", 0)
    if sombras >= 15:
        r(f"Shadow DOM pesado ({sombras} shadow roots)")
        dsc(-8, "shadow DOM pesado")
    elif sombras >= 5:
        a(f"Shadow DOM ({sombras} shadow roots)")
        dsc(-2, "shadow DOM")
    # --- fuentes
    fuentes = esc.get("fuentes", [])
    pago = [f for f in fuentes if f["tipo"] == "de pago"]
    if pago:
        a("Fuente de pago (sin sustituta exacta): " + ", ".join(f'{f["familia"]} -> {f["sustituta"]}' for f in pago))
        dsc(-min(max(len(pago) - 2, 0), 4), "fuentes de pago de más (0 hasta 2, calibrado con apple y python)")
    # --- escenas de scroll
    escenas = esc.get("escenas", [])
    for s in escenas:
        a(f'Escena de scroll: {s["descripcion"]}')
    dsc(-min(4 * len([s for s in escenas if s["clase"] == "seccion"]), 12), "escenas de scroll (secciones altas casi sin texto)")
    st = (esc.get("radar") or {}).get("sticky", [])
    for s in st:
        a(f'Elemento sticky grande: {s["tag"]} {s["ancho"]}x{s["alto"]}')
    dsc(-min(2 * len(st), 6), "elementos sticky grandes")
    # --- carruseles
    n_car = esc.get("carruseles_lib") or 0
    car_secs = [s for s in esc.get("secciones", []) if s.get("carrusel")]
    if n_car or car_secs:
        a(f"Carrusel ({n_car} con librería conocida, {len(car_secs)} sección(es) con scroll horizontal)")
        if not n_car:
            dsc(-2, "carrusel por scroll horizontal sin librería conocida")
    # --- animación por scroll
    anim = [x for x in libs if x in ("GSAP ScrollTrigger", "Lenis", "Lottie", "Locomotive Scroll")]
    if anim:
        a("Animación por scroll/Lottie: " + ", ".join(anim))
        dsc(-2, "animación por scroll (" + ", ".join(anim) + ")")
    # --- móvil con JS
    mj = esc.get("movil_js") or {}
    if mj.get("motivos"):
        a("Móvil con JS: " + "; ".join(mj["motivos"]))
        if mj.get("cambia"):
            dsc(-3, "móvil con JS")
    if mov and mov.get("error"):
        a(f"El móvil no se pudo medir: {mov['error'][:100]}")
    if esc.get("alto_total", 0) > 25000:
        dsc(-2, f"página muy larga ({esc['alto_total']} px)")

    semaforo = "ROJO" if rojos else ("ÁMBAR" if ambar else "VERDE")
    motivos = [{"nivel": "ROJO", "texto": t} for t in rojos] + [{"nivel": "ÁMBAR", "texto": t} for t in ambar]
    if not motivos:
        motivos = [{"nivel": "VERDE", "texto": "Sin canvas, vídeo, iframes, fuentes de pago, escenas de scroll ni carruseles detectados"}]
    if esc.get("bloqueo"):
        nota = 10
        descuentos = [{"puntos": NOTA_BASE - 10, "motivo": "bloqueo/captcha: la web no se pudo medir ni clonar (nota fija)"}]
    else:
        nota = max(5, min(NOTA_BASE, NOTA_BASE + sum(x["puntos"] for x in descuentos)))
    return semaforo, motivos, nota, descuentos


def analizar_web(esc, mov):
    """Rellena en 'esc' lo derivado: fuentes, escenas, paleta, secciones tipadas, móvil con JS; devuelve el resultado."""
    r = esc.get("radar") or {}
    esc["fuentes"] = clasificar_fuentes((esc.get("tec") or {}).get("fuentesCargadas", []) + r.get("fuentesCargadas", []),
                                        r.get("fuentesUsadas", {}))
    medida = esc.get("medida") or {}
    secs = medida.get("secciones", [])
    vh = ESCRITORIO[1]
    tipos, ya_heroe = [], False
    for i, s in enumerate(secs):
        t = tipo_seccion(s, i, len(secs), vh, ya_heroe)
        ya_heroe = ya_heroe or t == "héroe"
        tipos.append(t)
    esc["secciones"] = [{"n": s["n"], "tipo": tipos[i], "tag": s["tag"], "y": s["y"], "alto": s["alto"],
                         "textos": len(s["textos"]), "letras": sum(len(t["t"]) for t in s["textos"]), "imagenes": len(s["imagenes"]),
                         "columnas": s.get("columnas", 1), "carrusel": bool(s.get("carrusel")), "fondo": s["fondo"], "ancho": s["ancho"],
                         "titular": (max(s["textos"], key=lambda t: t["px"])["t"][:70] if s["textos"] else "")}
                        for i, s in enumerate(secs)]
    esc["paleta"] = paleta([{"fondo": s["fondo"], "ancho": s["ancho"], "alto": s["alto"], "textos": s["textos"]} for s in secs]) if secs else []
    esc["fondo_dudoso"] = bool(medida.get("fondo_fijo"))
    # escenas de scroll: secciones de más de 1440 px con casi nada de texto (menos de 120 letras)
    escenas = []
    for s in secs:
        letras = sum(len(t["t"]) for t in s["textos"])
        if s["alto_caja"] > 1440 and letras < 120:
            escenas.append({"clase": "seccion", "n": s["n"], "alto": s["alto_caja"], "letras": letras,
                            "descripcion": f'sección {s["n"]} de {s["alto_caja"]} px con {letras} letras de texto'})
    for s in (r.get("sticky") or []):
        escenas.append({"clase": "sticky", "alto": s["alto"], "descripcion": f'sticky {s["tag"]} {s["ancho"]}x{s["alto"]} ({s["clase"][:40]})'})
    esc["escenas"] = escenas
    # móvil con JS: ¿cambian el DOM o las clases de html/body entre escritorio y móvil al cargar?
    mj = {"cambia": False, "motivos": []}
    if mov and not mov.get("error") and mov.get("firma") and esc.get("firma"):
        fe, fm = esc["firma"], mov["firma"]
        dn = abs(fm["nodos"] - fe["nodos"]) / max(fe["nodos"], fm["nodos"], 1)
        dt = abs(fm["texto"] - fe["texto"]) / max(fe["texto"], fm["texto"], 1)
        cls = (set(fe["htmlClases"]) ^ set(fm["htmlClases"])) | (set(fe["bodyClases"]) ^ set(fm["bodyClases"]))
        mj.update(nodos=[fe["nodos"], fm["nodos"]], texto=[fe["texto"], fm["texto"]], clases_distintas=sorted(cls)[:20])
        if dn > 0.25:
            mj["motivos"].append(f'{round(100 * dn)} % de diferencia de elementos ({fe["nodos"]} PC / {fm["nodos"]} móvil)')
        if dt > 0.30:
            mj["motivos"].append(f'{round(100 * dt)} % de diferencia de texto ({fe["texto"]} PC / {fm["texto"]} móvil letras)')
        mj["cambia"] = bool(mj["motivos"])      # solo el DOM/texto distinto cuenta para la nota (wsm: 98 con clases e--ua-*)
        if len(cls) >= 4:
            mj["motivos"].append(f'{len(cls)} clases de html/body distintas ({", ".join(sorted(cls)[:5])}...; solo informativo, no resta nota)')
            mj["solo_clases"] = not mj["cambia"]
    esc["movil_js"] = mj
    semaforo, motivos, nota, descuentos = evaluar(esc, mov)
    return {"semaforo": semaforo, "motivos": motivos, "nota_esperada": nota, "descuentos": descuentos}


# ---------------------------------------------------------------- salida
def resumen_senales(esc, mov):
    e = esc.get("esp") or {}
    m = (mov or {}).get("esp") or {}

    def cnv(x):
        lz = x.get("lienzos", [])
        return f'{len(lz)}' + (" (" + ", ".join(f'{c["contexto"]} {c["pantalla"]} %{" fijo" if c["fijo"] else ""}' for c in lz[:3]) + ")" if lz else "")

    def vid(x):
        vs = x.get("videos", [])
        return f'{len(vs)}' + (" (" + ", ".join(("fondo" if v["fondo"] else "normal") + (" streaming" if v["streaming"] else "") for v in vs[:3]) + ")" if vs else "")

    def ifr(x):
        return str(len([f for f in x.get("iframes", []) if f["visible"]])) + (
            " (" + ", ".join(f["tipo"] for f in x.get("iframes", []) if f["visible"])[:60] + ")" if any(f["visible"] for f in x.get("iframes", [])) else "")

    filas = [("Canvas", cnv(e), cnv(m) if m else "-"), ("Vídeos", vid(e), vid(m) if m else "-"), ("Iframes visibles", ifr(e), ifr(m) if m else "-"),
             ("Shadow DOM (roots)", str(e.get("shadowRoots", 0)), str(m.get("shadowRoots", 0)) if m else "-"),
             ("Custom elements", ", ".join((e.get("customElements") or [])[:6]) or "0", ", ".join((m.get("customElements") or [])[:6]) or "0" if m else "-"),
             ("Alto total (px)", str(esc.get("alto_total", "-")), str((mov or {}).get("alto_total", "-"))),
             ("Secciones", str(len(esc.get("secciones", []))), "-")]
    return filas


def escribir_md(res, carpeta):
    esc, mov = res.get("escritorio") or {}, res.get("movil") or {}
    L = [f"# Radar C8 · {res['url']}", "", f"Fecha {res['fecha']} · generado por motor/radar.py (medición con código, sin IA).", ""]
    if res.get("error"):
        L += ["## Semáforo: ERROR (no se pudo medir)", "", f"- {res['error']}", "",
              "Nota esperada: sin estimar (la web no se pudo abrir). Estimación, no medida.", ""]
        (carpeta / "radar.md").write_text("\n".join(L), encoding="utf-8")
        return
    icono = {"VERDE": "VERDE", "ÁMBAR": "ÁMBAR", "ROJO": "ROJO"}[res["semaforo"]]
    L += [f"## Semáforo: {icono}", "", f"**Nota esperada del clonador: ~{res['nota_esperada']} %** (estimación, no medida; parte de 98 y resta por señal).", "",
          "### Motivos"]
    L += [f"- [{m['nivel']}] {m['texto']}" for m in res["motivos"]]
    if res.get("descuentos"):
        L += ["", "### Cómo sale la nota (estimación, no medida)", "", f"- Base: {NOTA_BASE}"] + [f"- {d['puntos']}: {d['motivo']}" for d in res["descuentos"]]
    if esc.get("redirecciones"):
        L += ["", "### Redirecciones", "", "- " + " -> ".join(esc["redirecciones"])]
    if esc.get("avisos") or mov.get("avisos"):
        L += ["", "### Avisos de la medición"] + [f"- (PC) {a}" for a in esc.get("avisos", [])] + [f"- (móvil) {a}" for a in mov.get("avisos", [])]
    L += ["", "### Tabla de señales", "", "| Señal | Escritorio 1920 | Móvil 393 |", "|---|---|---|"]
    L += [f"| {a} | {b} | {c} |" for a, b, c in resumen_senales(esc, mov or None)]
    L += [f"| Banner de cookies | {(esc.get('radar') or {}).get('cookies') or 'no'} | {(mov.get('radar') or {}).get('cookies') or 'no'} |",
          f"| Bloqueo/captcha | {esc.get('bloqueo') or 'no'} | {mov.get('bloqueo') or 'no'} |",
          f"| Móvil con JS | {'sí: ' + '; '.join(esc['movil_js']['motivos']) if esc.get('movil_js', {}).get('motivos') else 'no'} | |"]
    L += ["", f"Librerías: {', '.join(librerias(esc)) or 'ninguna de las buscadas'}"]
    gen = (esc.get("tec") or {}).get("generador")
    if gen:
        L += [f"Generador: {gen}"]
    if esc.get("iframes_info"):
        L += ["", "### Iframes", ""] + [f"- {f['tipo']} {f['w']}x{f['h']} ({f['pantalla']} % pantalla){' · desaparece en móvil' if f['desaparece_movil'] else ''} {f['src'][:80]}" for f in esc["iframes_info"]]
    L += ["", "### Fuentes", "", "| Familia | Tipo | Sustituta del clonador |", "|---|---|---|"]
    L += [f"| {f['familia']} | {f['tipo']} | {f['sustituta'] or '-'} |" for f in esc.get("fuentes", [])[:14]]
    L += ["", "### Paleta (fondos: % del área; textos: % de la masa de texto)", ""]
    L += [f"- `{c['hex']}` {c['rol']} {c['peso']} %" for c in esc.get("paleta", [])] or ["- (sin secciones medidas)"]
    if esc.get("fondo_dudoso"):
        L += ["- Ojo: hay un canvas/vídeo fijo detrás: el color de fondo real no está en el CSS."]
    L += ["", "### Secciones (orden y tipo aproximado)", "", "| # | Tipo | Alto | Textos | Imágenes | Col. | Titular |", "|---|---|---|---|---|---|---|"]
    L += [f"| {s['n']} | {s['tipo']} | {s['alto']} | {s['textos']} | {s['imagenes']} | {s['columnas']} | {s['titular'].replace('|', '/')} |" for s in esc.get("secciones", [])]
    if esc.get("escenas"):
        L += ["", "### Escenas de scroll"] + [f"- {s['descripcion']}" for s in esc["escenas"]]
    L += ["", f"Capturas: {esc.get('captura', '-')} · {mov.get('captura', '-')}", "",
          "El radar sirve para elegir referencias y avisar de lo que no se clona bien; no aprueba un clon."]
    (carpeta / "radar.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def escribir_resumen(resultados, raiz):
    L = ["# Radar C8 · resumen comparativo", "", f"Fecha {date.today().isoformat()} · nota esperada = estimación, no medida.", "",
         "| Web | Semáforo | Nota esperada | Motivos clave |", "|---|---|---|---|"]
    for r in resultados:
        if r.get("error"):
            L.append(f"| {r['url']} | ERROR | - | {r['error'][:100].replace('|', '/')} |")
            continue
        claves = "; ".join(m["texto"] for m in r["motivos"][:3]).replace("|", "/")
        L.append(f"| {r['url']} | {r['semaforo']} | ~{r['nota_esperada']} % | {claves[:230]} |")
    (raiz / "resumen.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def radar_web(url, carpeta):
    """Mide una web y escribe radar.json/radar.md/capturas en 'carpeta'. Devuelve el dict (con 'error' si falló)."""
    from playwright.sync_api import sync_playwright
    carpeta.mkdir(parents=True, exist_ok=True)
    res = {"url": url, "fecha": date.today().isoformat(), "nota": "la nota esperada es una estimación, no medida", "error": None}
    t0 = time.time()
    limite = t0 + TIMEOUT_WEB
    try:
        with sync_playwright() as pw:
            nav = pw.chromium.launch(args=NAV_ARGS)
            try:
                esc = medir_viewport(pw, nav, url, False, carpeta, limite)
                if esc.get("error"):
                    res["error"] = f"no se pudo abrir la web: {esc['error']}"
                    res["escritorio"] = esc
                else:
                    mov = medir_viewport(pw, nav, url, True, carpeta, t0 + TIMEOUT_WEB * 1.6)
                    res.update(analizar_web(esc, mov))
                    # el JSON no necesita los datos crudos de secciones (pesan): se queda lo derivado
                    esc.pop("medida", None)
                    res["escritorio"], res["movil"] = esc, mov
            finally:
                nav.close()
    except Exception as ex:
        res["error"] = f"fallo del navegador: {str(ex).splitlines()[0][:250]}"
    res["segundos"] = round(time.time() - t0, 1)
    try:
        (carpeta / "radar.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        escribir_md(res, carpeta)
    except Exception as ex:
        res["error"] = (res["error"] or "") + f" | no se pudo escribir la salida: {ex}"
    return res


def normalizar_url(u):
    u = u.strip()
    return u if re.match(r"^https?://", u, re.IGNORECASE) else "https://" + u


def main():
    args = sys.argv[1:]
    urls = [normalizar_url(a) for a in args if not a.startswith("--")]
    salida = next((a.split("=", 1)[1] for a in args if a.startswith("--salida=")), None)
    directo = "--directo" in args
    if not urls:
        print(__doc__)
        sys.exit(1)
    raiz = Path(salida) if salida else WORKSPACE.parent / "radar" / date.today().strftime("%Y%m%d")
    raiz.mkdir(parents=True, exist_ok=True)
    resultados = []
    for url in urls:
        carpeta = raiz if directo and len(urls) == 1 else raiz / (nombre_web(url) or hashlib.sha1(url.encode()).hexdigest()[:8])
        print(f"\nRadar de {url} ...", flush=True)
        r = radar_web(url, carpeta)
        resultados.append(r)
        if r.get("error"):
            print(f"Radar: ERROR · {r['error']} (anotado en {carpeta / 'radar.md'})", flush=True)
        else:
            print(f"Radar: {r['semaforo']} · nota esperada ~{r['nota_esperada']} % (estimación, no medida) · {r['segundos']} s -> {carpeta}", flush=True)
            for m in r["motivos"][:6]:
                print(f"   [{m['nivel']}] {m['texto'][:150]}", flush=True)
    if len(urls) > 1:
        escribir_resumen(resultados, raiz)
        print(f"\nResumen: {raiz / 'resumen.md'}", flush=True)


if __name__ == "__main__":
    main()
