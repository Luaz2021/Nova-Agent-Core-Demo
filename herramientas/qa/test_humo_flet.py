# -*- coding: utf-8 -*-
"""Tests de humo_flet.py contra la trampa. Se lanzan con cualquier Python (p.ej. nova_env):

    python -m unittest test_humo_flet -v

humo_flet.py se ejecuta como subproceso con un Python que tenga flet 0.28.x:
  1. variable de entorno NOVA_QA_FLET_PYTHON
  2. el entorno flet-0.28.3 de la carpeta de entornos de Nova (sistema.entornos_dir())
Si no hay ninguno, los tests se saltan (skip) con un mensaje claro.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import sistema  # noqa: E402
HUMO = os.path.join(AQUI, "humo_flet.py")
TRAMPA = os.path.join(AQUI, "trampa_flet")
QA = os.path.join(TRAMPA, "qa.json")


def python_flet():
    cand = [os.environ.get("NOVA_QA_FLET_PYTHON", "")]
    cand.append(str(sistema.ruta_python(sistema.entornos_dir() / "flet-0.28.3")))
    for c in cand:
        if c and os.path.isfile(c):
            return c
    return None


def lanzar(py, qa, proyecto, salida, *extra):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    p = subprocess.run([py, HUMO, "--qa", qa, "--proyecto", proyecto, "--salida", salida, *extra],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=300)
    datos = None
    if os.path.isfile(salida):
        with open(salida, encoding="utf-8") as f:
            datos = json.load(f)
    return p, datos


def hash_dir(d):
    h = hashlib.sha256()
    for r, _, fs in sorted(os.walk(d)):
        for f in sorted(fs):
            with open(os.path.join(r, f), "rb") as fh:
                h.update(f.encode() + fh.read())
    return h.hexdigest()


class HumoFlet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.py = python_flet()
        if not cls.py:
            raise unittest.SkipTest("No hay Python con flet 0.28.x: define NOVA_QA_FLET_PYTHON o crea "
                                    "%s (uv venv + uv pip install flet==0.28.3 requests)" % (sistema.entornos_dir() / "flet-0.28.3"))
        cls.tmp = tempfile.TemporaryDirectory()
        cls.salida = os.path.join(cls.tmp.name, "humo.json")
        cls.hash_antes = hash_dir(TRAMPA)
        cls.proc, cls.datos = lanzar(cls.py, QA, TRAMPA, cls.salida)
        cls.hash_despues = hash_dir(TRAMPA)

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "tmp", None):
            cls.tmp.cleanup()

    # ---- ayudas
    def hallazgos(self, vista):
        out = []
        for v in self.datos["vistas"]:
            if v["vista"] == vista:
                out.extend(v["hallazgos"])
        return out

    def assertCazado(self, vista, tipo, fragmento, accion=None):
        for h in self.hallazgos(vista):
            if h["tipo"] == tipo and fragmento in h["mensaje"] and (accion is None or h["accion"].startswith(accion)):
                self.assertEqual(h["gravedad"], "error")
                return h
        self.fail("no se cazo %s con %r en %s. Hallazgos: %s" % (
            tipo, fragmento, vista, [(h["tipo"], h["mensaje"][:70]) for h in self.hallazgos(vista)]))

    # ---- formato
    def test_00_formato_salida(self):
        self.assertEqual(self.proc.returncode, 1, self.proc.stderr)
        d = self.datos
        self.assertFalse(d["ok"])
        for k in ("ok", "flet_version", "python", "vistas", "no_cubierto"):
            self.assertIn(k, d)
        self.assertTrue(d["flet_version"].startswith("0.28"))
        self.assertIsInstance(d["no_cubierto"], list)
        self.assertEqual({(v["vista"], v["rol"]) for v in d["vistas"]},
                         {("roto", "admin"), ("roto", "superadmin"), ("bueno", "admin"), ("bueno", "superadmin")})
        for v in d["vistas"]:
            for k in ("vista", "rol", "ok", "modulo_cargado_de", "clics", "hallazgos"):
                self.assertIn(k, v)
            self.assertTrue(v["modulo_cargado_de"].replace("\\", "/").endswith("pantallas/panel_%s.py" % v["vista"]))
            for h in v["hallazgos"]:
                for k in ("tipo", "gravedad", "mensaje", "donde", "accion"):
                    self.assertIn(k, h)
                self.assertIn(h["gravedad"], ("error", "aviso"))
                self.assertIn(h["tipo"], ("excepcion", "serializacion", "maquetacion", "texto_error",
                                          "carrera_montaje", "red_sin_mock", "log", "config"))

    # ---- las 7 clases en panel_roto
    def test_01_atributos_tema_inexistentes(self):
        self.assertCazado("roto", "excepcion", "fondo_suave", "cargar")
        self.assertCazado("roto", "excepcion", "RADIO_PASTILLA", "clic:Ayuda")

    def test_02_wrap_expand_y_scroll_anidado(self):
        self.assertCazado("roto", "maquetacion", "[L1]")
        self.assertCazado("roto", "maquetacion", "scroll+expand anidado")

    def test_03_ancho_infinito_en_row(self):
        h = self.assertCazado("roto", "maquetacion", "[L2]")
        self.assertIn("componentes.py", h["donde"])

    def test_04_str_donde_dict_pintado_como_texto(self):
        self.assertCazado("roto", "texto_error", "'str' object has no attribute 'get'")

    def test_05_estilo_inexistente_keyerror(self):
        self.assertCazado("roto", "excepcion", "KeyError: 'subtitulo'", "clic:Acciones > Aplicar")
        # y la variante de la pestana superadmin, al cargar
        sup = [h for v in self.datos["vistas"] if v["vista"] == "roto" and v["rol"] == "superadmin"
               for h in v["hallazgos"] if "KeyError: 'subtitulo'" in h["mensaje"] and h["accion"] == "cargar"]
        self.assertTrue(sup, "falta el KeyError de la auditoria de superadmin")
        adm = [h for v in self.datos["vistas"] if v["vista"] == "roto" and v["rol"] == "admin"
               for h in v["hallazgos"] if h["accion"] == "cargar" and "KeyError" in h["mensaje"]]
        self.assertFalse(adm, "el rol admin no ve la pestana de auditoria")

    def test_06_carrera_en_montaje(self):
        h = self.assertCazado("roto", "carrera_montaje", "page.run_task", "construir")
        self.assertIn("panel_roto.py", h["donde"])

    def test_07_dropdown_con_str_serializador(self):
        h = self.assertCazado("roto", "serializacion", "_build_add_commands", "clic:Filtrar")
        self.assertIn("Dropdown", h["mensaje"])

    # ---- lo bueno no da errores
    def test_10_panel_bueno_sin_errores(self):
        for v in self.datos["vistas"]:
            if v["vista"] == "bueno":
                self.assertTrue(v["ok"], v["hallazgos"])
                self.assertEqual(v["hallazgos"], [], v["hallazgos"])
                self.assertGreater(v["clics"], 0)

    def test_11_no_ensucia_el_proyecto(self):
        self.assertEqual(self.hash_antes, self.hash_despues, "el humo modifico archivos del proyecto/fixtures")
        for r, ds, _ in os.walk(TRAMPA):
            self.assertNotIn("__pycache__", ds)

    def test_12_filtros_vistas_y_roles(self):
        salida = os.path.join(self.tmp.name, "f.json")
        p, d = lanzar(self.py, QA, TRAMPA, salida, "--vistas", "bueno", "--roles", "admin")
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        self.assertTrue(d["ok"])
        self.assertEqual([(v["vista"], v["rol"]) for v in d["vistas"]], [("bueno", "admin")])

    # ---- red real bloqueada
    def test_20_red_real_bloqueada(self):
        with tempfile.TemporaryDirectory() as raiz:
            os.makedirs(os.path.join(raiz, "src"))
            with open(os.path.join(raiz, "src", "m.py"), "w", encoding="utf-8") as f:
                f.write(
                    "import socket, requests, flet as ft\n"
                    "def vista(page, sesion):\n"
                    "    est = []\n"
                    "    try:\n"
                    "        socket.create_connection(('93.184.216.34', 80), timeout=2)\n"
                    "        est.append('SOCKET-ABIERTO')\n"
                    "    except OSError:\n"
                    "        est.append('socket-bloqueado')\n"
                    "    try:\n"
                    "        requests.get('https://example.com/api/x', timeout=2)\n"
                    "        est.append('HTTP-ABIERTO')\n"
                    "    except requests.exceptions.ConnectionError:\n"
                    "        est.append('http-sin-mock')\n"
                    "    return ft.View(controls=[ft.Text(' '.join(est))])\n")
            qa = os.path.join(raiz, "qa.json")
            with open(qa, "w", encoding="utf-8") as f:
                json.dump({"rutas_codigo": ["src"], "flet": {"vistas": [
                    {"nombre": "v", "modulo": "m", "funcion": "vista", "args": ["page", "sesion"]}],
                    "explorar_clics": 0}}, f)
            salida = os.path.join(raiz, "o.json")
            p, d = lanzar(self.py, qa, raiz, salida)
            self.assertIn(p.returncode, (0, 1), p.stderr)
            hs = d["vistas"][0]["hallazgos"]
            self.assertTrue(any(h["tipo"] == "red_sin_mock" and "BLOQUEADA" in h["mensaje"] for h in hs), hs)
            self.assertTrue(any(h["tipo"] == "red_sin_mock" and "sin regla" in h["mensaje"] for h in hs), hs)
            self.assertFalse(any("ABIERTO" in h["mensaje"] for h in hs))
            self.assertTrue(all(h["gravedad"] == "aviso" for h in hs), hs)
            self.assertEqual(p.returncode, 0)

    # ---- configuracion invalida
    def test_30_config_invalida_codigo_2(self):
        with tempfile.TemporaryDirectory() as raiz:
            salida = os.path.join(raiz, "o.json")
            malo = os.path.join(raiz, "malo.json")
            with open(malo, "w", encoding="utf-8") as f:
                f.write("{esto no es json")
            p, _ = lanzar(self.py, malo, raiz, salida)
            self.assertEqual(p.returncode, 2, p.stderr)
            sin_vistas = os.path.join(raiz, "sv.json")
            with open(sin_vistas, "w", encoding="utf-8") as f:
                json.dump({"nombre": "x", "flet": {"vistas": []}}, f)
            p, _ = lanzar(self.py, sin_vistas, raiz, salida)
            self.assertEqual(p.returncode, 2, p.stderr)
            p, _ = lanzar(self.py, os.path.join(raiz, "no_existe.json"), raiz, salida)
            self.assertEqual(p.returncode, 2, p.stderr)
            p, _ = lanzar(self.py, QA, TRAMPA, salida, "--vistas", "no_existe")
            self.assertEqual(p.returncode, 2, p.stderr)


class HumoFletModos(unittest.TestCase):
    """main(page), adaptador qa_vistas.py y linea del proyecto en errores de serializacion (fixtures propios)."""

    @classmethod
    def setUpClass(cls):
        cls.py = python_flet()
        if not cls.py:
            raise unittest.SkipTest("No hay Python con flet 0.28.x (NOVA_QA_FLET_PYTHON)")

    def proyecto(self, archivos, qa):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for nombre, txt in archivos.items():
            ruta = os.path.join(tmp.name, nombre)
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(txt)
        qa_ruta = os.path.join(tmp.name, "qa.json")
        with open(qa_ruta, "w", encoding="utf-8") as f:
            json.dump(qa, f)
        salida = os.path.join(tmp.name, "o.json")
        p, d = lanzar(self.py, qa_ruta, tmp.name, salida)
        return p, d

    def test_40_main_page_con_controles_sin_falso_error(self):
        p, d = self.proyecto({
            "app.py": ("import flet as ft\n"
                       "def main(page):\n"
                       "    page.title = 'x'\n"
                       "    page.add(ft.Text('hola'))\n"
                       "    page.add(ft.ElevatedButton('Pulsa', on_click=lambda e: {}['k']))\n")},
            {"flet": {"vistas": [{"nombre": "app", "modulo": "app", "funcion": "main"}], "explorar_clics": 1}})
        self.assertEqual(p.returncode, 1, p.stderr + p.stdout)
        hs = d["vistas"][0]["hallazgos"]
        self.assertFalse(any("en lugar de ft.View" in h["mensaje"] for h in hs), hs)
        self.assertEqual(len(hs), 1, hs)  # solo el KeyError del clic, explorado en modo main(page)
        self.assertEqual(hs[0]["tipo"], "excepcion")
        self.assertEqual(hs[0]["accion"], "clic:Pulsa")
        self.assertEqual(hs[0]["donde"], "app.py:5")

    def test_41_main_page_sin_controles_es_error_claro(self):
        p, d = self.proyecto({"app.py": "def main(page):\n    page.title = 'x'\n"},
                             {"flet": {"vistas": [{"nombre": "app", "modulo": "app", "funcion": "main"}]}})
        self.assertEqual(p.returncode, 1, p.stderr)
        hs = d["vistas"][0]["hallazgos"]
        self.assertEqual(len(hs), 1, hs)
        self.assertIn("no anadio nada a la pagina", hs[0]["mensaje"])

    def test_42_main_page_con_vistas_y_appbar(self):
        p, d = self.proyecto({
            "app.py": ("import flet as ft\n"
                       "def main(page):\n"
                       "    page.appbar = ft.AppBar(title=ft.Text('t'))\n"),
            "v.py": ("import flet as ft\n"
                     "def main(page):\n"
                     "    page.views.append(ft.View('/b', [ft.Text('b')]))\n")},
            {"flet": {"vistas": [{"nombre": "a", "modulo": "app", "funcion": "main"},
                                 {"nombre": "v", "modulo": "v", "funcion": "main"}]}})
        self.assertEqual(p.returncode, 0, p.stderr + str(d))

    def test_43_autodescubre_qa_vistas(self):
        p, d = self.proyecto({
            "qa_vistas.py": ("import flet as ft\n"
                             "def vista_uno(page):\n    return ft.View('/', [ft.Text('uno')])\n"
                             "async def vista_dos(page):\n    return ft.View('/', [ft.Text('dos')])\n"
                             "def _vista_privada(page):\n    raise RuntimeError('no debe usarse')\n"
                             "def vista_sin_page():\n    raise RuntimeError('no debe usarse')\n"
                             "def auxiliar(page):\n    raise RuntimeError('no debe usarse')\n")},
            {"nombre": "x", "flet": {"vistas": []}})
        self.assertEqual(p.returncode, 0, p.stderr + str(d))
        self.assertEqual(sorted(v["vista"] for v in d["vistas"]), ["dos", "uno"])

    def test_44_qa_vistas_no_pisa_vistas_explicitas(self):
        p, d = self.proyecto({
            "qa_vistas.py": "def vista_uno(page):\n    raise RuntimeError('no debe usarse')\n",
            "m.py": "import flet as ft\ndef v(page, sesion):\n    return ft.View('/', [ft.Text('ok')])\n"},
            {"flet": {"vistas": [{"nombre": "m", "modulo": "m", "funcion": "v"}]}})
        self.assertEqual(p.returncode, 0, p.stderr + str(d))
        self.assertEqual([v["vista"] for v in d["vistas"]], ["m"])

    def test_45_error_de_serializacion_apunta_al_proyecto(self):
        p, d = self.proyecto({
            "qa_vistas.py": "from ui.vista import construir\ndef vista_nota(page):\n    return construir()\n",
            "ui/__init__.py": "",
            "ui/vista.py": ("import flet as ft\n"
                            "def construir():\n"
                            "    filas = [ft.Text('a')]\n"
                            "    filas.append(ft.TextField(multiline=True, min_lines=3, max_lines=1))\n"
                            "    filas.append(ft.Dropdown(options=['a', 'b']))\n"
                            "    filas.append(ft.TextField(multiline=True, min_lines=3))\n"
                            "    return ft.View('/', [ft.Column(filas)])\n")},
            {"nombre": "x", "flet": {"vistas": []}})
        self.assertEqual(p.returncode, 1, p.stderr)
        hs = [h for h in d["vistas"][0]["hallazgos"] if h["tipo"] == "serializacion"]
        donde = sorted(h["donde"] for h in hs)
        # min_lines>max_lines (linea 4) y Dropdown con str (linea 5); min_lines sin max_lines (linea 6) NO es error
        self.assertEqual(donde, ["ui/vista.py:4", "ui/vista.py:5"], hs)
        h4 = [h for h in hs if h["donde"] == "ui/vista.py:4"][0]
        self.assertIn("min_lines", h4["mensaje"])
        self.assertTrue(any("textfield.py" in x for x in h4["pila"]), h4["pila"])  # pila completa, incluida la de flet

    def test_46_excepcion_normal_apunta_al_marco_mas_profundo(self):
        p, d = self.proyecto({
            "qa_vistas.py": "from ui.vista import construir\ndef vista_x(page):\n    return construir()\n",
            "ui/__init__.py": "",
            "ui/vista.py": "def construir():\n    return {}['falta']\n"},
            {"nombre": "x", "flet": {"vistas": []}})
        self.assertEqual(p.returncode, 1, p.stderr)
        h = d["vistas"][0]["hallazgos"][0]
        self.assertEqual(h["tipo"], "excepcion")
        self.assertEqual(h["donde"], "ui/vista.py:2")


if __name__ == "__main__":
    unittest.main(verbosity=2)
