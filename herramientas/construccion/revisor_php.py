"""revisor_php.py - reglas de PHP y Laravel para revisor_construccion.py (17/12/2026, solo libreria estandar).

Se usa como mixin: `class Revision(ReglasPHP)`. Cada metodo `r_php_*` usa lo que ya tiene Revision (archivos, leer, add,
ign, nombre). Fuente de los patrones: investigaciones/laravel_php_seguridad_2026-12-17.md (seccion 5) y el encargo.

Excluye siempre vendor/, node_modules/, storage/, bootstrap/cache/, tests (carpeta tests/, *Test.php) y .env.example.
Los comentarios se ignoran. Una excepcion se escribe como en el resto del revisor (.revisor_excepciones, con motivo).

Reglas nuevas (las demas son las que ya existian y se reutilizan: DEBUG_ACTIVO, SQL_CONCATENADO, IDOR_SIN_PROPIETARIO,
LOGIN_SIN_LIMITE, XFF_COMODIN, CORS_CREDENCIALES, CORS_ABIERTO, HASH_DEBIL, COOKIE_SIN_FLAGS, LOCKFILE):
  APP_KEY_EN_REPO, BLADE_SIN_ESCAPAR, ASIGNACION_MASIVA, RUTA_ESCRITURA_SIN_AUTH, PHP_EJECUCION_PELIGROSA,
  PHP_ENTRADA_DIRECTA, SUBIDA_PHP_INSEGURA, PHP_TLS_DESACTIVADO, PHP_ARCHIVO_EXPUESTO, FRAMEWORK_SIN_SOPORTE.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REGLAS_PHP = {
    "APP_KEY_EN_REPO": "Laravel: APP_KEY real en un .env (o config/app.php) que viaja con el repo: con ella se descifran cookies y se llega a RCE",
    "BLADE_SIN_ESCAPAR": "Blade con {!! $variable !!} (sin escapar): XSS si el valor viene del usuario",
    "ASIGNACION_MASIVA": "Laravel: $guarded = [] o create/update/fill con $request->all() en un modelo sin $fillable (mass assignment)",
    "RUTA_ESCRITURA_SIN_AUTH": "Laravel: ruta post/put/patch/delete/resource sin middleware auth ni policy",
    "PHP_EJECUCION_PELIGROSA": "PHP: unserialize, eval, exec, shell_exec, system, passthru, proc_open, popen o include/require con variable",
    "PHP_ENTRADA_DIRECTA": "PHP: extract() o echo de $_GET/$_POST/$_REQUEST sin escapar",
    "SUBIDA_PHP_INSEGURA": "Laravel/PHP: subida guardada en public/ (o disco public) o validada solo como 'file'/'image' sin mimes",
    "PHP_TLS_DESACTIVADO": "PHP: verificacion TLS desactivada (withoutVerifying, CURLOPT_SSL_VERIFYPEER false, 'verify' => false)",
    "PHP_ARCHIVO_EXPUESTO": "Archivo peligroso dentro de public/ (.env, eval-stdin.php, phpinfo.php, volcados .sql, copias .bak)",
    "FRAMEWORK_SIN_SOPORTE": "composer.json pide un Laravel que ya no recibe parches de seguridad",
    "JWT_INSEGURO": "JWT: decode sin algoritmo fijado, alg none o mezcla HS/RS (confusion de algoritmo), secreto escrito en el codigo o en un .env que viaja, o secreto corto",
    "RUTA_API_SIN_THROTTLE": "Ruta de API o de polling (chat, mensajes, notificaciones) sin throttle: un cliente puede saturar el servidor y MariaDB",
}

DIRS_FUERA = ("vendor/", "node_modules/", "storage/", "bootstrap/cache/")
ENV_PRODUCCION = {".env.production", ".env.prod", ".env.staging"}
ENV_PRUEBAS = {".env.testing", ".env.dusk.local", ".env.ci"}

RX_RAW = re.compile(r"(?:DB::(?:raw|select|statement|unprepared|insert|update|delete)|(?:->|::)(?:whereRaw|orWhereRaw|selectRaw|orderByRaw|groupByRaw|"
                    r"havingRaw|orHavingRaw|fromRaw|joinRaw))\s*\(")
RX_PELIGRO = re.compile(r"(?<![\w>:$\\@])(unserialize|eval|exec|shell_exec|system|passthru|proc_open|popen)\s*\(")
RX_INCLUDE = re.compile(r"(?<![\w>:$@])(include|require)(_once)?\b\s*\(?\s*\$")
RX_REQ_ALL = re.compile(r"\$request->(?:all|input|post|toArray)\(\s*\)|\brequest\(\)->(?:all|input|post|toArray)\(\s*\)|\bRequest::(?:all|input)\(\s*\)")
RX_PROPIETARIO = re.compile(
    r"authorize\(|authorizeResource|Gate::|->can\(|->cannot\(|Policy|abort_if\(|abort_unless\(|abort\(\s*40[34]|Auth::id|auth\(\)->id|->user\(\)->|"
    r"Auth::user\(\)->|auth\(\)->user|user_id|owner|propietari|whereBelongsTo|\$request->user\(\)|"
    r"(?:verificar|comprobar|exigir|ensure|assert|check)\w*(?:Propiet|Owner|Pertenen|Duen|Access|Acceso)", re.I)
RX_CTRL_AUTORIZA = re.compile(r"authorizeResource|\$this->authorize\(|Gate::|->can\(|middleware\(\s*\[?\s*['\"](?:auth|can:)|"
                              r"new\s+Middleware\(\s*['\"](?:auth|can:)|#\[Middleware\(\s*['\"](?:auth|can:)|HasMiddleware")
RX_RUTA_EXENTA = re.compile(r"(?i)login|register|logout|password|forgot|reset|webhook|verif|callback|csrf|broadcasting|oauth|/up\b|signin|signup")
RX_AUTH_MW = re.compile(r"(?i)\bauth\b|auth:|can:|sanctum|passport|\bverified\b|signed|role:|permission:")
RX_ESTADO_HTTP = re.compile(r"Route::(post|put|patch|delete|resource|apiResource|match|any)\s*\(")
RX_LIMITE_APP = re.compile(r"RateLimiter::(?:tooManyAttempts|attempt|hit)|ThrottlesLogins|ensureIsNotRateLimited|throttleKey")


# ----------------------------------------------------------------------------------- utilidades de texto PHP
def _en_blanco(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group())


def limpiar_php(txt: str) -> str:
    """Quita comentarios (/* */, // y # al inicio de linea, {{-- --}}) conservando saltos de linea y posiciones."""
    txt = re.sub(r"/\*.*?\*/", _en_blanco, txt, flags=re.S)
    txt = re.sub(r"\{\{--.*?--\}\}", _en_blanco, txt, flags=re.S)
    txt = re.sub(r"(?m)^[ \t]*//.*$", _en_blanco, txt)
    txt = re.sub(r"(?m)^[ \t]*#(?!\[).*$", _en_blanco, txt)
    return txt


def _cierre(txt: str, abre: int) -> int:
    """Posicion del cierre que corresponde a txt[abre] ( ( [ { ), respetando comillas. -1 si no cierra."""
    par = {"(": ")", "[": "]", "{": "}"}
    pila = [par[txt[abre]]]
    i, n, comilla = abre + 1, len(txt), ""
    while i < n:
        c = txt[i]
        if comilla:
            if c == "\\":
                i += 1
            elif c == comilla:
                comilla = ""
        elif c in "'\"":
            comilla = c
        elif c in par:
            pila.append(par[c])
        elif c == pila[-1]:
            pila.pop()
            if not pila:
                return i
        i += 1
    return -1


def _primer_arg(args: str) -> str:
    prof, comilla = 0, ""
    i = 0
    while i < len(args):
        c = args[i]
        if comilla:
            if c == "\\":
                i += 1
            elif c == comilla:
                comilla = ""
        elif c in "'\"":
            comilla = c
        elif c in "([{":
            prof += 1
        elif c in ")]}":
            prof -= 1
        elif c == "," and prof == 0:
            return args[:i]
        i += 1
    return args


def _sin_literales_simples(a: str) -> str:
    """Vacia el contenido de los textos entre comillas simples (que no interpolan) y deja el resto, incluidos los textos entre comillas dobles."""
    return re.sub(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'", lambda m: m.group() if m.group()[0] == '"' else "''", a)


def _fin_sentencia(txt: str, ini: int) -> int:
    """Posicion del ';' que termina la sentencia que empieza en ini (a profundidad 0)."""
    prof, comilla = 0, ""
    i, n = ini, len(txt)
    while i < n:
        c = txt[i]
        if comilla:
            if c == "\\":
                i += 1
            elif c == comilla:
                comilla = ""
        elif c in "'\"":
            comilla = c
        elif c in "([{":
            prof += 1
        elif c in ")]}":
            prof -= 1
        elif c == ";" and prof <= 0:
            return i
        i += 1
    return n


def _linea(txt: str, pos: int) -> int:
    return txt.count("\n", 0, pos) + 1


class ReglasPHP:
    """Mixin de Revision."""

    # ---- ficheros
    def _php_fuera(self, rel: str) -> bool:
        r = rel.lower()
        if r.startswith(DIRS_FUERA) or "/vendor/" in r or "/node_modules/" in r:
            return True
        partes = r.split("/")
        nombre = partes[-1]
        return (any(p in ("tests", "test", "__tests__") for p in partes[:-1]) or nombre.startswith("test_")
                or rel.endswith(("Test.php", "TestCase.php")))

    def _php_ficheros(self, blade: bool = True) -> list[str]:
        return [r for r in self.archivos if r.lower().endswith(".php") and not self._php_fuera(r)
                and (blade or not r.lower().endswith(".blade.php"))]

    def _php_limpio(self, rel: str) -> str:
        if not hasattr(self, "_php_cache"):
            self._php_cache: dict[str, str] = {}
        if rel not in self._php_cache:
            self._php_cache[rel] = limpiar_php(self.leer(rel))
        return self._php_cache[rel]

    def _envs(self) -> list[str]:
        out = []
        for rel in self.archivos:
            n = self.nombre(rel).lower()
            if (n == ".env" or n.startswith(".env.")) and n not in {".env.example", ".env.sample", ".env.template", ".env.dist"} \
                    and not n.endswith(".example") and n not in ENV_PRUEBAS and not self._php_fuera(rel):
                out.append(rel)
        return out

    def _env_viaja(self, rel: str) -> bool:
        """El .env sube al repo (no esta ignorado) o es de produccion/staging por su nombre."""
        return self.nombre(rel).lower() in ENV_PRODUCCION or not self.ign.ignorado(rel)

    def _hay_php(self) -> bool:
        return bool(self._php_ficheros()) or any(self.nombre(r) == "composer.json" for r in self.archivos)

    # ---- entrada
    def r_php(self):
        self._php_env()
        self._php_config()
        self._php_sql()
        self._php_blade()
        self._php_masiva()
        self._php_rutas()
        self._php_idor()
        self._php_peligro()
        self._php_subidas()
        self._php_varios()
        self._php_jwt()
        self._php_throttle()
        self._php_composer()
        self._php_expuestos()

    # ---- .env y config
    RX_ENV_LINEA = re.compile(r"^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$")

    def _php_env(self):
        for rel in self._envs():
            viaja = self._env_viaja(rel)
            for ln, linea in self.lineas(rel):
                if linea.lstrip().startswith("#"):
                    continue
                m = self.RX_ENV_LINEA.match(linea)
                if not m:
                    continue
                k, v = m.group(1), m.group(2).strip("'\"")
                if k == "APP_DEBUG" and v.lower() in ("true", "1", "on", "yes"):
                    if viaja:
                        self.add("DEBUG_ACTIVO", "BLOQUEA", rel, ln,
                                 "APP_DEBUG=true en un .env que viaja con el repo o es de produccion: Laravel (Ignition) ensena trazas y variables; "
                                 "poner APP_DEBUG=false")
                    else:
                        self.add("DEBUG_ACTIVO", "NOTA", rel, ln, "APP_DEBUG=true en tu .env local (ignorado por git): nunca en produccion")
                elif k == "APP_KEY" and viaja and self._app_key_real(v):
                    self.add("APP_KEY_EN_REPO", "BLOQUEA", rel, ln,
                             "APP_KEY real en un archivo que viaja con el repo (valor oculto): quien la tiene descifra cookies y sesiones y llega a RCE; "
                             "rotarla (php artisan key:generate) y sacar el .env del repo")
                elif k in ("JWT_SECRET", "JWT_KEY", "JWT_PRIVATE_KEY") and v and not re.fullmatch(r"(?i)(<.*>|your[_-].*|change.?me|x{3,}|\*+)", v):
                    if viaja:
                        self.add("JWT_INSEGURO", "BLOQUEA", rel, ln, f"{k} con valor en un .env que viaja con el repo (valor oculto): quien lo tiene firma tokens como cualquiera; sacarlo del repo y rotarlo")
                    elif len(v) < 32 and not v.startswith("-----"):
                        self.add("JWT_INSEGURO", "AVISA", rel, ln, f"{k} de {len(v)} caracteres: usar 32 o mas aleatorios (php artisan jwt:secret / random_bytes(48))")
                elif k in ("SESSION_SECURE_COOKIE", "SESSION_HTTP_ONLY") and viaja and v.lower() in ("false", "0", "off"):
                    self.add("COOKIE_SIN_FLAGS", "AVISA", rel, ln, f"{k}=false: la cookie de sesion viaja sin proteccion")

    @staticmethod
    def _app_key_real(v: str) -> bool:
        if v.lower().startswith("base64:"):
            cuerpo = v[7:]
            return len(cuerpo) >= 40 and len(set(cuerpo)) >= 12 and bool(re.fullmatch(r"[A-Za-z0-9+/=]+", cuerpo))
        return len(v) == 32 and len(set(v)) >= 12 and bool(re.fullmatch(r"[A-Za-z0-9]+", v))

    def _php_config(self):
        for rel in self._php_ficheros(blade=False):
            if not rel.lower().startswith("config/") and "/config/" not in rel.lower():
                continue
            txt = self._php_limpio(rel)
            nombre = self.nombre(rel).lower()
            if nombre == "app.php":
                for m in re.finditer(r"['\"]debug['\"]\s*=>\s*(?:\(bool\)\s*)?(?:env\(\s*['\"]APP_DEBUG['\"]\s*,\s*true\s*\)|true\b)", txt):
                    self.add("DEBUG_ACTIVO", "BLOQUEA", rel, _linea(txt, m.start()),
                             "config/app.php deja debug en true por defecto: si falta APP_DEBUG en el servidor, produccion arranca con trazas; poner false")
                for m in re.finditer(r"['\"]key['\"]\s*=>\s*['\"]([^'\"]+)['\"]", txt):
                    if self._app_key_real(m.group(1)):
                        self.add("APP_KEY_EN_REPO", "BLOQUEA", rel, _linea(txt, m.start()),
                                 "APP_KEY escrita en config/app.php (valor oculto): debe leerse de env('APP_KEY')")
            elif nombre == "cors.php":
                comodin = re.search(r"['\"]allowed_origins['\"]\s*=>\s*\[\s*['\"]\*['\"]\s*\]", txt)
                cred = re.search(r"['\"]supports_credentials['\"]\s*=>\s*true\b", txt)
                if comodin and cred:
                    self.add("CORS_CREDENCIALES", "BLOQUEA", rel, _linea(txt, comodin.start()),
                             "CORS con origen '*' y supports_credentials=true: cualquier web puede usar la sesion del usuario; listar origenes concretos")
                elif comodin:
                    self.add("CORS_ABIERTO", "NOTA", rel, _linea(txt, comodin.start()), "CORS abierto a cualquier origen ('*'), sin credenciales: aceptable solo en API publica")
            elif nombre == "session.php":
                for m in re.finditer(r"['\"](http_only|secure)['\"]\s*=>\s*false\b", txt):
                    self.add("COOKIE_SIN_FLAGS", "AVISA", rel, _linea(txt, m.start()), f"config/session.php deja '{m.group(1)}' => false")

    # ---- SQL
    RX_PDO = re.compile(r"(?:->(?:query|exec|prepare)|\bmysqli_query|\bpg_query)\s*\(\s*(?:\"[^\"]*\$|'[^']*'\s*\.\s*\$|\"[^\"]*\"\s*\.\s*\$)")

    def _php_sql(self):
        for rel in self._php_ficheros(blade=False):
            txt = self._php_limpio(rel)
            for m in RX_RAW.finditer(txt):
                abre = m.end() - 1
                fin = _cierre(txt, abre)
                if fin < 0:
                    continue
                a = _sin_literales_simples(_primer_arg(txt[abre + 1:fin]))
                if "$" not in a:
                    continue
                solo_var = re.fullmatch(r"\s*\$\w+\s*", a) is not None
                self.add("SQL_CONCATENADO", "AVISA" if solo_var else "BLOQUEA", rel, _linea(txt, m.start()),
                         ("SQL en una variable pasada a " if solo_var else "SQL con variables dentro del texto en ") + m.group().strip("( ")
                         + ": usar bindings ('campo = ?', [$valor]); comprueba de donde sale la variable")
            for m in self.RX_PDO.finditer(txt):
                self.add("SQL_CONCATENADO", "AVISA", rel, _linea(txt, m.start()),
                         "consulta PDO/mysqli armada con variables: usar prepare() y execute([...])")

    # ---- Blade
    RX_BLADE = re.compile(r"\{!!\s*(.+?)\s*!!\}", re.S)
    RX_BLADE_SEGURO = re.compile(r"^(?:e\(|clean\(|Purifier::|htmlspecialchars\(|strip_tags\(|json_encode\(|\$slot\b|\$attributes\b|\$errors\b|"
                                 r"\$\w+->(?:links|render|toHtml)\()|(?:->(?:links|render|toHtml)\(\s*\)\s*$)|Str::of\(.*\)->sanitizeHtml")

    def _php_blade(self):
        for rel in self._php_ficheros():
            if not rel.lower().endswith(".blade.php"):
                continue
            txt = self._php_limpio(rel)
            for m in self.RX_BLADE.finditer(txt):
                cuerpo = m.group(1)
                if "$" not in cuerpo or self.RX_BLADE_SEGURO.search(cuerpo.strip()):
                    continue
                self.add("BLADE_SIN_ESCAPAR", "AVISA", rel, _linea(txt, m.start()),
                         "{!! " + cuerpo[:40] + " !!} sin escapar: si el valor viene del usuario es XSS; usar {{ }} o pasarlo por un sanitizador (e(), Purifier)")

    # ---- asignacion masiva
    RX_CLASE_MODELO = re.compile(r"\bclass\s+(\w+)\s+extends\s+(\w+)")
    RX_PROTEGIDO = re.compile(r"\$fillable\s*=\s*\[\s*['\"]|#\[Fillable\b|\$guarded\s*=\s*\[\s*['\"]|#\[Guarded\(\s*\[\s*['\"]")
    RX_MASIVA_ESTATICA = re.compile(r"\b([A-Z]\w*)::(create|forceCreate|firstOrCreate|updateOrCreate|make|upsert)\s*\(")
    RX_MASIVA_INST = re.compile(r"->(fill|update|forceFill|create|forceCreate|updateOrCreate)\s*\(")

    def _modelos(self) -> dict[str, bool]:
        """nombre de clase -> ¿protegido por $fillable / $guarded no vacio?"""
        if not hasattr(self, "_mod_cache"):
            mods: dict[str, bool] = {}
            for rel in self._php_ficheros(blade=False):
                txt = self._php_limpio(rel)
                en_modelos = "/models/" in "/" + rel.lower()
                for m in self.RX_CLASE_MODELO.finditer(txt):
                    if en_modelos or m.group(2) in ("Model", "Authenticatable", "Pivot", "MorphPivot"):
                        mods[m.group(1)] = bool(self.RX_PROTEGIDO.search(txt))
            self._mod_cache = mods
        return self._mod_cache

    def _php_masiva(self):
        modelos = self._modelos()
        for rel in self._php_ficheros(blade=False):
            txt = self._php_limpio(rel)
            for m in re.finditer(r"\$guarded\s*=\s*\[\s*\]|#\[Unguarded\]", txt):
                self.add("ASIGNACION_MASIVA", "BLOQUEA", rel, _linea(txt, m.start()),
                         "$guarded = [] deja TODOS los campos asignables en masa (is_admin, role...): declarar $fillable con los campos permitidos")
            for rx, estatica in ((self.RX_MASIVA_ESTATICA, True), (self.RX_MASIVA_INST, False)):
                for m in rx.finditer(txt):
                    abre = m.end() - 1
                    fin = _cierre(txt, abre)
                    if fin < 0 or not RX_REQ_ALL.search(txt[abre:fin + 1]):
                        continue
                    forzado = m.group(2 if estatica else 1).startswith("force")
                    clase = m.group(1) if estatica else ""
                    ln = _linea(txt, m.start())
                    if forzado:
                        self.add("ASIGNACION_MASIVA", "BLOQUEA", rel, ln, f"{m.group().strip('( ')} con $request->all() ignora $fillable: usar $request->validated()")
                    elif estatica and clase in modelos and not modelos[clase]:
                        self.add("ASIGNACION_MASIVA", "BLOQUEA", rel, ln,
                                 f"{clase} no declara $fillable y recibe $request->all(): el cliente elige que campos se escriben")
                    elif not (estatica and clase in modelos):
                        self.add("ASIGNACION_MASIVA", "AVISA", rel, ln,
                                 "$request->all() pasado a un modelo: comprueba que tiene $fillable y mejor usar $request->validated()")

    # ---- rutas
    def _controladores(self) -> dict[str, str]:
        if not hasattr(self, "_ctrl_cache"):
            d: dict[str, str] = {}
            for rel in self._php_ficheros(blade=False):
                if "/controllers/" in "/" + rel.lower():
                    d[Path(rel).stem] = self._php_limpio(rel)
            self._ctrl_cache = d
        return self._ctrl_cache

    def _rangos_grupo(self, txt: str) -> list[tuple[int, int, str]]:
        """Rangos (ini, fin, cadena) del cuerpo de cada ->group(function ... { }) con el texto de su cadena de middleware."""
        out = []
        for m in re.finditer(r"->group\s*\(|Route::group\s*\(", txt):
            ini = max(txt.rfind(";", 0, m.start()), txt.rfind("}", 0, m.start()), txt.rfind("{", 0, m.start())) + 1
            cadena = txt[ini:m.end()]
            abre_p = m.end() - 1
            fin_p = _cierre(txt, abre_p)
            if fin_p < 0:
                continue
            args = txt[abre_p:fin_p + 1]
            if m.group().startswith("Route::group"):
                cadena += " " + _primer_arg(args[1:])
            llave = txt.find("{", abre_p, fin_p)
            if llave < 0:
                continue
            cierre = _cierre(txt, llave)
            if cierre > 0:
                out.append((llave, cierre, cadena))
        return out

    def _mw_de(self, sentencia: str) -> str:
        out = []
        for m in re.finditer(r"middleware\s*\(", sentencia):
            fin = _cierre(sentencia, m.end() - 1)
            if fin > 0:
                out.append(sentencia[m.end():fin])
        return " ".join(out)

    def _controlador_de(self, sentencia: str) -> str | None:
        m = re.search(r"\b(\w+Controller)::class|['\"](?:[\w\\]*\\)?(\w+Controller)(?:@\w+)?['\"]", sentencia)
        return (m.group(1) or m.group(2)) if m else None

    def _php_rutas(self):
        ctrls = self._controladores()
        proyecto_limita = any(RX_LIMITE_APP.search(t) for t in ctrls.values()) or any(
            RX_LIMITE_APP.search(self._php_limpio(r)) for r in self._php_ficheros(blade=False) if r.lower().startswith(("app/", "bootstrap/")))
        for rel in self._php_ficheros(blade=False):
            if not rel.lower().startswith("routes/") or self.nombre(rel).lower() in ("console.php", "channels.php"):
                continue
            txt = self._php_limpio(rel)
            grupos = self._rangos_grupo(txt)
            for m in RX_ESTADO_HTTP.finditer(txt):
                metodo = m.group(1)
                fin = _fin_sentencia(txt, m.start())
                sent = txt[m.start():fin]
                en_grupos = [g for g in grupos if g[0] < m.start() < g[1]]
                cadena_grupos = " ".join(g[2] for g in en_grupos)
                mw = self._mw_de(sent) + " " + self._mw_de(cadena_grupos)
                ruta = re.search(r"\(\s*['\"]([^'\"]*)['\"]", sent)
                ruta = ruta.group(1) if ruta else ""
                ln = _linea(txt, m.start())
                # --- login / registro sin limite
                if metodo == "post" and re.search(r"(?i)login|register|forgot-password|password/email|sign-?in|sign-?up", ruta):
                    if not re.search(r"throttle", sent + " " + cadena_grupos) and not proyecto_limita:
                        self.add("LOGIN_SIN_LIMITE", "AVISA", rel, ln,
                                 f"ruta POST {ruta or '(login/registro)'} sin ->middleware('throttle:...') ni RateLimiter: fuerza bruta de contrasenas y spam de cuentas")
                # --- escritura sin auth
                if RX_RUTA_EXENTA.search(ruta) and metodo not in ("resource", "apiResource"):
                    continue
                if RX_AUTH_MW.search(mw) or re.search(r"->can\(", sent):
                    continue
                ctrl = self._controlador_de(sent)
                cuerpo = ctrls.get(ctrl or "", "")
                autoriza_ctrl = bool(cuerpo and RX_CTRL_AUTORIZA.search(cuerpo))
                if autoriza_ctrl:
                    continue
                self.add("RUTA_ESCRITURA_SIN_AUTH", "AVISA", rel, ln,
                         f"Route::{metodo}('{ruta}') sin middleware auth ni policy (ni en la ruta, ni en su grupo, ni en el controlador): "
                         "cualquiera puede escribir; ->middleware('auth') o authorize()")
                if metodo in ("resource", "apiResource") and cuerpo and not RX_PROPIETARIO.search(cuerpo):
                    self.add("IDOR_SIN_PROPIETARIO", "AVISA", rel, ln,
                             f"Route::{metodo}('{ruta}'): {ctrl} no usa authorize()/policy en ningun sitio: cualquier usuario puede tocar el registro de otro (IDOR)")

    # ---- IDOR en controladores
    RX_FIND_ID = re.compile(r"(?:::|->)(?:find|findOrFail|sole|firstOrFail)\s*\(\s*(?:\$id\b|\$\w+Id\b|\$request->(?:input\(\s*['\"]\w*id['\"]\s*\)|\w*id\b))", re.I)
    RX_METODO = re.compile(r"function\s+(\w+)\s*\(([^)]*)\)\s*(?::\s*[\w\\?|]+\s*)?\{")

    def _form_request_autoriza(self, tipo: str) -> bool:
        cuerpo = self._controladores_o_requests().get(tipo)
        if not cuerpo:
            return False
        m = re.search(r"function\s+authorize\s*\([^)]*\)[^{]*\{", cuerpo)
        if not m:
            return False
        fin = _cierre(cuerpo, m.end() - 1)
        interior = cuerpo[m.end():fin].strip()
        return not re.fullmatch(r"return\s+true\s*;", interior)

    def _controladores_o_requests(self) -> dict[str, str]:
        if not hasattr(self, "_req_cache"):
            d = {}
            for rel in self._php_ficheros(blade=False):
                if "/requests/" in "/" + rel.lower():
                    d[Path(rel).stem] = self._php_limpio(rel)
            self._req_cache = d
        return self._req_cache

    def _php_idor(self):
        for rel in self._php_ficheros(blade=False):
            if "/controllers/" not in "/" + rel.lower():
                continue
            txt = self._php_limpio(rel)
            if re.search(r"authorizeResource|HasMiddleware|middleware\(\s*\[?\s*['\"]can:", txt):
                continue
            for m in self.RX_METODO.finditer(txt):
                llave = m.end() - 1
                cierre = _cierre(txt, llave)
                if cierre < 0:
                    continue
                cuerpo = txt[llave:cierre]
                firma = m.group(2)
                if RX_PROPIETARIO.search(cuerpo):
                    continue
                f = self.RX_FIND_ID.search(cuerpo)
                if f:
                    self.add("IDOR_SIN_PROPIETARIO", "AVISA", rel, _linea(txt, llave + f.start()),
                             f"{m.group(1)}(): busca por id y no comprueba el propietario (sin authorize/policy/where user_id): IDOR; "
                             "usar $this->authorize('view', $x) o $request->user()->cosas()->findOrFail($id)")
                    continue
                if m.group(1) in ("show", "edit", "update", "destroy", "delete"):
                    modelo = re.search(r"(?<![\w\\])([A-Z]\w*)\s+\$\w+", firma)
                    peticiones = re.findall(r"([A-Z]\w*Request)\s+\$\w+", firma)
                    if modelo and not modelo.group(1).endswith("Request") and not any(self._form_request_autoriza(p) for p in peticiones):
                        self.add("IDOR_SIN_PROPIETARIO", "AVISA", rel, _linea(txt, m.start()),
                                 f"{m.group(1)}({modelo.group(1)} $...) usa route-model binding y no hay authorize()/policy ni FormRequest que autorice: "
                                 "cualquier usuario autenticado accede al registro de otro")

    # ---- ejecucion peligrosa, entrada directa, TLS, hash
    def _php_peligro(self):
        for rel in self._php_ficheros():
            txt = self._php_limpio(rel)
            for ln, linea in enumerate(txt.splitlines(), 1):
                for m in RX_PELIGRO.finditer(linea):
                    if re.search(r"function\s+" + m.group(1), linea) or (m.group(1) == "unserialize" and re.search(r"allowed_classes['\"]?\s*=>\s*false", linea)):
                        continue
                    self.add("PHP_EJECUCION_PELIGROSA", "BLOQUEA", rel, ln,
                             f"{m.group(1)}(): ejecucion de codigo/comandos o deserializacion; "
                             + ("usar json_decode($x, true)" if m.group(1) == "unserialize" else "evitarlo o pasar solo valores fijos validados"))
                if RX_INCLUDE.search(linea):
                    self.add("PHP_EJECUCION_PELIGROSA", "BLOQUEA", rel, ln, "include/require con una variable: si llega del usuario se ejecuta codigo ajeno; usar view() o una lista fija")
                if re.search(r"\bextract\s*\(\s*\$_(?:GET|POST|REQUEST|COOKIE)|\b(?:echo|print)\s+\$_(?:GET|POST|REQUEST|COOKIE)|<\?=\s*\$_(?:GET|POST|REQUEST|COOKIE)", linea):
                    self.add("PHP_ENTRADA_DIRECTA", "BLOQUEA", rel, ln, "dato de $_GET/$_POST/$_REQUEST usado sin validar ni escapar (extract o echo): XSS / variables pisadas; usar e() o validate()")
                if re.search(r"(?i)\b(?:md5|sha1)\s*\([^)\n]*(?:pass|pwd|clave|contrasena)", linea):
                    self.add("HASH_DEBIL", "BLOQUEA", rel, ln, "md5/sha1 aplicado a una contrasena: usar Hash::make() (bcrypt/argon2)")
                if re.search(r"withoutVerifying\s*\(|CURLOPT_SSL_VERIFY(?:PEER|HOST)['\"]?\s*,?\s*=?>?\s*(?:false|0)\b|['\"]verify['\"]\s*=>\s*false", linea):
                    self.add("PHP_TLS_DESACTIVADO", "AVISA", rel, ln, "verificacion TLS desactivada: un intermediario puede suplantar al servidor; quitarlo")

    # ---- subidas
    RX_VALIDA = re.compile(r"['\"][\w.*-]+['\"]\s*=>\s*(\[[^\]]*\]|['\"][^'\"\n]*['\"])")

    def _php_subidas(self):
        for rel in self._php_ficheros(blade=False):
            txt = self._php_limpio(rel)
            bajo = rel.lower()
            for m in re.finditer(r"->(?:store|storeAs|storePublicly|storePubliclyAs|putFile|putFileAs)\s*\(", txt):
                fin = _cierre(txt, m.end() - 1)
                args = txt[m.end():fin] if fin > 0 else ""
                if re.search(r"['\"]public(?:/[^'\"]*)?['\"]", args) or "storePublicly" in m.group():
                    self.add("SUBIDA_PHP_INSEGURA", "AVISA", rel, _linea(txt, m.start()),
                             "archivo subido guardado en el disco 'public' (accesible por URL): guardarlo en storage privado y servirlo por una ruta con permisos")
            for m in re.finditer(r"->move\s*\(\s*(?:public_path|base_path\(\s*['\"]public|\$_SERVER\[['\"]DOCUMENT_ROOT)|\bmove_uploaded_file\s*\(|"
                                 r"Storage::disk\(\s*['\"]public['\"]\s*\)\s*->put", txt):
                self.add("SUBIDA_PHP_INSEGURA", "AVISA", rel, _linea(txt, m.start()),
                         "subida movida a public/ o con move_uploaded_file: si la extension es .php se ejecuta; guardar fuera del web root con nombre aleatorio")
            if not (bajo.startswith(("app/", "routes/")) or "/app/" in bajo):
                continue
            for m in self.RX_VALIDA.finditer(txt):
                reglas = re.findall(r"[A-Za-z_]+(?::[^|'\",\]]*)?", re.sub(r"^\[|\]$", "", m.group(1)).replace("|", ","))
                nombres = {r.split(":")[0].lower() for r in reglas}
                if nombres & {"file", "image"} and not nombres & {"mimes", "mimetypes", "extensions"}:
                    self.add("SUBIDA_PHP_INSEGURA", "AVISA", rel, _linea(txt, m.start()),
                             "validacion de archivo solo con 'file'/'image': anadir mimes:jpg,png (o mimetypes) y max:KB")

    # ---- JWT (17/12)
    RX_JWT_DECODE = re.compile(r"\bJWT::decode\s*\(")
    RX_JWT_LITERAL = re.compile(r"\bJWT::encode\s*\(|\bnew\s+Key\s*\(")

    def _php_jwt(self):
        for rel in self._php_ficheros(blade=False):
            txt = self._php_limpio(rel)
            if "JWT" not in txt and "jwt" not in rel.lower():
                continue
            for m in self.RX_JWT_DECODE.finditer(txt):
                fin = _cierre(txt, m.end() - 1)
                if fin < 0:
                    continue
                args = txt[m.end():fin]
                ln = _linea(txt, m.start())
                if not re.search(r"\bnew\s+Key\s*\(", args) and not re.search(r"\[[^\]]*['\"](?:HS|RS|ES|PS)\d+['\"]", args):
                    self.add("JWT_INSEGURO", "BLOQUEA", rel, ln,
                             "JWT::decode sin algoritmo fijado (ni new Key($clave, 'HS256') ni lista de algoritmos): el atacante elige el algoritmo; fijar uno solo")
                lista = re.search(r"\[([^\]]*)\]", args)
                if lista:
                    algs = re.findall(r"['\"]([A-Za-z0-9]+)['\"]", lista.group(1))
                    fam = {a[:2].upper() for a in algs if re.fullmatch(r"(?i)(HS|RS|ES|PS)\d+", a)}
                    if "HS" in fam and fam & {"RS", "ES", "PS"}:
                        self.add("JWT_INSEGURO", "BLOQUEA", rel, ln, "lista de algoritmos que mezcla HS con RS/ES/PS: confusion de algoritmo (la clave publica se usa como secreto HMAC); dejar solo uno")
            for m in re.finditer(r"['\"]alg['\"]\s*(?:=>|:)\s*['\"]none['\"]|['\"]none['\"]\s*(?:,|\])[^\n]*(?:JWT|alg)|(?:JWT|alg)[^\n]*['\"]none['\"]", txt, re.I):
                self.add("JWT_INSEGURO", "BLOQUEA", rel, _linea(txt, m.start()), "algoritmo 'none' en un JWT: tokens sin firma aceptados; quitarlo")
            for m in self.RX_JWT_LITERAL.finditer(txt):
                fin = _cierre(txt, m.end() - 1)
                args = _primer_arg(txt[m.end():fin]) if fin > 0 else ""
                if m.group().startswith("JWT::encode"):  # encode($payload, $clave, ...): la clave es el 2.o argumento
                    resto = txt[m.end():fin]
                    partes = resto.split(",")
                    args = partes[1] if len(partes) > 1 else ""
                lit = re.fullmatch(r"\s*['\"]([^'\"]{4,})['\"]\s*", args)
                if lit:
                    self.add("JWT_INSEGURO", "BLOQUEA", rel, _linea(txt, m.start()), "secreto de JWT escrito en el codigo (valor oculto): leerlo de config('jwt.secret') / env, 32 o mas caracteres aleatorios")
            for m in re.finditer(r"(?i)(?:\$\w*(?:jwt|secret)\w*|['\"]\w*(?:jwt|secret)\w*['\"]\s*=>)\s*=?\s*['\"]([^'\"\s]{6,})['\"]\s*[;,]", txt):
                self.add("JWT_INSEGURO", "BLOQUEA", rel, _linea(txt, m.start()), "secreto de JWT con valor fijo en el codigo (valor oculto): moverlo a .env y rotarlo")

    # ---- rutas de API y de polling sin throttle (17/12)
    RX_RUTA_ANY = re.compile(r"Route::(get|post|put|patch|delete|any|match|resource|apiResource)\s*\(")
    RX_RUTA_POLLING = re.compile(r"(?i)poll|mensaje|message|chat|notific|event|updates?|since|latest|ultimo|nuevos|stream")

    def _php_throttle(self):
        global_api = False
        for rel in self._php_ficheros(blade=False):
            t = self._php_limpio(rel)
            if rel.lower().startswith(("bootstrap/", "app/http/kernel", "app/providers")) and re.search(r"throttleApi\s*\(|['\"]throttle:api['\"]|ThrottleRequests", t):
                global_api = True
        if global_api:
            return
        for rel in self._php_ficheros(blade=False):
            low = rel.lower()
            if not low.startswith("routes/") or self.nombre(rel).lower() in ("console.php", "channels.php"):
                continue
            es_api = self.nombre(rel).lower() == "api.php"
            txt = self._php_limpio(rel)
            grupos = self._rangos_grupo(txt)
            for m in self.RX_RUTA_ANY.finditer(txt):
                sent = txt[m.start():_fin_sentencia(txt, m.start())]
                ruta = re.search(r"\(\s*['\"]([^'\"]*)['\"]", sent)
                ruta = ruta.group(1) if ruta else ""
                if not (es_api or self.RX_RUTA_POLLING.search(ruta)) or re.search(r"(?i)login|register|password|forgot", ruta):
                    continue  # login/registro ya los trata LOGIN_SIN_LIMITE
                cadena = " ".join(g[2] for g in grupos if g[0] < m.start() < g[1])
                if re.search(r"throttle", sent + " " + cadena):
                    continue
                self.add("RUTA_API_SIN_THROTTLE", "AVISA", rel, _linea(txt, m.start()),
                         f"Route::{m.group(1)}('{ruta}') sin ->middleware('throttle:...') ni throttleApi() global: "
                         "limitar por usuario (RateLimiter::for + throttle:nombre), sobre todo en polling cada 3-5 s")

    # ---- proxies, web root, composer
    def _php_varios(self):
        for rel in self._php_ficheros(blade=False):
            txt = self._php_limpio(rel)
            for m in re.finditer(r"trustProxies\s*\(\s*(?:at\s*:\s*)?['\"]\*['\"]|\$proxies\s*=\s*['\"]\*['\"]|['\"]proxies['\"]\s*=>\s*['\"]\*['\"]|"
                                 r"TrustProxies\w*::at\s*\(\s*['\"]\*['\"]", txt):
                self.add("XFF_COMODIN", "BLOQUEA", rel, _linea(txt, m.start()),
                         "TrustProxies con '*': se cree la X-Forwarded-For/Proto/Host de cualquiera (IP de auditoria y de rate limit falsificables); "
                         "poner la IP del proxy (127.0.0.1, IP del WAF/balanceador)")

    def _php_expuestos(self):
        for rel in self.archivos:
            partes = rel.lower().split("/")
            if "public" not in partes[:-1] or self._php_fuera(rel) or self.ign.ignorado(rel):
                continue
            n = partes[-1]
            if n in (".env", "eval-stdin.php", "phpinfo.php", "info.php", "adminer.php") or (n.startswith(".env.") and n not in (".env.example",)) \
                    or n.endswith((".sql", ".bak", ".old", ".orig", ".sqlite")):
                self.add("PHP_ARCHIVO_EXPUESTO", "BLOQUEA", rel, 1, f"{n} dentro de public/: se descarga o ejecuta desde internet; borrarlo (el document root debe ser /public sin extras)")

    def _php_composer(self):
        for rel in self.archivos:
            if self.nombre(rel) != "composer.json" or self._php_fuera(rel):
                continue
            carpeta = rel.rsplit("/", 1)[0] + "/" if "/" in rel else ""
            if (carpeta + "composer.lock") not in self.archivos:
                self.add("LOCKFILE", "AVISA", rel, 0, "composer.json sin composer.lock versionado: cada despliegue instala versiones distintas y composer audit no puede revisar nada")
            try:
                datos = json.loads(self.leer(rel).lstrip("﻿"))
            except ValueError:
                continue
            c = str((datos.get("require") or {}).get("laravel/framework", ""))
            mayores = [int(x) for x in re.findall(r"(?:^|[\^~>=<v|\s])(\d+)(?=[.\s|*]|$)", c)]
            if mayores and max(mayores) <= 11:
                self.add("FRAMEWORK_SIN_SOPORTE", "AVISA", rel, 0,
                         f"laravel/framework {c}: Laravel 11 y anteriores ya no reciben parches de seguridad (11 hasta 12/03/2026); subir a Laravel 12 o 13")
