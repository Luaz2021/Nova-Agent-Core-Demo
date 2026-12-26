"""Tests de revisar_despliegue.py con proyectos temporales (python test_revisar_despliegue.py)."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import revisar_despliegue as rd

PLANT = Path(__file__).resolve().parents[2] / "almacen" / "skills" / "estructura-proyectos" / "plantillas_despliegue"
if not PLANT.is_dir():
    _MOTIVO = "SALTADO: la skill estructura-proyectos instalada no trae plantillas_despliegue"
    if __name__ == "__main__":
        raise SystemExit(print(_MOTIVO))
    raise unittest.SkipTest(_MOTIVO)


def proyecto(tam, origen="python-fastapi", nivel="L", quitar=(), cambios=None):
    """Copia la plantilla a una carpeta temporal con qa.json de ese tamano."""
    d = Path(tempfile.mkdtemp(prefix="rd_"))
    p = d / "proy"
    shutil.copytree(PLANT / origen, p, ignore=shutil.ignore_patterns("node_modules"))
    if tam:
        (p / "qa.json").write_text(json.dumps({"tamano": tam}), encoding="utf-8")
    if nivel == "L":
        (p / "docs").mkdir(exist_ok=True)
        shutil.copy(PLANT / "docs" / "05-vuelta-atras.md", p / "docs" / "05-vuelta-atras.md")
    for q in quitar:
        t = p / q
        shutil.rmtree(t) if t.is_dir() else t.unlink()
    for rel, fn in (cambios or {}).items():
        f = p / rel
        f.write_text(fn(f.read_text(encoding="utf-8")), encoding="utf-8")
    return p


def run(p, tam=None):
    return rd.revisar(p, tam, usar_herramientas=False)


class T(unittest.TestCase):
    def tearDown(self):
        pass

    def test_plantillas_correctas_en_los_tres_tamanos(self):
        for origen in ("python-fastapi", "node"):
            for tam in "SML":
                p = proyecto(tam, origen)
                est, fallos, _, t = run(p)
                self.assertEqual((est, fallos, t), ("ok", [], tam), f"{origen} {tam}")

    def test_S_solo_pide_compose(self):
        p = proyecto("S", quitar=[".github", "Dockerfile", ".dockerignore", "docs"])
        self.assertEqual(run(p)[0], "ok")
        p = proyecto("S", quitar=[".github", "Dockerfile", "docker-compose.yml"])
        est, fallos, _, _ = run(p)
        self.assertEqual(est, "falla")
        self.assertTrue(any("docker-compose" in f for f in fallos))
        (p / "levantar.ps1").write_text("docker compose up --build\n")
        self.assertEqual(run(p)[0], "ok")

    def test_M_sin_CI_o_sin_dockerfile_falla(self):
        est, fallos, _, _ = run(proyecto("M", quitar=[".github"]))
        self.assertEqual(est, "falla")
        self.assertTrue(any("workflows" in f for f in fallos))
        est, fallos, _, _ = run(proyecto("M", quitar=["Dockerfile"]))
        self.assertTrue(any("falta Dockerfile" in f for f in fallos))

    def test_L_sin_vuelta_atras_falla(self):
        est, fallos, _, _ = run(proyecto("L", quitar=["docs"]))
        self.assertEqual(est, "falla")
        self.assertTrue(any("05-vuelta-atras" in f for f in fallos))

    def test_dockerfile_como_root(self):
        # sin USER
        p = proyecto("M", cambios={"Dockerfile": lambda t: t.replace("USER app\n", "")})
        est, fallos, _, _ = run(p)
        self.assertEqual(est, "falla")
        self.assertTrue(any("root" in f for f in fallos))
        # USER root explicito al final
        p = proyecto("M", cambios={"Dockerfile": lambda t: t.replace("USER app\n", "USER root\n")})
        self.assertTrue(any("USER root" in f for f in run(p)[1]))
        # USER app en la etapa de build no vale si la final es root
        txt = "FROM a AS b\nUSER app\nFROM c\nHEALTHCHECK CMD true\nCMD x\n"
        self.assertTrue(any("root" in f for f in rd.revisar_dockerfile(txt)))

    def test_dockerfile_sin_healthcheck(self):
        p = proyecto("M", cambios={"Dockerfile": lambda t: t.replace("HEALTHCHECK", "# HEALTHCHECK")})
        # la plantilla multi-linea: dejar la continuacion rota no importa, el HEALTHCHECK ya no cuenta
        self.assertTrue(any("HEALTHCHECK" in f for f in run(p)[1]))
        self.assertTrue(any("HEALTHCHECK" in f for f in rd.revisar_dockerfile("FROM a\nUSER u\nHEALTHCHECK NONE\n")))

    def test_ci_sin_tests(self):
        p = proyecto("M", cambios={".github/workflows/ci.yml": lambda t: t.replace("pytest -q", "echo hola")})
        est, fallos, _, _ = run(p)
        self.assertEqual(est, "falla")
        self.assertTrue(any("tests" in f for f in fallos))

    def test_ci_sin_escaneo(self):
        p = proyecto("M", cambios={".github/workflows/ci.yml": lambda t: t.replace("gitleaks", "otra").replace("pip-audit", "x")})
        fallos = run(p)[1]
        self.assertTrue(any("gitleaks" in f for f in fallos))
        self.assertTrue(any("dependencias" in f for f in fallos))

    def test_ci_deploy_comentado_no_cuenta_como_tests(self):
        p = proyecto("M", cambios={".github/workflows/ci.yml": lambda t: t.replace("- run: pytest -q", "# - run: pytest -q")})
        self.assertTrue(any("tests" in f for f in run(p)[1]))

    def test_secreto_en_compose(self):
        p = proyecto("M", cambios={"docker-compose.yml": lambda t: t.replace(
            "${POSTGRES_PASSWORD:?falta POSTGRES_PASSWORD en .env}", "hunter2hunter2")})
        est, fallos, _, _ = run(p)
        self.assertEqual(est, "falla")
        self.assertTrue(any("POSTGRES_PASSWORD" in f for f in fallos))
        # formato lista y URL con contrasena
        self.assertTrue(rd.revisar_secretos_compose("environment:\n  - API_KEY=abc123\n"))
        self.assertTrue(rd.revisar_secretos_compose("  DATABASE_URL: postgres://u:clave\x40db/x\n"))
        self.assertEqual(rd.revisar_secretos_compose("  DATABASE_URL: postgres://u:${P}\x40db/x\n  X_PASSWORD_FILE: /run/s\n"), [])

    def test_env_example_con_valores(self):
        p = proyecto("M", cambios={".env.example": lambda t: t + "SECRET_KEY=abc\n"})
        self.assertTrue(any(".env.example" in f for f in run(p)[1]))

    def test_sin_tamano_avisa_y_no_falla(self):
        p = proyecto(None)
        self.assertEqual(run(p)[0], "sin_tamano")
        self.assertEqual(rd.main([str(p)]), 0)

    def test_salida_una_linea_y_codigos(self):
        import contextlib
        import io
        p = proyecto("M")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rd.main([str(p)])
        self.assertEqual(code, 0)
        self.assertEqual(len(buf.getvalue().strip().splitlines()), 1)
        self.assertTrue(buf.getvalue().startswith("OK despliegue (M)"))
        p = proyecto("M", quitar=[".github"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rd.main([str(p)])
        self.assertEqual(code, 1)
        self.assertIn("FALLA", buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
