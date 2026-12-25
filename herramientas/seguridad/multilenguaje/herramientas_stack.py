"""herramientas_stack.py - catalogo de herramientas externas por stack y su ejecucion (solo libreria estandar).

Cada herramienta: nombre, ejecutable, a que stacks aplica, como instalarla en Windows sin admin y un ejecutor que
devuelve (estado, hallazgos). Estados: OK | HALLAZGOS | NO INSTALADO | PARCIAL: motivo | ERROR: motivo | NO APLICA.
Nunca instala nada. Nunca imprime secretos (gitleaks va con --redact y solo se guarda archivo:linea y regla).

Entorno: NOVA_SEMGREP_SOLO_LOCAL=1 -> semgrep usa solo semgrep/multilenguaje.yml (+ endurecimiento.yml), sin bajar el registro.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.append(str(Path(__file__).resolve().parents[1]))
from tmp_semgrep import tmp_semgrep_por_defecto  # noqa: E402
from comun import AQUI, INFORME_NOMBRE, Hallazgo, Proyecto, buscar_exe, ejecutar, es_test  # noqa: E402

NODE = {"node", "typescript", "electron", "tauri", "expo", "react-native"}
PY = {"python", "flet", "pyinstaller"}
JAVA = {"java", "java-maven", "java-gradle", "kotlin"}
MOVIL = {"android", "expo", "react-native"}
SEMGREP_YML = AQUI / "semgrep" / "multilenguaje.yml"
ENDURECIMIENTO = [AQUI.parent / "construccion" / "semgrep" / "endurecimiento.yml",
                  AQUI.parents[1] / "construccion" / "semgrep" / "endurecimiento.yml"]
REGISTRO = {"node": ["p/javascript", "p/nodejsscan"], "typescript": ["p/typescript"], "electron": ["p/javascript"],
            "expo": ["p/javascript"], "react-native": ["p/javascript"], "python": ["p/python", "p/bandit"], "flet": ["p/python"],
            "go": ["p/golang"], "rust": ["p/rust"], "java-maven": ["p/java"], "java-gradle": ["p/java"], "java": ["p/java"],
            "kotlin": ["p/kotlin"], "dotnet": ["p/csharp"], "php": ["p/php"], "laravel": ["p/php"]}
LOCKS_OSV = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "go.sum", "go.mod", "cargo.lock", "packages.lock.json", "poetry.lock",
             "pipfile.lock", "requirements.txt", "composer.lock", "pom.xml", "gradle.lockfile", "bun.lock", "uv.lock"}
RE_RED = re.compile(r"(?i)no such host|dial tcp|timeout|timed out|connection|network|ENOTFOUND|EAI_AGAIN|getaddrinfo|could not resolve|unreachable|proxy|offline|certificate")


@dataclass
class Herr:
    id: str
    nombre: str
    exes: tuple
    stacks: set | None                      # None = todos
    instalar: str
    correr: Callable | None = None          # (exe, p, stacks) -> (estado, [Hallazgo])
    requiere: Callable | None = None        # (p, stacks) -> motivo de NO APLICA o None
    solo_informar: str = ""                 # si no vacio: no se ejecuta, se informa de este texto
    opcional: bool = False                  # complemento: no se pide como FALTA en "Faltan" cuando no instalado? (si se pide)


def _rel(p: Proyecto, ruta: str) -> str:
    try:
        r = Path(ruta)
        if not r.is_absolute():
            r = p.carpeta / r
        return r.resolve().relative_to(p.carpeta).as_posix()
    except (ValueError, OSError):
        return str(ruta).replace("\\", "/")


def _json_seguro(txt: str):
    try:
        return json.loads(txt)
    except ValueError:
        return None


def _estado(h: list) -> str:
    return "HALLAZGOS" if h else "OK"


# ----------------------------------------------------------------------------------- semgrep
def _tmp_sin_espacios() -> Path:
    d = Path(os.environ.get("NOVA_SEMGREP_TMP") or tmp_semgrep_por_defecto())
    # subcarpeta por proceso: otras sesiones (nova_seguridad, revisor) usan la misma raiz a la vez
    d = d / f"ml_{os.getpid()}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _semgrep(exe, p: Proyecto, stacks):
    locales = [SEMGREP_YML] if SEMGREP_YML.is_file() else []
    for e in ENDURECIMIENTO:
        if e.is_file():
            locales.append(e)
            break
    if not locales:
        return "ERROR: faltan las reglas locales de semgrep", []
    solo_local = os.environ.get("NOVA_SEMGREP_SOLO_LOCAL") == "1"
    registro = []
    for s in sorted(stacks):
        for c in REGISTRO.get(s, []):
            if c not in registro:
                registro.append(c)
    tmp = _tmp_sin_espacios()
    env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), PYTHONIOENCODING="utf-8", SEMGREP_ENABLE_VERSION_CHECK="0")
    base = [exe, "scan", "--metrics", "off", "--disable-version-check", "--json", "--quiet"]
    for d in ("node_modules", "vendor", "target", "bin", "obj", "dist", "build", ".venv", "venv", "__pycache__", ".git"):
        base += ["--exclude", d]
    base += ["--exclude", INFORME_NOMBRE]
    cfg_local = [x for f in locales for x in ("--config", str(f))]

    def lanza(extra):
        for _intento in range(2):  # un reintento: semgrep a veces sale con codigo 2 sin detalle
            rc, out, err = ejecutar(base + extra + ["."], cwd=p.carpeta, timeout=240, env=env)
            datos = _json_seguro(out) if rc in (0, 1) else None
            if isinstance(datos, dict):
                break
        if not isinstance(datos, dict) and not (err or "").strip():
            err = (out or "")[-200:]
        return rc, datos, err

    parcial = ""
    datos = None
    if not solo_local and registro:
        rc, datos, err = lanza(cfg_local + [x for c in registro for x in ("--config", c)])
        if not isinstance(datos, dict):
            parcial = "el registro de reglas no se pudo bajar (sin red?): solo reglas locales"
    elif solo_local:
        parcial = "solo reglas locales (NOVA_SEMGREP_SOLO_LOCAL=1)"
    elif not registro:
        parcial = "sin configuracion del registro para este stack: solo reglas locales"
    if not isinstance(datos, dict):
        rc, datos, err = lanza(cfg_local)
        if not isinstance(datos, dict):
            return f"ERROR: semgrep fallo (codigo {rc}): {(err or 'sin detalle').strip()[-90:]}", []
    graves = [e for e in datos.get("errors") or [] if str(e.get("level", "")).lower() == "error"
              and not re.search(r"(?i)syntax|lexical|partial|timeout|parse|skipped", json.dumps(e.get("type", "")))]
    if graves:
        return "ERROR: las reglas de semgrep fallaron al cargarse", []
    hall = []
    for r in datos.get("results", []):
        ex = r.get("extra", {})
        meta = ex.get("metadata", {}) or {}
        rel = str(r.get("path", "")).replace("\\", "/").removeprefix("./")
        if es_test(rel):
            continue
        regla = meta.get("regla") or "SEMGREP_" + str(r.get("check_id", "")).rsplit(".", 1)[-1].upper().replace("-", "_")
        grado = meta.get("grado")
        if grado not in ("BLOQUEA", "AVISA", "NOTA"):
            grado = "AVISA" if ex.get("severity") in ("ERROR", "WARNING") else "NOTA"
        hall.append(Hallazgo(regla, grado, rel, int(r.get("start", {}).get("line", 0)), "[semgrep] " + str(ex.get("message", ""))[:200]))
    if not hall and (datos.get("paths") or {}).get("scanned") == []:
        return "SIN REVISAR: semgrep termino sin mirar ningun archivo", []
    return (f"PARCIAL: {parcial}" if parcial else _estado(hall)), hall


# ----------------------------------------------------------------------------------- secretos
def _gitleaks(exe, p: Proyecto, stacks):
    informe = Path(tempfile.gettempdir()) / f"nova_gitleaks_{os.getpid()}.json"
    try:
        rc, out, err = ejecutar([exe, "dir", str(p.carpeta), "--report-format", "json", "--report-path", str(informe),
                                 "--no-banner", "--no-color", "--redact", "--log-level", "info"], timeout=240)
        if rc is None or rc not in (0, 1):
            return f"ERROR: gitleaks fallo (codigo {rc}): {(err or out or 'sin detalle').strip()[-90:]}", []
        datos = _json_seguro(informe.read_text(encoding="utf-8", errors="ignore")) if informe.is_file() else None
    finally:
        try:
            informe.unlink()
        except OSError:
            pass
    if not isinstance(datos, list) or (rc == 1 and not datos):  # 24/12: sin informe NO es "sin secretos"
        return f"ERROR: gitleaks (codigo {rc}) sin informe legible: secretos SIN revisar", []
    hall = []
    for f in datos:
        rel = _rel(p, f.get("File", ""))
        if any(parte in {"node_modules", "vendor", ".git", "target", "bin", "obj", "dist", "build", ".venv", "venv", "__pycache__"} for parte in rel.split("/")[:-1]):
            continue
        hall.append(Hallazgo("SECRETO_EN_CODIGO", "BLOQUEA", rel, int(f.get("StartLine", 0) or 0),
                             f"[gitleaks] posible secreto ({f.get('RuleID', '?')}): valor omitido, rotalo y sacalo del repo"))
    if not datos and "scanned ~0 bytes" in out + err:
        return "SIN REVISAR: gitleaks termino sin leer nada (0 bytes)", []
    return _estado(hall), hall


def _trufflehog(exe, p: Proyecto, stacks):
    rc, out, err = ejecutar([exe, "filesystem", str(p.carpeta), "--json", "--no-update", "--no-verification"], timeout=300)
    if rc is None or rc not in (0, 183):
        return f"ERROR: trufflehog fallo (codigo {rc}): {(err or 'sin detalle').strip()[-90:]}", []
    hall = []
    for linea in out.splitlines():
        d = _json_seguro(linea)
        if not isinstance(d, dict) or "DetectorName" not in d:
            continue
        fs = ((d.get("SourceMetadata") or {}).get("Data") or {}).get("Filesystem") or {}
        hall.append(Hallazgo("SECRETO_EN_CODIGO", "BLOQUEA", _rel(p, fs.get("file", "?")), int(fs.get("line", 0) or 0),
                             f"[trufflehog] posible secreto ({d.get('DetectorName')}): valor omitido"))
    if rc == 183 and not hall:
        return "ERROR: trufflehog avisa de secretos pero su salida no se entiende", []
    return _estado(hall), hall


# ----------------------------------------------------------------------------------- dependencias
def _req_osv(p, stacks):
    if not any(p.nombre(r).lower() in LOCKS_OSV for r in p.archivos):
        return "sin lockfile ni manifiesto de dependencias"
    return None


def _osv(exe, p: Proyecto, stacks):
    rc, out, err = ejecutar([exe, "scan", "source", "-r", "--format", "json", str(p.carpeta)], timeout=300)
    if rc is None:
        return f"ERROR: osv-scanner no se pudo ejecutar: {err}", []
    if rc == 128:
        return "NO APLICA: osv-scanner no encontro lockfiles", []
    datos = _json_seguro(out)
    if rc not in (0, 1) or not isinstance(datos, dict):
        motivo = "sin red (osv-scanner necesita internet): resultado NO fiable, no es limpio" if RE_RED.search(err + out) else (err or out or "sin detalle").strip()[-90:]
        return f"ERROR: osv-scanner (codigo {rc}): {motivo}", []
    hall = []
    for res in datos.get("results") or []:
        fuente = _rel(p, (res.get("source") or {}).get("path", ""))
        for pk in res.get("packages") or []:
            vulns = pk.get("vulnerabilities") or []
            if not vulns:
                continue
            info = pk.get("package") or {}
            ids = ", ".join(v.get("id", "?") for v in vulns[:3]) + (f" (+{len(vulns) - 3})" if len(vulns) > 3 else "")
            hall.append(Hallazgo("VULN_DEPENDENCIA", "AVISA", fuente, 1, f"[osv-scanner] {info.get('name')} {info.get('version')}: {ids}"))
    if rc == 1 and not hall:
        return "ERROR: osv-scanner avisa de vulnerabilidades pero no trae ninguna", []
    return _estado(hall), hall


def _dirs_con(p: Proyecto, nombre: str):
    return [r.rsplit("/", 1)[0] if "/" in r else "." for r in p.con_nombre(nombre)]


def _npm_audit(exe, p: Proyecto, stacks):
    hall, errores = [], []
    carpetas = _dirs_con(p, "package-lock.json")
    if len(carpetas) > 4:  # tope de tiempo: se dice cuantas quedan, no se callan
        errores.append(f"{len(carpetas) - 4} package-lock.json sin mirar (tope de 4)")
    for d in carpetas[:4]:
        cwd = p.carpeta / d if d != "." else p.carpeta
        rc, out, err = ejecutar([exe, "audit", "--json"], cwd=cwd, timeout=180)
        datos = _json_seguro(out)
        if rc is None or not isinstance(datos, dict) or datos.get("error") or "vulnerabilities" not in datos:
            errores.append("sin red o npm audit fallo" if (rc is None or RE_RED.search(err + out)) else (err or out)[-80:])
            continue
        lock = (d + "/" if d != "." else "") + "package-lock.json"
        for nombre, v in (datos.get("vulnerabilities") or {}).items():
            sev = v.get("severity", "")
            hall.append(Hallazgo("VULN_DEPENDENCIA", "AVISA" if sev in ("high", "critical") else "NOTA", lock, 1,
                                 f"[npm audit] {nombre}: severidad {sev}"))
    if errores and not hall and len(carpetas) <= 4:
        return f"ERROR: npm audit: {errores[0]}", []
    return (f"PARCIAL: {errores[0]}" if errores else _estado(hall)), hall


def _ndjson(txt: str):
    dec, i, res = json.JSONDecoder(), 0, []
    while i < len(txt):
        while i < len(txt) and txt[i].isspace():
            i += 1
        if i >= len(txt):
            break
        try:
            o, i = dec.raw_decode(txt, i)
            res.append(o)
        except ValueError:
            break
    return res


def _govulncheck(exe, p, stacks):
    rc, out, err = ejecutar([exe, "-json", "./..."], cwd=p.carpeta, timeout=300)
    if rc is None:
        return f"ERROR: {err}", []
    objs = _ndjson(out)
    if not objs or rc != 0:  # con -json sale con 0 aunque encuentre fallos; otro codigo = no acabo
        return (f"ERROR: govulncheck sin acabar (codigo {rc}): {(err or 'sin red?').strip()[-90:]}"), []
    hall = []
    for o in objs:
        f = o.get("finding") if isinstance(o, dict) else None
        if f and (f.get("trace") or [{}])[0].get("function"):
            fr = f["trace"][0]
            hall.append(Hallazgo("VULN_DEPENDENCIA", "AVISA", "go.mod", 1, f"[govulncheck] {f.get('osv')} en {fr.get('module', '?')} (codigo alcanzable)"))
    return _estado(hall), hall


def _gosec(exe, p, stacks):
    rc, out, err = ejecutar([exe, "-fmt", "json", "-quiet", "./..."], cwd=p.carpeta, timeout=300)
    datos = _json_seguro(out)
    if not isinstance(datos, dict):
        return f"ERROR: gosec (codigo {rc}): {(err or 'sin salida').strip()[-90:]}", []
    hall = [Hallazgo("GOSEC_" + str(i.get("rule_id", "?")), "AVISA" if i.get("severity") == "HIGH" else "NOTA", _rel(p, i.get("file", "")),
                     int(str(i.get("line", "0")).split("-")[0] or 0), f"[gosec] {i.get('details', '')}"[:200]) for i in datos.get("Issues") or []]
    if not (datos.get("Stats") or {}).get("files") and not hall:
        return "SIN REVISAR: gosec termino sin mirar ningun archivo", []
    if datos.get("Golang errors"):
        return f"PARCIAL: gosec no pudo leer {len(datos['Golang errors'])} archivo(s)", hall
    return _estado(hall), hall


def _cargo_audit(exe, p, stacks):
    rc, out, err = ejecutar([exe, "audit", "--json"], cwd=p.carpeta, timeout=240)
    datos = _json_seguro(out)
    if not isinstance(datos, dict) or "vulnerabilities" not in datos:
        return f"ERROR: cargo audit (codigo {rc}): {(err or 'sin salida').strip()[-90:]}", []
    hall = [Hallazgo("VULN_DEPENDENCIA", "AVISA", "Cargo.lock", 1, f"[cargo audit] {v.get('package', {}).get('name')} {v.get('advisory', {}).get('id')}")
            for v in (datos.get("vulnerabilities") or {}).get("list", [])]
    return _estado(hall), hall


def _cargo_deny(exe, p, stacks):
    rc, out, err = ejecutar([exe, "check", "advisories"], cwd=p.carpeta, timeout=240)
    if rc is None:
        return f"ERROR: {err}", []
    if rc != 0:
        return "HALLAZGOS", [Hallazgo("VULN_DEPENDENCIA", "AVISA", "Cargo.toml", 1, "[cargo deny] advisories pendientes (ejecuta 'cargo deny check advisories')")]
    return "OK", []


def _dotnet(exe, p, stacks):
    objetivo = next((r for r in p.archivos if r.endswith((".sln", ".slnx"))), None) or next((r for r in p.archivos if r.endswith(".csproj")), None)
    rc, out, err = ejecutar([exe, "list", str(p.carpeta / objetivo), "package", "--vulnerable", "--include-transitive", "--format", "json"], timeout=240)
    datos = _json_seguro(out)
    if rc is None:
        return f"ERROR: {err}", []
    if not isinstance(datos, dict) or datos.get("problems"):
        return "PARCIAL: dotnet necesita 'dotnet restore' (y red) antes de comprobar paquetes vulnerables", []
    hall = []
    for pr in datos.get("projects") or []:
        for fw in pr.get("frameworks") or []:
            for pk in (fw.get("topLevelPackages") or []) + (fw.get("transitivePackages") or []):
                for v in pk.get("vulnerabilities") or []:
                    hall.append(Hallazgo("VULN_DEPENDENCIA", "AVISA", _rel(p, pr.get("path", "")), 1,
                                         f"[dotnet] {pk.get('id')} {pk.get('resolvedVersion')}: {v.get('severity')} {v.get('advisoryurl', '')}"[:200]))
    return _estado(hall), hall


def _pip_audit(exe, p, stacks):
    reqs = p.con_nombre("requirements.txt")
    if not reqs:
        return "NO APLICA: sin requirements.txt", []
    rc, out, err = ejecutar([exe, "-r", str(p.carpeta / reqs[0]), "-f", "json", "--progress-spinner", "off"], timeout=240)
    datos = _json_seguro(out)
    if not isinstance(datos, dict):
        return f"ERROR: pip-audit (codigo {rc}): {'sin red' if RE_RED.search(err) else (err or 'sin salida').strip()[-90:]}", []
    hall = [Hallazgo("VULN_DEPENDENCIA", "AVISA", reqs[0], 1, f"[pip-audit] {d.get('name')} {d.get('version')}: " + ", ".join(v.get("id", "?") for v in d.get("vulns", [])[:3]))
            for d in datos.get("dependencies", []) if d.get("vulns")]
    saltadas = [d.get("name", "?") for d in datos.get("dependencies", []) if d.get("skip_reason")]
    falta = ([f"{len(saltadas)} dependencia(s) sin mirar ({', '.join(saltadas[:3])})"] if saltadas else []) + ([f"{len(reqs) - 1} requirements.txt mas sin mirar"] if len(reqs) > 1 else [])
    return (f"PARCIAL: {'; '.join(falta)}" if falta else _estado(hall)), hall


def _bandit(exe, p, stacks):
    rc, out, err = ejecutar([exe, "-r", ".", "-f", "json", "-q", "-x", "./tests,./test,./node_modules,./venv,./.venv"], cwd=p.carpeta, timeout=240)
    datos = _json_seguro(out)
    if not isinstance(datos, dict):
        return f"ERROR: bandit (codigo {rc}): {(err or 'sin salida').strip()[-90:]}", []
    hall = [Hallazgo("BANDIT_" + r.get("test_id", "?"), "AVISA" if r.get("issue_severity") == "HIGH" else "NOTA", _rel(p, r.get("filename", "")),
                     int(r.get("line_number", 0)), f"[bandit] {r.get('issue_text', '')}"[:200]) for r in datos.get("results", [])]
    if not hall and not [k for k in datos.get("metrics") or {} if k != "_totals"]:
        return "SIN REVISAR: bandit termino sin mirar ningun archivo", []
    if datos.get("errors"):
        return f"PARCIAL: bandit no pudo leer {len(datos['errors'])} archivo(s)", hall
    return _estado(hall), hall


def _composer(exe, p, stacks):
    if not p.hay_nombre("composer.lock"):
        return "NO APLICA: sin composer.lock", []
    rc, out, err = ejecutar([exe, "audit", "--format=json"], cwd=p.carpeta, timeout=180)
    datos = _json_seguro(out)
    if not isinstance(datos, dict) or "advisories" not in datos:
        return f"ERROR: composer audit (codigo {rc}): {(err or 'sin salida').strip()[-90:]}", []
    hall = [Hallazgo("VULN_DEPENDENCIA", "AVISA", "composer.lock", 1, f"[composer audit] {pkg}: {len(av)} aviso(s)")
            for pkg, av in (datos.get("advisories") or {}).items() if av]
    return _estado(hall), hall


# ----------------------------------------------------------------------------------- catalogo
def _tiene(nombre, motivo):
    return lambda p, s: None if p.hay_nombre(nombre) else motivo


HERRAMIENTAS: list[Herr] = [
    Herr("semgrep", "semgrep", ("semgrep",), None, "pip install --user semgrep   (o: pipx install semgrep)", _semgrep),
    Herr("gitleaks", "gitleaks", ("gitleaks",), None, "winget install Gitleaks.Gitleaks   (sin admin: descarga el .zip de GitHub gitleaks/gitleaks y ponlo en el PATH del usuario)", _gitleaks),
    Herr("trufflehog", "trufflehog", ("trufflehog",), None, "scoop install trufflehog   (o el binario de la release en GitHub trufflesecurity/trufflehog, en el PATH del usuario)", _trufflehog),
    Herr("osv-scanner", "osv-scanner", ("osv-scanner",), None, "winget install Google.OSVScanner   (o el .exe de GitHub google/osv-scanner)", _osv, _req_osv),
    Herr("npm-audit", "npm-audit", ("npm",), NODE, "viene con Node.js: winget install OpenJS.NodeJS.LTS --scope user", _npm_audit,
         _tiene("package-lock.json", "sin package-lock.json (ver NODE_LOCKFILE_FALTA)")),
    Herr("govulncheck", "govulncheck", ("govulncheck",), {"go"}, "winget install GoLang.Go --scope user; luego: go install golang.org/x/vuln/cmd/govulncheck@latest", _govulncheck),
    Herr("gosec", "gosec", ("gosec",), {"go"}, "winget install GoLang.Go --scope user; luego: go install github.com/securego/gosec/v2/cmd/gosec@latest", _gosec),
    Herr("cargo-audit", "cargo-audit", ("cargo-audit",), {"rust"}, "winget install Rustlang.Rustup; luego: cargo install cargo-audit --locked", _cargo_audit,
         _tiene("Cargo.lock", "sin Cargo.lock (ver LOCKFILE_FALTA)")),
    Herr("cargo-deny", "cargo-deny", ("cargo-deny",), {"rust"}, "winget install Rustlang.Rustup; luego: cargo install cargo-deny --locked", _cargo_deny,
         _tiene("Cargo.lock", "sin Cargo.lock (ver LOCKFILE_FALTA)")),
    Herr("dotnet-vulnerable", "dotnet-vulnerable", ("dotnet",), {"dotnet"}, "winget install Microsoft.DotNet.SDK.9 --scope user", _dotnet),
    Herr("pip-audit", "pip-audit", ("pip-audit",), PY, "pip install --user pip-audit", _pip_audit, _tiene("requirements.txt", "sin requirements.txt")),
    Herr("bandit", "bandit", ("bandit",), PY, "pip install --user bandit", _bandit),
    Herr("composer-audit", "composer-audit", ("composer",), {"php", "laravel"}, "winget install Composer.Composer", _composer, _tiene("composer.lock", "sin composer.lock")),
    Herr("dependency-check", "dependency-check", ("dependency-check", "dependency-check.bat"), JAVA, "scoop install dependency-check   (o el .zip de OWASP dependency-check; necesita NVD API key)",
         solo_informar="no se ejecuta solo: es lento y necesita NVD API key; lanzalo a mano con: dependency-check --scan . --nvdApiKey <clave>"),
    Herr("spotbugs", "spotbugs", ("spotbugs", "spotbugs.bat"), JAVA, "scoop install spotbugs   (mas el plugin find-sec-bugs)",
         solo_informar="solo informar: spotbugs + find-sec-bugs necesitan el proyecto compilado; ejecutalo a mano o con Maven/Gradle"),
    Herr("mobsf", "mobsf", (), MOVIL, "Docker en el lab: ver docker-compose.yml generado por kit_proyecto.py (perfil 'movil')",
         solo_informar="solo informar: MobSF se usa en Docker dentro del laboratorio (kit_proyecto.py), no se ejecuta aqui"),
]


def buscar(h: Herr) -> str | None:
    return buscar_exe(*h.exes) if h.exes else None


def planificar(p: Proyecto, stacks: set[str]) -> list[tuple[Herr, str | None, str | None]]:
    """[(herramienta, exe o None, motivo de NO APLICA o None)] para el catalogo entero."""
    res = []
    for h in HERRAMIENTAS:
        motivo = None
        if h.stacks is not None and not (h.stacks & stacks):
            motivo = "el stack no la usa"
        elif h.requiere:
            motivo = h.requiere(p, stacks)
        res.append((h, buscar(h), motivo))
    return res


def correr_todas(p: Proyecto, stacks: set[str], externas: bool = True):
    """-> (herramientas [(nombre, estado)], hallazgos, faltan [(nombre, comando)])."""
    herr, hall, faltan = [], [], []
    for h, exe, motivo in planificar(p, stacks):
        if motivo:
            herr.append((h.nombre, f"NO APLICA: {motivo}"))
            continue
        if h.solo_informar:
            if h.exes and not exe:
                faltan.append((h.nombre, h.instalar))
                herr.append((h.nombre, "NO INSTALADO"))
            else:
                herr.append((h.nombre, f"PARCIAL: {h.solo_informar}"))
            continue
        if not exe:
            faltan.append((h.nombre, h.instalar))
            herr.append((h.nombre, "NO INSTALADO"))
            continue
        if not externas:
            herr.append((h.nombre, "SIN REVISAR: --sin-externas"))
            continue
        try:
            estado, hs = h.correr(exe, p, stacks)
        except Exception as e:  # una herramienta rota no tumba el resto
            estado, hs = f"ERROR: {type(e).__name__}: {str(e)[:80]}", []
        herr.append((h.nombre, estado))
        hall.extend(hs)
    return herr, hall, faltan


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    for h in HERRAMIENTAS:
        print(f"{h.nombre:18} {'instalada' if buscar(h) else 'NO instalada':13} {h.instalar}")
