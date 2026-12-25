"""ANTEPROYECTO a Word (19/12/2026). Documento de DATOS, sin IA: da formato a docs/ANTEPROYECTO.md.

Nova escribe el Markdown (plantilla: herramientas/construccion/plantillas/ANTEPROYECTO.md); aqui solo se maqueta:
- Se quitan los comentarios HTML (son guia para Nova, no para el cliente), el titulo `# ...` y la lista de ficha
  inicial (pasa a una tabla breve en la portada).
- `## N. Titulo` -> Titulo 1 (la numeracion del propio texto, sin duplicar); `###` -> Titulo 2 numerado N.m.
- Bloques ```mermaid: se numeran 01, 02... y su tipo sale de `%% diagrama: <tipo>`. Si existe
  <carpeta del md>/diagramas/NN_<tipo>.png se inserta como figura; si no, queda el codigo (sin lineas `%%`) con una
  nota y se devuelve "diagrama NN sin renderizar".
- Bloques ```plantuml: misma idea con numeracion propia P01, P02... (busca diagramas/P01_*.png; si no hay, codigo y
  "diagrama P01 sin renderizar"). Lo que no sea mermaid ni plantuml pasa tal cual a markdown_a_word.
- Devuelve la lista de pendientes: archivo que falta, diagramas sin renderizar y restos de plantilla
  (`{{`, `[PENDIENTE`, `%% EJEMPLO`) con su linea.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import estilos, word

TITULOS_DIAGRAMA = {
    "casos_uso": "Diagrama de casos de uso",
    "clases": "Diagrama de clases",
    "secuencia": "Diagrama de secuencia",
    "actividad": "Diagrama de actividad",
    "estados": "Diagrama de estados",
    "despliegue": "Diagrama de despliegue",
    "er": "Modelo entidad-relación",
    "c4_contexto": "C4 · Contexto",
    "c4_contenedores": "C4 · Contenedores",
    "c4_componentes": "C4 · Componentes",
}
NOTA_SIN_RENDERIZAR = (
    "Diagrama en {motor} sin renderizar (falta {herramienta}). Se ve pegándolo en un visor de {motor}."
)
RE_COMENTARIO = re.compile(r"<!--.*?-->", re.DOTALL)
RE_TIPO = re.compile(r"^\s*%%\s*diagrama:\s*([\w\-]+)", re.IGNORECASE)
RE_SECCION = re.compile(r"^##\s+(.*\S)\s*$")
RE_YA_NUMERADO = re.compile(r"^\d+(?:\.\d+)*\.?\s")


def _quitar_comentarios(texto: str) -> str:
    """Quita <!-- ... --> conservando los saltos de linea (para que los numeros de linea sigan valiendo)."""
    return RE_COMENTARIO.sub(lambda m: "\n" * m.group(0).count("\n"), texto)


RE_INICIO_BLOQUE = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|\||#|```|>)")
RE_ES_ITEM = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s)")


def _unir_lineas(lineas: list[str]) -> list[str]:
    """Une las lineas "blandas" de un mismo parrafo o bullet (Markdown estandar): una linea no vacia que no empieza
    por -, *, +, 1., |, #, > ni ``` y sigue a un parrafo o bullet es su continuacion. No toca bloques de codigo ni
    tablas ni titulos. Una linea que acaba en dos espacios (salto duro) no se une con la siguiente."""
    out: list[str] = []
    en_codigo = False
    previa_unible = False  # la ultima linea de `out` es parrafo o bullet y admite continuacion
    for ln in lineas:
        limpia = ln.strip()
        if limpia.startswith("```"):
            en_codigo = not en_codigo
            out.append(ln)
            previa_unible = False
            continue
        if en_codigo:
            out.append(ln)
            continue
        if not limpia:
            out.append(ln)
            previa_unible = False
            continue
        if previa_unible and not RE_INICIO_BLOQUE.match(ln):
            out[-1] = out[-1].rstrip() + " " + limpia
            previa_unible = not ln.endswith("  ")
            continue
        out.append(ln)
        previa_unible = (
            not ln.startswith("  ") or RE_ES_ITEM.match(ln) is not None
        ) and not limpia.startswith(("|", "#", ">")) and not ln.endswith("  ")
    return out


def _localizar(guion: dict, ruta_docx: Path) -> Path | None:
    nombre = guion.get("archivo")
    if not nombre:
        return None
    ruta = Path(nombre)
    candidatas = [ruta] if ruta.is_absolute() else [Path(ruta_docx).parent / ruta, Path.cwd() / ruta]
    return next((c for c in candidatas if c.is_file()), None)


def _restos_de_plantilla(texto_limpio: str) -> list[str]:
    avisos = []
    for n, linea in enumerate(texto_limpio.splitlines(), start=1):
        for marca in ("{{", "[PENDIENTE", "%% EJEMPLO"):
            if marca in linea:
                avisos.append(f"pendiente: {linea.strip()[:80]} (línea {n})")
                break
    return avisos


def _ficha(lineas: list[str]) -> dict[str, str]:
    """`- Proyecto: X · Fecha: Y` y `- Estado: Z` -> {"Proyecto": "X", "Fecha": "Y", "Estado": "Z"}."""
    campos: dict[str, str] = {}
    for linea in lineas:
        for trozo in re.sub(r"^[-*]\s+", "", linea.strip()).split(" · "):
            clave, sep, valor = trozo.partition(":")
            if sep and clave.strip() and valor.strip():
                campos[clave.strip()] = valor.strip()
    return campos


def _codigo(doc, lineas: list[str]) -> None:
    for linea in lineas:
        if linea.strip().startswith("%%"):
            continue
        doc.add_paragraph(linea.rstrip() or " ", style="Codigo")
    doc.add_paragraph()


def anteproyecto_docx(guion: dict, ruta_docx: Path) -> list[str]:
    ruta_docx = Path(ruta_docx)
    doc = estilos.abrir("formal")
    pendientes: list[str] = []
    ruta_md = _localizar(guion, ruta_docx)
    titulo = guion.get("titulo") or "Anteproyecto"

    if ruta_md is None:
        doc.add_paragraph(titulo, style="Title")
        word.markdown_a_word(
            doc,
            f"[PENDIENTE: no se encuentra el archivo del anteproyecto ({guion.get('archivo') or 'sin indicar'}). "
            "Indica la ruta en \"archivo\" del guion o genera antes docs/ANTEPROYECTO.md.]",
        )
        doc.save(str(ruta_docx))
        return ["archivo"]

    limpio = _quitar_comentarios(ruta_md.read_text(encoding="utf-8"))
    pendientes += _restos_de_plantilla(limpio)
    lineas = limpio.splitlines()
    carpeta_diagramas = ruta_md.parent / "diagramas"

    # 1) ficha inicial: lo que hay antes del primer "## " (titulo y lista de datos)
    primera = next((i for i, ln in enumerate(lineas) if RE_SECCION.match(ln)), len(lineas))
    ficha = _ficha([ln for ln in lineas[:primera] if re.match(r"^\s*[-*]\s+", ln)])
    cuerpo_previo = [
        ln for ln in lineas[:primera]
        if ln.strip() and not ln.startswith("# ") and not re.match(r"^\s*[-*]\s+", ln)
    ]

    # 2) portada sobria
    doc.add_paragraph(titulo, style="Title")
    if guion.get("cliente"):
        doc.add_paragraph(f"Cliente: {guion['cliente']}", style="Subtitle")
    filas = []
    for etiqueta, valor in (
        ("Autor", guion.get("autor")),
        ("Fecha", guion.get("fecha") or ficha.get("Fecha")),
        ("Tamaño", ficha.get("Tamaño")),
        ("Estado", ficha.get("Estado")),
        ("Parte de", ficha.get("Parte de")),
        ("Decide", ficha.get("Decide")),
    ):
        if valor:
            filas.append([etiqueta, str(valor)])
    if filas:
        word.tabla(doc, filas, anchos_cm=[3.5, 12.0], cabecera=False)
    word.salto_pagina(doc)

    # 3) cuerpo
    buffer: list[str] = list(cuerpo_previo)
    n_seccion: int | None = None
    n_sub = 0
    n_mermaid = n_plantuml = 0

    def volcar() -> None:
        if any(b.strip() for b in buffer):
            word.markdown_a_word(doc, "\n".join(_unir_lineas(buffer)))
        buffer.clear()

    def diagrama(lenguaje: str, codigo: list[str]) -> None:
        nonlocal n_mermaid, n_plantuml
        volcar()
        if lenguaje == "mermaid":
            n_mermaid += 1
            num = f"{n_mermaid:02d}"
            motor, herramienta, patron = "Mermaid", "mermaid-cli", None
        else:
            n_plantuml += 1
            num = f"P{n_plantuml:02d}"
            motor, herramienta, patron = "PlantUML", "PlantUML", f"{num}_*.png"
        tipo = next((m.group(1).lower() for c in codigo if (m := RE_TIPO.match(c))), "")
        png = None
        if lenguaje == "mermaid" and tipo:
            png = carpeta_diagramas / f"{num}_{tipo}.png"
        elif patron:
            png = next(iter(sorted(carpeta_diagramas.glob(patron))), None)
            if png and not tipo:
                tipo = png.stem.split("_", 1)[-1]
        nombre = TITULOS_DIAGRAMA.get(tipo, f"Diagrama {motor}")
        if png and png.is_file():
            word.insertar_figura(doc, png, nombre)
            return
        doc.add_paragraph(NOTA_SIN_RENDERIZAR.format(motor=motor, herramienta=herramienta), style="Nota")
        _codigo(doc, codigo)
        pendientes.append(f"diagrama {num} sin renderizar")

    i = primera
    while i < len(lineas):
        linea = lineas[i]
        limpia = linea.strip()
        if limpia.startswith("```"):
            lenguaje = limpia[3:].strip().lower()
            cierre = next((j for j in range(i + 1, len(lineas)) if lineas[j].strip().startswith("```")), len(lineas))
            if lenguaje in ("mermaid", "plantuml"):
                diagrama(lenguaje, lineas[i + 1:cierre])
            else:
                buffer.extend(lineas[i:cierre + 1])
            i = cierre + 1
            continue
        if m := RE_SECCION.match(linea):
            volcar()
            texto = m.group(1)
            doc.add_heading(texto, level=1)
            m_n = re.match(r"^(\d+)[.)]\s", texto)
            n_seccion, n_sub = (int(m_n.group(1)) if m_n else None), 0
        elif m := re.match(r"^###\s+(.*\S)\s*$", linea):
            texto = m.group(1).strip("* ")
            if n_seccion is not None and not RE_YA_NUMERADO.match(texto):
                n_sub += 1
                texto = f"{n_seccion}.{n_sub}. {texto}"
            buffer.append(f"### {texto}")
        else:
            buffer.append(linea)
        i += 1
    volcar()
    doc.save(str(ruta_docx))
    return pendientes
