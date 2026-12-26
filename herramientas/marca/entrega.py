"""Kit y manual de una marca (24/12/2026). Lo lanza `marca.py entrega <carpeta>`.

Deja en marca/entrega/: logos/svg (letras ya en trazos), logos/png (transparentes), avatar.png, colores/paleta.json,
fuentes/ y manual/manual.html + manual.pdf. Todo sale de los archivos de las fases: lo que no este escrito NO se inventa,
se omite y se avisa.
"""

from __future__ import annotations

import base64
import html
import json
import re
import shutil
from pathlib import Path

import trazos

VERSIONES = ["logo.svg", "logo_reducido.svg", "monograma.svg", "logo_1tinta.svg", "logo_negativo.svg"]
MAX_DIF = 0.6  # % de pixeles distintos que se admite al pasar letras a trazos (bordes suavizados)


def rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def luz(h: str) -> float:
    c = [v / 255 for v in rgb(h)]
    c = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contraste(a: str, b: str) -> float:
    x, y = sorted((luz(a), luz(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def cmyk(h: str) -> str:
    r, g, b = (v / 255 for v in rgb(h))
    k = 1 - max(r, g, b)
    if k > 0.999:
        return "0 0 0 100"
    return " ".join(str(round(100 * (1 - v - k) / (1 - k))) for v in (r, g, b)) + f" {round(k * 100)}"


def campo(texto: str, etiqueta: str) -> str:
    """Valor de la linea `- **Etiqueta** (...): valor` (o `... -> valor`). '' si no esta o sigue pendiente."""
    for linea in texto.splitlines():
        plano = linea.replace("*", "").strip(" -")
        if plano.lower().startswith(etiqueta.lower()):
            v = plano.split("->", 1)[1] if "->" in plano else plano.split(":", 1)[1] if ":" in plano else ""
            v = re.sub(r"^3 adjetivos que SÍ es y 3 que NO es:\s*", "", v.strip())
            return "" if "[PENDIENTE" in v else v
    return ""


def frases(texto: str, etiqueta: str) -> list[str]:
    v = campo(texto, etiqueta)
    return [x.strip(" «»\"“”.") for x in re.split(r"\s*(?:·|\||;)\s*", v) if x.strip()]


def _lee(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


def colores_base(paleta: list[dict]) -> dict[str, str]:
    """papel = el mas claro, tinta = el mas oscuro, principal = el primero que no es papel ni tinta (o la tinta)."""
    hx = [c["hex"].lower() for c in paleta]
    papel, tinta = max(hx, key=luz), min(hx, key=luz)
    otros = [h for h in hx if h not in (papel, tinta)]
    principal = otros[0] if otros else tinta
    return {"papel": papel, "tinta": tinta, "principal": principal, "sobre": papel if contraste(papel, principal) >= contraste(tinta, principal) else tinta}


def _manual(m: Path, d: dict, svgs: dict[str, str], fuentes, avisos: list[str]) -> str:
    e = html.escape
    est, voz, rutas = _lee(m / "estrategia.md"), _lee(m / "voz.md"), _lee(m / "rutas.md")
    cliente = json.loads(_lee(m / "estado.json") or "{}").get("cliente", "")
    c = colores_base(d["paleta"])
    ft = d["fuentes"]["titulares"]
    fx = d["fuentes"].get("texto") or ft
    if not fx.get("familia"):
        fx = ft

    def bloque(t: str, v: str) -> str:
        if not v:
            avisos.append(f"manual: sin «{t}» (no esta escrito en las fases)")
            return ""
        return f"<div class='b'><h3>{e(t)}</h3><p>{e(v)}</p></div>"

    def img(n: str) -> str:
        return f"<div class='lg'>{svgs[n]}</div>"

    lema = campo(voz, "Lema")
    pags = [f"<section class='portada'><div class='grande'>{svgs['logo_negativo.svg']}</div>"
            f"<footer><span>Manual de marca</span><span>{e(lema)}</span></footer></section>"]
    pos = campo(est, "Posicionamiento")
    pags.append(f"<section class='pie'><h2>La idea</h2><p class='idea'>{e(pos)}</p><div class='tres'>"
                + bloque("Propósito", campo(est, "Propósito")) + bloque("La verdad del negocio", campo(est, "La verdad del negocio"))
                + bloque("Personalidad", campo(est, "Personalidad")) + "</div></section>")
    si, no = frases(voz, "5 frases que SÍ"), frases(voz, "5 frases que NUNCA")
    pags.append("<section class='voz'><div class='lado'><h2>Cómo habla</h2><p>" + e(campo(voz, "Cómo habla")) + "</p></div><div><h3>Así sí</h3><ul>"
                + "".join(f"<li>{e(x)}</li>" for x in si) + "</ul><div class='no'><h3>Así no</h3><p>"
                + " ".join(f"<s>{e(x)}.</s>" for x in no) + "</p></div></div></section>")
    pags.append(f"<section class='logo'><h2>El logo</h2><div class='escena'>{img('logo.svg')}</div></section>")
    pags.append("<section><h2>Versiones</h2><div class='ver'>"
                f"<figure>{img('logo_reducido.svg')}<figcaption>Reducido: espacios pequeños</figcaption></figure>"
                f"<figure>{img('monograma.svg')}<figcaption>Símbolo: avatar, icono, sello</figcaption></figure>"
                f"<figure>{img('logo_1tinta.svg')}<figcaption>Una tinta: bordado, grabado, sello</figcaption></figure>"
                f"<figure class='osc'>{img('logo_negativo.svg')}<figcaption>Negativo: sobre color y foto oscura</figcaption></figure></div></section>")
    lg = d.get("logo", {})
    minimo = lg.get("tamano_minimo_px") or 32
    pags.append("<section><h2>Uso correcto</h2><div class='dos'><div><div class='aire'>" + img("logo.svg") + "</div><h3>Zona de respeto</h3><p>"
                + e(lg.get("zona_respeto") or "Deja libre alrededor, como mínimo, el alto del símbolo dividido entre dos.") + "</p></div>"
                f"<div><div class='mini'><div style='height:{int(minimo)}px'>{svgs['logo_reducido.svg']}</div></div><h3>Tamaño mínimo</h3>"
                f"<p>{int(minimo)} px de alto en pantalla. Por debajo, usa el símbolo.</p><h3>No lo hagas</h3>"
                "<p>Estirarlo, girarlo, cambiarle los colores, ponerle sombra o colocarlo sobre una foto con ruido.</p></div></div></section>")
    muestras = []
    for x in d["paleta"]:
        h = x["hex"].lower()
        letra = "#ffffff" if contraste("#ffffff", h) >= contraste("#000000", h) else "#000000"
        peso = re.search(r"\d+", str(x.get("uso", "")))
        muestras.append(f"<div style='background:{h};color:{letra};flex:{max(int(peso.group()) if peso else 15, 14)}'><b>{e(x.get('nombre') or h)}</b>"
                        f"<span>{h.upper()}<br>RGB {' '.join(map(str, rgb(h)))}<br>CMYK {e(x.get('cmyk') or cmyk(h))}</span></div>")
    pares = [(a["nombre"] or a["hex"], b["nombre"] or b["hex"], a["hex"], b["hex"], contraste(a["hex"], b["hex"]))
             for i, a in enumerate(d["paleta"]) for b in d["paleta"][i + 1:]]
    buenos = [p for p in sorted(pares, key=lambda p: -p[4]) if p[4] >= 4.5][:4]
    pags.append(f"<section><h2>Color</h2><div class='pal'>{''.join(muestras)}</div><div class='pares'>" + "".join(
        f"<span style='background:{p[3]};color:{p[2]}'>{e(p[0])} sobre {e(p[1])} · {p[4]:.1f}:1</span>" for p in buenos)
        + "</div><p class='nota'>Los CMYK son una conversión aproximada: pide a la imprenta una prueba de color.</p></section>")
    pags.append(f"<section><h2>Tipografía</h2><div class='dos'><div><p class='aa' style='font-family:\"{e(ft['familia'])}\"'>Aa</p><h3>{e(ft['familia'])}</h3>"
                f"<p>Titulares. {e(ft.get('porque', ''))}</p></div><div><p class='aa' style='font-family:\"{e(fx['familia'])}\";font-weight:400'>Aa</p>"
                f"<h3>{e(fx['familia'])}</h3><p>Textos. {e(fx.get('porque', ''))}</p><p>ABCDEFGHIJKLMNÑOPQRSTUVWXYZ<br>abcdefghijklmnñopqrstuvwxyz<br>0123456789 ¿? ¡! €</p>"
                "</div></div></section>")
    fo = d.get("fotografia", {})
    if any(fo.get(k) for k in ("luz", "encuadre", "que_se_ve")):
        fotos = [p for p in sorted((m / "fotos").glob("*")) if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")][:1]
        mime = "jpeg" if fotos and fotos[0].suffix.lower() in (".jpg", ".jpeg") else fotos[0].suffix[1:].lower() if fotos else ""
        foto = f"<img src='data:image/{mime};base64,{base64.b64encode(fotos[0].read_bytes()).decode()}' alt=''>" if fotos else ""
        if not foto:
            avisos.append("manual: la pagina de fotografia va sin foto (pon una en marca/fotos\\)")
        reglas = "".join(f"<div><h3>{t}</h3><p>{e(fo[k])}</p></div>" for t, k in (("Luz", "luz"), ("Encuadre", "encuadre"), ("Qué se ve", "que_se_ve")) if fo.get(k))
        pags.append(f"<section class='foto{' con' if foto else ''}'>{foto}<div><h2>Fotografía</h2>{reglas}</div></section>")
    else:
        avisos.append("manual: sin direccion de fotografia (identidad.json)")
    pags.append(f"<section class='app'><h2>En uso</h2><div class='usos'><div class='caja'><i>{svgs['monograma.svg']}</i></div>"
                f"<div class='avatar'>{svgs['monograma.svg']}</div><div class='tarj'>{svgs['logo.svg']}<small>{e(lema)}</small></div>"
                f"<div class='tela'><b></b>{svgs['logo_negativo.svg']}</div></div>"
                "<p class='nota'>Caja o bolsa, avatar, tarjeta y ropa de trabajo. Son ejemplos de colocación, no fotos de producto.</p></section>")
    if "Ruta elegida" in rutas and "[PENDIENTE" in rutas.split("Ruta elegida", 1)[1]:
        avisos.append("rutas.md: no pone que ruta se eligio")
    css = trazos.css_fuentes(fuentes) + f"""
@page{{size:297mm 210mm;margin:0}}*{{box-sizing:border-box;margin:0}}html{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
body{{font:400 15px/1.5 "{fx['familia']}",sans-serif;color:{c['tinta']};background:{c['papel']}}}
section{{position:relative;width:297mm;height:210mm;padding:16mm 18mm;overflow:hidden;page-break-after:always;background:{c['papel']}}}
h2,h3,.idea,.aa,li,.no p,.pal b{{font-family:"{ft['familia']}","{fx['familia']}",serif;font-weight:{ft.get('peso', 700)};line-height:1.06}}h2{{font-size:34px;margin-bottom:11mm}}
h3{{font-size:23px;margin-bottom:2.5mm}}p{{max-width:56ch}}ul{{list-style:none;padding:0}}svg{{display:block;width:100%;height:100%}}
.dos{{display:grid;grid-template-columns:1fr 1fr;gap:18mm}}.tres{{display:grid;grid-template-columns:repeat(3,1fr);gap:12mm;margin-top:auto;border-top:2px solid {c['tinta']};padding-top:6mm}}.pie{{display:flex;flex-direction:column}}
.portada{{background:{c['principal']};color:{c['sobre']};display:grid;place-items:center}}.grande{{width:205mm;height:80mm}}.portada footer{{position:absolute;inset:auto 18mm 15mm;display:flex;justify-content:space-between;font-size:20px}}
.idea{{font-size:67px;line-height:1.0;max-width:none;letter-spacing:-.01em;text-wrap:balance}}
.voz{{display:grid;grid-template-columns:72mm 1fr;gap:16mm;background:{c['principal']};color:{c['sobre']}}}.voz li{{font-size:41px;padding:0 0 4.2mm}}.voz h3{{font-family:inherit;font-weight:400;font-size:17px;margin-bottom:5mm}}.no{{margin-top:9mm;border-top:1px solid;padding-top:6mm}}.no p{{font-size:23px;line-height:1.35;max-width:none}}.no s{{text-decoration-thickness:1.5px;margin-right:.5em}}
.logo .escena{{position:absolute;inset:34mm 18mm 18mm;display:grid;place-items:center}}.escena .lg{{width:225mm;height:80mm}}
.ver{{display:grid;grid-template-columns:repeat(2,1fr);gap:6mm 7mm}}figure{{display:grid;grid-template-rows:64mm auto;gap:2.5mm}}figure .lg{{padding:14mm;border:1px solid {c['tinta']}2b}}figure.osc .lg{{background:{c['principal']};border:0}}figcaption{{font-size:15px}}
.aire{{padding:14mm;outline:1.5px dashed {c['tinta']}80;margin-bottom:8mm;height:92mm}}.aire .lg{{height:100%;outline:1px solid {c['tinta']}2b}}.mini{{height:92mm;display:grid;place-items:center;margin-bottom:8mm;border:1px solid {c['tinta']}2b}}.mini svg{{width:auto}}.mini~p{{margin-bottom:5mm}}
.pal{{display:flex;height:116mm;margin:0 -18mm}}.pal>div{{padding:6mm;display:flex;flex-direction:column;justify-content:space-between;min-width:0}}.pal>div:first-child{{padding-left:18mm}}.pal b{{font-size:26px}}.pal span{{font-size:14px}}
.pares{{display:flex;flex-wrap:wrap;gap:3mm;margin:8mm 0 4mm}}.pares span{{padding:2.4mm 4.5mm;font-size:16px;border:1px solid {c['tinta']}2b}}.nota{{font-size:13.5px;max-width:none}}
.aa{{font-size:330px;line-height:.86;margin-bottom:10mm}}
.foto{{background:{c['tinta']};color:{c['papel']}}}.foto>div{{display:grid;grid-template-columns:1fr;height:100%;align-content:space-between}}.foto h2{{margin:0}}.foto>div>div{{border-top:1px solid;padding-top:5mm;display:grid;grid-template-columns:60mm 1fr}}.foto p{{font-size:27px;line-height:1.25;max-width:32ch}}
.foto.con img{{position:absolute;inset:0 0 0 auto;width:54%;height:100%;object-fit:cover}}.foto.con>div{{width:43%}}.foto.con>div>div{{grid-template-columns:1fr}}.foto.con p{{font-size:20px}}
.usos{{display:grid;grid-template-columns:104mm 1fr 1fr;grid-template-rows:66mm 66mm;gap:6mm;margin-bottom:4mm}}.caja{{grid-row:1/3;background:{c['principal']};overflow:hidden;position:relative}}.caja i{{position:absolute;inset:14mm -42mm 14mm 12mm;background:{c['papel']};padding:16mm;border-radius:3mm}}
.avatar{{background:{c['papel']};border:1px solid {c['tinta']}2b;border-radius:50%;width:66mm;justify-self:center;padding:14mm}}.tarj{{background:#fff;padding:12mm;display:grid;grid-template-rows:1fr auto;gap:4mm;box-shadow:0 1px 5mm {c['tinta']}26}}.tarj svg{{min-height:0}}.tarj small{{font-size:14px;text-align:center}}
.tela{{grid-column:2/4;background:{c['tinta']};padding:17mm 34mm;position:relative}}.tela b{{position:absolute;inset:4mm;border:1.5px dashed {c['papel']}59}}
@media screen{{body{{background:#8b8b8b;padding:20px 0}}section{{margin:0 auto 20px}}}}
"""
    return (f"<!doctype html><html lang='es'><head><meta charset='utf-8'><meta name='viewport' content='width=1123'><title>Manual de marca · {e(cliente)}</title><style>{css}"
            f"</style></head><body>{''.join(pags)}</body></html>")


def generar(m: Path) -> tuple[list[str], list[str]]:
    """(errores, avisos). Con errores no se deja un kit a medias: lo anterior sigue intacto."""
    errores, avisos = [], []
    d = json.loads((m / "identidad.json").read_text(encoding="utf-8"))
    faltan = [n for n in VERSIONES if not (m / "logo" / n).exists()]
    if faltan:
        return ["faltan versiones del logo: " + ", ".join(faltan)], avisos
    try:
        fuentes = trazos.cargar_fuentes(m / "fuentes")
    except trazos.ErrorTrazos as ex:
        return [str(ex)], avisos
    hay = {f for x in fuentes for f in x.familias}
    for rol in ("titulares", "texto"):
        fam = (d["fuentes"].get(rol) or {}).get("familia", "")
        if fam and fam.lower() not in hay:
            errores.append(f"falta en marca/fuentes/ el .ttf de «{fam}» ({rol}); sin el, el manual saldria con otra letra")
    if errores:
        return errores, avisos
    from playwright.sync_api import sync_playwright
    svgs: dict[str, str] = {}
    tmp = m / "_entrega_nueva"
    shutil.rmtree(tmp, ignore_errors=True)  # carpeta de trabajo propia de esta herramienta
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        try:
            for n in VERSIONES:
                try:
                    svg, dif = trazos.convertir((m / "logo" / n).read_text(encoding="utf-8"), fuentes, nav)
                except trazos.ErrorTrazos as ex:
                    errores.append(f"{n}: {ex}")
                    continue
                if dif > MAX_DIF:
                    errores.append(f"{n}: al pasar las letras a trazos cambia un {dif:.1f} % de la imagen")
                svgs[n] = re.sub(r"^<\?xml[^>]*\?>\s*", "", svg)
            if errores:
                return errores, avisos
            for sub in ("logos/svg", "logos/png", "colores", "fuentes", "manual"):
                (tmp / sub).mkdir(parents=True, exist_ok=True)
            pag = nav.new_page(viewport={"width": 2048, "height": 2048})
            pag.set_default_timeout(15000)
            for n, svg in svgs.items():
                (tmp / "logos/svg" / n).write_text(svg, encoding="utf-8")
                for ancho in (512, 2048):
                    pag.set_content(f"<style>body{{margin:0}}svg{{display:block;width:{ancho}px;height:auto}}</style>{svg}")
                    pag.locator("svg").first.screenshot(path=str(tmp / "logos/png" / f"{Path(n).stem}_{ancho}.png"), omit_background=True)
            c = colores_base(d["paleta"])
            pag.set_viewport_size({"width": 1080, "height": 1080})
            pag.set_content(f"<style>body{{margin:0;background:{c['papel']};height:1080px;display:grid;place-items:center}}svg{{width:620px;height:620px}}</style>{svgs['monograma.svg']}")
            pag.screenshot(path=str(tmp / "logos/png/avatar_1080.png"))
            (tmp / "colores/paleta.json").write_text(json.dumps(
                [{"nombre": x.get("nombre"), "hex": x["hex"], "rgb": x.get("rgb") or " ".join(map(str, rgb(x["hex"]))),
                  "cmyk": x.get("cmyk") or cmyk(x["hex"]), "cmyk_aproximado": not x.get("cmyk"), "uso": x.get("uso")} for x in d["paleta"]],
                ensure_ascii=False, indent=1), encoding="utf-8")
            for p in (m / "fuentes").iterdir():
                if p.name.lower() != "desktop.ini" and p.is_file():
                    shutil.copy2(p, tmp / "fuentes" / p.name)
            if not any("ofl" in p.name.lower() or "licen" in p.name.lower() for p in (m / "fuentes").iterdir()):
                avisos.append("fuentes: no esta el archivo de licencia; comprueba que se pueden entregar al cliente")
            (tmp / "manual/manual.html").write_text(_manual(m, d, svgs, fuentes, avisos), encoding="utf-8")
            pag.goto((tmp / "manual/manual.html").as_uri())
            pag.evaluate("document.fonts.ready.then(() => 1)")
            pag.pdf(path=str(tmp / "manual/manual.pdf"), prefer_css_page_size=True, print_background=True)
        finally:
            nav.close()
    dest = m / "entrega"
    if dest.exists() and any(p.name.lower() != "desktop.ini" for p in dest.iterdir()):
        from datetime import datetime
        viejo = m / "_backups" / f"entrega_{datetime.now():%Y%m%d_%H%M%S}"
        viejo.parent.mkdir(exist_ok=True)
        shutil.move(str(dest), str(viejo))
        avisos.append(f"la entrega anterior esta en {viejo.relative_to(m)}")
    shutil.copytree(tmp, dest, dirs_exist_ok=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return errores, avisos
