"""El tipo proyecto_uem de principio a fin con un guion inventado: sin logo ni centro puestos de fabrica.

El formato que comparte con proyecto_academico (indice, numeracion, APA 7, dudas) lo prueba test_redactar_academico.py.
"""
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redactar  # noqa: E402
from redaccion import base, borrador, estilos, ortografia  # noqa: E402

GUION = Path(__file__).with_name("datos_test") / "uem_prueba" / "guion_prueba.json"


@pytest.fixture
def exporta(tmp_path, monkeypatch):
    def _exporta(**cambios) -> zipfile.ZipFile:
        guion = {**json.loads(GUION.read_text(encoding="utf-8")), **cambios}
        (tmp_path / "g.json").write_text(json.dumps(guion, ensure_ascii=False), encoding="utf-8")
        monkeypatch.setattr(sys, "argv", ["redactar.py", "nuevo", "--guion", str(tmp_path / "g.json"), "--carpeta", str(tmp_path / "doc")])
        redactar.main()
        guion, ficha = redactar._cargar(tmp_path / "doc")
        borrador.cambiar_estado(guion, tmp_path / "doc" / "borrador.md", None, "bloqueada")
        assert redactar._control(tmp_path / "doc", guion, ficha, forzar=False), (tmp_path / "doc/revision.md").read_text(encoding="utf-8")
        return zipfile.ZipFile(redactar.exportar(tmp_path / "doc", guion, ficha, ["docx"])[0])
    monkeypatch.setattr(ortografia, "revisar_texto", lambda texto, extra="": ([], []))
    monkeypatch.setattr(borrador, "qwen", lambda *a, **k: pytest.fail("el guion es todo literal: no hace falta la IA local"))
    monkeypatch.setattr(redactar.word, "actualizar_campos", lambda docx, pdf=None: False)
    return _exporta


def test_ficha_y_plantilla_sin_centro_ni_logo():
    ficha = base.cargar_ficha("proyecto_uem")
    assert ficha["estilo"] == ficha["portada"] == "uem" and ficha["declaracion_ia"]
    assert "tu universidad" in ficha["ejemplo"]["institucion"]
    with zipfile.ZipFile(estilos.DIR_ESTILOS / "uem.docx") as z:
        assert not [n for n in z.namelist() if n.startswith("word/media/")]


def test_memoria_completa_sin_logo(exporta):
    z = exporta()
    xml = z.read("word/document.xml").decode("utf-8")
    assert 'name="Franja"' in xml and 'name="Logo"' not in xml
    assert "UNIVERSIDAD DE EJEMPLO" in xml and "PROYECTO INTERMODULAR" in xml
    assert "1.1. Objetivo general" in xml and "Declaración de uso de inteligencia artificial" in xml
    assert "confirmar cuándo" in z.read("word/comments.xml").decode("utf-8") and "DUDA" not in xml
    assert not [n for n in z.namelist() if n.startswith("word/media/")]


def test_con_el_logo_del_usuario(exporta, tmp_path):
    from PIL import Image
    Image.new("RGB", (60, 60), "navy").save(tmp_path / "mi_logo.png")
    z = exporta(logo=str(tmp_path / "mi_logo.png"))
    assert 'name="Logo"' in z.read("word/document.xml").decode("utf-8")
    assert [n for n in z.namelist() if n.startswith("word/media/")]


def test_sin_centro_queda_pendiente_y_no_se_inventa(exporta):
    assert "PENDIENTE: CENTRO EDUCATIVO" in exporta(institucion="").read("word/document.xml").decode("utf-8").upper()
