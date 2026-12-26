#!/usr/bin/env bash
# Backup cifrado y con fecha de una base Postgres (capa 06). Copiar a scripts/ del proyecto.
# Necesita pg_dump y openssl. Conexion con las variables estandar de libpq (PGHOST, PGPORT, PGUSER, PGPASSWORD).
#
#   DB_NAME=miapp BACKUP_PASSFILE=/ruta/clave.txt BACKUP_DIR=/var/backups/miapp ./backup_postgres.sh
#
# DB_NAME          base a copiar (obligatoria)
# BACKUP_PASSFILE  archivo con la clave de cifrado (obligatorio; fuera del repo y con copia guardada APARTE: sin ella
#                  el backup no se puede abrir)
# BACKUP_DIR       carpeta de destino (por defecto ./backups_salida)
# RETENCION_DIAS   borra copias locales mas viejas (por defecto 14; 0 = no borrar)
# Resultado: <BACKUP_DIR>/<DB_NAME>_AAAAmmdd_HHMMSSZ.dump.enc (+ .sha256). Imprime la ruta en la ultima linea.
set -euo pipefail

: "${DB_NAME:?falta DB_NAME}"
: "${BACKUP_PASSFILE:?falta BACKUP_PASSFILE}"
[ -s "$BACKUP_PASSFILE" ] || { echo "ERROR: $BACKUP_PASSFILE no existe o esta vacio" >&2; exit 2; }
BACKUP_DIR="${BACKUP_DIR:-./backups_salida}"
RETENCION_DIAS="${RETENCION_DIAS:-14}"
mkdir -p "$BACKUP_DIR"

SALIDA="$BACKUP_DIR/${DB_NAME}_$(date -u +%Y%m%d_%H%M%SZ).dump.enc"
TMP="$SALIDA.parcial"
trap 'rm -f "$TMP"' EXIT

# pg_dump en formato custom (comprimido, restaurable con pg_restore) -> cifrado AES-256 -> disco
pg_dump --format=custom --no-owner --dbname="$DB_NAME" | openssl enc -aes-256-cbc -pbkdf2 -salt -pass "file:$BACKUP_PASSFILE" -out "$TMP"
[ -s "$TMP" ] || { echo "ERROR: el backup salio vacio" >&2; exit 3; }
mv "$TMP" "$SALIDA"
trap - EXIT

( cd "$BACKUP_DIR" && { sha256sum "$(basename "$SALIDA")" > "$(basename "$SALIDA").sha256" 2>/dev/null || shasum -a 256 "$(basename "$SALIDA")" > "$(basename "$SALIDA").sha256"; } )

if [ "$RETENCION_DIAS" -gt 0 ]; then
  find "$BACKUP_DIR" -maxdepth 1 -name "${DB_NAME}_*.dump.enc*" -mtime +"$RETENCION_DIAS" -delete
fi
echo "$SALIDA"
