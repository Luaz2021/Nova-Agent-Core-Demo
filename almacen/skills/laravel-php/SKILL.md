---
name: laravel-php
description: "Laravel y PHP seguros para Nova (cualquier proyecto Laravel; tambien en Plesk compartido sin SSH ni procesos fijos, con MariaDB 10.3): que Laravel usar, versiones con fecha de soporte, estructura, checklist de seguridad con codigo bueno y malo, despliegue en Plesk, scheduler y colas desde cron, chat por polling o Pusher, tests contra MariaDB 10.3 y mantenimiento. Usar al programar, revisar o desplegar cualquier proyecto Laravel/PHP (.php, .blade.php, composer.json, artisan)."
---

# Laravel y PHP (17/12/2026)

Datos consultados en php.net, laravel.com y GitHub el 17/12/2026, salvo que se diga otra fecha.
**Todo CVE de 2026 esta por "verificar": no lo cites como hecho sin mirar GitHub Security Advisories
de `laravel/framework` y Packagist.** Laravel y PHP sacan parches casi cada semana: antes de empezar, `composer outdated` y `composer audit`.

## Alcance
Esta skill vale para **Laravel en general** en Nova, con una parte propia para hosting compartido (Plesk, sin SSH ni procesos fijos).

## Que Laravel usar (laravel.com/php, /go y /rust, consultadas el 17/12/2026)
- Laravel anuncia tres variantes: **Laravel PHP** (Laravel 13, PHP 8.3-8.5), **Laravel Go** (framework nuevo, binario unico, Go 1.27 o superior) y **Laravel Rust** (framework nuevo, binario nativo).
- **Hosting compartido o Plesk, sin SSH ni procesos persistentes: solo vale Laravel PHP.**
- Go y Rust necesitan un servidor Linux que ejecute el binario como proceso fijo (VPS, Docker o Laravel Cloud).
- Pendiente: skill propia para Laravel Go y Rust cuando haga falta. Esta skill sigue centrada en PHP.

## Antes de programar (cadena de construccion)
Esto es software con usuarios y datos: aplica `nova-construccion` entera (encargo con SECCION TECNICA, `ARQUITECTURA.md`, capas,
revisor al commit). Las reglas de PHP/Laravel las caza `revisor_construccion.py` (lee `.php` y `.blade.php`):

```
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/construccion/revisor_construccion.py" "<carpeta>" --quien nova
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/seguridad/nova_seguridad.py" "<carpeta>"   # semgrep, gitleaks, composer audit
```
Sin Composer instalado, `composer audit` queda en **PARCIAL**: las dependencias PHP NO estan revisadas (nunca es "limpio").

## Versiones y soporte (consultado 17/12/2026; php.net y laravel.com/docs)
| Pieza | Estado |
|---|---|
| PHP 8.2 | solo seguridad; **fin 31/12/2026**: no empezar nada nuevo en 8.2 |
| PHP 8.3 | solo seguridad hasta **31/12/2027** |
| PHP 8.4 / 8.5 | seguridad hasta 31/12/2028 / 31/12/2029 |
| Laravel 11 | **sin soporte** (seguridad acabo el 12/03/2026) |
| Laravel 12 | PHP 8.2-8.5; bugs acabaron el 13/08/2026; seguridad hasta **24/02/2027** |
| Laravel 13 | PHP 8.3-8.6; publicado 17/03/2026; seguridad hasta **17/03/2028** |
| MariaDB | la doc de Laravel 12 pide "10.3+"; muchos hostings compartidos siguen en 10.3. Para Laravel 13 no se ha confirmado el minimo: **verificar** antes de elegir 13 |

Recomendacion: Laravel 13 si MariaDB lo acepta; si no, Laravel 12 sabiendo que su seguridad caduca el 24/02/2027 (planificar la subida).
MariaDB 10.3 ya no recibe parches del proyecto MariaDB: decirselo al usuario para que lo pida al hosting. El revisor avisa (`FRAMEWORK_SIN_SOPORTE`)
si `composer.json` pide Laravel 11 o anterior.

## Estructura de un proyecto Laravel
```text
app/Http/Controllers/    controladores finos (validar, autorizar, llamar al servicio)
app/Http/Requests/       FormRequest: validacion + authorize()
app/Models/              Eloquent, SIEMPRE con $fillable
app/Policies/            una por modelo con datos de usuario
app/Services/            logica de negocio (la capa que Flet llamaria "servicios")
bootstrap/app.php        middleware (trustProxies, throttle) en Laravel 11+
config/ routes/ resources/views/ database/migrations/
public/                  UNICO directorio que ve internet (document root)
storage/ bootstrap/cache escribibles; fuera del web root
tests/                   Pest o PHPUnit
.env                     fuera de git; .env.example con marcadores, sin claves
composer.json + composer.lock  los dos en git
```

## Checklist de seguridad (lo que caza el revisor entre parentesis)
1. **`.env` y debug.** `APP_DEBUG=false` en produccion; `config/app.php` con `env('APP_DEBUG', false)` (`DEBUG_ACTIVO` BLOQUEA).
   Con debug activo, Ignition filtraba RCE (CVE-2021-3129, antiguo). `APP_KEY` nunca en el repo (`APP_KEY_EN_REPO` BLOQUEA): quien la tiene
   descifra cookies y, por deserializacion, llega a RCE. Si se filtro: `php artisan key:generate` y cerrar todas las sesiones.
   Nada de `.env`, `phpinfo.php`, `eval-stdin.php` ni `.sql` dentro de `public/` (`PHP_ARCHIVO_EXPUESTO`).
2. **SQL con bindings.**
   ```php
   // MAL (SQL_CONCATENADO BLOQUEA)
   Nota::whereRaw("titulo like '%$q%'")->get();
   DB::select("select * from notas where id = $id");
   // BIEN
   Nota::whereRaw('titulo like ?', ["%$q%"])->get();
   Nota::where('titulo', 'like', "%$q%")->get();
   // ORDER BY dinamico: lista blanca, nunca el valor directo
   $col = in_array($request->orden, ['titulo', 'created_at'], true) ? $request->orden : 'created_at';
   ```
3. **Asignacion masiva.** `$fillable` con lista cerrada y `$request->validated()` (`ASIGNACION_MASIVA`).
   ```php
   // MAL: protected $guarded = [];   Nota::create($request->all());
   // BIEN
   protected $fillable = ['titulo', 'cuerpo'];
   Nota::create($request->validated());
   ```
4. **Autorizacion (IDOR).** Toda ruta que escribe va con `auth`, y todo registro propio se comprueba con policy (`RUTA_ESCRITURA_SIN_AUTH`, `IDOR_SIN_PROPIETARIO`).
   ```php
   // MAL: return Nota::findOrFail($id);
   // BIEN
   $nota = $request->user()->notas()->findOrFail($id);      // acotado al usuario
   $this->authorize('view', $nota);                          // o policy
   Route::middleware('auth')->group(fn () => Route::resource('notas', NotaController::class)); // + authorizeResource en el controlador
   ```
5. **Blade.** `{{ $x }}` escapa; `{!! $x !!}` no (`BLADE_SIN_ESCAPAR` AVISA). Si hace falta HTML, sanitizarlo (`Purifier`, `e()`), no confiar.
   Nunca `echo $_GET[...]`, `extract($_REQUEST)` (`PHP_ENTRADA_DIRECTA`).
6. **Funciones peligrosas** (`PHP_EJECUCION_PELIGROSA` BLOQUEA): `unserialize`, `eval`, `exec`, `shell_exec`, `system`, `passthru`, `proc_open`, `popen`
   e `include/require` con variable. `unserialize($x)` -> `json_decode($x, true)`; `include $vista` -> `view('vista')`. Si de verdad hace falta un comando
   fijo, `escapeshellarg()` y excepcion con motivo en `.revisor_excepciones`.
7. **Login y registro con limite.** `Route::post('/login', ...)->middleware('throttle:login')` y `RateLimiter::for('login', ...)` (`LOGIN_SIN_LIMITE`).
   Contrasenas con `Hash::make()` (nunca `md5`/`sha1`: `HASH_DEBIL`).
8. **Subidas** (`SUBIDA_PHP_INSEGURA`): validar `'file|mimes:pdf,png|max:2048'` (no solo `file`/`image`), guardar con `->store('docs')` (disco privado),
   servir por una ruta con permisos, nombre aleatorio (Laravel ya lo genera). Nunca `move(public_path(...))` ni `move_uploaded_file` con el nombre del cliente:
   un `.php` subido se ejecuta.
9. **Proxies.** `trustProxies(at: '*')` = X-Forwarded-For falsificable (es el `XFF_COMODIN` de PHP, BLOQUEA). Poner la IP del proxy o del WAF de Plesk.
10. **CORS y cookies.** `allowed_origins` con origenes concretos si `supports_credentials` es true (`CORS_CREDENCIALES` BLOQUEA); `SESSION_SECURE_COOKIE=true`,
   `http_only` true, `same_site` lax o strict (`COOKIE_SIN_FLAGS`).
11. **TLS.** Nada de `Http::withoutVerifying()` ni `'verify' => false` (`PHP_TLS_DESACTIVADO`).
12. **Sanctum frente a Passport.** Para una app propia con SPA/movil, Sanctum; no reinventar autenticacion. Comprobado el 22/12/2026 en GitHub:
    - **CVE-2026-114509 (critico, GHSA-f9x3-7vq9-cph6):** con MySQL/MariaDB, el guard `token` de Laravel deja entrar como otro usuario.
      Minimo **13.29.0, 12.68.0, 11.56.1 o 10.50.4**. Buscar `'driver' => 'token'` en `config/auth.php`.
    - **CVE-2026-39976 (alto, GHSA-349c-2h2f-mxf6):** Passport 13 confunde un token de maquina con un usuario. Minimo **13.7.1**.
13. **Logs sin datos personales** (ni contrasenas, tokens, DNI), `php artisan config:cache` y `route:cache` en produccion (no usar `env()` fuera de `config/`).
14. **Cabeceras de seguridad** (CSP, X-Frame-Options, nosniff) por middleware si el WAF no las pone; **Larastan/PHPStan** y **Pint** si el proyecto los trae.

## Despliegue en Plesk compartido (sin SSH, sin Node/Docker, sin procesos fijos)
- **Document root = `/public`** del proyecto (no la carpeta raiz): ajustes de hosting del dominio. Nada fuera de `public/` debe responder por URL.
- **Git de Plesk** + "Additional Deployment Actions": `composer install --no-dev --optimize-autoloader`, `php artisan migrate --force`,
  `php artisan config:cache && php artisan route:cache && php artisan view:cache`. En un foro de Plesk (no es documentacion oficial) dicen que el PATH
  de esas acciones es restringido: usar **rutas absolutas** a `php` y `composer` y comprobarlo en el Plesk real (pedirselo al usuario; no tocar el servidor sin permiso).
- Permisos: `storage/` y `bootstrap/cache/` escribibles por el usuario de PHP-FPM, nada mas.
- `open_basedir` y `disable_functions` pueden estar activos (`exec` y compania suelen estar desactivadas: otra razon para no usarlas). El WAF (ModSecurity)
  puede bloquear peticiones legitimas con HTML o SQL en el cuerpo: probar los formularios con texto real.
- php.ini de produccion: `display_errors=Off`, `log_errors=On`, `expose_php=Off`, `session.cookie_httponly=1`, `session.cookie_secure=1`.
- Alternativa VPS: PHP-FPM + nginx con root en `public/`, `supervisor` para `queue:work`, Reverb posible.
- Confirmar con el hosting si el servidor es Linux o Windows (PHP-CGI sobre Windows tuvo CVE-2024-4577; corregido en PHP 8.1.29, 8.2.20 y 8.3.8).

## Scheduler y colas sin procesos fijos
- Una sola entrada de cron cada minuto:
  `* * * * * cd /ruta/proyecto && /ruta/php artisan schedule:run >> /dev/null 2>&1`. Evitar tareas de subminuto (mantienen `schedule:run` vivo).
- Colas: `QUEUE_CONNECTION=database` y otra entrada de cron: `* * * * * cd /ruta && /ruta/php artisan queue:work --stop-when-empty --max-time=55`
  (la parte `--max-time=55` es propuesta nuestra, no documentada: probarla). `queue:restart` y `withoutOverlapping` necesitan una cache `database` o similar.
- Rutas absolutas siempre, y el cron en el usuario de la suscripcion.

## Tiempo real sin procesos fijos (un chat, por ejemplo)
**Laravel Reverb no se puede usar** (necesita un proceso persistente). Dos opciones; decide el usuario:
1. **Polling** (cada 3-5 s): sin servicios externos, funciona en cualquier hosting. Coste: peticiones por usuario y carga en MariaDB. Mitigar con
   un endpoint "mensajes desde id/updated_at X", indices, intervalos que crecen cuando no hay actividad, y `throttle` generoso en esa ruta.
2. **Pusher Channels** (plan gratuito: 200.000 mensajes/dia y 100 conexiones simultaneas, segun su pagina; **verificar precios**). Canales privados con
   autorizacion del servidor (`routes/channels.php`); las claves van en `.env`, **nunca en el JS**; la clave secreta jamas al cliente.

## Tests y QA
- Pest o PHPUnit; BD de pruebas **MariaDB 10.3 en Docker** (misma version que produccion; SQLite en memoria esconde diferencias):
  `docker run --rm -d -p 3307:3306 -e MARIADB_ROOT_PASSWORD=<valor-de-prueba> -e MARIADB_DATABASE=app_test mariadb:10.3` y `.env.testing` apuntando a el.
- Tests que no pueden faltar: usuario A no ve ni cambia datos de B (policies), ruta de escritura sin sesion = 401/302, login con `throttle` (429 al 6.o intento),
  subida con extension no permitida = 422, `APP_DEBUG=false` no enseña trazas.
- Comandos del QA (en este orden): `composer validate --strict`, `composer audit --locked --no-dev`, `vendor/bin/pint --test`, `vendor/bin/phpstan analyse`
  (Larastan, si el proyecto lo trae), `php artisan test`, y por ultimo `revisor_construccion.py` y `nova_seguridad.py` de arriba.

## Mantenimiento
- `composer audit --locked --no-dev` **cada semana** (y antes de cada despliegue); actualizar parches de Laravel y PHP en cuanto salgan (`composer update laravel/framework`).
- Suscribirse a los avisos de seguridad: GitHub Security Advisories de `laravel/framework` y `livewire/livewire` (Watch > Security alerts), el canal de Laravel News y php.net/releases.
- Livewire v3 hasta 3.6.3 tuvo un RCE (corregido en 3.6.4): si se usa Livewire, estar en la ultima 3.x. Paneles de administracion (Filament, Nova): detras de `auth` y 2FA.
- Fechas a vigilar: PHP 8.2 sin seguridad el 31/12/2026; Laravel 12 sin seguridad el 24/02/2027.

## Endurecer con stack antiguo / hosting compartido (controles compensatorios)
Ejemplo de partida: Plesk compartido con PHP 8.3, Laravel, **MariaDB 10.3 sin soporte de seguridad** (solo datos FALSOS), extension Git de Plesk,
tareas programadas y SSL; sin Python, sin procesos fijos y sin nada con coste. Lo que no se puede parchear en la base de datos se compensa en la aplicacion:
1. **Usuario de BD con privilegios minimos**: nunca root ni `GRANT ALL`. Solo `SELECT, INSERT, UPDATE, DELETE` sobre su base; las migraciones con otro usuario
   (o a mano al desplegar). Consultas **siempre parametrizadas** (`SQL_CONCATENADO` del revisor); sin datos reales mientras la BD siga en 10.3.
2. **Codigo fuera de `httpdocs`**: el repo vive en una carpeta hermana (p. ej. `/var/www/vhosts/<dominio>/app/`) y solo `public/` es el document root del dominio
   (Plesk > Hosting y DNS > Ajustes de hosting > "Directorio raiz del documento" = `app/public`). `.env` dentro del proyecto, **nunca bajo el document root**.
   Con la extension **Git** de Plesk: repositorio con "Ruta del repositorio" fuera de `httpdocs`, modo de despliegue automatico o manual y, en "Additional
   Deployment Actions", **rutas absolutas** (el PATH es restringido, segun un foro de Plesk; confirmarlo en su Plesk):
   ```bash
   /opt/plesk/php/8.3/bin/php /ruta/absoluta/composer.phar install --no-dev --optimize-autoloader
   /opt/plesk/php/8.3/bin/php artisan migrate --force
   /opt/plesk/php/8.3/bin/php artisan config:cache && /opt/plesk/php/8.3/bin/php artisan route:cache
   ```
   (rutas de ejemplo: comprobar la real de PHP 8.3 y de composer en el servidor; no inventarlas). `.env` se crea una vez a mano desde el panel (Administrador de archivos) y no entra en git.
3. **Cabeceras y HTTPS**: forzar HTTPS (Plesk "Redirigir de HTTP a HTTPS" + Let's Encrypt) y en `public/.htaccess`:
   ```apache
   Header always set X-Content-Type-Options "nosniff"
   Header always set X-Frame-Options "DENY"
   Header always set Referrer-Policy "strict-origin-when-cross-origin"
   Header always set Strict-Transport-Security "max-age=31536000"
   Header always set Permissions-Policy "camera=(), microphone=(), geolocation=()"
   ```
   mas un middleware propio (CSP incluida) por si el `.htaccess` no se aplica; cookies con `secure`, `http_only` y `same_site=lax` (o `strict`) en `config/session.php`.
4. **JWT bien hecho** (`JWT_INSEGURO` BLOQUEA): algoritmo **fijado** y unico (`JWT::decode($t, new Key($clave, 'HS256'))`; jamas `none` ni mezclar HS y RS: confusion de
   algoritmo), secreto de **32+ caracteres aleatorios en `.env`** (nunca en el codigo), caducidad corta (5-15 min) con refresh token rotatorio y guardado hasheado en BD,
   e **invalidacion al hacer logout o dar de baja la cuenta** (borrar los refresh y lista de `jti` revocados con TTL). Si basta, Sanctum en vez de JWT propio.
5. **Chat por polling cada 3-5 s** con consulta indexada: `Mensaje::where('chat_id', $chat)->where('id', '>', $ultimo)->orderBy('id')->limit(50)`, **indice compuesto**
   `(chat_id, id)` en la migracion, y `throttle` por usuario en la ruta (`RUTA_API_SIN_THROTTLE`):
   ```php
   RateLimiter::for('chat', fn ($r) => Limit::perMinute(30)->by($r->user()?->id ?: $r->ip()));
   Route::middleware(['auth:sanctum', 'throttle:chat'])->get('/chat/{chat}/mensajes', ...);
   ```
   Autorizar que el usuario pertenece al chat (policy) antes de leer; el cliente sube el intervalo cuando no hay mensajes nuevos.
6. **Subida de imagenes**: validar mime real y tamano (`'foto' => 'required|image|mimes:jpg,png,webp|max:2048'`), **renombrar** (hash/uuid, nunca el nombre del cliente),
   guardar **fuera de `public/`** (disco `local`) y servir por una ruta con permisos; si hay que servirlas directo, carpeta con `php_flag engine off` / `RemoveHandler .php` en su `.htaccess`.
7. **Copias y cron con Plesk**: copias programadas de Plesk (Backup Manager) de archivos y BD, y **una sola** tarea programada: `schedule:run` cada minuto con rutas absolutas;
   dentro del scheduler, la limpieza de tokens caducados y el borrado RGPD. Probar la restauracion al menos una vez.
8. **Suite de tests contra MariaDB 10.3** en local con Docker (`mariadb:10.3`, ver "Tests y QA"): la misma version que produccion, para que ninguna consulta use algo que 10.3 no tiene.
9. **RGPD**: baja de cuenta con **borrado o anonimizado** (nombre, email, telefono, mensajes) y registro del **consentimiento** (que, cuando, version del texto y IP), con tests de que
   tras la baja no queda nada identificable y el JWT/sesion ya no vale.
10. **Pruebas duras de seguridad solo en local** (Docker aislado), **nunca contra el dominio** ni el hosting compartido.

## No hacer
Ni commit ni despliegue sin OK del usuario, ni tocar el servidor o el dominio del cliente, ni lanzar pruebas de ataque fuera del laboratorio aislado.
Claves y tokens nunca en el chat ni en git.
