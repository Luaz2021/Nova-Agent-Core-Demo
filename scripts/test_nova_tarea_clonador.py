"""nova_tarea --referencia llama al clonador donde esta de verdad (clonador/motor/clonar.py) y recoge lo que deja. Sin red."""
import os
import sys
from argparse import Namespace
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nova_tarea as T  # noqa: E402


def test_apunta_al_clonador_unico():
    assert T.CLONADOR == AQUI.parent / "clonador" / "motor" / "clonar.py"
    repo = Path(os.environ.get("NOVA_REPO") or AQUI.parent)
    if not (repo / "clonador" / "motor").is_dir():
        pytest.skip("sin clonador/ en esta copia")
    assert (repo / "clonador" / "motor" / "clonar.py").is_file()


def test_recoge_lo_que_deja_el_clonador(tmp_path, monkeypatch):
    clon = tmp_path / "salida" / "web"
    falso = tmp_path / "clonador" / "motor" / "clonar.py"
    falso.parent.mkdir(parents=True)
    falso.write_text(f"import sys\nfrom pathlib import Path\nd = Path({str(clon)!r})\nd.mkdir(parents=True)\n"
                     "(d / 'informe_pc.md').write_text(' '.join(sys.argv[1:]))\nprint('Listo en 3 s ->', d)\n", encoding="utf-8")
    monkeypatch.setattr(T, "CLONADOR", falso)
    assert T.modo_referencia(Namespace(referencia="https://ejemplo.test", paginas=3), tmp_path / "proy") == 0
    assert (tmp_path / "proy/nova_referencia/web/informe_pc.md").read_text() == "https://ejemplo.test --paginas=3"


def test_sin_clonador_lo_dice(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(T, "CLONADOR", tmp_path / "no" / "clonar.py")
    assert T.modo_referencia(Namespace(referencia="https://ejemplo.test", paginas=1), tmp_path) == 2
    assert "No encuentro el clonador" in capsys.readouterr().out
