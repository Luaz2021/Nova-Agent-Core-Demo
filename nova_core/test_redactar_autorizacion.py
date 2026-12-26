"""Tests del tipo `autorizacion` de redactar.py (15/12/2026, Claude). Ejecutar:
    python -m pytest nova_core\\test_redactar_autorizacion.py
Sin IA: ninguna prueba debe llamar a Qwen.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from docx import Document

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import redactar  # noqa: E402
from redaccion import autorizacion, base  # noqa: E402

DATOS = AQUI / "datos_test" / "autorizacion"
NS = autorizacion._niveles()
NIVELES = NS.NIVELES


def guion(nombre: str) -> dict:
    return json.loads((DATOS / f"guion_{nombre}.json").read_text(encoding="utf-8"))


def texto_docx(ruta: Path) -> str:
    d = Document(str(ruta))
    return "\n".join(p.text for p in d.paragraphs)


def texto_secciones(secs: list[dict]) -> str:
    return "\n".join(f"{s['titulo']}\n{s['cuerpo']}" for s in secs)


@pytest.fixture(scope="module")
def completo_docx(tmp_path_factory):
    ruta = tmp_path_factory.mktemp("aut_completo") / "autorizacion.docx"
    faltan = autorizacion.autorizacion_docx(guion("completo"), ruta)
    return ruta, faltan


@pytest.fixture(scope="module")
def vacio_docx(tmp_path_factory):
    ruta = tmp_path_factory.mktemp("aut_vacio") / "autorizacion.docx"
    faltan = autorizacion.autorizacion_docx(guion("vacio"), ruta)
    return ruta, faltan


# 1. guion completo -> docx con 13 encabezados numerados y 2 anexos
def test_completo_estructura(completo_docx):
    ruta, faltan = completo_docx
    assert faltan == []
    d = Document(str(ruta))
    cabs = [p.text for p in d.paragraphs if p.style.name.startswith("Heading 1") or p.style.name == "Título 1"]
    numeradas = [t for t in cabs if re.match(r"^\d+\. ", t)]
    assert [t.split(".")[0] for t in numeradas] == [str(i) for i in range(1, 14)]
    assert len(numeradas) == 13
    anexos = [t for t in cabs if t.startswith("Anexo")]
    assert len(anexos) == 2
    assert anexos[0].startswith("Anexo A. ") and anexos[1].startswith("Anexo B. ")
    assert not any(re.match(r"^\d+\. ", t) for t in anexos)
    assert cabs.index(anexos[0]) > cabs.index(numeradas[-1])
    assert (ruta.parent / "borrador.md").exists()
    md = (ruta.parent / "borrador.md").read_text(encoding="utf-8")
    assert md.count("estado=bloqueada") == 15


# 2. guion vacio -> no lanza, corchetes y nada inventado
def test_vacio_corchetes_y_sin_inventar(vacio_docx):
    ruta, faltan = vacio_docx
    t = texto_docx(ruta)
    for marcador in (
        "[nombre de la empresa o del proyecto propio]",   # titular
        "[nombre y apellidos]",                           # representante
        "[Sistemas, subdominios, IP o servicios excluidos]",  # alcance
        "Inicio: [DD/MM/AAAA]",                           # fechas
        "[IP públicas o rangos desde los que se probará]",
        "[nombre, teléfono]",                             # contacto de emergencia
        "[REF-AAAA-NNN]",
    ):
        assert marcador in t, marcador
    for obligatorio in ("titular.nombre", "titular.representante.nombre", "alcance.dentro", "alcance.fuera",
                        "niveles.autorizados", "entornos", "calendario.inicio", "calendario.fin", "origen_ip",
                        "contactos.emergencia", "referencia"):
        assert obligatorio in faltan, obligatorio
    assert "proyecto" not in faltan  # el guion vacio trae proyecto
    # nada inventado
    for prohibido in ("S.L.", "http", "Claude", "Carbon", "Gemini", "Anthropic", "Nova", "proveedor externo", "Otros clientes"):
        assert prohibido not in t, prohibido
    assert not re.search(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", t)
    assert "[Sí/No]" in t and "Autorizado? Sí" not in t
    # el guion vacio sin proyecto tampoco lanza
    secs, f = autorizacion.autorizacion_secciones({"tipo": "autorizacion"})
    assert len(secs) == 15 and "proyecto" in f


# 3. nada de nombres de personas del equipo
@pytest.mark.parametrize("nombre", ["completo", "vacio"])
def test_sin_nombres_del_equipo(nombre):
    secs, _ = autorizacion.autorizacion_secciones(guion(nombre))
    t = texto_secciones(secs)
    for p in ("el usuario", "Martínez", "Martinez", "Mario", "Miembros:"):
        assert p not in t, p


def test_miembros_en_el_guion_se_ignoran():
    g = guion("completo")
    g["equipo"] = {"miembros": ["Pepe Pérez"]}
    g["miembros"] = ["Luisa Gómez"]
    secs, faltan = autorizacion.autorizacion_secciones(g)
    t = texto_secciones(secs)
    assert "Pepe" not in t and "Luisa" not in t
    assert any("equipo" in f and "ignorado" in f for f in faltan)


# 4. niveles tomados de NIVELES
def test_niveles_desde_niveles():
    secs, _ = autorizacion.autorizacion_secciones(guion("completo"))
    cuerpo = next(s["cuerpo"] for s in secs if s["titulo"].startswith("Niveles"))
    lineas = [ln for ln in cuerpo.splitlines() if re.match(r"^- Nivel \d+\.", ln)]
    assert len(lineas) == len(NIVELES) == 11
    for n in range(NS.NIVEL_MAX + 1):
        assert NIVELES[n].resumen.strip(), n
        assert lineas[n].startswith(f"- Nivel {n}. ")
        assert NIVELES[n].resumen in lineas[n]
    assert all("¿Autorizado? Sí." in ln for ln in lineas)  # "0-10"


def test_autorizados_formatos():
    g = guion("completo")
    g["niveles"]["autorizados"] = "0-8,10"
    secs, _ = autorizacion.autorizacion_secciones(g)
    cuerpo = next(s["cuerpo"] for s in secs if s["titulo"].startswith("Niveles"))
    assert "¿Autorizado? No." in next(ln for ln in cuerpo.splitlines() if ln.startswith("- Nivel 9."))
    assert "¿Autorizado? Sí." in next(ln for ln in cuerpo.splitlines() if ln.startswith("- Nivel 10."))
    g["niveles"]["autorizados"] = [0, 1, 2]
    secs, _ = autorizacion.autorizacion_secciones(g)
    cuerpo = next(s["cuerpo"] for s in secs if s["titulo"].startswith("Niveles"))
    assert "¿Autorizado? No." in next(ln for ln in cuerpo.splitlines() if ln.startswith("- Nivel 5."))


# 6. linea de equipo exacta
def test_linea_equipo():
    g = guion("completo")
    esperado = f"el equipo de {g['proyecto']}, formado por personal de {g['titular']['nombre']}"
    secs, _ = autorizacion.autorizacion_secciones(g)
    assert esperado in secs[0]["cuerpo"]


def test_contacto_equipo_una_sola_linea():
    secs, _ = autorizacion.autorizacion_secciones(guion("vacio"))
    assert secs[0]["cuerpo"].count("Contacto del equipo de pruebas") == 1


def test_sin_agentes_ia():
    g = guion("completo")
    g["agentes_ia"] = False
    secs, _ = autorizacion.autorizacion_secciones(g)
    t = texto_secciones(secs)
    assert "Pruebas ejecutadas con agentes de IA: No." in t
    assert "Agente atacante" not in t and "agente de corrección" not in t.lower()
    assert "Si hay agentes de IA" not in t


# 7. CLI sin IA
def _prohibir_ia(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("se ha llamado a la IA")

    from redaccion import borrador, logica
    monkeypatch.setattr(base, "qwen", boom)
    monkeypatch.setattr(borrador, "qwen", boom)
    monkeypatch.setattr(logica, "qwen", boom)


def _dado(tmp_path, nombre: str) -> str:
    """22/12: sin lo que ha dado el usuario no se exporta. Aqui, los mismos datos del guion en un archivo aparte."""
    ruta = tmp_path / f"correo_{nombre}.txt"
    ruta.write_text((DATOS / f"guion_{nombre}.json").read_text(encoding="utf-8"), encoding="utf-8")
    return str(ruta)


def test_cli_nuevo_sin_ia(tmp_path, monkeypatch, capsys):
    _prohibir_ia(monkeypatch)
    carpeta = tmp_path / "salida_aut"
    monkeypatch.setattr(sys, "argv", ["redactar.py", "nuevo", "--guion", str(DATOS / "guion_completo.json"),
                                      "--carpeta", str(carpeta), "--formatos", "docx", "--dado", _dado(tmp_path, "completo")])
    redactar.main()
    salida = capsys.readouterr().out
    docx = list(carpeta.glob("*.docx"))
    assert len(docx) == 1
    assert "Autorización = documento interno" in salida and "[INVENTADO]" not in salida
    assert (carpeta / "guion.json").exists()


def test_cli_nuevo_proceso_aparte(tmp_path):
    carpeta = tmp_path / "salida_cli"
    r = subprocess.run(
        [sys.executable, str(AQUI / "redactar.py"), "nuevo", "--guion", str(DATOS / "guion_completo.json"),
         "--carpeta", str(carpeta), "--formatos", "docx", "--dado", _dado(tmp_path, "completo")],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(list(carpeta.glob("*.docx"))) == 1
    assert "PENDIENTE" not in r.stdout  # el guion completo no deja huecos


def test_cli_dato_inventado_sale_entre_corchetes(tmp_path, monkeypatch, capsys):
    g = guion("completo")
    g["origen_ip"], g["contactos"]["emergencia"] = "198.51.100.77", "Pedro López, 655 212 909"
    (tmp_path / "g.json").write_text(json.dumps(g), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["redactar.py", "nuevo", "--guion", str(tmp_path / "g.json"), "--carpeta", str(tmp_path / "c"),
                                      "--formatos", "docx", "--dado", _dado(tmp_path, "completo")])
    redactar.main()
    t = texto_docx(next((tmp_path / "c").glob("*.docx")))
    assert "Pedro López" not in t and "655 212 909" not in t and "198.51.100.77" not in t
    assert "[INVENTADO] origen_ip" in capsys.readouterr().out


def test_cli_revisar(tmp_path, monkeypatch, capsys):
    carpeta = tmp_path / "rev"
    carpeta.mkdir()
    (carpeta / "guion.json").write_text((DATOS / "guion_completo.json").read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["redactar.py", "revisar", "--carpeta", str(carpeta)])
    redactar.main()
    out = capsys.readouterr().out
    assert "## 1. Partes y contactos" in out and "## Anexo B." in out


def test_ficha_registrada():
    ficha = base.cargar_ficha("autorizacion")
    assert ficha["clase"] == "datos" and ficha["numerar_secciones"] is True and ficha["portada"] is None
    assert ficha["formatos"] == ["docx", "pdf"]
    assert "autorizacion" in base.listar_tipos()
