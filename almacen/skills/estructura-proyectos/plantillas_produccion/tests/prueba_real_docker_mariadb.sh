#!/usr/bin/env bash
# Prueba REAL con MariaDB en Docker (como Plesk; necesita el daemon de Docker). Simulacro completo con datos falsos:
# crear datos -> huella -> backup_mariadb.sh -> restaurar_prueba_mariadb.sh -> BORRAR la base -> restaurar con
# RESTORE_DB -> misma huella (datos, vista, procedimiento y trigger). Red interna, sin puertos; se borra al acabar.
#   bash tests/prueba_real_docker_mariadb.sh     (IMAGEN_MARIADB=mariadb:11.4 para otra version)
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash: que no convierta /plantillas/... en C:/Program Files/Git/...
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
AQUI_DOCKER="$(cygpath -m "$AQUI" 2>/dev/null || echo "$AQUI")"
NOMBRE="novaprueba-mariadb-$$"; RED="novaprueba-red-$$"; IMAGEN="${IMAGEN_MARIADB:-mariadb:10.11}"
limpiar() { docker rm -fv "$NOMBRE" >/dev/null 2>&1 || true; docker network rm "$RED" >/dev/null 2>&1 || true; }
trap limpiar EXIT
CLAVE_ROOT="r$(date +%s%N | sha256sum | head -c 20)"   # aleatorias en cada ejecucion
CLAVE_APP="a$(date +%s%N | sha256sum | head -c 20)"

docker network create --internal "$RED" >/dev/null
# La imagen oficial (Debian) ya trae bash, openssl, gzip, mariadb y mariadb-dump: va directa a la red interna
docker run -d --name "$NOMBRE" --network "$RED" -e MARIADB_ROOT_PASSWORD="$CLAVE_ROOT" -e MARIADB_DATABASE=demo \
  -e MARIADB_USER=app -e MARIADB_PASSWORD="$CLAVE_APP" -v "$AQUI_DOCKER:/plantillas:ro" "$IMAGEN" >/dev/null
for _ in $(seq 1 90); do docker exec "$NOMBRE" healthcheck.sh --connect --innodb_initialized >/dev/null 2>&1 && break; sleep 1; done

# Archivos de opciones (la clave nunca va por argv): root para preparar, "app" (usuario como el de Plesk) para el backup
docker exec -i "$NOMBRE" bash -c 'umask 077; cat > /tmp/root.cnf; head -c 32 /dev/urandom | base64 > /tmp/clave' \
  <<<"$(printf '[client]\nuser=root\npassword=%s\nhost=localhost\n' "$CLAVE_ROOT")"
docker exec -i "$NOMBRE" bash -c 'umask 077; cat > /tmp/app.cnf' \
  <<<"$(printf '[client]\nuser=app\npassword=%s\nhost=localhost\n' "$CLAVE_APP")"
sqlroot() { docker exec -i "$NOMBRE" mariadb --defaults-extra-file=/tmp/root.cnf --default-character-set=utf8mb4 "$@"; }
# app: todo sobre demo y sobre las bases temporales de la prueba de restauracion (CREATE/DROP)
sqlroot -e "GRANT ALL ON \`restore\\_test\\_%\`.* TO 'app'@'%'; GRANT ALL ON \`demo\`.* TO 'app'@'%'"

# Los objetos los crea "app" (DEFINER = app, como en Plesk): asi el import como app no pide SUPER
docker exec -i "$NOMBRE" mariadb --defaults-extra-file=/tmp/app.cnf --default-character-set=utf8mb4 demo <<'SQL'
CREATE TABLE clientes(id INT PRIMARY KEY, nombre VARCHAR(80) NOT NULL, email VARCHAR(120), alta DATE, nota TEXT)
  CHARACTER SET utf8mb4;
CREATE TABLE pedidos(id INT PRIMARY KEY, cliente_id INT, importe DECIMAL(10,2), datos VARBINARY(16),
  FOREIGN KEY (cliente_id) REFERENCES clientes(id)) ENGINE=InnoDB;
CREATE TABLE auditoria(id INT AUTO_INCREMENT PRIMARY KEY, pedido_id INT);
INSERT INTO clientes SELECT seq, CONCAT('Cliente ñandú ', seq), CONCAT('c', seq, '@ejemplo.test'),
  DATE_ADD('2026-01-01', INTERVAL seq DAY), IF(seq % 7 = 0, NULL, CONCAT('nota «', seq, '» 😀')) FROM seq_1_to_300;
CREATE TRIGGER t_aud AFTER INSERT ON pedidos FOR EACH ROW INSERT INTO auditoria(pedido_id) VALUES (NEW.id);
INSERT INTO pedidos SELECT seq, 1 + seq % 300, seq * 3.17, UNHEX(MD5(seq)) FROM seq_1_to_1000;
CREATE VIEW resumen AS SELECT cliente_id, SUM(importe) total FROM pedidos GROUP BY cliente_id;
CREATE PROCEDURE total_cliente(IN c INT) SELECT SUM(importe) FROM pedidos WHERE cliente_id = c;
SQL
huella() {
  sqlroot -N -B "$1" <<'SQL'
SET SESSION group_concat_max_len = 1073741824;
SELECT MD5(CONCAT_WS('#',
  (SELECT GROUP_CONCAT(CONCAT_WS(',', id, nombre, email, alta, IFNULL(nota, 'NULL')) ORDER BY id SEPARATOR '|') FROM clientes),
  (SELECT GROUP_CONCAT(CONCAT_WS(',', id, cliente_id, importe, HEX(datos)) ORDER BY id SEPARATOR '|') FROM pedidos),
  (SELECT COUNT(*) FROM auditoria), (SELECT COUNT(*) FROM resumen),
  (SELECT COUNT(*) FROM information_schema.routines WHERE routine_schema = DATABASE()),
  (SELECT COUNT(*) FROM information_schema.triggers WHERE trigger_schema = DATABASE())));
SQL
}
ANTES="$(huella demo)"

ENV=(-e DB_NAME=demo -e MARIADB_CNF=/tmp/app.cnf -e BACKUP_PASSFILE=/tmp/clave -e BACKUP_DIR=/tmp/b)
F="$(docker exec "${ENV[@]}" "$NOMBRE" bash /plantillas/backups/backup_mariadb.sh | tail -n 1)"
echo "backup: $F"
docker exec "${ENV[@]}" "$NOMBRE" bash /plantillas/backups/restaurar_prueba_mariadb.sh "$F"
[ -z "$(sqlroot -N -B -e "SHOW DATABASES LIKE 'restore\\_test\\_%'")" ] || { echo "FALLA: quedo la base temporal" >&2; exit 1; }

# Desastre: se borra la base y se recupera en una base vacia creada aparte (como en Plesk) con RESTORE_DB
sqlroot -e "DROP DATABASE demo; CREATE DATABASE demo CHARACTER SET utf8mb4"
docker exec "${ENV[@]}" -e RESTORE_DB=demo "$NOMBRE" bash /plantillas/backups/restaurar_prueba_mariadb.sh "$F"
DESPUES="$(huella demo)"
if [ -n "$ANTES" ] && [ "$ANTES" = "$DESPUES" ]; then
  echo "SIMULACRO OK: datos, vista, procedimiento y trigger identicos tras borrar y restaurar (huella $ANTES)"
else
  echo "SIMULACRO FALLA: huella antes '$ANTES' despues '$DESPUES'" >&2; exit 1
fi
