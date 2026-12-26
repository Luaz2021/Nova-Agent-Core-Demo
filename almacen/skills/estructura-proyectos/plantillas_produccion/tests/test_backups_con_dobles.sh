#!/usr/bin/env bash
# Prueba los dos scripts de backup con pg_dump/psql FALSOS (sin Postgres): comprueba cifrado, fecha, sha256,
# descifrado y la regla "tablas y filas > 0". La prueba real con Postgres esta en tests/prueba_real_docker.sh.
set -u
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
WP="$(mktemp -d)"; W="$(cygpath -m "$WP" 2>/dev/null || echo "$WP")"; trap 'rm -rf "$WP"' EXIT
mkdir "$W/bin"
cat > "$W/bin/pg_dump" <<'X'
#!/usr/bin/env bash
echo "CONTENIDO-DE-DUMP-FALSO"
X
cat > "$W/bin/createdb" <<'X'
#!/usr/bin/env bash
exit 0
X
cp "$W/bin/createdb" "$W/bin/dropdb"
cat > "$W/bin/pg_restore" <<'X'
#!/usr/bin/env bash
grep -q "CONTENIDO-DE-DUMP-FALSO" "${@: -1}" 2>/dev/null || { for a in "$@"; do f="$a"; done; grep -q CONTENIDO-DE-DUMP-FALSO "$f"; }
X
cat > "$W/bin/psql" <<'X'
#!/usr/bin/env bash
q="${@: -1}"
case "$q" in
  *"count(*) FROM information_schema"*) echo "${FALSO_TABLAS:-2}";;
  *quote_ident*) echo "public.a"; echo "public.b";;
  *"count(*) FROM public"*) echo "${FALSO_FILAS:-5}";;
esac
X
chmod +x "$W/bin/"*
export PATH="$WP/bin:$PATH"
echo "clave-de-prueba" > "$W/clave"
fallos=0
ok() { if [ "$1" = 0 ]; then echo "  OK  $2"; else echo "  FALLA  $2"; fallos=$((fallos+1)); fi; }

OUT="$(DB_NAME=demo BACKUP_PASSFILE="$W/clave" BACKUP_DIR="$W/out" bash "$AQUI/backups/backup_postgres.sh")"; ok $? "backup termina"
F="$(echo "$OUT" | tail -n 1)"
[[ "$F" =~ demo_[0-9]{8}_[0-9]{6}Z\.dump\.enc$ ]]; ok $? "nombre con fecha"
[ -s "$F" ] && [ -s "$F.sha256" ]; ok $? "existe cifrado y sha256"
! grep -q "CONTENIDO-DE-DUMP-FALSO" "$F"; ok $? "el contenido NO esta en claro"
openssl enc -d -aes-256-cbc -pbkdf2 -pass "file:$W/clave" -in "$F" | grep -q CONTENIDO-DE-DUMP-FALSO; ok $? "se descifra con la clave"
DB_NAME=demo BACKUP_PASSFILE="$W/nada" BACKUP_DIR="$W/out" bash "$AQUI/backups/backup_postgres.sh" >/dev/null 2>&1; [ $? -ne 0 ]; ok $? "sin clave falla"

R="$(BACKUP_PASSFILE="$W/clave" bash "$AQUI/backups/restaurar_prueba.sh" "$F" 2>&1)"; ok $? "restauracion buena sale 0"
echo "$R" | grep -q "RESTAURACION OK: 2 tablas, 10 filas"; ok $? "cuenta tablas y filas"
FALSO_FILAS=0 BACKUP_PASSFILE="$W/clave" bash "$AQUI/backups/restaurar_prueba.sh" "$F" >/dev/null 2>&1; [ $? -eq 6 ]; ok $? "sin filas falla (6)"
FALSO_TABLAS=0 BACKUP_PASSFILE="$W/clave" bash "$AQUI/backups/restaurar_prueba.sh" "$F" >/dev/null 2>&1; [ $? -eq 6 ]; ok $? "sin tablas falla (6)"
echo "otra-clave" > "$W/mala"
BACKUP_PASSFILE="$W/mala" bash "$AQUI/backups/restaurar_prueba.sh" "$F" >/dev/null 2>&1; [ $? -ne 0 ]; ok $? "clave equivocada falla"
echo "x" >> "$F"
BACKUP_PASSFILE="$W/clave" bash "$AQUI/backups/restaurar_prueba.sh" "$F" >/dev/null 2>&1; [ $? -eq 3 ]; ok $? "sha256 roto falla (3)"
[ "$fallos" = 0 ] && echo "TODO OK" || { echo "$fallos FALLOS"; exit 1; }
