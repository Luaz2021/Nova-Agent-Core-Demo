#!/usr/bin/env bash
# Prueba REAL con Postgres en Docker (necesita el daemon de Docker en marcha). Simulacro completo con datos falsos:
# crear datos -> huella -> backup_postgres.sh -> restaurar_prueba.sh -> BORRAR la base -> restaurar -> misma huella.
# Todo en una red de Docker interna (sin salida ni puertos publicados) y se borra al acabar.
#   bash tests/prueba_real_docker.sh            (Linux, WSL o Git Bash en Windows)
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash: que no convierta /plantillas/... en C:/Program Files/Git/...
AQUI="$(cd "$(dirname "$0")/.." && pwd)"
AQUI_DOCKER="$(cygpath -m "$AQUI" 2>/dev/null || echo "$AQUI")"
NOMBRE="novaprueba-pg-$$"; RED="novaprueba-red-$$"; IMAGEN="${IMAGEN_PG:-postgres:16-alpine}"
limpiar() { docker rm -fv "$NOMBRE" >/dev/null 2>&1 || true; docker network rm "$RED" >/dev/null 2>&1 || true; }
trap limpiar EXIT
CLAVE_BD="pg$(date +%s%N | sha256sum | head -c 20)"   # aleatoria en cada ejecucion

docker network create --internal "$RED" >/dev/null
# la imagen alpine no trae bash ni openssl: se instalan antes de pasar a la red interna
docker run -d --name "$NOMBRE" -e POSTGRES_PASSWORD="$CLAVE_BD" -v "$AQUI_DOCKER:/plantillas:ro" "$IMAGEN" >/dev/null
docker exec "$NOMBRE" sh -c 'command -v bash >/dev/null && command -v openssl >/dev/null || apk add --no-cache bash openssl >/dev/null'
docker network disconnect bridge "$NOMBRE"; docker network connect "$RED" "$NOMBRE"
for _ in $(seq 1 60); do docker exec "$NOMBRE" pg_isready -U postgres >/dev/null 2>&1 && break; sleep 1; done

pg() { docker exec -i -u postgres -e PGUSER=postgres "$NOMBRE" "$@"; }
pg psql -X -q -c "CREATE DATABASE demo" >/dev/null
pg psql -X -q -d demo -v ON_ERROR_STOP=1 >/dev/null <<'SQL'
CREATE TABLE clientes(id int PRIMARY KEY, nombre text NOT NULL, email text, alta date, nota text);
CREATE TABLE pedidos(id int PRIMARY KEY, cliente_id int REFERENCES clientes(id), importe numeric(10,2), datos bytea);
INSERT INTO clientes SELECT g, 'Cliente ñandú ' || g, 'c' || g || '@ejemplo.test', date '2026-01-01' + g,
       CASE WHEN g % 7 = 0 THEN NULL ELSE 'nota «' || g || '»' END FROM generate_series(1,300) g;
INSERT INTO pedidos SELECT g, 1 + g % 300, (g * 3.17)::numeric(10,2), decode(md5(g::text), 'hex') FROM generate_series(1,1000) g;
CREATE VIEW resumen AS SELECT cliente_id, sum(importe) total FROM pedidos GROUP BY cliente_id;
SQL
HUELLA_SQL="SELECT md5((SELECT string_agg(c::text, '|' ORDER BY id) FROM clientes c) || (SELECT string_agg(p::text, '|' ORDER BY id) FROM pedidos p) || (SELECT count(*) FROM resumen)::text)"
ANTES="$(pg psql -X -tA -d demo -c "$HUELLA_SQL")"

docker exec "$NOMBRE" sh -c 'head -c 32 /dev/urandom | base64 > /tmp/clave && chown postgres /tmp/clave && chmod 600 /tmp/clave'
ENV=(-e PGUSER=postgres -e DB_NAME=demo -e BACKUP_PASSFILE=/tmp/clave -e BACKUP_DIR=/tmp/b)
F="$(docker exec -u postgres "${ENV[@]}" "$NOMBRE" bash /plantillas/backups/backup_postgres.sh | tail -n 1)"
echo "backup: $F"
docker exec -u postgres "${ENV[@]}" "$NOMBRE" bash /plantillas/backups/restaurar_prueba.sh "$F"

# Desastre: se borra la base y se recupera desde el backup cifrado
pg dropdb demo
pg createdb demo
docker exec -u postgres -e PGUSER=postgres "$NOMBRE" sh -c \
  "openssl enc -d -aes-256-cbc -pbkdf2 -pass file:/tmp/clave -in '$F' | pg_restore --no-owner --exit-on-error -d demo"
DESPUES="$(pg psql -X -tA -d demo -c "$HUELLA_SQL")"
if [ -n "$ANTES" ] && [ "$ANTES" = "$DESPUES" ]; then
  echo "SIMULACRO OK: datos identicos tras borrar y restaurar (huella $ANTES)"
else
  echo "SIMULACRO FALLA: huella antes '$ANTES' despues '$DESPUES'" >&2; exit 1
fi
