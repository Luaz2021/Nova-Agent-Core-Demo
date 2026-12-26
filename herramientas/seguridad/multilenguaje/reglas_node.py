"""reglas_node.py - reglas propias para Node, TypeScript, Electron, Tauri y Expo (solo libreria estandar).

Cada regla lleva ID, grado (BLOQUEA/AVISA/NOTA), archivo y linea. Los comentarios se blanquean antes de buscar.
Excluye carpetas de dependencias (comun.IGNORAR_DIRS) y tests. Nunca se imprime el valor de un secreto.
Uso desde el orquestador: revisar(p, stacks).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import Proyecto, args_nivel0, es_literal, hits, linea_de, llamada, parece_secreto  # noqa: E402

REGLAS_NODE = {
    "NODE_EVAL_DINAMICO": ("BLOQUEA", "eval / new Function / setTimeout con texto que no es literal fijo"),
    "NODE_EXEC_SHELL": ("BLOQUEA", "child_process exec/execSync con plantilla o concatenacion (spawn con shell:true: AVISA)"),
    "NODE_SQL_CONCATENADO": ("BLOQUEA", "consulta SQL armada con plantilla ${} o + en vez de parametros"),
    "NODE_TLS_DESACTIVADO": ("BLOQUEA", "rejectUnauthorized:false o NODE_TLS_REJECT_UNAUTHORIZED=0"),
    "NODE_RUTA_ARCHIVO": ("BLOQUEA", "readFile/sendFile/createReadStream con req.params/query/body sin basename (path traversal)"),
    "NODE_REDIRECCION_ABIERTA": ("AVISA", "res.redirect con valor de req.query/body/params"),
    "NODE_CORS_ABIERTO": ("BLOQUEA", "cors con origin true/'*' y credentials:true (solo origin abierto: AVISA)"),
    "NODE_JWT_INSEGURO": ("AVISA", "jwt.verify sin algorithms, algorithms con none, o jwt.decode como unica comprobacion"),
    "NODE_XSS": ("AVISA", "innerHTML / dangerouslySetInnerHTML / document.write con datos variables"),
    "NODE_PROTOTIPO": ("AVISA", "merge/assign de req.body sobre un objeto de configuracion (contaminacion de prototipo)"),
    "NODE_SECRETO_HARDCODEADO": ("BLOQUEA", "secreto/clave/token/password literal en el codigo (el valor no se muestra)"),
    "NODE_HELMET_FALTA": ("AVISA", "app express sin helmet (cabeceras de seguridad)"),
    "NODE_RATE_LIMIT_FALTA": ("AVISA", "ruta de login sin limite de intentos"),
    "NODE_LOCKFILE_FALTA": ("AVISA", "package.json con dependencias sin lockfile"),
    "ELECTRON_NODE_INTEGRATION": ("BLOQUEA", "nodeIntegration:true"),
    "ELECTRON_CONTEXT_ISOLATION": ("BLOQUEA", "contextIsolation:false"),
    "ELECTRON_SANDBOX_OFF": ("AVISA", "sandbox:false"),
    "ELECTRON_WEBSECURITY_OFF": ("BLOQUEA", "webSecurity:false"),
    "ELECTRON_OPEN_EXTERNAL": ("AVISA", "shell.openExternal con variable sin validar el protocolo"),
    "TAURI_CSP_NULA": ("AVISA", "tauri.conf.json sin CSP (csp null o ausente)"),
    "EXPO_SECRETO_PUBLICO": ("BLOQUEA", "EXPO_PUBLIC_* con nombre de secreto, o clave secreta en app.json extra"),
    "MOVIL_TOKEN_SIN_CIFRAR": ("BLOQUEA", "token o contrasena en AsyncStorage/MMKV (texto plano) en vez de SecureStore"),
    "MOVIL_TOKEN_EN_LOG": ("AVISA", "console.log con un token, contrasena o cabecera Authorization"),
    "MOVIL_HTTP_SIN_CIFRAR": ("AVISA", "direccion http:// que no es local, o trafico sin cifrar permitido en app.json"),
    "MOVIL_WEBVIEW_ABIERTA": ("AVISA", "WebView que admite cualquier origen o acceso a archivos"),
}

EXT_JS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}
FAMILIA_NODE = {"node", "typescript", "electron", "tauri", "expo", "react-native"}
LOCKS_NODE = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json", "bun.lockb", "bun.lock")

RX_EVAL = re.compile(r"(?<![\w$.])eval\s*\(")
RX_NEWFUNC = re.compile(r"\bnew\s+Function\s*\(")
RX_TIMER = re.compile(r"(?<![\w$.])set(?:Timeout|Interval)\s*\(")
RX_EXEC = re.compile(r"(?:\b(?:child_process|cp|childProcess)\s*\.\s*|(?<![\w$.]))(?:exec|execSync)\s*\(")
RX_SPAWN = re.compile(r"(?<![\w$])(?:spawn|spawnSync|execFile|execFileSync)\s*\(")
RX_SQL_LLAMADA = re.compile(r"\.\s*(?:query|execute|raw|queryRawUnsafe|executeRawUnsafe|\$queryRawUnsafe|\$executeRawUnsafe|all|get|run)\s*\(")
RX_SQL_PALABRA = re.compile(r"(?i)\b(?:SELECT\s.+?\sFROM|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM)\b", re.S)
RX_SQL_ASIGN = re.compile(r"""(?i)=\s*(?:`[^`]*\b(?:SELECT\s[^`]*?\sFROM|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM)\b[^`]*\$\{|"""
                          r"""(["'])[^"'\n]*\b(?:SELECT\s[^"'\n]*?\sFROM|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM)\b[^"'\n]*\1\s*\+)""")
RX_TLS = re.compile(r"""rejectUnauthorized\s*:\s*(?:false|0)\b|NODE_TLS_REJECT_UNAUTHORIZED["'\]\s]*(?:=|:|,)\s*["']?0\b""")
RX_RUTA = re.compile(r"\b(?:readFile|readFileSync|sendFile|createReadStream|download|readdir|readdirSync|unlink|unlinkSync)\s*\(")
RX_REDIR = re.compile(r"\.\s*redirect\s*\(")
RX_CORS = re.compile(r"(?<![\w$.])cors\s*\(")
RX_JWT_VERIFY = re.compile(r"\b(?:jwt|jsonwebtoken|jose)\s*\.\s*verify\s*\(")
RX_JWT_DECODE = re.compile(r"\b(?:jwt|jsonwebtoken)\s*\.\s*decode\s*\(")
RX_JWT_FIRMA = re.compile(r"\b(?:jwt|jsonwebtoken)\s*\.\s*(?:sign|verify)\s*\(")
RX_INNERHTML = re.compile(r"""\.(?:innerHTML|outerHTML)\s*(\+?=)\s*([^;\n]*)""")
RX_DANGEROUS = re.compile(r"dangerouslySetInnerHTML\s*=\s*\{\{\s*__html\s*:\s*([^}\n]*)\}\}")
RX_DOCWRITE = re.compile(r"document\.write(?:ln)?\s*\(")
RX_MERGE = re.compile(r"(?<![\w$])(?:_\.|lodash\.)?(?:merge|mergeWith|defaultsDeep|deepmerge|extend|assign)\s*\(|\bObject\.assign\s*\(")
RX_SECRETO = re.compile(r"""(?i)\b(\w*(?:secret|passw(?:or)?d|apikey|api[_-]?key|token|private[_-]?key|credential)\w*)["']?\s*[:=]\s*(["'`])([^"'`\s${}]{8,})\2""")
RX_EXPRESS = re.compile(r"\bexpress\s*\(\s*\)")
RX_LOGIN = re.compile(r"""\.\s*(?:post|put|all|use)\s*\(\s*["'`][^"'`]*login""", re.I)
RX_LIMITE = re.compile(r"(?i)rate-?limit|express-brute|slow-?down|limiter|throttl|bottleneck|brute")
RX_NODEINT = re.compile(r"nodeIntegration(?:InWorker|InSubFrames)?\s*:\s*true")
RX_CTXISO = re.compile(r"contextIsolation\s*:\s*false")
RX_SANDBOX = re.compile(r"\bsandbox\s*:\s*false")
RX_WEBSEC = re.compile(r"webSecurity\s*:\s*false")
RX_OPENEXT = re.compile(r"shell\s*\.\s*openExternal\s*\(")
RX_EXPO_NOMBRE = re.compile(r"EXPO_PUBLIC_\w*(?:SECRET|KEY|TOKEN|PASSWORD|PASSWD|PRIVATE)\w*")
# 24/12: React Native / Expo
_SENSIBLE = r"(?:token|jwt|passw(?:or)?d|contrase(?:n|\u00f1)a|secret|credential|refresh)"
RX_ALMACEN = re.compile(r"\b(?:AsyncStorage|\w*(?:mmkv|MMKV)\w*|localStorage)\s*\.\s*(?:setItem|mergeItem|multiSet|set)\s*\(")
RX_PERSISTE = re.compile(r"createJSONStorage\s*\(\s*\(\s*\)\s*=>\s*(?:AsyncStorage|localStorage)\b")
RX_LOG = re.compile(r"\bconsole\.(?:log|info|debug|warn|error)\s*\(")
RX_HTTP = re.compile(r"""["'`]http://(?!localhost|127\.|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|0\.0\.0\.0|\[::1\]|\$\{|(?:www\.)?w3\.org|[\w.-]*\.(?:local|test|localhost|example|invalid)\b)[\w.-]+""")
RX_CLAVE_SECRETA = re.compile(r"(?i)secret|private|token|passw|api[_-]?key|(?:^|_)key$|credential")


def revisar(p: Proyecto, stacks: set[str]) -> None:
    if not (stacks & FAMILIA_NODE):
        return
    js = p.con_ext(EXT_JS)
    todo = "\n".join(p.limpio(r) for r in js)
    pkgs = p.con_nombre("package.json")
    todo_pkg = todo + "\n" + "\n".join(p.leer(r) for r in pkgs)

    for rel in js:
        t = p.limpio(rel)
        _eval(p, rel, t)
        _exec(p, rel, t)
        _sql(p, rel, t)
        for ln, _ in hits(t, RX_TLS):
            p.add("NODE_TLS_DESACTIVADO", "BLOQUEA", rel, ln, "verificacion TLS desactivada")
        _ruta(p, rel, t)
        _redir(p, rel, t)
        _cors(p, rel, t)
        _jwt(p, rel, t)
        _xss(p, rel, t)
        _prototipo(p, rel, t)
        _secreto(p, rel, t)
        if "electron" in stacks:
            _electron(p, rel, t)
        for m in (RX_EXPO_NOMBRE.finditer(t) if stacks & {"expo", "react-native"} else ()):
            p.add("EXPO_SECRETO_PUBLICO", "BLOQUEA", rel, linea_de(t, m.start()),
                  f"{m.group()}: todo EXPO_PUBLIC_* viaja dentro de la app; un secreto no puede ir ahi")

        if stacks & {"expo", "react-native"}:
            _movil(p, rel, t)

    # helmet y rate limit se miran en conjunto (el middleware puede estar en otro archivo)
    if not re.search(r"(?i)helmet", todo_pkg):
        for rel in js:
            t = p.limpio(rel)
            m = RX_EXPRESS.search(t)
            if m and re.search(r"""(?:require\(\s*['"]express['"]\s*\)|from\s+['"]express['"])""", t):
                p.add("NODE_HELMET_FALTA", "AVISA", rel, linea_de(t, m.start()),
                      "app express sin helmet: anade helmet() para las cabeceras de seguridad")
                break
    if not RX_LIMITE.search(todo_pkg):
        for rel in js:
            t = p.limpio(rel)
            m = RX_LOGIN.search(t)
            if m:
                p.add("NODE_RATE_LIMIT_FALTA", "AVISA", rel, linea_de(t, m.start()),
                      "ruta de login sin limite de intentos (express-rate-limit o similar)")
                break

    _lockfile(p, pkgs)
    for rel in p.archivos:
        n = p.nombre(rel).lower()
        if n in ("tauri.conf.json", "tauri.conf.json5"):
            if "tauri" in stacks:
                _tauri(p, rel)
        elif n in ("app.json", "app.config.json"):
            if stacks & {"expo", "react-native"}:
                _expo_appjson(p, rel)
        elif stacks & {"expo", "react-native"} and n.startswith(".env") and not re.search(r"example|sample|template|dist$", n):
            _expo_env(p, rel)


# ----------------------------------------------------------------------------------- reglas sueltas
def _eval(p, rel, t):
    for m in RX_EVAL.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if a and not es_literal(a[0]):
            p.add("NODE_EVAL_DINAMICO", "BLOQUEA", rel, linea_de(t, m.start()), "eval() con un valor que no es un literal fijo")
    for m in RX_NEWFUNC.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if a and not all(es_literal(x) for x in a):
            p.add("NODE_EVAL_DINAMICO", "BLOQUEA", rel, linea_de(t, m.start()), "new Function() con argumentos que no son literales fijos")
    for m in RX_TIMER.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if a and re.match(r"""["'`]""", a[0]) and not es_literal(a[0]):
            p.add("NODE_EVAL_DINAMICO", "BLOQUEA", rel, linea_de(t, m.start()), "setTimeout/setInterval con un texto armado (se evalua como codigo)")


def _exec(p, rel, t):
    if "child_process" not in t:
        return
    for m in RX_EXEC.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if a and not es_literal(a[0]):
            p.add("NODE_EXEC_SHELL", "BLOQUEA", rel, linea_de(t, m.start()),
                  "exec/execSync con comando armado (plantilla, concatenacion o variable): usa execFile/spawn con lista de argumentos")
    for m in RX_SPAWN.finditer(t):
        if re.search(r"shell\s*:\s*true", llamada(t, m.end() - 1)):
            p.add("NODE_EXEC_SHELL", "AVISA", rel, linea_de(t, m.start()), "spawn/execFile con shell:true")


def _sql(p, rel, t):
    for m in RX_SQL_LLAMADA.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if not a or not RX_SQL_PALABRA.search(a[0]):
            continue
        if ("${" in a[0] and a[0].lstrip().startswith("`")) or re.search(r"""["'`]\s*\+""", a[0]):
            p.add("NODE_SQL_CONCATENADO", "BLOQUEA", rel, linea_de(t, m.start()), "consulta SQL armada con texto: usa parametros ($1, ?)")
    for m in RX_SQL_ASIGN.finditer(t):
        p.add("NODE_SQL_CONCATENADO", "BLOQUEA", rel, linea_de(t, m.start()), "SQL armado con plantilla o concatenacion: usa parametros")


def _ruta(p, rel, t):
    for m in RX_RUTA.finditer(t):
        cuerpo = llamada(t, m.end() - 1)
        if re.search(r"(?:req|request)\.(?:params|query|body)", cuerpo) and "basename" not in cuerpo:
            p.add("NODE_RUTA_ARCHIVO", "BLOQUEA", rel, linea_de(t, m.start()),
                  "ruta de archivo construida con datos de la peticion (path traversal): path.basename + carpeta raiz")


def _redir(p, rel, t):
    for m in RX_REDIR.finditer(t):
        if re.search(r"req\.(?:query|body|params)", llamada(t, m.end() - 1)):
            p.add("NODE_REDIRECCION_ABIERTA", "AVISA", rel, linea_de(t, m.start()), "redireccion a un destino de la peticion: valida contra una lista")


def _cors(p, rel, t):
    for m in RX_CORS.finditer(t):
        cuerpo = llamada(t, m.end() - 1)
        abierto = re.search(r"""origin\s*:\s*(?:true\b|["'`]\*["'`])""", cuerpo)
        cred = re.search(r"credentials\s*:\s*true", cuerpo)
        ln = linea_de(t, m.start())
        if abierto and cred:
            p.add("NODE_CORS_ABIERTO", "BLOQUEA", rel, ln, "CORS con origen abierto y credentials:true")
        elif abierto or not cuerpo.strip():
            p.add("NODE_CORS_ABIERTO", "AVISA", rel, ln, "CORS abierto a cualquier origen")


def _jwt(p, rel, t):
    for m in RX_JWT_VERIFY.finditer(t):
        cuerpo = llamada(t, m.end() - 1)
        ln = linea_de(t, m.start())
        if "algorithms" not in cuerpo:
            p.add("NODE_JWT_INSEGURO", "AVISA", rel, ln, "jwt.verify sin 'algorithms' fijados")
        elif re.search(r"algorithms\s*:\s*\[[^\]]*none", cuerpo, re.I):
            p.add("NODE_JWT_INSEGURO", "AVISA", rel, ln, "jwt.verify acepta el algoritmo none")
    if not RX_JWT_VERIFY.search(t):
        for m in RX_JWT_DECODE.finditer(t):
            p.add("NODE_JWT_INSEGURO", "AVISA", rel, linea_de(t, m.start()), "jwt.decode no verifica la firma: usa jwt.verify")
    for m in RX_JWT_FIRMA.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if len(a) >= 2 and es_literal(a[1]) and parece_secreto(a[1].strip()[1:-1]):
            p.add("NODE_SECRETO_HARDCODEADO", "BLOQUEA", rel, linea_de(t, m.start()), "secreto JWT escrito en el codigo (valor omitido)")


def _xss(p, rel, t):
    for m in RX_INNERHTML.finditer(t):
        rhs = m.group(2).strip().rstrip(";")
        if not rhs or es_literal(rhs) or re.search(r"sanitize|escape|DOMPurify|purify", rhs, re.I):
            continue
        p.add("NODE_XSS", "AVISA", rel, linea_de(t, m.start()), "innerHTML/outerHTML con datos variables: usa textContent o sanea")
    for m in RX_DANGEROUS.finditer(t):
        v = m.group(1).strip()
        if not es_literal(v) and not re.search(r"sanitize|DOMPurify|purify", v, re.I):
            p.add("NODE_XSS", "AVISA", rel, linea_de(t, m.start()), "dangerouslySetInnerHTML con datos variables")
    for m in RX_DOCWRITE.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if a and not es_literal(a[0]):
            p.add("NODE_XSS", "AVISA", rel, linea_de(t, m.start()), "document.write con datos variables")


def _prototipo(p, rel, t):
    for m in RX_MERGE.finditer(t):
        if re.search(r"req\.(?:body|query)|request\.body", llamada(t, m.end() - 1)):
            p.add("NODE_PROTOTIPO", "AVISA", rel, linea_de(t, m.start()), "se mezcla req.body con un objeto propio: lista blanca de campos / bloquea __proto__")


def _secreto(p, rel, t):
    for m in RX_SECRETO.finditer(t):
        if parece_secreto(m.group(3)):
            p.add("NODE_SECRETO_HARDCODEADO", "BLOQUEA", rel, linea_de(t, m.start()),
                  f"'{m.group(1)}' tiene un valor literal en el codigo (valor omitido): usa variables de entorno")


def _electron(p, rel, t):
    for rx, regla, grado, msg in ((RX_NODEINT, "ELECTRON_NODE_INTEGRATION", "BLOQUEA", "nodeIntegration activado en la ventana"),
                                  (RX_CTXISO, "ELECTRON_CONTEXT_ISOLATION", "BLOQUEA", "contextIsolation desactivado"),
                                  (RX_SANDBOX, "ELECTRON_SANDBOX_OFF", "AVISA", "sandbox desactivado"),
                                  (RX_WEBSEC, "ELECTRON_WEBSECURITY_OFF", "BLOQUEA", "webSecurity desactivado")):
        for ln, _ in hits(t, rx):
            p.add(regla, grado, rel, ln, msg)
    for m in RX_OPENEXT.finditer(t):
        a = args_nivel0(llamada(t, m.end() - 1))
        if not a or es_literal(a[0]):
            continue
        ln = linea_de(t, m.start())
        previo = "\n".join(t.splitlines()[max(0, ln - 9):ln])
        if re.search(r"""startsWith\(\s*["'`]https?:|new\s+URL\(|\.protocol\b|allowlist|permitid|whitelist""", previo, re.I):
            continue
        p.add("ELECTRON_OPEN_EXTERNAL", "AVISA", rel, ln, "shell.openExternal con una variable sin validar el protocolo (solo https)")


def _expo_env(p, rel):
    for n, linea in enumerate(p.leer(rel).splitlines(), 1):
        m = re.match(r"\s*(?:export\s+)?(EXPO_PUBLIC_\w*(?:SECRET|KEY|TOKEN|PASSWORD|PASSWD|PRIVATE)\w*)\s*=\s*(\S+)", linea, re.I)
        if m and m.group(2).strip("\"'"):
            p.add("EXPO_SECRETO_PUBLICO", "BLOQUEA", rel, n, f"{m.group(1)} (valor omitido): todo EXPO_PUBLIC_* queda dentro de la app")


def _sin_textos(t):
    """Quita el contenido de los textos fijos: "Token caducado" en un log es un mensaje, no un token."""
    return re.sub(r"""(["'])(?:\\.|(?!\1)[^\\\n])*\1""", '""', t)


def _movil(p, rel, t):
    for m in RX_ALMACEN.finditer(t):
        if re.search(_SENSIBLE, llamada(t, m.end() - 1), re.I):
            p.add("MOVIL_TOKEN_SIN_CIFRAR", "BLOQUEA", rel, linea_de(t, m.start()), "guarda un token o una contrasena en texto plano: usar expo-secure-store")
    m = RX_PERSISTE.search(t)
    if m and re.search(rf"\b\w*{_SENSIBLE}\w*\s*[:,]", _sin_textos(t), re.I) and "partialize" not in t:
        p.add("MOVIL_TOKEN_SIN_CIFRAR", "BLOQUEA", rel, linea_de(t, m.start()), "el estado guardado en AsyncStorage incluye un token: usar expo-secure-store o sacarlo con partialize")
    for m in RX_LOG.finditer(t):
        a = _sin_textos(llamada(t, m.end() - 1))
        if re.search(rf"\b\w*{_SENSIBLE}\w*\b|\bauthorization\b", a, re.I):
            p.add("MOVIL_TOKEN_EN_LOG", "AVISA", rel, linea_de(t, m.start()), "escribe un token o una contrasena en el registro del movil")
    for m in RX_HTTP.finditer(t):
        p.add("MOVIL_HTTP_SIN_CIFRAR", "AVISA", rel, linea_de(t, m.start()), "direccion http:// fuera de la red local: usar https")
    for m in re.finditer(r"""originWhitelist\s*=\s*\{\s*\[\s*["']\*["']|\ballow(?:UniversalAccessFromFileURLs|FileAccess)\b(?!\s*=\s*\{\s*false)""", t):
        p.add("MOVIL_WEBVIEW_ABIERTA", "AVISA", rel, linea_de(t, m.start()), "WebView abierta a cualquier origen o a los archivos del movil")


def _expo_appjson(p, rel):
    texto = p.leer(rel)
    for m in re.finditer(r'"(?:usesCleartextTraffic|NSAllowsArbitraryLoads)"\s*:\s*true', texto):
        p.add("MOVIL_HTTP_SIN_CIFRAR", "AVISA", rel, linea_de(texto, m.start()), "la app admite trafico sin cifrar: no publicarla asi")
    try:
        d = json.loads(texto)
    except ValueError:
        return
    expo = d.get("expo") if isinstance(d, dict) else None
    extra = expo.get("extra") if isinstance(expo, dict) else None
    if not isinstance(extra, dict):
        return

    def recorre(o, ruta):
        for k, v in o.items():
            if k == "eas":
                continue
            if isinstance(v, dict):
                recorre(v, ruta + [k])
            elif isinstance(v, str) and v.strip() and RX_CLAVE_SECRETA.search(k):
                m = re.search(r'"' + re.escape(k) + r'"', texto)
                p.add("EXPO_SECRETO_PUBLICO", "BLOQUEA", rel, linea_de(texto, m.start()) if m else 1,
                      f"expo.extra.{'.'.join(ruta + [k])} parece un secreto (valor omitido): app.json viaja dentro de la app")
    recorre(extra, [])


def _tauri(p, rel):
    texto = p.leer(rel)
    try:
        d = json.loads(texto)
    except ValueError:
        if re.search(r'"?csp"?\s*:\s*null', texto):
            p.add("TAURI_CSP_NULA", "AVISA", rel, 1, "csp null: sin politica de contenido")
        return
    hallada = []

    def busca(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "csp":
                    hallada.append(v)
                busca(v)
        elif isinstance(o, list):
            for v in o:
                busca(v)
    busca(d)
    m = re.search(r'"csp"', texto)
    ln = linea_de(texto, m.start()) if m else 1
    if not hallada:
        p.add("TAURI_CSP_NULA", "AVISA", rel, 1, "sin 'csp' en la seguridad de Tauri: define una politica de contenido")
    elif any(v is None or v == "" for v in hallada):
        p.add("TAURI_CSP_NULA", "AVISA", rel, ln, "csp null o vacio: sin politica de contenido")


def _lockfile(p, pkgs):
    for rel in pkgs:
        try:
            d = json.loads(p.leer(rel))
        except ValueError:
            continue
        deps = {}
        for k in ("dependencies", "devDependencies"):
            if isinstance(d.get(k), dict):
                deps.update(d[k])
        if not deps:
            continue
        partes = rel.split("/")[:-1]
        ok = False
        for i in range(len(partes), -1, -1):  # el lockfile puede estar en una carpeta superior (monorepo)
            pref = "/".join(partes[:i])
            if any(((pref + "/") if pref else "") + n in p.archivos for n in LOCKS_NODE):
                ok = True
                break
        if not ok:
            p.add("NODE_LOCKFILE_FALTA", "AVISA", rel, 1,
                  "package.json con dependencias y sin lockfile (package-lock.json/yarn.lock/pnpm-lock.yaml): versiones sin fijar")
