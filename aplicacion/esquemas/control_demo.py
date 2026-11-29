"""Validador de la colección `control_demo` (modelo de datos, secciones 2.7 y 6.7).

Un solo documento, `_id: "reinicio"`, con la fecha del último reinicio
automático de la demo y el candado que evita dos reinicios a la vez
(flujos.md, sección 10.3).
"""

from aplicacion.esquemas.tipos import booleano, enum, fecha

ID_CONTROL_REINICIO = "reinicio"

VALIDADOR_CONTROL_DEMO = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["_id", "en_curso"],
        "additionalProperties": False,
        "properties": {
            "_id": {"bsonType": "string", **enum([ID_CONTROL_REINICIO])},
            "en_curso": booleano(),
            "en_curso_desde": fecha(),
            "ultimo_reinicio": fecha(),
        },
    }
}
