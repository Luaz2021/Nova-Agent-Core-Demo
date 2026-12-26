"""Tests de las recetas de edicion: python -m unittest test_edicion -v (necesita ffmpeg)."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kdenlive_mlt  # noqa: E402
import nivel1_basico as n1  # noqa: E402
import nivel2_intermedio as n2  # noqa: E402
import nivel3_avanzado as n3  # noqa: E402
import revisor_video as rv  # noqa: E402
from _comun import ff, melt, sonda  # noqa: E402
from prueba_extremo import generar_clip_prueba  # noqa: E402


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = Path(tempfile.mkdtemp(prefix="t_edicion_"))
        cls.a = str(generar_clip_prueba(cls.d / "a.mp4", 6, 440))
        cls.b = str(generar_clip_prueba(cls.d / "b.mp4", 6, 660))

        cls.muda = str(cls.d / "muda.mp4")  # 3 s, 1080x1920 30 fps, SIN pista de audio
        ff("-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=3", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-an", cls.muda)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.d, ignore_errors=True)


class TestNivel1(Base):
    def test_cortar(self):
        i = n1.cortar(self.a, str(self.d / "c.mp4"), 1, 3.5)
        self.assertAlmostEqual(i["duracion"], 2.5, delta=0.2)

    def test_cortar_rango_malo(self):
        with self.assertRaises(ValueError):
            n1.cortar(self.a, str(self.d / "x.mp4"), 4, 2)

    def test_unir(self):
        i = n1.unir(str(self.d / "u.mp4"), [self.a, self.b])
        self.assertAlmostEqual(i["duracion"], 12, delta=0.4)
        self.assertTrue(i["tiene_audio"])

    def test_unir_con_clip_sin_audio(self):
        self.assertFalse(sonda(self.muda)["tiene_audio"])
        i = n1.unir(str(self.d / "u_muda.mp4"), [self.a, self.muda])
        self.assertAlmostEqual(i["duracion"], 9, delta=0.4)
        self.assertTrue(i["tiene_audio"])

    def test_unir_pide_dos(self):
        with self.assertRaises(ValueError):
            n1.unir(str(self.d / "x.mp4"), [self.a])

    def test_normalizar_lufs(self):
        n1.normalizar(self.a, str(self.d / "n.mp4"), -16)
        self.assertAlmostEqual(n1.medir_lufs(str(self.d / "n.mp4"))[0], -16, delta=1.5)

    def test_subtitulos(self):
        srt = self.d / "s.srt"
        srt.write_text("1\n00:00:01,000 --> 00:00:03,000\nHola Nova\n", encoding="utf-8")
        i = n1.subtitulos(self.a, str(srt), str(self.d / "sub.mp4"))
        self.assertAlmostEqual(i["duracion"], 6, delta=0.3)


class TestNivel2(Base):
    def test_al_beat_duracion(self):
        i = n2.al_beat(str(self.d / "beat.mp4"), [self.a, self.b], bpm=120, beats=4, cortes=3)
        self.assertAlmostEqual(i["duracion"], 6.0, delta=0.4)  # 4 beats a 120 bpm = 2 s, x3

    def test_al_beat_con_clip_sin_audio(self):
        i = n2.al_beat(str(self.d / "beat_muda.mp4"), [self.a, self.muda], bpm=120, beats=2, cortes=4)
        self.assertAlmostEqual(i["duracion"], 4 * 2 * 60 / 120, delta=0.4)
        self.assertTrue(i["tiene_audio"])

    def test_transicion_con_clip_sin_audio(self):
        i = n2.transicion(str(self.d / "t_muda.mp4"), self.a, self.muda, "fade", 1.0)
        self.assertAlmostEqual(i["duracion"], 8, delta=0.4)
        self.assertTrue(i["tiene_audio"])

    def test_al_beat_clip_corto(self):
        with self.assertRaises(ValueError):
            n2.al_beat(str(self.d / "x.mp4"), [self.a], bpm=30, beats=4, cortes=1)

    def test_punch_in_mantiene_duracion_y_resolucion(self):
        i = n2.punch_in(self.a, str(self.d / "p.mp4"), 2, 4, 1.4)
        self.assertEqual((i["ancho"], i["alto"]), (1280, 720))
        self.assertAlmostEqual(i["duracion"], 6, delta=0.3)

    def test_transicion_resta_solape(self):
        i = n2.transicion(str(self.d / "t.mp4"), self.a, self.b, "fade", 1.0)
        self.assertAlmostEqual(i["duracion"], 11, delta=0.4)

    def test_transicion_tipo_invalido(self):
        with self.assertRaises(ValueError):
            n2.transicion(str(self.d / "x.mp4"), self.a, self.b, "inventada", 1)

    def test_lut_cambia_imagen(self):
        cube = n2.crear_cube(str(self.d / "w.cube"), "calido")
        n2.lut(self.a, str(self.d / "l.mp4"), cube)
        for nombre in ("a", "l"):
            ff("-ss", "2", "-i", str(self.d / (nombre + ".mp4")), "-frames:v", "1", "-vf", "scale=1:1,format=rgb24",
               "-f", "rawvideo", str(self.d / (nombre + ".raw")))
        ra = (self.d / "a.raw").read_bytes()
        rl = (self.d / "l.raw").read_bytes()
        self.assertGreater(rl[0], ra[0] - 1)       # mas rojo
        self.assertLess(rl[2], ra[2] + 1)          # menos azul
        self.assertNotEqual(ra, rl)


class TestNivel3(Base):
    def test_composicion(self):
        i = n3.composicion(str(self.d / "pip.mp4"), self.a, self.b, "br", 0.25)
        self.assertEqual((i["ancho"], i["alto"]), (1280, 720))

    def test_multipista(self):
        ff("-f", "lavfi", "-i", "sine=frequency=880:duration=6", str(self.d / "m.wav"))
        i = n3.multipista(str(self.d / "mp.mp4"), self.a, [(str(self.d / "m.wav"), 1.0, 0.3)])
        self.assertTrue(i["tiene_audio"])
        self.assertAlmostEqual(i["duracion"], 6, delta=0.3)

    def test_multipista_video_sin_audio_dura_lo_que_el_video(self):
        ff("-f", "lavfi", "-i", "sine=frequency=880:duration=6", str(self.d / "m6.wav"))
        i = n3.multipista(str(self.d / "mp_muda.mp4"), self.muda, [(str(self.d / "m6.wav"), 1.0, 0.3)])
        self.assertTrue(i["tiene_audio"])
        self.assertAlmostEqual(i["duracion"], 3, delta=0.1)

    def test_croma(self):
        ff("-f", "lavfi", "-i", "color=c=0x00FF00:s=320x240:d=3", "-f", "lavfi", "-i", "sine=d=3",
           "-pix_fmt", "yuv420p", "-shortest", str(self.d / "verde.mp4"))
        i = n3.croma(str(self.d / "cr.mp4"), self.a, str(self.d / "verde.mp4"))
        self.assertGreater(i["duracion"], 2.5)


class TestMLT(Base):
    def test_escribe_mlt_y_edl(self):
        mlt = self.d / "p.mlt"
        dur = kdenlive_mlt.escribir_mlt(mlt, [(self.a, 1.0, 4.0), (self.b, None, None)])
        self.assertAlmostEqual(dur, 9.0, delta=0.1)
        txt = mlt.read_text(encoding="utf-8")
        self.assertIn("<playlist", txt)
        self.assertIn("producer=\"clip1\"", txt)
        import xml.dom.minidom
        xml.dom.minidom.parseString(txt.encode("utf-8"))  # XML valido
        edl = kdenlive_mlt.escribir_edl(self.d / "p.edl", [(self.a, 1.0, 4.0)])
        self.assertIn("001", Path(edl).read_text(encoding="utf-8"))

    def test_clip_inexistente(self):
        with self.assertRaises(FileNotFoundError):
            kdenlive_mlt.escribir_mlt(self.d / "x.mlt", [(str(self.d / "no.mp4"), None, None)])

    def test_parsear_clip_con_ruta_windows(self):
        self.assertEqual(kdenlive_mlt.parsear_clip(r"C:\v\a.mp4@2.5-8"), (r"C:\v\a.mp4", 2.5, 8.0))

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_render_melt(self):
        mlt = self.d / "r.mlt"
        kdenlive_mlt.escribir_mlt(mlt, [(self.a, 0.0, 3.0)])
        kdenlive_mlt.renderizar(mlt, str(self.d / "r.mp4"))
        self.assertAlmostEqual(sonda(str(self.d / "r.mp4"))["duracion"], 3.0, delta=0.3)


class TestMLTFotosYFundidos(Base):
    """Ronda 2 (E12): fotos (--foto-dur, ruta@0-2.5) y fundidos (--fundido) en kdenlive_mlt.py."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from PIL import Image
        cls.fotos = []
        for nombre, tam, col in (("f1.jpg", (1600, 900), (220, 30, 30)), ("f2.png", (1200, 900), (30, 200, 30)),
                                 ("f3.jpg", (900, 1200), (30, 30, 220))):
            Image.new("RGB", tam, col).save(cls.d / nombre)
            cls.fotos.append(str(cls.d / nombre))

    def test_parsea_foto_con_tramo_y_detecta_extensiones(self):
        self.assertEqual(kdenlive_mlt.parsear_clip(r"C:\f\x.jpg@0-2.5"), (r"C:\f\x.jpg", 0.0, 2.5))
        for e in ("a.jpg", "a.JPEG", "a.png", "a.webp", "a.bmp"):
            self.assertTrue(kdenlive_mlt.es_foto(e), e)
        self.assertFalse(kdenlive_mlt.es_foto("a.mp4"))

    def test_foto_dura_foto_dur_por_defecto_y_con_tramo(self):
        mlt = self.d / "f.mlt"
        self.assertAlmostEqual(kdenlive_mlt.escribir_mlt(mlt, [(self.fotos[0], None, None)]), 3.0, delta=0.05)
        self.assertAlmostEqual(kdenlive_mlt.escribir_mlt(mlt, [(self.fotos[0], None, None)], foto_dur=5), 5.0, delta=0.05)
        self.assertAlmostEqual(kdenlive_mlt.escribir_mlt(mlt, [(self.fotos[0], 0.0, 2.5), (self.fotos[1], None, None)]), 5.5, delta=0.05)

    def test_fundido_resta_el_solape_y_el_xml_es_valido(self):
        mlt = self.d / "fu.mlt"
        dur = kdenlive_mlt.escribir_mlt(mlt, [(f, None, None) for f in self.fotos], foto_dur=4, fundido=1)
        self.assertAlmostEqual(dur, 10.0, delta=0.05)  # 3*4 - 2*1
        txt = mlt.read_text(encoding="utf-8")
        self.assertEqual(txt.count('mlt_service="luma"'), 2)
        self.assertEqual(txt.count('mlt_service="mix"'), 2)
        import xml.dom.minidom
        xml.dom.minidom.parseString(txt.encode("utf-8"))
        sin = kdenlive_mlt.escribir_mlt(mlt, [(f, None, None) for f in self.fotos], foto_dur=4)
        self.assertAlmostEqual(sin, 12.0, delta=0.05)
        self.assertNotIn("luma", mlt.read_text(encoding="utf-8"))

    def test_fundido_demasiado_largo(self):
        with self.assertRaises(ValueError):
            kdenlive_mlt.escribir_mlt(self.d / "x.mlt", [(f, None, None) for f in self.fotos], foto_dur=1, fundido=0.6)

    def test_edl_con_fotos(self):
        edl = kdenlive_mlt.escribir_edl(self.d / "f.edl", [(self.fotos[0], None, None), (self.fotos[1], 0.0, 2.0)], foto_dur=3)
        txt = Path(edl).read_text(encoding="utf-8")
        self.assertIn("00:00:03:00", txt)  # primera foto: 3 s
        self.assertIn("00:00:05:00", txt)  # acaba la segunda a los 5 s

    def test_cli_foto_dur_y_fundido(self):
        mlt = self.d / "cli.mlt"
        kdenlive_mlt.main([str(mlt), *self.fotos, "--foto-dur", "4", "--fundido", "1"])
        self.assertIn('mlt_service="luma"', mlt.read_text(encoding="utf-8"))

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_render_3_fotos_10_s_con_fundidos_y_revisor(self):
        mlt, mp4 = self.d / "t.mlt", str(self.d / "t.mp4")
        kdenlive_mlt.escribir_mlt(mlt, [(f, None, None) for f in self.fotos], foto_dur=4, fundido=1)
        kdenlive_mlt.renderizar(mlt, mp4)
        self.assertAlmostEqual(sonda(mp4)["duracion"], 10.0, delta=0.3)
        ok, inf, _ = rv.revisar(mp4, dur_esperada=10, tol=0.3, res="1280x720", max_silencio=99)  # fotos: sin audio
        self.assertTrue(ok, inf)
        # a mitad del primer fundido (t = 3.5 s) el color ya no es el rojo puro: hay mezcla con el verde
        import subprocess
        px = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", "3.5", "-i", mp4, "-frames:v", "1", "-vf", "scale=1:1",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        self.assertEqual(len(px), 3)
        self.assertGreater(px[0], 60)   # queda rojo...
        self.assertGreater(px[1], 60)   # ...y ya hay verde: fundido, no corte

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_render_mezcla_foto_y_video_con_fundido(self):
        mlt, mp4 = self.d / "m.mlt", str(self.d / "m.mp4")
        dur = kdenlive_mlt.escribir_mlt(mlt, [(self.fotos[0], 0.0, 2.5), (self.a, 1.0, 4.0), (self.fotos[1], None, None)], fundido=0.5)
        self.assertAlmostEqual(dur, 7.5, delta=0.05)
        kdenlive_mlt.renderizar(mlt, mp4)
        self.assertAlmostEqual(sonda(mp4)["duracion"], 7.5, delta=0.3)


class TestMLTVerticalYMusica(Base):
    """Ronda 3 (fuego Nova 13/12): --res/--fps/--musica/--musica-db, que añadió Nova en kdenlive_mlt.py."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from PIL import Image
        cls.fotos = []
        for nombre, col in (("v1.jpg", (220, 30, 30)), ("v2.png", (30, 200, 30)), ("v3.jpg", (30, 30, 220))):
            Image.new("RGB", (900, 1200), col).save(cls.d / nombre)
            cls.fotos.append(str(cls.d / nombre))
        cls.musica = str(cls.d / "musica.wav")  # 4 s de tono: mas corta que el video, hay que repetirla
        ff("-f", "lavfi", "-i", "sine=frequency=330:duration=4", cls.musica)

    def test_musica_se_repite_hasta_cubrir_el_video(self):
        mlt = self.d / "mu.mlt"
        dur = kdenlive_mlt.escribir_mlt(mlt, [(f, None, None) for f in self.fotos], ancho=1080, alto=1920,
                                        foto_dur=4, fundido=1, musica=self.musica, musica_db=-6)
        self.assertAlmostEqual(dur, 10.0, delta=0.05)
        txt = mlt.read_text(encoding="utf-8")
        import xml.dom.minidom
        dom = xml.dom.minidom.parseString(txt.encode("utf-8"))
        pista = [p for p in dom.getElementsByTagName("playlist") if p.getAttribute("id") == "pista_musica"][0]
        frames = sum(int(e.getAttribute("out")) - int(e.getAttribute("in")) + 1 for e in pista.getElementsByTagName("entry"))
        self.assertEqual(frames, 300)  # 10 s a 30 fps: 4 + 4 + 2
        self.assertIn('width="1080" height="1920"', txt)
        self.assertIn('<property name="level">-6.0</property>', txt)

    def test_musica_inexistente(self):
        with self.assertRaises(FileNotFoundError):
            kdenlive_mlt.escribir_mlt(self.d / "x.mlt", [(self.fotos[0], None, None)], musica=str(self.d / "no.mp3"))

    def test_cli_res_y_fps(self):
        mlt = self.d / "v.mlt"
        kdenlive_mlt.main([str(mlt), self.fotos[0], "--res", "1080x1920", "--fps", "25"])
        txt = mlt.read_text(encoding="utf-8")
        self.assertIn('width="1080" height="1920"', txt)
        self.assertIn('frame_rate_num="25"', txt)

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_render_fotos_con_musica_tiene_audio(self):
        mlt, mp4 = self.d / "vm.mlt", str(self.d / "vm.mp4")
        kdenlive_mlt.escribir_mlt(mlt, [(f, None, None) for f in self.fotos], ancho=1080, alto=1920,
                                  foto_dur=4, fundido=1, musica=self.musica)
        kdenlive_mlt.renderizar(mlt, mp4)
        s = sonda(mp4)
        self.assertTrue(s["tiene_audio"])  # solo fotos + musica: el video SI lleva audio
        self.assertAlmostEqual(s["duracion"], 10.0, delta=0.3)
        self.assertEqual((s["ancho"], s["alto"]), (1080, 1920))


class TestRellenoRitmoYMusica(Base):
    """ 23/12: horizontales en vertical sin bandas, cortes al pulso, musica con cruce y apagado."""
    R = dict(ancho=360, alto=640, fps=30)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from PIL import Image
        im = Image.new("RGB", (640, 360), (220, 30, 30))
        im.paste((30, 30, 220), (320, 0, 640, 360))
        cls.foto = str(cls.d / "rojo_azul.png")  # mitad izquierda roja, mitad derecha azul
        im.save(cls.foto)
        cls.girado = str(cls.d / "movil.mp4")  # 640x360 grabado con giro de 90: se ve en vertical
        ff("-f", "lavfi", "-i", "color=c=0x20C020:s=640x360:r=30:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cls.d / "g.mp4"))
        ff("-display_rotation", "90", "-i", str(cls.d / "g.mp4"), "-c", "copy", cls.girado)
        cls.musica = str(cls.d / "m4.wav")
        ff("-f", "lavfi", "-i", "sine=frequency=330:duration=4:sample_rate=48000", cls.musica)

    def pixel(self, mp4, t, x, y):
        import subprocess
        px = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", mp4, "-frames:v", "1", "-vf",
                             "crop=2:2:%d:%d,scale=1:1" % (x, y), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            capture_output=True).stdout
        self.assertEqual(len(px), 3)
        return tuple(px)

    def volumen(self, mp4, desde, dur):
        import re
        import subprocess
        t = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(desde), "-t", str(dur), "-i", mp4, "-vn", "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
        return float(re.search(r"mean_volume: (-?[\d.]+|-inf) dB", t).group(1))

    def xml(self, nombre, clips, **k):
        p = self.d / nombre
        dur = kdenlive_mlt.escribir_mlt(p, clips, **dict(self.R, **k))
        import xml.dom.minidom
        t = p.read_text(encoding="utf-8")
        xml.dom.minidom.parseString(t.encode("utf-8"))
        return dur, t

    def test_separar_relleno(self):
        s = kdenlive_mlt.separar_relleno
        self.assertEqual(s(r"C:\x\a.mp4@2-8#recorte=30"), (r"C:\x\a.mp4@2-8", "recorte", 30.0))
        self.assertEqual(s("a.jpg#desenfoque"), ("a.jpg", "desenfoque", 50.0))
        self.assertEqual(s("toma #3.mp4"), ("toma #3.mp4", None, 50.0))
        with self.assertRaises(ValueError):
            s("a.mp4#recorte=130")

    def test_auto_elige_segun_lo_que_se_pierde(self):
        e = kdenlive_mlt.elegir_relleno
        self.assertEqual(e("auto", 1920, 1080, 1080, 1920), "desenfoque")
        self.assertEqual(e("auto", 1080, 1350, 1080, 1920), "recorte")
        self.assertIsNone(e("auto", 1080, 1920, 1080, 1920))
        self.assertEqual(e("auto", 1080, 1920, 1280, 720), "bandas")  # en horizontal, como siempre
        self.assertEqual(e("recorte", 1920, 1080, 1080, 1920), "recorte")
        with self.assertRaises(ValueError):
            e("estirar", 1, 1, 1, 1)

    def test_medidas_cuentan_el_giro_del_movil(self):
        self.assertEqual(kdenlive_mlt.medidas(self.girado), (360, 640))
        self.assertEqual(kdenlive_mlt.medidas(self.a), (1280, 720))
        from PIL import Image
        ex = Image.Exif()
        ex[274] = 6
        Image.new("RGB", (400, 300)).save(self.d / "exif.jpg", exif=ex)
        self.assertEqual(kdenlive_mlt.medidas(self.d / "exif.jpg"), (300, 400))

    def test_bandas_no_mete_filtros(self):
        av = []
        _, t = self.xml("ba.mlt", [(self.foto, None, None)], relleno="bandas", avisos=av)
        self.assertNotIn("pillar_echo", t)
        self.assertNotIn("qtblend", t)
        self.assertIn("bandas", av[0])  # pero avisa

    def test_por_clip_manda_sobre_general(self):
        _, t = self.xml("pc.mlt", [(self.foto, None, None, "recorte", 0.0), (self.foto, None, None)], relleno="desenfoque")
        self.assertEqual((t.count("qtblend"), t.count("pillar_echo")), (1, 1))

    def test_pulso(self):
        d = kdenlive_mlt.ajustar_al_pulso([3.2, 2.9, 3.1], [None] * 3, 120, fundido=0.4)
        cortes, t = [], 0.0
        for x in d[:-1]:
            t += x
            cortes.append(t - 0.2)  # centro del fundido
            t -= 0.4
        for c in cortes:
            self.assertAlmostEqual(c / 0.5, round(c / 0.5), places=6)
        self.assertLessEqual(kdenlive_mlt.ajustar_al_pulso([2.9], [2.9], 120)[0], 2.9)  # no inventa material

    def test_musica_cruza_al_repetirse_y_cuadra_con_el_video(self):
        for foto_dur in (3.5, 6.5, 7, 9, 10, 12.3):
            dur, t = self.xml("mc.mlt", [(self.foto, None, None)], foto_dur=foto_dur, musica=self.musica)
            pista = t[t.index('<playlist id="pista_musica">'):]
            pista = pista[:pista.index("</playlist>")]
            import re
            n = sum(int(b) - int(a) + 1 for a, b in re.findall(r'in="(\d+)" out="(\d+)"/>', pista))
            self.assertEqual(n, round(dur * 30), foto_dur)
            for a, b in re.findall(r'producer="musica_src" in="(\d+)" out="(\d+)"', pista):
                self.assertLessEqual(int(a), int(b))
                self.assertLess(int(b), 120)
        self.assertIn("musica_cruce0", t)

    def test_musica_en_seco_si_se_pide(self):
        _, t = self.xml("ms.mlt", [(self.foto, None, None)], foto_dur=6, musica=self.musica, musica_cruce=0, musica_salida=0)
        self.assertNotIn("musica_cruce0", t)
        self.assertNotIn("=-60", t)

    def test_avisa_del_audio_original_sobre_la_musica(self):
        av = []
        self.xml("av.mlt", [(self.a, 0, 2)], musica=self.musica, avisos=av)
        self.assertTrue(any("ENCIMA de la musica" in x for x in av))
        av = []
        _, t = self.xml("av2.mlt", [(self.a, 0, 2)], musica=self.musica, audio_clips="no", avisos=av)
        self.assertFalse(any("ENCIMA" in x for x in av))
        self.assertIn('name="audio_index">-1', t)

    def test_cli_nueva(self):
        p = self.d / "cli.mlt"
        kdenlive_mlt.main([str(p), self.foto + "#recorte=20", self.a + "@0-2.2", "--res", "360x640", "--musica", self.musica,
                           "--bpm", "120", "--audio-clips", "-18", "--foto-zoom", "6", "--edl", str(self.d / "cli.edl")])
        t = p.read_text(encoding="utf-8")
        self.assertIn('"level">-18.0<', t)
        self.assertIn("qtblend", t)

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_render_rellenos_sin_negro_y_foco(self):
        mp4 = str(self.d / "re.mp4")
        F = self.foto
        self.xml("re.mlt", [(F, 0, 1, "bandas", 50.0), (F, 0, 1, "desenfoque", 50.0), (F, 0, 1, "recorte", 0.0),
                            (F, 0, 1, "recorte", 100.0), (self.girado, None, None)], foto_zoom=6)
        kdenlive_mlt.renderizar(self.d / "re.mlt", mp4)
        self.assertLess(max(self.pixel(mp4, 0.5, 90, 40)), 30)          # bandas: negro arriba
        for x, canal in ((60, 0), (300, 2)):                            # desenfoque: color arriba, a los dos lados
            self.assertGreater(self.pixel(mp4, 1.5, x, 40)[canal], 90)
        self.assertGreater(self.pixel(mp4, 1.5, 60, 320)[0], 150)       # y el clip entero en el centro
        self.assertGreater(self.pixel(mp4, 1.5, 300, 320)[2], 150)
        for y in (10, 320, 630):                                        # recorte: llena; foco 0 = rojo, 100 = azul
            self.assertGreater(self.pixel(mp4, 2.5, 180, y)[0], 150)
            self.assertGreater(self.pixel(mp4, 3.5, 180, y)[2], 150)
            self.assertGreater(self.pixel(mp4, 4.5, 180, y)[1], 120)    # el video girado del movil ya llena solo

    @unittest.skipUnless(melt(), "melt no instalado (instalar Kdenlive)")
    def test_render_musica_se_apaga_y_no_se_corta_en_la_union(self):
        mp4 = str(self.d / "mu.mp4")
        self.xml("mu.mlt", [(self.a, 0, 6), (self.foto, None, None)], foto_dur=2, musica=self.musica, audio_clips="no")
        kdenlive_mlt.renderizar(self.d / "mu.mlt", mp4)
        medio = self.volumen(mp4, 1, 1)
        self.assertLess(abs(self.volumen(mp4, 3.2, 0.6) - medio), 8)     # en el cruce (3-4 s) sigue sonando
        self.assertLess(self.volumen(mp4, 7.7, 0.25), medio - 12)        # el final se apaga


class TestRevisor(Base):
    def test_ok(self):
        ok, inf, d = rv.revisar(self.a, self.d / "f", dur_esperada=6, tol=0.3, res="1280x720")
        self.assertTrue(ok, inf)
        self.assertGreaterEqual(len(d["fotogramas"]), 3)

    def test_falla_duracion_y_resolucion(self):
        ok, inf, _ = rv.revisar(self.a, dur_esperada=20, res="1920x1080")
        self.assertFalse(ok)
        self.assertIn("duracion", inf)
        self.assertIn("resolucion", inf)

    def test_detecta_negro_y_silencio(self):
        ff("-f", "lavfi", "-i", "color=c=black:s=640x360:d=3:r=30", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.d / "negro.mp4"))
        ok, inf, d = rv.revisar(str(self.d / "negro.mp4"), max_negro=0.5, max_silencio=1.0)
        self.assertFalse(ok)
        self.assertTrue(d["negros"])
        self.assertTrue(d["silencios"])

    def test_detecta_cortes(self):
        n1.unir(str(self.d / "dos.mp4"), [self.a, self.b])
        self.assertTrue(rv.cortes_escena(str(self.d / "dos.mp4"), 0.2) is not None)

    def test_lufs_fuera_de_objetivo(self):
        ok, inf, _ = rv.revisar(self.a, lufs_obj=-30, tol_lufs=1)
        self.assertFalse(ok)
        self.assertIn("LUFS", inf)


if __name__ == "__main__":
    unittest.main(verbosity=2)
