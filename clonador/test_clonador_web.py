"""El clonador esta entero, se importa, guarda donde debe y no pierde los clones de versiones anteriores.
No sale a internet ni escribe fuera de una carpeta temporal. Ejecutar: python test_clonador_web.py"""

import ast
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
MOTOR = AQUI / "motor"


def lanzar(args, cwd, casa, **extra):
    entorno = {k: v for k, v in os.environ.items() if k != "NOVA_CLONES"}
    entorno.update(HOME=str(casa), USERPROFILE=str(casa), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", **extra)
    return subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=90, encoding="utf-8", errors="replace", env=entorno)


class TestClonador(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.casa = self.tmp / "casa con espacio"
        self.casa.mkdir()

    def copia(self) -> Path:
        """Un clonador minimo instalado en la carpeta temporal (para no crear nada junto al de verdad)."""
        motor = self.tmp / "clonador" / "motor"
        motor.mkdir(parents=True)
        for n in ("rutas_clon.py", "_comun.sh"):
            shutil.copy2(MOTOR / n, motor / n)
        return motor

    def ruta(self, motor, **extra) -> Path:
        r = lanzar([sys.executable, "rutas_clon.py"], motor, self.casa, **extra)
        self.assertEqual(r.returncode, 0, r.stderr)
        return Path(r.stdout.strip())

    def test_todos_los_modulos_se_importan(self):
        # analizar y compania cambian sys.stdout al importarse: cada carpeta, en un proceso aparte
        for carpeta, minimo in ((MOTOR, 25), (AQUI / "herramientas", 2)):
            nombres = sorted(p.stem for p in carpeta.glob("*.py"))
            self.assertGreaterEqual(len(nombres), minimo)
            codigo = "import sys; sys.argv=['x']\n" + "\n".join(f"import {n}" for n in nombres)
            r = lanzar([sys.executable, "-B", "-c", codigo], carpeta, self.casa, NOVA_CLONES=str(self.tmp / "c"))
            self.assertEqual(r.returncode, 0, r.stderr[-800:])
        self.assertTrue((self.tmp / "c" / "workspace").is_dir())

    def test_no_escribe_junto_al_codigo(self):
        for p in AQUI.rglob("*.py"):
            # autopsia_collector: resto antiguo que nadie llama (ver INFORME)
            if p.name in ("rutas_clon.py", "autopsia_collector.py", Path(__file__).name) or "workspace" in p.parts:
                continue
            s = p.read_text(encoding="utf-8-sig")
            ast.parse(s)
            with self.subTest(p.name):
                self.assertNotRegex(s, r'(BASE|RAIZ)(\.parent)?\)? / "(workspace|radar)"')
                self.assertNotRegex(s, r'parent / "(workspace|fuentes_)')

    def test_instalacion_nueva_guarda_fuera_del_programa(self):
        motor = self.copia()
        self.assertEqual(self.ruta(motor), self.casa / "clones_web" / "workspace")
        self.assertFalse((motor.parent / "workspace").exists())

    def test_los_clones_antiguos_se_leen_donde_estan(self):
        motor = self.copia()
        viejo = motor.parent / "workspace" / "miweb" / "index.html"
        viejo.parent.mkdir(parents=True)
        viejo.write_text("mio", encoding="utf-8")
        self.assertEqual(self.ruta(motor), motor.parent / "workspace")
        self.assertEqual(viejo.read_text(encoding="utf-8"), "mio")
        self.assertFalse((self.casa / "clones_web").exists())

    def test_workspace_vacio_cuenta_como_nueva(self):
        motor = self.copia()
        (motor.parent / "workspace").mkdir()
        self.assertEqual(self.ruta(motor), self.casa / "clones_web" / "workspace")

    def test_la_variable_manda(self):
        motor = self.copia()
        (motor.parent / "workspace" / "miweb").mkdir(parents=True)
        self.assertEqual(self.ruta(motor, NOVA_CLONES=str(self.tmp / "otra")), self.tmp / "otra" / "workspace")

    def test_la_cache_ampliada_por_el_usuario_no_se_pierde(self):
        motor = self.copia()
        (motor / "f.json").write_text('{"mia": true}', encoding="utf-8")
        r = lanzar([sys.executable, "-c", "from rutas_clon import cache; print(cache('f.json').read_text(), cache('nueva.json').parent.is_dir())"],
                   motor, self.casa)
        self.assertEqual(r.stdout.strip(), '{"mia": true} True', r.stderr)

    def test_los_sh_encuentran_el_ultimo_clon(self):
        bash = shutil.which("bash")
        if not bash or "system32" in bash.lower() or "windowsapps" in bash.lower():  # el de WSL no ve este Python
            self.skipTest("sin bash")
        motor = self.copia()
        trabajo = motor.parent / "workspace"
        trabajo.mkdir()
        (trabajo / "ultimo_analisis.txt").write_text("/clones/mi web\n", encoding="utf-8")
        (motor / "prueba.sh").write_text('. "$(dirname "$0")/_comun.sh"\nabrir() { echo "abre:$1"; }\nabrir_revision\n', encoding="utf-8", newline="\n")
        r = lanzar([bash, "prueba.sh"], motor, self.casa, NOVA_PYTHON=Path(sys.executable).as_posix())
        self.assertEqual(r.stdout.strip(), "abre:/clones/mi web/construccion/revision.html", r.stderr)

    @unittest.skipUnless(sys.platform == "win32", "los .bat son de Windows")
    def test_los_bat_encuentran_el_ultimo_clon(self):
        motor = self.copia()
        for nombre in ("CLONAR.bat", "3_VERIFICAR.bat"):
            linea = [x for x in (MOTOR / nombre).read_text(encoding="utf-8").splitlines() if "rutas_clon.py" in x]
            self.assertEqual(len(linea), 1, nombre)
            (motor / "p.bat").write_bytes(("@echo off\r\nchcp 65001 >nul\r\n" + linea[0] + "\r\necho %WS%\r\n").encode())
            r = lanzar(["cmd", "/c", ".\\p.bat"], motor, self.casa, PY=sys.executable)
            self.assertEqual(Path(r.stdout.strip()), self.casa / "clones_web" / "workspace", r.stderr)

    def test_un_solo_clonador(self):
        self.assertTrue((MOTOR / "clonar.py").is_file())
        self.assertFalse((AQUI.parent / "herramientas" / "clonador_web").exists())


if __name__ == "__main__":
    unittest.main()
