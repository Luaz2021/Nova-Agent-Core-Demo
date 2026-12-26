#!/usr/bin/env bash
# Backup cifrado y con fecha de una base MariaDB/MySQL (capa 06). Copiar a scripts/ del proyecto.
# Necesita mariadb-dump (o mysqldump), gzip y openssl. Variante de backup_postgres.sh.
# La conexion va SOLO por archivo de opciones (nunca la contrasena por argumento, que se veria en `ps`):
#
#   MARIADB_CNF=/etc/miapp/mariadb.cnf   (chmod 600, fuera del repo), con este contenido:
#       [client]
#       user=usuario
#       password=la_clave_de_la_base
#       host=localhost
#
#   DB_NAME=miapp MARIADB_CNF=/etc/miapp/mariadb.cnf BACKUP_PASSFILE=/ruta/clave.txt BACKUP_DIR=/var/backups/miapp ./backup_mariadb.sh
#
# DB_NAME          base a copiar (obligatoria)
# MARIADB_CNF      archivo de opciones del cliente (obligatorio)
# BACKUP_PASSFILE  archivo con la clave de cifrado (obligatorio; fuera del repo y con copia guardada APARTE: sin ella
#                  el backup no se puede abrir)
# BACKUP_DIR       carpeta de destino (por defecto ./backups_salida)
# RETENCION_DIAS   borra copias locales mas viejas (por defecto 14; 0 = no borrar)
# Permisos del usuario: SELECT, SHOW VIEW, TRIGGER, EVENT (y LOCK TABLES si no usa InnoDB); no hace falta PROCESS
# porque se usa --no-tablespaces.
# Resultado: <BACKUP_DIR>/<DB_NAME>_AAAAmmdd_HHMMSSZ.sql.gz.enc (+ .sha256). Imprime la ruta en la ultima linea.
# Codigos de salida: 2 falta clave/archivo/herramienta, 3 backup fallido o vacio.
set -euo pipefail

: "${DB_NAME:?falta DB_NAME}"
: "${MARIADB_CNF:?falta MARIADB_CNF}"
: "${BACKUP_PASSFILE:?falta BACKUP_PASSFILE}"
[ -s "$BACKUP_PASSFILE" ] || { echo "ERROR: $BACKUP_PASSFILE no existe o esta vacio" >&2; exit 2; }
[ -s "$MARIADB_CNF" ] || { echo "ERROR: $MARIADB_CNF no existe o esta vacio" >&2; exit 2; }
if command -v mariadb-dump >/dev/null 2>&1; then DUMP=mariadb-dump
elif command -v mysqldump >/dev/null 2>&1; then DUMP=mysqldump
else echo "ERROR: no hay mariadb-dump ni mysqldump" >&2; exit 2; fi
BACKUP_DIR="${BACKUP_DIR:-./backups_salida}"
RETENCION_DIAS="${RETENCION_DIAS:-14}"
mkdir -p "$BACKUP_DIR"

SALIDA="$BACKUP_DIR/${DB_NAME}_$(date -u +%Y%m%d_%H%M%SZ).sql.gz.enc"
TMP="$SALIDA.parcial"
trap 'rm -f "$TMP"' EXIT

# dump consistente (sin bloquear InnoDB) -> gzip -> cifrado AES-256 -> disco.
# --defaults-extra-file tiene que ser el PRIMER argumento. pipefail: si falla el dump, falla el backup.
if ! "$DUMP" --defaults-extra-file="$MARIADB_CNF" --single-transaction --routines --triggers --events --hex-blob \
     --default-character-set=utf8mb4 --no-tablespaces "$DB_NAME" \
     | gzip -c | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$BACKUP_PASSFILE" -out "$TMP"; then
  echo "ERROR: fallo el volcado de la base $DB_NAME (el backup no se guarda)" >&2
  exit 3
fi
[ -s "$TMP" ] || { echo "ERROR: el backup salio vacio" >&2; exit 3; }
mv "$TMP" "$SALIDA"
trap - EXIT

( cd "$BACKUP_DIR" && { sha256sum "$(basename "$SALIDA")" > "$(basename "$SALIDA").sha256" 2>/dev/null || shasum -a 256 "$(basename "$SALIDA")" > "$(basename "$SALIDA").sha256"; } )

if [ "$RETENCION_DIAS" -gt 0 ]; then
  find "$BACKUP_DIR" -maxdepth 1 -name "${DB_NAME}_*.sql.gz.enc*" -mtime +"$RETENCION_DIAS" -delete
fi
echo "$SALIDA"
