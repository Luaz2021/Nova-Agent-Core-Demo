"""Tests del redactor de memorias academicas (17/12/2026, Claude). Ejecutar:
    python -m pytest nova_core\\test_redactar_academico.py

Cubren los fallos de la primera entrega de una memoria: orden (portada -> indice -> resumen -> apartados),
subapartados numerados, referencias APA 7 en cursiva, "Obtenido de", cifras/fechas sin fuente, datos sin fuente,
declaracion de IA generada, [PENDIENTE] bloquea, [DUDA] -> comentario de Word y versiones vN sin sobrescribir.
No necesitan Word ni Qwen (la ortografia de Word se sustituye por un doble).
"""

import json
import sys
import zipfile
from pathlib import Path

import pytest
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redactar  # noqa: E402
from redaccion import base, borrador, calidad, ortografia  # noqa: E402

FICHA = base.cargar_ficha("proyecto_academico")


def guion_base(**extra) -> dict:
    g = {
        "tipo": "proyecto_academico",
        "titulo": "GestorDemo: prueba",
        "autores": ["Persona Uno", "Persona Dos"],
        "tutor": "Tutor",
        "ciclo": "CFGS en DAM",
        "lugar": "Madrid",
        "fecha": "diciembre de 2026",
        "datos": [{"dato": "semáforo de 3 colores", "fuente": "ISO 3779:2009"}],
        "ia": {"herramientas": ["Gemini (Google) en Antigravity"]},
        "secciones": [
            {"titulo": "Resumen", "literal": "Texto del resumen con un semáforo de tres colores."},
            {"titulo": "Abstract", "literal": "Abstract text."},
            {"titulo": "Objetivos", "literal": "### Objetivo general\n\nUno.\n\n### Objetivos específicos\n\nDos."},
            {"titulo": "Metodología", "puntos": ["Scrum"]},
        ],
        "referencias": [
            "Expo. (s.f.). *Expo documentation*. Recuperado el 17 de diciembre de 2026, de https://docs.expo.dev/",
            "Agencia. (2017). *Real Decreto 920/2017*. https://www.boe.es/",
        ],
    }
    g.update(extra)
    return g


# ------------------------------------------------------------- calidad


def test_apa_bloquea_obtenido_de_y_web_sin_recuperado():
    bloqueos, _ = calidad.apa([
        "Expo. (s.f.). *Expo documentation*. Obtenido de https://docs.expo.dev",
        "Expo. (s.f.). *Expo documentation*. https://docs.expo.dev",
        "Sin año. *Título*. https://x.org",
    ])
    assert len(bloqueos) == 3
    assert "Obtenido de" in bloqueos[0] and "Recuperado el" in bloqueos[1] and "año" in bloqueos[2]


def test_apa_acepta_apa7_correcto():
    bloqueos, avisos = calidad.apa(guion_base()["referencias"])
    assert bloqueos == [] and avisos == []


def test_cifras_de_un_digito_anios_fechas_y_letra():
    raras = calidad._cifras(
        "El semáforo tiene 4 niveles y cuatro colores. Sprint del 3/02/2027 hasta 2027.\n2.1. Objetivos",
        "semáforo de 3 colores",
    )
    assert {"4", "cuatro", "3/02/2027", "2027"} <= set(raras)
    assert "2.1" not in " ".join(raras)


def test_cifras_con_fuente_pasan():
    assert calidad._cifras("Un semáforo de tres colores (3).", "semáforo de 3 colores") == []


def test_huellas_nuevas():
    texto = "A nivel de usuario, como valor diferencial, este enfoque facilita todo."
    bloqueo, _ = calidad.humano(texto)
    assert bloqueo and "suena a IA" in bloqueo


def test_datos_sin_fuente():
    g = {"datos": [{"dato": "catálogo del 50 %"}, "sprints de 2 semanas", {"dato": "3 colores", "fuente": "x"}]}
    bloqueos, _ = calidad.datos_sin_fuente(g)
    assert len(bloqueos) == 2


def test_fuentes_estrictas_ignoran_contexto_y_puntos(tmp_path):
    g = guion_base(contexto="semáforo de 4 niveles")
    g["secciones"][3]["puntos"] = ["catálogo del 50 %"]
    fuentes = redactar._fuentes(tmp_path, g, FICHA)
    assert calidad._cifras("semáforo de 4 niveles y catálogo del 50 %", fuentes) == ["4", "50 %"]


# ------------------------------------------------------------- declaracion de IA


def test_declaracion_sale_de_literal_y_puntos():
    texto = borrador.declaracion_ia(guion_base(), FICHA)
    assert "Luz Verde" in texto and "declaramos" in texto
    assert "«Metodología» parte de un borrador generado con IA" in texto
    assert "«Resumen», «Abstract» y «Objetivos» los hemos redactado nosotros" in texto
    assert "Qwen" in texto and "Gemini" in texto


def test_declaracion_sin_herramientas_queda_pendiente():
    g = guion_base(ia={})
    for s in g["secciones"]:
        s["literal"] = s.get("literal") or "texto"
    assert "[PENDIENTE" in borrador.declaracion_ia(g, FICHA)


# ------------------------------------------------------------- Word


@pytest.fixture
def docx_uem(tmp_path):
    g = guion_base()
    secciones = [
        {"id": 1, "estado": "bloqueada", "titulo": "Resumen", "cuerpo": "Resumen."},
        {"id": 2, "estado": "bloqueada", "titulo": "Abstract", "cuerpo": "Abstract."},
        {"id": 3, "estado": "bloqueada", "titulo": "Objetivos",
         "cuerpo": "### Objetivo general\n\nUno. [DUDA: confirmar alcance]\n\n### Objetivos específicos\n\nDos."},
        {"id": 4, "estado": "bloqueada", "titulo": "Metodología",
         "cuerpo": "Usamos Scrum.\n\n### Declaración de uso de IA inventada por el modelo\n\nTexto inventado."},
    ]
    ruta = tmp_path / "m.docx"
    borrador.a_word(g, FICHA, secciones, ruta)
    return ruta


def _parrafos(ruta):
    return [(p.style.name, p.text) for p in Document(str(ruta)).paragraphs if p.text.strip()]


def test_orden_indice_antes_del_resumen(docx_uem):
    xml = zipfile.ZipFile(docx_uem).read("word/document.xml").decode("utf-8")
    assert xml.index("TOC \\o") < xml.index(">Resumen<") < xml.index("1. Objetivos")


def test_subapartados_numerados_y_declaracion(docx_uem):
    titulos = [t for est, t in _parrafos(docx_uem) if est.startswith("Heading")]
    assert "1.1. Objetivo general" in titulos and "1.2. Objetivos específicos" in titulos
    assert "2.1. Declaración de uso de inteligencia artificial" in titulos
    texto = "\n".join(t for _, t in _parrafos(docx_uem))
    assert "Texto inventado" not in texto  # la del modelo se sustituye por la generada


def test_referencias_en_cursiva_y_sangria_francesa(docx_uem):
    doc = Document(str(docx_uem))
    refs = [p for p in doc.paragraphs if p.style.name == "Referencia"]
    assert len(refs) == 2 and refs[0].text.startswith("Agencia")  # orden alfabético
    assert all("*" not in p.text for p in refs)
    assert any(r.italic for r in refs[1].runs if "Expo documentation" in r.text)
    assert refs[0].paragraph_format.first_line_indent < 0


def test_duda_es_comentario_y_no_texto(docx_uem):
    z = zipfile.ZipFile(docx_uem)
    assert "confirmar alcance" in z.read("word/comments.xml").decode("utf-8")
    assert "DUDA" not in z.read("word/document.xml").decode("utf-8")


def test_portada_uem_con_franja_y_sin_logo_ajeno(docx_uem):
    xml = zipfile.ZipFile(docx_uem).read("word/document.xml").decode("utf-8")
    assert 'name="Franja"' in xml and 'name="Logo' not in xml and "PROYECTO INTERMODULAR" in xml


# ------------------------------------------------------------- flujo


@pytest.fixture
def carpeta(tmp_path, monkeypatch):
    monkeypatch.setattr(ortografia, "revisar_texto", lambda texto, extra="": ([], []))
    monkeypatch.setattr(borrador, "qwen", lambda *a, **k: "Hemos trabajado con Scrum.")
    g = guion_base()
    (tmp_path / "g.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["redactar.py", "nuevo", "--guion", str(tmp_path / "g.json"),
                                      "--carpeta", str(tmp_path / "doc")])
    redactar.main()
    return tmp_path / "doc"


def test_pendiente_e_ia_sin_revisar_bloquean(carpeta):
    guion, ficha = redactar._cargar(carpeta)
    assert not redactar._control(carpeta, guion, ficha, forzar=False)  # Metodología sin bloquear
    borrador.cambiar_estado(guion, carpeta / "borrador.md", None, "bloqueada")
    assert redactar._control(carpeta, guion, ficha, forzar=False)
    md = (carpeta / "borrador.md").read_text(encoding="utf-8").replace("Hemos trabajado", "[PENDIENTE: x] Hemos")
    (carpeta / "borrador.md").write_text(md, encoding="utf-8")
    assert not redactar._control(carpeta, guion, ficha, forzar=False)
    assert "[PENDIENTE]" in (carpeta / "revision.md").read_text(encoding="utf-8")


def test_dato_sin_fuente_bloquea(carpeta):
    guion, ficha = redactar._cargar(carpeta)
    borrador.cambiar_estado(guion, carpeta / "borrador.md", None, "bloqueada")
    guion["datos"].append({"dato": "catálogo del 50 %"})
    assert not redactar._control(carpeta, guion, ficha, forzar=False)


def test_exportar_crea_versiones_y_rehacer_guarda_copia(carpeta, monkeypatch):
    monkeypatch.setattr(redactar.word, "actualizar_campos", lambda docx, pdf=None: False)
    guion, ficha = redactar._cargar(carpeta)
    a = redactar.exportar(carpeta, guion, ficha, ["docx"])
    b = redactar.exportar(carpeta, guion, ficha, ["docx"])
    assert a[0].name.endswith("_v1.docx") and b[0].name.endswith("_v2.docx") and a[0].exists()
    borrador.rehacer(guion, ficha, carpeta / "borrador.md", [4])
    assert (carpeta / "versiones" / "borrador_v1.md").exists()
