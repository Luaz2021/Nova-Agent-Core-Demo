"""Piezas visuales del estudio de diseño (22/12/2026, Claude con el sí del usuario a la web B de «Merienda Larga»).
1. Crítica: un elemento FIJO (cápsula de reservar, botón flotante) que tapa texto o controles al bajar, y texto pegado al borde en móvil.
2. Conceptos: composición de portada distinta en cada uno, qué se recordará del negocio y que la foto enseñe lo que se vende.
No para nada por su cuenta: todo sale dentro del mensaje único del paso (conceptos, eleccion) o de la ronda de crítica."""

from __future__ import annotations

import re
import unicodedata

# ------------------------------------------------------------------------------------------------ 1. crítica en el navegador
PASO_VH = 0.08        # paso corto: un botón de 44 px pasa por debajo de otro fijo en menos de un cuarto de pantalla
BURBUJA = 72          # px: un botón redondo pequeño (WhatsApp) pasa por encima al bajar y no molesta; solo cuenta al final de la página
FRAC_TEXTO = 0.25     # parte de la línea de texto que queda debajo (o 90 px, en líneas largas)
FRAC_CONTROL = 0.3    # parte del botón o enlace que queda debajo
BORDE = 6             # px: texto más cerca que esto del borde de la pantalla en móvil

JS_FIJOS = r"""([burbuja, fTexto, fControl, borde, movil, fin]) => {
  const vw = innerWidth, vh = innerHeight;
  const T = e => (e.innerText || e.getAttribute('aria-label') || e.tagName).replace(/\s+/g, ' ').trim().slice(0, 45);
  const opac = el => { let o = 1; for (let e = el; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity); return o; };
  const ve = e => { const s = getComputedStyle(e); return s.visibility !== 'hidden' && s.display !== 'none' && opac(e) >= 0.5; };
  const recorta = (r, el) => {
    let x1 = Math.max(r.left, 0), y1 = Math.max(r.top, 0), x2 = Math.min(r.right, vw), y2 = Math.min(r.bottom, vh);
    for (let a = el.parentElement; a && a !== document.body && a !== document.documentElement; a = a.parentElement) {
      const s = getComputedStyle(a);
      if (s.overflowX !== 'visible' || s.overflowY !== 'visible') { const b = a.getBoundingClientRect();
        x1 = Math.max(x1, b.left); y1 = Math.max(y1, b.top); x2 = Math.min(x2, b.right); y2 = Math.min(y2, b.bottom); }
    }
    return x2 - x1 > 1 && y2 - y1 > 1 ? {l: x1, t: y1, r: x2, b: y2} : null;
  };
  const raizFija = el => { let f = null; for (let e = el; e && e !== document.body; e = e.parentElement) if (getComputedStyle(e).position === 'fixed') f = e; return f; };
  // --- piezas fijas que flotan sobre la página
  const piezas = [];
  for (const e of document.body.querySelectorAll('*')) {
    if (getComputedStyle(e).position !== 'fixed' || (e.parentElement && raizFija(e.parentElement)) || !ve(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.height > 0.4 * vh) {   // capa a pantalla completa: solo cuentan sus botones si la capa deja pasar los clics
      if (getComputedStyle(e).pointerEvents === 'none') for (const b of e.querySelectorAll('a,button')) if (ve(b)) piezas.push([e, b]);
      continue;
    }
    piezas.push([e, e]);
  }
  const flot = piezas.map(([raiz, e]) => ({raiz, e, r: e.getBoundingClientRect()})).filter(({raiz, e, r}) => {
    if (r.width < 8 || r.height < 8 || r.bottom <= 0 || r.top >= vh) return false;
    if (r.width >= 0.95 * vw && (r.top <= 2 || r.bottom >= vh - 2)) return false;                     // cabecera o barra inferior de lado a lado
    if (r.top < 0.15 * vh && (e.matches('header,nav,[role=banner],[role=navigation]') || e.querySelector('nav'))) return false;   // cabecera flotante
    if (/cookie/i.test((e.id || '') + ' ' + (typeof e.className === 'string' ? e.className : '') + ' ' + e.innerText)) return false;
    return fin || !(r.width <= burbuja && r.height <= burbuja);
  });
  // --- textos y controles de la página
  const NO = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEXTAREA', 'OPTION', 'TITLE']);
  const lineas = [];
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n; (n = tw.nextNode());) {
    const el = n.parentElement;
    if (!n.nodeValue.trim() || !el || NO.has(el.tagName) || el.closest('svg,[aria-hidden="true"]') || !ve(el)) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    for (const r of rg.getClientRects()) if (r.width > 1 && r.height > 1 && r.bottom > 0 && r.top < vh) lineas.push({el, r, texto: n.nodeValue.replace(/\s+/g, ' ').trim().slice(0, 45)});
  }
  const tapa = [];
  const mira = (f, el, caja, minimo, que, texto) => {
    if (f.raiz.contains(el) || raizFija(el)) return;
    const c = recorta(caja, el); if (!c) return;
    const l = Math.max(c.l, f.r.left), t = Math.max(c.t, f.r.top), r = Math.min(c.r, f.r.right), b = Math.min(c.b, f.r.bottom);
    if (r - l <= 2 || b - t <= 2) return;
    const parte = que === 'texto' ? ((b - t) >= 0.5 * (c.b - c.t) ? (r - l) / (c.r - c.l) : 0) : (r - l) * (b - t) / ((c.r - c.l) * (c.b - c.t));
    if (parte < minimo && !(que === 'texto' && parte > 0 && r - l >= 90)) return;                      // en una línea larga, 90 px ya son varias palabras
    const pila = document.elementsFromPoint((l + r) / 2, (t + b) / 2);
    const i = pila.findIndex(e => f.e.contains(e));
    const debajo = pila.find(e => !f.raiz.contains(e));
    if (i !== 0 || !debajo || !(debajo === el || debajo.contains(el) || el.contains(debajo))) return;
    // un contenedor transparente no tapa: tiene que haber fondo, imagen o texto propio encima
    let pinta = false;
    for (let e = pila[0]; e; e = e.parentElement) { const s = getComputedStyle(e);
      if (!/rgba\([^)]*,\s*0(\.[0-4]\d*)?\)|transparent/.test(s.backgroundColor) || s.backgroundImage !== 'none' || /^(IMG|SVG|CANVAS|VIDEO|PATH)$/i.test(e.tagName)) { pinta = true; break; }
      if (e === f.e) break; }
    if (pinta) tapa.push({fijo: T(f.e), que, texto: texto || T(el), parte: Math.round(parte * 100) / 100});
  };
  for (const f of flot) {
    for (const x of lineas) mira(f, x.el, x.r, fTexto, 'texto', x.texto);
    for (const c of document.querySelectorAll('a[href],button,input,select,textarea,[role=button]')) if (ve(c)) mira(f, c, c.getBoundingClientRect(), fControl, 'control');
  }
  // --- móvil: texto pegado al borde de la pantalla (las fotos sí pueden ir a sangre)
  const pegado = [];
  if (movil) for (const x of lineas) {
    if (raizFija(x.el) || parseFloat(getComputedStyle(x.el).fontSize) >= 64) continue;                // letra gigante: decoración
    const izq = x.r.left >= -1 && x.r.left < borde, der = x.r.right > vw - borde && x.r.right <= vw + 1;
    if (!izq && !der) continue;
    if (!recorta(x.r, x.el)) continue;
    let mueve = false;                                                                                 // cinta de texto en marcha
    for (let e = x.el; e && e !== document.body; e = e.parentElement) if (e.getAnimations().some(a => a.playState === 'running')) { mueve = true; break; }
    if (!mueve) pegado.push({texto: x.texto, x: Math.round(x.r.left), lado: izq ? 'izquierdo' : 'derecho', k: Math.round(x.r.left)});
  }
  return {tapa, pegado};
}"""

JS_PORTADA = r"""() => {
  const vw = innerWidth, vh = innerHeight, h1 = document.querySelector('h1'); if (!h1) return null;
  const rg = document.createRange(); rg.selectNodeContents(h1);
  const rs = [...rg.getClientRects()].filter(r => r.width > 1 && r.height > 1); if (!rs.length) return null;
  const t = {l: Math.min(...rs.map(r => r.left)), r: Math.max(...rs.map(r => r.right)), t: Math.min(...rs.map(r => r.top)), b: Math.max(...rs.map(r => r.bottom))};
  let m = null, area = 0;
  for (const e of document.querySelectorAll('img,video,canvas,picture')) {
    const s = getComputedStyle(e), r = e.getBoundingClientRect(); if (s.visibility === 'hidden' || s.display === 'none') continue;
    const w = Math.min(r.right, vw) - Math.max(r.left, 0), h = Math.min(r.bottom, vh) - Math.max(r.top, 0);
    if (w > 0 && h > 0 && w * h > area) { area = w * h; m = {l: Math.max(r.left, 0), r: Math.min(r.right, vw), t: r.top, b: r.bottom}; }
  }
  if (!m || area < 0.1 * vw * vh) return {dos_mitades: false};
  const pisa = Math.min(t.r, m.r) - Math.max(t.l, m.l), alto = Math.min(t.b, m.b) - Math.max(t.t, m.t);
  return {dos_mitades: (m.r - m.l) < 0.65 * vw && pisa < 0.08 * (t.r - t.l) && alto > 0.4 * (t.b - t.t)};
}"""


def medir_fijos(pag, w: int, h: int, total: int, espera_ms: int = 45) -> dict:
    """Baja la página a pasos cortos y junta lo que tapa cada elemento fijo y el texto pegado al borde (solo en móvil)."""
    maximo, y, res = max(0, total - h), 0, {"fijos": [], "pegados": []}
    args = [BURBUJA, FRAC_TEXTO, FRAC_CONTROL, BORDE, w < 600]
    vistos: set = set()
    while True:
        pag.evaluate(f"window.scrollTo({{top:{y},behavior:'instant'}})")
        pag.wait_for_timeout(espera_ms)
        m = pag.evaluate(JS_FIJOS, [*args, y >= maximo])
        for x in m["tapa"]:
            if ("f", x["fijo"], x["texto"]) not in vistos:
                vistos.add(("f", x["fijo"], x["texto"]))
                res["fijos"].append(dict(x, w=w, y=y))
        for x in m["pegado"]:
            if ("p", x["texto"]) not in vistos:
                vistos.add(("p", x["texto"]))
                res["pegados"].append(dict(x, w=w, y=y))
        if y >= maximo:
            return res
        y = min(maximo, y + round(h * PASO_VH))


def fallos_fijos(cap: dict) -> tuple[list[str], list[str]]:
    """Un renglón por elemento fijo y ancho, y otro para todo el texto pegado: son un arreglo cada uno, no veinte."""
    fallos, oks, grupos = [], [], {}
    for x in cap.get("fijos", []):
        grupos.setdefault((x["w"], x["fijo"]), []).append(x)
    for (w, fijo), xs in grupos.items():
        ej = ", ".join(f"{'el control' if x['que'] == 'control' else ''} «{x['texto']}»".strip() for x in sorted(xs, key=lambda x: x["que"])[:3])
        fallos.append(f"Elemento fijo que tapa contenido a {w}px: «{fijo}» pasa por encima de {ej}" + (f" y {len(xs) - 3} más" if len(xs) > 3 else "")
                      + ". Ocúltalo mientras pisa contenido, hazlo barra de lado a lado con su fondo o quítalo si la cabecera ya lleva esa acción")
    if not grupos:
        oks.append("Ningún elemento fijo tapa texto ni controles al bajar")
    peg = cap.get("pegados", [])
    if peg:
        ej = ", ".join(f"«{x['texto']}» (x={x['x']}, lado {x['lado']})" for x in peg[:3])
        fallos.append(f"Contenido sin el margen de la página a {peg[0]['w']}px: {ej}" + (f" y {len(peg) - 3} más" if len(peg) > 3 else "")
                      + ". La foto puede ir a sangre, el texto no; en un carrusel con scroll-snap falta `scroll-padding-inline` igual al margen")
    else:
        oks.append("El texto respeta el margen de la página en móvil")
    return fallos, oks


# ------------------------------------------------------------------------------------------------ 2. conceptos que arriesgan
COMPOSICIONES = {
    "producto-gigante": "el producto recortado, enorme, cortado por el borde o cruzando la pantalla, con el texto detrás o encima",
    "escena-a-sangre": "una sola escena ocupa toda la pantalla y el titular vive dentro de ella",
    "titular-objeto": "las letras son el objeto: se llenan, se cortan, se vierten o se usan como el producto",
    "mesa-cenital": "vista desde arriba con las piezas repartidas por toda la pantalla, sin columnas",
    "carta-portada": "la portada ya es la carta, el parte, el billete o el papel del oficio, listo para usar",
    "herramienta-en-uso": "la portada es algo que se maneja (se gira, se llena, se elige) y responde",
    "secuencia-vertical": "un objeto largo recorre la página de arriba abajo y todo cuelga de él",
    "dos-mitades": "titular a un lado y foto al otro: la salida fácil, como mucho en uno de los tres",
}
RECIENTES_COMPOSICION = 3
VACIAS = set("que una uno unas unos con por para del las los sus como esta este esto entre sobre desde hasta cada muy mas sin donde cuando mientras ella ellos "
             "todo toda todos web pagina visitante persona gente local negocio imagen foto plano vista cerca tarde manana noche dia hora luz".split())
TECNICAS = ("inercia", "mascara", "scroll", "parallax", "webgl", "shader", "animacion", "transicion", "secuencia", "suave", "elegante", "experiencia",
            "ambiente", "atmosfera", "acogedor", "calidez", "sensacion")


def _norm(t: str) -> str:
    t = re.sub(r"\bt[ée]s?\b", lambda m: "infuste" if "é" in m[0].lower() else m[0], t or "", flags=re.I)   # «té» es producto, «te» no
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def raices(t: str) -> set[str]:
    return {p[:5] for p in re.findall(r"[a-z]{3,}", _norm(t)) if p not in VACIAS}


def composicion_norm(v: str) -> str | None:
    n = re.sub(r"\s+", " ", _norm(v)).strip().strip("`. ")
    if n in COMPOSICIONES:
        return n
    m = re.fullmatch(r"otra\s*:\s*(\S.{2,})", n)
    return "otra:" + m[1] if m else None


def faltas_conceptos(cs: list[dict], vende: str, oficio: str) -> list[tuple[str, str]]:
    """Cada concepto con su composición de portada, su frase para recordar y una foto que enseña lo que se vende."""
    f, comps = [], []
    for c in cs:
        t = c["_titulo"]
        co = composicion_norm(c.get("composicion", ""))
        comps.append(co)
        if not co:
            f.append((f"{t}: Composición debe ser una de la lista u `otra:<nombre>` (es «{c.get('composicion', '')}»)", "Elige una de: " + ", ".join(COMPOSICIONES)))
        rec = c.get("recordara", "").strip()
        n = len(re.findall(r"\w+", rec))
        tec = [p for p in TECNICAS if re.search(rf"\b{p}", _norm(rec))]
        if not 6 <= n <= 30:
            f.append((f"{t}: «Recordará» tiene {n} palabras (de 6 a 30)", "`Recordará:` lo que contará a un amigo quien la vea: qué hace el producto en pantalla"))
        elif tec:
            f.append((f"{t}: «Recordará» habla de la técnica o del ambiente ({', '.join(tec)})", "Nadie cuenta eso a un amigo: di qué le pasa al producto o qué hace el visitante con él"))
        elif not raices(rec) & raices(f"{vende} {oficio}"):
            f.append((f"{t}: «Recordará» valdría para cualquier negocio", "Nombra el producto, la herramienta o el gesto de tu idea.md (Vende, Esencia del oficio)"))
        foto = c.get("la foto ensena", "").strip()
        if len(foto) < 8:
            f.append((f"{t}: falta «La foto enseña»", "Mira la imagen y escribe qué producto se ve en ella (no el ambiente)"))
        elif vende and not raices(foto) & raices(vende):
            f.append((f"{t}: la foto enseña «{foto[:60]}» y el negocio vende «{vende[:60]}»", "Cambia la imagen: la principal enseña lo que se vende, no algo parecido (en un salón de té se ve té, no café)"))
    dichas = [x for x in comps if x]
    if len(dichas) == 3 and len(set(dichas)) < 3:
        f.append(("Los 3 conceptos no tienen composiciones de portada distintas", "Cambiar color y letra no hace otro concepto: cada uno coloca el producto y el titular de otra manera"))
    return f


def falta_riesgo(lineas: list[str]) -> list[tuple[str, str]]:
    if any(len(m[1]) >= 40 for ln in lineas if (m := re.match(r"\s*riesgo\s*:\s*(.*)$", ln, re.I))):
        return []
    return [("Los criterios no dicen qué arriesga la elección", "Añade `- Riesgo: <qué concepto era el seguro, por qué no lo eliges y qué hace memorable a este>` (40+ caracteres)")]


def fallo_portada(portada: dict | None, elegido: dict | None) -> list[str]:
    """Lo construido contra lo prometido: si el concepto no era «dos mitades», la portada no puede acabar siéndolo."""
    co = composicion_norm((elegido or {}).get("composicion", ""))
    if not co or co == "dos-mitades" or not (portada or {}).get("dos_mitades"):
        return []
    return [f"La portada no es la del concepto: elegiste «{co}» y has construido titular a un lado y foto al otro. Rehaz la portada con la composición elegida"]


# ------------------------------------------------------------------------------------------------ 3. la foto de portada se tiene que ver
FOTO_VIVA = 0.3       # parte mínima de la foto que conserva su contraste con el velo puesto
CONTRASTE_ZONA = 0.75  # una zona está viva si guarda el 75 % de su contraste original

JS_FOTO = r"""() => {
  let m = null, area = 0;
  for (const e of document.querySelectorAll('img,video')) {
    const s = getComputedStyle(e), r = e.getBoundingClientRect(); if (s.visibility === 'hidden' || s.display === 'none' || parseFloat(s.opacity) < 0.05) continue;
    const l = Math.max(r.left, 0), t = Math.max(r.top, 0), w = Math.min(r.right, innerWidth) - l, h = Math.min(r.bottom, innerHeight) - t;
    if (w > 0 && h > 0 && w * h > area) { area = w * h; m = {e, c: {x: Math.floor(l), y: Math.floor(t), width: Math.floor(w), height: Math.floor(h)}}; }
  }
  if (!m || area < 0.25 * innerWidth * innerHeight) return null;
  document.querySelectorAll('video').forEach(v => v.pause()); m.e.setAttribute('data-nova-foto', '');
  return m.c;
}"""
CSS_SIN_TEXTO = "*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important;text-shadow:none!important;transition:none!important;animation-play-state:paused!important}"
CSS_SOLO_FOTO = ("*,*::before,*::after{visibility:hidden!important;transition:none!important;animation-play-state:paused!important}"
                 "[data-nova-foto]{visibility:visible!important;opacity:1!important;filter:none!important;mix-blend-mode:normal!important}"
                 ":has([data-nova-foto]){opacity:1!important;filter:none!important}")


def medir_foto_portada(pag) -> dict | None:
    """Parte de la foto grande de portada que conserva su contraste con los velos puestos (1 = intacta). None si no hay foto grande o es lisa."""
    from io import BytesIO

    from PIL import Image, ImageStat
    caja = pag.evaluate(JS_FOTO)
    if not caja:
        return None
    tiros = []
    try:
        for css in (CSS_SIN_TEXTO, CSS_SOLO_FOTO):
            pag.evaluate("c => { let s = document.getElementById('nova-css-foto'); if (!s) { s = document.createElement('style'); s.id = 'nova-css-foto'; document.head.append(s); } s.textContent = c; }", css)
            pag.wait_for_timeout(60)
            tiros.append(Image.open(BytesIO(pag.screenshot(clip=caja))).convert("L").resize((480, 300)))
    finally:
        pag.evaluate("() => { document.getElementById('nova-css-foto')?.remove(); document.querySelector('[data-nova-foto]')?.removeAttribute('data-nova-foto'); document.querySelectorAll('video[autoplay]').forEach(v => v.play().catch(() => {})); }")
    vivas = zonas = 0
    for x in range(0, 480, 60):
        for y in range(0, 300, 60):
            con, sin = (ImageStat.Stat(t.crop((x, y, x + 60, y + 60))).stddev[0] for t in tiros)
            if sin >= 8:
                zonas += 1
                vivas += con >= CONTRASTE_ZONA * sin
    return {"viva": round(vivas / zonas, 2), "zonas": zonas} if zonas >= 8 else None


def fallo_foto(medida: dict | None) -> list[str]:
    if not medida or medida["viva"] >= FOTO_VIVA:
        return []
    return [f"La foto de portada está apagada: solo el {medida['viva']:.0%} conserva su contraste bajo el velo de color. El velo va solo debajo del texto (un degradado corto) "
            "y el resto de la foto se ve limpio; si aun así no se lee, mueve el titular a una zona tranquila o pide la foto con aire para él"]


# ------------------------------------------------------------------------------------------------ 4. que «chill» se note (aprobado el 22/12)
TRAMOS_VIDA = 18
TRAMO_VIVO = 0.15     # parte de la pantalla que cambia sin que lo explique el desplazamiento
VIDA_MIN = 5          # tramos vivos de 18 (medido: té 0, kayak 2, café chill 11, Kora 14-15)
PARECIDO_ESQUELETO = 0.75
RECIENTES_ESQUELETO = 5
CSS_LETRA_INVISIBLE = "*,*::before,*::after{color:transparent!important;-webkit-text-fill-color:transparent!important;-webkit-text-stroke-color:transparent!important;text-shadow:none!important}"


def _parte_distinta(a, b) -> float:
    from PIL import Image, ImageChops
    d = ImageChops.difference(*(x.resize((180, max(1, x.height // 8)), Image.Resampling.BOX) for x in (a, b)))   # se promedia antes de restar: fuera el ruido
    r, g, z = d.split()
    m = ImageChops.lighter(ImageChops.lighter(r, g), z)
    return sum(m.histogram()[9:]) / (m.width * m.height)   # en color y con poco umbral: un cambio de luz suave también es vida


def _una_vida(pag, h: int) -> dict:
    from io import BytesIO

    from PIL import Image

    def tiro():
        return Image.open(BytesIO(pag.screenshot(type="jpeg", quality=80))).convert("RGB")
    total = pag.evaluate("document.documentElement.scrollHeight")
    maximo = max(0, total - h)
    if maximo < h:
        return {"vivos": 0, "tramos": 0, "seguido": 0.0}
    paso, y, vivos = min(round(0.6 * h), max(180, -(-maximo // TRAMOS_VIDA))), 0, []
    pag.evaluate("window.scrollTo({top:0,behavior:'instant'})")
    pag.wait_for_timeout(900)
    ant = tiro()
    while y < maximo - 5:
        y2 = min(maximo, y + paso)
        pag.evaluate(f"window.scrollTo({{top:{y2},behavior:'instant'}})")
        pag.wait_for_timeout(280)
        act, d = tiro(), y2 - y
        movido = _parte_distinta(ant.crop((0, d, ant.width, h)), act.crop((0, 0, ant.width, h - d)))
        vivos.append(min(movido, _parte_distinta(ant, act)) > TRAMO_VIVO)   # ni bajar la página ni dejar algo fijo sin cambios es vida
        ant, y = act, y2
    racha = mejor = 0
    for v in vivos:
        racha = racha + 1 if v else 0
        mejor = max(mejor, racha)
    return {"vivos": sum(vivos), "tramos": len(vivos), "seguido": round(mejor * paso / h, 2)}


def medir_vida(pag, h: int) -> dict:
    """Baja la web con la letra invisible y cuenta los tramos en que cambia la IMAGEN (foto, fondo, escena). Si sale corta se repite y vale la mejor.
    Los vídeos en bucle se paran: moverse solo no es que la web responda al bajar."""
    pag.evaluate("c => { const s = document.createElement('style'); s.id = 'nova-css-vida'; s.textContent = c; document.head.append(s); document.querySelectorAll('video').forEach(v => v.pause()); }", CSS_LETRA_INVISIBLE)
    try:
        m = _una_vida(pag, h)
        if falta_vida(m, "chill") and m["vivos"] >= VIDA_MIN // 2:   # cerca del mínimo: se repite; una web quieta no gasta otra pasada
            m = max(m, _una_vida(pag, h), key=lambda x: (not falta_vida(x, "chill"), x["vivos"], x["seguido"]))
        return m
    finally:
        pag.evaluate("document.getElementById('nova-css-vida')?.remove()")


def falta_vida(m: dict | None, nivel: str) -> list[str]:
    if nivel == "normal" or not m or not m["tramos"]:
        return []
    f, minimo = [], max(1, round(VIDA_MIN * m["tramos"] / TRAMOS_VIDA))
    if m["vivos"] < minimo:
        f.append(f"No se nota el nivel {nivel}: al bajar solo cambia la imagen en {m['vivos']} de {m['tramos']} tramos (mínimo {minimo}). Deja una escena fija mientras cambia lo que "
                 "enseña, o que el fondo y el producto cambien con cada momento; no vale repartir apariciones ni parallax")
    if m["seguido"] < 1:
        f.append(f"El momento de firma se queda corto: el tramo seguido más largo en que cambia la imagen dura {m['seguido']} pantallas (mínimo 1). Que cambie la imagen, no solo un número o una frase")
    return f


JS_ESQUELETO = r"""() => {
  const vw = innerWidth, vh = innerHeight;
  const secs = [...document.querySelectorAll('section, main > div, main > article')].filter(s => !s.parentElement.closest('section') && s.getBoundingClientRect().height >= 0.35 * vh);
  return secs.map(s => {
    const r = s.getBoundingClientRect();
    if (s.querySelector('form') || s.querySelectorAll('input,select,textarea').length >= 2) return 'formulario';
    const m = [...s.querySelectorAll('img,video,canvas')].map(e => ({b: e.getBoundingClientRect(), s: getComputedStyle(e)})).filter(x => x.b.width >= 120 && x.b.height >= 100 && x.s.display !== 'none').map(x => x.b);
    const fija = r.height > 1.6 * vh && [s, ...s.querySelectorAll('*')].some(e => getComputedStyle(e).position === 'sticky' || /pin-spacer/.test(e.className));
    if (fija) return 'escena-fija';
    if (!m.length) return 'texto';
    const g = m.reduce((a, b) => a.width * a.height > b.width * b.height ? a : b);
    if (g.width >= 0.9 * vw) return 'foto-a-sangre';
    if (m.filter(b => Math.abs(b.top - g.top) < 60 && Math.abs(b.width - g.width) < 0.3 * g.width).length >= 3) return 'rejilla';
    const c = (g.left + g.right) / 2 / vw;
    return c < 0.45 ? 'foto-izquierda' : c > 0.55 ? 'foto-derecha' : 'foto-centro';
  });
}"""


def esqueletos_recientes(webs: list[dict], proyecto: str) -> list[dict]:
    con = [(w.get("fecha", ""), i, w) for i, w in enumerate(webs) if w.get("proyecto") != proyecto and w.get("esqueleto")]
    return [w for _, _, w in sorted(con, key=lambda x: x[:2], reverse=True)[:RECIENTES_ESQUELETO]]


def esqueleto_repetido(esq: list[str], webs: list[dict], proyecto: str, nivel: str) -> list[str]:
    """La forma de las secciones, en orden, contra las últimas webs: cambiar color y letra no hace otra web."""
    from difflib import SequenceMatcher
    if nivel == "normal" or len(esq or []) < 4:
        return []
    for w in esqueletos_recientes(webs, proyecto):
        p = SequenceMatcher(None, esq, w["esqueleto"], autojunk=False).ratio()
        if p >= PARECIDO_ESQUELETO:
            return [f"Mismo esqueleto que «{w.get('proyecto', '?')}» ({p:.0%}): {' > '.join(esq)}. Cambia la forma o el orden de dos secciones, no el color"]
    return []
