"""Validador de la colección `sesiones` (modelo de datos, secciones 2.8 y 6.8).

Un documento por inicio de sesión de una cuenta que no es de demostración
(«Sesiones activas» en Perfil, flujos.md, caso 12). Expira solo con el índice
TTL sobre `inicio` (esquemas/indices.py). No guarda la IP ni el User-Agent:
`navegador` es una etiqueta del catálogo de servicios/sesiones.py.
"""

from aplicacion.esquemas.tipos import entero, fecha, referencia, texto

LONGITUD_MAXIMA_NAVEGADOR = 60

VALIDADOR_SESIONES = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "usuario_id", "version_sesion", "inicio", "ultima_actividad", "navegador"],
        "additionalProperties": False,
        "properties": {
            "_id": referencia(),
            "usuario_id": referencia(),
            "version_sesion": entero(0),
            "inicio": fecha(),
            "ultima_actividad": fecha(),
            "navegador": texto(1, LONGITUD_MAXIMA_NAVEGADOR),
        },
    }
}
