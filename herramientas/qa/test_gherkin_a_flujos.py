# -*- coding: utf-8 -*-
"""Tests de gherkin_a_flujos.py. Ejecutar: python test_gherkin_a_flujos.py (imprime N/N OK; sale != 0 si falla algo)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gherkin_a_flujos as g  # noqa: E402

EJEMPLO = """# Aceptación de ejemplo
Característica: Reservas

  @web @parte:panel
  Escenario: Admin entra y ve reservas
    Dado que soy "admin"
    Y que estoy en "/login"
    Cuando relleno "Correo" con la variable QA_ADMIN_USUARIO
    Y relleno "Clave" con la variable "QA_ADMIN_CLAVE"
    Y pulso "Entrar"
    Entonces estoy en "/panel"
    Y veo "Reservas"

  @flet
  Escenario: Cliente crea reserva
    Dado un usuario "cliente"
    Y que estoy en la vista "login"
    Cuando relleno "Nombre" con "Ana"
    Y hago clic en "Guardar"
    Entonces aparece "Guardada"

  @web
  Escenario: Clave literal
    Dado que soy "admin"
    Y que estoy en "/login"
    Cuando relleno "Contraseña" con "1234"
    Y pulso "Entrar"
    Entonces veo "Hola"
"""


def montar(qa_texto, aceptacion=EJEMPLO, bom=False, crlf=False):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "docs"))
    with open(os.path.join(d, "docs", "01-aceptacion.md"), "wb") as fh:
        fh.write(aceptacion.encode("utf-8"))
    t = qa_texto.replace("\n", "\r\n") if crlf else qa_texto
    with open(os.path.join(d, "qa.json"), "wb") as fh:
        fh.write((b"\xef\xbb\xbf" if bom else b"") + t.encode("utf-8"))
    return d


def correr(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cod = g.main(args)
    return cod, buf.getvalue()


QA_BASE = json.dumps({"web": {"url": "http://x"}, "partes": [{"nombre": "panel", "tipo": "pantalla"}]}, indent=2)


class Tests(unittest.TestCase):
    def test_parsear_ejemplo(self):
        flujos, saltados = g.parsear(EJEMPLO, None)
        self.assertEqual(len(flujos), 2)
        self.assertEqual(flujos[0], {
            "nombre": "admin_entra_y_ve_reservas", "rol": "admin", "tipo": "web", "url": "/login",
            "pasos": [{"rellenar": "Correo", "valor_env": "QA_ADMIN_USUARIO"},
                      {"rellenar": "Clave", "valor_env": "QA_ADMIN_CLAVE"},
                      {"clic": "Entrar"}, {"espera_url": "/panel"}, {"espera_texto": "Reservas"}]})
        self.assertEqual(list(flujos[0].keys()), ["nombre", "rol", "tipo", "url", "pasos"])
        self.assertEqual(flujos[0].parte, "panel")
        self.assertEqual(flujos[1], {
            "nombre": "cliente_crea_reserva", "rol": "cliente", "tipo": "flet", "vista": "login",
            "pasos": [{"rellenar": "Nombre", "valor": "Ana"}, {"clic": "Guardar"}, {"espera_texto": "Guardada"}]})
        self.assertEqual(len(saltados), 1)
        self.assertIn("secreto", saltados[0][2])
        self.assertIn("variable de entorno", saltados[0][2])
        self.assertEqual(saltados[0][0], "Clave literal")
        self.assertNotIn("1234", json.dumps(flujos))

    def test_fusion_no_pisa(self):
        flujos, _ = g.parsear(EJEMPLO, None)
        existente = {"nombre": "cliente_crea_reserva", "rol": "x", "tipo": "flet", "vista": "otra", "pasos": []}
        qa = {"web": {}, "flujos": [existente], "partes": [{"nombre": "panel"}]}
        nuevo, anad, exist, avisos = g.fusionar(qa, flujos)
        self.assertEqual(anad, ["admin_entra_y_ve_reservas"])
        self.assertEqual(exist, ["cliente_crea_reserva"])
        self.assertEqual(nuevo["flujos"][0], existente)
        self.assertEqual(len(nuevo["flujos"]), 2)
        self.assertEqual(qa["flujos"], [existente])       # el original no se muta
        self.assertNotIn("parte", nuevo["flujos"][1])

    def test_parte_enlaza_y_aviso(self):
        flujos, _ = g.parsear(EJEMPLO, None)
        nuevo, _, _, avisos = g.fusionar({"partes": [{"nombre": "panel", "flujos": ["otro"]}]}, flujos)
        self.assertEqual(nuevo["partes"][0]["flujos"], ["otro", "admin_entra_y_ve_reservas"])
        self.assertEqual(avisos, [])
        nuevo, _, _, avisos = g.fusionar({"partes": [{"nombre": "api"}]}, flujos)
        self.assertEqual(len(avisos), 1)
        self.assertEqual(len(nuevo["partes"]), 1)
        self.assertNotIn("flujos", nuevo["partes"][0])

    def test_crlf_bom_conservados(self):
        d = montar(QA_BASE, bom=True, crlf=True)
        cod, salida = correr([d])
        self.assertEqual(cod, 1)
        self.assertTrue(salida.startswith("GHERKIN->FLUJOS: 2 añadidos, 0 ya existían, 1 saltados"), salida)
        crudo = open(os.path.join(d, "qa.json"), "rb").read()
        self.assertTrue(crudo.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(crudo.count(b"\n"), crudo.count(b"\r\n"))
        qa = json.loads(crudo.decode("utf-8-sig"))
        self.assertEqual([f["nombre"] for f in qa["flujos"]], ["admin_entra_y_ve_reservas", "cliente_crea_reserva"])
        self.assertEqual(qa["partes"][0]["flujos"], ["admin_entra_y_ve_reservas"])
        # segunda pasada: ya existen, el archivo no cambia
        cod2, salida2 = correr([d])
        self.assertIn("0 añadidos, 2 ya existían", salida2)
        self.assertEqual(open(os.path.join(d, "qa.json"), "rb").read(), crudo)

    def test_lf_sin_bom(self):
        d = montar(QA_BASE)
        correr([d])
        crudo = open(os.path.join(d, "qa.json"), "rb").read()
        self.assertFalse(crudo.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", crudo)

    def test_seco_no_escribe(self):
        d = montar(QA_BASE, bom=True, crlf=True)
        antes = open(os.path.join(d, "qa.json"), "rb").read()
        cod, salida = correr([d, "--seco"])
        self.assertEqual(open(os.path.join(d, "qa.json"), "rb").read(), antes)
        self.assertIn("admin_entra_y_ve_reservas", salida)
        self.assertIn('"valor_env": "QA_ADMIN_USUARIO"', salida)

    def test_sin_rol_saltado(self):
        txt = 'Escenario: Sin rol\n  Dado que estoy en "/login"\n  Cuando pulso "Entrar"\n'
        flujos, saltados = g.parsear(txt, "web")
        self.assertEqual(flujos, [])
        self.assertEqual(len(saltados), 1)
        self.assertIn("sin rol", saltados[0][2])
        self.assertEqual(saltados[0][1], 1)

    def test_sin_inicio_y_linea_incomprensible(self):
        txt = ('Escenario: Sin inicio\n  Dado que soy "a"\n  Cuando pulso "X"\n\n'
               'Escenario: Rara\n  Dado que soy "a"\n  Y que estoy en "/x"\n  Cuando bailo la rumba\n')
        flujos, saltados = g.parsear(txt, "web")
        self.assertEqual(flujos, [])
        self.assertIn("punto de partida", saltados[0][2])
        self.assertIn("línea 8", saltados[1][2])

    def test_ingles(self):
        txt = ('@web @rol:admin\nScenario: English flow\n  Given I am on "/login"\n'
               '  When I fill "Email" with the variable QA_MAIL\n  And I fill "Name" with "Bob"\n'
               '  And I click "Sign in"\n  But I go to "/home"\n  Then I see "Welcome"\n  And the url is "/home"\n')
        flujos, saltados = g.parsear(txt, None)
        self.assertEqual(saltados, [])
        self.assertEqual(flujos[0], {
            "nombre": "english_flow", "rol": "admin", "tipo": "web", "url": "/login",
            "pasos": [{"rellenar": "Email", "valor_env": "QA_MAIL"}, {"rellenar": "Name", "valor": "Bob"},
                      {"clic": "Sign in"}, {"ir": "/home"}, {"espera_texto": "Welcome"}, {"espera_url": "/home"}]})

    def test_flet_rechaza_ir_y_url_y_esquema(self):
        txt = ('@flet\nEscenario: Flet con ir\n  Dado que soy "a"\n  Y que estoy en "login"\n  Cuando voy a "/x"\n\n'
               'Esquema del escenario: Plantilla\n  Dado que soy "<r>"\n')
        flujos, saltados = g.parsear(txt, None)
        self.assertEqual(flujos, [])
        self.assertEqual(len(saltados), 2)
        self.assertIn("solo existe en web", saltados[0][2])
        self.assertIn("Esquema", saltados[1][2])

    def test_flet_en_sin_vista(self):
        txt = '@flet\nEscenario: X\n  Dado que entro como "a"\n  Y que estoy en "login"\n  Cuando pincho en "Ok"\n'
        flujos, _ = g.parsear(txt, None)
        self.assertEqual(flujos[0]["vista"], "login")

    def test_config_errores(self):
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "docs"))
        open(os.path.join(d, "docs", "01-aceptacion.md"), "w", encoding="utf-8").write(EJEMPLO)
        cod, _ = correr([d])                       # sin qa.json
        self.assertEqual(cod, 3)
        self.assertFalse(os.path.exists(os.path.join(d, "qa.json")))
        d2 = montar("{roto")
        self.assertEqual(correr([d2])[0], 3)
        d3 = montar("{}", aceptacion='Escenario: A\n  Dado que soy "a"\n  Y que estoy en "/x"\n  Cuando pulso "B"\n')
        self.assertEqual(correr([d3])[0], 3)       # tipo indeterminado
        self.assertEqual(correr([d3, "--tipo", "web"])[0], 0)

    def test_plantilla_markdown(self):
        """15/12: la plantilla real 01-aceptacion.md (comentario HTML con la gramatica y bloque ```) da 2 flujos."""
        raiz = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        plantilla = os.path.join(raiz, "almacen", "skills", "estructura-proyectos", "plantilla_profesional", "docs", "01-aceptacion.md")
        texto = ""
        if os.path.isfile(plantilla):
            with open(plantilla, encoding="utf-8") as f:
                texto = f.read()
        if "Escenario:" not in texto:
            self.skipTest("la skill estructura-proyectos instalada no trae la plantilla de aceptacion en Gherkin")
        flujos, saltados = g.parsear(texto)
        self.assertEqual(saltados, [])
        self.assertEqual([x["nombre"] for x in flujos], ["admin_entra_panel", "admin_entra_flet"])
        texto = '<!--\nEscenario: falso\n  Dado que soy "x"\n-->\n```\nEscenario: tampoco\n```\n@web\nEscenario: B\n' \
                '  Dado que soy "a"\n  Y que estoy en "/x"\n  Cuando pulso "C"\n'
        flujos, saltados = g.parsear(texto)
        self.assertEqual(([x["nombre"] for x in flujos], saltados), (["b"], []))

MOVIL = """@movil
Escenario: Admin entra en el móvil
  Dado que soy "admin"
  Cuando relleno "Correo (opcional)" con la variable QA_ADMIN_USUARIO
  Y relleno "Nombre" con "An\\a: #x"
  Y pulso "Entrar"
  Entonces veo "Hola.*"

@movil
Escenario: Con paso web
  Dado que soy "admin"
  Cuando voy a "/x"

@movil
Escenario: Clave literal movil
  Dado que soy "admin"
  Cuando relleno "Contraseña" con "1234"

@web
Escenario: Solo web
  Dado que soy "admin"
  Y que estoy en "/x"
  Cuando pulso "B"
"""


class TestsMaestro(unittest.TestCase):
    def montar(self, qa_texto='{"movil": {"paquete": "com.demo.app"}}'):
        d = montar(qa_texto, aceptacion=MOVIL)
        return d, os.path.join(d, "m")

    def test_yaml_esperado(self):
        d, m = self.montar()
        antes = open(os.path.join(d, "qa.json"), "rb").read()
        cod, salida = correr([d, "--maestro", m])
        self.assertEqual(cod, 1, salida)                       # hay saltados
        self.assertTrue(salida.startswith("GHERKIN->MAESTRO: 1 escritos, 0 ya existían (no se pisan), 2 saltados"), salida)
        y = open(os.path.join(m, "admin_entra_en_el_movil.yaml"), encoding="utf-8").read()
        self.assertIn("appId: com.demo.app\n---\n- launchApp:\n    clearState: true\n", y)
        self.assertIn('- tapOn: "Correo \\\\(opcional\\\\)"\n- inputText: ${QA_ADMIN_USUARIO}\n', y)
        self.assertIn('- tapOn: "Nombre"\n- inputText: "An\\\\a: #x"\n', y)
        self.assertIn('- tapOn: "Entrar"\n- assertVisible: "Hola\\\\.\\\\*"\n- takeScreenshot: admin_entra_en_el_movil\n', y)
        self.assertIn("flows:", open(os.path.join(m, "config.yaml"), encoding="utf-8").read())
        self.assertEqual(sorted(os.listdir(m)), ["admin_entra_en_el_movil.yaml", "config.yaml"])
        self.assertIn("solo-web", salida)
        self.assertIn("secreto", salida)
        self.assertIn("omitidos", salida)
        self.assertEqual(open(os.path.join(d, "qa.json"), "rb").read(), antes)   # el qa.json no cambia

    def test_variable_sin_valor(self):
        d, m = self.montar()
        old = os.environ.get("QA_ADMIN_USUARIO")
        os.environ["QA_ADMIN_USUARIO"] = "valor_que_no_debe_salir"
        try:
            cod, salida = correr([d, "--maestro", m])
        finally:
            os.environ.pop("QA_ADMIN_USUARIO", None) if old is None else os.environ.update(QA_ADMIN_USUARIO=old)
        for f in os.listdir(m):
            self.assertNotIn("valor_que_no_debe_salir", open(os.path.join(m, f), encoding="utf-8").read())
        self.assertNotIn("valor_que_no_debe_salir", salida)

    def test_sin_app_id_es_config(self):
        d, m = self.montar("{}")
        cod, salida = correr([d, "--maestro", m])
        self.assertEqual(cod, 3)
        self.assertFalse(os.path.exists(m))
        d2, m2 = self.montar("{}")
        os.remove(os.path.join(d2, "qa.json"))
        self.assertEqual(correr([d2, "--maestro", m2])[0], 3)
        cod, _ = correr([d2, "--maestro", m2, "--app-id", "com.x.y"])      # sin qa.json pero con --app-id
        self.assertEqual(cod, 1)
        self.assertIn("appId: com.x.y", open(os.path.join(m2, "admin_entra_en_el_movil.yaml"), encoding="utf-8").read())
        self.assertEqual(correr([d2, "--maestro", m2, "--app-id", "mal id"])[0], 3)

    def test_movil_sin_maestro_se_salta(self):
        d, _ = self.montar('{"web": {}}')
        antes = open(os.path.join(d, "qa.json"), "rb").read()
        cod, salida = correr([d])
        self.assertEqual(cod, 1)
        self.assertIn("solo se convierte con --maestro", salida)
        self.assertEqual(json.loads(open(os.path.join(d, "qa.json"), "rb").read())["flujos"][0]["nombre"], "solo_web")
        self.assertNotEqual(open(os.path.join(d, "qa.json"), "rb").read(), antes)

    def test_no_pisa_a_mano_y_regenera(self):
        d, m = self.montar()
        os.makedirs(m)
        a_mano = os.path.join(m, "admin_entra_en_el_movil.yaml")
        open(a_mano, "w", encoding="utf-8").write("appId: otro\n---\n- launchApp\n")
        _, salida = correr([d, "--maestro", m])
        self.assertIn("no se pisa", salida)
        self.assertTrue(open(a_mano, encoding="utf-8").read().startswith("appId: otro"))
        os.remove(a_mano)
        correr([d, "--maestro", m])
        correr([d, "--maestro", m])                                      # regenerar lo generado es idempotente
        self.assertTrue(open(a_mano, encoding="utf-8").read().startswith("# Generado por"))

    def test_escapes_yaml(self):
        txt = '@movil\nEscenario: E\n  Dado que soy "a"\n  Cuando relleno "Nota" con "x: #y \'z\' {a}"\n  Y pulso "A&B"\n'
        flujos, _ = g.parsear(txt)
        y, motivo = g.a_maestro(flujos[0], "com.x.y")
        self.assertIsNone(motivo)
        self.assertIn('- inputText: "x: #y \'z\' {a}"', y)
        flujos, _ = g.parsear(txt.replace("{a}", "${a}"))
        y, motivo = g.a_maestro(flujos[0], "com.x.y")
        self.assertIsNone(y)
        self.assertIn("${", motivo)


if __name__ == "__main__":
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in (Tests, TestsMaestro)])
    res = unittest.TextTestRunner(verbosity=1).run(suite)
    malos = len(res.failures) + len(res.errors)
    print("%d/%d OK" % (res.testsRun - malos, res.testsRun))
    sys.exit(1 if malos else 0)
