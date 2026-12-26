"""Orden de la carpeta de Nova, ficha del equipo y cambios de una sola vez. Todo en un HOME temporal."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_cambios as C  # noqa: E402
import nova_estructura as E  # noqa: E402


def escribe(p: Path, texto: str = "x") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")
    return p


@pytest.fixture
def g(tmp_path, monkeypatch):
    g = tmp_path / ".gemini"
    for d in ("antigravity/scripts", "antigravity/memory", "antigravity/almacen/skills", "config/skills", "nova_core"):
        (g / d).mkdir(parents=True)
    monkeypatch.setattr(E.nova_comun, "NOVA_HOME", g)
    monkeypatch.setattr(E.nova_comun, "ANTIGRAVITY", g / "antigravity")
    monkeypatch.setattr(E.nova_comun, "datos_locales", lambda: tmp_path / "local")
    monkeypatch.delenv("NOVA_TRABAJO", raising=False)
    return g


# ------------------------------------------------------------------ sueltos
def test_solo_salen_los_que_no_son_de_nadie(g):
    escribe(g / "nota suelta.md")
    escribe(g / "antigravity/copia/x.txt")
    escribe(g / "config/hooks.json.antes")
    escribe(g / "antigravity/memory/lo que sea.md")  # dentro de una carpeta conocida no se mira
    assert [p.name for p in E.sueltos(g)] == ["nota suelta.md", "copia"]


def test_lo_que_el_usuario_apunta_como_suyo_no_se_toca(g):
    escribe(g / "mis cosas/a.txt")
    escribe(g / "antigravity/memory/estructura_mia.json", json.dumps({"niveles": {".": ["mis cosas"]}}))
    assert E.sueltos(g) == [] and E.ordenar(g) == (None, [], [])


@pytest.mark.parametrize("roto", ["{", "[]", '{"niveles": []}', '{"niveles": {".": 3}}'])
def test_un_apunte_roto_no_rompe_nada(g, roto):
    escribe(g / "antigravity/memory/estructura_mia.json", roto)
    assert E.sueltos(g) == []


def test_ordenar_mueve_sin_borrar(g):
    escribe(g / "nota.md", "contenido")
    escribe(g / "config/vieja/a.txt", "a")
    copia, movidos, no = E.ordenar(g)
    assert sorted(movidos) == ["config/vieja", "nota.md"] and not no
    assert (copia / "nota.md").read_text(encoding="utf-8") == "contenido" and (copia / "config/vieja/a.txt").is_file()
    assert "nota.md" in (copia / "INFORME.txt").read_text(encoding="utf-8") and E.sueltos(g) == []


# ------------------------------------------------------------------ rutas y ficha
def test_rutas_de_otro_equipo(g):
    otra = "C:" + "\\Users\\" + "otrapersona\\x"
    escribe(g / "nova_core/a.py", f"R = r'{otra}'\n")
    escribe(g / "nova_core/b.py", f"# {otra}\nR = '/home/usuario/x'\n")
    escribe(g / "nova_core/c.sh", "cd " + "/Users/" + "otrapersona/x\n")
    escribe(g / "nova_core/node_modules/d.js", f"'{otra}'")
    assert [Path(m).name for m in E.rutas_de_otro([g / "nova_core"])] == ["a.py:1", "c.sh:1"]
    assert E.rutas_de_otro([g / "nova_core"], "otrapersona") == []


def test_ficha_se_escribe_una_vez_y_no_pisa_una_rota(g, monkeypatch):
    monkeypatch.setenv("NOVA_EQUIPO", "UNO")
    monkeypatch.setattr(E, "ficha", lambda: {"sistema": "Linux", "rol": "sobremesa", "gpu": "x", "ram_gb": 8})
    mem = g / "antigravity/memory"
    assert E.apuntar_equipo(mem)[1] is True
    antes = (mem / "equipos.json").stat().st_mtime_ns
    assert E.apuntar_equipo(mem)[1] is False and (mem / "equipos.json").stat().st_mtime_ns == antes
    monkeypatch.setenv("NOVA_EQUIPO", "DOS")
    assert "2 equipo(s)" in E.apuntar_equipo(mem)[0]
    (mem / "equipos.json").write_text("{roto", encoding="utf-8")
    assert "no lo toco" in E.apuntar_equipo(mem)[0] and (mem / "equipos.json").read_text(encoding="utf-8") == "{roto"


def test_la_ficha_no_lleva_nombre_ni_carpeta_de_la_persona():
    assert Path.home().name.lower() not in json.dumps(E.ficha()).lower() and set(E.ficha()) >= {"sistema", "rol", "gpu", "ram_gb"}


def test_node_modules_solo_en_la_carpeta_elegida(g, tmp_path, monkeypatch):
    assert E.node_modules_en_trabajo() == []
    escribe(tmp_path / "nube/proyectos/web/node_modules/a/node_modules/b.js")
    monkeypatch.setenv("NOVA_TRABAJO", str(tmp_path / "nube"))
    assert E.node_modules_en_trabajo() == [tmp_path / "nube/proyectos/web/node_modules"]


# ------------------------------------------------------------------ cambios de una vez
def lista(tmp_path, monkeypatch, *cambios):
    monkeypatch.setattr(C, "LISTA", escribe(tmp_path / "cambios.json", json.dumps({"cambios": list(cambios)})))


def test_la_lista_que_se_publica_vale():
    assert isinstance(json.loads(C.LISTA.read_text(encoding="utf-8"))["cambios"], list)


def test_cada_cambio_se_aplica_una_vez(g, tmp_path, monkeypatch):
    escribe(g / "antigravity/viejo/a.txt", "a")
    escribe(g / "antigravity/scripts/uno.txt", "nuevo")
    escribe(g / "nova_core/dos.txt", "de antes")
    escribe(g / "nova_core/estado.json", '{"prueba-1": 1, "real": 2}')
    lista(tmp_path, monkeypatch, {"id": "c1", "que": "", "acciones": [
        {"tipo": "aviso", "texto": "Cierra y abre"}, {"tipo": "apartar", "ruta": "antigravity/viejo"},
        {"tipo": "copiar", "de": "antigravity/scripts/uno.txt", "a": "nova_core/dos.txt"},
        {"tipo": "mover", "de": "antigravity/scripts/uno.txt", "a": "nova_core/sub/tres.txt"},
        {"tipo": "limpiar_estado", "archivos": ["nova_core/estado.json", "nova_core/no_esta.json"], "contiene": "prueba"},
        {"tipo": "comando_existe", "nombre": "programa-que-no-existe-xyz", "si_falta": "falta xyz"}]})
    assert C.aplicar() == (["c1"], ["Cierra y abre", "falta xyz"], [])
    copia = g / "antigravity/backups/cambios/c1"
    assert (copia / "antigravity/viejo/a.txt").is_file() and (copia / "nova_core/dos.txt").read_text(encoding="utf-8") == "de antes"
    assert (g / "nova_core/dos.txt").read_text(encoding="utf-8") == (g / "nova_core/sub/tres.txt").read_text(encoding="utf-8") == "nuevo"
    assert json.loads((g / "nova_core/estado.json").read_text(encoding="utf-8")) == {"real": 2}
    assert C.aplicar() == ([], [], [])


@pytest.mark.parametrize("ruta", ["../fuera.txt", ".", "antigravity/../../fuera.txt", ""])
def test_nunca_sale_de_la_carpeta_de_nova(g, tmp_path, monkeypatch, ruta):
    fuera = escribe(tmp_path / "fuera.txt", "del usuario")
    lista(tmp_path, monkeypatch, {"id": "malo", "que": "", "acciones": [{"tipo": "apartar", "ruta": ruta}]})
    nuevos, _, fallos = C.aplicar()
    assert not nuevos and len(fallos) == 1 and fuera.is_file() and g.is_dir()


def test_el_que_falla_se_reintenta_y_no_para_a_los_demas(g, tmp_path, monkeypatch):
    lista(tmp_path, monkeypatch, {"id": "raro", "que": "", "acciones": [{"tipo": "inventado"}]},
          {"id": "../x", "que": "", "acciones": []}, {"id": "bien", "que": "", "acciones": [{"tipo": "aviso", "texto": "hola"}]})
    assert C.aplicar()[0] == ["bien"] and [c["id"] for c in C.pendientes()] == ["raro", "../x"]


def test_para_el_doctor(g, tmp_path, monkeypatch):
    lista(tmp_path, monkeypatch, {"id": "c1", "que": "", "acciones": [{"tipo": "aviso", "texto": "hola"}]})
    notas = []
    C.revisar(lambda *a: notas.append(a), reparar=False)
    assert notas[-1][:2] == ("cambios", "AVISO") and C.pendientes()
    C.revisar(lambda *a: notas.append(a), reparar=True)
    assert ("cambios", "AVISO", "hola") in notas and not C.pendientes()
    E.revisar(lambda *a: notas.append(a))
    assert {"equipo", "sueltos", "rutas"} <= {n[0] for n in notas} and not any(n[1] == "FALLA" for n in notas)
