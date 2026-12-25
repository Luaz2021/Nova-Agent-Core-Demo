"""15/12 (F1 de las 7 capas): pruebas de diagnostico_capas.py. Ejecutar: python test_diagnostico_capas.py
Todo en carpetas temporales (NOVA_QA_PROYECTOS y NOVA_REALES_PATH apuntan a temporales); nunca toca proyectos reales."""
import contextlib
import io
import json
import os
import sys
import tempfile
from pathlib import Path

BASE = Path(tempfile.mkdtemp(prefix="test_diag_capas_"))
os.environ["NOVA_QA_PROYECTOS"] = str(BASE / "proyectos_nova")
os.environ["NOVA_REALES_PATH"] = str(BASE / "reales.json")

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import diagnostico_capas as dc  # noqa: E402
import nova_capas  # noqa: E402

_n = 0


def _nuevo(nombre: str) -> Path:
    global _n
    _n += 1
    p = BASE / f"{_n}_{nombre}"
    p.mkdir(parents=True)
    return p


def _w(p: Path, txt: str = "x\n") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(txt, encoding="utf-8")
    return p


def _codigo(raiz: Path, login: bool = True) -> None:
    _w(raiz / "app" / "main.py", "def main():\n    pass\n")
    _w(raiz / "app" / "utils.py", "def f():\n    return 1\n")
    _w(raiz / "app" / "auth.py", "def login(usuario, rol):\n    return rol == 'admin'\n" if login else "def g():\n    return 2\n")


def t1_vacio():
    r = _nuevo("vacio")
    _w(r / "README.md", "# nada\n")
    d = dc.diagnosticar(r)
    assert d["situacion"] == "nuevo", d["situacion"]
    assert d["capa_actual"] == "01", d["capa_actual"]
    assert "capa 01" in d["recomendacion"] and "plantillas" in d["recomendacion"], d["recomendacion"]
    assert d["tamano"] == "S" and not d["tamano_fijado"]


def t2_codigo_sin_docs():
    r = _nuevo("conCodigo")
    _codigo(r)
    d = dc.diagnosticar(r)
    assert d["situacion"] == "existente"
    assert d["tamano"] == "M" and not d["tamano_fijado"], (d["tamano"], d["motivo_tamano"])
    assert d["capa_actual"] == "01"
    assert "RECONSTRUIR" in d["recomendacion"] and "arreglos pequenos" in d["recomendacion"], d["recomendacion"]
    assert d["capas"]["03"]["estado"] in ("parcial", "falta") and d["capas"]["03"]["hay"], d["capas"]["03"]
    t = dc.texto(d)
    assert t.startswith("DIAGNOSTICO CAPAS: ") and "Falta, en orden:" in t
    return t


def t3_hasta_codigo_sin_qa():
    r = _nuevo("completo")
    _codigo(r)
    _w(r / "tests" / "test_main.py", "def test_a():\n    assert True\n")
    _w(r / "docs" / "01-PRD.md", "# PRD\nLo que hace la app.\n")
    ok, _ = nova_capas.sellar_prd(r)
    assert ok
    _w(r / "docs" / "01-aceptacion.md", "# aceptacion\n")
    _w(r / "ARQUITECTURA.md", "# arq\n")
    _w(r / "docs" / "02-modelo-datos.md", "# modelo\n")
    _w(r / "docs" / "02-contrato-api.md", "# api\n")
    _w(r / "docs" / "02-amenazas-STRIDE.md", "# stride\n")
    _w(r / "qa.json", json.dumps({"nombre": "completo", "tamano": "M"}))
    d = dc.diagnosticar(r)
    assert d["tamano"] == "M" and d["tamano_fijado"]
    for c in ("01", "02", "03"):
        assert d["capas"][c]["estado"] == "ok", (c, d["capas"][c])
    # qa.json existe pero no hay sello del QA -> la 04 esta parcial y es la primera con algo que falta
    assert d["capas"]["04"]["estado"] == "parcial", d["capas"]["04"]
    assert d["capa_actual"] == "04", d["capa_actual"]
    # sin Docker/CI tampoco hay 05, pero va despues de la 04
    assert d["capas"]["05"]["estado"] in ("falta", "parcial")
    assert d["situacion"] == "existente" and "RECONSTRUIR" not in d["recomendacion"]
    assert d["capas"]["07"]["estado"] == "no_aplica"
    # con el sello del QA, la 04 pasa y la primera que falta es la 05
    _w(r / "2_versiones" / "pruebas" / "qa" / ".qa_sello.json", json.dumps({"resultado": "ok"}))
    d2 = dc.diagnosticar(r)
    assert d2["capas"]["04"]["estado"] == "ok" and d2["capa_actual"] == "05", (d2["capas"]["04"], d2["capa_actual"])
    return d["capa_actual"]


def t4_tamano_s():
    r = _nuevo("pequeno")
    _w(r / "qa.json", json.dumps({"nombre": "pequeno", "tamano": "S"}))
    d = dc.diagnosticar(r)
    assert d["tamano"] == "S" and d["tamano_fijado"]
    assert d["capas"]["06"]["estado"] == "no_aplica" and d["capas"]["07"]["estado"] == "no_aplica"
    assert d["capas"]["02"]["falta"] and not any("STRIDE" in f for f in d["capas"]["02"]["falta"])
    r2 = _nuevo("mediano")
    _w(r2 / "qa.json", json.dumps({"nombre": "mediano", "tamano": "M"}))
    d2 = dc.diagnosticar(r2)
    assert d2["capas"]["06"]["estado"] != "no_aplica" and d2["capas"]["07"]["estado"] == "no_aplica"


def t5_cli():
    r = _nuevo("cli")
    _w(r / "README.md")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = dc.main([str(r), "--json"])
    assert rc == 0
    d = json.loads(buf.getvalue())
    for k in ("tamano", "tamano_fijado", "motivo_tamano", "situacion", "capa_actual", "capas", "faltas_ordenadas",
              "recomendacion", "notas"):
        assert k in d, k
    assert set(d["capas"]) == {"01", "02", "03", "04", "05", "06", "07"}
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        rc2 = dc.main([str(BASE / "no_existe_jamas")])
    assert rc2 == 2


def t6_sin_comprobadores():
    r = _nuevo("sincomp")
    _codigo(r)
    _w(r / "qa.json", json.dumps({"nombre": "sincomp", "tamano": "L"}))
    orig = dc._cargar_comprobador

    def roto(nombre):
        raise ImportError("simulado: " + nombre)
    dc._cargar_comprobador = roto
    try:
        d = dc.diagnosticar(r)
    finally:
        dc._cargar_comprobador = orig
    assert any("comprobador F3 no disponible" in n for n in d["notas"]), d["notas"]
    assert any("comprobador F4 no disponible" in n for n in d["notas"]), d["notas"]
    assert d["capas"]["05"]["estado"] == "falta" and d["capas"]["07"]["estado"] == "falta"
    _w(r / "Dockerfile", "FROM scratch\n")
    dc._cargar_comprobador = roto
    try:
        d2 = dc.diagnosticar(r)
    finally:
        dc._cargar_comprobador = orig
    assert d2["capas"]["05"]["estado"] == "parcial"


# ------------------------------------------------------------------------------------------------ inventario (20/12)
def _snapshot(raiz: Path) -> list:
    return sorted(str(p.relative_to(raiz)) for p in raiz.rglob("*"))


def _repo_completo() -> Path:
    r = _nuevo("completo")
    _codigo(r)
    _w(r / "package.json", json.dumps({"scripts": {"test": "jest", "lint": "eslint ."}, "dependencies": {"winston": "1"}}))
    _w(r / "tests" / "test_a.py", "def test_a():\n    assert True\n")
    _w(r / ".github" / "workflows" / "ci.yml", "jobs:\n  t:\n    steps:\n      - run: npm test\n")
    _w(r / ".eslintrc.json", "{}")
    _w(r / ".prettierrc", "{}")
    _w(r / "CONTRIBUTING.md", "# c\n")
    _w(r / "README.md", "\n".join(f"linea {i}" for i in range(12)))
    _w(r / "CHANGELOG.md", "# cambios\n")
    _w(r / "Dockerfile", "FROM python\n")
    _w(r / "migrations" / "001.sql", "select 1;\n")
    _w(r / "scripts" / "backup_db.sh", "echo hi\n")
    _w(r / "AGENTS.md", "# a\n")
    _w(r / "CLAUDE.md", "# c\n")
    return r


def _con_trabajo():
    os.environ["NOVA_TRABAJO"] = str(BASE / "trabajo")
    os.environ.pop("NOVA_QA_PROYECTOS", None)
    os.environ["NOVA_QA_PROYECTOS"] = str(BASE / "trabajo" / "proyectos")


def t7_inventario():
    r = _repo_completo()
    inv = dc.inventario(r)
    assert inv["tests"]["hay"] and inv["tests"]["comando"] == "npm test", inv["tests"]
    assert "jest" in inv["tests"]["marcos"] and "tests" in inv["tests"]["carpetas"], inv["tests"]
    assert any(c["archivo"].endswith("ci.yml") and c["tests"] for c in inv["ci"]), inv["ci"]
    hs = {x["herramienta"] for x in inv["linter"]}
    assert {"eslint", "prettier", "lint"} <= hs, hs
    assert "README.md" in inv["docs"] and "CONTRIBUTING.md" in inv["docs"] and "CHANGELOG.md" in inv["docs"], inv["docs"]
    assert inv["readme"]["lineas"] == 12, inv["readme"]
    assert inv["despliegue"]["docker"] == ["Dockerfile"], inv["despliegue"]
    assert "proveedores" in inv["despliegue"]
    assert "migrations/" in inv["migraciones"], inv["migraciones"]
    assert any("backup" in b for b in inv["backups"]), inv["backups"]
    assert any("winston" in x for x in inv["logs"]), inv["logs"]
    assert "AGENTS.md" in inv["agentes"] and "CLAUDE.md" in inv["agentes"], inv["agentes"]
    est = dc.estado_capas(r, inv, modo="propio_en_marcha")
    assert est["01"]["estado"] == "heredada" and est["03"]["estado"] == "heredada" and est["04"]["estado"] == "heredada"
    assert est["06"]["estado"] == "heredada" and est["07"]["estado"] == "heredada", est
    assert est["02"]["estado"] == "heredada" and est["02"]["donde"] == "AGENTS.md", est["02"]


def t8_guardar_leer_fuera_del_repo():
    _con_trabajo()
    r = _repo_completo()
    antes = _snapshot(r)
    ruta = dc.guardar_capas(r, modo="propio_en_marcha")
    assert _snapshot(r) == antes, "el repo ha cambiado"
    assert ruta.name == "capas.json" and ruta.is_file()
    try:
        ruta.resolve().relative_to(r.resolve())
        raise AssertionError("capas.json dentro del repo")
    except ValueError:
        pass
    assert str(ruta).startswith(str(BASE / "trabajo")), ruta
    d = dc.leer_capas(r)
    assert d and d["version"] == 1 and d["modo"] == "propio_en_marcha" and d["proyecto"] == ruta.parent.name, d
    assert set(d["capas"]) == set(dc.CAPAS) and "tests" in d["inventario"] and d["capas"]["03"]["estado"] == "heredada"
    assert not list(ruta.parent.glob("*.tmp*")), "tmp sin limpiar"
    assert dc.leer_capas(_nuevo("sin_guardar")) is None


def t9_modos():
    r = _repo_completo()
    inv = dc.inventario(r)
    t = dc.estado_capas(r, inv, modo="ticket")
    assert t["06"]["estado"] == "no_aplica" and t["07"]["estado"] == "no_aplica" and t["04"]["estado"] == "heredada", t
    p = dc.estado_capas(r, inv, modo="prueba")
    assert all(p[c]["estado"] == "no_aplica" for c in dc.CAPAS), p
    v = dc.estado_capas(_nuevo("vacio2"), modo="propio_en_marcha")
    assert all(v[c]["estado"] == "pendiente" for c in dc.CAPAS), v


def t10_sello_prd_hash():
    _con_trabajo()
    r = _nuevo("sellado")
    _codigo(r)
    _w(r / "docs" / "01-PRD.md", "# PRD\nalgo\n")
    ok, _ = nova_capas.sellar_prd(r)
    assert ok
    est = dc.estado_capas(r, modo="")
    assert est["01"]["estado"] == "hecha" and len(est["01"]["hash"]) == 64, est["01"]


def t11_archivo_enorme():
    import time
    r = _nuevo("enorme")
    _codigo(r)
    with open(r / "package.json", "wb") as f:
        f.write(b'{"scripts": {"test": "jest"}, "x": "' + b"a" * (5 * 1024 * 1024) + b'"}')
    with open(r / "README.md", "wb") as f:
        f.write(b"linea\n" * (1024 * 1024))
    with open(r / "app" / "gigante.py", "wb") as f:
        f.write(b"x = 1\n" * (800 * 1024))
    t0 = time.time()
    inv = dc.inventario(r)
    assert time.time() - t0 < 15, time.time() - t0
    assert inv["readme"]["lineas"] <= 3000, inv["readme"]
    assert not inv["tests"]["comando"], "package.json de 5 MB no debe parsearse"


def t12_cli_inventario_y_guardar():
    _con_trabajo()
    r = _repo_completo()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert dc.main([str(r), "--inventario", "--json"]) == 0
    d = json.loads(buf.getvalue())
    assert "inventario" in d and set(d["capas"]) == set(dc.CAPAS)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert dc.main([str(r), "--guardar"]) == 0
    sal = buf.getvalue()
    assert "capas.json" in sal and sal.count("\n") >= 8 and "03 construccion" in sal, sal


def t13_capa_actual_y_tamano():
    ab = {c: {"estado": "pendiente"} for c in dc.CAPAS}
    assert dc.capa_actual(ab, "S") == "01"
    for c in ("01", "02", "03", "04", "05"):
        ab[c] = {"estado": "heredada"}
    assert dc.capa_actual(ab, "S") == "" and dc.capa_actual(ab, "M") == "06" and dc.capa_actual(ab, "") == "06"
    ab["04"] = {"estado": "revisar"}
    assert dc.capa_actual(ab, "L") == "04"
    _con_trabajo()
    r = _repo_completo()
    dc.guardar_capas(r, modo="propio_en_marcha")
    d = dc.leer_capas(r)
    assert d["tamano"] in dc.APLICAN and d["actual"] == dc.capa_actual(d["capas"], d["tamano"]), d


def t14_revisar_solo_la_afectada():
    _con_trabajo()
    r = _nuevo("revisar")
    _w(r / "docs" / "01-PRD.md", "# PRD\nv1\n")
    _w(r / "docs" / "ANTEPROYECTO.md", "# A\n")
    _w(r / "docs" / "ARQUITECTURA.md", "# arq\n")
    assert nova_capas.sellar_prd(r)[0]
    _w(r / "docs" / ".anteproyecto_aprobado.json",
       json.dumps({"sha256": nova_capas.huella(r / "docs" / "ANTEPROYECTO.md")}))
    d = dc.refrescar_capas(r)
    assert d["parcial"] and d["capas"]["01"]["estado"] == "hecha" and d["capas"]["02"]["estado"] == "hecha", d
    assert d["actual"] == "03", d
    _w(r / "docs" / "01-PRD.md", "# PRD\nv2\n")
    d = dc.refrescar_capas(r)
    assert d["capas"]["01"]["estado"] == "revisar" and "cambiado" in d["capas"]["01"]["motivo"], d
    assert d["capas"]["02"]["estado"] == "hecha" and d["actual"] == "01", d
    assert nova_capas.sellar_prd(r)[0]
    assert dc.refrescar_capas(r)["capas"]["01"]["estado"] == "hecha"
    (r / "docs" / "ANTEPROYECTO.md").unlink()
    dc.guardar_capas(r, modo="nuevo")
    d = dc.leer_capas(r)
    assert d["capas"]["02"]["estado"] == "revisar" and "falta" in d["capas"]["02"]["motivo"], d["capas"]["02"]
    assert d["capas"]["01"]["estado"] == "hecha" and "parcial" not in d, d
    # sello borrado: ni heredada ni pendiente, sigue en revisar (tambien tras guardar otra vez)
    (r / "docs" / ".prd_aprobado.json").unlink()
    for _ in range(2):
        dc.guardar_capas(r, modo="nuevo")
        assert dc.leer_capas(r)["capas"]["01"]["estado"] == "revisar"


def t15_capas_json_viejo_o_corrupto():
    _con_trabajo()
    r = _repo_completo()
    dest = dc.guardar_capas(r, modo="propio_en_marcha")
    viejo = dc.leer_capas(r)
    del viejo["actual"], viejo["tamano"]
    dest.write_text(json.dumps(viejo), encoding="utf-8")
    d = dc.refrescar_capas(r)
    assert d["actual"] == "01" or d["capas"]["01"]["estado"] == "heredada", d
    assert d["capas"]["04"] == viejo["capas"]["04"] and d["inventario"] == viejo["inventario"]
    for basura in ("{roto", "[1]", '{"capas": 5}', '{"capas": {"01": "x", "02": {"estado": 7}}}'):
        dest.write_text(basura, encoding="utf-8")
        assert dc.refrescar_capas(r) is None, basura
        assert dest.read_text(encoding="utf-8") == basura, "proyecto existente: no se pisa sin inventario"
        dc.guardar_capas(r, modo="propio_en_marcha")
        assert set(dc.leer_capas(r)["capas"]) == set(dc.CAPAS)
    n = _nuevo("nuevoRoto")
    dc._destino_capas(n).parent.mkdir(parents=True, exist_ok=True)
    dc._destino_capas(n).write_text("{roto", encoding="utf-8")
    assert dc.refrescar_capas(n)["actual"] == "01"
    assert not nova_capas.hay_capas_json(n) and nova_capas.frase_capa(n, parcial_vale=False) == ""
    assert nova_capas.frase_capa(n).startswith("Vas por la capa 01 requisitos"), nova_capas.frase_capa(n)


def t16_estado_y_freno_dicen_la_misma_capa():
    """22/12: con ARQUITECTURA.md pero sin anteproyecto aprobado, el estado se adelantaba a la 03 y el freno pedia la 02."""
    import nova_capas as nc
    r = Path(tempfile.mkdtemp(prefix="nova_diag16_")) / "repo16"
    _w(r / "qa.json", json.dumps({"tamano": "M"}))
    _w(r / "README.md", "linea\n" * 12)
    _w(r / "docs" / "01-PRD.md", "# PRD\n\nreservas\n")
    _w(r / "ARQUITECTURA.md", "# Arquitectura\n\ncapas\n")
    d = json.loads(dc.guardar_capas(r, "nuevo").read_text(encoding="utf-8"))
    assert "capa 01" in nc.freno(r, modo="nuevo") and d["actual"] == "01", d["capas"]
    assert nc.sellar_prd(r)[0]
    d = dc.al_dia(r, d, modo="nuevo")
    assert "capa 02" in nc.freno(r, modo="nuevo") and d["actual"] == "02", d["capas"]
    assert d["capas"]["01"]["estado"] == "hecha" and "anteproyecto" in d["capas"]["02"]["motivo"], d["capas"]
    d = json.loads(dc.guardar_capas(r, "propio_en_marcha").read_text(encoding="utf-8"))
    assert nc.freno(r, modo="propio_en_marcha") == "" and d["capas"]["02"]["estado"] == "heredada", d["capas"]
    return "01 -> 02"


def main() -> int:
    tests = [t1_vacio, t2_codigo_sin_docs, t3_hasta_codigo_sin_qa, t4_tamano_s, t5_cli, t6_sin_comprobadores,
             t7_inventario, t8_guardar_leer_fuera_del_repo, t9_modos, t10_sello_prd_hash, t11_archivo_enorme,
             t12_cli_inventario_y_guardar, t13_capa_actual_y_tamano, t14_revisar_solo_la_afectada,
             t15_capas_json_viejo_o_corrupto, t16_estado_y_freno_dicen_la_misma_capa]
    ok = 0
    for t in tests:
        try:
            res = t()
            ok += 1
            print(f"  ok   {t.__name__}")
            if t is t2_codigo_sin_docs:
                print("--- salida de texto del caso 2 ---\n" + res + "\n---")
        except Exception as e:
            import traceback
            print(f"  FALLA {t.__name__}: {type(e).__name__}: {e}")
            traceback.print_exc()
    print(f"{ok}/{len(tests)} OK")
    return 0 if ok == len(tests) else 1


if __name__ == "__main__":
    sys.exit(main())
