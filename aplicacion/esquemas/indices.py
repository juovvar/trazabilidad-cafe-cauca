"""Índices de cada colección (modelo de datos, sección 7).

Cada índice es (colección, nombre, claves, opciones). Los nombres son
explícitos para que el script pueda reconocerlos al volver a correrlo.
"""

INDICES = [
    ("usuarios", "usuarios_correo_unico", [("correo", 1)], {"unique": True}),
    (
        "usuarios",
        "usuarios_productor_unico",
        [("productor_id", 1)],
        {"unique": True, "partialFilterExpression": {"productor_id": {"$exists": True}}},
    ),
    ("productores", "productores_documento_unico", [("documento", 1)], {"unique": True}),
    (
        "fincas",
        "fincas_productor_nombre_unico",
        [("productor_id", 1), ("nombre", 1)],
        {"unique": True},
    ),
    ("lotes", "lotes_codigo_unico", [("codigo", 1)], {"unique": True}),
    ("lotes", "lotes_productor_actividad", [("productor_id", 1), ("actualizado_en", -1)], {}),
    ("lotes", "lotes_estado_actividad", [("estado", 1), ("actualizado_en", -1)], {}),
    ("lotes", "lotes_municipio", [("origen.municipio", 1)], {}),
    ("lotes", "lotes_proceso", [("proceso", 1)], {}),
    ("lotes", "lotes_catador", [("cata.catador_id", 1)], {}),
]
