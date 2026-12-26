"""REFERENCIAS PARA ESTUDIAR, NO MOLDES (el usuario, 05/12: «pedirlo desde un molde seria usar lo mismo para 100 webs»).
No se conecta a web.py ni se monta tal cual: Nova las mira como referencia en el estudio de diseno (web.py diseno).
Moldes de pagina de los 3 estilos (29/11/2026.
Cada molde es una web de verdad que el usuario aprobo (8/10) con los textos y medios sacados a contenido.json:
  pro   = Kora Coffee Co.   (cadena / producto: el producto manda, color con energia, escenario que cambia)
  chill = Belle Saison      (sereno / elegante: papel, serif, aire, luz del dia, un dia en horizontal)
  top   = ASCUA             (cinematico / capitulos: negro + un acento, letras 3D, video por capitulo, brasas)
Los efectos estan en plantillas/<estilo>/js y ya funcionan: Nova NO los toca, solo rellena contenido.
Marcado en textos: *palabra* -> cursiva/acento del estilo; salto de linea (\n) -> <br>.
"""

from __future__ import annotations

import html
import json
import re

FUENTES = {
    "pro": "family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&family=Inter:wght@400;500;600",
    "chill": "family=Cormorant+Garamond:ital,wght@0,300;0,400;0,500;1,300;1,400;1,500&family=Karla:wght@400;500&family=Homemade+Apple",
    "top": "family=Archivo:wdth,wght@62..125,400;62..125,600;62..125,800;62..125,900&family=JetBrains+Mono:wght@400;500",
}
SCRIPTS_GSAP = ('<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js"></script>\n'
                '<script src="https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/ScrollTrigger.min.js"></script>\n'
                '<script src="https://unpkg.com/lenis@1.1.18/dist/lenis.min.js"></script>')


def e(t) -> str:
    return html.escape(str(t if t is not None else ""), quote=True)


def m(t, etiqueta: str = "em") -> str:
    """Texto con marcado minimo: *x* -> <em>x</em> (o <span>), \\n -> <br>."""
    s = e(t)
    s = re.sub(r"\*(.+?)\*", lambda x: f"<{etiqueta}>{x.group(1)}</{etiqueta}>", s)
    return s.replace("\n", "<br>")


class Medios:
    """Rutas de los medios por NOMBRE. foto -> assets/n.webp; recorte -> assets/n.png; video -> assets/video/n.mp4."""

    def __init__(self, c: dict, v: str):
        self.m = c.get("medios") or {}
        self.v = v

    def alt(self, n: str) -> str:
        return e((self.m.get(n) or {}).get("alt", ""))

    def foto(self, n: str) -> str:
        return f"assets/{n}.webp?v={self.v}"

    def recorte(self, n: str) -> str:
        return f"assets/{n}.png?v={self.v}"

    def video(self, n: str) -> str:
        return f"assets/video/{n}.mp4?v={self.v}"


def cabeza(c: dict, estilo: str, version: str, extra: str = "") -> str:
    colores = c.get("colores") or {}
    tokens = "".join(f"--{k.lstrip('-')}: {v};" for k, v in colores.items() if re.fullmatch(r"#[0-9A-Fa-f]{3,8}", str(v)))
    fuentes = c.get("fuentes_google") or FUENTES[estilo]
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(c.get('titulo_pagina'))}</title>
<meta name="description" content="{e(c.get('descripcion'))}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?{e(fuentes)}&display=swap" rel="stylesheet">
<link rel="stylesheet" href="css/estilo.css?v={version}">
{f'<style>:root {{ {tokens} }}</style>' if tokens else ''}
{extra}</head>"""


def datos_js(web: dict) -> str:
    return "<script>window.WEB = " + json.dumps(web, ensure_ascii=False).replace("</", "<\\/") + ";</script>"


def cinta(frases: list[str], sep: str) -> str:
    una = "".join(f"<span>{e(f)}</span><i>{sep}</i>" for f in frases)
    return f'<div class="cinta" aria-hidden="true"><div class="cinta__pista">\n    {una}\n    {una}\n  </div></div>'


# ------------------------------------------------------------------------------------------------- PRO
def pro(c: dict, v: str) -> str:
    M = Medios(c, v)
    ma, po, es, ca, ac, re_, ti, pie = (c.get(k) or {} for k in ("marca", "portada", "escenario", "cafe", "acompana", "recompensas", "tiendas", "pie"))
    nav = c.get("nav") or ["Bebidas", "Nuestro café", "Recompensas", "Tiendas"]
    anclas = ["#bebidas", "#cafe", "#recompensas", "#tiendas"]
    items = es.get("items") or []
    web = {"escenario": {"items": [{"color": i.get("color"), "palabra": i.get("palabra")} for i in items]},
           "cafe": {"opciones": [{"texto": o.get("texto")} for o in ca.get("opciones") or []]}}
    sello = e(ma.get("sello") or (ma.get("nombre") or "?")[:1])
    bebidas = "\n        ".join(f'<img class="beb" src="{M.recorte(i["medio"])}" alt="{M.alt(i["medio"])}">' for i in items)
    fichas = "\n        ".join(f'<li class="ficha"><span class="n">{k + 1:02d}</span><h3>{e(i.get("nombre"))}</h3><p>{e(i.get("texto"))}</p><b>{e(i.get("precio"))}</b></li>'
                               for k, i in enumerate(items))
    opciones = ca.get("opciones") or []
    botones = "".join(f'<button role="tab" aria-selected="{"true" if k == 0 else "false"}" data-t="{k}">{e(o.get("nombre"))}</button>' for k, o in enumerate(opciones))
    origen = "".join(f"<li><b>{e(a)}</b><span>{e(b)}</span></li>" for a, b in ca.get("origenes") or [])
    horas = "".join(f"<li><b>{e(a)}</b><span>{e(b)}</span></li>" for a, b in ti.get("horas") or [])
    meta, actual = int(re_.get("meta", 25)), int(re_.get("actual", 18))
    return f"""{cabeza(c, "pro", v)}
<body>
<header class="cab">
  <a class="marca" href="#inicio" aria-label="{e(ma.get('nombre'))}, inicio"><span class="marca__sello">{sello}</span><span>{e(ma.get('nombre'))} <small>{e(ma.get('apellido'))}</small></span></a>
  <nav class="cab__nav" aria-label="Secciones">{''.join(f'<a href="{a}">{e(t)}</a>' for t, a in zip(nav, anclas))}</nav>
  <a class="boton boton--claro iman" href="#tiendas">{e(c.get('boton_cab', 'Pide ahora'))}</a>
</header>

<main>
  <section id="inicio" class="temporada">
    <p class="temporada__fondo" aria-hidden="true">{e(po.get('fondo'))}</p>
    <div class="temporada__texto">
      <p class="chip">{e(po.get('chip'))}</p>
      <h1>{m(po.get('titulo'), 'span')}</h1>
      <p>{e(po.get('texto'))}</p>
      <div class="temporada__acciones"><a class="boton iman" href="#bebidas">{e(po.get('boton'))}</a><span class="precio">{e(po.get('precio'))}</span></div>
    </div>
    <div class="temporada__caja"><img class="temporada__bebida" src="{M.recorte(po.get('medio', ''))}" alt="{M.alt(po.get('medio', ''))}"></div>
  </section>

  {cinta(c.get('cinta') or [], '✦')}

  <section id="bebidas" class="escenario" aria-labelledby="bebidas-t" style="height: {len(items) * 104}svh; background: {e(items[0].get('color') if items else '')}">
    <div class="escenario__fijo">
      <h2 id="bebidas-t" class="escenario__titulo">{m(es.get('titulo'))}</h2>
      <p class="escenario__nombre" aria-hidden="true">{e(items[0].get('palabra') if items else '')}</p>
      <div class="escenario__bebidas">
        {bebidas}
      </div>
      <ol class="escenario__fichas" role="list">
        {fichas}
      </ol>
      <div class="escenario__puntos" aria-hidden="true">{'<i></i>' * len(items)}</div>
    </div>
  </section>

  <section id="cafe" class="cafe" aria-labelledby="cafe-t">
    <p class="cafe__gigante" aria-hidden="true">{e(ca.get('gigante'))}</p>
    <img class="cafe__granos" src="{M.recorte(ca.get('medio_fondo', ''))}" alt="" aria-hidden="true">
    <img class="cafe__bolsas" src="{M.recorte(ca.get('medio', ''))}" alt="{M.alt(ca.get('medio', ''))}">
    <div class="cafe__texto">
      <h2 id="cafe-t">{m(ca.get('titulo'))}</h2>
      <div class="tuestes" role="tablist" aria-label="{e(ca.get('etiqueta_opciones', 'Opciones'))}">
        {botones}
      </div>
      <p class="tueste__desc">{e(opciones[0].get('texto') if opciones else '')}</p>
      <ul class="origen" role="list">{origen}</ul>
    </div>
  </section>

  <section class="acompana">
    <img src="{M.recorte(ac.get('medio', ''))}" alt="{M.alt(ac.get('medio', ''))}">
    <div><h2>{m(ac.get('titulo'))}</h2><p>{e(ac.get('texto'))}</p><b class="precio">{e(ac.get('precio'))}</b></div>
  </section>

  <section id="recompensas" class="recompensas" aria-labelledby="rec-t">
    <div class="recompensas__texto">
      <h2 id="rec-t">{m(re_.get('titulo'))}</h2>
      <p>{e(re_.get('texto'))}</p>
      <a class="boton boton--claro iman" href="#tiendas">{e(re_.get('boton'))}</a>
    </div>
    <div class="tarjeta" aria-label="Ejemplo de tarjeta">
      <div class="tarjeta__cab"><span class="marca__sello">{sello}</span><span>{e(re_.get('tarjeta'))}</span></div>
      <p class="tarjeta__n"><span data-contar="{actual}">0</span><small>/{meta} ★</small></p>
      <div class="tarjeta__barra"><i style="--p: {round(actual / max(meta, 1) * 100)}%"></i></div>
      <p class="tarjeta__pie">{e(re_.get('pie'))}</p>
    </div>
  </section>

  <section id="tiendas" class="tiendas" aria-labelledby="tiendas-t">
    <figure class="tiendas__foto"><img src="{M.foto(ti.get('medio', ''))}" alt="{M.alt(ti.get('medio', ''))}"></figure>
    <div class="tiendas__panel">
      <h2 id="tiendas-t">{m(ti.get('titulo'))}</h2>
      <form class="buscar" data-resultado="{e(ti.get('resultado'))}" onsubmit="event.preventDefault(); this.querySelector('output').textContent=this.dataset.resultado;">
        <label for="cp">{e(ti.get('etiqueta', 'Código postal o ciudad'))}</label>
        <div class="buscar__fila"><input id="cp" name="cp" placeholder="{e(ti.get('ejemplo', 'Ej. 28013'))}" autocomplete="postal-code"><button class="boton" type="submit">{e(ti.get('boton', 'Buscar'))}</button></div>
        <output aria-live="polite"></output>
      </form>
      <ul class="horas" role="list">{horas}</ul>
    </div>
  </section>
</main>

<footer class="pie">
  <p class="pie__firma">{e(pie.get('firma', ma.get('nombre')))}</p>
  <p class="pie__legal">{e(pie.get('legal'))}</p>
</footer>

{datos_js(web)}
{SCRIPTS_GSAP}
<script src="js/app.js?v={v}" defer></script>
</body>
</html>
"""


# ------------------------------------------------------------------------------------------------- CHILL
def chill(c: dict, v: str) -> str:
    M = Medios(c, v)
    po, ma, du, ca, dia, no, sa, ve = (c.get(k) or {} for k in ("portada", "manifiesto", "dulce", "carta", "dia", "nota", "salon", "venir"))
    nav = c.get("nav") or ["Inicio", "Carta", "La casa", "Venir"]
    anclas = ["#inicio", "#carta", "#casa", "#venir"]
    web = {"ambiente": c.get("ambiente") or {}}
    lineas = " ".join(f'<span class="ln">{m(x)}</span>' for x in po.get("lineas") or [])
    trozos = ma.get("trozos") or ["", "", ""]
    parrafos = "\n      ".join(f"<p>{e(p)}</p>" for p in ma.get("parrafos") or [])
    fichas = "".join(f'<p class="ficha">{e(f)}</p>' for f in ma.get("fichas") or [])
    flota = du.get("medio_flota", "")
    flotan = "".join(f'<img class="f f{k}" src="{M.recorte(flota)}" alt="">' for k in range(1, 5)) if flota else ""
    platos = "\n      ".join(
        f'<li class="plato p{k + 1}"><div class="foto"><img src="{M.recorte(p["medio"])}" alt="{M.alt(p["medio"])}"></div>'
        f'<h3>{m(p.get("nombre"))}</h3><p>{e(p.get("texto"))}</p><b>{e(p.get("precio"))}</b></li>' for k, p in enumerate(ca.get("items") or []))
    horas = "\n        ".join(
        f'<li class="hora"><figure><img src="{M.foto(h["medio"])}" alt="{M.alt(h["medio"])}"></figure><p class="hora__h">{e(h.get("hora"))}</p>'
        f'<h3>{m(h.get("titulo"))}</h3><p>{e(h.get("texto"))}</p></li>' for h in dia.get("horas") or [])
    datos = "\n      ".join(f"<p>{e(x)}</p>" for x in ve.get("lineas") or [])
    tel = e(ve.get("tel", "+34600000000"))
    amb = c.get("ambiente") or {}
    return f"""{cabeza(c, "chill", v)}
<body>
<div class="velo" aria-hidden="true"><canvas id="humo"></canvas></div>
<div class="cursor" aria-hidden="true"></div>
<button class="ambiente" type="button" aria-pressed="false"><span class="ambiente__ondas" aria-hidden="true"><i></i><i></i><i></i></span><span class="ambiente__txt">{e(amb.get('apagado', 'Escuchar el salón'))}</span></button>

<header class="cab">
  <nav class="cab__nav" aria-label="Secciones">
    {''.join(f'<a href="{a}">{e(t)}</a>' for t, a in zip(nav, anclas))}
  </nav>
</header>

<main>
  <section id="inicio" class="hoja hoja--portada">
    <div class="portada__texto">
      <h1 class="portada__titulo">{lineas}</h1>
      <p class="portada__lead">{e(po.get('texto'))}</p>
    </div>
    <figure class="portada__foto" data-onda><img src="{M.foto(po.get('medio', ''))}" alt="{M.alt(po.get('medio', ''))}"></figure>
    <a class="baja" href="#manifiesto" aria-label="Bajar"><svg viewBox="0 0 64 24" aria-hidden="true"><circle cx="12" cy="12" r="11"/><path d="M12 12h48m-6-5 6 5-6 5"/></svg></a>
    <p class="ficha ficha--esquina">{e(po.get('ficha'))}</p>
  </section>

  {cinta(c.get('cinta') or [], '·')}

  <section id="manifiesto" class="hoja hoja--manifiesto">
    <p class="trozo trozo--a">{m(trozos[0])}</p>
    <p class="trozo trozo--b">{m(trozos[1] if len(trozos) > 1 else '')}</p>
    <p class="trozo trozo--c">{m(trozos[2] if len(trozos) > 2 else '')}</p>
    <img class="pieza" src="{M.recorte(ma.get('medio', ''))}" alt="{M.alt(ma.get('medio', ''))}">
    <div class="manifiesto__col">
      <p class="anos">{m(ma.get('anos'))}</p>
      {parrafos}
      <a class="boton-fino" href="#carta">{e(ma.get('boton', 'Ver la carta'))}</a>
    </div>
    <div class="fichas">{fichas}</div>
  </section>

  <section class="hoja hoja--dulce">
    <div class="flotan" aria-hidden="true">{flotan}</div>
    <img class="dulce__tarta" src="{M.recorte(du.get('medio', ''))}" alt="{M.alt(du.get('medio', ''))}">
    <h2 class="dulce__titulo">{m(du.get('titulo'))}</h2>
  </section>

  <section id="carta" class="hoja hoja--carta" aria-labelledby="carta-t">
    <h2 id="carta-t" class="carta__titulo">{m(ca.get('titulo'))}</h2>
    <ul class="collage" role="list">
      {platos}
    </ul>
  </section>

  <section class="dia" aria-labelledby="dia-t">
    <div class="dia__fijo">
      <h2 id="dia-t" class="dia__titulo">{m(dia.get('titulo'))}</h2>
      <ol class="dia__pista" role="list">
        {horas}
      </ol>
    </div>
  </section>

  <section class="nota-sec" aria-label="Una nota de la casa">
    <div class="nota">
      <p class="nota__a">{e(no.get('saludo'))}</p>
      <p class="nota__t">{e(no.get('texto'))}</p>
      <p class="nota__f">{e(no.get('firma'))}</p>
    </div>
  </section>

  <section id="casa" class="hoja hoja--salon">
    <figure class="salon__foto" data-onda><img src="{M.foto(sa.get('medio', ''))}" alt="{M.alt(sa.get('medio', ''))}"></figure>
    <div class="salon__texto">
      <h2>{m(sa.get('titulo'))}</h2>
      <p>{e(sa.get('texto'))}</p>
    </div>
  </section>

  <section id="venir" class="hoja hoja--venir">
    <h2 class="venir__firma">{m(ve.get('firma'))}</h2>
    <div class="venir__datos">
      {datos}
      <a class="boton-fino" href="tel:{tel}">{e(ve.get('boton', 'Reservar'))}</a>
    </div>
    <p class="pie">{e(c.get('pie'))}</p>
  </section>
</main>

{datos_js(web)}
{SCRIPTS_GSAP}
<script src="js/humo.js?v={v}" defer></script>
<script src="js/app.js?v={v}" defer></script>
<script src="js/chill.js?v={v}" defer></script>
</body>
</html>
"""


# ------------------------------------------------------------------------------------------------- TOP
def top(c: dict, v: str) -> str:
    M = Medios(c, v)
    po, mz, es, fi, ca, ll, ve = (c.get(k) or {} for k in ("portada", "mezcla", "estalla", "firma", "carta", "llevar", "ven"))
    nav = c.get("nav") or ["CARTA", "TIENDA", "PEDIR"]
    marca = c.get("marca", "")
    web = {"marca_3d": c.get("marca_3d") or marca}
    importmap = ('<script type="importmap">{ "imports": { "three": "https://unpkg.com/three@0.170.0/build/three.module.js", '
                 '"three/addons/": "https://unpkg.com/three@0.170.0/examples/jsm/" } }</script>\n')
    ingredientes = "\n      ".join(
        f'<li><img src="{M.recorte(i["medio"])}" alt="{M.alt(i["medio"])}"><span>{k + 1:02d} · {e(i.get("nombre", "").upper())}</span><p>{e(i.get("texto"))}</p></li>'
        for k, i in enumerate(mz.get("items") or []))
    capitulos = "\n  ".join(
        f'<section class="capitulo" data-cap>\n    <video class="capitulo__media" src="{M.video(k["video"])}" poster="{M.foto(k["poster"])}" muted loop playsinline preload="none"></video>\n'
        f'    <div class="capitulo__texto"><h2 class="palabra">{e(k.get("palabra"))}</h2><p>{e(k.get("texto"))}</p></div>\n  </section>' for k in c.get("capitulos") or [])
    lista = "".join(f"<li><span>{e(a)}</span><b>{e(b)}</b></li>" for a, b in fi.get("lista") or [])
    carta = "\n      ".join(
        f'<li><img src="{M.foto(p["medio"])}" alt="{M.alt(p["medio"])}"><div><b>{e(p.get("nombre"))}</b><span>{e(p.get("precio"))}</span></div><p>{e(p.get("nota"))}</p></li>'
        for p in ca.get("items") or [])
    tel = e(ve.get("tel", "+34600000000"))
    return f"""{cabeza(c, "top", v, importmap)}
<body class="cargando">
<div class="progreso" aria-hidden="true"><i></i></div>
<div class="precarga" aria-hidden="true"><div class="grano"></div><div class="precarga__barra"><i></i></div><p>{e(c.get('precarga', 'CARGANDO'))}</p></div>
<canvas id="brasas" aria-hidden="true"></canvas>

<header class="cab">
  <a class="cab__marca" href="#inicio">{e(marca)}</a>
  <nav class="cab__nav" aria-label="Secciones"><a href="#carta">{e(nav[0])}</a><a href="#llevar">{e(nav[1])}</a><a class="cab__pedir" href="#ven">{e(nav[2])}</a></nav>
</header>

<main>
  <section id="inicio" class="portada">
    <video class="portada__video" src="{M.video(po.get('video', ''))}" poster="{M.foto(po.get('poster', ''))}" muted loop playsinline autoplay preload="auto"></video>
    <div class="portada__sombra"></div>
    <canvas id="letras" aria-hidden="true"></canvas>
    <h1 class="portada__h1">{e(marca)}</h1>
    <p class="portada__sub">{e(po.get('sub'))}</p>
  </section>

  <section class="mezcla" aria-labelledby="mezcla-t">
    <p class="etiqueta">{e(mz.get('etiqueta'))}</p>
    <h2 id="mezcla-t" class="mezcla__t">{e(mz.get('titulo'))}</h2>
    <ol class="ingredientes" role="list">
      {ingredientes}
    </ol>
  </section>

  <section class="estalla" aria-label="{e(es.get('palabra'))}">
    <img class="estalla__img" src="{M.foto(es.get('medio', ''))}" alt="{M.alt(es.get('medio', ''))}">
    <p class="estalla__t" aria-hidden="true">{e(es.get('palabra'))}</p>
  </section>

  {capitulos}

  {cinta(c.get('cinta') or [], '●')}

  <section class="firma" aria-labelledby="firma-t">
    <figure class="firma__foto glitch"><img src="{M.foto(fi.get('medio', ''))}" alt="{M.alt(fi.get('medio', ''))}"></figure>
    <div class="firma__texto">
      <p class="etiqueta">{e(fi.get('etiqueta'))}</p>
      <h2 id="firma-t" class="firma__t glitch-t" data-t="{e(fi.get('nombre'))}">{e(fi.get('nombre'))}</h2>
      <p>{e(fi.get('texto'))}</p>
      <ul class="firma__lista" role="list">{lista}</ul>
      <div class="firma__comprar"><b>{e(fi.get('precio'))}</b><a class="boton" href="#ven">{e(fi.get('boton'))}</a></div>
    </div>
  </section>

  <section id="carta" class="carta" aria-labelledby="carta-t">
    <h2 id="carta-t" class="gigante">{e(ca.get('titulo'))}</h2>
    <ul class="rejilla" role="list">
      {carta}
    </ul>
  </section>

  <section id="llevar" class="llevar" aria-labelledby="llevar-t">
    <img class="llevar__bolsa" src="{M.recorte(ll.get('medio', ''))}" alt="{M.alt(ll.get('medio', ''))}">
    <div class="llevar__texto">
      <h2 id="llevar-t" class="gigante">{m(ll.get('titulo'))}</h2>
      <p>{e(ll.get('texto'))}</p>
      <div class="firma__comprar"><b>{e(ll.get('precio'))}</b><a class="boton" href="#ven">{e(ll.get('boton'))}</a></div>
    </div>
  </section>

  <section id="ven" class="ven">
    <img class="ven__foto" src="{M.foto(ve.get('medio', ''))}" alt="{M.alt(ve.get('medio', ''))}">
    <div class="ven__texto">
      <h2 class="gigante">{m(ve.get('titulo'))}</h2>
      <p>{e(ve.get('datos'))}</p>
      <a class="boton" href="tel:{tel}">{e(ve.get('boton'))}</a>
    </div>
  </section>
</main>

<footer class="pie"><p>{e(c.get('pie'))}</p></footer>

{datos_js(web)}
{SCRIPTS_GSAP}
<script type="module" src="js/letras.js?v={v}"></script>
<script src="js/app.js?v={v}" defer></script>
</body>
</html>
"""


MOLDES = {"pro": pro, "chill": chill, "top": top}
