"""Tests del tipo 'anteproyecto' del redactor (19/12/2026). Ejecutar desde nova_core:
    python -m pytest test_redactar_anteproyecto.py
No necesitan Word ni mermaid-cli (el PDF solo se pide si hay Word; aqui se exporta solo docx)."""

import struct
import sys
import zlib
from pathlib import Path

import pytest
from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parent))
import redactar  # noqa: E402
from redaccion import anteproyecto, base  # noqa: E402

MD = """# Anteproyecto · App de reservas

- Proyecto: App de reservas · Fecha: 19/12/2026 · Tamaño: M
- Estado: borrador
- Parte de: PRD v1
- Decide: el usuario

<!-- COMENTARIO_SECRETO: guía para Nova, no para el cliente
que ocupa varias líneas -->

## 1. Resumen y alcance

Una app para reservar mesas en restaurantes.

- **Dentro del alcance:** reservas y avisos

## 2. Lógica de negocio

### Actores
| Actor | Quiere |
|---|---|
| Cliente | Reservar |

### Procesos

```mermaid
flowchart TD
  %% diagrama: actividad
  inicio((Inicio)) --> fin((Fin))
```

### Modelo
```mermaid
erDiagram
  %% diagrama: er
  USUARIO ||--o{ RESERVA : hace
```
"""


def png_minimo(ruta: Path) -> None:
    def trozo(tipo: bytes, datos: bytes) -> bytes:
        crc = zlib.crc32(tipo + datos) & 0xFFFFFFFF
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", ihdr) + trozo(b"IDAT", idat) + trozo(b"IEND", b""))


@pytest.fixture
def proyecto(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "ANTEPROYECTO.md").write_text(MD, encoding="utf-8")
    png_minimo(docs / "diagramas" / "01_actividad.png")  # el 02 (er) queda sin PNG
    return tmp_path


def guion_de(proyecto: Path, **extra) -> dict:
    return {
        "tipo": "anteproyecto",
        "titulo": "Anteproyecto · App de reservas",
        "archivo": str(proyecto / "docs" / "ANTEPROYECTO.md"),
        "autor": "Nova (revisado por el usuario)",
        "fecha": "19 de diciembre de 2026",
        "cliente": "Restaurante Demo",
        **extra,
    }


def textos(doc) -> list[str]:
    return [p.text for p in doc.paragraphs]


def test_ficha_del_tipo():
    ficha = base.cargar_ficha("anteproyecto")
    assert ficha["clase"] == "datos"
    assert ficha["formatos"] == ["docx", "pdf"]
    assert ficha["obligatorio"] == ["archivo"]
    assert ficha["ejemplo"]["tipo"] == "anteproyecto"


def test_docx_con_titulos_imagen_y_codigo(proyecto):
    salida = proyecto / "ap.docx"
    pendientes = anteproyecto.anteproyecto_docx(guion_de(proyecto), salida)
    assert salida.exists()
    doc = Document(str(salida))
    titulos1 = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert titulos1 == ["1. Resumen y alcance", "2. Lógica de negocio"]
    titulos2 = [p.text for p in doc.paragraphs if p.style.name == "Heading 2"]
    assert titulos2 == ["2.1. Actores", "2.2. Procesos", "2.3. Modelo"]
    # portada
    assert "Anteproyecto · App de reservas" in textos(doc)
    assert any("Restaurante Demo" in t for t in textos(doc))
    celdas = [c.text for t in doc.tables for f in t.rows for c in f.cells]
    assert "el usuario" in celdas and "M" in celdas and "borrador" in celdas
    # el bloque 01 tiene PNG: una imagen, y su código no sale
    assert len(doc.inline_shapes) == 1
    assert not any("inicio((Inicio))" in t for t in textos(doc))
    assert "Figura " in "".join(textos(doc)) and "Diagrama de actividad" in textos(doc)
    # el bloque 02 no tiene PNG: código (sin líneas %%) y nota
    assert any("USUARIO ||--o{ RESERVA : hace" in t for t in textos(doc))
    assert not any(t.strip().startswith("%%") for t in textos(doc))
    assert any("sin renderizar (falta mermaid-cli)" in t for t in textos(doc))
    assert pendientes == ["diagrama 02 sin renderizar"]


def test_sin_comentarios_html(proyecto):
    salida = proyecto / "ap.docx"
    anteproyecto.anteproyecto_docx(guion_de(proyecto), salida)
    todo = "\n".join(textos(Document(str(salida))))
    assert "COMENTARIO_SECRETO" not in todo
    assert "<!--" not in todo


def test_restos_de_plantilla_con_linea(proyecto):
    md = proyecto / "docs" / "ANTEPROYECTO.md"
    md.write_text(
        MD + "\n- Pendiente: {{rellenar}}\n- Otro [PENDIENTE: dato]\n<!-- {{esto no cuenta}} -->\n", encoding="utf-8"
    )
    pendientes = anteproyecto.anteproyecto_docx(guion_de(proyecto), proyecto / "ap.docx")
    assert any(p.startswith("pendiente: - Pendiente: {{rellenar}}") and "(línea " in p for p in pendientes)
    assert any("[PENDIENTE: dato]" in p for p in pendientes)
    assert not any("no cuenta" in p for p in pendientes)


def test_ejemplo_marcado_como_pendiente(proyecto):
    md = proyecto / "docs" / "ANTEPROYECTO.md"
    md.write_text(MD.replace("%% diagrama: er", "%% diagrama: er\n  %% EJEMPLO: sustituir"), encoding="utf-8")
    pendientes = anteproyecto.anteproyecto_docx(guion_de(proyecto), proyecto / "ap.docx")
    assert any("%% EJEMPLO" in p for p in pendientes)


def test_archivo_inexistente(tmp_path):
    guion = {"tipo": "anteproyecto", "titulo": "X", "archivo": "no/existe.md"}
    salida = tmp_path / "ap.docx"
    assert anteproyecto.anteproyecto_docx(guion, salida) == ["archivo"]
    assert salida.exists()
    assert any("PENDIENTE" in t for t in textos(Document(str(salida))))


def test_ruta_relativa_junto_al_docx(proyecto):
    guion = guion_de(proyecto, archivo="docs/ANTEPROYECTO.md")
    pendientes = anteproyecto.anteproyecto_docx(guion, proyecto / "ap.docx")
    assert "archivo" not in pendientes


def test_exportar_solo_docx(proyecto, capsys):
    guion = guion_de(proyecto)
    ficha = base.cargar_ficha("anteproyecto")
    salida = proyecto / "entrega"
    salida.mkdir()
    hechos = redactar.exportar(salida, guion, ficha, ["docx"])
    assert len(hechos) == 1 and hechos[0].suffix == ".docx" and hechos[0].exists()
    assert hechos[0].name == "Anteproyecto_App_de_reservas_v1.docx" or hechos[0].name.startswith("Anteproyecto")
    out = capsys.readouterr().out
    assert "[aviso] Anteproyecto" in out
    assert "[PENDIENTE] diagrama 02 sin renderizar" in out
    # segunda exportación: no sobrescribe
    assert redactar.exportar(salida, guion, ficha, ["docx"])[0].name.endswith("_v2.docx")


def test_unir_lineas_blandas():
    ent = [
        "Primera línea del párrafo",
        "que sigue aquí",
        "y acaba allí.",
        "",
        "- **Dentro del alcance:** reservas,",
        "  avisos y agenda",
        "- Otro bullet",
        "con continuación",
        "1. Paso uno",
        "sigue",
        "| a | b |",
        "|---|---|",
        "| 1 | 2 |",
        "### Título",
        "Texto tras título",
        "continúa",
        "```mermaid",
        "flowchart TD",
        "  a --> b",
        "```",
    ]
    assert anteproyecto._unir_lineas(ent) == [
        "Primera línea del párrafo que sigue aquí y acaba allí.",
        "",
        "- **Dentro del alcance:** reservas, avisos y agenda",
        "- Otro bullet con continuación",
        "1. Paso uno sigue",
        "| a | b |",
        "|---|---|",
        "| 1 | 2 |",
        "### Título",
        "Texto tras título continúa",
        "```mermaid",
        "flowchart TD",
        "  a --> b",
        "```",
    ]


def test_docx_parrafo_partido_sale_entero(proyecto):
    md = proyecto / "docs" / "ANTEPROYECTO.md"
    md.write_text(
        MD.replace("Una app para reservar mesas en restaurantes.",
                   "Una app para reservar mesas\nen restaurantes de la ciudad\ny con avisos."),
        encoding="utf-8",
    )
    salida = proyecto / "ap.docx"
    anteproyecto.anteproyecto_docx(guion_de(proyecto), salida)
    assert "Una app para reservar mesas en restaurantes de la ciudad y con avisos." in textos(Document(str(salida)))
