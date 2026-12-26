"""Las plantillas de automatizaciones se copian con las rutas de este equipo y sin dejar huecos. HOME temporal."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_automatizaciones as A  # noqa: E402


@pytest.fixture(autouse=True)
def casa(tmp_path, monkeypatch):
    casa = tmp_path / "Ana María Gil"  # espacios y tildes, como un usuario real
    monkeypatch.setattr(A.nova_comun, "NOVA_HOME", casa / ".gemini")
    monkeypatch.setattr(A.nova_comun, "ANTIGRAVITY", casa / ".gemini" / "antigravity")
    monkeypatch.setattr(A, "SIDECARS", casa / ".gemini" / "config" / "sidecars")
    monkeypatch.setattr(A, "carpeta_informes", lambda: casa / "mis informes")
    return casa


def textos(d):
    if isinstance(d, (dict, list)):
        return [t for v in (d.values() if isinstance(d, dict) else d) for t in textos(v)]
    return [str(d)]


def test_estan_las_cuatro():
    assert set(A.plantillas()) == {"informe_semanal", "revision_mensual", "informe_mensual_cliente", "prueba_hooks"}
    assert all((c / "LEEME.md").is_file() for c in A.plantillas().values())


@pytest.mark.parametrize("nombre", sorted(A.plantillas()))
def test_poner_rellena_todo(nombre, casa):
    d = json.loads((A.poner(nombre) / "sidecar.json").read_text(encoding="utf-8"))
    todo = "\n".join(textos(d))
    for hueco in ("NOVA", "PYTHON", "INFORMES", "PRUEBA", "EJECUTA", "PERFIL"):
        assert f"<{hueco}" not in todo
    assert d["builtin"] == "schedule" and d["args"][0].startswith("CRON_TZ=Europe/Madrid ")
    uri = d["agent_permissions"]["workspace_uris"][0]
    assert uri.startswith("file:///") and " " not in uri
    if nombre != "prueba_hooks":
        assert str(casa / "mis informes") in d["args"][-1]
        guion = casa / ".gemini" / "nova_core"
        assert str(guion) in d["args"][-1]


def test_los_programas_que_nombran_existen():
    import re
    nova_core = next(p for p in (A.SCRIPTS.parents[1] / "nova_core", A.SCRIPTS.parent / "nova_core") if p.is_dir())
    for carpeta in A.plantillas().values():
        for guion in re.findall(r"<NOVA>/nova_core/([\w]+\.py)", (carpeta / "sidecar.json").read_text(encoding="utf-8")):
            assert (nova_core / guion).is_file(), guion


def test_hora_y_zona_propias_y_valores_malos(capsys):
    d = A.preparar("informe_semanal", "America/Bogota", "30 8 * * 2")
    assert d["args"][0] == "CRON_TZ=America/Bogota 30 8 * * 2"
    for malo in (["--zona", "x y"], ["--cron", "todos los dias"], ["--cron", "0 9 * *"]):
        with pytest.raises(SystemExit):
            A.main(["poner", "informe_semanal", *malo])
    assert not A.SIDECARS.exists()


def test_repetir_y_quitar_guardan_copia(casa):
    destino = A.poner("informe_semanal")
    (destino / "mio.txt").write_text("nota", encoding="utf-8")
    A.poner("informe_semanal")
    assert not (destino / "mio.txt").exists()
    assert A.main(["quitar", "informe_semanal"]) == 0 and not destino.exists()
    copias = casa / ".gemini" / "antigravity" / "backups"
    assert len(list(copias.glob("automatizaciones_*"))) == 2 and list(copias.rglob("mio.txt"))
    assert A.main(["quitar", "informe_semanal"]) == 1
    assert A.main([]) == 0
