"""Validador de la colección `usuarios` (modelo de datos, sección 6.1)."""

from aplicacion.catalogos import ROL_ADMINISTRADOR, ROL_CATADOR, ROL_PRODUCTOR, ROLES
from aplicacion.esquemas.tipos import booleano, entero, enum, fecha, referencia, texto

VALIDADOR_USUARIOS = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": [
            "nombre",
            "correo",
            "hash_contrasena",
            "rol",
            "activo",
            "debe_cambiar_contrasena",
            "intentos_fallidos",
            "version_sesion",
            "creado_en",
        ],
        "additionalProperties": False,
        "properties": {
            "_id": referencia(),
            "nombre": texto(3, 80),
            "correo": texto(maximo=254, patron=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
            "hash_contrasena": texto(20),
            "rol": enum(ROLES),
            "productor_id": referencia(),
            "activo": booleano(),
            "debe_cambiar_contrasena": booleano(),
            "intentos_fallidos": entero(0),
            # Sube al cerrar sesión o cambiar la contraseña: invalida las cookies anteriores.
            "version_sesion": entero(0),
            "bloqueado_hasta": {"bsonType": ["date", "null"]},
            "ultimo_ingreso": {"bsonType": ["date", "null"]},
            "creado_en": fecha(),
            # Solo lo pone cargar_demostracion. Sin el campo, la cuenta no es de demostración.
            "es_demo": booleano(),
        },
        # productor_id es obligatorio para el productor y prohibido en los demás roles.
        "anyOf": [
            {"properties": {"rol": {"enum": [ROL_PRODUCTOR]}}, "required": ["productor_id"]},
            {
                "properties": {"rol": {"enum": [ROL_ADMINISTRADOR, ROL_CATADOR]}},
                "not": {"required": ["productor_id"]},
            },
        ],
    }
}
