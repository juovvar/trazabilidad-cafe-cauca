"""Extensiones compartidas: MongoDB, rate limit y CSRF."""

from flask import current_app
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from pymongo import MongoClient

# El endpoint `static` queda exento automáticamente.
limitador = Limiter(key_func=get_remote_address, default_limits=["100 per minute"])
csrf = CSRFProtect()


def iniciar_mongo(app):
    """Crea el cliente de MongoDB. No hace ping: se conecta en la primera consulta."""
    cliente = MongoClient(
        app.config["MONGODB_URI"],
        tz_aware=True,
        serverSelectionTimeoutMS=5000,
    )
    app.extensions["mongo"] = cliente
    app.extensions["bd"] = cliente[app.config["NOMBRE_BD"]]


def obtener_bd():
    return current_app.extensions["bd"]
