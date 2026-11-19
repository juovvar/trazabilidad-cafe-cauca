"""Validador de la colección `productores` (modelo de datos, sección 6.2)."""

from aplicacion.catalogos import MUNICIPIOS_CAUCA
from aplicacion.esquemas.tipos import booleano, enum, fecha, referencia, texto

VALIDADOR_PRODUCTORES = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["nombre", "documento", "municipio", "telefono", "activo", "creado_en"],
        "additionalProperties": False,
        "properties": {
            "_id": referencia(),
            "nombre": texto(3, 80),
            "documento": texto(patron="^[0-9]{6,10}$"),
            "municipio": enum(MUNICIPIOS_CAUCA),
            "telefono": texto(patron="^3[0-9]{9}$"),
            "activo": booleano(),
            "creado_en": fecha(),
        },
    }
}
