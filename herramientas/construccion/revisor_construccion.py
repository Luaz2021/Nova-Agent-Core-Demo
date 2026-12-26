"""revisor_construccion.py - revisor automatico de construccion segura (0 tokens, solo libreria estandar).

Uso:
  revisor_construccion.py <carpeta> [--informe ruta.md] [--json] [--quien nova|claude] [--sin-externas]
  revisor_construccion.py --matriz            (imprime la matriz de cobertura de los niveles 0-10 en Markdown)

CUANDO USARLO: al hacer commit o al entregar. NO en cada escritura (es un revisor de cierre, no un linter de editor).

Parte [A] de la checklist (investigaciones/construccion_segura_2026-12-13.md). Tres grados:
  BLOQUEA  solo lo seguro (secretos, .env sin ignorar, reglas abiertas, RLS ausente...). Sale con codigo 1.
  AVISA    dudoso: no para el commit, pero hay que mirarlo.
  NOTA     informativo.
Excepciones: <carpeta>/.revisor_excepciones, una por linea:  "<id_regla> <ruta_glob> # motivo" (motivo >= 5 letras;
sin motivo la excepcion se ignora y sale un AVISA). Las aplicadas se listan en el informe.
Nunca se escribe el valor de un secreto (ni en consola ni en el informe).
Informe: <carpeta>/REVISION_CONSTRUCCION.md (o <carpeta>/2_versiones/pruebas/ si existe), con la parte [M] para la
revision cruzada y la TABLA DE COBERTURA por nivel de pentest (lo no comprobado no sale como OK).
--sin-externas: no lanza gitleaks, osv-scanner, pip-audit, npm audit, lint-imports ni semgrep (tests / sin red).
Semgrep (reglas propias en semgrep/endurecimiento.yml, sin red) solo corre con herramientas externas; sus hallazgos llevan "[semgrep]".
"""
from __future__ import annotations

import argparse
import ast
import configparser
import fnmatch
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import _grafo  # noqa: E402
import matriz_niveles as MN  # noqa: E402
sys.path.append(str(Path(__file__).resolve().parents[1] / "seguridad"))
from tmp_semgrep import tmp_semgrep_por_defecto  # noqa: E402
from revisor_php import REGLAS_PHP, ReglasPHP  # noqa: E402

REGLAS = {
    "SECRETO": "Secretos en archivos (escaner de entropia + gitleaks)",
    "SECRETO_HISTORIAL": "Secretos en el historial de git (gitleaks git)",
    "PREFIJO_PUBLICO": "Variable secreta con prefijo publico (VITE_, NEXT_PUBLIC_...)",
    "ENV_SIN_IGNORAR": ".env / .pem / credenciales sin ignorar por .gitignore",
    "FIREBASE_ABIERTO": "Reglas de Firebase abiertas",
    "SERVICE_ROLE_CLIENTE": "service_role en codigo de cliente",
    "SUPABASE_SIN_RLS": "Tabla de Supabase sin row level security",
    "CAPAS": "Capas o modulos que importan lo que no deben",
    "SIN_CAPAS": "Sin contrato de capas",
    "DEPENDENCIAS": "Dependencias con vulnerabilidades o sin poder revisarse",
    "LOCKFILE": "Dependencias sin versiones fijadas / sin lockfile",
    "LOG_SECRETO": "Logs con contrasenas o tokens",
    "SIN_ARQUITECTURA": "Falta ARQUITECTURA.md",
    "EXCEPCION_SIN_MOTIVO": "Excepcion sin motivo",
    "DEBUG_ACTIVO": "Modo debug encendido",
    "SRI_CDN": "Script o css de CDN sin integrity (SRI)",
    "SQL_CONCATENADO": "SQL construido con texto (f-string, +, %, format)",
    "SIN_RATE_LIMIT": "Framework web sin libreria de limite de peticiones",
    "SIN_CABECERAS": "Framework web sin rastro de cabeceras de seguridad",
    "SIN_TEST_PERMISOS": "Hay usuarios/roles pero ningun test de permisos",
    "SIN_BACKUP": "Hay base de datos sin copias de seguridad documentadas",
    "ACTIONS_INSEGURAS": "GitHub Actions sin fijar por SHA o sin permissions",
    "DOCKER_INSEGURO": "Docker con root, --privileged o docker.sock",
    "HASH_DEBIL": "md5/sha1 aplicado a contrasenas (sin sal ni KDF)",
    "TRAZA_AL_CLIENTE": "Traza o texto de una excepcion devuelto en la respuesta",
    "CORS_ABIERTO": "CORS abierto a cualquier origen (Access-Control-Allow-Origin: *)",
    "ESCUCHA_TODAS": "Servidor ligado a 0.0.0.0 (todas las interfaces)",
    "LOGIN_SIN_LIMITE": "Hay login y ningun rastro de limite de intentos",
    "DESERIALIZACION_INSEGURA": "eval/exec, pickle, yaml.load o comandos con datos que no son literales (BLOQUEA si vienen de la peticion)",
    "XFF_SIN_PROXY": "Se lee X-Forwarded-For / X-Real-IP sin configurar proxies de confianza",
    "RUTA_SENSIBLE_SIN_LIMITE": "Ruta sensible (login, registro, recuperar, buscar, exportar) sin limitador de peticiones",
    "CACHE_PRIVADA": "Respuestas con sesion en cache publica o sin Cache-Control private; cabeceras reenviadas sin validar",
    "CORS_CREDENCIALES": "CORS con origen comodin (*) y credenciales a la vez",
    "IDOR_SIN_PROPIETARIO": "Ruta que consulta por id sin comprobar el propietario (heuristica)",
    "LISTADO_SIN_LIMITE": "Listado sin paginar o parametro de pagina sin maximo",
    "HTTP_SIN_TIMEOUT": "Llamada saliente (requests, urlopen, httpx) sin timeout",
    "SUBIDA_SIN_LIMITE": "Subida de archivos sin limite de tamano o con el nombre del cliente sin sanear",
    "COOKIE_SIN_FLAGS": "Cookie sin httponly, secure o samesite",
    "SECRETO_DEBIL": "SECRET_KEY / JWT_SECRET escrito en el codigo con un valor fijo",
    "REGEX_SIN_TOPE": "Regex peligrosa (ReDoS) o aplicada a texto de la peticion sin tope de largo",
    "CUERPO_SIN_LIMITE": "FastAPI/Starlette/Flask sin limite del tamano del cuerpo de la peticion",
    "DOCS_EXPUESTOS": "FastAPI con /docs, /redoc u /openapi.json activos (o sub-app montada sin desactivarlos)",
    "XFF_COMODIN": "--forwarded-allow-ips con comodin (*): se cree cualquier X-Forwarded-For",
    "SEMGREP_SSRF": "SSRF: URL de la peticion llega a requests/httpx sin lista blanca (semgrep, reglas propias)",
    "SEMGREP_RUTA_ARCHIVO": "Path traversal: nombre de la peticion llega a open/send_file (semgrep, reglas propias)",
    "SEMGREP_JWT_SIN_FIRMA": "jwt.decode sin verificar la firma o sin algorithms (semgrep, reglas propias)",
    "SEMGREP_PHP_DESERIALIZACION": "PHP: unserialize/eval/exec con datos de la peticion (semgrep, flujo de datos, reglas propias)",
    "SEMGREP_PHP_SQL": "Laravel/PHP: dato de la peticion llega a DB::raw/whereRaw/query (semgrep, flujo de datos, reglas propias)",
    "SEMGREP_PHP_ASIGNACION_MASIVA": "Laravel: $request->all() llega a create/update/fill (semgrep, reglas propias)",
    **REGLAS_PHP,
}

EXT_BIN = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".woff", ".woff2", ".ttf", ".eot", ".mp4",
           ".mp3", ".pdf", ".zip", ".gz", ".exe", ".dll", ".so", ".pyc", ".db", ".sqlite", ".sqlite3", ".bin", ".jar", ".apk"}
EXT_CODIGO = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".html", ".htm", ".php"}
EXT_CLIENTE = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".html", ".htm"}
EXT_TEXTO_VARS = EXT_CODIGO | {".json", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".env", ".txt", ".sh", ".ps1", ".cjs"}
DIRS_CLIENTE = {"src", "app", "public", "frontend", "client", "ui", "web", "www", "components"}
DIRS_SERVIDOR = {"server", "backend", "functions", "supabase", "scripts", "edge-functions", "tests", "test"}
EJEMPLO_ENV = {".env.example", ".env.sample", ".env.template", ".env.dist"}
GRADOS = ("BLOQUEA", "AVISA", "NOTA")
INFORME_NOMBRE = "REVISION_CONSTRUCCION.md"
REGLAS_NOTA_CUENTA = {"ESCUCHA_TODAS"}  # reglas cuyo grado es NOTA pero que cuentan como hallazgo en la tabla de cobertura

CHECKLIST_M = [
    (2, "Hay un ADR por cada decision estructural."),
    (3, "Cada modulo tiene una interfaz publica; nadie toca tablas o clases internas de otro."),
    (4, "Cada microservicio esta justificado (escala, equipos, despliegue)."),
    (6, "Modulos por dominio de negocio, no solo por capas tecnicas."),
    (10, "Credenciales leidas del entorno o de un gestor, no de constantes."),
    (11, "Hay procedimiento de rotacion de claves."),
    (13, "Ninguna clave de administrador (service_role o similar) en el navegador."),
    (14, "Datos personales minimizados y con plazo de borrado."),
    (15, "Todas las rutas comprueban permisos en el servidor (denegar por defecto)."),
    (16, "Cada acceso a un objeto comprueba que es del usuario (API1 / IDOR)."),
    (17, "Las respuestas devuelven solo los campos necesarios (API3)."),
    (20, "Tests automaticos de que el usuario A no lee ni cambia datos de B (el revisor solo mira que existan)."),
    (21, "Toda entrada validada en el servidor con lista de permitidos (XSS, rutas, redirecciones, subidas)."),
    (27, "Los errores al usuario no ensenan trazas, rutas ni cadenas de conexion."),
    (28, "Se registran los fallos de autenticacion y autorizacion."),
    (29, "Todo cambio lo revisa alguien distinto de quien lo hizo."),
    (32, "La revision mira diseno, complejidad y pruebas, no solo estilo."),
    ("N1", "La autorizacion no vive en el cliente Flet (el cliente solo pinta; los permisos se comprueban en servicios/servidor)."),
    ("N2", "Alertas de gasto y limites de cuota en la nube y en las APIs de pago configurados."),
    ("N3", "Sesiones: caducidad, revocacion, cerrar todas, reautenticacion en acciones sensibles, aviso de nuevo login."),
    ("N4", "CORS restringido a los origenes necesarios; cookies con HttpOnly/Secure/SameSite; JWT con caducidad."),
    ("N5", "Paquetes nuevos comprobados (existe, mantenedor, antiguedad); instalacion con --ignore-scripts en CI."),
    ("N6", "Politicas RLS filtran por usuario (no basta con activar RLS)."),
    ("N7", "Restauracion de copias probada al menos una vez (el revisor solo mira que este documentada)."),
]


@dataclass
class Hallazgo:
    regla: str
    grado: str
    archivo: str
    linea: int
    mensaje: str
    excepcion: str = ""


# ----------------------------------------------------------------------------------- utilidades
def ejecutar(cmd: list[str], cwd: Path | None = None, timeout: int = 60, env: dict | None = None):
    """(rc, stdout, stderr) o (None, '', motivo) si no se pudo lanzar."""
    try:
        p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout, env=env)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return None, "", f"tiempo agotado ({timeout} s)"
    except (OSError, ValueError) as e:
        return None, "", f"no se pudo lanzar: {type(e).__name__}"


def es_comentario(linea: str) -> bool:
    s = linea.strip()
    return s.startswith(("#", "//", "/*", "*", "--", "<!--"))


def es_test(rel: str) -> bool:
    partes = rel.lower().split("/")
    nombre = partes[-1]
    return (any(p in ("tests", "test", "__tests__", "testing") for p in partes[:-1]) or nombre.startswith("test_")
            or "_test." in nombre or ".test." in nombre or ".spec." in nombre)


def _glob_a_regex(patron: str) -> str:
    res, i, n = [], 0, len(patron)
    while i < n:
        c = patron[i]
        if c == "*":
            if i + 1 < n and patron[i + 1] == "*":
                i += 2
                if i < n and patron[i] == "/":
                    i += 1
                    res.append("(?:.*/)?")
                else:
                    res.append(".*")
                continue
            res.append("[^/]*")
        elif c == "?":
            res.append("[^/]")
        elif c in r"\.+^$()[]{}|":
            res.append("\\" + c)
        else:
            res.append(c)
        i += 1
    return "".join(res)


class Ignorador:
    """.gitignore: git check-ignore si es repo git; si no, lectura simple del .gitignore de la carpeta."""

    def __init__(self, carpeta: Path, usar_git: bool = True):
        self.carpeta = carpeta
        self.git = False
        if usar_git and shutil.which("git"):
            rc, out, _ = ejecutar(["git", "-C", str(carpeta), "rev-parse", "--show-toplevel"], timeout=15)
            self.git = rc == 0 and bool(out.strip())
        self.reglas: list[tuple[bool, bool, re.Pattern]] = []
        gi = carpeta / ".gitignore"
        if gi.is_file():
            for linea in gi.read_text(encoding="utf-8", errors="ignore").splitlines():
                s = linea.strip()
                if not s or s.startswith("#"):
                    continue
                neg = s.startswith("!")
                if neg:
                    s = s[1:]
                solo_dir = s.endswith("/")
                s = s.rstrip("/")
                anclado = "/" in s
                s = s.lstrip("/")
                core = _glob_a_regex(s)
                rx = f"^{core}$" if anclado else f"(?:^|/){core}$"
                try:
                    self.reglas.append((neg, solo_dir, re.compile(rx, re.I)))
                except re.error:
                    pass

    def _simple(self, rel: str) -> bool:
        partes = rel.split("/")
        for i in range(1, len(partes) + 1):
            pref = "/".join(partes[:i])
            es_dir = i < len(partes)
            ign = False
            for neg, solo_dir, rx in self.reglas:
                if solo_dir and not es_dir:
                    continue
                if rx.search(pref):
                    ign = not neg
            if ign:
                return True
        return False

    def ignorado(self, rel: str) -> bool:
        if self.git:
            rc, _, _ = ejecutar(["git", "-C", str(self.carpeta), "check-ignore", "-q", "--", rel], timeout=15)
            if rc == 0:
                return True
            if rc == 1:
                return False
        return self._simple(rel)


# ----------------------------------------------------------------------------------- revision
class Revision(ReglasPHP):
    def __init__(self, carpeta: Path, externas: bool = True):
        self.carpeta = carpeta.resolve()
        self.externas = externas
        self.hallazgos: list[Hallazgo] = []
        self.excepciones_aplicadas: list[Hallazgo] = []
        self.herramientas: list[tuple[str, str]] = []
        self.no_comprobado: dict[str, str] = {}
        self._cache: dict[str, str] = {}
        self._hay: str | None = None
        self.ign = Ignorador(self.carpeta)
        self.archivos = self._listar()

    # ---- ficheros
    def _listar(self) -> list[str]:
        salida = []
        for dp, dns, fns in os.walk(self.carpeta):
            dns[:] = [d for d in dns if d not in _grafo.IGNORAR_DIRS]
            for fn in fns:
                if fn == INFORME_NOMBRE:
                    continue
                p = Path(dp) / fn
                if p.suffix.lower() in EXT_BIN:
                    continue
                try:
                    if p.stat().st_size > 1_500_000:
                        continue
                except OSError:
                    continue
                salida.append(p.relative_to(self.carpeta).as_posix())
        return sorted(salida)

    def leer(self, rel: str) -> str:
        if rel not in self._cache:
            try:
                self._cache[rel] = (self.carpeta / rel).read_text(encoding="utf-8", errors="ignore")
            except OSError:
                self._cache[rel] = ""
        return self._cache[rel]

    def lineas(self, rel: str):
        return list(enumerate(self.leer(rel).splitlines(), 1))

    def con_ext(self, exts: set[str]) -> list[str]:
        return [r for r in self.archivos if Path(r).suffix.lower() in exts]

    def nombre(self, rel: str) -> str:
        return rel.rsplit("/", 1)[-1]

    def add(self, regla: str, grado: str, archivo: str, linea: int, msg: str):
        self.hallazgos.append(Hallazgo(regla, grado, archivo, linea, msg))

    def herr(self, nombre: str, estado: str):
        self.herramientas.append((nombre, estado))

    def haystack(self) -> str:
        """Texto en minusculas de todo el codigo y los manifiestos (para buscar rastros de librerias)."""
        if self._hay is None:
            trozos = []
            for r in self.archivos:
                n = self.nombre(r).lower()
                if (Path(r).suffix.lower() in EXT_CODIGO or n.startswith("requirements") or n in
                        ("package.json", "pyproject.toml", "pipfile", "setup.py", "setup.cfg", "web.config", "nginx.conf")
                        or n.endswith((".conf", ".toml"))):
                    trozos.append(self.leer(r).lower())
            self._hay = "\n".join(trozos)
        return self._hay

    # ---- reglas -------------------------------------------------------------------------------
    def r_secretos(self):
        ruta = AQUI.parent.parent / "scripts" / "security" / "entropy_secret_scanner.py"
        sc = None
        try:
            spec = importlib.util.spec_from_file_location("entropy_secret_scanner", ruta)
            sc = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(sc)  # type: ignore[union-attr]
        except Exception as e:
            self.herr("escaner de entropia (entropy_secret_scanner)", f"NO corrio: {type(e).__name__}")
            self.no_comprobado["SECRETO"] = "escaner no cargado"
            self.add("SECRETO", "AVISA", ".", 0, "no se pudo cargar el escaner de secretos: archivos sin comprobar")
        self.sc = sc
        vistos: set[tuple[str, int]] = set()
        if sc:
            antes = os.getcwd()
            try:
                os.chdir(self.carpeta)
                raiz = sc.find_repo_root(self.carpeta)
                reglas_g = sc.load_guardianignore(raiz)
                for rel in self.archivos:
                    if self.ign.ignorado(rel):
                        continue
                    for f in sc.scan_file(Path(rel), raiz, reglas_g):
                        if str(f.get("type", "")).startswith("ARCHIVO PROHIBIDO"):
                            continue  # eso lo trata ENV_SIN_IGNORAR
                        linea = int(f["line"])
                        vistos.add((rel, linea))
                        grado = "BLOQUEA" if f.get("blocking") else "AVISA"
                        msg = f"{f['type']} (valor oculto)"
                        # Entropia con variable sospechosa: solo BLOQUEA si el valor es un LITERAL (los patrones de claves
                        # conocidas, Stripe/AWS/ghp_..., siempre bloquean). Una expresion no es un secreto escrito en el codigo.
                        if grado == "BLOQUEA" and str(f.get("type", "")).startswith("ALTA ENTROPIA") \
                                and not self._valor_literal(rel, linea):
                            grado, msg = "NOTA", f"{f['type']}: expresión, no literal (valor oculto)"
                        self.add("SECRETO", grado, rel, linea, msg)
            finally:
                os.chdir(antes)
            self.herr("escaner de entropia (entropy_secret_scanner)", "corrio")
        self._gitleaks(vistos)

    _PADRES_TRANSPARENTES = (ast.JoinedStr, ast.List, ast.Tuple, ast.Set, ast.BinOp, ast.BoolOp, ast.IfExp, ast.Starred)

    def _arbol(self, rel: str):
        """(arbol, padres) del archivo Python, o None si no se puede parsear."""
        if not hasattr(self, "_arboles"):
            self._arboles: dict = {}
        if rel not in self._arboles:
            try:
                arbol = ast.parse(self.leer(rel))
                padres = {h: p for p in ast.walk(arbol) for h in ast.iter_child_nodes(p)}
                self._arboles[rel] = (arbol, padres)
            except (SyntaxError, ValueError, RecursionError):
                self._arboles[rel] = None
        return self._arboles[rel]

    def _asignado(self, nodo, padres) -> bool:
        """True si el texto esta en posicion de VALOR (asignacion, valor de dict, argumento con nombre, comparacion)."""
        hijo, p = nodo, padres.get(nodo)
        while p is not None:
            if isinstance(p, self._PADRES_TRANSPARENTES):
                hijo, p = p, padres.get(p)
                continue
            if isinstance(p, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
                return hijo is p.value
            if isinstance(p, ast.Dict):
                return any(hijo is v for v in p.values)
            # argumento posicional de una llamada NO cuenta (leer("texto-largo")): queda NOTA; las claves con formato
            # conocido (Stripe, AWS, ghp_...) bloquean igual por PATRON
            return isinstance(p, (ast.keyword, ast.arguments, ast.Compare))
        return False

    def _valor_literal(self, rel: str, n: int) -> bool:
        """El hallazgo de entropia de la linea n, es un literal escrito en el codigo (y no una expresion)?"""
        linea = self.leer(rel).splitlines()[n - 1].strip() if n >= 1 else ""
        sc = self.sc
        if rel.endswith(".py"):
            arb = self._arbol(rel)
            if arb:
                for nodo in ast.walk(arb[0]):
                    if (isinstance(nodo, ast.Constant) and isinstance(nodo.value, str)
                            and nodo.lineno <= n <= (getattr(nodo, "end_lineno", None) or nodo.lineno)):
                        v = nodo.value
                        if 14 <= len(v) <= 128 and not re.search(r"\s", v):
                            ok, bloq, _ = sc.evaluate_token_entropy(v, linea)
                            if ok and bloq and self._asignado(nodo, arb[1]):
                                return True
                return False
        # otros lenguajes (js, ts, json, yaml...): el texto sospechoso va entre comillas justo a la derecha de = o :
        for tok in re.findall(r"['\"]([^'\"\s]{14,128})['\"]", linea):
            ok, bloq, _ = sc.evaluate_token_entropy(tok, linea)
            if ok and bloq and re.search(r"[=:]\s*[A-Za-z]{0,2}[\"'`]" + re.escape(tok) + r"[\"'`]", linea):
                return True
        return False

    def _gitleaks(self, vistos: set):
        exe = shutil.which("gitleaks") if self.externas else None
        if not exe:
            self.herr("gitleaks", "NO corrio (no instalado o desactivado)")
            self.no_comprobado["SECRETO_HISTORIAL"] = "gitleaks no disponible"
            self.add("SECRETO_HISTORIAL", "AVISA", ".", 0, "gitleaks no esta disponible: no se pudo comprobar el historial de git ni hacer la segunda pasada de secretos")
            return
        tmp = Path(tempfile.mkdtemp(prefix="revisor_gl_"))
        try:
            dirs = "|".join(re.escape(d) for d in sorted(_grafo.IGNORAR_DIRS))
            cfg = tmp / "gitleaks.toml"
            cfg.write_text("[extend]\nuseDefault = true\n\n[[allowlists]]\npaths = ['''(?i)(^|[\\\\/])(" + dirs + ")([\\\\/]|$)''']\n",
                           encoding="utf-8")
            rep = tmp / "dir.json"
            rc, _, err = ejecutar([exe, "dir", str(self.carpeta), "-c", str(cfg), "-f", "json", "-r", str(rep), "--redact",
                                   "--no-banner", "--exit-code", "0"], timeout=60)
            if rc != 0 or not rep.exists():
                self.herr("gitleaks (carpeta)", f"fallo: {(err or 'sin detalle').strip()[:80]}")
                self.add("SECRETO", "AVISA", ".", 0, "gitleaks no pudo analizar la carpeta")
            else:
                self.herr("gitleaks (carpeta)", "corrio")
                for f in json.loads(rep.read_text(encoding="utf-8") or "[]"):
                    try:
                        rel = Path(f["File"]).resolve().relative_to(self.carpeta).as_posix()
                    except Exception:
                        rel = str(f.get("File", "?"))
                    ln = int(f.get("StartLine", 0))
                    if self.ign.ignorado(rel) or (rel, ln) in vistos:
                        continue
                    vistos.add((rel, ln))
                    self.add("SECRETO", "BLOQUEA", rel, ln, f"gitleaks regla {f.get('RuleID', '?')} (valor oculto)")
            rc, out, _ = ejecutar(["git", "-C", str(self.carpeta), "rev-parse", "--show-toplevel"], timeout=15)
            es_raiz = rc == 0 and Path(out.strip()).resolve() == self.carpeta
            if not es_raiz:
                self.herr("gitleaks (historial)", "no aplica: la carpeta no es la raiz de un repo git")
                self.no_comprobado["SECRETO_HISTORIAL"] = "no es repo git"
                self.add("SECRETO_HISTORIAL", "NOTA", ".", 0, "no es un repo git: no hay historial que revisar (no se da por comprobado)")
                return
            rep2 = tmp / "git.json"
            rc, _, err = ejecutar([exe, "git", str(self.carpeta), "-c", str(cfg), "-f", "json", "-r", str(rep2), "--redact",
                                   "--no-banner", "--exit-code", "0"], timeout=60)
            if rc != 0 or not rep2.exists():
                self.herr("gitleaks (historial)", "fallo")
                self.no_comprobado["SECRETO_HISTORIAL"] = "gitleaks git fallo"
                self.add("SECRETO_HISTORIAL", "AVISA", ".", 0, "no se pudo comprobar el historial de git")
                return
            self.herr("gitleaks (historial)", "corrio")
            for f in json.loads(rep2.read_text(encoding="utf-8") or "[]"):
                self.add("SECRETO_HISTORIAL", "BLOQUEA", str(f.get("File", "?")).replace("\\", "/"), int(f.get("StartLine", 0)),
                         f"gitleaks regla {f.get('RuleID', '?')} en el commit {str(f.get('Commit', ''))[:8]} (valor oculto)")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    RX_PREFIJO = re.compile(r"(?<![A-Z0-9_])((?:VITE|NEXT_PUBLIC|EXPO_PUBLIC|PUBLIC)_[A-Z0-9_]+)")
    RX_SECRETA = re.compile(r"SECRET|SERVICE_ROLE|PRIVATE|PASSWORD|TOKEN")

    def r_prefijo(self):
        for rel in self.archivos:
            n = self.nombre(rel)
            ext = Path(rel).suffix.lower()
            if not (n.startswith(".env") or ext in EXT_TEXTO_VARS) or ext == ".md":
                continue
            for ln, linea in self.lineas(rel):
                for m in self.RX_PREFIJO.finditer(linea):
                    nom = m.group(1)
                    if self.RX_SECRETA.search(nom) and not re.search(r"ANON|PUBLISHABLE", nom):
                        self.add("PREFIJO_PUBLICO", "BLOQUEA", rel, ln, f"variable secreta con prefijo publico: {nom} (acaba en el navegador)")

    RX_PLACEHOLDER = re.compile(r"(?i)^(<.*>|your[_-].*|change.?me|x{3,}|\*+|todo|example.*|none|null|\.\.\.)$")
    RX_NOMBRE_CLAVE = re.compile(r"(?i)SECRET|KEY|TOKEN|PASS|PRIVATE|CREDENTIAL|DSN")

    def _env_con_clave(self, rel: str) -> bool:
        txt = self.leer(rel)
        n = self.nombre(rel).lower()
        if n.endswith(".pem"):
            return "PRIVATE KEY" in txt or len(txt.strip()) > 40
        if n.endswith(".json"):
            return bool(re.search(r'"(private_key|client_secret|private_key_id|api_key|password)"\s*:\s*"[^"]{8,}"', txt))
        for linea in txt.splitlines():
            m = re.match(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", linea)
            if not m or linea.strip().startswith("#"):
                continue
            v = m.group(2).strip().strip("'\"")
            if len(v) >= 8 and not self.RX_PLACEHOLDER.match(v) and self.RX_NOMBRE_CLAVE.search(m.group(1)):
                return True
            if self.sc and self.sc.scan_line(linea.strip(), 1, Path(rel)):
                return True
        return False

    def r_env(self):
        for rel in self.archivos:
            n = self.nombre(rel).lower()
            sensible = (n == ".env" or (n.startswith(".env.") and n not in EJEMPLO_ENV) or n.endswith(".pem")
                        or (n.startswith("credentials") and n.endswith(".json"))
                        or (n.startswith("service-account") and n.endswith(".json"))
                        or (n.startswith("service_account") and n.endswith(".json")))
            if not sensible or self.ign.ignorado(rel):
                continue
            if self._env_con_clave(rel):
                self.add("ENV_SIN_IGNORAR", "BLOQUEA", rel, 1, "archivo con pinta de clave y NO ignorado por .gitignore")
            else:
                self.add("ENV_SIN_IGNORAR", "AVISA", rel, 1, "archivo sensible no ignorado por .gitignore (sin claves a la vista)")

    def r_firebase(self):
        for rel in self.archivos:
            n = self.nombre(rel).lower()
            if not (n.endswith(".rules") or n == "database.rules.json"):
                continue
            for ln, linea in self.lineas(rel):
                if es_comentario(linea):
                    continue
                if (re.search(r"allow\s+[^:;{]*:\s*if\s+true\b", linea, re.I)
                        or re.search(r"allow\s+(?:read|write|get|list|create|update|delete)(?:\s*,\s*\w+)*\s*;", linea, re.I)
                        or re.search(r'"\.(?:read|write)"\s*:\s*(?:true|"true")', linea)):
                    self.add("FIREBASE_ABIERTO", "BLOQUEA", rel, ln, "regla abierta (if true / sin condicion): cualquiera puede leer o escribir")

    def r_service_role(self):
        rx = re.compile(r"service_role", re.I)
        for rel in self.archivos:
            ext = Path(rel).suffix.lower()
            partes = rel.lower().split("/")
            if ext not in EXT_CLIENTE and ext != ".py":
                continue
            if es_test(rel) or any(p in DIRS_SERVIDOR for p in partes[:-1]):
                continue
            for ln, linea in self.lineas(rel):
                if es_comentario(linea) or not rx.search(linea):
                    continue
                if ext in EXT_CLIENTE:
                    self.add("SERVICE_ROLE_CLIENTE", "BLOQUEA", rel, ln, "service_role en codigo de cliente: se salta RLS y llega al navegador")
                elif not (re.search(r"os\.environ|getenv", linea) or any(p in ("config", "settings", "entorno") or p.startswith("config") for p in partes)):
                    self.add("SERVICE_ROLE_CLIENTE", "AVISA", rel, ln, "service_role en Python fuera de config/entorno")

    RX_CREATE = re.compile(r"create\s+table\s+(?:if\s+not\s+exists\s+)?([\w.\"`]+)", re.I)
    RX_RLS = re.compile(r"alter\s+table\s+(?:only\s+)?(?:if\s+exists\s+)?([\w.\"`]+)\s+enable\s+row\s+level\s+security", re.I)

    @staticmethod
    def _tabla(n: str) -> str:
        return n.replace('"', "").replace("`", "").lower().split(".")[-1]

    def _usa_supabase(self) -> bool:
        """El proyecto usa Supabase: dependencia, carpeta supabase/, SUPABASE_ en un .env de ejemplo o auth.uid()/auth.users en un .sql.
        Un esquema MariaDB/MySQL/SQLite de un proyecto sin Supabase no es asunto de RLS."""
        for rel in self.archivos:
            low, n, ext = rel.lower(), self.nombre(rel).lower(), Path(rel).suffix.lower()
            if low.startswith("supabase/") or "/supabase/" in low:
                return True
            if ((n.startswith("requirements") and n.endswith(".txt")) or n in ("pyproject.toml", "package.json", "pipfile", "setup.py", "setup.cfg")) \
                    and "supabase" in self.leer(rel).lower():
                return True
            if n.startswith(".env") and "supabase_" in self.leer(rel).lower():
                return True
            if ext == ".sql" and re.search(r"auth\.uid\(\)|supabase|auth\.users", self.leer(rel), re.I):
                return True
        return False

    def r_rls(self):
        sqls = self.con_ext({".sql"})
        if not sqls or not self._usa_supabase():
            return
        def limpio(t: str) -> str:
            t = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), t, flags=re.S)
            return re.sub(r"--[^\n]*", "", t)
        activadas_global: set[str] = set()
        for rel in sqls:
            if rel.startswith("supabase/migrations/"):
                activadas_global |= {self._tabla(m.group(1)) for m in self.RX_RLS.finditer(limpio(self.leer(rel)))}
        for rel in sqls:
            txt = limpio(self.leer(rel))
            en_mig = rel.startswith("supabase/migrations/")
            activadas = activadas_global if en_mig else {self._tabla(m.group(1)) for m in self.RX_RLS.finditer(txt)}
            for m in self.RX_CREATE.finditer(txt):
                t = self._tabla(m.group(1))
                if t not in activadas:
                    ln = txt.count("\n", 0, m.start()) + 1
                    self.add("SUPABASE_SIN_RLS", "BLOQUEA" if en_mig else "AVISA", rel, ln,
                             f"tabla '{t}' creada sin 'enable row level security'")

    # ---- capas
    def r_capas(self):
        il = self.carpeta / ".importlinter"
        dc = self.carpeta / ".dependency-cruiser.cjs"
        if not il.exists() and not dc.exists():
            self.add("SIN_CAPAS", "NOTA", ".", 0, "sin contrato de capas (.importlinter / .dependency-cruiser.cjs): ejecuta arquitectura.py")
            self.no_comprobado["CAPAS"] = "sin contrato de capas"
            return
        if il.exists():
            exe = shutil.which("lint-imports") if self.externas else None
            if exe:
                env = dict(os.environ)
                env["PYTHONPATH"] = os.pathsep.join([str(self.carpeta), str(self.carpeta / "src"), env.get("PYTHONPATH", "")])
                rc, out, err = ejecutar([exe], cwd=self.carpeta, timeout=60, env=env)
                if rc == 0:
                    self.herr("lint-imports", "corrio: contratos cumplidos")
                    return
                if rc is not None:
                    self.herr("lint-imports", "corrio: contrato roto o error")
                    cuerpo = [x.strip() for x in (out + err).splitlines() if "->" in x or "BROKEN" in x or "Error" in x][:8]
                    self.add("CAPAS", "AVISA", ".importlinter", 0, "lint-imports: " + " | ".join(cuerpo) if cuerpo else "lint-imports fallo")
                    return
            else:
                self.herr("lint-imports", "NO corrio (no instalado o desactivado): se usa el comprobador propio, aproximado")
            self._capas_propio(il)
        if dc.exists():
            bin_ = self.carpeta / "node_modules" / ".bin" / ("depcruise.cmd" if os.name == "nt" else "depcruise")
            if self.externas and bin_.exists():
                rc, out, err = ejecutar([str(bin_), "--config", ".dependency-cruiser.cjs", "--output-type", "err", "src"],
                                        cwd=self.carpeta, timeout=60)
                if rc == 0:
                    self.herr("dependency-cruiser", "corrio: sin violaciones")
                elif rc is None:
                    self.herr("dependency-cruiser", "fallo")
                    self.no_comprobado["CAPAS"] = "dependency-cruiser fallo"
                else:
                    self.herr("dependency-cruiser", "corrio: violaciones")
                    for x in [x for x in (out + err).splitlines() if x.strip()][:6]:
                        self.add("CAPAS", "AVISA", ".dependency-cruiser.cjs", 0, x.strip()[:160])
            else:
                self.herr("dependency-cruiser", "NO corrio (no hay node_modules/.bin/depcruise; no se lanza npx)")
                if not il.exists():
                    self.no_comprobado["CAPAS"] = "dependency-cruiser no disponible"
                    self.add("CAPAS", "AVISA", ".dependency-cruiser.cjs", 0, "dependency-cruiser no esta instalado: capas JS sin comprobar")

    def _capas_propio(self, il: Path):
        cfg = configparser.ConfigParser(interpolation=None, delimiters=("=",), allow_no_value=True, strict=False)
        try:
            cfg.read(il, encoding="utf-8")
        except configparser.Error:
            self.add("CAPAS", "AVISA", ".importlinter", 0, "no se pudo leer el contrato .importlinter")
            self.no_comprobado["CAPAS"] = "contrato ilegible"
            return
        g = _grafo.construir(self.carpeta)

        def lst(sec, clave):
            v = cfg.get(sec, clave, fallback="") or ""
            return [x.strip() for x in v.splitlines() if x.strip() and not x.strip().startswith("#")]

        deuda_total: list[tuple[str, str]] = []
        nuevas: list[tuple[str, str, str, int, str]] = []
        for sec in [s for s in cfg.sections() if s.startswith("importlinter:contract:")]:
            tipo = (cfg.get(sec, "type", fallback="") or "").strip()
            nombre = (cfg.get(sec, "name", fallback="") or sec.split(":")[-1]).strip()
            ignoradas = set()
            for x in lst(sec, "ignore_imports"):
                if "->" in x:
                    a, b = [p.strip() for p in x.split("->", 1)]
                    ignoradas.add((a, b))
            viol: list[tuple[str, str, str, int]] = []
            if tipo == "layers":
                capas = [[p.strip() for p in x.split("|") if p.strip()] for x in lst(sec, "layers")]
                cont = lst(sec, "containers")
                if cont:
                    capas = [[f"{c}.{p}" for c in cont for p in grupo] for grupo in capas]

                def idx(m):
                    for i, grupo in enumerate(capas):
                        for p in grupo:
                            if _grafo.pertenece(m, p):
                                return i, p
                    return None, None
                for s, t, rel, ln in g.imports:
                    (i, ps), (j, pt) = idx(s), idx(t)
                    # mas abajo no puede importar a mas arriba; las hermanas de una capa ("a | b") son independientes
                    if i is not None and j is not None and (i > j or (i == j and ps != pt)):
                        viol.append((s, t, rel, ln))
            elif tipo == "forbidden":
                srcs, prohib = lst(sec, "source_modules"), lst(sec, "forbidden_modules")
                for s, t, rel, ln in g.imports:
                    if any(_grafo.pertenece(s, a) for a in srcs) and any(_grafo.pertenece(t, b) for b in prohib):
                        viol.append((s, t, rel, ln))
            elif tipo == "independence":
                mods = lst(sec, "modules")
                for s, t, rel, ln in g.imports:
                    a = next((m for m in mods if _grafo.pertenece(s, m)), None)
                    b = next((m for m in mods if _grafo.pertenece(t, m)), None)
                    if a and b and a != b:
                        viol.append((s, t, rel, ln))
            for s, t, rel, ln in viol:
                if (s, t) in ignoradas:
                    if (s, t) not in deuda_total:
                        deuda_total.append((s, t))
                else:
                    nuevas.append((s, t, rel, ln, nombre))
        hay_deuda = bool(deuda_total) or any(cfg.has_option(s, "ignore_imports") for s in cfg.sections())
        for s, t, rel, ln, nombre in nuevas:
            etq = "violacion NUEVA de capas" if hay_deuda else "violacion de capas"
            self.add("CAPAS", "AVISA", rel, ln, f"{etq} [{nombre}]: {s} importa {t} (comprobador propio, aproximado)")
        if deuda_total:
            lista = "; ".join(f"{s} -> {t}" for s, t in deuda_total[:12]) + (f"; ... (+{len(deuda_total) - 12})" if len(deuda_total) > 12 else "")
            self.add("CAPAS", "AVISA", ".importlinter", 0, f"deuda conocida: {len(deuda_total)} dependencia(s) que ya incumplian al generar el contrato: {lista}")

    # ---- dependencias
    def r_dependencias(self):
        reqs = [r for r in self.archivos if re.match(r"requirements.*\.txt$", self.nombre(r).lower())]
        otros = [r for r in self.archivos if self.nombre(r).lower() in ("pyproject.toml", "pipfile", "package.json", "package-lock.json", "poetry.lock", "uv.lock", "yarn.lock", "pnpm-lock.yaml")]
        if not reqs and not otros:
            self.add("DEPENDENCIAS", "NOTA", ".", 0, "sin manifiestos de dependencias")
            return
        corrio_ok = 0
        if self.externas:
            osv = shutil.which("osv-scanner")
            if osv:
                rc, out, err = ejecutar([osv, "scan", "source", "-r", str(self.carpeta), "--format", "json"], timeout=60)
                if rc in (0, 1):
                    corrio_ok += 1
                    self.herr("osv-scanner", "corrio")
                    if rc == 1:
                        n = 0
                        try:
                            data = json.loads(out)
                            n = sum(len(p.get("vulnerabilities", [])) for r in data.get("results", []) for p in r.get("packages", []))
                        except Exception:
                            pass
                        self.add("DEPENDENCIAS", "AVISA", ".", 0, f"osv-scanner encontro vulnerabilidades en las dependencias ({n or 'varias'})")
                elif rc == 128:
                    self.herr("osv-scanner", "corrio pero no encontro paquetes que analizar")
                else:
                    self.herr("osv-scanner", f"NO pudo analizar (sin red o error): {(err or '').strip()[:70]}")
            else:
                self.herr("osv-scanner", "NO corrio (no instalado)")
            pa = shutil.which("pip-audit")
            if pa and reqs:
                fallo = False
                for r in reqs:
                    rc, out, err = ejecutar([pa, "-r", r, "--no-deps", "--progress-spinner", "off"], cwd=self.carpeta, timeout=60)
                    if rc == 0:
                        pass
                    elif rc == 1 and "vulnerab" in (out + err).lower():
                        self.add("DEPENDENCIAS", "AVISA", r, 0, "pip-audit encontro vulnerabilidades")
                    else:
                        fallo = True
                self.herr("pip-audit", "NO pudo analizar (sin red o error)" if fallo else "corrio")
                corrio_ok += 0 if fallo else 1
            else:
                self.herr("pip-audit", "NO corrio (no instalado o sin requirements)")
            npm = shutil.which("npm")
            if npm and (self.carpeta / "package-lock.json").exists():
                rc, out, err = ejecutar([npm, "audit", "--json", "--package-lock-only"], cwd=self.carpeta, timeout=60)
                try:
                    data = json.loads(out) if out.strip() else {}
                except Exception:
                    data = {}
                if rc in (0, 1) and "error" not in data and data:
                    corrio_ok += 1
                    self.herr("npm audit", "corrio")
                    total = (data.get("metadata", {}).get("vulnerabilities", {}) or {}).get("total", 0)
                    if total:
                        self.add("DEPENDENCIAS", "AVISA", "package-lock.json", 0, f"npm audit: {total} vulnerabilidades")
                else:
                    self.herr("npm audit", "NO pudo analizar (sin red o error)")
            else:
                self.herr("npm audit", "NO corrio (sin package-lock.json o sin npm)")
        else:
            self.herr("osv-scanner / pip-audit / npm audit", "NO corrieron (--sin-externas)")
        if corrio_ok == 0:
            self.no_comprobado["DEPENDENCIAS"] = "ninguna herramienta pudo correr"
            self.add("DEPENDENCIAS", "AVISA", ".", 0, "no se pudieron revisar las dependencias (herramientas ausentes o sin red): no se da por bueno")
        # lockfile
        sin_fijar = []
        for r in reqs:
            for ln, linea in self.lineas(r):
                s = linea.split("#")[0].strip()
                if not s or s.startswith(("-", "http")) or " @ " in s:
                    continue
                if "==" not in s:
                    sin_fijar.append(f"{r}:{ln}")
        if sin_fijar:
            self.add("LOCKFILE", "AVISA", sin_fijar[0].rsplit(":", 1)[0], int(sin_fijar[0].rsplit(":", 1)[1]),
                     f"{len(sin_fijar)} dependencia(s) sin version fijada con '==' (primera aqui)")
        nombres = {self.nombre(r).lower() for r in self.archivos}
        if "package.json" in nombres and not nombres & {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb"}:
            self.add("LOCKFILE", "AVISA", "package.json", 0, "package.json sin lockfile (package-lock.json / yarn.lock / pnpm-lock.yaml)")
        if "pyproject.toml" in nombres and not reqs and not nombres & {"poetry.lock", "uv.lock", "pdm.lock"}:
            self.add("LOCKFILE", "AVISA", "pyproject.toml", 0, "pyproject.toml sin lockfile (poetry.lock / uv.lock) ni requirements fijados")

    # ---- logs
    RX_LLAMADA = re.compile(r"\b(?:print|logging\.\w+|logger\.\w+|log\.\w+|console\.(?:log|info|warn|error|debug))\s*\(")
    RX_PALABRA = re.compile(r"(?i)password|passwd|contrase[nñ]a|token|secret|api_?key|authorization|cookie|tarjeta")
    RX_DIRECTO = re.compile(r"(?i)\{\s*(?:password|passwd|contrasena|token)\s*[}!:]|\$\{\s*(?:password|passwd|contrasena|token)\s*\}"
                            r"|\(\s*(?:[^()'\"]*,\s*)?(?:password|passwd|contrasena|token)\s*[,)]")

    def r_logs(self):
        for rel in self.con_ext({".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".vue", ".svelte"}):
            if es_test(rel):
                continue
            for ln, linea in self.lineas(rel):
                if es_comentario(linea) or not self.RX_LLAMADA.search(linea) or not self.RX_PALABRA.search(linea):
                    continue
                if self.RX_DIRECTO.search(linea):
                    self.add("LOG_SECRETO", "BLOQUEA", rel, ln, "se escribe en el log directamente una variable password/token")
                else:
                    self.add("LOG_SECRETO", "AVISA", rel, ln, "el log menciona contrasenas, tokens, cookies o similares: comprobar que no vuelca el valor")

    def r_arquitectura(self):
        if not (self.carpeta / "ARQUITECTURA.md").exists():
            self.add("SIN_ARQUITECTURA", "AVISA", ".", 0, "falta ARQUITECTURA.md: ejecuta arquitectura.py (o --existente si el proyecto ya esta empezado)")

    # ---- reglas de los niveles de pentest ------------------------------------------------------
    def r_debug(self):
        rx = [re.compile(r"\bdebug\s*=\s*True\b"), re.compile(r"^\s*DEBUG\s*=\s*True\b"),
              re.compile(r"\buvicorn\b.*\breload\s*=\s*True\b"), re.compile(r"\bFLASK_DEBUG\s*=\s*(?:1|true)\b", re.I)]
        for rel in self.archivos:
            ext = Path(rel).suffix.lower()
            n = self.nombre(rel)
            if es_test(rel) or not (ext in (".py", ".js", ".ts", ".mjs") or n.startswith(".env")):
                continue
            for ln, linea in self.lineas(rel):
                if es_comentario(linea):
                    continue
                if any(r.search(linea) for r in rx) or (n.startswith(".env") and re.match(r"\s*DEBUG\s*=\s*(?:1|true)\s*$", linea, re.I)):
                    self.add("DEBUG_ACTIVO", "AVISA", rel, ln, "modo debug o recarga automatica encendidos: apagarlo en produccion")

    RX_SCRIPT = re.compile(r"<(script|link)\b([^>]*)>", re.I | re.S)

    def r_sri(self):
        for rel in self.con_ext({".html", ".htm"}) + [r for r in self.archivos if r.endswith((".ejs", ".jinja", ".j2", ".php"))]:
            txt = self.leer(rel)
            for m in self.RX_SCRIPT.finditer(txt):
                tag, attrs = m.group(1).lower(), m.group(2)
                url = re.search(r"(?:src|href)\s*=\s*[\"']((?:https?:)?//[^\"']+)[\"']", attrs, re.I)
                if not url or "integrity" in attrs.lower():
                    continue
                if tag == "link" and "stylesheet" not in attrs.lower():
                    continue
                self.add("SRI_CDN", "AVISA", rel, txt.count("\n", 0, m.start()) + 1, f"recurso externo sin integrity= (SRI): {url.group(1)[:80]}")

    RX_SQLPY = re.compile(r"\.(?:execute|executemany|executescript|raw|read_sql(?:_query)?)\(\s*(?:f[\"']|[\"'][^\"']*[\"']\s*(?:%|\+|\.format\()"
                          r"|[A-Za-z_][\w.]*\s*\+\s*)|\btext\(\s*f[\"']")
    RX_SQLJS = re.compile(r"\.(?:query|execute|raw)\(\s*(?:`[^`]*\$\{|[\"'][^\"']*[\"']\s*\+)")

    def r_sql(self):
        for rel in self.con_ext({".py", ".js", ".ts", ".mjs", ".jsx", ".tsx"}):
            if es_test(rel):
                continue
            rx = self.RX_SQLPY if rel.endswith(".py") else self.RX_SQLJS
            for ln, linea in self.lineas(rel):
                if not es_comentario(linea) and rx.search(linea):
                    self.add("SQL_CONCATENADO", "AVISA", rel, ln, "SQL armado con texto (f-string, +, % o format): usar parametros")

    def _web_framework(self) -> list[str]:
        h = self.haystack()
        nombres = []
        for nom, rx in (("FastAPI", r"(?:^|\n)\s*(?:from|import)\s+fastapi\b|\bfastapi\b(?=[=<>~ \n\"',]|$)"), ("Flask", r"(?:^|\n)\s*(?:from|import)\s+flask\b|(?:^|\n)flask\b"),
                        ("Django", r"(?:^|\n)\s*(?:from|import)\s+django\b|(?:^|\n)django\b"),
                        ("Express", r"require\(\s*['\"]express['\"]\s*\)|from\s+['\"]express['\"]|\"express\"\s*:"),
                        ("Fastify", r"\"fastify\"\s*:|from\s+['\"]fastify['\"]"), ("Koa", r"\"koa\"\s*:")):
            if re.search(rx, h):
                nombres.append(nom)
        return nombres

    def r_web(self):
        fw = self._web_framework()
        self.web = fw
        if not fw:
            return
        h = self.haystack()
        if not re.search(r"slowapi|flask[-_]limiter|django[-_]ratelimit|express[-_]rate[-_]limit|rate-limiter-flexible|fastapi[-_]limiter|ratelimit", h):
            self.add("SIN_RATE_LIMIT", "AVISA", ".", 0, f"framework web ({', '.join(fw)}) sin libreria de limite de peticiones")
        if not re.search(r"helmet|content-security-policy|x-frame-options|strict-transport-security|secure[-_]?headers|talisman|securitymiddleware", h):
            self.add("SIN_CABECERAS", "AVISA", ".", 0, f"framework web ({', '.join(fw)}) sin rastro de cabeceras de seguridad (CSP, HSTS, X-Frame-Options, helmet)")

    RX_AUTH = re.compile(r"(?i)\bdef\s+(?:login|authenticate|check_permission|has_permission)\b|login_required|\bis_admin\b|\broles?\s*[=:\[(]|\bpermissions?\b|\bpermisos\b|\bjwt\b|\bwith_role\b")
    RX_TESTPERM = re.compile(r"(?i)permis|acceso|autoriz|idor|otro_usuario|forbidden|\b403\b")

    def r_permisos(self):
        hay_auth = any(self.RX_AUTH.search(self.leer(r)) for r in self.con_ext({".py", ".js", ".ts", ".jsx", ".tsx", ".mjs"}) if not es_test(r))
        if not hay_auth:
            return
        for r in self.archivos:
            if es_test(r) and Path(r).suffix.lower() in (".py", ".js", ".ts", ".jsx", ".tsx", ".mjs"):
                if self.RX_TESTPERM.search(r) or self.RX_TESTPERM.search(self.leer(r)):
                    return
        self.add("SIN_TEST_PERMISOS", "AVISA", ".", 0, "hay usuarios/roles/login en el codigo pero ningun test de permisos (A no ve lo de B)")

    RX_DBPY = re.compile(r"(?m)^\s*(?:import|from)\s+(?:sqlite3|sqlalchemy|psycopg2?|pymysql|pymongo|supabase|firebase_admin|peewee|tortoise|asyncpg|mysql)\b")

    def r_backup(self):
        db = (any(self.RX_DBPY.search(self.leer(r)) for r in self.con_ext({".py"}))
              or any(r.endswith(".sql") for r in self.archivos)
              or any(r.startswith("supabase/") or r.lower() in ("firebase.json", "firestore.rules") for r in self.archivos)
              or re.search(r"\"(?:pg|mongoose|sqlite3|prisma|knex|sequelize|@supabase/supabase-js|firebase)\"", self.haystack())
              or any(Path(r).suffix.lower() in (".db", ".sqlite", ".sqlite3") for r in os.listdir(self.carpeta) if (self.carpeta / r).is_file()))
        if not db:
            return
        docs = [r for r in self.archivos if r == "ARQUITECTURA.md" or self.nombre(r).lower().startswith("readme") or
                (r.lower().startswith("docs/") and r.lower().endswith(".md"))]
        if not any(re.search(r"(?i)backup|copias? de seguridad|restaur|respaldo", self.leer(d)) for d in docs):
            self.add("SIN_BACKUP", "AVISA", ".", 0, "hay base de datos pero no hay copias de seguridad ni restauracion documentadas (ARQUITECTURA.md, README o docs/)")

    def r_actions(self):
        for rel in self.archivos:
            if not (rel.startswith(".github/workflows/") and rel.endswith((".yml", ".yaml"))):
                continue
            txt = self.leer(rel)
            sin_sha = []
            for ln, linea in self.lineas(rel):
                m = re.match(r"\s*-?\s*uses\s*:\s*([^\s#]+)", linea)
                if m and not m.group(1).startswith(("./", "docker://")):
                    ref = m.group(1).rsplit("@", 1)[-1] if "@" in m.group(1) else ""
                    if not re.fullmatch(r"[0-9a-f]{40}", ref):
                        sin_sha.append(ln)
            if sin_sha:
                self.add("ACTIONS_INSEGURAS", "AVISA", rel, sin_sha[0], f"{len(sin_sha)} accion(es) 'uses:' sin fijar por SHA de 40 caracteres")
            if not re.search(r"(?m)^\s*permissions\s*:", txt):
                self.add("ACTIONS_INSEGURAS", "AVISA", rel, 1, "workflow sin bloque 'permissions:' (el GITHUB_TOKEN queda con permisos por defecto)")

    def r_docker(self):
        for rel in self.archivos:
            n = self.nombre(rel).lower()
            es_df = n == "dockerfile" or n.startswith("dockerfile.") or n.endswith(".dockerfile")
            es_comp = re.match(r"(?:docker-)?compose.*\.ya?ml$", n) is not None
            if not (es_df or es_comp):
                continue
            txt = self.leer(rel)
            if es_df:
                users = re.findall(r"(?mi)^\s*USER\s+(\S+)", txt)
                if not users or users[-1].lower() in ("root", "0"):
                    self.add("DOCKER_INSEGURO", "AVISA", rel, 1, "Dockerfile sin USER no-root (el contenedor corre como root)")
            for ln, linea in self.lineas(rel):
                if es_comentario(linea):
                    continue
                if re.search(r"--privileged|privileged\s*:\s*true", linea):
                    self.add("DOCKER_INSEGURO", "AVISA", rel, ln, "contenedor privilegiado (--privileged)")
                if "docker.sock" in linea:
                    self.add("DOCKER_INSEGURO", "AVISA", rel, ln, "se monta docker.sock dentro del contenedor (control total del host)")

    # ---- reglas de endurecimiento (hash, trazas, CORS, escucha, login) -----------------------
    def _py_codigo(self) -> list[str]:
        return [r for r in self.con_ext({".py"}) if not es_test(r)]

    @staticmethod
    def _funcion_de(nodo, padres):
        p = padres.get(nodo)
        while p is not None and not isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
            p = padres.get(p)
        return p

    @staticmethod
    def _sentencia_de(nodo, padres):
        p = nodo
        while p is not None and not isinstance(p, ast.stmt):
            p = padres.get(p)
        return p

    RX_PASS = re.compile(r"(?i)password|passwd|contrase|clave|\bpwd\b|(?:^|_)pwd|(?:^|_)pass(?:$|_)|\bpass\b")
    RX_KDF = re.compile(r"(?i)bcrypt|argon2|scrypt|pbkdf2|passlib")

    def r_hash(self):
        """md5/sha1 aplicado a una contrasena (sin bcrypt/argon2/scrypt/pbkdf2 en la misma funcion). Un md5 de checksum no salta."""
        for rel in self._py_codigo():
            arb = self._arbol(rel)
            if not arb:
                continue
            tree, padres = arb
            txt = self.leer(rel)
            nombres_directos = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "hashlib"
                                for a in n.names if a.name in ("md5", "sha1")}
            lineas = txt.splitlines()
            for nodo in ast.walk(tree):
                if not isinstance(nodo, ast.Call):
                    continue
                f = nodo.func
                debil = False
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "hashlib":
                    if f.attr in ("md5", "sha1"):
                        debil = True
                    elif f.attr == "new" and nodo.args and isinstance(nodo.args[0], ast.Constant) \
                            and str(nodo.args[0].value).lower() in ("md5", "sha1"):
                        debil = True
                elif isinstance(f, ast.Name) and f.id in nombres_directos:
                    debil = True
                if not debil:
                    continue
                sent = self._sentencia_de(nodo, padres)
                fn = self._funcion_de(nodo, padres)
                contexto = "\n".join(lineas[(sent.lineno - 1):(getattr(sent, "end_lineno", None) or sent.lineno)]) if sent else ""
                if fn is not None:
                    contexto += "\n" + fn.name + "\n" + " ".join(a.arg for a in fn.args.args + fn.args.kwonlyargs)
                if not self.RX_PASS.search(contexto):
                    continue
                ambito = ast.get_source_segment(txt, fn) if fn is not None else txt
                if self.RX_KDF.search(ambito or ""):
                    continue
                self.add("HASH_DEBIL", "AVISA", rel, nodo.lineno,
                         "md5/sha1 aplicado a una contrasena, sin sal: usar bcrypt, argon2, scrypt o hashlib.pbkdf2_hmac")

    _SUMIDEROS = {"JSONResponse", "jsonify", "Response", "HTMLResponse", "PlainTextResponse", "HttpResponse", "make_response",
                  "send_error", "abort", "HTTPException", "write", "send_response"}

    def r_traza(self):
        """La traza (traceback.format_exc) o el texto de la excepcion (str(e), repr(e)) acaba en la respuesta, en la misma funcion."""
        for rel in self._py_codigo():
            arb = self._arbol(rel)
            if not arb:
                continue
            tree, padres = arb
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                exc = {h.name for h in ast.walk(fn) if isinstance(h, ast.ExceptHandler) and h.name}

                def es_traza(n) -> bool:
                    if isinstance(n, ast.Call):
                        f = n.func
                        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "traceback" \
                                and f.attr in ("format_exc", "format_exception", "format_tb"):
                            return True
                        if isinstance(f, ast.Name) and f.id in ("str", "repr") and n.args and isinstance(n.args[0], ast.Name) \
                                and n.args[0].id in exc:
                            return True
                    if isinstance(n, ast.FormattedValue) and isinstance(n.value, ast.Name) and n.value.id in exc:
                        return True
                    return False
                tainted: set[str] = set()
                for n in ast.walk(fn):  # detalle = traceback.format_exc() ... write(detalle)
                    if isinstance(n, ast.Assign) and any(es_traza(x) for x in ast.walk(n.value)):
                        tainted |= {t.id for t in n.targets if isinstance(t, ast.Name)}

                def lleva_traza(raiz) -> bool:
                    return any(es_traza(x) or (isinstance(x, ast.Name) and x.id in tainted and isinstance(x.ctx, ast.Load))
                               for x in ast.walk(raiz))
                clase = padres.get(fn)
                es_handler = (fn.name.startswith("do_") or any(re.search(r"(?i)route|\.(?:get|post|put|delete|patch)\b|router|api", ast.unparse(d))
                                                               for d in fn.decorator_list)
                              or (isinstance(clase, ast.ClassDef) and any(re.search(r"(?i)handler|view|resource|controller", ast.unparse(b))
                                                                           for b in clase.bases)))
                hallado = 0
                for n in ast.walk(fn):
                    if isinstance(n, ast.Return) and n.value is not None and es_handler and lleva_traza(n.value):
                        hallado = n.lineno
                    elif isinstance(n, ast.Call):
                        f = n.func
                        nombre = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
                        if nombre in self._SUMIDEROS and any(lleva_traza(a) for a in list(n.args) + [k.value for k in n.keywords]):
                            if nombre != "write" or "wfile" in ast.unparse(f) or "response" in ast.unparse(f).lower():
                                hallado = n.lineno
                    if hallado:
                        self.add("TRAZA_AL_CLIENTE", "AVISA", rel, hallado,
                                 "la traza o el texto de la excepcion llega a la respuesta: devolver un mensaje generico y dejar el detalle en el log")
                        break

    RX_CORS = [re.compile(r"(?i)access-control-allow-origin[\"']?\s*[,:=]\s*[\"']?\s*\*"),
               re.compile(r"(?i)allow_origins?\s*=\s*\[?\s*[\"']\*[\"']"),
               re.compile(r"(?i)\borigins?\s*[=:]\s*(?:\[\s*)?[\"']\*[\"']"),
               re.compile(r"(?i)\borigin\s*:\s*true\b"),
               re.compile(r"\bCORS\(\s*[A-Za-z_]\w*\s*\)"),
               re.compile(r"\bcors\(\s*\)"),
               re.compile(r"\bCORS_(?:ORIGIN_)?ALLOW_ALL(?:_ORIGINS)?\s*=\s*True\b")]

    def r_cors(self):
        for rel in self.con_ext(EXT_CODIGO - {".html", ".htm"}):
            if es_test(rel):
                continue
            for ln, linea in self.lineas(rel):
                if not es_comentario(linea) and any(rx.search(linea) for rx in self.RX_CORS):
                    self.add("CORS_ABIERTO", "AVISA", rel, ln,
                             "CORS abierto a cualquier origen (*): limitarlo a los origenes que lo necesitan")

    RX_ESCUCHA = re.compile(r"[\"']0\.0\.0\.0[\"']")
    RX_ESCUCHA_CTX = re.compile(r"(?i)host|server|listen|bind|serve|\brun\(|\bapp\(")

    def r_escucha(self):
        for rel in self.con_ext(EXT_CODIGO - {".html", ".htm"}):
            if es_test(rel):
                continue
            for ln, linea in self.lineas(rel):
                if not es_comentario(linea) and self.RX_ESCUCHA.search(linea) and self.RX_ESCUCHA_CTX.search(linea):
                    self.add("ESCUCHA_TODAS", "NOTA", rel, ln,
                             "servidor ligado a 0.0.0.0 (todas las interfaces): en local usar 127.0.0.1; en produccion, detras de un proxy")

    RX_LOGIN_RUTA = re.compile(r"(?i)[\"']/(?:api/)?(?:v\d+/)?(?:auth/)?(?:login|signin|iniciar[-_]?sesion)/?[\"']")
    RX_LOGIN_DEF = re.compile(r"(?i)\bdef\s+(?:login|signin|iniciar_sesion|autenticar|authenticate)\b|\b(?:verificar_contrasena|autenticar)\s*\(")
    RX_LIMITE = re.compile(r"(?i)intentos|max_?attempts|failed_?attempts|login_?attempts|rate.?limit|ratelimit|bloqueo|bloquead|lockout|lock_out|"
                           r"slowapi|limiter|throttl|\bsleep\s*\(|captcha|retry.?after|too many|\b429\b")

    def r_login(self):
        """Una sola vez por proyecto: hay login y ningun rastro de limite de intentos (fuerza bruta)."""
        codigo = [r for r in self.con_ext({".py", ".js", ".jsx", ".ts", ".tsx", ".mjs"}) if not es_test(r)]
        sitio = None
        for rx in (self.RX_LOGIN_RUTA, self.RX_LOGIN_DEF):
            for rel in codigo:
                for ln, linea in self.lineas(rel):
                    if not es_comentario(linea) and rx.search(linea):
                        sitio = (rel, ln)
                        break
                if sitio:
                    break
            if sitio:
                break
        if sitio and not self.RX_LIMITE.search(self.haystack()):
            self.add("LOGIN_SIN_LIMITE", "AVISA", sitio[0], sitio[1],
                     "hay login y ningun rastro de limite de intentos (intentos, bloqueo, rate limit, espera tras fallo): fuerza bruta de contrasenas")

    # ---- endurecimiento 2 (16/12): deserializacion, proxies, limites, cache, CORS, IDOR, listados, timeouts, subidas, cookies --
    # Estilo: AST de Python cuando se puede; criterio de "solo literales" (una expresion normal -- variable de entorno,
    # llamada, constante importada -- NO salta); se ignoran tests y comentarios. Todo AVISA salvo CORS_CREDENCIALES y
    # SECRETO_DEBIL (BLOQUEA) y DESERIALIZACION_INSEGURA cuando el dato viene claramente de la peticion.
    _MET_RUTA = {"get", "post", "put", "patch", "delete", "head", "options", "route", "api_route", "websocket"}
    RX_PETICION = re.compile(r"\brequest\b|\bbody\b|\bparams\b|\bquery_params\b")
    RX_PETICION_JS = re.compile(r"\breq(?:uest)?\b\s*\.|\bbody\b|\bparams\b|\bquery\b")
    EXT_JS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}

    def _py_ast(self):
        """Genera (rel, arbol, padres, texto, alias) de cada .py que no es test y se puede parsear."""
        for rel in self._py_codigo():
            arb = self._arbol(rel)
            if arb:
                yield rel, arb[0], arb[1], self.leer(rel), self._alias(arb[0])

    def _js_codigo(self) -> list[str]:
        return [r for r in self.con_ext(self.EXT_JS) if not es_test(r)]

    @staticmethod
    def _alias(tree) -> dict:
        al: dict[str, str] = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    al[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
            elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
                for a in n.names:
                    al[a.asname or a.name] = f"{n.module}.{a.name}"
        return al

    def _dotted(self, nodo, alias: dict, sesiones=()) -> str:
        """Nombre completo de lo llamado (requests.get, pickle.loads...) resolviendo imports; '' si no es un nombre simple."""
        partes: list[str] = []
        while isinstance(nodo, ast.Attribute):
            partes.append(nodo.attr)
            nodo = nodo.value
        if isinstance(nodo, ast.Call):
            d = self._dotted(nodo.func, alias)
            if d in ("requests.Session", "requests.sessions.Session"):
                return ".".join(["requests.Session()"] + partes[::-1])
            return ""
        if isinstance(nodo, ast.Name):
            raiz = "requests.Session()" if nodo.id in sesiones else alias.get(nodo.id, nodo.id)
            return ".".join([raiz] + partes[::-1])
        return ""

    def _es_literal(self, n) -> bool:
        if isinstance(n, ast.Constant):
            return True
        if isinstance(n, (ast.List, ast.Tuple)):
            return all(self._es_literal(e) for e in n.elts)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Add, ast.Mod)):
            return self._es_literal(n.left) and self._es_literal(n.right)
        if isinstance(n, ast.JoinedStr):
            return not any(isinstance(v, ast.FormattedValue) for v in n.values)
        return False

    @staticmethod
    def _kw(call, nombre):
        return next((k.value for k in call.keywords if k.arg == nombre), None)

    @staticmethod
    def _con_kwargs(call) -> bool:
        return any(k.arg is None for k in call.keywords)

    def _info_ruta(self, fn):
        """(ruta, decorador) si la funcion es una ruta web (@app.post("/x"), @bp.route, @api_view); si no, None."""
        for d in fn.decorator_list:
            if isinstance(d, ast.Call):
                f = d.func
                if isinstance(f, ast.Attribute) and f.attr in self._MET_RUTA:
                    ruta = None
                    if d.args and isinstance(d.args[0], ast.Constant) and isinstance(d.args[0].value, str):
                        ruta = d.args[0].value
                    v = self._kw(d, "path") or self._kw(d, "rule")
                    if isinstance(v, ast.Constant) and isinstance(v.value, str):
                        ruta = v.value
                    if ruta is not None and (ruta == "" or ruta.startswith("/")):
                        return ruta, d
                nom = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                if nom == "api_view":
                    return "", d
        return None

    def _rutas_py(self):
        """Genera (rel, fn, ruta, decorador_de_ruta, padres, texto) de cada funcion de ruta."""
        for rel, tree, padres, txt, alias in self._py_ast():
            for fn in ast.walk(tree):
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    r = self._info_ruta(fn)
                    if r:
                        yield rel, fn, r[0], r[1], padres, txt

    @staticmethod
    def _cuerpo(fn) -> str:
        return "\n".join(ast.unparse(s) for s in fn.body)

    def _hay_ext(self) -> str:
        """haystack() + configuracion de despliegue (Dockerfile, compose, .env, sh, yml, json) en minusculas."""
        if getattr(self, "_hay2", None) is None:
            trozos = [self.haystack()]
            for r in self.archivos:
                n = self.nombre(r).lower()
                if (n.startswith(("dockerfile", ".env", "procfile")) or n.endswith((".yml", ".yaml", ".sh", ".json", ".cfg", ".ini", ".env"))) \
                        and not es_test(r):
                    trozos.append(self.leer(r).lower())
            self._hay2 = "\n".join(trozos)
        return self._hay2

    @staticmethod
    def _span(txt: str, ini: int, abre: str = "(", cierra: str = ")", tope: int = 1500) -> str:
        """Texto desde txt[ini] (que es el signo de apertura) hasta su cierre equilibrado."""
        prof = 0
        for i in range(ini, min(len(txt), ini + tope)):
            c = txt[i]
            if c == abre:
                prof += 1
            elif c == cierra:
                prof -= 1
                if prof == 0:
                    return txt[ini:i + 1]
        return txt[ini:ini + tope]

    @staticmethod
    def _args_js(span: str) -> list[str]:
        """Argumentos de nivel superior de una llamada JS '(a, b, {..})' (respeta (), [], {} y textos)."""
        cuerpo = span[1:-1] if span.endswith(")") else span[1:]
        args, prof, cur, q = [], 0, [], ""
        for c in cuerpo:
            if q:
                cur.append(c)
                if c == q:
                    q = ""
                continue
            if c in "\"'`":
                q = c
            elif c in "([{":
                prof += 1
            elif c in ")]}":
                prof -= 1
            elif c == "," and prof == 0:
                args.append("".join(cur).strip())
                cur = []
                continue
            cur.append(c)
        if "".join(cur).strip():
            args.append("".join(cur).strip())
        return args

    @staticmethod
    def _linea_de(txt: str, pos: int) -> int:
        return txt.count("\n", 0, pos) + 1

    def _comentada(self, rel: str, ln: int) -> bool:
        ls = self.leer(rel).splitlines()
        return 1 <= ln <= len(ls) and es_comentario(ls[ln - 1])

    # ---- DESERIALIZACION_INSEGURA
    _PICKLE = {"pickle.loads", "pickle.load", "cPickle.loads", "cPickle.load", "_pickle.loads", "_pickle.load", "marshal.loads",
               "marshal.load", "dill.loads", "dill.load", "shelve.open", "jsonpickle.decode"}
    _YAML_MALO = {"Loader", "UnsafeLoader", "FullLoader", "CLoader", "CUnsafeLoader", "CFullLoader"}
    _SUBPROCESS = {"subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output", "subprocess.Popen"}

    def _tainted(self, fn) -> set[str]:
        """Nombres de la funcion que traen datos de la peticion: parametros de ruta (sin Depends) y variables asignadas desde request."""
        t: set[str] = set()
        if fn is None:
            return t
        if self._info_ruta(fn) is not None:
            a = fn.args
            pos = a.posonlyargs + a.args
            defs = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
            for arg, d in list(zip(pos, defs)) + list(zip(a.kwonlyargs, a.kw_defaults)):
                if arg.arg in ("self", "cls", "request", "req", "response", "db", "session"):
                    continue
                if d is not None and re.search(r"\bDepends\b|\bSecurity\b", ast.unparse(d)):
                    continue
                t.add(arg.arg)
        for _ in range(2):
            for n in ast.walk(fn):
                if isinstance(n, ast.Assign):
                    if self.RX_PETICION.search(ast.unparse(n.value)) or any(isinstance(x, ast.Name) and x.id in t for x in ast.walk(n.value)):
                        t |= {x.id for tg in n.targets for x in ast.walk(tg) if isinstance(x, ast.Name)}
        return t

    def _viene_de_peticion(self, arg, tainted: set[str]) -> bool:
        if self.RX_PETICION.search(ast.unparse(arg)):
            return True
        return any(isinstance(x, ast.Name) and x.id in tainted for x in ast.walk(arg))

    def r_deserializacion(self):
        for rel, tree, padres, txt, alias in self._py_ast():
            for nodo in ast.walk(tree):
                if not isinstance(nodo, ast.Call):
                    continue
                d = self._dotted(nodo.func, alias)
                if not d:
                    continue
                arg0 = nodo.args[0] if nodo.args else self._kw(nodo, "args")
                msg = None
                if d in ("eval", "exec") and nodo.args and not self._es_literal(nodo.args[0]):
                    msg = f"{d}() con argumento que no es literal: ejecuta codigo arbitrario; usar ast.literal_eval o una tabla de operaciones permitidas"
                elif d in self._PICKLE and arg0 is not None and not self._es_literal(arg0):
                    msg = f"{d.split('.')[0]}: deserializar datos que no son de fiar ejecuta codigo; usar json o firmar los datos"
                elif d in ("yaml.load", "yaml.load_all", "yaml.full_load", "yaml.full_load_all", "yaml.unsafe_load", "yaml.unsafe_load_all"):
                    malo = d.split(".")[1] not in ("load", "load_all")
                    if not malo:
                        lo = self._kw(nodo, "Loader") or (nodo.args[1] if len(nodo.args) > 1 else None)
                        malo = lo is None or ast.unparse(lo).split(".")[-1] in self._YAML_MALO
                    if malo and arg0 is not None and not self._es_literal(arg0):
                        msg = f"{d} sin SafeLoader: puede ejecutar codigo; usar yaml.safe_load"
                elif d in self._SUBPROCESS:
                    sh = self._kw(nodo, "shell")
                    if isinstance(sh, ast.Constant) and sh.value is True and arg0 is not None and not self._es_literal(arg0):
                        msg = "inyeccion de comandos: subprocess con shell=True y argumento que no es literal; pasar una lista de argumentos sin shell"
                elif d in ("os.system", "os.popen") and nodo.args and not self._es_literal(nodo.args[0]):
                    msg = f"inyeccion de comandos: {d} con argumento que no es literal; usar subprocess con lista de argumentos y sin shell"
                if not msg:
                    continue
                fn = self._funcion_de(nodo, padres)
                grado = "AVISA"
                if arg0 is not None and self._viene_de_peticion(arg0, self._tainted(fn)):
                    grado, msg = "BLOQUEA", msg + " (el dato viene de la peticion)"
                self.add("DESERIALIZACION_INSEGURA", grado, rel, nodo.lineno, msg)
        rx_eval = re.compile(r"(?<![\w.$])eval\s*\(\s*(?![\"'`][^\"'`$\\]*[\"'`]\s*\))")
        for rel in self._js_codigo():
            txt = self.leer(rel)
            vistos: set[int] = set()
            for m in list(rx_eval.finditer(txt)) + list(re.finditer(r"\bnew\s+Function\s*\(", txt)):
                ln = self._linea_de(txt, m.start())
                if ln in vistos or self._comentada(rel, ln):
                    continue
                if m.group(0).startswith("new"):
                    args = self._args_js(self._span(txt, m.end() - 1))
                    if args and all(re.fullmatch(r"[\"'][^\"'$\\]*[\"']", a) for a in args):
                        continue
                    que = "new Function(...)"
                else:
                    que = "eval(...)"
                vistos.add(ln)
                linea = txt.splitlines()[ln - 1]
                grado = "BLOQUEA" if self.RX_PETICION_JS.search(linea) else "AVISA"
                self.add("DESERIALIZACION_INSEGURA", grado, rel, ln,
                         f"{que} con texto que no es literal: ejecuta codigo arbitrario" + (" (el dato viene de la peticion)" if grado == "BLOQUEA" else ""))

    # ---- XFF_SIN_PROXY y CACHE_PRIVADA (c): cabeceras reenviadas
    RX_XFF = re.compile(r"(?i)[\"'`](?:http[-_])?(?:x[-_]forwarded[-_]for|x[-_]real[-_]ip|cf[-_]connecting[-_]ip)[\"'`]")
    RX_XHOST = re.compile(r"(?i)[\"'`](?:http[-_])?(?:x[-_]forwarded[-_]host|x[-_]host|x[-_]original[-_]url|x[-_]rewrite[-_]url)[\"'`]")
    RX_CTX_CABECERA = re.compile(r"(?i)\bget\(|\[|header|META")

    def _proxy_confiable(self) -> bool:
        h = self._hay_ext()
        comodin = bool(re.search(r"trusted_hosts\s*[=:]\s*\[?\s*[\"']\*[\"']|forwarded[-_]allow[-_]ips[\"']?\s*[=:\s]\s*[\"']?\*", h))
        if re.search(r"trusted_hosts\s*[=:]\s*(?!\[?\s*[\"']\*[\"'])[\[\"'\w]|forwarded[-_]allow[-_]ips[\"']?\s*[=:\s]\s*[\"']?(?!\*)[\w.\[]"
                     r"|proxyfix\(|trusted_prox|proxies_confianza|trust proxy[\"'`]\s*,\s*(?!true\b)[^\s)]", h):
            return True
        return "proxyheadersmiddleware" in h and not comodin

    def r_xff(self):
        usos: list[tuple[str, int, str]] = []
        for rel in self._py_codigo() + self._js_codigo():
            for ln, linea in self.lineas(rel):
                if es_comentario(linea) or not self.RX_CTX_CABECERA.search(linea):
                    continue
                if self.RX_XFF.search(linea):
                    usos.append((rel, ln, "xff"))
                if self.RX_XHOST.search(linea):
                    usos.append((rel, ln, "host"))
        confiable = self._proxy_confiable()
        for rel, ln, tipo in usos:
            if tipo == "xff" and not confiable:
                self.add("XFF_SIN_PROXY", "AVISA", rel, ln,
                         "se lee X-Forwarded-For / X-Real-IP / CF-Connecting-IP y el proyecto no configura proxies de confianza "
                         "(ProxyHeadersMiddleware con trusted_hosts, forwarded_allow_ips, ProxyFix, trust proxy): la IP se puede falsificar")
            elif tipo == "host":
                self.add("CACHE_PRIVADA", "AVISA", rel, ln,
                         "cabecera X-Forwarded-Host / X-Host / X-Original-URL no validada usada para construir URLs o claves de cache: "
                         "envenenamiento de cache; validar contra una lista de hosts permitidos")

    # ---- RUTA_SENSIBLE_SIN_LIMITE
    RX_SENSIBLE = re.compile(r"(?i)login|signin|registro|register|signup|recuperar|forgot|reset|password|contrasena|otp|verify|verificar|"
                             r"buscar|search|export|exportar|descargar")
    RX_NOM_LIMITE = re.compile(r"(?i)limit|limite|throttl|(?<![a-z])rate(?![a-z])")
    RX_LIMITE_GLOBAL = re.compile(r"(?i)slowapimiddleware|default_limits\s*=|default_throttle_classes|"
                                  r"add_middleware\(\s*\w*(?:ratelimit|throttl|limit)\w*|"
                                  r"app\.use\(\s*(?:[\"'`][^\"'`]*[\"'`]\s*,\s*)?(?:ratelimit|\w*limiter\w*|\w*ratelimit\w*|slowdown|\w*throttl\w*)")

    def _limite_global(self) -> bool:
        return bool(self.RX_LIMITE_GLOBAL.search(self._hay_ext()))

    def _file_limiter(self, tree) -> bool:
        """APIRouter(dependencies=[Depends(limiter)]) o FastAPI(dependencies=...) con limitador: cubre las rutas del archivo."""
        for n in ast.walk(tree):
            if isinstance(n, ast.Call):
                f = n.func
                nom = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
                if nom in ("APIRouter", "FastAPI", "include_router", "Blueprint"):
                    dep = self._kw(n, "dependencies")
                    if dep is not None and self.RX_NOM_LIMITE.search(ast.unparse(dep)):
                        return True
        return False

    def r_ruta_sensible(self):
        if self._limite_global():
            return
        cubierto: dict[str, bool] = {}
        for rel, fn, ruta, deco, padres, txt in self._rutas_py():
            if not self.RX_SENSIBLE.search(f"{ruta} {fn.name}"):
                continue
            if rel not in cubierto:
                cubierto[rel] = self._file_limiter(self._arbol(rel)[0])
            if cubierto[rel]:
                continue
            otros = [ast.unparse(d) for d in fn.decorator_list if d is not deco]
            dep = self._kw(deco, "dependencies") if isinstance(deco, ast.Call) else None
            dep_ruta = ast.unparse(dep) if dep is not None else ""
            en_firma = re.findall(r"Depends\(\s*([\w.]+)", ast.unparse(fn.args) + " " + dep_ruta)
            if any(self.RX_NOM_LIMITE.search(x) for x in otros + en_firma):
                continue
            self.add("RUTA_SENSIBLE_SIN_LIMITE", "AVISA", rel, fn.lineno,
                     f"ruta sensible ({ruta or fn.name}) sin limitador de peticiones (decorador limit/throttle, Depends(limiter) o limite global): "
                     "fuerza bruta, enumeracion o abuso; anadir un limite por IP y por cuenta")
        rx = re.compile(r"\b(?:app|router|\w*[Rr]outer|server|api)\s*\.\s*(get|post|put|patch|delete|all)\s*\(\s*([\"'`])(/[^\"'`]*)\2([^\n]*)")
        for rel in self._js_codigo():
            for ln, linea in self.lineas(rel):
                m = rx.search(linea)
                if not m or es_comentario(linea) or not self.RX_SENSIBLE.search(m.group(3)):
                    continue
                if self.RX_NOM_LIMITE.search(m.group(4)):
                    continue
                self.add("RUTA_SENSIBLE_SIN_LIMITE", "AVISA", rel, ln,
                         f"ruta sensible ({m.group(3)}) sin middleware de limite (rateLimit/limiter) en la misma linea ni limite global: "
                         "fuerza bruta, enumeracion o abuso")

    # ---- CACHE_PRIVADA (a) y (b)
    RX_SESION = re.compile(r"Depends\(\s*[\w.]*(?:current|user|usuario|auth|token|login)\w*|login_required|\bcurrent_user\b|request\.session|"
                           r"\bsession\[|\.set_cookie\(|usuario_actual|request\.user\b|get_current_\w+")
    RX_SESION_JS = re.compile(r"\breq\.session\b|\breq\.user\b|passport\.authenticate|express-session|cookie-session|\bres\.cookie\(")
    RX_CACHE_OK = re.compile(r"(?i)cache[-_]control[^\n]*(?:no-store|private)|(?:no-store|private)[^\n]*cache[-_]control|nocache")

    @staticmethod
    def _cache_publica(s: str) -> bool:
        s = s.lower()
        if "cache-control" not in s and "cache_control" not in s:
            return False
        if re.search(r"private|no-store|no-cache|\bno_store\b", s):
            return False
        return bool("public" in s or re.search(r"(?:max-age|s-maxage)\s*=\s*[1-9]|max_age\s*=\s*[1-9]", s))

    def r_cache_privada(self):
        hay_sesion = False
        for rel, tree, padres, txt, alias in self._py_ast():
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                decos = " ".join(ast.unparse(d) for d in fn.decorator_list)
                es_ruta = self._info_ruta(fn) is not None
                texto = decos + "\n" + self._cuerpo(fn) + "\n" + ast.unparse(fn.args)
                if not (es_ruta or re.search(r"login_required|cache_page|cached\(|cache_control", decos)) or not self.RX_SESION.search(texto):
                    continue
                hay_sesion = True
                if re.search(r"cache_page|\.cached\(|\bcache\(", decos) and not re.search(r"vary_on_cookie|private", decos):
                    self.add("CACHE_PRIVADA", "AVISA", rel, fn.lineno,
                             "respuesta de una ruta con sesion o usuario guardada en una cache compartida (cache_page / cached): puede servirse a otro usuario")
                    continue
                for st in ast.walk(fn):
                    if isinstance(st, (ast.Assign, ast.Expr, ast.Return, ast.AugAssign)) and self._cache_publica(ast.unparse(st)):
                        self.add("CACHE_PRIVADA", "AVISA", rel, st.lineno,
                                 "Cache-Control publico (public o max-age>0, sin private) en una ruta con sesion o usuario: "
                                 "una cache compartida puede servir datos de un usuario a otro; usar 'private, no-store'")
                        break
                if re.search(r"cache_control\(", decos) and re.search(r"public\s*=\s*True|max_age\s*=\s*[1-9]", decos) \
                        and not re.search(r"private\s*=\s*True", decos):
                    self.add("CACHE_PRIVADA", "AVISA", rel, fn.lineno,
                             "@cache_control publico en una vista con sesion o usuario: usar private=True / never_cache")
        if not hay_sesion and self.web:
            for rel in self._js_codigo():
                if self.RX_SESION_JS.search(self.leer(rel)):
                    hay_sesion = True
                    break
        if self.web and hay_sesion and not self.RX_CACHE_OK.search(self._hay_ext()):
            self.add("CACHE_PRIVADA", "AVISA", ".", 0,
                     "hay rutas con sesion pero ninguna respuesta lleva Cache-Control: private, no-store "
                     "(una cache compartida puede servir datos de un usuario a otro)")

    # ---- CORS_CREDENCIALES
    def r_cors_credenciales(self):
        def quitar_abierto(rel, ini, fin):
            self.hallazgos = [h for h in self.hallazgos if not (h.regla == "CORS_ABIERTO" and h.archivo == rel and ini <= h.linea <= fin)]

        def hay_estrella(n) -> bool:
            return any(isinstance(x, ast.Constant) and x.value in ("*", ".*", ".+") for x in ast.walk(n))

        def dict_con(x, clave, cond) -> bool:
            return isinstance(x, ast.Dict) and any(isinstance(kk, ast.Constant) and kk.value == clave and cond(vv) for kk, vv in zip(x.keys, x.values))
        msg = ("CORS con origen comodin (*) y credenciales a la vez: cualquier web puede leer respuestas de un usuario con sesion; "
               "poner una lista cerrada de origenes")
        for rel, tree, padres, txt, alias in self._py_ast():
            for nodo in ast.walk(tree):
                if isinstance(nodo, ast.Call):
                    d = self._dotted(nodo.func, alias).split(".")[-1]
                    es_cors = d in ("CORSMiddleware", "CORS", "cross_origin") or (
                        d == "add_middleware" and nodo.args and ast.unparse(nodo.args[0]).split(".")[-1] == "CORSMiddleware")
                    if not es_cors:
                        continue
                    estrella = any(k.arg in ("allow_origins", "origins", "allow_origin_regex", "origin") and hay_estrella(k.value) for k in nodo.keywords) \
                        or any(dict_con(x, "origins", hay_estrella) for x in ast.walk(nodo))
                    cred = any(k.arg in ("allow_credentials", "supports_credentials") and isinstance(k.value, ast.Constant) and k.value.value is True
                               for k in nodo.keywords) \
                        or any(dict_con(x, "supports_credentials", lambda v: isinstance(v, ast.Constant) and v.value is True) for x in ast.walk(nodo))
                    if estrella and cred:
                        self.add("CORS_CREDENCIALES", "BLOQUEA", rel, nodo.lineno, msg)
                        quitar_abierto(rel, nodo.lineno, getattr(nodo, "end_lineno", nodo.lineno))
            # Django: CORS_ALLOW_ALL_ORIGINS = True y CORS_ALLOW_CREDENTIALS = True en el mismo archivo
            verdad: dict[str, int] = {}
            for nodo in ast.walk(tree):
                if isinstance(nodo, ast.Assign) and isinstance(nodo.value, ast.Constant) and nodo.value.value is True:
                    for tg in nodo.targets:
                        if isinstance(tg, ast.Name):
                            verdad[tg.id] = nodo.lineno
            todos = [v for k, v in verdad.items() if re.fullmatch(r"CORS_(?:ORIGIN_)?ALLOW_ALL(?:_ORIGINS)?", k)]
            if todos and "CORS_ALLOW_CREDENTIALS" in verdad:
                self.add("CORS_CREDENCIALES", "BLOQUEA", rel, todos[0], msg)
                quitar_abierto(rel, todos[0], todos[0])
        for rel in self._js_codigo():
            txt = self.leer(rel)
            for m in re.finditer(r"\bcors\s*(?:(\()|:\s*(\{))", txt):
                ini = m.start(1) if m.group(1) else m.start(2)
                span = self._span(txt, ini, "(", ")") if m.group(1) else self._span(txt, ini, "{", "}")
                ln = self._linea_de(txt, m.start())
                if self._comentada(rel, ln):
                    continue
                if re.search(r"origin\s*:\s*(?:true\b|[\"'`]\*[\"'`])", span) and re.search(r"credentials\s*:\s*true\b", span):
                    self.add("CORS_CREDENCIALES", "BLOQUEA", rel, ln, msg)
                    quitar_abierto(rel, ln, ln + span.count("\n"))

    # ---- IDOR_SIN_PROPIETARIO
    RX_USUARIO = re.compile(r"Depends\(\s*[\w.]*(?:current|user|usuario|auth|token|login|require|verify)\w*|\bcurrent_user\b|get_current_\w+|usuario_actual|"
                            r"request\.user\b|current_active_user")
    RX_POR_ID = re.compile(r"\b(?:session|db|database|sess|s|conn)\.get\(|\.query\([^\n]*?\)\.get\(|\.filter\([^\n]*\bid\b|\.filter_by\(\s*(?:id|pk)\s*=|"
                           r"get_or_404\(|first_or_404\(|\.objects\.(?:get|filter)\(\s*(?:id|pk)\s*=|get_object_or_404\(|\.where\([^\n]*\bid\b|"
                           r"\bWHERE\s+(?:\w+\.)?id\s*=\s*(?:%s|\?|:\w+|\{|f?[\"'])", re.I)
    RX_PROPIETARIO = re.compile(r"(?i)owner|propietari|user_id|usuario_id|empresa_id|tenant|cliente_id|created_by|autor|"
                                r"\b(?:current_user|usuario_actual|usuario|user|me)\.(?:id|pk|uuid)\b|current_user\.\w*id\b")
    RX_403 = re.compile(r"\b403\b|HTTP_403|FORBIDDEN|PermissionDenied|PermissionError|\bForbidden\b")

    RX_FN_PROPIETARIO = re.compile(r"(?i)^_*(?:verificar|comprobar|exigir)_|_(?:participante|propietario|owner)$")

    def _comprueba_pertenencia(self, fn) -> bool:
        """La ruta llama a una auxiliar de comprobacion de pertenencia (_obtener_chat_participante, verificar_..., exigir_..., *_owner)
        pasandole el usuario actual (variable del Depends, usuario["uid"], current_user...). Sin el usuario no cuenta."""
        usr = {"current_user", "usuario_actual"}
        a = fn.args
        pos = a.posonlyargs + a.args
        defs = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
        for arg, d in list(zip(pos, defs)) + list(zip(a.kwonlyargs, a.kw_defaults)):
            if any(x is not None and self.RX_USUARIO.search(ast.unparse(x)) for x in (d, arg.annotation)):
                usr.add(arg.arg)
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign) and self.RX_USUARIO.search(ast.unparse(n.value)):
                usr |= {t.id for t in n.targets if isinstance(t, ast.Name)}
        for n in ast.walk(fn):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            nom = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if not (nom and self.RX_FN_PROPIETARIO.search(nom)):
                continue
            for e in list(n.args) + [k.value for k in n.keywords]:
                if any(isinstance(x, ast.Name) and x.id in usr for x in ast.walk(e)) or re.search(r"\bcurrent_user\b|\busuario_actual\b|request\.user\b", ast.unparse(e)):
                    return True
        return False

    def r_idor(self):
        for rel, fn, ruta, deco, padres, txt in self._rutas_py():
            firma = ast.unparse(fn.args)
            ids = {a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs if a.arg == "id" or a.arg.endswith("_id")}
            ids |= set(re.findall(r"\{(\w*id)(?::[^}]*)?\}", ruta)) | set(re.findall(r"<(?:\w+:)?(\w*id)>", ruta))
            ids = {i for i in ids if i}
            cuerpo = self._cuerpo(fn)
            if not ids or not (self.RX_USUARIO.search(firma) or self.RX_USUARIO.search(cuerpo)):
                continue
            if not (any(re.search(rf"\b{re.escape(i)}\b", cuerpo) for i in ids) and self.RX_POR_ID.search(cuerpo)):
                continue
            limpio = cuerpo
            for i in ids:  # el propio parametro de la ruta (user_id) no cuenta como "referencia al propietario"
                limpio = re.sub(rf"\b{re.escape(i)}\b", "", limpio)
            if self.RX_PROPIETARIO.search(limpio) or self.RX_403.search(cuerpo):
                continue
            if any(isinstance(n, ast.If) and any(isinstance(c, ast.Compare) and any(isinstance(o, (ast.Eq, ast.NotEq, ast.In, ast.NotIn)) for o in c.ops)
                                                 for c in ast.walk(n.test)) and re.search(r"\b40[34]\b|abort|raise", ast.unparse(n))
                   for n in ast.walk(fn)):
                continue
            if self._comprueba_pertenencia(fn):
                continue
            self.add("IDOR_SIN_PROPIETARIO", "AVISA", rel, fn.lineno,
                     f"posible IDOR (heuristica): la ruta consulta por {', '.join(sorted(ids))} con usuario actual y no se ve ninguna comprobacion de "
                     "propietario (owner/user_id/403): filtrar por el usuario o comprobar que el objeto es suyo")

    # ---- LISTADO_SIN_LIMITE
    _PAG = {"limit", "page_size", "per_page", "pagesize", "size", "take", "max_results", "limite", "por_pagina", "tamano"}
    RX_PAGINA = re.compile(r"(?i)\.limit\(|\blimit\b|paginat|page_size|per_page|\boffset\b|\bskip\b|islice|\.take\(|fetchmany\(|\bFETCH\s+FIRST\b")
    RX_UNA_FILA = re.compile(r"(?i)\.fetchone\(|\.first\(|scalar_one|scalar\(|\.one\(|\.one_or_none\(")

    def r_listado(self):
        for rel, fn, ruta, deco, padres, txt in self._rutas_py():
            cuerpo = self._cuerpo(fn)
            # (b) parametros de pagina con Query(...) sin maximo
            a = fn.args
            pos = a.posonlyargs + a.args
            defs = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
            for arg, d in list(zip(pos, defs)) + list(zip(a.kwonlyargs, a.kw_defaults)):
                if arg.arg.lower() not in self._PAG:
                    continue
                qs = [x for sub in (d, arg.annotation) if sub is not None for x in ast.walk(sub)
                      if isinstance(x, ast.Call) and ast.unparse(x.func).split(".")[-1] in ("Query", "Field")]
                if qs and not any(k.arg in ("le", "lt", "max_value", "maximum", "max_length") for q in qs for k in q.keywords):
                    self.add("LISTADO_SIN_LIMITE", "AVISA", rel, arg.lineno,
                             f"parametro '{arg.arg}' sin maximo de pagina (Query sin le=): alguien puede pedir millones de filas; poner le=100 o similar")
            # (a) listado sin paginar
            hallado = None
            for n in ast.walk(fn):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                    if (n.func.attr == "all" and not n.args and not n.keywords) or n.func.attr == "fetchall":
                        p = padres.get(n)
                        if isinstance(p, ast.Attribute) and p.attr in ("count", "exists", "first", "delete", "update", "aggregate"):
                            continue
                        hallado = hallado or n.lineno
                elif isinstance(n, ast.Constant) and isinstance(n.value, str) and re.match(r"(?is)\s*select\b.+\bfrom\b", n.value) \
                        and not re.search(r"(?i)\blimit\b|\bwhere\s+(?:\w+\.)?id\s*=|count\(", n.value) and not self.RX_UNA_FILA.search(cuerpo):
                    hallado = hallado or n.lineno
            if hallado and not self.RX_PAGINA.search(cuerpo) \
                    and not any(isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice) for n in ast.walk(fn)):
                self.add("LISTADO_SIN_LIMITE", "AVISA", rel, hallado,
                         "listado sin paginar (.all() / fetchall() / SELECT sin LIMIT) en una ruta: con muchos datos tumba la base y la memoria; paginar con maximo")

    # ---- HTTP_SIN_TIMEOUT
    _HTTP_MET = {"get", "post", "put", "patch", "delete", "head", "options", "request"}

    def r_http_timeout(self):
        for rel, tree, padres, txt, alias in self._py_ast():
            sesiones: set[str] = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) \
                        and self._dotted(n.value.func, alias) in ("requests.Session", "requests.sessions.Session"):
                    sesiones |= {t.id for t in n.targets if isinstance(t, ast.Name)}
                elif isinstance(n, ast.withitem) and isinstance(n.context_expr, ast.Call) and isinstance(n.optional_vars, ast.Name) \
                        and self._dotted(n.context_expr.func, alias) in ("requests.Session", "requests.sessions.Session"):
                    sesiones.add(n.optional_vars.id)
            for nodo in ast.walk(tree):
                if not isinstance(nodo, ast.Call):
                    continue
                d = self._dotted(nodo.func, alias, sesiones)
                sin = False
                if d.startswith("requests."):
                    m = d.rsplit(".", 1)[-1]
                    if m in self._HTTP_MET and d.count(".") <= (2 if "()" in d else 1):
                        t = self._kw(nodo, "timeout")
                        sin = t is None and not self._con_kwargs(nodo)
                        if isinstance(t, ast.Constant) and t.value is None:
                            sin = True
                elif d == "urllib.request.urlopen":
                    sin = self._kw(nodo, "timeout") is None and len(nodo.args) < 3 and not self._con_kwargs(nodo)
                elif d.startswith("httpx."):
                    t = self._kw(nodo, "timeout")
                    if isinstance(t, ast.Constant) and t.value is None \
                            and d.rsplit(".", 1)[-1] in (self._HTTP_MET | {"Client", "AsyncClient"}):
                        sin = True
                if sin:
                    self.add("HTTP_SIN_TIMEOUT", "AVISA", rel, nodo.lineno,
                             f"{d}(...) sin timeout: una respuesta que no llega deja colgado el proceso; poner timeout=(conexion, lectura)")

    # ---- SUBIDA_SIN_LIMITE
    RX_SUBIDA_PY = re.compile(r"\bUploadFile\b|request\.files\b|\bFileStorage\b")
    RX_SUBIDA_JS = re.compile(r"\bmulter\s*\(|require\(\s*[\"']multer[\"']\s*\)|from\s+[\"']multer[\"']|express-fileupload|\bbusboy\b|\bformidable\b")
    RX_LIMITE_SUBIDA = re.compile(r"(?i)max_content_length|max_size|max_upload|max_subida|max_file|tamano_max|max_body|filesize|file_size_limit|"
                                  r"data_upload_max_memory_size|file_upload_max_memory_size|client_max_body_size|limitrequestbody|content-length|content_length|"
                                  r"\.size\s*(?:>|>=)|len\(\s*(?:contenido|content|data|file\w*|body|raw|upload\w*|archivo\w*|datos)\s*\)\s*(?:>|>=)")
    _SANEA = re.compile(r"secure_filename|uuid|basename|sanitiz|slugify|get_valid_name|\.name\b")

    def r_subida(self):
        sitio = None
        for rel in self._py_codigo() + self._js_codigo():
            rx = self.RX_SUBIDA_PY if rel.endswith(".py") else self.RX_SUBIDA_JS
            for ln, linea in self.lineas(rel):
                if not es_comentario(linea) and rx.search(linea):
                    sitio = sitio or (rel, ln)
        if sitio and not self.RX_LIMITE_SUBIDA.search(self._hay_ext()):
            self.add("SUBIDA_SIN_LIMITE", "AVISA", sitio[0], sitio[1],
                     "hay subida de archivos y ningun limite de tamano (MAX_CONTENT_LENGTH, max_size, limits.fileSize, comprobar el tamano): "
                     "un archivo enorme llena el disco o la memoria")
        for rel, tree, padres, txt, alias in self._py_ast():
            vistos: set[int] = set()
            for nodo in ast.walk(tree):
                if isinstance(nodo, ast.Call):
                    d = self._dotted(nodo.func, alias)
                    f = nodo.func
                    es_sumidero = d in ("open", "os.path.join", "pathlib.Path", "Path", "io.open", "shutil.copyfileobj") or \
                        (isinstance(f, ast.Attribute) and f.attr in ("save", "joinpath", "write_bytes", "open"))
                    partes = list(nodo.args) + [k.value for k in nodo.keywords]
                elif isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Div):
                    es_sumidero, partes = True, [nodo.right]
                else:
                    continue
                if not es_sumidero or nodo.lineno in vistos:
                    continue
                fn = self._funcion_de(nodo, padres)
                ambito = ast.unparse(fn) if fn is not None else txt
                if self._SANEA.search(ambito):
                    continue
                sucios: set[str] = set()
                if fn is not None:
                    for n in ast.walk(fn):
                        if isinstance(n, ast.Assign) and any(isinstance(x, ast.Attribute) and x.attr == "filename" for x in ast.walk(n.value)):
                            sucios |= {t.id for t in n.targets if isinstance(t, ast.Name)}
                if any((isinstance(x, ast.Attribute) and x.attr == "filename") or (isinstance(x, ast.Name) and x.id in sucios)
                       for p in partes for x in ast.walk(p)):
                    vistos.add(nodo.lineno)
                    self.add("SUBIDA_SIN_LIMITE", "AVISA", rel, nodo.lineno,
                             "path traversal: se usa el nombre de archivo del cliente (.filename) para guardar o abrir sin sanear; "
                             "usar secure_filename o un uuid y comprobar que la ruta queda dentro de la carpeta")

    # ---- COOKIE_SIN_FLAGS
    _CFG_COOKIE = re.compile(r"(?i)^(?:SESSION_COOKIE_SECURE|SESSION_COOKIE_HTTPONLY|CSRF_COOKIE_SECURE|CSRF_COOKIE_HTTPONLY|"
                             r"REMEMBER_COOKIE_SECURE|REMEMBER_COOKIE_HTTPONLY)$")

    @staticmethod
    def _nombre_destino(tg) -> str:
        if isinstance(tg, ast.Name):
            return tg.id
        if isinstance(tg, ast.Attribute):
            return tg.attr
        if isinstance(tg, ast.Subscript) and isinstance(tg.slice, ast.Constant):
            return str(tg.slice.value)
        return ""

    def r_cookies(self):
        for rel, tree, padres, txt, alias in self._py_ast():
            for nodo in ast.walk(tree):
                if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute) and nodo.func.attr == "set_cookie":
                    if self._con_kwargs(nodo) or len(nodo.args) >= 7:
                        continue
                    faltan = []
                    for nom in ("httponly", "secure"):
                        v = self._kw(nodo, nom)
                        if v is None or (isinstance(v, ast.Constant) and v.value is not True):
                            faltan.append(nom + "=True")
                    ss = self._kw(nodo, "samesite")
                    sec = self._kw(nodo, "secure")
                    if ss is None or (isinstance(ss, ast.Constant) and not ss.value):
                        faltan.append("samesite")
                    elif isinstance(ss, ast.Constant) and str(ss.value).lower() == "none" \
                            and (sec is None or (isinstance(sec, ast.Constant) and sec.value is not True)):
                        faltan.append("secure con samesite=None")
                    if faltan:
                        self.add("COOKIE_SIN_FLAGS", "AVISA", rel, nodo.lineno,
                                 f"set_cookie sin flags de seguridad ({', '.join(faltan)}): se lee desde JavaScript, viaja por http o se envia desde otras webs")
                    continue
                pares = []
                if isinstance(nodo, ast.Assign):
                    pares = [(self._nombre_destino(tg), nodo.value, nodo.lineno) for tg in nodo.targets]
                elif isinstance(nodo, ast.Call):
                    pares = [(k.arg or "", k.value, nodo.lineno) for k in nodo.keywords]
                for nom, val, ln in pares:
                    if self._CFG_COOKIE.match(nom) and isinstance(val, ast.Constant) and val.value is False:
                        self.add("COOKIE_SIN_FLAGS", "AVISA", rel, ln, f"{nom} = False: la cookie de sesion queda sin proteccion (HttpOnly/Secure)")
        for rel in self._js_codigo():
            txt = self.leer(rel)
            for m in re.finditer(r"\b(?:res|response|reply)\s*\.\s*(?:cookie|setCookie)\s*\(", txt):
                ln = self._linea_de(txt, m.start())
                if self._comentada(rel, ln):
                    continue
                span = self._span(txt, m.end() - 1)
                args = self._args_js(span)
                if "..." in span or len(args) < 2:
                    continue
                opts = args[2] if len(args) > 2 else ""
                if opts and not opts.startswith("{"):
                    continue  # opciones en una variable: no se sabe
                faltan = []
                for clave in ("httpOnly", "secure"):
                    v = re.search(rf"\b{clave}\s*:\s*([^,}}\s]+)", opts)
                    if not v or v.group(1) == "false":
                        faltan.append(f"{clave}: true")
                ss = re.search(r"\bsameSite\s*:\s*([^,}\s]+)", opts)
                if not ss or ss.group(1) in ("false", "undefined", "null"):
                    faltan.append("sameSite")
                if faltan:
                    self.add("COOKIE_SIN_FLAGS", "AVISA", rel, ln,
                             f"res.cookie sin flags de seguridad ({', '.join(faltan)}): se lee desde JavaScript, viaja por http o se envia desde otras webs")

    # ---- SECRETO_DEBIL
    RX_NOM_SECRETO = re.compile(r"(?i)^(?:SECRET_KEY|JWT_SECRET|JWT_SECRET_KEY|SECRET|TOKEN_SECRET|SESSION_SECRET|APP_SECRET|CLAVE_SECRETA)$")

    def r_secreto_debil(self):
        ya = {(h.archivo, h.linea) for h in self.hallazgos if h.regla == "SECRETO"}
        msg = ("secreto escrito en el codigo con un valor fijo (corto o adivinable, tipo 'changeme'): "
               "leerlo de una variable de entorno o de un gestor (os.environ)")

        def ejemplo(rel):
            n = self.nombre(rel).lower()
            return "example" in n or "sample" in n or n.endswith((".dist", ".template"))
        for rel, tree, padres, txt, alias in self._py_ast():
            if ejemplo(rel):
                continue
            for nodo in ast.walk(tree):
                pares = []
                if isinstance(nodo, (ast.Assign, ast.AnnAssign)) and nodo.value is not None:
                    tgs = nodo.targets if isinstance(nodo, ast.Assign) else [nodo.target]
                    pares = [(self._nombre_destino(tg), nodo.value, nodo.lineno) for tg in tgs]
                elif isinstance(nodo, ast.Call):
                    pares = [(k.arg or "", k.value, nodo.lineno) for k in nodo.keywords]
                for nom, val, ln in pares:
                    if self.RX_NOM_SECRETO.match(nom) and isinstance(val, ast.Constant) and isinstance(val.value, (str, bytes)) \
                            and val.value.strip() and (rel, ln) not in ya:
                        ya.add((rel, ln))
                        self.add("SECRETO_DEBIL", "BLOQUEA", rel, ln, msg)
        rx = re.compile(r"(?i)\b(SECRET_KEY|JWT_SECRET(?:_KEY)?|SECRET|TOKEN_SECRET|SESSION_SECRET|APP_SECRET|CLAVE_SECRETA)\b[\"']?\s*[:=]\s*[\"'`]([^\"'`\n]+)[\"'`]")
        for rel in self._js_codigo():
            if ejemplo(rel):
                continue
            for ln, linea in self.lineas(rel):
                if not es_comentario(linea) and rx.search(linea) and (rel, ln) not in ya:
                    ya.add((rel, ln))
                    self.add("SECRETO_DEBIL", "BLOQUEA", rel, ln, msg)

    # ---- endurecimiento 3 (16/12): REGEX_SIN_TOPE, CUERPO_SIN_LIMITE, DOCS_EXPUESTOS, XFF_COMODIN ------------------------------
    _RE_FUNCS = {"search", "match", "fullmatch", "findall", "finditer", "sub", "subn", "split"}
    _RE_SUB = {"sub", "subn"}
    # cuantificadores anidados: (...+)+  (...*)*  (...+)*  (tambien con +? / *? dentro)
    RX_RE_ANIDADO = re.compile(r"\((?:[^()\\]|\\.)*[+*]\??\)[+*{]")
    # \s* + [...]? (o un caracter opcional) + \s*, p. ej. \s*[:\-]?\s*
    RX_RE_ESPACIO_OPC = re.compile(r"\\s\*(?:\[[^\]]*\]|\\.|[^\\\s\[\]()*+?{}|])\?\\s\*")
    # clase con + seguida de un literal de puntuacion: [a-z0-9._%+-]+@  (la clase tambien lleva puntuacion)
    RX_RE_CLASE_MAS = re.compile(r"\[(?!\^)((?:[^\]\\]|\\.)+)\]\+(\\[^\w\s]|[^\s\\\[\](){}|*+?.^$\w])")

    @classmethod
    def _re_peligrosa(cls, patron: str) -> str | None:
        if cls.RX_RE_ANIDADO.search(patron):
            return "cuantificadores anidados (por ejemplo (a+)+): backtracking exponencial (ReDoS)"
        if cls.RX_RE_ESPACIO_OPC.search(patron):
            return r"\s* + caracter opcional + \s* seguidos (por ejemplo \s*[:\-]?\s*): backtracking cuadratico o peor (ReDoS)"
        anclado = re.match(r"(?:\((?:\?[:=!]|\?P?<\w+>)?)*(?:\^|\\A)", patron) is not None  # empieza con ^ o \A (tambien dentro de un grupo inicial)
        for m in ([] if anclado else cls.RX_RE_CLASE_MAS.finditer(patron)):  # anclada: sin reinicios cuadraticos
            resto = re.sub(r"\\[wdsWDS]", "", m.group(1))
            resto = re.sub(r"[A-Za-z0-9]-[A-Za-z0-9]", "", resto).replace("\\", "")
            if any(not c.isalnum() for c in resto):
                return "clase con + seguida de un literal de la misma familia (por ejemplo [a-z0-9._%+-]+@): backtracking cuadratico (ReDoS)"
        return None

    _RX_TOPE_CONST = re.compile(r"^_*[A-Z][A-Z0-9_]*$")

    def _numero_o_constante(self, n) -> bool:
        return (isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)) \
            or (isinstance(n, ast.Name) and bool(self._RX_TOPE_CONST.match(n.id)))

    def _archivo_con_tope(self, tree) -> bool:
        """Heuristica A NIVEL DE ARCHIVO (no se sigue el flujo): el archivo recorta con [:N] / [:CONSTANTE] o compara len(...) con un
        tope (> >= < <=) contra un numero o una CONSTANTE_EN_MAYUSCULAS. Se usa para no avisar del patron peligroso (parte a)."""
        for n in ast.walk(tree):
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice) and n.slice.lower is None and n.slice.upper is not None \
                    and self._numero_o_constante(n.slice.upper):
                return True
            if isinstance(n, ast.Compare) and all(isinstance(o, (ast.Gt, ast.GtE, ast.Lt, ast.LtE)) for o in n.ops):
                partes = [n.left] + list(n.comparators)
                if any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id == "len" for x in partes) \
                        and any(self._numero_o_constante(x) for x in partes):
                    return True
        return False

    def _campos_max_length(self) -> set[str]:
        """Nombres de campo que en algun modelo llevan max_length (Field(max_length=), constr(max_length=), StringConstraints...)."""
        if getattr(self, "_campos_ml", None) is None:
            campos: set[str] = set()
            for rel in self._py_codigo():
                arb = self._arbol(rel)
                if not arb:
                    continue
                for c in ast.walk(arb[0]):
                    if isinstance(c, ast.ClassDef):
                        for st in c.body:
                            tg = st.target if isinstance(st, ast.AnnAssign) else (st.targets[0] if isinstance(st, ast.Assign) and len(st.targets) == 1 else None)
                            if isinstance(tg, ast.Name) and "max_length" in ast.unparse(st):
                                campos.add(tg.id)
            self._campos_ml = campos
        return self._campos_ml

    @staticmethod
    def _params_con_max(fn) -> set[str]:
        a = fn.args
        pos = a.posonlyargs + a.args
        defs = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
        res: set[str] = set()
        for arg, d in list(zip(pos, defs)) + list(zip(a.kwonlyargs, a.kw_defaults)):
            if any(x is not None and "max_length" in ast.unparse(x) for x in (d, arg.annotation)):
                res.add(arg.arg)
        return res

    def _regex_texto(self, call, alias, compiladas: set[str]):
        """Expresion del texto sobre el que se aplica una regex en esta llamada (re.search(p, t) o X.search(t)), o None."""
        d = self._dotted(call.func, alias)
        if d.startswith("re.") and d[3:] in self._RE_FUNCS:
            idx = 2 if d[3:] in self._RE_SUB else 1
        elif isinstance(call.func, ast.Attribute) and call.func.attr in self._RE_FUNCS and isinstance(call.func.value, ast.Name) \
                and call.func.value.id in compiladas:
            idx = 1 if call.func.attr in self._RE_SUB else 0
        else:
            return None
        if len(call.args) > idx:
            return call.args[idx]
        return self._kw(call, "string")

    def _texto_acotado(self, texto, fn, campos: set[str], params_max: set[str]) -> bool:
        """El texto ya tiene tope: troceado ([:200]), len() antes en la funcion, campo con max_length en el modelo o Query(max_length=)."""
        if isinstance(texto, ast.Subscript) and isinstance(texto.slice, ast.Slice) and texto.slice.upper is not None:
            return True
        base = texto
        while isinstance(base, ast.Call) and isinstance(base.func, ast.Attribute):  # texto.strip().lower() -> texto
            base = base.func.value
        if isinstance(base, ast.Subscript) and isinstance(base.slice, ast.Slice) and base.slice.upper is not None:
            return True
        cand = {ast.unparse(texto), ast.unparse(base)}
        if isinstance(base, ast.Attribute) and base.attr in campos:
            return True
        if isinstance(base, ast.Name) and base.id in params_max:
            return True
        for n in ast.walk(fn):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "len" and n.args \
                    and ast.unparse(n.args[0]) in cand and n.lineno <= getattr(texto, "lineno", n.lineno):
                return True
        return False

    def r_regex(self):
        vistos: set[tuple[str, int]] = set()
        campos = self._campos_max_length()
        for rel, tree, padres, txt, alias in self._py_ast():
            consts = {t.id: n.value.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
                      and isinstance(n.value.value, str) for t in n.targets if isinstance(t, ast.Name)}
            compiladas: set[str] = set()
            for n in ast.walk(tree):
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and self._dotted(n.value.func, alias) == "re.compile":
                    compiladas |= {t.id for t in n.targets if isinstance(t, ast.Name)}
            # (a) patron literal peligroso, venga o no de la peticion (no se avisa si el archivo recorta o compara len() con un tope)
            tope_archivo = self._archivo_con_tope(tree)
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                d = self._dotted(n.func, alias)
                if not (d == "re.compile" or (d.startswith("re.") and d[3:] in self._RE_FUNCS)) or not n.args:
                    continue
                p = n.args[0]
                patron = p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else consts.get(p.id) if isinstance(p, ast.Name) else None
                motivo = self._re_peligrosa(patron) if patron else None
                if motivo and not tope_archivo and (rel, n.lineno) not in vistos:
                    vistos.add((rel, n.lineno))
                    self.add("REGEX_SIN_TOPE", "AVISA", rel, n.lineno, f"expresion regular peligrosa: {motivo}; simplificar el patron o limitar el largo del texto")
            # (b) regex sobre texto de la peticion sin tope de largo (en la ruta o en una funcion a la que la ruta le pasa el dato)
            funcs = {f.name: f for f in tree.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))}
            hechos: set[tuple[str, frozenset]] = set()

            def analizar(fn, tainted: set[str], prof: int):
                clave = (fn.name, frozenset(tainted))
                if clave in hechos or not tainted and self._info_ruta(fn) is None:
                    return
                hechos.add(clave)
                pmax = self._params_con_max(fn)
                for n in ast.walk(fn):
                    if not isinstance(n, ast.Call):
                        continue
                    texto = self._regex_texto(n, alias, compiladas)
                    if texto is not None:
                        if self._viene_de_peticion(texto, tainted) and not self._texto_acotado(texto, fn, campos, pmax) \
                                and (rel, n.lineno) not in vistos:
                            vistos.add((rel, n.lineno))
                            self.add("REGEX_SIN_TOPE", "AVISA", rel, n.lineno,
                                     "regex aplicada a texto de la peticion sin tope de largo (ni len() antes ni max_length en el modelo): "
                                     "una cadena enorme o hecha a proposito la cuelga; limitar el largo antes (Field(max_length=...) o len())")
                        continue
                    if prof < 2 and isinstance(n.func, ast.Name) and n.func.id in funcs and funcs[n.func.id] is not fn:
                        h = funcs[n.func.id]
                        nombres = [a.arg for a in h.args.posonlyargs + h.args.args]
                        pasa: set[str] = set()
                        for i, a in enumerate(n.args):
                            if i < len(nombres) and self._viene_de_peticion(a, tainted) and not self._texto_acotado(a, fn, campos, pmax):
                                pasa.add(nombres[i])
                        for k in n.keywords:
                            if k.arg and self._viene_de_peticion(k.value, tainted) and not self._texto_acotado(k.value, fn, campos, pmax):
                                pasa.add(k.arg)
                        if pasa:
                            analizar(h, pasa, prof + 1)
            for fn in ast.walk(tree):
                if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and self._info_ruta(fn) is not None:
                    analizar(fn, self._tainted(fn), 0)

    # ---- CUERPO_SIN_LIMITE
    RX_CUERPO_FAST = re.compile(r"content[-_]length|max_?body|body_?limit|limit_?upload|max_?request_?(?:body_)?size|request_max_size|"
                                r"client_max_body_size|max_upload|len\(\s*(?:await\s+)?request\.body\(\)|len\(\s*body\s*\)\s*>")
    RX_CUERPO_FLASK = re.compile(r"max_content_length|content[-_]length|client_max_body_size|max_?body")

    def r_cuerpo(self):
        """Una vez por proyecto: FastAPI/Starlette sin comprobar content-length ni el tamano del cuerpo, o Flask sin MAX_CONTENT_LENGTH."""
        sitios: dict[str, tuple[str, int]] = {}
        for rel, tree, padres, txt, alias in self._py_ast():
            for n in ast.walk(tree):
                if isinstance(n, ast.Call):
                    d = self._dotted(n.func, alias)
                    tipo = "fast" if d in ("FastAPI", "Starlette", "fastapi.FastAPI", "starlette.applications.Starlette") else \
                        "flask" if d in ("Flask", "flask.Flask") else None
                    if tipo and tipo not in sitios:
                        sitios[tipo] = (rel, n.lineno)
        h = self._hay_ext()
        if "fast" in sitios and not self.RX_CUERPO_FAST.search(h):
            rel, ln = sitios["fast"]
            self.add("CUERPO_SIN_LIMITE", "AVISA", rel, ln,
                     "FastAPI/Starlette sin ningun control del tamano del cuerpo (ni content-length, ni MAX_BODY, ni len(await request.body())): "
                     "un cuerpo enorme llena la memoria; poner un middleware que corte con 413 y limite tambien en el proxy (client_max_body_size)")
        elif "flask" in sitios and not self.RX_CUERPO_FLASK.search(h):
            rel, ln = sitios["flask"]
            self.add("CUERPO_SIN_LIMITE", "AVISA", rel, ln,
                     "Flask sin MAX_CONTENT_LENGTH: un cuerpo enorme llena la memoria; app.config['MAX_CONTENT_LENGTH'] = <bytes>")

    # ---- DOCS_EXPUESTOS
    _DOCS_KW = ("docs_url", "redoc_url", "openapi_url")

    def _docs_desactivado(self, v) -> bool:
        if isinstance(v, ast.Constant):
            return not v.value
        if isinstance(v, ast.IfExp):
            return self._docs_desactivado(v.body) or self._docs_desactivado(v.orelse)
        return True  # variable o condicion de entorno (docs_url=DOCS_URL): no se sabe, no se avisa

    def _filtro_docs(self) -> bool:
        """Hay un middleware que responde 404 a rutas que acaban en /docs, /redoc u /openapi.json."""
        for rel in self._py_codigo():
            t = self.leer(rel)
            if "404" in t and "endswith" in t and re.search(r"[\"']/docs[\"']", t) and "openapi.json" in t:
                return True
        return False

    def _docs_apagados_despues(self, tree, txt, var: str) -> bool:
        """La sub-app/app guardada en `var` se arregla despues: var.docs_url = var.openapi_url = None (encadenado o suelto), o se filtran
        var.router.routes con un conjunto que contiene "/docs" y "/openapi.json"."""
        nones: set[str] = set()
        filtra = False
        for n in ast.walk(tree):
            if not isinstance(n, ast.Assign):
                continue
            for t in n.targets:
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == var and t.attr in self._DOCS_KW \
                        and isinstance(n.value, ast.Constant) and n.value.value is None:
                    nones.add(t.attr)
                if ast.unparse(t).startswith(f"{var}.router.routes") and "/docs" in txt and "/openapi.json" in txt:
                    filtra = True
        return {"docs_url", "openapi_url"} <= nones or filtra

    def r_docs(self):
        filtro = None
        for rel, tree, padres, txt, alias in self._py_ast():
            monta: dict = {}
            for n in ast.walk(tree):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "mount" and len(n.args) >= 2 \
                        and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                    sub = n.args[1]
                    monta[sub.id if isinstance(sub, ast.Name) else id(sub)] = n.args[0].value
            for n in ast.walk(tree):
                if not isinstance(n, ast.Call):
                    continue
                d = self._dotted(n.func, alias)
                es_fastapi = d in ("FastAPI", "fastapi.FastAPI")
                eas = self._kw(n, "export_asgi_app")
                es_flet = d in ("flet_fastapi.app", "flet.fastapi.app", "flet_fastapi.FletApp") or (
                    d in ("flet.app", "ft.app", "flet.app_async") and isinstance(eas, ast.Constant) and eas.value is True)
                if not (es_fastapi or es_flet) or self._con_kwargs(n):
                    continue
                ruta = monta.get(id(n))
                p = padres.get(n)
                if isinstance(p, ast.Assign) and any(isinstance(t, ast.Name) and self._docs_apagados_despues(tree, txt, t.id) for t in p.targets):
                    continue
                if ruta is None and isinstance(p, ast.Assign):
                    ruta = next((monta[t.id] for t in p.targets if isinstance(t, ast.Name) and t.id in monta), None)
                if filtro is None:
                    filtro = self._filtro_docs()
                if filtro:
                    return
                kws = {k: self._kw(n, k) for k in self._DOCS_KW}
                if es_fastapi:
                    expuestas = [k for k, v in kws.items() if v is None or not self._docs_desactivado(v)]
                    if expuestas:
                        self.add("DOCS_EXPUESTOS", "AVISA", rel, n.lineno,
                                 f"FastAPI(...) deja activo {', '.join(expuestas)}: /docs, /redoc y /openapi.json ensenan toda la API a cualquiera; "
                                 "docs_url=None, redoc_url=None, openapi_url=None (o activarlos solo fuera de produccion con una variable de entorno)")
                else:
                    if all(v is not None for v in kws.values()) and all(self._docs_desactivado(v) for v in kws.values()):
                        continue
                    donde = ruta or "/ruta"
                    self.add("DOCS_EXPUESTOS", "AVISA", rel, n.lineno,
                             f"sub-app ASGI de Flet montada ({donde}) sin desactivar su documentacion: comprueba que {donde.rstrip('/')}/docs "
                             "(y /redoc, /openapi.json) no responde, o filtralos con un middleware que devuelva 404")

    # ---- XFF_COMODIN (BLOQUEA)
    RX_XFF_COMODIN = re.compile(r"(?i)forwarded[-_]allow[-_]ips[\"']?\s*(?:[=:,]|\s)\s*[\"']?\*(?![\w./-])")

    def r_xff_comodin(self):
        """--forwarded-allow-ips='*' (y equivalentes): confiar en la cabecera de cualquiera es lo mismo que no configurar proxies."""
        for rel in self.archivos:
            n = self.nombre(rel).lower()
            ext = Path(rel).suffix.lower()
            if es_test(rel) or not (n.startswith(("dockerfile", "docker-compose", "compose", ".env")) or n == "procfile" or n in EJEMPLO_ENV
                                    or ext in {".service", ".sh", ".ps1", ".toml", ".ini", ".py", ".cfg", ".conf", ".yml", ".yaml"}):
                continue
            if n.startswith(".env") and n not in EJEMPLO_ENV and not n.endswith(".example"):
                continue  # el .env real lo trata ENV_SIN_IGNORAR
            for ln, linea in self.lineas(rel):
                if not es_comentario(linea) and self.RX_XFF_COMODIN.search(linea):
                    self.add("XFF_COMODIN", "BLOQUEA", rel, ln,
                             "forwarded-allow-ips con comodin (*): uvicorn/gunicorn creeran X-Forwarded-For de cualquiera y la IP se falsifica; "
                             "poner la IP del proxy (127.0.0.1, 172.18.0.2, 10.0.0.0/8)")

    # ---- semgrep con reglas propias (solo con herramientas externas)
    SEMGREP_YML = AQUI / "semgrep" / "endurecimiento.yml"
    SEMGREP_NUEVAS = ("SEMGREP_SSRF", "SEMGREP_RUTA_ARCHIVO", "SEMGREP_JWT_SIN_FIRMA", "SEMGREP_PHP_DESERIALIZACION", "SEMGREP_PHP_SQL",
                      "SEMGREP_PHP_ASIGNACION_MASIVA")
    REGLAS_BLOQUEA = {"CORS_CREDENCIALES", "SECRETO_DEBIL", "DESERIALIZACION_INSEGURA", "SEMGREP_PHP_DESERIALIZACION", "SEMGREP_PHP_SQL"}

    def _semgrep_no_comprobado(self, motivo: str):
        hay_php = any(r.lower().endswith(".php") for r in self.archivos)
        for r in self.SEMGREP_NUEVAS:
            if r.startswith("SEMGREP_PHP") and not hay_php:
                continue  # proyecto sin PHP: sus reglas de PHP no aplican, no ensuciar la tabla de cobertura
            self.no_comprobado[r] = motivo

    def r_semgrep(self):
        nombre = "semgrep (reglas propias)"
        if not self.externas:
            self.herr(nombre, "NO corrio (--sin-externas)")
            self._semgrep_no_comprobado("semgrep no lanzado (--sin-externas)")
            return
        exe = shutil.which("semgrep")
        if not exe:
            for d in (Path.home() / ".local" / "bin", Path(sys.executable).resolve().parent, Path(sys.executable).resolve().parent / "Scripts"):
                for ext in (".exe", ".cmd", ""):
                    if (d / f"semgrep{ext}").exists():
                        exe = str(d / f"semgrep{ext}")
                        break
                if exe:
                    break
        if not exe:
            self.herr(nombre, "NO corrio (semgrep no instalado)")
            self._semgrep_no_comprobado("semgrep no instalado")
            return
        if not self.SEMGREP_YML.is_file():
            self.herr(nombre, "NO corrio (falta semgrep/endurecimiento.yml)")
            self._semgrep_no_comprobado("faltan las reglas de semgrep")
            return
        tmp = Path(os.environ.get("NOVA_SEMGREP_TMP") or tmp_semgrep_por_defecto())
        if " " in str(tmp):
            self.herr(nombre, "NO corrio (NOVA_SEMGREP_TMP tiene espacios; Semgrep falla en Windows)")
            self._semgrep_no_comprobado("temporal de semgrep con espacios")
            return
        tmp.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), PYTHONIOENCODING="utf-8", SEMGREP_ENABLE_VERSION_CHECK="0")
        rc, out, err = ejecutar([exe, "scan", "--config", str(self.SEMGREP_YML), "--json", "--quiet", "--metrics", "off",
                                 "--disable-version-check", "--exclude", INFORME_NOMBRE, "."], cwd=self.carpeta, timeout=300, env=env)
        try:
            datos = json.loads(out) if rc in (0, 1) else None
        except ValueError:
            datos = None
        if not isinstance(datos, dict):
            self.herr(nombre, f"fallo (codigo {rc}): {(err or 'sin detalle').strip()[-80:]}")
            self._semgrep_no_comprobado("semgrep fallo")
            return
        fatales = [e for e in datos.get("errors") or [] if str(e.get("level", "")).lower() == "error"
                   and not re.search(r"(?i)syntax|lexical|partial|timeout|parse", json.dumps(e.get("type", "")))]
        if fatales:
            self.herr(nombre, "fallo de configuracion de las reglas")
            self._semgrep_no_comprobado("semgrep fallo de configuracion")
            return
        self.herr(nombre, "corrio")
        ya = {(h.archivo, h.linea, h.regla) for h in self.hallazgos}
        for r in datos.get("results", []):
            ex = r.get("extra", {})
            meta = ex.get("metadata", {}) or {}
            regla = meta.get("regla") or "SEMGREP_" + str(r.get("check_id", "")).rsplit(".", 1)[-1].upper()
            rel = str(r.get("path", "")).replace("\\", "/")
            if rel.startswith("./"):
                rel = rel[2:]
            ln = int(r.get("start", {}).get("line", 0))
            if es_test(rel) or self.ign.ignorado(rel) or (rel, ln, regla) in ya:
                continue
            ya.add((rel, ln, regla))
            grado = "BLOQUEA" if ex.get("severity") == "ERROR" and regla in self.REGLAS_BLOQUEA else "AVISA"
            self.add(regla, grado, rel, ln, "[semgrep] " + str(ex.get("message", ""))[:200])

    # ---- excepciones ---------------------------------------------------------------------------
    def aplicar_excepciones(self):
        f = self.carpeta / ".revisor_excepciones"
        if not f.is_file():
            return
        reglas: list[tuple[str, str, str]] = []
        for n, linea in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            s = linea.strip()
            if not s or s.startswith("#"):
                continue
            cuerpo, sep, motivo = s.partition("#")
            partes = cuerpo.split()
            if len(partes) < 2:
                self.add("EXCEPCION_SIN_MOTIVO", "AVISA", ".revisor_excepciones", n, f"excepcion mal formada en linea {n} (se espera: id ruta # motivo)")
                continue
            if not sep or len(motivo.strip()) < 5:
                self.add("EXCEPCION_SIN_MOTIVO", "AVISA", ".revisor_excepciones", n, f"excepcion sin motivo en linea {n}: se ignora")
                continue
            reglas.append((partes[0], partes[1], motivo.strip()))
        resto = []
        for h in self.hallazgos:
            motivo = None
            if h.regla != "EXCEPCION_SIN_MOTIVO":
                for rid, glob, mot in reglas:
                    if rid in (h.regla, "*") and (fnmatch.fnmatch(h.archivo, glob) or fnmatch.fnmatch(self.nombre(h.archivo), glob)):
                        motivo = mot
                        break
            if motivo is None:
                resto.append(h)
            else:
                h.excepcion = motivo
                self.excepciones_aplicadas.append(h)
        self.hallazgos = resto

    # ---- ejecucion ----------------------------------------------------------------------------
    def ejecutar_todo(self) -> "Revision":
        self.sc = None
        self.web: list[str] = []
        for fn in (self.r_secretos, self.r_prefijo, self.r_env, self.r_firebase, self.r_service_role, self.r_rls, self.r_capas,
                   self.r_dependencias, self.r_logs, self.r_arquitectura, self.r_debug, self.r_sri, self.r_sql, self.r_web,
                   self.r_permisos, self.r_backup, self.r_actions, self.r_docker, self.r_hash, self.r_traza, self.r_cors,
                   self.r_escucha, self.r_login, self.r_deserializacion, self.r_xff, self.r_ruta_sensible, self.r_cache_privada,
                   self.r_cors_credenciales, self.r_idor, self.r_listado, self.r_http_timeout, self.r_subida, self.r_cookies,
                   self.r_secreto_debil, self.r_regex, self.r_cuerpo, self.r_docs, self.r_xff_comodin, self.r_php, self.r_semgrep):
            fn()
        self.aplicar_excepciones()
        orden = {g: i for i, g in enumerate(GRADOS)}
        self.hallazgos.sort(key=lambda h: (orden[h.grado], h.regla, h.archivo, h.linea))
        return self

    def n_bloquea(self) -> int:
        return sum(1 for h in self.hallazgos if h.grado == "BLOQUEA")

    # ---- cobertura ----------------------------------------------------------------------------
    def cobertura(self) -> list[dict]:
        cuenta: dict[str, int] = {}
        for h in self.hallazgos:
            if (h.grado in ("BLOQUEA", "AVISA") or h.regla in REGLAS_NOTA_CUENTA) \
                    and not (h.regla in self.no_comprobado and h.archivo == "." and h.linea == 0):
                cuenta[h.regla] = cuenta.get(h.regla, 0) + 1
        filas = []
        for n in range(0, 11):
            c = MN.contar(n)
            hall, sin, cub = 0, 0, 0
            detalle = []
            vistas: set[str] = set()
            for punto, est, reglas, _ in MN.MATRIZ[n]:
                if est != MN.CUBIERTO:
                    continue
                cub += 1
                nc = [r for r in reglas if r in self.no_comprobado]
                h = sum(cuenta.get(r, 0) for r in reglas)
                for r in reglas:
                    if r not in vistas:
                        vistas.add(r)
                        hall += cuenta.get(r, 0)
                if nc:
                    sin += 1
                    res = "no se pudo comprobar (" + "; ".join(f"{r}: {self.no_comprobado[r]}" for r in nc) + ")" + (f"; {h} hallazgos" if h else "")
                else:
                    res = f"{h} hallazgos" if h else "OK"
                detalle.append((punto, reglas, res))
            if cub == 0:
                res = "-"
            else:
                partes = []
                if hall:
                    partes.append(f"{hall} hallazgos")
                if sin:
                    partes.append(f"{sin} sin comprobar")
                res = ", ".join(partes) or "OK"
            filas.append({"nivel": n, "titulo": MN.TITULOS[n], "cubierto": c[MN.CUBIERTO], "revision": c[MN.REVISION],
                          "solo": c[MN.SOLO], "resultado": res, "detalle": detalle})
        return filas


def tabla_cobertura_md(rev: Revision, detalle: bool = True) -> str:
    filas = rev.cobertura()
    out = ["| Nivel | Titulo | CUBIERTO | REVISION | SOLO_ATACANDO | Resultado de lo CUBIERTO |", "|---|---|---|---|---|---|"]
    for f in filas:
        out.append(f"| {f['nivel']} | {f['titulo']} | {f['cubierto']} | {f['revision']} | {f['solo']} | {f['resultado']} |")
    if detalle:
        out += ["", "Detalle de lo CUBIERTO (punto -> reglas -> resultado en este proyecto):", ""]
        for f in filas:
            for punto, reglas, res in f["detalle"]:
                out.append(f"- Nivel {f['nivel']}: {punto} -> {', '.join(reglas)} -> {res}")
    return "\n".join(out)


def informe_md(rev: Revision, quien: str | None) -> str:
    por = {g: [h for h in rev.hallazgos if h.grado == g] for g in GRADOS}
    L = [f"# Revision de construccion: {rev.carpeta.name}", "",
         "Revisor automatico (0 tokens). Parte [A] de la checklist. Valores de secretos siempre ocultos.", "",
         "## Resumen", "",
         f"- BLOQUEA: {len(por['BLOQUEA'])}", f"- AVISA: {len(por['AVISA'])}", f"- NOTA: {len(por['NOTA'])}",
         f"- Excepciones aplicadas: {len(rev.excepciones_aplicadas)}",
         f"- Resultado: {'NO SE PUEDE ENTREGAR (hay BLOQUEA)' if por['BLOQUEA'] else 'sin bloqueos (revisar los AVISA y la parte [M])'}", "",
         "## Hallazgos que BLOQUEAN", ""]
    L += [f"- `{h.regla}` {h.archivo}:{h.linea} - {h.mensaje}" for h in por["BLOQUEA"]] or ["- Ninguno."]
    L += ["", "## Excepciones aplicadas", ""]
    L += [f"- `{h.regla}` {h.archivo}:{h.linea} - motivo: {h.excepcion}" for h in rev.excepciones_aplicadas] or ["- Ninguna."]
    L += ["", "## Herramientas", ""]
    L += [f"- {n}: {e}" for n, e in rev.herramientas]
    L += ["", "## Tabla de cobertura por nivel de pentest", "",
          "Lo CUBIERTO lo comprueba esta cadena; REVISION va en la parte [M]; SOLO_ATACANDO solo lo encuentra un ataque real. "
          "\"Sin comprobar\" significa que la herramienta no pudo correr: no es un OK.", "", tabla_cobertura_md(rev), "",
          "## Parte [M]: revision cruzada", "",
          "Si programo Nova, revisa Claude; si programo Claude, revisa Nova; el usuario da el OK."
          + (f" (En esta entrega programo: {quien}; revisa: {'Claude' if quien == 'nova' else 'Nova'}.)" if quien in ("nova", "claude") else ""), ""]
    L += [f"- [ ] ({n}) {t}" for n, t in CHECKLIST_M]
    L += ["", "## Avisos (AVISA)", ""]
    L += [f"- `{h.regla}` {h.archivo}:{h.linea} - {h.mensaje}" for h in por["AVISA"]] or ["- Ninguno."]
    L += ["", "## Notas", ""]
    L += [f"- `{h.regla}` {h.archivo}:{h.linea} - {h.mensaje}" for h in por["NOTA"]] or ["- Ninguna."]
    return "\n".join(L) + "\n"


def revisar(carpeta, informe: str | None = None, quien: str | None = None, externas: bool = True, escribir: bool = True) -> Revision:
    rev = Revision(Path(carpeta), externas=externas).ejecutar_todo()
    if escribir:
        if informe:
            ruta = Path(informe)
        else:
            pruebas = rev.carpeta / "2_versiones" / "pruebas"
            ruta = (pruebas if pruebas.is_dir() else rev.carpeta) / INFORME_NOMBRE
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(informe_md(rev, quien), encoding="utf-8")
        rev.informe = ruta
    return rev


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Revisor de construccion segura (parte [A] de la checklist).")
    ap.add_argument("carpeta", nargs="?")
    ap.add_argument("--informe")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quien", choices=["nova", "claude"])
    ap.add_argument("--sin-externas", action="store_true")
    ap.add_argument("--matriz", action="store_true", help="imprime la matriz de cobertura de los niveles 0-10 en Markdown")
    a = ap.parse_args(argv)
    if a.matriz:
        print(MN.markdown())
        return 0
    if not a.carpeta or not Path(a.carpeta).is_dir():
        print("Indica una carpeta de proyecto existente.")
        return 2
    rev = revisar(a.carpeta, a.informe, a.quien, externas=not a.sin_externas)
    if a.json:
        print(json.dumps({"bloquea": rev.n_bloquea(), "hallazgos": [asdict(h) for h in rev.hallazgos],
                          "excepciones": [asdict(h) for h in rev.excepciones_aplicadas],
                          "herramientas": rev.herramientas, "cobertura": [{k: v for k, v in f.items() if k != "detalle"} for f in rev.cobertura()],
                          "informe": str(rev.informe)}, ensure_ascii=False, indent=1))
        return 1 if rev.n_bloquea() else 0
    cuentas = {g: sum(1 for h in rev.hallazgos if h.grado == g) for g in GRADOS}
    print(f"Revision de {rev.carpeta.name}: BLOQUEA {cuentas['BLOQUEA']} | AVISA {cuentas['AVISA']} | NOTA {cuentas['NOTA']} "
          f"| excepciones {len(rev.excepciones_aplicadas)}")
    for g in ("BLOQUEA", "AVISA"):
        for h in [x for x in rev.hallazgos if x.grado == g]:
            print(f"  [{g}] {h.regla} {h.archivo}:{h.linea} {h.mensaje[:150]}")
    print("Herramientas: " + "; ".join(f"{n} = {e.split(':')[0]}" for n, e in rev.herramientas))
    print("\nCobertura por nivel de pentest:")
    print(tabla_cobertura_md(rev, detalle=False))
    print(f"\nInforme: {rev.informe}")
    print("Resultado: " + ("NO ENTREGAR (hay BLOQUEA)" if rev.n_bloquea() else "sin bloqueos"))
    return 1 if rev.n_bloquea() else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    sys.exit(main())
