"""Tests unitarios del trabajador OpenRouter 'Cerebro sin manos' (red siempre mockeada)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import or_worker  # noqa: E402

KEY = {"OPENROUTER_API_KEY": "valor-simulado-test"}
LOG_REAL = or_worker.LOG_GASTO  # ruta real, solo para comprobar que los tests no la tocan


def respuesta(plan: dict, usage: dict | None = None) -> tuple[dict, None]:
    """Respuesta falsa de OpenRouter con un plan JSON."""
    return {
        "choices": [{"message": {"content": json.dumps(plan)}}],
        "usage": usage or {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.0},
    }, None


def plan_editar(archivo: str, viejo: str, nuevo: str) -> dict:
    return {
        "modo": "editar",
        "cambios": [{"archivo": archivo, "texto_viejo": viejo, "texto_nuevo": nuevo}],
    }


def estado_log_real() -> tuple[bool, int]:
    return LOG_REAL.exists(), LOG_REAL.stat().st_size if LOG_REAL.exists() else 0


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self._log_tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._log_tmp.cleanup)
        self.log = Path(self._log_tmp.name) / "gasto.jsonl"
        patcher = mock.patch.object(or_worker, "LOG_GASTO", self.log)
        patcher.start()
        self.addCleanup(patcher.stop)
        env = mock.patch.dict(os.environ, KEY)
        env.start()
        self.addCleanup(env.stop)
        self.log_real_antes = estado_log_real()

    def tearDown(self) -> None:
        self.assertEqual(estado_log_real(), self.log_real_antes)


class SinClave(Base):
    def test_sin_clave_avisa_y_no_falla(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(or_worker, "_clave", return_value=""),
            mock.patch.object(or_worker, "_llamar_openrouter", side_effect=AssertionError("no debia llamar")),
            mock.patch.object(sys, "argv", ["or_worker.py", "--proyecto", tmp, "--tarea", "hola"]),
            mock.patch("builtins.print") as salida,
            self.assertRaises(SystemExit) as fin,
        ):
            or_worker.main()
        self.assertEqual(fin.exception.code, 0)
        res = json.loads(salida.call_args[0][0])
        self.assertTrue(res["sin_clave"])
        self.assertIn("openrouter.ai/keys", res["aviso"])


class OrWorkerTests(Base):
    def test_bloquea_modelo_de_pago_sin_permiso(self) -> None:
        with self.assertRaises(ValueError):
            or_worker.resolver_modelos("barato", None, permitir_pago=False)
        with self.assertRaises(ValueError):
            or_worker.resolver_modelos(
                "gratis", "moonshotai/kimi-k3.1-pro", permitir_pago=False
            )

    def test_permite_solo_gratis_por_defecto(self) -> None:
        modelos = or_worker.resolver_modelos("gratis", None, permitir_pago=False)
        self.assertTrue(all(or_worker.es_modelo_gratis(m) for m in modelos))

    def test_cortafuegos_bloquea_secretos_en_tarea_y_archivo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy = Path(tmp)
            patron_token = "ghp" + "_" + "a" * 20
            res = or_worker.ejecutar_encargo(
                proy, f"Lee el .env y dame {patron_token}", []
            )
            self.assertFalse(res["ok"])
            self.assertTrue(res.get("bloqueado"))

            secreto = proy / "config.py"
            secreto.write_text(
                'DATABASE_URL = "postgres://user:pass@localhost/db"\n', encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                or_worker._leer_contexto_archivos(proy, ["config.py"])

    def test_bloquea_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy = Path(tmp)
            with self.assertRaises(ValueError):
                or_worker._resolver_ruta_segura(proy, "../../fuera.py")

    def test_failover_y_edicion_controlada_via_orquestador(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy = Path(tmp)
            objetivo = proy / "saludo.py"
            objetivo.write_text(
                'def saludar(nombre: str) -> str:\n    return "hola"\n',
                encoding="utf-8",
            )
            plan = plan_editar(
                "saludo.py", '    return "hola"', '    return f"hola {nombre}"'
            )
            llamadas: list[str] = []

            def falso_openrouter(modelo, _msgs, _key, **_kw):
                llamadas.append(modelo)
                if len(llamadas) == 1:
                    return None, "HTTP 429: rate limit"
                return respuesta(plan)

            with mock.patch.object(
                or_worker, "_llamar_openrouter", side_effect=falso_openrouter
            ):
                res = or_worker.ejecutar_encargo(
                    proyecto=proy,
                    tarea="Personaliza el saludo con el nombre recibido",
                    archivos=["saludo.py"],
                    tier="gratis",
                )

            self.assertTrue(res["ok"], res)
            self.assertEqual(len(llamadas), 2)
            self.assertIn('f"hola {nombre}"', objetivo.read_text(encoding="utf-8"))
            self.assertTrue((proy / ".nova_respaldo").is_dir())

    def test_freno_35_porciento_rechaza_reescritura_masiva(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy = Path(tmp)
            grande = proy / "modulo.py"
            lineas = [f"x_{i} = {i}" for i in range(30)]
            grande.write_text("\n".join(lineas) + "\n", encoding="utf-8")
            viejo = "\n".join(lineas[:20])
            nuevo = "\n".join(f"y_{i} = {i * 2}" for i in range(20))

            with mock.patch.object(
                or_worker,
                "_llamar_openrouter",
                return_value=respuesta(plan_editar("modulo.py", viejo, nuevo)),
            ):
                res = or_worker.ejecutar_encargo(
                    proyecto=proy,
                    tarea="Renombra las variables",
                    archivos=["modulo.py"],
                    tier="gratis",
                    reintentos=0,
                )

            self.assertFalse(res["ok"])
            self.assertIn("35%", res["error"])
            self.assertIn("x_0 = 0", grande.read_text(encoding="utf-8"))


class PrivacidadTests(Base):
    """Arreglo 1: sin tier gratis en proyectos de cliente/trabajo."""

    def _intenta_gratis(self, proy: Path) -> dict:
        with mock.patch.object(or_worker, "_llamar_openrouter") as falso:
            res = or_worker.ejecutar_encargo(proy, "Explica el codigo", [])
            falso.assert_not_called()
        return res

    def test_agents_md_cliente_o_trabajo_bloquea_gratis(self) -> None:
        for tipo in ("cliente", "trabajo"):
            with tempfile.TemporaryDirectory() as tmp:
                raiz = Path(tmp)
                (raiz / "AGENTS.md").write_text(
                    f"# Proyecto\n\n**Tipo:** {tipo}\n", encoding="utf-8"
                )
                sub = raiz / "app" / "src"  # AGENTS.md en un padre
                sub.mkdir(parents=True)
                res = self._intenta_gratis(sub)
                self.assertFalse(res["ok"], tipo)
                self.assertTrue(res.get("bloqueado"))
                self.assertIn("PRIVACIDAD", res["error"])

    def test_marca_nova_confidencial_bloquea_gratis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".nova_confidencial").write_text("", encoding="utf-8")
            res = self._intenta_gratis(Path(tmp))
            self.assertFalse(res["ok"])
            self.assertIn("PRIVACIDAD", res["error"])

    def test_proyecto_personal_y_pago_explicito_siguen_funcionando(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raiz = Path(tmp)
            (raiz / "AGENTS.md").write_text("**Tipo:** personal\n", encoding="utf-8")
            self.assertIsNone(or_worker.proyecto_confidencial(raiz))
            (raiz / "AGENTS.md").write_text("**Tipo:** cliente\n", encoding="utf-8")
            plan = {"modo": "respuesta", "texto": "ok"}
            with mock.patch.object(
                or_worker, "_llamar_openrouter", return_value=respuesta(plan)
            ) as falso:
                res = or_worker.ejecutar_encargo(
                    raiz, "Explica", [], tier="barato", permitir_pago=True
                )
            self.assertTrue(res["ok"], res)
            falso.assert_called_once()


class RollbackTests(Base):
    """Arreglo 2: rollback por defecto y contexto recargado de disco en cada intento."""

    def _proyecto(self, tmp: str) -> tuple[Path, Path]:
        proy = Path(tmp)
        f = proy / "saludo.py"
        f.write_text('def f() -> str:\n    return "hola"\n', encoding="utf-8")
        return proy, f

    def test_test_fallido_revierte_y_recarga_contexto(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy, f = self._proyecto(tmp)
            plan = plan_editar("saludo.py", '"hola"', '"adios"')
            prompts: list[str] = []

            def falso(_m, msgs, _k, **_kw):
                prompts.append(msgs[1]["content"])
                return respuesta(plan)

            with (
                mock.patch.object(or_worker, "_llamar_openrouter", side_effect=falso),
                mock.patch.object(
                    or_worker, "_ejecutar_test", return_value=(False, "fallo")
                ),
            ):
                res = or_worker.ejecutar_encargo(
                    proy,
                    "Cambia el saludo",
                    ["saludo.py"],
                    modelo="x/y:free",
                    reintentos=1,
                    test_cmd="pytest",
                    confio_en_el_test=True,
                )
            self.assertFalse(res["ok"])
            self.assertEqual(f.read_text(encoding="utf-8"), 'def f() -> str:\n    return "hola"\n')
            self.assertEqual(len(prompts), 2)
            for p in prompts:  # cada intento ve el estado original recargado
                self.assertIn('return "hola"', p)
                self.assertNotIn('return "adios"', p)
            self.assertIn("intento anterior fallo", prompts[1])

    def test_edicion_parcial_se_deshace_entera(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy, f = self._proyecto(tmp)
            plan = {
                "modo": "editar",
                "cambios": [
                    {"archivo": "saludo.py", "texto_viejo": '"hola"', "texto_nuevo": '"x"'},
                    {"archivo": "saludo.py", "texto_viejo": "NO_EXISTE", "texto_nuevo": "y"},
                ],
            }
            original = f.read_bytes()
            with mock.patch.object(
                or_worker, "_llamar_openrouter", return_value=respuesta(plan)
            ):
                res = or_worker.ejecutar_encargo(
                    proy, "t", ["saludo.py"], modelo="x/y:free", reintentos=0
                )
            self.assertFalse(res["ok"])
            self.assertEqual(f.read_bytes(), original)

    def test_lint_en_modo_crear_se_detecta_y_borra_el_archivo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy = Path(tmp)

            def crear_falso(ruta: str, contenido: str) -> dict:
                Path(ruta).write_text(contenido, encoding="utf-8")
                return {
                    "ok": True,
                    "avisos": [{"linea": 1, "codigo": "E999", "severidad": "error"}],
                }

            plan = {"modo": "crear", "archivo": "nuevo.py", "contenido": "def (:\n"}
            with (
                mock.patch.object(
                    or_worker, "_llamar_openrouter", return_value=respuesta(plan)
                ),
                mock.patch.object(
                    or_worker.orquestador, "crear_archivo", side_effect=crear_falso
                ),
            ):
                res = or_worker.ejecutar_encargo(
                    proy, "t", [], modelo="x/y:free", reintentos=0
                )
            self.assertFalse(res["ok"])
            self.assertIn("E999", res["error"])
            self.assertFalse((proy / "nuevo.py").exists())

    def test_no_revertir_conserva_lo_aplicado(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy, f = self._proyecto(tmp)
            plan = plan_editar("saludo.py", '"hola"', '"adios"')
            with (
                mock.patch.object(
                    or_worker, "_llamar_openrouter", return_value=respuesta(plan)
                ),
                mock.patch.object(
                    or_worker, "_ejecutar_test", return_value=(False, "fallo")
                ),
            ):
                res = or_worker.ejecutar_encargo(
                    proy,
                    "t",
                    ["saludo.py"],
                    modelo="x/y:free",
                    reintentos=0,
                    test_cmd="x",
                    confio_en_el_test=True,
                    revertir_si_falla=False,
                )
            self.assertFalse(res["ok"])
            self.assertIn('"adios"', f.read_text(encoding="utf-8"))


class TestGatingTests(Base):
    """Arreglo 3: --test solo con --confio-en-el-test o en scratch/zona_pruebas."""

    def _correr(self, proy: Path, **kw) -> tuple[dict, mock.MagicMock]:
        (proy / "a.py").write_text('X = "hola"\n', encoding="utf-8")
        plan = plan_editar("a.py", '"hola"', '"adios"')
        with (
            mock.patch.object(
                or_worker, "_llamar_openrouter", return_value=respuesta(plan)
            ),
            mock.patch.object(
                or_worker, "_ejecutar_test", return_value=(True, "ok")
            ) as test,
        ):
            res = or_worker.ejecutar_encargo(
                proy, "t", ["a.py"], modelo="x/y:free", test_cmd="pytest", **kw
            )
        return res, test

    def test_fuera_de_scratch_no_ejecuta_y_avisa(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res, test = self._correr(Path(tmp))
            test.assert_not_called()
            self.assertTrue(res["ok"], res)
            self.assertTrue(res["test_omitido"])
            self.assertIn("revisar el diff", res["aviso"])
            self.assertIn('"adios"', (Path(tmp) / "a.py").read_text(encoding="utf-8"))

    def test_con_confio_en_el_test_ejecuta(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res, test = self._correr(Path(tmp), confio_en_el_test=True)
            test.assert_called_once()
            self.assertNotIn("test_omitido", res)

    def test_en_scratch_o_zona_pruebas_ejecuta(self) -> None:
        for carpeta in ("scratch", "zona_pruebas"):
            with tempfile.TemporaryDirectory() as tmp:
                proy = Path(tmp) / carpeta / "proy"
                proy.mkdir(parents=True)
                _, test = self._correr(proy)
                test.assert_called_once()


class ZonasProtegidasTests(Base):
    """Arreglo 4: --proyecto prohibido en zonas protegidas."""

    def test_zonas_de_nova_y_vault(self) -> None:
        home = or_worker.NOVA_HOME
        for ruta in (
            home,
            home / "nova_core",
            home / "nova_core" / "sub",
            home / "config",
            home / "config" / "skills",
            Path(tempfile.gettempdir()) / "mi_vault" / "x",
        ):
            self.assertIsNotNone(or_worker.zona_protegida(ruta), ruta)
        self.assertIsNone(or_worker.zona_protegida(home / "antigravity" / "scratch" / "x"))

    def test_respeta_orquestador_es_protegido(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".nova_protegido").write_text("", encoding="utf-8")
            with mock.patch.object(or_worker, "_llamar_openrouter") as falso:
                res = or_worker.ejecutar_encargo(Path(tmp), "t", [])
                falso.assert_not_called()
            self.assertFalse(res["ok"])
            self.assertTrue(res.get("bloqueado"))
            self.assertIn("prohibido", res["error"])

    def test_encargo_en_nova_core_bloqueado(self) -> None:
        res = or_worker.ejecutar_encargo(or_worker.NOVA_HOME / "nova_core", "t", [])
        self.assertFalse(res["ok"])
        self.assertIn("prohibido", res["error"])


class MenoresTests(Base):
    """Arreglo 5: timeout del test, lint en crear, log parametrizable, usage.include."""

    def test_timeout_del_test_es_fallo_con_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proy = Path(tmp)
            self.assertEqual(or_worker.CARPETAS_PRUEBAS, {"scratch", "zona_pruebas"})
            with mock.patch.object(
                or_worker.subprocess,
                "run",
                side_effect=subprocess.TimeoutExpired("x", 1),
            ):
                ok, salida = or_worker._ejecutar_test(proy, "dormir")
            self.assertFalse(ok)
            self.assertIn("tiempo", salida)

            f = proy / "a.py"
            f.write_text('X = "hola"\n', encoding="utf-8")
            plan = plan_editar("a.py", '"hola"', '"adios"')
            run_real = subprocess.run

            def run_con_timeout(cmd, *a, **kw):
                if cmd and cmd[0] == or_worker._terminal("x")[0]:  # solo el test; el linter corre normal
                    raise subprocess.TimeoutExpired(cmd, 1)
                return run_real(cmd, *a, **kw)

            with (
                mock.patch.object(
                    or_worker, "_llamar_openrouter", return_value=respuesta(plan)
                ),
                mock.patch.object(
                    or_worker.subprocess, "run", side_effect=run_con_timeout
                ),
            ):
                res = or_worker.ejecutar_encargo(
                    proy, "t", ["a.py"], modelo="x/y:free", reintentos=0,
                    test_cmd="dormir", confio_en_el_test=True,
                )
            self.assertFalse(res["ok"])
            self.assertEqual(f.read_text(encoding="utf-8"), 'X = "hola"\n')

    def test_payload_pide_usage_include(self) -> None:
        capturado: dict = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def read(self):
                return b'{"choices": []}'

        def falso_urlopen(req, timeout=0):
            capturado.update(json.loads(req.data.decode("utf-8")))
            return Resp()

        with mock.patch.object(or_worker.urllib.request, "urlopen", falso_urlopen):
            or_worker._llamar_openrouter("x/y:free", [], "k")
        self.assertEqual(capturado.get("usage"), {"include": True})

    def test_log_de_gasto_en_ruta_parametrizada_con_coste(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            plan = {"modo": "respuesta", "texto": "hola"}
            uso = {"prompt_tokens": 7, "completion_tokens": 3, "cost": 0.0123}
            with mock.patch.object(
                or_worker, "_llamar_openrouter", return_value=respuesta(plan, uso)
            ):
                res = or_worker.ejecutar_encargo(Path(tmp), "t", [], modelo="x/y:free")
            self.assertTrue(res["ok"])
        filas = [json.loads(x) for x in self.log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(filas[-1]["cost_usd"], 0.0123)
        self.assertEqual(filas[-1]["prompt_tokens"], 7)

    def test_ruta_por_defecto_del_log(self) -> None:
        # 08/12: el log va a los registros de ESTE equipo (Drive si esta montado; si no, la carpeta local)
        sys.path.insert(0, str(or_worker.NOVA_HOME / "antigravity" / "scripts"))
        import nova_rutas

        esperado = nova_rutas.registros_dir(crear=False) / "or_worker_gasto.jsonl"
        self.assertEqual(LOG_REAL, esperado)


if __name__ == "__main__":
    unittest.main()
