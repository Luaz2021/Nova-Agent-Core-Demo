"""T-101: pruebas de nova_ciclo_prod.py. Todo en tmp_path; sin red real (se inyecta), sin Docker (se inyecta un docker caido),
php real solo si esta en el PATH. Ejecutar: python -m pytest test_nova_ciclo_prod.py -q"""
import gzip
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import nova_ciclo_prod as nc  # noqa: E402
import nova_produccion as np_  # noqa: E402

PHP = shutil.which("php")
solo_php = pytest.mark.skipif(not PHP, reason="php no está en el PATH")
AHORA = datetime(2026, 12, 19, 10, 0, 0)


@pytest.fixture(autouse=True)
def entorno(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVA_PRODUCCION_SALIDA", str(tmp_path / "_prod"))
    monkeypatch.setenv("NOVA_QA_SALIDA", str(tmp_path / "_qa"))
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "NOVA_TELEGRAM_FALSO"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(np_, "_hay_red", lambda host: True)
    monkeypatch.setitem(nc.INY, "abrir", None)
    monkeypatch.setitem(nc.INY, "cert", None)
    monkeypatch.setitem(nc.INY, "ahora", AHORA)
    monkeypatch.setitem(nc.INY, "docker", lambda *a, **k: (1, "", "docker no arrancado (simulado)"))
    monkeypatch.setattr(nc, "AUDITOR_DEPENDENCIAS", ["no_existe_t98.py"])
    alertas = []
    monkeypatch.setattr(np_, "_alertar", lambda raiz, msg, salida: alertas.append(msg))
    return alertas


def run(capsys, *args):
    cod = nc.main([str(a) for a in args])
    return cod, capsys.readouterr().out


def runj(capsys, *args):
    cod, out = run(capsys, *args, "--json")
    return cod, json.loads(out)


def escribe(base: Path, ficheros: dict) -> Path:
    for rel, txt in ficheros.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(txt if isinstance(txt, bytes) else txt.encode("utf-8"))
    return base


def restauracion_ok(dias: float = 2) -> None:
    """Una restauracion de prueba en OK (G-RESTAURACION / C1) en el historial de produccion del test."""
    prod = Path(os.environ["NOVA_PRODUCCION_SALIDA"])
    prod.mkdir(parents=True, exist_ok=True)
    with open(prod / "restauraciones.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": (AHORA - timedelta(days=dias)).isoformat(), "copia": "fixture.zip",
                            "perfil": "fixture", "resultado": "OK", "segundos": 1}) + "\n")


COMUN = {
    ".gitignore": ".env\nnode_modules/\n",
    "docs/05-vuelta-atras.md": "# Vuelta atrás\nrestaurar release anterior\n",
    "docs/06-backups.md": "# Backups\ndiario a las 3:00\n",
    "vigilancia.json": json.dumps({"urls": [{"url": "https://x.es/"}]}),
    "mantenimiento.json": json.dumps({"cliente": "Cliente SL", "nivel": "estándar"}),
}


def estatica(base: Path, **extra) -> Path:
    restauracion_ok()
    f = dict(COMUN)
    f.update({"index.html": '<html><head><meta name="viewport" content="width=device-width"></head><body>hola</body></html>',
              "404.html": "no", "robots.txt": "User-agent: *", "sitemap.xml": "<urlset/>"})
    f.update(extra)
    return escribe(base, f)


def estados(datos):
    return {c["id"]: c["estado"] for c in datos["comprobaciones"]}


LARAVEL = dict(COMUN)
LARAVEL.update({
    "composer.json": json.dumps({"require": {"php": "^8.2", "laravel/framework": "^11.0"}}),
    "composer.lock": "{}",
    "public/index.php": '<?php echo "hola nova";',
    "public/.htaccess": "RewriteEngine On",
    "vendor/autoload.php": "<?php // autoload",
    "app/Foo.php": "<?php\nnamespace App;\nclass Foo {}\n",
    "database/migrations/001_a.php": "<?php\nreturn new class { public function up() {} public function down() {} };\n",
})


def laravel(base: Path, sin_down=False, **extra) -> Path:
    restauracion_ok()
    f = dict(LARAVEL)
    if sin_down:
        f["database/migrations/002_b.php"] = "<?php\nreturn new class { public function up() {} };\n"
    f.update(extra)
    return escribe(base, f)


# ------------------------------------------------------------------------------------------------ golive
def test_golive_estatica_ok_y_marcas(tmp_path, capsys):
    p = estatica(tmp_path / "web")
    cod, out = run(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert cod == 0, out
    assert "GO-LIVE estatica: OK (16/16)" in out
    assert '--marcar "C4=OK"' in out and '--marcar "C1=OK"' in out and '"C2=OK"' not in out
    assert '"C3=OK"' not in out and '"C8=OK"' not in out  # QA y humo tras publicar no se deducen de archivos
    assert not (tmp_path / "_prod" / ".produccion_sello.json").exists()  # no escribe el sello


def test_golive_estatica_falla(tmp_path, capsys):
    p = estatica(tmp_path / "web", **{".env": "SECRETO=1", "app.js.map": "{}"})
    (p / "robots.txt").unlink()
    escribe(p, {"index.html": '<html><img src="http://cdn.x/a.png"></html>'})
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    e = estados(d["datos"])
    assert cod == 1 and d["datos"]["resultado"] == "FALLA"
    assert e["G-SECRETOS"] == "FALLA" and e["G-ROBOTS"] == "FALLA" and e["G-VIEWPORT"] == "FALLA" and e["G-MIXTO"] == "FALLA"
    assert "C4" not in d["datos"]["marcas_sugeridas"]


def test_golive_estatica_carpeta_dist_y_mapas(tmp_path, capsys):
    p = escribe(tmp_path / "web", {**COMUN, "dist/index.html": '<meta name="viewport" content="x">', "dist/404.html": "x",
                                   "dist/robots.txt": "x", "dist/sitemap.xml": "x", "dist/main.js.map": "{}"})
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-MAPS"] == "FALLA" and estados(d["datos"])["G-INDEX"] == "OK"


def test_golive_comunes_fallan_sin_docs(tmp_path, capsys):
    p = escribe(tmp_path / "w", {"index.html": "x", "docs/06-backups.md": "RELLENAR", "vigilancia.json": "{}", "mantenimiento.json": '{"nivel": "x"}'})
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    e = estados(d["datos"])
    assert e["G-GITIGNORE"] == "FALLA" and e["G-VUELTA"] == "FALLA" and e["G-BACKUPS"] == "FALLA"
    assert e["G-VIGILANCIA"] == "FALLA" and e["G-MANT"] == "FALLA"


def test_golive_vuelta_en_despliegue_md(tmp_path, capsys):
    p = estatica(tmp_path / "w")
    (p / "docs" / "05-vuelta-atras.md").unlink()
    escribe(p, {"DESPLIEGUE.md": "## Rollback\npasos"})
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-VUELTA"] == "OK"


@pytest.mark.skipif(not shutil.which("git"), reason="git no está en el PATH")
def test_golive_secretos_con_git(tmp_path, capsys):
    p = estatica(tmp_path / "w")
    subprocess.run(["git", "init", "-q", str(p)], check=True)
    escribe(p, {".env": "A=1"})  # presente pero ignorado y sin trackear
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-SECRETOS"] == "OK"
    subprocess.run(["git", "-C", str(p), "add", "-f", ".env"], check=True)
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-SECRETOS"] == "FALLA"


def backend(base: Path, **extra) -> Path:
    restauracion_ok()
    f = dict(COMUN)
    f.update({"app.py": '@app.get("/health")\ndef h(): return "ok"\n', "requirements.txt": "fastapi==0.115.0\nuvicorn==0.30.0\n",
              ".env.example": "SECRET_KEY=cambiame\nDEBUG=False\n", "app.production.env": "DEBUG=False\n"})
    f.update(extra)
    return escribe(base, f)


def test_golive_backend_ok(tmp_path, capsys):
    cod, d = runj(capsys, "golive", "--perfil", "backend", "--proyecto", backend(tmp_path / "api"))
    assert cod == 0, d
    assert estados(d["datos"])["G-HEALTH"] == "OK" and "C5" in d["datos"]["marcas_sugeridas"]


def test_golive_backend_falla(tmp_path, capsys):
    p = backend(tmp_path / "api", **{"app.py": "print(1)", "requirements.txt": "fastapi>=0.1\n",
                                     "app.production.env": "APP_DEBUG=true\n",
                                     ".env.example": "API_KEY=abcdefghijklmnopqrstuvwxyz123456\n"})
    cod, d = runj(capsys, "golive", "--perfil", "backend", "--proyecto", p)
    e = estados(d["datos"])
    assert cod == 1 and e["G-HEALTH"] == "FALLA" and e["G-DEPS"] == "FALLA" and e["G-DEBUG"] == "FALLA" and e["G-ENVEJEMPLO"] == "FALLA"


def test_golive_backend_lock_vale(tmp_path, capsys):
    p = backend(tmp_path / "api", **{"package-lock.json": "{}"})
    (p / "requirements.txt").unlink()
    cod, d = runj(capsys, "golive", "--perfil", "backend", "--proyecto", p)
    assert estados(d["datos"])["G-DEPS"] == "OK"


@pytest.mark.parametrize("restr,ver,esperado", [("^8.2", "8.3", True), ("^8.4", "8.3", False), (">=8.1", "8.3", True),
                                                ("~8.3.0", "8.3", True), ("8.2.*", "8.3", False), ("^8.1 || ^8.3", "8.3", True),
                                                (">=8.1 <8.3", "8.3", False), ("^7.4", "8.3", False)])
def test_php_compatible(restr, ver, esperado):
    assert nc.php_compatible(restr, ver) is esperado


@solo_php
def test_golive_laravel_ok(tmp_path, capsys):
    p = laravel(tmp_path / "lv")
    cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--proyecto", p)
    e = estados(d["datos"])
    assert cod == 0, e
    assert e["G-PHPLINT"] == "OK" and e["G-MIGRA"] == "OK" and e["G-PHPVER"] == "OK"


def test_golive_laravel_falla(tmp_path, capsys):
    p = laravel(tmp_path / "lv", sin_down=True, **{"composer.json": json.dumps({"require": {"php": "^8.4"}}),
                                                  ".env.production": "APP_DEBUG=true\n"})
    (p / "public" / ".htaccess").unlink()
    (p / "composer.lock").unlink()
    cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--proyecto", p)
    e = estados(d["datos"])
    assert cod == 1
    assert e["G-MIGRA"] == "FALLA" and e["G-PHPVER"] == "FALLA" and e["G-PUBLIC"] == "FALLA" and e["G-COMPOSER"] == "FALLA" and e["G-APPDEBUG"] == "FALLA"
    assert "C2" not in d["datos"]["marcas_sugeridas"]
    det = [c["detalle"] for c in d["datos"]["comprobaciones"] if c["id"] == "G-MIGRA"][0]
    assert "002_b.php" in det


def test_golive_laravel_php_hosting_distinto(tmp_path, capsys):
    p = laravel(tmp_path / "lv")
    cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--php", "8.1", "--proyecto", p)
    assert estados(d["datos"])["G-PHPVER"] == "FALLA"


def test_golive_laravel_sin_php_no_probado(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(nc.shutil, "which", lambda n: None)
    cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--proyecto", laravel(tmp_path / "lv"))
    assert estados(d["datos"])["G-PHPLINT"] == "NO PROBADO" and d["datos"]["resultado"] == "INCOMPLETO" and cod == 3


def test_golive_laravel_php_lint_detecta_error(tmp_path, capsys):
    if not PHP:
        pytest.skip("php no está en el PATH")
    p = laravel(tmp_path / "lv", **{"app/Roto.php": "<?php\nclass {\n"})
    cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--proyecto", p)
    assert estados(d["datos"])["G-PHPLINT"] == "FALLA"


def _lint_falso(monkeypatch):
    """php falso: registra los archivos que se revisarían y da OK; no depende de que haya php instalado."""
    vistos = []
    real = subprocess.run

    def falso(args, *a, **k):
        if args and args[0] == "php-falso":
            vistos.append(Path(args[-1]).as_posix())
            return subprocess.CompletedProcess(args, 0, b"", b"")
        return real(args, *a, **k)
    monkeypatch.setattr(nc.shutil, "which", lambda n: "php-falso" if n == "php" else None)
    monkeypatch.setattr(nc.subprocess, "run", falso)
    return vistos


def test_phplint_cero_archivos_no_probado(tmp_path, monkeypatch):
    _lint_falso(monkeypatch)
    p = escribe(tmp_path / "lv", {"composer.json": json.dumps({"require": {"php": "^8.2"}})})
    c = {x["id"]: x for x in nc.checks_laravel(p, "8.3")}["G-PHPLINT"]
    assert c["estado"] == "NO PROBADO" and "ningún archivo PHP" in c["detalle"]


def test_phplint_cuenta_public_bootstrap_y_artisan(tmp_path, monkeypatch):
    vistos = _lint_falso(monkeypatch)
    p = escribe(tmp_path / "lv", {"composer.json": "{}", "artisan": "#!/usr/bin/env php\n<?php\n", "public/index.php": "<?php",
                                  "public/sub/x.php": "<?php", "bootstrap/app.php": "<?php", "bootstrap/cache/packages.php": "<?php"})
    c = {x["id"]: x for x in nc.checks_laravel(p, "8.3")}["G-PHPLINT"]
    assert c["estado"] == "OK" and "4 archivo(s)" in c["detalle"]
    nombres = {x.rsplit("lv/", 1)[1] for x in vistos}
    assert nombres == {"artisan", "public/index.php", "public/sub/x.php", "bootstrap/app.php"}


def test_paquete_plesk_excluye_source_maps_y_check_los_detecta(tmp_path, capsys):
    p = laravel_sucio(tmp_path / "lv")
    escribe(p, {"public/app.js": "x", "public/app.js.map": "{}", "public/css/a.css.MAP": "{}"})
    salida = tmp_path / "salida"
    cod, d = runj(capsys, "paquete-plesk", "--version", "v3", "--salida", salida, "--proyecto", p)
    assert cod == 0, d
    z = salida / "release_v3.zip"
    with zipfile.ZipFile(z) as zf:
        n = zf.namelist()
    assert "releases/v3/public/app.js" in n and not [x for x in n if x.lower().endswith(".map")]
    assert nc.check_paquete(z)["estado"] == "OK"
    malo = zip_de(tmp_path / "map.zip", {"releases/v3/vendor/autoload.php": "x", "releases/v3/public/app.js.map": "{}",
                                         "releases/v3/database/database.sqlite": "x"})
    c = nc.check_paquete(malo)
    assert c["estado"] == "FALLA" and "app.js.map" in c["detalle"] and "database.sqlite" in c["detalle"]


def zip_de(ruta: Path, ficheros: dict) -> Path:
    with zipfile.ZipFile(ruta, "w") as z:
        for k, v in ficheros.items():
            z.writestr(k, v)
    return ruta


def test_golive_laravel_paquete(tmp_path, capsys):
    p = laravel(tmp_path / "lv")
    bueno = zip_de(tmp_path / "ok.zip", {"releases/v1/vendor/autoload.php": "x", "releases/v1/public/index.php": "x"})
    malo = zip_de(tmp_path / "mal.zip", {"vendor/autoload.php": "x", ".env": "A=1", "storage/logs/laravel.log": "x", "tests/T.php": "x"})
    sin = zip_de(tmp_path / "sin.zip", {"public/index.php": "x"})
    for z, esperado in ((bueno, "OK"), (malo, "FALLA"), (sin, "FALLA")):
        cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--paquete", z, "--proyecto", p)
        assert estados(d["datos"])["G-PAQUETE"] == esperado
    cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--paquete", malo, "--proyecto", p)
    det = [c["detalle"] for c in d["datos"]["comprobaciones"] if c["id"] == "G-PAQUETE"][0]
    assert ".env" in det and "tests/T.php" in det and "laravel.log" in det


def flet(base: Path, **extra) -> Path:
    restauracion_ok()
    f = dict(COMUN)
    f.update({"pyproject.toml": '[project]\nname="app"\nversion="1.0.0"\ndependencies=["flet==0.28.3"]\n',
              "main.py": "import flet as ft\ndef main(page): pass\nft.app(target=main)\n", "assets/icon.png": b"png"})
    f.update(extra)
    return escribe(base, f)


def test_golive_flet_ok_y_falla(tmp_path, capsys):
    cod, d = runj(capsys, "golive", "--perfil", "flet", "--proyecto", flet(tmp_path / "f"))
    assert cod == 0, estados(d["datos"])
    p = flet(tmp_path / "g", **{"pyproject.toml": '[project]\nname="a"\ndependencies=["flet>=0.2"]\n', "main.py": "print(1)"})
    shutil.rmtree(p / "assets")
    cod, d = runj(capsys, "golive", "--perfil", "flet", "--proyecto", p)
    e = estados(d["datos"])
    assert cod == 1 and e["G-FLET-DEP"] == e["G-FLET-MAIN"] == e["G-FLET-VERSION"] == e["G-FLET-ICONO"] == "FALLA"


def test_golive_flet_main_desde_tool_flet(tmp_path, capsys):
    p = flet(tmp_path / "f", **{"pyproject.toml": '[project]\nversion="1"\ndependencies=["flet==0.28.3"]\n[tool.flet.app]\npath="src"\n',
                                "src/main.py": "import flet as ft\nft.run(main)\n"})
    (p / "main.py").unlink()
    cod, d = runj(capsys, "golive", "--perfil", "flet", "--proyecto", p)
    assert estados(d["datos"])["G-FLET-MAIN"] == "OK"


class Resp:
    def __init__(self, status=200, headers=None, body=b""):
        self.status, self.headers, self._b = status, headers or {}, body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        return self._b


def red(mapa):
    def abrir(req, timeout=0):
        r = mapa[req.full_url]
        if isinstance(r, Exception):
            raise r
        return r
    return abrir


def cert_en(dias):
    def obtener(host, puerto):
        return {"notAfter": datetime.fromtimestamp(AHORA.timestamp() + dias * 86400, tz=timezone.utc).strftime("%b %d %H:%M:%S %Y GMT")}
    return obtener


CAB_OK = {"Strict-Transport-Security": "max-age=1", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'self'"}


def test_golive_url_ok(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, CAB_OK), "http://x.test/": Resp(301, {"Location": "https://x.test/"})}))
    monkeypatch.setitem(nc.INY, "cert", cert_en(60))
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--url", "https://x.test/", "--proyecto", estatica(tmp_path / "w"))
    e = estados(d["datos"])
    assert cod == 0, e
    assert e["G-HTTP"] == e["G-TLS"] == e["G-CABECERAS"] == e["G-HTTPS"] == "OK"


def test_golive_url_falla(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, {}), "http://x.test/": Resp(200, {})}))
    monkeypatch.setitem(nc.INY, "cert", cert_en(3))
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--url", "https://x.test/", "--proyecto", estatica(tmp_path / "w"))
    e = estados(d["datos"])
    assert cod == 1 and e["G-CABECERAS"] == "FALLA" and e["G-HTTPS"] == "FALLA" and e["G-TLS"] == "FALLA" and e["G-HTTP"] == "OK"
    assert "C4" not in d["datos"]["marcas_sugeridas"]


def test_golive_redireccion_via_httperror(tmp_path, capsys, monkeypatch):
    err = urllib.error.HTTPError("http://x.test/", 301, "mv", {"Location": "https://x.test/"}, None)
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, CAB_OK), "http://x.test/": err}))
    monkeypatch.setitem(nc.INY, "cert", cert_en(60))
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--url", "https://x.test/", "--proyecto", estatica(tmp_path / "w"))
    assert estados(d["datos"])["G-HTTPS"] == "OK"


def test_golive_sin_red_no_probado(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(np_, "_hay_red", lambda h: False)
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": urllib.error.URLError("caido"), "http://x.test/": urllib.error.URLError("caido")}))
    monkeypatch.setitem(nc.INY, "cert", lambda h, p: (_ for _ in ()).throw(OSError("sin red")))
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--url", "https://x.test/", "--proyecto", estatica(tmp_path / "w"))
    e = estados(d["datos"])
    assert e["G-HTTP"] == "NO PROBADO" and e["G-CABECERAS"] == "NO PROBADO" and d["datos"]["resultado"] == "INCOMPLETO" and cod == 3


def test_golive_uso(tmp_path, capsys):
    cod, out = run(capsys, "golive", "--perfil", "estatica", "--paquete", tmp_path / "no.zip", "--proyecto", tmp_path)
    assert cod == 2


# ------------------------------------------------------------------------------------------------ vigilar
def cfg_vig(tmp_path, **extra):
    c = {"urls": [{"url": "https://x.test/", "debe_contener": "bienvenida", "max_ms": 5000}], "tls_dias": 21}
    c.update(extra)
    p = tmp_path / "vigilancia.json"
    p.write_text(json.dumps(c), encoding="utf-8")
    return p


def test_vigilar_ok_con_historial(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, {}, b"<p>bienvenida</p>")}))
    monkeypatch.setitem(nc.INY, "cert", cert_en(45))
    cfg = cfg_vig(tmp_path)
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path)
    assert cod == 0 and d["datos"]["resultado"] == "OK"
    h = nc._leer_jsonl(tmp_path / "_prod" / "vigilancia_historial.jsonl")
    assert len(h) == 1 and h[0]["resultados"] == {"url:https://x.test/": "OK", "tls:x.test": "OK"} and "caduca en 45" in h[0]["detalles"]["tls:x.test"]
    run(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path)
    assert len(nc._leer_jsonl(tmp_path / "_prod" / "vigilancia_historial.jsonl")) == 2
    run(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--sin-historial")
    assert len(nc._leer_jsonl(tmp_path / "_prod" / "vigilancia_historial.jsonl")) == 2


def test_vigilar_http_y_texto_y_tls(tmp_path, capsys, monkeypatch):
    cfg = cfg_vig(tmp_path)
    monkeypatch.setitem(nc.INY, "cert", cert_en(5))
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, {}, b"otra cosa")}))
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path)
    e = {c["check"]: c["estado"] for c in d["datos"]["comprobaciones"]}
    assert cod == 1 and e["url:https://x.test/"] == "FALLA" and e["tls:x.test"] == "FALLA"
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": urllib.error.HTTPError("u", 503, "x", {}, None)}))
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path)
    assert "503" in d["datos"]["comprobaciones"][0]["detalle"]


def test_vigilar_dominio_rdap(tmp_path, capsys, monkeypatch):
    def rdap(dias):
        f = (AHORA + timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return Resp(200, {}, json.dumps({"events": [{"eventAction": "registration", "eventDate": "2000-01-01T00:00:00Z"},
                                                    {"eventAction": "expiration", "eventDate": f}]}).encode())
    cfg = cfg_vig(tmp_path, dominios=[{"dominio": "x.es", "dias_aviso": 30}])
    base = {"https://x.test/": Resp(200, {}, b"bienvenida")}
    monkeypatch.setitem(nc.INY, "cert", cert_en(45))
    for dias, esperado in ((200, "OK"), (10, "FALLA"), (-3, "FALLA")):
        monkeypatch.setitem(nc.INY, "abrir", red({**base, "https://rdap.org/domain/x.es": rdap(dias)}))
        cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--sin-historial")
        assert {c["check"]: c["estado"] for c in d["datos"]["comprobaciones"]}["dominio:x.es"] == esperado
    monkeypatch.setitem(nc.INY, "abrir", red({**base, "https://rdap.org/domain/x.es": urllib.error.URLError("sin red")}))
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--sin-historial")
    assert {c["check"]: c["estado"] for c in d["datos"]["comprobaciones"]}["dominio:x.es"] == "NO PROBADO" and cod == 3


def test_vigilar_disco_copias_latido_logs(tmp_path, capsys, monkeypatch):
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, {}, b"bienvenida")}))
    monkeypatch.setitem(nc.INY, "cert", cert_en(45))
    copias = tmp_path / "copias"
    copias.mkdir()
    vieja = copias / "db_1.sql.gz"
    vieja.write_bytes(b"x" * 2000)
    ts = AHORA.timestamp() - 40 * 3600
    os.utime(vieja, (ts, ts))
    latido = tmp_path / "ok.txt"
    latido.write_text("1")
    os.utime(latido, (AHORA.timestamp() - 2 * 3600,) * 2)
    log = tmp_path / "access.log"
    log.write_text('1.2.3.4 - - [19/Dec/2026:10:00:00 +0000] "GET / HTTP/1.1" 200 5 "-" "Mozilla"\n')
    cfg = cfg_vig(tmp_path, disco=[{"ruta": str(tmp_path), "min_libre_pct": 0}], copias=[{"carpeta": str(copias), "patron": "*.sql.gz*", "max_horas": 26, "min_bytes": 1024}],
                  latido={"archivo": str(latido), "max_horas": 26}, logs={"rutas": [str(log)]})
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--sin-historial")
    e = {c["check"]: c["estado"] for c in d["datos"]["comprobaciones"]}
    assert e[f"disco:{tmp_path}"] == "OK" and e[f"copias:{copias}"] == "FALLA" and e["latido"] == "OK" and e["logs"] == "OK" and cod == 1
    nueva = copias / "db_2.sql.gz"
    nueva.write_bytes(b"x" * 2000)
    os.utime(nueva, (AHORA.timestamp() - 3600,) * 2)
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--sin-historial")
    assert {c["check"]: c["estado"] for c in d["datos"]["comprobaciones"]}[f"copias:{copias}"] == "OK" and cod == 0
    os.utime(latido, (AHORA.timestamp() - 30 * 3600,) * 2)
    nueva.write_bytes(b"x")
    os.utime(nueva, (AHORA.timestamp() - 3600,) * 2)
    cfg = cfg_vig(tmp_path, disco=[{"ruta": str(tmp_path), "min_libre_pct": 101}], copias=[{"carpeta": str(copias), "patron": "db_2*", "min_bytes": 1024}],
                  latido={"archivo": str(latido), "max_horas": 26})
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--sin-historial")
    e = {c["check"]: c["estado"] for c in d["datos"]["comprobaciones"]}
    assert e[f"disco:{tmp_path}"] == "FALLA" and e["latido"] == "FALLA" and e[f"copias:{copias}"] == "FALLA"


def test_vigilar_estado_url_y_alerta(tmp_path, capsys, monkeypatch, entorno):
    estado = {"disco_libre_pct": 5, "ultima_copia": (AHORA - timedelta(hours=60)).isoformat()}
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, {}, b"bienvenida"), "https://x.test/estado.json": Resp(200, {}, json.dumps(estado).encode())}))
    monkeypatch.setitem(nc.INY, "cert", cert_en(45))
    cfg = cfg_vig(tmp_path, estado_url="https://x.test/estado.json")
    cod, d = runj(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--alertar", "--sin-historial")
    e = {c["check"]: c["estado"] for c in d["datos"]["comprobaciones"]}
    assert e["estado_url:disco"] == "FALLA" and e["estado_url:copia"] == "FALLA"
    assert len(entorno) == 1 and "vigilancia en FALLA" in entorno[0]
    entorno.clear()
    monkeypatch.setitem(nc.INY, "abrir", red({"https://x.test/": Resp(200, {}, b"bienvenida")}))  # sin alertas si va bien
    cfg = cfg_vig(tmp_path)
    run(capsys, "vigilar", "--config", cfg, "--proyecto", tmp_path, "--alertar", "--sin-historial")
    assert entorno == []


def test_vigilar_sin_config(tmp_path, capsys):
    cod, out = run(capsys, "vigilar", "--proyecto", tmp_path)
    assert cod == 2


# ------------------------------------------------------------------------------------------------ restaurar-prueba
def zip_bytes(ficheros: dict) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in ficheros.items():
            z.writestr(k, v)
    return b.getvalue()


def test_restaurar_estatica_ok_y_humo(tmp_path, capsys):
    z = zip_de(tmp_path / "copia.zip", {"index.html": "<h1>hola Nova</h1>", "contacto/index.html": "contacto"})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--humo", "/,/contacto/", "--debe-contener", "o", "--proyecto", tmp_path)
    assert cod == 0, out
    assert "RESTAURACION: OK" in out
    h = nc._leer_jsonl(tmp_path / "_prod" / "restauraciones.jsonl")
    assert h[-1]["resultado"] == "OK" and h[-1]["archivos"] == 2 and "segundos" in h[-1] and "bytes" in h[-1] and h[-1]["perfil"] == "estatica"
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--humo", "/,/no-existe", "--proyecto", tmp_path)
    assert cod == 1 and "HTTP 404" in out
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--debe-contener", "TEXTO-AUSENTE", "--proyecto", tmp_path)
    assert cod == 1 and "falta el texto" in out


def test_restaurar_docroot_y_temporal_borrado(tmp_path, capsys, monkeypatch):
    creados = []
    orig = tempfile.mkdtemp
    monkeypatch.setattr(nc.tempfile, "mkdtemp", lambda *a, **k: creados.append(orig(*a, **k)) or creados[-1])
    z = zip_de(tmp_path / "c.zip", {"sitio/index.html": "ok"})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--docroot", "sitio", "--proyecto", tmp_path)
    assert cod == 0 and creados and not Path(creados[0]).exists()
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--docroot", "nada", "--proyecto", tmp_path)
    assert cod == 1


def test_restaurar_sha256(tmp_path, capsys):
    z = zip_de(tmp_path / "c.zip", {"index.html": "ok"})
    Path(str(z) + ".sha256").write_text(f"{nc._sha256(z)}  c.zip\n")
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--proyecto", tmp_path)
    assert cod == 0 and "SHA256 coincide" in out
    Path(str(z) + ".sha256").write_text("0" * 64 + "  c.zip\n")
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--proyecto", tmp_path)
    assert cod == 1 and "NO coincide" in out


def test_restaurar_rechaza_traversal_zip(tmp_path, capsys):
    nombre = f"nova_evil_{uuid.uuid4().hex}.txt"
    objetivos = [Path(tempfile.gettempdir()) / nombre, tmp_path / nombre]
    for entrada in (f"../{nombre}", f"../../{nombre}", f"/{nombre}", f"..\\{nombre}", f"C:/{nombre}", f"a/../../{nombre}"):
        z = zip_de(tmp_path / "mal.zip", {"index.html": "ok", entrada: "pwn"})
        cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--proyecto", tmp_path)
        assert cod == 1 and "extracción rechazada" in out, (entrada, out)
    assert not any(o.exists() for o in objetivos) and not Path(f"C:/{nombre}").exists()


def test_restaurar_rechaza_enlace_zip(tmp_path, capsys):
    z = tmp_path / "ln.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zi = zipfile.ZipInfo("enlace")
        zi.external_attr = 0o120777 << 16
        zf.writestr(zi, "../../secreto")
        zf.writestr("index.html", "ok")
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--proyecto", tmp_path)
    assert cod == 1 and "enlace" in out


def test_restaurar_tar_gz_ok_y_malicioso(tmp_path, capsys):
    def tar(ruta, miembros):
        with tarfile.open(ruta, "w:gz") as t:
            for nom, dat in miembros.items():
                ti = tarfile.TarInfo(nom)
                ti.size = len(dat)
                t.addfile(ti, io.BytesIO(dat))
    tar(tmp_path / "ok.tar.gz", {"index.html": b"hola"})
    cod, out = run(capsys, "restaurar-prueba", "--copia", tmp_path / "ok.tar.gz", "--proyecto", tmp_path)
    assert cod == 0, out
    nombre = f"nova_evil_{uuid.uuid4().hex}.txt"
    tar(tmp_path / "mal.tgz", {"index.html": b"hola", f"../{nombre}": b"pwn"})
    cod, out = run(capsys, "restaurar-prueba", "--copia", tmp_path / "mal.tgz", "--proyecto", tmp_path)
    assert cod == 1 and "extracción rechazada" in out and not (Path(tempfile.gettempdir()) / nombre).exists()
    ln = tmp_path / "ln.tgz"
    with tarfile.open(ln, "w:gz") as t:
        ti = tarfile.TarInfo("x")
        ti.type, ti.linkname = tarfile.SYMTYPE, "../../etc"
        t.addfile(ti)
    cod, out = run(capsys, "restaurar-prueba", "--copia", ln, "--proyecto", tmp_path)
    assert cod == 1 and "enlace" in out


def test_restaurar_archivo_corrupto_no_zip(tmp_path, capsys):
    f = tmp_path / "roto.zip"
    f.write_bytes(b"esto no es un zip")
    cod, out = run(capsys, "restaurar-prueba", "--copia", f, "--proyecto", tmp_path)
    assert cod == 1 and "no se pudo abrir" in out


def test_restaurar_manifiesto(tmp_path, capsys):
    import hashlib
    cont = b"contenido"
    bien = f"{hashlib.sha256(cont).hexdigest()}  index.html\n"
    z = zip_de(tmp_path / "ok.zip", {"MANIFIESTO.sha256": bien, "index.html": cont})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--proyecto", tmp_path)
    assert cod == 0 and "MANIFIESTO.sha256 correcto (1 archivos)" in out
    z = zip_de(tmp_path / "mal.zip", {"MANIFIESTO.sha256": f"{'a' * 64}  index.html\n", "index.html": cont})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--proyecto", tmp_path)
    assert cod == 1 and "SHA256 distinto" in out
    z = zip_de(tmp_path / "falta.zip", {"MANIFIESTO.sha256": bien + f"{'b' * 64}  falta.txt\n", "index.html": cont})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--proyecto", tmp_path)
    assert cod == 1 and "falta" in out


def test_restaurar_copia_que_encoge(tmp_path, capsys):
    grande = zip_de(tmp_path / "grande.zip", {"index.html": "ok", **{f"a{i}.txt": "x" * 100 for i in range(10)}})
    cod, out = run(capsys, "restaurar-prueba", "--copia", grande, "--proyecto", tmp_path)
    assert cod == 0
    pequena = zip_de(tmp_path / "peq.zip", {"index.html": "ok", "a0.txt": "x"})
    cod, out = run(capsys, "restaurar-prueba", "--copia", pequena, "--proyecto", tmp_path)
    assert cod == 1 and "la copia encoge" in out
    parecida = zip_de(tmp_path / "par.zip", {"index.html": "ok", **{f"a{i}.txt": "x" * 100 for i in range(9)}})
    cod, out = run(capsys, "restaurar-prueba", "--copia", parecida, "--proyecto", tmp_path)
    assert cod == 0  # cae menos del 20 %


def crea_sqlite(ruta: Path, filas=2):
    con = sqlite3.connect(ruta)
    con.execute("CREATE TABLE usuarios (id INTEGER PRIMARY KEY, nombre TEXT)")
    for i in range(filas):
        con.execute("INSERT INTO usuarios (nombre) VALUES (?)", (f"u{i}",))
    con.commit()
    con.close()
    return ruta


def test_restaurar_sqlite_suelto_y_control(tmp_path, capsys):
    db = crea_sqlite(tmp_path / "app.sqlite")
    cod, out = run(capsys, "restaurar-prueba", "--copia", db, "--control", "SELECT * FROM usuarios WHERE id=1", "--proyecto", tmp_path)
    assert cod == 0 and "usuarios=2" in out and "control: 1 fila" in out
    cod, out = run(capsys, "restaurar-prueba", "--copia", db, "--control", "SELECT * FROM usuarios WHERE id=99", "--proyecto", tmp_path)
    assert cod == 1 and "el control no devolvió filas" in out
    vacia = tmp_path / "vacia.db"
    sqlite3.connect(vacia).close()
    cod, out = run(capsys, "restaurar-prueba", "--copia", vacia, "--proyecto", tmp_path)
    assert cod == 1 and "no tiene tablas" in out
    corrupta = tmp_path / "corrupta.sqlite"
    corrupta.write_bytes(b"SQLite format 3\x00" + b"\xff" * 4000)
    cod, out = run(capsys, "restaurar-prueba", "--copia", corrupta, "--proyecto", tmp_path)
    assert cod == 1


def test_restaurar_sqlite_en_zip(tmp_path, capsys):
    db = crea_sqlite(tmp_path / "src.sqlite", 3)
    z = zip_de(tmp_path / "c.zip", {"data/app.sqlite": db.read_bytes()})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--sqlite", "data/app.sqlite", "--proyecto", tmp_path)
    assert cod == 0 and "usuarios=3" in out
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--sqlite", "data/otra.sqlite", "--proyecto", tmp_path)
    assert cod == 1
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--sqlite", "../fuera.sqlite", "--proyecto", tmp_path)
    assert cod == 1 and "no válido" in out


DUMP = "-- MySQL dump\nCREATE TABLE a (id int);\nINSERT INTO a VALUES (1);\nINSERT INTO a VALUES (2);\n-- Dump completed on 2026-12-18\n"


def test_restaurar_sql_sin_docker_no_probado_con_parcial(tmp_path, capsys):
    f = tmp_path / "db.sql"
    f.write_text(DUMP)
    cod, out = run(capsys, "restaurar-prueba", "--copia", f, "--proyecto", tmp_path)
    assert cod == 3 and "RESTAURACION: NO PROBADO" in out
    assert "termina en «-- Dump completed»" in out and "1 CREATE TABLE, 2 INSERT" in out and "NO sustituye" in out
    g = tmp_path / "db.sql.gz"
    g.write_bytes(gzip.compress(DUMP.replace("-- Dump completed on 2026-12-18\n", "").encode()))
    cod, out = run(capsys, "restaurar-prueba", "--copia", g, "--proyecto", tmp_path)
    assert cod == 3 and "SIN «-- Dump completed»" in out
    h = nc._leer_jsonl(tmp_path / "_prod" / "restauraciones.jsonl")
    assert h[-1]["resultado"] == "NO PROBADO"


def test_restaurar_sql_con_docker_simulado_delegado(tmp_path, capsys, monkeypatch):
    llamadas = []
    monkeypatch.setattr(np_, "verificar_backup", lambda volcado, motor, **k: llamadas.append((volcado.name, motor)) or ("OK", ["Volcado: x", "BACKUP: OK"], {}))
    f = tmp_path / "db.sql"
    f.write_text(DUMP)
    cod, out = run(capsys, "restaurar-prueba", "--copia", f, "--proyecto", tmp_path)
    assert cod == 0 and llamadas == [("db.sql", "mariadb")] and "RESTAURACION: OK" in out


def test_restaurar_sql_usa_la_version_de_produccion(tmp_path, capsys, monkeypatch):
    vistas = []
    monkeypatch.setattr(np_, "verificar_backup", lambda volcado, motor, version=None, descargar=True, **k: vistas.append((version, descargar)) or ("OK", ["BACKUP: OK"], {}))
    f = tmp_path / "db.sql"
    f.write_text(DUMP)
    cfg = {}
    monkeypatch.setattr(np_, "leer_config", lambda raiz: cfg)
    run(capsys, "restaurar-prueba", "--copia", f, "--proyecto", tmp_path)
    cfg["backup"] = {"version": "10.3.39"}
    run(capsys, "restaurar-prueba", "--copia", f, "--proyecto", tmp_path)
    run(capsys, "restaurar-prueba", "--copia", f, "--version", "11.4", "--proyecto", tmp_path)
    cfg["backup"] = {"motor": "postgres", "version": "16"}  # la versión de otro motor no vale para un .sql de MariaDB
    run(capsys, "restaurar-prueba", "--copia", f, "--proyecto", tmp_path)
    assert vistas == [(None, False), ("10.3.39", False), ("11.4", False), (None, False)]  # nunca descarga sola


def test_restaurar_uso(tmp_path, capsys):
    assert run(capsys, "restaurar-prueba", "--copia", tmp_path / "no.zip", "--proyecto", tmp_path)[0] == 2
    f = tmp_path / "x.txt"
    f.write_text("x")
    assert run(capsys, "restaurar-prueba", "--copia", f, "--proyecto", tmp_path)[0] == 2


@solo_php
def test_restaurar_php_real(tmp_path, capsys):
    z = zip_de(tmp_path / "c.zip", {"public/index.php": '<?php echo "hola desde php " . (1+1);'})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--perfil", "php", "--docroot", "public", "--debe-contener", "hola desde php 2", "--proyecto", tmp_path)
    assert cod == 0, out
    z = zip_de(tmp_path / "c2.zip", {"public/index.php": '<?php http_response_code(500);'})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--perfil", "php", "--docroot", "public", "--proyecto", tmp_path)
    assert cod == 1 and "HTTP 500" in out


def test_restaurar_php_sin_php_no_probado(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(nc.shutil, "which", lambda n: None)
    z = zip_de(tmp_path / "c.zip", {"index.php": "<?php echo 1;"})
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--perfil", "php", "--proyecto", tmp_path)
    assert cod == 3 and "php no está en el PATH" in out


# ------------------------------------------------------------------------------------------------ dependencias
def mant(tmp_path, **extra):
    d = {"cliente": "C", "nivel": "basico", "revisiones": {"seguridad": "2026-12-15", "menores": "2026-12-10", "mayores": "2026-11-01", "stack": "2026-10-01"}}
    d.update(extra)
    p = tmp_path / "mantenimiento.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    return tmp_path


def items(d):
    return {i["clave"]: i["estado"] for i in d["datos"]["items"]}


def test_dependencias_calendario(tmp_path, capsys):
    p = mant(tmp_path, revisiones={"seguridad": "2026-12-01", "menores": "2026-11-25", "mayores": "2026-10-01", "stack": "2026-12-18"})
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", p)
    i = items(d)
    assert i["revision:seguridad"] == "FALLA" and i["revision:menores"] == "AVISO" and i["revision:mayores"] == "OK" and i["revision:stack"] == "OK"
    assert cod == 1
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-07", "--proyecto", p)
    assert items(d)["revision:seguridad"] == "AVISO"  # toca el 8/12: faltan 1 día
    # sin fecha registrada -> NO PROBADO
    p2 = mant(tmp_path / "otro" if (tmp_path / "otro").mkdir() is None else tmp_path, revisiones={})
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", p2)
    assert items(d)["revision:seguridad"] == "NO PROBADO"


def test_dependencias_stack_eol(tmp_path, capsys):
    mant(tmp_path, stack={"php": "8.1", "mariadb": "10.6", "node": "24", "laravel": "11", "python": "3.12.4", "cobol": "1"})
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    i = items(d)
    assert i["stack:php"] == "FALLA" and i["stack:mariadb"] == "FALLA" and i["stack:laravel"] == "FALLA"
    assert i["stack:node"] == "OK" and i["stack:python"] == "OK" and i["stack:cobol"] == "NO PROBADO"
    mant(tmp_path, stack={"php": "8.2"})
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert items(d)["stack:php"] == "AVISO"  # 12 días < 90


def test_dependencias_detecta_archivos_y_gana_el_json(tmp_path, capsys):
    mant(tmp_path)
    escribe(tmp_path, {"composer.json": json.dumps({"require": {"php": "^8.1", "laravel/framework": "^10.0"}}),
                       "pyproject.toml": '[project]\nrequires-python=">=3.10"\n', "package.json": '{"engines": {"node": ">=20"}}'})
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    i = items(d)
    assert i["stack:php"] == "FALLA" and i["stack:laravel"] == "FALLA" and i["stack:python"] == "FALLA" and i["stack:node"] == "FALLA"
    mant(tmp_path, stack={"php": "8.4"})
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert items(d)["stack:php"] == "OK"


def test_dependencias_enganche_t98(tmp_path, capsys, monkeypatch):
    mant(tmp_path)
    cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert "C9 auditoría: NO PROBADO: enganche T-98 sin instalar" in out and cod == 3
    script = tmp_path.parent / f"aud_{uuid.uuid4().hex}.py"
    script.write_text("import sys,json\nprint(json.dumps({'codigo':0,'mensajes':['0 vulnerabilidades','AUDITORIA: OK']}))\nsys.exit(0)\n")
    monkeypatch.setattr(nc, "AUDITOR_DEPENDENCIAS", [str(script)])
    cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert "C9 auditoría: OK (código 0)" in out and "AUDITORIA: OK" in out and "DEPENDENCIAS: OK" in out and cod == 0
    script.write_text("import sys\nsys.exit(1)\n")
    cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert "C9 auditoría: FALLA" in out and cod == 1
    script.write_text("import sys\nsys.exit(7)\n")
    cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert "NO PROBADO" in out and cod == 3


def test_dependencias_auditor_en_mantenimiento(tmp_path, capsys):
    nombre = f"_aud_test_{uuid.uuid4().hex}.py"
    script = nc.AQUI / nombre
    script.write_text("import sys\nsys.exit(0)\n")
    try:
        mant(tmp_path, auditor=nombre)
        cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
        assert "C9 auditoría: OK" in out
    finally:
        script.unlink()


def test_dependencias_auditor_fuera_de_nova_core_no_se_ejecuta(tmp_path, capsys):
    marca = tmp_path / "ejecutado.txt"
    script = tmp_path.parent / f"aud3_{uuid.uuid4().hex}.py"
    script.write_text(f"open(r'{marca}', 'w').write('x')\n")
    mant(tmp_path, auditor=f'"{sys.executable}" "{script}"')
    cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert "debe ser un .py dentro de nova_core" in out and not marca.exists()
    mant(tmp_path, auditor=str(script))
    cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert "debe ser un .py dentro de nova_core" in out and not marca.exists()


def test_dependencias_registrar(tmp_path, capsys):
    mant(tmp_path, cliente="Z", revisiones={"seguridad": "2026-01-01"})
    cod, out = run(capsys, "dependencias", "--hoy", "2026-12-19", "--registrar", "seguridad", "--proyecto", tmp_path)
    d = json.loads((tmp_path / "mantenimiento.json").read_text(encoding="utf-8"))
    assert d["revisiones"]["seguridad"] == "2026-12-19" and d["cliente"] == "Z" and "Registrada la revisión de seguridad" in out
    # sin mantenimiento.json lo crea
    vacio = tmp_path / "nuevo"
    vacio.mkdir()
    run(capsys, "dependencias", "--hoy", "2026-12-19", "--registrar", "stack", "--proyecto", vacio)
    assert json.loads((vacio / "mantenimiento.json").read_text())["revisiones"]["stack"] == "2026-12-19"


def test_dependencias_hoy_invalido(tmp_path, capsys):
    assert run(capsys, "dependencias", "--hoy", "ayer", "--proyecto", tmp_path)[0] == 2


# ------------------------------------------------------------------------------------------------ incidentes, postmortem e informe
def incidente(tmp_path, id_="INC-20261105-1000", sev=2, apertura="2026-11-05T10:00:00", nota="2026-11-05T10:30:00", cierre="2026-11-05T12:00:00", notas=True):
    crono = [{"hora": apertura, "evento": "apertura", "texto": "Incidente abierto"}]
    if notas:
        crono.append({"hora": nota, "evento": "nota", "texto": "Reiniciado el servicio"})
    if cierre:
        crono.append({"hora": cierre, "evento": "cierre", "texto": "Resuelto"})
    j = {"id": id_, "titulo": "Web caída", "sev": sev, "estado": "cerrado" if cierre else "abierto", "datos_personales": False, "apertura": apertura,
         "rgpd_limite": None, "cronologia": crono, "recordatorios": [], "cierre": cierre, "resumen": "Disco lleno"}
    ruta = tmp_path / "_prod" / "incidentes" / f"{id_}.json"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(j), encoding="utf-8")
    return ruta


def test_postmortem_guion(tmp_path, capsys):
    ruta = incidente(tmp_path)
    cod, d = runj(capsys, "postmortem-guion", "--id", "INC-20261105-1000", "--proyecto", tmp_path)
    assert cod == 0
    g = json.loads((ruta.parent / "guion_postmortem_INC-20261105-1000.json").read_text(encoding="utf-8"))
    assert g["tipo"] == "postmortem" and "Web caída" in g["titulo"] and g["contexto"]
    assert all(x["fuente"] == str(ruta) for x in g["datos"])
    txt = " | ".join(x["dato"] for x in g["datos"])
    assert "SEV2" in txt and "Duración: 2 h" in txt and "primera respuesta: 30 min" in txt and "Reiniciado el servicio" in txt
    assert "python redactar.py nuevo --tipo postmortem --guion" in d["datos"]["comando"]


def test_postmortem_guion_sin_nota_ni_cierre_y_sin_incidente(tmp_path, capsys):
    assert runj(capsys, "postmortem-guion", "--proyecto", tmp_path)[0] == 2
    incidente(tmp_path, cierre=None, notas=False)
    cod, d = runj(capsys, "postmortem-guion", "--proyecto", tmp_path)
    txt = " | ".join(x["dato"] for x in d["datos"]["guion"]["datos"])
    assert cod == 0 and "sin dato (no hay ninguna nota" in txt and "sin dato (incidente sin cerrar)" in txt


def historial(tmp_path, entradas):
    ruta = tmp_path / "_prod" / "vigilancia_historial.jsonl"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(json.dumps(e) for e in entradas) + "\n", encoding="utf-8")


def test_informe_mensual_sin_datos(tmp_path, capsys):
    mant(tmp_path, nivel="basico")
    cod, d = runj(capsys, "informe-mensual", "--mes", "2026-11", "--proyecto", tmp_path)
    md = Path(d["datos"]["informe"]).read_text(encoding="utf-8")
    assert cod == 0 and md.count("Sin datos este mes") >= 5
    assert d["datos"]["disponibilidad_pct"] is None and d["datos"]["sla"] == "SIN DATOS"
    assert "99." not in md and "100" not in md
    g = json.loads(Path(d["datos"]["guion"]).read_text(encoding="utf-8"))
    assert g["tipo"] == "informe_mensual" and g["datos"] and all("fuente" in x for x in g["datos"])


def test_informe_mensual_con_datos_incumplido(tmp_path, capsys):
    sla = {"respuesta_horas": {"2": 8}, "resolucion_horas": {"2": 1}, "disponibilidad_pct": 99.5, "horas_incluidas": 2}
    mant(tmp_path, sla=sla, horas=[{"fecha": "2026-11-10", "horas": 1.5, "concepto": "parche"}, {"fecha": "2026-11-20", "horas": 1.5, "concepto": "ajuste"},
                                   {"fecha": "2026-10-20", "horas": 9, "concepto": "otro mes"}])
    ok = {"url:https://x.test/": "OK", "tls:x.test": "OK"}
    historial(tmp_path, [{"ts": f"2026-11-0{i}T10:00:00", "resultados": ok, "detalles": {"tls:x.test": "certificado válido, caduca en 40 días"}} for i in (1, 2, 3)]
              + [{"ts": "2026-11-04T10:00:00", "resultados": {"url:https://x.test/": "FALLA", "tls:x.test": "OK"}, "detalles": {"tls:x.test": "certificado válido, caduca en 40 días"}},
                 {"ts": "2026-10-04T10:00:00", "resultados": {"url:https://x.test/": "FALLA"}}])
    incidente(tmp_path)  # resolución 2 h > 1 h del SLA
    (tmp_path / "_prod" / "restauraciones.jsonl").write_text(json.dumps({"ts": "2026-11-15T09:00:00", "copia": "c.zip", "resultado": "OK", "segundos": 4.2}) + "\n")
    cod, d = runj(capsys, "informe-mensual", "--mes", "2026-11", "--proyecto", tmp_path)
    md = Path(d["datos"]["informe"]).read_text(encoding="utf-8")
    assert d["datos"]["disponibilidad_pct"] == 75.0 and d["datos"]["comprobaciones"] == 4
    assert "**75.00 %**" in md and "INCUMPLIDO" in md and d["datos"]["sla"] == "INCUMPLIDO"
    assert "caduca en 40 días" in md and "INC-20261105-1000" in md and "primera respuesta 30 min" in md
    assert "Horas consumidas: 3 de 2 incluidas (extra: 1 h)" in md and "otro mes" not in md
    assert "Restauraciones de prueba este mes: 1" in md and "OK en 4.2 s" in md
    assert "Sin datos este mes" not in md.split("## Disponibilidad")[1].split("## Seguridad")[0]
    g = json.loads(Path(d["datos"]["guion"]).read_text(encoding="utf-8"))
    assert any("75.00" in x["dato"] for x in g["datos"])


def test_informe_mensual_sla_cumplido(tmp_path, capsys):
    sla = {"respuesta_horas": {"2": 8}, "resolucion_horas": {"2": 24}, "disponibilidad_pct": 99.5, "horas_incluidas": 2}
    mant(tmp_path, sla=sla)
    historial(tmp_path, [{"ts": f"2026-11-{i:02d}T10:00:00", "resultados": {"url:https://x.test/": "OK"}} for i in range(1, 11)])
    incidente(tmp_path)
    cod, d = runj(capsys, "informe-mensual", "--mes", "2026-11", "--proyecto", tmp_path)
    md = Path(d["datos"]["informe"]).read_text(encoding="utf-8")
    assert d["datos"]["disponibilidad_pct"] == 100.0 and d["datos"]["sla"] == "CUMPLIDO" and "SLA CUMPLIDO (3/3" in md
    assert "Sin datos este mes (no hay registro de horas de soporte)" in md and "mantenimiento.json" not in md


def test_informe_mensual_sin_nombres_de_archivo_internos(tmp_path, capsys):
    mant(tmp_path, stack={"php": "8.1"}, auditor="../../fuera.py")
    (tmp_path / "composer.json").write_text(json.dumps({"require": {"php": "^8.2"}}), encoding="utf-8")
    cod, d = runj(capsys, "informe-mensual", "--mes", "2026-11", "--proyecto", tmp_path)
    md = Path(d["datos"]["informe"]).read_text(encoding="utf-8")
    g = Path(d["datos"]["guion"]).read_text(encoding="utf-8")
    assert "SIN SOPORTE" in md
    for n in ("mantenimiento.json", "vigilancia.json", "composer.json"):
        assert n not in md and n not in "".join(x["dato"] for x in json.loads(g)["datos"])
    cod, d = runj(capsys, "dependencias", "--hoy", "2026-12-19", "--proyecto", tmp_path)
    assert any("mantenimiento.json" in i["texto"] for i in d["datos"]["items"])  # la consola conserva el origen


def test_informe_mensual_mes_invalido_y_defecto(tmp_path, capsys):
    assert run(capsys, "informe-mensual", "--mes", "2026-13", "--proyecto", tmp_path)[0] == 2
    cod, d = runj(capsys, "informe-mensual", "--proyecto", tmp_path)
    assert d["datos"]["mes"] == "2026-12" and cod == 0


# ------------------------------------------------------------------------------------------------ paquete-plesk
def laravel_sucio(base: Path) -> Path:
    return laravel(base, **{".env": "APP_KEY=secreto", ".env.production": "APP_DEBUG=false", "storage/logs/laravel.log": "log",
                            "storage/framework/cache/data/x": "c", "storage/framework/sessions/s": "s", "storage/framework/views/v.php": "v",
                            "tests/FooTest.php": "<?php", "node_modules/pkg/index.js": "x", ".git/config": "x",
                            "database/database.sqlite": b"SQLite format 3\x00datos", "vendor/laravel/x.php": "<?php",
                            "resources/views/a.blade.php": "hola", "bootstrap/cache/.gitignore": "*"})


def test_paquete_plesk_contenido(tmp_path, capsys):
    p = laravel_sucio(tmp_path / "lv")
    salida = tmp_path / "salida"
    cod, d = runj(capsys, "paquete-plesk", "--version", "v1.0.0", "--salida", salida, "--proyecto", p)
    assert cod == 0, d
    z = salida / "release_v1.0.0.zip"
    assert z.is_file() and Path(str(z) + ".sha256").is_file()
    with zipfile.ZipFile(z) as zf:
        n = set(zf.namelist())
        base = "releases/v1.0.0/"
        assert all(x.startswith(base) for x in n)
        for debe in ("vendor/autoload.php", "public/index.php", "public/.htaccess", "VERSION.txt", "MANIFIESTO.sha256", "resources/views/a.blade.php",
                     "storage/logs/.gitkeep", "storage/framework/cache/.gitkeep", "storage/framework/sessions/.gitkeep", "storage/framework/views/.gitkeep", "composer.lock"):
            assert base + debe in n, debe
        for no in (".env", ".env.production", ".git/config", "node_modules/pkg/index.js", "tests/FooTest.php", "storage/logs/laravel.log",
                   "storage/framework/cache/data/x", "storage/framework/views/v.php", "database/database.sqlite"):
            assert base + no not in n, no
        assert base + "vendor/laravel/x.php" in n  # tests solo excluye el de la raíz, no el de vendor
        v = zf.read(base + "VERSION.txt").decode()
        assert "version: v1.0.0" in v and "commit:" in v and "fecha: 2026-12-19T10:00:00" in v
        man = zf.read(base + "MANIFIESTO.sha256").decode()
        assert "  public/index.php" in man and "MANIFIESTO.sha256" not in man
    assert nc._sha256(z) in Path(str(z) + ".sha256").read_text()
    assert any("Receta Plesk" in m for m in d["mensajes"]) and any("releases/v1.0.0/public" in m for m in d["mensajes"])


def test_paquete_plesk_falla_sin_vendor(tmp_path, capsys):
    p = laravel(tmp_path / "lv")
    (p / "vendor" / "autoload.php").unlink()
    salida = tmp_path / "salida"
    cod, d = runj(capsys, "paquete-plesk", "--version", "v1", "--salida", salida, "--proyecto", p)
    assert cod == 1 and not (salida / "release_v1.zip").exists()
    assert any("composer install --no-dev --optimize-autoloader" in m for m in d["mensajes"])


def test_paquete_plesk_falla_por_golive_y_por_claves(tmp_path, capsys):
    p = laravel(tmp_path / "lv", sin_down=True)
    cod, d = runj(capsys, "paquete-plesk", "--version", "v1", "--salida", tmp_path / "s", "--proyecto", p)
    assert cod == 1 and not (tmp_path / "s" / "release_v1.zip").exists()
    p = laravel(tmp_path / "lv2", **{"storage/app/clave.pem": "-----BEGIN"})
    cod, d = runj(capsys, "paquete-plesk", "--version", "v1", "--salida", tmp_path / "s2", "--proyecto", p)
    assert cod == 1 and any("clave.pem" in m for m in d["mensajes"])


def test_paquete_plesk_version_peligrosa(tmp_path, capsys):
    p = laravel(tmp_path / "lv")
    assert run(capsys, "paquete-plesk", "--version", "../x", "--proyecto", p)[0] == 2


@solo_php
def test_paquete_plesk_y_restaurar_prueba_php_real(tmp_path, capsys):
    p = laravel_sucio(tmp_path / "lv")
    salida = tmp_path / "salida"
    assert run(capsys, "paquete-plesk", "--version", "v2.0.0", "--salida", salida, "--proyecto", p)[0] == 0
    z = salida / "release_v2.0.0.zip"
    cod, out = run(capsys, "restaurar-prueba", "--copia", z, "--perfil", "php", "--docroot", "releases/v2.0.0/public",
                   "--debe-contener", "hola nova", "--proyecto", p)
    assert cod == 0, out
    assert "SHA256 coincide" in out and "MANIFIESTO.sha256 correcto" in out and "RESTAURACION: OK" in out
    # el golive del paquete también lo da por bueno
    cod, d = runj(capsys, "golive", "--perfil", "laravel_compartido", "--paquete", z, "--proyecto", p)
    assert estados(d["datos"])["G-PAQUETE"] == "OK"


# ------------------------------------------------------------------------------------------------ CLI
def test_cli_help_y_errores(capsys):
    for sub in ("golive", "vigilar", "restaurar-prueba", "dependencias", "postmortem-guion", "informe-mensual", "paquete-plesk"):
        with pytest.raises(SystemExit) as e:
            nc.main([sub, "--help"])
        assert e.value.code == 0
    assert "usage:" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        nc.main(["inexistente"])
    assert e.value.code == 2


def test_cli_nunca_lanza_trazas(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(nc, "golive", lambda *a, **k: 1 / 0)
    cod, out = run(capsys, "golive", "--perfil", "estatica", "--proyecto", tmp_path)
    assert cod == 3 and "Error inesperado (ZeroDivisionError)" in out and "Traceback" not in out


def test_golive_c1_exige_restauracion_probada_reciente(tmp_path, capsys, monkeypatch):
    p = estatica(tmp_path / "w")
    (Path(os.environ["NOVA_PRODUCCION_SALIDA"]) / "restauraciones.jsonl").unlink()
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-RESTAURACION"] == "FALLA" and "C1=OK" not in "\n".join(d["mensajes"])
    restauracion_ok(dias=10)
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-RESTAURACION"] == "FALLA"
    restauracion_ok(dias=1)
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-RESTAURACION"] == "OK" and "C1=OK" in "\n".join(d["mensajes"])


# ------------------------------------------------------------------------------------------------ 22/12: salida (T-101)
import contextlib  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer  # noqa: E402


def real_m(tmp_path, monkeypatch, base: Path, tamano: str = "M") -> Path:
    escribe(base, {"qa.json": json.dumps({"tamano": tamano})})
    subprocess.run(["git", "init", "-q", str(base)], check=True)
    reg = tmp_path / "reales.json"
    monkeypatch.setenv("NOVA_REALES_PATH", str(reg))
    import nova_reales
    assert nova_reales.registrar(str(base), nombre="inventado")[0]
    return base


def checklist_completo(p: Path) -> None:
    tipos, _ = np_.resolver_tipos(p, None)
    items = np_.fusionar_items(np_.items_para(tipos), None)
    for it in items.values():
        it["estado"] = "OK"
    np_.escribir_sello(p, tipos, items)


def test_golive_incompleto_no_pasa_y_completo_pasa(tmp_path, monkeypatch, capsys):
    p = real_m(tmp_path, monkeypatch, estatica(tmp_path / "web"))
    checklist_completo(p)
    assert [c for c, _ in np_.faltas_salida(p)] == ["golive"]
    (p / "robots.txt").unlink()
    assert run(capsys, "golive", "--perfil", "estatica", "--proyecto", p)[0] == 1
    ok, motivo = np_.sello_valido(p)
    assert not ok and "G-ROBOTS FALLA" in motivo
    escribe(p, {"robots.txt": "User-agent: *"})
    assert run(capsys, "golive", "--perfil", "estatica", "--proyecto", p)[0] == 0
    assert np_.faltas_salida(p) == [] and np_.sello_valido(p)[0]


def test_golive_no_probado_no_cuenta(tmp_path, monkeypatch, capsys):
    p = real_m(tmp_path, monkeypatch, laravel(tmp_path / "lv"))
    checklist_completo(p)
    monkeypatch.setattr(nc.shutil, "which", lambda n: None)
    assert run(capsys, "golive", "--perfil", "laravel_compartido", "--proyecto", p)[0] == 3
    ok, motivo = np_.sello_valido(p)
    assert not ok and "INCOMPLETO" in motivo and "G-PHPLINT NO PROBADO" in motivo


def test_golive_s_y_no_real_no_se_exige(tmp_path, monkeypatch):
    s = real_m(tmp_path, monkeypatch, estatica(tmp_path / "s"), tamano="S")
    assert np_.golive_valido(s) == (True, "")
    n = estatica(tmp_path / "n", **{"qa.json": '{"tamano": "L"}'})
    assert np_.golive_valido(n) == (True, "")


def test_registro_roto_no_pasa_en_silencio(tmp_path, monkeypatch):
    p = real_m(tmp_path, monkeypatch, estatica(tmp_path / "web"))
    (tmp_path / "reales.json").write_text("{roto", encoding="utf-8")
    ok, motivo = np_.golive_valido(p)
    assert not ok and "no se pudo comprobar el go-live" in motivo


@pytest.mark.parametrize("texto", ["", "# Vuelta\nRELLENAR\n", "# Vuelta atrás\nvalor guardado en `<donde>`\n"])
def test_vuelta_atras_sin_rellenar_falla(tmp_path, capsys, texto):
    p = estatica(tmp_path / "web")
    escribe(p, {"docs/05-vuelta-atras.md": texto})
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert cod == 1 and estados(d["datos"])["G-VUELTA"] == "FALLA"


def test_paquete_plesk_sin_secretos_git_ni_copias(tmp_path, capsys, monkeypatch):
    p = laravel(tmp_path / "lv", **{
        ".env": "APP_KEY=x", ".git/config": "[core]", "vendor/lib/.git/config": "[core]", "backups/bd.sql": "INSERT",
        "dump.sql": "INSERT", "storage/app/copia.sql.gz": "x", "database/database.sqlite": "x", "release_vieja.zip": "x",
        "auth.json": "{}", "config/secrets.prod.json": "{}", "database/schema/mysql-schema.sql": "CREATE TABLE a(x int);",
        "vendor/lib/stub.sql": "x"})
    cod, out = run(capsys, "paquete-plesk", "--version", "v1", "--salida", tmp_path / "s", "--proyecto", p)
    assert cod == 0, out
    with zipfile.ZipFile(tmp_path / "s" / "release_v1.zip") as z:
        nombres = [n.split("releases/v1/", 1)[1] for n in z.namelist()]
    for malo in (".env", "backups/bd.sql", "dump.sql", "storage/app/copia.sql.gz", "database/database.sqlite",
                 "release_vieja.zip", "auth.json", "config/secrets.prod.json"):
        assert malo not in nombres, malo
    assert not any(".git" in n.split("/") for n in nombres)
    assert "database/schema/mysql-schema.sql" in nombres and "vendor/lib/stub.sql" in nombres
    assert "Dejados fuera por seguridad" in out


@pytest.mark.parametrize("fichero", ["config/.env", "storage/app/cert.p12", "storage/app/datos.db"])
def test_paquete_plesk_con_clave_dentro_falla(tmp_path, capsys, fichero):
    p = laravel(tmp_path / "lv", **{fichero: "x"})
    assert run(capsys, "paquete-plesk", "--version", "v1", "--salida", tmp_path / "s", "--proyecto", p)[0] == 1
    assert not (tmp_path / "s" / "release_v1.zip").exists()


@contextlib.contextmanager
def servidor_local(modo: str):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if modo == "basura":
                self.wfile.write(b"esto no es http\r\n\r\n")
                return
            if modo == "lento":
                time.sleep(0.6)
            self.send_response(500 if modo == "caido500" else 200)
            self.end_headers()
            self.wfile.write(b"hola")

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{srv.server_address[1]}/"
    finally:
        srv.shutdown()
        srv.server_close()


@pytest.mark.parametrize("modo,codigo,texto", [("bien", 0, "HTTP 200"), ("caido500", 1, "HTTP 500"), ("lento", 1, "lento"),
                                              ("basura", 1, "respuesta HTTP inválida"), ("apagado", 1, "no responde")])
def test_vigilar_servidor_local(tmp_path, capsys, entorno, modo, codigo, texto):
    with servidor_local(modo) as url:
        if modo != "apagado":
            escribe(tmp_path / "w", {"vigilancia.json": json.dumps({"urls": [{"url": url, "max_ms": 300, "debe_contener": "hola"}]})})
            cod, out = run(capsys, "vigilar", "--proyecto", tmp_path / "w", "--alertar")
    if modo == "apagado":  # el servidor ya esta cerrado
        escribe(tmp_path / "w", {"vigilancia.json": json.dumps({"urls": [{"url": url}]})})
        cod, out = run(capsys, "vigilar", "--proyecto", tmp_path / "w", "--alertar")
    assert cod == codigo and texto in out, out
    assert bool(entorno) == (codigo == 1)


# ---- 24/12/2026: fallos vistos al usar las herramientas de verdad con una web de prueba (claves falsas, troceadas)
CLAVE_FALSA = "sk_" + "live_" + "a1B2c3D4" * 4


def con_git(p: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(p)], check=True)
    subprocess.run(["git", "-C", str(p), "add", "-A", "-f"], check=True, capture_output=True)
    return p


@pytest.mark.parametrize("extra,falla", [
    ({"configuración/.env": "A=1"}, "G-SECRETOS"),
    ({"app.js": f"const k = '{CLAVE_FALSA}';"}, "G-CLAVES"),
    ({".gitignore": ".env.*\n"}, "G-GITIGNORE"),
    ({".gitignore": ".env\n!.env\n"}, "G-GITIGNORE"),
    ({"index.html": '<html><!-- <meta name="viewport" content="x"> --></html>'}, "G-VIEWPORT"),
])
def test_golive_caza_lo_que_se_colaba(tmp_path, capsys, extra, falla):
    p = con_git(estatica(tmp_path / "w", **extra))
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert cod == 1 and estados(d["datos"])[falla] == "FALLA", d
    assert CLAVE_FALSA not in json.dumps(d)  # se dice dónde, nunca el valor


@pytest.mark.parametrize("carpeta", ["", "dist/"])
@pytest.mark.parametrize("nombre,texto", [(".env", "A=1"), (".env.save", "A=1"), ("app.min.js", f"k='{CLAVE_FALSA}'")])
def test_golive_mira_la_carpeta_publicada_aunque_git_la_ignore(tmp_path, capsys, carpeta, nombre, texto):
    p = estatica(tmp_path / "w", **{f"{carpeta}index.html": '<meta name="viewport" content="x">'})
    con_git(p)
    escribe(p, {carpeta + nombre: texto})  # después de git add: git no lo conoce
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert cod == 1 and estados(d["datos"])["G-PUBLICADO"] == "FALLA"


def test_golive_publicado_sin_falsas_alarmas(tmp_path, capsys):
    google = "AIza" + "Sy" + "a1B2c3D4" * 4 + "x"  # la clave web de Google/Firebase es pública por diseño
    p = estatica(tmp_path / "w", **{"dist/index.html": '<meta name="viewport" content="x">', "dist/app.js": f"k='{google}'",
                                    "dist/404.html": "", "dist/robots.txt": "", "dist/sitemap.xml": "", ".env.local": "A=1"})
    _, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", p)
    assert estados(d["datos"])["G-PUBLICADO"] == "OK"


def test_golive_sin_escaner_no_da_ok(tmp_path, capsys, monkeypatch):
    def roto():
        raise OSError("no está")
    monkeypatch.setattr(nc, "_escaner", roto)
    cod, d = runj(capsys, "golive", "--perfil", "estatica", "--proyecto", estatica(tmp_path / "w"))
    assert cod == 3 and estados(d["datos"])["G-CLAVES"].startswith("NO PROBADO")


@pytest.mark.parametrize("fichero,texto", [("config/pago.php", f"<?php return ['k' => '{CLAVE_FALSA}'];"), ("config/.env~", "A=1"),
                                           ("app/cuenta.json", '{"private_key": "-----BEGIN ' + 'PRIVATE KEY-----"}'),
                                           ("vendor/x/privada.pem", "-----BEGIN " + "PRIVATE KEY-----")])
def test_paquete_plesk_frena_claves_escritas(tmp_path, capsys, fichero, texto):
    p = laravel(tmp_path / "lv", **{fichero: texto})
    cod, out = run(capsys, "paquete-plesk", "--version", "v1", "--salida", tmp_path / "s", "--proyecto", p)
    assert cod == 1 and fichero in out and CLAVE_FALSA not in out
    assert not (tmp_path / "s" / "release_v1.zip").exists()


def test_paquete_plesk_deja_fuera_datos_locales_y_basura(tmp_path, capsys):
    p = laravel(tmp_path / "lv", **{"storage/app/public/logo.txt": "del repo"})
    con_git(p)
    escribe(p, {"storage/app/private/clientes.csv": "a@b.c", "app/desktop.ini": "x", ".idea/w.xml": "x",
                "vendor/x/cacert.pem": "-----BEGIN CERTIFICATE-----"})
    cod, out = run(capsys, "paquete-plesk", "--version", "v1", "--salida", tmp_path / "s", "--proyecto", p)
    assert cod == 0 and "storage/app/private/clientes.csv" in out, out
    z = tmp_path / "s" / "release_v1.zip"
    with zipfile.ZipFile(z) as f:
        n = {x.split("releases/v1/", 1)[1] for x in f.namelist()}
    assert {"storage/app/public/logo.txt", "vendor/x/cacert.pem"} <= n
    assert not n & {"storage/app/private/clientes.csv", "app/desktop.ini", ".idea/w.xml"}
    assert nc.check_paquete(z)["estado"] == "OK"


@pytest.mark.parametrize("malo", ["config/.env", "storage/certs/web.pem", "app/id_rsa"])
def test_golive_paquete_hecho_a_mano_con_clave(tmp_path, malo):
    z = zip_de(tmp_path / "m.zip", {"releases/v9/vendor/autoload.php": "x", "releases/v9/" + malo: "x"})
    r = nc.check_paquete(z)
    assert r["estado"] == "FALLA" and malo in r["detalle"]


@pytest.mark.parametrize("cfg", [{"urls": [{"url": "URL", "esperado": "doscientos"}]}, {"tls_dias": "x"}, {"disco": [{"ruta": ".", "min_libre_pct": "x"}]},
                                 {"copias": [{"carpeta": ".", "max_horas": "x"}]}, {"latido": {"archivo": __file__, "max_horas": "x"}},
                                 {"urls": [{"url": "x.es/"}]}, {"urls": [{"url": "https://x.es:abc/"}]}, {"logs": {"rutas": [__file__], "u5xx": "x"}}])
def test_vigilar_dato_mal_escrito_avisa_y_sigue(tmp_path, capsys, entorno, cfg):
    with servidor_local("bien") as url:
        cfg = json.loads(json.dumps(cfg).replace("URL", url))
        cfg["urls"] = [*cfg.get("urls", []), {"url": url + "sigue"}]
        escribe(tmp_path / "w", {"vigilancia.json": json.dumps(cfg)})
        cod, out = run(capsys, "vigilar", "--proyecto", tmp_path / "w", "--alertar")
    assert cod == 1 and len(entorno) == 1, out
    assert "[OK] url:" + url + "sigue" in out, out  # lo demás se sigue vigilando


@pytest.mark.parametrize("texto", ["{roto", '{"urls": []}'])
def test_vigilar_configuracion_rota_avisa(tmp_path, capsys, entorno, texto):
    escribe(tmp_path / "w", {"vigilancia.json": texto})
    assert run(capsys, "vigilar", "--proyecto", tmp_path / "w", "--alertar")[0] == 2
    assert len(entorno) == 1 and "no se está vigilando" in entorno[0]


def test_vigilar_estado_url_con_dato_raro_avisa(tmp_path, capsys, monkeypatch, entorno):
    monkeypatch.setattr(nc, "_peticion", lambda *a, **k: (200, {}, b'{"disco_libre_pct": "mucho"}'))
    monkeypatch.setattr(nc, "_http", lambda *a, **k: ("OK", "HTTP 200"))
    escribe(tmp_path / "w", {"vigilancia.json": json.dumps({"urls": [{"url": "http://x.es/"}], "estado_url": "http://x.es/e"})})
    assert run(capsys, "vigilar", "--proyecto", tmp_path / "w", "--alertar")[0] == 1 and len(entorno) == 1
