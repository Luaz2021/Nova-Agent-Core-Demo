"""Tests de flow_descargas.py (06/12): recoger de Descargas el mp4 que Nova bajó de Flow, sin pedírselo al usuario.
Ejecutar:  python test_flow_descargas.py"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_descargas as FD  # noqa: E402


class TestFlowDescargas(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t_flowdesc_"))
        self.dl = self.tmp / "Downloads"
        self.dl.mkdir()
        self.media = self.tmp / "proyecto" / "media"
        FD.QUIETO_S = 0.2

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def archivo(self, nombre: str, edad_s: float = 0, datos: bytes = b"x" * 2048) -> Path:
        p = self.dl / nombre
        p.write_bytes(datos)
        t = time.time() - edad_s
        os.utime(p, (t, t))
        return p

    def test_mueve_el_mp4_nuevo_y_no_el_viejo(self):
        self.archivo("viejo_1080p.mp4", edad_s=3600)
        desde = time.time()
        self.archivo("Vinyl_record_spinning_on_turntable_a6551417_1080p.mp4")
        r = FD.recoger(self.media / "p11_giro.mp4", desde, espera=2, carpeta=self.dl, intervalo=0.1)
        self.assertTrue(r["ok"], r)
        self.assertTrue((self.media / "p11_giro.mp4").is_file())
        self.assertIn("Vinyl_record", r["origen"])
        self.assertTrue((self.dl / "viejo_1080p.mp4").exists())

    def test_filtra_por_nombre(self):
        desde = time.time()
        self.archivo("Coffee_beans_roasting_1080p.mp4")
        self.archivo("Vinyl_record_spinning_1080p.mp4")
        r = FD.recoger(self.media / "giro.mp4", desde, contiene="vinyl spinning", espera=2, carpeta=self.dl, intervalo=0.1)
        self.assertTrue(r["ok"], r)
        self.assertIn("Vinyl", r["origen"])

    def test_espera_a_que_termine_el_crdownload(self):
        desde = time.time()
        parcial = self.dl / "Unconfirmed 1234.crdownload"
        parcial.write_bytes(b"x")

        def terminar():
            time.sleep(0.6)
            parcial.unlink()
            self.archivo("Vinyl_1080p.mp4")
        threading.Thread(target=terminar).start()
        r = FD.recoger(self.media / "v.mp4", desde, espera=5, carpeta=self.dl, intervalo=0.1)
        self.assertTrue(r["ok"], r)

    def test_sin_nada_nuevo_dice_que_vio_y_que_probar(self):
        self.archivo("viejo.mp4", edad_s=3600)
        r = FD.recoger(self.media / "v.mp4", time.time(), espera=0.3, carpeta=self.dl, intervalo=0.1)
        self.assertFalse(r["ok"])
        self.assertIn("No llegó", r["error"])
        self.assertTrue(any("viejo.mp4" in v for v in r["ultimos_vistos"]))
        self.assertIn("SCREENSHOT", r["siguiente"])

    def test_no_pisa_un_archivo_que_ya_existe(self):
        self.media.mkdir(parents=True)
        (self.media / "v.mp4").write_bytes(b"antiguo")
        desde = time.time()
        self.archivo("nuevo.mp4")
        r = FD.recoger(self.media / "v.mp4", desde, espera=1, carpeta=self.dl, intervalo=0.1)
        self.assertFalse(r["ok"])
        self.assertEqual((self.media / "v.mp4").read_bytes(), b"antiguo")

    def test_destino_carpeta_conserva_el_nombre(self):
        desde = time.time()
        self.archivo("Vinyl_1080p.mp4")
        r = FD.recoger(self.media, desde, espera=1, carpeta=self.dl, intervalo=0.1)
        self.assertTrue(r["ok"], r)
        self.assertTrue((self.media / "Vinyl_1080p.mp4").is_file())

    def test_cli_codigos(self):
        os.environ["NOVA_DESCARGAS"] = str(self.dl)
        try:
            self.assertEqual(FD.main(["marca"]), 0)
            self.assertEqual(FD.main(["recoger", str(self.media / "x.mp4"), "--desde", str(time.time()), "--espera", "0.2"]), 3)
        finally:
            os.environ.pop("NOVA_DESCARGAS", None)


    def test_recoge_tmp_con_contenido_de_imagen(self):
        """ (12/12): Brave dejó la foto de Flow como <uuid>.tmp (JPEG completo). Se recoge por contenido y se renombra."""
        desde = time.time()
        self.archivo("0ef9ea94-4c62.tmp", datos=b"\xff\xd8\xff\xe0" + b"x" * 4096)
        r = FD.recoger(self.media / "p1.png", desde, contiene="smoothie", espera=3, carpeta=self.dl, intervalo=0.2)
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["destino"].endswith("p1.jpg"), r)

    def test_tmp_que_no_es_media_sigue_siendo_descarga_a_medias(self):
        self.archivo("a.tmp", datos=b"no soy una imagen" * 200)
        self.assertEqual(FD.descargando(self.dl), ["a.tmp"])
        self.assertEqual(FD.candidatos(self.dl, 0, FD.EXT_IMG), [])

    def test_extension_se_corrige_por_contenido(self):
        desde = time.time()
        self.archivo("flor.png", datos=b"\xff\xd8\xff\xe0" + b"x" * 4096)
        r = FD.recoger(self.media / "x.png", desde, espera=3, carpeta=self.dl, intervalo=0.2)
        self.assertTrue(r["destino"].endswith("x.jpg"), r)


if __name__ == "__main__":
    unittest.main(verbosity=2)
