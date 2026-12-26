"""QA por niveles de Nova (FASE 1: nivel 1). 14/12/2026.

Nivel 1 = lo que se pasa automaticamente tras cada cambio en un proyecto real: lint sin reescribir, secretos, tests
relacionados y un "humo" de lo ultimo construido (flet / web / backend / flutter). Deja un informe y un SELLO
(`.qa_sello.json`) que el hook de Stop (nova_core/nova_hook_turno.py, `revisar_qa`) usa para no dejar decir "hecho"
sin haberlo probado.

Uso:
  python qa.py nivel1 --proyecto <ruta> [--archivos a,b] [--desde <commit>] [--sin-humo] [--json] [--max-segundos N] [--forzar]
  (14/12 nivel 1 ligero: OK = 1 linea; plazo 90 s por pasada; sin cambios desde el sello no se repite salvo --forzar)
  python qa.py nivel3 --proyecto <ruta> [--validar] [--informe X] [--json]   (listas por tipo; lo hace nivel3.py)
  python qa.py nivel2 --proyecto <ruta> [--parte <nombre>] [--json] [--sin-flujos]   (por partes; lo hace nivel2.py; --estado = solo mirar)
Salida: 1a linea `QA NIVEL 1: OK|FALLA|INCOMPLETO` (o `QA NIVEL 2: ...`). Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config
invalida (nivel 2 y 3).

Funciones para el hook (importar sin efectos secundarios): raiz_de, carpeta_qa, ruta_sello, leer_sello, sello_cubre.
Nivel 2 (sello `.qa_sello_n2.json` por parte): nivel2.ruta_sello_n2, leer_partes, partes_de_archivos, partes_sin_sello.
Formato de qa.json: QA_JSON.md (misma carpeta). Solo libreria estandar; nova_reales / nova_rutas se importan al usarlos.

Variables de entorno: NOVA_QA_SALIDA (carpeta de informes y sello; la usan los tests), NOVA_QA_PROYECTOS (carpeta de
fichas de proyectos en vez de nova_rutas.proyectos_dir), NOVA_QA_PYTHON (Python del proyecto), NOVA_QA_HUMO_FLET (ruta
de humo_flet.py; los tests inyectan uno falso).
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
import sistema  # noqa: E402  (diferencias entre Windows, macOS y Linux)
import movil_expo as EXPO  # noqa: E402  (front con Expo / React Native)

RAIZ_NOVA = AQUI.parents[1]  # la carpeta que contiene herramientas/ y scripts/: ~/.gemini/antigravity o la raiz del repositorio
NOVA_HOME = RAIZ_NOVA.parent
NOVA_CORE = next((c for c in (RAIZ_NOVA / "nova_core", NOVA_HOME / "nova_core") if c.is_dir()), NOVA_HOME / "nova_core")
LIB = RAIZ_NOVA / "scripts"
ORQUESTADOR = NOVA_CORE / "orquestador.py"
ESCANER = LIB / "security" / "entropy_secret_scanner.py"
REVISAR_WEB = RAIZ_NOVA / "herramientas" / "revision_visual" / "revisar.py"
HUMO_FLET = AQUI / "humo_flet.py"
PLANTILLA = AQUI / "qa.plantilla.json"

NOMBRE_SELLO = ".qa_sello.json"
EXT_LINT = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".dart", ".php", ".java", ".cs"}
EXT_WEB = {".html", ".htm", ".css", ".js", ".mjs"}
IGNORAR = {".git", "node_modules", ".venv", "venv", "env", "__pycache__", "dist", "build", ".dart_tool", ".idea",
           ".mypy_cache", ".pytest_cache", ".ruff_cache", "site-packages", ".nova_respaldo"}
CODIGOS_ERROR = {"invalid-syntax", "sintaxis", "php-syntax"}  # ruff nuevo da "invalid-syntax", que orquestador marca "aviso"
T_LINT, T_TESTS, T_HUMO, T_FLUTTER, T_BACKEND_ARRANQUE = 180, 300, 240, 300, 30
MAX_ERRORES_CONSOLA = 15
MAX_SEGUNDOS_DEF = 90  # 14/12: tiempo maximo de una pasada de nivel 1 (CLI > qa.json "max_segundos" > env NOVA_QA_MAX_S > 90)
_FIN: float | None = None  # plazo global de la pasada en curso (time.time()); None = sin plazo
_CORTE = [False]  # True si el plazo global recorto o impidio algun subproceso de la pasada en curso
MAX_SECRETOS_ARCHIVOS = 80


# ------------------------------------------------------------------------------------------------ rutas y sello
def _n(p) -> str:
    return os.path.normcase(os.path.realpath(str(p)))


def raiz_de(ruta) -> Path | None:
    """Raiz git (carpeta con .git: directorio, o archivo si es worktree) que contiene 'ruta', o None. Sin lanzar git."""
    try:
        d = Path(str(ruta)).resolve()
        for c in [d, *d.parents]:
            if (c / ".git").exists():
                return c
    except (OSError, ValueError):
        pass
    return None


def _reales():
    sys.path.insert(0, str(NOVA_CORE))
    try:
        import nova_reales
        return nova_reales
    finally:
        with contextlib.suppress(ValueError):
            sys.path.remove(str(NOVA_CORE))


def nombre_proyecto(raiz) -> str:
    """Nombre registrado en nova_reales (por remoto o por ruta) o el de la carpeta."""
    raiz = Path(str(raiz))
    nombre = ""
    try:
        nr = _reales()
        d = nr._datos_cacheados()
        rem = nr.remoto_de(raiz)
        for x in d.get("repos", []):
            if rem and str(x.get("repo", "")).lower() == rem:
                nombre = str(x.get("nombre") or "")
        if not nombre:
            for x in d.get("rutas", []):
                if isinstance(x, dict) and nr._ruta_norm(x.get("ruta", "")) == nr._ruta_norm(raiz):
                    nombre = str(x.get("nombre") or "")
    except Exception:
        nombre = ""
    if not nombre:  # 14/12: sin registro, el "nombre" del qa.json de la raiz (asi una copia o worktree comparte carpeta)
        try:
            nombre = str(json.loads((raiz / "qa.json").read_text(encoding="utf-8-sig")).get("nombre") or "")
        except Exception:
            nombre = ""
    return re.sub(r'[<>:"/\\|?*]+', "_", nombre or raiz.name or "proyecto").strip() or "proyecto"


def proyectos_dir() -> Path:
    env = os.environ.get("NOVA_QA_PROYECTOS")
    if env:
        return Path(env)
    sys.path.insert(0, str(LIB))
    try:
        import nova_rutas
        return nova_rutas.proyectos_dir(crear=False)
    except Exception:
        return Path.home() / ".gemini" / "antigravity" / "proyectos"
    finally:
        with contextlib.suppress(ValueError):
            sys.path.remove(str(LIB))


def carpeta_qa(raiz) -> Path:
    """Donde van informes y sello: NOVA_QA_SALIDA > <raiz>/2_versiones/pruebas/qa (proyecto propio) > fichas de Nova."""
    env = os.environ.get("NOVA_QA_SALIDA")
    if env:
        return Path(env)
    raiz = Path(str(raiz))
    if (raiz / "2_versiones").is_dir():
        return raiz / "2_versiones" / "pruebas" / "qa"
    return proyectos_dir() / nombre_proyecto(raiz) / "pruebas" / "qa"


def ruta_sello(raiz) -> Path:
    return carpeta_qa(raiz) / NOMBRE_SELLO


def leer_sello(raiz) -> dict | None:
    try:
        d = json.loads(ruta_sello(raiz).read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _sha1(p) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def sello_cubre(raiz, archivos_abs: list[str]) -> tuple[bool, str]:
    """True si hay sello con resultado OK de ESTE proyecto y cada archivo esta en el sello con el mismo sha1 o tiene
    mtime <= hora del sello. Si no, (False, motivo corto)."""
    s = leer_sello(raiz)
    if not s:
        return False, "sin sello de QA"
    if _n(s.get("proyecto", "")) != _n(raiz):
        return False, "el sello es de otro proyecto"
    if s.get("resultado") != "OK":
        return False, f"el ultimo QA dio {s.get('resultado', '?')}"
    try:
        ts = float(s.get("ts"))
    except (TypeError, ValueError):
        return False, "sello sin hora"
    en_sello = {os.path.normcase(str(k).replace("/", os.sep)): v for k, v in (s.get("archivos") or {}).items()}
    base = _n(raiz)
    for a in archivos_abs:
        try:
            if not os.path.isfile(a):
                continue  # borrado o movido: nada que probar
            rel = os.path.relpath(_n(a), base)
            if en_sello.get(rel) and en_sello[rel] == _sha1(a):
                continue
            if os.path.getmtime(a) <= ts:
                continue
            return False, f"{Path(a).name} cambio despues del ultimo QA"
        except OSError:
            return False, "no se pudo comprobar " + Path(a).name
    return True, "sello OK"


# ------------------------------------------------------------------------------------------------ qa.json
RE_ENV = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
RE_CLAVE_SECRETA = re.compile(r"(?i)(pass(word|wd)?|pwd|secret|token|clave|contrase|api_?key|credential|private_?key)")
RE_VALOR_SECRETO = re.compile(
    r"(AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|xox[baprs]-[0-9A-Za-z-]{10,}|"
    r"AIza[0-9A-Za-z_-]{35}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.|-----BEGIN [A-Z ]*PRIVATE KEY|"
    r"://[^/\s:@]+:[^/\s@]+@)")


def _recorrer(o, ruta=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _recorrer(v, f"{ruta}.{k}" if ruta else str(k))
        return
    if isinstance(o, list):
        for i, v in enumerate(o):
            yield from _recorrer(v, f"{ruta}[{i}]")
        return
    yield ruta, o


# 14/12: las sesiones falsas del humo necesitan un token de mentira; se admite si se ve que es de prueba
RE_VALOR_FALSO = re.compile(r"(?i)(falso|fake|dummy|prueba|ejemplo|placeholder|^qa[-_]|[-_]qa\b|^test[-_])")


def validar_qa(qa) -> list[str]:
    """Errores de forma y de secretos de un qa.json. Nunca incluye el valor sospechoso en el mensaje."""
    if not isinstance(qa, dict):
        return ["qa.json debe ser un objeto JSON"]
    errores = []
    if "max_segundos" in qa and (isinstance(qa["max_segundos"], bool) or not isinstance(qa["max_segundos"], (int, float))
                                 or qa["max_segundos"] <= 0):
        errores.append("max_segundos: debe ser un numero mayor que 0 (segundos maximos de una pasada de nivel 1)")
    cuentas = qa.get("cuentas") or {}
    if not isinstance(cuentas, dict):
        errores.append("cuentas: debe ser un objeto {rol: {usuario_env, clave_env}}")
        cuentas = {}
    for rol, c in cuentas.items():
        if not isinstance(c, dict):
            errores.append(f"cuentas.{rol}: debe ser un objeto con nombres de variables de entorno")
            continue
        for k, v in c.items():
            if not k.endswith("_env"):
                errores.append(f"cuentas.{rol}.{k}: solo se admiten claves *_env (nombres de variables de entorno)")
            elif not isinstance(v, str) or not RE_ENV.match(v):
                errores.append(f"cuentas.{rol}.{k}: debe ser el NOMBRE de una variable de entorno, no un valor")
    for ruta, v in _recorrer(qa):
        if not isinstance(v, str) or not v:
            continue
        ultimo = re.split(r"[.\[]", ruta)[-1].rstrip("]")
        if RE_VALOR_SECRETO.search(v):
            errores.append(f"{ruta}: el valor parece un secreto real (clave/token/contrasena); usa una variable de entorno")
        elif (RE_CLAVE_SECRETA.search(ultimo) and not ultimo.endswith("_env") and not ruta.startswith("cuentas.")
              and not re.fullmatch(r"\{[a-z_]+\}", v) and not RE_VALOR_FALSO.search(v)):
            errores.append(f"{ruta}: una clave con pinta de secreto no puede llevar un valor escrito; usa *_env")
    # 14/12 (nivel 2): un paso de flujo que rellena un campo con pinta de contrasena no puede llevar `valor` escrito
    for i, f in enumerate(qa.get("flujos") if isinstance(qa.get("flujos"), list) else []):
        for j, p in enumerate(f.get("pasos") if isinstance(f, dict) and isinstance(f.get("pasos"), list) else []):
            if isinstance(p, dict) and "valor" in p and RE_CLAVE_SECRETA.search(str(p.get("rellenar", ""))):
                errores.append(f"flujos[{i}].pasos[{j}]: el campo parece una contrasena o secreto: usa valor_env, no un valor escrito")
    return errores


def _expandir(texto, **vars_) -> str:
    out = str(texto)
    for k, v in vars_.items():
        out = out.replace("{" + k + "}", str(v))
    return out


def buscar_qa_json(raiz) -> Path | None:
    for c in (Path(str(raiz)) / "qa.json", proyectos_dir() / nombre_proyecto(raiz) / "qa.json"):
        if c.is_file():
            return c
    return None


# ------------------------------------------------------------------------------------------------ deteccion
def _recorrer_carpeta(raiz: Path, profundidad=3, tope=3000):
    n = 0
    base = len(raiz.parts)
    for dp, dirs, files in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in IGNORAR and not d.startswith(".")]
        if len(Path(dp).parts) - base >= profundidad:
            dirs[:] = []
        for f in files:
            n += 1
            if n > tope:
                return
            yield Path(dp) / f


def detectar_plataformas(raiz: Path) -> set[str]:
    found = set()
    deps = ""
    for p in _recorrer_carpeta(raiz, 2):
        nm = p.name.lower()
        if re.match(r"requirements.*\.txt$", nm) or nm in ("pyproject.toml", "pipfile", "setup.py"):
            with contextlib.suppress(OSError):
                deps += "\n" + p.read_text(encoding="utf-8", errors="replace")[:60000]
        elif nm == "pubspec.yaml":
            found.add("flutter")
        elif nm in ("build.gradle", "build.gradle.kts"):
            found.add("android")
        elif nm == "package.json":
            with contextlib.suppress(OSError):
                if EXPO.es_expo(p):
                    found.add("expo")  # 24/12: "react-native" no es una web
                elif re.search(r"(?i)\b(vite|react|next|vue|svelte|astro|webpack|parcel)\b", p.read_text(encoding="utf-8", errors="replace")):
                    found.add("web")
        elif nm.endswith((".html", ".htm")):
            found.add("web")
    def hay(pal):
        return re.search(rf"(?im)(^|[\s\"',]){pal}(?=$|[\s\"',\[=<>~!;])", deps) is not None
    if hay("flet"):
        found.add("flet")
    if any(hay(x) for x in ("fastapi", "flask", "uvicorn")):
        found.add("backend")
    return found


def _git(raiz: Path, *args, timeout=30) -> tuple[int, str]:
    try:
        r = subprocess.run(["git", "-C", str(raiz), "-c", "core.quotepath=off", *args], capture_output=True, timeout=timeout)
        return r.returncode, r.stdout.decode("utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def archivos_tocados(raiz: Path, archivos: list[str] | None, desde: str | None) -> list[Path]:
    nombres: list[str] = []
    if archivos:
        nombres = [a for a in archivos if a]
    elif desde:
        nombres = _git(raiz, "diff", "--name-only", "-z", desde)[1].split("\0")
    else:
        rc, out = _git(raiz, "diff", "--name-only", "-z", "HEAD")
        if rc != 0:  # sin commits: lo preparado
            out = _git(raiz, "diff", "--name-only", "-z", "--cached")[1]
        nombres = out.split("\0") + _git(raiz, "ls-files", "--others", "--exclude-standard", "-z")[1].split("\0")
        if not [x for x in nombres if x]:
            rc, out = _git(raiz, "diff", "--name-only", "-z", "HEAD~1", "HEAD")
            if rc != 0:
                out = _git(raiz, "show", "--name-only", "--format=", "-z", "HEAD")[1]
            nombres = out.split("\0")
    res, vistos = [], set()
    base = _n(raiz)
    for nm in nombres:
        nm = nm.strip()
        if not nm:
            continue
        p = Path(nm) if os.path.isabs(nm) else raiz / nm
        try:
            p = p.resolve()
        except OSError:
            continue
        k = _n(p)
        if k in vistos or not p.is_file() or not (k == base or k.startswith(base + os.sep)):
            continue
        if set(p.relative_to(raiz.resolve()).parts) & IGNORAR:
            continue
        vistos.add(k)
        res.append(p)
    return res


def _rel(raiz: Path, p: Path) -> str:
    try:
        return p.resolve().relative_to(raiz.resolve()).as_posix()
    except ValueError:
        return Path(p).name


# ------------------------------------------------------------------------------------------------ ejecucion
def _run(cmd, cwd, timeout, env=None) -> tuple[int | None, str]:
    e = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
    recortado = False
    if _FIN is not None:  # plazo global de la pasada: se recorta el timeout a lo que queda
        resto = _FIN - time.time()
        if resto <= 0.5:
            _CORTE[0] = True
            return None, "cortado por el plazo global"
        if resto < timeout:
            timeout, recortado = resto, True
    try:
        r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, timeout=timeout, env=e)
        return r.returncode, (r.stdout + b"\n" + r.stderr).decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        if recortado:
            _CORTE[0] = True
        return None, f"timeout ({timeout:.0f} s)"
    except OSError as ex:
        return -1, f"no se pudo lanzar: {ex}"


def _cola(texto: str, n=400) -> str:
    t = " ".join(texto.split())
    return t[-n:]


def python_proyecto(raiz: Path, qa: dict | None) -> tuple[Path | None, str]:
    cands = []
    if os.environ.get("NOVA_QA_PYTHON"):
        cands.append((Path(os.environ["NOVA_QA_PYTHON"]), "NOVA_QA_PYTHON"))
    if qa and qa.get("python"):
        p = Path(str(qa["python"]))
        cands.append((sistema.elegir_python(p if p.is_absolute() else raiz / p), "qa.json"))
    for rel in (".venv/Scripts/python.exe", ".venv/bin/python", "venv/Scripts/python.exe", "venv/bin/python"):
        cands.append((raiz / rel, "venv del proyecto"))
    for p, origen in cands:
        if p.is_file():
            return p, origen
    # 14/12 (fase 1b): sin venv propio, el entorno compartido de Nova con la MISMA version de flet que fija el proyecto
    # (sistema.entornos_dir()/flet-<version>), si existe
    for req in ("requirements.txt", "pyproject.toml"):
        with contextlib.suppress(OSError):
            m = re.search(r"(?im)^\s*[\"']?flet\s*==\s*([0-9][0-9.]*)", (raiz / req).read_text(encoding="utf-8", errors="replace"))
            if m:
                p = sistema.python_de(sistema.entornos_dir() / f"flet-{m.group(1)}")
                if p:
                    return p, f"entorno compartido flet-{m.group(1)}"
    return None, ""


def _python_nova() -> str:
    return str(sistema.python_de(NOVA_HOME / "nova_env") or sys.executable)


def _json_en(texto: str):
    i = texto.find("{")
    if i < 0:
        return None
    try:
        return json.JSONDecoder().raw_decode(texto[i:])[0]
    except ValueError:
        return None


# ------------------------------------------------------------------------------------------------ pasos
class Res:
    def __init__(self):
        self.errores: list[dict] = []
        self.avisos: list[dict] = []
        self.no_cubierto: list[str] = []
        self.incompleto: list[str] = []
        self.pasos: list[str] = []
        self.metricas: dict = {"tests": "", "humo": []}  # para la linea unica de nivel 1 (solo ramas de exito)

    def error(self, paso, msg):
        self.errores.append({"paso": paso, "mensaje": msg})

    def aviso(self, paso, msg):
        self.avisos.append({"paso": paso, "mensaje": msg})


def paso_lint(raiz: Path, tocados: list[Path], r: Res):
    codigo = [p for p in tocados if p.suffix.lower() in EXT_LINT]
    if not codigo:
        r.pasos.append("lint: sin archivos de codigo tocados")
        return
    nerr = nav = 0
    for i in range(0, len(codigo), 20):
        lote = codigo[i:i + 20]
        rc, out = _run([_python_nova(), ORQUESTADOR, "revisar-sin-fix", *map(str, lote)], raiz, T_LINT)
        datos = _json_en(out)
        if datos is None:
            r.no_cubierto.append("lint: orquestador no devolvio JSON (" + _cola(out, 150) + ")")
            continue
        resultados = datos.get("resultados") if "resultados" in datos else [datos]
        for item in resultados:
            rel = _rel(raiz, Path(item.get("archivo", ".")))
            if item.get("error"):
                r.aviso("lint", f"{rel}: {str(item['error'])[:150]}")
            for a in item.get("avisos") or []:
                es_error = a.get("severidad") == "error" or str(a.get("codigo")) in CODIGOS_ERROR
                txt = f"{rel}:{a.get('linea', '?')} [{a.get('codigo', '')}] {str(a.get('mensaje', ''))[:160]}"
                if es_error:
                    r.error("lint", txt)
                    nerr += 1
                else:
                    nav += 1
                    if nav <= 20:
                        r.aviso("lint", txt)
    r.pasos.append(f"lint: {len(codigo)} archivos, {nerr} errores, {nav} avisos")


def paso_tipos(raiz: Path, tocados: list[Path], py: Path | None, r: Res):
    """22/12: ty sobre lo tocado, fuera de _paso() y al final: solo informa, nunca gasta el plazo de los demas."""
    resto = 20.0 if _FIN is None else _FIN - time.time()
    if _CORTE[0] or resto < 2:
        r.pasos.append("tipos: sin tiempo, paso saltado")
        return
    try:
        import tipos

        rc, lista = _git(raiz, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
        propios = {x for f in lista.split("\0") if f.endswith(".py") for x in (*Path(f).parts[:-1], Path(f).stem)} if rc == 0 else set()
        resumen, avisos = tipos.revisar(raiz, tocados, py, propios, min(20.0, resto - 1))
    except Exception as ex:
        resumen, avisos = f"tipos: no se pudo mirar ({ex.__class__.__name__})", []
    r.pasos.append(resumen)
    for a in avisos:
        r.aviso("tipos", a)


def paso_secretos(raiz: Path, tocados: list[Path], r: Res):
    if not ESCANER.is_file():
        r.no_cubierto.append("secretos: no existe entropy_secret_scanner.py")
        return
    py = _python_nova()
    cand = [p for p in tocados if p.stat().st_size <= 2_000_000][:MAX_SECRETOS_ARCHIVOS]
    if len(tocados) > len(cand):
        r.no_cubierto.append(f"secretos: {len(tocados) - len(cand)} archivos sin escanear (demasiados o muy grandes)")
    hallazgos = 0
    for p in cand:
        rc, out = _run([py, ESCANER, "--path", p], raiz, 60)
        if rc is None or rc == -1:
            r.no_cubierto.append(f"secretos: no se pudo escanear {_rel(raiz, p)}")
            continue
        if rc == 0:
            continue
        tipo = ""
        n_antes = hallazgos
        for linea in out.splitlines():
            m = re.match(r"\s*->\s*\[[^\]]*\]\s*(.+?)\s*$", linea)
            if m:
                tipo = m.group(1)
                continue
            m = re.match(r"\s*Archivo:\s*(.+):(\d+)\s*$", linea)
            if m:
                r.error("secretos", f"{_rel(raiz, Path(m.group(1)))}:{m.group(2)} {tipo or 'secreto'} (valor no mostrado)")
                hallazgos += 1
        if hallazgos == n_antes:
            r.error("secretos", f"{_rel(raiz, p)}: el escaner marca un secreto (sin detalle)")
            hallazgos += 1
    r.pasos.append(f"secretos: {len(cand)} archivos escaneados, {hallazgos} hallazgos")


# 15/12 (leccion backend-002 de aprendido.jsonl): paso jdbc del nivel 1. Python puro, sin dependencias (el
# nivel 1 es ligero; semgrep es del nivel 3). Grado BLOQUEA (error), como lint-error y secretos: una Connection/
# Statement/ResultSet sin cerrar filtra conexiones del pool y un setAutoCommit(false) sin restaurar deja la conexion
# del pool en autocommit=false para el siguiente que la use; es un fallo real, no una cuestion de estilo.
_JDBC_TIPOS = r"(?:java\.sql\.)?(Connection|PreparedStatement|CallableStatement|Statement|ResultSet)"
_JDBC_DECL = re.compile(r"\b" + _JDBC_TIPOS + r"\s+(\w+)\s*=\s*([^;]*?)\b(getConnection|prepareStatement|prepareCall|"
                        r"createStatement|executeQuery)\s*\(")
_JDBC_LLAMADA = {"Connection": "getConnection", "PreparedStatement": "prepareStatement", "CallableStatement": "prepareCall",
                 "Statement": "createStatement", "ResultSet": "executeQuery"}
_JDBC_MODIF = re.compile(r"\b(private|protected|public|static)\s+(?:final\s+|volatile\s+|transient\s+)*$")
MAX_JAVA_BYTES = 1_000_000


def _java_limpio(src: str) -> str:
    """Quita comentarios y contenido de literales (texto, char, bloques de texto) conservando longitud y saltos de linea."""
    out = []
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(ch if ch == "\n" else " " for ch in src[i:j]))
            i = j
        elif src.startswith('"""', i):
            j = src.find('"""', i + 3)
            j = n if j < 0 else j + 3
            out.append('"""' + "".join(ch if ch == "\n" else " " for ch in src[i + 3:max(i + 3, j - 3)]) + ('"""' if j - i >= 6 else ""))
            i = j
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            j = min(j, n - 1)
            out.append(c + " " * max(0, j - i - 1) + (src[j] if j > i else ""))
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)[:n]


def _java_prof(t: str, pos: int) -> int:
    return t.count("{", 0, pos) - t.count("}", 0, pos)


def _java_fin_bloque(t: str, pos: int, nivel: int) -> int:
    """Indice donde termina el bloque que contiene pos, cuando la profundidad absoluta baja de `nivel`."""
    d = _java_prof(t, pos)
    for k in range(pos, len(t)):
        if t[k] == "{":
            d += 1
        elif t[k] == "}":
            d -= 1
            if d < nivel:
                return k
    return len(t)


def _java_finallys(t: str, desde: int, hasta: int) -> list[str]:
    """Cuerpos de los bloques `finally { ... }` que empiezan entre desde y hasta."""
    res = []
    for m in re.finditer(r"\bfinally\s*\{", t[desde:hasta]):
        ini = desde + m.end()
        d = 1
        k = ini
        while k < len(t) and d:
            d += (t[k] == "{") - (t[k] == "}")
            k += 1
        res.append(t[ini:k - 1])
    return res


def _java_cerrado(t: str, nombre: str, pos: int) -> bool:
    """True si `nombre` esta en la cabecera de un try-with-resources o se cierra en un finally posterior del mismo bloque."""
    n = re.escape(nombre)
    for m in re.finditer(r"\btry\s*\(", t):  # try ( ... ) con la variable declarada o reutilizada dentro
        d, k = 1, m.end()
        while k < len(t) and d:
            d += (t[k] == "(") - (t[k] == ")")
            k += 1
        if m.end() <= pos < k or (k <= pos and re.search(r"\b\w+\s+" + n + r"\s*=", t[m.end():k])):
            return True  # declarada en la cabecera (o en la de un try anterior: vale para el ResultSet de su Statement)
        if re.match(r"\s*(?:final\s+)?(?:\w+\s+\w+\s*=\s*)?" + n + r"\s*[;)]", t[m.end():k]):
            return True  # try (con) { ... } reutilizando la variable
    for cuerpo in _java_finallys(t, pos, _java_fin_bloque(t, pos, max(_java_prof(t, pos), 1))):
        if re.search(r"\b" + n + r"\s*\.\s*close\s*\(", cuerpo):
            return True
        if re.search(r"\b\w*(?:close|cerrar|release|liberar)\w*\s*\([^;]*\b" + n + r"\b", cuerpo, re.I):
            return True
    return False


def paso_jdbc(raiz: Path, tocados: list[Path], r: Res):
    java = [p for p in tocados if p.suffix.lower() == ".java" and p.is_file()]
    if not java:
        return  # sin ruido: la linea unica de OK no necesita "jdbc: sin .java"
    hallazgos = 0
    for p in java:
        if p.stat().st_size > MAX_JAVA_BYTES:
            r.no_cubierto.append(f"jdbc: {_rel(raiz, p)} sin revisar (muy grande)")
            continue
        try:
            t = _java_limpio(p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            r.no_cubierto.append(f"jdbc: no se pudo leer {_rel(raiz, p)}")
            continue
        rel = _rel(raiz, p)
        for m in _JDBC_DECL.finditer(t):
            tipo, nombre, previo, llamada = m.group(1), m.group(2), m.group(3), m.group(4)
            if llamada != _JDBC_LLAMADA[tipo]:
                continue  # p. ej. `Statement s = x.prepareStatement(`: no es el patron; solo se mira lo claro
            if _java_prof(t, m.start()) < 2 or _JDBC_MODIF.search(t[max(0, m.start() - 60):m.start()]):
                continue  # campo de clase: no se analiza
            pos = m.start()
            if _java_cerrado(t, nombre, pos):
                continue
            if tipo == "ResultSet":  # un ResultSet se cierra con su Statement: vale si el Statement esta gestionado
                rec = re.search(r"(\w+)\s*\.\s*executeQuery\s*\(", m.group(0))
                if rec and _java_cerrado(t, rec.group(1), pos):
                    continue
            linea = t.count("\n", 0, pos) + 1
            r.error("jdbc", f"{rel}:{linea} {tipo} '{nombre}' sin cerrar (ni try-with-resources ni close() en finally) "
                            f"-> usar try-with-resources (try ({tipo} {nombre} = ...)) o cerrarlo en finally")
            hallazgos += 1
        for m in re.finditer(r"\bsetAutoCommit\s*\(\s*false\s*\)", t):
            pos = m.start()
            fin = _java_fin_bloque(t, pos, 2)
            if any(re.search(r"\bsetAutoCommit\s*\(\s*(?!false\b)", c) for c in _java_finallys(t, pos, fin)):
                continue
            r.error("jdbc", f"{rel}:{t.count(chr(10), 0, pos) + 1} setAutoCommit(false) sin restaurar en finally "
                            f"-> setAutoCommit(true) en finally (con el rollback protegido en su propio try/catch)")
            hallazgos += 1
    r.pasos.append(f"jdbc: {len(java)} .java, {hallazgos} hallazgos")


def _es_test(p: Path) -> bool:
    return bool(re.match(r"(?i)(test_.*|.*_test)\.py$", p.name))


def _py_del_proyecto(raiz: Path, profundidad=8, tope=6000) -> list[Path]:
    res = []
    base = len(raiz.parts)
    for dp, dirs, files in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in IGNORAR and not d.startswith(".")]
        if len(Path(dp).parts) - base >= profundidad:
            dirs[:] = []
        for f in files:
            if f.endswith(".py"):
                res.append(Path(dp) / f)
                if len(res) >= tope:
                    return res
    return res


def _raices_import(raiz: Path, qa: dict | None) -> list[Path]:
    """Raices desde las que se resuelven los imports: la del proyecto y las carpetas de rutas_codigo / src."""
    res = [raiz]
    for x in list((qa or {}).get("rutas_codigo") or []) + ["src"]:
        c = raiz / str(x)
        if str(x) not in ("", ".") and c.is_dir() and c not in res:
            res.append(c)
    return res


class GrafoImports:
    """Grafo de imports del proyecto (ast): absolutos, relativos y `from paquete import modulo`. `cierre(archivo)` = todos los
    archivos del proyecto que se cargan al importarlo (transitivo, con los __init__.py de sus paquetes)."""

    def __init__(self, raiz: Path, qa: dict | None = None):
        self.raiz = raiz.resolve()
        self.raices = [r.resolve() for r in _raices_import(raiz, qa)]
        self.archivos = {_n(p): p.resolve() for p in _py_del_proyecto(raiz)}
        self.deps: dict[str, set[str]] = {}

    def _resolver(self, dotted: str, desde_dir: Path) -> list[str]:
        """Archivos .py que corresponden a 'a.b.c' (el modulo y los __init__.py de sus paquetes), buscando en las raices."""
        if not dotted:
            return []
        partes = dotted.split(".")
        hallados = []
        for base in [*self.raices, desde_dir]:
            for i in range(1, len(partes) + 1):
                d = base.joinpath(*partes[:i])
                for cand in (d.with_suffix(".py"), d / "__init__.py"):
                    k = _n(cand)
                    if k in self.archivos and k not in hallados:
                        hallados.append(k)
        return hallados

    def _dependencias(self, k: str) -> set[str]:
        if k in self.deps:
            return self.deps[k]
        self.deps[k] = out = set()
        p = self.archivos[k]
        try:
            tree = ast.parse(p.read_text(encoding="utf-8-sig", errors="replace"))
        except (SyntaxError, ValueError, OSError):
            return out
        for nodo in ast.walk(tree):
            if isinstance(nodo, ast.Import):
                for a in nodo.names:
                    out.update(self._resolver(a.name, p.parent))
            elif isinstance(nodo, ast.ImportFrom):
                if nodo.level:
                    base = p.parent
                    for _ in range(nodo.level - 1):
                        base = base.parent
                    mod = (nodo.module or "").split(".") if nodo.module else []
                    out.update(self._por_ruta(base, mod))
                    for a in nodo.names:
                        if a.name != "*":
                            out.update(self._por_ruta(base, [*mod, a.name]))
                else:
                    modulo = nodo.module or ""
                    out.update(self._resolver(modulo, p.parent))
                    for a in nodo.names:
                        if a.name != "*":
                            out.update(self._resolver(f"{modulo}.{a.name}", p.parent))
        out.discard(k)
        return out

    def _por_ruta(self, base: Path, partes: list[str]) -> list[str]:
        """Imports relativos: archivos .py bajo 'base' para a.b.c (con los __init__.py de la cadena, base incluida)."""
        res = []
        for i in range(0, len(partes) + 1):
            d = base.joinpath(*partes[:i])
            for cand in ((d.with_suffix(".py"), d / "__init__.py") if i else (d / "__init__.py",)):
                k = _n(cand)
                if k in self.archivos and k not in res:
                    res.append(k)
        return res

    def cierre(self, archivo: Path) -> set[str]:
        k0 = _n(archivo)
        if k0 not in self.archivos:
            return set()
        visto, pila = {k0}, [k0]
        while pila:
            for d in self._dependencias(pila.pop()):
                if d not in visto:
                    visto.add(d)
                    pila.append(d)
        return visto


def _tests_relacionados(raiz: Path, tocados: list[Path], qa: dict | None = None) -> list[Path]:
    """Un test esta relacionado si (1) esta tocado, (2) algun archivo tocado esta en el cierre transitivo de sus imports
    (ast), o (3) respaldo: su texto menciona el nombre de un modulo tocado."""
    todos = [p for p in _recorrer_carpeta(raiz, 4, 4000) if _es_test(p)]
    res = []
    modulos = {p.stem for p in tocados if p.suffix == ".py" and not _es_test(p)}
    tocados_py = {_n(x) for x in tocados if x.suffix == ".py"}
    grafo = None
    for t in todos:
        if any(_n(t) == _n(x) for x in tocados):
            res.append(t)
            continue
        if tocados_py:
            if grafo is None:
                grafo = GrafoImports(raiz, qa)
            try:
                if (grafo.cierre(t) - {_n(t)}) & tocados_py:
                    res.append(t)
                    continue
            except Exception:
                pass  # el grafo nunca debe tirar el QA: queda el respaldo por nombre
        with contextlib.suppress(OSError):
            txt = t.read_text(encoding="utf-8", errors="replace")
            if any(re.search(rf"\b{re.escape(m)}\b", txt) for m in modulos):
                res.append(t)
    return res


def paso_tests(raiz: Path, tocados: list[Path], qa: dict | None, py: Path | None, r: Res):
    cfg = ((qa or {}).get("tests") or {}).get("comando")
    entorno = _entorno(raiz, qa)
    if cfg:
        cmd = list(cfg) if isinstance(cfg, list) else shlex.split(str(cfg), posix=(os.name != "nt"))
        cmd = [_expandir(c, python=py or sys.executable, proyecto=raiz).strip('"') for c in cmd]
        rc, out = _run(cmd, raiz, T_TESTS, entorno)
        if rc == 0:
            r.pasos.append("tests: comando de qa.json OK")
            r.metricas["tests"] = "comando OK"
        elif rc is None:
            r.error("tests", "el comando de tests de qa.json agoto el tiempo")
        else:
            r.error("tests", f"el comando de tests de qa.json fallo (codigo {rc}): {_cola(out, 300)}")
        return
    if not any(p.suffix == ".py" for p in tocados):
        r.pasos.append("tests: sin archivos .py tocados")
        return
    tests = _tests_relacionados(raiz, tocados, qa)
    if not tests:
        r.no_cubierto.append("tests: no hay test_*.py que mencione lo tocado")
        r.pasos.append("tests: ninguno relacionado")
        return
    usar = py or Path(sys.executable)
    if not py:
        r.aviso("tests", "sin Python del proyecto (NOVA_QA_PYTHON, python de qa.json o .venv): uso el de Nova")
    rel = [_rel(raiz, t) for t in tests]
    env = {**entorno, "PYTHONPATH": os.pathsep.join([str(raiz), *{str(t.parent) for t in tests}])}
    rc_p, _ = _run([usar, "-c", "import pytest"], raiz, 30)
    if rc_p == 0:
        comando = [usar, "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider", *rel]
    else:
        textos = ""
        for t in tests:
            with contextlib.suppress(OSError):
                textos += t.read_text(encoding="utf-8", errors="replace")
        if re.search(r"(?m)^(import pytest|from pytest)|^def test_", textos) and "unittest" not in textos:
            r.no_cubierto.append("tests: falta pytest en el entorno del proyecto (" + ", ".join(rel[:4]) + ")")
            r.pasos.append("tests: sin ejecutar (falta pytest)")
            return
        comando = [usar, "-m", "unittest", *[re.sub(r"\.py$", "", x).replace("/", ".") for x in rel]]
    rc, out = _run(comando, raiz, T_TESTS, env)
    if rc == 0:
        r.pasos.append(f"tests: {len(tests)} archivos OK")
        r.metricas["tests"] = f"{len(tests)} archivos OK"
    elif rc == 5:
        r.no_cubierto.append("tests: el ejecutor no encontro pruebas en " + ", ".join(rel[:4]))
    elif rc is None:
        r.error("tests", f"agotaron el tiempo ({T_TESTS} s): {', '.join(rel[:4])}")
    elif not py and "No module named" in out:
        r.no_cubierto.append("tests: faltan dependencias en el Python de Nova (sin entorno del proyecto): " + _cola(out, 120))
    else:
        r.error("tests", f"fallan ({', '.join(rel[:4])}): {_cola(out, 350)}")
    if rc is not None:
        r.pasos.append(f"tests: {len(tests)} archivos, codigo {rc}")


def _entorno(raiz: Path, qa: dict | None, fixtures: str = "", **extra) -> dict:
    tmp = tempfile.gettempdir()
    return {str(k): _expandir(v, proyecto=raiz, fixtures=fixtures, tmp=tmp, **extra)
            for k, v in ((qa or {}).get("entorno") or {}).items() if isinstance(v, (str, int, float))}


def _en_rutas(rel: str, rutas: list) -> bool:
    if not rutas:
        return True
    for x in rutas:
        x = str(x).strip("/\\").replace("\\", "/")
        if x in ("", ".") or rel == x or rel.startswith(x + "/"):
            return True
    return False


def _mod_coincide(rel: str, modulo: str) -> bool:
    m = str(modulo or "").replace("\\", "/").removesuffix(".py").replace("/", ".")
    r_ = rel.removesuffix(".py").replace("/", ".")
    return bool(m) and (r_ == m or r_.endswith("." + m) or m.endswith("." + r_))


def _pyes_de_codigo(rel: str, qa: dict) -> bool:
    return rel.endswith(".py") and not _es_test(Path(rel)) and not set(rel.split("/")) & {"tests", "test"}


def paso_flet(raiz, tocados, qa, py, r: Res, rels):
    flet = (qa or {}).get("flet") or {}
    vistas = flet.get("vistas") or []
    rutas = (qa or {}).get("rutas_codigo") or []
    backend_arch = {str(a).replace("\\", "/") for e in ((qa or {}).get("backend") or {}).get("endpoints", []) for a in e.get("archivos", [])}
    elegidas, todas = [], False
    for rel in rels:
        if not _pyes_de_codigo(rel, qa) or not _en_rutas(rel, rutas):
            continue
        hits = [v for v in vistas if rel in [str(a).replace("\\", "/") for a in v.get("archivos", [])] or _mod_coincide(rel, v.get("modulo"))]
        if hits:
            elegidas += [v["nombre"] for v in hits if v.get("nombre")]
        elif rel not in backend_arch:
            todas = True
    if not elegidas and not todas:
        r.pasos.append("humo flet: lo tocado no afecta a ninguna vista")
        return
    if not qa:
        r.no_cubierto.append("humo flet: sin qa.json no se sabe que vistas abrir")
        r.incompleto.append("humo flet sin hacer (falta qa.json)")
        return
    if not vistas and not (raiz / "qa_vistas.py").is_file():  # 14/12 (fase 1b): sin vistas, humo_flet usa el adaptador qa_vistas.py
        r.no_cubierto.append("humo flet: qa.json no define flet.vistas (ni hay qa_vistas.py)")
        r.incompleto.append("humo flet sin hacer (qa.json sin vistas)")
        return
    script = Path(os.environ.get("NOVA_QA_HUMO_FLET") or HUMO_FLET)
    if not script.is_file():
        r.no_cubierto.append("humo flet: no existe humo_flet.py")
        r.incompleto.append("humo flet sin hacer (no existe humo_flet.py)")
        return
    if not py:
        r.no_cubierto.append("humo flet: no encuentro el Python del proyecto (NOVA_QA_PYTHON, 'python' de qa.json o .venv)")
        r.incompleto.append("humo flet sin hacer (sin Python del proyecto)")
        return
    salida = Path(tempfile.mkdtemp(prefix="nova_qa_humo_")) / "humo.json"
    cmd = [py, script, "--qa", _qa_path(raiz, qa), "--proyecto", raiz, "--salida", salida]
    if elegidas and not todas:
        cmd += ["--vistas", ",".join(dict.fromkeys(elegidas))]
    fx = flet.get("fixtures") or qa.get("fixtures")
    if fx:
        cmd += ["--fixtures", str((raiz / fx) if not os.path.isabs(str(fx)) else fx)]
    rc, out = _run(cmd, raiz, T_HUMO, {"PYTHONDONTWRITEBYTECODE": "1"})
    datos = None
    with contextlib.suppress(OSError, ValueError):
        datos = json.loads(salida.read_text(encoding="utf-8-sig"))
    shutil.rmtree(salida.parent, ignore_errors=True)
    if rc == 2 or (rc is None) or (datos is None and rc == 0):
        r.no_cubierto.append(f"humo flet: no se pudo ejecutar (codigo {rc}): {_cola(out, 200)}")
        r.incompleto.append("humo flet no se pudo ejecutar")
        return
    if datos is None:
        r.error("humo flet", f"humo_flet termino con codigo {rc} sin dejar resultado: {_cola(out, 250)}")
        return
    nv = 0
    for v in datos.get("vistas") or []:
        nv += 1
        for h in v.get("hallazgos") or []:
            txt = f"vista {v.get('vista')} ({v.get('rol')}): {h.get('mensaje')} [{h.get('donde', '')}]"
            if h.get("accion"):
                txt += f" tras: {h['accion']}"
            (r.error if h.get("gravedad") == "error" else r.aviso)("humo flet", txt[:300])
    if rc not in (0, 1):
        r.error("humo flet", f"humo_flet termino con codigo {rc}")
    elif rc == 1 and not any(e["paso"] == "humo flet" for e in r.errores):
        r.error("humo flet", "humo_flet marco errores sin detallarlos")
    r.no_cubierto += [f"humo flet: {x}" for x in datos.get("no_cubierto") or []]
    r.pasos.append(f"humo flet: {nv} vistas/roles, flet {datos.get('flet_version', '?')}, codigo {rc}")
    if rc == 0 and not any(e["paso"] == "humo flet" for e in r.errores):
        r.metricas["humo"].append(f"flet {nv} vistas/roles OK")


def _qa_path(raiz, qa) -> str:
    return str(qa.get("__ruta__", ""))


RE_RED_EXTERNA = re.compile(
    r"net::ERR_(NETWORK_CHANGED|INTERNET_DISCONNECTED|NAME_NOT_RESOLVED|NAME_RESOLUTION_FAILED|CONNECTION_\w+|TIMED_OUT|"
    r"ADDRESS_UNREACHABLE|NETWORK_ACCESS_DENIED|PROXY_CONNECTION_FAILED|TUNNEL_CONNECTION_FAILED|SSL_\w+|CERT_\w+|"
    r"EMPTY_RESPONSE|ABORTED|FAILED)")
RE_LOCAL = re.compile(r"(?i)(127\.0\.0\.1|localhost|file:)")


def _parte_externa(parte: str) -> bool:
    """Para salidas de un revisar.py antiguo (sin linea EXTERNO): un fallo que es solo un error de red de Chromium
    (net::ERR_*), sin mencion de host local, depende de la red y no del proyecto."""
    return bool(RE_RED_EXTERNA.search(parte)) and not RE_LOCAL.search(parte)


def clasificar_web(out: str, datos: dict | None) -> tuple[list[str], list[str]]:
    """Salida de revisar.py -> (errores locales, avisos externos). Las lineas `EXTERNO ...` y datos['externos'] son fallos de
    red de recursos de hosts externos (aviso, nunca error). Una linea REVISAR cuyo contenido son solo errores de red
    (net::ERR_*) de un revisar.py que no distingue hosts tambien se pasa a aviso. El resto (404 propio, JS roto) = error."""
    errores, externos = [], []
    nuevo = isinstance(datos, dict) and "externos" in datos
    for x in (datos or {}).get("externos") or []:
        if str(x) not in externos:
            externos.append(str(x))
    for linea in out.splitlines():
        if linea.startswith("EXTERNO"):
            t = " ".join(linea.split()[1:])
            if not nuevo and t:  # con revisar.py nuevo manda el JSON (sin duplicar)
                externos.append(t)
        elif linea.startswith("REVISAR"):
            t = " ".join(linea.split())
            fallos = [f.strip() for f in t.split(" ", 3)[-1].split(";") if f.strip()]
            consola = [c for f in fallos for c in (f.split(" | ") if f.startswith("errores de consola") else [f])]
            if not nuevo and consola and all(_parte_externa(c) or c.startswith("no carga") and "Timeout" in c for c in consola):
                externos.append(t[:250])
            else:
                errores.append(t[:250])
    return errores, externos


def _ejecutar_web(cmd, raiz):
    rc, out = _run(cmd, raiz, T_HUMO)
    datos = None
    for linea in reversed(out.splitlines()):
        if linea.startswith("{") and "revision_visual" in linea:
            with contextlib.suppress(ValueError):
                datos = json.loads(linea)
            break
    return rc, out, datos


def paso_web(raiz, tocados, qa, r: Res, rels):
    web = (qa or {}).get("web") or {}
    htmls = [p for p, rel in zip(tocados, rels) if p.suffix.lower() in (".html", ".htm")]
    otros = [p for p in tocados if p.suffix.lower() in EXT_WEB - {".html", ".htm"}]
    if not htmls and not otros:
        r.pasos.append("humo web: sin archivos web tocados")
        return
    if not REVISAR_WEB.is_file():
        r.no_cubierto.append("humo web: no existe revision_visual/revisar.py")
        r.incompleto.append("humo web sin hacer")
        return
    entrada = str(web.get("url") or raiz)
    cmd = [_python_nova(), REVISAR_WEB, entrada, "--sin-vista"]
    if not web.get("url"):
        carpeta = raiz
        if htmls:
            carpeta = htmls[0].parent
            cmd[2] = str(carpeta)
            cmd += ["--paginas", ",".join(sorted({h.name for h in htmls if h.parent == carpeta}))]
        else:
            htmls_raiz = list(raiz.glob("*.html"))
            if not htmls_raiz:
                r.no_cubierto.append("humo web: se tocaron css/js pero no hay .html en la raiz")
                return
            # 15/12: con solo css/js, solo las paginas que los enlazan (paginas_web); si no sale ninguna, todas
            try:
                if str(AQUI) not in sys.path:
                    sys.path.insert(0, str(AQUI))
                from paginas_web import paginas_afectadas
                paginas, motivo = paginas_afectadas(raiz, otros)
            except Exception as ex:  # noqa: BLE001 - el calculo nunca tumba el humo
                paginas, motivo = [], f"paginas_web fallo: {ex}"
            if paginas:
                cmd += ["--paginas", ",".join(paginas)]
                if "muestreo" in motivo:
                    r.pasos.append(f"humo web: {motivo}")
            else:
                cmd += ["--todas"]
    rc, out, datos = _ejecutar_web(cmd, raiz)
    errores, externos = clasificar_web(out, datos) if datos is not None else ([], [])
    if (datos is None or externos) and not _CORTE[0]:
        # 14/12: sin resultado (p. ej. un host externo colgo el humo) o con fallos de red externos: se repite UNA vez
        rc2, out2, datos2 = _ejecutar_web(cmd, raiz)
        if datos2 is not None:
            errores, ext2 = clasificar_web(out2, datos2)
            externos = list(dict.fromkeys([*externos, *ext2]))
            rc, out, datos = rc2, out2, datos2
        elif datos is None:
            out = out2
    if datos is None:
        r.no_cubierto.append("humo web: no hay navegador o revisar.py fallo: " + _cola(out, 200))
        r.incompleto.append("humo web no se pudo ejecutar")
        return
    if externos:
        hosts = "; ".join(x[:110] for x in externos[:4])
        r.aviso("humo web", f"recursos externos sin responder (red, no del proyecto; el humo se repitio una vez): {hosts}")
        r.no_cubierto.append("humo web: recursos de hosts externos (fuentes, CDN...) no comprobados por fallo de red")
    for e in errores:
        r.error("humo web", e)
    if errores:
        r.pasos.append(f"humo web: REVISAR ({len(errores)} capturas con problemas locales)")
    elif not str(datos.get("revision_visual", "")).startswith("OK") and not (externos and "externos" not in datos):
        r.error("humo web", str(datos.get("revision_visual", "")))
        r.pasos.append("humo web: " + str(datos.get("revision_visual", "")))
    else:
        r.pasos.append("humo web: OK" + (" (con avisos de red externos)" if externos else ""))
        r.metricas["humo"].append("web OK")


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _matar(proc: subprocess.Popen):
    if proc.poll() is not None:
        return
    sistema.matar_arbol(proc.pid)
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def _token_de(qa: dict, rol: str) -> tuple[str | None, str]:
    """(token, '') | (None, motivo). rol anonimo/publico no necesita token."""
    if rol in ("anonimo", "publico", ""):
        return "", ""
    for bloque in ("cuentas", "roles"):
        nombre = (((qa.get(bloque) or {}).get(rol)) or {}).get("token_env")
        if nombre:
            v = os.environ.get(str(nombre))
            return (v, "") if v else (None, f"falta la variable {nombre}")
    return None, "el rol no declara token_env"


def paso_backend(raiz, tocados, qa, py, r: Res, rels):
    b = (qa or {}).get("backend") or {}
    endpoints = b.get("endpoints") or []
    rutas = (qa or {}).get("rutas_codigo") or []
    vistas_arch = {str(a).replace("\\", "/") for v in ((qa or {}).get("flet") or {}).get("vistas", []) for a in v.get("archivos", [])}
    elegidos, todos = [], False
    for rel in rels:
        if not _pyes_de_codigo(rel, qa) or not _en_rutas(rel, rutas):
            continue
        hits = [e for e in endpoints if rel in [str(a).replace("\\", "/") for a in e.get("archivos", [])]]
        if hits:
            elegidos += hits
        elif rel not in vistas_arch:
            todos = True
    if not elegidos and not todos:
        r.pasos.append("humo backend: lo tocado no afecta a ningun endpoint")
        return
    if not qa or not b.get("arranque") or not endpoints:
        r.no_cubierto.append("humo backend: qa.json sin backend.arranque o endpoints")
        r.incompleto.append("humo backend sin hacer (falta backend en qa.json)")
        return
    if not py:
        r.no_cubierto.append("humo backend: no encuentro el Python del proyecto")
        r.incompleto.append("humo backend sin hacer (sin Python del proyecto)")
        return
    lista = endpoints if todos else list({id(e): e for e in elegidos}.values())
    puerto = _puerto_libre()
    cmd = [_expandir(c, python=py, puerto=puerto, proyecto=raiz) for c in b["arranque"]]
    cwd = raiz / b.get("cwd", ".")
    log = tempfile.NamedTemporaryFile(prefix="nova_qa_backend_", suffix=".log", delete=False)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PORT": str(puerto),
           **_entorno(raiz, qa, puerto=puerto)}
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=log, stderr=subprocess.STDOUT, **sistema.grupo_nuevo())
        base = f"http://127.0.0.1:{puerto}"
        listo = False
        fin = time.time() + T_BACKEND_ARRANQUE
        while time.time() < fin:
            if _FIN is not None and time.time() >= _FIN:  # plazo global agotado
                _CORTE[0] = True
                return
            if proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen(base + b.get("health", "/health"), timeout=2) as resp:
                    listo = resp.status < 500
            except urllib.error.HTTPError as ex:
                listo = ex.code < 500
                ex.close()
            except (OSError, ValueError):
                pass
            if listo:
                break
            time.sleep(0.5)
        if not listo:
            log.flush()
            cola = Path(log.name).read_text(encoding="utf-8", errors="replace")
            r.error("humo backend", f"el backend no arranco/respondio en {T_BACKEND_ARRANQUE} s: {_cola(cola, 300)}")
            return
        llamados = 0
        for e in lista:
            for rol in e.get("roles") or ["anonimo"]:
                if _FIN is not None and time.time() >= _FIN:  # plazo global agotado
                    _CORTE[0] = True
                    return
                token, motivo = _token_de(qa, rol)
                etiqueta = f"{e.get('metodo', 'GET')} {e.get('ruta')} como {rol}"
                if token is None:
                    r.no_cubierto.append(f"backend {etiqueta}: {motivo}")
                    continue
                cab = {"Authorization": f"Bearer {token}"} if token else {}
                cuerpo = e.get("cuerpo")
                if cuerpo is not None:
                    cab["Content-Type"] = "application/json"
                req = urllib.request.Request(base + str(e.get("ruta")), method=str(e.get("metodo", "GET")).upper(),
                                             headers=cab, data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
                try:
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        codigo = resp.status
                except urllib.error.HTTPError as ex:
                    codigo = ex.code
                    ex.close()
                except (OSError, ValueError) as ex:
                    r.error("humo backend", f"{etiqueta}: sin respuesta ({ex.__class__.__name__})")
                    continue
                llamados += 1
                esperado = e.get("espera", 200)
                esperado = esperado if isinstance(esperado, list) else [esperado]
                if codigo not in esperado:
                    r.error("humo backend", f"{etiqueta}: dio {codigo}, se esperaba {'/'.join(map(str, esperado))}")
        r.pasos.append(f"humo backend: {llamados} llamadas (usa la config del propio proyecto)")
        if not any(e["paso"] == "humo backend" for e in r.errores):
            r.metricas["humo"].append(f"backend {llamados} llamadas OK")
    finally:
        if proc is not None:
            _matar(proc)
        log.close()
        with contextlib.suppress(OSError):
            os.unlink(log.name)


def paso_flutter(raiz, tocados, r: Res):
    if not (raiz / "pubspec.yaml").is_file() or not any(p.suffix == ".dart" or p.name == "pubspec.yaml" for p in tocados):
        return
    fl = shutil.which("flutter")
    if not fl:
        r.no_cubierto.append("flutter analyze: flutter no esta en el PATH")
        r.incompleto.append("flutter analyze sin hacer")
        return
    rc, out = _run([fl, "analyze", "--no-fatal-infos", "--no-fatal-warnings"], raiz, T_FLUTTER)
    if rc == 0:
        r.pasos.append("flutter analyze: OK")
        r.metricas["humo"].append("flutter OK")
    elif rc is None:
        r.error("flutter", f"flutter analyze agoto el tiempo ({T_FLUTTER} s)")
    else:
        errs = [x.strip() for x in out.splitlines() if re.match(r"\s*error\b", x)]
        for x in (errs or [_cola(out, 250)])[:10]:
            r.error("flutter", x[:250])


def paso_expo(raiz, tocados, r: Res):
    """24/12: tipos, lint y tests del front (movil_expo.py), solo si se ha tocado algo de esa carpeta."""
    for c in EXPO.carpetas(raiz):
        suyos = [p for p in tocados if c in p.resolve().parents]
        if not suyos:
            continue
        for f in EXPO.revisar(c, suyos, correr=lambda cmd, cwd, tope: _run(cmd, cwd, tope, {"CI": "1", "NO_COLOR": "1", "FORCE_COLOR": "0"})):
            linea = f"{c.name} {f['que']}: {f['estado']}" + (f" ({f['detalle']})" if f["detalle"] else "")
            if f["estado"] == "FALLA":
                r.error("expo", linea[:350])
            elif f["estado"] == "OK":
                r.pasos.append(linea)
                r.metricas["humo"].append(f"{f['que']} OK")
            else:
                r.no_cubierto.append(linea[:250])
                r.incompleto.append(linea[:250])


# ------------------------------------------------------------------------------------------------ nivel 1
RE_SALUD = re.compile(r"""["'](/(?:health|healthz|health-check|salud|ping|status|ready|readyz|livez))/?["']""", re.I)
RE_RUTA_GET = re.compile(r"""(?:self\.path\s*==\s*|\.path\.startswith\()\s*["'](/[\w/\-{}.]*)["']""")


def _modulo_dotted(raiz: Path, p: Path) -> str:
    """Nombre importable de p: relativo a src/ si ahi no hay __init__.py, si no a la raiz del proyecto."""
    rel = p.resolve().relative_to(raiz.resolve())
    partes = list(rel.with_suffix("").parts)
    if partes and partes[0] == "src" and len(partes) > 1 and not (raiz / "src" / "__init__.py").is_file():
        partes = partes[1:]
    if partes and partes[-1] == "__init__":
        partes = partes[:-1]
    return ".".join(partes)


def _params(fn) -> tuple[list[str], list[str]]:
    """(todos los parametros posicionales sin self/cls, los obligatorios)."""
    a = fn.args
    pos = [x.arg for x in [*a.posonlyargs, *a.args] if x.arg not in ("self", "cls")]
    ndef = len(a.defaults)
    todos = [x for x in [*a.posonlyargs, *a.args]]
    oblig = [x.arg for x in (todos[:len(todos) - ndef] if ndef else todos) if x.arg not in ("self", "cls")]
    oblig += [x.arg for x, d in zip(a.kwonlyargs, a.kw_defaults) if d is None]
    return pos, oblig


def _es_vista_view(fn) -> bool:
    if fn.returns is not None and re.search(r"\bView\b", ast.unparse(fn.returns)):
        return True
    for n in ast.walk(fn):
        if isinstance(n, ast.Return) and isinstance(n.value, ast.Call):
            f = n.value.func
            if (isinstance(f, ast.Attribute) and f.attr == "View") or (isinstance(f, ast.Name) and f.id == "View"):
                return True
    return False


def _parece_vista(fn) -> bool:
    ret = ast.unparse(fn.returns) if fn.returns is not None else ""
    return bool(re.match(r"(?i)(construir_)?vista_|view_|build_.*view|crear_vista", fn.name)) and bool(re.search(r"\bft\.|Control|View", ret))


def _destinos_app(tree) -> set[str]:
    """Nombres pasados a ft.app(target=x) / ft.run(x) / flet.app(...)."""
    res = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("app", "run") \
                and isinstance(n.func.value, ast.Name) and n.func.value.id in ("ft", "flet"):
            for k in n.keywords:
                if k.arg == "target" and isinstance(k.value, ast.Name):
                    res.add(k.value.id)
            if n.args and isinstance(n.args[0], ast.Name):
                res.add(n.args[0].id)
    return res


def detectar_proyecto(raiz: Path, qa: dict | None = None) -> dict:
    """Lo que de verdad hay en el proyecto (nunca rutas inventadas): vistas flet, API, tests y web."""
    raiz = raiz.resolve()
    det = {"vistas": [], "vistas_con_parametros": [], "flet": False, "api": None, "tests": None, "web": [], "notas": [],
           "codigo_dirs": [], "codigo_raiz": False}
    py = _py_del_proyecto(raiz)
    codigo = [p for p in py if not _es_test(p) and not set(p.relative_to(raiz).parts[:-1]) & {"tests", "test"}]
    tests = [p for p in py if p not in codigo]
    dirs, hay_raiz = [], False
    for p in codigo:
        partes = p.relative_to(raiz).parts
        if len(partes) == 1:
            hay_raiz = True
        elif partes[0] not in dirs:
            dirs.append(partes[0])
    det["codigo_dirs"], det["codigo_raiz"] = sorted(dirs), hay_raiz
    grafo = GrafoImports(raiz, qa)
    api = None
    for p in codigo:
        try:
            txt = p.read_text(encoding="utf-8-sig", errors="replace")
            tree = ast.parse(txt)
        except (SyntaxError, ValueError, OSError):
            continue
        rel = p.relative_to(raiz).as_posix()
        usa_flet = bool(re.search(r"(?m)^\s*(import flet\b|from flet\b)", txt))
        if usa_flet:
            det["flet"] = True
            destinos = _destinos_app(tree)
            for fn in tree.body:
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                pos, oblig = _params(fn)
                es_app = fn.name in destinos
                if p.name == "qa_vistas.py" and p.parent == raiz and fn.name.startswith("vista_"):
                    arch = [rel] + sorted(_rel(raiz, grafo.archivos[k]) for k in grafo.cierre(p)
                                          if grafo.archivos[k].stem in (fn.name, "vista_" + fn.name[6:], fn.name[6:]))
                    det["vistas"].append({"nombre": fn.name[6:], "modulo": "qa_vistas", "funcion": fn.name,
                                          "args": pos or ["page"], "archivos": list(dict.fromkeys(arch))})
                elif es_app or _es_vista_view(fn):
                    if set(oblig) - {"page", "sesion"}:
                        det["vistas_con_parametros"].append(f"{rel}:{fn.name}({', '.join(oblig)})")
                    else:
                        nom = re.sub(r"\W+", "_", f"{_modulo_dotted(raiz, p)}_{fn.name}").strip("_")
                        det["vistas"].append({"nombre": nom, "modulo": _modulo_dotted(raiz, p), "funcion": fn.name,
                                              "args": [x for x in pos if x in ("page", "sesion")] or ["page"], "archivos": [rel]})
                elif _parece_vista(fn) and set(oblig) - {"page"}:
                    det["vistas_con_parametros"].append(f"{rel}:{fn.name}({', '.join(oblig)})")
        # ---- API
        ctx = None
        if re.search(r"(?m)^\s*(from http\.server import|import http\.server)", txt) and re.search(r"BaseHTTPRequestHandler|HTTPServer", txt):
            ctx = "http.server"
        elif re.search(r"(?m)^\s*(from fastapi import|import fastapi)", txt) and re.search(r"(?m)^\w+\s*=\s*(fastapi\.)?FastAPI\(", txt):
            ctx = "fastapi"
        elif re.search(r"(?m)^\s*(from flask import|import flask)", txt) and re.search(r"(?m)^\w+\s*=\s*(flask\.)?Flask\(", txt):
            ctx = "flask"
        if ctx:
            lanza = ctx != "http.server" or ("serve_forever" in txt or re.search(r"HTTPServer\(", txt))
            if api is None or (lanza and not api["lanza"]):
                api = {"tipo": ctx, "archivo": rel, "dotted": _modulo_dotted(raiz, p), "lanza": bool(lanza),
                       "principal": bool(re.search(r"""if\s+__name__\s*==\s*["']__main__["']""", txt)), "txt": txt}
    if api:
        det["api"] = _api_sugerida(raiz, api, codigo)
    # ---- tests
    if tests:
        deps = ""
        for f in list(raiz.glob("requirements*.txt")) + [raiz / "pyproject.toml"]:
            with contextlib.suppress(OSError):
                deps += f.read_text(encoding="utf-8", errors="replace")[:60000]
        textos = ""
        for t in tests[:60]:
            with contextlib.suppress(OSError):
                textos += t.read_text(encoding="utf-8", errors="replace")[:20000]
        usa_pytest = bool(re.search(r"(?im)^\s*pytest\b", deps) or re.search(r"(?m)^(import pytest|from pytest)", textos)) \
            and "unittest" not in textos
        carpeta = raiz / "tests"
        if usa_pytest:
            cmd = ["{python}", "-m", "pytest", "-q"] + (["tests"] if carpeta.is_dir() else [])
        elif carpeta.is_dir() and any(_es_test(t) for t in carpeta.rglob("*.py")):
            cmd = ["{python}", "-m", "unittest", "discover", "-s", "tests"] + (["-t", "."] if (carpeta / "__init__.py").is_file() else [])
        else:
            cmd = ["{python}", "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"]
        det["tests"] = cmd
    # ---- web
    for p in _recorrer_carpeta(raiz, 3):
        if p.suffix.lower() in (".html", ".htm") and not (set(p.relative_to(raiz).parts[:-1]) & {"templates", "assets"}):
            det["web"].append(p.relative_to(raiz).as_posix())
    det["web"] = sorted(det["web"])[:20]
    adaptadas = {v["nombre"] for v in det["vistas"] if v.get("modulo") == "qa_vistas"}
    det["vistas_con_parametros"] = [x for x in det["vistas_con_parametros"]
                                    if not any(re.search(rf"[:_]{re.escape(n)}\(", x) for n in adaptadas)]
    if det["vistas_con_parametros"] and not (raiz / "qa_vistas.py").is_file():
        det["notas"].append("Hay vistas Flet que necesitan datos ademas de page (" + ", ".join(det["vistas_con_parametros"][:6]) +
                            "): no se inventan. Crea qa_vistas.py (adaptador) con datos de la capa de datos del proyecto y "
                            "funciones vista_* que devuelvan la vista; luego vuelve a pasar el QA.")
    elif det["vistas_con_parametros"]:
        det["notas"].append("Vistas con parametros sin cubrir por qa_vistas.py: " + ", ".join(det["vistas_con_parametros"][:6]))
    return det


def _api_sugerida(raiz: Path, api: dict, codigo: list[Path]) -> dict:
    txt, tipo = api["txt"], api["tipo"]
    out = {"tipo": tipo, "archivo": api["archivo"], "arranque": None, "health": None, "entorno": {}, "notas": [], "rutas": []}
    m = RE_SALUD.search(txt)
    if m:
        out["health"] = m.group(1)
    if tipo == "http.server":
        out["rutas"] = sorted(dict.fromkeys(RE_RUTA_GET.findall(txt)))[:15]
        if api["lanza"] and api["principal"]:
            out["arranque"] = ["{python}", "-m", api["dotted"]] if api["dotted"] and "." in api["dotted"] else ["{python}", api["archivo"]]
        elif api["lanza"]:
            out["notas"].append(f"El servidor http.server esta en {api['archivo']} pero no se ve como arrancarlo (sin bloque __main__).")
        # puerto: variable de entorno que lee el propio proyecto (p. ej. config.PUERTO = int(os.environ.get("X", "8765")))
        for p in codigo:
            with contextlib.suppress(OSError):
                t = p.read_text(encoding="utf-8", errors="replace")
                mm = re.search(r"""(?m)^\s*\w*(?:PORT|PUERTO)\w*\s*=\s*(?:int\()?os\.(?:environ\.get|getenv)\(\s*["'](\w+)["']""", t)
                if mm:
                    out["entorno"][mm.group(1)] = "{puerto}"
                    break
        if out["arranque"] and not out["entorno"]:
            out["notas"].append("No se ve de que variable de entorno lee el servidor su puerto: el humo usa un puerto libre ({puerto}) y "
                                "el servidor tiene que respetarlo; ajusta backend.arranque/entorno.")
    else:
        app = re.search(r"(?m)^(\w+)\s*=\s*(?:fastapi\.|flask\.)?(?:FastAPI|Flask)\(", txt)
        var = app.group(1) if app else "app"
        if tipo == "fastapi" and api["dotted"]:
            out["arranque"] = ["{python}", "-m", "uvicorn", f"{api['dotted']}:{var}", "--port", "{puerto}"]
            out["rutas"] = sorted(dict.fromkeys(re.findall(rf"""@{var}\.get\(\s*["'](/[^"']*)["']""", txt)))[:15]
        elif tipo == "flask" and api["dotted"]:
            out["arranque"] = ["{python}", "-m", "flask", "--app", api["dotted"], "run", "--port", "{puerto}"]
            out["rutas"] = sorted(dict.fromkeys(re.findall(rf"""@{var}\.(?:route|get)\(\s*["'](/[^"']*)["']""", txt)))[:15]
    if out["arranque"] is None and not out["notas"]:
        out["notas"].append(f"API {tipo} en {api['archivo']}: no se puede deducir el comando de arranque; escribelo en backend.arranque.")
    if not out["health"]:
        out["notas"].append("No se ve un endpoint de salud (/health, /salud...) en el codigo: elige una ruta GET publica como backend.health.")
    return out


def plantilla_rellena(raiz: Path, nombre: str, plataformas: set[str], py: Path | None, qa: dict | None = None) -> dict | None:
    """qa.sugerido.json con lo que de verdad se detecta en el proyecto. Si no se detecta nada concreto (ni vistas flet, ni API,
    ni tests, ni web) devuelve None y NO se escribe nada. Nunca rutas inventadas."""
    det = detectar_proyecto(raiz, qa)
    api = det["api"]
    plat = []
    if det["vistas"] or det["vistas_con_parametros"]:
        plat.append("flet")
    if api:
        plat.append("backend")
    if det["web"]:
        plat.append("web")
    if not (plat or det["tests"]):
        return None
    out: dict = {"_comentario": "Detectado por QA nivel 1 en el codigo real del proyecto; revisalo, completa lo que falte (ver QA_JSON.md) "
                                "y guardalo como qa.json en la raiz del repo",
                 "nombre": nombre, "plataformas": plat}
    if py:
        with contextlib.suppress(ValueError):
            out["python"] = py.relative_to(raiz).as_posix()
    if det["codigo_raiz"] or not det["codigo_dirs"]:
        out["rutas_codigo"] = ["."]
    else:
        out["rutas_codigo"] = det["codigo_dirs"]
    entorno = dict(api["entorno"]) if api else {}
    if entorno:
        out["entorno"] = entorno
    if det["vistas"]:
        out["flet"] = {"vistas": det["vistas"], "explorar_clics": 2, "max_clics": 80}
    if api and api["arranque"]:
        b = {"arranque": api["arranque"], "cwd": ".", "endpoints": []}
        if api["health"]:
            b["health"] = api["health"]
        out["backend"] = b
    if det["web"]:
        out["web"] = {"rutas": det["web"]}
    if det["tests"]:
        out["tests"] = {"comando": det["tests"]}
    notas = list(det["notas"])
    if api:
        notas += api["notas"]
        if api["rutas"]:
            notas.append("Rutas GET vistas en el codigo (no verificadas, no se meten como endpoints): " + ", ".join(api["rutas"]))
        if api["arranque"]:
            notas.append("backend.endpoints queda vacio: anade los endpoints reales con su rol y codigo esperado.")
    if det["flet"] and not det["vistas"]:
        notas.append("Hay codigo Flet pero ninguna vista abrible sin datos: ver la nota del adaptador qa_vistas.py.")
    if notas:
        out["_notas"] = notas
    return out


def _segundos_max(cli, qa) -> float:
    """Precedencia: --max-segundos (CLI) > "max_segundos" en qa.json > env NOVA_QA_MAX_S > 90."""
    def _ok(v):
        return not isinstance(v, bool) and isinstance(v, (int, float)) and v > 0
    if _ok(cli):
        return cli
    if isinstance(qa, dict) and _ok(qa.get("max_segundos")):
        return qa["max_segundos"]
    with contextlib.suppress(TypeError, ValueError):
        v = float(os.environ.get("NOVA_QA_MAX_S", ""))
        if v > 0:
            return v
    return MAX_SEGUNDOS_DEF


def nivel1(proyecto, archivos=None, desde=None, sin_humo=False, max_segundos=None, forzar=False) -> dict:
    global _FIN
    try:
        return _nivel1(proyecto, archivos, desde, sin_humo, max_segundos, forzar)
    finally:
        _FIN = None
        _CORTE[0] = False


def _nivel1(proyecto, archivos, desde, sin_humo, max_segundos, forzar) -> dict:
    global _FIN
    t0 = time.time()
    _CORTE[0] = False
    raiz = raiz_de(proyecto)
    if raiz is None:
        return {"resultado": "INCOMPLETO", "errores": [], "motivos": ["la ruta no esta dentro de un repo git"], "informe": ""}
    nombre = nombre_proyecto(raiz)
    r = Res()
    ruta_qa = buscar_qa_json(raiz)
    qa = None
    if ruta_qa:
        try:
            qa = json.loads(ruta_qa.read_text(encoding="utf-8-sig"))
            for e in validar_qa(qa):
                r.error("qa.json", e)
            if isinstance(qa, dict):
                qa["__ruta__"] = str(ruta_qa)
            else:
                qa = None
        except (OSError, ValueError) as ex:
            r.error("qa.json", f"no se puede leer {ruta_qa}: {ex.__class__.__name__}")
            qa = None
    qa_ok = qa if qa and not any(e["paso"] == "qa.json" for e in r.errores) else None
    detectadas = detectar_plataformas(raiz)
    plataformas = detectadas | set((qa or {}).get("plataformas") or [])
    tocados = archivos_tocados(raiz, [a.strip() for a in archivos.split(",")] if isinstance(archivos, str) else archivos, desde)
    rels = [_rel(raiz, p) for p in tocados]
    hashes = {rel: _sha1(p) for rel, p in zip(rels, tocados)}
    py, _origen = python_proyecto(raiz, qa_ok)
    maximo = _segundos_max(max_segundos, qa_ok)
    qa_sha = ""
    if ruta_qa:
        with contextlib.suppress(OSError):
            qa_sha = _sha1(ruta_qa)
    # 14/12: no repetir con el mismo sello (mismos archivos y hashes, mismo qa.json, mismo --sin-humo)
    s_prev = leer_sello(raiz)
    if (not forzar and hashes and s_prev and s_prev.get("resultado") == "OK" and _n(s_prev.get("proyecto", "")) == _n(raiz)
            and s_prev.get("archivos") == hashes and s_prev.get("qa_json_sha", "") == qa_sha
            and bool(s_prev.get("sin_humo", False)) == bool(sin_humo)):
        return {"proyecto": str(raiz), "nombre": nombre, "resultado": "OK", "repetido": True, "hora": s_prev.get("hora", ""),
                "archivos": rels, "pasos": [], "errores": [], "avisos": [], "no_cubierto": [], "incompleto": [],
                "segundos": 0.0, "informe": str(s_prev.get("informe", "")), "sello": str(ruta_sello(raiz))}
    _FIN = t0 + maximo

    if not tocados:
        r.no_cubierto.append("no hay archivos tocados que probar")
    sugerida = None
    if qa is None and not ruta_qa:
        try:
            sugerida = plantilla_rellena(raiz, nombre, plataformas, py)
        except Exception as ex:  # la deteccion nunca debe tirar el QA
            r.no_cubierto.append(f"qa.sugerido.json: la deteccion fallo ({ex.__class__.__name__})")
        if sugerida:
            r.incompleto.append("falta qa.json (se deja qa.sugerido.json con lo detectado en la carpeta del informe)")
        else:
            r.incompleto.append("falta qa.json (no se detecto nada concreto que sugerir: ni vistas flet, ni API, ni tests, ni web)")
            r.no_cubierto.append("qa.sugerido.json: no se escribe porque no se detecto nada concreto en el proyecto")
    cortados: list[str] = []

    def _paso(nombre, fn, *a):
        """Ejecuta un paso respetando el plazo global; si el plazo lo corta, se descarta lo que anotara (no es FALLA)."""
        if _CORTE[0] or time.time() >= _FIN:
            _CORTE[0] = True
            cortados.append(nombre)
            return
        antes = (len(r.errores), len(r.avisos), len(r.no_cubierto), len(r.incompleto), len(r.pasos),
                 r.metricas["tests"], list(r.metricas["humo"]))
        fn(*a)
        if _CORTE[0]:
            del r.errores[antes[0]:], r.avisos[antes[1]:], r.no_cubierto[antes[2]:], r.incompleto[antes[3]:], r.pasos[antes[4]:]
            r.metricas["tests"], r.metricas["humo"] = antes[5], antes[6]
            cortados.append(nombre)

    _paso("lint", paso_lint, raiz, tocados, r)
    _paso("secretos", paso_secretos, raiz, tocados, r)
    _paso("jdbc", paso_jdbc, raiz, tocados, r)
    _paso("tests", paso_tests, raiz, tocados, qa_ok, py, r)
    if sin_humo:
        r.no_cubierto.append("humo: omitido con --sin-humo")
        r.incompleto.append("humo omitido con --sin-humo")
    else:
        if "flet" in plataformas:
            _paso("humo flet", paso_flet, raiz, tocados, qa_ok, py, r, rels)
        if "backend" in plataformas:
            _paso("humo backend", paso_backend, raiz, tocados, qa_ok, py, r, rels)
        if "web" in plataformas:
            _paso("humo web", paso_web, raiz, tocados, qa_ok, r, rels)
        if "flutter" in plataformas:
            _paso("flutter", paso_flutter, raiz, tocados, r)
        if "expo" in plataformas:
            _paso("expo", paso_expo, raiz, tocados, r)
        if "android" in plataformas and any(p.suffix in (".kt", ".java") for p in tocados):
            r.no_cubierto.append("android: sin humo automatico en nivel 1")
    paso_tipos(raiz, tocados, py, r)
    if cortados:
        r.incompleto.append(f"tiempo agotado ({maximo:g} s): sin pasar {', '.join(cortados)}")
    resultado = "FALLA" if r.errores else ("INCOMPLETO" if r.incompleto else "OK")

    carpeta = carpeta_qa(raiz)
    carpeta.mkdir(parents=True, exist_ok=True)
    marca = datetime.fromtimestamp(t0)
    informe_md = carpeta / f"INFORME_QA_N1_{marca:%Y%m%d-%H%M%S}.md"
    informe_json = informe_md.with_suffix(".json")
    sugerido = ""
    if sugerida:
        s = carpeta / "qa.sugerido.json"
        s.write_text(json.dumps(sugerida, indent=2, ensure_ascii=False), encoding="utf-8")
        sugerido = str(s)
    resumen = [f"[{e['paso']}] {e['mensaje']}"[:300] for e in r.errores[:MAX_ERRORES_CONSOLA]]
    datos = {"proyecto": str(raiz), "nombre": nombre, "resultado": resultado, "hora": marca.isoformat(timespec="seconds"),
             "plataformas": sorted(plataformas), "qa_json": str(ruta_qa or ""), "archivos": rels, "pasos": r.pasos,
             "errores": r.errores, "avisos": r.avisos, "no_cubierto": r.no_cubierto, "incompleto": r.incompleto,
             "segundos": round(time.time() - t0, 1), "plantilla_sugerida": sugerido, "metricas": r.metricas,
             "cortado": bool(cortados), "sin_cubrir_por_tiempo": cortados, "max_segundos": maximo}
    informe_json.write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")
    informe_md.write_text(_markdown(datos), encoding="utf-8")
    sello = {"proyecto": str(raiz), "hora": datos["hora"], "ts": t0, "resultado": resultado, "archivos": hashes,
             "resumen": resumen or r.incompleto[:5], "informe": str(informe_md), "qa_json_sha": qa_sha,
             "sin_humo": bool(sin_humo)}
    ruta_s = carpeta / NOMBRE_SELLO
    tmp = ruta_s.with_name(NOMBRE_SELLO + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(sello, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ruta_s)
    datos["informe"] = str(informe_md)
    datos["sello"] = str(ruta_s)
    return datos


def _markdown(d: dict) -> str:
    L = [f"# QA nivel 1: {d['resultado']}", "",
         f"- Proyecto: {d['nombre']} (`{d['proyecto']}`)", f"- Hora: {d['hora']} ({d['segundos']} s)",
         f"- Plataformas: {', '.join(d['plataformas']) or 'ninguna detectada'}",
         f"- qa.json: {d['qa_json'] or 'NO HAY'}", "", "## Archivos probados", ""]
    L += [f"- {a}" for a in d["archivos"][:60]] or ["- (ninguno)"]
    L += ["", "## Pasos", ""] + [f"- {p}" for p in d["pasos"]]
    L += ["", f"## Errores ({len(d['errores'])})", ""]
    L += [f"- [{e['paso']}] {e['mensaje']}" for e in d["errores"]] or ["- ninguno"]
    L += ["", f"## Avisos ({len(d['avisos'])})", ""] + ([f"- [{e['paso']}] {e['mensaje']}" for e in d["avisos"]] or ["- ninguno"])
    if d["incompleto"]:
        L += ["", "## Por que INCOMPLETO", ""] + [f"- {x}" for x in d["incompleto"]]
    if d["plantilla_sugerida"]:
        L += ["", f"Plantilla rellenada para completar: `{d['plantilla_sugerida']}`"]
    L += ["", "## No cubierto", ""] + ([f"- {x}" for x in d["no_cubierto"]] or ["- nada declarado como no cubierto"])
    return "\n".join(L) + "\n"


# ------------------------------------------------------------------------------------------------ CLI
def linea_nivel1(d: dict) -> str:
    """Salida de UNA linea de un nivel 1 sin errores ni incompleto (OK, repetido o cortado). Empieza por `QA NIVEL 1: `."""
    if d.get("cortado") and d["resultado"] == "INCOMPLETO":
        return (f"QA NIVEL 1: CORTADO por tiempo ({d.get('max_segundos', MAX_SEGUNDOS_DEF):g} s): sin pasar "
                f"{', '.join(d.get('sin_cubrir_por_tiempo') or ['?'])}. Acota con --archivos o sube \"max_segundos\" en qa.json.")
    if d.get("repetido"):
        return f"QA NIVEL 1: OK (sin cambios desde el sello de {str(d.get('hora', ''))[11:19] or '?'}; no se repite)"
    m = d.get("metricas") or {}
    partes = [f"{len(d.get('archivos') or [])} archivos"]
    if m.get("tests"):
        partes.append(f"tests: {m['tests']}")
    if m.get("humo"):
        partes.append(f"humo: {', '.join(m['humo'])} ({d.get('segundos', 0):g} s)")
    else:
        partes.append(f"{d.get('segundos', 0):g} s")
    linea = "QA NIVEL 1: OK · " + " · ".join(partes)
    if d.get("no_cubierto"):
        linea += f" · no cubierto: {len(d['no_cubierto'])} (en el informe)"
    return linea[:200]


def main(argv=None) -> int:
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["nivel3"]:  # 14/12 (fase 1b): plantilla y validacion del informe QA_N3 -> nivel3.py
        import importlib.util

        spec = importlib.util.spec_from_file_location("nova_nivel3_cli", AQUI / "nivel3.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.main(argv[1:])
    if argv[:1] == ["nivel2"]:  # 14/12 (fase 2): QA por partes -> nivel2.py
        import importlib.util

        spec = importlib.util.spec_from_file_location("nova_nivel2_cli", AQUI / "nivel2.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.main(argv[1:])
    ap = argparse.ArgumentParser(description="QA por niveles de Nova")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n1 = sub.add_parser("nivel1")
    n1.add_argument("--proyecto", required=True)
    n1.add_argument("--archivos", default="")
    n1.add_argument("--desde", default="")
    n1.add_argument("--sin-humo", action="store_true")
    n1.add_argument("--json", action="store_true")
    n1.add_argument("--max-segundos", type=float, default=None, help="tiempo maximo de la pasada (def.: qa.json, NOVA_QA_MAX_S o 90)")
    n1.add_argument("--forzar", action="store_true", help="pasar aunque el sello ya cubra estos archivos sin cambios")
    sub.add_parser("nivel2", help="QA por partes (nivel2.py)")
    sub.add_parser("nivel3", help="plantilla y validacion del informe QA_N3 (nivel3.py)")
    a = ap.parse_args(argv)
    d = nivel1(a.proyecto, a.archivos or None, a.desde or None, a.sin_humo, a.max_segundos, a.forzar)
    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=1))
    elif d["resultado"] == "OK" or (d.get("cortado") and d["resultado"] == "INCOMPLETO" and not d["errores"]):
        print(linea_nivel1(d))
    else:
        print(f"QA NIVEL 1: {d['resultado']}")
        for e in d["errores"][:MAX_ERRORES_CONSOLA]:
            print(f"- [{e['paso']}] {e['mensaje']}"[:300])
        if len(d["errores"]) > MAX_ERRORES_CONSOLA:
            print(f"- ... y {len(d['errores']) - MAX_ERRORES_CONSOLA} errores mas (en el informe)")
        for m in (d.get("incompleto") or d.get("motivos") or [])[:5] if not d["errores"] else []:
            print(f"- incompleto: {m}")
        if d.get("informe"):
            print(f"Informe: {d['informe']}")
    return {"OK": 0, "FALLA": 1}.get(d["resultado"], 2)


if __name__ == "__main__":
    sys.exit(main())
