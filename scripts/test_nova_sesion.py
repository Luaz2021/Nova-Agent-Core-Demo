"""Guardian de sesion, guardado al cerrar y tareas diarias. En Windows se prueba la logica; launchd y systemd, sin probar."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun  # noqa: E402
import nova_lanzar  # noqa: E402
import nova_sesion as S  # noqa: E402
import registrar_nocturno as R  # noqa: E402

pytestmark = pytest.mark.skipif(not nova_comun.casa_de_pruebas(), reason="solo con el HOME temporal de probar.py")


@pytest.mark.parametrize("nombre,orden,si", [
    ("Antigravity", ["/Applications/Antigravity.app/Contents/MacOS/Antigravity"], True),
    ("antigravity", ["/usr/share/antigravity/antigravity"], True),
    ("antigravity", ["/usr/share/antigravity/antigravity", "--type=renderer"], False),
    ("Antigravity", ["Antigravity", "/x/sidecar_sdk/main.js"], False),
    ("python3", ["python3", "/home/ana/.gemini/antigravity/scripts/nova_sesion.py"], False)])
def test_reconoce_antigravity(nombre, orden, si):
    assert S.es_antigravity(nombre, orden) is si


@pytest.mark.parametrize("pedido,sale", [
    ({"modo": "bajar", "args": ["--si", "--forzar"]}, ("bajar", ["--si"])),
    ({"modo": "configurar", "args": ["--carpeta", "/x y", "--nombre"]}, ("configurar", ["--carpeta", "/x y"])),
    ({"modo": "desconectar"}, None), (["roto"], None), ({"modo": ["bajar"]}, None)])
def test_pedidos_de_sync_con_lista_blanca(pedido, sale):
    S.MEM.mkdir(parents=True, exist_ok=True)
    S.PEDIDO.write_text(json.dumps(pedido), encoding="utf-8")
    assert S.leer_pedido() == sale
    assert not S.PEDIDO.exists()


def test_la_aduana_va_siempre(tmp_path, monkeypatch):
    f = tmp_path / "v.py"
    f.write_text("", encoding="utf-8")
    for p in ("voz", "aduana", "voz_live"):
        monkeypatch.setitem(nova_lanzar.PIEZAS, p, (p, f, (), ()))
    monkeypatch.setattr(S, "VOZ_APAGADA", tmp_path / "apagada")
    monkeypatch.setattr(S, "hay_clave_gemini", lambda: False)
    assert S.piezas_que_tocan() == ["adjuntos", "memoria", "voz"]
    monkeypatch.setattr(S, "hay_clave_gemini", lambda: True)
    assert S.piezas_que_tocan() == ["adjuntos", "memoria", "aduana", "voz_live"]
    S.VOZ_APAGADA.write_text("", encoding="utf-8")
    assert S.piezas_que_tocan() == ["adjuntos", "memoria", "aduana"]


def test_pieza_que_no_arranca_no_se_reintenta_sin_fin(monkeypatch):
    intentos = []
    monkeypatch.setattr(S, "piezas_que_tocan", lambda: ["memoria"])
    monkeypatch.setattr(nova_lanzar, "en_marcha", lambda p: False)
    monkeypatch.setattr(nova_lanzar, "lanzar", lambda p: intentos.append(p) or {"ok": False})
    fallos = {}
    for _ in range(10):
        S.mantener(fallos)
    assert len(intentos) == S.FALLOS_MAX


def test_parar_solo_para_lo_suyo(tmp_path, monkeypatch):
    pytest.importorskip("psutil")
    f = tmp_path / "pieza_de_prueba.py"
    f.write_text("import time; time.sleep(60)", encoding="utf-8")
    monkeypatch.setitem(nova_lanzar.PIEZAS, "memoria", ("prueba", f, (), ()))
    ajeno = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        nova_lanzar._pid_f("memoria").write_text(str(ajeno.pid), encoding="utf-8")
        assert not nova_lanzar.parar("memoria") and ajeno.poll() is None
        assert nova_lanzar.lanzar("memoria")["ok"]
        pid = int(nova_lanzar._pid_f("memoria").read_text(encoding="utf-8"))
        assert nova_lanzar.parar("memoria")
        fin = time.time() + 10
        while nova_comun.pid_vivo(pid) and time.time() < fin:
            time.sleep(0.1)
        assert not nova_comun.pid_vivo(pid)
    finally:
        ajeno.kill()


def test_guarda_la_ultima_conversacion(monkeypatch):
    monkeypatch.setattr(S, "corre", lambda *a, **k: "")
    for n, (conv, texto) in enumerate((("vieja", "1"), ("nueva", "2"))):
        t = S.AG / f"brain/{conv}/.system_generated/logs/transcript.jsonl"
        t.parent.mkdir(parents=True, exist_ok=True)
        t.write_text(texto, encoding="utf-8")
        os.utime(t, (1000 + n, 1000 + n))
    assert "nueva" in S.guardar_sesion()
    for d in (S.AG / "emergency_backup", S.nova_rutas.memoria_viva_dir() / "emergency_checkpoints"):
        assert (d / "last_session_raw.jsonl").read_text(encoding="utf-8") == "2"
        assert not (d / "last_session_raw.jsonl.nuevo").exists()


@pytest.mark.parametrize("actualiza", [False, True])
def test_una_sesion_entera(monkeypatch, actualiza):
    pasos = []
    monkeypatch.setattr(S, "actualizando", lambda: actualiza)
    monkeypatch.setattr(S, "sync_configurado", lambda: True)
    monkeypatch.setattr(nova_comun, "lanzar_fondo", lambda cmd, *a, **k: pasos.append("doctor"))
    for n in ("mantener", "atender_pedido", "apagar", "guardar_sesion"):
        monkeypatch.setattr(S, n, lambda *a, n=n: pasos.append(n))
    monkeypatch.setattr(S, "sincronizar", pasos.append)
    visto = iter([True, False, True] + [False] * 3)  # un parpadeo no es un cierre
    S.una_sesion(lambda: next(visto), 0)
    if actualiza:
        assert pasos == ["atender_pedido", "atender_pedido", "apagar", "guardar_sesion"]
    else:
        assert pasos == ["doctor", "bajar", "mantener", "atender_pedido", "atender_pedido", "apagar", "guardar_sesion", "subir"]


def test_un_solo_guardian():
    h = S.candado()
    assert h is not None
    r = subprocess.run([sys.executable, "-c", "import nova_sesion as S; print(S.candado() is None)"], cwd=S.SCRIPTS,
                       capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "True", r.stderr
    h.close()
    S.candado().close()


def test_nocturno_se_simula_y_en_pruebas_no_toca_el_equipo(capsys):
    assert R.main(["--hora", "25:00"]) == 2
    assert R.main(["--simular", "--hora", "02:30"]) == 0
    fuera = capsys.readouterr().out
    assert "02:30" in fuera and "--si-falta" in fuera and "nova_doctor.py" in fuera
    assert R.main([]) == 1
    assert "casa de pruebas" in capsys.readouterr().out


@pytest.mark.parametrize("sistema,aguja", [("darwin", b"RunAtLoad"), ("linux", b"WantedBy=default.target"), ("win32", None)])
def test_cada_pieza_se_puede_poner_al_iniciar(sistema, aguja):
    for t in [nova_lanzar.tarea(p) for p in nova_lanzar.PIEZAS] + [S.TAREA] + R.tareas("03:00"):
        datos = b"".join(nova_comun.archivos_tarea(t, sistema).values())
        assert str(Path(t.cmd[1]).name).encode() in datos.replace(b"\x00", b"")
        if aguja and t.al_iniciar:
            assert aguja in datos
