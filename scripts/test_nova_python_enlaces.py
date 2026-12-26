"""Los Python de Nova que pasan por un enlace dentro de AppData. Solo mira; el arreglo real (uv) no se prueba aqui."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_python_enlaces as P  # noqa: E402


def entorno(base: Path, home: Path) -> Path:
    (base / "Scripts").mkdir(parents=True)
    (base / "Scripts/python.exe").write_bytes(b"MZ")
    (base / "pyvenv.cfg").write_text(f"home = {home}\nversion = 3.14\n", encoding="utf-8")
    return base


@pytest.mark.skipif(os.name != "nt", reason="solo pasa en Windows")
def test_distingue_enlace_de_carpeta_normal(tmp_path, monkeypatch):
    real = tmp_path / "AppData/uv/cpython-3.14.1"
    real.mkdir(parents=True)
    enlace = tmp_path / "AppData/uv/cpython-3.14"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(enlace), str(real)], check=True, capture_output=True)
    con, sin = entorno(tmp_path / "e1", enlace), entorno(tmp_path / "e2", real)
    assert P.malo(con) and not P.malo(sin)
    notas = []
    monkeypatch.setattr(P, "entornos", lambda: [con, sin])
    P.revisar(lambda *a: notas.append(a))
    assert len(notas) == 1 and notas[0][1] == "OK" and notas[0][2].startswith("1 Python")
    monkeypatch.setattr(sys, "argv", ["x"])
    assert P.main() == 1 and "home = " + str(enlace) in (con / "pyvenv.cfg").read_text(encoding="utf-8")


@pytest.mark.skipif(os.name == "nt", reason="macOS y Linux")
def test_fuera_de_windows_no_hace_nada(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["x", "--aplicar"])
    assert P.main() == 0 and "Windows" in capsys.readouterr().out
