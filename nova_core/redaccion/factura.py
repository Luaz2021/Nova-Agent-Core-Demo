"""FACTURA completa (22/12/2026, Claude). Menciones del art. 6 del RD 1619/2012, leido en el BOE el 22/12/2026:
https://www.boe.es/buscar/act.php?id=BOE-A-2012-14696  Sin IA: las cuentas las hace el codigo; lo que falta, [PENDIENTE].

Fuera a proposito: facturas simplificadas (art. 7), rectificativas (serie propia), agencias de viajes, bienes usados y
transportes nuevos. Eso, con el asesor.

Verifactu y factura electronica (BOE, 22/12/2026): ver ESTADO_FISCAL. Este redactor NO es un programa de facturacion
adaptado: no genera registros, huella ni codigo QR.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.shared import Pt

from . import estilos, word
from .base import dinero, formato_numero
from .campos import Campos

ESTADO_FISCAL = (
    "Verifactu: por el RDL 43/2026 (BOE-A-2026-24701, en vigor desde el 26/11/2026) la obligación llega cuando venza el "
    "plazo de 24 meses de la factura electrónica (RD 238/2026 y Orden HAC/1028/2026): octubre de 2028. A 22/12/2026 no "
    "consta en el BOE su convalidación; si decae, volverían las fechas de 2027. Compruébalo con tu asesor: este "
    "documento no sale de un programa de facturación adaptado."
)
MENCIONES = {
    "inversion_sujeto_pasivo": "Inversión del sujeto pasivo.",
    "criterio_caja": "Régimen especial del criterio de caja.",
    "por_destinatario": "Facturación por el destinatario.",
}


def _dec(v) -> Decimal | None:
    try:
        return None if v is None or isinstance(v, bool) or str(v).strip() == "" else Decimal(str(v))
    except InvalidOperation:
        return None


def calcular(guion: dict) -> dict:
    """Bases y cuotas por tipo de IVA. Si falta un precio, una cantidad o un tipo, el total no se calcula (None)."""
    sin_cuota = bool(guion.get("inversion_sujeto_pasivo"))
    general = _dec((guion.get("impuesto") or {}).get("porcentaje"))
    lineas, bases, completo = [], {}, True
    for p in guion.get("partidas") or []:
        cant, precio = _dec(p.get("cantidad", 1)), _dec(p.get("precio"))
        # un descuento quitado por no constar (None) no es lo mismo que no tener descuento
        desc = _dec(p["descuento"]) if "descuento" in p else Decimal(0)
        exenta = bool(p.get("exencion"))
        tipo = Decimal(0) if exenta or sin_cuota else (_dec(p["iva"]) if "iva" in p else general)
        importe = None if None in (cant, precio, desc) else dinero(cant * precio * (100 - desc) / 100)
        if importe is None or tipo is None:
            completo = False
        else:
            clave = ("exenta" if exenta else tipo)
            bases[clave] = bases.get(clave, Decimal(0)) + importe
        lineas.append({"descripcion": p.get("descripcion"), "cantidad": cant, "precio": precio, "descuento": desc,
                       "tipo": tipo, "importe": importe, "exencion": p.get("exencion")})
    completo = completo and bool(lineas)
    cuotas = {t: Decimal(0) if t == "exenta" else dinero(b * t / 100) for t, b in bases.items()}
    base = sum(bases.values(), Decimal(0))
    ret = _dec((guion.get("retencion") or {}).get("porcentaje"))
    if guion.get("retencion") and ret is None:
        completo = False
    retencion = dinero(base * (ret or 0) / 100)
    return {"lineas": lineas, "bases": bases, "cuotas": cuotas, "base": base, "retencion_pct": ret, "retencion": retencion,
            "total": dinero(base + sum(cuotas.values(), Decimal(0)) - retencion) if completo else None}


def _n(v: Decimal | None) -> str:
    if v is None:
        return "[PENDIENTE]"
    t = f"{v.normalize():f}"
    return t.replace(".", ",")


def factura_docx(guion: dict, ruta: Path) -> list[str]:
    c = Campos(guion)
    k = calcular(guion)
    moneda = guion.get("moneda") or "€"

    def eur(v):
        return "[PENDIENTE]" if v is None else f"{formato_numero(v, 'es')} {moneda}"

    doc = estilos.abrir("formal")
    serie = guion.get("serie")
    numero = c.txt("numero", "número correlativo de factura")
    emisor = [f"**{c.txt('emisor.nombre', 'nombre o razón social del emisor')}**",
              f"NIF: {c.txt('emisor.documento', 'NIF del emisor')}", c.txt("emisor.direccion", "domicilio del emisor")]
    if (guion.get("emisor") or {}).get("contacto"):
        emisor.append(guion["emisor"]["contacto"])
    der = ["**FACTURA**", f"Nº {serie + '-' if serie else ''}{numero}", f"Fecha: {c.txt('fecha', 'fecha de expedición')}"]
    if guion.get("fecha_operacion"):
        der.append(f"Fecha de la operación: {guion['fecha_operacion']}")
    n = max(len(emisor), len(der))
    word.tabla(doc, [[(emisor + [""] * n)[i], (der + [""] * n)[i]] for i in range(n)], anchos_cm=[7.5, 8.5], derecha={1},
               cabecera=False, bordes=False, tamano=10)
    word.hueco(doc)
    doc.add_paragraph().add_run("Facturar a").bold = True
    for linea in (c.txt("cliente.nombre", "nombre o razón social del cliente"),
                  f"NIF: {c.txt('cliente.documento', 'NIF del cliente')}", c.txt("cliente.direccion", "domicilio del cliente")):
        doc.add_paragraph(linea).paragraph_format.space_after = Pt(0)
    word.hueco(doc)

    con_desc = any(x["descuento"] != 0 for x in k["lineas"])
    cab = ["Descripción", "Cant.", "Precio sin IVA"] + (["Dto."] if con_desc else []) + ["IVA", "Base"]
    filas = [cab]
    if not k["lineas"]:
        c.falta("partidas", "partidas")
        filas.append(["[PENDIENTE: descripción de la operación]"] + ["[PENDIENTE]"] * (len(cab) - 1))
    for i, x in enumerate(k["lineas"], 1):
        for campo, clave in (("cantidad", "cantidad"), ("precio", "precio"), ("tipo", "iva"), ("descuento", "descuento")):
            if x[campo] is None:
                c.falta(f"partidas[{i}].{clave}", clave)
        iva = "Exenta" if x["exencion"] else ("ISP" if guion.get("inversion_sujeto_pasivo") else
                                             (f"{_n(x['tipo'])} %" if x["tipo"] is not None else "[PENDIENTE]"))
        filas.append([c.valor(x["descripcion"], f"partidas[{i}].descripcion", "descripción"), _n(x["cantidad"]), eur(x["precio"])]
                     + ([f"{_n(x['descuento'])} %"] if con_desc else []) + [iva, eur(x["importe"])])
    anchos = [6.4, 1.6, 2.8, 1.4, 1.8, 2.6] if con_desc else [7.4, 1.8, 2.8, 1.8, 2.8]
    word.tabla(doc, filas, anchos_cm=anchos, derecha=set(range(1, len(cab))))
    word.hueco(doc)

    if k["total"] is None:
        c.falta("total", "total")
        tot = [["**TOTAL**", "[PENDIENTE: faltan datos para calcularlo]"]]
    else:
        tot = []
        for t, b in k["bases"].items():
            if t == "exenta":
                tot.append(["Base exenta de IVA", eur(b)])
            elif guion.get("inversion_sujeto_pasivo"):
                tot.append(["Base imponible", eur(b)])
            else:
                tot += [[f"Base imponible al {_n(t)} %", eur(b)], [f"Cuota de IVA ({_n(t)} %)", eur(k["cuotas"][t])]]
        if guion.get("retencion"):
            tot.append([f"Retención IRPF ({_n(k['retencion_pct'])} %)", f"- {eur(k['retencion'])}"])
        tot.append(["**TOTAL A PAGAR**", f"**{eur(k['total'])}**"])
    word.tabla(doc, tot, anchos_cm=[5, 4], derecha={0, 1}, cabecera=False).alignment = WD_TABLE_ALIGNMENT.RIGHT
    word.hueco(doc)

    for x in dict.fromkeys(x["exencion"] for x in k["lineas"] if x["exencion"]):
        doc.add_paragraph(f"Operación exenta de IVA: {x}." if x is not True else
                          f"Operación exenta de IVA. {c.falta('partidas.exencion', 'artículo de la exención')}")
    for clave, frase in MENCIONES.items():
        if guion.get(clave):
            doc.add_paragraph(frase)
    pago = guion.get("pago") or {}
    metodo = c.txt("pago.metodo", "forma de pago")
    doc.add_paragraph().add_run("Forma de pago").bold = True
    doc.add_paragraph(f"{metodo[:1].upper() + metodo[1:]}. Vencimiento: {c.txt('pago.vencimiento', 'fecha o plazo de pago')}."
                      + (f" Cuenta: {pago['iban']}." if pago.get("iban") else ""))
    if guion.get("notas"):
        for x in guion["notas"]:
            doc.add_paragraph(str(x), style="Nota")
    if c.faltan:
        p = doc.add_paragraph()
        p.add_run("BORRADOR: faltan datos obligatorios. No emitir.").bold = True
        doc.element.body.insert(0, p._p)  # arriba del todo, antes de la cabecera
    doc.save(str(ruta))
    return c.faltan
