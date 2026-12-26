r"""
NOVA · AGENCIA DE MARCA (30/11/2026, Claude con el usuario). Branding desde cero por fases, con el "vale" del usuario en cada
puerta. El metodo esta en almacen/skills/agencia-marca/SKILL.md (lo manda leer el carril 'marca').

  nuevo   <carpeta> "<cliente>"                 -> crea <carpeta>/marca\ con una plantilla por fase
  estado  <carpeta>                             -> fase actual, lo que falta ([PENDIENTE]) y que skills leer
  aprobar <carpeta> <fase> --frase "<literal>"  -> apunta el "vale" del usuario (solo con SU frase)
  logo    <carpeta>                             -> revisa los SVG de marca/logo\, MIDE si se ven y saca prueba_logo.png
  entrega <carpeta>                             -> letras a trazos, PNG, avatar, paleta, fuentes y manual (HTML y PDF)

Fases: 0 briefing · 1 investigacion · 2 estrategia · 3 verbal · 4 visual · 5 manual
Uso: <PYTHON> "<NOVA_HOME>/antigravity/herramientas/marca/marca.py" <orden> ...
Salida 0 = OK, 1 = falta algo (leer lo que imprime), 2 = mal llamado.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PLANTILLAS = AQUI / "plantillas"
SKILLS = "<NOVA_HOME>/antigravity/almacen/skills/"
PEND = "[PENDIENTE]"
RE_MOTIVO = re.compile(r"\[PENDIENTE:\s*[^\]]{6,}\]")  # lo que no se sabe se deja CON su motivo: [PENDIENTE: lo mira el cliente]
MIN_COMPETIDORES = 5
VERSIONES = ("logo_reducido.svg", "monograma.svg", "logo_1tinta.svg", "logo_negativo.svg")

FASES = [
    {"id": "briefing", "puesto": "Cuentas", "archivos": ["briefing.md"], "skills": [],
     "que": "Saca los datos al cliente (preguntas de briefing.md). Lo que no se sepa queda [PENDIENTE]: no inventes."},
    {"id": "investigacion", "puesto": "Estratega", "archivos": ["investigacion.md"], "skills": ["brand-md"],
     "que": "10-15 competidores CON URL, lo que se repite en el sector, mapa de posicionamiento y el hueco libre."},
    {"id": "estrategia", "puesto": "Estratega", "archivos": ["estrategia.md"], "skills": ["brand-md"],
     "que": "Plataforma de marca en una pagina. Ofrece la segunda opinion de Claude antes de aprobar."},
    {"id": "verbal", "puesto": "Redactora", "archivos": ["naming.md", "voz.md"],
     "skills": ["brand-naming", "brand-guidelines", "gemini-humanizer-prose"],
     "que": "Nombre (si hace falta; dominio, Instagram y OEPM los confirma el usuario), lema y tono de voz."},
    {"id": "visual", "puesto": "Disenadora", "archivos": ["rutas.md", "identidad.json", "logo/logo.svg"],
     "skills": ["moodboard-builder", "logo-brief-writer", "brand-identity", "color-palette-builder",
                "typography-system", "gemini-brand-tokens"],
     "que": "2-3 rutas -> el usuario elige UNA -> identidad.json + logos SVG en marca/logo/ -> marca.py logo. "
            "Ofrece la segunda opinion de Claude antes de aprobar."},
    {"id": "manual", "puesto": "Produccion", "archivos": ["aplicaciones.md"], "skills": ["brand-design", "brand-guidelines"],
     "que": "Rellena aplicaciones.md y lanza marca.py entrega: hace el manual y el kit en marca/entrega/ (letras a trazos)."},
]
IDS = [f["id"] for f in FASES]


def dir_marca(carpeta: str) -> Path:
    return Path(carpeta).resolve() / "marca"


def leer_estado(m: Path) -> dict:
    try:
        return json.loads((m / "estado.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_estado(m: Path, est: dict) -> None:
    (m / "estado.json").write_text(json.dumps(est, ensure_ascii=False, indent=1), encoding="utf-8")


def fase_actual(est: dict) -> int:
    apro = est.get("aprobaciones", {})
    for i, f in enumerate(FASES):
        if f["id"] not in apro:
            return i
    return len(FASES)


def _campos(texto: str, claves=()) -> list[tuple[str, str]]:
    """[(etiqueta, valor)] de cada linea `- etiqueta: valor`. Lo que sigue debajo (hasta otro campo o titulo) es su valor.
    claves: etiquetas de la plantilla, que tambien valen sin guion delante."""
    out: list[list[str]] = []
    for linea in texto.splitlines():
        t = linea.replace("*", "").strip()
        if t.startswith("#"):
            out.append(["", ""])
            continue
        crudo = t.lstrip("- ").strip()
        m = re.match(r"(.{3,}?[:?])(?:\s|$)(.*)", crudo)
        if m and (t.startswith("-") or "[PENDIENTE" in t or _clave(m.group(1)) in claves):
            out.append([m.group(1), m.group(2)])
        elif out and crudo:
            out[-1][1] += " " + crudo
    return [(_clave(e), v.strip()) for e, v in out if e]


def _sin_guia(p: Path) -> str:
    """El texto sin la linea de instrucciones (`Fase N · ...`), que nombra [PENDIENTE] sin serlo."""
    return re.sub(r"^Fase \d .*$", "", p.read_text(encoding="utf-8"), flags=re.M)


def _clave(etiqueta: str) -> str:
    return re.sub(r"[^a-z0-9áéíóúñ]+", " ", re.sub(r"\([^)]*\)", " ", etiqueta.lower())).strip()[:28].strip()


def faltas_md(p: Path) -> list[str]:
    """Campos de la plantilla sin rellenar, vacios o borrados, y requisitos propios de cada archivo."""
    t = _sin_guia(p)
    if p.name == "naming.md" and re.search(r"^\W*Se queda:\s*(?!<)\S.+", t, re.M):
        return []  # ya tiene nombre: no hay que buscar otro
    faltas = []
    n = t.count(PEND)
    if n:
        faltas.append(f"{p.name}: {n} {PEND} sin rellenar (si de verdad no se sabe: [PENDIENTE: motivo])")
    plantilla = PLANTILLAS / p.name
    if plantilla.exists():
        pedidos = [c for c, v in _campos(_sin_guia(plantilla)) if PEND in v]
        tengo: dict[str, list[str]] = {}
        for c, v in _campos(t, set(pedidos)):
            tengo.setdefault(c, []).append(v)
        def llenos(c: str) -> int:  # vale la etiqueta acortada («Paleta» por «Paleta y de donde sale cada color»)
            return sum(len(v) >= 2 for k, vs in tengo.items() if k == c or (len(k) >= 4 and c.startswith(k + " ")) for v in vs)
        malos = [c for c in dict.fromkeys(pedidos) if llenos(c) < pedidos.count(c)]
        if malos:
            faltas.append(f"{p.name}: vacio o borrado: " + ", ".join(malos))
        motivos = len(RE_MOTIVO.findall(t))
        total = _sin_guia(plantilla).count(PEND)
        if motivos * 2 > total:
            faltas.append(f"{p.name}: {motivos} de {total} datos siguen sin saberse: con menos de la mitad no se puede decidir")
    if p.name == "investigacion.md":
        urls = {re.sub(r"^https?://(www\.)?", "", u).rstrip("/.,;)|").lower() for u in re.findall(r"https?://[^\s|)>]+", t)}
        if len(urls) < MIN_COMPETIDORES:
            faltas.append(f"{p.name}: {len(urls)} fuentes con enlace (minimo {MIN_COMPETIDORES}; lo suyo, 10-15)")
    if p.name == "rutas.md":
        rutas = re.findall(r"^## Ruta [A-Z]\b(.*)$", t, re.M)
        if len(rutas) < 2 or any("[nombre]" in x or len(x.strip(" ·-:")) < 2 for x in rutas):
            faltas.append(f"{p.name}: hacen falta 2 o 3 rutas con su nombre")
        if len(t.split("## Ruta elegida", 1)[-1].strip()) < 3 or "## Ruta elegida" not in t:
            faltas.append(f"{p.name}: no pone que ruta eligio el usuario")
    return faltas


def faltas_fase(m: Path, i: int) -> list[str]:
    """Lo que impide aprobar la fase. [] = completa."""
    faltas = []
    for nombre in FASES[i]["archivos"]:
        p = m / nombre
        if not p.exists():
            faltas.append(f"falta {nombre}")
        elif p.suffix == ".md":
            faltas += faltas_md(p)
        elif p.suffix == ".json":
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except ValueError as e:
                faltas.append(f"{nombre}: JSON roto ({e})")
                continue
            hexes = [c.get("hex", "") for c in d.get("paleta", [])]
            if len(hexes) < 2 or not all(re.fullmatch(r"#[0-9a-fA-F]{6}", h or "") for h in hexes):
                faltas.append(f"{nombre}: la paleta necesita al menos 2 colores con su HEX completo")
            for rol in ("titulares", "texto"):
                if not (d.get("fuentes", {}).get(rol) or {}).get("familia"):
                    faltas.append(f"{nombre}: falta la fuente de {rol}")
    if FASES[i]["id"] == "visual":
        faltas += [f"falta logo/{n}" for n in VERSIONES if not (m / "logo" / n).exists()]
    if FASES[i]["id"] == "manual":
        ent = m / "entrega"
        pide = ["logos/svg/logo.svg", "logos/png/logo_2048.png", "colores/paleta.json", "manual/manual.html", "manual/manual.pdf"]
        faltan = [x for x in pide if not (ent / x).exists()]
        if faltan:
            faltas.append("entrega/ sin " + ", ".join(faltan) + " (lanza: marca.py entrega)")
        faltas += [f"entrega: {p.name} aun lleva letras sin pasar a trazos" for p in sorted((ent / "logos" / "svg").glob("*.svg"))
                   if "<text" in p.read_text(encoding="utf-8", errors="replace")]
        viejos = [n for n in ("logo.svg", *VERSIONES) if (m / "logo" / n).exists() and (ent / "manual/manual.pdf").exists()
                  and (m / "logo" / n).stat().st_mtime > (ent / "manual/manual.pdf").stat().st_mtime]
        if viejos:
            faltas.append("el logo ha cambiado despues de la entrega: repite marca.py entrega")
    return faltas


# ------------------------------------------------------------------------------------------------ nuevo
def orden_nuevo(a) -> int:
    m = dir_marca(a.carpeta)
    if (m / "estado.json").exists():
        print(f"[MARCA] Ya existe {m}. Mira: marca.py estado \"{a.carpeta}\"")
        return 1
    for sub in ("logo", "fuentes", "bocetos", "entrega"):
        (m / sub).mkdir(parents=True, exist_ok=True)
    fecha = datetime.now().strftime("%d/%m/%Y")
    for p in sorted(PLANTILLAS.iterdir()):
        destino = m / p.name
        if not destino.exists():
            destino.write_text(p.read_text(encoding="utf-8").replace("{cliente}", a.cliente).replace("{fecha}", fecha),
                               encoding="utf-8")
    guardar_estado(m, {"cliente": a.cliente, "creado": datetime.now().isoformat(timespec="seconds"), "aprobaciones": {}})
    print(f"[MARCA] Proyecto de marca creado en {m}")
    return orden_estado(a)


# ------------------------------------------------------------------------------------------------ estado
def orden_estado(a) -> int:
    m = dir_marca(a.carpeta)
    est = leer_estado(m)
    if not est:
        print(f"[MARCA] No hay proyecto de marca en {m}. Crealo: marca.py nuevo \"{a.carpeta}\" \"<cliente>\"")
        return 1
    actual = fase_actual(est)
    print(f"[MARCA] {est.get('cliente', '?')} · {m}")
    for i, f in enumerate(FASES):
        ap = est["aprobaciones"].get(f["id"])
        if ap:
            print(f"  [OK] {i} {f['id']:<14} aprobada el {ap['fecha']} · \"{ap['frase'][:60]}\"")
        elif i == actual:
            print(f"  [>>] {i} {f['id']:<14} EN CURSO")
        else:
            print(f"  [  ] {i} {f['id']}")
    if actual >= len(FASES):
        print("[MARCA] Las 6 fases estan aprobadas. Comprueba que marca/entrega/ tiene el kit completo.")
        return 0
    f = FASES[actual]
    print(f"\nFASE {actual} · {f['id'].upper()} (puesto: {f['puesto']})")
    print(f"  Que hacer: {f['que']}")
    if f["skills"]:
        print("  Lee en 1 lote: " + " | ".join(f"{SKILLS}{s}/SKILL.md" for s in f["skills"]))
    faltas = faltas_fase(m, actual)
    if faltas:
        print("  Falta: " + " · ".join(faltas))
    else:
        print("  Archivos completos: ensenale el resumen al usuario y espera su 'vale'.")
    print(f"  Al recibir su 'vale': marca.py aprobar \"{a.carpeta}\" {f['id']} --frase \"<lo que dijo, literal>\"")
    return 0


# ------------------------------------------------------------------------------------------------ aprobar
def orden_aprobar(a) -> int:
    m = dir_marca(a.carpeta)
    est = leer_estado(m)
    if not est:
        print(f"[MARCA] No hay proyecto de marca en {m}.")
        return 1
    fase = a.fase if a.fase in IDS else (IDS[int(a.fase)] if a.fase.isdigit() and int(a.fase) < len(IDS) else "")
    if not fase:
        print(f"[MARCA] Fase desconocida '{a.fase}'. Fases: {', '.join(IDS)}")
        return 2
    i, actual = IDS.index(fase), fase_actual(est)
    if fase in est["aprobaciones"]:
        print(f"[MARCA] La fase {fase} ya estaba aprobada.")
        return 0
    if i != actual:
        print(f"[MARCA] NO: la fase en curso es {IDS[actual] if actual < len(IDS) else 'ninguna'}. Se aprueban en orden.")
        return 1
    frase = (a.frase or "").strip()
    if len(frase) < 2:
        print("[MARCA] NO: hace falta la frase LITERAL del usuario (--frase). Sin su 'vale' no se aprueba.")
        return 1
    faltas = faltas_fase(m, i)
    if faltas:
        print("[MARCA] NO se puede aprobar todavia: " + " · ".join(faltas))
        return 1
    if fase == "visual":
        errores = revisar_logos(m / "logo")[0] + medir_logos(m / "logo")[0]
        if errores:
            print("[MARCA] NO: el logo tiene errores (marca.py logo): " + " · ".join(errores))
            return 1
    motivos = [f"{n}: {x}" for n in FASES[i]["archivos"] if n.endswith(".md")
               for x in RE_MOTIVO.findall((m / n).read_text(encoding="utf-8"))]
    est["aprobaciones"][fase] = {"fecha": datetime.now().strftime("%d/%m/%Y %H:%M"), "frase": frase,
                                 "pendientes_que_quedan": motivos}
    guardar_estado(m, est)
    print(f"[MARCA] Fase {fase} aprobada.")
    if motivos:
        print("[MARCA] AVISO: quedan datos por saber (apuntados): " + " · ".join(motivos))
    return orden_estado(a)


# ------------------------------------------------------------------------------------------------ logo
NOMBRES_COLOR = {"black": "#000000", "white": "#ffffff", "red": "#ff0000"}
RE_COLOR = re.compile(r"(?:fill|stroke|stop-color|color)\s*[:=]\s*[\"']?\s*(#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|[a-zA-Z]+)")


def colores(texto: str) -> set[str]:
    out = set()
    for c in RE_COLOR.findall(texto):
        c = c.strip().lower()
        if c in ("none", "transparent", "currentcolor", "inherit", "url"):
            continue
        if re.fullmatch(r"#[0-9a-f]{3}", c):
            c = "#" + "".join(ch * 2 for ch in c[1:])
        out.add(NOMBRES_COLOR.get(c, c[:7] if c.startswith("#") else c))
    return out


def revisar_logos(d: Path) -> tuple[list[str], list[str]]:
    errores, avisos = [], []
    svgs = sorted(d.glob("*.svg"))
    if not (d / "logo.svg").exists():
        errores.append("falta logo/logo.svg (el principal)")
    for p in svgs:
        t = p.read_text(encoding="utf-8", errors="replace")
        try:
            raiz = ET.fromstring(t)
        except ET.ParseError as e:
            errores.append(f"{p.name}: SVG roto ({e})")
            continue
        tags = {el.tag.split("}")[-1] for el in raiz.iter()}
        if not raiz.get("viewBox"):
            errores.append(f"{p.name}: sin viewBox (no escala bien)")
        if "image" in tags or "data:image" in t:
            errores.append(f"{p.name}: lleva una imagen incrustada: un logo tiene que ser vector puro")
        if "script" in tags:
            errores.append(f"{p.name}: lleva <script>")
        if "text" in tags:
            avisos.append(f"{p.name}: tiene <text>: para imprenta o bordado hay que pasarlo a trazos")
        cols = colores(t)
        if "1tinta" in p.name or "una_tinta" in p.name:
            if len(cols) > 1:
                errores.append(f"{p.name}: la version de una tinta usa {len(cols)} colores ({', '.join(sorted(cols))})")
            if tags & {"linearGradient", "radialGradient", "filter"}:
                errores.append(f"{p.name}: la version de una tinta no puede llevar degradados ni filtros")
        elif len(cols) > 3:
            avisos.append(f"{p.name}: {len(cols)} colores (un logo aguanta 3 como mucho)")
        if tags & {"filter"}:
            avisos.append(f"{p.name}: lleva filtros/sombras (mal para bordar e imprimir)")
    return errores, avisos


def _contrastes(rgba, fondo):
    """(contraste de cada pixel con el color que mas se repite, colores planos) sobre un fondo liso."""
    import numpy as np
    a = rgba[..., 3:4].astype(float) / 255
    px = (rgba[..., :3] * a + np.array(fondo) * (1 - a)).round().astype(np.uint8)
    cod = (px[..., 0].astype(np.uint32) << 16) | (px[..., 1].astype(np.uint32) << 8) | px[..., 2]
    vals, inv, n = np.unique(cod, return_inverse=True, return_counts=True)
    base = np.stack([vals >> 16 & 255, vals >> 8 & 255, vals & 255], 1) / 255
    lin = np.where(base <= 0.04045, base / 12.92, ((base + 0.055) / 1.055) ** 2.4)
    lum = lin @ np.array([0.2126, 0.7152, 0.0722])
    k = int(n.argmax())
    con = (np.maximum(lum, lum[k]) + 0.05) / (np.minimum(lum, lum[k]) + 0.05)
    resto = max(int(n.sum() - n[k]), 1)
    flojos = [f"#{int(vals[j]):06x}" for j in range(len(vals)) if j != k and n[j] > resto * 0.06 and con[j] < 1.6]
    return con[inv].reshape(cod.shape), flojos


def _css_fuentes(carpeta: Path) -> str:
    sys.path.insert(0, str(AQUI))
    import trazos
    out = []
    for p in sorted(carpeta.glob("*.ttf")) if carpeta.is_dir() else []:
        try:
            out.append(trazos.css_fuentes([trazos.Fuente(p)]))
        except trazos.ErrorTrazos:
            continue  # `entrega` lo dira con su motivo; aqui solo se mide
    return "".join(out)


def _familias_sin_ttf(p: Path, css: str) -> list[str]:
    t = p.read_text(encoding="utf-8", errors="replace")
    if "<text" not in t:
        return []
    fams = {f.split(",")[0].strip(" '\"").lower() for f in re.findall(r"font-family\s*[:=]\s*[\"']?([^;\"<>}]+)", t)}
    return sorted(f for f in fams if f and f"font-family:'{f}'" not in css) or ([] if fams else ["(sin font-family)"])


def _se_corta(pag, p: Path, css: str) -> str:
    """Lados por los que el dibujo (con sus fuentes de marca/fuentes) pasa del viewBox. '' = cabe entero."""
    svg = re.sub(r"^\s*<\?xml[^>]*\?>", "", p.read_text(encoding="utf-8", errors="replace"))
    pag.set_content(f"<style>{css}</style><div style='width:900px'>{svg}</div>")
    return pag.evaluate("""async () => { await Promise.all([...document.fonts].map(f => f.load().catch(() => 0)));
      const s = document.querySelector('svg'), v = s && s.viewBox.baseVal; if (!v || !v.width) return '';
      const b = s.getBBox(), m = 0.01 * Math.max(v.width, v.height), l = [];
      if (b.x < v.x - m) l.push('la izquierda'); if (b.y < v.y - v.height * 0.6) l.push('arriba');
      if (b.x + b.width > v.x + v.width + m) l.push('la derecha'); if (b.y + b.height > v.y + v.height * 1.6) l.push('abajo');
      return l.join(' y '); }""")


def medir_logos(d: Path) -> tuple[list[str], list[str]]:
    """Pinta cada SVG y mide si SE VE (24/12: un logo casi blanco sobre blanco salia OK). Sin navegador es un error, no un OK."""
    errores, avisos = [], []
    svgs = [p for p in sorted(d.glob("*.svg")) if p.stat().st_size]
    if not svgs:
        return errores, avisos
    try:
        import numpy as np
        from PIL import Image
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        return [f"SIN COMPROBAR si el logo se ve: falta {e.name}"], avisos
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        pag = nav.new_page(viewport={"width": 1600, "height": 400})
        pag.set_default_timeout(10000)
        css = _css_fuentes(d.parent / "fuentes")
        for p in svgs:
            uri = "data:image/svg+xml;base64," + base64.b64encode(p.read_bytes()).decode()
            neg = "negativo" in p.stem
            fondo, donde = ((20, 20, 20), "oscuro") if neg else ((255, 255, 255), "claro")
            visto = {}
            fuera = _se_corta(pag, p, css)
            sin = _familias_sin_ttf(p, css)
            if sin:
                avisos.append(f"{p.name}: medido con otra letra, falta el .ttf de {', '.join(sin)} en marca/fuentes/")
            if fuera:
                (avisos if sin else errores).append(f"{p.name}: el dibujo se sale del viewBox por {fuera}: saldria cortado")
            for alto in (256, 32):
                pag.set_content(f'<body style="margin:0;background:transparent"><img src="{uri}" style="display:block;height:{alto}px;max-width:1600px">')
                try:
                    pag.wait_for_function("document.images[0].complete && document.images[0].naturalWidth > 0", timeout=4000)
                    cap = pag.locator("img").screenshot(omit_background=True)
                except Exception:  # noqa: BLE001 - SVG que el navegador no sabe pintar
                    break
                con, flojos = _contrastes(np.array(Image.open(io.BytesIO(cap)).convert("RGBA")), fondo)
                visto[alto] = (float((con >= (3 if alto == 256 else 2)).mean()) * 100, flojos)
            if len(visto) < 2:
                errores.append(f"{p.name}: el navegador no lo pinta")
            elif visto[256][0] < 0.4:
                errores.append(f"{p.name}: NO SE VE sobre fondo {donde} (contraste menor de 3:1 en casi todo)")
            else:
                if visto[256][1]:
                    avisos.append(f"{p.name}: hay una parte casi invisible sobre fondo {donde} ({', '.join(visto[256][1][:3])})")
                if visto[32][0] < 1.5:
                    (errores if p.stem in ("monograma", "logo_reducido") else avisos).append(f"{p.name}: a 32 px casi no se ve")
        nav.close()
    return errores, avisos


def hoja_prueba(d: Path) -> Path | None:
    svgs = sorted(d.glob("*.svg"))
    if not svgs:
        return None
    filas = []
    for p in svgs:
        uri = "data:image/svg+xml;base64," + base64.b64encode(p.read_bytes()).decode()
        celdas = "".join(f'<div class="c"><img src="{uri}" style="height:{s}px"><span>{s}px</span></div>'
                         for s in (16, 32, 64, 128, 256))
        filas.append(f'<h2>{p.name}</h2><div class="f claro">{celdas}<div class="c"><img src="{uri}" style="height:512px">'
                     f'<span>512px</span></div></div><div class="f oscuro">{celdas}</div>')
    html_ = ("<html><head><meta charset='utf-8'><style>body{font:14px sans-serif;margin:20px;background:#ddd}"
             "h2{margin:24px 0 6px}.f{display:flex;align-items:flex-end;gap:28px;padding:20px;flex-wrap:wrap}"
             ".f{width:max-content;min-width:1320px}.claro{background:#fff}.oscuro{background:#141414;color:#aaa}.c{display:flex;flex-direction:column;"
             "align-items:center;gap:6px}</style></head><body>" + "".join(filas) + "</body></html>")
    destino = d / "prueba_logo.png"
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        (d / "prueba_logo.html").write_text(html_, encoding="utf-8")
        print("[LOGO] Sin Playwright: abre logo/prueba_logo.html en el navegador para mirarlo.")
        return d / "prueba_logo.html"
    with sync_playwright() as pw:
        nav = pw.chromium.launch()
        pag = nav.new_page(viewport={"width": 1400, "height": 900})
        pag.set_content(html_)
        pag.screenshot(path=str(destino), full_page=True)
        nav.close()
    return destino


def orden_logo(a) -> int:
    m = dir_marca(a.carpeta)
    d = m / "logo"
    if not d.exists():
        print(f"[LOGO] No existe {d}. Crea el proyecto con marca.py nuevo.")
        return 1
    errores, avisos = revisar_logos(d)
    mal, ojo = medir_logos(d)
    errores, avisos = errores + mal, avisos + ojo
    for e in errores:
        print(f"[LOGO] ERROR {e}")
    for w in avisos:
        print(f"[LOGO] AVISO {w}")
    faltan = [n for n in VERSIONES if not (d / n).exists()]
    if faltan:
        print("[LOGO] AVISO faltan versiones: " + ", ".join(faltan))
    hoja = hoja_prueba(d)
    if hoja:
        print(f"[LOGO] Hoja de prueba: {hoja}  -> MIRALA: si a 32 px no se entiende, el logo no vale.")
    print("[LOGO] OK" if not errores else f"[LOGO] {len(errores)} error(es)")
    return 1 if errores else 0


def orden_entrega(a) -> int:
    m = dir_marca(a.carpeta)
    est = leer_estado(m)
    if "visual" not in est.get("aprobaciones", {}):
        print("[ENTREGA] NO: antes tiene que estar aprobada la fase visual (marca.py estado).")
        return 1
    sys.path.insert(0, str(AQUI))
    import entrega
    cortes = medir_logos(m / "logo")[0]  # el logo puede haber cambiado desde el vale
    errores, avisos = (cortes, []) if cortes else entrega.generar(m)
    for e in errores:
        print(f"[ENTREGA] ERROR {e}")
    for w in avisos:
        print(f"[ENTREGA] AVISO {w}")
    if errores:
        print("[ENTREGA] No se ha creado el kit.")
        return 1
    print(f"[ENTREGA] OK: {m / 'entrega'}  -> MIRA manual/manual.pdf pagina a pagina antes de ensenarlo.")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Agencia de marca de Nova (branding por fases con el vale del usuario)")
    sub = ap.add_subparsers(dest="orden", required=True)
    p = sub.add_parser("nuevo")
    p.add_argument("carpeta")
    p.add_argument("cliente")
    p = sub.add_parser("estado")
    p.add_argument("carpeta")
    p = sub.add_parser("aprobar")
    p.add_argument("carpeta")
    p.add_argument("fase", help="briefing|investigacion|estrategia|verbal|visual|manual (o 0-5)")
    p.add_argument("--frase", default="", help="lo que dijo el usuario, literal")
    for orden in ("logo", "entrega"):
        p = sub.add_parser(orden)
        p.add_argument("carpeta")
    a = ap.parse_args()
    return {"nuevo": orden_nuevo, "estado": orden_estado, "aprobar": orden_aprobar, "logo": orden_logo,
            "entrega": orden_entrega}[a.orden](a)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    sys.exit(main())
