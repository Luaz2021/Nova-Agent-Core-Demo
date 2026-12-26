# -*- coding: utf-8 -*-
"""QA n3 - accesibilidad con axe-core local (WEB-16 y WEB-17).

  python a11y.py --carpeta DIR --rutas "/,/otra.html" --salida SALIDA
  python a11y.py --url http://localhost:8000 --anchos 390,1440

Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida. Nunca descarga axe: usa comun.ruta_axe().
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_web as cw  # noqa: E402

NOMBRE = "a11y"
GRAVES = ("critical", "serious")
ORDEN = {"minor": 0, "moderate": 1, "serious": 2, "critical": 3}


def analizar_ruta(ctx, base, ruta, ancho, axe_src, sin_externos):
    """Devuelve (violaciones, error, externas_fallidas)."""
    url = cw.url_ruta(base, ruta)
    page = ctx.new_page()
    page.set_viewport_size({"width": ancho, "height": 900})
    externas = set()

    def fallida(r):
        try:
            if comun.es_externo(r.url, base) and "ABORTED" not in (r.failure or "").upper():
                externas.add(r.url)
        except Exception:
            pass
    page.on("requestfailed", fallida)
    if sin_externos:
        def bloquear(route):
            if comun.es_externo(route.request.url, base) and route.request.url.startswith("http"):
                route.abort()
            else:
                route.continue_()
        page.route("**/*", bloquear)
    try:
        try:
            resp = cw.ir(page, url)
        except Exception as e:
            return None, f"no se pudo abrir: {str(e).splitlines()[0][:150]}", externas
        if resp is None or not (200 <= resp.status < 300):
            return None, f"no se pudo abrir: HTTP {resp.status if resp else 'sin respuesta'}", externas
        cw.esperar_carga(page)
        try:
            page.add_script_tag(content=axe_src)
        except Exception:
            page.evaluate(axe_src)
        res = page.evaluate("async () => await axe.run(document, {resultTypes:['violations']})")
        return res.get("violations", []), None, externas
    except Exception as e:
        return None, f"error ejecutando axe: {type(e).__name__}: {str(e).splitlines()[0][:150]}", externas
    finally:
        try:
            page.close()
        except Exception:
            pass


def main():
    ap = cw.parser_objetivo("Accesibilidad con axe-core (WEB-16, WEB-17)")
    ap.add_argument("--anchos", default="390,1440")
    ap.add_argument("--sin-externos", action="store_true", help="Bloquea las peticiones a otros hosts (resultado mas determinista)")
    args = ap.parse_args()
    anchos = cw.anchos_de(args.anchos, (390, 1440))
    if anchos is None:
        comun.config_invalida(NOMBRE, "--anchos invalido")
    rutas = cw.rutas_de(args.rutas)
    with cw.objetivo(args, NOMBRE) as base:
        inf = comun.Informe(NOMBRE, args.salida, base if args.url else f"carpeta {args.carpeta}")
        inf.no_cubierto += [
            "Solo violaciones automaticas de axe-core (cubre aprox. 30-40 % de WCAG); los 'incompletos' que axe no puede decidir no se revisan",
            "Navegacion por teclado, orden de foco y lector de pantalla real (WEB-18 es manual)",
            "Estados que exigen interaccion (menus abiertos, modales, formularios con errores)",
            "Contraste sobre imagenes o degradados que axe marca como incompleto",
        ]
        inf.datos.update({"rutas": rutas, "anchos": anchos})
        axe = comun.ruta_axe()
        if axe is None:
            inf.incompleto = True
            inf.marcar("WEB-16", "INCOMPLETO")
            inf.marcar("WEB-17", "INCOMPLETO")
            inf.aviso("WEB-16", "No hay axe-core local (n3/node_modules/axe-core o QA_AXE_PATH); no se descarga. Ejecuta instalar_entorno.py")
            inf.terminar("INCOMPLETO: falta axe-core local")
        if not cw.hay_playwright():
            inf.incompleto = True
            inf.marcar("WEB-16", "INCOMPLETO")
            inf.marcar("WEB-17", "INCOMPLETO")
            inf.aviso("WEB-16", "Falta playwright en este Python")
            inf.terminar("INCOMPLETO: falta playwright")
        axe_src = axe.read_text(encoding="utf-8")
        agrupado = {}   # (regla, ruta) -> dict
        externas_tot = {}
        abiertas = 0
        with cw.Navegador(reduced_motion="reduce", locale="es-ES") as ctx:
            for ruta in rutas:
                ok_ruta = False
                for ancho in anchos:
                    vios, err, ext = analizar_ruta(ctx, base, ruta, ancho, axe_src, args.sin_externos)
                    for u in ext:
                        externas_tot.setdefault(u, set()).add(ruta)
                    if err:
                        inf.fallo("WEB-16", f"{ruta} a {ancho}px: {err}", ruta=ruta, ancho=ancho)
                        continue
                    ok_ruta = True
                    for v in vios:
                        k = (v["id"], ruta)
                        g = agrupado.setdefault(k, {"regla": v["id"], "ruta": ruta, "impacto": v.get("impact") or "minor",
                                                    "help": v.get("help", ""), "anchos": [], "selectores": [], "nodos": 0})
                        if ancho not in g["anchos"]:
                            g["anchos"].append(ancho)
                        if ORDEN.get(v.get("impact") or "minor", 0) > ORDEN.get(g["impacto"], 0):
                            g["impacto"] = v.get("impact")
                        g["nodos"] = max(g["nodos"], len(v.get("nodes", [])))
                        for n in v.get("nodes", []):
                            sel = " ".join(n.get("target", [])) if isinstance(n.get("target"), list) else str(n.get("target"))
                            if sel not in g["selectores"] and len(g["selectores"]) < 3:
                                g["selectores"].append(sel)
                abiertas += ok_ruta
        inf.marcar("WEB-16", "OK")
        inf.marcar("WEB-17", "OK")
        for g in sorted(agrupado.values(), key=lambda x: (x["ruta"], x["regla"])):
            contraste = g["regla"] == "color-contrast"
            idl = "WEB-17" if contraste else "WEB-16"
            texto = (f"{g['regla']} ({g['impacto']}) en {g['ruta']} a {','.join(map(str, sorted(g['anchos'])))}px: {g['help']} "
                     f"[{g['nodos']} elementos; p. ej. {' | '.join(g['selectores'])}]")
            extra = dict(regla=g["regla"], ruta=g["ruta"], impacto=g["impacto"], anchos=sorted(g["anchos"]),
                         selectores=g["selectores"], help=g["help"])
            if g["impacto"] in GRAVES:
                inf.fallo(idl, texto, **extra)
            else:
                inf.aviso(idl, texto, **extra)
        for u, rs in sorted(externas_tot.items()):
            inf.aviso("WEB-16", f"Peticion externa fallida (no cuenta como fallo): {u} en {','.join(sorted(rs))}", url=u)
        inf.datos["violaciones"] = sorted(agrupado.values(), key=lambda x: (x["ruta"], x["regla"]))
        inf.terminar(f"{len(rutas)} rutas x {len(anchos)} anchos, {len(agrupado)} reglas con violaciones, "
                     f"{sum(1 for g in agrupado.values() if g['impacto'] in GRAVES)} graves")


if __name__ == "__main__":
    main()
