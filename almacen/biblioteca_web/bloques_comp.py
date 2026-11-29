"""
BIBLIOTECA WEB DE NOVA · bloques de COMPOSICION (28/11/2026, Claude).

Para que las webs no salgan siempre "foto + cuadro encima + mismo orden". Añade al registro de bloques.py:
  - 4 portadas nuevas: titular_sangre (foto a sangre con titular gigante encima, sin caja), collage (rejilla rota
    con 3 fotos y el titular cruzando), indice (la portada ES el indice de productos, estilo Obys), poster (cartel
    suizo: rejilla estricta, cifra/palabra gigante y foto en columna).
  - manifiesto: una idea grande en texto (respiro entre secciones pesadas).
  - galeria: fotos a sangre en tira (scroll lateral) o mosaico asimetrico.
  - carta "indice" (lista tipografica grande) y reservar "gigante" (llamada a pantalla completa).
Se registra al importar (montar.py importa este modulo). Mismas reglas que bloques.py: solo datos reales o de
muestra declarados, solo variables de sistema.css, sin etiquetas en mayusculas encima de los titulos.
"""

from __future__ import annotations

import bloques as B
from bloques import accion_reserva, e, foto, icono, neg, pend


def _titulo(d: dict, clave: str, defecto: str) -> str:
    return e((d.get("_titulos") or {}).get(clave) or (d.get("_rotulos") or {}).get(clave) or defecto)


def _acciones(d: dict, secundaria: bool = True) -> str:
    acc = accion_reserva(d)
    prin = (f'<a class="boton boton--principal" href="{e(acc[1])}">{icono("phone" if acc[1].startswith("tel:") else "message-circle" if "wa.me" in acc[1] else "calendar")}'
            f'{e(acc[0])}</a>') if acc else ""
    sec = '<a class="enlace-flecha" href="#destacados">Ver qué hacemos</a>' if secundaria and d.get("destacados") else ""
    return f'<div class="acciones">{prin}{sec}</div>'


def _img(f: dict | None, clase: str = "", carga: str = "lazy") -> str:
    if not f:
        return ""
    return f'<img class="{clase}" src="{e(f["src"])}" alt="{e(f.get("alt"))}" loading="{carga}" decoding="async">'


CSS_COMUN = """
.enlace-flecha { display: inline-flex; align-items: center; gap: .5em; min-height: 44px; font-weight: 600; color: inherit;
  text-decoration: underline; text-decoration-color: transparent; text-underline-offset: .3em; transition: text-decoration-color .25s ease; }
.enlace-flecha::after { content: "→"; }
.enlace-flecha:hover, .enlace-flecha:focus-visible { text-decoration-color: currentColor; }
"""


# ---------------------------------------------------------------------------------------------- portadas nuevas
def hero_comp(d, v):
    n = neg(d)
    titular = pend(n.get("eslogan") or n.get("nombre"), "ESLOGAN")
    lead = pend(n.get("descripcion"), "DESCRIPCIÓN")
    f0, f1, f2 = foto(d, 0), foto(d, 1), foto(d, 2)
    if v == "titular_sangre" and f0:
        cuerpo = f"""<div class="hs__foto">{_img(f0, carga="eager")}</div>
  <div class="contenedor hs__texto">
    <h1 class="t-display hs__h1 revelar">{titular}</h1>
    <div class="hs__pie revelar"><p class="t-lead">{lead}</p>{_acciones(d)}</div>
  </div>"""
        css = """
.hero--titular_sangre { position: relative; min-height: min(100svh, 980px); display: grid; align-items: end; padding: 0; color: #fff; isolation: isolate; }
.hs__foto { position: absolute; inset: 0; z-index: -1; }
.hs__foto img { width: 100%; height: 100%; object-fit: cover; }
.hs__foto::after { content: ""; position: absolute; inset: 0; background: linear-gradient(to top, rgb(0 0 0 / .72), rgb(0 0 0 / .18) 55%, rgb(0 0 0 / .05)); }
.hs__texto { padding-block: clamp(32px, 6vw, 88px); display: grid; gap: clamp(20px, 3vw, 40px); }
.hs__h1 { font-size: clamp(3rem, 1rem + 9vw, 10rem); line-height: .92; max-width: 12ch; color: #fff; margin: 0; }
.hs__pie { display: grid; gap: 1rem; max-width: 46ch; }
.hs__pie .t-lead { color: rgb(255 255 255 / .9); }
.hero--titular_sangre .enlace-flecha { color: #fff; }
@media (min-width: 960px) { .hs__texto { grid-template-columns: 1.6fr 1fr; align-items: end; } }
"""
    elif v == "collage" and f0 and f1:
        cuerpo = f"""<div class="contenedor col__rejilla">
    <div class="col__f col__f1">{_img(f0, carga="eager")}</div>
    <div class="col__f col__f2">{_img(f1, carga="eager")}</div>
    {f'<div class="col__f col__f3">{_img(f2)}</div>' if f2 else ''}
    <h1 class="t-display col__h1 revelar"><span>{titular}</span></h1>
    <div class="col__pie revelar"><p class="t-lead">{lead}</p>{_acciones(d)}</div>
  </div>"""
        css = """
.hero--collage { padding-block: clamp(40px, 6vw, 96px) clamp(56px, 8vw, 120px); }
.col__rejilla { display: grid; grid-template-columns: repeat(12, 1fr); grid-auto-rows: minmax(40px, auto); gap: 16px; position: relative; }
.col__f { overflow: hidden; border-radius: var(--radius); }
.col__f img { width: 100%; height: 100%; object-fit: cover; }
.col__f1 { grid-column: 1 / 8; grid-row: 1 / 9; aspect-ratio: 4 / 5; }
.col__f2 { grid-column: 8 / 13; grid-row: 3 / 8; aspect-ratio: 3 / 4; }
.col__f3 { grid-column: 9 / 12; grid-row: 8 / 11; aspect-ratio: 1; }
.col__h1 { grid-column: 2 / 13; grid-row: 7 / 10; align-self: end; z-index: 1; margin: 0; font-size: clamp(2.8rem, 1rem + 6.5vw, 7.5rem);
  line-height: 1.08; max-width: 12ch; color: var(--ink); }
.col__h1 span { background: var(--bg); padding: .02em .22em; -webkit-box-decoration-break: clone; box-decoration-break: clone; }
.col__pie { grid-column: 1 / 8; grid-row: 10 / 12; display: grid; gap: 1rem; max-width: 46ch; }
@media (max-width: 759px) {
  .col__rejilla { grid-template-columns: repeat(6, 1fr); }
  .col__f1 { grid-column: 1 / 6; grid-row: 1 / 6; } .col__f2 { grid-column: 3 / 7; grid-row: 5 / 9; } .col__f3 { display: none; }
  .col__h1 { grid-column: 1 / 7; grid-row: 8 / 10; } .col__pie { grid-column: 1 / 7; grid-row: 10 / 12; }
}
"""
    elif v == "indice" and d.get("destacados"):
        items = "".join(
            f'<li class="ind__fila"><a href="#destacados" class="ind__a"><span class="ind__n">{e(x.get("nombre"))}</span>'
            f'<span class="ind__p">{e(x.get("precio") or x.get("etiqueta") or "")}</span></a>'
            f'{_img(foto(d, i + 1) or f0, "ind__foto")}</li>' for i, x in enumerate((d.get("destacados") or [])[:6]))
        cuerpo = f"""<div class="contenedor ind">
    <div class="ind__cab revelar"><h1 class="t-display ind__h1">{titular}</h1><div class="pila" style="--pila:1rem"><p class="t-lead">{lead}</p>{_acciones(d, False)}</div></div>
    <ol role="list" class="ind__lista">{items}</ol>
  </div>"""
        css = """
.hero--indice { padding-block: clamp(48px, 8vw, 120px); }
.ind__cab { display: grid; gap: 24px; margin-bottom: clamp(32px, 5vw, 64px); }
@media (min-width: 960px) { .ind__cab { grid-template-columns: 1.4fr 1fr; align-items: end; } }
.ind__h1 { margin: 0; font-size: clamp(2.6rem, 1rem + 6vw, 7rem); line-height: .95; max-width: 12ch; }
.ind__lista { list-style: none; margin: 0; padding: 0; border-top: 1px solid color-mix(in srgb, var(--ink) 25%, transparent); }
.ind__fila { position: relative; border-bottom: 1px solid color-mix(in srgb, var(--ink) 25%, transparent); }
.ind__a { display: flex; justify-content: space-between; align-items: baseline; gap: 24px; padding-block: clamp(14px, 2vw, 26px);
  text-decoration: none; color: inherit; }
.ind__n { font-family: var(--font-display); font-size: clamp(1.6rem, 1rem + 2.6vw, 3.6rem); line-height: 1.05; transition: translate .3s ease; }
.ind__p { font-variant-numeric: tabular-nums; color: var(--muted); white-space: nowrap; }
.ind__foto { position: absolute; right: 18%; top: 50%; width: clamp(160px, 18vw, 280px); aspect-ratio: 4 / 5; object-fit: cover;
  border-radius: var(--radius); translate: 0 -50%; opacity: 0; scale: .92; pointer-events: none; transition: opacity .25s ease, scale .35s ease; z-index: 2; }
@media (hover: hover) { .ind__fila:hover .ind__foto { opacity: 1; scale: 1; } .ind__fila:hover .ind__n { translate: 12px 0; } }
@media (hover: none) { .ind__foto { display: none; } }
"""
    elif v == "poster" and f0:
        hoy = (d.get("horario") or [{}])[0]
        meta = " · ".join(x for x in (n.get("direccion"), f"{hoy.get('abre', '')}–{hoy.get('cierra', '')}" if hoy.get("abre") else "", n.get("telefono")) if x)
        cuerpo = f"""<div class="contenedor pos">
    <p class="pos__meta t-small">{e(meta)}</p>
    <h1 class="t-display pos__h1 revelar">{titular}</h1>
    <div class="pos__foto">{_img(f0, carga="eager")}</div>
    <div class="pos__pie revelar"><p class="t-lead">{lead}</p>{_acciones(d)}</div>
  </div>"""
        css = """
.hero--poster { padding-block: clamp(32px, 5vw, 72px) clamp(56px, 8vw, 112px); }
.pos { display: grid; grid-template-columns: repeat(12, 1fr); gap: 16px 24px; align-items: start; }
.pos__meta { grid-column: 1 / -1; border-bottom: 2px solid var(--ink); padding-bottom: 12px; font-variant-numeric: tabular-nums; }
.pos__h1 { grid-column: 1 / 9; margin: 0; font-size: clamp(3rem, 1rem + 9vw, 11rem); line-height: .88; letter-spacing: -.03em; }
.pos__foto { grid-column: 9 / 13; grid-row: 2 / 4; aspect-ratio: 3 / 5; overflow: hidden; }
.pos__foto img { width: 100%; height: 100%; object-fit: cover; }
.pos__pie { grid-column: 1 / 7; display: grid; gap: 1rem; max-width: 44ch; }
@media (max-width: 859px) { .pos__h1, .pos__pie { grid-column: 1 / -1; } .pos__foto { grid-column: 1 / -1; grid-row: auto; aspect-ratio: 4 / 3; } }
"""
    else:
        return B_HERO(d, v if v in ("tipografico", "partido", "foto", "video") else "foto" if f0 else "tipografico")
    html_ = f'\n<section class="hero hero--{v}" id="inicio" aria-label="Presentación">{cuerpo}</section>'
    return html_, css + CSS_COMUN


# ---------------------------------------------------------------------------------------------- secciones nuevas
def manifiesto(d, v="grande"):
    texto = (d.get("_manifiesto") or "").strip()
    if not texto:
        return "", ""
    html_ = f"""
<section class="seccion man man--{v}" id="idea" aria-label="La idea">
  <div class="contenedor"><p class="man__t revelar" data-efecto="relleno">{e(texto)}</p></div>
</section>"""
    css = """
.man { padding-block: clamp(96px, 14vw, 220px); }
.man__t { font-family: var(--font-display); font-size: clamp(1.8rem, 1rem + 3.4vw, 4.4rem); line-height: 1.12; max-width: 22ch; margin: 0; letter-spacing: -.01em; }
.man--centro .man__t { margin-inline: auto; text-align: center; max-width: 18ch; }
"""
    return html_, css


def galeria(d, v="tira"):
    fotos = (d.get("fotos") or [])[1:]
    fotos = fotos[::-1][:6]  # empieza por las que menos se han visto (los destacados usan las primeras)
    if len(fotos) < 3:
        return "", ""
    titulo = _titulo(d, "galeria", "Así se vive")
    if v == "mosaico":
        items = "".join(f'<figure class="gal__m gal__m{i % 5}">{_img(f)}</figure>' for i, f in enumerate(fotos[:5]))
        cuerpo = f'<div class="contenedor"><h2 class="t-head gal__h">{titulo}</h2><div class="gal__mosaico">{items}</div></div>'
        css = """
.gal__h { margin-bottom: clamp(24px, 4vw, 48px); }
.gal__mosaico { display: grid; gap: 12px; grid-template-columns: repeat(6, 1fr); grid-auto-rows: clamp(90px, 11vw, 170px); }
.gal__m { margin: 0; overflow: hidden; border-radius: var(--radius); }
.gal__m img { width: 100%; height: 100%; object-fit: cover; }
.gal__m0 { grid-column: span 4; grid-row: span 3; } .gal__m1 { grid-column: span 2; grid-row: span 2; } .gal__m2 { grid-column: span 2; grid-row: span 2; }
.gal__m3 { grid-column: span 3; grid-row: span 2; } .gal__m4 { grid-column: span 3; grid-row: span 2; }
@media (max-width: 759px) { .gal__mosaico { grid-template-columns: repeat(2, 1fr); } .gal__m { grid-column: span 1 !important; grid-row: span 2 !important; } .gal__m0 { grid-column: span 2 !important; } }
"""
    else:
        items = "".join(f'<figure class="gal__t">{_img(f)}<figcaption class="t-small">{e(f.get("alt", ""))[:70]}</figcaption></figure>' for f in fotos)
        cuerpo = (f'<div class="contenedor"><h2 class="t-head gal__h">{titulo}</h2></div>'
                  f'<div class="gal__tira" tabindex="0" aria-label="Galería, desliza de lado">{items}</div>')
        css = """
.gal__h { margin-bottom: clamp(24px, 4vw, 48px); }
.gal__tira { display: flex; gap: clamp(12px, 2vw, 24px); overflow-x: auto; scroll-snap-type: x mandatory; padding-inline: var(--gutter); padding-bottom: 12px; }
.gal__t { flex: 0 0 clamp(260px, 34vw, 520px); margin: 0; scroll-snap-align: start; display: grid; gap: 10px; }
.gal__t:nth-child(odd) { flex-basis: clamp(220px, 26vw, 400px); }
.gal__t img { width: 100%; aspect-ratio: 4 / 5; object-fit: cover; border-radius: var(--radius); }
.gal__t figcaption { color: var(--muted); }
"""
    cuerpo = cuerpo.replace('<h2 class="t-head gal__h">', '<h2 class="t-head gal__h" id="galeria-t">', 1)
    return f'\n<section class="seccion" id="galeria" aria-labelledby="galeria-t">{cuerpo}</section>', css


def carta_comp(d, v="menu"):
    if v != "indice":
        return B_CARTA(d, v)
    cats = d.get("carta") or []
    if not cats:
        return "", ""
    def fila(x: dict) -> str:
        desc = f'<span class="ci__d">{e(x["descripcion"])}</span>' if x.get("descripcion") else ""
        return (f'<li class="ci__item"><span class="ci__n">{e(x.get("nombre"))}</span>'
                f'<span class="ci__p">{pend(x.get("precio"), "€")}</span>{desc}</li>')

    filas = "".join(f'<div class="ci__cat"><h3 class="ci__catn">{e(c.get("categoria"))}</h3><ul role="list">'
                    + "".join(fila(x) for x in c.get("items") or []) + "</ul></div>" for c in cats)
    html_ = f"""
<section class="seccion" id="carta" aria-labelledby="carta-t">
  <div class="contenedor ci">
    <h2 class="t-head ci__h" id="carta-t">{_titulo(d, "carta", "La carta")}</h2>
    <div class="ci__cuerpo">{filas}</div>
  </div>
</section>"""
    css = """
.ci { display: grid; gap: clamp(28px, 4vw, 56px); }
@media (min-width: 960px) { .ci { grid-template-columns: 1fr 2fr; } .ci__h { position: sticky; top: 96px; align-self: start; } }
.ci__cat + .ci__cat { margin-top: clamp(32px, 4vw, 56px); }
.ci__catn { font-size: var(--step-body); font-weight: 600; color: var(--accent); margin: 0 0 8px; }
.ci__item { display: grid; grid-template-columns: 1fr auto; gap: 2px 24px; padding-block: 14px; border-top: 1px solid color-mix(in srgb, var(--ink) 14%, transparent); }
.ci__n { font-family: var(--font-display); font-size: clamp(1.25rem, 1rem + 1.1vw, 2rem); line-height: 1.1; }
.ci__p { font-variant-numeric: tabular-nums; align-self: center; }
.ci__d { grid-column: 1 / -1; color: var(--muted); font-size: var(--step-small); max-width: 60ch; }
"""
    return html_, css


def reservar_comp(d, v="banda"):
    if v != "gigante":
        return B_RESERVAR(d, v)
    acc = accion_reserva(d)
    if not acc:
        return "", ""
    html_ = f"""
<section class="seccion seccion--campo resg" id="reservar" aria-labelledby="reservar-t">
  <div class="contenedor">
    <a class="resg__a" href="{e(acc[1])}"><span class="resg__t" id="reservar-t">{_titulo(d, "reservar", "¿Te guardamos sitio?")}</span>
      <span class="resg__sub">{e(acc[0])} →</span></a>
  </div>
</section>"""
    css = """
.resg { padding-block: clamp(96px, 14vw, 200px); }
.resg__a { display: grid; gap: 16px; text-decoration: none; color: inherit; }
.resg__t { font-family: var(--font-display); font-size: clamp(2.6rem, 1rem + 7vw, 8.5rem); line-height: .95; letter-spacing: -.02em; max-width: 14ch; }
.resg__sub { font-weight: 600; font-size: var(--step-lead); }
.resg__a:hover .resg__t, .resg__a:focus-visible .resg__t { text-decoration: underline; text-decoration-thickness: .06em; text-underline-offset: .12em; }
"""
    return html_, css


# ---------------------------------------------------------------------------------------------- registro
B_HERO, B_CARTA, B_RESERVAR = B.hero, B.carta, B.reservar
NUEVAS_PORTADAS = {"titular_sangre": {"fotos": True}, "collage": {"fotos": True}, "indice": {}, "poster": {"fotos": True}}


def registrar() -> None:
    if B.BLOQUES.get("_comp"):
        return
    B.BLOQUES["hero"]["fn"] = hero_comp
    B.BLOQUES["hero"]["variantes"].update(NUEVAS_PORTADAS)
    B.BLOQUES["carta"]["fn"] = carta_comp
    B.BLOQUES["carta"]["variantes"]["indice"] = {}
    B.BLOQUES["reservar"]["fn"] = reservar_comp
    B.BLOQUES["reservar"]["variantes"]["gigante"] = {}
    B.BLOQUES["manifiesto"] = {"categoria": "comun", "fn": manifiesto, "variantes": {"grande": {}, "centro": {}},
                               "usar": "la idea del negocio en una frase grande (respiro)", "datos": ["_manifiesto"]}
    B.BLOQUES["galeria"] = {"categoria": "comun", "fn": galeria, "variantes": {"tira": {"fotos": True}, "mosaico": {"fotos": True}},
                            "usar": "fotos del sitio y del ambiente", "datos": ["fotos[]"]}
    B.BLOQUES["_comp"] = True


registrar()
