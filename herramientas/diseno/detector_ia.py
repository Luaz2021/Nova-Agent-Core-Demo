r"""
NOVA · DETECTOR DE "CARA DE IA" (28/11/2026 · pendiente D9.
Abre la web (archivo o URL) en Chromium, mide ESTILOS COMPUTADOS y comprueba las reglas de herramientas/diseno/datos/reglas.json
(degradado violeta, eyebrow en mayusculas, 3 tarjetas con icono, 2 botones en la portada, fuentes genericas, azul SaaS,
contraste, lineas eternas...) y, en paneles/dashboards, las huellas del "dashboard de 2010" (KPI con icono en circulo,
graficas arcoiris, tarjetas de color, sombras gordas, numeros sin alinear...).
Uso:  <PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/detector_ia.py" <index.html|carpeta|URL> [--perfil web|panel|auto] [--json salida.json]
Salida 0 = sin fallas, 1 = hay FALLAS (bloquean la entrega), 2 = mal llamado. Escribe <carpeta>/diseno/detector_ia.md.
Desde Python: from detector_ia import revisar; r = revisar("ruta", "auto")  -> {"perfil", "fallas", "avisos"}
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import contraste, css_rgb, datos, hex_rgb, hls, normal  # noqa: E402

JS = r"""
() => {
  const vis = el => { if (!el || !el.getBoundingClientRect) return false; const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity) > 0.05; };
  const sel = el => el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') + (el.classList && el.classList.length ? '.' + [...el.classList].slice(0, 2).join('.') : '');
  const absTop = el => el.getBoundingClientRect().top + scrollY;
  const T = s => (s || '').replace(/\s+/g, ' ').trim();
  const all = [...document.querySelectorAll('body *')].filter(el => !['SCRIPT','STYLE','NOSCRIPT','META','LINK','TEMPLATE'].includes(el.tagName));
  const visibles = all.filter(vis);
  const out = {vw: innerWidth, vh: innerHeight, alto: document.documentElement.scrollHeight};
  const bgDe = el => { let e = el; while (e && e !== document.documentElement) { const s = getComputedStyle(e);
      if (s.backgroundImage && s.backgroundImage !== 'none' && !/gradient/.test(s.backgroundImage)) return {img: true};
      if (/gradient/.test(s.backgroundImage)) { const cs = (s.backgroundImage.match(/rgba?\([^)]+\)/g) || []).map(c => c.match(/[\d.]+/g).map(Number)).filter(p => (p[3] ?? 1) > 0.5);
        if (cs.length) { const m = [0, 1, 2].map(i => Math.round(cs.reduce((a, p) => a + p[i], 0) / cs.length)); return {color: `rgb(${m[0]}, ${m[1]}, ${m[2]})`}; } }
      const m = s.backgroundColor.match(/rgba?\(([^)]+)\)/); if (m) { const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); if ((p[3] ?? 1) > 0.85) return {color: s.backgroundColor}; }
      e = e.parentElement; }
    const sb = getComputedStyle(document.body).backgroundColor; return {color: /rgba?\(0, 0, 0, 0\)/.test(sb) ? 'rgb(255, 255, 255)' : sb}; };
  out.paginaBg = bgDe(document.body).color || 'rgb(255, 255, 255)';
  // titulares + eyebrow + palabra pintada
  out.h = [...document.querySelectorAll('h1,h2')].filter(vis).slice(0, 40).map(h => {
    const s = getComputedStyle(h), r = h.getBoundingClientRect();
    let prev = h.previousElementSibling; while (prev && !vis(prev)) prev = prev.previousElementSibling;
    if (!prev && h.parentElement && T(h.parentElement.innerText) === T(h.innerText)) { prev = h.parentElement.previousElementSibling; while (prev && !vis(prev)) prev = prev.previousElementSibling; }
    let eb = null;
    if (prev) { const ps = getComputedStyle(prev), pr = prev.getBoundingClientRect(), txt = T(prev.innerText), fs = parseFloat(ps.fontSize), hf = parseFloat(s.fontSize), gap = r.top - pr.bottom;
      const caps = ps.textTransform === 'uppercase' || (txt.length > 2 && txt === txt.toUpperCase() && /[A-ZÁÉÍÓÚÑ]/.test(txt));
      const relleno = !/rgba?\(0, 0, 0, 0\)/.test(ps.backgroundColor) || parseFloat(ps.borderTopWidth) > 0;
      const pill = parseFloat(ps.borderRadius) >= 8 && relleno && pr.width < r.width * 0.8;
      if (txt && txt.length < 70 && fs < hf * 0.62 && gap < 56 && gap > -6 && !/^(H1|H2|H3|IMG|NAV|HEADER)$/.test(prev.tagName)) eb = {txt, caps, ls: parseFloat(ps.letterSpacing) || 0, fs, pill, sel: sel(prev)}; }
    const spans = [...h.querySelectorAll('span,em,i,strong,mark,b')].filter(vis).map(sp => { const ss = getComputedStyle(sp);
      return {txt: T(sp.innerText).slice(0, 30), color: ss.color, italic: ss.fontStyle === 'italic', fam: ss.fontFamily, clip: ss.webkitBackgroundClip || ss.backgroundClip, bgimg: ss.backgroundImage}; }).filter(x => x.txt && x.txt.length < T(h.innerText).length);
    return {tag: h.tagName, txt: T(h.innerText).slice(0, 140), fam: s.fontFamily, color: s.color, fs: parseFloat(s.fontSize), top: absTop(h), eb, spans, sel: sel(h),
            clip: s.webkitBackgroundClip || s.backgroundClip, bgimg: s.backgroundImage};
  });
  // degradados de fondo (area grande) y texto con degradado
  out.degradados = visibles.map(el => { const s = getComputedStyle(el); if (!/gradient/.test(s.backgroundImage)) return null; const r = el.getBoundingClientRect();
    return {sel: sel(el), area: r.width * r.height / (innerWidth * innerHeight), txt: (s.webkitBackgroundClip || s.backgroundClip) === 'text', cols: s.backgroundImage.match(/rgba?\([^)]+\)/g) || []}; }).filter(Boolean);
  // botones (no los del header/nav) y portada
  const enCab = el => !!el.closest('header, nav, [role=navigation]');
  out.botones = [...document.querySelectorAll('a, button, [role=button], input[type=submit]')].filter(vis).map(b => { const s = getComputedStyle(b), r = b.getBoundingClientRect();
    return {sel: sel(b), txt: T(b.innerText || b.value).slice(0, 40), bg: s.backgroundColor, color: s.color, borde: parseFloat(s.borderTopWidth), top: absTop(b), h: r.height, w: r.width, cab: enCab(b) || !!b.closest('[role=group],[role=tablist],[role=radiogroup],form,fieldset') || b.hasAttribute('aria-pressed') || b.getAttribute('role') === 'tab',
            fondo: bgDe(b.parentElement || document.body).color || out.paginaBg}; });
  // fuentes usadas en textos
  const fams = {};
  visibles.forEach(el => { const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 1); if (!own) return;
    const f = getComputedStyle(el).fontFamily.split(',')[0].replace(/["']/g, '').trim().toLowerCase(); fams[f] = (fams[f] || 0) + 1; });
  out.familias = fams;
  // colores de acento (botones rellenos, enlaces de texto)
  out.acentos = out.botones.filter(b => { const c = b.bg.match(/rgba?\(([^)]+)\)/); return c && (Number(c[1].split(/[ ,\/]+/)[3] ?? 1) > 0.6); }).map(b => b.bg)
    .concat([...document.querySelectorAll('main a, section a, p a')].filter(vis).slice(0, 30).map(a => getComputedStyle(a).color));
  // contraste texto / fondo
  out.textos = visibles.filter(el => [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 2)).slice(0, 900).map(el => {
    const s = getComputedStyle(el), b = bgDe(el); return {sel: sel(el), txt: T(el.textContent).slice(0, 40), color: s.color, bg: b.color || null, img: !!b.img, fs: parseFloat(s.fontSize), peso: parseInt(s.fontWeight) || 400,
      alinea: s.textAlign, w: el.getBoundingClientRect().width, h: el.getBoundingClientRect().height, lh: parseFloat(s.lineHeight) || parseFloat(s.fontSize) * 1.4, tag: el.tagName,
      nums: s.fontVariantNumeric, fam: s.fontFamily, op: parseFloat(s.opacity)}; });
  // grupos de tarjetas gemelas con icono/emoji arriba
  const EMO = /\p{Emoji_Presentation}|\p{Extended_Pictographic}️/u;  // emojis de color (no ✦ ✓ © ni flechas tipograficas)
  out.gemelas = [];
  [...new Set(visibles.map(e => e.parentElement).filter(Boolean))].forEach(p => {
    const hijos = [...p.children].filter(vis); if (hijos.length < 3 || hijos.length > 8) return;
    const rs = hijos.map(h => h.getBoundingClientRect()); const w0 = rs[0].width, h0 = rs[0].height;
    if (w0 < 140 || h0 < 100) return;
    if (!rs.every(r => Math.abs(r.width - w0) / w0 < 0.06 && Math.abs(r.height - h0) / h0 < 0.12)) return;
    const conIcono = hijos.filter((h, i) => { const ic = [...h.querySelectorAll('svg, img, i, span')].find(x => { const xr = x.getBoundingClientRect(); return vis(x) && xr.width <= 72 && xr.height <= 72 && xr.top - rs[i].top < h0 * 0.45 && (x.tagName !== 'SPAN' || EMO.test(x.textContent)); });
      const emo = EMO.test(T(h.innerText).slice(0, 4)); return ic || emo; }).length;
    if (conIcono >= 3) out.gemelas.push({sel: sel(p), n: hijos.length, conIcono});
  });
  // 20/12 (modos de trabajo): componentes HERMANOS (3+ tarjetas del mismo tipo en la misma fila) con anchos o object-fit desiguales
  out.hermanas = [];
  const clases = el => new Set((typeof el.className === 'string' ? el.className : '').split(/\s+/).filter(Boolean));
  const parecidas = (a, b) => { const A = clases(a), B = clases(b); if (!A.size && !B.size) return true; let i = 0; A.forEach(x => { if (B.has(x)) i++; }); return i / (A.size + B.size - i) >= 0.5; };
  const datas = el => [...el.attributes].filter(x => x.name.startsWith('data-')).map(x => x.name);
  const mismoTipo = (a, b) => a.tagName === b.tagName && (parecidas(a, b) || datas(a).some(d => datas(b).includes(d)));
  [...new Set(visibles.map(e => e.parentElement).filter(Boolean))].forEach(p => {
    const d = getComputedStyle(p).display; if (!/grid|flex/.test(d)) return;
    const hijos = [...p.children].filter(h => vis(h) && h.getBoundingClientRect().height > 80); if (hijos.length < 3) return;
    const grupos = []; hijos.forEach(h => { const g = grupos.find(x => mismoTipo(x[0], h)); if (g) g.push(h); else grupos.push([h]); });
    grupos.forEach(g => {
      const filas = []; g.forEach(h => { const top = h.getBoundingClientRect().top; const f = filas.find(x => Math.abs(x.top - top) <= 8); if (f) f.items.push(h); else filas.push({top, items: [h]}); });
      const fila = filas.sort((a, b) => b.items.length - a.items.length)[0]; if (!fila || fila.items.length < 3) return;
      const ws = fila.items.map(h => Math.round(h.getBoundingClientRect().width));
      const imgs = fila.items.map(h => { const im = h.querySelector('img'); if (!im || !vis(im)) return null; return {fit: getComputedStyle(im).objectFit, h: Math.round(im.getBoundingClientRect().height)}; });
      out.hermanas.push({sel: sel(p), n: fila.items.length, anchos: ws, fits: imgs.map(i => i ? i.fit : null), altosImg: imgs.map(i => i ? i.h : null)});
    });
  });
  out.emojis = visibles.filter(el => ['H1','H2','H3','H4','LI','BUTTON','A','SPAN','DIV','P','STRONG'].includes(el.tagName) && [...el.childNodes].some(n => n.nodeType === 3 && EMO.test(n.textContent)) && !el.closest('footer'))
    .slice(0, 20).map(el => ({sel: sel(el), txt: T(el.textContent).slice(0, 30)}));
  // sets de iconos
  const sets = new Set();
  if (document.querySelector('[class*="fa-"], .fa, .fas, .far')) sets.add('font-awesome');
  if (document.querySelector('.material-icons, .material-symbols-outlined, .material-symbols-rounded')) sets.add('material');
  if (document.querySelector('[class^="bi-"], [class*=" bi-"]')) sets.add('bootstrap-icons');
  if (document.querySelector('[class^="ri-"], [class*=" ri-"]')) sets.add('remix');
  if (document.querySelector('ion-icon')) sets.add('ionicons');
  const trazos = new Set(); [...document.querySelectorAll('svg')].filter(vis).forEach(sv => { const r = sv.getBoundingClientRect(); if (r.width > 40) return;
    const sw = sv.getAttribute('stroke-width') || (sv.querySelector('[stroke-width]') || {getAttribute: () => null}).getAttribute('stroke-width'); const st = getComputedStyle(sv).stroke;
    if (sw || (st && st !== 'none')) trazos.add(sw || getComputedStyle(sv).strokeWidth); else sets.add('svg-relleno'); });
  if (trazos.size) sets.add('svg-linea');
  out.iconos = {sets: [...sets], trazos: [...trazos].slice(0, 6), emojis: out.emojis.length};
  // carrusel en la portada
  out.carrusel = visibles.filter(el => /swiper|slick|carousel|slider|splide|glide|flickity/i.test(el.className && el.className.baseVal === undefined ? el.className : '') && absTop(el) < innerHeight && el.getBoundingClientRect().height > innerHeight * 0.4).map(sel).slice(0, 3);
  // glass y brillos
  out.glass = visibles.filter(el => { const s = getComputedStyle(el); return (s.backdropFilter && s.backdropFilter !== 'none') || (s.webkitBackdropFilter && s.webkitBackdropFilter !== 'none'); }).map(sel).slice(0, 10);
  out.sombras = visibles.map(el => { const s = getComputedStyle(el).boxShadow; if (!s || s === 'none') return null; const cols = s.match(/rgba?\([^)]+\)/g) || [];
      const px = (s.replace(/rgba?\([^)]+\)/g, '').match(/-?[\d.]+px/g) || []).map(parseFloat); return {sel: sel(el), blur: px.length >= 3 ? px[2] : 0, cols}; }).filter(Boolean);
  // pasos 1-2-3 y franjas de cifras
  const num = visibles.filter(el => { const t = T(el.innerText); const s = getComputedStyle(el); return el.children.length === 0 && t.length <= 8 && parseFloat(s.fontSize) >= 20; });
  const porAbuelo = (lista) => { const g = {}; lista.forEach(el => { const k = el.parentElement && el.parentElement.parentElement; if (!k) return; const id = sel(k) + '@' + Math.round(absTop(k)); (g[id] = g[id] || []).push(T(el.innerText)); }); return g; };
  out.pasos = Object.entries(porAbuelo(num.filter(el => /^(0?[1-9]|paso\s*[1-9])\.?$/i.test(T(el.innerText))))).filter(([, v]) => v.length >= 3).map(([k, v]) => k + ': ' + v.join(' '));
  out.cifras = Object.entries(porAbuelo(num.filter(el => { const t = T(el.innerText); return /^[+]?\d[\d.,]*\s*(%|k|K|M|\+|h|años)?\+?$/.test(t) && !/^0?[1-9]\.?$/.test(t); }))).filter(([, v]) => v.length >= 3).map(([k, v]) => k + ': ' + v.join(' · '));
  // logo de iniciales
  out.logoIniciales = [...document.querySelectorAll('header *, nav *')].filter(vis).filter(el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el), t = T(el.innerText);
    return r.width >= 24 && r.width <= 64 && Math.abs(r.width - r.height) < 4 && parseFloat(s.borderRadius) >= r.width * 0.3 && /^[A-ZÁÉÍÓÚÑ]{1,3}$/.test(t) && !/rgba?\(0, 0, 0, 0\)/.test(s.backgroundColor); }).map(sel).slice(0, 2);
  // movimiento y reduced-motion
  let rm = false; for (const ss of document.styleSheets) { try { for (const r of ss.cssRules) { if (r.conditionText && /prefers-reduced-motion/.test(r.conditionText)) { rm = true; break; } } } catch (e) {} if (rm) break; }
  if (!rm) rm = [...document.scripts].some(s => /prefers-reduced-motion/.test(s.textContent));
  const anim = visibles.some(el => { const s = getComputedStyle(el); return (s.animationName && s.animationName !== 'none') || (parseFloat(s.transitionDuration) > 0.2 && /transform|opacity|all/.test(s.transitionProperty)); }) || !!window.gsap;
  out.movimiento = {anim, reduced: rm};
  // ---- panel
  out.kpiCirculo = visibles.filter(el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); if (r.width < 28 || r.width > 76 || Math.abs(r.width - r.height) > 6) return false;
      if (parseFloat(s.borderRadius) < r.width * 0.25) return false; const c = s.backgroundColor.match(/rgba?\(([^)]+)\)/); if (!c && !/gradient/.test(s.backgroundImage)) return false;
      if (!el.querySelector('svg, i, img') && !EMO.test(el.textContent)) return false;
      let card = el; for (let i = 0; i < 4 && card.parentElement; i++) card = card.parentElement;
      return /\d/.test(T(card.innerText)) && [...card.querySelectorAll('*')].some(x => vis(x) && parseFloat(getComputedStyle(x).fontSize) >= 20 && /\d/.test(T(x.innerText)) && x.children.length === 0);
    }).map(el => ({sel: sel(el), bg: getComputedStyle(el).backgroundColor, img: getComputedStyle(el).backgroundImage}));
  const graf = []; if (window.Chart && Chart.instances) { Object.values(Chart.instances).forEach(ch => { try { const t = ch.config.type; const ds = ch.config.data.datasets || [];
      const cols = ds.flatMap(d => [].concat(d.backgroundColor || [], d.borderColor || [])).filter(c => typeof c === 'string'); graf.push({lib: 'chartjs', tipo: t, series: ds.length, etiquetas: (ch.config.data.labels || []).length, cols}); } catch (e) {} }); }
  [...document.querySelectorAll('svg')].filter(sv => vis(sv) && sv.getBoundingClientRect().width > 220).forEach(sv => {
    const cols = [...sv.querySelectorAll('rect, path, circle, polyline, line')].map(x => { const s = getComputedStyle(x); return [s.fill, s.stroke]; }).flat().filter(c => c && c !== 'none' && !/rgba?\(0, 0, 0, 0\)/.test(c));
    graf.push({lib: 'svg', tipo: '', series: 0, etiquetas: 0, cols: [...new Set(cols)].slice(0, 30)}); });
  out.graficas = graf;
  out.tarjetas = visibles.filter(el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width >= 150 && r.width <= 700 && r.height >= 60 && r.height <= 500 && parseFloat(s.paddingTop) >= 8 &&
      (!/rgba?\(0, 0, 0, 0\)/.test(s.backgroundColor) || /gradient/.test(s.backgroundImage)) && el.children.length >= 2; })
    .slice(0, 80).map(el => { const s = getComputedStyle(el); return {sel: sel(el), bg: s.backgroundColor, grad: /gradient/.test(s.backgroundImage), radio: parseFloat(s.borderTopLeftRadius) || 0}; });
  out.celdas = [...document.querySelectorAll('td')].filter(vis).slice(0, 300).map(td => { const s = getComputedStyle(td); return {txt: T(td.innerText).slice(0, 20), alinea: s.textAlign, nums: s.fontVariantNumeric, fam: s.fontFamily}; });
  out.sidebar = visibles.filter(el => { const r = el.getBoundingClientRect(); return (el.tagName === 'ASIDE' || el.tagName === 'NAV' || /side/i.test(typeof el.className === 'string' ? el.className : '')) && r.left < 10 && r.width >= 160 && r.width <= 340 && r.height > innerHeight * 0.6; })
    .slice(0, 1).map(el => { const s = getComputedStyle(el); return {sel: sel(el), bg: s.backgroundColor, img: s.backgroundImage}; });
  out.esPanel = !!(out.sidebar.length || document.querySelector('table')) && (graf.length > 0 || document.querySelectorAll('td').length > 10 || out.kpiCirculo.length > 0);
  // ---- COMPOSICION (28/11 C14, Claude): lo que el ojo del usuario ve y los estilos sueltos no ("todo mal su diseno")
  const transp = c => /rgba?\(0, 0, 0, 0\)/.test(c) || /rgba\([^)]*,\s*0(\.0+)?\)$/.test(c);
  const cajaDe = el => { let e = el; for (let i = 0; i < 4 && e && e !== document.body; i++) { const s = getComputedStyle(e), r = e.getBoundingClientRect();
      if (r.width < innerWidth * 0.9 && (parseFloat(s.borderTopWidth) > 0 || parseFloat(s.borderTopLeftRadius) >= 8 || !transp(s.backgroundColor))) return sel(e);
      e = e.parentElement; } return null; };
  // sin mirar la opacidad: muchas webs apagan el 3D al bajar y el scroll suave (Lenis) tarda en volver arriba
  const ocupa = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width > 1 && r.height > 1 && s.display !== 'none' && s.visibility !== 'hidden'; };
  out.lienzos = [...document.querySelectorAll('canvas')].filter(ocupa).map(c => { const r = c.getBoundingClientRect(); let gl = false;
      try { gl = !!(c.getContext('webgl2') || c.getContext('webgl')); } catch (e) {}
      return {sel: sel(c), w: r.width / innerWidth, h: r.height / innerHeight, fijo: getComputedStyle(c).position === 'fixed', gl, caja: r.width < innerWidth * 0.9 ? cajaDe(c) : null}; })
    .filter(c => c.gl && c.w * c.h > 0.06);
  out.antetitulos = out.h.filter(t => t.eb && !t.eb.pill).map(t => t.eb.txt).slice(0, 30);
  const lado = x => x < 0.4 ? 'izq' : x > 0.6 ? 'der' : 'centro';
  const secciones = [...document.querySelectorAll('main > section, body > section, main > div > section, main > article')].filter(vis);
  out.maquetas = secciones.map(sec => {
    const h = [...sec.querySelectorAll('h1, h2')].find(vis); if (!h) return null;
    const hr = h.getBoundingClientRect(); const hpos = lado((hr.left + hr.width / 2) / innerWidth);
    const cands = [...sec.querySelectorAll('img, video, canvas, picture, div, figure, article, aside, form')].filter(el => vis(el) && getComputedStyle(el).position !== 'fixed' && !el.contains(h)).map(el => {
      const r = el.getBoundingClientRect(), s = getComputedStyle(el);
      const visual = /^(IMG|VIDEO|CANVAS|PICTURE)$/.test(el.tagName) || parseFloat(s.borderTopWidth) > 0 || (parseFloat(s.borderTopLeftRadius) >= 8 && !transp(s.backgroundColor));
      return visual && r.width * r.height > innerWidth * innerHeight * 0.06 ? {r, area: r.width * r.height} : null; }).filter(Boolean).sort((a, b) => b.area - a.area);
    if (!cands.length) return {sel: sel(sec), firma: hpos + '|ninguno'};
    const r = cands[0].r; const vpos = r.width >= innerWidth * 0.9 ? 'sangre' : lado((r.left + r.width / 2) / innerWidth);
    return {sel: sel(sec), firma: hpos + '|' + vpos}; }).filter(Boolean);
  out.sangre = [...document.querySelectorAll('img, video, canvas, picture')].filter(vis).some(el => { const r = el.getBoundingClientRect(); return r.width >= innerWidth * 0.9 && r.height >= innerHeight * 0.4; });
  out.titularMax = Math.max(0, ...visibles.filter(el => [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length >= 2)).map(el => parseFloat(getComputedStyle(el).fontSize) / innerWidth * 100));
  out.scripts = [...document.querySelectorAll('script')].map(s => s.src || '').filter(Boolean);
  out.css = [...document.querySelectorAll('link[rel=stylesheet]')].map(l => l.href).filter(h => h && !/fonts\.googleapis/.test(h));
  // 02/12 (reloj v2, el usuario): barra fija mezclada con las fotos y texto encima del despiece/producto en canvas
  const barra = [...document.querySelectorAll('header, nav, [class*=cabecera], [class*=header], [class*=navbar]')].find(e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect(); return (s.position === 'fixed' || s.position === 'sticky') && r.top <= 2 && r.width >= innerWidth * 0.9; });
  out.barra = barra ? (() => { const s = getComputedStyle(barra); return {sel: sel(barra), mezcla: s.mixBlendMode, transp: transp(s.backgroundColor) && (s.backgroundImage === 'none')}; })() : null;
  out.textoSobreLienzo = [...document.querySelectorAll('canvas')].filter(c => { const r = c.getBoundingClientRect(); return r.width >= innerWidth * 0.6 && r.height >= innerHeight * 0.5; })
    .flatMap(c => [...c.parentElement.querySelectorAll('h1, h2, h3, p')].filter(t => !t.contains(c) && T(t.innerText).length >= 3 && getComputedStyle(t).display !== 'none')
      .map(t => ({lienzo: sel(c), txt: T(t.innerText).slice(0, 40)}))).slice(0, 6);
  return out;
}
"""


def _colores(lista) -> list[tuple]:
    res = []
    for c in lista:
        rgb = css_rgb(c) if str(c).startswith("rgb") else hex_rgb(c)
        if rgb and (len(rgb) < 4 or rgb[3] > 0.3):
            res.append(rgb[:3])
    return res


def _dist(a, b) -> float:
    return sum((x - y) ** 2 for x, y in zip(a[:3], b[:3], strict=False)) ** 0.5


def _normal_objetivo(objetivo: str) -> str:
    if objetivo.startswith(("http://", "https://", "file:")):
        return objetivo
    p = Path(objetivo).resolve()
    if p.is_dir():
        p = p / "index.html"
    return p.as_uri()


def _leer_recurso(pag, url: str):
    """Texto de un .js/.css enlazado. file:// se lee del disco (el navegador no lo deja pedir); lo demas, por la red."""
    try:
        if url.startswith("file:"):
            from urllib.parse import urlparse, unquote
            ruta = unquote(urlparse(url).path).lstrip("/") if re.match(r"^file:///[A-Za-z]:", url) else unquote(urlparse(url).path)
            return Path(ruta.split("?")[0]).read_text(encoding="utf-8", errors="replace")
        return pag.request.get(url, timeout=8000).text()
    except Exception:  # noqa: BLE001
        return None


def medir(objetivo: str, ancho: int = 1366, alto: int = 900) -> dict:
    from playwright.sync_api import sync_playwright

    url = _normal_objetivo(objetivo)
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        pag = nav.new_page(viewport={"width": ancho, "height": alto})
        pag.goto(url, wait_until="load", timeout=60000)
        pag.wait_for_timeout(900)
        total = pag.evaluate("document.documentElement.scrollHeight")
        y = 0
        while y < total and y < 40000:  # bajar para que salgan los "aparece al bajar"
            y += int(alto * 0.8)
            pag.evaluate(f"window.scrollTo(0, {y})")
            pag.wait_for_timeout(120)
        pag.evaluate("window.scrollTo(0, 0)")
        pag.wait_for_timeout(700)
        m = pag.evaluate(JS)
        # 28/11 C14: el codigo del 3D (y sus import) para ver si la camara se mueve con el scroll
        texto, vistos, cola = "", set(), [s for s in m.get("scripts", []) if "three" not in s.lower() and "gsap" not in s.lower()]
        while cola and len(vistos) < 12:
            src = cola.pop(0)
            if src in vistos:
                continue
            vistos.add(src)
            cuerpo = _leer_recurso(pag, src)
            if cuerpo is None:
                continue
            texto += "\n" + cuerpo
            for imp in re.findall(r"""import\s[^'"]*['"](\.{1,2}/[^'"]+)['"]""", cuerpo):
                cola.append(urljoin(src, imp))
        m["codigo3d"] = texto
        # 02/12: abierta como archivo (file://) el navegador no deja leer las reglas del CSS enlazado y el aviso
        # "sin reduced-motion" salia aunque la web si lo respetaba. Se lee el CSS directamente.
        if m["movimiento"]["anim"] and not m["movimiento"]["reduced"]:
            for href in m.get("css", []):
                cuerpo = _leer_recurso(pag, href) or ""
                if "prefers-reduced-motion" in cuerpo:
                    m["movimiento"]["reduced"] = True
                    break
        nav.close()
    return m


def revisar(objetivo: str, perfil: str = "auto", premium: bool = False) -> dict:
    """premium: exige ademas sangre, titular gigante y camara con scroll. Se activa solo si la web tiene 3D (WebGL)."""
    reglas = datos("reglas.json")
    u = reglas.get("umbrales", {})
    nivel = {c["id"]: c for c in reglas.get("chequeos", [])}
    m = medir(objetivo)
    if perfil == "auto":
        perfil = "panel" if m.get("esPanel") else "web"
    premium = premium or bool(m.get("lienzos"))
    hall: list[tuple[str, str]] = []  # (id, detalle)

    # 20/12 (modos de trabajo): hhh[cid] = nivel que manda en ESTE perfil (anula el del json y su filtro de perfil)
    nivel.setdefault("tarjetas_hermanas_desiguales", {
        "id": "tarjetas_hermanas_desiguales", "perfil": "comun", "nivel": "falla",
        "nombre": "Tarjetas hermanas desiguales (anchos o object-fit distintos en la misma fila)",
        "arreglo": "Componentes equivalentes: columnas iguales (repeat(n, minmax(0, 1fr))), mismo alto de imagen, mismo object-fit y mismo pie."})
    forzado: dict[str, str] = {}

    def h(cid: str, detalle: str) -> None:
        c = nivel.get(cid, {})
        if c.get("solo_premium") and not premium:
            return
        if cid in forzado or (c.get("nivel", "aviso") != "off" and c.get("perfil", "comun") in ("comun", perfil)):
            hall.append((cid, detalle))

    vh = m["vh"]
    # degradados violeta/rosa/azul
    for d in m["degradados"]:
        cols = _colores(d["cols"])
        frios = [c for c in cols if hls(c)[2] > 0.35 and 225 <= hls(c)[0] <= 335]
        if frios and (d["area"] > 0.04 or d["txt"]) and len(cols) >= 2:
            donde = "texto" if d["txt"] else f"{d['area'] * 100:.0f} % de pantalla"
            h("degradado_violeta", f"{d['sel']} ({donde})")
    for t in m["h"]:
        if "gradient" in str(t.get("bgimg")) and t.get("clip") == "text":
            h("degradado_violeta", f"titular con texto degradado: {t['txt'][:40]}")
    # eyebrow / badge / palabra pintada / fuente generica / frases
    frases = [normal(f) for f in reglas.get("frases_ia", [])]
    genericas = set(reglas.get("fuentes_genericas_titular", []))
    for t in m["h"]:
        eb = t.get("eb")
        if eb and eb["pill"]:
            h("badge_sobre_h1" if t["tag"] == "H1" else "eyebrow", f"'{eb['txt'][:40]}' encima de '{t['txt'][:40]}' ({eb['sel']})")
        elif eb and eb["caps"] and (eb["ls"] > 0.5 or eb["fs"] <= 15):
            h("eyebrow", f"'{eb['txt'][:40]}' encima de '{t['txt'][:40]}' ({eb['sel']})")
        if t["tag"] == "H1":
            base = css_rgb(t["color"])
            for sp in t["spans"]:
                c = css_rgb(sp["color"])
                distinto = c and base and _dist(c, base) > 60
                if distinto or sp["italic"] or "gradient" in str(sp.get("bgimg")):
                    h("palabra_color_h1", f"'{sp['txt']}' dentro de '{t['txt'][:50]}' ({'color' if distinto else 'cursiva' if sp['italic'] else 'degradado'})")
                    break
            fam = t["fam"].split(",")[0].strip("'\" ").lower()
            if fam in genericas:
                h("fuente_generica_h1", f"'{t['txt'][:40]}' en {fam}")
        txt = normal(t["txt"])
        for f in frases:
            if f in txt:
                h("frases_ia", f"'{t['txt'][:60]}' (contiene '{f}')")
                break
    for b in m["botones"]:
        txt = normal(b["txt"])
        if any(f in txt for f in frases):
            h("frases_ia", f"boton '{b['txt']}'")
    # tarjetas gemelas / emojis / iconos
    if perfil == "panel":
        forzado["tarjetas_gemelas_icono"] = "aviso"  # componentes hermanos: en un panel solo se avisa
    forzado["tarjetas_hermanas_desiguales"] = "falla" if perfil == "panel" else "aviso"
    tol = u.get("tolerancia_hermanas", 0.15)
    for g in m.get("hermanas", []):
        ws = g["anchos"]
        fits = {f for f in g["fits"] if f}
        motivos = []
        if max(ws) and (max(ws) - min(ws)) / max(ws) > tol:
            motivos.append("anchos desiguales")
        # object-fit distinto solo cuenta si las cajas de imagen tambien salen distintas (alto > 4 %): con cajas iguales
        # (p. ej. contain/contain/cover en cajas de 160 px) la rejilla se ve uniforme y no es "deforme"
        alts = [a for a in g["altosImg"] if a]
        if len(fits) > 1 and alts and (max(alts) - min(alts)) / max(alts) > 0.04:
            motivos.append("object-fit distintos")
        if motivos:
            h("tarjetas_hermanas_desiguales", f"{g['sel']}: {g['n']} tarjetas hermanas, {' y '.join(motivos)} (anchos {'/'.join(str(w) for w in ws)} px; "
              f"object-fit {'/'.join(str(f or '-') for f in g['fits'])}; alto imagen {'/'.join(str(a if a is not None else '-') for a in g['altosImg'])} px)")
    for g in m["gemelas"]:
        if g["n"] >= u.get("min_tarjetas_gemelas", 3):
            h("tarjetas_gemelas_icono", f"{g['sel']}: {g['n']} tarjetas iguales, {g['conIcono']} con icono/emoji arriba")
    if m["emojis"]:
        h("emoji_icono", ", ".join(f"'{e['txt']}'" for e in m["emojis"][:5]))
    sets = [s for s in m["iconos"]["sets"] if s != "svg-relleno"]
    if len(sets) + (1 if m["iconos"]["emojis"] else 0) > 1 or len(m["iconos"]["trazos"]) > 2:
        h("iconos_mezclados", f"sets: {', '.join(m['iconos']['sets'])}; grosores: {', '.join(map(str, m['iconos']['trazos']))}")
    # botones rellenos en la portada (sin contar header/nav)
    rellenos = []
    for b in m["botones"]:
        c = css_rgb(b["bg"])
        f = css_rgb(b["fondo"]) or (255, 255, 255)
        if b["cab"] or b["top"] > vh or not c or c[3] < 0.6 or b["h"] < 28 or b["w"] < 60:
            continue
        if contraste(c, f) > 1.25:
            rellenos.append(b["txt"] or b["sel"])
    if len(rellenos) > u.get("max_botones_rellenos_portada", 1):
        h("botones_portada", f"{len(rellenos)} botones rellenos: {', '.join(rellenos[:4])}")
    # familias
    fams = {f: n for f, n in m["familias"].items() if n >= 2 and not any(k in f for k in ("mono", "icon", "awesome", "material", "emoji", "symbol"))}
    if len(fams) > u.get("max_familias_tipograficas", 2):
        h("familias", f"{len(fams)} familias: {', '.join(sorted(fams, key=lambda k: -fams[k]))}")
    # colores de IA
    lista_ia = [hex_rgb(c) for c in (reglas.get("colores_ia") or {}).get("lista", [])]
    tol = (reglas.get("colores_ia") or {}).get("tolerancia", 22)
    vistos = set()
    for c in _colores(m["acentos"]) + [c for d in m["degradados"] for c in _colores(d["cols"])]:
        for ia in lista_ia:
            if _dist(c, ia) < tol and ia not in vistos:
                vistos.add(ia)
                h("color_ia", "#{:02X}{:02X}{:02X} (parecido a un color de plantilla)".format(*c))
    # contraste, lineas, centrado, numeros
    malos, largas, centrados = [], [], 0
    for t in m["textos"]:
        c, b = css_rgb(t["color"]), css_rgb(t["bg"] or "")
        if c and b and not t["img"] and t["op"] > 0.5:
            r = contraste(c, b)
            grande = t["fs"] >= 24 or (t["fs"] >= 18.6 and t["peso"] >= 700)
            if r < (u.get("min_contraste_texto_grande", 3) if grande else u.get("min_contraste_texto", 4.5)) and c[3] > 0.5:
                malos.append(f"'{t['txt'][:24]}' {r:.1f}:1")
        if t["tag"] == "P" and len(t["txt"]) >= 39 and t["fs"] > 0:
            cpl = t["w"] / (t["fs"] * 0.5)
            if cpl > u.get("max_caracteres_linea", 80) and t["h"] > t["lh"] * 2.5:
                largas.append(f"{t['sel']} ~{cpl:.0f} car/linea")
            if t["alinea"] == "center" and t["h"] > t["lh"] * 3.5:
                centrados += 1
    if malos:
        h("contraste", f"{len(malos)} textos: " + ", ".join(malos[:6]))
    if largas:
        h("lineas_largas", ", ".join(largas[:4]))
    if centrados > u.get("max_parrafos_centrados_largos", 1):
        h("todo_centrado", f"{centrados} parrafos largos centrados")
    if m["carrusel"]:
        h("carrusel_portada", ", ".join(m["carrusel"]))
    brillos = [s for s in m["sombras"] if s["blur"] >= 20 and any(hls(c)[2] > 0.45 for c in _colores(s["cols"]))]
    if len(m["glass"]) > 1 or brillos:
        h("glass_glow", f"glass en {len(m['glass'])} elementos, brillos de color en {len(brillos)}")
    if m["pasos"]:
        h("pasos_123", "; ".join(m["pasos"][:2]))
    if m["cifras"]:
        h("franja_cifras", "; ".join(m["cifras"][:2]))
    if m["logoIniciales"]:
        h("logo_iniciales", ", ".join(m["logoIniciales"]))
    if m["movimiento"]["anim"] and not m["movimiento"]["reduced"]:
        h("sin_reduced_motion", "hay animaciones y ningun @media (prefers-reduced-motion)")
    # ---- composicion (28/11 C14)
    for lz in m.get("lienzos", []):
        if lz["caja"] and not lz["fijo"]:
            h("3d_en_caja", f"{lz['sel']} ocupa {lz['w'] * 100:.0f} % del ancho dentro de {lz['caja']}")
    if m.get("lienzos"):
        cod = m.get("codigo3d", "")
        camara = re.search(r"(?i)(camera|camara)\.(position|lookAt)|lerpVectors|\.position\.(set|copy|lerp)", cod)
        scroll = re.search(r"scrollY|pageYOffset|ScrollTrigger|scrollTop|onScroll|addEventListener\(\s*['\"]scroll", cod)
        if not (camara and scroll):
            h("3d_sin_camara", "el codigo 3D no liga la camara al scroll" + ("" if cod else " (no se pudo leer el codigo)"))
    if len(m.get("antetitulos", [])) > u.get("max_antetitulos", 3):
        h("antetitulos_de_mas", f"{len(m['antetitulos'])} antetitulos: " + ", ".join(f"'{t[:28]}'" for t in m["antetitulos"][:4]))
    firmas: dict[str, list[str]] = {}
    for s in m.get("maquetas", []):
        if not s["firma"].endswith("|ninguno") and "sangre" not in s["firma"]:
            firmas.setdefault(s["firma"], []).append(s["sel"])
    for f, secs in firmas.items():
        if len(secs) > u.get("max_secciones_misma_maqueta", 2):
            titulo, visual = f.split("|")
            h("maqueta_repetida", f"{len(secs)} secciones con titulo a la {titulo} y bloque visual a la {visual}: {', '.join(secs[:4])}")
    # ---- 02/12 (reloj v2): reglas de producto premium
    for t in m.get("textoSobreLienzo", []):
        h("texto_sobre_lienzo", f"'{t['txt']}' encima de {t['lienzo']}")
    br = m.get("barra")
    if br and (br["mezcla"] != "normal" or br["transp"]):
        h("barra_mezclada", f"{br['sel']}: " + (f"mix-blend-mode {br['mezcla']}" if br["mezcla"] != "normal" else "fondo transparente"))
    cod = m.get("codigo3d", "")
    if "drawImage" in cod and re.search(r"Math\.max\(\s*\w+\s*/\s*\w+\.naturalWidth|Math\.max\(\s*\w+\s*/\s*\w+\.width\s*,", cod):
        h("lienzo_cover", "el canvas escala las imagenes con Math.max (cover): en pantallas apaisadas corta arriba y abajo")
    if not m.get("sangre"):
        h("sin_sangre", "ninguna foto, video o lienzo ocupa el ancho de la pantalla")
    if m.get("titularMax", 0) < u.get("min_titular_gigante_vw", 8):
        h("sin_titular_gigante", f"el texto mas grande mide {m.get('titularMax', 0):.1f}vw")
    # ---- panel
    if perfil == "panel":
        if len(m["kpiCirculo"]) >= 2:
            h("kpi_icono_circulo", f"{len(m['kpiCirculo'])} iconos en circulo de color junto a cifras ({m['kpiCirculo'][0]['sel']})")
        defecto = [hex_rgb(c) for c in (reglas.get("colores_graficas_por_defecto") or {}).get("lista", [])]
        for g in m["graficas"]:
            cols = [c for c in _colores(g["cols"]) if hls(c)[2] > 0.3 and 0.15 < hls(c)[1] < 0.85]
            tonos = []
            for c in cols:
                if all(abs(hls(c)[0] - t) > 18 for t in tonos):
                    tonos.append(hls(c)[0])
            por_defecto = any(_dist(c, d) < 18 for c in cols for d in defecto)
            if len(tonos) > u.get("max_colores_graficas", 5) - 1 or por_defecto:
                h("graficas_arcoiris", f"grafica {g['lib']} {g['tipo']}: {len(tonos)} tonos de color" + (" (colores por defecto de Chart.js/Excel)" if por_defecto else ""))
            if g["tipo"] in ("pie", "doughnut") and g["etiquetas"] > 5:
                h("tarta_3d", f"{g['tipo']} con {g['etiquetas']} porciones")
        color = [t for t in m["tarjetas"] if t["grad"] or ((lambda c: c and hls(c)[2] > 0.35 and 0.18 < hls(c)[1] < 0.82)(css_rgb(t["bg"])))]
        if len(color) >= 2:
            h("tarjetas_color_panel", f"{len(color)} tarjetas con fondo de color o degradado ({color[0]['sel']})")
        gordas = [s for s in m["sombras"] if s["blur"] > u.get("max_blur_sombra_px", 30)]
        if len(gordas) >= 3:
            h("sombras_gordas", f"{len(gordas)} elementos con sombra de mas de {u.get('max_blur_sombra_px', 30)} px")
        numericas = [c for c in m["celdas"] if c["txt"] and normal(c["txt"]).replace(" ", "").replace("€", "").replace("%", "").replace(",", "").replace(".", "").lstrip("+-").isdigit()]
        if numericas:
            sin_tab = [c for c in numericas if "tabular" not in str(c["nums"]) and "mono" not in str(c["fam"]).lower()]
            mal_alineadas = [c for c in numericas if c["alinea"] not in ("right", "end")]
            if len(sin_tab) > len(numericas) / 2 or len(mal_alineadas) > len(numericas) / 2:
                h("numeros_no_tabulares", f"{len(numericas)} celdas numericas: {len(sin_tab)} sin tabular-nums, {len(mal_alineadas)} sin alinear a la derecha")
        for s in m["sidebar"]:
            c = css_rgb(s["bg"])
            if "gradient" in str(s["img"]) or (c and hls(c)[2] > 0.35 and 195 <= hls(c)[0] <= 260 and hls(c)[1] < 0.4):
                h("sidebar_degradado", f"{s['sel']} {s['bg']}")
        redondas = [t for t in m["tarjetas"] if t["radio"] > u.get("max_radio_tarjeta_panel_px", 16)]
        if len(redondas) >= 3:
            h("radio_exagerado", f"{len(redondas)} tarjetas con radio > {u.get('max_radio_tarjeta_panel_px', 16)} px")
    fallas, avisos = [], []
    for cid, det in hall:
        c = nivel.get(cid, {})
        item = {"id": cid, "nombre": c.get("nombre", cid), "donde": det, "arreglo": c.get("arreglo", "")}
        (fallas if forzado.get(cid, c.get("nivel")) == "falla" else avisos).append(item)
    return {"perfil": perfil, "premium": premium, "objetivo": objetivo, "fallas": fallas, "avisos": avisos, "fecha": time.strftime("%Y-%m-%d %H:%M")}


def informe_md(r: dict) -> str:
    estado = "OK" if not r["fallas"] else f"{len(r['fallas'])} FALLAS"
    lin = [f"# Detector de cara de IA · {r['fecha']} · perfil {r['perfil']} · {estado}", "",
           f"Objetivo: `{r['objetivo']}`", "", "## Fallas (bloquean la entrega)"]
    lin += [f"- **{x['nombre']}** — {x['donde']}\n  - Arreglo: {x['arreglo']}" for x in r["fallas"]] or ["- Ninguna."]
    lin += ["", "## Avisos"] + ([f"- **{x['nombre']}** — {x['donde']}\n  - Arreglo: {x['arreglo']}" for x in r["avisos"]] or ["- Ninguno."])
    return "\n".join(lin) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Detector de 'cara de IA' de Nova (webs y paneles)")
    ap.add_argument("objetivo", help="index.html, carpeta con index.html o URL")
    ap.add_argument("--perfil", default="auto", choices=["auto", "web", "panel"])
    ap.add_argument("--premium", action="store_true", help="exige sangre, titular gigante y camara con scroll (solo si ya hay 3D)")
    ap.add_argument("--json", default="", help="guardar el resultado en JSON")
    a = ap.parse_args()
    if not a.objetivo.startswith("http") and not Path(a.objetivo).exists():
        print(f"[DETECTOR] No existe {a.objetivo}")
        return 2
    r = revisar(a.objetivo, a.perfil, a.premium)
    for x in r["fallas"]:
        print(f"[FALLA] {x['nombre']}: {x['donde']}\n        -> {x['arreglo']}")
    for x in r["avisos"]:
        print(f"[AVISO] {x['nombre']}: {x['donde']}\n        -> {x['arreglo']}")
    if not a.objetivo.startswith("http"):
        base = Path(a.objetivo).resolve()
        base = base if base.is_dir() else base.parent
        (base / "diseno").mkdir(exist_ok=True)
        (base / "diseno" / "detector_ia.md").write_text(informe_md(r), encoding="utf-8")
        print(f"[DETECTOR] Informe: {base / 'diseno' / 'detector_ia.md'}")
    if a.json:
        Path(a.json).write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[DETECTOR] Perfil {r['perfil']}: {len(r['fallas'])} fallas, {len(r['avisos'])} avisos -> {'OK' if not r['fallas'] else 'NO ENTREGAR'}")
    return 1 if r["fallas"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
