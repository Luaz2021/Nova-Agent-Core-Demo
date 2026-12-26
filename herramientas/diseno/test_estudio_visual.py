"""Tests de estudio_visual.py: elementos fijos que tapan, margen en movil, composicion de portada y conceptos que arriesgan."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("NOVA_DISENO_ESPERA", "0.2")
AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import estudio_visual as EV  # noqa: E402

CAB = """<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>t</title>
<style>*{box-sizing:border-box}body{margin:0;font:17px/1.5 sans-serif;background:#fff;color:#111}main{padding:0 20px;max-width:1240px;margin:0 auto}
section{min-height:700px;padding:60px 0}.fila{display:flex;justify-content:space-between}"""
CUERPO = "<main><h1>Portada de prueba</h1>" + "".join(
    f"<section><div class=fila><h2>Bloque {i}</h2><button>Siguiente {i}</button></div><p>{'Texto corrido que ocupa todo el ancho de la columna. ' * 12}</p></section>"
    for i in range(4)) + "</main>"
CAPSULA = "#c{position:fixed;right:20px;bottom:20px;width:300px;height:56px;background:#222;color:#fff}"
CARRUSEL = ".v{overflow-x:auto;%s}.p{display:flex;gap:16px;width:max-content}.t{width:300px;%s}.t i{display:block;height:200px;background:#a63}"
CARRUSEL_HTML = "<div class=v><div class=p>" + "".join(f"<div class=t><i></i><p>Pieza numero {i}</p></div>" for i in range(5)) + "</div></div>"


def pagina(css: str = "", extra: str = "", cuerpo: str = CUERPO) -> str:
    return CAB + css + "</style></head><body>" + cuerpo + extra + "</body></html>"


class TestNavegador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.nav = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.nav.close()
        cls.pw.stop()

    def medir(self, html: str, w: int = 1440, h: int = 900) -> dict:
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "index.html"
            p.write_text(html, encoding="utf-8")
            pag = self.nav.new_page(viewport={"width": w, "height": h})
            try:
                pag.goto(p.as_uri())
                r = EV.medir_fijos(pag, w, h, pag.evaluate("document.documentElement.scrollHeight"), 25)
                pag.evaluate("window.scrollTo(0,0)")
                r["portada"] = pag.evaluate(EV.JS_PORTADA)
                return r
            finally:
                pag.close()

    def limpia(self, html: str, w: int):
        r = self.medir(html, w)
        self.assertEqual(([], []), (r["fijos"], r["pegados"]))

    # ---- fijo que tapa
    def test_capsula_tapa_texto_y_controles(self):
        for w in (1440, 390):
            r = self.medir(pagina(CAPSULA, '<a id=c href="#">Reservar</a>'), w)
            self.assertEqual({"texto", "control"}, {x["que"] for x in r["fijos"]}, w)
            fallos, _ = EV.fallos_fijos(r)
            self.assertEqual(1, len(fallos), fallos)   # un renglon por elemento, no uno por linea tapada

    def test_boton_dentro_de_capa_transparente(self):
        css = "#k{position:fixed;inset:0;pointer-events:none}#k a{pointer-events:auto;position:absolute;right:20px;bottom:20px;width:300px;height:56px;background:#222}"
        self.assertTrue(self.medir(pagina(css, '<div id=k><a href="#">Reservar</a></div>'))["fijos"])

    def test_cabecera_fija_normal_no_cuenta(self):
        for w in (1440, 390):
            self.limpia(pagina("header{position:fixed;top:0;left:0;right:0;height:64px;background:#fff}main{padding-top:70px!important}", "<header><nav><a href='#'>Inicio</a></nav></header>"), w)
            self.limpia(pagina("header{position:fixed;top:14px;left:5%;width:90%;height:56px;background:#eee}", "<header><nav><a href='#'>Inicio</a></nav></header>"), w)

    def test_barra_inferior_de_lado_a_lado_no_cuenta(self):
        self.limpia(pagina("#b{position:fixed;left:0;right:0;bottom:0;height:60px;background:#222}main{padding-bottom:70px}", "<div id=b><a href='#'>Reservar</a></div>"), 390)

    def test_burbuja_pequena_solo_cuenta_si_tapa_al_final(self):
        css = "#w{position:fixed;right:16px;bottom:16px;width:56px;height:56px;border-radius:50%;background:#2a6}"
        self.limpia(pagina(css + "main{padding-bottom:90px}", "<a id=w href='#' aria-label=WhatsApp></a>"), 390)
        pie = "<footer style='text-align:right;padding:0 20px 20px'><a href='#'>Aviso legal</a></footer>"
        self.assertTrue(self.medir(pagina(css, pie + "<a id=w href='#' aria-label=WhatsApp></a>"), 390)["fijos"])

    def test_fijo_en_el_margen_oculto_o_sin_fondo_no_cuenta(self):
        self.limpia(pagina("main{max-width:700px!important}" + CAPSULA, "<a id=c href='#'>Reservar</a>"), 1440)
        self.limpia(pagina(CAPSULA + "#c{opacity:0}", "<a id=c href='#'>Reservar</a>"), 1440)
        self.limpia(pagina("#g{position:fixed;right:0;bottom:0;width:600px;height:200px;pointer-events:none}", "<div id=g></div>"), 1440)

    # ---- margen en movil
    def test_carrusel_pegado_al_borde(self):
        html = pagina(CARRUSEL % ("scroll-snap-type:x mandatory;padding:0 20px", "scroll-snap-align:start"), CARRUSEL_HTML)
        r = self.medir(html, 390)
        self.assertTrue([x for x in r["pegados"] if x["texto"].startswith("Pieza")], r)
        self.assertEqual([], self.medir(html, 1440)["pegados"])

    def test_carruseles_bien_hechos_no_cuentan(self):
        self.limpia(pagina(CARRUSEL % ("scroll-snap-type:x mandatory;padding:0 20px;scroll-padding:0 20px", "scroll-snap-align:start"), CARRUSEL_HTML), 390)
        # a sangre a proposito: la foto toca el borde y el pie lleva su margen
        self.limpia(pagina(CARRUSEL % ("scroll-snap-type:x mandatory", "scroll-snap-align:start") + ".t p{padding:0 20px}", CARRUSEL_HTML), 390)

    def test_cinta_en_marcha_y_letra_gigante_no_cuentan(self):
        css = "@keyframes m{to{transform:translateX(-50%)}}.c{overflow:hidden}.c div{width:max-content;animation:m 9s linear infinite}.g{font-size:90px;overflow:hidden}"
        self.limpia(pagina(css, "<div class=c><div>" + "pan de masa madre · " * 20 + "</div></div><div class=g>PAN</div>"), 390)

    # ---- foto apagada
    def test_velo_sobre_toda_la_foto(self):
        svg = "".join(f"<rect x='{x * 40}' y='{y * 40}' width='40' height='40' fill='{'%23222' if (x + y) % 2 else '%23edd'}'/>" for x in range(36) for y in range(23))
        foto = f"""<div class=h><img src="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' width='1440' height='900'>{svg}</svg>"><b class=velo></b><h1>Hola</h1></div>"""
        css = ".h{position:relative;height:900px}.h img,.velo{position:absolute;inset:0;width:100%%;height:100%%}.velo{background:%s}h1{position:relative}"
        total, corto = "rgba(140,78,59,.6)", "linear-gradient(90deg,rgba(40,20,10,.9),rgba(40,20,10,0) 45%)"
        for velo, apagada in ((total, True), (corto, False), ("none", False)):
            pag = self.nav.new_page(viewport={"width": 1440, "height": 900})
            try:
                pag.set_content(pagina(css % velo, cuerpo=foto))
                m = EV.medir_foto_portada(pag)
                self.assertEqual(apagada, bool(EV.fallo_foto(m)), (velo, m))
                self.assertEqual(0, pag.evaluate("document.querySelectorAll('#nova-css-foto,[data-nova-foto]').length"))   # no deja rastro
            finally:
                pag.close()
        self.assertEqual([], EV.fallo_foto(None))

    # ---- que chill se note
    def vida(self, dentro: str, js: str = "") -> dict:
        """Escena fija de 3 pantallas entre dos bloques normales; `js` recibe k (0-1), el avance dentro de la escena."""
        html = ("<style>body{margin:0;font:20px sans-serif}.e{height:3600px}.f{position:sticky;top:0;height:900px;background:#eed}.n{height:1200px;background:linear-gradient(#fff,#ccd)}</style>"
                f"<div class=n><h1>Hola</h1></div><section class=e><div class=f id=f>{dentro}</div></section><div class=n></div>"
                "<script>addEventListener('scroll',()=>{const k=Math.min(1,Math.max(0,(scrollY-1200)/2700));" + js + "})</script>")
        pag = self.nav.new_page(viewport={"width": 1440, "height": 900})
        try:
            pag.set_content(html)
            return EV.medir_vida(pag, 900)
        finally:
            pag.close()

    def test_escena_que_cambia_la_imagen(self):
        m = self.vida("", "document.getElementById('f').style.background=`hsl(${30+k*200} 60% ${85-k*60}%)`")
        self.assertEqual([], EV.falta_vida(m, "chill"), m)

    def test_quieta_numero_que_cambia_y_foto_congelada(self):
        numero = "<b id=h style='font-size:300px'>16</b>"
        for m in (self.vida("<h2>Nada</h2>"), self.vida(numero, "document.getElementById('h').textContent=16+Math.round(k*5)")):
            self.assertEqual(2, len(EV.falta_vida(m, "chill")), m)
            self.assertEqual([], EV.falta_vida(m, "normal"))   # normal no cambia

    def test_esqueleto_repetido(self):
        e = ["foto-a-sangre", "escena-fija", "foto-izquierda", "texto", "formulario"]
        webs = [{"proyecto": "otra", "fecha": "2026-12-22", "esqueleto": e}]
        self.assertTrue(EV.esqueleto_repetido(e, webs, "mia", "chill"))
        self.assertEqual([], EV.esqueleto_repetido(e, webs, "otra", "chill"))
        self.assertEqual([], EV.esqueleto_repetido(e, webs, "mia", "normal"))
        self.assertEqual([], EV.esqueleto_repetido(["texto", "rejilla", "formulario", "escena-fija", "foto-derecha"], webs, "mia", "chill"))

    # ---- portada
    def test_dos_mitades(self):
        dos = "<div style='display:flex;height:800px'><div style='width:50%'><h1>Titular a un lado</h1></div><img style='width:45%;height:700px' src='data:image/svg+xml,<svg xmlns=\"http://www.w3.org/2000/svg\"/>'></div>"
        sangre = "<div style='position:relative;height:800px'><canvas style='position:absolute;inset:0;width:100%;height:100%'></canvas><h1 style='position:relative'>Titular dentro</h1></div>"
        a, b = self.medir(pagina(cuerpo=dos))["portada"], self.medir(pagina(cuerpo=sangre))["portada"]
        self.assertTrue(a["dos_mitades"])
        self.assertFalse(b["dos_mitades"])
        self.assertTrue(EV.fallo_portada(a, {"composicion": "escena-a-sangre"}))
        self.assertEqual([], EV.fallo_portada(a, {"composicion": "dos-mitades"}) + EV.fallo_portada(b, {"composicion": "escena-a-sangre"}) + EV.fallo_portada(a, None))


VENDE, OFICIO = "Té, infusiones y repostería para merendar", "La tetera que se inclina y las hojas que se abren en el agua"


def concepto(i: int, **k) -> dict:
    return {"_titulo": f"Concepto {i}", "composicion": list(EV.COMPOSICIONES)[i], "recordara": "Inclinas la tetera con el dedo y se llena tu taza",
            "la foto ensena": "una tetera sirviendo té verde", **k}


class TestConceptos(unittest.TestCase):
    def faltas(self, *cs):
        return " | ".join(m for m, _ in EV.faltas_conceptos(list(cs), VENDE, OFICIO))

    def test_conceptos_buenos(self):
        self.assertEqual("", self.faltas(concepto(0), concepto(1), concepto(2)))
        self.assertEqual("", self.faltas(concepto(0, composicion="otra: bandeja de tres pisos"), concepto(1), concepto(2)))

    def test_misma_composicion(self):
        self.assertIn("composiciones de portada distintas", self.faltas(concepto(0), concepto(0), concepto(2)))
        self.assertIn("Composición debe ser", self.faltas(concepto(0, composicion="moderna"), concepto(1), concepto(2)))

    def test_foto_de_otra_cosa(self):
        self.assertIn("la foto enseña", self.faltas(concepto(0, **{"la foto ensena": "un chorro de café cayendo en la taza"}), concepto(1), concepto(2)))
        self.assertIn("falta «La foto enseña»", self.faltas(concepto(0, **{"la foto ensena": ""}), concepto(1), concepto(2)))

    def test_recordara_generico_o_tecnico(self):
        self.assertIn("técnica o del ambiente", self.faltas(concepto(0, recordara="La vitrina de té se desliza con inercia suave por la pantalla"), concepto(1), concepto(2)))
        self.assertIn("cualquier negocio", self.faltas(concepto(0, recordara="Las letras enormes van cambiando de color cuando bajas"), concepto(1), concepto(2)))

    def test_riesgo(self):
        self.assertTrue(EV.falta_riesgo(["Encaja con el gusto del usuario"]))
        self.assertEqual([], EV.falta_riesgo(["Riesgo: el 1 era el seguro; este obliga a servir el té y eso se recuerda"]))


if __name__ == "__main__":
    unittest.main()
