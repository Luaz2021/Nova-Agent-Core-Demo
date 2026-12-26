"""El Doctor y lo que comparte con el no cambian el equipo cuando el HOME es de mentira.

El 25/12 una bateria lanzo Doctores de verdad que cambiaron NOVA_PYTHON y NOVA_PYTHONW del usuario. Aqui se compara el
registro antes y despues. Primero se comprueba que la proteccion salta: si no salta, el test falla SIN llegar a escribir."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
ORIGEN = Path(os.environ["NOVA_REPO"]) / "scripts" if os.environ.get("NOVA_REPO") else AQUI
sys.path.insert(0, str(AQUI))
import nova_comun  # noqa: E402

SOLO_WINDOWS = pytest.mark.skipif(sys.platform != "win32", reason="solo Windows")


def variables() -> dict:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        return {n: v for n, v, _ in (winreg.EnumValue(k, i) for i in range(winreg.QueryInfoKey(k)[1]))}


def pythons_registrados() -> list:
    import winreg
    fuera = []

    def baja(ruta):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    fuera.append(ruta + "\\" + winreg.EnumKey(k, i))
                    baja(fuera[-1])
        except OSError:
            pass
    baja("Software\\Python")
    return fuera


def inicio_de_windows() -> list:
    r = powershell("[Environment]::GetFolderPath('Startup')", dict(os.environ))
    d = Path(r.stdout.strip() or ".")
    return sorted((f.name, f.stat().st_mtime) for f in d.iterdir()) if r.stdout.strip() and d.is_dir() else []


def powershell(orden: str, entorno: dict) -> subprocess.CompletedProcess:
    return subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", orden], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=60, env=entorno)


def sin_marcas(casa: Path) -> dict:
    """HOME de mentira SIN las variables de pruebas: lo tiene que notar el solo."""
    e = {k: v for k, v in os.environ.items() if k not in ("NOVA_PRUEBAS", "NOVA_DOCTOR_SIN_PS")}
    e.update(USERPROFILE=str(casa), HOME=str(casa), APPDATA=str(casa / "AppData/Roaming"), LOCALAPPDATA=str(casa / "AppData/Local"))
    return e


def test_se_nota_el_home_de_mentira(tmp_path, monkeypatch):
    for v in ("NOVA_PRUEBAS", "NOVA_DOCTOR_SIN_PS"):
        monkeypatch.delenv(v, raising=False)
    for v in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(v, str(tmp_path))
    assert nova_comun.casa_de_pruebas()
    for v in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(v, str(nova_comun.casa_real()))
    assert not nova_comun.casa_de_pruebas()
    monkeypatch.setenv("NOVA_PRUEBAS", "1")
    assert nova_comun.casa_de_pruebas()


@SOLO_WINDOWS
def test_nova_python_ps1_no_cambia_las_variables(tmp_path):
    ps = f". '{ORIGEN / 'nova_python.ps1'}'; "
    entorno = sin_marcas(tmp_path)
    r = powershell(ps + "Test-CasaPruebas", entorno)
    assert r.stdout.strip() == "True", r.stdout + r.stderr  # si esto falla, no se sigue
    antes = variables()
    r = powershell(ps + "Set-NovaPythonEnv", entorno)
    assert r.returncode == 0, r.stderr
    assert variables() == antes, "han cambiado las variables de usuario de verdad"


@SOLO_WINDOWS
def test_doctor_de_windows_entero_no_cambia_el_equipo(tmp_path):
    """El Doctor de verdad, con HOME de mentira y sin red util: revisa, escribe su estado en el temporal y nada mas."""
    sc = tmp_path / ".gemini/antigravity/scripts"
    sc.mkdir(parents=True)
    (tmp_path / ".gemini/antigravity/herramientas/voz/modelos/vosk-model-x").mkdir(parents=True)  # nada que descargar
    (tmp_path / "AppData/Local/ms-playwright/chromium-1").mkdir(parents=True)
    for f in ("nova_doctor.ps1", "nova_python.ps1"):
        (sc / f).write_bytes((ORIGEN / f).read_bytes())
    entorno = sin_marcas(tmp_path)
    assert powershell(f". '{sc / 'nova_python.ps1'}'; Test-CasaPruebas", entorno).stdout.strip() == "True"
    antes = variables(), pythons_registrados(), inicio_de_windows()
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(sc / "nova_doctor.ps1")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, env=entorno)
    assert (tmp_path / ".gemini/antigravity/memory/doctor_estado.json").is_file(), r.stdout + r.stderr
    assert "modo prueba" in r.stdout
    assert (variables(), pythons_registrados(), inicio_de_windows()) == antes


def test_doctor_py_no_llama_al_de_windows(tmp_path):
    sc = tmp_path / ".gemini/antigravity/scripts"
    sc.mkdir(parents=True)
    testigo = tmp_path / "se_ha_lanzado"
    (sc / "nova_doctor.ps1").write_text(f"New-Item -ItemType File '{testigo}'\n", encoding="utf-8")
    for f in ("nova_doctor.py", "nova_comun.py"):
        (sc / f).write_bytes((ORIGEN / f).read_bytes())
    r = subprocess.run([sys.executable, "-c", "import nova_doctor as d; d.doctor_windows()"], cwd=sc, capture_output=True, text=True,
                       timeout=60, env=sin_marcas(tmp_path))
    assert r.returncode == 0, r.stderr
    assert not testigo.exists()
