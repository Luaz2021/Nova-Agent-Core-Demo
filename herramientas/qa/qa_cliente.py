#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""qa_cliente.py - probador QA automatico "como cliente" (Playwright sync, Chromium).

Recorre una web como lo haria una persona: rastrea rutas, comprueba enlaces, pulsa botones,
envia formularios (vacio, validos, invalidos, XSS, doble clic), prueba rutas privadas sin sesion
y mide errores, accesibilidad basica, velocidad y desbordes. Genera informe_qa_cliente.md + informe.json.

ATENCION: envia formularios de verdad. Usalo contra desarrollo/staging o contra webs estaticas,
no contra produccion con pedidos/pagos reales (ver --sin-formularios).

Codigo de salida: 1 si hay fallos funcionales, 0 si no.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

# --------------------------------------------------------------------------- constantes
DESTRUCTIVO = re.compile(
    r"\b(borrar|eliminar|elimina|pagar|pago|comprar|compra ahora|cerrar sesi[oó]n|cerrar cuenta|"
    r"dar de baja|logout|log out|sign out|delete|remove|buy now|buy|pay|checkout|cancelar suscripci[oó]n)\b",
    re.I,
)
ERR_RE = re.compile(
    r"(obligatori|requerid|requiere|inv[aá]lid|incorrect|no es v[aá]lid|error|rellen|introduce|indica|"
    r"debes|debe |falta|m[aá]xim|m[ií]nim|formato|required|invalid|please|must|too long|too short|"
    r"demasiado|no puede|completa)",
    re.I,
)
OK_RE = re.compile(r"(gracias|enviad|[eé]xito|correcto|recibid|suscrit|guardad|registrad|thank|success|sent|received|subscribed)", re.I)
LOGIN_RE = re.compile(r"(iniciar sesi|entrar|log ?in|sign ?in|acceder|identif|contrase|inicia sesi)", re.I)
EXT_ARCHIVO = {".pdf", ".zip", ".rar", ".7z", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".mp4", ".webm",
               ".mp3", ".wav", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".exe", ".apk", ".dmg", ".ico",
               ".css", ".js", ".json", ".xml", ".woff", ".woff2", ".ttf", ".txt", ".csv"}
TEXTLIKE = {"text", "email", "tel", "number", "date", "password", "textarea", "url", "search", "datetime-local", "time", "month"}
BLOQUEO_BOT = {401, 403, 429, 999, 503}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 qa_cliente"

# --------------------------------------------------------------------------- limpieza de secretos
def limpiar(s):
    if s is None:
        return s
    s = str(s)
    s = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+", r"\1[oculto]", s)
    s = re.sub(r"(?i)((?:token|key|secret|password|passwd|pwd|apikey|api_key|auth|sig|session|sid)=)[^&\s\"']+", r"\1[oculto]", s)
    s = re.sub(r"\beyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+", "[oculto]", s)
    s = re.sub(r"\b[A-Fa-f0-9]{32,}\b", "[oculto]", s)
    s = re.sub(r"\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{40,}\b", "[oculto]", s)
    return s


def limpiar_obj(o):
    if isinstance(o, str):
        return limpiar(o)
    if isinstance(o, list):
        return [limpiar_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: limpiar_obj(v) for k, v in o.items()}
    return o


# --------------------------------------------------------------------------- JS auxiliar (inyectado en cada documento)
JS_HELPERS = r"""
(() => {
  if (window.__qa) return;
  const Q = window.__qa = {mut: 0, base: false, novel: 0};
  const vistos = new WeakMap();
  try {
    // En modo "base" se aprende que nodos/atributos mutan solos (animaciones). Fuera de base solo
    // cuentan como "novedad" las mutaciones de nodos/atributos que NO mutaban en la linea base.
    new MutationObserver(ms => {
      for (const m of ms) {
        Q.mut++;
        const key = m.type + (m.attributeName || '');
        let s = vistos.get(m.target);
        if (!s) { s = new Set(); vistos.set(m.target, s); }
        if (Q.base) s.add(key); else if (!s.has(key)) Q.novel++;
      }
    }).observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  } catch (e) {}
  Q.esc = s => (window.CSS && CSS.escape) ? CSS.escape(s) : s.replace(/[^a-zA-Z0-9_-]/g, '\\$&');
  Q.path = function (el) {
    const parts = [];
    while (el && el.nodeType === 1 && el !== document.documentElement) {
      if (el.id) {
        const sel = '#' + Q.esc(el.id);
        try { if (document.querySelectorAll(sel).length === 1) { parts.unshift(sel); break; } } catch (e) {}
      }
      let p = el.tagName.toLowerCase();
      const par = el.parentNode;
      if (par && par.children) {
        const sib = [...par.children].filter(c => c.tagName === el.tagName);
        if (sib.length > 1) p += ':nth-of-type(' + (sib.indexOf(el) + 1) + ')';
      }
      parts.unshift(p);
      el = el.parentElement;
    }
    return parts.join(' > ');
  };
  Q.visible = function (el) {
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    if (r.right + scrollX <= 0 || r.bottom + scrollY <= 0) return false;
    let n = el, i = 0;
    while (n && n.nodeType === 1 && i < 8) {
      const cs = getComputedStyle(n);
      if (cs.visibility === 'hidden' || cs.display === 'none' || parseFloat(cs.opacity) < 0.02) return false;
      if (i > 0 && (cs.overflow === 'hidden' || cs.overflowY === 'hidden')) {
        const pr = n.getBoundingClientRect();
        if (pr.height < 1 || pr.width < 1) return false;
      }
      n = n.parentElement; i++;
    }
    return true;
  };
  Q.texto = function (el) {
    let t = (el.innerText || el.value || '').trim();
    if (!t) t = el.getAttribute('aria-label') || el.title || el.getAttribute('alt') || '';
    if (!t) { const i = el.querySelector('img[alt],svg title'); if (i) t = i.getAttribute('alt') || i.textContent || ''; }
    return (t || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  };
  Q.clickables = function () {
    const SEL = 'a[href],button,[role=button],[role=link],[role=tab],[role=menuitem],[role=switch],input[type=submit],input[type=button],input[type=image],[onclick],summary';
    const set = new Set([...document.querySelectorAll(SEL)]);
    let n = 0;
    for (const el of (document.body ? document.body.querySelectorAll('*') : [])) {
      if (++n > 6000) break;
      if (set.has(el)) continue;
      if (getComputedStyle(el).cursor === 'pointer') {
        const par = el.parentElement;
        if (par && getComputedStyle(par).cursor === 'pointer') continue;
        if (el.closest(SEL)) continue;
        set.add(el);
      }
    }
    const out = [];
    for (const el of set) {
      if (!Q.visible(el)) continue;
      if (el.disabled || el.getAttribute('aria-disabled') === 'true') continue;
      let a = el.parentElement, anidado = false;
      while (a) { if (set.has(a)) { anidado = true; break; } a = a.parentElement; }
      if (anidado) continue;
      const tag = el.tagName.toLowerCase();
      const type = (el.getAttribute('type') || '').toLowerCase();
      const form = el.closest('form');
      const submit = !!form && ((tag === 'button' && (type === '' || type === 'submit')) ||
                                (tag === 'input' && (type === 'submit' || type === 'image')));
      if (submit) continue;
      const href = tag === 'a' ? el.getAttribute('href') : null;
      let hashOk = false;
      if (href && href.length > 1 && href[0] === '#') {
        const id = decodeURIComponent(href.slice(1));
        hashOk = !!(document.getElementById(id) || document.getElementsByName(id).length);
      }
      const activo = ['aria-selected', 'aria-pressed', 'aria-current', 'aria-checked'].some(k => ['true', 'page', 'step', 'location'].includes(el.getAttribute(k)))
        || /(^|[\s_-])(active|is-active|selected|current|activo)($|[\s_-])/i.test(el.className && el.className.baseVal === undefined ? el.className : '');
      out.push({sel: Q.path(el), tag, texto: Q.texto(el), href, activo, abs: tag === 'a' ? el.href : null,
                target: el.getAttribute('target') || '', download: el.hasAttribute('download'), hashOk});
      if (out.length >= 400) break;
    }
    return out;
  };
  Q.forms = function () {
    const out = [];
    for (const f of document.forms) {
      const campos = [];
      for (const el of f.elements) {
        const tag = el.tagName.toLowerCase();
        if (!['input', 'select', 'textarea'].includes(tag)) continue;
        const type = (el.getAttribute('type') || (tag === 'input' ? 'text' : tag)).toLowerCase();
        if (['hidden', 'submit', 'button', 'image', 'reset', 'file'].includes(type)) continue;
        if (el.disabled || !Q.visible(el)) continue;
        const lab = (el.labels && el.labels[0]) ? el.labels[0].innerText : (el.getAttribute('aria-label') || '');
        campos.push({sel: Q.path(el), tag, type, name: el.name || '', id: el.id || '', ph: el.placeholder || '',
          label: (lab || '').trim().slice(0, 60), req: el.required, min: el.getAttribute('min') || '',
          max: el.getAttribute('max') || '', maxlength: el.maxLength > 0 ? el.maxLength : 0,
          ac: el.autocomplete || '', nopt: tag === 'select' ? el.options.length : 0});
      }
      if (!campos.length) continue;
      const sub = [...f.querySelectorAll('button,input[type=submit],input[type=image]')].find(b => {
        const t = (b.getAttribute('type') || '').toLowerCase();
        return (b.tagName === 'BUTTON' ? (t === '' || t === 'submit') : true) && Q.visible(b) && !b.disabled;
      });
      out.push({sel: Q.path(f), id: f.id || '', action: f.getAttribute('action') || '', role: f.getAttribute('role') || '',
        novalidate: f.noValidate, texto: (f.getAttribute('aria-label') || f.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 50),
        submitSel: sub ? Q.path(sub) : null, submitTexto: sub ? Q.texto(sub) : '', campos});
    }
    return out;
  };
  Q.estado = function (fsel) {
    let f = null; try { f = fsel ? document.querySelector(fsel) : null; } catch (e) {}
    return {inv: f ? !f.checkValidity() : false, nov: f ? f.noValidate : false, existe: !!f,
            aria: document.querySelectorAll('[aria-invalid="true"]').length,
            alertas: [...document.querySelectorAll('[role=alert],[aria-live=assertive],.error,.invalid,.is-invalid,.has-error,.field-error,.form-error,.help-block,.invalid-feedback')]
              .filter(e => Q.visible(e)).map(e => (e.innerText || '').trim()).filter(t => t).slice(0, 10),
            texto: document.body ? document.body.innerText : ''};
  };
  Q.imgsRotas = function () {
    return [...document.images].filter(i => i.complete && i.naturalWidth === 0 && (i.currentSrc || i.src) && !/\.svg(\?|$)/i.test(i.currentSrc || i.src))
      .slice(0, 20).map(i => ({sel: Q.path(i), src: i.currentSrc || i.src, alt: i.getAttribute('alt') || ''}));
  };
  Q.diseno = function () {
    const W = innerWidth, sw = document.documentElement.scrollWidth, out = [];
    for (const el of document.body.querySelectorAll('*')) {
      const cs = getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) === 0) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) continue;
      const corta = (r.left < W - 1 && r.right > W + 1) || (r.left < -1 && r.right > 1);
      if (!corta) continue;
      let a = el.parentElement, recorte = false;
      while (a && a !== document.body && a !== document.documentElement) {
        const o = getComputedStyle(a);
        if (['hidden', 'auto', 'scroll', 'clip'].includes(o.overflowX)) { recorte = true; break; }
        a = a.parentElement;
      }
      if (recorte) continue;
      out.push({sel: Q.path(el), texto: Q.texto(el), izq: Math.round(r.left), der: Math.round(r.right)});
      if (out.length >= 8) break;
    }
    return {W, sw, out};
  };
  Q.a11y = function () {
    const r = {};
    const add = (k, el) => { (r[k] = r[k] || []).push(Q.path(el)); };
    if (!document.documentElement.getAttribute('lang')) r.html_sin_lang = ['html'];
    const oculto = el => el.getAttribute('aria-hidden') === 'true' || !Q.visible(el);
    document.querySelectorAll('img').forEach(i => {
      if (!i.hasAttribute('alt') && i.getAttribute('role') !== 'presentation' && i.getAttribute('aria-hidden') !== 'true') add('img_sin_alt', i);
    });
    const nombre = el => {
      if ((el.innerText || el.textContent || '').trim()) return true;
      if ((el.getAttribute('aria-label') || '').trim() || (el.title || '').trim()) return true;
      const lb = el.getAttribute('aria-labelledby');
      if (lb && lb.split(/\s+/).some(id => { const n = document.getElementById(id); return n && (n.textContent || '').trim(); })) return true;
      if (el.tagName === 'INPUT' && (el.value || '').trim()) return true;
      if (el.querySelector('img[alt]:not([alt=""]),svg title,[aria-label]')) return true;
      return false;
    };
    document.querySelectorAll('a[href],button,[role=button]').forEach(el => { if (!oculto(el) && !nombre(el)) add('boton_o_enlace_sin_nombre', el); });
    document.querySelectorAll('input,select,textarea').forEach(el => {
      const t = (el.getAttribute('type') || '').toLowerCase();
      if (['hidden', 'submit', 'button', 'image', 'reset'].includes(t) || oculto(el)) return;
      const lbl = el.labels && [...el.labels].some(l => (l.textContent || '').trim());
      if (lbl || (el.getAttribute('aria-label') || '').trim() || el.getAttribute('aria-labelledby') || (el.title || '').trim()) return;
      add('input_sin_label', el);
    });
    return r;
  };
  Q.flet = function () { return !!document.querySelector('flt-glass-pane, flutter-view, flt-scene-host'); };
  Q.fletItems = function () {
    const out = [];
    document.querySelectorAll('flt-semantics').forEach(el => {
      const role = el.getAttribute('role') || '';
      const lab = (el.getAttribute('aria-label') || el.innerText || '').trim();
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return;
      if (['button', 'link', 'tab', 'menuitem', 'checkbox', 'switch', 'radio'].includes(role) || el.getAttribute('flt-tappable') !== null)
        out.push({texto: lab.slice(0, 60), role, x: r.x + r.width / 2, y: r.y + r.height / 2});
    });
    return out;
  };
})();
"""


# --------------------------------------------------------------------------- sensores de red/consola
class Sensor:
    def __init__(self, page, origen):
        self.page, self.origen = page, origen
        self.reset()
        page.on("console", self._console)
        page.on("pageerror", lambda e: self.errores_js.append(str(e)[:300]))
        page.on("response", self._response)
        page.on("request", self._request)
        page.on("requestfailed", self._failed)
        page.on("dialog", self._dialog)
        page.on("popup", self._popup)

    def reset(self):
        self.consola, self.errores_js, self.resp, self.reqs, self.fallos_red, self.dialogos = [], [], [], [], [], []
        self.popups = 0

    def propio(self, url):
        return urlparse(url).netloc == self.origen

    def _console(self, m):
        try:
            if m.type == "error" and not m.text.startswith("Failed to load resource"):
                self.consola.append(m.text[:300])
        except Exception:
            pass

    def _response(self, r):
        try:
            rt = r.request.resource_type
            if r.status >= 400 and rt != "document":
                self.resp.append({"url": r.url, "status": r.status, "rt": rt, "m": r.request.method})
        except Exception:
            pass

    def _request(self, r):
        try:
            post = r.post_data
        except Exception:
            post = None
        self.reqs.append({"m": r.method, "url": r.url, "rt": r.resource_type, "post": post, "nav": r.is_navigation_request()})

    def _failed(self, r):
        try:
            err = r.failure or ""
        except Exception:
            err = ""
        if "ABORTED" not in err.upper():
            self.fallos_red.append({"url": r.url, "err": err})

    def _dialog(self, d):
        self.dialogos.append((d.type, d.message))
        try:
            d.accept()
        except Exception:
            pass

    def _popup(self, p):
        self.popups += 1
        try:
            p.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- informe
class Informe:
    def __init__(self, salida: Path):
        self.salida = salida
        (salida / "capturas").mkdir(parents=True, exist_ok=True)
        self.fallos, self.avisos, self.limitaciones = [], [], []
        self.vistos = {}
        self.acciones = 0
        self.n_capt = 0

    def add(self, tipo, cat, grav, pagina, elemento, pasos, esperado, ocurrio, page=None, selector_marcar=None):
        clave = (cat, elemento.get("selector", ""), (ocurrio or "").split(" (")[0][:100])
        if clave in self.vistos:
            f = self.vistos[clave]
            if pagina and pagina != f["pagina"] and pagina not in f["tambien_en"]:
                f["tambien_en"].append(pagina)
            return f
        lista = self.fallos if tipo == "fallo" else self.avisos
        ident = ("F" if tipo == "fallo" else "A") + f"{len(lista) + 1:03d}"
        captura = None
        if page is not None and (tipo == "fallo" or self.n_capt < 40):
            try:
                if selector_marcar:
                    page.evaluate("(s)=>{const e=document.querySelector(s); if(e){e.style.outline='3px solid #e53e3e'; e.style.outlineOffset='2px';}}", selector_marcar)
                ruta = self.salida / "capturas" / f"{ident}.png"
                page.screenshot(path=str(ruta))
                captura = f"capturas/{ident}.png"
                self.n_capt += 1
            except Exception:
                captura = None
        f = {"id": ident, "tipo": tipo, "categoria": cat, "gravedad": grav, "pagina": pagina, "elemento": elemento,
             "pasos": pasos, "esperado": esperado, "ocurrio": ocurrio, "captura": captura, "tambien_en": []}
        lista.append(f)
        self.vistos[clave] = f
        return f


# --------------------------------------------------------------------------- probador
class QA:
    def __init__(self, pw, args):
        self.a = args
        self.base = args.url.rstrip("/")
        pu = urlparse(self.base)
        self.origen = pu.netloc
        self.salida = Path(args.salida)
        self.inf = Informe(self.salida)
        self.anchos = [int(x) for x in args.anchos.split(",") if x.strip()]
        self.ancho_main = max(self.anchos)
        self.browser = pw.chromium.launch(headless=True)
        self.local = pu.hostname in ("localhost", "127.0.0.1", "::1")
        kw = dict(viewport={"width": self.ancho_main, "height": 900}, ignore_https_errors=self.local, user_agent=UA, locale="es-ES")
        if args.estado:
            kw["storage_state"] = args.estado
        self.ctx = self.browser.new_context(**kw)
        self.ctx.add_init_script(JS_HELPERS)
        self.ctx.set_default_timeout(8000)
        self.page = self.ctx.new_page()
        self.s = Sensor(self.page, self.origen)
        self.pw = pw
        self.paginas = {}   # url -> datos de la visita
        self.enlaces = {}   # href -> [ {pagina,texto,sel} ]
        self.t0 = time.time()
        self.clic_vistos, self.form_vistos = set(), set()
        self.flet_global = False

    # ----- utilidades
    def url_abs(self, r):
        return urljoin(self.base + "/", r.lstrip("/")) if not r.startswith("http") else r

    def propio(self, url):
        return urlparse(url).netloc == self.origen

    def quedan(self):
        return self.inf.acciones < self.a.max_acciones

    def cargar(self, url):
        try:
            r = self.page.goto(url, wait_until="load", timeout=25000)
        except PWError as e:
            return None, str(e)
        self.page.wait_for_timeout(350)
        return r, None

    def norm_url(self, u):
        u = urldefrag(u)[0]
        return u[:-1] if u.endswith("#") else u

    def ev(self, js, arg=None, defecto=None):
        try:
            return self.page.evaluate(js, arg) if arg is not None else self.page.evaluate(js)
        except PWError:
            return defecto

    # ----- 1. rastreo + comprobaciones pasivas
    def rastrear(self, inicio):
        cola = [self.url_abs(r) for r in inicio]
        vistos = set()
        while cola and len(self.paginas) < self.a.max_paginas:
            url = self.norm_url(cola.pop(0))
            if url in vistos:
                continue
            vistos.add(url)
            v = self.visitar(url)
            if v is None:
                continue
            self.paginas[url] = v
            for e in v["enlaces"]:
                href = self.norm_url(e["href"])
                if not href.startswith("http"):
                    continue
                self.enlaces.setdefault(href, []).append({"pagina": url, "texto": e["texto"], "sel": e["sel"]})
                if self.propio(href) and href not in vistos and href not in cola:
                    ext = os.path.splitext(urlparse(href).path)[1].lower()
                    if ext not in EXT_ARCHIVO:
                        cola.append(href)

    def visitar(self, url):
        p, s = self.page, self.s
        s.reset()
        t = time.time()
        r, err = self.cargar(url)
        if r is None:
            if "Download is starting" in (err or ""):
                return None
            self.inf.add("fallo", "pagina_no_carga", "alta", url, {"selector": "(página)", "texto": url},
                         [f"Abre {url}"], "La página carga", f"No carga: {limpiar((err or '')[:160])}")
            return None
        status = r.status
        ctype = (r.headers or {}).get("content-type", "")
        if status >= 400:
            return None  # lo cubre la comprobación de enlaces
        if "html" not in ctype.lower():
            return None
        # scroll suave para disparar lazy-load y comprobar imagenes
        flet = bool(self.ev("window.__qa && __qa.flet()", defecto=False))
        if not flet:
            h = self.ev("document.documentElement.scrollHeight", defecto=0) or 0
            for k in range(1, 5):
                self.ev(f"window.scrollTo(0,{int(h * k / 4)})")
                p.wait_for_timeout(120)
            self.ev("window.scrollTo(0,0)")
            p.wait_for_timeout(250)
        v = {"url": url, "status": status, "flet": flet, "clicks": [], "forms": [], "enlaces": []}
        tim = self.ev("(()=>{const n=performance.getEntriesByType('navigation')[0]; return n?{dcl:n.domContentLoadedEventEnd,load:n.loadEventEnd}:null})()")
        v["tiempos"] = tim
        # --- errores de la carga
        self.reportar_errores_carga(url, s)
        # --- imagenes rotas
        if not flet:
            for im in self.ev("__qa.imgsRotas()", defecto=[]) or []:
                self.inf.add("fallo", "imagen_rota", "media", url, {"selector": im["sel"], "texto": f"img src={limpiar(im['src'])} alt={im['alt']}"},
                             [f"Abre {url}", "Desplázate por la página hasta ver la imagen"], "La imagen se muestra",
                             "La imagen no carga (naturalWidth = 0)", page=p, selector_marcar=im["sel"])
        # --- velocidad
        if tim and (tim.get("load", 0) > 3000 or tim.get("dcl", 0) > 3000):
            self.inf.add("aviso", "velocidad", "media", url, {"selector": "(página)", "texto": url}, [f"Abre {url}"],
                         "Carga en menos de 3 s",
                         f"domcontentloaded {tim.get('dcl', 0) / 1000:.1f} s, load {tim.get('load', 0) / 1000:.1f} s")
        # --- accesibilidad
        self.accesibilidad(url, flet)
        # --- enlaces y clicables
        v["enlaces"] = self.ev("[...document.querySelectorAll('a[href]')].slice(0,500).map(a=>({href:a.href,texto:__qa.texto(a),sel:__qa.path(a)}))", defecto=[]) or []
        if flet:
            self.flet_global = True
            n = self.activar_semantica()
            v["flet_nodos"] = n
            v["clicks"] = self.ev("__qa.fletItems()", defecto=[]) or []
            if not v["clicks"]:
                self.inf.limitaciones.append(f"Flet sin semántica en {url}: no se pueden explorar botones")
                self.inf.add("aviso", "flet_sin_semantica", "alta", url, {"selector": "flt-glass-pane", "texto": "Flet/Flutter web"},
                             [f"Abre {url}"], "Capa de semántica activable para poder explorar los botones",
                             "Flet sin semántica: no se pueden explorar botones (0 fallos aquí NO significa que funcione)")
        else:
            v["clicks"] = self.ev("__qa.clickables()", defecto=[]) or []
            v["forms"] = self.ev("__qa.forms()", defecto=[]) or []
        return v

    def reportar_errores_carga(self, url, s):
        pasos = [f"Abre {url}", "Espera a que cargue y mira la consola/red del navegador"]
        for e in s.errores_js:
            self.inf.add("fallo", "error_js", "alta", url, {"selector": "(página)", "texto": limpiar(e[:120])}, pasos,
                         "Sin excepciones JS al cargar", f"Excepción JS: {limpiar(e)}", page=self.page)
        for e in s.consola:
            self.inf.add("fallo", "error_consola", "media", url, {"selector": "(consola)", "texto": limpiar(e[:120])}, pasos,
                         "Consola sin errores", f"console.error: {limpiar(e)}", page=self.page)
        self.clasificar_resp(url, s, pasos, "carga")
        for f in s.fallos_red:
            if self.propio(f["url"]):
                self.inf.add("fallo", "recurso_falla", "media", url, {"selector": limpiar(f["url"]), "texto": "petición fallida"}, pasos,
                             "El recurso se descarga", f"Petición fallida: {limpiar(f['err'])}")
            else:
                self.inf.add("aviso", "recurso_externo_falla", "baja", url, {"selector": limpiar(f["url"]), "texto": "recurso externo"}, pasos,
                             "El recurso se descarga", f"Petición fallida: {limpiar(f['err'])}")

    def clasificar_resp(self, url, s, pasos, contexto, ignorar4xx=False, elemento=None):
        for r in s.resp:
            el = elemento or {"selector": limpiar(r["url"]), "texto": f"{r['m']} {r['rt']}"}
            if r["status"] >= 500:
                if self.propio(r["url"]):
                    self.inf.add("fallo", "http_5xx", "alta", url, el, pasos, "Respuesta correcta (sin error 5xx)",
                                 f"{r['m']} {limpiar(r['url'])} devolvió HTTP {r['status']}", page=self.page)
                else:
                    self.inf.add("aviso", "http_5xx_externo", "baja", url, {"selector": limpiar(r["url"]), "texto": "recurso externo"}, pasos,
                                 "Respuesta correcta", f"HTTP {r['status']} en recurso externo")
            elif r["status"] >= 400 and self.propio(r["url"]) and not ignorar4xx:
                if "favicon" in r["url"]:
                    self.inf.add("aviso", "favicon", "baja", url, {"selector": limpiar(r["url"]), "texto": "favicon"}, pasos,
                                 "Favicon disponible", f"HTTP {r['status']}")
                else:
                    self.inf.add("fallo", "recurso_4xx", "media", url, el, pasos, "El recurso propio responde 2xx/3xx",
                                 f"{r['m']} {limpiar(r['url'])} devolvió HTTP {r['status']}", page=self.page)

    def accesibilidad(self, url, flet):
        if flet:
            return
        axe = self.axe_local()
        if axe:
            try:
                self.page.add_script_tag(content=axe)
                res = self.page.evaluate("async()=>{const r=await axe.run(); return r.violations.map(v=>({id:v.id,impact:v.impact,help:v.help,n:v.nodes.length,t:v.nodes.slice(0,3).map(n=>n.target.join(' '))}))}")
                for vio in res:
                    if vio["impact"] in ("critical", "serious", "moderate"):
                        self.inf.add("aviso", "accesibilidad", "media" if vio["impact"] != "moderate" else "baja", url,
                                     {"selector": "; ".join(vio["t"]), "texto": f"axe: {vio['id']}"}, [f"Abre {url}", "Pasa axe-core"],
                                     "Sin violaciones de accesibilidad", f"{vio['help']} ({vio['n']} elementos)")
                return
            except PWError:
                pass
        r = self.ev("__qa.a11y()", defecto={}) or {}
        textos = {"html_sin_lang": ("Falta el atributo lang en <html>", "<html lang=\"es\">"),
                  "img_sin_alt": ("Imágenes sin atributo alt", "Todas las imágenes con alt"),
                  "boton_o_enlace_sin_nombre": ("Botones/enlaces sin nombre accesible", "Texto, aria-label o title"),
                  "input_sin_label": ("Campos sin etiqueta (label/aria-label)", "Cada campo con su label")}
        for k, sels in r.items():
            t, esp = textos.get(k, (k, ""))
            self.inf.add("aviso", "accesibilidad", "media" if k != "html_sin_lang" else "baja", url,
                         {"selector": "; ".join(sels[:5]), "texto": k}, [f"Abre {url}", "Revisa el DOM (comprobación propia, sin axe-core)"],
                         esp, f"{t}: {len(sels)} (ej. {', '.join(sels[:3])})")

    def axe_local(self):
        if hasattr(self, "_axe"):
            return self._axe
        cand = [os.environ.get("QA_AXE_PATH", ""), str(Path(__file__).parent / "axe.min.js"), "node_modules/axe-core/axe.min.js"]
        self._axe = None
        for c in cand:
            if c and Path(c).is_file():
                self._axe = Path(c).read_text(encoding="utf-8", errors="ignore")
                break
        return self._axe

    def activar_semantica(self):
        p = self.page
        self.ev("(()=>{const b=document.querySelector('flt-semantics-placeholder'); if(b){b.click();return 1} return 0})()")
        try:
            b = p.get_by_role("button", name=re.compile("accessib|accesibilidad", re.I))
            if b.count():
                b.first.dispatch_event("click")
        except PWError:
            pass
        p.wait_for_timeout(1200)
        return self.ev("document.querySelectorAll('flt-semantics').length", defecto=0)

    # ----- 1b. comprobación de enlaces
    def comprobar_enlaces(self):
        rq = self.pw.request.new_context(user_agent=UA, ignore_https_errors=self.local)
        hechos = 0
        for href, orig in list(self.enlaces.items()):
            if hechos >= self.a.max_enlaces:
                self.inf.limitaciones.append(f"Se comprobaron {hechos} enlaces (tope --max-enlaces).")
                break
            hechos += 1
            self.inf.acciones += 1
            st, err = None, None
            try:
                r = rq.head(href, timeout=7000)
                st = r.status
                if st >= 400:
                    r = rq.get(href, timeout=7000)
                    st = r.status
            except PWError as e:
                try:
                    r = rq.get(href, timeout=7000)
                    st = r.status
                except PWError as e2:
                    err = str(e2).split("\n")[0][:160]
            interno = self.propio(href)
            o = orig[0]
            pasos = [f"Abre {o['pagina']}", f"Localiza el enlace «{o['texto']}» ({o['sel']})", "Púlsalo"]
            el = {"selector": o["sel"], "texto": o["texto"], "href": limpiar(href)}
            malo = err is not None or (st is not None and st >= 400)
            if not malo:
                continue
            ocurrio = f"HTTP {st}" if st else f"No resuelve: {limpiar(err)}"
            if not interno and (st in BLOQUEO_BOT or st is None):
                self.inf.add("aviso", "enlace_externo_dudoso", "baja", o["pagina"], el, pasos, "El enlace abre la página destino",
                             f"{ocurrio} (puede ser bloqueo anti-bot o red; verificar a mano)")
                continue
            f = self.inf.add("fallo", "enlace_roto", "alta" if interno else "media", o["pagina"], el, pasos,
                             "El enlace lleva a una página existente (HTTP < 400)", f"{ocurrio} → {limpiar(href)}")
            f["_pendiente_captura"] = True
        rq.dispose()
        # capturas de enlaces rotos (resaltados en la página origen)
        n = 0
        for f in self.inf.fallos:
            if f.pop("_pendiente_captura", False) and n < 15:
                n += 1
                r, _ = self.cargar(f["pagina"])
                if r is not None:
                    try:
                        self.page.evaluate("(s)=>{const e=document.querySelector(s); if(e){e.scrollIntoView({block:'center'}); e.style.outline='3px solid #e53e3e';}}", f["elemento"]["selector"])
                        ruta = self.salida / "capturas" / f"{f['id']}.png"
                        self.page.screenshot(path=str(ruta))
                        f["captura"] = f"capturas/{f['id']}.png"
                    except PWError:
                        pass

    # ----- 4. rutas privadas
    def probar_privadas(self, rutas):
        ctx = self.browser.new_context(viewport={"width": self.ancho_main, "height": 900}, user_agent=UA, ignore_https_errors=self.local)
        pg = ctx.new_page()
        pg.on("dialog", lambda d: d.accept())
        for r in rutas:
            url = self.url_abs(r)
            self.inf.acciones += 1
            pasos = ["Abre una ventana nueva SIN iniciar sesión", f"Ve directamente a {url}"]
            el = {"selector": "(ruta privada)", "texto": r}
            try:
                resp = pg.goto(url, wait_until="load", timeout=20000)
                pg.wait_for_timeout(900)
            except PWError as e:
                self.inf.add("aviso", "privada_no_comprobada", "media", url, el, pasos, "Responde", f"No se pudo abrir: {limpiar(str(e)[:120])}")
                continue
            st = resp.status if resp else 0
            final = pg.url
            redirigida = urlparse(final).path.rstrip("/") != urlparse(url).path.rstrip("/")
            if redirigida or st in (401, 403):
                continue
            if st == 404:
                self.inf.add("aviso", "privada_no_existe", "media", url, el, pasos, "La ruta existe y pide login", "La ruta devuelve 404")
                continue
            if st >= 500:
                self.inf.add("fallo", "http_5xx", "alta", url, el, pasos, "Redirige a login", f"HTTP {st}")
                continue
            info = pg.evaluate("""()=>{const t=[document.title,...[...document.querySelectorAll('h1,h2,form,button,[role=heading]')].map(e=>e.innerText||'')].join(' ');
                return {pw: !!document.querySelector('input[type=password]'), zona: t.slice(0,600)}}""")
            if info["pw"] or LOGIN_RE.search(info["zona"]):
                continue
            try:
                ruta_png = self.salida / "capturas" / "privada_tmp.png"
                pg.screenshot(path=str(ruta_png))
            except PWError:
                pass
            f = self.inf.add("fallo", "privada_expuesta", "alta", url, el, pasos,
                             "Redirige al login (o responde 401/403) cuando no hay sesión",
                             f"HTTP {st} y se muestra contenido sin pedir login (URL final {limpiar(final)})")
            if not f.get("captura"):
                dest = self.salida / "capturas" / f"{f['id']}.png"
                try:
                    pg.screenshot(path=str(dest))
                    f["captura"] = f"capturas/{f['id']}.png"
                except PWError:
                    pass
        try:
            (self.salida / "capturas" / "privada_tmp.png").unlink()
        except OSError:
            pass
        ctx.close()

    # ----- 8. diseño medible
    def diseno(self):
        for url, v in self.paginas.items():
            if v["flet"]:
                continue
            for w in self.anchos:
                self.page.set_viewport_size({"width": w, "height": 900})
                r, _ = self.cargar(url)
                if r is None:
                    continue
                self.page.wait_for_timeout(300)
                d = self.ev("__qa.diseno()")
                if not d:
                    continue
                pasos = [f"Abre {url} con la ventana a {w}px de ancho", "Mira si hay barra de scroll horizontal o elementos cortados"]
                if d["sw"] > d["W"] + 1:
                    self.inf.add("aviso", "diseno_scroll_horizontal", "media", url, {"selector": "html", "texto": f"ancho {w}px"}, pasos,
                                 "Sin scroll horizontal", f"scrollWidth {d['sw']} > ancho de ventana {d['W']} (a {w}px)", page=self.page)
                if d["out"]:
                    o = d["out"][0]
                    lista = "; ".join(f"{x['sel']} [{x['izq']}..{x['der']}]" for x in d["out"][:5])
                    self.inf.add("aviso", "diseno_desborde", "media", url, {"selector": o["sel"], "texto": o["texto"]}, pasos,
                                 "Todo el contenido dentro de la ventana", f"A {w}px hay elementos cortados por el borde: {lista}",
                                 page=self.page, selector_marcar=o["sel"])
        self.page.set_viewport_size({"width": self.ancho_main, "height": 900})

    # ----- 2. botones muertos
    def probar_clicks(self):
        for url, v in self.paginas.items():
            destructivos = []
            for it in v["clicks"]:
                if not self.quedan():
                    return
                flet = v["flet"]
                texto = it.get("texto", "")
                if flet:
                    clave = ("flet", url, texto, it.get("role"))
                else:
                    clave = (it["sel"], texto, it["tag"])
                if clave in self.clic_vistos:
                    continue
                self.clic_vistos.add(clave)
                href = it.get("href")
                if href:
                    if re.match(r"(?i)^(mailto|tel|sms):", href):
                        continue
                    if it.get("download") or (not href.startswith("#") and not href.lower().startswith("javascript:")):
                        continue  # enlace "de verdad": lo cubre la comprobación de enlaces
                    if it.get("hashOk"):
                        self.inf.acciones += 1
                        continue
                if DESTRUCTIVO.search(texto) and not self.a.peligrosos:
                    destructivos.append(it)
                    continue
                self.inf.acciones += 1
                try:
                    self.probar_click(url, it, flet)
                except PWError as e:
                    self.inf.add("aviso", "no_pulsable", "baja", url, {"selector": it.get("sel", texto), "texto": texto},
                                 [f"Abre {url}", f"Pulsa «{texto}»"], "Se puede pulsar", f"Error de la prueba: {limpiar(str(e)[:120])}")
            if destructivos:
                lista = ", ".join(f"«{d['texto']}»" for d in destructivos[:8])
                self.inf.add("aviso", "destructivo_no_pulsado", "baja", url, {"selector": "; ".join(d.get("sel", "") for d in destructivos[:5]), "texto": lista},
                             [f"Abre {url}"], "Revisar a mano (acciones destructivas)",
                             f"{len(destructivos)} botones destructivos NO se han pulsado (usa --peligrosos para probarlos): {lista}")

    def probar_click(self, url, it, flet):
        p, s = self.page, self.s
        texto = it.get("texto", "")
        sel = it.get("sel", "")
        desc = f"«{texto}»" + (f" ({sel})" if sel else "")
        pasos = [f"Abre {url}", f"Pulsa el elemento {desc}"]
        elemento = {"selector": sel or f"flt-semantics[{texto}]", "texto": texto}
        r, err = self.cargar(url)
        if r is None:
            return
        loc = None
        if flet:
            self.activar_semantica()
            cand = [x for x in (self.ev("__qa.fletItems()", defecto=[]) or []) if x["texto"] == texto and x["role"] == it.get("role")]
            if not cand:
                return
            xy = cand[0]
        else:
            loc = p.locator(sel).first
            if loc.count() == 0:
                return
            try:
                loc.scroll_into_view_if_needed(timeout=2500)
            except PWError:
                pass
        # linea base (ruido de animaciones)
        shot0 = None
        if flet:
            shot0 = hashlib.md5(p.screenshot()).hexdigest()
        # el observador aprende 0,5 s qué nodos mutan solos (animaciones) y los ignora después
        if self.ev("(()=>{__qa.base=true; return 1})()") is None:
            return
        p.wait_for_timeout(500)
        b0 = self.ev("(()=>{__qa.base=false; __qa.novel=0; return {m:__qa.mut,y:scrollY,x:scrollX,ae:document.activeElement?__qa.path(document.activeElement):''}})()", defecto=None)
        if b0 is None:
            return
        s.reset()
        url0 = self.norm_url(p.url)
        try:
            if flet:
                p.mouse.click(xy["x"], xy["y"])
            else:
                loc.click(timeout=3000, no_wait_after=True)
        except PWError as e:
            self.inf.add("aviso", "no_pulsable", "baja", url, elemento, pasos, "El elemento visible se puede pulsar",
                         f"No se pudo pulsar (¿tapado por otro elemento?): {limpiar(str(e).splitlines()[0][:120])}", page=p)
            return
        efecto = None
        t = time.time()
        while time.time() - t < 1.5:
            p.wait_for_timeout(100)
            if self.norm_url(p.url) != url0:
                efecto = "cambio de URL"
            elif s.dialogos:
                efecto = "diálogo"
            elif s.popups:
                efecto = "pestaña nueva"
            elif [q for q in s.reqs if "favicon" not in q["url"]]:
                efecto = "petición de red"
            elif s.errores_js:
                efecto = "excepción JS"
            else:
                cur = self.ev("({n:__qa.novel,y:scrollY,x:scrollX,ae:document.activeElement?__qa.path(document.activeElement):''})", defecto="nav")
                if cur == "nav":
                    efecto = "navegación"
                else:
                    if cur["n"] > 0:
                        efecto = "cambio del DOM"
                    elif abs(cur["y"] - b0["y"]) > 2 or abs(cur["x"] - b0["x"]) > 2:
                        efecto = "scroll"
                    elif cur["ae"] and cur["ae"] != b0["ae"] and cur["ae"] != sel and cur["ae"] not in ("body",):
                        efecto = "cambio de foco"
            if efecto:
                break
        if not efecto and flet and shot0:
            if hashlib.md5(p.screenshot()).hexdigest() != shot0:
                efecto = "cambio visual (captura)"
        # ---- veredicto
        for e in s.errores_js:
            self.inf.add("fallo", "error_js", "alta", url, elemento, pasos, "La acción funciona sin excepciones JS",
                         f"Excepción JS al pulsar: {limpiar(e)}", page=p, selector_marcar=None if flet else sel)
        for e in s.consola:
            self.inf.add("fallo", "error_consola", "media", url, elemento, pasos, "Sin errores de consola al pulsar",
                         f"console.error: {limpiar(e)}", page=p)
        self.clasificar_resp(url, s, pasos, "click", elemento=elemento)
        if not efecto and not s.errores_js and it.get("activo"):
            self.inf.add("aviso", "sin_efecto_estado_activo", "baja", url, elemento, pasos,
                         "Normal si ya es la opción activa; si no, el botón no hace nada",
                         "Sin efecto al pulsarlo, pero está marcado como activo/seleccionado (aria-selected/current o clase active)",
                         page=p, selector_marcar=None if flet else sel)
        elif not efecto and not s.errores_js:
            self.inf.add("fallo", "boton_muerto", "media", url, elemento, pasos,
                         "Algún efecto visible: cambio de URL, petición, cambio de la página, diálogo, pestaña, foco o scroll",
                         "Sin ningún efecto en 1,5 s", page=p, selector_marcar=None if flet else sel)

    # ----- 3. formularios
    def valor_valido(self, c):
        t, n = c["type"], " ".join([c["name"], c["id"], c["ph"], c["label"], c["ac"]]).lower()
        if t == "email" or re.search(r"e-?mail|correo", n):
            return "qa.test@example.com"
        if t == "tel" or re.search(r"tel[eé]f|phone|m[oó]vil|movil", n):
            return "600123456"
        if t == "number":
            v = int(float(c["min"])) if c["min"] not in ("", None) else 3
            if c["max"] not in ("", None) and v > float(c["max"]):
                v = int(float(c["max"]))
            return str(max(v, int(float(c["min"]))) if c["min"] not in ("", None) else v)
        if t == "date":
            return c["min"] or "2027-01-15"
        if t == "time":
            return "10:30"
        if t == "datetime-local":
            return "2027-01-15T10:30"
        if t == "month":
            return "2027-01"
        if t == "url":
            return "https://example.com"
        if t == "password":
            return "Qa-Test-1234!"
        if t == "textarea":
            return "Mensaje de prueba generado por el QA automático. Se puede ignorar."
        if re.search(r"apell|surname|last", n):
            return "Pérez Gómez"
        if re.search(r"empresa|company", n):
            return "Empresa Prueba SL"
        if re.search(r"nombre|name", n):
            return "Ana García"
        if re.search(r"dni|nif|nie", n):
            return "12345678Z"
        if re.search(r"postal|zip|\bcp\b", n):
            return "28001"
        if re.search(r"ciudad|city|localidad|poblaci", n):
            return "Madrid"
        if re.search(r"direcci|address|calle", n):
            return "Calle Mayor 1"
        if re.search(r"asunto|subject|t[ií]tulo|title", n):
            return "Consulta de prueba QA"
        if re.search(r"cantidad|unidades|qty|edad|age", n):
            return "3"
        return "Texto de prueba QA"

    def plan_campos(self, fm, modo):
        """Devuelve lista de (campo, accion, valor, descripcion)."""
        plan, radios = [], set()
        for c in fm["campos"]:
            t = c["type"]
            nm = c["label"] or c["name"] or c["id"] or c["ph"] or t
            if modo == "vacio":
                continue
            if t == "checkbox":
                if c["req"] or re.search(r"acepto|terms|condicion|privacidad|consent|legal", (c["name"] + c["label"]).lower()):
                    plan.append((c, "check", True, f"{nm}: marcado"))
                continue
            if t == "radio":
                if c["name"] not in radios:
                    radios.add(c["name"])
                    plan.append((c, "check", True, f"{nm}: marcado"))
                continue
            if c["tag"] == "select":
                plan.append((c, "select", 1 if c["nopt"] > 1 else 0, f"{nm}: 2.ª opción"))
                continue
            es_email = t == "email" or re.search(r"e-?mail|correo", (c["name"] + c["id"] + c["ph"]).lower())
            val, desc = self.valor_valido(c), None
            if modo == "inv_email" and es_email:
                val = "correo-mal"
            elif modo == "inv_num" and t in ("number",):
                val = "-5"
            elif modo == "inv_num" and t == "tel":
                val = "abc"
            elif modo == "largo" and t in ("text", "textarea", "search") and not es_email:
                val = "A" * 5000
                desc = f"{nm}: 5000 caracteres «A»"
            elif modo == "xss1" and t in ("text", "textarea", "search") and not es_email:
                val = "<script>alert(1)</script>"
            elif modo == "xss2" and t in ("text", "textarea", "search") and not es_email:
                val = "<img src=x onerror=alert(1)>"
            if c["maxlength"] and modo not in ("largo",) and len(val) > c["maxlength"]:
                val = val[: c["maxlength"]]
            if desc is None:
                shown = "(contraseña de prueba)" if t == "password" else f"«{val}»"
                desc = f"{nm}: {shown}"
            plan.append((c, "fill", val, desc))
        return plan

    def aplicable(self, fm, modo):
        tipos = [c["type"] for c in fm["campos"]]
        nombres = " ".join(c["name"] + c["id"] + c["ph"] for c in fm["campos"]).lower()
        if modo == "inv_email":
            return "email" in tipos or re.search(r"e-?mail|correo", nombres)
        if modo == "inv_num":
            return "number" in tipos or "tel" in tipos
        if modo in ("largo", "xss1", "xss2"):
            return any(t in ("text", "textarea", "search") for t in tipos)
        return True

    def probar_forms(self):
        for url, v in self.paginas.items():
            for fm in v["forms"]:
                textlike = [c for c in fm["campos"] if c["type"] in TEXTLIKE]
                if not textlike:
                    continue
                if fm["role"] == "search" or (len(fm["campos"]) == 1 and (textlike[0]["type"] == "search" or re.fullmatch(r"(?i)q|s|search|query|buscar|busqueda", textlike[0]["name"] or "-"))):
                    continue
                if re.search(r"(?i)card|tarjeta|cvv|cvc|iban|cc-", " ".join(c["name"] + c["ac"] for c in fm["campos"])) and not self.a.peligrosos:
                    self.inf.add("aviso", "formulario_pago_no_probado", "baja", url, {"selector": fm["sel"], "texto": fm["texto"]}, [f"Abre {url}"],
                                 "Revisar a mano", "Formulario de pago/tarjeta no probado (usa --peligrosos para forzarlo)")
                    continue
                if DESTRUCTIVO.search(fm["submitTexto"] or "") and not self.a.peligrosos:
                    self.inf.add("aviso", "destructivo_no_pulsado", "baja", url, {"selector": fm["sel"], "texto": fm["submitTexto"]}, [f"Abre {url}"],
                                 "Revisar a mano", f"Formulario con envío «{fm['submitTexto']}» no probado (usa --peligrosos)")
                    continue
                clave = (fm["sel"], fm["action"], tuple(c["name"] for c in fm["campos"]))
                if clave in self.form_vistos:
                    continue
                self.form_vistos.add(clave)
                for modo in ("vacio", "valido", "inv_email", "inv_num", "largo", "xss1", "xss2", "doble"):
                    if not self.quedan():
                        return
                    if not self.aplicable(fm, modo):
                        continue
                    self.inf.acciones += 1
                    try:
                        self.probar_form(url, fm, modo)
                    except PWError as e:
                        self.inf.add("aviso", "form_no_probado", "baja", url, {"selector": fm["sel"], "texto": fm["texto"]},
                                     [f"Abre {url}"], "Se puede probar", f"Error de la prueba ({modo}): {limpiar(str(e).splitlines()[0][:120])}")

    def probar_form(self, url, fm, modo):
        p, s = self.page, self.s
        r, _ = self.cargar(url)
        if r is None:
            return
        plan = self.plan_campos(fm, modo)
        hechos = []
        for c, accion, val, desc in plan:
            loc = p.locator(c["sel"]).first
            try:
                if accion == "check":
                    loc.check(timeout=2000, force=True)
                elif accion == "select":
                    loc.select_option(index=val, timeout=2000)
                else:
                    loc.fill(val, timeout=3000)
                hechos.append(desc)
            except PWError:
                pass
        antes = self.ev("(s)=>__qa.estado(s)", fm["sel"], defecto={"texto": "", "aria": 0})
        s.reset()
        doble = modo == "doble"
        sub = fm["submitSel"]
        boton = f"«{fm['submitTexto']}»" if fm["submitTexto"] else "el botón de enviar"
        try:
            if sub:
                loc = p.locator(sub).first
                try:
                    loc.scroll_into_view_if_needed(timeout=2000)
                except PWError:
                    pass
                if doble:
                    loc.click(click_count=2, delay=0, timeout=3000, no_wait_after=True)
                else:
                    loc.click(timeout=3000, no_wait_after=True)
            else:
                for _ in range(2 if doble else 1):
                    p.evaluate("(s)=>{const f=document.querySelector(s); f.requestSubmit?f.requestSubmit():f.submit()}", fm["sel"])
        except PWError as e:
            self.inf.add("aviso", "no_pulsable", "baja", url, {"selector": fm["sel"], "texto": fm["texto"]}, [f"Abre {url}"],
                         "Se puede enviar", f"No se pudo pulsar el envío: {limpiar(str(e).splitlines()[0][:120])}")
            return
        p.wait_for_timeout(1100)
        try:
            p.wait_for_load_state("load", timeout=4000)
        except PWError:
            pass
        despues = self.ev("(s)=>__qa.estado(s)", fm["sel"], defecto=None)
        if despues is None:
            p.wait_for_timeout(500)
            despues = self.ev("(s)=>__qa.estado(s)", fm["sel"], defecto={"texto": "", "aria": 0, "inv": False, "nov": False})
        # ---- analisis
        l_antes = set(l.strip() for l in antes.get("texto", "").splitlines() if l.strip())
        nuevas = [l.strip() for l in despues.get("texto", "").splitlines() if l.strip() and l.strip() not in l_antes]
        bloqueado = bool(despues.get("inv")) and not despues.get("nov") and despues.get("existe", False)
        alertas_nuevas = [t for t in despues.get("alertas", []) if t not in antes.get("alertas", []) and not OK_RE.search(t)]
        err_visible = (bloqueado or despues.get("aria", 0) > antes.get("aria", 0) or bool(alertas_nuevas)
                       or any(ERR_RE.search(l) for l in nuevas))
        envios = [q for q in s.reqs if q["m"] != "GET"]
        navs = [q for q in s.reqs if q["nav"] and q["rt"] == "document"]
        aceptado = bool(envios) or bool(navs) or any(OK_RE.search(l) for l in nuevas)
        elemento = {"selector": fm["sel"], "texto": fm["texto"] or fm["id"]}
        rellenado = "; ".join(hechos) if hechos else "(sin rellenar nada)"
        nom_modo = {"vacio": "con todos los campos vacíos", "valido": "con datos válidos", "inv_email": "con un correo inválido",
                    "inv_num": "con número negativo / texto en campo numérico", "largo": "con textos de 5000 caracteres",
                    "xss1": "con <script>alert(1)</script>", "xss2": "con <img src=x onerror=alert(1)>", "doble": "con datos válidos y doble clic rápido"}[modo]
        pasos = [f"Abre {url}", f"En el formulario {fm['sel']}: {rellenado}",
                 f"Pulsa {boton}" + (" dos veces seguidas muy rápido (doble clic)" if doble else "")]
        # errores genericos
        for e in s.errores_js:
            self.inf.add("fallo", "error_js", "alta", url, elemento, pasos, "El envío funciona sin excepciones JS", f"Excepción JS {nom_modo}: {limpiar(e)}", page=p)
        for e in s.consola:
            self.inf.add("fallo", "error_consola", "media", url, elemento, pasos, "Sin errores de consola", f"console.error {nom_modo}: {limpiar(e)}", page=p)
        for rr in s.resp:
            if rr["status"] >= 500 and self.propio(rr["url"]):
                self.inf.add("fallo", "http_5xx", "alta", url, elemento, pasos, "El servidor procesa el envío (sin error 5xx)",
                             f"{rr['m']} {limpiar(rr['url'])} devolvió HTTP {rr['status']} ({nom_modo})", page=p)
        if modo == "valido":
            for rr in s.resp:
                if 400 <= rr["status"] < 500 and self.propio(rr["url"]) and rr["rt"] in ("fetch", "xhr"):
                    self.inf.add("aviso", "valido_rechazado", "media", url, elemento, pasos, "Datos plausibles aceptados",
                                 f"El servidor respondió HTTP {rr['status']} a {limpiar(rr['url'])} con datos válidos (puede ser por mis datos de prueba)")
        if modo in ("xss1", "xss2"):
            if any(m.strip() == "1" for _, m in s.dialogos):
                self.inf.add("fallo", "xss", "alta", url, elemento, pasos,
                             "El texto se muestra como texto (escapado), sin ejecutarse",
                             f"Se ejecutó el script inyectado ({nom_modo}): apareció alert(1)", page=p)
        if modo == "vacio":
            if not err_visible:
                if aceptado:
                    self.inf.add("fallo", "formulario_vacio", "media", url, elemento, pasos,
                                 "Rechaza el envío vacío y muestra qué campos faltan",
                                 "Se acepta el formulario vacío y no hay ningún mensaje de error visible", page=p)
                else:
                    self.inf.add("aviso", "sin_feedback", "baja", url, elemento, pasos, "Mensaje que indique qué falta",
                                 "El envío vacío no hace nada ni muestra mensaje de error", page=p)
        elif modo in ("inv_email", "inv_num"):
            if not err_visible and aceptado:
                self.inf.add("aviso", "invalido_sin_mensaje", "media", url, elemento, pasos, "Mensaje de error visible ante el dato inválido",
                             f"Se acepta el envío {nom_modo} sin mostrar mensaje de error", page=p)
        elif modo == "doble":
            grupos = {}
            for q in envios:
                grupos[(q["m"], q["url"], q["post"])] = grupos.get((q["m"], q["url"], q["post"]), 0) + 1
            rep = [(k, n) for k, n in grupos.items() if n >= 2]
            if rep:
                k, n = rep[0]
                self.inf.add("fallo", "doble_envio", "alta", url, elemento, pasos, "Una sola petición (botón bloqueado tras el primer clic)",
                             f"Se enviaron {n} peticiones {k[0]} idénticas a {limpiar(k[1])}", page=p)

    # ----- orquestación
    def ejecutar(self):
        a = self.a
        inicio = a.rutas.split(",") if a.rutas else ["/"]
        rutas_priv = [x.strip() for x in a.rutas_privadas.split(",") if x.strip()] if a.rutas_privadas else []
        if a.estado:
            inicio = list(inicio) + rutas_priv
        self.rastrear([x.strip() for x in inicio if x.strip()])
        self.comprobar_enlaces()
        if rutas_priv:
            self.probar_privadas(rutas_priv)
        self.diseno()
        self.probar_clicks()
        if not a.sin_formularios:
            self.probar_forms()
        if not self.quedan():
            self.inf.limitaciones.append(f"Se alcanzó el tope --max-acciones ({a.max_acciones}); pueden quedar elementos sin probar.")
        if not self.paginas:
            self.inf.limitaciones.append("No se pudo cargar ninguna página HTML: no se probó nada de la web.")
        if len(self.paginas) >= a.max_paginas:
            self.inf.limitaciones.append(f"Rastreo limitado a {a.max_paginas} páginas (--max-paginas).")
        if self.flet_global:
            self.inf.limitaciones.append("Flet/Flutter detectado: los formularios y la accesibilidad DOM no se pueden explorar; los botones solo si la capa de semántica está disponible.")
        if a.estado:
            self.inf.limitaciones.append(f"Probado con sesión guardada (rol: {a.rol or 'sin indicar'}). Las rutas privadas se prueban siempre SIN sesión.")
        self.browser.close()


# --------------------------------------------------------------------------- informe en disco
def escribir_informes(qa: QA, args, t_total):
    inf = qa.inf
    resumen = {"acciones": inf.acciones, "fallos_funcionales": len(inf.fallos), "avisos": len(inf.avisos)}
    cab = f"{inf.acciones} acciones probadas, {len(inf.fallos)} fallos funcionales, {len(inf.avisos)} avisos"
    datos = {"url": args.url, "fecha": datetime.now().isoformat(timespec="seconds"), "resumen": resumen, "cabecera": cab,
             "duracion_s": round(t_total, 1), "paginas_rastreadas": list(qa.paginas.keys()), "anchos": qa.anchos,
             "limitaciones": inf.limitaciones, "fallos": inf.fallos, "avisos": inf.avisos}
    datos = limpiar_obj(datos)
    (qa.salida / "informe.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

    L = [f"# Informe QA como cliente", "", f"**{limpiar(cab)}**", "",
         f"- Web: {limpiar(args.url)}", f"- Fecha: {datos['fecha']}  ·  Duración: {datos['duracion_s']} s",
         f"- Páginas rastreadas ({len(qa.paginas)}): " + ", ".join(limpiar(u) for u in list(qa.paginas)[:15]) + (" …" if len(qa.paginas) > 15 else ""),
         f"- Anchos de diseño probados: {', '.join(map(str, qa.anchos))} px", ""]
    if inf.limitaciones:
        L += ["## Limitaciones de esta pasada", ""] + [f"- {limpiar(x)}" for x in dict.fromkeys(inf.limitaciones)] + [""]

    def bloque(f):
        e = f["elemento"]
        o = [f"### {f['id']} · [{f['gravedad']}] {f['categoria']}", "",
             f"- **Página:** {f['pagina']}" + (f" (también en: {', '.join(f['tambien_en'][:5])})" if f["tambien_en"] else ""),
             f"- **Elemento:** `{e.get('selector', '')}` — «{e.get('texto', '')}»" + (f" → {e['href']}" if e.get("href") else ""),
             "- **Pasos para reproducirlo:**"]
        o += [f"  {i}. {x}" for i, x in enumerate(f["pasos"], 1)]
        o += [f"- **Qué se esperaba:** {f['esperado']}", f"- **Qué pasó:** {f['ocurrio']}"]
        if f["captura"]:
            o.append(f"- **Captura:** {f['captura']}")
        return o + [""]

    L += [f"## FALLOS FUNCIONALES ({len(inf.fallos)}) — bloquean el «hecho»", ""]
    if not inf.fallos:
        L += ["Ninguno detectado.", ""]
    for f in inf.fallos:
        L += bloque(f)
    L += [f"## AVISOS de diseño, accesibilidad y velocidad ({len(inf.avisos)})", ""]
    if not inf.avisos:
        L += ["Ninguno.", ""]
    for f in inf.avisos:
        L += bloque(f)
    (qa.salida / "informe_qa_cliente.md").write_text(limpiar("\n".join(L)), encoding="utf-8")
    return cab


def main():
    ap = argparse.ArgumentParser(description="QA automático como cliente (Playwright).")
    ap.add_argument("--url", required=True, help="URL base, p. ej. http://localhost:8000")
    ap.add_argument("--rutas", default="/", help="Rutas de inicio separadas por comas (def. /)")
    ap.add_argument("--estado", help="JSON de sesión (storage_state de Playwright)")
    ap.add_argument("--rol", help="Etiqueta del rol con sesión (solo informativa)")
    ap.add_argument("--rutas-privadas", dest="rutas_privadas", help="Rutas que NO deben verse sin sesión, separadas por comas")
    ap.add_argument("--salida", default="salida_qa", help="Carpeta de salida")
    ap.add_argument("--max-acciones", dest="max_acciones", type=int, default=300)
    ap.add_argument("--max-paginas", dest="max_paginas", type=int, default=25)
    ap.add_argument("--max-enlaces", dest="max_enlaces", type=int, default=150)
    ap.add_argument("--anchos", default="390,1440")
    ap.add_argument("--peligrosos", action="store_true", help="Pulsar también botones destructivos/pago")
    ap.add_argument("--sin-formularios", dest="sin_formularios", action="store_true", help="No enviar formularios")
    args = ap.parse_args()
    args.salida = str(Path(args.salida).resolve())
    Path(args.salida).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with sync_playwright() as pw:
        qa = QA(pw, args)
        try:
            qa.ejecutar()
        except Exception as e:  # no perder el informe parcial
            qa.inf.limitaciones.append(f"La ejecución se interrumpió por un error interno: {type(e).__name__}: {limpiar(str(e)[:200])}")
            try:
                qa.browser.close()
            except Exception:
                pass
        cab = escribir_informes(qa, args, time.time() - t0)
    print(cab)
    print(f"Informe: {Path(args.salida) / 'informe_qa_cliente.md'}")
    sys.exit(1 if qa.inf.fallos else (2 if any("error interno" in x for x in qa.inf.limitaciones) else 0))


if __name__ == "__main__":
    main()
