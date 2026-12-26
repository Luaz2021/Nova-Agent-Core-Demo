r"""
REVISION VISUAL de Nova (23/11/2026). Regla web-001 de memory/aprendido.jsonl, el error que mas se repitio (x5):
"dijo listo midiendo numeros o porque compila, sin mirar la imagen" (la ultima: un marco de movil como una salchicha).

Mira la web COMO LA VE EL USUARIO: capturas sin cache en 1366x768, 1920x1080 y movil 390x844, comprobaciones
automaticas (scroll horizontal, cosas que se salen de la pantalla, imagenes rotas, errores de consola). Las capturas
las MIRA el modelo nube (Nova). InternVL solo con --con-vista. Deja informe.md + capturas y devuelve OK / REVISAR.

Uso (Nova):
  <PYTHON> "<NOVA_HOME>/antigravity/herramientas/revision_visual/revisar.py" "<carpeta o .html o URL>"
  opciones: --paginas a.html,b.html (solo esas) · --todas (todas las .html de la carpeta) · --minutos 120 (por defecto:
  las .html cambiadas en ese tiempo; si cambio un .css/.js, todas) · --marco .phone-frame (mide que ese elemento tenga
  proporcion de movil real y quepa en pantalla) · --con-vista (InternVL local; solo pruebas, NUNCA en proyectos reales)
  · --sin-vista (lo de siempre; se acepta por compatibilidad)
Salida (14/12): los fallos de red de recursos EXTERNOS (host distinto de localhost) salen como lineas EXTERNO y en el JSON final (clave "externos"); no cuentan para el veredicto.
20/12 (modos de trabajo): ademas de la primera pantalla guarda la pagina entera (<pagina>_<tam>_completa.png) y avisa de
tarjetas hermanas desiguales (incidencia hermanas_desiguales: anchos o object-fit distintos entre hermanas de una misma fila).
  --secciones : captura cada section / [id] de primer nivel de main / [data-seccion] (tope 12 por pagina y 8 MB) en
                <pagina>__sec_<n>_<id-o-clase>.png (solo en 1366x768); las ocultas se apuntan, no se fuerzan.
  --tocados a.html,b.css : solo las paginas de esos archivos (.html = esa pagina; .css/.js = las que lo cargan)
JSON final: clave "capturas_secciones" (rutas absolutas), "capturas_completas" e "incidencias"; se guarda tambien en
<carpeta>/capturas/revision_visual.json. Con secciones, la ultima linea pide abrirlas con read_file.
Salida: antigravity/temporal/revision_visual/<fecha>_<nombre>/ (informe.md + capturas/). En tu respuesta al usuario
pon el veredicto, los problemas y la ruta del informe.
"""

import argparse
import base64
import json
import re
import sys
import time
import urllib.request
from urllib.parse import urlparse
from datetime import datetime
from pathlib import Path

NOVA_HOME = Path.home() / ".gemini"
SALIDA = NOVA_HOME / "antigravity" / "temporal" / "revision_visual"
try:  # 08/12: temporal segun nova_rutas; plan B: la local de arriba
    sys.path.insert(0, str(NOVA_HOME / "antigravity" / "scripts"))
    import nova_rutas as _nova_rutas_tmp
    SALIDA = _nova_rutas_tmp.temporal_dir(crear=False) / "revision_visual"
except Exception:
    pass
OLLAMA = "http://127.0.0.1:11434"
TAMANOS = (("pc_1366x768", 1366, 768, False), ("pc_1920x1080", 1920, 1080, False), ("movil_390x844", 390, 844, True))
MAX_PAGINAS = 8
MAX_SECCIONES = 12  # 20/12: por pagina
MAX_BYTES_SECCIONES = 8 * 1024 * 1024  # 20/12: en total
TAM_SECCIONES = "pc_1366x768"  # las secciones se capturan solo a este tamano
PROMPT = (
    "Eres un revisor humano exigente. Esta captura es una web o app vista en {tam}. Mira SOLO lo que se ve. "
    "Primera palabra: OK o FALLO. Despues, si hay fallos, una lista corta y concreta en espanol: cosas cortadas, "
    "solapadas o que se salen, proporciones raras (por ejemplo un movil dibujado demasiado alto o estrecho, o "
    "achatado), textos ilegibles o con poco contraste, huecos enormes, elementos descolocados o vacios. "
    "No inventes nada que no se vea. Maximo 70 palabras.")

HOSTS_LOCALES = ("localhost", "127.0.0.1", "::1", "[::1]")


def es_externa(url: str) -> bool:
    """14/12: http(s) hacia un host que no es localhost/127.0.0.1 (file:, data:, blob: = locales). Sus fallos de red
    (Google Fonts, ERR_NETWORK_CHANGED...) dependen de la red, no del proyecto: van a EXTERNO, no a REVISAR."""
    try:
        u = urlparse(url)
        return u.scheme in ("http", "https") and (u.hostname or "").lower() not in HOSTS_LOCALES
    except ValueError:
        return False


def host_de(url: str) -> str:
    try:
        return urlparse(url).hostname or url[:40]
    except ValueError:
        return url[:40]


MEDIR = r"""(marco) => {
  const W = innerWidth, H = innerHeight, d = document.documentElement;
  const ext = s => { try { const u = new URL(s, location.href); return /^https?:$/.test(u.protocol) && !['localhost', '127.0.0.1', '[::1]'].includes(u.hostname); } catch (e) { return false; } };
  const fuera = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    if (!r.width || !r.height || cs.position === 'fixed' || cs.visibility === 'hidden') continue;
    // 07/12: lo que sangra a proposito pero lo recorta un contenedor visible (overflow hidden/clip/auto) no se sale de la pantalla
    let recortado = false;
    for (let e = el.parentElement; e && e !== d; e = e.parentElement) {
      const ox = getComputedStyle(e).overflowX;
      if (ox === 'hidden' || ox === 'clip' || ox === 'auto' || ox === 'scroll') { const q = e.getBoundingClientRect(); if (q.left >= -4 && q.right <= W + 4) { recortado = true; break; } }
    }
    if (!recortado && (r.right > W + 4 || r.left < -4)) { fuera.push((el.tagName + '.' + (el.className || '')).slice(0, 60)); }
    if (fuera.length >= 5) break;
  }
  const rotasTodas = [...document.images].filter(i => i.complete && i.naturalWidth === 0);
  const rotas = rotasTodas.filter(i => !ext(i.src)).map(i => i.src.split('/').pop()).slice(0, 5);
  const rotas_ext = rotasTodas.filter(i => ext(i.src)).map(i => new URL(i.src).hostname).slice(0, 5);
  let m = null;
  if (marco) { const e = document.querySelector(marco);
    if (e) { const r = e.getBoundingClientRect();
      m = {ancho: Math.round(r.width), alto: Math.round(r.height), proporcion: +(r.height / r.width).toFixed(2),
           cabe: r.bottom <= H + 2 && r.top >= -2}; } }
  return {scroll_horizontal: d.scrollWidth > W + 2, fuera, rotas, rotas_ext, marco: m};
}"""


# 20/12 (modos de trabajo): tarjetas hermanas desiguales (grid/flex con >=3 hijos del mismo tag, alto >80 px, en la misma fila)
HERMANAS = r"""() => {
  const out = [];
  const sel = el => { let s = el.tagName.toLowerCase(); if (el.id) s += '#' + el.id; else if (el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.'); return s; };
  const visible = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && cs.display !== 'none' && cs.visibility !== 'hidden' && cs.position !== 'absolute' && cs.position !== 'fixed'; };
  for (const c of document.querySelectorAll('body *')) {
    if (!/grid|flex/.test(getComputedStyle(c).display)) continue;
    const hijos = [...c.children].filter(visible);
    if (hijos.length < 3) continue;
    const porTag = {};
    hijos.forEach(h => { if (h.getBoundingClientRect().height > 80) (porTag[h.tagName] = porTag[h.tagName] || []).push(h); });
    for (const grupo of Object.values(porTag)) {
      if (grupo.length < 3) continue;
      const filas = [];
      grupo.map(h => ({h, r: h.getBoundingClientRect()})).sort((a, b) => a.r.top - b.r.top).forEach(x => {
        const f = filas.find(f => Math.abs(f.top - x.r.top) <= 8); if (f) f.items.push(x); else filas.push({top: x.r.top, items: [x]}); });
      for (const f of filas) {
        if (f.items.length < 3) continue;
        const anchos = f.items.map(x => Math.round(x.r.width)), altos = f.items.map(x => Math.round(x.r.height));
        const mx = Math.max(...anchos), mn = Math.min(...anchos);
        const fits = f.items.map(x => { const i = x.h.querySelector('img'); return i ? getComputedStyle(i).objectFit : null; });
        // 20/12: como detector_ia.py: object-fit distinto solo cuenta si ademas cambia el alto de la imagen (> 4 %)
        const altosImg = f.items.map(x => { const i = x.h.querySelector('img'); return i ? i.getBoundingClientRect().height : 0; }).filter(v => v > 0);
        const fitDistinto = new Set(fits.filter(v => v !== null)).size > 1 && altosImg.length > 1 && (Math.max(...altosImg) - Math.min(...altosImg)) / Math.max(...altosImg) > 0.04;
        const anchoDesigual = (mx - mn) / mx > 0.15;
        if (anchoDesigual || fitDistinto) out.push({selector: sel(c), anchos, altos, object_fit: fits, motivo: anchoDesigual ? 'anchos' : 'object-fit'});
      }
    }
  }
  return out.slice(0, 5);
}"""

# 20/12: secciones de la pagina (section, [id] de primer nivel de main/body, [data-seccion]); marca cada una con data-nova-sec
SECCIONES = r"""() => {
  const raiz = document.querySelector('main') || document.body;
  const c = new Set();
  raiz.querySelectorAll('section').forEach(e => c.add(e));
  [...raiz.children].forEach(e => { if (e.id) c.add(e); });
  document.querySelectorAll('[data-seccion]').forEach(e => c.add(e));
  const firme = e => e.tagName === 'SECTION' || e.hasAttribute('data-seccion');
  let l = [...c].filter(e => !(!firme(e) && [...c].some(o => o !== e && e.contains(o))));
  l = l.filter(e => !l.some(o => o !== e && o.contains(e)));
  l.sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1);
  return l.map((e, i) => {
    let oculta = false;
    for (let x = e; x && x !== document.documentElement; x = x.parentElement) {
      const cs = getComputedStyle(x);
      if (x.hidden || cs.display === 'none' || cs.visibility === 'hidden') { oculta = true; break; }
    }
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height) oculta = true;
    e.setAttribute('data-nova-sec', String(i + 1));
    const clase = (e.classList && e.classList[0]) || '';
    return {n: i + 1, etiqueta: e.id || clase || e.tagName.toLowerCase(), oculta};
  });
}"""

# 20/12: en las capturas de seccion los elementos fixed/sticky (cookies, cabecera, pantalla de acceso) taparian el contenido:
# se ponen visibility:hidden SOLO para esas capturas (la de primera pantalla y la completa los muestran). Devuelve los que tapan >=60 % de la pantalla.
OCULTAR_FIJOS = r"""() => {
  const tapan = []; let n = 0;
  for (const e of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(e);
    if (cs.position !== 'fixed' && cs.position !== 'sticky') continue;
    const r = e.getBoundingClientRect();
    if (cs.position === 'fixed' && cs.display !== 'none' && cs.visibility !== 'hidden' && r.width * r.height >= 0.6 * innerWidth * innerHeight)
      tapan.push((e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + (e.classList[0] || '')).slice(0, 50));
    e.style.setProperty('visibility', 'hidden', 'important'); n++;
  }
  return {ocultados: n, tapan};
}"""


def ollama_vl(img: Path, tam: str) -> str:
    try:
        f = NOVA_HOME / "antigravity" / "scripts" / "nova_modelos.json"
        modelo = json.loads(f.read_text(encoding="utf-8")).get("vl") or "blaifa/InternVL3_5:8b"
    except Exception:
        modelo = "blaifa/InternVL3_5:8b"
    cuerpo = {"model": modelo, "prompt": PROMPT.format(tam=tam), "stream": False, "keep_alive": "2m",
              "images": [base64.b64encode(img.read_bytes()).decode()], "options": {"temperature": 0.1, "num_ctx": 4096}}
    req = urllib.request.Request(f"{OLLAMA}/api/generate", data=json.dumps(cuerpo).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return (json.loads(r.read().decode()).get("response") or "").strip()


def descargar_vl() -> None:
    try:
        f = NOVA_HOME / "antigravity" / "scripts" / "nova_modelos.json"
        modelo = json.loads(f.read_text(encoding="utf-8")).get("vl") or "blaifa/InternVL3_5:8b"
        req = urllib.request.Request(f"{OLLAMA}/api/generate", data=json.dumps({"model": modelo, "keep_alive": 0}).encode(),
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        pass


def servidor(raiz: Path) -> str:
    """Sirve la carpeta por http en un puerto libre y SIN cache (con file:// fallan fetch, modulos y localStorage)."""
    import functools
    import threading
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class SinCache(SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(SinCache, directory=str(raiz)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/"


def paginas_de_tocados(carpeta: Path, tocados: str) -> list[str]:
    """20/12: .html tocado = esa pagina; .css/.js tocado = las paginas cuyo html lo carga en un <link>/<script>."""
    htmls = sorted(carpeta.glob("*.html"))
    res: list[str] = []
    for x in [x.strip() for x in tocados.split(",") if x.strip()]:
        nombre = Path(x.replace("\\", "/")).name
        if nombre.lower().endswith((".html", ".htm")):
            res += [h.name for h in htmls if h.name.lower() == nombre.lower()]
        elif nombre.lower().endswith((".css", ".js", ".mjs")):
            pat = re.compile(r"""(?:href|src)\s*=\s*["'][^"']*""" + re.escape(nombre) + r"""(?:[?#][^"']*)?["']""", re.I)
            for h in htmls:
                try:
                    if pat.search(h.read_text(encoding="utf-8", errors="replace")):
                        res.append(h.name)
                except OSError:
                    pass
    return list(dict.fromkeys(res))


def elegir_paginas(entrada: str, a) -> list[str]:
    if re.match(r"https?://", entrada):
        return [entrada]
    p = Path(entrada)
    if p.is_file():
        return [servidor(p.parent) + p.name]
    htmls = sorted(p.glob("*.html"))
    if getattr(a, "tocados", ""):
        quiero = {x.lower() for x in paginas_de_tocados(p, a.tocados)}
        elegidas = [h for h in htmls if h.name.lower() in quiero]
        if not elegidas:
            print("(--tocados: ningun html cargado por esos archivos; reviso lo de siempre)")
    else:
        elegidas = []
    if elegidas:
        pass
    elif a.paginas:
        quiero = {x.strip().lower() for x in a.paginas.split(",")}
        elegidas = [h for h in htmls if h.name.lower() in quiero]
    elif a.todas:
        elegidas = htmls
    else:
        limite = time.time() - a.minutos * 60
        recientes = [f for f in p.rglob("*") if f.suffix.lower() in (".css", ".js") and f.stat().st_mtime > limite
                     and "node_modules" not in f.parts]
        elegidas = htmls if recientes else [h for h in htmls if h.stat().st_mtime > limite]
        if not elegidas:
            elegidas = htmls[:1]
    if len(elegidas) > MAX_PAGINAS:
        print(f"(hay {len(elegidas)} paginas: reviso {MAX_PAGINAS}; usa --paginas para elegir otras)")
        elegidas = elegidas[:MAX_PAGINAS]
    base = servidor(p.resolve())
    return [base + h.name for h in elegidas]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Revision visual como la ve el usuario")
    ap.add_argument("entrada")
    ap.add_argument("--paginas", default="")
    ap.add_argument("--todas", action="store_true")
    ap.add_argument("--minutos", type=int, default=120)
    ap.add_argument("--marco", default="")
    ap.add_argument("--secciones", action="store_true", help="captura cada seccion de la pagina (tope 12 y 8 MB)")
    ap.add_argument("--tocados", default="", help="archivos tocados (a.html,b.css): solo las paginas afectadas")
    ap.add_argument("--sin-vista", action="store_true", help="por compatibilidad: ya es lo de siempre")
    ap.add_argument("--con-vista", action="store_true", help="InternVL local (solo pruebas, nunca proyectos reales)")
    a = ap.parse_args()

    from playwright.sync_api import sync_playwright

    paginas = elegir_paginas(a.entrada, a)
    nombre = re.sub(r"[^\w-]+", "_", Path(a.entrada.rstrip("/\\")).name or "web")[:40]
    out = SALIDA / f"{datetime.now():%Y%m%d_%H%M}_{nombre}"
    (out / "capturas").mkdir(parents=True, exist_ok=True)
    filas, problemas, todos_externos = [], 0, []
    caps_sec, caps_completas, incidencias, info_sec, bytes_sec = [], [], [], [], 0
    t0 = time.time()
    with sync_playwright() as p:
        nav = p.chromium.launch()
        for url in paginas:
            pagina = url.split("/")[-1].split("?")[0] or "index"
            for tam, w, h, movil in TAMANOS:
                ctx = nav.new_context(viewport={"width": w, "height": h}, is_mobile=movil, has_touch=movil,
                                      device_scale_factor=1)  # contexto nuevo = sin cache
                pg = ctx.new_page()
                errores, externos, pendientes = [], [], set()
                pg.on("pageerror", lambda e, errores=errores: errores.append(str(e)[:120]))

                def _consola(m, errores=errores, externos=externos):
                    if m.type != "error":
                        return
                    try:
                        u = (m.location or {}).get("url") or ""
                    except Exception:
                        u = ""
                    if u and es_externa(u):
                        externos.append(f"{host_de(u)}: {m.text[:80]}")
                    else:
                        errores.append(m.text[:120])
                pg.on("console", _consola)
                pg.on("request", lambda rq, pendientes=pendientes: es_externa(rq.url) and pendientes.add(rq.url))
                pg.on("requestfinished", lambda rq, pendientes=pendientes: pendientes.discard(rq.url))
                pg.on("requestfailed", lambda rq, pendientes=pendientes, externos=externos: (
                    pendientes.discard(rq.url), es_externa(rq.url) and externos.append(f"{host_de(rq.url)}: {rq.failure}")))
                try:
                    pg.goto(url, wait_until="networkidle", timeout=20000)
                except Exception as e:
                    if pendientes or externos:  # esperaba a hosts externos que no contestan: no es culpa del proyecto
                        externos.append("hosts externos sin acabar de cargar: " + ", ".join(sorted({host_de(u) for u in pendientes})[:3]))
                    else:
                        errores.append(f"no carga: {str(e)[:100]}")
                pg.wait_for_timeout(600)
                med = pg.evaluate(MEDIR, a.marco or None)
                img = out / "capturas" / f"{Path(pagina).stem}_{tam}.png"
                pg.screenshot(path=str(img))
                # 20/12: scroll de arriba a abajo (dispara lazy-load y reveals), hermanas desiguales y captura de la pagina entera
                try:
                    alto = pg.evaluate("document.documentElement.scrollHeight")
                    y = 0
                    while y < alto and y < h * 40:
                        y += h
                        pg.evaluate("y => window.scrollTo(0, y)", y)
                        pg.wait_for_timeout(80)
                    pg.evaluate("window.scrollTo(0, 0)")
                    pg.wait_for_timeout(250)
                except Exception:
                    pass
                try:
                    hermanas = pg.evaluate(HERMANAS)
                except Exception:
                    hermanas = []
                img_completa = out / "capturas" / f"{Path(pagina).stem}_{tam}_completa.png"
                try:
                    pg.screenshot(path=str(img_completa), full_page=True)
                    caps_completas.append(str(img_completa.resolve()))
                except Exception as e:
                    errores.append(f"captura completa fallida: {str(e)[:80]}")
                if a.secciones and tam == TAM_SECCIONES:
                    sec_pagina = []
                    try:
                        lista = pg.evaluate(SECCIONES)
                    except Exception:
                        lista = []
                    try:
                        fijos = pg.evaluate(OCULTAR_FIJOS) if lista else {"ocultados": 0, "tapan": []}
                    except Exception:
                        fijos = {"ocultados": 0, "tapan": []}
                    if fijos["tapan"]:
                        sec_pagina.append((0, "", None, "AVISO: tapa la pagina entera (fixed >=60 % de la pantalla): "
                                           + ", ".join(fijos["tapan"][:3]) + " (ocultado solo en las capturas de seccion)"))
                    for s in lista[:MAX_SECCIONES]:
                        if s["oculta"]:
                            sec_pagina.append((s["n"], s["etiqueta"], None, "oculta (no capturada)"))
                            continue
                        if bytes_sec >= MAX_BYTES_SECCIONES:
                            sec_pagina.append((s["n"], s["etiqueta"], None, "tope de 8 MB alcanzado (no capturada)"))
                            continue
                        et = re.sub(r"[^\w-]+", "_", s["etiqueta"])[:30] or "sec"
                        ruta = out / "capturas" / f"{Path(pagina).stem}__sec_{s['n']}_{et}.png"
                        try:
                            loc = pg.locator(f'[data-nova-sec="{s["n"]}"]').first
                            loc.scroll_into_view_if_needed(timeout=5000)
                            pg.wait_for_timeout(300)
                            loc.screenshot(path=str(ruta), timeout=15000)
                            bytes_sec += ruta.stat().st_size
                            caps_sec.append(str(ruta.resolve()))
                            sec_pagina.append((s["n"], s["etiqueta"], ruta, ""))
                        except Exception as e:
                            sec_pagina.append((s["n"], s["etiqueta"], None, f"no capturada ({str(e)[:60]})"))
                    if len(lista) > MAX_SECCIONES:
                        sec_pagina.append((0, "", None, f"hay {len(lista)} secciones: solo miro {MAX_SECCIONES}"))
                    info_sec.append((pagina, sec_pagina))
                ctx.close()
                fallos = []
                for hm in hermanas:
                    fallos.append("hermanas_desiguales: " + f"{hm['selector']} anchos {'/'.join(map(str, hm['anchos']))} "
                                  f"object-fit {'/'.join(str(v) for v in hm['object_fit'])} ({hm['motivo']})")
                    incidencias.append({"tipo": "hermanas_desiguales", "pagina": pagina, "tam": tam, **hm})
                if med["scroll_horizontal"]:
                    fallos.append("scroll horizontal (algo se sale de lado)")
                if med["fuera"]:
                    fallos.append("se salen de la pantalla: " + ", ".join(med["fuera"][:3]))
                if med["rotas"]:
                    fallos.append("imagenes rotas: " + ", ".join(med["rotas"]))
                if med.get("rotas_ext"):
                    externos.append("imagenes externas sin cargar: " + ", ".join(med["rotas_ext"]))
                if errores:
                    fallos.append("errores de consola: " + " | ".join(errores[:2]))
                m = med.get("marco")
                if a.marco and not movil:
                    if not m:
                        fallos.append(f"no encuentro {a.marco}")
                    else:
                        if not 1.9 <= m["proporcion"] <= 2.3:
                            fallos.append(f"{a.marco} con proporcion {m['proporcion']} (movil real ~2,0-2,2)")
                        if not m["cabe"]:
                            fallos.append(f"{a.marco} no cabe en la pantalla ({m['alto']}px de alto)")
                vista = ""
                if a.con_vista and not a.sin_vista:
                    try:
                        vista = ollama_vl(img, f"{w}x{h}" + (" (movil)" if movil else " (ordenador)"))
                    except Exception as e:
                        vista = f"(InternVL no respondio: {str(e)[:60]})"
                    if re.match(r"\W*FALLO", vista, re.I):
                        fallos.append("InternVL: " + re.sub(r"^\W*FALLO\W*", "", vista, flags=re.I)[:200])
                problemas += bool(fallos)
                externos = list(dict.fromkeys(externos))
                todos_externos.extend(externos)
                filas.append((pagina, tam, img.name, fallos, vista, m, externos))
                print(f"{'REVISAR' if fallos else 'OK     '} {pagina:34} {tam:14} {'; '.join(fallos)[:150]}")
                if externos:
                    print(f"EXTERNO {pagina:34} {tam:14} {'; '.join(externos)[:200]}")
        nav.close()
    if a.con_vista and not a.sin_vista:
        descargar_vl()
    veredicto = "OK" if not problemas else f"REVISAR ({problemas} capturas con problemas)"
    with open(out / "informe.md", "w", encoding="utf-8") as f:
        f.write(f"# Revision visual: {veredicto}\n\n> {datetime.now():%d/%m/%Y %H:%M} | {len(paginas)} paginas x 3 tamanos "
                f"| sin cache | {round(time.time() - t0)} s\n\n")
        for pagina, tam, img, fallos, vista, m, externos in filas:
            f.write(f"## {pagina} · {tam} · {'REVISAR' if fallos else 'OK'}\n![](capturas/{img})\n\n")
            for x in fallos:
                f.write(f"- {x}\n")
            for x in externos:
                f.write(f"- externo (red, no cuenta como fallo): {x}\n")
            if m:
                f.write(f"- marco: {m['ancho']}x{m['alto']} px, proporcion {m['proporcion']}, cabe: {m['cabe']}\n")
            if vista and not fallos:
                f.write(f"- InternVL: {vista[:300]}\n")
            f.write("\n")
        for pagina, sec in info_sec:
            f.write(f"## {pagina} · secciones\n")
            for n, et, ruta, motivo in sec:
                if ruta:
                    f.write(f"- sec {n} ({et}): {ruta.resolve()}\n![](capturas/{ruta.name})\n")
                else:
                    f.write(f"- sec {n} ({et}): {motivo}\n" if n else f"- {motivo}\n")
            f.write("\n")
        if caps_sec:
            f.write("Para cerrar el QA visual abre con read_file estas capturas: " + ", ".join(caps_sec) + "\n")
    print(f"\nVEREDICTO: {veredicto}\nInforme: {out / 'informe.md'}")
    salida = {"revision_visual": veredicto, "informe": str(out / "informe.md"),
              "externos": list(dict.fromkeys(todos_externos))[:20], "capturas_secciones": caps_sec,
              "capturas_completas": caps_completas, "incidencias": incidencias}
    try:
        (out / "capturas" / "revision_visual.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    for pagina, sec in info_sec:
        for n, et, ruta, motivo in sec:
            if not ruta and motivo:
                print(f"SECCION {pagina:34} " + (f"sec {n} ({et}): " if n else "") + motivo)
    if caps_sec:
        print("Para cerrar el QA visual abre con read_file estas capturas: " + ", ".join(caps_sec))
    print(json.dumps(salida, ensure_ascii=False))


if __name__ == "__main__":
    main()
