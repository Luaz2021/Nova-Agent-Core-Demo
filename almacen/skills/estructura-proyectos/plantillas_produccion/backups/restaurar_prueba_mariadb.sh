#!/usr/bin/env bash
# Prueba de restauracion (capa 06) para MariaDB/MySQL: abre un backup de backup_mariadb.sh, lo importa en una base
# TEMPORAL y comprueba que hay tablas y filas. Nunca toca la base real. Sale con 0 solo si la restauracion es util.
# Necesita openssl, gzip y el cliente mariadb (o mysql). Conexion SOLO por archivo de opciones (MARIADB_CNF, el mismo
# formato que en backup_mariadb.sh: [client] user= password= host=).
#
#   MARIADB_CNF=/etc/miapp/mariadb.cnf BACKUP_PASSFILE=/ruta/clave.txt ./restaurar_prueba_mariadb.sh /var/backups/miapp/miapp_20261215_030000Z.sql.gz.enc
#
# Sin argumento usa el backup mas reciente de BACKUP_DIR.
# PERMISOS: el usuario necesita CREATE y DROP sobre la base temporal (restore_test_<epoch>_<pid>), es decir, permiso
#   para crear bases. En Plesk el usuario de la base de un dominio normalmente NO puede crear bases: en ese caso
#   crea en Plesk una base de prueba vacia y pasala con RESTORE_DB=nombre_base_de_prueba.
# RESTORE_DB (opcional): importa en ESA base (que debe existir y estar vacia; no se crea) en vez de una temporal.
#   Sirve para ensayos de recuperacion completa. Con RESTORE_DB la base NO se borra al final.
# Codigos de salida: 2 sin backup, 3 sha256 no coincide, 4 no descifra, 5 fallo la importacion,
#   6 restauracion inutil (0 tablas o 0 filas).
set -euo pipefail

: "${BACKUP_PASSFILE:?falta BACKUP_PASSFILE}"
: "${MARIADB_CNF:?falta MARIADB_CNF}"
[ -s "$MARIADB_CNF" ] || { echo "ERROR: $MARIADB_CNF no existe o esta vacio" >&2; exit 2; }
if command -v mariadb >/dev/null 2>&1; then CLI=mariadb
elif command -v mysql >/dev/null 2>&1; then CLI=mysql
else echo "ERROR: no hay cliente mariadb ni mysql" >&2; exit 2; fi
FICHERO="${1:-}"
if [ -z "$FICHERO" ]; then
  FICHERO="$(ls -1t "${BACKUP_DIR:-./backups_salida}"/*.sql.gz.enc 2>/dev/null | head -n 1 || true)"
fi
[ -n "$FICHERO" ] && [ -s "$FICHERO" ] || { echo "ERROR: no hay backup que probar" >&2; exit 2; }

if [ -f "$FICHERO.sha256" ]; then
  ( cd "$(dirname "$FICHERO")" && { sha256sum -c "$(basename "$FICHERO").sha256" >/dev/null 2>&1 || shasum -a 256 -c "$(basename "$FICHERO").sha256" >/dev/null 2>&1; } ) \
    || { echo "ERROR: el sha256 no coincide: backup corrupto" >&2; exit 3; }
fi

# --defaults-extra-file tiene que ser el PRIMER argumento del cliente
sql() { "$CLI" --defaults-extra-file="$MARIADB_CNF" "$@"; }

if [ -n "${RESTORE_DB:-}" ]; then
  BASE="$RESTORE_DB"; TEMPORAL=0
  [[ "$BASE" =~ ^[A-Za-z0-9_]+$ ]] || { echo "ERROR: RESTORE_DB solo admite letras, numeros y _" >&2; exit 2; }
else
  BASE="restore_test_$(date +%s)_$$"; TEMPORAL=1
fi
TMP="$(mktemp)"
limpiar() {
  rm -f "$TMP"
  if [ "$TEMPORAL" = 1 ]; then sql -e "DROP DATABASE IF EXISTS \`$BASE\`" >/dev/null 2>&1 || true; fi
}
trap limpiar EXIT

{ openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$BACKUP_PASSFILE" -in "$FICHERO" | gzip -dc > "$TMP"; } 2>/dev/null \
  || { echo "ERROR: no se puede descifrar (clave equivocada o archivo roto)" >&2; exit 4; }
[ -s "$TMP" ] || { echo "ERROR: no se puede descifrar (clave equivocada o archivo roto)" >&2; exit 4; }
if [ "$TEMPORAL" = 1 ]; then
  sql -e "CREATE DATABASE \`$BASE\` CHARACTER SET utf8mb4" || { echo "ERROR: no se pudo crear la base temporal (falta permiso CREATE; usa RESTORE_DB)" >&2; exit 5; }
fi
sql --default-character-set=utf8mb4 "$BASE" < "$TMP" || { echo "ERROR: la importacion fallo" >&2; exit 5; }

TABLAS="$(sql -N -B -e "SELECT count(*) FROM information_schema.tables WHERE table_schema='$BASE' AND table_type='BASE TABLE'")"
# Filas reales (count(*) por tabla, no estadisticas)
FILAS=0
while IFS= read -r t; do
  [ -n "$t" ] || continue
  t="${t//\`/\`\`}"
  n="$(sql -N -B -e "SELECT count(*) FROM \`$BASE\`.\`$t\`")"
  FILAS=$((FILAS + n))
done < <(sql -N -B -e "SELECT table_name FROM information_schema.tables WHERE table_schema='$BASE' AND table_type='BASE TABLE'")

if [ "${TABLAS:-0}" -gt 0 ] && [ "$FILAS" -gt 0 ]; then
  echo "RESTAURACION OK: $TABLAS tablas, $FILAS filas ($(basename "$FICHERO"))"
else
  echo "RESTAURACION INUTIL: $TABLAS tablas, $FILAS filas ($(basename "$FICHERO"))" >&2
  exit 6
fi
