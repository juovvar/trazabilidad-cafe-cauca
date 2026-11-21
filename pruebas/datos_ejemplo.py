"""Documentos de ejemplo de `documentacion/modelo_de_datos.md`.

Cada función devuelve un documento nuevo, para que las pruebas puedan
modificarlo sin afectar a las demás.
"""

from datetime import datetime, timezone

from bson import ObjectId

ID_PRODUCTOR_AURELIO = ObjectId("6650a1f0c2b7e4a1d0000101")
ID_USUARIO_AURELIO = ObjectId("6650a1f0c2b7e4a1d0000011")
ID_USUARIA_LUZ_MARINA = ObjectId("6650a1f0c2b7e4a1d0000014")
ID_FINCA_LA_ESPERANZA = ObjectId("6650a1f0c2b7e4a1d0000201")
ID_FINCA_EL_MIRADOR = ObjectId("6650a1f0c2b7e4a1d0000202")


def utc(anio, mes, dia, hora=5, minuto=0):
    """Fecha en UTC. Las 05:00 UTC son la medianoche en Colombia."""
    return datetime(anio, mes, dia, hora, minuto, tzinfo=timezone.utc)


def productor_aurelio():
    return {
        "_id": ID_PRODUCTOR_AURELIO,
        "nombre": "Aurelio Muñoz Daza",
        "documento": "10614821",
        "municipio": "Cajibío",
        "telefono": "3128450917",
        "activo": True,
        "creado_en": utc(2026, 6, 2, 13, 50),
    }


def usuario_productor():
    return {
        "_id": ID_USUARIO_AURELIO,
        "nombre": "Aurelio Muñoz Daza",
        "correo": "aurelio.munoz@ejemplo.co",
        "hash_contrasena": "scrypt:32768:8:1$Qm9ejemplo$7f3cejemploejemplo",
        "rol": "productor",
        "productor_id": ID_PRODUCTOR_AURELIO,
        "activo": True,
        "debe_cambiar_contrasena": False,
        "intentos_fallidos": 0,
        "version_sesion": 0,
        "bloqueado_hasta": None,
        "ultimo_ingreso": utc(2026, 11, 19, 12, 40),
        "creado_en": utc(2026, 6, 2, 14, 0),
    }


def usuario_catador():
    return {
        "_id": ID_USUARIA_LUZ_MARINA,
        "nombre": "Luz Marina Ordóñez",
        "correo": "luz.ordonez@ejemplo.co",
        "hash_contrasena": "scrypt:32768:8:1$ejemplo$ejemploejemploejemplo",
        "rol": "catador",
        "activo": True,
        "debe_cambiar_contrasena": False,
        "intentos_fallidos": 0,
        "version_sesion": 0,
        "bloqueado_hasta": None,
        "ultimo_ingreso": utc(2026, 11, 19, 13, 5),
        "creado_en": utc(2026, 6, 2, 14, 10),
    }


def finca_la_esperanza():
    return {
        "_id": ID_FINCA_LA_ESPERANZA,
        "productor_id": ID_PRODUCTOR_AURELIO,
        "nombre": "La Esperanza",
        "vereda": "Siberia",
        "municipio": "Cajibío",
        "altura_msnm": 1780,
        "hectareas_cafe": 3.5,
        "variedades": ["castillo", "caturra"],
        "creado_en": utc(2026, 6, 3, 15, 0),
    }


def _origen_la_esperanza():
    return {
        "finca": "La Esperanza",
        "vereda": "Siberia",
        "municipio": "Cajibío",
        "altura_msnm": 1780,
        "productor": "Aurelio Muñoz Daza",
    }


def lote_0147_en_venta():
    """CAU-2026-0147: lavado, catado y con la venta en curso (captura 01)."""
    return {
        "_id": ObjectId("6650a1f0c2b7e4a1d0000147"),
        "codigo": "CAU-2026-0147",
        "productor_id": ID_PRODUCTOR_AURELIO,
        "finca_id": ID_FINCA_LA_ESPERANZA,
        "origen": _origen_la_esperanza(),
        "variedad": "castillo",
        "proceso": "lavado",
        "estado": "en_venta",
        "etapas": {
            "cosecha": {
                "estado": "completada",
                "fecha_inicio": utc(2026, 10, 6),
                "fecha_fin": utc(2026, 10, 8),
                "kg_cereza": 1240.0,
                "porcentaje_madura": 92.0,
            },
            "beneficio": {
                "estado": "completada",
                "fecha_inicio": utc(2026, 10, 8),
                "fecha_fin": utc(2026, 10, 9),
                "kg_pergamino_humedo": 512.0,
                "horas_fermentacion": 18,
                "tipo_tanque": "baldosa",
                "numero_lavadas": 3,
                "porcentaje_flotes": 2.0,
            },
            "secado": {
                "estado": "completada",
                "fecha_inicio": utc(2026, 10, 9),
                "fecha_fin": utc(2026, 10, 26),
                "metodo": "marquesina",
                "dias": 17,
                "humedad_final": 11.2,
                "kg_pergamino_seco": 248.0,
            },
            "venta": {
                "estado": "en_curso",
                "fecha_inicio": utc(2026, 11, 12),
                "comprador": "Exportadora Origen Andino",
                "precio_kg": 31200,
            },
        },
        "cata": {
            "puntaje": 86.25,
            "clasificacion": "excelente",
            "notas": ["panela", "citrico", "caramelo"],
            "observaciones": (
                "Acidez brillante tipo mandarina, cuerpo medio y sedoso. "
                "Final largo y dulce, a panela."
            ),
            "catador_id": ID_USUARIA_LUZ_MARINA,
            "catador_nombre": "Luz Marina Ordóñez",
            "fecha": utc(2026, 11, 3, 15, 30),
        },
        "creado_en": utc(2026, 10, 8, 21, 0),
        "actualizado_en": utc(2026, 11, 12, 16, 20),
    }


def lote_0147_vendido():
    """El mismo lote con la venta completada (captura 19)."""
    lote = lote_0147_en_venta()
    lote["estado"] = "vendido"
    lote["etapas"]["venta"] = {
        "estado": "completada",
        "fecha_inicio": utc(2026, 11, 12),
        "fecha_fin": utc(2026, 11, 20),
        "comprador": "Exportadora Origen Andino",
        "kg_vendidos": 248.0,
        "precio_kg": 31200,
        "total": 7737600,
    }
    return lote


def lote_0152_honey():
    """CAU-2026-0152: honey rojo, con el secado en curso (día 15, 13,4 %)."""
    return {
        "_id": ObjectId("6650a1f0c2b7e4a1d0000152"),
        "codigo": "CAU-2026-0152",
        "productor_id": ID_PRODUCTOR_AURELIO,
        "finca_id": ID_FINCA_LA_ESPERANZA,
        "origen": _origen_la_esperanza(),
        "variedad": "caturra",
        "proceso": "honey",
        "estado": "en_proceso",
        "etapas": {
            "cosecha": {
                "estado": "completada",
                "fecha_inicio": utc(2026, 10, 18),
                "fecha_fin": utc(2026, 10, 20),
                "kg_cereza": 1150.0,
                "porcentaje_madura": 90.0,
            },
            "beneficio": {
                "estado": "completada",
                "fecha_inicio": utc(2026, 10, 20),
                "fecha_fin": utc(2026, 10, 21),
                "kg_pergamino_humedo": 470.0,
                "tipo_honey": "rojo",
                "porcentaje_mucilago": 60.0,
            },
            "secado": {
                "estado": "en_curso",
                "fecha_inicio": utc(2026, 11, 4),
                "metodo": "marquesina",
                "dias": 15,
                "humedad_final": 13.4,
            },
        },
        "creado_en": utc(2026, 10, 20, 22, 0),
        "actualizado_en": utc(2026, 11, 19, 14, 0),
    }


def lote_0158_natural():
    """CAU-2026-0158: natural, finca El Mirador, con el beneficio completado."""
    return {
        "_id": ObjectId("6650a1f0c2b7e4a1d0000158"),
        "codigo": "CAU-2026-0158",
        "productor_id": ID_PRODUCTOR_AURELIO,
        "finca_id": ID_FINCA_EL_MIRADOR,
        "origen": {
            "finca": "El Mirador",
            "vereda": "La Venta",
            "municipio": "Cajibío",
            "altura_msnm": 1920,
            "productor": "Aurelio Muñoz Daza",
        },
        "variedad": "tabi",
        "proceso": "natural",
        "estado": "en_proceso",
        "etapas": {
            "cosecha": {
                "estado": "completada",
                "fecha_inicio": utc(2026, 11, 17),
                "fecha_fin": utc(2026, 11, 17),
                "kg_cereza": 900.0,
                "porcentaje_madura": 91.0,
            },
            "beneficio": {
                "estado": "completada",
                "fecha_inicio": utc(2026, 11, 18),
                "fecha_fin": utc(2026, 12, 12),
                "dias_secado_cereza": 24,
                "metodo_secado_cereza": "camas_africanas",
            },
        },
        "creado_en": utc(2026, 11, 17, 20, 0),
        "actualizado_en": utc(2026, 12, 12, 18, 0),
    }
