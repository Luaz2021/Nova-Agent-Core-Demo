"""Tests del control de datos inventados (22/12/2026, Claude; Fase Redaccion). Sin IA ni red.
    python -m pytest nova_core\\test_redactar_inventados.py
"""

import copy
import datetime as dt
import json
import sys
from pathlib import Path

import pytest
from docx import Document

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import redactar  # noqa: E402
from redaccion import base, borrador, datos  # noqa: E402
from redaccion import inventados as inv  # noqa: E402

HOY = dt.date(2026, 12, 22)
DICHO = ("Soy Marta Gil, NIF 41728305B. Hazle a Panadería Trigal S.L. un presupuesto de dos mil cuatrocientos euros más "
         "IVA, 40 por ciento a la firma, entrega el 15 de enero")


@pytest.fixture
def dado():
    return inv.Dado(DICHO, HOY)


def texto(ruta: Path) -> str:
    d = Document(str(ruta))
    return "\n".join([p.text for p in d.paragraphs] + [c.text for t in d.tables for f in t.rows for c in f.cells])


def lanzar(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["redactar.py", *map(str, args)])
    redactar.main()


def test_lo_dado_pasa_aunque_se_escriba_de_otra_forma(dado):
    assert inv.buscar("Marta Gil cobra 2.400,00 € (40 %) a Panadería Trigal S.L. el 15/01/2027", dado) == []


@pytest.mark.parametrize("frase, tipo", [
    ("Cuesta 3.000 €", "importe"), ("Se paga el 15 %", "porcentaje"), ("Empieza el 20 de marzo de 2027", "fecha"),
    ("El 20/03/2027", "fecha"), ("Con NIF B87654321", "NIF"), ("Firma Pedro López", "nombre"),
    ("Para Construcciones Norte S.L.", "empresa"), ("Escribe a ana@otra.es", "correo"), ("Llama al 655 212 909", "teléfono"),
    ("Cuenta ES91 2100 0418 4502 0005 1332", "cuenta bancaria"), ("Desde 198.51.100.77.", "dirección IP"), ("En tres fases", "cifra"), ("Son 12 pantallas", "cifra"),
])
def test_dato_que_no_consta(dado, frase, tipo):
    assert tipo in [t for _, t in inv.buscar(frase, dado)]
    nuevo, malos = inv.marcar_texto(frase, dado)
    assert f"[PENDIENTE: confirmar {tipo}]" in nuevo
    assert all(v not in nuevo for v, _ in malos)


def test_un_numero_de_una_fecha_o_un_nif_no_respalda_otra_cifra(dado):
    assert inv.buscar("Garantía de 15 días", dado) == [("15", "cifra")]
    assert inv.buscar("Un 2400 %", dado) == [("2400 %", "porcentaje")]


@pytest.mark.parametrize("valor", ["12345678Z", "B12345678", "Juan Pérez", "info@ejemplo.com", "600 000 000", "Empresa S.L.",
                                   "Calle Falsa 123", "Lorem ipsum"])
def test_relleno_tipico(valor):
    assert inv.relleno(valor)


def test_nif_control():
    assert inv.nif_valido("41728305B") is (("TRWAGMYFPDXBNJZSQVHLCKE"[41728305 % 23]) == "B")
    assert inv.nif_valido("A58818501") is True and inv.nif_valido("A58818502") is False
    assert inv.nif_valido("20123456789") is None


def test_guion_sin_lo_inventado(dado):
    g = {"cliente": {"nombre": "Panadería Trigal S.L.", "documento": "B12345678"}, "impuesto": {"porcentaje": 21},
         "partidas": [{"descripcion": "Web de 5 páginas", "precio": 2400}, {"descripcion": "SEO", "precio": 300}]}
    original = copy.deepcopy(g)
    limpio, quitado = inv.limpiar_guion(g, dado)
    assert g == original
    assert limpio["cliente"] == {"nombre": "Panadería Trigal S.L.", "documento": None}
    assert limpio["partidas"][0] == {"descripcion": "Web de [PENDIENTE: confirmar cifra] páginas", "precio": 2400}
    assert limpio["partidas"][1]["precio"] is None and limpio["impuesto"]["porcentaje"] == 21
    assert {q["campo"] for q in quitado} == {"cliente.documento", "partidas[1].descripcion", "partidas[2].precio"}


def test_presupuesto_no_suma_lo_pendiente(tmp_path, dado):
    g, _ = inv.limpiar_guion({"moneda": "€", "partidas": [{"descripcion": "Web", "precio": 2400}, {"descripcion": "SEO", "precio": 300}]}, dado)
    assert datos.calcular(g)["total"] is None
    datos.presupuesto_docx(g, tmp_path / "p.docx")
    datos.presupuesto_xlsx(g, tmp_path / "p.xlsx")
    t = texto(tmp_path / "p.docx")
    assert "300" not in t and "[PENDIENTE: faltan datos]" in t and "2.400,00" in t


def test_sin_dado_no_se_exporta(tmp_path, monkeypatch, capsys):
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"partidas": [{"descripcion": "Web", "precio": 900}]}), encoding="utf-8")
    with pytest.raises(SystemExit):
        lanzar(monkeypatch, "nuevo", "--tipo", "presupuesto", "--guion", g, "--carpeta", tmp_path / "c")
    assert 'Falta "dado"' in capsys.readouterr().out
    assert not list((tmp_path / "c").glob("*.docx"))


def test_dado_del_ejemplo_no_vale():
    ficha = base.cargar_ficha("factura")
    assert "ejemplo" in inv.falta_dado(copy.deepcopy(ficha["ejemplo"]), ficha)


def test_guion_y_borrador_no_valen_como_dado(tmp_path):
    (tmp_path / "guion.json").write_text("cuesta 900 €", encoding="utf-8")
    (tmp_path / "correo.txt").write_text("cuesta 700 €", encoding="utf-8")
    t = inv.texto_dado({"dado": ["guion.json", "correo.txt"]}, tmp_path)
    assert "700" in t and "900" not in t


def test_cli_marca_y_lista_en_revision(tmp_path, monkeypatch, capsys):
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"moneda": "€", "emisor": {"nombre": "Marta Gil", "documento": "41728305B"},
                             "cliente": {"nombre": "Pedro López"}, "partidas": [{"descripcion": "Web", "precio": 2400}]}), encoding="utf-8")
    lanzar(monkeypatch, "nuevo", "--tipo", "presupuesto", "--guion", g, "--carpeta", tmp_path / "c", "--formatos", "docx",
           "--dado", DICHO)
    assert "«Pedro López»" in capsys.readouterr().out
    assert "cliente.nombre" in (tmp_path / "c" / "revision.md").read_text(encoding="utf-8")
    assert "Pedro" not in texto(next((tmp_path / "c").glob("*.docx")))


# El caso de Cerca (15/12): texto en "contenido", que se ignoraba, y secciones con solo el titulo
def test_contenido_cuenta_como_literal_y_no_se_llama_a_qwen(monkeypatch):
    monkeypatch.setattr(borrador, "qwen", lambda *a, **k: pytest.fail("no debe llamar a Qwen"))
    g = {"secciones": [{"titulo": "Objeto", "contenido": "Texto dado."}, {"titulo": "Firmas"}]}
    assert borrador.normalizar_secciones(g) == ["Objeto"]
    ficha = base.cargar_ficha("proyecto")
    secs = borrador.secciones_del_guion(g, ficha)
    assert borrador.redactar_seccion(g, ficha, secs[0]) == "Texto dado."
    assert borrador.redactar_seccion(g, ficha, secs[1]).startswith("[PENDIENTE")


def test_proyecto_lo_que_escribe_nova_no_cuenta_como_dado(tmp_path):
    ficha = base.cargar_ficha("proyecto")
    g = {"tipo": "proyecto", "titulo": "Web", "dado": DICHO, "contexto": "Cuesta 9.000 €",
         "secciones": [{"titulo": "Plazos", "literal": "Pedro López entrega el 3 de marzo de 2027 por 9.000 €."}]}
    borrador.generar(g, ficha, tmp_path / "borrador.md")
    assert "9.000" not in redactar._fuentes(tmp_path, g, ficha)
    hechos = borrador.marcar_inventados(g, tmp_path / "borrador.md", inv.Dado(redactar._fuentes(tmp_path, g, ficha), HOY))
    assert {t for _, _, t in hechos} == {"nombre", "fecha", "importe"}
    assert "Pedro" not in (tmp_path / "borrador.md").read_text(encoding="utf-8")


def test_control_bloquea_nombre_inventado(tmp_path, capsys):
    ficha = base.cargar_ficha("proyecto")
    g = {"tipo": "proyecto", "titulo": "Web", "dado": DICHO, "secciones": [{"titulo": "Equipo", "literal": "Lo dirige Pedro López."}]}
    borrador.generar(g, ficha, tmp_path / "borrador.md")
    assert redactar._control(tmp_path, g, ficha, forzar=False) is False
    assert "Pedro López (nombre)" in capsys.readouterr().out
