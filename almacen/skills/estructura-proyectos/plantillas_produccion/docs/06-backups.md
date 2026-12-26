# 06 · Backups y restauración (proyectos M y L)

> Rellena todo lo que ponga `RELLENAR`. Mientras quede alguno, `revisar_produccion.py` lo marcará como pendiente.

## Qué se copia y cuánto podemos perder
| Dato | Dónde vive | Qué se copia |
|---|---|---|
| Base de datos (Postgres) | RELLENAR (servidor/contenedor) | `backups/backup_postgres.sh` (copia cifrada) |
| Archivos subidos / media | RELLENAR (o "no hay") | RELLENAR |
| Secretos y claves de cifrado | gestor de contraseñas / `.env` fuera de git | copia APARTE de la clave de los backups |

- **RPO (cuántos datos podemos perder):** RELLENAR (p. ej. 24 h si el backup es diario; 1 h si es cada hora).
  El RPO manda la frecuencia: si perder un día de datos es inaceptable, no basta con un backup diario.
- **RTO (cuánto tarda en volver a funcionar):** RELLENAR (p. ej. 2 h). Mide el tiempo real de la última prueba de
  restauración y apúntalo abajo: si el RTO prometido es menor que lo medido, no es real.

## Regla 3-2-1 para un proyecto pequeño
**3 copias** de los datos, en **2 tipos de soporte** distintos, **1 fuera** del sitio principal.
Para un proyecto pequeño, una versión realista:
1. La base viva en el servidor (copia 1).
2. El backup cifrado diario en OTRO disco o volumen del mismo servidor (copia 2, soporte distinto).
3. Ese mismo archivo subido a un almacenamiento externo (S3/Backblaze/Drive de la empresa/otro proveedor) (copia 3, fuera).
Un backup que vive solo en el mismo disco que la base no es un backup. Los backups van **cifrados** (el script lo hace) y
la clave se guarda aparte, nunca en el repo ni junto a los archivos.

## Cómo se hace
```bash
# Backup (cron diario): cifrado, con fecha, sha256 y retención de 14 días
DB_NAME=miapp BACKUP_PASSFILE=/etc/miapp/backup.key BACKUP_DIR=/var/backups/miapp bash scripts/backup_postgres.sh
# Prueba de restauración (mensual y tras cambiar el esquema): base temporal, comprueba tablas y filas
BACKUP_PASSFILE=/etc/miapp/backup.key BACKUP_DIR=/var/backups/miapp bash scripts/restaurar_prueba.sh
```
Con MariaDB/MySQL (p. ej. Plesk) copia a `scripts/` `backup_mariadb.sh` y `restaurar_prueba_mariadb.sh` (conexión con `MARIADB_CNF`; ver su cabecera). Ensayo real en Docker: `tests/prueba_real_docker_mariadb.sh` de la plantilla.
Si la prueba no sale con `RESTAURACION OK`, el backup NO sirve: se arregla ese mismo día.

## Registro de pruebas de restauración
| Fecha | Backup probado | Tablas / filas | Tiempo (RTO real) | Quién |
|---|---|---|---|---|
| RELLENAR | | | | |

## Si hay que restaurar de verdad
1. Parar la escritura (modo mantenimiento). 2. Descifrar y `pg_restore` en una base nueva. 3. Comprobar con la app.
4. Apuntar la base nueva en la configuración y reanudar. 5. Postmortem (`07-postmortem.md`).
