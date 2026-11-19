"""Fixtures compartidas de las pruebas.

Las pruebas de base de datos usan una base aparte, `bitacora_cafetera_pruebas`,
que se crea al iniciar y se borra al terminar. Nunca tocan la base de NOMBRE_BD.
"""

import os
from pathlib import Path

import pytest
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from aplicacion.esquemas import VALIDADORES, preparar_base

RAIZ = Path(__file__).resolve().parent.parent
NOMBRE_BD_PRUEBAS = "bitacora_cafetera_pruebas"


@pytest.fixture(scope="session")
def bd():
    load_dotenv(RAIZ / ".env")
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        pytest.fail("Falta MONGODB_URI en el archivo .env (ver .env.ejemplo).", pytrace=False)

    # Protección: nunca borrar una base que no sea de pruebas.
    if not NOMBRE_BD_PRUEBAS.endswith("_pruebas") or NOMBRE_BD_PRUEBAS == os.environ.get("NOMBRE_BD"):
        pytest.fail("La base de pruebas debe terminar en _pruebas y ser distinta de NOMBRE_BD.", pytrace=False)

    cliente = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        cliente.admin.command("ping")
    except PyMongoError:
        cliente.close()
        pytest.fail("No se pudo conectar a MongoDB. ¿Está encendido el servidor?", pytrace=False)

    cliente.drop_database(NOMBRE_BD_PRUEBAS)
    base = cliente[NOMBRE_BD_PRUEBAS]
    preparar_base(base)
    yield base
    cliente.drop_database(NOMBRE_BD_PRUEBAS)
    cliente.close()


@pytest.fixture
def bd_limpia(bd):
    """La base de pruebas, vaciada después de cada prueba (conserva validadores e índices)."""
    yield bd
    for nombre in VALIDADORES:
        bd[nombre].delete_many({})
