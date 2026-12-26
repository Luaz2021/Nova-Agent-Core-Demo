"""Tests de reel_rapido: python -m unittest test_reel_rapido (necesita ffmpeg; los de render, melt). Whisper no se carga."""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kdenlive_mlt as k  # noqa: E402
import proyecto_kdenlive as pk  # noqa: E402
import reel_rapido as r  # noqa: E402
import signos_es as s_es  # noqa: E402
from _comun import ff, melt, sonda  # noqa: E402

SR = 22050


def bateria(ruta, bpm, desfase=0.0, dur=20, platillo=0.15):
    """Bombo en cada pulso y platillo a contratiempo."""
    rng, n = np.random.default_rng(1), int(SR * dur)
    x = 0.02 * rng.standard_normal(n)
    t = desfase
    while t < dur - 0.4:
        a, m = int(t * SR), int(.12 * SR)
        e = np.arange(m) / SR
        x[a:a + m] += 0.7 * np.exp(-e / .03) * np.sin(2 * np.pi * 60 * e)
        h, q = int((t + 30 / bpm) * SR), int(.03 * SR)
        x[h:h + q] += platillo * rng.standard_normal(q)
        t += 60 / bpm
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 30000).astype("<i2").tobytes())
    return str(ruta)


def volumen(mp4, desde, dur, filtro=""):
    t = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(desde), "-t", str(dur), "-i", str(mp4), "-vn", "-af", filtro + "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    return float(re.search(r"mean_volume: (-?[\d.]+|-inf) dB", t).group(1))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp(prefix="t_reel_"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)


class TestRitmo(Base):
    def test_bpm_y_primer_pulso(self):
        for bpm, des in ((90, .2), (104, .37), (128, .11), (140, .3)):
            b, primer, conf, _ = r.detectar_ritmo(bateria(self.d / "r.wav", bpm, des))
            self.assertAlmostEqual(b, bpm, delta=0.3)
            paso = 60.0 / bpm
            error = (primer - des + paso / 2) % paso - paso / 2
            self.assertLess(abs(error), 0.03, "bpm %s: el pulso va en el bombo, no en el platillo" % bpm)
            self.assertGreater(conf, 0.5)

    def test_sin_pulso(self):
        ff("-f", "lavfi", "-i", "anoisesrc=d=12:c=pink:a=0.3:seed=3", str(self.d / "ruido.wav"))
        self.assertIsNone(r.detectar_ritmo(self.d / "ruido.wav")[0])
        ff("-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", "8", str(self.d / "nada.wav"))
        self.assertIsNone(r.detectar_ritmo(self.d / "nada.wav")[0])


def ficha(nombre, dur, foto=False, **x):
    return dict(dict(nombre=nombre, ruta=nombre, foto=foto, dur=1e9 if foto else dur, usados=[], nota=np.ones(400), fps=4.0,
                     relleno=None, foco=50.0), **x)


class TestPlan(unittest.TestCase):
    def largo(self, planos, f=0.0):
        return sum(p["hasta"] - p["desde"] for p in planos) - f * (len(planos) - 1)

    def test_dura_lo_pedido_y_usa_todos(self):
        fs = [ficha("a", 6), ficha("b", 8), ficha("c", 0, True)]
        planos, av = r.planificar(fs, 15, 0.5)
        self.assertAlmostEqual(self.largo(planos), 15)
        self.assertEqual([p["ficha"]["nombre"] for p in planos[:3]], ["a", "b", "c"])
        self.assertEqual(av, [])
        for f in fs:  # nunca el mismo trozo dos veces
            u = sorted(x for x in f["usados"])
            if not f["foto"]:
                self.assertTrue(all(u[i][1] <= u[i + 1][0] + 1e-6 for i in range(len(u) - 1)))

    def test_muchos_clips_acorta_planos(self):
        planos, _ = r.planificar([ficha(str(i), 6) for i in range(10)], 10, 0.5)
        self.assertEqual(len({p["ficha"]["nombre"] for p in planos}), 10)
        self.assertAlmostEqual(self.largo(planos), 10)

    def test_un_pulso_de_menos_no_parte_los_planos(self):
        planos, _ = r.planificar([ficha(str(i), 6) for i in range(5)], 9.5, 0.5)
        self.assertEqual([round(p["hasta"] - p["desde"], 2) for p in planos], [2, 2, 2, 2, 1.5])

    def test_demasiados_clips_avisa(self):
        planos, av = r.planificar([ficha(str(i), 6) for i in range(40)], 10, 0.5)
        self.assertAlmostEqual(self.largo(planos), 10)
        self.assertTrue(any("se queda fuera" in a for a in av))

    def test_poco_material_avisa(self):
        planos, av = r.planificar([ficha("a", 3)], 20, 0.5)
        self.assertLessEqual(self.largo(planos), 3)
        self.assertTrue(any("mas corto" in a for a in av))

    def test_quien_habla_entra_entero_y_en_su_sitio(self):
        fs = [ficha("a", 6), ficha("habla", 9, habla=(1.0, 6.2)), ficha("c", 6)]
        planos, _ = r.planificar(fs, 12, 0.5)
        self.assertEqual([p["ficha"]["nombre"] for p in planos[:3]], ["a", "habla", "c"])
        self.assertEqual(planos[1]["desde"], 1.0)
        self.assertGreaterEqual(planos[1]["hasta"], 6.2)
        self.assertAlmostEqual(self.largo(planos), 12)

    def test_fundido_no_cambia_la_duracion(self):
        planos, _ = r.planificar([ficha("a", 9), ficha("b", 9), ficha("c", 9)], 12, 0.5, fundido=0.4)
        self.assertAlmostEqual(self.largo(planos, 0.4), 12, places=5)

    def test_cuadrar_no_acumula_redondeo(self):
        pulso = 60 / 104.0
        planos = [dict(ficha=ficha("a", 100), desde=1.013, hasta=1.013 + 2 * pulso) for _ in range(20)]
        r.cuadrar(planos, 30)
        t = 0
        for i, p in enumerate(planos, 1):
            t += round((p["hasta"] - p["desde"]) * 30)
            self.assertLessEqual(abs(t / 30.0 - i * 2 * pulso), 1 / 59.0)

    def test_foco_y_bandas(self):
        g = np.full((4, 54, 96), 60, np.float32)
        g[:, 20:34, 56:68] = np.random.default_rng(0).uniform(0, 255, (14, 12))
        foco, cabe = r.foco_vertical(g, 1080, 1920, 1920, 1080)
        self.assertTrue(50 <= foco <= 75, foco)
        self.assertGreater(cabe, 0.9)
        self.assertIsNone(r.barras_incrustadas(g))
        g[:, :6], g[:, -6:] = 0, 0
        self.assertAlmostEqual(r.barras_incrustadas(g)[0], 6 / 54.0)


class TestSubtitulos(Base):
    P = [dict(ini=i * .3, fin=i * .3 + .25, texto=t) for i, t in enumerate("Un buen café no empieza en la taza. Empieza en la planta, {mucho} antes".split())]

    def test_trocear(self):
        s = r.trocear(self.P)
        self.assertEqual(s[0][2], "Un buen café no empieza en la taza.")
        self.assertTrue(all(len(x[2]) <= 36 for x in s))
        self.assertTrue(all(s[i][1] <= s[i + 1][0] + 1e-6 for i in range(len(s) - 1)))
        self.assertEqual(" ".join(x[2] for x in s).split(), [w["texto"] for w in self.P])

    def test_trocear_sin_palabras_sueltas(self):
        frase = "te apetece uno, te esperamos en la barra. se tuesta despacio, se muele al momento y cae así, sin prisa."
        pal = [dict(ini=i * .3, fin=i * .3 + .28, texto=t) for i, t in enumerate(frase.split())]
        for _, _, t in r.trocear(pal):
            self.assertGreater(len(t.split()), 1, t)
            self.assertNotIn(t.split()[-1], ("la", "al", "se", "en"), t)

    def test_audio_que_empieza_tarde_no_adelanta_subtitulos(self):
        import transcribir_palabras as tp
        v = self.d / "tarde.mp4"
        ff("-f", "lavfi", "-i", "color=c=red:s=64x64:r=30:d=4", "-itsoffset", "1", "-f", "lavfi", "-i", "sine=frequency=500:duration=2",
           "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(v))
        x = np.frombuffer(tp.leer_audio(str(v)), np.float32)
        self.assertLess(np.abs(x[:14000]).max(), 0.01)
        self.assertGreater(np.abs(x[20000:30000]).max(), 0.05)

    def test_srt_ida_y_vuelta(self):
        s = r.trocear(self.P)
        r.escribir_srt(self.d / "s.srt", s)
        for (a, b, t), (c, e, u) in zip(s, r.leer_srt(self.d / "s.srt")):
            self.assertEqual(t, u)
            self.assertAlmostEqual(a, c, places=2)
            self.assertAlmostEqual(b, e, places=2)
        (self.d / "malo.srt").write_text("hola", encoding="utf-8")
        with self.assertRaises(r.Aviso):
            r.leer_srt(self.d / "malo.srt")

    def test_ass_en_zona_segura(self):
        r.escribir_ass(self.d / "s.ass", r.trocear(self.P), 1080, 1920)
        t = (self.d / "s.ass").read_text(encoding="utf-8")
        est = re.search(r"\nStyle: (.+)", t).group(1).split(",")
        self.assertGreaterEqual(int(est[2]), 70)                 # grandes
        self.assertGreaterEqual(int(est[21]), 1920 * 0.2)        # por encima de los botones de la app
        self.assertNotIn("{mucho}", t)                           # las llaves serian ordenes de estilo


def pal(frase, paso=.3):
    return [dict(ini=i * paso, fin=i * paso + .25, texto=t) for i, t in enumerate(frase.split())]


class TestSignos(unittest.TestCase):
    def abre(self, frase):
        return " ".join(w["texto"] for w in s_es.abrir_signos(pal(frase)))

    def test_repone_en_su_sitio(self):
        for quiero in ("¿Te apetece uno? Te esperamos en la barra.", "Oye, ¿vienes mañana?", "Si tienes hambre, ¿por qué no vienes a vernos?",
                       "El café está bueno, ¿verdad?", "Tengo hambre, ¿qué hay de comer?", "Hola Marta, ¿cómo estás?", "Hoy abrimos. ¡Qué bien!",
                       "¿Y a quién le importa?", "¿El Sr. López viene hoy?", "¿Quieres café, té o zumo?", "Cuando llegues, me avisas, ¿vale?",
                       "Cuesta 3.5 euros, ¿no?", "Me dijo: \"¿Vienes?\"", "No sé, ¿vienes?", "¡Mira qué bonito! ¿Te gusta?", "¡¿De verdad?! Sí."):
            self.assertEqual(self.abre(re.sub("[¿¡]", "", quiero)), quiero)

    def test_no_inventa_ni_duplica(self):
        for t in ("No sé qué hacer con tanto pan. Me gusta cómo huele.", "Te apetece uno, te esperamos en la barra.", "¿Vienes? Claro.",
                  "Oye, ¿sabes cuánto cuesta?", "Cuando quieras, aquí estamos.", "Dime qué quieres."):
            self.assertEqual(self.abre(t), t)
        self.assertEqual(s_es.abrir_signos([]), [])

    def test_no_cambia_tiempos_ni_el_original(self):
        p = pal("Vienes mañana?")
        q = s_es.abrir_signos(p)
        self.assertEqual([(w["ini"], w["fin"]) for w in p], [(w["ini"], w["fin"]) for w in q])
        self.assertEqual(p[0]["texto"], "Vienes")

    def test_pausa_larga_separa_frases(self):
        p = pal("Hola a todos Quieres café?")
        for w in p[3:]:
            w["ini"], w["fin"] = w["ini"] + 2, w["fin"] + 2
        self.assertEqual(s_es.abrir_signos(p)[3]["texto"], "¿Quieres")

    def test_duda_avisa_sin_tocar(self):
        self.assertEqual(s_es.dudas(pal("Sin prisa. Te apetece uno, te esperamos en la barra.")), ["Te apetece uno"])
        self.assertEqual(s_es.dudas(pal("Un buen café empieza en la planta. ¿Te apetece uno? No sé qué hacer.")), [])


class TestKdenliveNuevo(unittest.TestCase):
    def test_nivel_bajo_voz(self):
        n = dict(p.split("=") for p in k.nivel_bajo_voz([(2, 3), (3.4, 5)], 300, 30, -10).split(";"))
        self.assertEqual(n["60"], "-10")
        self.assertEqual(n["150"], "-10")
        self.assertNotIn("90", n)  # el hueco de 0,4 s no sube la musica
        self.assertEqual(n["159"], "0")

    def test_la_musica_no_vuelve_a_subir_mientras_se_apaga(self):
        self.assertTrue(k.nivel_bajo_voz([(2, 9)], 300, 30, -10, apagado=60).endswith("270=-10"))
        self.assertTrue(k.nivel_bajo_voz([(2, 7)], 300, 30, -10, apagado=60).endswith("219=0"))

    def test_medio(self):
        self.assertEqual(k.separar_relleno("a.mp4#medio=40"), ("a.mp4", "medio", 40.0))
        f = k.filtros_encuadre("medio", 50, 1920, 1080, 1080, 1920)
        self.assertIn("qtblend", f)
        self.assertIn("pillar_echo", f)


class TestCarpeta(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        c = cls.c = cls.d / "material"
        c.mkdir()
        for i, col in ((1, "0xC03030"), (2, "0x30B040"), (10, "0x3040C0")):
            ff("-f", "lavfi", "-i", "color=c=%s:s=640x360:r=30:d=4,noise=alls=20:allf=t" % col, "-f", "lavfi", "-i", "sine=frequency=900:duration=4",
               "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(c / ("clip%d.mp4" % i)))
        bateria(c / "tema.wav", 120, 0.0, 14)
        ff("-f", "lavfi", "-i", "sine=frequency=1500:duration=3", str(c / "voz_en_off.wav"))
        (c / "foto.heic").write_bytes(b"x")

    def correr(self, *args, palabras=None):
        sal = io.StringIO()

        def falso(archivos, trabajo, idioma, modelo):
            return {a: (palabras or []) for a in archivos}
        with contextlib.redirect_stdout(sal), mock.patch.object(r, "transcribir", falso):
            rc = r.main([str(self.c), "--res", "270x480", *args])
        return rc, sal.getvalue()

    def plan(self, nombre):
        return json.loads((self.d / nombre / "plan.json").read_text(encoding="utf-8"))

    def test_mirar_carpeta(self):
        v, m, z, raros = r.mirar_carpeta(self.c)
        self.assertEqual([p.name for p in v], ["clip1.mp4", "clip2.mp4", "clip10.mp4"])  # orden humano
        self.assertEqual(([p.name for p in m], [p.name for p in z], [p.name for p in raros]), (["tema.wav"], ["voz_en_off.wav"], ["foto.heic"]))

    def test_subtitulos_y_color_dentro_de_los_proyectos(self):
        rc, t = self.correr("--salida", str(self.d / "dentro"), "--sin-render", "--dur", "8", "--color", "calido", "--fundido", "0.4", "--final", "2",
                            palabras=pal("Esto es una prueba. Te gusta?"))
        self.assertEqual(rc, 0, t)
        d = self.d / "dentro"
        self.assertIn("¿Te gusta?", (d / "subtitulos.srt").read_text(encoding="utf-8").replace("\n", " "))
        self.assertIn("encuadre '", t)
        mlt = ET.parse(d / "reel.mlt").getroot()
        rutas = {p.get("name"): p.text for f in mlt.iter("filter") for p in f if (p.get("name") or "").startswith("av.file")}
        self.assertEqual({Path(x).name for x in rutas.values()}, {"color.cube", "reel.kdenlive.ass"})
        self.assertTrue(all(Path(x).exists() for x in rutas.values()))
        kd = ET.parse(d / "reel.kdenlive").getroot()
        sec = next(x for x in kd.iter("tractor") if x.find("property[@name='kdenlive:uuid']") is not None)
        self.assertIn("reel.kdenlive.ass", sec.find("property[@name='kdenlive:sequenceproperties.subtitlesList']").text)
        self.assertEqual([f.find("property[@name='mlt_service']").text for f in sec.findall("filter")], ["avfilter.lut3d", "avfilter.subtitles"])
        doc = next(p.text for p in kd.iter("property") if p.get("name") == "kdenlive:docproperties.uuid")
        self.assertEqual(doc, sec.get("id"))  # si no coinciden, Kdenlive no carga los subtitulos
        pistas = [p.text for p in kd.iter("property") if p.get("name") == "kdenlive:track_name"]
        self.assertEqual(pistas, ["Voz", "Música", "Vídeo", "Vídeo 2"])

    def test_kdenlive_dura_lo_mismo_y_usa_los_mismos_trozos(self):
        a = str(self.c / "clip1.mp4")
        for fundido in (0, .5):
            m = self.d / ("t%s.mlt" % fundido)
            dur = k.escribir_mlt(m, [(a, 0, 2), (a, 1, 3.5), (a, .5, 2)], 270, 480, 30, fundido=fundido, musica=str(self.c / "tema.wav"))
            video, _ = pk.leer_pista(ET.parse(m).getroot(), "principal")
            self.assertEqual([(x["dentro"], x["largo"]) for x in video], [(0, 60), (30, 75), (15, 45)])
            self.assertEqual(video[-1]["ini"] + video[-1]["largo"], round(dur * 30))
            pk.convertir(m, m.with_suffix(".kdenlive"))
            nombres = [p.text for p in ET.parse(m.with_suffix(".kdenlive")).getroot().iter("property") if p.get("name") == "kdenlive:track_name"]
            self.assertEqual("Sonido de los clips 2" in nombres, bool(fundido))

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_melt_pinta_subtitulos_color_y_apaga_la_musica(self):
        gris = self.d / "gris año.mp4"
        ff("-f", "lavfi", "-i", "color=c=0x808080:s=270x480:r=30:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(gris))
        r.escribir_ass(self.d / "gris año.ass", [(0, 3, "HOLA MUNDO")], 270, 480)
        cube = r.n2.crear_cube(str(self.d / "color año.cube"), "calido")
        ff("-f", "lavfi", "-i", "sine=frequency=500:duration=20", str(self.d / "tono.wav"))
        k.escribir_mlt(self.d / "g.mlt", [(str(gris), 0, 6)], 270, 480, 30, musica=str(self.d / "tono.wav"), musica_salida=2, cube=cube,
                       subtitulos=self.d / "gris año.ass")
        sal = k.renderizar(self.d / "g.mlt", str(self.d / "g.mp4"))

        def foto(t):
            c = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", sal, "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"],
                               capture_output=True).stdout
            return np.frombuffer(c, np.uint8).reshape(480, 270, 3).astype(int)
        con, sin = foto(1), foto(4)
        self.assertGreater((con[240:].min(2) > 230).sum(), 200)  # letras blancas, solo mientras toca
        self.assertEqual((sin.min(2) > 230).sum(), 0)
        self.assertGreater(sin[50, 50, 0] - sin[50, 50, 2], 10)  # color calido: mas rojo que azul
        self.assertLess(volumen(sal, 5.6, 0.3), volumen(sal, 2, 1) - 15)  # la musica se apaga

    def test_errores_claros(self):
        for args, texto in ((["--clip", "no.mp4@0-1"], "no encuentro"), (["--clip", "clip1.mp4@0-9"], "dura 4.00"), (["--musica", "nada.mp3"], "no encuentro")):
            rc, t = self.correr("--salida", str(self.d / "err"), "--sin-render", *args)
            self.assertEqual(rc, 2, t)
            self.assertIn(texto, t)

    def test_no_pisa_la_salida(self):
        for esperado in ("np", "np_2"):
            rc, t = self.correr("--salida", str(self.d / "np"), "--sin-render", "--voz", "no", "--dur", "6")
            self.assertEqual(rc, 0, t)
            self.assertTrue((self.d / esperado / "reel.mlt").exists())

    def test_exacto_no_se_toca(self):
        rc, t = self.correr("--salida", str(self.d / "ex"), "--sin-render", "--voz", "no", "--clip", "clip10.mp4@0.5-2.2", "--clip",
                            "clip1.mp4@1-2.1#recorte=20")
        self.assertEqual(rc, 0, t)
        p = self.plan("ex")
        self.assertEqual([(x["clip"], x["desde"], x["hasta"]) for x in p["planos"]], [("clip10.mp4", 0.5, 2.2), ("clip1.mp4", 1.0, 2.1)])
        self.assertEqual((p["planos"][1]["relleno"], p["planos"][1]["foco"]), ("recorte", 20.0))
        self.assertAlmostEqual(p["duracion"], 2.8, delta=0.04)

    def test_cortes_en_el_pulso(self):
        rc, t = self.correr("--salida", str(self.d / "pu"), "--sin-render", "--voz", "no", "--dur", "8")
        self.assertEqual(rc, 0, t)
        p = self.plan("pu")
        self.assertAlmostEqual(p["bpm"], 120, delta=0.3)
        for x in p["planos"]:
            self.assertAlmostEqual(x["en"] / 0.5, round(x["en"] / 0.5), delta=0.1)

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_reel_con_voz_de_punta_a_punta(self):
        pal = [dict(ini=.2 + i * .4, fin=.5 + i * .4, texto=x) for i, x in enumerate("esto es una prueba de voz".split())]
        rc, t = self.correr("--salida", str(self.d / "voz"), "--dur", "8", palabras=pal)
        self.assertEqual(rc, 0, t)
        mp4 = self.d / "voz" / "reel.mp4"
        s = sonda(str(mp4))
        self.assertEqual((s["ancho"], s["alto"]), (270, 480))
        self.assertAlmostEqual(s["duracion"], 8, delta=0.2)
        self.assertIn("prueba de voz", (self.d / "voz" / "subtitulos.srt").read_text(encoding="utf-8").replace("\n", " "))
        graves = "lowpass=f=150,"  # el bombo de la musica: baja mientras hay voz
        self.assertLess(volumen(mp4, 0.5, 1.5, graves), volumen(mp4, 4, 1.5, graves) - 5)
        self.assertLess(volumen(mp4, 4, 1.5, "bandpass=f=900:w=60,"), volumen(mp4, 0.5, 1.5, "bandpass=f=1500:w=60,") - 20)  # el sonido del clip, fuera
        self.assertLess(volumen(mp4, s["duracion"] - 0.3, 0.2), volumen(mp4, 4, 1.5) - 8)  # y el final se apaga


if __name__ == "__main__":
    unittest.main(verbosity=2)
