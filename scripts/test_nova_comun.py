"""Tests de nova_comun v4.0: rutas, Python del entorno, procesos y tareas en los tres sistemas.
Lo que describe una tarea (vbs, plist, unidad de systemd) se comprueba para los tres desde cualquiera; ponerla de verdad no."""

from __future__ import annotations

import plistlib
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun as C

CMD = ("/ruta con espacio/python", "/x/guion.py", "--modo", 'a"b', "100%", "$HOME")


def _entorno(base: Path, *archivos: str) -> Path:
    for a in archivos:
        (base / a).parent.mkdir(parents=True, exist_ok=True)
        (base / a).touch()
    return base


@pytest.mark.parametrize(("sistema", "ventana", "esperado"), [
    ("win32", True, "Scripts/python.exe"), ("win32", False, "Scripts/pythonw.exe"),
    ("darwin", True, "bin/python3"), ("linux", False, "bin/python3")])
def test_python_entorno(tmp_path, monkeypatch, sistema, ventana, esperado):
    e = _entorno(tmp_path, "Scripts/python.exe", "Scripts/pythonw.exe", "bin/python3", "bin/python")
    monkeypatch.setattr(C.sys, "platform", sistema)
    assert C.python_entorno(e, ventana) == e / esperado


def test_python_entorno_que_no_esta(tmp_path):
    assert C.python_entorno(tmp_path / "nada") is None


def test_python_nova_sin_entorno_usa_el_que_ejecuta(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "NOVA_HOME", tmp_path)
    assert C.python_nova().parent == Path(sys.executable).parent


@pytest.mark.parametrize("sistema", ["darwin", "linux"])
def test_sin_ventana_no_pasa_banderas_fuera_de_windows(monkeypatch, sistema):
    monkeypatch.setattr(C.sys, "platform", sistema)
    assert C.sin_ventana() == {}


def test_lanzar_fondo_deja_registro_y_matar_arbol(tmp_path):
    reg = tmp_path / "logs" / "x.log"
    p = C.lanzar_fondo([sys.executable, "-c", "import sys,time; print('vivo', flush=True); time.sleep(60)"], reg)
    try:
        for _ in range(100):
            if reg.read_bytes().strip() == b"vivo":
                break
            time.sleep(0.05)
        assert reg.read_bytes().strip() == b"vivo"
        assert C.pid_vivo(p.pid)
    finally:
        C.matar_arbol(p.pid)
        p.wait(timeout=10)
    assert not C.pid_vivo(p.pid)


def test_lanzar_fondo_guarda_el_error_del_hijo(tmp_path):
    reg = tmp_path / "x.log"
    p = C.lanzar_fondo([sys.executable, "-c", "raise RuntimeError('no arranca')"], reg)
    p.wait(timeout=20)
    assert "no arranca" in reg.read_text(encoding="utf-8", errors="replace")


def test_lanzar_fondo_programa_que_no_existe(tmp_path):
    with pytest.raises(OSError):
        C.lanzar_fondo([tmp_path / "no_existe"], tmp_path / "x.log")


@pytest.mark.parametrize("mal", [{}, {"cada_min": 5, "hora": "03:00"}, {"hora": "25:00"}, {"cada_min": 2000}])
def test_tarea_mal_definida(mal):
    with pytest.raises(ValueError):
        C.Tarea("prueba", CMD, **mal)


def test_nombre_de_tarea_no_sale_de_su_carpeta():
    with pytest.raises(ValueError):
        C.Tarea("../otra", CMD, al_iniciar=True)


def test_tarea_macos():
    (ruta, datos), = C.archivos_tarea(C.Tarea("doctor", CMD, hora="03:30"), "darwin").items()
    d = plistlib.loads(datos)
    assert ruta.as_posix().endswith("Library/LaunchAgents/nova.doctor.plist")
    assert d["ProgramArguments"] == list(CMD)
    assert d["StartCalendarInterval"] == {"Hour": 3, "Minute": 30}


def test_tarea_linux():
    a = C.archivos_tarea(C.Tarea("doctor", CMD, cada_min=15), "linux")
    servicio, reloj = (v.decode() for v in a.values())
    assert 'ExecStart="/ruta con espacio/python" "/x/guion.py" "--modo" "a\\"b" "100%%" "$$HOME"' in servicio
    assert "OnUnitActiveSec=15min" in reloj
    assert C._ordenes_tarea(C.Tarea("doctor", CMD, cada_min=15), sistema="linux")[-1][-1] == "nova-doctor.timer"
    assert len(C.archivos_tarea(C.Tarea("guardian", CMD, al_iniciar=True), "linux")) == 1


def test_tarea_windows():
    t = C.Tarea("doctor", (r"C:\Ana Maria\pythonw.exe", r"C:\x\g.py"), cada_min=15)
    (ruta, datos), = C.archivos_tarea(t, "win32").items()
    assert '"""C:\\Ana Maria\\pythonw.exe"" C:\\x\\g.py"' in datos.decode("utf-16")
    orden, = C._ordenes_tarea(t, sistema="win32")
    assert orden[:4] == ["schtasks", "/Create", "/TN", "Nova\\doctor"]
    assert C._ordenes_tarea(C.Tarea("g", CMD, al_iniciar=True), sistema="win32") == []


@pytest.mark.skipif(sys.platform != "win32", reason="wscript solo esta en Windows")
def test_el_vbs_de_windows_arranca_de_verdad(tmp_path):
    marca = tmp_path / "con espacio" / "marca.txt"
    marca.parent.mkdir()
    guion = marca.with_name("g.py")
    guion.write_text("import pathlib,sys; pathlib.Path(sys.argv[1]).write_text(sys.argv[2])", encoding="utf-8")
    vbs = tmp_path / "t.vbs"
    vbs.write_bytes(C._vbs_oculto((sys.executable, guion, marca, "hola a todos")).encode("utf-16"))
    subprocess.run(["wscript.exe", "//B", str(vbs)], timeout=20, check=True)
    for _ in range(200):
        if marca.exists() and marca.read_text():
            break
        time.sleep(0.05)
    assert marca.read_text() == "hola a todos"


def test_instalar_y_quitar_tarea_de_inicio(tmp_path, monkeypatch):
    """En carpetas temporales y sin llamar al sistema."""
    for v in ("APPDATA", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(v, str(tmp_path))
    monkeypatch.setattr(C.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(C.subprocess, "run", lambda o, **k: subprocess.CompletedProcess(o, 0, "", ""))
    t = C.Tarea("guardian", CMD, al_iniciar=True)
    assert C.instalar_tarea(t)[0] is False and not C.tarea_instalada(t)  # HOME de mentira: el equipo no se toca
    monkeypatch.setattr(C, "casa_de_pruebas", lambda: False)
    assert C.instalar_tarea(t) == (True, "puesta")
    assert C.tarea_instalada(t)
    C.quitar_tarea(t)
    assert not C.tarea_instalada(t)
