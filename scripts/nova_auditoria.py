"""
NOVA AUDITORIA - auditoria de seguridad de SOLO LECTURA, con pruebas (0 tokens de nube)

    python nova_auditoria.py <carpeta del proyecto> [--salida informe.md]

Por que: las auditorias de Nova decian "todo listo, 0 vulnerabilidades" porque el proyecto compilaba; Claude
encontro ~20 problemas en el mismo codigo. "Compila" no es "auditado". Este script mira el codigo de verdad y cada
hallazgo sale con archivo:linea y la linea como prueba. Nova parte de este informe, lo revisa y lo amplia; no
puede decir "0 hallazgos" sin haberlo pasado.

Capas (las 5 de index-security-deploy):
  1. Entradas e inyecciones   (SQL con datos de la peticion, eval, innerHTML sin escapar, exec con shell...)
  2. Autenticacion y secretos (claves en el codigo, JWT sin caducidad, contrasenas en claro, .env en git)
  3. Autorizacion             (service_role en el cliente; tablas sin RLS si el proyecto usa Supabase)
  4. Cabeceras y CORS         (CORS abierto, Express sin helmet, cookies sin flags)
  5. Logica y abuso           (login sin limite de intentos, DEBUG activo, TLS sin verificar)
  6. Nivel 2 (02/12, Claude, a pedido del usuario): token en localStorage, cookies sin flags, JWT sin verificar,
     asignacion masiva, SSRF, redireccion abierta, path traversal, subidas sin limites, prototype pollution,
     CORS con credenciales, source maps publicos, salida de un LLM a sumideros peligrosos, GitHub Actions y Dockerfile.
     Son CANDIDATOS: un patron puede ser falso positivo; se confirma leyendo la linea.
  + Dependencias (npm audit / pip-audit). Lo que no se pudo revisar se dice: no cuenta como limpio.
No toca nada del proyecto: solo lee y escribe el informe en <carpeta>/nova_auditoria/ (o donde diga --salida).
"""

from __future__ import annotations

import argparse
import importlib.util
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

IGNORAR = {"node_modules", ".git", "dist", "build", ".next", "__pycache__", ".venv", "venv", "vendor", "coverage",
           "nova_tareas", "nova_auditoria", ".nova_respaldo", ".director"}
CODIGO = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".java", ".kt", ".cs", ".go", ".rb", ".vue", ".svelte"}
WEB = {".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".html"}
EXT = CODIGO | {".sql", ".html", ".env", ".json", ".yml", ".yaml", ".toml", ".xml"}  # 25/11: .xml (AndroidManifest)
JAVA = {".java", ".kt"}

SQL = r"(?i)\b(select\s.+\sfrom|insert\s+into|update\s+\w+\s+set|delete\s+from)\b"
DATO_USUARIO = r"(req|request|params|body|query|input)\b"

# (capa, severidad, que, patron, arreglo, extensiones o None = todas)
REGLAS = [
    (1, "ALTA", "SQL con datos de la peticion (inyeccion)",
     SQL + r"[^\n;]{0,160}(\$\{[^}]*" + DATO_USUARIO + r"|[\"'`]\s*\+\s*" + DATO_USUARIO + r"|%s[\"']\s*%|\.format\()",
     "consultas parametrizadas (?, $1, :nombre) o el ORM", CODIGO),
    (1, "MEDIA", "SQL armado con variables (revisar de donde vienen)",
     SQL + r"[^\n;]{0,160}(\$\{|[\"'`]\s*\+\s*\w)",
     "si la variable sale del usuario, parametrizar; si son constantes (columnas, '?,?'), dejarlo anotado", CODIGO),
    (1, "ALTA", "eval / new Function", r"\beval\s*\(|new\s+Function\s*\(", "quitar eval: parsear o mapear", CODIGO | {".html"}),
    (1, "MEDIA", "HTML sin escapar (XSS)",
     r"(?i)^(?!.*(esc\w*\(|sanitiz|dompurify|escape)).*(\.innerHTML\s*\+?=\s*[^;'\"]*(\$\{|\+\s*\w)|dangerouslySetInnerHTML|v-html=|\|\s*safe\b)",
     "textContent, escapar (escHtml) o sanitizar (DOMPurify)", WEB),
    (1, "ALTA", "comando de sistema con shell", r"shell\s*=\s*True|\bexec\s*\(\s*`|\bos\.system\(",
     "subprocess / execFile con lista de argumentos y sin shell", CODIGO),
    (1, "ALTA", "deserializacion insegura", r"pickle\.loads?\(|yaml\.load\((?![^)]*SafeLoader)|unserialize\(",
     "formatos seguros (json) o loaders seguros", CODIGO),
    (2, "ALTA", "secreto escrito en el codigo",
     r"sk-(?:or-|proj-|ant-)?[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|"
     r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----",
     "mover a .env (fuera de git) y CAMBIAR la clave: ya esta expuesta", None),
    (2, "ALTA", "contrasena o clave asignada en el codigo",
     r"(?i)\b(password|passwd|pwd|secret|api_?key|token)\b\s*[:=]\s*['\"][^'\"\s]{6,}['\"]",
     "leer de variables de entorno", CODIGO),
    (2, "MEDIA", "JWT sin caducidad", r"jwt\.sign\((?![^)]*expiresIn)[^)]*\)", "anadir expiresIn", CODIGO),
    (2, "MEDIA", "hash debil para contrasenas", r"(?i)\b(md5|sha1)\s*\(", "bcrypt / argon2", CODIGO),
    (3, "ALTA", "service_role de Supabase en el cliente", r"(?i)service_role",
     "solo en el servidor; en el cliente la anon key + RLS", {".jsx", ".tsx", ".vue", ".svelte", ".html"}),
    (4, "MEDIA", "CORS abierto a cualquiera",
     r"origin\s*:\s*(['\"]\*['\"]|true)\b|Access-Control-Allow-Origin['\"]?\s*[:,]\s*['\"]\*", "lista de origenes permitidos", CODIGO),
    # 02/12: la regla "cookie sin httpOnly" (solo res.cookie en una linea) pasa al Nivel 2 (id cookie-flags), que mira
    # la llamada entera aunque ocupe varias lineas y tambien secure/sameSite, cookies.set, set_cookie y Set-Cookie.
    (5, "MEDIA", "modo DEBUG activo", r"(?i)\bDEBUG\s*=\s*True\b|app\.run\([^)]*debug\s*=\s*True", "DEBUG solo en local", CODIGO),
    # 25/11 (Claude): Java/JDBC y Android (las practicas de DAM del usuario)
    (1, "ALTA", "Statement con SQL concatenado (Java: inyeccion)",
     r"(?i)\.(executeQuery|executeUpdate|execute)\s*\(\s*\"[^\"]*\"\s*\+", "PreparedStatement con ? y setX()", JAVA),
    (2, "MEDIA", "contrasena guardada y comparada en texto plano en la BD",
     r"(?i)\b(password|contrase[nñ]a|passwd|clave)\s*=\s*\?",
     "guardar un hash (BCrypt/Argon2 o PBKDF2 con sal) y comparar el hash; en practicas, al menos anotarlo", JAVA | {".py", ".php", ".cs", ".sql"}),
    (2, "MEDIA", "conexion a la BD como root",
     r"(?i)(getConnection\([^)]*\"root\"|\b(USER|USUARIO)\s*=\s*\"root\")", "usuario de BD con permisos minimos", JAVA),
    (3, "MEDIA", "componente de Android exportado (revisar si necesita permiso)",
     r"android:exported\s*=\s*\"true\"", "exported=false salvo la Activity de inicio; si es true, protegerlo con un permiso", {".xml"}),
    (5, "MEDIA", "trafico sin cifrar permitido (Android)", r"usesCleartextTraffic\s*=\s*\"true\"",
     "solo HTTPS; cleartext solo en debug con network security config", {".xml"}),
    (5, "MEDIA", "verificacion TLS desactivada", r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED",
     "no desactivar la verificacion de certificados", CODIGO),
]
REVISADO: list[str] = []  # lo que se ejecuto de verdad (para que "sin hallazgos" no sea ambiguo)
NOMBRES_CAPA = {0: "Dependencias", 1: "Entradas e inyecciones", 2: "Autenticacion y secretos", 3: "Autorizacion",
                4: "Cabeceras y CORS", 5: "Logica y abuso", 6: "Nivel 2"}
# 02/12 (Claude, a pedido del usuario): linea fija en "lo NO revisado" (lo que un regex no puede ver)
NO_REVISADO_FIJO = ("Lógica de negocio, IDOR, condiciones de carrera y flujos de auth no se pueden ver por regex: "
                    "revisar con la skill gemini-owasp-sentinel (secciones A, B, C, H).")


def _pip_audit_cmd() -> list[str] | None:
    """02/12: pip-audit en el PATH o junto al Python que ejecuta esto (nova_env\\Scripts no suele estar en el PATH)."""
    exe = shutil.which("pip-audit")
    if exe:
        return [exe]
    base = Path(sys.executable).resolve().parent
    for d in (base, base / "Scripts"):
        for nombre in ("pip-audit.exe", "pip-audit"):
            if (d / nombre).is_file():
                return [str(d / nombre)]
    if importlib.util.find_spec("pip_audit"):
        return [sys.executable, "-m", "pip_audit"]
    return None


def _rglob(carpeta: Path, patron: str, ignorar=None):
    """02/12: como Path.rglob pero SIN entrar en node_modules/.git/venv... (rglob los recorria enteros: minutos)."""
    ignorar = IGNORAR if ignorar is None else ignorar
    for dirpath, dirs, files in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in ignorar]
        for f in files:
            if fnmatch.fnmatch(f, patron):
                yield Path(dirpath) / f


def archivos(carpeta: Path):
    for p in _rglob(carpeta, "*"):
        if p.is_file() and p.suffix.lower() in EXT and not (set(p.relative_to(carpeta).parts) & IGNORAR):
            if p.stat().st_size < 1_500_000:
                yield p


def tapar(linea: str) -> str:
    return re.sub(r"(sk-|AIza|gh[pousr]_|AKIA)[A-Za-z0-9_-]{6,}", r"\1****", linea.strip())[:160]


def buscar_patrones(carpeta: Path) -> list[dict]:
    reglas = [(c, s, q, re.compile(p), a, e) for c, s, q, p, a, e in REGLAS]
    hallazgos = []
    for p in archivos(carpeta):
        try:
            lineas = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue
        for n, linea in enumerate(lineas, 1):
            if linea.strip().startswith(("#", "//", "*", "--")):
                continue
            for capa, sev, que, r, arreglo, exts in reglas:
                if exts and p.suffix.lower() not in exts:
                    continue
                if r.search(linea):
                    hallazgos.append({"capa": capa, "sev": sev, "que": que, "donde": f"{p.relative_to(carpeta)}:{n}",
                                      "prueba": tapar(linea), "arreglo": arreglo})
                    if sev == "ALTA" and "SQL" in que:
                        break  # la misma linea no sale dos veces (ALTA y "revisar")
    return hallazgos + nivel2(carpeta)  # 02/12: capa 6 (nova_seguridad tambien la recibe por aqui)


def revisar_estructura(carpeta: Path) -> list[dict]:
    """Lo que no es una linea concreta: .env en git, librerias de seguridad que faltan, tablas sin RLS."""
    h = []
    gi_ruta = carpeta / ".gitignore"
    gi = gi_ruta.read_text(encoding="utf-8", errors="ignore") if gi_ruta.exists() else ""
    if [e for e in carpeta.glob(".env*") if not e.name.endswith((".example", ".sample"))] and ".env" not in gi:
        h.append({"capa": 2, "sev": "ALTA", "que": ".env sin estar en .gitignore", "donde": ".gitignore",
                  "prueba": "hay archivos .env y .gitignore no los excluye", "arreglo": "anadir .env* a .gitignore"})
    if (carpeta / ".git").exists() and shutil.which("git"):
        r = subprocess.run(["git", "ls-files", ".env", ".env.*", "*/.env"], cwd=carpeta, capture_output=True, text=True)
        for f in r.stdout.split():
            if not f.endswith((".example", ".sample")):
                h.append({"capa": 2, "sev": "ALTA", "que": ".env versionado en git", "donde": f,
                          "prueba": f"git ls-files lo lista: {f}", "arreglo": "git rm --cached + cambiar las claves"})
    for pkg in [p for p in _rglob(carpeta, "package.json") if not (set(p.relative_to(carpeta).parts) & IGNORAR)]:
        try:
            deps = json.loads(pkg.read_text(encoding="utf-8", errors="ignore") or "{}")
        except ValueError:
            continue
        todas = {**deps.get("dependencies", {}), **deps.get("devDependencies", {})}
        raiz = pkg.parent
        codigo = " ".join(p.read_text(encoding="utf-8", errors="ignore") for p in archivos(raiz) if p.suffix in (".js", ".ts", ".mjs", ".cjs"))
        donde = str(pkg.relative_to(carpeta))
        if "express" in todas and "helmet" not in todas and "helmet" not in codigo:
            h.append({"capa": 4, "sev": "MEDIA", "que": "Express sin helmet (cabeceras/CSP)", "donde": donde,
                      "prueba": "express en dependencias, helmet no", "arreglo": "app.use(helmet()) con CSP"})
        if re.search(r"(?i)['\"]/[\w/-]*(login|signin|auth)", codigo) and not any(
            k in todas for k in ("express-rate-limit", "rate-limiter-flexible", "@upstash/ratelimit")
        ) and not re.search(r"(?i)rate.?limit|intentos", codigo):
            h.append({"capa": 5, "sev": "MEDIA", "que": "login sin limite de intentos", "donde": donde,
                      "prueba": "hay rutas de login y ningun limitador de intentos", "arreglo": "express-rate-limit en auth"})
    # RLS solo tiene sentido con Supabase (con un servidor propio la autorizacion va en el codigo)
    usa_supabase = any(
        "supabase" in p.read_text(encoding="utf-8", errors="ignore").lower()
        for p in _rglob(carpeta, "package.json") if not (set(p.relative_to(carpeta).parts) & IGNORAR)
    )
    for sql in (_rglob(carpeta, "*.sql") if usa_supabase else []):
        if set(sql.relative_to(carpeta).parts) & IGNORAR:
            continue
        t = sql.read_text(encoding="utf-8", errors="ignore")
        for tabla in re.findall(r"(?i)create\s+table\s+(?:if\s+not\s+exists\s+)?([\w.\"]+)", t):
            nombre = tabla.strip('"').split(".")[-1]
            if not re.search(rf"(?i)alter\s+table\s+[\w.\"]*{re.escape(nombre)}\"?\s+enable\s+row\s+level\s+security", t):
                h.append({"capa": 3, "sev": "ALTA", "que": "tabla sin RLS (Supabase)", "donde": str(sql.relative_to(carpeta)),
                          "prueba": f"create table {nombre} sin enable row level security", "arreglo": "ENABLE RLS + politicas por usuario"})
    return h


# ======================================================================================================================
# 02/12 (Claude, a pedido del usuario): NIVEL 2 (capa 6). Candidatos, no veredictos. Cada id sale en el informe como [id].
# Dos tipos: reglas de linea (N2, con "contaminacion" simple: variables que reciben req.query/body/params...) y
# chequeos de archivo (cookies, multer, CORS, LLM->sumidero, Actions, Dockerfile, source maps).
# ======================================================================================================================
JS_ = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}
PY_ = {".py"}
PHP_ = {".php"}
FUENTE = r"\b(?:req|request)\.(?:query|body|params|args|json|form|values|GET|POST|data|files|cookies|headers|get_json)\b"
SANEADO = r"(?i)\b(?:pick|omit|safeParse|sanitiz\w*|validate\w*|allowed\w*|permit\w*)\s*\(|\.parse\("
CARPETAS_MAP = {"dist", "build", "out", ".next", "static", "public"}


def R(id_, sev, que, rx, arreglo, exts, excl=None, taint=False, nombre=None):
    return {"id": id_, "sev": sev, "que": que, "rx": rx, "arreglo": arreglo, "exts": exts, "excl": excl,
            "taint": taint, "nombre": nombre}


EXCL_PATH = r"(?i)basename|normalize\(|startsWith\(|realpath|sanitiz|secure_filename|safe_join|is_relative_to|commonpath"
EXCL_URL = r"(?i)startsWith|includes\(|allow|whitelist|new URL|isSafe|url_has_allowed|is_safe_url|urlparse|startswith"
N2 = [
    R("token-storage", "MEDIA", "token/sesion guardado en localStorage/sessionStorage (lo lee cualquier XSS)",
      r"(?i)\b(?:localStorage|sessionStorage)\s*\.\s*setItem\s*\(\s*[`'\"][^`'\"]*(?:token|jwt|session|auth|access)",
      "cookie httpOnly+secure+sameSite puesta por el servidor", JS_ | {".html"}),
    R("cookie-flags", "MEDIA", "cabecera Set-Cookie sin HttpOnly, Secure o SameSite",
      r"(?i)^(?=.*set-cookie['\"]?\s*[,:]\s*[`'\"][^`'\"]*=)(?:(?!.*httponly)|(?!.*\bsecure\b)|(?!.*samesite))",
      "HttpOnly; Secure; SameSite=Lax (o Strict)", CODIGO),
    R("cookie-flags", "MEDIA", "SameSite=None (la cookie viaja en peticiones de otros sitios: CSRF)",
      r"(?i)same_?site['\"]?\s*[=:]\s*['\"]?none\b", "SameSite=Lax/Strict salvo necesidad real, con token CSRF", CODIGO),
    R("cookie-flags", "MEDIA", "setcookie de PHP sin httponly",
      r"(?i)\bsetcookie\s*\((?![^;]*httponly)", "options array con httponly, secure y samesite", PHP_),
    R("jwt-decode", "MEDIA", "jwt.decode no verifica la firma (no sirve para autenticar)",
      r"\bjwt\.decode\s*\(", "jwt.verify(token, secreto, {algorithms:[...]})", JS_),
    R("jwt-noverify", "ALTA", "JWT aceptado sin verificar la firma",
      r"verify_signature['\"]?\s*[:=]\s*False|jwt\.decode\([^)]*\bverify\s*=\s*False|ignoreExpiration\s*:\s*true",
      "verificar firma y caducidad siempre", CODIGO),
    R("jwt-none", "ALTA", "JWT con algoritmo 'none' permitido",
      r"(?i)algorithms?['\"]?\s*[:=]\s*\[[^\]]*['\"]none['\"]|\balg['\"]?\s*:\s*['\"]none['\"]",
      "lista cerrada de algoritmos (HS256/RS256), nunca none", CODIGO),
    R("mass-assign", "ALTA", "asignacion masiva: el cuerpo de la peticion entero va al ORM/BD",
      r"\.(?:create|update|updateOne|updateMany|insert|insertOne|insertMany|upsert|findOneAndUpdate|findByIdAndUpdate|bulkCreate)"
      r"\s*\(\s*(?:\{\s*\.\.\.\s*)?@W@|\bnew\s+[A-Z]\w*\s*\(\s*@W@\s*\)|\b(?:data|values)\s*:\s*(?:\{\s*\.\.\.\s*)?@W@"
      r"|\$set['\"]?\s*:\s*(?:\{\s*\.\.\.\s*)?@W@",
      "elegir campo a campo (pick / esquema zod, joi) y nunca role/isAdmin", JS_, SANEADO, "body"),
    R("mass-assign", "ALTA", "asignacion masiva: {...req.body} hacia el ORM/BD",
      r"(?=.*\b(?:create|update\w*|insert\w*|upsert|save|data|values|findOneAndUpdate|findByIdAndUpdate)\b)"
      r".*\.\.\.\s*(?:req|request)\.body\b(?![\w.\[])",
      "elegir campo a campo (pick / esquema) y nunca role/isAdmin", JS_, SANEADO),
    R("mass-assign", "ALTA", "asignacion masiva: Model(**request.json) / update(**datos de la peticion)",
      r"(?:\b[A-Z]\w*|\.(?:create|update|get_or_create|update_or_create|insert_one|insert_many|update_one|bulk_create))"
      r"\s*\(\s*(?:\*\*\s*)?@W@|\$set['\"]?\s*:\s*@W@",
      "elegir campos explicitos o validar con un esquema (pydantic/marshmallow)", PY_, SANEADO, "body"),
    R("proto-pollution", "ALTA", "merge profundo con datos de la peticion (contaminacion de prototipo)",
      r"(?:\b(?:_|lodash|\$)\.(?:merge|mergeWith|defaultsDeep|setWith|zipObjectDeep)|\b(?:deepmerge|deepMerge|mergeDeep|defaultsDeep|merge))"
      r"(?:\.all)?\s*\([^)\n]*@T@",
      "no mezclar el cuerpo en objetos propios; validar claves y bloquear __proto__/constructor", JS_, SANEADO, True),
    R("proto-pollution", "BAJA", "Object.assign con datos de la peticion (si es recursivo, contaminacion de prototipo)",
      r"\bObject\.assign\s*\([^)\n]*@W@", "copiar solo las claves permitidas", JS_, SANEADO, True),
    R("ssrf", "ALTA", "SSRF: peticion saliente a una URL que viene del usuario",
      r"\b(?:fetch|axios(?:\.\w+)?|got(?:\.\w+)?|request|needle\.\w+|https?\.(?:get|request)|superagent\.\w+)\s*\(\s*(?:`\$\{\s*)?@T@"
      r"|\burl\s*:\s*@T@",
      "lista de hosts permitidos, resolver y bloquear IPs privadas/metadata (169.254.169.254)", JS_, EXCL_URL, True),
    R("ssrf", "ALTA", "SSRF: peticion saliente a una URL que viene del usuario",
      r"\b(?:(?:requests|httpx|aiohttp|session|client)\.(?:get|post|put|patch|delete|head|request)|urllib\.request\.urlopen|urlopen)"
      r"\s*\(\s*(?:f?['\"]\{\s*)?@T@",
      "lista de hosts permitidos, resolver y bloquear IPs privadas/metadata", PY_, EXCL_URL, True),
    R("ssrf", "ALTA", "SSRF: file_get_contents/curl con URL del usuario",
      r"\b(?:file_get_contents|curl_init|get_headers)\s*\(\s*\$_(?:GET|POST|REQUEST)", "lista de hosts permitidos", PHP_),
    R("open-redirect", "MEDIA", "redireccion abierta: res.redirect con destino del usuario",
      r"\bres\.redirect\s*\(\s*(?:\d+\s*,\s*)?(?:`\$\{\s*)?@T@", "solo rutas propias (empieza por / y no por //) o lista blanca",
      JS_, EXCL_URL, True),
    R("open-redirect", "MEDIA", "redireccion abierta: redirect con destino del usuario",
      r"\b(?:redirect|HttpResponseRedirect)\s*\(\s*(?:f?['\"]\{\s*)?@T@", "url_has_allowed_host_and_scheme / lista blanca",
      PY_, EXCL_URL, True),
    R("open-redirect", "MEDIA", "redireccion abierta: header Location con $_GET/$_POST",
      r"header\s*\(\s*['\"]Location:\s*['\"]?\s*\.?\s*\$_(?:GET|POST|REQUEST)", "lista blanca de destinos", PHP_),
    R("path-traversal", "ALTA", "path traversal: ruta de archivo armada con datos de la peticion",
      r"(?:\bpath\.(?:join|resolve)|\b(?:readFile|readFileSync|createReadStream|writeFile|writeFileSync|unlink|unlinkSync|readdir|readdirSync|existsSync)"
      r"|\bres\.(?:sendFile|download))\s*\([^)\n]*@T@",
      "path.basename + comprobar que la ruta resuelta empieza por la carpeta base", JS_, EXCL_PATH, True),
    R("path-traversal", "ALTA", "path traversal: ruta de archivo armada con datos de la peticion",
      r"(?:\bopen|os\.path\.join|send_file|\bPath|shutil\.\w+|os\.(?:remove|unlink|listdir))\s*\([^)\n]*@T@",
      "secure_filename / safe_join y comprobar que la ruta resuelta queda dentro de la base", PY_, EXCL_PATH, True),
    R("path-traversal", "ALTA", "path traversal: include/fopen/readfile con $_GET/$_POST o nombre de $_FILES",
      r"\b(?:include|require)(?:_once)?\b\s*\(?\s*\$_(?:GET|POST|REQUEST)|\b(?:readfile|fopen|unlink|file_put_contents)\s*\(\s*\$_(?:GET|POST|REQUEST)"
      r"|move_uploaded_file\s*\([^)]*\$_FILES\[[^\]]+\]\[['\"]name['\"]\]", "basename() + lista blanca de archivos", PHP_),
    R("path-traversal", "MEDIA", "file.originalname usado en una ruta (nombre que elige el cliente)",
      r"(?:\b(?:join|resolve|rename|writeFile\w*|createWriteStream|mv|moveTo)\s*\([^)\n]*|\$\{[^}\n]*|\+\s*)\b\w*\.?originalname\b"
      r"|\bcb\s*\(\s*null\s*,\s*[^)\n]*originalname",
      "generar el nombre en el servidor (uuid + extension permitida)", JS_, r"(?i)randomUUID|uuid|nanoid|extname|basename"),
    R("path-traversal", "MEDIA", "file.filename usado en una ruta sin secure_filename",
      r"(?:os\.path\.join|\.save|\bopen|\bPath)\s*\([^)\n]*\b\w+\.filename\b", "werkzeug.utils.secure_filename + uuid",
      PY_, r"(?i)secure_filename|uuid|basename|suffix"),
    R("sourcemap-config", "MEDIA", "productionBrowserSourceMaps activado (publica el codigo fuente)",
      r"productionBrowserSourceMaps\s*:\s*true", "desactivarlo en produccion", JS_, nombre=r"(?i)next\.config"),
    R("sourcemap-config", "MEDIA", "build.sourcemap activado en Vite (publica el codigo fuente)",
      r"\bsourcemap\s*:\s*(?:true|['\"]inline['\"])", "sourcemap: false o 'hidden' y subirlos solo a la herramienta de errores",
      JS_, nombre=r"(?i)vite\.config"),
]
N2_ARCHIVO = ["cookies sin flags (llamada entera)", "multer sin fileFilter/limits", "Supabase en navegador",
              "CORS con credenciales", "salida de LLM a sumideros", "GitHub Actions", "Dockerfile", "source maps .map"]
LLM = re.compile(r"(?i)\bopenai\b|\banthropic\b|generateContent|messages\.create|chat\.completions|ChatCompletion|"
                 r"GoogleGenerativeAI|google\.generativeai|\bgenai\b")
SUMIDERO = re.compile(
    r"(?<![.\w])(?:eval|exec|execSync|spawn|spawnSync|execFile)\s*\(|\bchild_process\.\w+\s*\(|"
    r"\bsubprocess\.(?:run|call|Popen|check_output|check_call)\s*\(\s*(?:f?['\"]|[^\n\[]*shell\s*=\s*True)|\bos\.system\s*\(|\.innerHTML\s*\+?=|dangerouslySetInnerHTML|"
    r"\bcursor\.execute\s*\(\s*f['\"]|\.(?:query|raw|execute)\s*\(\s*`[^`]*\$\{")


def _es_test(rel: Path) -> bool:
    n = rel.name.lower()
    return bool(set(x.lower() for x in rel.parts[:-1]) & {"test", "tests", "__tests__", "spec", "e2e", "mocks", "__mocks__"}
                or re.search(r"\.(test|spec)\.|^test_|_test\.py$|^conftest|\.min\.", n))


def _h2(id_, sev, que, donde, prueba, arreglo):
    return {"capa": 6, "sev": sev, "que": f"[{id_}] {que}", "donde": donde, "prueba": tapar(prueba), "arreglo": arreglo}


FUENTE_CUERPO = r"\b(?:req|request)\.(?:body|json|form|values|get_json)\b"


def _nombres_contaminados(texto: str) -> dict[str, tuple[int, bool]]:
    """Variables que reciben datos de la peticion: nombre -> (linea donde se asigna, viene del cuerpo)."""
    n: dict[str, tuple[int, bool]] = {}
    for m in re.finditer(r"(?m)^[ \t]*(?:(?:const|let|var)\s+)?([A-Za-z_]\w*)\s*=\s*(?:await\s+)?"
                         r"(?:(?:String|str|decodeURIComponent|unquote|Number|int)\()?\s*(" + FUENTE + ")", texto):
        n.setdefault(m.group(1), (_linea_de(texto, m.start()), bool(re.fullmatch(FUENTE_CUERPO, m.group(2)))))
    for m in re.finditer(r"(?m)^[ \t]*(?:const|let|var)\s*\{([^}]*)\}\s*=\s*(?:req|request)\.(query|body|params)\b", texto):
        for parte in m.group(1).split(","):
            nombre = parte.split("=")[0].split(":")[-1].strip()
            if re.fullmatch(r"[A-Za-z_]\w*", nombre):
                n.setdefault(nombre, (_linea_de(texto, m.start()), m.group(2) == "body"))
    return {k: v for k, v in n.items() if len(k) > 1 and k not in ("req", "request")}


def _compilar_n2(nombres: frozenset[str], cuerpo: frozenset[str]) -> list[tuple[dict, re.Pattern]]:
    """Reglas con @T@ (cualquier dato de la peticion) y @W@ (objeto entero); las "body" solo con req.body/json."""
    def alts(fuente, ns):
        # el nombre no cuenta si va seguido de "=" (argumento con nombre: User(name=..., email=...))
        return "(?:" + "|".join([fuente] + [rf"\b{re.escape(x)}\b(?!\s*=(?!=))" for x in sorted(ns)]) + ")"
    fin = r"(?:\(\s*\))?(?![\w.\[(])"
    t, tb = alts(FUENTE, nombres), alts(FUENTE_CUERPO, cuerpo)
    out = []
    for r in N2:
        a = tb if r["taint"] == "body" else t
        out.append((r, re.compile(r["rx"].replace("@W@", a + fin).replace("@T@", a))))
    return out


def _llamada(texto: str, i: int) -> str:
    """Texto de la llamada que abre el parentesis en la posicion i (con parentesis balanceados)."""
    prof = 0
    for j in range(i, min(len(texto), i + 1500)):
        c = texto[j]
        if c in "([{":
            prof += 1
        elif c in ")]}":
            prof -= 1
            if prof == 0:
                return texto[i:j + 1]
    return texto[i:i + 300]


def _linea_de(texto: str, pos: int) -> int:
    return texto.count("\n", 0, pos) + 1


def _argumentos_nivel1(llamada: str) -> int:
    prof, n = 0, 1
    for c in llamada[1:-1]:
        if c in "([{":
            prof += 1
        elif c in ")]}":
            prof -= 1
        elif c == "," and prof == 0:
            n += 1
    return n


def _n2_archivo(rel: str, ext: str, texto: str, lineas: list[str]) -> list[dict]:
    h = []
    # --- cookies: la llamada entera (aunque ocupe varias lineas) debe llevar httpOnly, secure y sameSite
    patrones = []
    if ext in JS_:
        patrones = [r"\bres\.cookie\s*\(", r"\bcookies(?:\(\))?\.set\s*\("]
    elif ext in PY_:
        patrones = [r"\bset_cookie\s*\("]
    for pat in patrones:
        for m in re.finditer(pat, texto):
            if lineas[_linea_de(texto, m.start()) - 1].strip().startswith(("#", "//", "*")):
                continue
            call = re.sub(r"(?<![:\w])(?://|#)[^\n]*", "", _llamada(texto, m.end() - 1))  # sin comentarios
            if "**" in call or ("{" not in call and ext in JS_ and _argumentos_nivel1(call) >= 3):
                continue  # opciones en una variable: no se puede ver desde aqui
            falta = [f for f, rx in (("httpOnly", r"(?i)\bhttponly\b(?!\s*[:=]\s*(?:false|False))"),
                                     ("secure", r"(?i)\bsecure\b(?!\s*[:=]\s*(?:false|False))"),
                                     ("sameSite", r"(?i)\bsamesite\b(?!\s*[:=]\s*['\"]?none)")) if not re.search(rx, call)]
            if falta:
                n = _linea_de(texto, m.start())
                h.append(_h2("cookie-flags", "MEDIA", f"cookie sin {', '.join(falta)}", f"{rel}:{n}", lineas[n - 1],
                             "httpOnly, secure y sameSite=lax/strict"))
    # --- multer sin fileFilter ni limits
    if ext in JS_:
        for m in re.finditer(r"\bmulter\s*\(", texto):
            call = _llamada(texto, m.end() - 1)
            if "{" not in call and call.strip("() \n") != "":
                continue  # multer(config): opciones en otra parte
            falta = [k for k in ("fileFilter", "limits") if k not in call]
            if falta:
                n = _linea_de(texto, m.start())
                h.append(_h2("upload-sin-limites", "MEDIA", f"subida con multer sin {' ni '.join(falta)}", f"{rel}:{n}",
                             lineas[n - 1], "fileFilter con tipos permitidos y limits.fileSize/files"))
    # --- Supabase en el navegador sin @supabase/ssr (informativo)
    if ext in JS_ | {".html"} and "@supabase/supabase-js" in texto and "@supabase/ssr" not in texto:
        m = re.search(r"\bcreateClient\s*\(", texto)
        navegador = ext in {".jsx", ".tsx", ".vue", ".svelte", ".html"} or re.search(
            r"\b(?:window|document|localStorage)\b|['\"]use client['\"]|import\.meta\.env|NEXT_PUBLIC_|VITE_", texto)
        if m and navegador:
            n = _linea_de(texto, m.start())
            h.append(_h2("supabase-navegador", "INFO", "createClient de Supabase en codigo de navegador sin @supabase/ssr "
                         "(la sesion queda en localStorage, sin httpOnly)", f"{rel}:{n}", lineas[n - 1],
                         "con SSR/Next usar @supabase/ssr (cookies); anon key + RLS siempre"))
    # --- CORS con credenciales reflejando el origen
    if ext in JS_ | PY_ and re.search(
            r"credentials\s*:\s*true|supports_credentials\s*=\s*True|Allow-Credentials['\"]?\s*[,:]\s*['\"]?true", texto):
        refleja = re.compile(
            r"\borigin\s*:\s*true\b|\borigin\s*:\s*(?:req|request)\.headers?\.origin|\borigin\s*:\s*\(?\w+\s*,\s*\w+\)?\s*=>\s*\{?\s*"
            r"(?:return\s*)?\w+\(\s*null\s*,\s*true|Allow-Origin['\"]?\s*[,:]\s*(?:req|request)\.(?:headers?\.origin|header\(['\"]origin|get\(['\"]origin)"
            r"|Allow-Origin[^\n]*headers\.get\(['\"]Origin|\borigins\s*=\s*['\"]\*['\"]", re.I)
        for n, linea in enumerate(lineas, 1):
            if refleja.search(linea) and not linea.strip().startswith(("#", "//", "*")):
                h.append(_h2("cors-credenciales", "ALTA", "CORS con credenciales reflejando cualquier origen (otra web puede "
                             "actuar como el usuario)", f"{rel}:{n}", linea, "origin con lista blanca concreta si hay credentials"))
                break
    # --- salida de un LLM a un sumidero peligroso (mismo archivo)
    if ext in JS_ | PY_ | {".html"} and LLM.search(texto):
        hallados = 0
        for n, linea in enumerate(lineas, 1):
            if linea.strip().startswith(("#", "//", "*", "import ", "from ")) or "require(" in linea:
                continue
            if SUMIDERO.search(linea):
                h.append(_h2("llm-sumidero", "ALTA", "salida del modelo a sumidero peligroso (eval/exec/shell/innerHTML/SQL): "
                             "el modelo puede ser manipulado por el texto que lee", f"{rel}:{n}", linea,
                             "tratar la salida del modelo como dato no fiable: validar contra esquema, textContent, parametrizar"))
                hallados += 1
                if hallados >= 3:
                    break
    return h


def _workflow(rel: str, texto: str) -> list[dict]:
    h, lineas = [], texto.splitlines()
    inyeccion = re.compile(r"\$\{\{\s*github\.(?:event\.(?:issue|pull_request|comment|head_commit|review|review_comment|"
                           r"discussion|pages|commits|workflow_run)\b(?![^}]*\.(?:number|id|sha|node_id)\s*\}\})[^}]*|head_ref)\s*\}\}")
    prt = any(re.search(r"\bpull_request_target\b", linea) for linea in lineas if not linea.strip().startswith("#"))
    en_run = None
    for n, linea in enumerate(lineas, 1):
        if linea.strip().startswith("#"):
            continue
        sangria = len(linea) - len(linea.lstrip())
        if prt and re.search(r"\bref\s*:\s*.*\$\{\{\s*github\.(?:event\.pull_request\.head|head_ref|event\.workflow_run\.head)", linea):
            h.append(_h2("wf-prt-checkout", "ALTA", "pull_request_target con checkout del codigo del PR (codigo ajeno con "
                         "secretos y permisos de escritura)", f"{rel}:{n}", linea, "no hacer checkout de la cabeza del PR en "
                         "pull_request_target; usar pull_request o dos workflows separados"))
        m = re.match(r"\s*(-\s*)?run:\s*(.*)$", linea)
        if m:
            clave = sangria + (2 if m.group(1) else 0)
            cuerpo = m.group(2).strip()
            en_run = clave if cuerpo in ("|", "|-", "|+", ">", ">-", ">+", "") else None
            texto_a_mirar = None if en_run is not None else cuerpo
            if texto_a_mirar and inyeccion.search(texto_a_mirar):
                h.append(_h2("wf-inyeccion", "ALTA", "dato de usuario (issue/PR/comentario) dentro de run: (inyeccion de comandos)",
                             f"{rel}:{n}", linea, "pasarlo por env: y usar $VAR entre comillas en el script"))
            continue
        if en_run is not None:
            if not linea.strip():
                continue
            if sangria > en_run:
                if inyeccion.search(linea):
                    h.append(_h2("wf-inyeccion", "ALTA", "dato de usuario (issue/PR/comentario) dentro de run: (inyeccion de "
                                 "comandos)", f"{rel}:{n}", linea, "pasarlo por env: y usar $VAR entre comillas en el script"))
            else:
                en_run = None
    return h


def _dockerfile(rel: str, texto: str) -> list[dict]:
    h, etapas, ultimo_user, ultimo_from = [], set(), None, 0
    for n, linea in enumerate(texto.splitlines(), 1):
        s = linea.strip()
        if not s or s.startswith("#"):
            continue
        m = re.match(r"(?i)FROM\s+(?:--\S+\s+)?(\S+)(?:\s+AS\s+(\S+))?", s)
        if m:
            img = m.group(1)
            if img.lower() not in etapas and img.lower() != "scratch" and "$" not in img and (
                    img.lower().endswith(":latest") or (":" not in img.split("/")[-1] and "@" not in img)):
                h.append(_h2("docker-latest", "MEDIA", "imagen base sin version fija (:latest o sin etiqueta)", f"{rel}:{n}",
                             s, "fijar version (node:20-alpine) o digest para builds reproducibles"))
            if m.group(2):
                etapas.add(m.group(2).lower())
            ultimo_user, ultimo_from = None, n
            continue
        m = re.match(r"(?i)USER\s+(\S+)", s)
        if m:
            ultimo_user = m.group(1)
            continue
        m = re.match(r"(?i)(ENV|ARG)\s+(\w*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD)\w*)", s)
        if m:
            h.append(_h2("docker-secreto", "ALTA", "secreto en ENV/ARG del Dockerfile (queda en las capas de la imagen)",
                         f"{rel}:{n}", f"{m.group(1).upper()} {m.group(2)}=****", "montar el secreto en ejecucion "
                         "(variables del orquestador, --mount=type=secret) y rotarlo si ya se publico"))
    if ultimo_from and (ultimo_user is None or ultimo_user.split(":")[0].lower() in ("root", "0")):
        h.append(_h2("docker-root", "MEDIA", "el contenedor corre como root (sin USER no-root)", f"{rel}:{ultimo_from}",
                     "FROM ... (sin USER)" if ultimo_user is None else f"USER {ultimo_user}", "crear un usuario sin privilegios y USER"))
    return h


def _source_maps(carpeta: Path) -> list[dict]:
    """*.map dentro de dist/build/out/.next/static/public (se ve el codigo fuente original desde el navegador)."""
    saltar = {"node_modules", ".git", ".venv", "venv", "__pycache__", "nova_tareas", "nova_auditoria", ".nova_respaldo",
              ".director"}
    por_carpeta: dict[Path, list[Path]] = {}
    for dirpath, dirs, files in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in saltar]
        for f in files:
            if f.endswith((".js.map", ".css.map", ".mjs.map")):
                p = Path(dirpath) / f
                if set(p.relative_to(carpeta).parts[:-1]) & CARPETAS_MAP:
                    por_carpeta.setdefault(p.parent, []).append(p)
    h = []
    for d, ps in por_carpeta.items():
        rel = ps[0].relative_to(carpeta)
        h.append(_h2("sourcemap-publico", "MEDIA", "source maps junto al build (si se publican, se ve el codigo fuente)",
                     str(rel), f"{len(ps)} archivo(s) .map en {d.relative_to(carpeta)}",
                     "no publicarlos (sourcemap hidden/false) o subirlos solo a la herramienta de errores"))
    return h


def nivel2(carpeta: Path) -> list[dict]:
    """Capa 6. Ignora node_modules/.git/venv/dist (salvo .map), minificados y tests."""
    h, cache = [], {}
    for p in archivos(carpeta):
        rel_p = p.relative_to(carpeta)
        if _es_test(rel_p):
            continue
        ext, rel = p.suffix.lower(), str(rel_p)
        try:
            texto = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        lineas = texto.splitlines()
        es_workflow = ext in (".yml", ".yaml") and ".github" in rel_p.parts and "workflows" in rel_p.parts
        if es_workflow:
            h += _workflow(rel, texto)
            continue
        if ext not in JS_ | PY_ | PHP_ | {".html"}:
            continue
        tainted = _nombres_contaminados(texto) if ext in JS_ | PY_ else {}
        for n, linea in enumerate(lineas, 1):
            # una variable solo cuenta como "del usuario" DESPUES de la linea donde recibe el dato
            activos = frozenset(k for k, (ln, _) in tainted.items() if ln < n)
            clave = (activos, frozenset(k for k in activos if tainted[k][1]))
            if clave not in cache:
                cache[clave] = _compilar_n2(*clave)
            if len(linea) > 600 or linea.strip().startswith(("#", "//", "*", "--")):
                continue  # minificado o comentario
            vistos = set()
            for r, rx in cache[clave]:
                if ext not in r["exts"] or r["id"] in vistos:
                    continue
                if r["nombre"] and not re.search(r["nombre"], p.name):
                    continue
                if rx.search(linea) and not (r["excl"] and re.search(r["excl"], linea)):
                    vistos.add(r["id"])
                    h.append(_h2(r["id"], r["sev"], r["que"], f"{rel}:{n}", linea, r["arreglo"]))
        h += _n2_archivo(rel, ext, texto, lineas)
    # Dockerfile / Containerfile (no tienen extension, archivos() no los ve)
    for p in _rglob(carpeta, "*"):
        if re.fullmatch(r"(?i)(?:dockerfile|containerfile)(?:\.[\w-]+)?|[\w-]+\.dockerfile", p.name) \
                and p.stat().st_size < 200_000 and not _es_test(p.relative_to(carpeta)):
            h += _dockerfile(str(p.relative_to(carpeta)), p.read_text(encoding="utf-8", errors="ignore"))
    h += _source_maps(carpeta)
    # una misma linea y regla no sale dos veces
    vistos, unicos = set(), []
    for x in h:
        k = (x["que"], x["donde"])
        if k not in vistos:
            vistos.add(k)
            unicos.append(x)
    return unicos


def dependencias(carpeta: Path) -> tuple[list[dict], list[str]]:
    h, notas = [], []
    for pkg in [p for p in _rglob(carpeta, "package.json") if not (set(p.relative_to(carpeta).parts) & IGNORAR)]:
        raiz, donde = pkg.parent, str(pkg.relative_to(carpeta))
        if not shutil.which("npm"):
            notas.append(f"{donde}: npm no instalado, dependencias SIN revisar")
            continue
        if not ((raiz / "package-lock.json").exists() or (raiz / "node_modules").exists()):
            notas.append(f"{donde}: sin package-lock.json ni node_modules, npm audit no puede revisar (npm install)")
            continue
        r = subprocess.run("npm audit --json", cwd=raiz, capture_output=True, text=True, shell=True, timeout=180,
                           encoding="utf-8", errors="replace")
        try:
            r = subprocess.run("npm audit --json", cwd=raiz, capture_output=True, text=True, shell=True, timeout=180,
                               encoding="utf-8", errors="replace")
        except (OSError, subprocess.TimeoutExpired) as e:  # 02/12: antes un fallo/tiempo agotado tumbaba el script
            notas.append(f"{donde}: npm audit no se pudo ejecutar ({e}), dependencias SIN revisar")
            continue
        try:
            datos = json.loads(r.stdout or "")  # 02/12: salida vacia ya no se toma por "0 vulnerabilidades"
            if datos.get("error"):
                notas.append(f"{donde}: npm audit fallo ({str((datos['error'] or {}).get('summary', ''))[:150]}), SIN revisar")
                continue
            cuenta = (datos.get("metadata") or {}).get("vulnerabilities") or {}
            REVISADO.append(f"{donde}: npm audit ejecutado (criticas {cuenta.get('critical', 0)}, altas {cuenta.get('high', 0)}, "
                            f"moderadas {cuenta.get('moderate', 0)}, bajas {cuenta.get('low', 0)})")
            for nombre, v in (datos.get("vulnerabilities") or {}).items():
                if v.get("severity") in ("high", "critical"):
                    h.append({"capa": 0, "sev": "CRITICA" if v["severity"] == "critical" else "ALTA",
                              "que": f"dependencia vulnerable: {nombre}", "donde": donde,
                              "prueba": f"npm audit: {v['severity']} ({v.get('range', '')})", "arreglo": "npm audit fix / actualizar"})
        except ValueError:
            notas.append(f"{donde}: npm audit no devolvio JSON valido")
    for req in [p for p in _rglob(carpeta, "requirements.txt") if not (set(p.relative_to(carpeta).parts) & IGNORAR)]:
        donde = str(req.relative_to(carpeta))
        cmd = _pip_audit_cmd()  # 02/12: tambien junto a sys.executable (nova_env\Scripts no esta en el PATH)
        if not cmd:
            notas.append(f"{donde}: pip-audit no instalado (pip install pip-audit), dependencias de Python SIN revisar")
            continue
        # 04/12: primero rapido (--no-deps --disable-pip: versiones fijadas, sin que pip resuelva e instale: con Python 3.14
        # y paquetes viejos el modo completo se colgaba 300 s); si el requirements no esta fijado, se cae al modo completo.
        datos, fallo = None, ""
        for extra in (["--no-deps", "--disable-pip"], []):
            try:
                r = subprocess.run(cmd + ["-r", str(req), "-f", "json"] + extra, capture_output=True, text=True, timeout=300,
                                   encoding="utf-8", errors="replace")
            except (OSError, subprocess.TimeoutExpired) as e:
                fallo = f"{donde}: pip-audit no se pudo ejecutar ({e}), dependencias de Python SIN revisar"
                continue
            try:
                datos = json.loads(r.stdout or "")  # 02/12: salida vacia (sin red, error) = no revisado, no "limpio"
                break
            except ValueError:
                fallo = (f"{donde}: pip-audit no devolvio JSON valido (codigo {r.returncode}: "
                         f"{(r.stderr or '').strip()[-120:]}), dependencias de Python SIN revisar")
        if datos is None:
            notas.append(fallo)
            continue
        REVISADO.append(f"{donde}: pip-audit ejecutado")
        vistas = set()  # 02/12: pip-audit repite la misma (paquete, CVE) si el requirements lo pide dos veces
        for d in datos.get("dependencies", []):
            for v in d.get("vulns", []):
                if (d["name"], v.get("id")) in vistas:
                    continue
                vistas.add((d["name"], v.get("id")))
                h.append({"capa": 0, "sev": "ALTA", "que": f"dependencia vulnerable: {d['name']} {d.get('version', '')}",
                          "donde": donde, "prueba": v.get("id", ""),
                          "arreglo": f"actualizar a {', '.join(v.get('fix_versions', [])) or 'version corregida'}"})
    return h, notas


def main() -> int:
    ap = argparse.ArgumentParser(description="Auditoria de seguridad de solo lectura con pruebas")
    ap.add_argument("carpeta")
    ap.add_argument("--salida", default="")
    args = ap.parse_args()
    carpeta = Path(args.carpeta).resolve()
    if not carpeta.is_dir():
        print(f"[AUDITORIA] No existe {carpeta}")
        return 2
    revisados = sum(1 for _ in archivos(carpeta))
    hallazgos = buscar_patrones(carpeta) + revisar_estructura(carpeta)
    deps, notas = dependencias(carpeta)
    hallazgos += deps
    orden = {"CRITICA": 0, "ALTA": 1, "MEDIA": 2}
    hallazgos.sort(key=lambda x: (orden.get(x["sev"], 3), x["capa"], x["donde"]))
    altos = sum(h["sev"] in ("CRITICA", "ALTA") for h in hallazgos)
    L = [f"# Auditoria de seguridad (automatica) · {carpeta.name} · {datetime.now():%Y-%m-%d %H:%M}", "",
         f"Archivos revisados: {revisados} · Hallazgos: {len(hallazgos)} ({altos} altos/criticos)", ""]
    L += ["## Que se reviso", f"- Codigo: {revisados} archivos con {len(REGLAS) + len(N2)} reglas de linea en 6 capas "
          f"(la 6 es Nivel 2) + chequeos de archivo ({', '.join(N2_ARCHIVO)})",
          *[f"- {r}" for r in REVISADO], ""]
    # 02/12: la linea fija siempre sale, haya o no notas (un regex no ve logica de negocio)
    L += ["## Lo que NO se pudo revisar (no cuenta como limpio)", *[f"- {n}" for n in notas], f"- {NO_REVISADO_FIJO}", ""]
    L += ["## Hallazgos", "", "| # | Sev | Capa | Que | Donde | Prueba | Arreglo |", "|---|---|---|---|---|---|---|"]
    for i, h in enumerate(hallazgos, 1):
        prueba = h["prueba"].replace("|", "\\|")
        L.append(f"| {i} | {h['sev']} | {NOMBRES_CAPA[h['capa']]} | {h['que']} | `{h['donde']}` | `{prueba}` | {h['arreglo']} |")
    L += ["", "Esto es la base automatica. La revision de Nova parte de aqui (logica de negocio, IDOR, flujos) y cada "
          "hallazgo nuevo tambien va con archivo:linea y su prueba. Un patron puede ser falso positivo: se confirma o "
          "descarta LEYENDO esa linea, nunca sin mirarla."]
    salida = Path(args.salida) if args.salida else carpeta / "nova_auditoria" / f"auditoria_{datetime.now():%Y%m%d_%H%M}.md"
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"[AUDITORIA] {revisados} archivos · {len(hallazgos)} hallazgos ({altos} altos/criticos) · "
          f"sin revisar: {len(notas)} · informe: {salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
