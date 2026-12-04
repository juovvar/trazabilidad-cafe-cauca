#!/usr/bin/env bash
# Levanta MongoDB como replica set de un nodo para el CI (jobs `pruebas` y `navegador`).
# La misma versión de Atlas. El miembro se anuncia como localhost:27017, que en el
# runner es el puerto publicado. Cada espera tiene su límite; si se agota, se
# muestran los logs del contenedor. Ver despliegue.md, «Integración continua».
set -euo pipefail

docker run -d --name mongodb -p 27017:27017 mongo:8.0 --replSet rs0 --bind_ip_all
mongo() { docker exec mongodb mongosh --quiet --eval "$1"; }
export -f mongo
if ! timeout 60 bash -c 'until mongo "db.adminCommand({ ping: 1 }).ok" >/dev/null 2>&1; do sleep 2; done'; then
  echo "MongoDB no respondió al ping en 60 s."; docker logs mongodb; exit 1
fi
mongo 'rs.initiate({ _id: "rs0", members: [{ _id: 0, host: "localhost:27017" }] })'
if ! timeout 60 bash -c 'until [ "$(mongo "db.hello().isWritablePrimary" 2>/dev/null)" = "true" ]; do sleep 2; done'; then
  echo "El nodo no llegó a PRIMARY en 60 s."; docker logs mongodb; exit 1
fi
mongo 'rs.status().members[0].stateStr'
