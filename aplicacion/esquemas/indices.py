"""Índices de cada colección (modelo de datos, sección 7).

Cada índice es (colección, nombre, claves, opciones). Los nombres son
explícitos para que el script pueda reconocerlos al volver a correrlo.
"""

from aplicacion.configuracion import DURACION_SESION

# Intercalación española de nivel 1: compara solo la letra base.
COLLATION_NOMBRES = {"locale": "es", "strength": 1}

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
        # Sin distinguir mayúsculas ni tildes; en español la ñ es otra letra («Peña» ≠ «Pena»).
        {"unique": True, "collation": COLLATION_NOMBRES},
    ),
    ("lotes", "lotes_codigo_unico", [("codigo", 1)], {"unique": True}),
    ("lotes", "lotes_productor_actividad", [("productor_id", 1), ("actualizado_en", -1)], {}),
    ("lotes", "lotes_estado_actividad", [("estado", 1), ("actualizado_en", -1)], {}),
    ("lotes", "lotes_municipio", [("origen.municipio", 1)], {}),
    ("lotes", "lotes_proceso", [("proceso", 1)], {}),
    ("lotes", "lotes_catador", [("cata.catador_id", 1)], {}),
    # Reportes por rango de fechas (modelo de datos, sección 8).
    ("lotes", "lotes_cata_fecha", [("cata.fecha", 1)], {}),
    ("lotes", "lotes_venta_fecha", [("etapas.venta.fecha_fin", 1)], {}),
    # Sesiones activas (modelo de datos, sección 2.8): la lista del Perfil y el borrado por usuario.
    ("sesiones", "sesiones_usuario", [("usuario_id", 1), ("inicio", -1)], {}),
    # TTL: la sesión dura 8 h desde `inicio` (duración absoluta). MongoDB borra con
    # retraso (el monitor corre cada 60 s), así que la validación también filtra por `inicio`.
    (
        "sesiones",
        "sesiones_inicio_ttl",
        [("inicio", 1)],
        {"expireAfterSeconds": int(DURACION_SESION.total_seconds())},
    ),
]
