"""Escaneo de un JSON propio (sin red) y volcado de esquema + datos en INSERT."""
import json
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.exporter import build_inserts_sql  # noqa: E402
from server import run_scan_json  # noqa: E402

DATOS = [
    {"id": 1, "nombre": "Ana O'Hara", "activa": True, "nota": None},
    {"id": 2, "nombre": "ruta C:\\tmp", "activa": False, "nota": 7.5},
]


class JsonLocal(unittest.TestCase):
    def test_la_tabla_se_llama_como_el_archivo(self):
        scan = run_scan_json(json.dumps(DATOS), "Mis Clientes.json")
        self.assertEqual(scan["model"]["root_table"], "mis_clientes")
        self.assertEqual(scan["pagination"]["scanned"], 2)

    def test_vacio_o_roto_se_dice(self):
        with self.assertRaises(ValueError):
            run_scan_json("  ")
        with self.assertRaises(json.JSONDecodeError):
            run_scan_json("{roto")

    def test_los_inserts_cargan_en_sqlite_sin_perder_datos(self):
        modelo = run_scan_json(json.dumps(DATOS), "clientes")["model"]
        bd = sqlite3.connect(":memory:")
        bd.executescript(build_inserts_sql(modelo, "sqlite"))
        filas = bd.execute(f'SELECT nombre FROM "{modelo["root_table"]}" ORDER BY id').fetchall()
        bd.close()
        self.assertEqual([f[0] for f in filas], ["Ana O'Hara", "ruta C:\\tmp"])

    def test_cada_motor_con_sus_booleanos_y_barras(self):
        modelo = run_scan_json(json.dumps(DATOS), "clientes")["model"]
        self.assertIn("TRUE", build_inserts_sql(modelo, "postgres"))
        self.assertIn("C:\\\\tmp", build_inserts_sql(modelo, "mysql"))


if __name__ == "__main__":
    unittest.main()
