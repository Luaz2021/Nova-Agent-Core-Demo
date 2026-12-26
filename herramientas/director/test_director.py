"""Tests del NOVA DIRECTOR: sin cupo (simulador pruebas/agy_falso.py), sin voz y sin escaneres.

Uso: <PYTHON> -m unittest test_director   (desde esta carpeta; ~30 s)
"""
import importlib.util
import json
from unittest import mock
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
_reg = tempfile.mkdtemp(prefix="dir_reg_")
spec = importlib.util.spec_from_file_location("nova_director_t", AQUI / "nova_director.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
D.ERRORES = Path(_reg) / "errores.jsonl"  # nunca ensuciar el registro real
_ruta_foto = D.ruta_foto
D.ruta_foto = lambda proy, cual: Path(_reg) / proy.name / cual  # ni la carpeta temporal de Nova


WIN = os.name == "nt"
KITS = D.NOVA / "herramientas"


def falta(archivo: str) -> str:
    """Criterio "si falta el archivo, falla" en la terminal del sistema."""
    return f"if (-not (Test-Path {archivo})) {{ exit 1 }}" if WIN else f"test -f {archivo}"


class Base(unittest.TestCase):
    def setUp(self):
        self.p = Path(tempfile.mkdtemp(prefix="dir_t_")).resolve()
        (self.p / ".director").mkdir()
        for k in ("DIRECTOR_MODO", "DIRECTOR_AGY", "DIRECTOR_SIN_ESCANERES"):
            os.environ.pop(k, None)

    def tearDown(self):
        shutil.rmtree(self.p, ignore_errors=True)

    def estado(self, **k):
        D.guardar_estado(self.p, {"llamadas": [], "fases": {}, "etapa": "nueva", **k})


class Criterios(Base):
    @unittest.skipUnless(WIN, "Test-Path es de PowerShell")
    def test_test_path_suelto_falla_si_no_existe(self):
        self.assertFalse(D.comprobar(self.p, [r"Test-Path .director\vale_diseno.txt"])[0])
        (self.p / ".director" / "vale_diseno.txt").write_text("vale")
        self.assertTrue(D.comprobar(self.p, [r"Test-Path .director\vale_diseno.txt"])[0])

    def test_criterios_compuestos_no_se_tocan(self):
        ok, inf = D.comprobar(self.p, [falta("no.txt"), "exit 0"])
        self.assertFalse(ok)
        self.assertEqual(inf.count("-> FALLA"), 1)


    def test_playwright_con_la_version_que_tiene_navegador(self):
        c = D.con_navegador("uv run --with-requirements requirements.txt --with pytest-playwright python -m pytest e2e -q")
        self.assertRegex(c, r"--with playwright==[\d.]+ --with pytest-playwright python")
        self.assertEqual(D.con_navegador(c), c)
        self.assertEqual(D.con_navegador("npm test"), "npm test")

    def test_retomar_una_fase_que_ya_pasa_no_gasta(self):
        self.estado(fases={"F1": {"estado": "en curso", "intento": 1}})
        llamar, D.llamar = D.llamar, lambda *a, **k: self.fail("no debia llamar al modelo")
        self.addCleanup(setattr, D, "llamar", llamar)
        self.assertEqual(D.hacer_fase(self.p, {"id": "F1", "titulo": "x", "criterios": ["exit 0"]}, "c"), (True, "c"))

    def test_retomar_cuenta_lo_que_fallaba(self):
        self.estado(fases={"F1": {"estado": "en curso", "intento": 1}})
        f = {"id": "F1", "titulo": "x", "objetivo": "y", "archivos": ["a.txt"], "criterios": ["echo pega; " + falta("a.txt")]}
        llamar = D.llamar

        def falso(proy, rol, clave, paquete, conv=None):
            self.assertIn("LO QUE FALLO", Path(paquete).read_text(encoding="utf-8"))
            (self.p / "a.txt").write_text("ya")
            return {"ok": True, "respuesta": "", "conversacion": "c"}
        D.llamar = falso
        self.addCleanup(setattr, D, "llamar", llamar)
        self.assertTrue(D.hacer_fase(self.p, f)[0])


class Catalogo(unittest.TestCase):
    def test_en_mac_y_linux_no_queda_powershell(self):
        with mock.patch.object(D, "WIN", False):
            t = D.catalogo_texto()
        for x in ("Test-Path", "$env:", "-match", "<PYTHON>"):
            self.assertNotIn(x, t)
        self.assertIn("test -f .director/vale_diseno.txt", t)
        self.assertIn("| grep -q 'VEREDICTO: OK'`", t)

    def test_aqui_lleva_las_rutas_del_equipo(self):
        t = D.catalogo_texto()
        self.assertIn(str(D.NOVA / "herramientas"), t)
        self.assertNotIn("<PYTHON>", t)


class Progreso(Base):
    F = {"F1": {"estado": "hecha", "titulo": "Datos"}, "F2": {"estado": "en curso", "titulo": "Pantallas",
                                                             "desde": "10:00", "intento": 2}}

    def test_planos(self):
        t = D.progreso(self.p, {"etapa": "nueva", "fases": {}, "llamadas": []})
        self.assertIn("0 %", t)
        self.assertIn("pensando los planos", t)

    def test_en_obra_dice_fase_porcentaje_y_falta(self):
        t = D.progreso(self.p, {"etapa": "planos", "fases": self.F, "llamadas": []})
        self.assertIn("42 %", t)
        self.assertIn("construyendo F2 Pantallas (desde 10:00, intento 2)", t)
        self.assertIn("Falta: revision, auditoria final", t)

    def test_pausa_parado_y_muerto(self):
        t = D.progreso(self.p, {"etapa": "pausa", "pausa": "preguntas", "fases": {}, "llamadas": []})
        self.assertIn("te toca a ti: preguntas", t)
        self.assertIn("PARADO: sin cupo", D.progreso(self.p, {"etapa": "planos", "parado": "sin cupo", "fases": self.F}))
        self.assertIn("no esta en marcha", D.progreso(self.p, {"etapa": "planos", "fases": self.F}, vivo=False))

    def test_final_es_100_y_no_falta_nada(self):
        t = D.progreso(self.p, {"etapa": "auditada", "auditoria": "LISTO", "fases": self.F})
        self.assertIn("100 %", t)
        self.assertNotIn("Falta", t)

    def test_se_escribe_solo_y_vale_con_estados_antiguos(self):
        self.estado(etapa="planos", fases={"F1": {"estado": "pendiente"}})
        self.assertIn("10 %", (self.p / ".director" / "PROGRESO.md").read_text(encoding="utf-8"))

    def test_fases_en_paralelo_no_se_pisan(self):
        from concurrent.futures import ThreadPoolExecutor
        self.estado()
        with ThreadPoolExecutor(8) as ex:
            list(ex.map(lambda i: D.anotar_fase(self.p, f"F{i}", estado="hecha"), range(24)))
        self.assertEqual(len(D.leer_estado(self.p)["fases"]), 24)


class Lecturas(Base):
    @unittest.skipUnless((KITS / "diseno" / "GUIA_PANELES.md").exists(), "sin herramientas/diseno")
    def test_app_usa_guia_de_paneles_y_no_el_estudio_de_marketing(self):
        self.estado(arranque="x {puerto}")
        t = D.lecturas_del_arnes(self.p, {"titulo": "Pantallas", "objetivo": "vistas", "archivos": ["static/index.html"]})
        self.assertIn("GUIA_PANELES.md", t)
        self.assertIn("panel_base.html", t)
        self.assertNotIn("carril_web.md", t)

    @unittest.skipUnless((KITS / "carriles" / "carril_web.md").exists(), "sin herramientas/carriles")
    def test_web_de_negocio_conserva_su_carril(self):
        self.estado()
        t = D.lecturas_del_arnes(self.p, {"titulo": "Portada", "objetivo": "landing", "archivos": ["index.html"]})
        self.assertIn("carril_web.md", t)

    @unittest.skipUnless((KITS / "carriles" / "carril_backend.md").exists(), "sin herramientas/carriles")
    def test_backend_y_sin_kit(self):
        self.estado()
        t = D.lecturas_del_arnes(self.p, {"titulo": "Datos", "objetivo": "tablas", "archivos": ["app/db.py"]})
        self.assertIn("carril_backend.md", t)
        self.assertNotIn("GUIA_PANELES", t)
        self.assertEqual(D.lecturas_del_arnes(self.p, {"titulo": "x", "objetivo": "y", "archivos": ["LEEME.txt"]}), "")

    def test_todo_lo_que_manda_leer_existe(self):
        import re
        self.estado(arranque="x {puerto}")
        t = D.lecturas_del_arnes(self.p, {"titulo": "app", "objetivo": "todo", "skills": ["index-backend-db"],
                                          "archivos": ["a.py", "a.html", "a.sql", "A.java", "a.kt"]})
        for ruta in re.findall(r"`((?:[A-Z]:\\|/)[^`]+)`", t):
            self.assertTrue(Path(ruta).exists(), ruta)


class Inspeccion(Base):
    def fases(self):
        (self.p / "a.py").write_text("A = 1\n")
        return [{"id": "F1", "archivos": ["a.py"], "critica": True}]

    def hallazgos(self, *gravedades):
        (self.p / ".director" / "hallazgos.json").write_text(json.dumps(
            {"hallazgos": [{"id": "H", "gravedad": g} for g in gravedades], "zonas_criticas": ["a.py"]}))

    def test_pequeno_sin_graves_no_paga_la_revision_cara(self):
        self.estado(tamano="pequeno")
        self.hallazgos("media")
        self.assertEqual(D.zonas_criticas(self.p, self.fases()), [])
        self.hallazgos("alta")
        self.assertEqual(D.zonas_criticas(self.p, self.fases()), ["a.py"])

    def menores(self, contenido, criterio):
        self.estado()
        (self.p / "a.py").write_text("A = 1\n")
        (self.p / ".director" / "INSPECCION.md").write_text("# x\n")
        (self.p / ".director" / "hallazgos.json").write_text(json.dumps({"hallazgos": [
            {"id": "H1", "gravedad": "baja", "problema": "null"},
            {"id": "H2", "gravedad": "media", "problema": "x", "contradice_enunciado": True}]}))

        def falso(*a, **k):
            (self.p / "a.py").write_text(contenido)
            (self.p / "nuevo.py").write_text("n = 1\n")
            return {"ok": True, "respuesta": "", "conversacion": "c"}
        llamar, D.llamar = D.llamar, falso
        self.addCleanup(setattr, D, "llamar", llamar)
        D.arreglar_menores(self.p, [criterio])
        return json.loads((self.p / ".director" / "hallazgos.json").read_text(encoding="utf-8"))

    def test_menores_se_arreglan_y_los_del_enunciado_no(self):
        h = self.menores("A = 2\n", "exit 0")
        self.assertEqual([x["id"] for x in h["hallazgos"]], ["H2"])
        self.assertEqual([x["id"] for x in h["arreglados"]], ["H1"])

    def test_si_el_arreglo_rompe_se_vuelve_atras_sin_borrar(self):
        h = self.menores("roto\n", "exit 1")
        self.assertEqual(len(h["hallazgos"]), 2)
        self.assertEqual((self.p / "a.py").read_text(), "A = 1\n")
        self.assertFalse((self.p / "nuevo.py").exists())
        self.assertTrue((self.p / ".director" / "arreglo_descartado" / "nuevo.py").exists())

    def test_mediano_critico_si(self):
        self.estado(tamano="mediano")
        self.hallazgos()
        self.assertEqual(D.zonas_criticas(self.p, self.fases()), ["a.py"])


class Git(Base):
    def test_las_copias_van_fuera_del_proyecto_salvo_las_antiguas(self):
        self.assertFalse(_ruta_foto(self.p, "foto_inicial").is_relative_to(self.p))
        (self.p / ".director" / "foto_inicial").mkdir()
        self.assertTrue(_ruta_foto(self.p, "foto_inicial").is_relative_to(self.p))

    def test_nuevo_recibe_git_y_existente_no(self):
        D.git_excluir(self.p)
        self.assertIn(".director/", (self.p / ".git" / "info" / "exclude").read_text())
        otro = Path(tempfile.mkdtemp(prefix="dir_t2_")).resolve()
        self.addCleanup(shutil.rmtree, otro, True)
        (otro / "viejo.py").write_text("x = 1\n")
        D.git_excluir(otro)
        self.assertFalse((otro / ".git").exists())

    def test_git_init_no_cae_en_el_repo_de_otro(self):
        ajeno = Path(tempfile.mkdtemp(prefix="dir_t3_")).resolve()
        self.addCleanup(shutil.rmtree, ajeno, True)
        with mock.patch.dict("os.environ", {"GIT_DIR": str(ajeno / "x.git"), "GIT_WORK_TREE": str(ajeno)}):
            D.git_excluir(self.p)
        self.assertTrue((self.p / ".git" / "info" / "exclude").exists())
        self.assertFalse((ajeno / "x.git").exists())


class Arranque(Base):
    def test_app_que_se_cae_no_hace_esperar_y_la_buena_usa_datos_de_prueba(self):
        import time
        import urllib.request
        self.estado(arranque="exit 1 # {puerto}")
        t = time.time()
        self.assertIsNone(D.arrancar_app(self.p)[0])
        self.assertLess(time.time() - t, 20)
        (self.p / "s.py").write_text(
            "import os, sys, http.server as h\n"
            "class M(h.BaseHTTPRequestHandler):\n"
            "    def do_GET(self):\n"
            "        self.send_response(200); self.end_headers(); self.wfile.write(os.environ['APP_DATOS'].encode())\n"
            "h.HTTPServer(('127.0.0.1', int(sys.argv[1])), M).serve_forever()\n")
        self.estado(arranque=f"{'& ' if WIN else ''}'{sys.executable}' s.py {{puerto}}")
        srv, url = D.arrancar_app(self.p)
        self.assertIsNotNone(srv)
        try:
            self.assertIn("datos_prueba", urllib.request.urlopen(url, timeout=5).read().decode())
        finally:
            D._matar_arbol(srv.pid)


class Radiografia(Base):
    def test_un_proyecto_que_existe_nunca_se_presenta_como_nuevo(self):
        self.estado()
        idea = self.p / "TAREA.md"
        idea.write_text("cambia x")
        llamar, D.llamar = D.llamar, lambda *a, **k: {"ok": False, "respuesta": "", "conversacion": None}
        self.addCleanup(setattr, D, "llamar", llamar)
        for existe in (False, True):
            if existe:
                (self.p / "app.py").write_text("x = 1\n")
            with self.assertRaises(SystemExit):
                D.planos(self.p, idea, None)
            t = (self.p / ".director" / "paquete_planos.md").read_text(encoding="utf-8")
            self.assertEqual("YA EXISTENTE" in t, existe)
            self.assertEqual("no hay codigo previo" in t, not existe)

    def test_reintenta_si_el_indice_aborta(self):
        veces, final = [], self.p / "RADIOGRAFIA.md"
        final.write_text("x")

        def falso(*a, **k):
            veces.append(1)
            return subprocess.CompletedProcess(a, 0, "aborted_previous" if len(veces) < 2 else f"Listo en 3 s: {final}", "")
        run, dormir = D.subprocess.run, D.time.sleep
        D.subprocess.run, D.time.sleep = falso, lambda s: None
        try:
            ruta, motivo = D.radiografiar(self.p)
        finally:
            D.subprocess.run, D.time.sleep = run, dormir
        self.assertEqual((ruta, motivo, len(veces)), (final, "", 2))


class Auditoria(Base):
    CONS = json.dumps({"hallazgos": []})

    def test_un_solo_mensaje_con_todo(self):
        falta, mirar, sin, bien = D.juntar(self.p, {
            "criterios": (False, "$ pytest\n-> FALLA\nerror\n$ otro\n-> OK\n"),
            "seguridad": (4, "REGLA CERO"),
            "construccion": (1, "ruido\n" + json.dumps({"hallazgos": [
                {"grado": "BLOQUEA", "mensaje": "clave fija", "archivo": "a.py", "linea": 3},
                {"grado": "AVISA", "mensaje": "sin tope", "archivo": "b.py", "linea": 1},
                {"grado": "BLOQUEA", "mensaje": "copia", "archivo": ".director/x.py", "linea": 1}]})),
            "radiografia": (None, "no instalada"), "produccion": (0, "")})
        self.assertEqual(len(falta), 2)
        self.assertIn("clave fija", falta[1])
        self.assertEqual(len(mirar), 1)
        self.assertTrue(any("no tiene git" in x for x in sin))
        self.assertTrue(any("radiografia" in x for x in sin))

    def test_app_pequena_no_llena_de_avisos_de_internet_pero_no_los_calla(self):
        av = [{"grado": "AVISA", "regla": g, "mensaje": g, "archivo": ".", "linea": 0}
              for g in ("SIN_RATE_LIMIT", "DOCS_EXPUESTOS", "SIN_BACKUP", "DEPENDENCIAS")]
        av.append({"grado": "BLOQUEA", "regla": "SIN_RATE_LIMIT", "mensaje": "grave", "archivo": ".", "linea": 0})
        res = {"construccion": (0, json.dumps({"hallazgos": av}))}
        self.estado(tamano="pequeno")
        falta, mirar, _, bien = D.juntar(self.p, dict(res))
        self.assertEqual((len(falta), len(mirar)), (1, 1))
        self.assertIn("SIN_BACKUP", mirar[0])
        self.assertTrue(any("2 ajustes" in x for x in bien))
        self.estado(tamano="mediano")
        self.assertEqual(len(D.juntar(self.p, dict(res))[1]), 3)

    def test_lee_el_veredicto_de_la_revision_visual(self):
        ok = "## Revision visual (capturas)\n\n# Revision visual: OK\n\n[AVISO] algo\n"
        _, mirar, _, bien = D.juntar(self.p, {"visual": ok})
        self.assertEqual((mirar, len(bien)), ([], 1))
        mal = "# Revision visual: REVISAR (1 capturas con problemas)\n## a.html\n- scroll horizontal\n[FALLA] Emojis\n"
        _, mirar, _, bien = D.juntar(self.p, {"visual": mal})
        self.assertEqual((len(mirar), bien), (3, []))

    def test_revisor_roto_no_cuenta_como_limpio(self):
        _, _, sin, bien = D.juntar(self.p, {"construccion": RuntimeError("roto"), "criterios": None})
        self.assertEqual(len(sin), 2)
        self.assertEqual(bien, [])

    def test_agrupa_repetidos_y_quita_solo_lo_descartado_con_motivo(self):
        s = self.p / "salida"
        s.mkdir()
        c = [{"id": f"C{i}", "sev": "ALTA", "que": "SQL armado con texto", "donde": f"app/db.py:{i}"} for i in range(1, 5)]
        (s / "candidatos.json").write_text(json.dumps(c))
        (s / "estado.json").write_text(json.dumps({"escaneres": {"semgrep": "HALLAZGOS"}}))
        res = {"seguridad": (1, f"a · paquete: {s / 'PAQUETE.md'}")}
        self.estado(escaneo=str(s / "candidatos.json"))
        self.assertEqual(len(D.juntar(self.p, dict(res))[1]), 1)
        h = self.p / ".director" / "hallazgos.json"
        h.write_text(json.dumps({"hallazgos": [], "descartados": {"C1": "solo constantes", "C2": "", "C3": "solo constantes"}}))
        _, mirar, _, bien = D.juntar(self.p, dict(res))
        self.assertIn("y 1 sitios mas", mirar[0])  # quedan 2: el descarte sin motivo no cuenta
        self.assertIn("2 de 4", bien[0])

    def test_escaner_en_error_se_dice(self):
        s = self.p / "salida"
        s.mkdir()
        (s / "candidatos.json").write_text("[]")
        (s / "estado.json").write_text(json.dumps({"escaneres": {"semgrep": "ERROR: x", "osv": "OK"}}))
        _, _, sin, _ = D.juntar(self.p, {"seguridad": (3, f"a · paquete: {s / 'PAQUETE.md'}")})
        self.assertEqual(sin, ["semgrep: ERROR: x"])


class Carril(unittest.TestCase):
    """Una peticion normal del usuario tiene que llegar al director (22/12: "quiero una app para llevar..." no llegaba)."""

    def test_entra_lo_que_debe(self):
        sys.path.insert(0, str(Path.home() / ".gemini" / "nova_core"))
        import nova_carriles as n
        for t in ("Quiero una app sencilla para llevar las reservas de una biblioteca de barrio",
                  "Hazme un programa para gestionar el inventario de un almacén pequeño",
                  "Proyecto nuevo pequeño: app para llevar los turnos y las ausencias"):
            self.assertIn("proyecto", n.detectar(t), t)
        for t in ("¿Qué app me recomiendas para llevar mis gastos?", "Hazme una web para una cafetería",
                  "Hazme una práctica en Java: programa para gestionar alumnos",
                  "Quiero que mires el programa de ayer, falla al abrir"):
            self.assertNotIn("proyecto", n.detectar(t), t)


class Punta(Base):
    """El flujo entero con el simulador de agy."""

    def correr(self, accion, *extra, **env):
        e = {**os.environ, "DIRECTOR_AGY": str(AQUI / "pruebas" / "agy_falso.py"), "DIRECTOR_SIN_ESCANERES": "1",
             "DIRECTOR_REGISTROS": _reg, "PYTHONIOENCODING": "utf-8", **env}
        r = subprocess.run([sys.executable, str(AQUI / "nova_director.py"), accion, str(self.p), *extra], env=e,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return r.returncode, r.stdout + r.stderr

    def test_preguntas_pausa_de_diseno_y_final(self):
        idea = str(AQUI / "pruebas" / "idea.md")
        _, s = self.correr("todo", "--idea", idea, SIM_V4="1")
        pausa = (self.p / ".director" / "PAUSA.md").read_text(encoding="utf-8")
        self.assertIn("MySQL o SQL Server?", pausa)
        self.assertIn("lo he decidido yo", pausa)  # preguntas y supuestos en el mismo mensaje
        (self.p / ".director" / "respuestas.md").write_text("1. MySQL")
        _, s = self.correr("continuar", SIM_V4="1")
        self.assertIn("EN PAUSA", s)
        self.assertIn("te toca a ti: F2", self.correr("estado")[1])
        (self.p / "estudio.txt").write_text("vale")
        rc, s = self.correr("continuar", SIM_V4="1")
        self.assertEqual(rc, 0, s[-1500:])
        self.assertIn("100 %", self.correr("resumen")[1])
        self.assertTrue((self.p / ".director" / "AUDITORIA.md").exists())

    def test_modo_solo_edita_avisa_en_cada_encargo(self):
        rc, s = self.correr("todo", "--idea", str(AQUI / "pruebas" / "idea.md"), DIRECTOR_MODO="accept-edits")
        self.assertEqual(rc, 0, s[-1500:])
        ficha = (self.p / ".director" / "fases" / "F1.md").read_text(encoding="utf-8")
        self.assertNotIn("pruebalo tu antes", ficha)


if __name__ == "__main__":
    unittest.main()
