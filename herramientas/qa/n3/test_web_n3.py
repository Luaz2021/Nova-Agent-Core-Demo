# -*- coding: utf-8 -*-
"""Tests de las herramientas WEB de n3 (a11y, rendimiento, capturas, recorrido).

  python test_web_n3.py            # todo (incluye el test lento de Lighthouse)
  set QA_N3_RAPIDO=1 & python test_web_n3.py   # se salta Lighthouse
Necesita un Python con playwright, pillow y numpy (Chromium de Playwright ya instalado).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

N3 = Path(__file__).resolve().parent
sys.path.insert(0, str(N3))
import capturas  # noqa: E402
import comun  # noqa: E402
import comun_web as cw  # noqa: E402
import recorrido  # noqa: E402
import rendimiento  # noqa: E402

LIMPIA = N3 / "trampa_web" / "limpia"
SUCIA = N3 / "trampa_web" / "sucia"
TMP = Path(tempfile.mkdtemp(prefix="test_web_n3_"))


def correr(script, *args, tope=420):
    """Ejecuta una CLI de n3; devuelve (codigo, stdout)."""
    r = subprocess.run([sys.executable, str(N3 / script), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=tope)
    return r.returncode, r.stdout + r.stderr


def informe(salida, nombre):
    return json.loads((Path(salida) / f"{nombre}.json").read_text(encoding="utf-8"))


def copia(origen, nombre):
    d = TMP / nombre
    shutil.copytree(origen, d)
    return d


class TestA11y(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cl, cls.ol = correr("a11y.py", "--carpeta", LIMPIA, "--salida", TMP / "a11y_limpia", "--anchos", "390,1440")
        cls.cs, cls.os_ = correr("a11y.py", "--carpeta", SUCIA, "--salida", TMP / "a11y_sucia", "--anchos", "390,1440")

    def test_limpia_ok(self):
        self.assertEqual(self.cl, 0, self.ol)
        self.assertTrue(self.ol.startswith("QA-N3 A11Y: OK"))
        j = informe(TMP / "a11y_limpia", "a11y")
        self.assertEqual(j["ids"], {"WEB-16": "OK", "WEB-17": "OK"})
        self.assertEqual(j["fallos"], [])

    def test_sucia_falla_16_y_17(self):
        self.assertEqual(self.cs, 1, self.os_)
        self.assertTrue(self.os_.startswith("QA-N3 A11Y: FALLA"))
        j = informe(TMP / "a11y_sucia", "a11y")
        self.assertEqual(j["ids"]["WEB-16"], "FALLA")
        self.assertEqual(j["ids"]["WEB-17"], "FALLA")
        reglas = {f.get("regla") for f in j["fallos"]}
        self.assertTrue({"image-alt", "button-name", "color-contrast"} <= reglas, reglas)
        # agrupado por regla+ruta, con los dos anchos y selectores de ejemplo
        f = next(x for x in j["fallos"] if x.get("regla") == "image-alt")
        self.assertEqual(f["anchos"], [390, 1440])
        self.assertTrue(f["selectores"])

    def test_externo_es_aviso_nunca_fallo(self):
        j = informe(TMP / "a11y_sucia", "a11y")
        self.assertTrue(any("externo.invalid" in a["que"] for a in j["avisos"]))
        self.assertFalse(any("externo.invalid" in f["que"] for f in j["fallos"]))

    def test_ruta_inexistente_falla_16(self):
        c, o = correr("a11y.py", "--carpeta", LIMPIA, "--rutas", "/no-existe.html", "--anchos", "390", "--salida", TMP / "a11y_404")
        self.assertEqual(c, 1, o)
        self.assertIn("no se pudo abrir", informe(TMP / "a11y_404", "a11y")["fallos"][0]["que"])

    def test_config_invalida(self):
        c, _ = correr("a11y.py", "--salida", TMP / "x")
        self.assertEqual(c, 3)


class TestCapturasNumpy(unittest.TestCase):
    def test_tolerancia_y_porcentaje(self):
        import numpy as np
        a = np.full((100, 100, 3), 100, dtype=np.uint8)
        b = a.copy()
        b[:10, :10] += 20          # 100 px (1 %) con diferencia 20: bajo la tolerancia 24
        m, pct = capturas.comparar_arrays(a, b, 24)
        self.assertEqual(pct, 0.0)
        b[:10, :10] += 10          # diferencia 30 > 24
        m, pct = capturas.comparar_arrays(a, b, 24)
        self.assertAlmostEqual(pct, 1.0)
        self.assertEqual(int(m.sum()), 100)
        _, pct2 = capturas.comparar_arrays(a, b, 30)   # 30 no supera 30
        self.assertEqual(pct2, 0.0)

    def test_un_solo_canal_cuenta(self):
        import numpy as np
        a = np.zeros((10, 10, 3), dtype=np.uint8)
        b = a.copy()
        b[0, 0, 2] = 200
        _, pct = capturas.comparar_arrays(a, b, 24)
        self.assertAlmostEqual(pct, 1.0)

    def test_archivos_umbral_y_tamano(self):
        import numpy as np
        from PIL import Image
        a = np.full((100, 100, 3), 255, dtype=np.uint8)
        b = a.copy()
        b[:5, :] = 0                                    # 5 %
        Image.fromarray(a).save(TMP / "a.png")
        Image.fromarray(b).save(TMP / "b.png")
        Image.fromarray(a[:80]).save(TMP / "c.png")     # alto distinto
        r = capturas.comparar_archivos(TMP / "a.png", TMP / "b.png", 24, TMP / "diff_t.png")
        self.assertTrue(r["mismo_tam"])
        self.assertAlmostEqual(r["porcentaje"], 5.0)
        d = np.array(Image.open(TMP / "diff_t.png").convert("RGB"))
        self.assertEqual(tuple(d[0, 0]), (255, 0, 0))
        self.assertNotEqual(tuple(d[50, 50]), (255, 0, 0))
        r2 = capturas.comparar_archivos(TMP / "a.png", TMP / "c.png", 24)
        self.assertFalse(r2["mismo_tam"])
        self.assertEqual(r2["tam_base"][1], 100)
        self.assertEqual(r2["tam_actual"][1], 80)

    def test_nombre_ruta(self):
        self.assertEqual(cw.nombre_ruta("/"), "inicio")
        self.assertEqual(cw.nombre_ruta("/a/b.html"), "a_b.html")


class TestCapturasNavegador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = copia(LIMPIA, "web_cap")
        (cls.web / "otra.html").write_text("<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>Otra</title></head>"
                                           "<body><h1>Otra</h1></body></html>", encoding="utf-8")
        cls.base = TMP / "base_cap"
        cls.c_base, cls.o_base = correr("capturas.py", "base", "--carpeta", cls.web, "--base", cls.base,
                                        "--salida", TMP / "cap_base")

    def comparar(self, web, salida, *extra):
        return correr("capturas.py", "comparar", "--carpeta", web, "--base", self.base, "--salida", TMP / salida, *extra)

    def test_1_base_guarda_todo(self):
        self.assertEqual(self.c_base, 0, self.o_base)
        nombres = sorted(p.name for p in self.base.glob("*.png"))
        self.assertEqual(nombres, ["inicio__1440.png", "inicio__390.png", "inicio__768.png"])
        man = json.loads((self.base / "manifiesto.json").read_text(encoding="utf-8"))
        self.assertEqual(man["anchos"], [390, 768, 1440])
        self.assertEqual(man["rutas"], ["/"])

    def test_2_igual_ok(self):
        c, o = self.comparar(self.web, "cap_igual")
        self.assertEqual(c, 0, o)
        j = informe(TMP / "cap_igual", "capturas")
        self.assertEqual(j["ids"], {"WEB-25": "OK"})
        self.assertTrue(all(x["porcentaje"] == 0 for x in j["comparaciones"]))

    def test_3_cambio_de_color_falla_con_diff(self):
        web = copia(self.web, "web_color")
        h = web / "index.html"
        h.write_text(h.read_text(encoding="utf-8").replace("background:#fff;line-height", "background:#ffd6d6;line-height"),
                     encoding="utf-8")
        c, o = self.comparar(web, "cap_color")
        self.assertEqual(c, 1, o)
        j = informe(TMP / "cap_color", "capturas")
        self.assertEqual(j["ids"]["WEB-25"], "FALLA")
        self.assertTrue(list((TMP / "cap_color" / "actual").glob("diff__*.png")))

    def test_4_cambio_de_alto_falla(self):
        web = copia(self.web, "web_alto")
        h = web / "index.html"
        h.write_text(h.read_text(encoding="utf-8").replace("<footer>", "<div style='height:600px'></div><footer>"),
                     encoding="utf-8")
        c, o = self.comparar(web, "cap_alto", "--anchos", "390")
        self.assertEqual(c, 1, o)
        j = informe(TMP / "cap_alto", "capturas")
        f = j["fallos"][0]
        self.assertIn("alto base", f["que"])
        self.assertGreater(f["alto_actual"], f["alto_base"])

    def test_5_falta_base_incompleto(self):
        c, o = self.comparar(self.web, "cap_sinbase", "--rutas", "/otra.html")
        self.assertEqual(c, 2, o)
        j = informe(TMP / "cap_sinbase", "capturas")
        self.assertEqual(j["ids"]["WEB-25"], "INCOMPLETO")


class TestRecorrido(unittest.TestCase):
    def test_externo_se_rebaja(self):
        origen = "http://127.0.0.1:8000"
        ext = {"categoria": "recurso_falla", "elemento": {"selector": "http://externo.invalid/x.css"}, "ocurrio": "Petición fallida"}
        self.assertTrue(recorrido.es_fallo_externo(ext, origen))
        propio = {"categoria": "recurso_falla", "elemento": {"selector": origen + "/x.css"}, "ocurrio": "Petición fallida"}
        self.assertFalse(recorrido.es_fallo_externo(propio, origen))
        roto = {"categoria": "enlace_roto", "elemento": {"selector": "a", "href": origen + "/no.html"},
                "ocurrio": f"HTTP 404 → {origen}/no.html"}
        self.assertFalse(recorrido.es_fallo_externo(roto, origen))
        otra = {"categoria": "boton_muerto", "elemento": {"selector": "http://externo.invalid/"}, "ocurrio": ""}
        self.assertFalse(recorrido.es_fallo_externo(otra, origen))

    def test_url_remota_se_niega(self):
        c, o = correr("recorrido.py", "--url", "http://ejemplo-remoto.example.com", "--salida", TMP / "rec_remoto")
        self.assertEqual(c, 3, o)
        self.assertIn("CONFIG", o)
        self.assertFalse((TMP / "rec_remoto" / "recorrido.json").exists())

    def test_proyecto_sin_qa_json(self):
        c, _ = correr("recorrido.py", "--proyecto", TMP, "--salida", TMP / "rec_nada")
        self.assertEqual(c, 3)

    def test_proyecto_sirve_web_carpeta(self):
        # 15/12 (prueba en real): con la web en web/ se servia la raiz y se rastreaban los informes de QA del proyecto
        proy = TMP / "proy_carpeta"
        copia(LIMPIA, "proy_carpeta/web")
        (proy / "qa.json").write_text(json.dumps({"web": {"carpeta": "web", "rutas": ["/"]}}), encoding="utf-8")
        _, rutas, _, _, carpeta = recorrido.leer_proyecto(proy)
        self.assertEqual(carpeta, proy / "web")
        self.assertEqual(rutas, ["/"])
        (proy / "qa.json").write_text(json.dumps({"web": {"rutas": ["/"]}}), encoding="utf-8")
        self.assertEqual(recorrido.leer_proyecto(proy)[4], proy)
        (proy / "qa.json").write_text(json.dumps({"web": {"carpeta": "no_hay"}}), encoding="utf-8")
        c, o = correr("recorrido.py", "--proyecto", proy, "--salida", TMP / "rec_nocarpeta")
        self.assertEqual(c, 3, o)

    def test_sucia_falla_por_enlace_roto_y_externo_aviso(self):
        c, o = correr("recorrido.py", "--carpeta", SUCIA, "--anchos", "390", "--salida", TMP / "rec_sucia")
        self.assertEqual(c, 1, o)
        j = informe(TMP / "rec_sucia", "recorrido")
        self.assertEqual(j["ids"]["WEB-09"], "FALLA")
        self.assertTrue(any("no-existe" in f["que"] for f in j["fallos"] if f["id"] == "WEB-09"))
        self.assertTrue(any("externo.invalid" in a["que"] for a in j["avisos"]))
        self.assertFalse(any("externo.invalid" in f["que"] for f in j["fallos"]))

    def test_rol_sin_estado_incompleto(self):
        web = copia(LIMPIA, "web_rol")
        (web / "qa.json").write_text(json.dumps({"web": {"rutas": ["index.html"],
                                                          "roles": {"admin": {"estado": "no_existe.json"}}}}), encoding="utf-8")
        c, o = correr("recorrido.py", "--proyecto", web, "--anchos", "390", "--sin-formularios", "--salida", TMP / "rec_rol")
        self.assertEqual(c, 2, o)
        j = informe(TMP / "rec_rol", "recorrido")
        self.assertTrue(any("admin" in x for x in j["no_cubierto"]))
        self.assertEqual(j["roles"]["admin"]["resultado"], "INCOMPLETO")


class TestSeoPropio(unittest.TestCase):
    def test_json_ld_roto_falla_y_faltas_son_aviso(self):
        web = TMP / "web_seo"
        web.mkdir()
        (web / "index.html").write_text("<!DOCTYPE html><html lang='es'><head><title>x</title>"
                                        "<script type='application/ld+json'>{roto: </script></head><body></body></html>",
                                        encoding="utf-8")
        inf = comun.Informe("t", TMP / "seo_inf")
        with comun.ServidorEstatico(web) as base:
            rendimiento.seo_propio(inf, base, "/", base + "/", set())
        self.assertTrue(any("JSON-LD" in f["que"] for f in inf.fallos))
        avisos = " ".join(a["que"] for a in inf.avisos)
        for esperado in ("robots.txt", "sitemap.xml", "canonical", "og:title", "og:image"):
            self.assertIn(esperado, avisos)

    def test_limpia_sin_avisos_de_seo_propio(self):
        inf = comun.Informe("t", TMP / "seo_inf2")
        with comun.ServidorEstatico(LIMPIA) as base:
            rendimiento.seo_propio(inf, base, "/", base + "/", set())
        self.assertEqual([f["que"] for f in inf.fallos], [])
        self.assertEqual([a["que"] for a in inf.avisos], [])

    def test_umbrales_lighthouse(self):
        inf = comun.Informe("t", TMP / "seo_inf3")
        aud = {"image-alt": {"score": 0, "scoreDisplayMode": "binary", "title": "sin alt"},
               "offscreen-images": {"score": 0.5, "scoreDisplayMode": "metricSavings", "title": "diferir"}}
        d = {"audits": aud, "environment": {"benchmarkIndex": 3000}, "runWarnings": []}
        rendimiento.evaluar_ruta(inf, "/", {"rendimiento": 70, "lcp_ms": 3000, "cls": 0.15}, [d])
        self.assertEqual(sorted(f["id"] for f in inf.fallos), ["WEB-20"])           # image-alt = FALLA
        self.assertEqual(sum(1 for a in inf.avisos if a["id"] == "WEB-21"), 3)      # perf/LCP/CLS = aviso
        inf2 = comun.Informe("t", TMP / "seo_inf4")
        rendimiento.evaluar_ruta(inf2, "/", {"rendimiento": 40, "lcp_ms": 5000, "cls": 0.3}, [d | {"audits": {}}])
        self.assertEqual(len([f for f in inf2.fallos if f["id"] == "WEB-21"]), 3)    # graves
        inf3 = comun.Informe("t", TMP / "seo_inf5")
        lento = {"audits": {}, "environment": {"benchmarkIndex": 900}, "runWarnings": []}
        rendimiento.evaluar_ruta(inf3, "/", {"rendimiento": 40, "lcp_ms": 5000, "cls": 0.3}, [lento])
        self.assertEqual(inf3.fallos, [])                                             # maquina lenta: todo queda en aviso
        self.assertTrue(any("poco fiable" in a["que"] for a in inf3.avisos))


@unittest.skipIf(os.environ.get("QA_N3_RAPIDO") == "1", "QA_N3_RAPIDO=1")
class TestLighthouseLento(unittest.TestCase):
    def test_limpia_no_falla(self):
        c, o = correr("rendimiento.py", "--carpeta", LIMPIA, "--salida", TMP / "rend_limpia", tope=600)
        self.assertIn(c, (0, 2), o)       # 2 solo si falta lighthouse/chromium; nunca 1 sobre la pagina limpia
        if c == 0:
            j = informe(TMP / "rend_limpia", "rendimiento")
            self.assertTrue((TMP / "rend_limpia" / "lighthouse_inicio.json").is_file())
            self.assertIsNotNone(j["lighthouse"]["/"]["medio"]["rendimiento"])
            self.assertEqual(j["fallos"], [])


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
