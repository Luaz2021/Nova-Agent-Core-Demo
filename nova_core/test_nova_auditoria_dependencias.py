"""Tests de nova_auditoria_dependencias.py (orquestador simulado + una prueba real con un package.json minimo)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_auditoria_dependencias as ad  # noqa: E402

AQUI = Path(__file__).resolve().parent


def sim(herr, hall=(), faltan=()):
    return lambda raiz: {"herramientas": [list(h) for h in herr], "hallazgos": list(hall), "faltan": list(faltan)}


def vuln(grado="AVISA"):
    return {"regla": "VULN_DEPENDENCIA", "grado": grado, "archivo": "package-lock.json", "linea": 1, "mensaje": "[npm audit] x"}


def test_limpio_es_0(tmp_path):
    c, r = ad.auditar(tmp_path, sim([("npm-audit", "OK: sin vulnerabilidades"), ("semgrep", "OK")]))
    assert c == 0 and r["codigo"] == 0 and "npm-audit" in r["mensajes"][-1]


def test_hallazgo_aviso_o_bloquea_es_1(tmp_path):
    for g in ("AVISA", "BLOQUEA"):
        c, r = ad.auditar(tmp_path, sim([("npm-audit", "HALLAZGOS")], [vuln(g)]))
        assert c == 1 and any(g in m for m in r["mensajes"])


def test_nota_no_cuenta(tmp_path):
    c, _ = ad.auditar(tmp_path, sim([("npm-audit", "HALLAZGOS")], [vuln("NOTA")]))
    assert c == 0


def test_otros_hallazgos_no_son_dependencias(tmp_path):
    otro = {"regla": "SECRETO_EN_CODIGO", "grado": "BLOQUEA", "archivo": "a.js", "linea": 1, "mensaje": "x"}
    c, _ = ad.auditar(tmp_path, sim([("npm-audit", "OK")], [otro]))
    assert c == 0


def test_ninguna_herramienta_es_3(tmp_path):
    c, r = ad.auditar(tmp_path, sim([("npm-audit", "NO INSTALADO"), ("osv-scanner", "NO APLICA: sin lockfile"), ("semgrep", "OK")],
                                    faltan=[{"herramienta": "npm-audit", "instalar": "x"}]))
    assert c == 3 and "NO PROBADO" in r["mensajes"][-1] and "npm-audit" in r["mensajes"][-1]


def test_error_sin_hallazgos_es_3(tmp_path):
    c, _ = ad.auditar(tmp_path, sim([("npm-audit", "OK"), ("osv-scanner", "ERROR: sin red")]))
    assert c == 3


def test_orquestador_roto_es_3(tmp_path):
    assert ad.auditar(tmp_path, lambda r: None)[0] == 3


def test_carpeta_inexistente_es_2(tmp_path):
    assert ad.auditar(tmp_path / "no", sim([]))[0] == 2


def test_cli_json_con_orquestador_simulado(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ad, "ejecutar_orquestador", sim([("npm-audit", "OK")]))
    assert ad.main(["--proyecto", str(tmp_path), "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["codigo"] == 0 and d["mensajes"] and d["herramientas"][0]["nombre"] == "npm-audit"


def test_real_package_json_minimo(tmp_path):
    """Con el orquestador real: nunca debe dar un 0 falso con npm sin lockfile; el codigo es 0, 1 o 3 y el JSON es valido."""
    (tmp_path / "package.json").write_text(json.dumps({"name": "demo", "version": "1.0.0", "dependencies": {}}), encoding="utf-8")
    r = subprocess.run([sys.executable, str(AQUI / "nova_auditoria_dependencias.py"), "--proyecto", str(tmp_path), "--json"],
                       capture_output=True, timeout=600)
    d = json.loads(r.stdout.decode("utf-8"))
    assert r.returncode in (0, 1, 3) and d["codigo"] == r.returncode and d["mensajes"]
    assert "herramientas" in d


def test_ciclo_prod_lo_recoge(tmp_path):
    """nova_ciclo_prod._auditor ya no dice 'enganche T-98 sin instalar'."""
    import nova_ciclo_prod as nc
    (tmp_path / "package.json").write_text(json.dumps({"name": "demo", "version": "1.0.0"}), encoding="utf-8")
    est, txt = nc._auditor(tmp_path, {})
    assert "sin instalar" not in txt and est in ("OK", "FALLA", "NO PROBADO")
