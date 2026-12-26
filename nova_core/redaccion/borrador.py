"""Documentos de REDACCION (proyecto, academico, tesis, informe, software): borrador por secciones.

borrador.md es el documento de trabajo. Cada seccion lleva una marca:
    <!-- nova:seccion id=3 estado=borrador -->     Qwen la puede rehacer
    <!-- nova:seccion id=3 estado=bloqueada -->    el usuario la dio por buena: nadie la toca
el usuario puede corregir el .md a mano; las secciones que edita se respetan si las bloquea.
"""

import re
import shutil
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm

from . import calidad, estilos, word
from .base import MARCA_PENDIENTE, limpiar_salida_qwen, qwen

RE_MARCA = re.compile(r"<!-- nova:seccion id=(\d+) estado=(\w+) -->")
REGLAS_COMUNES = (
    "Escribes en español de España claro y correcto, con todas sus tildes y eñes, como una persona y no como un folleto. "
    "PROHIBIDO inventar cifras, fechas, plazos, porcentajes, nombres, empresas, leyes, articulos o datos tecnicos que no "
    "esten en los DATOS CON FUENTE, en los puntos o en el contexto: un numero que no te han dado no se escribe, ni con "
    "cifra ni con letra. Si falta un dato, escribe la frase sin el y deja la duda al final del parrafo asi: "
    "[DUDA: que falta o que hay que confirmar] (saldra como comentario de Word, no en el texto). "
    "Nada de frases grandilocuentes ni de relleno ('en el mundo actual', 'cabe destacar', 'es imperativo', 'sinergia', "
    "'a nivel de', 'como valor diferencial', 'este enfoque facilita'). "
    "No escribas el titulo de la seccion, ni saludos, ni comentarios sobre lo que vas a hacer. "
    "Usa parrafos; listas solo si enumeras cosas; tablas Markdown solo si comparas datos que te han dado. "
    "Si la seccion tiene partes, empieza cada una con '### Nombre de la parte' (sin numero: lo pone el programa)."
)
# 17/12 (el usuario): voz de las memorias del equipo. Manda sobre el perfil "academico" de gemini-humanizer-prose.
VOZ_EQUIPO = (
    "VOZ: primera persona del plural para lo que hace el equipo (hemos analizado, decidimos, usamos, planificamos): "
    "metodologia, decisiones y planificacion. Tercera persona para describir el producto (la aplicacion calcula, el "
    "servidor guarda). Tono claro y cercano pero sin coloquialismos ni tuteo; frases cortas; pocas siglas: explica cada "
    "una la primera vez y no amontones varias en la misma frase. "
    "NO escribas la declaracion de uso de inteligencia artificial: la genera el programa."
)


def normalizar_secciones(guion: dict) -> list[str]:
    """22/12: en una autorizacion el texto venia en "contenido", se ignoraba sin avisar y Qwen se lo invento.
    Ahora "contenido", "texto" y "cuerpo" cuentan como "literal". Devuelve los titulos cambiados."""
    cambiadas = []
    for s in guion.get("secciones") or []:
        if s.get("literal") or s.get("puntos"):
            continue
        for clave in ("contenido", "texto", "cuerpo"):
            if isinstance(s.get(clave), str) and s[clave].strip():
                s["literal"] = s.pop(clave)
                cambiadas.append(str(s.get("titulo", "")))
                break
    return cambiadas


def marcar_inventados(guion: dict, ruta: Path, dado) -> list[tuple[str, str, str]]:
    """Cambia en borrador.md los datos que no constan en lo dado por [PENDIENTE: ...]. Solo recien generado:
    ahi los "literal" salen bloqueados, pero tambien los escribe Nova. Lo que el usuario bloquea despues no pasa por aqui."""
    from . import inventados

    secciones, hechos = leer(ruta), []
    for s in secciones:
        if s["titulo"].strip().lower().startswith(("referencias", "bibliograf")):
            continue
        s["cuerpo"], malos = inventados.marcar_texto(s["cuerpo"], dado)
        hechos += [(s["titulo"], v, t) for v, t in malos]
    if hechos:
        escribir(ruta, guion, secciones)
    return hechos


def secciones_del_guion(guion: dict, ficha: dict) -> list[dict]:
    secciones = guion.get("secciones") or [
        {"titulo": s["titulo"], "puntos": [s.get("guia", "")]}
        for s in ficha["secciones"]
    ]
    return [{"id": n, **s} for n, s in enumerate(secciones, start=1)]


def _prompt(
    guion: dict, ficha: dict, sec: dict, nota: str = "", texto_previo: str = ""
) -> tuple[str, str]:
    voz = f" {VOZ_EQUIPO}" if ficha.get("voz") == "equipo" else ""
    sistema = f"{ficha.get('rol', 'Eres redactor profesional.')} {REGLAS_COMUNES}{voz} Tono: {guion.get('tono') or ficha.get('tono', 'formal')}."
    puntos = (
        "\n".join(f"- {p}" for p in sec.get("puntos", []) if p)
        or "- Desarrolla la seccion segun su titulo."
    )
    contexto = guion.get("contexto", "")
    datos_f = calidad.texto_datos(guion)
    prompt = (
        f"Documento: {guion.get('titulo', '')}\n"
        + (
            f"Contexto general (datos verdaderos, usalos tal cual):\n{contexto}\n\n"
            if contexto
            else ""
        )
        + (
            f"DATOS CON FUENTE (los unicos numeros, fechas y plazos que puedes usar):\n{datos_f}\n\n"
            if datos_f
            else ""
        )
        + f"Seccion a redactar: {sec['titulo']}\nPuntos que debe cubrir:\n{puntos}\n\n"
        f"Extension: unas {sec.get('palabras') or ficha.get('palabras_por_seccion', 250)} palabras como maximo."
    )
    if texto_previo:
        prompt += f"\n\nVersion anterior de la seccion:\n{texto_previo}"
    if nota:
        prompt += f"\n\nCorreccion pedida por el usuario (obligatoria): {nota}"
    return prompt, sistema


def redactar_seccion(
    guion: dict, ficha: dict, sec: dict, nota: str = "", texto_previo: str = ""
) -> str:
    if sec.get("literal"):
        return sec["literal"].strip()
    if ficha.get("exige_dado") and not any(str(p).strip() for p in sec.get("puntos", [])):
        return f"[PENDIENTE: contenido de «{sec['titulo']}»; no hay puntos ni texto y no se inventa]"
    prompt, sistema = _prompt(guion, ficha, sec, nota, texto_previo)
    palabras = sec.get("palabras") or ficha.get("palabras_por_seccion", 250)
    texto = qwen(prompt, sistema, max_tokens=int(palabras * 2.6) + 200)
    return limpiar_salida_qwen(
        texto, sec["titulo"], permitir_codigo=ficha.get("codigo", False)
    )


# ------------------------------------------------------------- archivo .md


def leer(ruta: Path) -> list[dict]:
    texto = ruta.read_text(encoding="utf-8")
    partes = RE_MARCA.split(texto)
    secciones = []
    for i in range(1, len(partes), 3):
        bloque = partes[i + 2].strip().splitlines()
        titulo = re.sub(r"^#+\s*", "", bloque[0]).strip() if bloque else ""
        secciones.append(
            {
                "id": int(partes[i]),
                "estado": partes[i + 1],
                "titulo": titulo,
                "cuerpo": "\n".join(bloque[1:]).strip(),
            }
        )
    return secciones


def escribir(ruta: Path, guion: dict, secciones: list[dict]) -> None:
    lineas = [
        f"# {guion.get('titulo', 'Documento')}",
        "",
        "<!-- Borrador de Nova. Corrige lo que quieras aqui mismo. Para que Nova no vuelva a tocar una seccion: "
        "redactar.py bloquear --seccion N -->",
        "",
    ]
    for s in secciones:
        lineas += [
            f"<!-- nova:seccion id={s['id']} estado={s['estado']} -->",
            f"## {s['titulo']}",
            "",
            s["cuerpo"],
            "",
        ]
    ruta.write_text("\n".join(lineas), encoding="utf-8")


def guardar_version(ruta: Path) -> Path | None:
    """Copia el borrador actual a versiones/borrador_vN.md antes de reescribirlo (17/12: nada se sobrescribe)."""
    if not ruta.exists():
        return None
    carpeta = ruta.parent / "versiones"
    carpeta.mkdir(exist_ok=True)
    n = 1 + max(
        (int(m.group(1)) for f in carpeta.glob(f"{ruta.stem}_v*{ruta.suffix}")
         if (m := re.search(r"_v(\d+)$", f.stem))),
        default=0,
    )
    copia = carpeta / f"{ruta.stem}_v{n}{ruta.suffix}"
    shutil.copy2(ruta, copia)
    return copia


def generar(guion: dict, ficha: dict, ruta: Path) -> list[dict]:
    if copia := guardar_version(ruta):
        print(f"[*] El borrador anterior queda en {copia}")
    secciones = []
    lista = secciones_del_guion(guion, ficha)
    for sec in lista:
        print(f"  -> [{sec['id']}/{len(lista)}] {sec['titulo']}", flush=True)
        cuerpo = redactar_seccion(guion, ficha, sec)
        secciones.append(
            {
                "id": sec["id"],
                "estado": "bloqueada" if sec.get("literal") else "borrador",
                "titulo": sec["titulo"],
                "cuerpo": cuerpo,
            }
        )
        escribir(
            ruta, guion, secciones
        )  # se guarda seccion a seccion: si algo falla no se pierde lo hecho
    return secciones


def rehacer(
    guion: dict, ficha: dict, ruta: Path, ids: list[int], nota: str = ""
) -> list[str]:
    secciones = leer(ruta)
    guion_por_id = {s["id"]: s for s in secciones_del_guion(guion, ficha)}
    hechas = []
    if copia := guardar_version(ruta):
        print(f"[*] Versión anterior guardada en {copia}")
    for s in secciones:
        if s["id"] not in ids:
            continue
        if s["estado"] == "bloqueada":
            print(
                f"[aviso] La seccion {s['id']} esta bloqueada: no se toca (desbloqueala si quieres rehacerla)."
            )
            continue
        base = guion_por_id.get(s["id"], {"titulo": s["titulo"], "puntos": []})
        base = {**base, "titulo": s["titulo"], "literal": None}
        print(f"  -> rehaciendo {s['id']}: {s['titulo']}", flush=True)
        s["cuerpo"] = redactar_seccion(
            guion, ficha, base, nota=nota, texto_previo=s["cuerpo"] if nota else ""
        )
        hechas.append(s["titulo"])
    escribir(ruta, guion, secciones)
    return hechas


def cambiar_estado(guion: dict, ruta: Path, ids: list[int] | None, estado: str) -> None:
    secciones = leer(ruta)
    for s in secciones:
        if ids is None or s["id"] in ids:
            s["estado"] = estado
    escribir(ruta, guion, secciones)


def resumen(ruta: Path) -> str:
    filas = []
    for s in leer(ruta):
        n_pend = s["cuerpo"].count(MARCA_PENDIENTE)
        n_duda = s["cuerpo"].count("[DUDA:")
        filas.append(
            f"  {s['id']:>2}. [{s['estado']:<9}] {s['titulo']}  ({len(s['cuerpo'].split())} palabras"
            + (f", {n_pend} PENDIENTE" if n_pend else "")
            + (f", {n_duda} DUDA" if n_duda else "")
            + ")"
        )
    return "\n".join(filas)


# ------------------------------------------------------------- exportar


def _orden_ref(ref: str) -> str:
    return re.sub(r"[*_]", "", ref).strip().lower()


def _escribir_referencias(doc, referencias: list[str], estilo: str) -> None:
    """APA 7 escrito a mano (17/12): *título* en cursiva con texto_rico, alineado a la izquierda y con sangría
    francesa. NUNCA el campo BIBLIOGRAPHY de Word: en español solo trae APA 6 y mete «Obtenido de»."""
    referencias = [r.strip() for r in referencias if r and r.strip()]
    if not referencias:
        return
    doc.add_heading("Referencias", level=1)
    usar_francesa = estilo in ("apa", "uem")
    tiene_est_ref = "Referencia" in {s.name for s in doc.styles}
    for ref in sorted(dict.fromkeys(referencias), key=_orden_ref):
        p = doc.add_paragraph(
            style="Referencia" if (usar_francesa and tiene_est_ref) else None,
        )
        word.texto_rico(p, ref)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        if usar_francesa:
            p.paragraph_format.left_indent = Cm(1.27)
            p.paragraph_format.first_line_indent = Cm(-1.27)


def _es_preliminar(titulo: str) -> bool:
    return titulo.strip().lower().startswith(("resumen", "abstract"))


def _es_especial_final(titulo: str) -> str | None:
    bajo = titulo.strip().lower()
    if bajo.startswith(("referencias", "bibliograf")):
        return "referencias"
    if bajo.startswith("anexo"):
        return "anexos"
    return None


def _encabezado(n: int, titulo: str, numerar: bool) -> str:
    """Numera la seccion salvo que ya venga numerada o sea anexo/referencias/resumen (15/12, Claude)."""
    import re as _re
    if (
        not numerar
        or _re.match(r"^\d+[.)]\s", titulo.strip())
        or _es_especial_final(titulo)
        or _es_preliminar(titulo)
    ):
        return titulo
    return f"{n}. {titulo}"


# ------------------------------------------------------------- declaración de IA (17/12, Claude)
# Se genera a partir de lo que de verdad hizo la IA: secciones con "literal" = las escribió el equipo; con "puntos" =
# borrador de Qwen (local) a partir de los puntos del equipo. Usos permitidos (Luz Verde) de la normativa del centro.
TITULO_DECLARACION = "Declaración de uso de inteligencia artificial"
RE_DECLARACION_MD = re.compile(
    r"(?ims)^#{3,6}\s*[^\n]*declaraci[oó]n[^\n]*(?:inteligencia artificial|\bIA\b)[^\n]*\n.*?(?=^#{1,6}\s|\Z)"
)
USOS_LUZ_VERDE = [
    "lluvia de ideas",
    "organización de la estructura del documento",
    "revisión ortográfica, gramatical y de estilo",
]


def _lista_es(cosas: list[str]) -> str:
    cosas = [c for c in cosas if c]
    if len(cosas) <= 1:
        return "".join(cosas)
    return ", ".join(cosas[:-1]) + " y " + cosas[-1]


def _es_metodologia(titulo: str) -> bool:
    return bool(re.match(r"(?i)^\s*(\d+[.)]\s*)?(metodolog|material y m[eé]todo)", titulo))


def declaracion_ia(guion: dict, ficha: dict) -> str:
    """Texto (Markdown, sin título) de la declaración, en primera persona del plural."""
    from .base import _modelo_nova

    ia = guion.get("ia") or {}
    secciones = secciones_del_guion(guion, ficha)
    hechas_ia = [s["titulo"] for s in secciones if not s.get("literal") and not _es_especial_final(s["titulo"])]
    del_equipo = [s["titulo"] for s in secciones if s.get("literal") and not _es_especial_final(s["titulo"])]
    herramientas = list(ia.get("herramientas") or [])
    if hechas_ia and not any("qwen" in h.lower() for h in herramientas):
        herramientas.append(f"el modelo Qwen ({_modelo_nova('coder')}), ejecutado en local")
    usos = list(ia.get("usos") or USOS_LUZ_VERDE)
    if hechas_ia:
        usos.append("apoyo en la redacción de borradores a partir de los puntos que definimos como equipo")
    usos += list(ia.get("usos_extra") or [])
    if not herramientas:
        return "[PENDIENTE: qué herramientas de IA habéis usado (en el guion: \"ia\": {\"herramientas\": [...]})]"
    lineas = [
        "Según la normativa del proyecto, declaramos que hemos usado "
        f"{_lista_es(herramientas)} como apoyo. Solo en usos permitidos (Luz Verde): {_lista_es(usos)}."
    ]
    if del_equipo and hechas_ia:
        eq = _lista_es(["«" + t + "»" for t in del_equipo])
        ia_t = _lista_es(["«" + t + "»" for t in hechas_ia])
        lineas.append(
            (f"Los apartados {eq} los hemos redactado nosotros. " if len(del_equipo) > 1
             else f"El apartado {eq} lo hemos redactado nosotros. ")
            + (f"Los apartados {ia_t} parten de un borrador generado con IA a partir de nuestros puntos; los hemos "
               "revisado y corregido, y hemos comprobado sus datos en las fuentes citadas." if len(hechas_ia) > 1
               else f"El apartado {ia_t} parte de un borrador generado con IA a partir de nuestros puntos; lo hemos "
               "revisado y corregido, y hemos comprobado sus datos en las fuentes citadas.")
        )
    elif hechas_ia:
        lineas.append(
            "Los apartados parten de borradores generados con IA a partir de nuestros puntos; los hemos revisado y "
            "corregido uno a uno, y hemos comprobado sus datos en las fuentes citadas."
        )
    else:
        lineas.append("Todo el texto lo hemos redactado nosotros; la IA no ha escrito ningún apartado.")
    lineas.append(
        "La investigación, los requisitos, las decisiones técnicas y las conclusiones son trabajo del equipo."
        + (f" {ia['nota']}" if ia.get("nota") else "")
    )
    return "\n\n".join(lineas)


def _con_declaracion(guion: dict, ficha: dict, secciones: list[dict]) -> tuple[list[dict], bool]:
    """Pone la declaración como último subapartado de Metodología (quita la que hubiera escrito el modelo)."""
    if not ficha.get("declaracion_ia") or guion.get("declaracion_ia") is False:
        return secciones, True
    literales = {s["id"] for s in secciones_del_guion(guion, ficha) if s.get("literal")}
    texto = declaracion_ia(guion, ficha)
    salida, puesta = [], False
    for s in secciones:
        s = dict(s)
        if not puesta and _es_metodologia(s["titulo"]):
            if s["id"] in literales and RE_DECLARACION_MD.search(s["cuerpo"]):
                puesta = True  # la escribió el equipo: se respeta
            else:
                cuerpo = RE_DECLARACION_MD.sub("", s["cuerpo"]).rstrip()
                s["cuerpo"] = f"{cuerpo}\n\n### {TITULO_DECLARACION}\n\n{texto}"
                puesta = True
        salida.append(s)
    return salida, puesta


def _tiene_tablas_o_figuras(secciones: list[dict]) -> tuple[bool, bool]:
    texto = "\n".join(s["cuerpo"] for s in secciones)
    return (
        bool(re.search(r"(?im)^\s*tabla(?:\s+\d+)?\s*:", texto)),
        bool(re.search(r"(?m)^\s*!\[[^\]]*\]\([^)]+\)", texto)),
    )


def a_word(guion: dict, ficha: dict, secciones: list[dict], destino: Path) -> None:
    """Orden (17/12): portada -> índice -> resumen/abstract -> apartados numerados (1., 1.1., 1.1.1.) ->
    referencias APA 7 -> anexos. Antes el resumen iba delante del índice y solo se numeraba el nivel 1."""
    estilo = guion.get("estilo") or ficha.get("estilo", "formal")
    plantilla = guion.get("plantilla")
    doc = estilos.abrir(estilo, plantilla=plantilla)
    tipo_portada = None
    if plantilla and Path(plantilla).exists():
        word.salto_pagina(doc)
    else:
        tipo_portada = ficha.get("portada") if guion.get("portada", True) else None
        if tipo_portada:
            word.portada(doc, guion, tipo_portada)
        elif guion.get("titulo"):
            doc.add_paragraph(guion["titulo"], style="Title")
            datos = " · ".join(
                str(guion[k]) for k in ("autor", "fecha") if guion.get(k)
            )
            if datos:
                doc.add_paragraph(datos, style="Nota")
    if estilo == "uem" and tipo_portada == "uem" and guion.get("cabecera_uem", True):
        word.cabecera_pie_uem(doc, guion)

    secciones, puesta = _con_declaracion(guion, ficha, secciones)
    numerar = ficha.get("numerar_secciones", False)
    con_indices = bool(guion.get("indices", ficha.get("indices", False)))
    tema = estilo if estilo in estilos.TEMAS else None

    if not con_indices:
        for n, s in enumerate(secciones, start=1):
            titulo = _encabezado(n, s["titulo"], numerar)
            doc.add_heading(titulo, level=1)
            lang = (
                "en-US" if s["titulo"].strip().lower().startswith("abstract") else None
            )
            m = re.match(r"^(\d+)[.)]\s", titulo) if numerar else None
            word.markdown_a_word(doc, s["cuerpo"], tema=tema, lang=lang, numero=int(m.group(1)) if m else None)
        _escribir_referencias(doc, guion.get("referencias", []), estilo)
        doc.save(str(destino))
        return

    preliminares = [s for s in secciones if _es_preliminar(s["titulo"])]
    cuerpo = [
        s
        for s in secciones
        if not _es_preliminar(s["titulo"]) and not _es_especial_final(s["titulo"])
    ]
    refs_sec = [
        s for s in secciones if _es_especial_final(s["titulo"]) == "referencias"
    ]
    anexos = [s for s in secciones if _es_especial_final(s["titulo"]) == "anexos"]

    # 1) índices (justo después de la portada)
    hay_tablas, hay_figuras = _tiene_tablas_o_figuras(secciones)
    word.indice_automatico(doc, "Índice", 'TOC \\o "1-3" \\h \\z \\u', tema=tema)
    if hay_tablas:
        word.indice_automatico(doc, "Índice de tablas", 'TOC \\h \\z \\c "Tabla"', tema=tema)
    if hay_figuras:
        word.indice_automatico(doc, "Índice de figuras", 'TOC \\h \\z \\c "Figura"', tema=tema)
    word.salto_pagina(doc)

    # 2) resumen y abstract (sin número, cada uno en su página)
    for s in preliminares:
        doc.add_heading(s["titulo"], level=1)
        lang = "en-US" if s["titulo"].strip().lower().startswith("abstract") else None
        word.markdown_a_word(doc, s["cuerpo"], tema=tema, lang=lang)
        word.salto_pagina(doc)

    # 3) apartados numerados con subapartados n.m.
    for n, s in enumerate(cuerpo, start=1):
        titulo = _encabezado(n, s["titulo"], numerar)
        doc.add_heading(titulo, level=1)
        m = re.match(r"^(\d+)[.)]\s", titulo)
        word.markdown_a_word(doc, s["cuerpo"], tema=tema, numero=int(m.group(1)) if m else None)
    if not puesta:
        doc.add_heading(TITULO_DECLARACION, level=1)
        word.markdown_a_word(doc, declaracion_ia(guion, ficha), tema=tema)

    # 4) referencias APA 7 y anexos
    refs_lista = list(guion.get("referencias", []))
    for rs in refs_sec:
        refs_lista.extend(
            re.sub(r"^\s*[-•]\s+", "", ln).strip() for ln in rs["cuerpo"].splitlines() if ln.strip()
        )
    if refs_lista:
        word.salto_pagina(doc)
    _escribir_referencias(doc, refs_lista, estilo)

    for ax in anexos:
        word.salto_pagina(doc)
        doc.add_heading(ax["titulo"], level=1)
        word.markdown_a_word(doc, ax["cuerpo"], tema=tema)
    doc.save(str(destino))


def a_markdown(guion: dict, secciones: list[dict], destino: Path) -> None:
    """Markdown limpio (sin marcas de Nova), para documentacion de software o para pegar en otro sitio."""
    lineas = [f"# {guion.get('titulo', 'Documento')}", ""]
    for s in secciones:
        lineas += [f"## {s['titulo']}", "", s["cuerpo"], ""]
    destino.write_text("\n".join(lineas).rstrip() + "\n", encoding="utf-8")
