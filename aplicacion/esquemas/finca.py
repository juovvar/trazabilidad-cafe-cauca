"""Validador de la colección `fincas` (modelo de datos, sección 6.3)."""

from aplicacion.catalogos import MUNICIPIOS_CAUCA, VARIEDADES
from aplicacion.esquemas.tipos import decimal, entero, enum, fecha, referencia, texto

VALIDADOR_FINCAS = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "productor_id",
            "nombre",
            "vereda",
            "municipio",
            "altura_msnm",
            "hectareas_cafe",
            "variedades",
            "creado_en",
        ],
        "additionalProperties": False,
        "properties": {
            "_id": referencia(),
            "productor_id": referencia(),
            "nombre": texto(2, 80),
            "vereda": texto(2, 80),
            "municipio": enum(MUNICIPIOS_CAUCA),
            "altura_msnm": entero(1200, 2300),
            "hectareas_cafe": decimal(0.1, 50),
            "variedades": {
                "bsonType": "array",
                "minItems": 1,
                "maxItems": 5,
                "uniqueItems": True,
                "items": enum(VARIEDADES),
            },
            "creado_en": fecha(),
        },
    }
}
