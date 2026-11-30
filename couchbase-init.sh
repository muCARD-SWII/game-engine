#!/bin/bash
# Inicializa Couchbase para Identity: cluster + bucket + scope + colecciones.
# Idempotente: se puede ejecutar varias veces.
#
# Identity (src/shared/config/indexes.js) usa rutas fijas `users`.`identity`.`users`
# y `users`.`identity`.`recovery_codes`, asi que:
#   bucket = users  |  scope = identity  |  colecciones = users, recovery_codes
set -u

CLI="couchbase-cli"
URL="http://${CB_HOST}:8091"

echo "[init] Intentando inicializar el cluster..."
$CLI cluster-init -c "$URL" \
  --cluster-username "$CB_USER" \
  --cluster-password "$CB_PASSWORD" \
  --cluster-name mucard \
  --services data,index,query \
  --cluster-ramsize 1024 \
  --cluster-index-ramsize 256 \
  --index-storage-setting default || echo "[init] Cluster ya inicializado (se continua)."

echo "[init] Creando bucket ${CB_BUCKET}..."
$CLI bucket-create -c "$URL" \
  --username "$CB_USER" --password "$CB_PASSWORD" \
  --bucket "$CB_BUCKET" \
  --bucket-type couchbase \
  --bucket-ramsize 256 || echo "[init] El bucket ya existe (se continua)."

echo "[init] Esperando a que el bucket este online..."
for _ in $(seq 1 30); do
  if curl -sf -u "$CB_USER:$CB_PASSWORD" "$URL/pools/default/buckets/$CB_BUCKET" > /dev/null; then
    break
  fi
  sleep 2
done

echo "[init] Creando scope identity..."
$CLI collection-manage -c "$URL" \
  --username "$CB_USER" --password "$CB_PASSWORD" \
  --bucket "$CB_BUCKET" \
  --create-scope identity || echo "[init] El scope ya existe (se continua)."

for col in users recovery_codes; do
  echo "[init] Creando coleccion identity.${col}..."
  $CLI collection-manage -c "$URL" \
    --username "$CB_USER" --password "$CB_PASSWORD" \
    --bucket "$CB_BUCKET" \
    --create-collection "identity.${col}" || echo "[init] La coleccion ya existe (se continua)."
done

echo "[init] Listo. UI: http://localhost:8091"