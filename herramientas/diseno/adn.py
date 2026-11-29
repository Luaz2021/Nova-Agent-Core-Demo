r"""
NOVA · ADN DE DISENO (28/11/2026, Claude).
Del brief (entrevista.py) + referencias (si hay capturas en diseno/referencias) saca las decisiones de un disenador,
SIN gastar tokens: paleta 60-30-10 con contraste comprobado, 2 fuentes libres con caracter (comprobadas en Google Fonts),
escala tipografica, estilo de la biblioteca, estilo de foto, 1 efecto FIRMA + max 3 micro, y lo que esta prohibido.
No repite lo de las ultimas webs (memoria unica). Escribe en <carpeta>/diseno/:
  adn.json                    las decisiones (lo leen estudio, director y web.py)
  tokens.css                  variables CSS listas
  direccion_biblioteca.json   el formato que entiende almacen/biblioteca_web/montar.py
Uso: & $env:NOVA_PYTHON "<NOVA_HOME>\antigravity\herramientas\diseno\adn.py" <carpeta> [--sin-red] [--semilla N]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import (BIBLIOTECA, carpeta_diseno, contraste, datos, escribir_json, hex_rgb, hls, leer_json, memoria,  # noqa: E402
                   mejor_tinta, mezclar, rgb_hex, se_parece, url_google_fonts)

ESCALA = {  # titular de portada / titulo de seccion / entradilla / texto (desktop, en px; movil por clamp)
    "calido": (88, 44, 22, 17), "elegante": (96, 48, 22, 17), "energico": (132, 56, 22, 17),
    "tranquilo": (72, 40, 21, 17), "tecnico": (84, 42, 20, 16), "divertido": (120, 52, 22, 17),
}
RADIO = {"calido": 14, "elegante": 2, "energico": 4, "tranquilo": 12, "tecnico": 6, "divertido": 20}
MICRO_BASE = ["titular_sube", "hover_estados", "cabecera_encoge", "aparece_al_bajar", "subrayado_dibujado"]


def _h(semilla, x) -> str:
    return hashlib.md5(f"{semilla}-{x}".encode()).hexdigest()


def arreglar_contraste(p: dict) -> tuple[dict, list[str]]:
    """Asegura ink/bg >= 7, muted/bg >= 4.5 y accentInk/accent >= 4.5 (WCAG)."""
    notas = []
    bg, ink = hex_rgb(p["bg"]), hex_rgb(p["ink"])
    oscuro = hls(bg)[1] < 0.5
    paso = 0
    while contraste(ink, bg) < 7 and paso < 20:
        ink = mezclar(ink, (255, 255, 255) if oscuro else (0, 0, 0), 0.15)
        paso += 1
    if paso:
        notas.append(f"tinta ajustada a {rgb_hex(ink)} para contraste 7:1")
    p["ink"] = rgb_hex(ink)
    muted = hex_rgb(p.get("muted") or rgb_hex(mezclar(ink, bg, 0.35)))
    paso = 0
    while contraste(muted, bg) < 4.6 and paso < 20:
        muted = mezclar(muted, ink, 0.2)
        paso += 1
    p["muted"] = rgb_hex(muted)
    ac = hex_rgb(p["accent"])
    paso = 0  # el acento tambien se usa como TEXTO (enlaces, rotulos): >= 4,5:1 sobre el fondo
    sup = hex_rgb(p.get("surface") or "") or bg
    while min(contraste(ac, bg), contraste(ac, sup)) < 4.6 and paso < 20:  # sobre el fondo Y sobre las superficies
        ac = mezclar(ac, (255, 255, 255) if oscuro else (0, 0, 0), 0.08)
        paso += 1
    if paso:
        notas.append(f"acento ajustado de {p['accent']} a {rgb_hex(ac)} para leerse como texto (4,5:1)")
        p["accent"] = rgb_hex(ac)
    if contraste(hex_rgb(p.get("accentInk", "#FFFFFF")), ac) < 4.5:
        p["accentInk"] = mejor_tinta(ac, (p["bg"], p["ink"], "#FFFFFF", "#111111"))
        if contraste(hex_rgb(p["accentInk"]), ac) < 4.5:
            notas.append(f"el acento {p['accent']} no llega a 4,5:1 con ningun texto: botones con texto grande y negrita")
    if not p.get("surface"):
        p["surface"] = rgb_hex(mezclar(bg, ink, 0.06))
    return p, notas


def paleta_de_imagenes(imagenes: list[Path]) -> dict | None:
    """k-means en local sobre las capturas de referencia: fondo = color mas extenso, acento = el mas saturado con presencia."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return None
    pix = []
    for p in imagenes[:6]:
        try:
            im = Image.open(p).convert("RGB")
            im.thumbnail((160, 160))
            pix.append(np.asarray(im).reshape(-1, 3))
        except OSError:
            continue
    if not pix:
        return None
    x = np.concatenate(pix).astype(float)
    rng = np.random.default_rng(7)
    c = x[rng.choice(len(x), 6, replace=False)]
    for _ in range(12):
        et = ((x[:, None, :] - c[None]) ** 2).sum(-1).argmin(1)
        c = np.array([x[et == k].mean(0) if (et == k).any() else c[k] for k in range(6)])
    peso = np.bincount(et, minlength=6) / len(x)
    grupos = sorted([(tuple(c[k]), peso[k]) for k in range(6)], key=lambda g: -g[1])
    bg = grupos[0][0]
    acento = max((g for g in grupos[1:] if g[1] > 0.015), key=lambda g: hls(g[0])[2] * (1 - abs(hls(g[0])[1] - 0.45)), default=grupos[1])[0]
    oscuro = hls(bg)[1] < 0.5
    ink = max((g[0] for g in grupos), key=lambda col: contraste(col, bg))
    if contraste(ink, bg) < 7:
        ink = (236, 234, 228) if oscuro else (24, 22, 20)
    return {"id": "referencias", "bg": rgb_hex(bg), "surface": rgb_hex(mezclar(bg, ink, 0.06)), "ink": rgb_hex(ink),
            "muted": rgb_hex(mezclar(ink, bg, 0.35)), "accent": rgb_hex(acento), "accentInk": "#FFFFFF"}


def paleta_cliente(colores: list[str], base: dict) -> dict:
    p = dict(base)
    p["id"] = base["id"] + "+cliente"
    p["accent"] = colores[0]
    if len(colores) > 1:
        c2 = hex_rgb(colores[1])
        if contraste(c2, hex_rgb(p["bg"])) >= 7:
            p["ink"] = colores[1]
        else:
            p["surface"] = colores[1] if hls(c2)[1] > 0.8 else p["surface"]
    return p


def elegir(carpeta: Path, semilla: int, con_red: bool) -> dict:
    brief = leer_json(carpeta / "diseno" / "brief.json")
    if not brief:
        raise SystemExit("[ADN] Falta diseno/brief.json: entrevista.py preguntas|auto <carpeta> \"<pedido>\"")
    sens_todas = datos("sensaciones.json").get("sensaciones", {})
    sk = brief.get("sensacion") or "calido"
    s = sens_todas.get(sk) or next(iter(sens_todas.values()))
    proyecto = carpeta.name
    avisos: list[str] = []
    mem = [m for m in memoria() if m.get("proyecto") != proyecto]
    # ---- paleta
    refs = sorted([*(carpeta / "diseno" / "referencias").glob("*.png"), *(carpeta / "diseno" / "referencias").glob("*.jpg")]) \
        if (carpeta / "diseno" / "referencias").exists() else []
    candidatas = sorted(s.get("paletas", []), key=lambda p: _h(semilla, p["id"]))
    origen = "sensacion"
    if brief.get("colores_cliente"):
        candidatas = [paleta_cliente(brief["colores_cliente"], c) for c in candidatas]
        origen = "colores del cliente"
    elif refs and brief.get("referencias_mandan", True):
        pr = paleta_de_imagenes(refs)
        if pr:
            candidatas = [pr] + candidatas
            origen = "medida en las referencias (k-means local)"
    paleta = None
    for c in candidatas:
        if not se_parece(c, ("", ""), proyecto=proyecto):
            paleta = dict(c)
            break
    if paleta is None:
        paleta = dict(candidatas[0])
        avisos.append("todas las paletas de esta sensacion se parecen a webs recientes: se usa la primera (cambia los colores o la sensacion)")
    paleta, notas = arreglar_contraste(paleta)
    avisos += notas
    # ---- fuentes (sin repetir el titular de las ultimas 6 webs)
    recientes = {str(m.get("display") or "").lower() for m in mem[-6:]}
    pares = sorted(s.get("fuentes", []), key=lambda f: (f["display"].lower() in recientes, _h(semilla, f["display"])))
    fuentes, url = pares[0], ""
    if con_red:
        for f in pares:
            url, fallan = url_google_fonts([f["display"], f["texto"], f.get("detalle", "")])
            if not fallan:
                fuentes = f
                break
            avisos.append(f"Google Fonts no tiene {', '.join(fallan)}: pruebo otra pareja")
    # ---- estilo de la biblioteca (esqueleto) que existe y vale para el tipo
    esqueleto = ""
    try:
        sys.path.insert(0, str(BIBLIOTECA))
        import carga
        import identidad
        esq = {k: v for k, v in carga.esqueletos().items() if not k.startswith("_")}
        ultimos = [m.get("esqueleto") for m in mem if m.get("categoria") == brief["negocio"].get("categoria")][-2:]
        neg = brief["negocio"]
        tipo = identidad.perfil(neg.get("categoria", ""), neg.get("receta", ""),
                                {"negocio": {"tipo": brief.get("pedido", ""), "nombre": neg.get("nombre", "")}}).get("tipo", "")
        de_sens = s.get("estilos_biblioteca", [])
        validos = [e for e in de_sens if e in esq and (not esq[e].get("tipos") or tipo in esq[e]["tipos"])]
        if not validos:  # ninguno hecho para este tipo: uno general (sin "tipos"), mejor si es de la sensacion
            validos = [e for e in esq if not esq[e].get("tipos")]
        validos = sorted(validos, key=lambda e: (e not in de_sens, e in ultimos, _h(semilla, e)))
        esqueleto = validos[0] if validos else ""
    except Exception as ex:
        avisos.append(f"biblioteca no disponible para elegir estilo ({type(ex).__name__})")
    # ---- efecto firma + micro
    ef = datos("efectos.json")
    compra = brief.get("que_compra", "producto")
    firmas = [k for k in s.get("efectos_firma", []) if k in ef.get("firma", {})]
    firmas = sorted(firmas, key=lambda k: (compra not in ef["firma"][k].get("pega", []), "biblioteca" not in ef["firma"][k], _h(semilla, k)))
    firma = firmas[0] if firmas else "zoom_producto"
    micro = [m for m in MICRO_BASE if m != firma][:3]
    # ---- foto
    estilos_foto = s.get("estilo_foto", [])
    estilo_foto = sorted(estilos_foto, key=lambda e: _h(semilla, e))[0] if estilos_foto else "luz natural"
    d, h2, lead, cuerpo = ESCALA.get(sk, (88, 44, 22, 17))
    reglas = datos("reglas.json")
    return {
        "proyecto": proyecto, "sensacion": sk, "sensacion_nombre": s.get("nombre", sk), "que_compra": compra,
        "paleta": paleta, "paleta_origen": origen,
        "reparto_60_30_10": f"60 % fondo {paleta['bg']} · 30 % texto {paleta['ink']} y superficies {paleta['surface']} · 10 % acento {paleta['accent']} SOLO en lo que se pulsa",
        "tipografia": {"display": fuentes["display"], "texto": fuentes["texto"], "detalle": fuentes.get("detalle", ""), "url": url,
                       "escala_px": {"portada": d, "seccion": h2, "entradilla": lead, "texto": cuerpo}, "max_familias": 2},
        "espacio": {"base_px": 8, "seccion_desktop_px": 128, "seccion_movil_px": 72, "contenedor_px": 1200, "texto_max": "65ch"},
        "forma": {"radio_px": RADIO.get(sk, 8), "sombra": "ninguna o 0 1px 2px", "borde": "1px"},
        "estilo_biblioteca": esqueleto,
        "estilo_foto": estilo_foto,
        "efecto_firma": {"id": firma, **ef.get("firma", {}).get(firma, {})},
        "micro": [{"id": m, **ef.get("micro", {}).get(m, {})} for m in micro],
        "evitar": s.get("evitar", ""),
        "prohibido": [c["nombre"] for c in reglas.get("chequeos", []) if c.get("nivel") == "falla" and c.get("perfil") in ("comun", "web")],
        "avisos": avisos + se_parece(paleta, (fuentes["display"], fuentes["texto"]), proyecto=proyecto),
    }


def tokens_css(a: dict) -> str:
    p, t, e = a["paleta"], a["tipografia"], a["tipografia"]["escala_px"]
    serif = any(k in t["display"].lower() for k in ("serif", "bodoni", "cormorant", "newsreader", "literata", "gloock", "fraunces", "batang", "italiana"))
    return "\n".join([
        f"/* ADN de diseno de {a['proyecto']} (adn.py). Usa SOLO estas variables. {a['reparto_60_30_10']} */",
        ":root {",
        f"  --bg: {p['bg']}; --surface: {p['surface']}; --ink: {p['ink']}; --muted: {p['muted']};",
        f"  --accent: {p['accent']}; --accent-ink: {p['accentInk']};",
        f"  --font-display: '{t['display']}', {'Georgia, serif' if serif else 'system-ui, sans-serif'};",
        f"  --font-text: '{t['texto']}', system-ui, sans-serif;" + (f" --font-detail: '{t['detalle']}', ui-monospace, monospace;" if t.get("detalle") else ""),
        f"  --step-display: clamp({round(e['portada'] * 0.42)}px, 1rem + 6vw, {e['portada']}px);",
        f"  --step-head: clamp({round(e['seccion'] * 0.62)}px, 1rem + 2.6vw, {e['seccion']}px);",
        f"  --step-lead: {e['entradilla']}px; --step-body: {e['texto']}px;",
        f"  --space: 8px; --section: clamp({a['espacio']['seccion_movil_px']}px, 8vw, {a['espacio']['seccion_desktop_px']}px);",
        f"  --radius: {a['forma']['radio_px']}px; --measure: {a['espacio']['texto_max']};",
        "}",
        "@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }",
    ]) + "\n"


def direccion_biblioteca(a: dict) -> dict:
    p, t = a["paleta"], a["tipografia"]
    serif = any(k in t["display"].lower() for k in ("serif", "bodoni", "cormorant", "newsreader", "literata", "gloock", "fraunces", "batang", "italiana"))
    return {
        "palette": {**p, "id": f"adn-{p.get('id', 'x')}", "fijada": True, "fields": [{"bg": p["ink"], "ink": p["bg"]}]},
        "type": {"display": {"family": t["display"], "weights": [400]}, "text": {"family": t["texto"]},
                 "class": "serif" if serif else "sans", "links": [t["url"]] if t.get("url") else []},
        "direction": {"id": a["sensacion"], "name": a["sensacion_nombre"], "idea": a.get("evitar", "")},
    }


def rellenar_ficha_estudio(carpeta: Path, a: dict) -> bool:
    ruta = carpeta / "estudio" / "ficha.json"
    ficha = leer_json(ruta)
    if not ficha:
        return False
    cambio = False
    pal = ficha.get("paleta") or {}
    if not any(pal.values()):
        p = a["paleta"]
        ficha["paleta"] = {"bg": p["bg"], "surface": p["surface"], "ink": p["ink"], "muted": p["muted"], "accent": p["accent"], "accent_ink": p["accentInk"]}
        cambio = True
    crit = ficha.get("criterio") or {}
    if not crit.get("que_compra") and a.get("que_compra"):
        ficha["criterio"] = {**crit, "que_compra": a["que_compra"]}
        cambio = True
    tipo = ficha.get("tipografia") or {}
    if not tipo.get("display"):
        ficha["tipografia"] = {"display": a["tipografia"]["display"], "texto": a["tipografia"]["texto"], "detalle": a["tipografia"].get("detalle", "")}
        cambio = True
    if cambio:
        escribir_json(ruta, ficha)
    return cambio


def crear(carpeta: Path, semilla: int | None = None, con_red: bool = True) -> tuple[dict, bool]:
    """Decide y escribe adn.json, tokens.css y direccion_biblioteca.json. Devuelve (adn, ficha_del_estudio_rellenada)."""
    carpeta = Path(carpeta).resolve()
    if semilla is None:
        semilla = int(hashlib.md5(carpeta.name.encode()).hexdigest(), 16) % 997
    adn = elegir(carpeta, semilla, con_red)
    d = carpeta_diseno(carpeta)
    escribir_json(d / "adn.json", adn)
    (d / "tokens.css").write_text(tokens_css(adn), encoding="utf-8")
    escribir_json(d / "direccion_biblioteca.json", direccion_biblioteca(adn))
    return adn, rellenar_ficha_estudio(carpeta, adn)


def main() -> int:
    ap = argparse.ArgumentParser(description="ADN de diseno de Nova (decisiones de disenador, 0 tokens)")
    ap.add_argument("carpeta")
    ap.add_argument("--sin-red", action="store_true", help="no comprobar Google Fonts")
    ap.add_argument("--semilla", type=int, default=None)
    a = ap.parse_args()
    carpeta = Path(a.carpeta).resolve()
    adn, prefill = crear(carpeta, a.semilla, not a.sin_red)
    d = carpeta / "diseno"
    p, t = adn["paleta"], adn["tipografia"]
    print(f"[ADN] {adn['sensacion_nombre']} · paleta {p.get('id')} ({adn['paleta_origen']}): fondo {p['bg']}, texto {p['ink']}, acento {p['accent']}")
    print(f"[ADN] Fuentes: {t['display']} (titulares) + {t['texto']} (texto){' + ' + t['detalle'] if t.get('detalle') else ''}")
    print(f"[ADN] Estilo biblioteca: {adn['estilo_biblioteca'] or '-'} · foto: {adn['estilo_foto']} · firma: {adn['efecto_firma']['id']} · micro: {', '.join(m['id'] for m in adn['micro'])}")
    for x in adn["avisos"]:
        print(f"[ADN] aviso: {x}")
    if prefill:
        print("[ADN] estudio/ficha.json: paleta y tipografia rellenadas con el ADN (puedes cambiarlas)")
    print(f"[ADN] Escrito: {d / 'adn.json'}, tokens.css, direccion_biblioteca.json")
    print(json.dumps({"siguiente": f"web.py nueva \"{carpeta}\""}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
