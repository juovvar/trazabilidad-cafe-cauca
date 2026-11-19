"""Validador de la colección `lotes` (modelo de datos, secciones 4 y 6.4).

El beneficio guarda campos distintos según el proceso. El `oneOf` de la
raíz tiene una rama por proceso: cada rama fija el valor de `proceso` y
solo admite los campos del beneficio de ese proceso.
"""

from aplicacion.catalogos import (
    ESTADOS_ETAPA,
    ESTADOS_LOTE,
    ETAPA_COMPLETADA,
    METODOS_SECADO,
    METODOS_SECADO_CEREZA,
    MUNICIPIOS_CAUCA,
    PROCESO_HONEY,
    PROCESO_LAVADO,
    PROCESO_NATURAL,
    PROCESOS,
    TIPOS_HONEY,
    TIPOS_TANQUE,
    VARIEDADES,
)
from aplicacion.esquemas.cata import ESQUEMA_CATA
from aplicacion.esquemas.tipos import (
    entero,
    enum,
    estados_de_etapa,
    fecha,
    kilos,
    porcentaje,
    referencia,
    texto,
)


def _comunes_etapa():
    return {"estado": enum(ESTADOS_ETAPA), "fecha_inicio": fecha(), "fecha_fin": fecha()}


def _rama_beneficio(proceso, campos, requeridos):
    """Rama del oneOf: un proceso y los únicos campos de beneficio que admite."""
    return {
        "properties": {
            "proceso": {"enum": [proceso]},
            "etapas": {
                "properties": {
                    "beneficio": {
                        "additionalProperties": False,
                        "properties": {**_comunes_etapa(), **campos},
                        "anyOf": estados_de_etapa(["fecha_fin", *requeridos]),
                    }
                }
            },
        }
    }


ORIGEN = {
    "bsonType": "object",
    "required": ["finca", "vereda", "municipio", "altura_msnm", "productor"],
    "additionalProperties": False,
    "properties": {
        "finca": texto(maximo=80),
        "vereda": texto(maximo=80),
        "municipio": enum(MUNICIPIOS_CAUCA),
        "altura_msnm": entero(),
        "productor": texto(maximo=80),
    },
}

COSECHA = {
    "bsonType": "object",
    "required": ["estado", "fecha_inicio", "fecha_fin", "kg_cereza", "porcentaje_madura"],
    "additionalProperties": False,
    "properties": {
        "estado": {"enum": [ETAPA_COMPLETADA]},
        "fecha_inicio": fecha(),
        "fecha_fin": fecha(),
        "kg_cereza": kilos(),
        "porcentaje_madura": porcentaje(),
    },
}

# Los campos propios del beneficio los define el oneOf de la raíz.
BENEFICIO = {
    "bsonType": "object",
    "required": ["estado", "fecha_inicio"],
    "properties": _comunes_etapa(),
}

SECADO = {
    "bsonType": "object",
    "required": ["estado", "fecha_inicio"],
    "additionalProperties": False,
    "properties": {
        **_comunes_etapa(),
        "metodo": enum(METODOS_SECADO),
        "dias": entero(1, 60),
        "humedad_final": porcentaje(),
        "kg_pergamino_seco": kilos(),
    },
    # En curso se acepta cualquier humedad; para completarlo, de 10 a 12 %.
    "anyOf": estados_de_etapa(
        ["fecha_fin", "metodo", "dias", "humedad_final", "kg_pergamino_seco"],
        al_completar={"humedad_final": {"minimum": 10, "maximum": 12}},
    ),
}

VENTA = {
    "bsonType": "object",
    "required": ["estado", "fecha_inicio"],
    "additionalProperties": False,
    "properties": {
        **_comunes_etapa(),
        "comprador": texto(2, 120),
        "kg_vendidos": kilos(),
        "precio_kg": entero(1, 1000000),
        "total": entero(0),
    },
    "anyOf": estados_de_etapa(["fecha_fin", "comprador", "kg_vendidos", "precio_kg", "total"]),
}

ESQUEMA_LOTE = {
    "bsonType": "object",
    "required": [
        "codigo",
        "productor_id",
        "finca_id",
        "origen",
        "variedad",
        "proceso",
        "estado",
        "etapas",
        "creado_en",
        "actualizado_en",
    ],
    "additionalProperties": False,
    "properties": {
        "_id": referencia(),
        "codigo": texto(patron="^CAU-[0-9]{4}-[0-9]{4}$"),
        "productor_id": referencia(),
        "finca_id": referencia(),
        "origen": ORIGEN,
        "variedad": enum(VARIEDADES),
        "proceso": enum(PROCESOS),
        "estado": enum(ESTADOS_LOTE),
        "etapas": {
            "bsonType": "object",
            "required": ["cosecha"],
            "additionalProperties": False,
            # Orden de las etapas: cada una exige la anterior.
            "dependencies": {
                "beneficio": ["cosecha"],
                "secado": ["beneficio"],
                "venta": ["secado"],
            },
            "properties": {
                "cosecha": COSECHA,
                "beneficio": BENEFICIO,
                "secado": SECADO,
                "venta": VENTA,
            },
        },
        "cata": ESQUEMA_CATA,
        "creado_en": fecha(),
        "actualizado_en": fecha(),
    },
    # Esquema flexible del Beneficio: una rama por proceso.
    "oneOf": [
        _rama_beneficio(
            PROCESO_LAVADO,
            {
                "kg_pergamino_humedo": kilos(),
                "horas_fermentacion": entero(1, 120),
                "tipo_tanque": enum(TIPOS_TANQUE),
                "numero_lavadas": entero(1, 10),
                "porcentaje_flotes": porcentaje(),
            },
            ["horas_fermentacion", "tipo_tanque", "numero_lavadas", "porcentaje_flotes"],
        ),
        _rama_beneficio(
            PROCESO_HONEY,
            {
                "kg_pergamino_humedo": kilos(),
                "tipo_honey": enum(TIPOS_HONEY),
                "porcentaje_mucilago": porcentaje(),
            },
            ["tipo_honey", "porcentaje_mucilago"],
        ),
        _rama_beneficio(
            PROCESO_NATURAL,
            {
                "dias_secado_cereza": entero(1, 60),
                "metodo_secado_cereza": enum(METODOS_SECADO_CEREZA),
            },
            ["dias_secado_cereza", "metodo_secado_cereza"],
        ),
    ],
}

# kg vendidos ≤ kg de pergamino seco: es la única regla que compara dos
# campos del mismo documento, así que va en un $expr junto al $jsonSchema.
REGLA_KILOS_VENDIDOS = {
    "$expr": {
        "$or": [
            {"$eq": [{"$type": "$etapas.venta.kg_vendidos"}, "missing"]},
            {"$lte": ["$etapas.venta.kg_vendidos", "$etapas.secado.kg_pergamino_seco"]},
        ]
    }
}

VALIDADOR_LOTES = {"$and": [{"$jsonSchema": ESQUEMA_LOTE}, REGLA_KILOS_VENDIDOS]}
