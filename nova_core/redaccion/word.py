"""Piezas de Word: tablas sobrias, texto con **negrita**/*cursiva*/`codigo`, Markdown -> Word, portadas y PDF."""

import contextlib
import re
import shutil
import subprocess
from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from .estilos import TEMAS, campo

RE_INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|\*[^*\s][^*]*\*)")
RE_IMAGEN = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)\s*$")
RE_TABLA_APA = re.compile(r"(?i)^tabla(?:\s+\d+)?\s*:\s*(.+)$")
DAFO_NOMBRES = {
    "D": "Debilidades",
    "A": "Amenazas",
    "F": "Fortalezas",
    "O": "Oportunidades",
}


def sombra(celda, color: str | None) -> None:
    if not color:
        return
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    celda._tc.get_or_add_tcPr().append(shd)


def _run(
    parrafo,
    texto: str,
    tam: float,
    color: str | None = None,
    negrita: bool = False,
    fuente: str | None = None,
):
    r = parrafo.add_run(texto)
    r.bold, r.font.size = negrita or None, Pt(tam)
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    if fuente:
        r.font.name = fuente
    return r


def texto_rico(parrafo, texto: str, negrita: bool = False) -> None:
    for trozo in RE_INLINE.split(texto):
        if not trozo:
            continue
        if trozo.startswith("**") and trozo.endswith("**") and len(trozo) > 4:
            parrafo.add_run(trozo[2:-2]).bold = True
        elif trozo.startswith("`") and trozo.endswith("`"):
            r = parrafo.add_run(trozo[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
        elif trozo.startswith("*") and trozo.endswith("*") and len(trozo) > 2:
            r = parrafo.add_run(trozo[1:-1])
            r.italic = True
            r.bold = negrita or None
        else:
            parrafo.add_run(trozo).bold = negrita or None


def _bordes(celda, ver: bool = True, color: str = "000000") -> None:
    tcpr = celda._tc.get_or_add_tcPr()
    bordes = OxmlElement("w:tcBorders")
    for lado in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{lado}")
        b.set(qn("w:val"), "single" if ver else "nil")
        if ver:
            b.set(qn("w:sz"), "4")
            b.set(qn("w:color"), color)
        bordes.append(b)
    tcpr.append(bordes)


def repetir_cabecera(fila) -> None:
    trpr = fila._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    trpr.append(el)


def tabla(
    doc,
    filas: list[list[str]],
    anchos_cm: list[float] | None = None,
    derecha: set[int] | None = None,
    cabecera: bool = True,
    bordes: bool = True,
    tamano: float | None = 10,
    tema: str | None = None,
):
    """Tabla con bordes finos y cabecera en negrita que se repite en cada pagina.
    tema=None: blanco y negro. tema="moderno": cabecera azul marino con texto blanco y filas alternas."""
    colores = TEMAS.get(tema, TEMAS[None])
    derecha = derecha or set()
    columnas = max(len(f) for f in filas)
    t = doc.add_table(rows=len(filas), cols=columnas)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = anchos_cm is None
    for i, datos in enumerate(filas):
        fila = t.rows[i]
        if i == 0 and cabecera:
            repetir_cabecera(fila)
        for j in range(columnas):
            celda = fila.cells[j]
            if anchos_cm and i == 0:
                t.columns[j].width = Cm(
                    anchos_cm[j]
                )  # Word lee el ancho de la rejilla, no solo el de la celda
            if anchos_cm:
                celda.width = Cm(anchos_cm[j])
            _bordes(celda, bordes, colores["borde"])
            es_cabecera = i == 0 and cabecera
            sombra(
                celda,
                colores["cabecera"]
                if es_cabecera
                else (colores["alterna"] if i % 2 else None),
            )
            p = celda.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.first_line_indent = None
            if j in derecha:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            texto_rico(
                p, datos[j] if j < len(datos) else "", negrita=(i == 0 and cabecera)
            )
            for r in p.runs:
                if tamano:
                    r.font.size = Pt(tamano)
                if es_cabecera and tema:
                    r.font.color.rgb = RGBColor.from_string(colores["texto_cabecera"])
    return t


def dafo(doc, lineas: list[str], tema: str | None = None) -> None:
    """Bloque :::dafo -> cuadro 2x2 (Debilidades/Amenazas arriba, Fortalezas/Oportunidades abajo).
    Lineas: 'D: texto' (una por punto) o 'Debilidades:' seguido de '- punto'."""
    puntos: dict[str, list[str]] = {k: [] for k in "DAFO"}
    actual = None
    for linea in lineas:
        limpia = linea.strip()
        if m := re.match(
            r"(?i)^(D|A|F|O|debilidades|amenazas|fortalezas|oportunidades)\s*:\s*(.*)$",
            limpia,
        ):
            actual = m.group(1)[0].upper()
            if m.group(2).strip():
                puntos[actual].append(m.group(2).strip())
        elif actual and (m := re.match(r"^[-*•]\s*(.+)", limpia)):
            puntos[actual].append(m.group(1).strip())
    colores = TEMAS.get(tema, TEMAS[None])["dafo"]
    t = doc.add_table(rows=2, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for celda, letra, origen in zip(
        (t.cell(0, 0), t.cell(0, 1), t.cell(1, 0), t.cell(1, 1)),
        "DAFO",
        ("internas", "externas", "internas", "externas"),
    ):
        fondo, tinta = colores[letra]
        sombra(celda, fondo)
        celda.width = Cm(8)
        _run(
            celda.paragraphs[0],
            f"{DAFO_NOMBRES[letra].upper()} ({origen})",
            11,
            tinta,
            True,
        )
        for n, punto in enumerate(puntos[letra] or ["[PENDIENTE]"], start=1):
            p = celda.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            texto_rico(p, f"{letra}{n}. {punto}")
            for r in p.runs:
                r.font.size = Pt(9.5)
    doc.add_paragraph()


def cartel(doc, lineas: list[str], tema: str | None = None) -> None:
    """Bloque :::cartel -> anuncio visual. '# Titular', texto suelto = subtitulo, '- Pilar | explicacion', '> pie'."""
    titular, subtitulo, pilares, pie = "", [], [], []
    for linea in lineas:
        limpia = linea.strip()
        if not limpia:
            continue
        if m := re.match(r"^#+\s*(.+)", limpia):
            titular = m.group(1)
        elif m := re.match(r"^[-*•]\s*(.+)", limpia):
            nombre, _, texto = m.group(1).partition("|")
            pilares.append((nombre.strip(" *"), texto.strip()))
        elif limpia.startswith(">"):
            pie.append(limpia.lstrip("> "))
        else:
            subtitulo.append(limpia)
    c = TEMAS.get(tema, TEMAS[None])

    def banda(color, grande, pequenos):
        t = doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        celda = t.rows[0].cells[0]
        sombra(celda, color)
        p = celda.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _run(p, grande, 14 if pequenos is subtitulo else 11, "FFFFFF", True, "Segoe UI")
        for texto in pequenos:
            q = celda.add_paragraph()
            q.alignment = WD_ALIGN_PARAGRAPH.CENTER
            texto_rico(q, texto)
            for r in q.runs:
                r.font.size, r.font.color.rgb = Pt(10.5), RGBColor.from_string("FFFFFF")

    banda(c["cartel"], titular or "[PENDIENTE: titular]", subtitulo)
    if pilares:
        t = doc.add_table(rows=1, cols=len(pilares))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for celda, (nombre, texto) in zip(t.rows[0].cells, pilares):
            sombra(celda, c["pilar"])
            p = celda.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _run(p, nombre, 11.5, c["pilar_texto"], True, "Segoe UI")
            if texto:
                q = celda.add_paragraph()
                q.alignment = WD_ALIGN_PARAGRAPH.CENTER
                texto_rico(q, texto)
                for r in q.runs:
                    r.font.size = Pt(9.5)
    if pie:
        banda(c["cartel_2"], pie[0], pie[1:])
    doc.add_paragraph()


def _filas_md(lineas: list[str]) -> list[list[str]]:
    filas = []
    for linea in lineas:
        partes = [p.strip() for p in linea.strip().strip("|").split("|")]
        if partes and all(re.fullmatch(r":?-{2,}:?", p) for p in partes):
            continue
        filas.append(partes)
    return filas


def _es_numero(texto: str) -> bool:
    return bool(
        re.fullmatch(r"[\s\w/$€.]*?[\d.,]+\s*%?", texto.replace("**", "").strip())
    ) and any(c.isdigit() for c in texto)


def fijar_idioma_parrafo(parrafo, lang: str = "en-US") -> None:
    """Marca un idioma específico (ej. en-US para Abstract) en todos los runs del párrafo."""
    for r in parrafo.runs:
        rpr = r._r.get_or_add_rPr()
        el = rpr.find(qn("w:lang"))
        if el is None:
            el = OxmlElement("w:lang")
            rpr.append(el)
        el.set(qn("w:val"), lang)


def indice_automatico(
    doc, titulo: str, instruccion: str, tema: str | None = None, aviso: bool = False
) -> None:
    """Inserta título de índice (fuera del TOC) y campo TOC. 17/12: el campo lo rellena actualizar_campos() con
    Word antes de entregar; el aviso de «Actualizar campos» solo si se pide (sin Word no hay otra)."""
    color_tit = TEMAS.get(tema, TEMAS[None])["cartel"] if tema else "000000"
    p_tit = doc.add_paragraph()
    p_tit.paragraph_format.space_before = Pt(12)
    p_tit.paragraph_format.space_after = Pt(6)
    p_tit.paragraph_format.keep_with_next = True
    _run(p_tit, titulo, 16 if tema == "uem" else 14, color_tit, True)
    p_toc = doc.add_paragraph()
    p_toc.paragraph_format.space_after = Pt(8)
    campo(p_toc.add_run(), instruccion)
    if aviso:
        p_aviso = doc.add_paragraph(
            "Haz clic derecho y selecciona «Actualizar campos» en Word para refrescar la numeración.",
            style="Nota",
        )
        p_aviso.paragraph_format.space_after = Pt(12)


def _titulo_apa(doc, etiqueta: str, titulo: str) -> None:
    """Cabecera APA 7: 'Tabla/Figura N' (campo SEQ en negrita) + título en cursiva."""
    p_num = doc.add_paragraph()
    p_num.paragraph_format.space_before = Pt(10)
    p_num.paragraph_format.space_after = Pt(2)
    p_num.paragraph_format.keep_with_next = True
    p_num.add_run(f"{etiqueta} ").bold = True
    r_seq = p_num.add_run()
    r_seq.bold = True
    campo(r_seq, f"SEQ {etiqueta} \\* ARABIC")
    if titulo:
        p_tit = doc.add_paragraph()
        p_tit.paragraph_format.space_after = Pt(4)
        p_tit.paragraph_format.keep_with_next = True
        p_tit.add_run(titulo).italic = True


def _nota_apa(doc, nota: str) -> None:
    if not nota:
        return
    p = doc.add_paragraph(style="Nota")
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(8)
    p.add_run("Nota. ").italic = True
    p.add_run(re.sub(r"(?i)^nota\.?\s*", "", nota.strip()))


def insertar_figura(
    doc, ruta_img: Path, titulo: str, nota: str = "", ancho_cm: float = 14.5
) -> None:
    """Inserta figura APA 7 con campo SEQ Figura para el Índice de Ilustraciones."""
    _titulo_apa(doc, "Figura", titulo)
    if ruta_img.exists():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_after = Pt(4)
        p_img.add_run().add_picture(str(ruta_img), width=Cm(ancho_cm))
    else:
        doc.add_paragraph(
            f"[PENDIENTE: imagen no encontrada ({ruta_img})]", style="Nota"
        )
    _nota_apa(doc, nota or "Elaboración propia.")


RE_DUDA = re.compile(r"\s*\[DUDA:\s*([^\]]+)\]")
RE_YA_NUMERADO = re.compile(r"^\d+(?:\.\d+)*\.?\s")


def comentar(doc, parrafo, texto: str, autor: str = "Nova") -> None:
    """Comentario de Word en el margen (17/12: las dudas van aqui, no como [PENDIENTE] dentro del texto)."""
    if not parrafo.runs:
        parrafo.add_run(" ")
    try:
        doc.add_comment(parrafo.runs, text=texto, author=autor, initials=autor[:2].upper())
    except Exception:  # python-docx < 1.2: sin comentarios, la duda se ve en una nota
        doc.add_paragraph(f"[Duda para el equipo: {texto}]", style="Nota")


def markdown_a_word(
    doc,
    md: str,
    estilo_cuerpo: str = "Cuerpo",
    tema: str | None = None,
    lang: str | None = None,
    numero: int | None = None,
) -> None:
    """Markdown sencillo -> estilos de la plantilla (### subtitulo, listas, > cita, tablas, figuras, ```codigo```).
    Bloques especiales: :::dafo ... :::, :::cartel ... :::, Tabla: Título | Nota y ![Título | Nota](ruta).
    numero: numero del apartado (Titulo 1). Con el, ### sale como Titulo 2 «n.m.» y #### como Titulo 3 «n.m.k.»
    (17/12: antes solo se numeraba el nivel 1). [DUDA: ...] sale como comentario de Word, no en el texto."""
    lineas = md.splitlines()
    i = 0
    tabla_meta: tuple[str, str] | None = None
    sub = [0, 0]
    while i < len(lineas):
        linea = lineas[i].rstrip()
        limpia = linea.strip()
        if m := re.match(r"^:::\s*(dafo|cartel)\s*$", limpia, re.IGNORECASE):
            bloque = []
            i += 1
            while i < len(lineas) and lineas[i].strip() != ":::":
                bloque.append(lineas[i])
                i += 1
            i += 1
            (dafo if m.group(1).lower() == "dafo" else cartel)(doc, bloque, tema)
            continue
        if limpia.startswith("```"):
            i += 1
            while i < len(lineas) and not lineas[i].strip().startswith("```"):
                doc.add_paragraph(lineas[i].rstrip() or " ", style="Codigo")
                i += 1
            i += 1
            doc.add_paragraph()
            continue
        if m_tab := RE_TABLA_APA.match(limpia):
            tit_t, _, nota_t = m_tab.group(1).partition("|")
            tabla_meta = (tit_t.strip(), nota_t.strip())
            i += 1
            continue
        if limpia.startswith("|"):
            bloque = []
            while i < len(lineas) and lineas[i].strip().startswith("|"):
                bloque.append(lineas[i])
                i += 1
            filas = _filas_md(bloque)
            if filas:
                if tabla_meta:
                    _titulo_apa(doc, "Tabla", tabla_meta[0])
                derecha = {
                    j
                    for j in range(len(filas[0]))
                    if all(_es_numero(f[j]) for f in filas[1:] if j < len(f) and f[j])
                }
                tabla(doc, filas, derecha=derecha, tema=tema)
                if tabla_meta and tabla_meta[1]:
                    _nota_apa(doc, tabla_meta[1])
                else:
                    doc.add_paragraph()
                tabla_meta = None
            continue
        i += 1
        if not limpia:
            continue
        if m_img := RE_IMAGEN.match(limpia):
            tit_f, _, nota_f = m_img.group(1).partition("|")
            insertar_figura(
                doc, Path(m_img.group(2).strip()), tit_f.strip(), nota_f.strip()
            )
            continue
        dudas = [d.strip() for d in RE_DUDA.findall(limpia)]
        limpia = re.sub(r"([.!?:])\s*\.(?=\s|$)", r"\1", RE_DUDA.sub("", limpia)).strip()
        if not limpia and not dudas:
            continue
        if m := re.match(r"^(#{3,6})\s+(.*)", limpia):
            nivel = 2 if len(m.group(1)) == 3 else 3
            texto_tit = m.group(2).strip("* ")
            if numero is not None and not RE_YA_NUMERADO.match(texto_tit):
                if nivel == 2:
                    sub[0], sub[1] = sub[0] + 1, 0
                    texto_tit = f"{numero}.{sub[0]}. {texto_tit}"
                else:
                    sub[1] += 1
                    texto_tit = f"{numero}.{max(sub[0], 1)}.{sub[1]}. {texto_tit}"
            p = doc.add_heading(texto_tit, level=nivel)
        elif re.match(r"^[-*•]\s+", limpia):
            p = doc.add_paragraph(style="List Bullet")
            texto_rico(p, re.sub(r"^[-*•]\s+", "", limpia))
        elif re.match(r"^\d+[.)]\s+", limpia):
            p = doc.add_paragraph(style="List Number")
            texto_rico(p, re.sub(r"^\d+[.)]\s+", "", limpia))
        elif limpia.startswith(">"):
            p = doc.add_paragraph(style="Quote")
            texto_rico(p, limpia.lstrip("> "))
        else:
            p = doc.add_paragraph(style=estilo_cuerpo)
            texto_rico(p, limpia)
        if lang:
            fijar_idioma_parrafo(p, lang)
        for duda in dudas:
            comentar(doc, p, duda)


def salto_pagina(doc) -> None:
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def portada(doc, guion: dict, tipo_portada: str) -> None:
    """formal: titulo, subtitulo y datos; apa: portada de estudiante (APA 7); cabecera: bloque compacto arriba."""
    centrado = WD_ALIGN_PARAGRAPH.CENTER
    if tipo_portada == "cabecera":
        p = doc.add_paragraph(guion.get("titulo", "").upper(), style="Title")
        p.alignment = centrado
        if guion.get("subtitulo"):
            doc.add_paragraph(guion["subtitulo"], style="Subtitle").alignment = centrado
        datos = []
        for claves, etiqueta in (
            (("modulo", "asignatura"), "Módulo"),
            (("autor",), "Alumno"),
            (("fecha",), ""),
        ):
            valor = next((guion[k] for k in claves if guion.get(k)), None)
            if valor:
                datos.append(f"{etiqueta}: {valor}" if etiqueta else str(valor))
        if datos:
            p = doc.add_paragraph("  |  ".join(datos), style="Nota")
            p.alignment = centrado
            p.runs[0].italic = True
            p.paragraph_format.space_after = Pt(14)
        return
    if tipo_portada == "uem" and guion.get("portada_estilo", "franja") == "franja":
        portada_uem(doc, guion)
        return
    if tipo_portada == "uem":
        logo = guion.get("logo")
        if logo and Path(logo).exists():
            p_logo = doc.add_paragraph()
            p_logo.alignment = centrado
            p_logo.add_run().add_picture(str(logo), width=Cm(6.0))
        else:
            p_inst = doc.add_paragraph()
            p_inst.alignment = centrado
            _run(
                p_inst,
                str(
                    guion.get("institucion")
                    or guion.get("centro")
                    or "[PENDIENTE: centro educativo]"
                ).upper(),
                13,
                "C8102E",
                True,
                "Verdana",
            )
        for _ in range(3):
            doc.add_paragraph()
        p = doc.add_paragraph(guion.get("titulo", ""), style="Title")
        p.alignment = centrado
        if guion.get("subtitulo"):
            p_sub = doc.add_paragraph(guion["subtitulo"], style="Subtitle")
            p_sub.alignment = centrado
        for _ in range(6):
            doc.add_paragraph()
        for claves, etiqueta in (
            (("ciclo", "curso", "titulacion"), "Titulación / Ciclo"),
            (("modulo", "asignatura"), "Módulo"),
            (("autor",), "Autor/a"),
            (("profesor", "tutor", "docente"), "Tutor/a"),
            (("fecha",), "Fecha"),
        ):
            valor = next((guion[k] for k in claves if guion.get(k)), None)
            if valor:
                p_d = doc.add_paragraph()
                p_d.alignment = centrado
                p_d.add_run(f"{etiqueta}: ").bold = True
                p_d.add_run(str(valor))
        salto_pagina(doc)
        return
    if tipo_portada == "apa":
        for _ in range(3):
            doc.add_paragraph()
        p = doc.add_paragraph()
        p.alignment = centrado
        p.add_run(guion.get("titulo", "")).bold = True
        doc.add_paragraph()
        # se aceptan los nombres que suele usar Nova (centro, curso, modulo, docente)
        for claves in (
            ("autor",),
            ("institucion", "centro"),
            ("curso", "ciclo"),
            ("asignatura", "modulo"),
            ("profesor", "docente"),
            ("fecha",),
        ):
            valor = next((guion[k] for k in claves if guion.get(k)), None)
            if valor:
                p = doc.add_paragraph(str(valor))
                p.alignment = centrado
        salto_pagina(doc)
        return
    for _ in range(6):
        doc.add_paragraph()
    p = doc.add_paragraph(guion.get("titulo", ""), style="Title")
    p.alignment = centrado
    if guion.get("subtitulo"):
        p = doc.add_paragraph(guion["subtitulo"], style="Subtitle")
        p.alignment = centrado
    for _ in range(10):
        doc.add_paragraph()
    for clave, etiqueta in (
        ("autor", "Elaborado por"),
        ("cliente_nombre", "Para"),
        ("fecha", "Fecha"),
        ("version", "Versión"),
    ):
        if guion.get(clave):
            p = doc.add_paragraph()
            p.alignment = centrado
            p.add_run(f"{etiqueta}: ").bold = True
            p.add_run(str(guion[clave]))
    salto_pagina(doc)


# ------------------------------------------------------------- portada de franja (17/12, Claude)
# Copia el diseño de la memoria hecha a mano: franja roja a la derecha a toda altura,
# institución arriba y autores abajo en blanco sobre la franja, cuadro rosado con el título y logo abajo a la
# izquierda. Sin número de página (primera página distinta). guion: "portada_estilo": "simple" = la portada antigua.
# El logo es del centro: cada usuario pone el suyo con "logo" en el guion (Nova no lleva ninguno).
EMU_CM = 360000
NS_FORMAS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
)


def _esc(texto: str) -> str:
    return str(texto).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _p_caja(texto: str, tam: int, negrita: bool = False, color: str = "FFFFFF", alinear: str = "right",
            interlineado: int = 240) -> str:
    """Párrafo para dentro de un cuadro de texto (tam en puntos)."""
    b = "<w:b/>" if negrita else ""
    rpr = f'<w:rPr>{b}<w:color w:val="{color}"/><w:sz w:val="{int(tam * 2)}"/></w:rPr>'
    return (
        f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="{interlineado}" w:lineRule="auto"/>'
        f'<w:ind w:firstLine="0"/><w:jc w:val="{alinear}"/>{rpr}</w:pPr>'
        f'<w:r>{rpr}<w:t xml:space="preserve">{_esc(texto) or " "}</w:t></w:r></w:p>'
    )


def _ancla(id_: int, nombre: str, x: int, y: int, ancho: int, alto: int, grafico: str, detras: bool = False,
           capa: int = 251659264) -> str:
    return (
        f'<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="{capa}" '
        f'behindDoc="{1 if detras else 0}" locked="0" layoutInCell="1" allowOverlap="1">'
        '<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{x}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{y}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{ancho}" cy="{alto}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        f'<wp:docPr id="{id_}" name="{_esc(nombre)}"/><wp:cNvGraphicFramePr/>{grafico}</wp:anchor>'
    )


def _forma(ancho: int, alto: int, relleno: str | None, borde: str | None, parrafos: str = "",
           margen: int = 0, crecer: bool = False) -> str:
    fill = f'<a:solidFill><a:srgbClr val="{relleno}"/></a:solidFill>' if relleno else "<a:noFill/>"
    ln = (f'<a:ln w="9525"><a:solidFill><a:srgbClr val="{borde}"/></a:solidFill></a:ln>' if borde
          else "<a:ln><a:noFill/></a:ln>")
    caja = f"<wps:txbx><w:txbxContent>{parrafos}</w:txbxContent></wps:txbx>" if parrafos else ""
    ajuste = "<a:spAutoFit/>" if crecer else "<a:noAutofit/>"
    tx = ' txBox="1"' if parrafos else ""
    return (
        '<a:graphic><a:graphicData uri="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
        f"<wps:wsp><wps:cNvSpPr{tx}/><wps:spPr>"
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{ancho}" cy="{alto}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{fill}{ln}</wps:spPr>{caja}'
        f'<wps:bodyPr rot="0" vert="horz" wrap="square" lIns="{margen}" tIns="{margen}" rIns="{margen}" '
        f'bIns="{margen}" anchor="t" anchorCtr="0"><a:prstTxWarp prst="textNoShape"><a:avLst/></a:prstTxWarp>'
        f"{ajuste}</wps:bodyPr></wps:wsp></a:graphicData></a:graphic>"
    )


def _imagen(rid: str, ancho: int, alto: int, id_: int) -> str:
    return (
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        f'<pic:pic><pic:nvPicPr><pic:cNvPr id="{id_}" name="logo.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{ancho}" cy="{alto}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
    )


def _autores(guion: dict) -> list[str]:
    autores = guion.get("autores") or guion.get("autor") or []
    if isinstance(autores, str):
        autores = [a.strip() for a in re.split(r"[,;\n]", autores) if a.strip()]
    return list(autores)


def portada_uem(doc, guion: dict) -> None:
    from docx.oxml import parse_xml

    rojo = guion.get("color_portada", "C00000")
    pag_w, pag_h = 21 * EMU_CM, int(29.7 * EMU_CM)
    franja_x = int(12.7 * EMU_CM)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run()
    formas = []
    # 1. Franja roja (detrás del texto)
    formas.append(_ancla(9001, "Franja", franja_x, 0, pag_w - franja_x, pag_h,
                         _forma(pag_w - franja_x, pag_h, rojo, None), detras=True, capa=251659264))
    # 2. Institución, centro y ciclo (arriba, sobre la franja)
    arriba = [_p_caja(str(guion.get("institucion") or "[PENDIENTE: centro educativo]").upper(), 12, True)]
    for clave, defecto in (("centro", "CENTRO PROFESIONAL"), ("ciclo", None)):
        valor = guion.get(clave, defecto)
        if valor:
            arriba.append(_p_caja(str(valor), 10))
    ancho_der = int(7.3 * EMU_CM)
    formas.append(_ancla(9002, "Institucion", int(13.1 * EMU_CM), int(2.0 * EMU_CM), ancho_der, int(4.9 * EMU_CM),
                         _forma(ancho_der, int(4.9 * EMU_CM), None, None, "".join(arriba)), capa=251660288))
    # 3. Cuadro del título
    tit = [_p_caja(str(guion.get("tipo_trabajo") or "PROYECTO INTERMODULAR").upper(), 17, True, "1E1E1E", "center"),
           _p_caja(" ", 6, False, "1E1E1E", "center"),
           _p_caja(guion.get("titulo", ""), 13, True, "1E1E1E", "center", 312)]
    if guion.get("subtitulo"):
        tit += [_p_caja(" ", 6, False, "1E1E1E", "center"), _p_caja(guion["subtitulo"], 11, False, "1E1E1E", "center")]
    ancho_t, alto_t = int(13.83 * EMU_CM), int(4.45 * EMU_CM)
    formas.append(_ancla(9003, "Titulo", int(2.54 * EMU_CM), int(9.03 * EMU_CM), ancho_t, alto_t,
                         _forma(ancho_t, alto_t, "FCE4E4", "000000", "".join(tit), margen=152400, crecer=True),
                         capa=251661312))
    # 4. Autores, tutor, lugar y fecha (abajo, sobre la franja); sube si hay muchos autores
    abajo = []
    autores = _autores(guion)
    if autores:
        abajo.append(_p_caja("Autores:" if len(autores) > 1 else "Autor/a:", 10, True))
        abajo += [_p_caja(a, 9.5) for a in autores]
    tutor = next((guion[k] for k in ("tutor", "profesor", "docente") if guion.get(k)), None)
    if tutor:
        abajo += [_p_caja(" ", 9.5), _p_caja(f"Tutor/a: {tutor}", 10, True)]
    lugar_fecha = ", ".join(str(guion[k]) for k in ("lugar", "fecha") if guion.get(k))
    if lugar_fecha:
        abajo += [_p_caja(" ", 9.5), _p_caja(lugar_fecha, 9.5)]
    alto_ab = int((len(abajo) * 0.5 + 0.3) * EMU_CM)
    formas.append(_ancla(9004, "Autores", int(13.1 * EMU_CM), pag_h - int(1.6 * EMU_CM) - alto_ab, ancho_der, alto_ab,
                         _forma(ancho_der, alto_ab, None, None, "".join(abajo) or _p_caja(" ", 9)), capa=251662336))
    # 5. Logo (abajo a la izquierda)
    logo = Path(guion.get("logo") or "")
    if logo.is_file():
        rid, _ = doc.part.get_or_add_image(str(logo))
        lado = int(1.62 * EMU_CM)
        formas.append(_ancla(9005, "Logo", int(2.96 * EMU_CM), int(25.6 * EMU_CM), lado, lado,
                             _imagen(rid, lado, lado, 9005), capa=251663360))
    for f in formas:
        r._r.append(parse_xml(f"<w:drawing {NS_FORMAS}>{f}</w:drawing>"))
    salto_pagina(doc)


def cabecera_pie_uem(doc, guion: dict) -> None:
    """Cabecera (logo + ciclo) y pie (título corto + número) como la v2. La portada no los lleva (titlePg)."""
    from docx.shared import Emu

    seccion = doc.sections[0]
    seccion.different_first_page_header_footer = True
    gris = RGBColor.from_string("777777")
    ancho = seccion.page_width - seccion.left_margin - seccion.right_margin
    # cabecera
    cab = seccion.header
    for par in cab.paragraphs:
        par._p.getparent().remove(par._p)
    t = cab.add_table(rows=1, cols=2, width=ancho)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_logo, c_txt = t.rows[0].cells
    c_logo.width, c_txt.width = Cm(2), Emu(ancho - Cm(2))
    logo = Path(guion.get("logo") or "")
    if logo.is_file():
        c_logo.paragraphs[0].add_run().add_picture(str(logo), width=Cm(0.85))
    pc = c_txt.paragraphs[0]
    pc.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = pc.add_run(str(guion.get("ciclo_largo") or guion.get("ciclo") or "").upper())
    r.font.size, r.font.color.rgb = Pt(8.5), gris
    # pie
    pie = seccion.footer
    for par in pie.paragraphs:
        par._p.getparent().remove(par._p)
    t = pie.add_table(rows=1, cols=2, width=ancho)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    c_tit, c_num = t.rows[0].cells
    c_tit.width, c_num.width = Emu(ancho - Cm(2)), Cm(2)
    corto = guion.get("titulo_corto") or str(guion.get("titulo", "")).split(":")[0]
    r = c_tit.paragraphs[0].add_run(corto.upper())
    r.font.size, r.font.color.rgb = Pt(8.5), gris
    pn = c_num.paragraphs[0]
    pn.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = pn.add_run()
    campo(r, "PAGE")
    r.font.size, r.font.color.rgb = Pt(9), RGBColor.from_string("444444")
    for celda in (c_logo, c_txt, c_tit, c_num):
        for par in celda.paragraphs:
            par.paragraph_format.space_after = Pt(0)
            par.paragraph_format.line_spacing = 1.0
            par.paragraph_format.first_line_indent = None


# ------------------------------------------------------------- campos y PDF (17/12, Claude)
# Antes: ExportAsFixedFormat sin actualizar campos -> PDF con el índice vacío. Ahora: se quita updateFields de
# settings (con él Word abre un diálogo oculto y se queda colgado), Word actualiza índices, SEQ y CITATION, guarda
# el .docx ya relleno y exporta el PDF.
PS_CAMPOS = r"""
param([string]$Doc, [string]$Pdf)
$ErrorActionPreference = 'Stop'
$w = New-Object -ComObject Word.Application
$w.Visible = $false
$w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($Doc, $false, $false, $false)
  foreach ($f in $d.Fields) { if ($f.Code.Text -match 'CITATION|SEQ') { [void]$f.Update() } }
  foreach ($t in $d.TablesOfContents) { [void]$t.Update() }
  foreach ($t in $d.TablesOfFigures) { [void]$t.Update() }
  $d.Repaginate()
  foreach ($t in $d.TablesOfContents) { [void]$t.UpdatePageNumbers() }
  foreach ($t in $d.TablesOfFigures) { [void]$t.UpdatePageNumbers() }
  $d.Save()
  if ($Pdf) { $d.ExportAsFixedFormat($Pdf, 17) }
  $d.Close($false)
  Write-Output 'OK'
} finally { $w.Quit() }
"""


def _update_fields(docx: Path, activar: bool) -> None:
    from docx import Document

    doc = Document(str(docx))
    settings = doc.settings.element
    for el in settings.findall(qn("w:updateFields")):
        settings.remove(el)
    if activar:
        el = OxmlElement("w:updateFields")
        el.set(qn("w:val"), "true")
        settings.append(el)
    for fld in doc.element.body.iter(qn("w:fldChar")):  # campos marcados dirty = diálogo oculto en Word
        fld.attrib.pop(qn("w:dirty"), None)
    doc.save(str(docx))


def actualizar_campos(docx: Path, pdf: Path | None = None) -> bool:
    """Word por COM: actualiza índices y campos, guarda el .docx y, si se pide, exporta el PDF. True si Word pudo."""
    import tempfile

    _update_fields(docx, activar=False)
    if pdf:
        pdf.unlink(missing_ok=True)
    script = Path(tempfile.gettempdir()) / "nova_campos_word.ps1"
    script.write_text(PS_CAMPOS, encoding="utf-8-sig")
    ok = False
    with contextlib.suppress(Exception):
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
             "-Doc", str(docx), "-Pdf", str(pdf) if pdf else ""],
            capture_output=True, text=True, timeout=240,
        )
        ok = "OK" in (res.stdout or "") and (pdf is None or pdf.exists())
    if not ok:  # sin Word: que lo actualice Word al abrirlo
        _update_fields(docx, activar=True)
    return ok


def a_pdf(docx: Path) -> Path | None:
    """Word (índices y campos actualizados antes de exportar) -> PDF; si no hay Word, LibreOffice."""
    pdf = docx.with_suffix(".pdf")
    if actualizar_campos(docx, pdf) and pdf.exists():
        return pdf
    return _a_pdf_libreoffice(docx)


def _a_pdf_libreoffice(docx: Path) -> Path | None:
    """Word (identico al .docx) -> LibreOffice. Devuelve la ruta del PDF o None."""
    pdf = docx.with_suffix(".pdf")
    soffice = shutil.which("soffice") or next(
        (
            str(x)
            for x in (Path("C:/Program Files/LibreOffice/program/soffice.exe"),
                      Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"))  # v3.2: macOS
            if x.exists()
        ),
        None,
    )
    if soffice:
        subprocess.run(
            [
                soffice,
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                str(pdf.parent),
                str(docx),
            ],
            capture_output=True,
            timeout=180,
        )
    return pdf if pdf.exists() else None


def hueco(doc):
    """Separacion pequena (un parrafo vacio de 9 pt, sin espacio despues)."""
    p = doc.add_paragraph(style="Nota")
    p.paragraph_format.space_after = Pt(0)
    return p
