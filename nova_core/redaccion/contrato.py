"""CONTRATO de prestacion de servicios (30/11/2026, Claude, pedido por el usuario: D6). Documento de DATOS, sin IA.

Clausulas fijas y probadas para trabajos de software/web/diseno; los datos salen del guion. Lo que falte sale como
[PENDIENTE: ...] para que Nova se lo pida al usuario en vez de inventarlo. Es un MODELO ORIENTATIVO: si el importe o el
riesgo lo merecen, que lo revise un abogado (Nova lo avisa al exportar).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from . import estilos, word
from .datos import _persona

# Ley 3/2004 (BOE-A-2004-21830), art. 4, leida el 22/12/2026: pago a 30 dias si no se pacta nada y nunca mas de 60 (4.3);
# la comprobacion o aceptacion no puede pasar de 30 dias (4.2). No se aplica si el cliente es consumidor (art. 3).
MAX_PAGO, MAX_ACEPTACION = 60, 30


def _limite(valor, maximo: int, consumidor: bool) -> str | None:
    """Aviso si un plazo pactado pasa del maximo legal entre empresas."""
    try:
        pasa = not consumidor and int(str(valor)) > maximo
    except ValueError:
        return None
    return f"[PENDIENTE: el plazo pedido ({valor} días) supera el máximo legal de {maximo} días naturales]" if pasa else None


def _p(doc, texto: str, estilo: str = "Cuerpo"):
    return word.texto_rico(doc.add_paragraph(style=estilo), texto)


def _clausula(doc, n: int, titulo: str, parrafos: list[str]) -> None:
    p = doc.add_paragraph(style="Cuerpo")
    p.add_run(f"{n}. {titulo.upper()}.").bold = True
    p.paragraph_format.keep_with_next = True
    for t in parrafos:
        _p(doc, t)


def _o(guion: dict, clave: str, etiqueta: str, faltan: list[str]) -> str:
    """Valor del guion o [PENDIENTE] (y se apunta lo que falta)."""
    valor = guion
    for parte in clave.split("."):
        valor = (valor or {}).get(parte) if isinstance(valor, dict) else None
    if valor in (None, "", []):
        faltan.append(clave)
        return f"[PENDIENTE: {etiqueta}]"
    return str(valor)


def contrato_docx(guion: dict, ruta: Path) -> list[str]:
    faltan: list[str] = []
    consumidor = bool((guion.get("cliente") or {}).get("consumidor"))
    pr, cl = guion.get("prestador") or {}, guion.get("cliente") or {}
    nombre_pr = pr.get("nombre") or "[PENDIENTE: nombre del prestador]"
    nombre_cl = cl.get("nombre") or "[PENDIENTE: nombre del cliente]"
    doc = estilos.abrir("formal")

    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run((guion.get("titulo") or "Contrato de prestación de servicios").upper())
    r.bold = True
    r.font.size = Pt(14)
    lugar_fecha = f"En {_o(guion, 'lugar', 'lugar', faltan)}, a {_o(guion, 'fecha', 'fecha', faltan)}."
    from .campos import AVISO_PROFESIONAL
    word.markdown_a_word(doc, AVISO_PROFESIONAL)
    p = doc.add_paragraph(lugar_fecha)
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    doc.add_paragraph().add_run("REUNIDOS").bold = True
    _persona(guion, "prestador", faltan)  # solo apunta lo que falta (nombre y documento)
    _persona(guion, "cliente", faltan)

    def identidad(x: dict, quien: str) -> str:
        doc_id = x.get("documento") or f"[PENDIENTE: NIF/CIF del {quien}]"
        partes = [f"con NIF/CIF {doc_id}"]
        if x.get("direccion"):
            partes.append(f"con domicilio en {x['direccion']}")
        if x.get("contacto"):
            partes.append(f"y contacto {x['contacto']}")
        return ", ".join(partes[:-1]) + (" " if len(partes) > 1 and partes[-1].startswith("y ") else ", ") + partes[-1] \
            if len(partes) > 1 else partes[0]

    datos_pr, datos_cl = identidad(pr, "prestador"), identidad(cl, "cliente")
    _p(doc, f"De una parte, **{nombre_pr}**, {datos_pr}, en adelante **el PRESTADOR**"
            + (f", representado por {pr['firmante']}" if pr.get("firmante") and pr.get("firmante") != pr.get("nombre") else "")
            + ".")
    _p(doc, f"Y de otra, **{nombre_cl}**, {datos_cl}, en adelante **el CLIENTE**"
            + (f", representado por {cl['firmante']}" if cl.get("firmante") and cl.get("firmante") != cl.get("nombre") else "")
            + ".")
    _p(doc, "Ambas partes se reconocen capacidad legal suficiente para obligarse y, de mutuo acuerdo, celebran el presente "
            "contrato con arreglo a las siguientes cláusulas.")

    doc.add_paragraph().add_run("CLÁUSULAS").bold = True
    n = 0

    def clausula(titulo, parrafos):
        nonlocal n
        n += 1
        _clausula(doc, n, titulo, parrafos)

    # 1. Objeto y entregables
    clausula("Objeto", [(f"El PRESTADOR se compromete a realizar para el CLIENTE el siguiente servicio: "
                        f"{_o(guion, 'objeto', 'descripción del servicio', faltan)}.")])
    entregables = guion.get("entregables") or []
    if entregables:
        _p(doc, "Incluye los siguientes entregables:")
        for e in entregables:
            doc.add_paragraph(str(e), style="List Bullet")
    else:
        faltan.append("entregables")
        _p(doc, "Incluye los siguientes entregables: [PENDIENTE: lista de entregables].")
    if guion.get("no_incluye"):
        _p(doc, "No están incluidos en este contrato: " + "; ".join(map(str, guion["no_incluye"])) + ".")
    if guion.get("presupuesto_ref"):
        _p(doc, f"El detalle del trabajo es el del presupuesto **{guion['presupuesto_ref']}**, que forma parte de este contrato.")

    # 2. Plazo
    plazo = [(f"El trabajo comenzará el {_o(guion, 'plazo.inicio', 'fecha de inicio', faltan)} y se entregará como máximo "
             f"el {_o(guion, 'plazo.entrega', 'fecha de entrega', faltan)}.")]
    for h in (guion.get("plazo") or {}).get("hitos") or []:
        plazo.append(f"Hito: {h.get('descripcion', '')} — {h.get('fecha', '[PENDIENTE: fecha]')}.")
    plazo.append("Los retrasos causados por el CLIENTE (contenidos, accesos o aprobaciones que no llegan a tiempo) amplían "
                 "el plazo de entrega en el mismo tiempo.")
    clausula("Plazo", plazo)

    # 3. Precio y pago
    precio = guion.get("precio") or {}
    importe = _o(guion, "precio.importe", "importe", faltan)
    moneda = precio.get("moneda", "EUR")
    impuestos = _o(guion, "precio.impuestos", "si el IVA está incluido", faltan)
    pagos = [f"El precio total del servicio es de **{importe} {moneda}** ({impuestos})."]
    plan = precio.get("pagos") or []
    if plan:
        pagos.append("Se pagará de la siguiente forma:")
    clausula("Precio y forma de pago", pagos)
    for i, pg in enumerate(plan, 1):
        pct, cuando = pg.get("porcentaje"), pg.get("cuando")
        if pct is None or not cuando:
            faltan.append(f"precio.pagos[{i}]")
        doc.add_paragraph(f"{pct if pct is not None else '[PENDIENTE: porcentaje]'} % {cuando or '[PENDIENTE: cuándo]'}",
                          style="List Bullet")
    try:
        suma = sum(Decimal(str(pg["porcentaje"])) for pg in plan) if plan else Decimal(100)
    except (KeyError, InvalidOperation):
        suma = None  # ya esta apuntado como pendiente
    if suma is not None and suma != 100:
        faltan.append("precio.pagos (no suman 100 %)")
        _p(doc, f"[PENDIENTE: los pagos suman {suma} %, no 100 %]")
    dias_pago = _o(guion, "precio.dias_pago", "días de plazo de pago", faltan)
    if exceso := _limite(dias_pago, MAX_PAGO, consumidor):
        faltan.append("precio.dias_pago (supera el máximo legal)")
        dias_pago = exceso
    _p(doc, f"Los pagos se harán por {_o(guion, 'precio.metodo', 'forma de pago', faltan)} en un plazo de "
            f"{dias_pago} días naturales desde la recepción de cada factura. Un retraso en el pago permite al "
            "PRESTADOR suspender el trabajo hasta que se regularice."
            + ("" if consumidor else " Se aplicarán el interés de demora y los 40 euros por costes de cobro de los "
               "artículos 7 y 8 de la Ley 3/2004."))

    # Aceptacion de entregables (22/12/2026)
    ac = guion.get("aceptacion") or {}
    dias_ac = _o(guion, "aceptacion.dias", "días para revisar cada entrega", faltan)
    if exceso := _limite(dias_ac, MAX_ACEPTACION, consumidor):
        faltan.append("aceptacion.dias (supera el máximo legal)")
        dias_ac = exceso
    clausula("Entrega y aceptación", [
        f"El CLIENTE revisará cada entregable en {dias_ac} días naturales desde que lo reciba y comunicará por escrito si lo "
        "acepta o qué defectos ve respecto a lo acordado.",
        "Criterios de aceptación: " + _o(guion, "aceptacion.criterios", "cómo se comprueba cada entregable", faltan) + ".",
        "El PRESTADOR corregirá sin coste los defectos comunicados y volverá a entregar. La aceptación se recoge en un acta "
        "firmada por las dos partes, y desde ella cuenta la garantía.",
        "Si el CLIENTE no contesta en ese plazo tras un recordatorio por escrito, la entrega se considera aceptada."
        if ac.get("tacita") is True else
        "El silencio del CLIENTE no equivale a la aceptación: el PRESTADOR se la pedirá por escrito.",
    ])

    # 4. Obligaciones del cliente y cambios
    clausula("Colaboración del cliente y cambios", [
        ("El CLIENTE facilitará a tiempo los contenidos, accesos y aprobaciones necesarios, y nombrará a una persona de "
        "contacto para resolver dudas."),
        (f"Se incluyen hasta **{_o(guion, 'rondas_cambios', 'número', faltan)} rondas de cambios** sobre cada entregable. Lo que quede "
        "fuera del objeto o de esas rondas se presupuestará aparte antes de hacerlo."),
    ])

    # 5. Propiedad intelectual
    # TRLPI (BOE-A-1996-8930), leida el 22/12/2026: arts. 17 y 99 (derechos), 43 (la cesion se limita a las modalidades,
    # el tiempo y el territorio que se digan; si no se dicen, 5 anos y el pais), 45 (por escrito) y 48 (exclusiva expresa).
    pi = guion.get("propiedad_intelectual") or {}
    exclusiva = {True: "en exclusiva", False: "sin exclusiva"}.get(pi.get("exclusiva"))
    if exclusiva is None:
        faltan.append("propiedad_intelectual.exclusiva")
        exclusiva = "[PENDIENTE: con o sin exclusiva]"
    fuente = pi.get("codigo_fuente")
    if fuente is None:
        faltan.append("propiedad_intelectual.codigo_fuente")
    clausula("Propiedad intelectual", [
        f"Una vez pagado el precio completo, el PRESTADOR cede al CLIENTE, {exclusiva}, los derechos de explotación sobre los "
        "entregables creados para este encargo: "
        + (", ".join(pi["modalidades"]) if pi.get("modalidades") else
           "reproducción, distribución, comunicación pública y transformación")
        + f". Ámbito territorial: {_o(guion, 'propiedad_intelectual.ambito', 'territorio', faltan)}. "
        f"Duración: {_o(guion, 'propiedad_intelectual.duracion', 'duración de la cesión', faltan)}. "
        "La cesión va incluida en el precio.",
        {True: "El PRESTADOR entregará el código fuente de lo creado para este encargo.",
         False: "El código fuente no se entrega; el CLIENTE recibe el programa listo para usar.",
         None: "[PENDIENTE: si se entrega el código fuente]"}[fuente if isinstance(fuente, bool) else None],
        "Las herramientas, librerías, plantillas y conocimientos previos del PRESTADOR, y los componentes de terceros y de "
        "código abierto (con sus propias licencias), siguen siendo de sus titulares. El CLIENTE recibe el derecho a usarlos "
        "dentro del entregable. Los derechos morales del autor no se ceden.",
        ("El PRESTADOR podrá mostrar el trabajo en su portafolio, sin datos confidenciales del CLIENTE." if guion.get("portfolio") is True
         else "El PRESTADOR no mostrará el trabajo en su portafolio sin permiso escrito del CLIENTE."),
    ])

    # 6. Confidencialidad y datos personales
    conf = [("Ambas partes guardarán secreto sobre la información confidencial que conozcan por este contrato, durante su "
            "vigencia y después de terminarlo.")]
    if guion.get("datos_personales"):
        conf.append("Si para el servicio el PRESTADOR trata datos personales responsabilidad del CLIENTE, lo hará como "
                    "encargado del tratamiento, solo siguiendo sus instrucciones y aplicando las medidas de seguridad "
                    "adecuadas, conforme al artículo 28 del Reglamento (UE) 2016/679 (RGPD). Las condiciones del encargo están en "
                    "el Anexo I, que forma parte de este contrato.")
    elif guion.get("datos_personales") is None:
        faltan.append("datos_personales")
        conf.append("[PENDIENTE: si el PRESTADOR accederá a datos personales del CLIENTE]")
    clausula("Confidencialidad" + (" y protección de datos" if guion.get("datos_personales") else ""), conf)

    # 7. Garantia, responsabilidad y fin del contrato
    clausula("Garantía y responsabilidad", [
        (f"Durante **{_o(guion, 'garantia_dias', 'días de garantía', faltan)} días** desde la aceptación, el PRESTADOR corregirá sin coste los errores "
        "atribuibles a su trabajo. No cubre cambios nuevos, fallos de servicios de terceros ni modificaciones hechas por otros."),
        "La responsabilidad del PRESTADOR por este contrato se limita, salvo dolo o culpa grave, al importe total cobrado.",
    ])
    clausula("Duración y resolución", [
        ("El contrato termina con la entrega y el pago completos. Cualquiera de las partes puede resolverlo si la otra "
        f"incumple sus obligaciones y no lo corrige en {_o(guion, 'preaviso_dias', 'días para corregir', faltan)} días tras recibir aviso por escrito."),
        "En caso de resolución, el CLIENTE pagará el trabajo realizado hasta esa fecha y el PRESTADOR entregará lo hecho.",
    ])
    ley = guion.get("ley") or "española"
    clausula("Ley aplicable y jurisdicción", [
        (f"Este contrato se rige por la legislación {ley}. Para cualquier controversia, las partes se someten a los juzgados "
        f"y tribunales de {_o(guion, 'jurisdiccion', 'ciudad de los juzgados', faltan)}.")
    ])
    for i, extra in enumerate(guion.get("clausulas_extra") or []):
        clausula(extra.get("titulo", f"Cláusula adicional {i + 1}"), [extra.get("texto", "")])

    _p(doc, "Y en prueba de conformidad, ambas partes firman el presente contrato por duplicado en el lugar y la fecha "
            "indicados.")
    for _ in range(3):
        doc.add_paragraph()
    tabla = doc.add_table(rows=2, cols=2)
    tabla.cell(0, 0).text = "EL PRESTADOR"
    tabla.cell(0, 1).text = "EL CLIENTE"
    tabla.cell(1, 0).text = "\n\n\n" + (pr.get("firmante") or nombre_pr)
    tabla.cell(1, 1).text = "\n\n\n" + (cl.get("firmante") or nombre_cl)
    if guion.get("datos_personales"):
        from . import campos, legales

        # las partes del contrato son las del encargo: el cliente es el responsable y el prestador, el encargado
        enc = {"servicio": guion.get("objeto"), **(guion.get("encargo") or {}), "responsable": cl, "encargado": pr}
        secs, faltan_enc = legales.encargo(enc, anexo=True)
        faltan += [f"encargo.{f}" for f in faltan_enc if not f.startswith(("responsable", "encargado"))]
        word.salto_pagina(doc)
        doc.add_heading("Anexo I. Encargo de tratamiento de datos personales", level=1)
        for k, s in enumerate(secs, 1):
            doc.add_heading(f"{k}. {s['titulo']}", level=2)
            word.markdown_a_word(doc, s["cuerpo"])
        campos.cuidar_tablas(doc)
    doc.save(str(ruta))
    return list(dict.fromkeys(faltan))
