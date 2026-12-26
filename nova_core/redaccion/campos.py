"""Piezas comunes de los documentos de DATOS nuevos (22/12/2026, Claude): sin IA, lo que falta sale [PENDIENTE: ...]."""

from __future__ import annotations

from pathlib import Path

from docx import Document

from . import base, borrador

AVISO_PROFESIONAL = (
    "> **Modelo orientativo.** Antes de firmarlo, publicarlo o usarlo con un cliente debe revisarlo un profesional "
    "(abogado o asesor). Quita este aviso cuando esté revisado."
)


class Campos:
    """Lee el guion. Si un dato falta, devuelve [PENDIENTE: etiqueta] y lo apunta en `faltan`."""

    def __init__(self, guion: dict):
        self.g, self.faltan = guion, []

    def crudo(self, clave: str):
        v = self.g
        for parte in clave.split("."):
            v = v.get(parte) if isinstance(v, dict) else None
        return v

    def falta(self, clave: str, etiqueta: str) -> str:
        if clave not in self.faltan:
            self.faltan.append(clave)
        return f"[PENDIENTE: {etiqueta}]"

    def txt(self, clave: str, etiqueta: str) -> str:
        return self.valor(self.crudo(clave), clave, etiqueta)

    def valor(self, v, clave: str, etiqueta: str) -> str:
        if isinstance(v, (list, tuple)):
            v = ", ".join(str(x) for x in v if x not in (None, ""))
        if v is None or isinstance(v, bool) or not str(v).strip():
            return self.falta(clave, etiqueta)
        return str(v).strip()

    def lista(self, clave: str, etiqueta: str) -> list[str]:
        v = self.crudo(clave)
        if not isinstance(v, list) or not v:
            return [f"- {self.falta(clave, etiqueta)}"]
        return [f"- {self.valor(x, f'{clave}[{i}]', etiqueta)}" for i, x in enumerate(v, 1)]

    def tabla(self, clave: str, columnas: list[tuple[str, str]], opcional: bool = False) -> list[str]:
        """Tabla Markdown desde una lista de diccionarios. columnas: [(clave, cabecera)]."""
        filas = self.crudo(clave)
        if not isinstance(filas, list) or not filas:
            if opcional:
                return []
            filas = [{}]
        salida = ["| " + " | ".join(c for _, c in columnas) + " |", "|" + "---|" * len(columnas)]
        for i, f in enumerate(filas, 1):
            f = f if isinstance(f, dict) else {columnas[0][0]: f}
            celdas = [self.valor(f.get(k), f"{clave}[{i}].{k}", c.lower()) for k, c in columnas]
            salida.append("| " + " | ".join(c.replace("|", "/").replace("\n", " ") for c in celdas) + " |")
        return salida + [""]

    def parte(self, clave: str, rol: str) -> str:
        """'**Nombre**, con NIF X y domicilio en Y, representada por Z'."""
        p = self.crudo(clave) or {}
        t = (f"**{self.txt(f'{clave}.nombre', f'nombre o razón social del {rol}')}**, con NIF "
             f"{self.txt(f'{clave}.documento', f'NIF del {rol}')} y domicilio en "
             f"{self.txt(f'{clave}.direccion', f'domicilio del {rol}')}")
        if p.get("firmante") and p["firmante"] != p.get("nombre"):
            t += f", representado por {p['firmante']}"
            if p.get("cargo"):
                t += f" ({p['cargo']})"
        return t


def firmas(c: Campos, a: tuple[str, str], b: tuple[str, str]) -> str:
    """Tabla de firmas. a/b: (clave de la parte, rotulo)."""
    def nombre(clave):
        p = c.crudo(clave) or {}
        return p.get("firmante") or p.get("nombre") or "[PENDIENTE: quién firma]"

    return "\n".join([
        f"| {a[1]} | {b[1]} |", "|---|---|",
        f"| Nombre: {nombre(a[0])} | Nombre: {nombre(b[0])} |",
        "| Fecha: | Fecha: |", "| Firma: | Firma: |",
    ])


def sec(titulo: str, *lineas) -> dict:
    cuerpo = []
    for x in lineas:
        cuerpo += x if isinstance(x, list) else [x, ""]
    return {"titulo": titulo, "cuerpo": "\n".join(cuerpo).strip()}


def cuidar_tablas(doc) -> None:
    """Tablas cortas sin partir entre paginas (y unidas a la linea de antes), texto a la izquierda y sitio para firmar."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    previo = None
    for el in doc.element.body.iterchildren():
        if el.tag.endswith("}p"):
            previo = Paragraph(el, doc)
        elif el.tag.endswith("}tbl"):
            t = Table(el, doc)
            corta = len(t.rows) <= 8
            if previo is not None:
                previo.paragraph_format.keep_with_next = True
            for i, fila in enumerate(t.rows):
                for celda in fila.cells:
                    for p in celda.paragraphs:
                        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                        if (corta or i == 0) and i < len(t.rows) - 1:
                            p.paragraph_format.keep_with_next = True
                if fila.cells[0].text.strip() == "Firma:":
                    fila.height = Cm(1.8)


def a_docx(guion: dict, tipo: str, secciones: list[dict], ruta: Path) -> None:
    ficha = base.cargar_ficha(tipo)
    titulo = guion.get("titulo") or ficha["nombre"]
    borrador.a_word({**guion, "titulo": titulo, "portada": False}, ficha, secciones, Path(ruta))
    doc = Document(str(ruta))
    cuidar_tablas(doc)
    doc.save(str(ruta))


def a_md(guion: dict, tipo: str, secciones: list[dict], ruta: Path) -> None:
    ficha = base.cargar_ficha(tipo)
    borrador.a_markdown({**guion, "titulo": guion.get("titulo") or ficha["nombre"]}, secciones, Path(ruta))
