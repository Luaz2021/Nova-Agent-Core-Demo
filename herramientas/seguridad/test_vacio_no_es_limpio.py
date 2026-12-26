r"""
TEST de "vacio no es limpio" (24/12/2026): un escaner que no ha mirado nada, se corta o no deja informe NUNCA sale OK; y el que si ha
mirado y no encuentra nada sigue saliendo OK. Las salidas de los escaneres son falsas; gitleaks se prueba tambien de verdad si esta instalado.
Uso: <PYTHON> test_vacio_no_es_limpio.py
"""

from __future__ import annotations

import http.server
import json
import sys
import tempfile
import threading
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path[:0] = [str(AQUI), str(AQUI / "multilenguaje")]
import comun  # noqa: E402
import herramientas_stack as HS  # noqa: E402
import mirar_fuera as MF  # noqa: E402
import nova_seguridad as NS  # noqa: E402

TOTAL = FALLOS = 0


def comprueba(nombre: str, cond: bool, detalle="") -> None:
    global TOTAL, FALLOS
    TOTAL += 1
    FALLOS += not cond
    print(("OK  " if cond else "MAL ") + nombre + ("" if cond or not detalle else f" -> {detalle}"))


def por_stack(base: Path) -> None:
    p = base / "stack"
    for d in ["", *(f"m{i}" for i in range(6))]:
        (p / d).mkdir(parents=True, exist_ok=True)
        (p / d / "package-lock.json").write_text("{}")
        (p / d / "package.json").write_text("{}")
    (p / "requirements.txt").write_text("flask\n")
    (p / "composer.lock").write_text("{}")
    pr, real = comun.Proyecto(p), HS.ejecutar
    J = json.dumps
    casos = [  # (nombre, funcion, codigo, salida, principio del estado)
        ("gosec sin archivos", HS._gosec, 0, J({"Issues": [], "Stats": {"files": 0}}), "SIN REVISAR"),
        ("gosec con archivos ilegibles", HS._gosec, 0, J({"Issues": [], "Stats": {"files": 3}, "Golang errors": {"a.go": [1]}}), "PARCIAL"),
        ("gosec limpio", HS._gosec, 0, J({"Issues": [], "Stats": {"files": 3}, "Golang errors": {}}), "OK"),
        ("bandit sin archivos", HS._bandit, 0, J({"results": [], "errors": [], "metrics": {"_totals": {"loc": 0}}}), "SIN REVISAR"),
        ("bandit limpio", HS._bandit, 0, J({"results": [], "errors": [], "metrics": {"_totals": {}, "a.py": {}}}), "OK"),
        ("govulncheck cortado a mitad", HS._govulncheck, 1, J({"config": {}}), "ERROR"),
        ("govulncheck limpio", HS._govulncheck, 0, J({"config": {}}), "OK"),
        ("cargo audit sin resultado", HS._cargo_audit, 1, J({"error": "x"}), "ERROR"),
        ("cargo audit limpio", HS._cargo_audit, 0, J({"vulnerabilities": {"list": []}}), "OK"),
        ("composer sin resultado", HS._composer, 1, J({"error": "x"}), "ERROR"),
        ("composer limpio", HS._composer, 0, J({"advisories": []}), "OK"),
        ("osv avisa pero no trae nada", HS._osv, 1, J({"results": []}), "ERROR"),
        ("osv limpio", HS._osv, 0, J({"results": []}), "OK"),
        ("trufflehog avisa y no se entiende", HS._trufflehog, 183, "ruido", "ERROR"),
        ("trufflehog limpio", HS._trufflehog, 0, "", "OK"),
        ("pip-audit se salta una dependencia", HS._pip_audit, 0, J({"dependencies": [{"name": "rara", "skip_reason": "no esta en PyPI"}]}), "PARCIAL"),
        ("pip-audit limpio", HS._pip_audit, 0, J({"dependencies": [{"name": "flask", "version": "3", "vulns": []}]}), "OK"),
        ("npm audit con 7 carpetas y tope de 4", HS._npm_audit, 0, J({"vulnerabilities": {}}), "PARCIAL"),
        ("npm audit sin resultado", HS._npm_audit, 1, J({"message": "x"}), "PARCIAL"),
        ("gitleaks sin informe", HS._gitleaks, 0, "", "ERROR"),
        ("semgrep sin archivos", HS._semgrep, 0, J({"results": [], "errors": [], "paths": {"scanned": []}}), "SIN REVISAR"),
    ]
    try:
        for nombre, fn, rc, out, esperado in casos:
            HS.ejecutar = lambda cmd, rc=rc, out=out, **k: (rc, out, "")
            est, _ = fn("x", pr, {"node"})
            comprueba(f"{nombre}: {esperado}", est == "OK" if esperado == "OK" else est.startswith(esperado), est)
        for texto, rc, esperado in (("[]", 1, "ERROR"), ("roto", 0, "ERROR"), ("[]", 0, "OK")):
            def falso(cmd, **k):
                Path(cmd[cmd.index("--report-path") + 1]).write_text(texto)
                return rc, "", "INF scanned ~900 bytes"
            HS.ejecutar = falso
            est, _ = HS._gitleaks("x", pr, set())
            comprueba(f"gitleaks codigo {rc} con informe {texto}: {esperado}", est.startswith(esperado), est)
    finally:
        HS.ejecutar = real


def auditoria(base: Path) -> None:
    p, tmp = base / "aud", base / "tmp"
    p.mkdir()
    tmp.mkdir()
    exe, correr = NS._exe, NS._correr
    try:
        NS._exe = lambda n: "x"
        for nombre, miradas, esperado in (("ninguno", [], "SIN REVISAR"), ("uno", ["a.py"], "OK")):
            NS._correr = lambda cmd, m=miradas, **k: (0, json.dumps({"results": [], "errors": [], "paths": {"scanned": m}}), "")
            est = NS._semgrep(p)[1]
            comprueba(f"Semgrep con archivos mirados: {nombre} -> {esperado}", est.startswith(esperado), est)
        NS._correr = lambda cmd, **k: (128, "", "No package sources found")
        comprueba("OSV sin dependencias de verdad: OK", NS._osv(p)[1] == "OK (sin dependencias)", NS._osv(p)[1])
        for n, vacio, lleno in (("package.json", "{}", '{"dependencies": {"express": "^4"}}'), ("composer.json", '{"require": {"php": "^8.3", "ext-gd": "*"}}', '{"require": {"laravel/framework": "^11"}}'),
                                ("pyproject.toml", '[project]\nname="x"\n', '[project]\nname="x"\ndependencies=["flask"]\n')):
            (p / n).write_text(vacio)
            a = NS._osv(p)[1]
            (p / n).write_text(lleno)
            b = NS._osv(p)
            comprueba(f"OSV y {n}: vacio OK, con dependencias sin fijar SIN REVISAR", a.startswith("OK") and b[1].startswith("SIN REVISAR") and b[2], (a, b[1]))
            if n == "composer.json":
                c = NS._composer(p)[1]
                (p / n).write_text(vacio)
                comprueba("Composer sin lock: con paquetes SIN REVISAR, sin ellos OK", c.startswith("SIN REVISAR") and NS._composer(p)[1].startswith("OK"), c)
            (p / n).unlink()
        (p / "node_modules" / "x").mkdir(parents=True)
        (p / "node_modules" / "x" / "package.json").write_text('{"dependencies": {"y": "1"}}')
        comprueba("OSV: lo de node_modules no cuenta como del proyecto", NS._osv(p)[1].startswith("OK"))
    finally:
        NS._exe, NS._correr = exe, correr
    if NS._exe("gitleaks"):
        v = base / "sin_nada"
        v.mkdir()
        est = NS._gitleaks(v, tmp)[1]
        comprueba("gitleaks DE VERDAD en carpeta vacia: SIN REVISAR", est.startswith("SIN REVISAR"), est)
        est = HS._gitleaks(NS._exe("gitleaks"), comun.Proyecto(v), set())[0]
        comprueba("gitleaks por lenguajes DE VERDAD en carpeta vacia: SIN REVISAR", est.startswith("SIN REVISAR"), est)
        (v / "a.py").write_text("x = 1\n")
        est = (NS._gitleaks(v, tmp)[1], HS._gitleaks(NS._exe("gitleaks"), comun.Proyecto(v), set())[0])
        comprueba("gitleaks DE VERDAD con un archivo limpio: OK en los dos", est == ("OK", "OK"), est)
    else:
        print("SALTADO: gitleaks no esta instalado")


class SeMuere(http.server.BaseHTTPRequestHandler):
    quedan = 6

    def log_message(self, *a):
        pass

    def do_GET(self):
        SeMuere.quedan -= 1
        if SeMuere.quedan < 0:
            self.close_connection = True
            return self.connection.close()
        self.send_response(404 if self.path != "/" else 200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_HEAD = do_OPTIONS = do_TRACE = do_GET


def fuera() -> None:
    MF.PAUSA = 0
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), SeMuere)
    srv.handle_error = lambda *a: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        m = MF.mirar(url)
        comprueba("mirar desde fuera: si la app se cae a mitad se nota y se dice", m.cortada and any("sin respuesta" in x for x in m.no_probado), m.no_probado)
        SeMuere.quedan, est = 6, {}
        NS._mirar_fuera(url, {"filas": [], "no_probado": []}, 3, est, [])
        comprueba("  y en la auditoria es ERROR, no OK", est["mirar_fuera"].startswith("ERROR"), est)
        SeMuere.quedan = 10_000
        comprueba("app que aguanta: no se marca como cortada", not MF.mirar(url).cortada)
    finally:
        srv.shutdown()
        srv.server_close()


def main() -> int:
    with tempfile.TemporaryDirectory() as t:
        por_stack(Path(t))
        auditoria(Path(t))
    fuera()
    print(f"{TOTAL - FALLOS}/{TOTAL} comprobaciones bien")
    return 1 if FALLOS else 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
