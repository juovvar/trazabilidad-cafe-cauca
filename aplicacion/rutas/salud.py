"""Health check de Render.

Hace un ping a MongoDB: si la base no responde, devuelve 503 para que Render
detecte el servicio en mal estado (despliegue.md, «Problemas conocidos»).

- Usa el cliente creado una sola vez en `iniciar_mongo` (extensiones.py), con
  su pool de conexiones: no abre una conexión nueva en cada chequeo.
- El ping tiene un tiempo de espera propio (`pymongo.timeout`), más corto que
  el `serverSelectionTimeoutMS` del cliente, para que el chequeo nunca se
  quede colgado.
- El cuerpo del 503 es genérico: ni hosts, ni nombre de la base, ni el mensaje
  de la excepción. El detalle va solo al log del servidor.
- Sin sesión y exenta del rate limit, para que Render pueda consultarla cada
  pocos segundos. Las cabeceras de seguridad se agregan igual que en cualquier
  otra respuesta (after_request de seguridad/cabeceras.py).
"""

import pymongo
from flask import Blueprint, current_app, jsonify
from pymongo.errors import PyMongoError

from aplicacion.extensiones import limitador, obtener_bd

# Segundos. Menor que serverSelectionTimeoutMS (5 s) del cliente.
TIEMPO_PING_S = 2

bp = Blueprint("salud", __name__)


@bp.get("/salud")
@limitador.exempt
def salud():
    try:
        with pymongo.timeout(TIEMPO_PING_S):
            obtener_bd().command("ping")
    except PyMongoError as error:
        current_app.logger.error("Health check: MongoDB no respondió al ping (%s): %s", type(error).__name__, error)
        return jsonify(estado="no_disponible"), 503
    return jsonify(estado="ok")
