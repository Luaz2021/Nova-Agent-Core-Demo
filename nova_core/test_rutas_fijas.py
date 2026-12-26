"""El codigo de Nova no lleva la carpeta de ninguna persona ni sitios que solo existan en un equipo: viaja a los de todos.

Mira lo instalado (nova_core, scripts, herramientas, skills, almacen y automatizaciones). Los datos privados del repositorio
(nombres, correos, unidades) los mira test_limpieza.py; las plantillas de automatizacion, test_nova_automatizaciones.py.
"""
import sys
from pathlib import Path

GEM = Path(__file__).resolve().parent.parent
_scripts = next(d for d in (GEM / "antigravity/scripts", GEM / "scripts") if d.is_dir())
sys.path.insert(0, str(_scripts))
import nova_estructura as E  # noqa: E402


def zonas() -> list[Path]:
    instalado = [GEM / z for z in E.ZONAS]
    return [z for z in instalado if z.is_dir()] if (GEM / "antigravity").is_dir() else [GEM / Path(z).name for z in E.ZONAS]


def test_el_codigo_no_lleva_rutas_de_nadie():
    # "nadie": ni siquiera el usuario de este equipo vale
    assert E.rutas_de_otro(zonas(), usuario="(ninguno)") == []


def test_caza_una_ruta_puesta_a_proposito(tmp_path):
    (tmp_path / "x.py").write_text("RUTA = r'C:" + "\\Users\\" + "Maria Lopez\\cosas'\n", encoding="utf-8")
    assert len(E.rutas_de_otro([tmp_path], usuario="(ninguno)")) == 1
