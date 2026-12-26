#!/usr/bin/env bash
# Prueba de restauracion (capa 06): abre un backup de backup_postgres.sh, lo restaura en una base TEMPORAL y comprueba
# que hay tablas y filas. Nunca toca la base real. Sale con 0 solo si la restauracion es util.
# Necesita openssl, psql, createdb, dropdb y pg_restore. Conexion con las variables de libpq (PGHOST, PGUSER...).
#
#   BACKUP_PASSFILE=/ruta/clave.txt ./restaurar_prueba.sh /var/backups/miapp/miapp_20261215_030000Z.dump.enc
#
# Sin argumento usa el backup mas reciente de BACKUP_DIR. Prueba una vez al mes y tras cambiar el esquema.
set -euo pipefail

: "${BACKUP_PASSFILE:?falta BACKUP_PASSFILE}"
FICHERO="${1:-}"
if [ -z "$FICHERO" ]; then
  FICHERO="$(ls -1t "${BACKUP_DIR:-./backups_salida}"/*.dump.enc 2>/dev/null | head -n 1 || true)"
fi
[ -n "$FICHERO" ] && [ -s "$FICHERO" ] || { echo "ERROR: no hay backup que probar" >&2; exit 2; }

if [ -f "$FICHERO.sha256" ]; then
  ( cd "$(dirname "$FICHERO")" && { sha256sum -c "$(basename "$FICHERO").sha256" >/dev/null 2>&1 || shasum -a 256 -c "$(basename "$FICHERO").sha256" >/dev/null 2>&1; } ) \
    || { echo "ERROR: el sha256 no coincide: backup corrupto" >&2; exit 3; }
fi

TEMPORAL="restore_test_$(date +%s)_$$"
TMP="$(mktemp)"
limpiar() { rm -f "$TMP"; dropdb --if-exists "$TEMPORAL" >/dev/null 2>&1 || true; }
trap limpiar EXIT

openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$BACKUP_PASSFILE" -in "$FICHERO" -out "$TMP" \
  || { echo "ERROR: no se puede descifrar (clave equivocada o archivo roto)" >&2; exit 4; }
createdb "$TEMPORAL"
pg_restore --no-owner --exit-on-error --dbname="$TEMPORAL" "$TMP" || { echo "ERROR: pg_restore fallo" >&2; exit 5; }

TABLAS="$(psql -X -tA -d "$TEMPORAL" -c "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog','information_schema')")"
# Filas reales (count(*) por tabla, no estadisticas)
FILAS=0
for t in $(psql -X -tA -d "$TEMPORAL" -c "SELECT quote_ident(table_schema)||'.'||quote_ident(table_name) FROM information_schema.tables WHERE table_type='BASE TABLE' AND table_schema NOT IN ('pg_catalog','information_schema')"); do
  n="$(psql -X -tA -d "$TEMPORAL" -c "SELECT count(*) FROM $t")"
  FILAS=$((FILAS + n))
done

if [ "${TABLAS:-0}" -gt 0 ] && [ "$FILAS" -gt 0 ]; then
  echo "RESTAURACION OK: $TABLAS tablas, $FILAS filas ($(basename "$FICHERO"))"
else
  echo "RESTAURACION INUTIL: $TABLAS tablas, $FILAS filas ($(basename "$FICHERO"))" >&2
  exit 6
fi
