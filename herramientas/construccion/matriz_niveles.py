"""Matriz de cobertura: puntos de los niveles 0-10 del pentest (nova_seguridad.py, dict NIVELES) frente a los
controles de la cadena de construccion segura.

Estados:
  CUBIERTO        lo comprueba una regla del revisor (columna "reglas"; el resultado sale en la tabla de cobertura).
  REVISION        no hay regla fiable: lo mira la revision cruzada (parte [M] del informe) o una herramienta externa.
  SOLO_ATACANDO   no se puede prevenir con certeza (logica de negocio, carreras, cadenas, fuzzing, staging...):
                  solo lo encuentra un ataque real.

"control" = punto de la checklist (construccion_segura_2026-12-13.md, [A]/[M]) o seccion del ESTANDAR.
Solo datos: sin dependencias.
"""
from __future__ import annotations

CUBIERTO, REVISION, SOLO = "CUBIERTO", "REVISION", "SOLO_ATACANDO"
ESTADOS = (CUBIERTO, REVISION, SOLO)

TITULOS = {
    0: "Tu y tu equipo", 1: "Higiene", 2: "Fallos clasicos", 3: "Logica y acceso", 4: "Ataque encadenado",
    5: "Destruccion y recuperacion", 6: "Caja blanca", 7: "Fuzzing y abuso de API", 8: "Infra y nube (config)",
    9: "Encadenado real en staging", 10: "Semana roja en staging",
}

# (punto, estado, (reglas del revisor,), control)
MATRIZ: dict[int, list[tuple[str, str, tuple[str, ...], str]]] = {
    0: [
        ("Cuentas del dueno con passkey", REVISION, (), "[M] fuera del repo; ESTANDAR 9"),
        ("Claves de API con limite de gasto y en el cofre", REVISION, (), "[M] 10, 11; ESTANDAR 2"),
        ("Navegador del agente separado del personal", REVISION, (), "[M] fuera del repo"),
        ("Sin tarjetas ni contrasenas en el navegador", REVISION, (), "[M] fuera del repo"),
        ("Extensiones del navegador inventariadas", REVISION, (), "[M] fuera del repo"),
    ],
    1: [
        ("Laravel/PHP: APP_KEY real en el repo, archivos peligrosos en public/ (.env, eval-stdin.php, volcados) y Laravel sin soporte", CUBIERTO, ("APP_KEY_EN_REPO", "PHP_ARCHIVO_EXPUESTO", "FRAMEWORK_SIN_SOPORTE"), "[A] nuevo (17/12); investigaciones/laravel_php_seguridad_2026-12-17.md; skill laravel-php"),
        ("Secretos en el codigo", CUBIERTO, ("SECRETO", "PREFIJO_PUBLICO", "ENV_SIN_IGNORAR", "SECRETO_DEBIL"), "[A] 7, 9, 12; ESTANDAR 2; SECRETO_DEBIL = SECRET_KEY / JWT_SECRET con valor fijo (ESTANDAR_ENDURECIMIENTO §10)"),
        ("Secretos en el historial de git", CUBIERTO, ("SECRETO_HISTORIAL",), "[A] 8; ESTANDAR 2"),
        ("Dependencias con CVE", CUBIERTO, ("DEPENDENCIAS",), "[A] 23, 25; ESTANDAR 5"),
        ("Cabeceras de seguridad", CUBIERTO, ("SIN_CABECERAS",), "[A] nuevo; ESTANDAR 4"),
        ("Modo debug apagado", CUBIERTO, ("DEBUG_ACTIVO",), "[A] nuevo; ESTANDAR 4"),
        ("SRI en los scripts de CDN", CUBIERTO, ("SRI_CDN",), "[A] nuevo; ESTANDAR 4"),
        ("Documentacion de la API (/docs, /redoc, /openapi.json) apagada en produccion", CUBIERTO, ("DOCS_EXPUESTOS",), "[A] nuevo (FastAPI sin docs_url/redoc_url/openapi_url=None y sub-apps montadas; no salta si dependen de una variable de entorno o un middleware responde 404); ESTANDAR_ENDURECIMIENTO §2"),
        ("Lockfile con versiones fijas", CUBIERTO, ("LOCKFILE",), "[A] 24; ESTANDAR 5"),
        ("Paquetes nuevos comprobados (existe, mantenedor, antiguedad)", REVISION, (), "[M] nuevo; ESTANDAR 5"),
        ("CI/CD: Actions fijadas por SHA y permisos minimos", CUBIERTO, ("ACTIONS_INSEGURAS",), "[A] nuevo; ESTANDAR 9"),
        ("CI/CD: instalar con --ignore-scripts", REVISION, (), "[M] nuevo; ESTANDAR 5"),
    ],
    2: [
        ("Laravel/PHP: ejecucion de codigo (eval, exec, unserialize, include con variable), entrada sin escapar, Blade {!! !!}, TLS apagado", CUBIERTO, ("PHP_EJECUCION_PELIGROSA", "PHP_ENTRADA_DIRECTA", "BLADE_SIN_ESCAPAR", "PHP_TLS_DESACTIVADO", "SEMGREP_PHP_DESERIALIZACION", "SEMGREP_PHP_SQL"), "[A] nuevo (17/12); los SEMGREP_PHP_* siguen el dato de la peticion hasta el sumidero (solo con Semgrep)"),
        ("Inyeccion SQL", CUBIERTO, ("SQL_CONCATENADO",), "[A] 22 parcial (solo SQL armado con texto); ESTANDAR 4"),
        ("Inyeccion de comandos", REVISION, (), "[M] 21; ESTANDAR 4; ayuda DESERIALIZACION_INSEGURA (shell=True, os.system, exec; fila de deserializacion); ESTANDAR_ENDURECIMIENTO §9"),
        ("XSS", REVISION, (), "[M] 21; ESTANDAR 4"),
        ("Path traversal", REVISION, (), "[M] 21; ESTANDAR 4; ayudan SUBIDA_SIN_LIMITE (nombre del cliente) y SEMGREP_RUTA_ARCHIVO (nivel 6); ESTANDAR_ENDURECIMIENTO §1"),
        ("SSRF", REVISION, (), "[M] 21; ESTANDAR 4; ayuda SEMGREP_SSRF (nivel 6, solo con semgrep); ESTANDAR_ENDURECIMIENTO §9"),
        ("Redireccion abierta", REVISION, (), "[M] 21; ESTANDAR 4"),
        ("Subida de archivos", CUBIERTO, ("SUBIDA_SIN_LIMITE",), "[A] nuevo parcial (limite de tamano y nombre del cliente sin sanear; el tipo y el contenido los mira [M] 21); ESTANDAR_ENDURECIMIENTO §1"),
        ("Cookies / JWT", CUBIERTO, ("COOKIE_SIN_FLAGS", "SECRETO_DEBIL"), "[A] nuevo parcial (flags literales de las cookies y secreto fijo; caducidad y revocacion las mira [M] 15, N3, N4); ESTANDAR_ENDURECIMIENTO §4, §10"),
        ("Deserializacion / eval / comandos con datos externos", CUBIERTO, ("DESERIALIZACION_INSEGURA",), "[A] nuevo (eval, exec, pickle, yaml.load, shell=True; BLOQUEA si el dato viene de la peticion); ESTANDAR_ENDURECIMIENTO §9"),
        ("CORS * con credenciales", CUBIERTO, ("CORS_CREDENCIALES",), "[A] nuevo (BLOQUEA; el * sin credenciales es CORS_ABIERTO); ESTANDAR_ENDURECIMIENTO §8"),
        ("CORS abierto a cualquier origen (*)", CUBIERTO, ("CORS_ABIERTO",), "[A] nuevo (solo el comodin *; la lista de origenes la mira [M] N4); ESTANDAR 4"),
        ("Hash debil de contrasenas (md5/sha1 sin sal)", CUBIERTO, ("HASH_DEBIL",), "[A] nuevo; ESTANDAR 3"),
        ("Errores sin trazas al cliente (A10)", CUBIERTO, ("TRAZA_AL_CLIENTE",), "[A] nuevo (heuristica en la misma funcion) + [M] 27; ESTANDAR 4"),
        ("Cliente instalable: sin secretos", CUBIERTO, ("SECRETO", "SERVICE_ROLE_CLIENTE", "PREFIJO_PUBLICO"), "[A] 7, 9, 13; ESTANDAR 2"),
        ("Cliente instalable: sin autorizacion en el cliente", REVISION, (), "[M] nuevo (autorizacion no vive en el cliente Flet); ESTANDAR 3"),
        ("Electron: contextIsolation, sin nodeIntegration", REVISION, (), "[M] nuevo"),
        ("Android: sin debuggable, sin trafico en claro, tokens en Keystore", REVISION, (), "[M] nuevo"),
    ],
    3: [
        ("Laravel/PHP: JWT sin algoritmo fijado, con none o secreto en el codigo; rutas de API y de polling sin throttle", CUBIERTO, ("JWT_INSEGURO", "RUTA_API_SIN_THROTTLE"), "[A] nuevo (17/12); firebase/php-jwt y tymon/jwt-auth; el polling del chat va con throttle por usuario"),
        ("Laravel: asignacion masiva, rutas de escritura sin auth/policy y subidas en public/ o sin mimes", CUBIERTO, ("ASIGNACION_MASIVA", "RUTA_ESCRITURA_SIN_AUTH", "SUBIDA_PHP_INSEGURA", "SEMGREP_PHP_ASIGNACION_MASIVA"), "[A] nuevo (17/12); heuristico: una ruta puede protegerse en un middleware global que el revisor no ve"),
        ("Matriz de acceso (cada ruta, publica o con rol)", REVISION, (), "[M] 15; ESTANDAR 3; `permisos_rutas.py`"),
        ("IDOR", CUBIERTO, ("IDOR_SIN_PROPIETARIO",), "[A] nuevo parcial y heuristico (consulta por id sin referencia al propietario; da falsos positivos y negativos) + [M] 16; ESTANDAR_ENDURECIMIENTO §3"),
        ("Login con limite de intentos (fuerza bruta)", CUBIERTO, ("LOGIN_SIN_LIMITE",), "[A] nuevo (solo busca rastro de limite; por ruta lo mira RUTA_SENSIBLE_SIN_LIMITE, nivel 7); ESTANDAR 3; ESTANDAR_ENDURECIMIENTO §5"),
        ("Tests de permisos A/B existen", CUBIERTO, ("SIN_TEST_PERMISOS",), "[A] 20 (solo comprueba que existan); ESTANDAR 3"),
        ("Rutas publicas que cambian estado", REVISION, (), "[M] 15; ESTANDAR 3"),
        ("Condiciones de carrera", SOLO, (), "solo atacando"),
        ("Logica de negocio", SOLO, (), "solo atacando"),
        ("Sesiones: caducidad, revocacion, cerrar todas, reautenticacion, aviso", REVISION, (), "[M] nuevo; ESTANDAR 3"),
        ("Que puede hacer una cookie robada", SOLO, (), "solo atacando"),
        ("Reglas de Firestore/Storage sin `if true`", CUBIERTO, ("FIREBASE_ABIERTO",), "[A] 19; ESTANDAR 3"),
        ("Reglas probadas en el emulador con 2 usuarios", SOLO, (), "solo atacando"),
        ("Recuperacion de cuenta", REVISION, (), "[M] nuevo; ESTANDAR 3"),
    ],
    4: [
        ("Cadenas de fallos pequenos hasta admin/datos/dinero", SOLO, (), "solo atacando"),
        ("Toma de cuentas", SOLO, (), "solo atacando"),
        ("Robo de sesion probado", SOLO, (), "solo atacando"),
        ("RLS de Supabase activada en cada tabla", CUBIERTO, ("SUPABASE_SIN_RLS",), "[A] 18; ESTANDAR 3"),
        ("Politicas RLS que filtran por usuario", REVISION, (), "[M] 16; ESTANDAR 3"),
        ("Reglas de Firebase encadenadas", SOLO, (), "solo atacando"),
        ("Claves de servicio en el cliente", CUBIERTO, ("SERVICE_ROLE_CLIENTE", "PREFIJO_PUBLICO"), "[A] 9, 13; ESTANDAR 2"),
        ("Cadena de suministro", REVISION, (), "[M] nuevo; ESTANDAR 5"),
        ("Despliegue: variables de entorno", CUBIERTO, ("ENV_SIN_IGNORAR", "PREFIJO_PUBLICO"), "[A] 9, 12; ESTANDAR 2"),
        ("Despliegue: URL publica", REVISION, (), "[M] nuevo; ESTANDAR 9"),
        ("MCP y skills del proyecto con version fija", REVISION, (), "[M] nuevo"),
        ("Trifecta letal del agente", REVISION, (), "[M] nuevo"),
        ("Actualizaciones firmadas", REVISION, (), "[M] nuevo"),
    ],
    5: [
        ("Limite de peticiones (frenar peticiones caras)", CUBIERTO, ("SIN_RATE_LIMIT",), "[A] nuevo (solo comprueba que haya libreria); ESTANDAR 4"),
        ("Tumbar la app de verdad (subidas, regex, PDF, memoria, saldo de API)", SOLO, (), "solo atacando"),
        ("Peor caso si roban la clave mas poderosa", REVISION, (), "[M] 11, 13; ESTANDAR 2"),
        ("Copias de seguridad y restauracion documentadas", CUBIERTO, ("SIN_BACKUP",), "[A] nuevo (solo comprueba que esten documentadas); ESTANDAR 2"),
        ("Simulacro: borrar y restaurar midiendo el tiempo", SOLO, (), "solo atacando"),
        ("Plan de respuesta: revocar sesiones y claves en menos de 1 hora", REVISION, (), "[M] 11; ESTANDAR 9"),
        ("Alertas de gasto y limites de la nube", REVISION, (), "[M] nuevo; ESTANDAR 2"),
    ],
    6: [
        ("Semgrep sobre todo el codigo", CUBIERTO, ("SEMGREP_SSRF", "SEMGREP_RUTA_ARCHIVO", "SEMGREP_JWT_SIN_FIRMA"), "[A] 22 parcial: reglas PROPIAS de semgrep/endurecimiento.yml (sin red; solo con herramientas externas; las demas reglas de semgrep mapean a reglas del revisor); p/default lo corre el red team; ESTANDAR_ENDURECIMIENTO §9"),
        ("Bandit sobre el codigo Python", REVISION, (), "no esta en la cadena; lo corre el red team"),
        ("Modelo de amenazas STRIDE", REVISION, (), "[M] 2, 3; ARQUITECTURA.md"),
        ("ASVS nivel 2 (V2, V3, V4, V5, V8, V13)", REVISION, (), "[M] 15-17, 21; ESTANDAR 3-4"),
        ("Flujos criticos leidos de extremo a extremo", REVISION, (), "[M] 32; ESTANDAR 9"),
        ("Logs sin contrasenas ni tokens", CUBIERTO, ("LOG_SECRETO",), "[A] 26; ESTANDAR 6"),
        ("Capas y modulos respetan el contrato", CUBIERTO, ("CAPAS", "SIN_ARQUITECTURA"), "[A] 1; ESTANDAR 1"),
    ],
    7: [
        ("Schemathesis contra el OpenAPI", SOLO, (), "solo atacando"),
        ("Hypothesis sobre parsers de entradas", SOLO, (), "solo atacando"),
        ("ffuf: rutas y parametros ocultos", SOLO, (), "solo atacando"),
        ("Abuso de la API con 2 usuarios (mass assignment, saltar pasos)", SOLO, (), "solo atacando"),
        ("Limites: cuerpo, paginacion, peticiones por tiempo", CUBIERTO, ("SIN_RATE_LIMIT",), "[A] nuevo (solo la libreria de limite); ESTANDAR 4"),
        ("OpenAPI generado desde la matriz de acceso", REVISION, (), "[M] 15"),
        ("Listados sin paginacion maxima", CUBIERTO, ("LISTADO_SIN_LIMITE",), "[A] nuevo (.all() / fetchall() sin limite y parametros de pagina sin le=); ESTANDAR_ENDURECIMIENTO §5"),
        ("Rutas sensibles sin limite (registro, recuperacion, busqueda, exportacion)", CUBIERTO, ("RUTA_SENSIBLE_SIN_LIMITE",), "[A] nuevo (por ruta; no salta si hay limitador global); ESTANDAR_ENDURECIMIENTO §5"),
        ("Llamadas salientes sin timeout", CUBIERTO, ("HTTP_SIN_TIMEOUT",), "[A] nuevo (requests, urlopen, httpx con timeout=None); ESTANDAR_ENDURECIMIENTO §11"),
        ("Regex con entrada sin tope de largo / patrones ReDoS", CUBIERTO, ("REGEX_SIN_TOPE",), "[A] nuevo (re.* sobre texto de la peticion sin len() ni max_length, y patrones con cuantificadores anidados, \\s*[x]?\\s* o [a-z._%+-]+@); ESTANDAR_ENDURECIMIENTO §1"),
        ("Cuerpo de la peticion sin limite de tamano", CUBIERTO, ("CUERPO_SIN_LIMITE",), "[A] nuevo (FastAPI/Starlette sin content-length ni MAX_BODY, Flask sin MAX_CONTENT_LENGTH; una vez por proyecto); ESTANDAR_ENDURECIMIENTO §1"),
    ],
    8: [
        ("Trivy sobre repo e imagenes", REVISION, (), "no esta en la cadena; lo corre el red team"),
        ("Checkov sobre Dockerfile, compose, Terraform, workflows", REVISION, (), "no esta en la cadena; parte cubierta por DOCKER_INSEGURO y ACTIONS_INSEGURAS"),
        ("Firebase/GCP en archivos: reglas abiertas", CUBIERTO, ("FIREBASE_ABIERTO",), "[A] 19"),
        ("Firebase/GCP: cuentas de servicio sin propietario, claves restringidas, App Check", REVISION, (), "[M] nuevo"),
        ("IP real detras de proxy (X-Forwarded-For)", CUBIERTO, ("XFF_SIN_PROXY", "XFF_COMODIN"), "[A] nuevo (se lee la cabecera sin proxies de confianza configurados; XFF_COMODIN BLOQUEA --forwarded-allow-ips con *); ESTANDAR_ENDURECIMIENTO §6"),
        ("Cache de respuestas privadas / envenenamiento de cache", CUBIERTO, ("CACHE_PRIVADA",), "[A] nuevo (Cache-Control publico con sesion, falta de private/no-store y X-Forwarded-Host sin validar); ESTANDAR_ENDURECIMIENTO §7"),
        ("Servidor ligado solo a 127.0.0.1 en local (no a 0.0.0.0)", CUBIERTO, ("ESCUCHA_TODAS",), "[A] nuevo (NOTA); ESTANDAR 9"),
        ("Contenedores: sin root, sin --privileged, sin docker.sock", CUBIERTO, ("DOCKER_INSEGURO",), "[A] nuevo; ESTANDAR 9"),
        ("Contenedores: imagen fijada por digest", REVISION, (), "[M] nuevo"),
        ("CI/CD: permisos minimos y Actions fijadas", CUBIERTO, ("ACTIONS_INSEGURAS",), "[A] nuevo; ESTANDAR 9"),
        ("CI/CD: sin pull_request_target con codigo ajeno", REVISION, (), "[M] nuevo"),
        ("Secretos en imagenes y capas de Docker", REVISION, (), "no esta en la cadena; lo corre el red team"),
    ],
    9: [
        ("Permiso escrito del dueno con alcance", REVISION, (), "[M] 29; proceso"),
        ("El objetivo es una COPIA de staging con datos ficticios", REVISION, (), "[M] proceso"),
        ("Alertas de gasto y cuotas antes de empezar", REVISION, (), "[M] nuevo"),
        ("Cada cadena del nivel 4 reproducida contra lo desplegado", SOLO, (), "solo atacando"),
        ("Terceros simulados, no atacados", REVISION, (), "[M] proceso"),
        ("Rafagas moderadas, sin DoS contra Google/Firebase", SOLO, (), "solo atacando"),
        ("La monitorizacion vio el ataque", SOLO, (), "solo atacando"),
        ("Datos de prueba limpiados al terminar", SOLO, (), "solo atacando"),
    ],
    10: [
        ("Plan dia a dia con un tipo de ataque por dia", SOLO, (), "semana roja"),
        ("Permiso escrito para toda la semana y alertas de gasto", SOLO, (), "semana roja"),
        ("Parada de emergencia definida y probada", SOLO, (), "semana roja"),
        ("Carga con k6 moderada y con tope", SOLO, (), "semana roja"),
        ("Tareas programadas con ventana horaria", SOLO, (), "semana roja"),
        ("Registro diario del ataque y de las alertas", SOLO, (), "semana roja"),
        ("Terceros simulados todos los dias", SOLO, (), "semana roja"),
        ("Cierre: restaurar staging y limpiar datos", SOLO, (), "semana roja"),
        ("Resumen para el dueno", SOLO, (), "semana roja"),
    ],
}


def reglas_usadas() -> set[str]:
    return {r for pts in MATRIZ.values() for _, _, rs, _ in pts for r in rs}


def contar(nivel: int) -> dict[str, int]:
    c = {e: 0 for e in ESTADOS}
    for _, est, _, _ in MATRIZ[nivel]:
        c[est] += 1
    return c


def markdown() -> str:
    """Matriz completa en Markdown (para pegar en ESTANDAR_CONSTRUCCION.md)."""
    out = ["## Matriz de cobertura: niveles del pentest frente a la cadena de construccion", "",
           "- **CUBIERTO**: lo comprueba una regla del revisor (`revisor_construccion.py`).",
           "- **REVISION**: no hay regla fiable; lo mira la revision cruzada (parte [M] del informe) o una herramienta externa.",
           "- **SOLO_ATACANDO**: no se puede prevenir con certeza; solo lo encuentra un ataque real.", ""]
    for n in range(0, 11):
        c = contar(n)
        out += [f"### Nivel {n}: {TITULOS[n]}  (CUBIERTO {c[CUBIERTO]} / REVISION {c[REVISION]} / SOLO_ATACANDO {c[SOLO]})", "",
                "| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |", "|---|---|---|---|"]
        for punto, est, rs, ctl in MATRIZ[n]:
            out.append(f"| {punto} | {est} | {', '.join(rs) or '-'} | {ctl} |")
        out.append("")
    return "\n".join(out)
