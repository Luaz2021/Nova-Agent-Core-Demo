# Estándar de construcción (Nova y Claude, 13/12/2026)

Para cualquier software con datos o usuarios: API, backend, bot, script, servicio, panel, app móvil o de escritorio
(Python + Flet primero; JS/TS igual). Secciones 0-9: el estándar (corto); sección 10: matriz de referencia. Criterio:
(OWASP, Fowler, Twelve-Factor, RGPD art. 25). Léelo entero antes de programar. Es corto a propósito.
Si hay **servidor, login, datos de usuarios o API**, lee también `ESTANDAR_ENDURECIMIENTO.md` (misma carpeta): el detalle de
cada defensa (E-§1 a E-§16) con los IDs del revisor.

## 0. El orden (no se salta)
1. **Encargo** con su SECCION TECNICA respondida (qué datos, usuarios y roles, pagos, datos personales, quién lo
   mantiene, dónde se despliega). Lo que falte se pregunta UNA vez; nunca se inventa.
2. **Arquitectura**: `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/construccion/arquitectura.py" "<carpeta>" ...`
   escribe `ARQUITECTURA.md` (ADR) y el contrato de capas. **Sin ARQUITECTURA.md no se programa.**
3. **Construcción** respetando las capas y este estándar.
4. **Revisión** al hacer commit o al entregar (no en cada escritura):
   `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/construccion/revisor_construccion.py" "<carpeta>"`.
   Lo que BLOQUEA se arregla; lo que AVISA va en la entrega; la parte [M] del informe la revisa el otro.
5. **Cuatro ojos**: si programa Nova revisa Claude; si programa Claude revisa Nova. El usuario da el OK final.

## 1. Arquitectura
- Por defecto **monolito modular** (Fowler, MonolithFirst): un solo programa, módulos por dominio de negocio
  (pedidos, clientes, inventario), no solo por capas técnicas. Servicios separados solo con justificación escrita
  (equipos distintos y escalado o despliegue muy distinto). Un script pequeño: simple por capas.
- Capas en Flet/Python: `ui` (vistas Flet: pinta y llama a servicios) → `servicios` (reglas de negocio y permisos)
  → `datos` (repositorios, SQL). `config` lee el entorno. La UI **nunca** importa `datos` ni hace SQL.
- Entre módulos, solo su interfaz pública; nadie toca tablas o clases internas de otro.
- Las fronteras las hace cumplir una herramienta (import-linter / dependency-cruiser), no la buena voluntad.
- Cada decisión estructural queda en un ADR (contexto, decisión, consecuencias). Lo viejo se marca reemplazado, no se borra.

## 2. Datos y credenciales
- Si el navegador o la app del cliente puede leer un secreto, es público. Claves solo en el servidor.
- Configuración y credenciales en **variables de entorno** (Twelve-Factor III), nunca en constantes del código.
  `.env`, `*.pem` y `credentials*.json` en `.gitignore` desde el primer commit.
- Nada secreto con prefijo público (`VITE_`, `NEXT_PUBLIC_`, `PUBLIC_`, `EXPO_PUBLIC_`): eso va al bundle.
- `service_role` (Supabase) o claves de administrador: jamás en código de cliente.
- Datos personales: solo los necesarios, el tiempo necesario, y solo los campos necesarios en cada respuesta (RGPD art. 25).
- Si una clave se ha visto (chat, log, commit), se rota. No basta con borrarla.
- Con base de datos: copias de seguridad y cómo restaurarlas, escrito en ARQUITECTURA.md o README (y probado una vez).
- Claves de API de pago con límite de gasto y alertas configuradas (lo mira la revisión cruzada).

## 3. Autorización
- **Denegar por defecto**: sin una regla que permita, no hay acceso (rutas, Firebase, Supabase RLS).
- Los permisos se comprueban **en el servidor**, en cada petición y **para cada objeto** (¿este pedido es de este
  usuario?). Ocultar IDs no arregla un IDOR.
- Firebase: nunca `allow read, write: if true`. Supabase: RLS activado en **todas** las tablas expuestas.
- Test automático de que el usuario A no lee ni cambia datos de B.
- Contraseñas con bcrypt, argon2, scrypt o `hashlib.pbkdf2_hmac` (nunca md5/sha1 sin sal). Login con límite de
  intentos (bloqueo temporal o espera tras fallos).
- Contraseñas con bcrypt, argon2, scrypt o `hashlib.pbkdf2_hmac` (nunca md5/sha1 sin sal). Login con límite de
  intentos (bloqueo temporal o espera tras fallos).

## 4. Validación y errores
- Toda entrada se valida en el servidor con lista de lo permitido; lo inválido se rechaza.
- Consultas SQL con parámetros, nunca concatenando texto.
- Al usuario, errores sin trazas, rutas ni cadenas de conexión. Modo debug apagado fuera de local.
- Webs y APIs: cabeceras de seguridad (CSP, HSTS, X-Frame-Options; `helmet` en Node), límite de peticiones
  (slowapi, flask-limiter, express-rate-limit), tamaño máximo de cuerpo y paginación. Scripts de CDN con `integrity=` (SRI).
- CORS solo para los orígenes que lo necesitan (nunca `*` con datos de usuarios). En local, servidor en `127.0.0.1`, no en `0.0.0.0`.
- CORS solo para los orígenes que lo necesitan (nunca `*` con datos de usuarios). En local, servidor en `127.0.0.1`, no en `0.0.0.0`.

## 5. Dependencias
- Versiones fijadas (`==` en requirements, o lockfile: `uv.lock`, `poetry.lock`, `package-lock.json`).
- Escaneo de dependencias (pip-audit, npm audit u osv-scanner). Si no se pudo escanear, se dice: no se da por bueno.
- Una librería nueva se justifica (¿la necesitamos? ¿está mantenida? ¿existe de verdad?). En CI, instalar con `--ignore-scripts`.

## 6. Logs
- Nunca contraseñas, tokens, cookies, tarjetas ni datos personales en logs o `print`.
- Sí: quién, cuándo, dónde y qué en los fallos de autenticación y autorización.

## 7. Arreglar un fallo (modo arreglo)
- Se edita **solo** el trozo del fallo (`edit_file` con texto viejo y nuevo). Nada de reescribir el archivo entero
  ni ediciones que cambien más del 35 % de un archivo existente de 20 líneas o más (`LIMITE_CAMBIO` de `nova_core/orquestador.py`, la misma cifra en el hook y en el orquestador): el hook lo deniega ("arregla solo el fallo").
- Si de verdad hay que rehacer un archivo, lo pide el usuario con "reescribe el archivo entero".

## 8. Excepciones del revisor
- Un falso positivo se anota en `.revisor_excepciones` del proyecto: `<REGLA> <ruta_glob> # motivo`.
  Sin motivo no vale. Las excepciones salen en el informe para que las vea el revisor.

## 9. Cuatro ojos y entrega
- Nadie aprueba su propio trabajo. El revisor mira diseño, complejidad y pruebas, no solo estilo (Google eng-practices).
- Entrega = tests ejecutados de verdad + informe del revisor + parte [M] revisada + OK del usuario.
- CI y contenedores: GitHub Actions fijadas por SHA y con `permissions:` mínimos; Docker sin root, sin `--privileged`
  y sin montar `docker.sock`.

## 10. Matriz de cobertura: niveles del pentest frente a la cadena de construccion

(Sale de `revisor_construccion.py --matriz`, fuente: `matriz_niveles.py`; si cambia, regenerar esta sección. Los niveles son los de `herramientas/seguridad/nova_seguridad.py`. Las secciones citadas como "ESTANDAR n" son las de este archivo. Las citadas como "ESTANDAR_ENDURECIMIENTO §n" son las de `ESTANDAR_ENDURECIMIENTO.md`. "CUBIERTO" con matiz ("solo comprueba que exista") significa que la regla mira la presencia, no que esté bien configurado: la revisión cruzada lo confirma.)

- **CUBIERTO**: lo comprueba una regla del revisor (`revisor_construccion.py`).
- **REVISION**: no hay regla fiable; lo mira la revision cruzada (parte [M] del informe) o una herramienta externa.
- **SOLO_ATACANDO**: no se puede prevenir con certeza; solo lo encuentra un ataque real.

### Nivel 0: Tu y tu equipo  (CUBIERTO 0 / REVISION 5 / SOLO_ATACANDO 0)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Cuentas del dueno con passkey | REVISION | - | [M] fuera del repo; ESTANDAR 9 |
| Claves de API con limite de gasto y en el cofre | REVISION | - | [M] 10, 11; ESTANDAR 2 |
| Navegador del agente separado del personal | REVISION | - | [M] fuera del repo |
| Sin tarjetas ni contrasenas en el navegador | REVISION | - | [M] fuera del repo |
| Extensiones del navegador inventariadas | REVISION | - | [M] fuera del repo |

### Nivel 1: Higiene  (CUBIERTO 9 / REVISION 2 / SOLO_ATACANDO 0)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Secretos en el codigo | CUBIERTO | SECRETO, PREFIJO_PUBLICO, ENV_SIN_IGNORAR, SECRETO_DEBIL | [A] 7, 9, 12; ESTANDAR 2; SECRETO_DEBIL = SECRET_KEY / JWT_SECRET con valor fijo (ESTANDAR_ENDURECIMIENTO §10) |
| Secretos en el historial de git | CUBIERTO | SECRETO_HISTORIAL | [A] 8; ESTANDAR 2 |
| Dependencias con CVE | CUBIERTO | DEPENDENCIAS | [A] 23, 25; ESTANDAR 5 |
| Cabeceras de seguridad | CUBIERTO | SIN_CABECERAS | [A] nuevo; ESTANDAR 4 |
| Modo debug apagado | CUBIERTO | DEBUG_ACTIVO | [A] nuevo; ESTANDAR 4 |
| SRI en los scripts de CDN | CUBIERTO | SRI_CDN | [A] nuevo; ESTANDAR 4 |
| Documentacion de la API (/docs, /redoc, /openapi.json) apagada en produccion | CUBIERTO | DOCS_EXPUESTOS | [A] nuevo (FastAPI sin docs_url/redoc_url/openapi_url=None y sub-apps montadas; no salta si dependen de una variable de entorno o un middleware responde 404); ESTANDAR_ENDURECIMIENTO §2 |
| Lockfile con versiones fijas | CUBIERTO | LOCKFILE | [A] 24; ESTANDAR 5 |
| Paquetes nuevos comprobados (existe, mantenedor, antiguedad) | REVISION | - | [M] nuevo; ESTANDAR 5 |
| CI/CD: Actions fijadas por SHA y permisos minimos | CUBIERTO | ACTIONS_INSEGURAS | [A] nuevo; ESTANDAR 9 |
| CI/CD: instalar con --ignore-scripts | REVISION | - | [M] nuevo; ESTANDAR 5 |

### Nivel 2: Fallos clasicos  (CUBIERTO 9 / REVISION 8 / SOLO_ATACANDO 0)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Inyeccion SQL | CUBIERTO | SQL_CONCATENADO | [A] 22 parcial (solo SQL armado con texto); ESTANDAR 4 |
| Inyeccion de comandos | REVISION | - | [M] 21; ESTANDAR 4; ayuda DESERIALIZACION_INSEGURA (shell=True, os.system, exec; fila de deserializacion); ESTANDAR_ENDURECIMIENTO §9 |
| XSS | REVISION | - | [M] 21; ESTANDAR 4 |
| Path traversal | REVISION | - | [M] 21; ESTANDAR 4; ayudan SUBIDA_SIN_LIMITE (nombre del cliente) y SEMGREP_RUTA_ARCHIVO (nivel 6); ESTANDAR_ENDURECIMIENTO §1 |
| SSRF | REVISION | - | [M] 21; ESTANDAR 4; ayuda SEMGREP_SSRF (nivel 6, solo con semgrep); ESTANDAR_ENDURECIMIENTO §9 |
| Redireccion abierta | REVISION | - | [M] 21; ESTANDAR 4 |
| Subida de archivos | CUBIERTO | SUBIDA_SIN_LIMITE | [A] nuevo parcial (limite de tamano y nombre del cliente sin sanear; el tipo y el contenido los mira [M] 21); ESTANDAR_ENDURECIMIENTO §1 |
| Cookies / JWT | CUBIERTO | COOKIE_SIN_FLAGS, SECRETO_DEBIL | [A] nuevo parcial (flags literales de las cookies y secreto fijo; caducidad y revocacion las mira [M] 15, N3, N4); ESTANDAR_ENDURECIMIENTO §4, §10 |
| Deserializacion / eval / comandos con datos externos | CUBIERTO | DESERIALIZACION_INSEGURA | [A] nuevo (eval, exec, pickle, yaml.load, shell=True; BLOQUEA si el dato viene de la peticion); ESTANDAR_ENDURECIMIENTO §9 |
| CORS * con credenciales | CUBIERTO | CORS_CREDENCIALES | [A] nuevo (BLOQUEA; el * sin credenciales es CORS_ABIERTO); ESTANDAR_ENDURECIMIENTO §8 |
| CORS abierto a cualquier origen (*) | CUBIERTO | CORS_ABIERTO | [A] nuevo (solo el comodin *; la lista de origenes la mira [M] N4); ESTANDAR 4 |
| Hash debil de contrasenas (md5/sha1 sin sal) | CUBIERTO | HASH_DEBIL | [A] nuevo; ESTANDAR 3 |
| Errores sin trazas al cliente (A10) | CUBIERTO | TRAZA_AL_CLIENTE | [A] nuevo (heuristica en la misma funcion) + [M] 27; ESTANDAR 4 |
| Cliente instalable: sin secretos | CUBIERTO | SECRETO, SERVICE_ROLE_CLIENTE, PREFIJO_PUBLICO | [A] 7, 9, 13; ESTANDAR 2 |
| Cliente instalable: sin autorizacion en el cliente | REVISION | - | [M] nuevo (autorizacion no vive en el cliente Flet); ESTANDAR 3 |
| Electron: contextIsolation, sin nodeIntegration | REVISION | - | [M] nuevo |
| Android: sin debuggable, sin trafico en claro, tokens en Keystore | REVISION | - | [M] nuevo |

### Nivel 3: Logica y acceso  (CUBIERTO 4 / REVISION 4 / SOLO_ATACANDO 4)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Matriz de acceso (cada ruta, publica o con rol) | REVISION | - | [M] 15; ESTANDAR 3; `permisos_rutas.py` |
| IDOR | CUBIERTO | IDOR_SIN_PROPIETARIO | [A] nuevo parcial y heuristico (consulta por id sin referencia al propietario; da falsos positivos y negativos) + [M] 16; ESTANDAR_ENDURECIMIENTO §3 |
| Login con limite de intentos (fuerza bruta) | CUBIERTO | LOGIN_SIN_LIMITE | [A] nuevo (solo busca rastro de limite; por ruta lo mira RUTA_SENSIBLE_SIN_LIMITE, nivel 7); ESTANDAR 3; ESTANDAR_ENDURECIMIENTO §5 |
| Tests de permisos A/B existen | CUBIERTO | SIN_TEST_PERMISOS | [A] 20 (solo comprueba que existan); ESTANDAR 3 |
| Rutas publicas que cambian estado | REVISION | - | [M] 15; ESTANDAR 3 |
| Condiciones de carrera | SOLO_ATACANDO | - | solo atacando |
| Logica de negocio | SOLO_ATACANDO | - | solo atacando |
| Sesiones: caducidad, revocacion, cerrar todas, reautenticacion, aviso | REVISION | - | [M] nuevo; ESTANDAR 3 |
| Que puede hacer una cookie robada | SOLO_ATACANDO | - | solo atacando |
| Reglas de Firestore/Storage sin `if true` | CUBIERTO | FIREBASE_ABIERTO | [A] 19; ESTANDAR 3 |
| Reglas probadas en el emulador con 2 usuarios | SOLO_ATACANDO | - | solo atacando |
| Recuperacion de cuenta | REVISION | - | [M] nuevo; ESTANDAR 3 |

### Nivel 4: Ataque encadenado  (CUBIERTO 3 / REVISION 6 / SOLO_ATACANDO 4)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Cadenas de fallos pequenos hasta admin/datos/dinero | SOLO_ATACANDO | - | solo atacando |
| Toma de cuentas | SOLO_ATACANDO | - | solo atacando |
| Robo de sesion probado | SOLO_ATACANDO | - | solo atacando |
| RLS de Supabase activada en cada tabla | CUBIERTO | SUPABASE_SIN_RLS | [A] 18; ESTANDAR 3 |
| Politicas RLS que filtran por usuario | REVISION | - | [M] 16; ESTANDAR 3 |
| Reglas de Firebase encadenadas | SOLO_ATACANDO | - | solo atacando |
| Claves de servicio en el cliente | CUBIERTO | SERVICE_ROLE_CLIENTE, PREFIJO_PUBLICO | [A] 9, 13; ESTANDAR 2 |
| Cadena de suministro | REVISION | - | [M] nuevo; ESTANDAR 5 |
| Despliegue: variables de entorno | CUBIERTO | ENV_SIN_IGNORAR, PREFIJO_PUBLICO | [A] 9, 12; ESTANDAR 2 |
| Despliegue: URL publica | REVISION | - | [M] nuevo; ESTANDAR 9 |
| MCP y skills del proyecto con version fija | REVISION | - | [M] nuevo |
| Trifecta letal del agente | REVISION | - | [M] nuevo |
| Actualizaciones firmadas | REVISION | - | [M] nuevo |

### Nivel 5: Destruccion y recuperacion  (CUBIERTO 2 / REVISION 3 / SOLO_ATACANDO 2)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Limite de peticiones (frenar peticiones caras) | CUBIERTO | SIN_RATE_LIMIT | [A] nuevo (solo comprueba que haya libreria); ESTANDAR 4 |
| Tumbar la app de verdad (subidas, regex, PDF, memoria, saldo de API) | SOLO_ATACANDO | - | solo atacando |
| Peor caso si roban la clave mas poderosa | REVISION | - | [M] 11, 13; ESTANDAR 2 |
| Copias de seguridad y restauracion documentadas | CUBIERTO | SIN_BACKUP | [A] nuevo (solo comprueba que esten documentadas); ESTANDAR 2 |
| Simulacro: borrar y restaurar midiendo el tiempo | SOLO_ATACANDO | - | solo atacando |
| Plan de respuesta: revocar sesiones y claves en menos de 1 hora | REVISION | - | [M] 11; ESTANDAR 9 |
| Alertas de gasto y limites de la nube | REVISION | - | [M] nuevo; ESTANDAR 2 |

### Nivel 6: Caja blanca  (CUBIERTO 3 / REVISION 4 / SOLO_ATACANDO 0)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Semgrep sobre todo el codigo | CUBIERTO | SEMGREP_SSRF, SEMGREP_RUTA_ARCHIVO, SEMGREP_JWT_SIN_FIRMA | [A] 22 parcial: reglas PROPIAS de semgrep/endurecimiento.yml (sin red; solo con herramientas externas; las demas reglas de semgrep mapean a reglas del revisor); p/default lo corre el red team; ESTANDAR_ENDURECIMIENTO §9 |
| Bandit sobre el codigo Python | REVISION | - | no esta en la cadena; lo corre el red team |
| Modelo de amenazas STRIDE | REVISION | - | [M] 2, 3; ARQUITECTURA.md |
| ASVS nivel 2 (V2, V3, V4, V5, V8, V13) | REVISION | - | [M] 15-17, 21; ESTANDAR 3-4 |
| Flujos criticos leidos de extremo a extremo | REVISION | - | [M] 32; ESTANDAR 9 |
| Logs sin contrasenas ni tokens | CUBIERTO | LOG_SECRETO | [A] 26; ESTANDAR 6 |
| Capas y modulos respetan el contrato | CUBIERTO | CAPAS, SIN_ARQUITECTURA | [A] 1; ESTANDAR 1 |

### Nivel 7: Fuzzing y abuso de API  (CUBIERTO 6 / REVISION 1 / SOLO_ATACANDO 4)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Schemathesis contra el OpenAPI | SOLO_ATACANDO | - | solo atacando |
| Hypothesis sobre parsers de entradas | SOLO_ATACANDO | - | solo atacando |
| ffuf: rutas y parametros ocultos | SOLO_ATACANDO | - | solo atacando |
| Abuso de la API con 2 usuarios (mass assignment, saltar pasos) | SOLO_ATACANDO | - | solo atacando |
| Limites: cuerpo, paginacion, peticiones por tiempo | CUBIERTO | SIN_RATE_LIMIT | [A] nuevo (solo la libreria de limite); ESTANDAR 4 |
| OpenAPI generado desde la matriz de acceso | REVISION | - | [M] 15 |
| Listados sin paginacion maxima | CUBIERTO | LISTADO_SIN_LIMITE | [A] nuevo (.all() / fetchall() sin limite y parametros de pagina sin le=); ESTANDAR_ENDURECIMIENTO §5 |
| Rutas sensibles sin limite (registro, recuperacion, busqueda, exportacion) | CUBIERTO | RUTA_SENSIBLE_SIN_LIMITE | [A] nuevo (por ruta; no salta si hay limitador global); ESTANDAR_ENDURECIMIENTO §5 |
| Llamadas salientes sin timeout | CUBIERTO | HTTP_SIN_TIMEOUT | [A] nuevo (requests, urlopen, httpx con timeout=None); ESTANDAR_ENDURECIMIENTO §11 |
| Regex con entrada sin tope de largo / patrones ReDoS | CUBIERTO | REGEX_SIN_TOPE | [A] nuevo (re.* sobre texto de la peticion sin len() ni max_length, y patrones con cuantificadores anidados, \s*[x]?\s* o [a-z._%+-]+@); ESTANDAR_ENDURECIMIENTO §1 |
| Cuerpo de la peticion sin limite de tamano | CUBIERTO | CUERPO_SIN_LIMITE | [A] nuevo (FastAPI/Starlette sin content-length ni MAX_BODY, Flask sin MAX_CONTENT_LENGTH; una vez por proyecto); ESTANDAR_ENDURECIMIENTO §1 |

### Nivel 8: Infra y nube (config)  (CUBIERTO 6 / REVISION 6 / SOLO_ATACANDO 0)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Trivy sobre repo e imagenes | REVISION | - | no esta en la cadena; lo corre el red team |
| Checkov sobre Dockerfile, compose, Terraform, workflows | REVISION | - | no esta en la cadena; parte cubierta por DOCKER_INSEGURO y ACTIONS_INSEGURAS |
| Firebase/GCP en archivos: reglas abiertas | CUBIERTO | FIREBASE_ABIERTO | [A] 19 |
| Firebase/GCP: cuentas de servicio sin propietario, claves restringidas, App Check | REVISION | - | [M] nuevo |
| IP real detras de proxy (X-Forwarded-For) | CUBIERTO | XFF_SIN_PROXY, XFF_COMODIN | [A] nuevo (se lee la cabecera sin proxies de confianza configurados; XFF_COMODIN BLOQUEA --forwarded-allow-ips con *); ESTANDAR_ENDURECIMIENTO §6 |
| Cache de respuestas privadas / envenenamiento de cache | CUBIERTO | CACHE_PRIVADA | [A] nuevo (Cache-Control publico con sesion, falta de private/no-store y X-Forwarded-Host sin validar); ESTANDAR_ENDURECIMIENTO §7 |
| Servidor ligado solo a 127.0.0.1 en local (no a 0.0.0.0) | CUBIERTO | ESCUCHA_TODAS | [A] nuevo (NOTA); ESTANDAR 9 |
| Contenedores: sin root, sin --privileged, sin docker.sock | CUBIERTO | DOCKER_INSEGURO | [A] nuevo; ESTANDAR 9 |
| Contenedores: imagen fijada por digest | REVISION | - | [M] nuevo |
| CI/CD: permisos minimos y Actions fijadas | CUBIERTO | ACTIONS_INSEGURAS | [A] nuevo; ESTANDAR 9 |
| CI/CD: sin pull_request_target con codigo ajeno | REVISION | - | [M] nuevo |
| Secretos en imagenes y capas de Docker | REVISION | - | no esta en la cadena; lo corre el red team |

### Nivel 9: Encadenado real en staging  (CUBIERTO 0 / REVISION 4 / SOLO_ATACANDO 4)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Permiso escrito del dueno con alcance | REVISION | - | [M] 29; proceso |
| El objetivo es una COPIA de staging con datos ficticios | REVISION | - | [M] proceso |
| Alertas de gasto y cuotas antes de empezar | REVISION | - | [M] nuevo |
| Cada cadena del nivel 4 reproducida contra lo desplegado | SOLO_ATACANDO | - | solo atacando |
| Terceros simulados, no atacados | REVISION | - | [M] proceso |
| Rafagas moderadas, sin DoS contra Google/Firebase | SOLO_ATACANDO | - | solo atacando |
| La monitorizacion vio el ataque | SOLO_ATACANDO | - | solo atacando |
| Datos de prueba limpiados al terminar | SOLO_ATACANDO | - | solo atacando |

### Nivel 10: Semana roja en staging  (CUBIERTO 0 / REVISION 0 / SOLO_ATACANDO 9)

| Punto | Estado | Reglas del revisor | Control (checklist / estandar) |
|---|---|---|---|
| Plan dia a dia con un tipo de ataque por dia | SOLO_ATACANDO | - | semana roja |
| Permiso escrito para toda la semana y alertas de gasto | SOLO_ATACANDO | - | semana roja |
| Parada de emergencia definida y probada | SOLO_ATACANDO | - | semana roja |
| Carga con k6 moderada y con tope | SOLO_ATACANDO | - | semana roja |
| Tareas programadas con ventana horaria | SOLO_ATACANDO | - | semana roja |
| Registro diario del ataque y de las alertas | SOLO_ATACANDO | - | semana roja |
| Terceros simulados todos los dias | SOLO_ATACANDO | - | semana roja |
| Cierre: restaurar staging y limpiar datos | SOLO_ATACANDO | - | semana roja |
| Resumen para el dueno | SOLO_ATACANDO | - | semana roja |
