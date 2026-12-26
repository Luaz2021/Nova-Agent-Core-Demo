"""reglas_python_escritorio.py - reglas propias para Python de escritorio, Flet y PyInstaller (solo libreria estandar).

Comentarios y docstrings se blanquean. Excluye dependencias y tests. Nunca se imprime el valor de un secreto.
Uso desde el orquestador: revisar(p, stacks).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Proyecto, args_nivel0, es_literal, linea_de, llamada, parece_secreto  # noqa: E402

REGLAS_PY = {
    "PY_SUBPROCESS_SHELL": ("BLOQUEA", "subprocess con shell=True y comando no literal, os.system/os.popen con variable"),
    "PY_EVAL_EXEC": ("BLOQUEA", "eval/exec con un valor que no es literal"),
    "PY_PICKLE_INSEGURO": ("BLOQUEA", "pickle.load(s) / marshal / yaml.load sin SafeLoader"),
    "PY_SQL_CONCATENADO": ("BLOQUEA", "execute con f-string, %, + o .format"),
    "PY_TLS_DESACTIVADO": ("BLOQUEA", "verify=False, _create_unverified_context, CERT_NONE"),
    "PY_SECRETO_HARDCODEADO": ("BLOQUEA", "API_KEY/TOKEN/PASSWORD literal (valor omitido)"),
    "PY_RUTA_RELATIVA_CWD": ("NOTA", "open()/sqlite3.connect() de ruta relativa a datos del usuario en una app de escritorio"),
    "PY_TEMP_INSEGURO": ("AVISA", "tempfile.mktemp"),
    "PY_HASH_DEBIL": ("AVISA", "md5/sha1 usado con contrasenas"),
    "FLET_LAUNCH_URL_VARIABLE": ("AVISA", "page.launch_url con variable sin validar"),
    "FLET_WEB_SIN_AUTH": ("AVISA", "Flet publicado como web (WEB_BROWSER) sin autenticacion"),
    "PYINSTALLER_DATOS_SENSIBLES": ("BLOQUEA", ".spec / --add-data que empaqueta .env, claves o credenciales"),
    "PY_REQUESTS_SIN_TIMEOUT": ("AVISA", "requests sin timeout"),
}

FAMILIA_PY = {"python", "flet", "pyinstaller"}
RX_SUBPROC = re.compile(r"\bsubprocess\s*\.\s*(?:run|call|Popen|check_output|check_call|getoutput|getstatusoutput)\s*\(")
RX_OSSYS = re.compile(r"\bos\s*\.\s*(?:system|popen)\s*\(")
RX_EVAL = re.compile(r"(?<![\w.])(?:eval|exec)\s*\(")
RX_PICKLE = re.compile(r"\b(?:pickle|cPickle|dill|marshal|cloudpickle)\s*\.\s*(?:loads?|Unpickler)\s*\(")
RX_YAML = re.compile(r"\byaml\s*\.\s*(?:load|load_all|unsafe_load)\s*\(")
RX_EXECUTE = re.compile(r"\.\s*(?:execute|executemany|executescript)\s*\(")
RX_SQL_ASIGN = re.compile(r"""(?i)=\s*(?:f(["'])[^"'\n]*\b(?:SELECT\s[^"'\n]*?\sFROM|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM)\b[^"'\n]*\{"""
                          r"""|(["'])[^"'\n]*\b(?:SELECT\s[^"'\n]*?\sFROM|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM)\b[^"'\n]*\2\s*(?:%|\+|\.format\())""")
RX_TLS = re.compile(r"\bverify\s*=\s*False\b|_create_unverified_context|\bCERT_NONE\b|check_hostname\s*=\s*False")
RX_SECRETO = re.compile(r"""(?i)\b(\w*(?:secret|passw(?:or)?d|passwd|api[_-]?key|apikey|token|private[_-]?key)\w*)["']?\s*[:=]\s*(?:b)?(["'])([^"'\s]{8,})\2""")
RX_ABRE = re.compile(r"""(?<![\w.])open\s*\(\s*(["'])(?![/\\]|[A-Za-z]:|~)([^"'\n{}%]+\.(?:json|db|sqlite3?|txt|csv|log|ini|cfg|dat))\1|sqlite3\s*\.\s*connect\s*\(\s*(["'])(?![/\\]|[A-Za-z]:|:memory:)([^"'\n{}%]+)\3""")
RX_ESCRITORIO = re.compile(r"(?m)^\s*(?:import|from)\s+(?:flet|tkinter|PyQt\d|PySide\d|wx|kivy|customtkinter|pygame)\b")
RX_MKTEMP = re.compile(r"\btempfile\s*\.\s*mktemp\s*\(")
RX_HASH = re.compile(r"\bhashlib\s*\.\s*(?:md5|sha1)\s*\(|\bhashlib\s*\.\s*new\s*\(\s*['\"](?:md5|sha1)['\"]")
RX_LAUNCH = re.compile(r"\.\s*launch_url\s*\(")
RX_FLETAPP = re.compile(r"\b(?:ft|flet)\s*\.\s*(?:app|run)\s*\(")
RX_AUTH = re.compile(r"(?i)on_login|page\.login|OAuthProvider|AuthorizationService|authenticate|check_password|login_required|flet\.auth|ft\.auth|verify_password|bcrypt|argon2")
RX_REQUESTS = re.compile(r"\brequests\s*\.\s*(?:get|post|put|delete|patch|head|request)\s*\(")
RX_ARCHIVO_SENSIBLE = re.compile(r"""(?i)^(?:.*[\\/])?(?:\.env(?:\.[\w.-]*)?|[^\\/]*\.(?:pem|key|p12|pfx|jks|keystore)|[^\\/]*credentials[^\\/]*|id_rsa[^\\/]*|"""
                                 r"""[^\\/]*service[-_]?account[^\\/]*\.json|secrets?\.(?:json|ya?ml|toml)|[^\\/]*\.kdbx)$""")
RX_CADENA = re.compile(r"""(["'])([^"'\n]+)\1""")


def revisar(p: Proyecto, stacks: set[str]) -> None:
    if not (stacks & FAMILIA_PY):
        return
    py = p.con_ext({".py", ".pyw"})
    todo = "\n".join(p.limpio(r) for r in py)
    escritorio = bool(RX_ESCRITORIO.search(todo)) or bool(stacks & {"flet", "pyinstaller"})
    for rel in py:
        t = p.limpio(rel)
        _shell(p, rel, t)
        for m in RX_EVAL.finditer(t):
            a = args_nivel0(llamada(t, m.end() - 1))
            if a and not es_literal(a[0]):
                p.add("PY_EVAL_EXEC", "BLOQUEA", rel, linea_de(t, m.start()), "eval/exec con un valor que no es literal fijo")
        _pickle(p, rel, t)
        _sql(p, rel, t)
        for m in RX_TLS.finditer(t):
            p.add("PY_TLS_DESACTIVADO", "BLOQUEA", rel, linea_de(t, m.start()), "verificacion TLS desactivada")
        for m in RX_SECRETO.finditer(t):
            if parece_secreto(m.group(3)):
                p.add("PY_SECRETO_HARDCODEADO", "BLOQUEA", rel, linea_de(t, m.start()),
                      f"'{m.group(1)}' tiene un valor literal en el codigo (valor omitido): usa variables de entorno")
        if escritorio:
            for m in RX_ABRE.finditer(t):
                p.add("PY_RUTA_RELATIVA_CWD", "NOTA", rel, linea_de(t, m.start()),
                      "ruta relativa al directorio actual: en una app instalada guarda los datos en la carpeta de datos del usuario")
        for m in RX_MKTEMP.finditer(t):
            p.add("PY_TEMP_INSEGURO", "AVISA", rel, linea_de(t, m.start()), "tempfile.mktemp es vulnerable a carreras: usa mkstemp/NamedTemporaryFile")
        _hash(p, rel, t)
        for m in RX_LAUNCH.finditer(t):
            a = args_nivel0(llamada(t, m.end() - 1))
            if a and not es_literal(a[0]):
                ln = linea_de(t, m.start())
                previo = "\n".join(t.splitlines()[max(0, ln - 9):ln])
                if re.search(r"""startswith\(\s*["']https?:|urlparse|allowlist|permitid|whitelist""", previo, re.I):
                    continue
                p.add("FLET_LAUNCH_URL_VARIABLE", "AVISA", rel, ln, "launch_url con una URL variable: valida esquema https y dominio")
        for m in RX_REQUESTS.finditer(t):
            if "timeout" not in llamada(t, m.end() - 1):
                p.add("PY_REQUESTS_SIN_TIMEOUT", "AVISA", rel, linea_de(t, m.start()), "requests sin timeout: la app se puede quedar colgada")
        if not RX_AUTH.search(todo):
            for m in RX_FLETAPP.finditer(t):
                if "WEB_BROWSER" in llamada(t, m.end() - 1):
                    p.add("FLET_WEB_SIN_AUTH", "AVISA", rel, linea_de(t, m.start()), "Flet servido como web sin autenticacion visible")
    _empaquetado(p)


def _shell(p, rel, t):
    for m in RX_SUBPROC.finditer(t):
        cuerpo = llamada(t, m.end() - 1)
        if not re.search(r"shell\s*=\s*True", cuerpo):
            continue
        a = args_nivel0(cuerpo)
        if a and not es_literal(a[0]):
            p.add("PY_SUBPROCESS_SHELL", "BLOQUEA", rel, linea_de(t, m.start()), "subprocess con shell=True y comando armado: usa lista de argumentos sin shell")
    for m in RX_OSSYS.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if a and not es_literal(a[0]):
            p.add("PY_SUBPROCESS_SHELL", "BLOQUEA", rel, linea_de(t, m.start()), "os.system/os.popen con un valor variable")


def _pickle(p, rel, t):
    for m in RX_PICKLE.finditer(t):
        p.add("PY_PICKLE_INSEGURO", "BLOQUEA", rel, linea_de(t, m.start()), "deserializacion insegura (pickle/marshal): usa JSON")
    for m in RX_YAML.finditer(t):
        cuerpo = llamada(t, m.end() - 1)
        nombre = m.group()
        if "unsafe_load" in nombre or not re.search(r"SafeLoader|CSafeLoader|BaseLoader", cuerpo):
            p.add("PY_PICKLE_INSEGURO", "BLOQUEA", rel, linea_de(t, m.start()), "yaml.load sin SafeLoader: usa yaml.safe_load")


def _sql(p, rel, t):
    for m in RX_EXECUTE.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if not a:
            continue
        q = a[0]
        if re.match(r"""[rR]?f["']""", q) and "{" in q or re.search(r"""["']\s*(?:%|\+)""", q) or re.search(r"""["']\s*\.format\(""", q) \
                or re.match(r"""["'].*["']\s*%\s*""", q, re.S):
            p.add("PY_SQL_CONCATENADO", "BLOQUEA", rel, linea_de(t, m.start()), "SQL armado con texto (f-string, %, + o format): usa parametros ?")
    for m in RX_SQL_ASIGN.finditer(t):
        p.add("PY_SQL_CONCATENADO", "BLOQUEA", rel, linea_de(t, m.start()), "SQL armado con texto en una variable: usa parametros")


def _hash(p, rel, t):
    lineas = t.splitlines()
    for m in RX_HASH.finditer(t):
        ln = linea_de(t, m.start())
        ventana = "\n".join(lineas[max(0, ln - 3):ln + 2])
        if re.search(r"(?i)passw|pwd|contrase|clave", ventana):
            p.add("PY_HASH_DEBIL", "AVISA", rel, ln, "md5/sha1 para contrasenas: usa argon2, bcrypt o hashlib.scrypt/pbkdf2")


def _empaquetado(p: Proyecto):
    for rel in p.archivos:
        ext = Path(rel).suffix.lower()
        if ext == ".spec":
            t = p.limpio(rel)
            for n, linea in enumerate(t.splitlines(), 1):
                for m in RX_CADENA.finditer(linea):
                    if RX_ARCHIVO_SENSIBLE.match(m.group(2)):
                        p.add("PYINSTALLER_DATOS_SENSIBLES", "BLOQUEA", rel, n, "el .spec empaqueta un archivo sensible (.env, clave o credenciales) dentro del ejecutable")
        elif ext in (".bat", ".cmd", ".ps1", ".sh"):
            for n, linea in enumerate(p.leer(rel).splitlines(), 1):
                if "--add-data" in linea or "--add-binary" in linea:
                    if any(tok and RX_ARCHIVO_SENSIBLE.match(tok) for tok in re.split(r"[\s;\"'=]+", linea)):
                        p.add("PYINSTALLER_DATOS_SENSIBLES", "BLOQUEA", rel, n, "--add-data empaqueta un archivo sensible dentro del ejecutable")
