"""Tests del guardian de claves y del controlador de la ventana. NUNCA tocan el registro real, el cofre real ni la red."""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import guardian_claves as G
import ventana_claves as V

SECRETO = "gsk_ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789abcd"


class RespuestaFalsa:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def red(codigo=200, peticiones=None):
    """Devuelve un urlopen falso que responde `codigo` (o lanza URLError si codigo es 'red')."""
    def falso(req, timeout=None):
        if peticiones is not None:
            peticiones.append((req, timeout))
        if codigo == "red":
            raise urllib.error.URLError("sin red")
        if codigo >= 400:
            raise urllib.error.HTTPError(req.full_url, codigo, "x", {}, io.BytesIO(b""))
        return RespuestaFalsa(codigo)
    return falso


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.viejo = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.viejo.cleanup)
        p = mock.patch.dict(os.environ, {"NOVA_COFRE_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        pv = mock.patch.object(G, "_variable_windows")
        self.vw = pv.start()
        self.addCleanup(pv.stop)
        pd = mock.patch.object(G, "COFRE_ANTIGUO", Path(self.viejo.name))
        pd.start()
        self.addCleanup(pd.stop)
        # el registro real y la red real jamas se usan
        if G.winreg:
            pr = mock.patch.object(G.winreg, "OpenKey", side_effect=AssertionError("registro real"))
            pr.start()
            self.addCleanup(pr.stop)
        pu = mock.patch.object(G.urllib.request, "urlopen", side_effect=AssertionError("red real"))
        self.urlopen = pu.start()
        self.addCleanup(pu.stop)

    def con_red(self, codigo, peticiones=None):
        p = mock.patch.object(G.urllib.request, "urlopen", red(codigo, peticiones))
        p.start()
        self.addCleanup(p.stop)


class TestCofre(Base):
    def test_guardar_y_lista_sin_valores(self):
        G.guardar(SECRETO, "GROQ_API_KEY")
        G.guardar("abcdefghij1234567890", "MISTRAL_API_KEY", tipo="prueba", estado="funciona")
        self.assertTrue((Path(self.tmp.name) / "claves.env").exists())
        meta = json.loads((Path(self.tmp.name) / "claves_meta.json").read_text(encoding="utf-8"))
        self.assertNotIn(SECRETO, json.dumps(meta))
        self.assertEqual(meta["MISTRAL_API_KEY"]["tipo"], "prueba")
        self.assertEqual(meta["GROQ_API_KEY"]["servicio"], "Groq")
        buf = io.StringIO()
        with redirect_stdout(buf):
            G.main(["x", "lista"])
        salida = buf.getvalue()
        self.assertIn("GROQ_API_KEY", salida)
        self.assertIn("...bcd", salida)
        self.assertNotIn(SECRETO, salida)
        self.assertNotIn("abcdefghij1234567890", salida)
        self.vw.assert_any_call("GROQ_API_KEY", SECRETO)  # variable de usuario (mockeada)

    def test_nombre_invalido(self):
        for malo in ("minuscula", "AB", "CON ESPACIO", "1ABC", ""):
            with self.assertRaises(ValueError):
                G.guardar(SECRETO, malo)
        self.assertEqual(G.filas(), [])
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = G.main(["x", "nueva", "mal nombre"])
        self.assertEqual(rc, 1)
        self.assertIn("[error]", buf.getvalue())

    def test_renombrar_y_borrar(self):
        G.guardar(SECRETO, "CLAVE_1530")
        self.assertIn("[ok]", G.renombrar("CLAVE_1530", "GROQ_API_KEY"))
        self.assertEqual([f["nombre"] for f in G.filas()], ["GROQ_API_KEY"])
        self.assertEqual(G.filas()[0]["servicio"], "Groq")
        self.assertIn("[ok]", G.borrar("GROQ_API_KEY"))
        self.assertEqual(G.filas(), [])
        self.assertNotIn("GROQ_API_KEY", json.loads((Path(self.tmp.name) / "claves_meta.json").read_text()))

    def test_el_cofre_viejo_no_se_escribe_nunca(self):
        G.guardar(SECRETO, "GROQ_API_KEY")
        G.renombrar("GROQ_API_KEY", "MISTRAL_API_KEY")
        G.borrar("MISTRAL_API_KEY")
        self.assertEqual(list(Path(self.viejo.name).iterdir()), [])

    def test_importar_antiguo_solo_lee(self):
        (Path(self.viejo.name) / "google_cloud.env").write_text("GEMINI_API_KEY=aaaaaaaaaa\nminuscula=x\nGROQ_API_KEY=bbbbbbbbbb\n", encoding="utf-8")
        (Path(self.viejo.name) / "secrets.json").write_text(json.dumps(dict(zip(
            ["RESEND_API_KEY", "GROQ_API_KEY", "trello_" + "token", "mal nombre", "n"], ["c" * 10, "otra", "d" * 10, "x", 3]))),
            encoding="utf-8")
        G.guardar("yaestaba12345", "GROQ_API_KEY")
        antes = {p.name: p.read_bytes() for p in Path(self.viejo.name).iterdir()}
        nuevas = G.importar_antiguo()
        # secrets.json real usa minusculas (gemini_api_key): se importan en MAYUSCULAS
        self.assertEqual(sorted(nuevas), ["GEMINI_API_KEY", "RESEND_API_KEY", "TRELLO_TOKEN"])
        self.assertEqual(G.valor_de("GROQ_API_KEY"), "yaestaba12345")
        self.assertEqual(antes, {p.name: p.read_bytes() for p in Path(self.viejo.name).iterdir()})
        self.vw.assert_called_once()  # solo el guardar() inicial: importar no toca el registro


class TestSistemas(unittest.TestCase):
    def test_carpeta_del_cofre_de_cada_sistema(self):
        casos = {"win32": "Nova/cofre", "darwin": "Library/Application Support/Nova/cofre", "linux": ".local/share/nova/cofre"}
        for sistema, final in casos.items():
            with self.subTest(sistema), mock.patch.dict(os.environ, {"NOVA_COFRE_DIR": "", "XDG_DATA_HOME": ""}), \
                    mock.patch.object(G.sys, "platform", sistema):
                self.assertTrue(G.cofre_dir().as_posix().endswith(final), G.cofre_dir())

    def test_sin_registro_de_windows_solo_cambia_este_proceso(self):
        with mock.patch.dict(os.environ, {}), mock.patch.object(G, "winreg", None):
            G._variable_windows("NOVA_PRUEBA_KEY", "x")
            self.assertEqual(os.environ["NOVA_PRUEBA_KEY"], "x")
            G._variable_windows("NOVA_PRUEBA_KEY", None)
            self.assertNotIn("NOVA_PRUEBA_KEY", os.environ)


class TestProbar(Base):
    def test_codigos(self):
        casos = [(200, "funciona"), (204, "funciona"), (401, "rechazada"), (403, "rechazada"), (429, "sin_cuota"),
                 (402, "sin_cuota"), (500, "dudosa"), (404, "dudosa"), ("red", "sin_respuesta")]
        for codigo, esperado in casos:
            with self.subTest(codigo=codigo):
                with mock.patch.object(G.urllib.request, "urlopen", red(codigo)):
                    estado, detalle = G.probar("GROQ_API_KEY", SECRETO)
                self.assertEqual(estado, esperado)
                self.assertNotIn(SECRETO, detalle)

    def test_google_400_es_rechazada(self):
        with mock.patch.object(G.urllib.request, "urlopen", red(400)):
            self.assertEqual(G.probar("GEMINI_API_KEY", "AIzaXXXX")[0], "rechazada")
            self.assertEqual(G.probar("GROQ_API_KEY", "x")[0], "dudosa")

    def test_desconocido(self):
        self.assertEqual(G.probar("INVENTADA_API_KEY", "valorvalor")[0], "sin_prueba")
        self.urlopen.assert_not_called()

    def test_clave_en_cabecera_nunca_en_url(self):
        casos = [("GEMINI_API_KEY", "X-goog-api-key"), ("GOOGLE_API_KEY", "X-goog-api-key"), ("YOUTUBE_API_KEY", "X-goog-api-key"),
                 ("GROQ_API_KEY", "Authorization"), ("MISTRAL_API_KEY", "Authorization"), ("OPENROUTER_API_KEY", "Authorization"),
                 ("RESEND_API_KEY", "Authorization"), ("ELEVENLABS_API_KEY", "Xi-api-key"), ("GAMMA_API_KEY", "X-api-key"),
                 ("OPENAI_API_KEY", "Authorization"), ("ANTHROPIC_API_KEY", "X-api-key"), ("GITHUB_TOKEN", "Authorization"),
                 ("HUGGINGFACE_TOKEN", "Authorization")]
        for nombre, cabecera in casos:
            with self.subTest(nombre=nombre):
                secreto = "sk_" + SECRETO if nombre.startswith("ELEVENLABS") else SECRETO
                reg = []
                with mock.patch.object(G.urllib.request, "urlopen", red(200, reg)):
                    G.probar(nombre, secreto)
                req, timeout = reg[0]
                self.assertNotIn(secreto, req.full_url)
                self.assertIn(secreto, req.get_header(cabecera))
                self.assertEqual(req.get_header("User-agent"), "nova-claves")
                self.assertEqual(timeout, 20)

    def test_anthropic_version(self):
        reg = []
        with mock.patch.object(G.urllib.request, "urlopen", red(200, reg)):
            G.probar("ANTHROPIC_API_KEY", SECRETO)
        self.assertEqual(reg[0][0].get_header("Anthropic-version"), "2023-06-01")

    def test_pareja_trello(self):
        self.assertEqual(G.probar("TRELLO_API_KEY", "kkkk")[0], "sin_prueba")  # falta el token
        reg = []
        with mock.patch.object(G.urllib.request, "urlopen", red(200, reg)):
            self.assertEqual(G.probar("TRELLO_API_KEY", "KEY123", "TOK456")[0], "funciona")
            self.assertEqual(G.probar("TRELLO_TOKEN", "TOK456", "KEY123")[0], "funciona")
        for req, _ in reg:
            self.assertEqual(req.get_header("Authorization"), 'OAuth oauth_consumer_key="KEY123", oauth_token="TOK456"')
            self.assertEqual(req.full_url, "https://api.trello.com/1/members/me")

    def test_probar_guardada_anota_estado_y_fecha(self):
        G.guardar(SECRETO, "GROQ_API_KEY")
        G.guardar("tok", "TRELLO_TOKEN")
        self.assertEqual(G.probar_guardada("TRELLO_TOKEN")[0], "sin_prueba")  # sin la otra mitad
        G.guardar("key", "TRELLO_API_KEY")
        with mock.patch.object(G.urllib.request, "urlopen", red(401)):
            self.assertEqual(G.probar_guardada("GROQ_API_KEY")[0], "rechazada")
        f = {x["nombre"]: x for x in G.filas()}
        self.assertEqual(f["GROQ_API_KEY"]["estado"], "rechazada")
        self.assertTrue(f["GROQ_API_KEY"]["probada"])


class TestControlador(Base):
    def ctrl(self, modo, nombre, clave="", respuestas=(True,), **kw):
        self.preguntas = []
        it = iter(respuestas)
        def confirmar(t):
            self.preguntas.append(t)
            return next(it, True)
        self.copiado = []
        return V.Controlador(modo, nombre, clave, confirmar=confirmar, copiar=self.copiado.append, **kw)

    def test_nueva_guardar(self):
        self.con_red(200)
        c = self.ctrl("nueva", "GROQ_API_KEY")
        self.assertTrue(c.guardar(SECRETO))
        f = G.filas()[0]
        self.assertEqual((f["nombre"], f["tipo"], f["estado"], f["termina"]), ("GROQ_API_KEY", "real", "funciona", "...bcd"))
        self.assertEqual(c.resultado, {"guardada": True, "nombre": "GROQ_API_KEY", "tipo": "real", "estado": "funciona"})
        self.assertEqual(self.preguntas, [])

    def test_nueva_guardar_como_prueba(self):
        self.con_red(401)  # aunque la rechacen, "como prueba" no pregunta
        c = self.ctrl("nueva", "GROQ_API_KEY")
        self.assertTrue(c.guardar_como_prueba(SECRETO))
        f = G.filas()[0]
        self.assertEqual((f["tipo"], f["estado"]), ("prueba", "rechazada"))
        self.assertEqual(self.preguntas, [])

    def test_nueva_rechazada_pregunta(self):
        self.con_red(401)
        c = self.ctrl("nueva", "GROQ_API_KEY", respuestas=(False,))
        self.assertFalse(c.guardar(SECRETO))
        self.assertEqual(self.preguntas, ["El servicio la rechaza. ¿Guardarla igualmente?"])
        self.assertEqual(G.filas(), [])
        self.assertFalse(c.resultado["guardada"])
        c = self.ctrl("nueva", "GROQ_API_KEY", respuestas=(True,))
        self.assertTrue(c.guardar(SECRETO))
        self.assertEqual(G.filas()[0]["estado"], "rechazada")

    def test_nueva_nombre_invalido_o_vacia(self):
        c = self.ctrl("nueva", "bad")
        self.assertFalse(c.guardar(SECRETO))
        c = self.ctrl("nueva", "GROQ_API_KEY")
        self.assertFalse(c.guardar("   "))
        self.assertEqual(G.filas(), [])

    def test_sustituir_pregunta(self):
        self.con_red(200)
        G.guardar("viejaviejavieja", "GROQ_API_KEY")
        c = self.ctrl("nueva", "GROQ_API_KEY", respuestas=(False,))
        self.assertFalse(c.guardar(SECRETO))
        self.assertEqual(G.valor_de("GROQ_API_KEY"), "viejaviejavieja")

    def test_detectada_guardar_y_prueba(self):
        self.con_red(200)
        c = self.ctrl("detectada", "GROQ_API_KEY", SECRETO)
        self.assertEqual(c.probar()[0], "funciona")
        self.assertTrue(c.guardar())
        self.assertEqual(G.filas()[0]["tipo"], "real")
        c = self.ctrl("detectada", "OTRA_GROQ_KEY", SECRETO)
        self.assertTrue(c.es_de_prueba())
        self.assertEqual({f["nombre"]: f["tipo"] for f in G.filas()}["OTRA_GROQ_KEY"], "prueba")

    def test_detectada_nombre_editado(self):
        self.con_red(200)
        c = self.ctrl("detectada", "GROQ_API_KEY", SECRETO)
        self.assertTrue(c.guardar(nombre="MI_GROQ_KEY"))
        self.assertEqual(G.filas()[0]["nombre"], "MI_GROQ_KEY")

    def test_detectada_no_es_clave_y_descartar(self):
        c = self.ctrl("detectada", "GROQ_API_KEY", SECRETO)
        msg = c.no_es_clave()
        self.assertEqual(self.copiado, [SECRETO])
        self.assertIn("Ctrl+Shift+V", msg)
        self.assertEqual(G.filas(), [])
        c.descartar()
        self.assertEqual(G.filas(), [])
        self.assertFalse(c.resultado["guardada"])
        self.assertFalse((Path(self.tmp.name) / "claves.env").exists())
        self.vw.assert_not_called()

    def test_fila_resaltada_y_sin_valores(self):
        G.guardar("secretoabcdef", "MISTRAL_API_KEY")
        c = self.ctrl("detectada", "GROQ_API_KEY", SECRETO)
        filas = c.filas("GROQ_API_KEY")
        self.assertEqual([f["nombre"] for f in filas if f["resaltada"]], ["GROQ_API_KEY"])
        self.assertNotIn(SECRETO, json.dumps(filas))
        self.assertNotIn("secretoabcdef", json.dumps(filas))

    def test_borrar_con_confirmacion(self):
        G.guardar(SECRETO, "GROQ_API_KEY")
        c = self.ctrl("gestion", "", respuestas=(False, True))
        self.assertFalse(c.borrar("GROQ_API_KEY"))
        self.assertEqual(len(G.filas()), 1)
        self.assertTrue(c.borrar("GROQ_API_KEY"))
        self.assertEqual(G.filas(), [])

    def test_ninguna_ruta_escribe_en_el_cofre_viejo(self):
        self.con_red(200)
        c = self.ctrl("nueva", "GROQ_API_KEY")
        c.guardar(SECRETO)
        c.borrar("GROQ_API_KEY")
        self.assertEqual(list(Path(self.viejo.name).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
