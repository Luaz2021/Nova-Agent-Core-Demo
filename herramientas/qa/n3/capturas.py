# -*- coding: utf-8 -*-
"""QA n3 - regresion visual (WEB-25).

  python capturas.py base     --carpeta DIR --base BASE [--rutas "/,/otra.html"]
  python capturas.py comparar --carpeta DIR --base BASE --salida SALIDA [--umbral 0.5] [--tolerancia 24]

`base` guarda las capturas aprobadas (390, 768 y 1440 px de ancho, pagina completa) mas manifiesto.json.
`comparar` captura de nuevo y compara pixel a pixel con numpy. Para que sea determinista: peticiones externas
bloqueadas (salvo --con-externos), animaciones anuladas, scroll completo para el lazy-load, fuentes listas y
videos parados. Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO (falta la base de una ruta/ancho), 3 config invalida.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_web as cw  # noqa: E402

NOMBRE = "capturas"
VERSION = 3
ANCHOS_DEF = (390, 768, 1440)
CSS_ESTABLE = "*,*::before,*::after{animation:none!important;transition:none!important;caret-color:transparent!important;scroll-behavior:auto!important}"
JS_SCROLL = """async () => {
  const dormir = ms => new Promise(r => setTimeout(r, ms));
  let y = 0, n = 0;
  while (n++ < 80) {
    window.scrollTo(0, y);
    await dormir(80);
    const alto = Math.max(document.documentElement.scrollHeight, document.body ? document.body.scrollHeight : 0);
    if (y + window.innerHeight >= alto) break;
    y += Math.max(200, Math.floor(window.innerHeight * 0.8));
  }
  window.scrollTo(0, 0);
  await dormir(150);
}"""
# Math.random con semilla fija (particulas y posiciones "al azar" iguales en cada pasada)
JS_RANDOM_FIJO = """(() => { let s = 20261214; Math.random = () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; })();"""
# Tope de tiempo: ninguna pasada puede quedarse colgada (60 s fijos + 90 s por captura)
TOPE_FIJO_S = 60
TOPE_CAPTURA_S = 90
JS_VIDEOS = "()=>{document.querySelectorAll('video').forEach(v=>{try{v.pause();v.currentTime=0;v.removeAttribute('autoplay')}catch(e){}})}"


# ------------------------------------------------------------------ comparacion (numpy)
def comparar_arrays(a, b, tolerancia):
    """a, b: arrays HxWx3 (uint8) del MISMO tamano. Devuelve (mascara_bool, porcentaje_distinto)."""
    import numpy as np
    dif = np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2)
    mascara = dif > tolerancia
    return mascara, float(mascara.sum()) * 100.0 / mascara.size if mascara.size else 0.0


def imagen_diff(actual, mascara):
    """La captura actual atenuada con los pixeles distintos en rojo (HxWx3 uint8)."""
    import numpy as np
    d = (actual.astype(np.float32) * 0.35 + 255 * 0.65).astype(np.uint8)
    d[mascara] = (255, 0, 0)
    return d


def cargar_rgb(path):
    import numpy as np
    from PIL import Image
    with Image.open(path) as im:
        return np.array(im.convert("RGB"))


def comparar_archivos(base_png, actual_png, tolerancia, diff_png=None):
    """Compara dos PNG. Devuelve dict {tam_base, tam_actual, mismo_tam, porcentaje}. Guarda diff si hay diferencias."""
    a, b = cargar_rgb(base_png), cargar_rgb(actual_png)
    res = {"tam_base": [a.shape[1], a.shape[0]], "tam_actual": [b.shape[1], b.shape[0]],
           "mismo_tam": a.shape == b.shape, "porcentaje": None}
    if not res["mismo_tam"]:
        return res
    mascara, pct = comparar_arrays(a, b, tolerancia)
    res["porcentaje"] = pct
    if pct > 0 and diff_png is not None:
        from PIL import Image
        Image.fromarray(imagen_diff(b, mascara)).save(diff_png)
        res["diff"] = Path(diff_png).name
    return res


# ------------------------------------------------------------------ captura
def capturar(ctx, base_url, ruta, ancho, destino, ocultar, con_externos):
    """Guarda la captura. Devuelve (None | mensaje_de_error, externas_bloqueadas)."""
    url = cw.url_ruta(base_url, ruta)
    page = ctx.new_page()
    bloqueadas = []
    try:
        page.set_viewport_size({"width": ancho, "height": 900})
        if not con_externos:
            def filtro(route):
                u = route.request.url
                if u.startswith("http") and comun.es_externo(u, base_url):
                    bloqueadas.append(u)
                    route.abort()
                else:
                    route.continue_()
            page.route("**/*", filtro)
        page.add_init_script(JS_RANDOM_FIJO)
        try:
            resp = cw.ir(page, url)
        except Exception as e:
            return f"no se pudo abrir {url}: {str(e).splitlines()[0][:150]}", bloqueadas
        if resp is None or not (200 <= resp.status < 300):
            return f"no se pudo abrir {url}: HTTP {resp.status if resp else 'sin respuesta'}", bloqueadas
        cw.esperar_carga(page)
        page.add_style_tag(content=CSS_ESTABLE)
        try:
            page.evaluate("document.fonts && document.fonts.ready.then(()=>true)")
        except Exception:
            pass
        page.evaluate(JS_SCROLL)
        page.evaluate(JS_VIDEOS)
        try:
            page.wait_for_load_state("networkidle", timeout=2000)
        except Exception:
            pass
        page.wait_for_timeout(400)
        mascaras = []
        for sel in ocultar:
            try:
                mascaras.append(page.locator(sel))
            except Exception:
                pass
        page.screenshot(path=str(destino), full_page=True, animations="disabled", caret="hide",
                        mask=mascaras or None, mask_color="#FF00FF")
        return None, bloqueadas
    except Exception as e:
        return f"error capturando {url}: {type(e).__name__}: {str(e).splitlines()[0][:150]}", bloqueadas
    finally:
        try:
            page.close()
        except Exception:
            pass


def hacer_capturas(base_url, rutas, anchos, carpeta, ocultar, con_externos):
    """Devuelve (nombres_ok {(ruta,ancho): nombre}, errores {(ruta,ancho): msg}, bloqueadas set)."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ok, errores, bloq = {}, {}, set()
    import os
    import threading
    nav = cw.Navegador(reduced_motion="reduce", locale="es-ES", timezone_id="UTC", color_scheme="light",
                       device_scale_factor=1)
    tope = TOPE_FIJO_S + TOPE_CAPTURA_S * len(rutas) * len(anchos)

    def _vigilante():
        print(f"QA-N3 CAPTURAS: INCOMPLETO (tiempo agotado: mas de {tope} s; navegador cerrado a la fuerza)", flush=True)
        try:
            nav._matar()
        finally:
            os._exit(comun.CODIGOS["INCOMPLETO"])

    vigilante = threading.Timer(tope, _vigilante)
    vigilante.daemon = True
    vigilante.start()
    with nav as ctx:
        for ruta in rutas:
            for ancho in anchos:
                nombre = f"{cw.nombre_ruta(ruta)}__{ancho}.png"
                err, b = capturar(ctx, base_url, ruta, ancho, carpeta / nombre, ocultar, con_externos)
                bloq.update(b)
                if err:
                    errores[(ruta, ancho)] = err
                    (carpeta / nombre).unlink(missing_ok=True)
                else:
                    ok[(ruta, ancho)] = nombre
    vigilante.cancel()
    return ok, errores, bloq


# ------------------------------------------------------------------ CLI
def main():
    ap = cw.parser_objetivo("Regresion visual con capturas a 390/768/1440 (WEB-25)", rutas_def=None)
    ap.add_argument("modo", choices=("base", "comparar"))
    ap.add_argument("--base", required=True, help="Carpeta con las capturas aprobadas")
    ap.add_argument("--anchos", default=None, help="def. 390,768,1440 (o los del manifiesto en comparar)")
    ap.add_argument("--ocultar", default="", help="Selectores CSS a enmascarar (zonas dinamicas), separados por comas")
    ap.add_argument("--con-externos", action="store_true", help="Permite las peticiones externas (por defecto se bloquean)")
    ap.add_argument("--tolerancia", type=int, default=24, help="Diferencia maxima por canal para un pixel igual (def. 24)")
    ap.add_argument("--umbral", type=float, default=0.5, help="%% maximo de pixeles distintos por captura (def. 0.5)")
    args = ap.parse_args()
    base_dir = Path(args.base)
    manifiesto = None
    if args.modo == "comparar":
        mp = base_dir / "manifiesto.json"
        if mp.is_file():
            try:
                manifiesto = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                comun.config_invalida(NOMBRE, f"manifiesto.json invalido en {base_dir}")
    rutas = cw.rutas_de(args.rutas) if args.rutas else (manifiesto or {}).get("rutas") or ["/"]
    if args.anchos:
        anchos = cw.anchos_de(args.anchos, ANCHOS_DEF)
    else:
        anchos = list((manifiesto or {}).get("anchos") or ANCHOS_DEF)
    if anchos is None:
        comun.config_invalida(NOMBRE, "--anchos invalido")
    if not 0 <= args.tolerancia <= 255 or args.umbral < 0:
        comun.config_invalida(NOMBRE, "--tolerancia (0-255) o --umbral invalidos")
    ocultar = cw.lista_csv(args.ocultar)
    with cw.objetivo(args, NOMBRE) as url_base:
        objetivo_txt = url_base if args.url else f"carpeta {args.carpeta}"
        inf = comun.Informe(NOMBRE, args.salida, objetivo_txt)
        inf.no_cubierto += [
            "Estados que exigen interaccion (menus, modales, hover, foco)",
            "Contenido dinamico no enmascarado (usa --ocultar) y fuentes/imagenes externas (bloqueadas por defecto)",
            "Solo Chromium; no compara Firefox ni WebKit",
            "WEB-06/07/08 (sin desborde a 390/768/1440) se miran con estas capturas, pero esta herramienta no las puntua",
        ]
        if not cw.hay_playwright():
            inf.incompleto = True
            inf.marcar("WEB-25", "INCOMPLETO")
            inf.aviso("WEB-25", "Falta playwright en este Python")
            inf.terminar("INCOMPLETO: falta playwright")
        inf.datos.update({"modo": args.modo, "rutas": rutas, "anchos": anchos, "tolerancia": args.tolerancia,
                          "umbral_pct": args.umbral, "ocultar": ocultar})

        if args.modo == "base":
            ok, errores, bloq = hacer_capturas(url_base, rutas, anchos, base_dir, ocultar, args.con_externos)
            for (r, a), e in errores.items():
                inf.incompleto = True
                inf.aviso("WEB-25", f"{r} a {a}px: {e}")
            man = {"fecha": datetime.now().isoformat(timespec="seconds"), "url": url_base if args.url else None,
                   "carpeta": args.carpeta, "anchos": anchos, "rutas": rutas, "ocultar": ocultar,
                   "con_externos": args.con_externos, "version": VERSION,
                   "capturas": {f"{r}|{a}": n for (r, a), n in ok.items()}}
            (base_dir / "manifiesto.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
            inf.datos["capturas_base"] = sorted(ok.values())
            inf.marcar("WEB-25", "OK" if not errores else "INCOMPLETO")
            inf.notas.append(f"Base guardada en {base_dir.resolve()} ({len(ok)} capturas)")
            inf.terminar(f"base: {len(ok)} capturas guardadas, {len(errores)} errores")

        # ---- comparar
        actual_dir = inf.salida / "actual"
        ok, errores, bloq = hacer_capturas(url_base, rutas, anchos, actual_dir, ocultar,
                                           args.con_externos or bool((manifiesto or {}).get("con_externos")))
        inf.datos["capturas_actuales"] = sorted(ok.values())
        detalle = []
        for ruta in rutas:
            for ancho in anchos:
                clave = (ruta, ancho)
                nombre = f"{cw.nombre_ruta(ruta)}__{ancho}.png"
                if clave in errores:
                    inf.fallo("WEB-25", f"{ruta} a {ancho}px: {errores[clave]}", ruta=ruta, ancho=ancho)
                    continue
                bpng = base_dir / nombre
                if not bpng.is_file():
                    inf.incompleto = True
                    inf.marcar("WEB-25", "INCOMPLETO")
                    inf.aviso("WEB-25", f"{ruta} a {ancho}px: no hay captura base ({nombre}); crea la base con 'base'",
                              ruta=ruta, ancho=ancho)
                    continue
                res = comparar_archivos(bpng, actual_dir / nombre, args.tolerancia, actual_dir / f"diff__{nombre}")
                res.update({"ruta": ruta, "ancho": ancho, "captura": f"actual/{nombre}"})
                detalle.append(res)
                if not res["mismo_tam"]:
                    tb, ta = res["tam_base"], res["tam_actual"]
                    que = (f"{ruta} a {ancho}px: cambia el tamano de la captura "
                           f"(base {tb[0]}x{tb[1]}, actual {ta[0]}x{ta[1]}; alto base {tb[1]} px, alto actual {ta[1]} px)")
                    inf.fallo("WEB-25", que, ruta=ruta, ancho=ancho, alto_base=tb[1], alto_actual=ta[1])
                elif res["porcentaje"] > args.umbral:
                    d = res.get("diff")
                    inf.fallo("WEB-25", f"{ruta} a {ancho}px: {res['porcentaje']:.2f} % de pixeles distintos "
                                        f"(umbral {args.umbral} %)" + (f"; ver actual/{d}" if d else ""),
                              ruta=ruta, ancho=ancho, porcentaje=round(res["porcentaje"], 4), diff=d)
                elif res["porcentaje"] > 0:
                    inf.aviso("WEB-25", f"{ruta} a {ancho}px: {res['porcentaje']:.3f} % distinto (bajo el umbral)",
                              ruta=ruta, ancho=ancho)
        if not any(f["id"] == "WEB-25" for f in inf.fallos):
            inf.marcar("WEB-25", "OK")
        if bloq:
            inf.notas.append(f"Peticiones externas bloqueadas para estabilizar: {', '.join(sorted(bloq)[:8])}")
        inf.notas.append("Capturas actuales (prueba de WEB-06/07/08 a 390/768/1440): "
                         + ", ".join(f"actual/{n}" for n in sorted(ok.values())))
        inf.datos["comparaciones"] = detalle
        inf.terminar(f"comparar: {len(detalle)} comparaciones, "
                     f"{sum(1 for f in inf.fallos)} fallos, {sum(1 for r in detalle if r['porcentaje'])} con diferencias")


if __name__ == "__main__":
    main()
