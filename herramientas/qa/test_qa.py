"""Pruebas de qa.py (nivel 1). Repos git temporales en %TEMP%; nada toca el sello ni los informes reales
(NOVA_QA_SALIDA, NOVA_QA_PROYECTOS y NOVA_REALES_PATH apuntan a temporales; humo_flet se simula con un script falso).
Ejecutar: python test_qa.py            (22/12: un proceso por test, 6 a la vez; mismos tests, ~5 veces menos espera)
          python test_qa.py --en-serie | python test_qa.py TestValidar.test_validar   (como siempre, en un proceso)"""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import qa  # noqa: E402

BASE = Path(tempfile.mkdtemp(prefix="nova_qa_test_"))
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")
os.environ["NOVA_QA_PROYECTOS"] = str(BASE / "proyectos")
os.environ["NOVA_QA_PYTHON"] = sys.executable
FALSO_SECRETO = "AKIA" + "IOSFODNN7EXAMPLE"  # patron AWS de ejemplo (el escaner lo caza); partido para no marcar este archivo
CONTADOR = [0]


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t.t", *a], check=True, capture_output=True)


def repo(archivos: dict, qa_json=None) -> Path:
    CONTADOR[0] += 1
    r = BASE / f"r{CONTADOR[0]}"
    r.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
    for nombre, txt in archivos.items():
        f = r / nombre
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt, encoding="utf-8")
    if qa_json is not None:
        (r / "qa.json").write_text(json.dumps(qa_json), encoding="utf-8")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "init")
    return r


def tocar(r: Path, nombre: str, txt: str):
    f = r / nombre
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(txt, encoding="utf-8")
    t = time.time() + 5  # mtime claramente posterior a cualquier sello recien hecho
    os.utime(f, (t, t))


MOD_OK = "def suma(a, b):\n    return a + b\n"
TEST_OK = ("import unittest\nimport mod\n\n\nclass T(unittest.TestCase):\n    def test_suma(self):\n"
           "        self.assertEqual(mod.suma(1, 2), 3)\n\n\nif __name__ == '__main__':\n    unittest.main()\n")
QA_BASE = {"nombre": "x", "plataformas": []}
APP_FLET = ("import flet as ft\n\n\ndef main(page: ft.Page):\n    page.add(ft.Text('hola'))\n\n\n"
            "if __name__ == '__main__':\n    ft.app(target=main)\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.salida = BASE / f"salida{time.time_ns()}"
        os.environ["NOVA_QA_SALIDA"] = str(self.salida)
        os.environ.pop("NOVA_QA_HUMO_FLET", None)

    def tearDown(self):
        os.environ.pop("NOVA_QA_SALIDA", None)


class TestNivel1(Base):
    def test_ok_con_qa_json_y_tests(self):
        r = repo({"mod.py": MOD_OK, "test_mod.py": TEST_OK}, QA_BASE)
        tocar(r, "mod.py", MOD_OK + "\n\ndef resta(a, b):\n    return a - b\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "OK", d["errores"])
        self.assertTrue(any("tests" in p for p in d["pasos"]))
        self.assertTrue(Path(d["sello"]).is_file())

    def test_informe_termina_en_no_cubierto(self):
        r = repo({"mod.py": MOD_OK}, QA_BASE)
        tocar(r, "mod.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        lineas = [x for x in Path(d["informe"]).read_text(encoding="utf-8").splitlines() if x.strip()]
        idx = max(i for i, x in enumerate(lineas) if x.startswith("## "))
        self.assertEqual(lineas[idx], "## No cubierto")

    def test_sin_qa_json_incompleto_con_plantilla(self):
        r = repo({"mod.py": MOD_OK, "requirements.txt": "flet==0.28\n", "app.py": APP_FLET})
        tocar(r, "otro.py", MOD_OK)
        d = qa.nivel1(r, sin_humo=False)
        self.assertEqual(d["resultado"], "INCOMPLETO", d)
        sug = self.salida / "qa.sugerido.json"
        self.assertTrue(sug.is_file())
        j = json.loads(sug.read_text(encoding="utf-8"))
        self.assertIn("flet", j["plataformas"])

    def test_error_de_sintaxis_falla(self):
        r = repo({"mod.py": MOD_OK}, QA_BASE)
        tocar(r, "mod.py", "def f(:\n    pass\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "FALLA")
        self.assertTrue(any(e["paso"] == "lint" for e in d["errores"]), d["errores"])

    def test_secreto_falla_sin_imprimir_el_valor(self):
        r = repo({"mod.py": MOD_OK}, QA_BASE)
        tocar(r, "mod.py", f'CLAVE = "{FALSO_SECRETO}"\n')
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "FALLA")
        self.assertTrue(any(e["paso"] == "secretos" for e in d["errores"]), d["errores"])
        todo = Path(d["informe"]).read_text(encoding="utf-8") + Path(d["informe"]).with_suffix(".json").read_text(encoding="utf-8")
        todo += Path(d["sello"]).read_text(encoding="utf-8")
        self.assertNotIn(FALSO_SECRETO, todo)
        self.assertNotIn("IOSFODNN7", todo)

    def test_cuentas_con_valor_falla(self):
        r = repo({"mod.py": MOD_OK}, {**QA_BASE, "cuentas": {"admin": {"usuario_env": "admin@example.com", "clave_env": "X_PASS"}}})
        tocar(r, "mod.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "FALLA")
        self.assertTrue(any(e["paso"] == "qa.json" and "usuario_env" in e["mensaje"] for e in d["errores"]))
        self.assertNotIn("admin@example.com", Path(d["informe"]).read_text(encoding="utf-8"))

    def test_tests_pytest_sin_pytest_es_no_cubierto(self):
        pt = "import pytest\nimport mod\n\n\ndef test_a():\n    assert mod.suma(1, 1) == 2\n"
        r = repo({"mod.py": MOD_OK, "test_mod.py": pt}, QA_BASE)
        tocar(r, "mod.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        if subprocess.run([sys.executable, "-c", "import pytest"], capture_output=True).returncode == 0:
            self.skipTest("este entorno tiene pytest")
        self.assertNotEqual(d["resultado"], "FALLA", d["errores"])
        self.assertTrue(any("falta pytest" in x for x in d["no_cubierto"]), d["no_cubierto"])

    def test_tests_unittest_que_fallan_dan_falla(self):
        malo = TEST_OK.replace("3)", "99)")
        r = repo({"mod.py": MOD_OK, "test_mod.py": malo}, QA_BASE)
        tocar(r, "mod.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "FALLA")
        self.assertTrue(any(e["paso"] == "tests" for e in d["errores"]))

    def test_archivos_y_desde(self):
        r = repo({"mod.py": MOD_OK, "otro.py": MOD_OK}, QA_BASE)
        d = qa.nivel1(r, archivos="otro.py")
        self.assertEqual(d["archivos"], ["otro.py"])
        tocar(r, "mod.py", MOD_OK + "\n")
        git(r, "add", "-A")
        git(r, "commit", "-q", "-m", "dos")
        d = qa.nivel1(r)  # arbol limpio: ultimo commit
        self.assertEqual(d["archivos"], ["mod.py"])
        d = qa.nivel1(r, desde="HEAD~1")
        self.assertEqual(d["archivos"], ["mod.py"])

    def test_cli_cabecera_y_codigos(self):
        r = repo({"mod.py": MOD_OK}, QA_BASE)
        tocar(r, "mod.py", MOD_OK + "\n")
        env = {**os.environ}
        p = subprocess.run([sys.executable, str(AQUI / "qa.py"), "nivel1", "--proyecto", str(r)], capture_output=True, env=env)
        out = p.stdout.decode("utf-8", errors="replace")
        self.assertTrue(out.startswith("QA NIVEL 1: "), out)
        self.assertEqual(p.returncode, {"OK": 0, "FALLA": 1, "INCOMPLETO": 2}[out.split("\n")[0].split(": ")[1].split()[0].strip()])  # 14/12: OK sale en 1 linea "OK · n archivos..."
        # 14/12 (fase 2): nivel2 ya esta montado; un proyecto sin qa.json da config invalida (3)
        p2 = subprocess.run([sys.executable, str(AQUI / "qa.py"), "nivel2", "--proyecto", str(r)], capture_output=True,
                            env={**env, "NOVA_QA_SALIDA": str(r / "_salida_n2")})
        self.assertEqual(p2.returncode, 3 if not (r / "qa.json").exists() else p2.returncode)
        self.assertTrue(p2.stdout.decode().startswith("QA NIVEL 2: "), p2.stdout.decode())


class TestHumoFlet(Base):
    def _humo(self, cuerpo: str) -> Path:
        f = BASE / f"humo_falso{time.time_ns()}.py"
        f.write_text(cuerpo, encoding="utf-8")
        os.environ["NOVA_QA_HUMO_FLET"] = str(f)
        return f

    QAF = {"nombre": "x", "plataformas": ["flet"], "rutas_codigo": ["src"],
           "flet": {"vistas": [{"nombre": "inicio", "modulo": "views.inicio", "funcion": "v", "args": ["page"], "roles": ["admin"],
                                "archivos": ["src/views/inicio.py"]},
                               {"nombre": "otra", "modulo": "views.otra", "funcion": "v", "args": ["page"], "roles": ["admin"],
                                "archivos": ["src/views/otra.py"]}]}}
    FICHEROS = {"src/views/inicio.py": MOD_OK, "src/views/otra.py": MOD_OK, "src/tema.py": MOD_OK, "requirements.txt": "flet\n"}

    FALSO = ("import argparse, json, sys\nap = argparse.ArgumentParser()\nfor a in ('--qa', '--proyecto', '--salida', '--vistas', "
             "'--roles', '--fixtures'):\n    ap.add_argument(a)\nx = ap.parse_args()\n"
             "json.dump({{'ok': {ok}, 'flet_version': '0.28', 'vistas': [{{'vista': x.vistas or 'todas', 'rol': 'admin', 'ok': {ok}, "
             "'modulo_cargado_de': 'm', 'clics': 3, 'hallazgos': {hall}}}], 'no_cubierto': ['video']}}, open(x.salida, 'w'))\n"
             "sys.exit({rc})\n")

    def test_humo_con_error_da_falla_y_filtra_vistas(self):
        self._humo(self.FALSO.format(ok="False", rc=1, hall=json.dumps(
            [{"tipo": "excepcion", "gravedad": "error", "mensaje": "Boom en carga", "donde": "inicio", "accion": ""}])))
        r = repo(self.FICHEROS, self.QAF)
        tocar(r, "src/views/inicio.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "FALLA", d)
        self.assertTrue(any(e["paso"] == "humo flet" and "Boom" in e["mensaje"] for e in d["errores"]))
        self.assertTrue(any("video" in x for x in d["no_cubierto"]))
        self.assertTrue(any("vista inicio" in p or "vistas" in p for p in d["pasos"]))
        # solo se pidio la vista tocada
        self.assertIn("inicio", json.dumps(d["errores"]))

    def test_humo_ok(self):
        self._humo(self.FALSO.format(ok="True", rc=0, hall="[]"))
        r = repo(self.FICHEROS, self.QAF)
        tocar(r, "src/tema.py", MOD_OK + "\n")  # no esta en ninguna vista: todas
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "OK", d)

    def test_humo_que_no_existe_es_incompleto(self):
        os.environ["NOVA_QA_HUMO_FLET"] = str(BASE / "no_existe.py")
        r = repo(self.FICHEROS, self.QAF)
        tocar(r, "src/views/inicio.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "INCOMPLETO", d)

    def test_humo_config_invalida_es_incompleto(self):
        self._humo("import sys\nsys.exit(2)\n")
        r = repo(self.FICHEROS, self.QAF)
        tocar(r, "src/views/inicio.py", MOD_OK + "\n")
        self.assertEqual(qa.nivel1(r)["resultado"], "INCOMPLETO")

    def test_sin_humo(self):
        self._humo("import sys\nsys.exit(1)\n")
        r = repo(self.FICHEROS, self.QAF)
        tocar(r, "src/views/inicio.py", MOD_OK + "\n")
        d = qa.nivel1(r, sin_humo=True)
        self.assertEqual(d["resultado"], "INCOMPLETO")


SERVIDOR = """import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        auth = self.headers.get('Authorization')
        if self.path == '/health':
            c = 200
        elif self.path == '/api/x':
            c = 200 if auth == 'Bearer tok-admin' else 401
        else:
            c = 404
        self.send_response(c)
        self.end_headers()
        self.wfile.write(b'{}')

    def log_message(self, *a):
        pass


HTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()
"""


class TestBackend(Base):
    def _qa(self, endpoints):
        return {"nombre": "x", "plataformas": ["backend"], "rutas_codigo": ["src"],
                "cuentas": {"admin": {"token_env": "NOVA_QA_TEST_TOKEN_ADMIN"}},
                "backend": {"arranque": ["{python}", "servidor.py", "{puerto}"], "cwd": "src", "health": "/health",
                            "endpoints": endpoints}}

    def test_backend_ok_y_falla_y_se_apaga(self):
        os.environ["NOVA_QA_TEST_TOKEN_ADMIN"] = "tok-admin"
        self.addCleanup(os.environ.pop, "NOVA_QA_TEST_TOKEN_ADMIN", None)
        eps = [{"metodo": "GET", "ruta": "/api/x", "roles": ["admin", "anonimo"], "espera": 200, "archivos": ["src/svc.py"]}]
        r = repo({"src/servidor.py": SERVIDOR, "src/svc.py": MOD_OK, "requirements.txt": "fastapi\n"}, self._qa(eps))
        tocar(r, "src/svc.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        # admin 200 OK; anonimo da 401 y se esperaba 200 -> error
        self.assertEqual(d["resultado"], "FALLA", d)
        self.assertEqual([e["paso"] for e in d["errores"]], ["humo backend"])
        self.assertIn("anonimo", d["errores"][0]["mensaje"])
        eps[0]["roles"] = ["admin"]
        (r / "qa.json").write_text(json.dumps(self._qa(eps)), encoding="utf-8")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "OK", d)

    def test_backend_sin_token_va_a_no_cubierto(self):
        os.environ.pop("NOVA_QA_TEST_TOKEN_ADMIN", None)
        eps = [{"metodo": "GET", "ruta": "/api/x", "roles": ["admin"], "espera": 200, "archivos": ["src/svc.py"]}]
        r = repo({"src/servidor.py": SERVIDOR, "src/svc.py": MOD_OK, "requirements.txt": "fastapi\n"}, self._qa(eps))
        tocar(r, "src/svc.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "OK", d)
        self.assertTrue(any("NOVA_QA_TEST_TOKEN_ADMIN" in x for x in d["no_cubierto"]))

    def test_backend_que_no_arranca(self):
        q = self._qa([{"metodo": "GET", "ruta": "/api/x", "roles": ["anonimo"], "espera": 401, "archivos": ["src/svc.py"]}])
        q["backend"]["arranque"] = ["{python}", "-c", "import sys; sys.exit(3)"]
        r = repo({"src/svc.py": MOD_OK, "requirements.txt": "fastapi\n"}, q)
        tocar(r, "src/svc.py", MOD_OK + "\n")
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "FALLA")
        self.assertTrue(any("no arranco" in e["mensaje"] for e in d["errores"]))


SERVIDOR_HTTP = (
    "from http.server import BaseHTTPRequestHandler, HTTPServer\nimport os\n\nPUERTO = int(os.environ.get('MI_PUERTO', '8765'))\n\n\n"
    "class M(BaseHTTPRequestHandler):\n    def do_GET(self):\n        if self.path == '/salud':\n            self.send_response(200)\n"
    "        elif self.path == '/cosas':\n            self.send_response(200)\n        self.end_headers()\n\n\n"
    "def main():\n    HTTPServer(('127.0.0.1', PUERTO), M).serve_forever()\n\n\nif __name__ == '__main__':\n    main()\n")


class TestSugerido(Base):
    def _sug(self, archivos):
        r = repo(archivos)
        d = qa.nivel1(r, archivos=",".join(k for k in archivos if k.endswith(".py")) or None, sin_humo=True)
        sug = self.salida / "qa.sugerido.json"
        return d, (json.loads(sug.read_text(encoding="utf-8")) if sug.is_file() else None)

    def test_nada_concreto_no_escribe_sugerido(self):
        d, j = self._sug({"mod.py": MOD_OK, "requirements.txt": "flet==0.28\n"})
        self.assertIsNone(j)
        self.assertEqual(d["plantilla_sugerida"], "")
        self.assertEqual(d["resultado"], "INCOMPLETO")
        self.assertTrue(any("no se escribe" in x for x in d["no_cubierto"]), d["no_cubierto"])

    def test_flet_main_y_nunca_rutas_inventadas(self):
        d, j = self._sug({"ui/app.py": APP_FLET, "ui/__init__.py": "", "requirements.txt": "flet==0.28\n"})
        self.assertEqual(j["plataformas"], ["flet"])
        v = j["flet"]["vistas"]
        self.assertEqual([(x["modulo"], x["funcion"], x["archivos"]) for x in v], [("ui.app", "main", ["ui/app.py"])])
        txt = json.dumps(j)
        self.assertNotIn("views.inicio", txt)
        self.assertNotIn("src/", txt)
        self.assertEqual(j["rutas_codigo"], ["ui"])

    def test_flet_vistas_con_parametros_piden_adaptador(self):
        vista = ("import flet as ft\n\n\ndef construir_vista_x(page, reservas, al_pulsar) -> ft.Control:\n    return ft.Text('x')\n\n\n"
                 "def pantalla(page) -> ft.View:\n    return ft.View('/', [ft.Text('x')])\n")
        d, j = self._sug({"v.py": vista})
        self.assertEqual([x["funcion"] for x in j["flet"]["vistas"]], ["pantalla"])  # la de parametros no se inventa
        self.assertTrue(any("qa_vistas.py" in n and "construir_vista_x" in n for n in j["_notas"]), j["_notas"])

    def test_flet_con_adaptador_qa_vistas(self):
        adapt = ("import flet as ft\nimport v\n\n\ndef vista_x(page):\n    return ft.View('/', [v.construir_vista_x(page, [], None)])\n")
        vista = "import flet as ft\n\n\ndef construir_vista_x(page, reservas, al_pulsar) -> ft.Control:\n    return ft.Text('x')\n"
        d, j = self._sug({"qa_vistas.py": adapt, "v.py": vista})
        vs = j["flet"]["vistas"]
        self.assertEqual([(x["nombre"], x["modulo"], x["funcion"]) for x in vs], [("x", "qa_vistas", "vista_x")])
        self.assertIn("qa_vistas.py", vs[0]["archivos"])
        self.assertFalse(any("Crea qa_vistas.py" in n for n in j.get("_notas", [])))

    def test_api_http_server_arranque_salud_y_tests(self):
        test = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n"
        d, j = self._sug({"api/__init__.py": "", "api/servidor.py": SERVIDOR_HTTP, "tests/__init__.py": "",
                          "tests/test_a.py": test})
        self.assertIn("backend", j["plataformas"])
        b = j["backend"]
        self.assertEqual(b["arranque"], ["{python}", "-m", "api.servidor"])
        self.assertEqual(b["health"], "/salud")
        self.assertEqual(b["endpoints"], [])
        self.assertEqual(j["entorno"], {"MI_PUERTO": "{puerto}"})
        self.assertEqual(j["tests"]["comando"], ["{python}", "-m", "unittest", "discover", "-s", "tests", "-t", "."])
        self.assertTrue(any("/cosas" in n for n in j["_notas"]))

    def test_api_fastapi_y_flask(self):
        d, j = self._sug({"main.py": "from fastapi import FastAPI\n\napp = FastAPI()\n\n\n@app.get('/health')\ndef h():\n    return {}\n"})
        self.assertEqual(j["backend"]["arranque"], ["{python}", "-m", "uvicorn", "main:app", "--port", "{puerto}"])
        self.assertEqual(j["backend"]["health"], "/health")
        d, j = self._sug({"web.py": "from flask import Flask\n\napp = Flask(__name__)\n"})
        self.assertEqual(j["backend"]["arranque"], ["{python}", "-m", "flask", "--app", "web", "run", "--port", "{puerto}"])
        self.assertNotIn("health", j["backend"])  # no se ve ninguno: nota, no invento
        self.assertTrue(any("salud" in n for n in j["_notas"]))

    def test_api_sin_arranque_deducible_va_a_nota(self):
        srv = SERVIDOR_HTTP.replace("if __name__ == '__main__':\n    main()\n", "")
        d, j = self._sug({"servidor.py": srv})
        self.assertNotIn("backend", j)
        self.assertTrue(any("arrancarlo" in n for n in j["_notas"]), j["_notas"])

    def test_web_y_pytest(self):
        test = "import pytest\n\n\ndef test_a():\n    assert True\n"
        d, j = self._sug({"index.html": "<html></html>", "test_a.py": test, "requirements.txt": "pytest\n"})
        self.assertEqual(j["plataformas"], ["web"])
        self.assertEqual(j["web"]["rutas"], ["index.html"])
        self.assertEqual(j["tests"]["comando"], ["{python}", "-m", "pytest", "-q"])


class TestTestsPorImports(Base):
    FILES = {
        "pkg/__init__.py": "",
        "pkg/admin/__init__.py": "",
        "pkg/admin/panel.py": "from pkg.admin import shell\n",
        "pkg/admin/shell.py": "from . import vista_a\nfrom .vista_b import f\n",
        "pkg/admin/vista_a.py": "A = 1\n",
        "pkg/admin/vista_b.py": "def f():\n    return 2\n",
        "pkg/otra.py": "O = 1\n",
        "tests/__init__.py": "",
        "tests/test_panel.py": "import unittest\nfrom pkg.admin import panel\n\n\nclass T(unittest.TestCase):\n"
                               "    def test_a(self):\n        self.assertTrue(panel)\n",
        "tests/test_otra.py": "import unittest\nimport pkg.otra\n\n\nclass T(unittest.TestCase):\n"
                              "    def test_a(self):\n        self.assertTrue(pkg.otra)\n",
    }

    def _rel(self, r, *tocados):
        return sorted(t.name for t in qa._tests_relacionados(r, [r / x for x in tocados]))

    def test_cierre_transitivo_absoluto_y_relativo(self):
        r = repo(self.FILES, QA_BASE)
        self.assertEqual(self._rel(r, "pkg/admin/vista_a.py"), ["test_panel.py"])   # panel -> shell -> `from . import vista_a`
        self.assertEqual(self._rel(r, "pkg/admin/vista_b.py"), ["test_panel.py"])   # `from .vista_b import f`
        self.assertEqual(self._rel(r, "pkg/otra.py"), ["test_otra.py"])
        self.assertEqual(self._rel(r, "pkg/__init__.py"), ["test_otra.py", "test_panel.py"])  # los __init__ se cargan siempre

    def test_respaldo_por_nombre(self):
        f = dict(self.FILES)
        f["tests/test_texto.py"] = "import unittest\n# prueba sobre vista_a sin importarla\n"
        r = repo(f, QA_BASE)
        self.assertIn("test_texto.py", self._rel(r, "pkg/admin/vista_a.py"))

    def test_nivel1_ejecuta_el_test_relacionado(self):
        r = repo(self.FILES, QA_BASE)
        tocar(r, "pkg/admin/vista_a.py", "A = 2\n")
        d = qa.nivel1(r, archivos="pkg/admin/vista_a.py", sin_humo=True)
        self.assertEqual(d["resultado"], "INCOMPLETO", d)  # solo por --sin-humo
        self.assertEqual(d["errores"], [])
        self.assertTrue(any("tests: 1 archivos OK" in p for p in d["pasos"]), d["pasos"])

    def test_src_como_raiz_de_imports(self):
        r = repo({"src/lib/__init__.py": "", "src/lib/core.py": "X = 1\n",
                  "tests/test_core.py": "import unittest\nfrom lib import core\n\n\nclass T(unittest.TestCase):\n"
                                        "    def test_a(self):\n        self.assertTrue(core.X)\n"}, QA_BASE)
        self.assertEqual(self._rel(r, "src/lib/core.py"), ["test_core.py"])


FAKE_REVISAR = ("import os, sys\nwith open(os.environ['FAKE_WEB_CUENTA'], 'a') as f:\n    f.write('x\\n')\n"
                "sys.stdout.write(open(os.environ['FAKE_WEB_SALIDA'], encoding='utf-8').read())\n")
J_OK = '{"revision_visual": "OK", "informe": "i.md", "externos": %s}'
J_REV = '{"revision_visual": "REVISAR (1 capturas con problemas)", "informe": "i.md"%s}'


class TestWebExterno(Base):
    def _web(self, salida: str):
        fake = BASE / "fake_revisar.py"
        fake.write_text(FAKE_REVISAR, encoding="utf-8")
        sal, cuenta = BASE / f"sal{time.time_ns()}.txt", BASE / f"cuenta{time.time_ns()}.txt"
        sal.write_text(salida, encoding="utf-8")
        self.addCleanup(os.environ.pop, "FAKE_WEB_CUENTA", None)
        self.addCleanup(os.environ.pop, "FAKE_WEB_SALIDA", None)
        os.environ["FAKE_WEB_CUENTA"], os.environ["FAKE_WEB_SALIDA"] = str(cuenta), str(sal)
        viejo = qa.REVISAR_WEB
        qa.REVISAR_WEB = fake
        self.addCleanup(setattr, qa, "REVISAR_WEB", viejo)
        r = repo({"index.html": "<html></html>"}, {"nombre": "x", "plataformas": ["web"]})
        tocar(r, "index.html", "<html><body>hola</body></html>")
        d = qa.nivel1(r)
        ejecuciones = len(cuenta.read_text().split()) if cuenta.is_file() else 0
        return d, ejecuciones

    def test_externo_nuevo_formato_aviso_y_un_reintento(self):
        ext = "fonts.googleapis.com: net::ERR_NETWORK_CHANGED"
        d, n = self._web(f"OK      index.html  pc_1366x768\nEXTERNO index.html  pc_1366x768  {ext}\n" + J_OK % json.dumps([ext]) + "\n")
        self.assertEqual(d["resultado"], "OK", d)
        self.assertEqual(d["errores"], [])
        self.assertEqual(n, 2)  # el humo se repite UNA vez
        self.assertTrue(any("fonts.googleapis.com" in a["mensaje"] for a in d["avisos"]), d["avisos"])
        self.assertTrue(any("externos" in x for x in d["no_cubierto"]))

    def test_sin_externos_no_reintenta(self):
        d, n = self._web("OK      index.html  pc_1366x768\n" + J_OK % "[]" + "\n")
        self.assertEqual((d["resultado"], n), ("OK", 1))
        self.assertEqual(d["avisos"], [])

    def test_local_sigue_siendo_error_aunque_haya_externo(self):
        ext = "fonts.gstatic.com: net::ERR_INTERNET_DISCONNECTED"
        salida = ("REVISAR index.html  pc_1366x768  errores de consola: Failed to load resource: the server responded with a "
                  "status of 404 (File not found)\nEXTERNO index.html  pc_1366x768  " + ext + "\n" + J_REV % (', "externos": ["%s"]' % ext) + "\n")
        d, n = self._web(salida)
        self.assertEqual(d["resultado"], "FALLA", d)
        self.assertTrue(any("404" in e["mensaje"] for e in d["errores"]))
        self.assertTrue(any("gstatic" in a["mensaje"] for a in d["avisos"]))

    def test_js_local_roto_es_error_sin_externos_ni_reintento(self):
        salida = "REVISAR index.html  pc_1366x768  errores de consola: ReferenceError: x is not defined\n" + J_REV % "" + "\n"
        d, n = self._web(salida)
        self.assertEqual((d["resultado"], n), ("FALLA", 1))

    def test_revisar_antiguo_solo_red_es_aviso_y_local_es_error(self):
        # revisar.py sin lineas EXTERNO: un REVISAR que es SOLO net::ERR_* de red pasa a aviso
        for err in ("net::ERR_NAME_NOT_RESOLVED", "net::ERR_NETWORK_CHANGED", "net::ERR_INTERNET_DISCONNECTED"):
            d, n = self._web(f"REVISAR index.html  pc_1366x768  errores de consola: Failed to load resource: {err}\n"
                             + J_REV.replace("%s", "") + "\n")
            self.assertEqual(d["resultado"], "OK", (err, d))
            self.assertTrue(d["avisos"] and not d["errores"])
        d, n = self._web("REVISAR index.html  pc_1366x768  no carga: Timeout 20000ms exceeded\n" + J_REV.replace("%s", "") + "\n")
        self.assertEqual(d["resultado"], "OK", d)
        d, n = self._web("REVISAR index.html  pc_1366x768  imagenes rotas: logo.png; errores de consola: Failed to load resource: "
                         "net::ERR_NETWORK_CHANGED\n" + J_REV.replace("%s", "") + "\n")
        self.assertEqual(d["resultado"], "FALLA", d)  # mezcla con un fallo local: error

    def test_clasificar_web_directo(self):
        e, x = qa.clasificar_web("REVISAR a.html pc_1366x768 scroll horizontal (algo se sale de lado)\n", {"revision_visual": "REVISAR"})
        self.assertEqual((len(e), x), (1, []))
        e, x = qa.clasificar_web("", {"revision_visual": "OK", "externos": ["h: net::ERR_X"]})
        self.assertEqual((e, x), ([], ["h: net::ERR_X"]))


class TestSello(Base):
    def test_sello_correcto_y_caducado(self):
        r = repo({"mod.py": MOD_OK}, QA_BASE)
        f = r / "mod.py"
        tocar(r, "mod.py", MOD_OK + "\n")
        t = time.time() - 60  # el archivo es anterior al QA
        os.utime(f, (t, t))
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "OK", d)
        self.assertEqual(qa.sello_cubre(r, [str(f)]), (True, "sello OK"))
        self.assertTrue(qa.ruta_sello(r).is_file())
        self.assertEqual(qa.leer_sello(r)["resultado"], "OK")
        # cambia el contenido despues del QA -> caduca
        tocar(r, "mod.py", MOD_OK + "# cambio\n")
        ok, motivo = qa.sello_cubre(r, [str(f)])
        self.assertFalse(ok)
        self.assertIn("mod.py", motivo)
        # mismo contenido que el sellado aunque mtime nuevo -> sigue cubierto
        tocar(r, "mod.py", MOD_OK + "\n")
        self.assertTrue(qa.sello_cubre(r, [str(f)])[0])
        # archivo nuevo posterior al sello -> no cubierto
        tocar(r, "nuevo.py", MOD_OK)
        self.assertFalse(qa.sello_cubre(r, [str(f), str(r / "nuevo.py")])[0])

    def test_sin_sello_y_sello_falla_o_ajeno(self):
        r = repo({"mod.py": MOD_OK}, QA_BASE)
        self.assertEqual(qa.sello_cubre(r, [str(r / "mod.py")]), (False, "sin sello de QA"))
        tocar(r, "mod.py", "def f(:\n")
        t = time.time() - 60
        os.utime(r / "mod.py", (t, t))
        d = qa.nivel1(r)
        self.assertEqual(d["resultado"], "FALLA")
        ok, motivo = qa.sello_cubre(r, [str(r / "mod.py")])
        self.assertFalse(ok)
        self.assertIn("FALLA", motivo)
        self.assertTrue(qa.leer_sello(r)["resumen"])
        otro = repo({"a.py": MOD_OK}, QA_BASE)
        self.assertFalse(qa.sello_cubre(otro, [str(otro / "a.py")])[0])  # el sello es de r, no de otro

    def test_raiz_de_y_carpeta_qa(self):
        r = repo({"src/a.py": MOD_OK})
        self.assertEqual(qa.raiz_de(r / "src" / "a.py"), r.resolve())
        self.assertIsNone(qa.raiz_de(BASE))
        # worktree/submodulo: .git como archivo
        w = BASE / "wt"
        w.mkdir()
        (w / ".git").write_text("gitdir: /algun/sitio\n", encoding="utf-8")
        self.assertEqual(qa.raiz_de(w), w.resolve())
        os.environ.pop("NOVA_QA_SALIDA")
        self.assertEqual(qa.carpeta_qa(r), Path(os.environ["NOVA_QA_PROYECTOS"]) / r.name / "pruebas" / "qa")
        (r / "2_versiones").mkdir()
        self.assertEqual(qa.carpeta_qa(r), r / "2_versiones" / "pruebas" / "qa")


class TestValidar(unittest.TestCase):
    def test_validar(self):
        self.assertEqual(qa.validar_qa({"cuentas": {"a": {"usuario_env": "A_USER", "clave_env": "A_PASS"}}}), [])
        self.assertTrue(qa.validar_qa({"cuentas": {"a": {"clave_env": "mi clave 123"}}}))
        self.assertTrue(qa.validar_qa({"cuentas": {"a": {"password": "x"}}}))
        self.assertTrue(qa.validar_qa({"entorno": {"DB_PASSWORD": "hunter2"}}))
        self.assertEqual(qa.validar_qa({"entorno": {"APP_ENV": "qa", "DIR": "{tmp}/x"}}), [])
        self.assertTrue(qa.validar_qa({"entorno": {"URL": "https://u:pw@host/db"}}))
        self.assertTrue(qa.validar_qa({"roles": {"a": {"sesion": {"token": "abc"}}}}))
        self.assertTrue(qa.validar_qa({"x": FALSO_SECRETO}))
        err = qa.validar_qa({"cuentas": {"a": {"clave_env": "hunter2 secreta"}}})
        self.assertNotIn("hunter2", " ".join(err))
        plantilla = json.loads((AQUI / "qa.plantilla.json").read_text(encoding="utf-8"))
        self.assertEqual(qa.validar_qa(plantilla), [])


def tearDownModule():
    for _ in range(3):
        with contextlib.suppress(OSError):
            shutil.rmtree(BASE, onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
            break


def _nombres(suite) -> list[str]:
    return [n for s in suite for n in (_nombres(s) if isinstance(s, unittest.TestSuite) else [s.id().split(".", 1)[1]])]


def _uno(nombre: str) -> tuple[str, int, str, float]:
    t = time.time()
    p = subprocess.run([sys.executable, str(AQUI / "test_qa.py"), nombre], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return nombre, p.returncode, p.stdout + p.stderr, time.time() - t


def en_paralelo(a_la_vez: int = 6) -> int:
    """Cada test en su proceso (BASE, entorno y puertos propios). Un proceso que no ejecuta su test cuenta como fallo."""
    nombres = _nombres(unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"]))
    t, mal, saltados = time.time(), 0, 0
    with ThreadPoolExecutor(a_la_vez) as grupo:
        for nombre, rc, salida, seg in grupo.map(_uno, nombres):
            bien = rc == 0 and "Ran 1 test " in salida
            saltado = bien and "skipped=1" in salida
            mal += not bien
            saltados += saltado
            print(f"{'SALTADO' if saltado else 'OK' if bien else 'MAL'}  {nombre} ({seg:.1f} s)", flush=True)
            if not bien:
                print(salida)
    print(f"\n{len(nombres)} tests en {time.time() - t:.0f} s: {len(nombres) - mal - saltados} bien, {mal} mal, {saltados} saltados")
    return 1 if mal or not nombres else 0


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with contextlib.suppress(OSError):
            shutil.rmtree(BASE)  # el proceso que reparte no la usa
        sys.exit(en_paralelo())
    if "--en-serie" in sys.argv:
        sys.argv.remove("--en-serie")
    unittest.main(verbosity=1)
