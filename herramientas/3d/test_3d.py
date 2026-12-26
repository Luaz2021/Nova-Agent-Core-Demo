"""Tests de herramientas 3D (polyhaven_cli, blender_gn_builder). Sin red por defecto.

  <PYTHON> -I test_3d.py            (o: python -I -m unittest test_3d -v)
  $env:NOVA_TEST_RED='1'  -> activa la busqueda real contra api.polyhaven.com
El test que abre Blender (sin ventana) solo corre con NOVA_TEST_BLENDER=1.
"""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent


def _cargar(nombre):
    spec = importlib.util.spec_from_file_location(nombre, AQUI / f"{nombre}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ph = _cargar("polyhaven_cli")
gn = _cargar("blender_gn_builder")


class RespFalsa:
    """Imita la respuesta de urlopen (context manager con read(n))."""

    def __init__(self, datos: bytes):
        self._b = io.BytesIO(datos)

    def read(self, n=-1):
        return self._b.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _args(**kw):
    base = dict(asset_id="x", tipo="hdris", res="1k", formato="", salida="", incluir_dependencias=False,
                saltar_existentes=False)
    base.update(kw)
    return type("A", (), base)()


FILES_TEX = {
    "blend": {"1k": {"blend": {
        "url": "https://dl.polyhaven.org/file/ph-assets/Textures/blend/1k/wood/wood_1k.blend",
        "include": {"textures/wood_diff_1k.jpg": {"url": "https://dl.polyhaven.org/a.jpg"}},
    }}},
}


class TestRutas(unittest.TestCase):
    def test_asset_id_invalido(self):
        for malo in ("../x", "a/b", "a b", "", "x;rm", "a\\b", "ñ"):
            with self.assertRaises(SystemExit, msg=malo):
                ph._validar_asset_id(malo)
        self.assertEqual(ph._validar_asset_id("studio_small_09"), "studio_small_09")
        self.assertEqual(ph._validar_asset_id("Wood-Table_01"), "Wood-Table_01")

    def test_rutas_maliciosas_rechazadas(self):
        with tempfile.TemporaryDirectory() as t:
            carpeta = Path(t) / "asset"
            for malo in ("../fuera.txt", "a/../../fuera.txt", "..\\fuera.txt", "/etc/passwd",
                         "C:\\Windows\\x.dll", "C:x", "\\\\srv\\share\\x", "", "."):
                with self.assertRaises(SystemExit, msg=malo):
                    ph._ruta_segura(carpeta, malo)

    def test_ruta_valida(self):
        with tempfile.TemporaryDirectory() as t:
            carpeta = Path(t) / "asset"
            r = ph._ruta_segura(carpeta, "textures/a.jpg")
            self.assertTrue(r.is_relative_to(carpeta.resolve()))

    def test_descargar_rechaza_include_malicioso_sin_bajar_nada(self):
        files = {"blend": {"1k": {"blend": {"url": "https://dl.polyhaven.org/p/x.blend",
                                            "include": {"../../evil.txt": {"url": "https://dl.polyhaven.org/e"}}}}}}
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(ph, "_get_json", return_value=files), \
                mock.patch.object(ph.urllib.request, "urlopen") as uo:
            with self.assertRaises(SystemExit):
                ph.cmd_descargar(_args(asset_id="x", tipo="textures", formato="blend", salida=t,
                                       incluir_dependencias=True))
            uo.assert_not_called()
            self.assertFalse((Path(t).parent / "evil.txt").exists())

    def test_url_no_https_rechazada(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(SystemExit):
                ph._descargar_archivo("http://x/y", Path(t) / "y")
            with self.assertRaises(SystemExit):
                ph._descargar_archivo("file:///c:/windows/win.ini", Path(t) / "y")

    def test_asset_id_invalido_en_comando(self):
        with mock.patch.object(ph, "_get_json") as gj:
            with self.assertRaises(SystemExit):
                ph.cmd_descargar(_args(asset_id="../x", salida="."))
            gj.assert_not_called()


class TestDescarga(unittest.TestCase):
    def test_descarga_por_bloques_y_part(self):
        datos = os.urandom(ph.TAM_BLOQUE * 2 + 123)
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(ph.urllib.request, "urlopen", return_value=RespFalsa(datos)):
            dest = Path(t) / "sub" / "f.bin"
            n = ph._descargar_archivo("https://dl.polyhaven.org/f.bin", dest)
            self.assertEqual(n, len(datos))
            self.assertEqual(dest.read_bytes(), datos)
            self.assertFalse(dest.with_name("f.bin.part").exists())

    def test_errores_de_red_con_mensaje(self):
        import urllib.error
        casos = [urllib.error.HTTPError("u", 404, "nf", {}, None), urllib.error.URLError("sin dns"),
                 TimeoutError("t")]
        for exc in casos:
            with tempfile.TemporaryDirectory() as t, \
                    mock.patch.object(ph.urllib.request, "urlopen", side_effect=exc):
                with self.assertRaises(SystemExit) as cm:
                    ph._descargar_archivo("https://dl.polyhaven.org/f", Path(t) / "f")
                self.assertIn("[error]", str(cm.exception))
                self.assertFalse((Path(t) / "f.part").exists())

    def test_saltar_existentes(self):
        files = FILES_TEX
        with tempfile.TemporaryDirectory() as t:
            destino = Path(t) / "x" / "wood_1k.blend"
            destino.parent.mkdir(parents=True)
            destino.write_bytes(b"ya")
            with mock.patch.object(ph, "_get_json", return_value=files), \
                    mock.patch.object(ph.urllib.request, "urlopen") as uo, redirect_stdout(io.StringIO()):
                ph.cmd_descargar(_args(asset_id="x", tipo="textures", formato="blend", salida=t,
                                       saltar_existentes=True))
                uo.assert_not_called()


class TestSeleccionUrl(unittest.TestCase):
    def test_hdris(self):
        files = {"hdri": {"1k": {"hdr": {"url": "https://dl/x_1k.hdr", "include": {}}}}}
        self.assertEqual(ph._extraer_descarga(files, "hdris", "1k", "hdr")[0], "https://dl/x_1k.hdr")
        with self.assertRaises(SystemExit):
            ph._extraer_descarga(files, "hdris", "8k", "hdr")

    def test_textures_y_models(self):
        url, inc = ph._extraer_descarga(FILES_TEX, "textures", "1k", "blend")
        self.assertTrue(url.endswith("wood_1k.blend"))
        self.assertIn("textures/wood_diff_1k.jpg", inc)
        files = {"gltf": {"2k": {"gltf": {"url": "https://dl/m.gltf", "include": {}}}}}
        self.assertEqual(ph._extraer_descarga(files, "models", "2k", "gltf")[0], "https://dl/m.gltf")
        with self.assertRaises(SystemExit):
            ph._extraer_descarga(files, "models", "1k", "gltf")

    def test_user_agent_sin_datos_personales(self):
        self.assertTrue(ph.USER_AGENT.startswith("Nova-PolyHaven-CLI/1.1"))
        self.assertNotIn("contacto", ph.USER_AGENT)


class TestGrafo(unittest.TestCase):
    def test_ejemplo_valido(self):
        spec = json.loads((AQUI / "ejemplos" / "gn_pedestal_parametrico.json").read_text(encoding="utf-8"))
        self.assertEqual(gn.validar_grafo(spec), [])
        codigo = gn.generar_bpy(spec)
        compile(codigo, "gn", "exec")
        self.assertIn("_enlace('cilindro', 'Mesh', 'subir', 'Geometry')", codigo)

    def test_errores(self):
        self.assertTrue(gn.validar_grafo({}))
        spec = {"nombre_grupo": "g", "nodos": [{"id": "a", "tipo": "T"}, {"id": "a", "tipo": "T"}, {"tipo": "T"}],
                "enlaces": [["a", "o", "zz", "i"], ["a", "o"]]}
        e = " ".join(gn.validar_grafo(spec))
        for frag in ("duplicado", "sin 'id'", "zz", "debe tener"):
            self.assertIn(frag, e)


@unittest.skipUnless(os.environ.get("NOVA_TEST_RED") == "1", "red desactivada (NOVA_TEST_RED=1 para activarla)")
class TestRed(unittest.TestCase):
    def test_busqueda_real(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            ph.cmd_buscar(type("A", (), dict(tipo="hdris", categoria="", query="studio_small", limite=5, json=False))())
        self.assertIn("studio_small", buf.getvalue())


@unittest.skipUnless(os.environ.get("NOVA_TEST_BLENDER") == "1" and gn.buscar_blender(), "abre Blender: solo con NOVA_TEST_BLENDER=1")
class TestBlender(unittest.TestCase):
    def _run(self, spec_path):
        return subprocess.run([sys.executable, "-I", str(AQUI / "blender_gn_builder.py"), "--entrada",
                               str(spec_path), "--verificar-blender"], capture_output=True, text=True, timeout=240)

    def test_verificar_ejemplo(self):
        r = self._run(AQUI / "ejemplos" / "gn_pedestal_parametrico.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[verificado] nodos=4 enlaces=2 verts=96", r.stdout)

    def test_verificar_falla_con_nodo_inexistente(self):
        spec = {"nombre_grupo": "G", "nodos": [{"id": "a", "tipo": "NodoQueNoExiste"}]}
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "mal.json"
            p.write_text(json.dumps(spec), encoding="utf-8")
            r = self._run(p)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("NodoQueNoExiste", r.stdout)

    def test_verificar_falla_con_socket_inexistente(self):
        spec = json.loads((AQUI / "ejemplos" / "gn_pedestal_parametrico.json").read_text(encoding="utf-8"))
        spec["nodos"][1]["inputs"]["Inexistente"] = 1
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "mal.json"
            p.write_text(json.dumps(spec), encoding="utf-8")
            r = self._run(p)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Inexistente", r.stdout)


class TestBuscarBlender(unittest.TestCase):
    def test_manda_la_variable(self):
        with mock.patch.dict(os.environ, {"NOVA_BLENDER": "/opt/blender/blender"}):
            self.assertEqual(gn.buscar_blender(), "/opt/blender/blender")

    def test_carpetas_normales_y_version_mas_alta(self):
        casos = {"win32": "Blender Foundation/Blender {}/blender.exe", "darwin": "Applications/Blender {}.app/Contents/MacOS/Blender"}
        for sistema, plantilla in casos.items():
            with self.subTest(sistema), tempfile.TemporaryDirectory() as tmp:
                for v in ("4.5", "5.10", "5.2"):
                    p = Path(tmp) / plantilla.format(v)
                    p.parent.mkdir(parents=True)
                    p.write_text("", encoding="utf-8")
                entorno = {"NOVA_BLENDER": "", "ProgramFiles": tmp}
                with mock.patch.dict(os.environ, entorno), mock.patch.object(gn.sys, "platform", sistema), \
                        mock.patch.object(gn.shutil, "which", return_value=None), mock.patch.object(gn.Path, "home", return_value=Path(tmp)):
                    self.assertIn("Blender 5.10", gn.buscar_blender())

    def test_sin_blender_lo_dice(self):
        with mock.patch.object(gn, "buscar_blender", return_value=""):
            self.assertEqual(gn.verificar_en_blender("", "", None), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
