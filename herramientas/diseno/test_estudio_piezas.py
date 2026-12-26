"""Regresion de estudio_piezas.py (22/12/2026): 3 carpetas, marca y estructura, tecnicas y apps.
Ejecutar: python -m unittest test_estudio_piezas"""
import json
import os
import re
import sys
import unittest
from pathlib import Path

import estudio_diseno as ED
import estudio_piezas as EP
import test_estudio_diseno as T
from PIL import Image


class BaseP(unittest.TestCase):
    """Usa los datos buenos de test_estudio_diseno sin volver a ejecutar sus tests."""
    setUp, tearDown = T.Base.setUp, T.Base.tearDown
    run_cmd, comprobar, escribir = T.Base.run_cmd, T.Base.comprobar, T.Base.escribir
    laminas_falsas, hasta, buenos = T.Base.laminas_falsas, T.Base.hasta, T.Base.buenos


class TestCarpetas(BaseP):
    def test_proyecto_nuevo_crea_las_tres_y_trabaja_en_v1(self):
        raiz = self.tmp / "panaderia"
        code, out = self.run_cmd("iniciar", str(raiz), "web para un obrador")
        self.assertEqual(code, 0, out)
        for rel in ("1_legado/marca", "2_versiones/coordinacion", "2_versiones/pruebas", "3_final", "AGENTS.md"):
            self.assertTrue((raiz / rel).exists(), rel)
        v1 = raiz / "2_versiones" / "v1_web"
        self.assertTrue((v1 / "diseno" / "estado_estudio.json").is_file())
        self.assertFalse((raiz / "diseno").exists())
        self.assertIn(str(v1.resolve()), out)
        self.assertEqual(EP.nombre_proyecto(v1), "panaderia")
        # la raiz vale como carpeta en el resto de ordenes, y volver a iniciar no crea otra version
        self.assertIn("panaderia", self.run_cmd("estado", str(raiz))[1])
        self.run_cmd("iniciar", str(raiz), "web para un obrador")
        self.assertEqual([p.name for p in (raiz / "2_versiones").glob("v*")], ["v1_web"])

    def test_proyecto_con_web_o_estudio_no_se_reordena(self):
        for n, archivo in (("a", "index.html"), ("b", "package.json"), ("c", "diseno/x.md")):
            r = self.tmp / n
            (r / archivo).parent.mkdir(parents=True)
            (r / archivo).write_text("x", encoding="utf-8")
            self.assertEqual(EP.preparar_carpetas(r), r)
            self.assertFalse((r / "2_versiones").exists())

    def test_version_explicita_y_resolver_elige_la_mas_alta(self):
        r = self.tmp / "proy"
        for v in ("v2_web", "v10_web"):
            self.assertEqual(self.run_cmd("iniciar", str(r / "2_versiones" / v), "web")[0], 0)
        self.assertEqual(EP.resolver(r).name, "v10_web")
        self.assertEqual(EP.dir_marca(r / "2_versiones" / "v2_web"), r / "1_legado" / "marca")

    def test_el_registro_lleva_el_nombre_del_proyecto(self):
        raiz = self.tmp / "panaderia"
        self.run_cmd("iniciar", str(raiz), "web para un obrador")
        self.p = raiz / "2_versiones" / "v1_web"
        self.d = self.p / "diseno"
        for s in ("idea", "referencias", "conceptos", "eleccion"):
            self.buenos(s)
            self.comprobar(0)
        nombres = [w.get("proyecto") for w in ED.cargar_registro()["webs"]]
        self.assertIn("panaderia", nombres)
        self.assertNotIn("v1_web", nombres)
        self.assertTrue((raiz / "1_legado" / "marca" / "voz.md").is_file())  # plantillas de marca listas al llegar a direccion_arte
        T.marca_buena(raiz / "1_legado" / "marca")
        self.escribir("direccion_arte.md", T.DIRECCION)
        self.comprobar(0)


class TestMarcaYEstructura(BaseP):
    def test_un_solo_mensaje_con_todo_lo_que_falta(self):
        self.hasta("direccion_arte")
        self.escribir("direccion_arte.md", T.DIRECCION.replace("## Estructura", "## Otra").replace("Prohibidos aceptados: sí", "Prohibidos aceptados:"))
        out = self.comprobar(5)
        for x in ("prohibidos", "Estructura", "estrategia.md", "voz.md", "identidad.json", "logo.svg", "logo_negativo.svg", "aplicaciones.md"):
            self.assertIn(x, out)
        self.assertLessEqual(out.count("[FALLO]"), 9)  # una linea por archivo, no una por dato

    def test_plantilla_sin_tocar_tambien_avisa_de_la_marca(self):
        self.hasta("direccion_arte")
        out = self.comprobar(5, "sin hacer")
        self.assertIn("voz.md", out)

    def test_marca_completa_pasa_y_cada_hueco_se_nombra(self):
        m = self.p / "marca"
        T.marca_buena(m)
        self.assertEqual(EP.faltas_marca(self.p, "Young Serif"), [])
        self.assertIn("Gloock", EP.faltas_marca(self.p, "Gloock")[0][0])
        (m / "logo_negativo.svg").write_bytes((m / "logo.svg").read_bytes())
        self.assertIn("distinto", EP.faltas_marca(self.p)[0][0])
        (m / "logo_negativo.svg").write_text("<svg viewBox='0 0 1 1'></svg>", encoding="utf-8")
        self.assertIn("vacío", EP.faltas_marca(self.p)[0][0])

    def test_la_marca_del_estudio_no_justifica_colores_y_la_del_cliente_si(self):
        """Sin esto, rellenar identidad.json con la propia paleta anulaba el control «el color sale de las imágenes»."""
        T.marca_buena(self.p / "marca")
        T.medios_flow(self.p, 4)
        self.assertEqual(EP.paleta_cliente(self.p), [])
        j = self.p / "marca" / "identidad.json"
        j.write_text(j.read_text(encoding="utf-8").replace('"origen": "estudio", ', ""), encoding="utf-8")
        self.assertEqual(len(EP.paleta_cliente(self.p)), 3)

    def test_vale_el_formato_de_agencia_marca(self):
        """Si la marca se hizo con marca.py (guiones y negritas, logo en marca\\logo) no hay que rehacerla."""
        m = self.p / "marca"
        T.marca_buena(m)
        (m / "estrategia.md").write_text(
            "- **Posicionamiento:** Para vecinos que quieren pan de verdad, el obrador es la panadería que hornea de noche y no congela\n"
            "- **La verdad del negocio** (lo que tiene y los demás no): masa madre alimentada a mano cada tarde\n"
            "- **Personalidad:** 3 adjetivos que SÍ es y 3 que NO es: paciente, honesto, cálido / fino, rápido, ruidoso\n", encoding="utf-8")
        (m / "logo").mkdir()
        for n in ("logo.svg", "logo_negativo.svg"):
            (m / n).rename(m / "logo" / n)
        self.assertEqual(EP.faltas_marca(self.p), [])

    def test_estructura_maqueta_repetida_y_forma(self):
        self.assertEqual(EP.faltas_estructura(T.DIRECCION), [])
        mala = T.DIRECCION.replace("retrato partido con cita grande a la izquierda", "formulario corto a media página sobre papel").replace("Relato: Proceso", "x")
        self.assertIn("maqueta", EP.faltas_estructura(mala)[0][0])
        self.assertIn("forma del relato", EP.faltas_estructura(T.DIRECCION.replace("Forma del relato: Proceso", "Forma del relato: bonita"))[0][0])


class TestColorDeUnArchivo(BaseP):
    def test_sale_de_vale_con_el_nombre_del_archivo(self):
        """22/12: Nova escribia «corteza de hojaldre en croissants.webp» y se le rechazaba: un turno perdido en cada web."""
        dire = T.DIRECCION.replace("imagen P1 (la harina y el papel del mostrador)", "corteza de hojaldre en croissants.webp")
        self.assertIn("croissants.webp", dire)
        self.assertEqual(ED.v_color_seccion(dire, {"fondo": "#F3EDE2", "texto": "#1A1612", "acento": "#2F6F4F"})[0], [])
        self.assertTrue(ED.v_color_seccion(dire.replace("en croissants.webp", "muy bonita"), {})[0])


class TestCursivas(BaseP):
    def test_tic_de_la_palabra_en_cursiva(self):
        def web(*tit):
            (self.p / "index.html").write_text("<html><body>" + "".join(f"<section>{t}</section>" for t in tit) + "</body></html>", encoding="utf-8")
            return " ".join(ED.analizar(self.p, None, "normal")[0])
        tic = ["<h1>La tarde se <em>alarga</em></h1>", "<h2>La vitrina de <i>hoy</i></h2>", "<h2>Hojas y <em>reposo</em></h2>"]
        self.assertIn("cursiva de adorno en 3 de 3", web(*tic))
        self.assertIn("cursiva de adorno en 1 de 2", web(tic[0], "<h2>Hojas y reposo</h2>"))   # 22/12: con «máximo dos» Nova ponía justo dos
        self.assertNotIn("cursiva de adorno", web('<h2>La <i lang="fr">mise en place</i> del obrador</h2>'))  # extranjerismo: ortografía
        premium = lambda *x: web(*x) and " ".join(ED.analizar(self.p, None, "premium")[0])  # noqa: E731
        self.assertNotIn("cursiva de adorno", premium(tic[0], "<h2>Hojas y reposo</h2>"))
        self.assertIn("cursiva de adorno en 2", premium(*tic[:2]))
        self.assertNotIn("cursiva de adorno", web(*["<h2><em>Entero en cursiva</em></h2>"] * 3))  # una display cursiva entera no es el tic


class TestTecnicas(BaseP):
    def test_catalogo_tiene_las_12_y_el_recetario(self):
        c = EP.catalogo_tecnicas()
        self.assertTrue({f"t{i}" for i in range(1, 13)} <= set(c))
        self.assertIn("texto_detras_objeto", c)
        self.assertIn("T4: Máscaras", ED.PLANTILLAS["momento_firma"])

    def test_pide_porque_ligado_y_dato_de_la_receta(self):
        idea = T.IDEA
        self.assertEqual(EP.faltas_tecnicas(T.MOMENTO, "top", idea), [])
        sin = EP.faltas_tecnicas(T.MOMENTO.split("## Técnicas")[0], "top", idea)
        self.assertEqual(len(sin), 1)
        inventada = re.sub(r"Receta: border.*", "Receta: un efecto de máscara muy suave", T.MOMENTO)
        self.assertIn("literal", EP.faltas_tecnicas(inventada, "top", idea)[0][0])
        generico = T.MOMENTO.replace("el arco es la boca del horno donde se cuece la masa madre del obrador", "queda moderno, elegante, visual y muy atractivo siempre")
        self.assertIn("porqué", EP.faltas_tecnicas(generico, "top", idea)[0][0])
        self.assertIn("catálogo", EP.faltas_tecnicas(T.MOMENTO.replace("- T4 ", "- T99 "), "top", idea)[0][0])

    def test_nivel_normal_vale_con_una(self):
        una = "\n".join(x for x in T.MOMENTO.splitlines() if not x.startswith("- T11"))
        self.assertEqual(EP.faltas_tecnicas(una, "normal", T.IDEA), [])
        self.assertTrue(EP.faltas_tecnicas(una, "chill", T.IDEA))

    def test_construir_pide_que_esten_en_la_web(self):
        self.assertEqual(EP.faltas_tecnicas_web(T.MOMENTO, T.WEB_BUENA), [])
        f = EP.faltas_tecnicas_web(T.MOMENTO, T.WEB_BUENA.replace('data-tecnica="T4"', ""))
        self.assertIn("T4", f[0][0])
        self.assertNotIn("T11", f[0][0])
        self.assertEqual(EP.faltas_tecnicas_web("# Momento de un estudio anterior\nTécnica: video", "<html>"), [])


def captura(p: Path, w: int, h: int, fondo="#F3EDE2", acento="#2F6F4F", marca=None):
    """Cada nombre sale distinto (dos capturas idénticas cuentan como una); `marca` fija la variante."""
    marca = {"inicio": 0}.get(p.stem, 1 + sum(p.stem.encode()) % 97) if marca is None else marca
    p.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (w, h), fondo)
    im.paste(acento, (20, h - 90, w - 20, h - 40))
    for i in range(24):
        im.paste((30 + i * 7, 60 + i * 5, 40 + i * 3), (20, 60 + i * 20, w // 2, 74 + i * 20))
    im.paste((120, 40, 30), (w // 2 + 20, 60, w // 2 + 40 + marca * w // 260, 160))
    im.save(p)


class TestApps(BaseP):
    def test_soporte(self):
        self.assertEqual(EP.leer_soporte("Nivel: top"), "web")
        self.assertEqual(EP.leer_soporte("Soporte: Móvil"), "movil")
        self.assertIsNone(EP.leer_soporte("Soporte: nevera"))
        for t in ("movil, escritorio", "Móvil y escritorio", "movil|escritorio", "ambos"):
            self.assertEqual(EP.leer_soporte("Soporte: " + t), EP.AMBOS, t)
        self.assertIsNone(EP.leer_soporte("Soporte: movil, nevera"))

    def preparar(self):
        self.escribir("idea.md", T.IDEA + "\nSoporte: movil\n" if "Soporte:" not in T.IDEA else T.IDEA)
        (self.p / "main.py").write_text('import flet as ft\nFUENTE = "Young Serif"\n', encoding="utf-8")
        self.fuente = self.p / "assets" / "YoungSerif-Regular.ttf"
        self.fuente.parent.mkdir(exist_ok=True)
        self.fuente.write_bytes(b"ttf")
        os.utime(self.p / "main.py", (1_700_000_000, 1_700_000_000))
        self.caps = self.d / EP.CAPTURAS_APP
        for n in ("inicio", "buscar", "ficha", "perfil", "carrito_vacio"):
            captura(self.caps / f"{n}.png", 390, 844)

    def test_movil_bueno_y_cada_fallo(self):
        self.preparar()
        rev = lambda: EP.revisar_capturas_app(self.p, "movil", "#F3EDE2", "#2F6F4F")[0]  # noqa: E731
        self.assertEqual(rev(), [])
        self.assertEqual(EP.faltas_codigo_app(self.p, "Young Serif"), [])
        self.assertTrue(EP.faltas_codigo_app(self.p, "Gloock"))
        self.fuente.unlink()  # nombrarla no basta: sin el archivo se ve otra
        self.assertIn("no lleva la fuente", EP.faltas_codigo_app(self.p, "Young Serif")[0][0])
        for carga in ('URL = "https://fonts.googleapis.com/css2?family=Young+Serif"', "GoogleFonts.youngSerif()"):
            (self.p / "carga.py").write_text(carga, encoding="utf-8")
            self.assertEqual(EP.faltas_codigo_app(self.p, "Young Serif"), [], carga)
        (self.p / "carga.py").unlink()
        os.utime(self.p / "main.py", (1_700_000_000, 1_700_000_000))
        captura(self.caps / "inicio.png", 1440, 900)
        self.assertIn("no es de móvil", " ".join(rev()))
        captura(self.caps / "inicio.png", 390, 844)
        (self.caps / "carrito_vacio.png").rename(self.caps / "carrito.png")
        self.assertIn("estado vacío", " ".join(rev()))
        self.assertIn("no usa la paleta", " ".join(EP.revisar_capturas_app(self.p, "movil", "#102030", "")[0]))
        os.utime(self.p / "main.py", None)
        for c in self.caps.glob("*.png"):
            os.utime(c, (1_700_000_000, 1_700_000_000))
        self.assertIn("anteriores al último cambio", " ".join(rev()))

    def test_pantalla_de_error_de_flet_e_iguales_no_cuentan(self):
        self.preparar()
        rota = Image.new("RGB", (390, 844), "#F8F9FF")
        rota.paste("#FFDAD6", (20, 396, 370, 448))
        for i in range(40):
            rota.paste((65 + i * 3, i * 3, 2), (70 + i * 6, 410, 73 + i * 6, 422))
        self.assertTrue(EP.pantalla_rota(rota))
        rota.save(self.caps / "ficha.png")
        rev = lambda: EP.revisar_capturas_app(self.p, "movil", "#F3EDE2", "#2F6F4F")  # noqa: E731
        f = " ".join(rev()[0])
        self.assertIn("ficha.png (la app se ha roto", f)
        self.assertIn("Hay 4 capturas válidas", f)
        captura(self.caps / "ficha.png", 390, 844, marca=0)  # la misma imagen que inicio
        fallos, oks, _ = rev()
        self.assertIn("Hay 4 capturas válidas", " ".join(fallos))
        self.assertIn("ficha.png", " ".join(o for o in oks if "idénticas" in o))
        # un aviso de error propio de la app, con su diseño, no es la pantalla rota
        self.assertFalse(EP.pantalla_rota(Image.open(self.caps / "carrito_vacio.png")))

    def test_escritorio_pide_ventana_estrecha(self):
        self.preparar()
        for c in self.caps.glob("*.png"):
            captura(c, 1440, 900)
        self.assertIn("ventana estrecha", " ".join(EP.revisar_capturas_app(self.p, "escritorio")[0]))
        for n in ("a", "b"):
            captura(self.caps / f"{n}_1024.png", 1024, 768)
        self.assertEqual(EP.revisar_capturas_app(self.p, "escritorio")[0], [])

    def test_los_dos_soportes_se_revisan_por_separado(self):
        self.preparar()
        rev = lambda: EP.revisar_capturas_app(self.p, EP.AMBOS, "#F3EDE2", "#2F6F4F")  # noqa: E731
        f = rev()[0]
        self.assertTrue(f and all(x.startswith("Escritorio:") for x in f), f)
        for n in ("inicio", "buscar", "ficha", "perfil", "carrito_vacio"):
            captura(self.caps / f"{n}_1440.png", 1440, 900)
        self.assertIn("ventana estrecha", " ".join(rev()[0]))
        for n in ("inicio", "ficha"):
            captura(self.caps / f"{n}_1024.png", 1024, 768)
        fallos, oks, caps = rev()
        self.assertEqual((fallos, len(caps)), ([], 12))
        self.assertTrue(any(x.startswith("Móvil:") for x in oks))
        (self.caps / "carrito_vacio.png").rename(self.caps / "carrito.png")
        self.assertEqual([x[:6] for x in rev()[0]], ["Móvil:"])
        self.escribir("idea.md", "Nivel: normal\nSoporte: movil, escritorio\n")
        ED.revision_app(self.p, self.d)
        self.assertTrue((self.d / "hoja_movil.png").is_file() and (self.d / "hoja_escritorio.png").is_file())

    def test_app_sin_fotos_no_escribe_planos_ni_tecnicas_de_web(self):
        sin_tec = T.MOMENTO.split("## Técnicas")[0]
        self.assertEqual(EP.faltas_tecnicas(sin_tec, "normal", T.IDEA, app=True), [])
        self.assertTrue(EP.faltas_tecnicas(sin_tec, "normal", T.IDEA))
        plano = "# Planos\nSin planos: app sin fotos; lo visual sale de la tipografía y los estados\n"
        for nivel, soporte, vale in (("normal", "movil", True), ("top", "movil", False), ("normal", "web", False)):
            self.escribir("idea.md", f"Nivel: {nivel}\nSoporte: {soporte}\n")
            self.escribir("lista_planos.md", plano)
            f, _ = ED.v_planos(self.p, self.d, {"nivel": nivel})
            self.assertEqual(f == [], vale, (nivel, soporte, f))
        self.escribir("idea.md", "Nivel: normal\nSoporte: movil\n")
        self.escribir("lista_planos.md", "# Planos\nSin planos: no\n")
        self.assertTrue(ED.v_planos(self.p, self.d, {"nivel": "normal"})[0])

    def test_color_de_error_declarado_como_excepcion(self):
        (self.p / "marca").mkdir(exist_ok=True)
        (self.p / "marca" / "identidad.json").write_text('{"c": ["#161A1D", "#ECEAE2", "#29B37D"]}', encoding="utf-8")
        color = ("Fondo: #161A1D\nTexto: #ECEAE2\nAcento: %s\n\n## Color\n" + "".join(f"- {h} | Sale de: marca | Papel: x | Por qué: y\n" for h in ("#161A1D", "#ECEAE2", "#29B37D", "#D9534F")))
        medir = lambda: [m for m, _ in ED.control_medios_color(self.p, self.d, "normal")[0]]  # noqa: E731
        self.escribir("idea.md", "Nivel: normal\nSoporte: movil\n")
        self.escribir("direccion_arte.md", color % "#29B37D")
        self.assertIn("#D9534F", " ".join(medir()))
        self.assertNotIn("Flow", " ".join(a for _, a in ED.control_medios_color(self.p, self.d, "normal")[0]))
        exc = "Excepciones: #D9534F = rojo reservado a los errores de carga\n"
        self.escribir("direccion_arte.md", color % "#29B37D" + exc)
        self.assertEqual(medir(), [])
        self.escribir("direccion_arte.md", color % "#D9534F" + exc)  # el acento no se libra declarándolo excepción
        self.assertIn("#D9534F", " ".join(medir()))

    def test_ayuda_dice_que_python_tiene_flet(self):
        from unittest import mock
        py = self.p / "Nova" / "entornos" / "flet-0.28.3" / "Scripts" / "python.exe"
        py.parent.mkdir(parents=True)
        py.write_bytes(b"")
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.p)}):
            self.assertIn(str(py), EP.ayuda_app(self.p, "movil"))
        with mock.patch.object(sys, "platform", "win32"), mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.p / "nada")}):
            self.assertNotIn("Python de Nova", EP.ayuda_app(self.p, "movil"))

    def test_lamina_de_app_dibuja_la_pantalla(self):
        c = {"idea": "La hornada del día", "paleta": "#F3EDE2, #FFFFFF, #20180F, #2F6F4F", "fondo": "#F3EDE2", "acento": "#2F6F4F", "display": "Young Serif",
             "texto": "Hanken Grotesk", "pantalla": "Hornada de hoy | 07:00 Barra | 08:30 Hogaza <2 kg> | Sacar del horno"}
        web = ED.html_lamina(1, "x", c, ["data:foto"], "")
        self.assertIn("data:foto", web)
        self.assertNotIn('class="tel"', web)
        for soporte, tel, ven in (("movil", 1, 0), ("escritorio", 0, 1), (EP.AMBOS, 1, 1)):
            h = ED.html_lamina(1, "x", c, ["data:foto"], "", soporte)
            self.assertEqual((h.count('class="tel"'), h.count('class="ven"')), (tel, ven))
            self.assertNotIn("data:foto", h)
            self.assertIn("Hogaza &lt;2 kg&gt;", h)
            self.assertIn("Sacar del horno", h)
        self.assertIn("Meter la masa", EP.html_pantalla_app({"recorrido": "1. Meter la masa\n2. Sacarla"}, "movil", "#111111", "#FFFFFF", "#2F6F4F", "#FFFFFF"))
        self.escribir("idea.md", "Soporte: movil")
        self.escribir("conceptos.md", T.conceptos_md())
        antes = ED.firma_conceptos(self.p, self.d)
        self.escribir("conceptos.md", T.conceptos_md({0: {"Pantalla": "Otra | a | b | c"}}))
        self.assertNotEqual(antes, ED.firma_conceptos(self.p, self.d))

    def test_estudio_de_app_llega_a_la_critica_sin_index(self):
        self.assertEqual(self.run_cmd("iniciar", str(self.p), "app de un obrador")[0], 0)
        for s in ED.PASOS[:ED.PASOS.index("construir")]:
            self.buenos(s)
            if s == "idea":
                self.escribir("idea.md", re.sub(r"(?m)^(Nivel:.*)$", r"\1\nSoporte: movil", T.IDEA, count=1))
            self.comprobar(0)
        self.comprobar(5, "No hay código de la app")
        (self.p / "main.py").write_text('import flet as ft\nFUENTE = "Young Serif"\n', encoding="utf-8")
        self.comprobar(5, "no lleva la fuente")
        (self.p / "YoungSerif.ttf").write_bytes(b"ttf")
        out = self.comprobar(0)
        self.assertIn("Es una APP", out)
        for n in ("inicio", "buscar", "ficha", "perfil", "error_red"):
            captura(self.d / EP.CAPTURAS_APP / f"{n}.png", 390, 844)
        code, out = self.run_cmd("critica", str(self.p))
        self.assertEqual(code, 0, out)
        self.assertIn("5 capturas reales", out)
        self.assertNotIn("[FALLA]", out)
        self.assertTrue((self.d / "criticas" / "ronda1" / "hoja_movil.png").is_file())


if __name__ == "__main__":
    unittest.main()
