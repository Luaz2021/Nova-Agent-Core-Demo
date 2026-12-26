# Receta: Laravel en Plesk sin SSH (PHP 8.3, MariaDB)

Para hosting compartido sin SSH ni root. Lo que no se pudo probar sin el hosting real va marcado NO PROBADO / "(comprobar)".
Complementa `PRODUCCION.md` (3.6, hosting compartido) y `GOLIVE.md` (perfil `laravel_compartido`).

## 1. Estructura en el servidor
```
httpdocs/
  releases/
    v1.0.0/        <- una carpeta por versión (app entera, con vendor/)
      public/      <- raíz de documentos
    v1.0.1/
  shared/          <- storage y .env (opcional, ver 2)
```
- Raíz de documentos del dominio (Plesk > Hosting y DNS > Hosting web): `releases/<vX>/public`.
- Cambiar de versión = cambiar esa ruta. Volver atrás = poner la anterior.
- Dejar siempre la versión anterior en el servidor. Anotar qué versión corre ANTES de cambiar.
- `.env` NO va en el paquete: se crea en el servidor (Administrador de archivos) con valores de producción, `APP_DEBUG=false`.

## 2. Storage compartido entre versiones
- Si cada release trae su `storage/`, las subidas se pierden al cambiar de versión.
- Opción: variable `LARAVEL_STORAGE_PATH` en el `.env` para apuntar a `shared/storage` (**comprobar** que la versión de Laravel la admite; si no, `useStoragePath()` en `bootstrap/app.php`).
- Crear en `shared/storage` las carpetas `app`, `framework/{cache,sessions,views}` y `logs`, con permisos de escritura.
- `php artisan storage:link` sin SSH: no se puede; alternativa **(comprobar)**: Laravel Toolkit o enlace manual por el soporte del hosting.

## 3. Preparar en local (Nova)
1. `composer install --no-dev --optimize-autoloader` (el script del paquete NO ejecuta composer).
2. `NC golive --perfil laravel_compartido --php 8.3`. Arreglar las FALLA (incluidas migraciones sin `down()`).
3. `NC paquete-plesk --version vX --php 8.3`
   - Crea `release_<vX>.zip` con raíz `releases/<vX>/`.
   - Excluye `.env*`, `.git/`, `node_modules/`, `tests/`, logs, caché, sesiones y vistas compiladas (deja las carpetas con `.gitkeep`), `*.sqlite`.
   - Deja fuera y lo dice: lo de `storage/app` que no esté en git (datos de este equipo). No crea el zip si hay claves escritas en el código.
   - Añade `MANIFIESTO.sha256`, `VERSION.txt` y `<zip>.sha256`.
4. Prueba local del paquete: `NC restaurar-prueba --copia release_<vX>.zip --perfil php --docroot releases/<vX>/public --humo /`
   (necesita `php` en PATH; si no, NO PROBADO).
5. C1-C5 y C9 en `NP checklist`. OK del usuario.

## 4. Antes de subir
- Copia de la BD: Plesk > Bases de datos > Exportar volcado. Descargarlo fuera del hosting.
- Copia de los archivos subidos (`shared/storage`) si existen.
- `NC restaurar-prueba` sobre esa copia (SQL: `NP backup-verificar` con aviso por la RAM).
- C7: ventana tranquila, cliente avisado, el usuario disponible 1 h después.

## 5. Subir
- Administrador de archivos de Plesk: subir `release_<vX>.zip` a `httpdocs/` y extraer (Plesk permite extraer zip: comprobar el límite de tamaño).
- O FTP/SFTP con el cofre para las credenciales (nunca en el chat).
- Verificar que existe `releases/<vX>/vendor/autoload.php` y comparar `MANIFIESTO.sha256` (si el hosting no permite calcular hashes: NO PROBADO).

## 6. Migrar (por orden de preferencia)
1. **Laravel Toolkit de Plesk**, si está instalado (comprobar): pestaña Artisan > `migrate`. Pide confirmación en producción.
2. **Tarea programada de Plesk** "ejecutar ahora" con `php artisan migrate --force` (ruta al PHP de Plesk, p. ej. `/opt/plesk/php/8.3/bin/php`, comprobar). Borrarla o desactivarla después. En un subscription con chroot puede hacer falta ruta relativa (comprobar).
3. **Último recurso, desaconsejado:** script web temporal protegido con un token largo, ejecutado una vez y borrado al terminar. Riesgo alto si se olvida.
- Solo migraciones reversibles o con volcado de justo antes (C2).

## 7. Activar la versión
1. Modo mantenimiento (`php artisan down` por tarea programada, o página estática temporal).
2. Cambiar la raíz de documentos a `releases/<vX>/public`.
3. Quitar el modo mantenimiento.
4. Caché de config/rutas: `artisan config:cache` por tarea programada o Toolkit (comprobar). No cachear con `.env` sin revisar.

## 8. Humo y C8
- Abrir portada y 2-3 rutas clave, login, un formulario. Mirar `storage/logs` 15 min.
- `NC golive --perfil laravel_compartido --url https://dominio` (HTTPS y cabeceras).
- `NP checklist --marcar "C8=OK"`; `NP checklist --renovar` si hubo commits nuevos.
- Programar `NC vigilar` fuera del hosting (`MONITORIZACION_BARATA.md`).

## 9. Volver atrás
1. Modo mantenimiento.
2. Raíz de documentos a la release anterior (cambio de segundos).
3. Base de datos: `migrate:rollback --step N` (tarea programada o Toolkit) si las migraciones son reversibles; si no, restaurar el volcado de antes (Plesk > Bases de datos > Importar volcado).
4. Humo y quitar mantenimiento. Abrir incidente si hubo impacto (`RUNBOOK_INCIDENTES.md`).

## 10. Qué se probó en local y qué queda NO PROBADO
- Probado en local: composer sin dev, golive, paquete con manifiesto, restauración y humo con `php -S`, migraciones en SQLite/MariaDB de pruebas.
- NO PROBADO hasta tener el hosting real: versión exacta de PHP y extensiones, límites de subida y de extracción, permisos de escritura,
  Laravel Toolkit disponible, ruta del PHP en tareas, `LARAVEL_STORAGE_PATH` efectivo, `storage:link`, correo saliente, tiempos de la tarea programada.
- Con el hosting real: ensayar todo en un subdominio de pruebas antes del dominio del cliente.
