#!/usr/bin/env bash
# Prueba backup_mariadb.sh y restaurar_prueba_mariadb.sh con mariadb-dump/mariadb FALSOS (sin MariaDB): cifrado, fecha,
# sha256, descifrado, regla "tablas y filas > 0", fallo del dump y que la contrasena nunca viaje por argumentos.
set -u
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
WP="$(mktemp -d)"; W="$(cygpath -m "$WP" 2>/dev/null || echo "$WP")"; trap 'rm -rf "$WP"' EXIT
mkdir "$W/bin"
cat > "$W/bin/mariadb-dump" <<'X'
#!/usr/bin/env bash
printf '%s\n' "$@" > "${FALSO_LOG_DUMP:-/dev/null}"
[ -n "${FALSO_DUMP_FALLA:-}" ] && { echo "dump roto" >&2; exit 2; }
echo "CONTENIDO-DE-DUMP-FALSO"
X
cat > "$W/bin/mariadb" <<'X'
#!/usr/bin/env bash
{ printf '%s\n' "$@"; echo "--fin-llamada"; } >> "${FALSO_LOG_CLI:-/dev/null}"
q="${@: -1}"
case "$q" in
  *"count(*) FROM information_schema"*) echo "${FALSO_TABLAS:-2}";;
  *"SELECT table_name"*) echo "a"; echo "b";;
  *"count(*) FROM \`"*) echo "${FALSO_FILAS:-5}";;
  CREATE*|DROP*) ;;
  *) # importacion por stdin
     [ -t 0 ] || grep -q CONTENIDO-DE-DUMP-FALSO;;
esac
X
chmod +x "$W/bin/"*
export PATH="$WP/bin:$PATH"
echo "clave-de-prueba" > "$W/clave"
PW="pr""ueba-""no-real"
printf '[client]\nuser=usu\npassword=%s\nhost=localhost\n' "$PW" > "$W/m.cnf"
fallos=0
ok() { if [ "$1" = 0 ]; then echo "  OK  $2"; else echo "  FALLA  $2"; fallos=$((fallos+1)); fi; }
B() { DB_NAME=demo MARIADB_CNF="$W/m.cnf" BACKUP_PASSFILE="$W/clave" BACKUP_DIR="$W/out" bash "$AQUI/backups/backup_mariadb.sh" "$@"; }
R() { MARIADB_CNF="$W/m.cnf" BACKUP_PASSFILE="${CLAVE:-$W/clave}" bash "$AQUI/backups/restaurar_prueba_mariadb.sh" "$@"; }

OUT="$(FALSO_LOG_DUMP="$W/dump.args" B)"; ok $? "backup termina"
F="$(echo "$OUT" | tail -n 1)"
[[ "$F" =~ demo_[0-9]{8}_[0-9]{6}Z\.sql\.gz\.enc$ ]]; ok $? "nombre con fecha"
[ -s "$F" ] && [ -s "$F.sha256" ]; ok $? "existe cifrado y sha256"
! grep -q "CONTENIDO-DE-DUMP-FALSO" "$F"; ok $? "el contenido NO esta en claro"
openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$W/clave" -in "$F" | gzip -dc | grep -q CONTENIDO-DE-DUMP-FALSO; ok $? "se descifra y descomprime"
[ "$(head -n 1 "$W/dump.args")" = "--defaults-extra-file=$W/m.cnf" ]; ok $? "--defaults-extra-file es el primer argumento"
! grep -q -- "$PW" "$W/dump.args" && ! grep -qi -- "password" "$W/dump.args"; ok $? "la contrasena NO va en argv del dump"
for o in --single-transaction --routines --triggers --events --hex-blob --default-character-set=utf8mb4 --no-tablespaces; do grep -qx -- "$o" "$W/dump.args" || { echo "falta $o"; false; }; done; ok $? "opciones del dump completas"
DB_NAME=demo MARIADB_CNF="$W/m.cnf" BACKUP_PASSFILE="$W/nada" BACKUP_DIR="$W/out" bash "$AQUI/backups/backup_mariadb.sh" >/dev/null 2>&1; [ $? -ne 0 ]; ok $? "sin clave falla"
DB_NAME=demo BACKUP_PASSFILE="$W/clave" BACKUP_DIR="$W/out" bash "$AQUI/backups/backup_mariadb.sh" >/dev/null 2>&1; [ $? -ne 0 ]; ok $? "sin MARIADB_CNF falla"
DB_NAME=demo MARIADB_CNF="$W/no.cnf" BACKUP_PASSFILE="$W/clave" BACKUP_DIR="$W/out" bash "$AQUI/backups/backup_mariadb.sh" >/dev/null 2>&1; [ $? -eq 2 ]; ok $? "MARIADB_CNF inexistente falla (2)"
ANTES="$(ls "$W/out" | wc -l)"
FALSO_DUMP_FALLA=1 B >/dev/null 2>&1; [ $? -ne 0 ]; ok $? "si el dump falla, el backup falla"
[ "$(ls "$W/out" | wc -l)" = "$ANTES" ]; ok $? "y no deja archivo (ni parcial)"

R "$F" > "$W/r.txt" 2>&1; ok $? "restauracion buena sale 0"
grep -q "RESTAURACION OK: 2 tablas, 10 filas" "$W/r.txt"; ok $? "cuenta tablas y filas"
FALSO_LOG_CLI="$W/cli.log" R "$F" >/dev/null 2>&1
! grep -q -- "$PW" "$W/cli.log" && [ "$(grep -c -- '^--fin-llamada' "$W/cli.log")" -gt 0 ]; ok $? "la contrasena NO va en argv del cliente"
awk 'BEGIN{p=1} /^--fin-llamada/{p=1; next} p{ if ($0 !~ /^--defaults-extra-file=/) bad=1; p=0 } END{exit bad}' "$W/cli.log"; ok $? "--defaults-extra-file primero en cada llamada"
grep -q '^DROP DATABASE IF EXISTS `restore_test_' "$W/cli.log"; ok $? "borra la base temporal"
: > "$W/cli.log"; FALSO_LOG_CLI="$W/cli.log" RESTORE_DB=ensayo R "$F" >/dev/null 2>&1; ok $? "RESTORE_DB funciona"
! grep -q -e '^DROP' -e '^CREATE' "$W/cli.log"; ok $? "con RESTORE_DB no crea ni borra la base"
FALSO_FILAS=0 R "$F" >/dev/null 2>&1; [ $? -eq 6 ]; ok $? "sin filas falla (6)"
FALSO_TABLAS=0 R "$F" >/dev/null 2>&1; [ $? -eq 6 ]; ok $? "sin tablas falla (6)"
echo "otra-clave" > "$W/mala"
CLAVE="$W/mala" R "$F" >/dev/null 2>&1; [ $? -eq 4 ]; ok $? "clave equivocada falla (4)"
echo "x" >> "$F"
R "$F" >/dev/null 2>&1; [ $? -eq 3 ]; ok $? "sha256 roto falla (3)"
[ "$fallos" = 0 ] && echo "TODO OK" || { echo "$fallos FALLOS"; exit 1; }
