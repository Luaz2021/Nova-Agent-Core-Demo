"""Tests unitarios de nova_rutas (solo carpetas temporales)."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_rutas as R


class TestNovaRutas(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / "home_gemini"
        self.local_app = self.base / "LocalAppData"

        self.env = mock.patch.dict(
            os.environ,
            {
                "NOVA_TRABAJO": "",
                "NOVA_HOME": str(self.home),
                "LOCALAPPDATA": str(self.local_app),
                "NOVA_EQUIPO": "",
                "COMPUTERNAME": "pc-pruebas",
            },
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)


    def test_nova_trabajo_tiene_prioridad(self) -> None:
        custom = self.base / "trabajo_custom"
        with mock.patch.dict(os.environ, {"NOVA_TRABAJO": str(custom)}):
            self.assertEqual(R.trabajo_raiz(), custom)
            self.assertTrue(R.trabajo_aparte())
            s = R.scratch_dir(crear=True)
            self.assertEqual(s, custom / "scratch")
            self.assertTrue(s.is_dir())

    def test_sin_nova_trabajo_todo_es_local(self) -> None:
        self.assertIsNone(R.trabajo_raiz())
        self.assertFalse(R.trabajo_aparte())
        self.assertEqual(R.scratch_dir(crear=False), self.home / "antigravity" / "scratch")
        self.assertEqual(R.documentos_dir(crear=False), self.home / "antigravity" / "documentos_generados")
        self.assertEqual(R.proyectos_dir(crear=False), self.home / "antigravity" / "proyectos")
        s = R.scratch_dir(crear=True)
        self.assertTrue(s.is_dir())

    def test_builds_dir(self) -> None:
        self.assertEqual(R.builds_dir("mi_web"), R.nova_comun.datos_locales() / "builds" / "mi_web")

    def test_equipo_env_y_computername(self) -> None:
        self.assertEqual(R.equipo(), "PC-PRUEBAS")
        with mock.patch.dict(os.environ, {"NOVA_EQUIPO": "LAPTOP_NITRO"}):
            self.assertEqual(R.equipo(), "LAPTOP_NITRO")


    def test_registros_dir_con_y_sin_trabajo_aparte(self) -> None:
        custom = self.base / "trabajo_custom"
        with mock.patch.dict(os.environ, {"NOVA_TRABAJO": str(custom)}):
            self.assertEqual(R.registros_dir(crear=False), custom / "registros" / "PC-PRUEBAS")
            self.assertFalse((custom / "registros").exists())
            self.assertTrue(R.registros_dir(crear=True).is_dir())
        esperado = self.home / "antigravity" / "memory" / "registros"
        self.assertEqual(R.registros_dir(crear=False), esperado)

    def test_registros_todos_suma_equipos_y_local_sin_duplicados(self) -> None:
        custom = self.base / "trabajo_custom"
        for eq in ("PC", "LAPTOP"):
            (custom / "registros" / eq / "orquestador").mkdir(parents=True)
            (custom / "registros" / eq / "t.jsonl").write_text("x", encoding="utf-8")
        (custom / "registros" / "PC" / "orquestador" / "i.md").write_text("x", encoding="utf-8")
        (custom / "registros" / "SUELTO.txt").write_text("x", encoding="utf-8")
        local = self.home / "antigravity" / "memory" / "registros"
        local.mkdir(parents=True)
        (local / "t.jsonl").write_text("x", encoding="utf-8")
        with mock.patch.dict(os.environ, {"NOVA_TRABAJO": str(custom)}):
            r = R.registros_todos("t.jsonl")
            self.assertEqual(len(r), 3)
            self.assertEqual(len({str(x) for x in r}), 3)
            self.assertEqual(len(R.registros_todos("orquestador/i.md")), 1)
            self.assertEqual(R.registros_todos("no_existe.log"), [])
        self.assertEqual(R.registros_todos("t.jsonl"), [local / "t.jsonl"])

    def test_cli_json_incluye_registros(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            R._main(["--json"])
        self.assertIn("registros", json.loads(buf.getvalue()))

    def test_memoria_temporal_banco_medios(self) -> None:
        custom = self.base / "trabajo_custom"
        with mock.patch.dict(os.environ, {"NOVA_TRABAJO": str(custom)}):
            self.assertEqual(R.memoria_viva_dir(crear=False), custom / "memoria")
            self.assertEqual(R.temporal_dir(crear=False), custom / "temporal")
            self.assertEqual(R.banco_medios_dir(crear=False), custom / "banco_medios")
            self.assertFalse(custom.exists())
            self.assertTrue(R.temporal_dir(crear=True).is_dir())
        loc = self.home / "antigravity"
        self.assertEqual(R.memoria_viva_dir(crear=False), loc / "memory")
        self.assertEqual(R.temporal_dir(crear=False), loc / "temporal")
        self.assertEqual(R.banco_medios_dir(crear=False), loc / "herramientas" / "diseno" / "datos" / "banco_medios")

    def test_cli_json_incluye_memoria_temporal_banco(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            R._main(["--json"])
        datos = json.loads(buf.getvalue())
        for clave in ("memoria_viva", "temporal", "banco_medios"):
            self.assertIn(clave, datos)


if __name__ == "__main__":
    unittest.main()
