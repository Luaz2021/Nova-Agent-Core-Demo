"""Tests unitarios de nova_trabajo (solo carpetas temporales)."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import nova_rutas as R
import nova_trabajo as T


def _escribir(ruta: Path, texto: str, mtime: float | None = None) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    if mtime is not None:
        os.utime(ruta, (mtime, mtime))
    return ruta


class TestNovaTrabajo(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.trabajo = self.base / "mi nube" / "trabajo"
        self.home_gemini = self.base / "gemini_home"
        self.perfil = self.base / "perfil_usuario"
        self.local_app = self.base / "local_app"
        self.perfil.mkdir()

        self.env = mock.patch.dict(
            os.environ,
            {
                "NOVA_TRABAJO": str(self.trabajo),
                "NOVA_HOME": str(self.home_gemini),
                "USERPROFILE": str(self.perfil),
                "HOME": str(self.perfil),
                "LOCALAPPDATA": str(self.local_app),
                "XDG_DATA_HOME": str(self.local_app),
                "NOVA_EQUIPO": "PC_TEST",
            },
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def _poblar_escenario(self) -> None:
        t_viejo = 1700000000.0
        t_nuevo = 1710000000.0

        # Local (antigravity\...)
        local = self.home_gemini / "antigravity"
        _escribir(local / "scratch" / "solo_local.txt", "del local", t_nuevo)
        _escribir(local / "scratch" / "igual.txt", "mismo contenido", t_nuevo)
        _escribir(local / "scratch" / "conflicto_local_gana.txt", "version local nueva", t_nuevo)
        _escribir(local / "scratch" / "conflicto_alli_gana.txt", "version local vieja", t_viejo)
        # Ignorados
        _escribir(local / "scratch" / "__pycache__" / "mod.cpython-312.pyc", "bin", t_nuevo)
        _escribir(local / "scratch" / "app" / "node_modules" / "pkg" / "index.js", "js", t_nuevo)
        _escribir(local / "scratch" / "suelto.pyc", "pyc", t_nuevo)
        _escribir(local / "documentos_generados" / "informe.md", "doc 1", t_nuevo)
        _escribir(local / "proyectos" / "ficha_b.md", "proyecto B", t_nuevo)

    def _orden(self, *args: str) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            rc = T.main(list(args))
        return rc, buf.getvalue()

    def test_sin_carpeta_elegida_todo_es_local_y_no_hay_nada_que_llevar(self) -> None:
        with mock.patch.dict(os.environ, {"NOVA_TRABAJO": ""}):
            rc, salida = self._orden("estado")
            self.assertEqual(rc, 0)
            self.assertIn("lo normal", salida)
            self.assertEqual(self._orden("migra")[0], 2)
            self.assertEqual(R.scratch_dir(crear=False), self.home_gemini / "antigravity" / "scratch")

    def test_elegir_usar_desconectar_y_quitar(self) -> None:
        with mock.patch.dict(os.environ, {"NOVA_TRABAJO": ""}):
            _escribir(self.home_gemini / "antigravity" / "scratch" / "a.txt", "hola")
            self.assertEqual(self._orden("elegir", str(self.trabajo))[0], 0)
            self.assertEqual(R.trabajo_raiz(), self.trabajo.resolve())
            self.assertEqual(self._orden("estado")[0], 1)
            self.assertEqual(self._orden("migra")[0], 0)
            self.assertEqual((self.trabajo / "scratch" / "a.txt").read_text(encoding="utf-8"), "hola")
            # disco sin conectar: se sigue en local y se dice
            self.trabajo.rename(self.trabajo.with_name("desconectado"))
            self.assertIsNone(R.trabajo_raiz())
            rc, salida = self._orden("estado")
            self.assertEqual(rc, 2)
            self.assertIn("NO SE VE", salida)
            self.trabajo.with_name("desconectado").rename(self.trabajo)
            self.assertEqual(self._orden("elegir", "--quitar")[0], 0)
            self.assertIsNone(R.trabajo_elegido())
            self.assertTrue((self.trabajo / "scratch" / "a.txt").is_file())

    def test_elegir_rechaza_carpetas_que_no_valen(self) -> None:
        with mock.patch.dict(os.environ, {"NOVA_TRABAJO": ""}):
            (self.home_gemini / "antigravity").mkdir(parents=True)
            for mala in ("relativa/x", str(self.home_gemini / "antigravity" / "scratch"), str(self.home_gemini), str(self.base)):
                self.assertEqual(self._orden("elegir", mala)[0], 2, mala)
            self.assertEqual(self._orden("elegir")[0], 2)
            self.assertIsNone(R.trabajo_elegido())

    def test_builds_no_acepta_una_salida_que_borraria_codigo(self) -> None:
        proy = self.base / "web"
        _escribir(proy / "src" / "main.js", "1")
        for mala in ("src", "..", ".", "a/b", ".git", ""):
            self.assertEqual(self._orden("builds", str(proy), "--comando", "", "--salida", mala)[0], 2, mala)
        self.assertTrue((proy / "src" / "main.js").is_file())

    def test_estado_falta_migrar_y_luego_ok(self) -> None:
        self._poblar_escenario()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = T.cmd_estado()
        self.assertEqual(rc, 1)
        self.assertIn("FALTA MIGRAR", buf.getvalue())

        with redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_migra(simula=False), 0)

        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = T.cmd_estado()
        self.assertEqual(rc2, 0)
        self.assertIn("TODO EN SU SITIO", buf2.getvalue())

    def test_migra_simula_no_escribe_nada(self) -> None:
        self._poblar_escenario()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = T.cmd_migra(simula=True)
        self.assertEqual(rc, 0)
        salida = buf.getvalue()
        self.assertIn("SIMULACION", salida)
        self.assertIn("TOTAL: copiados=6, iguales=0, conflictos=0", salida)
        self.assertFalse(self.trabajo.exists())
        self.assertFalse((self.home_gemini / "antigravity" / "backups").exists())
        self.assertTrue((self.home_gemini / "antigravity" / "scratch" / "solo_local.txt").is_file())

    def test_migra_registros_copia_sin_borrar_ni_pisar(self) -> None:
        local = self.home_gemini / "antigravity" / "memory" / "registros"
        _escribir(local / "telemetria_hooks.jsonl", "local")
        _escribir(local / "doctor.log", "local")
        _escribir(local / "ya_esta.txt", "local")
        _escribir(local / "foto.png", "no")
        _escribir(local / "orquestador" / "inf.md", "md")
        dest = self.trabajo / "registros" / "PC_TEST"
        _escribir(dest / "ya_esta.txt", "de alli")

        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(T.cmd_migra(simula=True), 0)
        self.assertIn("registros", buf.getvalue())
        self.assertFalse((dest / "doctor.log").exists())

        buf_e = io.StringIO()
        with redirect_stdout(buf_e):
            T.cmd_estado()
        self.assertIn("3 archivos locales sin copiar", buf_e.getvalue())

        with redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_migra(simula=False), 0)
        self.assertEqual((dest / "telemetria_hooks.jsonl").read_text(encoding="utf-8"), "local")
        self.assertEqual((dest / "ya_esta.txt").read_text(encoding="utf-8"), "de alli")
        self.assertTrue((dest / "orquestador" / "inf.md").is_file())
        self.assertFalse((dest / "foto.png").exists())
        self.assertTrue((local / "doctor.log").is_file())  # los locales no se borran

    def test_migra_registros_mezcla_historico_una_vez(self) -> None:
        local = self.home_gemini / "antigravity" / "memory" / "registros"
        _escribir(local / "telemetria_hooks.jsonl", "viejo\n")
        dest = self.trabajo / "registros" / "PC_TEST"
        _escribir(dest / "telemetria_hooks.jsonl", "nuevo\n")  # el hook ya escribio en la carpeta
        with redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_migra(simula=False), 0)
            self.assertEqual(T.cmd_migra(simula=False), 0)  # segunda vez: no repite
        self.assertEqual((dest / "telemetria_hooks.jsonl").read_text(encoding="utf-8"), "viejo\nnuevo\n")

    def test_migra_registros_copiado_no_se_mezcla_despues(self) -> None:
        local = self.home_gemini / "antigravity" / "memory" / "registros"
        _escribir(local / "doctor.log", "viejo\n")
        dest = self.trabajo / "registros" / "PC_TEST"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_migra(simula=False), 0)
        _escribir(dest / "doctor.log", "viejo\nnuevo\n")  # el Doctor sigue escribiendo en la carpeta
        with redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_migra(simula=False), 0)
        self.assertEqual((dest / "doctor.log").read_text(encoding="utf-8"), "viejo\nnuevo\n")

    def _poblar_memoria_temporal_banco(self) -> Path:
        local = self.home_gemini / "antigravity"
        _escribir(local / "memory" / "ultimo_contexto_puente.md", "puente local")
        _escribir(local / "memory" / "chat_logs" / "chat_1.txt", "chat")
        _escribir(local / "memory" / "emergency_checkpoints" / "last.md", "cp")
        _escribir(local / "memory" / "doctor_estado.json", "{}")        # NO viaja
        _escribir(local / "memory" / "equipos.json", "{}")              # NO viaja
        _escribir(local / "memory" / "registros" / "x.log", "reg")      # lo gestiona _migrar_registros
        _escribir(local / "temporal" / "2026-12" / "adj.png", "img")
        _escribir(local / "temporal" / "INDICE.md", "indice local")
        _escribir(local / "herramientas" / "diseno" / "datos" / "banco_medios" / "indice.json", "{}")
        _escribir(local / "herramientas" / "diseno" / "datos" / "banco_medios" / "fotos" / "a.webp", "w")
        return local

    def test_migra_memoria_temporal_banco_copia_solo_lo_que_falta_y_no_borra(self) -> None:
        local = self._poblar_memoria_temporal_banco()
        _escribir(self.trabajo / "temporal" / "INDICE.md", "indice de alli")  # distinto: se conserva el de la carpeta

        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(T.cmd_migra(simula=True), 0)
        self.assertIn("memoria:", buf.getvalue())
        self.assertFalse((self.trabajo / "memoria").exists())
        self.assertFalse((self.trabajo / "banco_medios").exists())

        with redirect_stdout(io.StringIO()):
            self.assertEqual(T.cmd_migra(simula=False), 0)
        mem = self.trabajo / "memoria"
        self.assertEqual((mem / "ultimo_contexto_puente.md").read_text(encoding="utf-8"), "puente local")
        self.assertTrue((mem / "chat_logs" / "chat_1.txt").is_file())
        self.assertTrue((mem / "emergency_checkpoints" / "last.md").is_file())
        self.assertFalse((mem / "doctor_estado.json").exists())
        self.assertFalse((mem / "equipos.json").exists())
        self.assertFalse((mem / "registros").exists())
        self.assertTrue((self.trabajo / "temporal" / "2026-12" / "adj.png").is_file())
        self.assertEqual((self.trabajo / "temporal" / "INDICE.md").read_text(encoding="utf-8"), "indice de alli")
        self.assertTrue((self.trabajo / "banco_medios" / "indice.json").is_file())
        self.assertTrue((self.trabajo / "banco_medios" / "fotos" / "a.webp").is_file())
        # los locales siguen intactos
        self.assertTrue((local / "memory" / "chat_logs" / "chat_1.txt").is_file())
        self.assertTrue((local / "temporal" / "INDICE.md").is_file())
        self.assertTrue((local / "herramientas" / "diseno" / "datos" / "banco_medios" / "indice.json").is_file())

    def test_estado_cuenta_pendientes_de_memoria_temporal_banco(self) -> None:
        self._poblar_memoria_temporal_banco()
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = T.cmd_estado()
        salida = buf.getvalue()
        self.assertEqual(rc, 1)
        self.assertIn("-> memoria: 3 archivos sin copiar", salida)
        self.assertIn("-> temporal: 2 archivos sin copiar", salida)
        self.assertIn("-> banco_medios: 2 archivos sin copiar", salida)
        with redirect_stdout(io.StringIO()):
            T.cmd_migra(simula=False)
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = T.cmd_estado()
        self.assertEqual(rc2, 0)
        self.assertIn("-> memoria: 0 archivos sin copiar", buf2.getvalue())

    def _migra(self, **kw) -> str:
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(T.cmd_migra(**kw), 0)
        return buf.getvalue()

    def test_migra_rapida_no_lee_los_de_igual_ficha_y_lo_dice(self) -> None:
        """22/12: mismo tamano y fecha no se leen, pero se avisa; --a-fondo caza el contenido distinto."""
        t = 1700000000.0
        local = self.home_gemini / "antigravity"
        _escribir(local / "scratch" / "a.txt", "AAAA", t)
        _escribir(self.trabajo / "scratch" / "a.txt", "BBBB", t)  # mismo tamano y fecha, distinto contenido
        _escribir(local / "temporal" / "b.txt", "AAAA", t)
        _escribir(self.trabajo / "temporal" / "b.txt", "BBBB", t)
        with mock.patch.object(T, "_sha256", side_effect=AssertionError("no debe leer")):
            rapida = self._migra(simula=True)
        self.assertIn("OJO: 2 de los iguales", rapida)
        self.assertIn("SIN LEERLOS", rapida)
        fondo = self._migra(simula=True, a_fondo=True)
        self.assertIn("conflictos=2", fondo.split("TOTAL")[1])
        self.assertNotIn("OJO", fondo)

    def test_migra_rapida_si_lee_cuando_cambia_la_fecha(self) -> None:
        _escribir(self.home_gemini / "antigravity" / "scratch" / "a.txt", "AAAA", 1700000000.0)
        _escribir(self.trabajo / "scratch" / "a.txt", "BBBB", 1700000001.0)
        salida = self._migra(simula=True)
        self.assertIn("conflictos=1", salida.split("TOTAL")[1])
        self.assertNotIn("OJO", salida)

    def test_migra_real_lee_siempre_lo_local_que_se_mueve(self) -> None:
        t = 1700000000.0
        local = self.home_gemini / "antigravity" / "scratch"
        _escribir(local / "a.txt", "AAAA", t)
        _escribir(self.trabajo / "scratch" / "a.txt", "BBBB", t)
        self._migra(simula=False)
        textos = {p.read_text(encoding="utf-8") for p in (self.trabajo / "scratch").glob("a*.txt")}
        self.assertEqual(textos, {"AAAA", "BBBB"})  # ninguna version se pierde

    def test_migra_real_conflictos_ignorados_respaldo_e_idempotencia(self) -> None:
        self._poblar_escenario()
        # Lo que ya habia en la carpeta elegida
        _escribir(self.trabajo / "scratch" / "conflicto_local_gana.txt", "version de alli vieja", 1700000000.0)
        _escribir(self.trabajo / "scratch" / "conflicto_alli_gana.txt", "version de alli nueva", 1710000000.0)

        with redirect_stdout(io.StringIO()):
            rc = T.cmd_migra(simula=False)
        self.assertEqual(rc, 0)

        # Archivos copiados correctamente
        self.assertEqual((self.trabajo / "scratch" / "solo_local.txt").read_text(encoding="utf-8"), "del local")
        self.assertEqual((self.trabajo / "scratch" / "igual.txt").read_text(encoding="utf-8"), "mismo contenido")
        self.assertEqual((self.trabajo / "documentos" / "informe.md").read_text(encoding="utf-8"), "doc 1")
        self.assertEqual((self.trabajo / "proyectos" / "ficha_b.md").read_text(encoding="utf-8"), "proyecto B")

        # Conflicto 1: local mas nuevo gana, lo que habia queda al lado con .de_previo-AAAAMMDD
        self.assertEqual(
            (self.trabajo / "scratch" / "conflicto_local_gana.txt").read_text(encoding="utf-8"),
            "version local nueva",
        )
        copias_previas = list((self.trabajo / "scratch").glob("conflicto_local_gana.de_previo-*.txt"))
        self.assertEqual(len(copias_previas), 1)
        self.assertEqual(copias_previas[0].read_text(encoding="utf-8"), "version de alli vieja")

        # Conflicto 2: lo de alli mas nuevo gana, local queda al lado con .de_PC_TEST-AAAAMMDD
        self.assertEqual(
            (self.trabajo / "scratch" / "conflicto_alli_gana.txt").read_text(encoding="utf-8"),
            "version de alli nueva",
        )
        copias_local = list((self.trabajo / "scratch").glob("conflicto_alli_gana.de_PC_TEST-*.txt"))
        self.assertEqual(len(copias_local), 1)
        self.assertEqual(copias_local[0].read_text(encoding="utf-8"), "version local vieja")

        # Ignorados nunca viajan a la carpeta
        self.assertFalse((self.trabajo / "scratch" / "__pycache__").exists())
        self.assertFalse((self.trabajo / "scratch" / "app" / "node_modules").exists())
        self.assertFalse((self.trabajo / "scratch" / "suelto.pyc").exists())

        # Carpetas locales movidas a backups y sustituidas por sala de espera con LEEME.md
        hoy = datetime.now().strftime("%Y-%m-%d")
        resp_scratch = self.home_gemini / "antigravity" / "backups" / f"trabajo_{hoy}" / "scratch_local_PC_TEST"
        self.assertTrue((resp_scratch / "solo_local.txt").is_file())
        leeme = self.home_gemini / "antigravity" / "scratch" / "LEEME.md"
        self.assertTrue(leeme.is_file())
        self.assertEqual(len(leeme.read_text(encoding="utf-8").splitlines()), 3)
        self.assertEqual(len(list((self.home_gemini / "antigravity" / "scratch").iterdir())), 1)

        # Informe escrito en _migracion
        informes = list((self.trabajo / "_migracion").glob("migracion_*_PC_TEST.md"))
        self.assertEqual(len(informes), 1)

        # Idempotencia: segunda ejecucion no duplica archivos ni conflictos
        archivos_antes = sorted(
            str(p.relative_to(self.trabajo))
            for p in self.trabajo.rglob("*")
            if p.is_file() and "_migracion" not in p.parts
        )
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            rc2 = T.cmd_migra(simula=False)
        self.assertEqual(rc2, 0)
        self.assertIn("copiados=0", buf2.getvalue())
        self.assertIn("conflictos=0", buf2.getvalue())
        archivos_despues = sorted(
            str(p.relative_to(self.trabajo))
            for p in self.trabajo.rglob("*")
            if p.is_file() and "_migracion" not in p.parts
        )
        self.assertEqual(archivos_antes, archivos_despues)

    def test_builds_excluye_node_modules_y_devuelve_solo_salida(self) -> None:
        proy = self.trabajo / "proyectos" / "web_demo"
        _escribir(proy / "package.json", '{"name": "web_demo"}')
        _escribir(proy / "package-lock.json", "{}")
        _escribir(proy / "src" / "main.js", "console.log(1)")
        _escribir(proy / "node_modules" / "lib" / "a.js", "no copiar")
        _escribir(proy / ".next" / "cache.txt", "no copiar")

        # 1) Comando vacio: solo copia fuentes sin node_modules/.next
        with redirect_stdout(io.StringIO()):
            rc = T.ejecutar_builds(proy, comando="", salida="dist")
        self.assertEqual(rc, 0)
        destino_build = R.builds_dir("web_demo")
        self.assertTrue((destino_build / "src" / "main.js").is_file())
        self.assertFalse((destino_build / "node_modules").exists())
        self.assertFalse((destino_build / ".next").exists())

        # 2) Con ejecutor inyectado: usa npm ci + build y devuelve solo dist/
        llamadas: list[str] = []

        def fake_exec(cmd: str, cwd: Path) -> int:
            llamadas.append(cmd)
            if cmd == "npm ci":
                _escribir(cwd / "node_modules" / "dep" / "x.js", "instalado en local")
            elif cmd == "npm run build":
                _escribir(cwd / "dist" / "index.html", "<h1>ok</h1>")
            return 0

        # Borramos node_modules del proyecto origen para comprobar que no vuelve
        import shutil

        shutil.rmtree(proy / "node_modules")
        with redirect_stdout(io.StringIO()):
            rc2 = T.ejecutar_builds(proy, comando="npm run build", salida="dist", ejecutor=fake_exec)
        self.assertEqual(rc2, 0)
        self.assertEqual(llamadas, ["npm ci", "npm run build"])
        self.assertTrue((proy / "dist" / "index.html").is_file())
        self.assertFalse((proy / "node_modules").exists())


if __name__ == "__main__":
    unittest.main()
