"""Validador de la colección `contadores` (modelo de datos, sección 6.5)."""

from aplicacion.esquemas.tipos import entero, texto

VALIDADOR_CONTADORES = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "valor"],
        "additionalProperties": False,
        "properties": {
            "_id": texto(patron="^lotes-[0-9]{4}$"),
            "valor": entero(0, 9999),
        },
    }
}
