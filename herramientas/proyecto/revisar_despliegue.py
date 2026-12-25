"""Revision minima de la capa 05 (despliegue) de un proyecto, segun su tamano (nova_tamano.tamano).

  S = compose (o un script/Makefile para levantarlo)
  M = S + Dockerfile + .dockerignore + .env.example + CI con tests y escaneo
  L = M + docs/05-vuelta-atras.md
  sin tamano decidido -> avisa y sale con 0 (no se aplica nada)

Siempre que existan: Dockerfile sin root y con HEALTHCHECK; compose sin secretos; CI con tests y escaneo.
Si hadolint o docker estan instalados los usa; si no, lo dice y sigue.

Uso:  python revisar_despliegue.py <raiz> [--tamano S|M|L]     (--tamano solo para pruebas)
Salida: una linea si va bien (exit 0); detalle y exit 1 si falla.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

_RAIZ = Path(__file__).resolve().parents[2]  # instalada: ~/.gemini/antigravity; repo: la raiz
_NOVA_TAMANO = next((p for p in (_RAIZ / "nova_core" / "nova_tamano.py", _RAIZ.parent / "nova_core" / "nova_tamano.py")
                     if p.is_file()), _RAIZ.parent / "nova_core" / "nova_tamano.py")
COMPOSE = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")
LEVANTAR = ("levantar.ps1", "levantar.sh", "levantar.bat", "Makefile")
_ORDEN = {"S": 1, "M": 2, "L": 3}


_MOD = None


def _tamano(raiz: Path) -> str:
    global _MOD
    if _MOD is None:
        spec = importlib.util.spec_from_file_location("nova_tamano_rd", _NOVA_TAMANO)
        _MOD = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_MOD)
    return _MOD.tamano(raiz)


def _leer(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig", errors="replace")


def _primero(raiz: Path, nombres) -> Path | None:
    for n in nombres:
        if (raiz / n).is_file():
            return raiz / n
    return None


# ---------- Dockerfile ----------
def revisar_dockerfile(texto: str) -> list[str]:
    fallos = []
    lineas = []
    for crudo in texto.replace("\\\r\n", " ").replace("\\\n", " ").splitlines():
        s = crudo.strip()
        if s and not s.startswith("#"):
            lineas.append(s)
    idx = [i for i, s in enumerate(lineas) if re.match(r"(?i)FROM\s", s)]
    if not idx:
        return ["Dockerfile: no tiene ninguna instruccion FROM"]
    final = lineas[idx[-1]:]  # solo la ultima etapa es la imagen que corre
    users = [re.match(r"(?i)USER\s+(\S+)", s).group(1) for s in final if re.match(r"(?i)USER\s+\S+", s)]
    if not users:
        fallos.append("Dockerfile: la imagen final corre como root (falta USER no root)")
    else:
        u = users[-1].split(":")[0].strip('"\'').lower()
        if u in ("root", "0"):
            fallos.append("Dockerfile: la imagen final termina con USER root")
    hc = [s for s in final if re.match(r"(?i)HEALTHCHECK\s", s)]
    if not hc or all(re.match(r"(?i)HEALTHCHECK\s+NONE\b", s) for s in hc):
        fallos.append("Dockerfile: falta HEALTHCHECK en la imagen final")
    return fallos


# ---------- CI ----------
_TESTS = re.compile(r"\b(pytest|unittest|npm\s+(run\s+)?test|npm\s+t\b|yarn\s+test|pnpm\s+(run\s+)?test|node\s+--test|"
                    r"go\s+test|cargo\s+test|mvn\b[^\n]*\b(test|verify)\b|gradle[w]?\b[^\n]*\btest\b|jest|vitest)", re.I)
_SECRETOS = re.compile(r"gitleaks", re.I)
_DEPS = re.compile(r"(osv-scanner|osv-scanner-action|pip-audit|npm\s+audit|pnpm\s+audit|yarn\s+audit|trivy|snyk|safety\s+check)", re.I)


def _sin_comentarios(t: str) -> str:
    return "\n".join(l for l in t.splitlines() if not l.strip().startswith("#"))


def revisar_ci(raiz: Path) -> list[str]:
    wf = raiz / ".github" / "workflows"
    ficheros = sorted(list(wf.glob("*.yml")) + list(wf.glob("*.yaml"))) if wf.is_dir() else []
    if not ficheros:
        return ["CI: no hay .github/workflows/*.yml"]
    texto = "\n".join(_sin_comentarios(_leer(f)) for f in ficheros)
    fallos = []
    if not _TESTS.search(texto):
        fallos.append("CI: no tiene paso de tests (pytest, npm test, ...)")
    if not _SECRETOS.search(texto):
        fallos.append("CI: falta el escaneo de secretos (gitleaks)")
    if not _DEPS.search(texto):
        fallos.append("CI: falta el escaneo de dependencias (osv-scanner / pip-audit / npm audit)")
    return fallos


# ---------- secretos en el compose ----------
_CLAVE = re.compile(r"(PASS(WORD|WD)?|SECRET|TOKEN|API[_-]?KEY|PRIVATE[_-]?KEY|ACCESS[_-]?KEY|CREDENTIAL)", re.I)
_VALOR_LITERAL = re.compile(r"^\s*-?\s*[\"']?([A-Za-z_][A-Za-z0-9_.-]*)[\"']?\s*[:=]\s*(.+?)\s*$")
_URL_CRED = re.compile(r"[a-z][a-z0-9+.-]*://[^\s/:@$]+:([^\s@$]+)@", re.I)
_TOKEN_CONOCIDO = re.compile(r"(AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9]{20,}|xox[baprs]-[A-Za-z0-9-]{10,}|"
                             r"-----BEGIN [A-Z ]*PRIVATE KEY-----)")


def revisar_secretos_compose(texto: str) -> list[str]:
    fallos = []
    for n, crudo in enumerate(texto.splitlines(), 1):
        linea = crudo.split(" #")[0].rstrip()
        if not linea.strip() or linea.strip().startswith("#"):
            continue
        if _TOKEN_CONOCIDO.search(linea):
            fallos.append(f"compose linea {n}: parece un token/clave real")
            continue
        m = _URL_CRED.search(linea)
        if m and not m.group(1).startswith("${"):
            fallos.append(f"compose linea {n}: URL con contrasena escrita a mano")
            continue
        m = _VALOR_LITERAL.match(linea)
        if not m:
            continue
        clave, valor = m.group(1), m.group(2).strip().strip("\"'")
        if _CLAVE.search(clave) and not clave.upper().endswith("_FILE"):
            if valor and not valor.startswith("${") and valor not in ("[]", "{}", "|", ">", "null", "~"):
                fallos.append(f"compose linea {n}: {clave} tiene un valor escrito a mano (usar ${{{clave}}} desde .env)")
    return fallos


# ---------- herramientas externas ----------
def herramientas(raiz: Path, dockerfile: Path | None, compose: Path | None) -> tuple[list[str], list[str]]:
    """(fallos, notas). Usa hadolint y docker si estan; si no, lo anota."""
    fallos, notas = [], []
    if shutil.which("hadolint") and dockerfile:
        try:
            r = subprocess.run(["hadolint", "--failure-threshold", "error", str(dockerfile)],
                               capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                fallos.append("hadolint: " + (r.stdout or r.stderr).strip().replace("\n", " | ")[:600])
            else:
                notas.append("hadolint ok")
        except Exception as e:
            notas.append(f"hadolint no se pudo ejecutar ({type(e).__name__})")
    else:
        notas.append("hadolint no instalado" if not shutil.which("hadolint") else "hadolint: sin Dockerfile")
    if shutil.which("docker"):
        try:
            ok = subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
        except Exception:
            ok = False
        if not ok:
            notas.append("docker instalado pero sin motor en marcha")
        elif compose and (raiz / ".env").is_file():
            r = subprocess.run(["docker", "compose", "-f", str(compose), "config", "-q"], cwd=raiz,
                               capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                fallos.append("docker compose config: " + (r.stderr or r.stdout).strip().replace("\n", " | ")[:600])
            else:
                notas.append("docker compose config ok")
        else:
            notas.append("docker ok, compose sin validar (falta .env)")
    else:
        notas.append("docker no instalado")
    return fallos, notas


# ---------- revision ----------
def revisar(raiz, tam: str | None = None, usar_herramientas: bool = True):
    """-> (estado, fallos, notas, tam). estado: 'ok' | 'falla' | 'sin_tamano'."""
    raiz = Path(str(raiz)).resolve()
    tam = (tam or _tamano(raiz) or "").upper()
    if tam not in _ORDEN:
        return "sin_tamano", [], [], ""
    n = _ORDEN[tam]
    fallos: list[str] = []
    compose = _primero(raiz, COMPOSE)
    dockerfile = raiz / "Dockerfile" if (raiz / "Dockerfile").is_file() else None

    # existencia segun tamano
    if n == 1:
        if not compose and not _primero(raiz, LEVANTAR):
            fallos.append("S: falta docker-compose.yml (o un levantar.ps1/levantar.sh/Makefile con el comando)")
    if n >= 2:
        if not compose:
            fallos.append(f"{tam}: falta docker-compose.yml")
        if not dockerfile:
            fallos.append(f"{tam}: falta Dockerfile")
        if not (raiz / ".dockerignore").is_file():
            fallos.append(f"{tam}: falta .dockerignore")
        if not (raiz / ".env.example").is_file():
            fallos.append(f"{tam}: falta .env.example (solo nombres)")
        fallos += revisar_ci(raiz)
    if n >= 3 and not (raiz / "docs" / "05-vuelta-atras.md").is_file():
        fallos.append("L: falta docs/05-vuelta-atras.md (vuelta atras concreta)")

    # contenido, si existe
    if dockerfile:
        fallos += revisar_dockerfile(_leer(dockerfile))
    if compose:
        fallos += revisar_secretos_compose(_leer(compose))
    ex = raiz / ".env.example"
    if ex.is_file():
        for i, l in enumerate(_leer(ex).splitlines(), 1):
            if "=" in l and not l.strip().startswith("#") and l.split("=", 1)[1].strip():
                fallos.append(f".env.example linea {i}: lleva un valor, debe tener solo el nombre")

    notas: list[str] = []
    if usar_herramientas:
        f, notas = herramientas(raiz, dockerfile, compose)
        fallos += f
    return ("falla" if fallos else "ok"), fallos, notas, tam


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    tam = None
    if "--tamano" in a:
        i = a.index("--tamano")
        tam = a[i + 1] if i + 1 < len(a) else None
        del a[i:i + 2]
    raiz = a[0] if a else "."
    estado, fallos, notas, tam = revisar(raiz, tam)
    if estado == "sin_tamano":
        print("AVISO despliegue: el proyecto no tiene tamano decidido (S/M/L en qa.json); no se comprueba nada.")
        return 0
    extra = (" | " + "; ".join(notas)) if notas else ""
    if estado == "ok":
        print(f"OK despliegue ({tam}): requisitos, Dockerfile, CI y compose correctos{extra}")
        return 0
    print(f"FALLA despliegue ({tam}): {len(fallos)} problema(s)")
    for f in fallos:
        print(f"  - {f}")
    if notas:
        print(f"  nota: {'; '.join(notas)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
