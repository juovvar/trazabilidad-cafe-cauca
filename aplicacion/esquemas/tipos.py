"""Piezas comunes para armar los validadores $jsonSchema.

Cada función devuelve un diccionario nuevo, para que ningún esquema
comparta objetos con otro.
"""

from aplicacion.catalogos import ETAPA_COMPLETADA, ETAPA_EN_CURSO

# PyMongo guarda los enteros de Python como int o long según su tamaño,
# nunca como double. Por eso los decimales aceptan también enteros.
ENTERO = ["int", "long"]
DECIMAL = ["int", "long", "double"]


def enum(valores):
    """Restringe el campo a los valores de un catálogo."""
    return {"enum": list(valores)}


def texto(minimo=None, maximo=None, patron=None):
    esquema = {"bsonType": "string"}
    if minimo is not None:
        esquema["minLength"] = minimo
    if maximo is not None:
        esquema["maxLength"] = maximo
    if patron is not None:
        esquema["pattern"] = patron
    return esquema


def entero(minimo=None, maximo=None):
    return _numero(ENTERO, minimo, maximo)


def decimal(minimo=None, maximo=None):
    return _numero(DECIMAL, minimo, maximo)


def kilos():
    """Kilos: mayor que 0 y como máximo 100.000."""
    return {"bsonType": list(DECIMAL), "minimum": 0, "exclusiveMinimum": True, "maximum": 100000}


def porcentaje():
    return decimal(0, 100)


def fecha():
    return {"bsonType": "date"}


def referencia():
    return {"bsonType": "objectId"}


def booleano():
    return {"bsonType": "bool"}


def estados_de_etapa(requeridos, al_completar=None):
    """anyOf de una etapa: datos parciales en curso, todos al completarla."""
    completada = {
        "properties": {"estado": {"enum": [ETAPA_COMPLETADA]}, **(al_completar or {})},
        "required": list(requeridos),
    }
    return [{"properties": {"estado": {"enum": [ETAPA_EN_CURSO]}}}, completada]


def _numero(tipos, minimo, maximo):
    esquema = {"bsonType": list(tipos)}
    if minimo is not None:
        esquema["minimum"] = minimo
    if maximo is not None:
        esquema["maximum"] = maximo
    return esquema
