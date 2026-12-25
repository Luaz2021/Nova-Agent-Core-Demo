"""Tests del horario SIN abrir la ventana. Usa una copia en una carpeta temporal: no toca tus datos."""
import datetime as dt
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent


class HorarioTest(unittest.TestCase):
    def cargar(self, clases=None):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        copia = Path(tmp.name) / "horario" / "nova_horario.py"
        copia.parent.mkdir()
        shutil.copy2(AQUI / "nova_horario.py", copia)
        self.archivo = Path(tmp.name) / "datos" / "horario" / "clases.json"
        if clases is not None:
            self.archivo.parent.mkdir(parents=True)
            self.archivo.write_text(clases, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("horario_prueba", copia)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m

    def test_la_primera_vez_deja_un_ejemplo_editable(self):
        m = self.cargar()
        self.assertEqual(json.loads(self.archivo.read_text(encoding="utf-8")), m.EJEMPLO)
        self.assertEqual(m.CLASES["A"][(0, "09:00")], "Matemáticas")

    def test_usa_tus_clases_y_no_pisa_el_archivo(self):
        mio = json.dumps({"lunes_semana_a": "2026-10-07", "horas": ["8:00"], "A": {"Vie 08:00": "Taller"}, "B": {}})
        m = self.cargar(mio)
        self.assertEqual(m.CLASES["A"], {(4, "08:00"): "Taller"})
        self.assertEqual(m.HORAS, ["08:00"])
        self.assertEqual(m.ANCLA_A, dt.date(2026, 10, 5))  # un miercoles vale: coge su lunes
        self.assertEqual(self.archivo.read_text(encoding="utf-8"), mio)

    def test_archivo_roto_no_rompe_el_widget(self):
        for malo in ("{", '{"horas": ["nueve"], "lunes_semana_a": "2026-09-07"}', '{"A": {"Domingo": "x"}}', "[]"):
            self.assertEqual(self.cargar(malo).HORAS, ["09:00", "10:00", "11:00"], malo)

    def test_semanas_alternas_e_inversion(self):
        m = self.cargar()
        lunes = m.ANCLA_A
        self.assertEqual(m.letra_semana(lunes, []), "A")
        self.assertEqual(m.letra_semana(lunes + dt.timedelta(days=7), []), "B")
        self.assertEqual(m.letra_semana(lunes + dt.timedelta(days=7), [lunes.isoformat()]), "A")


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    unittest.main()
