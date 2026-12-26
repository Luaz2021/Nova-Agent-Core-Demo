"""GEMINI.md cabe en Antigravity y no manda a sitios que no existen; los agentes de la cuadrilla estan todos y limpios."""
import json
import os
import re
from pathlib import Path

import nova_carriles
import nova_cuadrilla
import nova_sistema

REPO = Path(os.environ.get("NOVA_REPO") or Path(__file__).resolve().parents[1])
REGLAS = (REPO / "GEMINI.md").read_text(encoding="utf-8")


def test_reglas_caben():
    assert len(REGLAS) < 23_300  # Antigravity corta hacia 23.700


def test_reglas_sin_cosas_de_un_equipo_concreto():
    assert not re.search(r"[A-Z]:\\", REGLAS)


def test_scripts_del_nucleo_que_cita_existen():
    for ruta in re.findall(r"antigravity[\\/]scripts[\\/]([\w.\\/]+\.(?:py|json))", REGLAS):
        assert (REPO / "scripts" / ruta.replace("\\", "/")).is_file(), ruta
    for ruta in re.findall(r"nova_core[\\/](\w+\.py)", REGLAS):
        assert (REPO / "nova_core" / ruta).is_file(), ruta


def test_agentes_de_la_cuadrilla():
    for n in (*nova_cuadrilla.PERFILES_ENCARGO, "asesor"):
        t = (REPO / "agents" / f"{n}.md").read_text(encoding="utf-8")
        assert re.match(rf"---\nname: {n}\ndescription: .+\n", t), n
        herramientas = re.search(r"^tools: \[(.*)\]$", t, re.M).group(1)
        if n in ("lector", "revisor", "asesor"):
            assert not re.search("write|edit|run_command", herramientas), n


def test_las_carpetas_de_proyectos_se_configuran(tmp_path, monkeypatch):
    assert nova_carriles._es_zona("mis_proyectos") and not nova_carriles._es_zona("trabajos")
    f = tmp_path / "c.json"
    f.write_text(json.dumps({"carpetas_proyectos": ["Trabajos"]}), encoding="utf-8")
    monkeypatch.setattr(nova_sistema, "CONFIG", f)
    assert nova_carriles._es_zona("trabajos") and nova_carriles._es_zona("zona_pruebas") and not nova_carriles._es_zona("fotos")


def test_modelos_gratis_solo_si_el_router_acepta_encargos(tmp_path, monkeypatch):
    monkeypatch.setattr(nova_cuadrilla, "ROUTER", tmp_path / "r.py")
    assert not nova_cuadrilla._router_sirve()
    (tmp_path / "r.py").write_text('ap.add_argument("--tarea")', encoding="utf-8")
    assert nova_cuadrilla._router_sirve()
