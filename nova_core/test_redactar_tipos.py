"""Tests de los tipos nuevos y de contrato (22/12/2026, Claude; Fase Redaccion). Sin IA ni red.
    python -m pytest nova_core\\test_redactar_tipos.py
"""

import copy
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from docx import Document

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import redactar  # noqa: E402
from redaccion import base, contrato, factura, inventados, legales, proyectos  # noqa: E402

TODOS = [*redactar.POR_SECCIONES, "factura", "contrato"]
LEGALES = [t for t in TODOS if base.cargar_ficha(t).get("legal")]


def ejemplo(tipo: str) -> dict:
    return copy.deepcopy(base.cargar_ficha(tipo)["ejemplo"])


def hacer(guion: dict, tmp_path: Path) -> tuple[str, list[str]]:
    ruta = tmp_path / "d.docx"
    if guion["tipo"] in redactar.POR_SECCIONES:
        secs, faltan = redactar._secciones_datos(guion)
        redactar_campos = __import__("redaccion.campos", fromlist=["x"])
        redactar_campos.a_docx(guion, guion["tipo"], secs, ruta)
    else:
        faltan = (factura.factura_docx if guion["tipo"] == "factura" else contrato.contrato_docx)(guion, ruta)
    d = Document(str(ruta))
    return "\n".join([p.text for p in d.paragraphs] + [c.text for t in d.tables for f in t.rows for c in f.cells]), faltan


@pytest.mark.parametrize("tipo", TODOS)
def test_ejemplo_completo_sin_pendientes(tipo, tmp_path):
    if tipo == "informe_pentest" and not proyectos.MATRIZ.exists():
        pytest.skip("sin MATRIZ_OWASP.md en el almacen los codigos salen como pendientes")
    g = ejemplo(tipo)
    limpio, quitado = inventados.limpiar_guion(g, inventados.Dado(inventados.texto_dado(g)))
    assert quitado == []
    t, faltan = hacer(limpio, tmp_path)
    assert faltan == [] and "[PENDIENTE" not in t and "None" not in t
    assert redactar._faltan_obligatorios(g, base.cargar_ficha(tipo)) == [] or tipo == "nda"


@pytest.mark.parametrize("tipo", TODOS)
def test_vacio_todo_pendiente_y_nada_inventado(tipo, tmp_path):
    t, faltan = hacer({"tipo": tipo}, tmp_path)
    assert faltan and "[PENDIENTE" in t and "None" not in t
    for x in ("Marta", "Trigal", "Madrid", "@"):
        assert x not in t


@pytest.mark.parametrize("tipo", TODOS)
def test_quitar_un_obligatorio_sale_pendiente(tipo, tmp_path):
    for campo in base.cargar_ficha(tipo)["obligatorio"]:
        g = ejemplo(tipo)
        *padres, ultimo = campo.split(".")
        nodo = g
        for p in padres:
            nodo = nodo[p]
        nodo.pop(ultimo)
        if tipo in redactar.POR_SECCIONES:  # el texto es el mismo que va al Word; sin crear 90 archivos
            secs, faltan = redactar._secciones_datos(g)
            t = "\n".join(x["cuerpo"] for x in secs)
        else:
            t, faltan = hacer(g, tmp_path)
        assert faltan and "[PENDIENTE" in t, campo


@pytest.mark.parametrize("tipo", [t for t in LEGALES if t != "factura"])
def test_los_legales_avisan_de_revision_profesional(tipo, tmp_path):
    assert "debe revisarlo un profesional" in hacer(ejemplo(tipo), tmp_path)[0]


# ---------------------------------------------------------------- factura


def test_factura_cuentas():
    k = factura.calcular(ejemplo("factura"))
    assert (k["base"], k["cuotas"][Decimal(21)], k["retencion"], k["total"]) == (
        Decimal("2012.00"), Decimal("422.52"), Decimal("301.80"), Decimal("2132.72"))


def test_factura_varios_tipos_exenta_e_inversion(tmp_path):
    g = ejemplo("factura")
    g.pop("retencion")
    g["partidas"] = [{"descripcion": "a", "precio": 100}, {"descripcion": "b", "precio": 50, "iva": 10},
                     {"descripcion": "c", "precio": 30, "exencion": "artículo 20 de la Ley 37/1992"}]
    assert factura.calcular(g)["total"] == Decimal("206.00")
    assert "exenta de IVA: artículo 20" in hacer(g, tmp_path)[0]
    g = ejemplo("factura")
    g["inversion_sujeto_pasivo"] = True
    t, _ = hacer(g, tmp_path)
    assert "Inversión del sujeto pasivo" in t and "Cuota de IVA" not in t


@pytest.mark.parametrize("cambio", [{"impuesto": {}}, {"retencion": {"porcentaje": None}}, {"partidas": [{"descripcion": "x"}]},
                                    {"partidas": [{"descripcion": "x", "precio": 10, "descuento": None}]}])
def test_factura_sin_un_dato_no_da_total(cambio, tmp_path):
    g = {**ejemplo("factura"), **cambio}
    assert factura.calcular(g)["total"] is None
    t, _ = hacer(g, tmp_path)
    assert "No emitir" in t and "TOTAL A PAGAR" not in t


# ---------------------------------------------------------------- contrato


def test_contrato_plazos_legales(tmp_path):
    g = ejemplo("contrato")
    g["precio"]["dias_pago"], g["aceptacion"]["dias"] = 90, 45
    t, faltan = hacer(g, tmp_path)
    assert "máximo legal de 60 días" in t and "máximo legal de 30 días" in t and len(faltan) == 2
    g["cliente"]["consumidor"] = True  # la Ley 3/2004 no se aplica a consumidores
    t, faltan = hacer(g, tmp_path)
    assert "máximo legal" not in t and "Ley 3/2004" not in t and faltan == []


def test_contrato_no_pone_numeros_por_defecto(tmp_path):
    g = ejemplo("contrato")
    for k in ("rondas_cambios", "garantia_dias", "preaviso_dias", "propiedad_intelectual", "aceptacion", "datos_personales"):
        g.pop(k)
    _, faltan = hacer(g, tmp_path)
    assert {"rondas_cambios", "garantia_dias", "preaviso_dias", "propiedad_intelectual.ambito", "aceptacion.dias",
            "datos_personales"} <= set(faltan)


def test_contrato_pagos_que_no_suman_100(tmp_path):
    g = ejemplo("contrato")
    g["precio"]["pagos"][1]["porcentaje"] = 50
    assert "los pagos suman 90 %" in hacer(g, tmp_path)[0]


def test_contrato_con_datos_lleva_el_encargo(tmp_path):
    t, _ = hacer(ejemplo("contrato"), tmp_path)
    assert "Anexo I. Encargo de tratamiento" in t and "h) Poner a su disposición" in t
    g = ejemplo("contrato")
    g["datos_personales"] = False
    assert "Anexo I" not in hacer(g, tmp_path)[0]


# ---------------------------------------------------------------- legales y tecnicos


def test_encargo_letras_y_brecha():
    secs, _ = legales.encargo(ejemplo("encargo_tratamiento"))
    t = "\n".join(s["cuerpo"] for s in secs)
    assert all(f"- {x}) " in t for x in "abcdefgh") and "sin dilación indebida y, como máximo, en 24 horas" in t


def test_aviso_legal_interes_legitimo_y_sin_cookies():
    g = ejemplo("aviso_legal")
    g["tratamientos"][1].pop("interes")
    g["cookies"] = False
    secs, faltan = legales.aviso_legal(g)
    assert faltan == ["tratamientos.interes[1]"] and "no usa cookies" in secs[4]["cuerpo"]


def test_requisito_ambiguo_pide_medida():
    g = ejemplo("requisitos")
    g["no_funcionales"][0].pop("criterio")
    assert "cómo se mide «rápido»" in str(proyectos.requisitos(g)[0])


@pytest.mark.skipif(not proyectos.MATRIZ.exists(), reason="falta MATRIZ_OWASP.md en el almacen")
def test_pentest_codigo_que_no_esta_en_la_matriz():
    g = ejemplo("informe_pentest")
    g["hallazgos"][0]["cwe"] = "CWE-99999"
    secs, faltan = proyectos.informe_pentest(g)
    assert "[PENDIENTE: verificar el código CWE-99999" in str(secs) and len(faltan) == 1
    assert str(secs).index("Se ven pedidos") < str(secs).index("Falta HSTS")


def test_runbook_tapa_secretos():
    g = ejemplo("runbook")
    g["despliegue"][0]["comando"] = "PASSWORD=hunter2 docker compose up"
    t = str(proyectos.runbook(g)[0])
    assert "hunter2" not in t and "[SECRETO QUITADO]" in t


def test_api_sin_errores_queda_pendiente():
    g = ejemplo("api")
    g["endpoints"][0]["respuestas"].pop()
    assert "respuestas de error" in str(proyectos.api(g)[0])


def test_doc_software_deriva_al_tipo(tmp_path, monkeypatch):
    import json

    g = {**ejemplo("changelog"), "tipo": "doc_software", "documento_software": "changelog"}
    g["dado"] += " Dato de prueba."
    (tmp_path / "g.json").write_text(json.dumps(g), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["redactar.py", "nuevo", "--guion", str(tmp_path / "g.json"), "--carpeta", str(tmp_path / "c")])
    redactar.main()
    md = next(p for p in (tmp_path / "c").glob("*.md") if p.name != "revision.md").read_text(encoding="utf-8")
    assert "## 1.0.0 - 2026-12-18" in md and "### Seguridad" in md
