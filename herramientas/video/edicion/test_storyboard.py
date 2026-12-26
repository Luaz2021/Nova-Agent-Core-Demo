"""Tests de storyboard_planos: python -m unittest test_storyboard -v (necesita ffmpeg; el render se salta sin melt)."""
import contextlib
import copy
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kdenlive_mlt  # noqa: E402
import storyboard_planos as sp  # noqa: E402
from _comun import ff, melt, sonda  # noqa: E402

EJEMPLO = Path(__file__).resolve().parent / "ejemplos" / "guion_planos_ejemplo.json"


def clip_prueba(ruta, seg):
    ff("-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=%s" % seg,
       "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=%s" % seg,
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(ruta))
    return ruta


def cli(*args):
    """Ejecuta main() capturando salida; devuelve (codigo, stdout, stderr)."""
    o, e = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(o), contextlib.redirect_stderr(e):
        try:
            cod = sp.main(list(args))
        except SystemExit as s:
            cod = s.code if isinstance(s.code, int) else 1
            if isinstance(s.code, str):
                e.write(s.code)
    return cod, o.getvalue(), e.getvalue()


class Base(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="t_storyboard_"))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.guion = json.loads(EJEMPLO.read_text(encoding="utf-8"))


class TestValidacion(Base):
    def test_ejemplo_valido(self):
        self.assertEqual(sp.validar_guion(self.guion), [])

    def test_falta_clave_y_campo(self):
        g = copy.deepcopy(self.guion)
        del g["biblia_personaje"]
        del g["planos"][1]["luz"]
        e = " ".join(sp.validar_guion(g))
        self.assertIn("biblia_personaje", e)
        self.assertIn("Plano #2: falta 'luz'", e)

    def test_duracion_id_y_formato(self):
        g = copy.deepcopy(self.guion)
        g["formato"] = "vertical"
        g["planos"][0]["duracion_s"] = 0
        g["planos"][1]["id"] = g["planos"][0]["id"]
        e = " ".join(sp.validar_guion(g))
        self.assertIn("formato", e)
        self.assertIn("duracion_s", e)
        self.assertIn("repetido", e)

    def test_id_con_ruta(self):
        g = copy.deepcopy(self.guion)
        g["planos"][0]["id"] = "../malo"
        self.assertIn("solo admite", " ".join(sp.validar_guion(g)))

    def test_planos_vacios(self):
        g = copy.deepcopy(self.guion)
        g["planos"] = []
        self.assertTrue(sp.validar_guion(g))

    def test_cli_guion_invalido_sale_1(self):
        g = copy.deepcopy(self.guion)
        g["planos"][0]["duracion_s"] = "x"
        ruta = self.d / "g.json"
        ruta.write_text(json.dumps(g), encoding="utf-8")
        cod, _, err = cli("planificar", "--guion", str(ruta), "--salida", str(self.d / "o"))
        self.assertEqual(cod, 1)
        self.assertIn("duracion_s", err)

    def test_dimensiones(self):
        self.assertEqual(sp.dimensiones("16:9"), (1280, 720))
        self.assertEqual(sp.dimensiones("9:16"), (720, 1280))
        self.assertEqual(sp.dimensiones("1:1"), (1280, 1280))


class TestPlanificar(Base):
    def test_salidas(self):
        cod, out, _ = cli("planificar", "--guion", str(EJEMPLO), "--salida", str(self.d / "p"))
        self.assertEqual(cod, 0)
        self.assertIn("2 planos", out)
        p = self.d / "p"
        md = (p / "lista_planos.md").read_text(encoding="utf-8")
        for pl in self.guion["planos"]:
            self.assertIn(pl["id"], md)
        # la biblia de personaje se repite en cada prompt
        self.assertEqual(md.count(self.guion["biblia_personaje"]), 1 + 2)
        pj = json.loads((p / "planos.json").read_text(encoding="utf-8"))
        self.assertEqual(len(pj["planos"]), 2)
        self.assertEqual(pj["planos"][0]["seed"], 1037)
        self.assertEqual(pj["planos"][1]["seed"], 1074)  # por defecto 1000 + n*37
        self.assertAlmostEqual(pj["duracion_total_s"], 7.5)
        self.assertIn(self.guion["biblia_personaje"], pj["planos"][1]["prompt"])
        self.assertTrue((p / "clips").is_dir())

    def test_clips_kdenlive_parseable(self):
        sp.planificar(self.guion, self.d / "p")
        lin = (self.d / "p" / "clips_kdenlive.txt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lin), 2)
        ruta, desde, hasta = kdenlive_mlt.parsear_clip(lin[1])
        self.assertEqual(Path(ruta), (self.d / "p" / "clips" / "P02_Detalle_Accion.mp4").resolve())
        self.assertEqual((desde, hasta), (0.0, 3.5))
        self.assertEqual(kdenlive_mlt.parsear_clip(lin[0])[2], 4.0)

    def test_archivo_propio(self):
        self.guion["planos"][0]["archivo"] = "toma_final.mp4"
        sp.planificar(self.guion, self.d / "p")
        lin = (self.d / "p" / "clips_kdenlive.txt").read_text(encoding="utf-8").splitlines()
        self.assertIn("toma_final.mp4@0-4", lin[0])


class TestMontar(Base):
    def test_faltan_clips(self):
        (self.d / "c").mkdir()
        clip_prueba(self.d / "c" / "P01_Establecimiento.mp4", 2)
        cod, _, err = cli("montar", "--guion", str(EJEMPLO), "--clips", str(self.d / "c"),
                          "--proyecto", str(self.d / "x.mlt"))
        self.assertEqual(cod, 2)
        self.assertIn("P02_Detalle_Accion", err)
        self.assertNotIn("P01_Establecimiento", err)
        self.assertFalse((self.d / "x.mlt").exists())

    def test_punta_a_punta(self):
        c = self.d / "c"
        c.mkdir()
        clip_prueba(c / "P01_Establecimiento.mp4", 3)   # el guion pide 4 s: se usa la real
        clip_prueba(c / "P02_Detalle_Accion.mp4", 5)    # el guion pide 3.5 s: se recorta
        avisos = []
        r = sp.montar(self.guion, c, self.d / "p.mlt", edl=self.d / "p.edl", aviso=avisos.append)
        self.assertEqual(len(avisos), 1)
        self.assertIn("P01_Establecimiento", avisos[0])
        self.assertAlmostEqual(r["duracion"], 3 + 3.5, delta=0.2)
        xml = (self.d / "p.mlt").read_text(encoding="utf-8")
        self.assertIn('width="720" height="1280"', xml)
        self.assertEqual(xml.count("<entry "), 2)
        edl = (self.d / "p.edl").read_text(encoding="utf-8")
        self.assertIn("P02_Detalle_Accion.mp4", edl)

    def test_fundido(self):
        c = self.d / "c"
        c.mkdir()
        clip_prueba(c / "P01_Establecimiento.mp4", 4)
        clip_prueba(c / "P02_Detalle_Accion.mp4", 4)
        r = sp.montar(self.guion, c, self.d / "f.mlt", fundido=1.0)
        self.assertAlmostEqual(r["duracion"], 4 + 3.5 - 1, delta=0.2)

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_render_melt(self):
        c = self.d / "c"
        c.mkdir()
        clip_prueba(c / "P01_Establecimiento.mp4", 2)
        clip_prueba(c / "P02_Detalle_Accion.mp4", 3)
        cod, out, err = cli("montar", "--guion", str(EJEMPLO), "--clips", str(c), "--proyecto", str(self.d / "r.mlt"),
                            "--render", str(self.d / "r.mp4"))
        self.assertEqual(cod, 0, err)
        self.assertAlmostEqual(sonda(str(self.d / "r.mp4"))["duracion"], 2 + 3, delta=0.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
