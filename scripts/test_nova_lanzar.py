"""El puente arranca con el Python de Nova o dice por que no (aviso 23). Con HOME temporal y puerto libre."""
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nova_comun  # noqa: E402
import nova_lanzar as L  # noqa: E402


@pytest.fixture
def aislado(tmp_path, monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    monkeypatch.setenv("NOVA_BRAVE_PORT", str(puerto))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(L, "PUERTO_BRAVE", puerto)
    monkeypatch.setattr(L, "puente_responde", lambda p=puerto, f=L.puente_responde: f(p))
    monkeypatch.setattr(L, "registro", lambda pieza: tmp_path / f"{pieza}.log")
    monkeypatch.setattr(nova_comun, "python_nova", lambda ventana=True: Path(sys.executable))
    return tmp_path


def test_el_puente_arranca_y_no_se_duplica(aislado):
    pytest.importorskip("aiohttp")
    r = L.lanzar("brave", 20)
    try:
        assert r["ok"], r
        assert "ya estaba" in L.lanzar("brave")["texto"]
    finally:
        if "pid" in r:
            nova_comun.matar_arbol(r["pid"])


def test_python_sin_librerias_lo_dice_y_lo_apunta(aislado, monkeypatch):
    monkeypatch.setitem(L.PIEZAS, "brave", (*L.PIEZAS["brave"][:3], ("libreria_que_no_existe",)))
    r = L.lanzar("brave")
    assert not r["ok"] and "libreria_que_no_existe" in r["texto"]
    assert "NO ARRANCA" in (aislado / "brave.log").read_text(encoding="utf-8")


def test_si_muere_al_arrancar_cuenta_el_error(aislado, monkeypatch):
    roto = aislado / "roto.py"
    roto.write_text("raise RuntimeError('puente roto')\n", encoding="utf-8")
    monkeypatch.setitem(L.PIEZAS, "brave", ("puente", roto, (), ()))
    r = L.lanzar("brave")
    assert not r["ok"] and "puente roto" in r["texto"]


def test_antes_moria_sin_decir_nada(tmp_path):
    """El fallo del aviso 23: un Python sin aiohttp se cierra con error y, sin consola ni registro, no se ve."""
    r = subprocess.run([sys.executable, "-S", "-E", str(AQUI / "nova_brave_bridge_v3.py")], capture_output=True, text=True, timeout=30,
                       env={**os.environ, "USERPROFILE": str(tmp_path), "HOME": str(tmp_path)})
    assert r.returncode != 0 and "aiohttp" in r.stderr
