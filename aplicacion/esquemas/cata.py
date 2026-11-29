"""Subdocumento `cata` del lote (modelo de datos, sección 6.4).

La cata va embebida en el lote; este esquema lo importa `lote.py`.
"""

from aplicacion.catalogos import CLASIFICACIONES_CATA, MAXIMO_OBSERVACIONES, NOTAS_SABOR
from aplicacion.esquemas.tipos import decimal, enum, fecha, referencia, texto

ESQUEMA_CATA = {
    "bsonType": "object",
    "required": ["puntaje", "clasificacion", "notas", "catador_id", "catador_nombre", "fecha"],
    "additionalProperties": False,
    "properties": {
        "puntaje": decimal(0, 100),
        "clasificacion": enum(CLASIFICACIONES_CATA),
        "notas": {
            "bsonType": "array",
            "maxItems": 6,
            "uniqueItems": True,
            "items": enum(NOTAS_SABOR),
        },
        "observaciones": texto(maximo=MAXIMO_OBSERVACIONES),
        "catador_id": referencia(),
        "catador_nombre": texto(maximo=80),
        "fecha": fecha(),
    },
}
