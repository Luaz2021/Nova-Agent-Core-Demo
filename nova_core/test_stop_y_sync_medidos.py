"""22/12 (Claude): P-20 (el Stop deja rastro si tarda) y P-34 (el informe semanal lee el sync del Doctor).
Ejecutar: python test_stop_y_sync_medidos.py"""

import json
import os

os.environ["NOVA_TELEMETRIA_PRUEBAS"] = "1"
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI.parent / "antigravity" / "scripts")]
import nova_hook_turno as t  # noqa: E402
import nova_revisor as r  # noqa: E402


class TestStop(unittest.TestCase):
    def medir(self, tarda: float) -> list[dict]:
        filas: list[dict] = []
        with (
            mock.patch.object(t, "apuntar", filas.append),
            mock.patch.object(t, "stop", lambda d: time.sleep(tarda) or {"x": 1}),
            mock.patch.object(t, "STOP_LENTO_S", 0.1),
            mock.patch.object(t, "STOP_CASI_CORTADO_S", 0.3),
        ):
            self.assertEqual(t._stop_medido({"conversationId": "abcdefghij"}, time.time()), {"x": 1})
        return filas

    def test_rapido_no_apunta(self):
        self.assertEqual(self.medir(0), [])

    def test_lento_apunta_ms(self):
        (fila,) = self.medir(0.15)
        self.assertEqual((fila["decision"], fila["conv"]), ("stop_lento", "abcdefgh"))
        self.assertGreaterEqual(fila["ms"], 100)

    def test_casi_cortado_apunta_antes_de_acabar(self):
        self.assertEqual([f["decision"] for f in self.medir(0.6)], ["stop_casi_cortado", "stop_lento"])


class TestSync(unittest.TestCase):
    def test_aviso_sin_avisos_y_sin_datos(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d)
            (m / "sync_status.json").write_text(json.dumps({"Estado": "VIEJO"}), encoding="utf-8")
            self.assertEqual(r.estado_sync(m), "sin datos")
            (m / "doctor_estado.json").write_text("{}", encoding="utf-8")
            self.assertIn("sin avisos", r.estado_sync(m))
            (m / "sync_status_aviso.json").write_text(json.dumps({"Texto": "2 sin subir", "Fecha": "hoy"}), encoding="utf-8")
            self.assertEqual(r.estado_sync(m), "AVISO (hoy): 2 sin subir")


if __name__ == "__main__":
    unittest.main()
