"""Piezas comunes de las pruebas del instalador. Todo ocurre en carpetas temporales, con un HOME falso.

La casa de verdad no se toca: entorno() cambia HOME, USERPROFILE y APPDATA, y NOVA_PRUEBAS apaga el Doctor completo, los
servicios, el portapapeles y el reinicio de Antigravity. Cada prueba comprueba ademas que Python ve la casa falsa.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WIN = os.name == "nt"
ACT = "antigravity/scripts/actualizar_nova.py"


def entorno(casa: Path, repo: Path | None = None, **extra: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("NOVA_")
           and not k.upper().endswith(("_API_KEY", "_TOKEN")) and k.upper() not in ("HOMEDRIVE", "HOMEPATH")}
    env.update(HOME=str(casa), USERPROFILE=str(casa), APPDATA=str(casa / "AppData" / "Roaming"),
               LOCALAPPDATA=str(casa / "AppData" / "Local"), NOVA_PRUEBAS="1", NOVA_DOCTOR_SIN_PS="1", PYTHONUTF8="1",
               PYTHONDONTWRITEBYTECODE="1",
               # Con LOCALAPPDATA falso, 'py' y 'python' de Windows no ven ningun Python y se INSTALAN uno (y lo apuntan en el
               # registro de verdad). Por eso se fija el Python, va el primero en el PATH y se les prohibe instalar.
               NOVA_PYTHON=sys.executable, PYTHON_MANAGER_AUTOMATIC_INSTALL="false",
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
    env.update(extra)
    if repo:
        env["NOVA_REPO_RAW_URL"] = f"file:///{repo.as_posix().lstrip('/')}"
    return env


def borrar(carpeta: Path) -> None:
    def permiso(f, ruta, _):  # los objetos de git son de solo lectura
        os.chmod(ruta, stat.S_IWRITE)
        f(ruta)
    ruta = ("\\\\?\\" if WIN else "") + str(carpeta)
    shutil.rmtree(ruta, onerror=permiso)


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=prueba", "-c", "user.email=prueba@example.invalid",
                           "-c", "core.hooksPath=.sin_hooks", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", "-c", "core.protectNTFS=false", *args],
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout


def generar(repo: Path, version: str) -> dict:
    git(repo, "add", "-A")
    r = subprocess.run([sys.executable, str(repo / "herramientas_autor" / "generar_manifest.py"), "--version", version],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stdout + r.stderr)
    return json.loads((repo / "manifest_master.json").read_text(encoding="utf-8"))


PESADAS = ("almacen/", "herramientas/", "clonador/")  # 1.150 de los 1.300 archivos


def copia_de_trabajo(destino: Path, entera: bool) -> None:
    """Esta version, tal como esta ahora en la carpeta (con o sin commit), en un repositorio temporal."""
    for rel in git(REPO, "ls-files", "-co", "--exclude-standard", "-z").split("\0"):
        if rel and (REPO / rel).is_file() and (entera or not rel.startswith(PESADAS)):
            (destino / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / rel, destino / rel)
    git(destino.parent, "init", "-q", str(destino))


class Caso(unittest.TestCase):
    """Una carpeta temporal por prueba, con self.casa como HOME."""
    maxDiff = None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nv_")).resolve()
        self.addCleanup(borrar, self.tmp)
        self.casa = self.tmp / "José Pérez"  # espacio y tildes, como en tantos equipos
        self.casa.mkdir()
        self.gemini = self.casa / ".gemini"

    def correr(self, *orden: str, repo: Path | None = None, codigo: int | None = 0, entrada: str = "", **extra: str) -> str:
        r = subprocess.run([str(x) for x in orden], env=entorno(self.casa, repo, **extra), input=entrada, cwd=self.tmp,
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        salida = r.stdout + r.stderr
        if codigo is not None:
            self.assertEqual(r.returncode, codigo, salida[-3000:])
        self.assertNotIn("Traceback", salida)
        return salida

    def act(self, *args: str, repo: Path, codigo: int | None = 0, **extra: str) -> str:
        """El actualizador INSTALADO en la casa falsa."""
        return self.correr(sys.executable, self.gemini / ACT, *args, repo=repo, codigo=codigo, **extra)

    def texto(self, rel: str) -> str:
        return (self.gemini / rel).read_text(encoding="utf-8")

    def poner(self, rel: str, texto: str) -> None:
        p = self.gemini / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8", newline="\n")

    def igual(self, antes: dict[str, bytes], motivo: str = "") -> None:
        ahora = self.foto()
        self.assertEqual(sorted(k for k in {*antes, *ahora} if antes.get(k) != ahora.get(k)), [], motivo)

    def foto(self) -> dict[str, bytes]:
        """Todo lo que hay en ~/.gemini, menos lo que el propio actualizador lleva como cuaderno."""
        def cuenta(rel: str) -> bool:
            return not rel.startswith(("antigravity/backups/", "antigravity/.nova_actualizacion/",
                                       "antigravity/memory/actualizacion_", "antigravity/mapa_local.json",
                                       "antigravity/estado/", "config/hooks.json"))
        return {rel: p.read_bytes() for p in self.gemini.rglob("*") if p.is_file()
                and cuenta(rel := p.relative_to(self.gemini).as_posix())}
