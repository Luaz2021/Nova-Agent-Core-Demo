"""Lectura de claves: entorno, luego secrets.env; nunca se imprime un valor ni sale del equipo. HOME temporal, valores inventados."""
import ast
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_claves as N  # noqa: E402


@pytest.fixture(autouse=True)
def cofre(tmp_path, monkeypatch):
    monkeypatch.setattr(N, "SECRETS", tmp_path / "config" / "secrets.env")
    monkeypatch.setattr(N.nova_comun, "casa_de_pruebas", lambda: True)
    for n in ("PRUEBA_KEY", "OTRA_KEY"):
        monkeypatch.delenv(n, raising=False)


def test_entorno_gana_al_archivo(monkeypatch):
    N.guardar({"PRUEBA_KEY": "del_archivo"})
    assert N.clave("PRUEBA_KEY") == "del_archivo"
    monkeypatch.setenv("PRUEBA_KEY", "del_entorno")
    assert N.clave("PRUEBA_KEY") == "del_entorno"


def test_minusculas_alias_y_comentarios():
    N.SECRETS.parent.mkdir(parents=True)
    N.SECRETS.write_text("# PRUEBA_KEY=comentada\nPRUEBA_KEY=\nOTRA_KEY = dos \n", encoding="utf-8-sig")
    assert N.clave("PRUEBA_KEY") is None and N.clave("otra_key") == "dos" and N.clave("no_existe", "otra_key") == "dos"


def test_sin_archivo_no_falla_y_dice_como_ponerla():
    assert N.clave("PRUEBA_KEY") is None and N.falta("PRUEBA_KEY").startswith("Falta PRUEBA_KEY")


@pytest.mark.skipif(sys.platform == "win32", reason="permisos de macOS y Linux")
def test_solo_la_lee_el_usuario():
    N.guardar({"PRUEBA_KEY": "x"})
    assert N.SECRETS.stat().st_mode & 0o077 == 0


def test_clave_no_imprime_ni_escribe():
    arbol = ast.parse(Path(N.__file__).read_text(encoding="utf-8"))
    for f in (n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name in ("clave", "leer", "falta")):
        llamadas = {getattr(c.func, "attr", getattr(c.func, "id", "")) for c in ast.walk(f) if isinstance(c, ast.Call)}
        assert not llamadas & {"print", "write_text", "write", "urlopen", "run"}, f.name
