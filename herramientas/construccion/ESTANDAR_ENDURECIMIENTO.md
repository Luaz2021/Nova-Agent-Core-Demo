# Estándar de endurecimiento (Nova y Claude, 16/12/2026)

Para qué sirve: que el código que hace o revisa Nova salga **endurecido desde el propio código** (fuerte, escalable y
preparado para ataques sin depender de nada externo) en web, API/backend, cliente-servidor, APK y escritorio. Complementa a
`ESTANDAR_CONSTRUCCION.md` (que dice el orden y lo básico); aquí está el detalle de cada defensa.

Cuándo se lee: al **diseñar y al construir** cualquier cosa con servidor, login, datos de usuarios o API. Un script local sin
red ni usuarios no lo necesita entero.

Cómo se comprueba: `revisor_construccion.py` (reglas por ID), reglas semgrep propias en
`construccion/semgrep/endurecimiento.yml`, y QA niveles 2-3 (`qa/listas/*.md`, puntos con referencia `(E-§N)`) contra el
servicio LOCAL, nunca contra producción ni terceros.

Leyenda de cada regla:
- **Grado**: BLOQUEA (se arregla ya) / AVISA (va en la entrega) / NOTA (informativo), con el ID del revisor entre
  `backticks`. Si el revisor no la detecta: `[M] revisión cruzada` (la mira el otro, parte [M] del informe) o `QA n2/n3`.
- **Capa** del plan de 7 capas: 02 Arquitectura y datos, 03 Construcción, 04 QA y seguridad, 05 Despliegue, 06 Operación,
  07 Producción.
- **Niveles** de pentest que previene: 0 equipo, 1 higiene, 2 fallos clásicos, 3 lógica y acceso, 4 encadenado,
  5 destrucción y recuperación, 6 caja blanca, 7 fuzzing y abuso de API, 8 infra y nube, 9-10 staging.

Ejemplos en Python (FastAPI, Flask, Flet); la nota "JS/Kotlin" solo aparece cuando cambia algo.

## 1. Entrada
- **E-1.1 Esquema en todo borde** — todo dato externo (cuerpo, query, cabecera, ruta, fichero, mensaje de cola) pasa por un
  esquema (Pydantic) con `Field(max_length=..., ge=..., le=...)` y `extra="forbid"`; lo que no encaja se rechaza (422). ·
  Grado: [M] revisión cruzada · Capa 03 · Niveles 2, 7
- **E-1.2 Lista blanca, no negra** — se define lo permitido (enums, regex anclada, rangos); nunca se intenta "limpiar" lo
  prohibido. · Grado: [M] revisión cruzada · Capa 03 · Niveles 2
- **E-1.3 Límite de cuerpo** — tamaño máximo del cuerpo en el proxy (`client_max_body_size` en nginx/Plesk) Y en la app
  (middleware que mira `Content-Length` y corta el flujo); superado = 413. · Grado: AVISA (`SUBIDA_SIN_LIMITE`;
  `CUERPO_SIN_LIMITE` si hay FastAPI/Starlette sin ningún control del tamaño del cuerpo o Flask sin `MAX_CONTENT_LENGTH`,
  una vez por proyecto) · Capa 03 · Niveles 2, 7
- **E-1.4 Longitudes y cantidades** — máximo de caracteres por campo y de elementos por lista (`max_length` también en
  `list[...]`) y profundidad máxima del JSON. · Grado: [M] revisión cruzada · Capa 03 · Niveles 7
- **E-1.5 Paginación con tope** — `page_size` con máximo fijo en el servidor (se capa, no se obedece lo que pida el
  cliente). · Grado: AVISA (`LISTADO_SIN_LIMITE`) · Capa 03 · Niveles 3, 7
- **E-1.6 Subida: tipo real** — se decide por los bytes mágicos del fichero (no por la extensión ni por el
  `Content-Type`), con lista blanca de tipos y tamaño máximo. · Grado: AVISA (`SUBIDA_SIN_LIMITE`) · Capa 03 · Niveles 2, 7
- **E-1.7 Subida: nombre y sitio** — nombre generado (`uuid4`) o saneado; guardado FUERA de la carpeta pública y servido
  con `Content-Disposition: attachment` y `X-Content-Type-Options: nosniff`. · Grado: [M] revisión cruzada · Capa 03 ·
  Niveles 2, 4
- **E-1.8 Imágenes reprocesadas** — las imágenes subidas se vuelven a codificar con Pillow (quita metadatos y cargas
  incrustadas) y se fija `Image.MAX_IMAGE_PIXELS` para evitar bombas de descompresión. · Grado: [M] revisión cruzada ·
  Capa 03 · Niveles 2, 7
- **E-1.9 Regex con tope** — nunca una regex sobre texto de la petición sin limitar antes el largo (`Field(max_length=...)`,
  `Query(max_length=...)` o `len()` antes de aplicarla) y sin patrones de backtracking exponencial: cuantificadores
  anidados `(a+)+`, `\s*[:\-]?\s*`, `[a-z0-9._%+-]+@` (usar `email-validator` o una clase sin `+` ni `.` repetidos). ·
  Grado: AVISA (`REGEX_SIN_TOPE`: patrón peligroso, o `re.*` / regex compilada sobre un parámetro de ruta, `body.x`,
  `payload.x` o `request...` sin `len()` ni `max_length`) · Capa 03 · Niveles 2, 7

MALO / BUENO (FastAPI):
```python
# MALO: dict sin validar, lista sin tope, sin límite
@app.post("/pedidos")
def crear(datos: dict): ...

# BUENO
class Pedido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cliente_id: UUID
    lineas: list[Linea] = Field(max_length=100)
    nota: str = Field("", max_length=500)
```
Subida con tipo real:
```python
MAGICOS = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg"}
cab = await f.read(16)
tipo = next((t for m, t in MAGICOS.items() if cab.startswith(m)), None)
if tipo is None:
    raise HTTPException(415, "Tipo de archivo no permitido")
```
Nota JS/Kotlin: en Node, `multer` con `limits.fileSize` y `fileFilter`; el tipo se mira con `file-type`, no con `mimetype`.

## 2. Salida y errores
- **E-2.1 Escapado por contexto** — HTML, atributo, JS y URL se escapan cada uno a su manera; plantillas con autoescape
  activo; nada de `|safe`, `Markup()` ni `innerHTML` con datos del usuario. · Grado: [M] revisión cruzada · Capa 03 ·
  Niveles 2
- **E-2.2 JSON con tipo correcto** — se devuelve `application/json` con modelo de respuesta (`response_model`), solo los
  campos necesarios (nunca el objeto de BD entero: ni hash, ni notas internas). · Grado: [M] revisión cruzada · Capa 03 ·
  Niveles 3, 7
- **E-2.3 Errores genéricos** — al cliente, mensaje genérico + `correlation_id`; el detalle y la traza solo van al log. ·
  Grado: AVISA (`TRAZA_AL_CLIENTE`) · Capa 03 · Niveles 2
- **E-2.4 Sin huellas de versión** — sin `Server` ni `X-Powered-By`; `/docs`, `/redoc` y `/openapi.json` de FastAPI
  desactivados o protegidos en producción (`FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`; también en las
  sub-apps montadas con `app.mount`, p. ej. Flet). · Grado: AVISA (`SIN_CABECERAS`; `DOCS_EXPUESTOS` por cada `FastAPI(...)`
  que no los apaga, salvo que el valor dependa de una variable de entorno o un middleware devuelva 404) · Capa 05 ·
  Niveles 1, 2
- **E-2.5 Debug apagado** — `debug=True`, `reload` y trazas interactivas solo en local. · Grado: AVISA (`DEBUG_ACTIVO`) ·
  Capa 05 · Niveles 1, 2

MALO / BUENO (FastAPI):
```python
# MALO: devuelve el detalle del error y el objeto entero
except Exception as e:
    return {"error": str(e), "usuario": usuario.__dict__}

# BUENO
except Exception:
    cid = uuid4().hex
    log.exception("fallo en crear_pedido", extra={"correlation_id": cid})
    raise HTTPException(500, {"mensaje": "Error interno", "id": cid})
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)  # en producción
```
Nota JS/Kotlin: en Express, `app.disable("x-powered-by")` (o `helmet`) y un manejador de errores final que no envíe `err.stack`.

## 3. Autorización por recurso
- **E-3.1 Filtrar por dueño en la consulta** — cada consulta lleva el propietario/empresa en el propio `WHERE` (no cargar y
  comprobar después si se puede evitar). · Grado: AVISA (`IDOR_SIN_PROPIETARIO`, heurístico; no salta si la ruta llama a una
  auxiliar `*_participante` / `*_propietario` / `*_owner` / `verificar_*` / `comprobar_*` / `exigir_*` pasándole el usuario
  actual) · Capa 03 · Niveles 3, 4
- **E-3.2 404, no 403** — sobre un recurso ajeno se responde 404 para no confirmar que existe. · Grado: QA n2 ·
  Capa 03 · Niveles 3
- **E-3.3 Roles en el servidor** — rol y permisos se comprueban en el servidor en cada petición; ocultar un botón no es
  un control. · Grado: [M] revisión cruzada · Capa 03 · Niveles 3
- **E-3.4 Denegar por defecto** — dependencia global que exige sesión y lista explícita de rutas públicas; una ruta nueva
  nace privada. · Grado: [M] revisión cruzada · Capa 02 · Niveles 3
- **E-3.5 Tests A/B** — test con dos usuarios: A no lee, edita ni borra lo de B (respuesta 404). · Grado: AVISA
  (`SIN_TEST_PERMISOS`, solo comprueba que existan) · Capa 04 · Niveles 3
- **E-3.6 El cliente no es fuente de verdad** — la APK, el front o el escritorio nunca deciden precios, permisos, saldos ni
  estados: el servidor los recalcula con sus datos. · Grado: [M] revisión cruzada · Capa 02 · Niveles 3, 4
- **E-3.7 IDs no adivinables** — UUID en vez de enteros correlativos, como defensa ADICIONAL, nunca como única. ·
  Grado: NOTA · Capa 02 · Niveles 3

MALO / BUENO (FastAPI + SQLAlchemy):
```python
# MALO: cualquiera lee cualquier pedido cambiando el id
pedido = db.get(Pedido, pedido_id)

# BUENO: el dueño va en la consulta; ajeno y no existente dan lo mismo
pedido = db.scalar(select(Pedido).where(Pedido.id == pedido_id, Pedido.empresa_id == usuario.empresa_id))
if pedido is None:
    raise HTTPException(404)
```
Denegar por defecto:
```python
app = FastAPI(dependencies=[Depends(exigir_sesion)])
PUBLICAS = {"/health", "/login", "/registro"}   # lista explícita; exigir_sesion las deja pasar
```

## 4. Autenticación y sesión
- **E-4.1 Hash de contraseñas** — argon2id (p. ej. `time_cost=3, memory_cost=64 MiB, parallelism=4` en `argon2-cffi`) o
  scrypt (N=2^15, r=8, p=1); nunca md5/sha1 ni sha256 simple. · Grado: AVISA (`HASH_DEBIL`) · Capa 03 · Niveles 2
- **E-4.2 Contrapresión del hash** — semáforo que limita los hashes simultáneos para que un aluvión de logins no tumbe la
  CPU; el resto espera o recibe 429. · Grado: [M] revisión cruzada · Capa 03 · Niveles 7
- **E-4.3 Access corto + refresh rotatorio** — access token de ≤15 min; refresh de un solo uso que se rota en cada
  renovación y se guarda como hash en BD (revocable). · Grado: QA n3 · Capa 03 · Niveles 3, 4
- **E-4.4 Detección de reutilización** — si se presenta un refresh ya usado se revoca TODA su familia. · Grado: QA n3 ·
  Capa 03 · Niveles 3, 4
- **E-4.5 Logout real** — cerrar sesión revoca el refresh en el servidor; existe "cerrar todas las sesiones". ·
  Grado: QA n3 · Capa 03 · Niveles 3, 4
- **E-4.6 Cookies de sesión** — `HttpOnly`, `Secure`, `SameSite=Lax` (o `Strict`) y prefijo `__Host-` si se puede. ·
  Grado: AVISA (`COOKIE_SIN_FLAGS`) · Capa 03 · Niveles 2, 3
- **E-4.7 CSRF** — con cookies de sesión, token CSRF o doble envío de cookie en toda petición que cambie estado. ·
  Grado: [M] revisión cruzada · Capa 03 · Niveles 2, 3
- **E-4.8 MFA** — obligatoria en administración; opcional (recomendada) en el resto. · Grado: [M] revisión cruzada ·
  Capa 03 · Niveles 3, 4
- **E-4.9 Contraseñas filtradas** — al registrar o cambiar contraseña se consulta HIBP por rango (k-anonymity: solo
  salen los 5 primeros caracteres del SHA-1); con timeout y política de fallo decidida y escrita (abierto: se acepta si
  HIBP no responde; cerrado: se rechaza; en login normal, abierto). · Grado: [M] revisión cruzada · Capa 03 · Niveles 2
- **E-4.10 No revelar usuarios** — login, registro y recuperación responden igual exista o no la cuenta, y con tiempos
  parecidos (se hace el hash aunque el usuario no exista). · Grado: QA n2 · Capa 03 · Niveles 2, 3
- **E-4.11 Recuperación** — token de un solo uso, corto (minutos) y guardado hasheado; se invalida al usarse y al cambiar
  la contraseña. · Grado: [M] revisión cruzada · Capa 03 · Niveles 3, 4
- **E-4.12 JWT** — algoritmo fijado (`algorithms=["HS256"]`, nunca leído del token ni `none`), firma verificada,
  `exp`, `aud` e `iss` comprobados, clave fuerte desde el entorno. · Grado: BLOQUEA (`SECRETO_DEBIL`) si la clave es un
  literal; el resto [M] · Capa 03 · Niveles 2, 3

HIBP por rango (fallo abierto):
```python
import hashlib, httpx

def contrasena_filtrada(pw: str) -> bool:
    h = hashlib.sha1(pw.encode()).hexdigest().upper()
    try:
        r = httpx.get(f"https://api.pwnedpasswords.com/range/{h[:5]}", timeout=2.0,
                      headers={"Add-Padding": "true"})
        r.raise_for_status()
    except httpx.HTTPError:
        return False                      # fallo abierto: no bloquear el registro si HIBP cae
    return any(l.split(":")[0] == h[5:] and int(l.split(":")[1]) > 0 for l in r.text.splitlines())
```
JWT:
```python
# MALO
datos = jwt.decode(token, options={"verify_signature": False})
# BUENO
datos = jwt.decode(token, SECRET, algorithms=["HS256"], audience="api", issuer="nova")
```
Nota JS/Kotlin: en `jsonwebtoken` pasar siempre `algorithms: ["HS256"]` en `verify`; en Android, tokens en
Keystore/EncryptedSharedPreferences (ver §15).

## 5. Límites y antiabuso
- **E-5.1 Límite por IP y por cuenta** — rate limiting en login, registro, recuperación, búsqueda, exportaciones y API
  en general: por IP Y por cuenta (la IP sola cae con proxies rotativos; la cuenta sola no frena un barrido). ·
  Grado: AVISA (`SIN_RATE_LIMIT`, `LOGIN_SIN_LIMITE`, `RUTA_SENSIBLE_SIN_LIMITE`) · Capa 03 · Niveles 2, 3, 7
- **E-5.2 Bloqueo progresivo** — espera exponencial por cuenta tras fallos (1 s, 2 s, 4 s... con tope); nada de bloqueo
  permanente que permita a un atacante dejar fuera a otra persona. · Grado: QA n3 · Capa 03 · Niveles 3, 4
- **E-5.3 429 con Retry-After** — superado el límite, 429 y cabecera `Retry-After`. · Grado: QA n2 · Capa 03 · Niveles 2, 7
- **E-5.4 Honeypot y Turnstile** — campo oculto que un humano no rellena; Turnstile se valida en el servidor
  (`siteverify` con timeout, comprobando `success`, `hostname` y `action`); el token del cliente no vale por sí solo. ·
  Grado: [M] revisión cruzada · Capa 03 · Niveles 7
- **E-5.5 Idempotencia** — pagos y creaciones aceptan `Idempotency-Key` guardada con `UNIQUE`; repetir la petición
  devuelve el resultado anterior, no duplica. · Grado: QA n2 · Capa 03 · Niveles 3, 7
- **E-5.6 Almacén compartido** — con más de un proceso, los límites viven en Redis o BD, no en memoria del proceso. ·
  Grado: [M] revisión cruzada · Capa 02 · Niveles 7

```python
from slowapi import Limiter
def clave(request):                      # por usuario si hay sesión; si no, por IP
    return getattr(request.state, "usuario_id", None) or request.client.host
limiter = Limiter(key_func=clave, storage_uri="redis://localhost:6379")

@app.post("/login")
@limiter.limit("5/minute")
async def login(request: Request, datos: LoginIn): ...
```
Nota JS/Kotlin: `express-rate-limit` con `keyGenerator` y almacén Redis (`rate-limit-redis`).

## 6. IP y proxies
- **E-6.1 No fiarse de X-Forwarded-For** — solo se usa detrás de proxies de confianza configurados (Plesk, nginx,
  Cloudflare); en caso contrario cualquiera falsea su IP y evita el límite. · Grado: AVISA (`XFF_SIN_PROXY`) · Capa 05 ·
  Niveles 2, 7
- **E-6.2 Configurar el proxy** — uvicorn con `--proxy-headers --forwarded-allow-ips=<IP del proxy>`; Flask con
  `ProxyFix(x_for=1)` y el número exacto de saltos. Nunca `--forwarded-allow-ips="*"` (ni `FORWARDED_ALLOW_IPS=*` ni
  `forwarded_allow_ips="*"`) en Dockerfile, compose, Procfile, `.service`, scripts, `.toml`/`.ini` o `.py`: es lo mismo que
  no configurar nada. · Grado: AVISA (`XFF_SIN_PROXY`) y BLOQUEA (`XFF_COMODIN`) · Capa 05 · Niveles 2, 7, 8
- **E-6.3 Cloudflare** — `CF-Connecting-IP` solo si el origen únicamente acepta tráfico de Cloudflare (firewall/lista de
  rangos); si no, es falsificable. · Grado: [M] revisión cruzada · Capa 05 · Niveles 8
- **E-6.4 La IP correcta** — la que añadió TU proxy (la de la derecha de la cadena), no la primera. · Grado: QA n2 ·
  Capa 03 · Niveles 2, 7
- **E-6.5 Anonimizar en logs** — truncar a /24 (IPv4) o /48 (IPv6), o hash con sal rotatoria (RGPD). · Grado: [M]
  revisión cruzada · Capa 06 · Niveles 1

```python
# MALO: la primera IP la pone el cliente
ip = request.headers["x-forwarded-for"].split(",")[0]
# BUENO: uvicorn --proxy-headers --forwarded-allow-ips=10.0.0.5 ya deja la IP real en request.client.host
ip = request.client.host
# Flask
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)   # 1 = un único proxy delante
```

## 7. Caché
- **E-7.1 Nada privado en caché compartida** — respuestas con sesión o datos de usuario llevan
  `Cache-Control: private, no-store`; middleware que lo pone por defecto en rutas autenticadas. · Grado: AVISA
  (`CACHE_PRIVADA`) · Capa 03 · Niveles 3, 4
- **E-7.2 Claves de caché completas** — la clave incluye todo lo que varía (usuario, idioma, empresa, rol). · Grado: [M]
  revisión cruzada · Capa 03 · Niveles 3
- **E-7.3 Vary correcto** — `Vary: Authorization, Cookie, Accept-Encoding` donde la respuesta cambie según ellos. ·
  Grado: [M] revisión cruzada · Capa 03 · Niveles 3, 4
- **E-7.4 Sin envenenamiento** — no usar `X-Forwarded-Host`, `X-Host` ni `Host` sin validar para construir URLs, enlaces
  de recuperación o claves de caché; lista blanca de hosts (`TrustedHostMiddleware` / `ALLOWED_HOSTS`). · Grado: [M]
  revisión cruzada · Capa 03 · Niveles 4
- **E-7.5 Invalidar y caducar** — se invalida al cambiar el dato; TTL razonables y escritos. · Grado: [M] revisión
  cruzada · Capa 03 · Niveles 3
- **E-7.6 CDN** — no cachea `/api` ni rutas con `Set-Cookie`. · Grado: [M] revisión cruzada · Capa 05 · Niveles 8

```python
@app.middleware("http")
async def no_cache_privado(request, call_next):
    resp = await call_next(request)
    if request.headers.get("authorization") or "session" in request.cookies:
        resp.headers["Cache-Control"] = "private, no-store"
    return resp
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["app.ejemplo.es"])
```

## 8. Cabeceras de seguridad
- **E-8.1 CSP** — sin `unsafe-inline`; si hace falta script en línea, `nonce` por respuesta. · Grado: AVISA
  (`SIN_CABECERAS`) · Capa 03 · Niveles 1, 2
- **E-8.2 HSTS** — `max-age` largo, `includeSubDomains` y `preload` cuando toque (solo con HTTPS en todo el dominio). ·
  Grado: AVISA (`SIN_CABECERAS`) · Capa 05 · Niveles 1
- **E-8.3 Resto de cabeceras** — `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`,
  `frame-ancestors 'none'` (y `X-Frame-Options: DENY` por compatibilidad), `Permissions-Policy` mínima. · Grado: AVISA
  (`SIN_CABECERAS`) · Capa 03 · Niveles 1, 2
- **E-8.4 CORS con lista** — orígenes explícitos; nunca `*` con credenciales. · Grado: BLOQUEA (`CORS_CREDENCIALES`);
  `*` sin credenciales AVISA (`CORS_ABIERTO`) · Capa 03 · Niveles 2, 3
- **E-8.5 Sin Server / X-Powered-By** — ver E-2.4. · Grado: AVISA (`SIN_CABECERAS`) · Capa 05 · Niveles 1

```python
CABECERAS = {
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
@app.middleware("http")
async def cabeceras(request, call_next):
    resp = await call_next(request)
    resp.headers.update(CABECERAS)
    return resp
```
Nota JS/Kotlin: en Node, `helmet()` pone casi todo; la CSP se ajusta a mano.

## 9. SSRF, inyección y deserialización
- **E-9.1 SQL parametrizado** — siempre parámetros u ORM, también en `LIKE`; `ORDER BY` con lista blanca de columnas. ·
  Grado: AVISA (`SQL_CONCATENADO`) · Capa 03 · Niveles 2
- **E-9.2 Nada de ejecución dinámica** — ni `eval`, `exec`, `pickle`, `marshal` ni `yaml.load` con datos externos (usa
  `json`, `yaml.safe_load`, Pydantic). · Grado: AVISA (`DESERIALIZACION_INSEGURA`); BLOQUEA si el dato viene de la
  petición · Capa 03 · Niveles 2, 4
- **E-9.3 Procesos** — `subprocess` con lista de argumentos y sin `shell=True`. · Grado: AVISA
  (`DESERIALIZACION_INSEGURA`); BLOQUEA si viene de la petición · Capa 03 · Niveles 2
- **E-9.4 SSRF** — URLs salientes con lista blanca de hosts; resolver el DNS y bloquear IP privadas, loopback,
  link-local y metadatos (`169.254.169.254`); sin seguir redirecciones a otros hosts. · Grado: [M] revisión cruzada ·
  Capa 03 · Niveles 2, 4, 8
- **E-9.5 Plantillas** — Jinja2 con autoescape; nunca `render_template_string` con datos del usuario. · Grado: [M]
  revisión cruzada · Capa 03 · Niveles 2
- **E-9.6 Path traversal** — resolver la ruta y comprobar que queda dentro de la carpeta base. · Grado: [M] revisión
  cruzada · Capa 03 · Niveles 2
- **E-9.7 XXE** — XML con `defusedxml`. · Grado: [M] revisión cruzada · Capa 03 · Niveles 2
- **E-9.8 Redirección abierta** — el destino (`next=`, `redirect=`) se valida con lista blanca. · Grado: [M] revisión
  cruzada · Capa 03 · Niveles 2

MALO / BUENO:
```python
# MALO
db.execute(f"SELECT * FROM clientes WHERE nombre LIKE '%{q}%' ORDER BY {orden}")
# BUENO
COLUMNAS = {"nombre", "creado"}
orden = orden if orden in COLUMNAS else "nombre"
db.execute(text(f"SELECT * FROM clientes WHERE nombre LIKE :q ORDER BY {orden}"), {"q": f"%{q}%"})
```
SSRF y path traversal:
```python
def url_permitida(url: str) -> bool:
    u = urlparse(url)
    if u.scheme != "https" or u.hostname not in HOSTS_OK:
        return False
    for *_, (ip, *_) in socket.getaddrinfo(u.hostname, 443):
        a = ipaddress.ip_address(ip)
        if a.is_private or a.is_loopback or a.is_link_local or a.is_reserved:
            return False
    return True                                   # y httpx con follow_redirects=False

ruta = (BASE / nombre).resolve()
if not ruta.is_relative_to(BASE):
    raise HTTPException(404)
```
Nota JS/Kotlin: en Node, `child_process.execFile` (no `exec`) y `path.resolve` + `startsWith(base + path.sep)`.

## 10. Secretos y configuración
- **E-10.1 Entorno, no literales** — secretos en variables de entorno (o gestor de secretos); ningún literal en el
  código. · Grado: BLOQUEA (`SECRETO`, `SECRETO_DEBIL`: `SECRET_KEY`/`JWT_SECRET` con literal) · Capa 03 · Niveles 1, 2
- **E-10.2 Debug apagado** — `DEBUG` apagado en producción. · Grado: AVISA (`DEBUG_ACTIVO`) · Capa 05 · Niveles 1
- **E-10.3 `.env` fuera de git y de lo público** — en `.gitignore`, fuera de la raíz pública; `.env.example` con nombres y
  sin valores. · Grado: AVISA (`ENV_SIN_IGNORAR`, `PREFIJO_PUBLICO`) · Capa 03 · Niveles 1
- **E-10.4 Falla si falta** — la app arranca y FALLA si falta un secreto; nada de valores por defecto. · Grado: [M]
  revisión cruzada · Capa 03 · Niveles 1
- **E-10.5 Rotación** — secretos rotables; un secreto que pasó por un chat, un repo o un log se rota de inmediato (no basta
  con borrarlo). · Grado: BLOQUEA (`SECRETO_HISTORIAL`) si está en el historial · Capa 06 · Niveles 1
- **E-10.6 Claves por entorno** — claves distintas en local, staging y producción. · Grado: [M] revisión cruzada ·
  Capa 05 · Niveles 9
- **E-10.7 Mínimo privilegio en BD** — el usuario de la app no tiene `DROP`, `GRANT` ni `ALTER`; migraciones con otro
  usuario. · Grado: [M] revisión cruzada · Capa 02 · Niveles 4, 5

```python
# MALO
SECRET_KEY = "cambiame123"
# BUENO: falla al arrancar si falta
SECRET_KEY = os.environ["SECRET_KEY"]
if len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY demasiado corta")
```

## 11. Escalabilidad y resiliencia
- **E-11.1 Pool de conexiones** — `pool_size`, `max_overflow`, `pool_timeout`, `pool_pre_ping=True` y `pool_recycle`
  menor que el `wait_timeout` de MariaDB. · Grado: [M] revisión cruzada · Capa 02 · Niveles 7
- **E-11.2 Índices** — uno por cada consulta frecuente, en las FK y en las columnas de filtro por propietario. · Grado: [M]
  revisión cruzada · Capa 02 · Niveles 7
- **E-11.3 Paginación obligatoria** — todo listado con tope (ver E-1.5). · Grado: AVISA (`LISTADO_SIN_LIMITE`) · Capa 03 ·
  Niveles 7
- **E-11.4 Sin N+1** — `selectinload` / `joinedload` en relaciones que se recorren. · Grado: [M] revisión cruzada ·
  Capa 03 · Niveles 7
- **E-11.5 Timeouts en todo** — en BD y en cada llamada externa (`httpx.get(..., timeout=5)`). · Grado: AVISA
  (`HTTP_SIN_TIMEOUT`) · Capa 03 · Niveles 7
- **E-11.6 Reintentos prudentes** — backoff exponencial con jitter, solo en operaciones idempotentes. · Grado: [M]
  revisión cruzada · Capa 03 · Niveles 7
- **E-11.7 Circuit breaker** — para dependencias externas, uno sencillo (abrir tras N fallos, probar tras un tiempo). ·
  Grado: [M] revisión cruzada · Capa 02 · Niveles 7, 8
- **E-11.8 Colas para lo pesado** — exportaciones, correos e imágenes salen de la petición. · Grado: [M] revisión
  cruzada · Capa 02 · Niveles 7
- **E-11.9 Sin estado en el proceso** — sesiones, límites y cachés en BD/Redis para poder escalar a varios procesos. ·
  Grado: [M] revisión cruzada · Capa 02 · Niveles 7
- **E-11.10 WebSocket** — autenticación en el handshake, límite de conexiones por usuario, tamaño máximo de mensaje y
  ping/timeout. · Grado: [M] revisión cruzada · Capa 03 · Niveles 3, 7
- **E-11.11 Apagado ordenado** — al recibir SIGTERM se dejan de aceptar peticiones, se terminan las en curso y se cierran
  conexiones. · Grado: [M] revisión cruzada · Capa 05 · Niveles 7

```python
engine = create_engine(URL, pool_size=10, max_overflow=5, pool_timeout=10,
                       pool_pre_ping=True, pool_recycle=1800)   # wait_timeout de MariaDB > 1800 s
r = httpx.get(url, timeout=httpx.Timeout(5.0, connect=3.0))
```

## 12. Logs y auditoría
- **E-12.1 Eventos de seguridad** — login fallido y correcto, bloqueo, cambio de contraseña/permisos/rol, borrados,
  exportaciones y uso de admin, con quién, qué, cuándo, IP anonimizada y `correlation_id`, en JSON. · Grado: [M] revisión
  cruzada · Capa 06 · Niveles 3, 4
- **E-12.2 Sin secretos ni datos personales** — nunca contraseñas, tokens, cookies, tarjetas ni datos personales en claro. ·
  Grado: AVISA (`LOG_SECRETO`) · Capa 03 · Niveles 1, 2
- **E-12.3 Sin inyección de líneas** — los valores del usuario se escapan o van como campo JSON (no se pegan en una línea
  de texto). · Grado: [M] revisión cruzada · Capa 03 · Niveles 2
- **E-12.4 Los logs son DATO** — si un agente o un LLM los lee, no ejecuta nada de lo que contengan. · Grado: [M]
  revisión cruzada · Capa 06 · Niveles 4
- **E-12.5 Retención limitada** — plazo escrito y borrado automático. · Grado: [M] revisión cruzada · Capa 06 · Niveles 1
- **E-12.6 Alertas** — muchos 401/403/404 desde una IP y picos de `POST /login`. · Grado: [M] revisión cruzada ·
  Capa 06 · Niveles 7, 8

```python
log.info("login_fallido", extra={"evento": "login_fallido", "usuario_id": uid,
         "ip": anonimizar(ip), "correlation_id": cid})      # JSON; sin la contraseña ni el token
```

## 13. Dependencias
- **E-13.1 Versiones fijadas** — lock con hashes (`requirements` con `--hash`, `uv.lock`, `poetry.lock`,
  `package-lock.json`). · Grado: AVISA (`LOCKFILE`) · Capa 03 · Niveles 1
- **E-13.2 Auditoría en cada entrega** — `pip-audit`, `osv-scanner`, `npm audit`; si no se pudo ejecutar, se dice. ·
  Grado: AVISA (`DEPENDENCIAS`) · Capa 04 · Niveles 1
- **E-13.3 Actualización periódica** — revisión mensual de parches de seguridad. · Grado: [M] revisión cruzada ·
  Capa 06 · Niveles 1
- **E-13.4 Paquete nuevo comprobado** — existe, mantenedor conocido y antigüedad razonable (slopsquatting: los LLM
  inventan nombres que alguien puede registrar). · Grado: [M] revisión cruzada · Capa 03 · Niveles 1
- **E-13.5 Instalar sin scripts** — en CI, `--ignore-scripts` donde se pueda. · Grado: [M] revisión cruzada · Capa 05 ·
  Niveles 1, 8

## 14. Si la app lleva un LLM dentro
(OWASP Top 10 para LLM 2025.)
- **E-14.1 Permisos mínimos de herramientas** — el modelo solo puede llamar a lo imprescindible, con las credenciales del
  usuario, no las del sistema. · Grado: [M] revisión cruzada · Capa 02 · Niveles 3, 4
- **E-14.2 Confirmación humana** — antes de acciones con efecto (enviar, borrar, pagar) confirma una persona. · Grado: [M]
  revisión cruzada · Capa 03 · Niveles 4
- **E-14.3 Límite de coste** — tope de tokens y de gasto por usuario y por día, y alerta. · Grado: [M] revisión cruzada ·
  Capa 03 · Niveles 7
- **E-14.4 Salida = dato no confiable** — se escapa, se valida con esquema y NUNCA va a `eval`, SQL ni shell. · Grado:
  AVISA (`DESERIALIZACION_INSEGURA`) · Capa 03 · Niveles 2, 4
- **E-14.5 Inyección de prompt indirecta** — documentos, webs y correos que lee el modelo se tratan como datos, sin
  autoridad para dar órdenes. · Grado: [M] revisión cruzada · Capa 03 · Niveles 4
- **E-14.6 Sin secretos en el prompt de sistema** — se asume que acaba filtrándose. · Grado: [M] revisión cruzada ·
  Capa 03 · Niveles 1, 4
- **E-14.7 Registro de llamadas** — prompt, herramienta, resultado y usuario, sin secretos. · Grado: [M] revisión
  cruzada · Capa 06 · Niveles 4

## 15. Por tipo de software
**Web (HTML/JS)**
- CSP estricta, SRI en scripts de CDN (`SRI_CDN`), cookies con flags y CSRF (E-4.6, E-4.7, E-8.1).
- Escapado por contexto; nada de `innerHTML` ni `eval` con datos (E-2.1, E-9.2).
- Nada secreto en el bundle ni con prefijo público (`PREFIJO_PUBLICO`).
- `localStorage` no es sitio para tokens de sesión: cookie `HttpOnly`.

**API / backend**
- Esquema en todo borde, `extra="forbid"`, tope de cuerpo y de `page_size` (§1).
- Dependencia global de sesión y lista de rutas públicas; filtro por dueño en cada consulta (§3).
- Rate limit por IP y por cuenta en Redis; `Idempotency-Key` en pagos (§5).
- `/docs` apagadas o protegidas en producción; errores genéricos con id (§2).
- Pool, índices, timeouts y colas (§11); logs de seguridad en JSON (§12).

**Cliente-servidor (front propio + API)**
- El servidor es la única fuente de verdad: el cliente muestra, el servidor decide (E-3.6).
- CORS con lista de orígenes; con cookies, `SameSite` y CSRF; con tokens, access corto + refresh rotatorio (§4, §8).
- Contrato versionado (OpenAPI) y pruebas A/B contra el servicio local.
- La misma regla se aplica a WebSocket: handshake autenticado, límites y ping (E-11.10).

**APK (Android)**
- Lógica sensible en el backend; la app nunca es fuente de verdad (precios, permisos, saldos, estados).
- Play Integrity (verificada en el servidor) para frenar clientes falsos, sabiendo que no es infalible.
- R8 activado en release; sin `debuggable` ni `allowBackup` en el manifiesto.
- Tokens en Keystore / `EncryptedSharedPreferences`; nunca en `SharedPreferences` en claro ni en el código.
- `network_security_config` sin cleartext; certificate pinning con cuidado (copia de pin de reserva y plan de rotación, o
  la app queda inservible).
- La API limita por cuenta y por dispositivo: el cliente se puede reescribir.

**Escritorio (Flet / Electron)**
- Sin secretos en el binario ni en el paquete: lo que se instala lo lee cualquiera (`SECRETO`).
- La autorización vive en el servidor; la app de escritorio solo pinta.
- Electron: `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, CSP y sin cargar contenido remoto.
- Actualizaciones firmadas y verificadas antes de aplicarse; instalador firmado.
- Datos del usuario en su carpeta (no en la de instalación); sin abrir puertos locales sin autenticar.

## 16. Checklist rápida (una línea por sección, para pegar en un PR; el detalle está en cada E-x.y)
- [ ] §1 Entrada: esquema con límites y `extra="forbid"`, lista blanca, tope de cuerpo y de `page_size`, subidas con tipo real, nombre uuid y límite de tamaño, regex solo sobre texto con `max_length` y sin ReDoS (`REGEX_SIN_TOPE`, `CUERPO_SIN_LIMITE`)
- [ ] §2 Salida: escapado por contexto, `response_model` mínimo, errores genéricos con `correlation_id`, sin `Server`/`X-Powered-By` ni `/docs`, `/redoc`, `/openapi.json` en producción (`DOCS_EXPUESTOS`)
- [ ] §3 Autorización: consulta filtrada por propietario, 404 sobre lo ajeno (las auxiliares `*_participante`/`verificar_*` que reciben al usuario cuentan), roles en el servidor, denegar por defecto, tests A/B
- [ ] §4 Sesión: argon2id/scrypt, access corto + refresh rotatorio, logout real, cookies `HttpOnly`/`Secure`/`SameSite`, CSRF, MFA admin, JWT con algoritmo fijado
- [ ] §5 Antiabuso: rate limit por IP y cuenta (Redis), bloqueo progresivo, 429 con `Retry-After`, `Idempotency-Key`
- [ ] §6 IP: proxies de confianza configurados; nunca `--forwarded-allow-ips=*` (`XFF_COMODIN`, BLOQUEA); nunca la primera IP de `X-Forwarded-For`; IP anonimizada en logs
- [ ] §7 Caché: `private, no-store` en lo privado, claves con usuario, `Vary`, hosts en lista blanca, el CDN no cachea `/api`
- [ ] §8 Cabeceras: CSP sin `unsafe-inline`, HSTS, `nosniff`, `frame-ancestors`, CORS con lista y nunca `*` con credenciales
- [ ] §9 Inyección: SQL parametrizado, sin `eval`/`pickle`/`yaml.load`/`shell=True` con datos, SSRF con lista, rutas dentro de la base, `defusedxml`
- [ ] §10 Secretos: del entorno y sin valor por defecto, `.env` ignorado, rotación, claves por entorno, usuario de BD sin `DROP`/`GRANT`
- [ ] §11 Resiliencia: pool, índices, sin N+1, timeouts en todo, reintentos idempotentes, colas, sin estado en el proceso, apagado ordenado
- [ ] §12 Logs: eventos de seguridad en JSON, sin secretos ni datos personales, sin inyección de líneas, retención y alertas
- [ ] §13 Dependencias: lock fijado, auditoría en cada entrega, paquete nuevo comprobado, `--ignore-scripts` en CI
- [ ] §14 LLM: herramientas mínimas, confirmación humana, tope de coste, salida = dato no confiable, sin secretos en el prompt
