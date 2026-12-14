"""Validadores $jsonSchema e índices de MongoDB.

`preparar_base` crea o actualiza las colecciones y sus índices. La usan
`herramientas/crear_colecciones.py` y las pruebas, para que las dos
apliquen exactamente lo mismo.
"""

from aplicacion.esquemas.contador import VALIDADOR_CONTADORES
from aplicacion.esquemas.control_demo import VALIDADOR_CONTROL_DEMO
from aplicacion.esquemas.finca import VALIDADOR_FINCAS
from aplicacion.esquemas.indices import INDICES
from aplicacion.esquemas.lote import VALIDADOR_LOTES
from aplicacion.esquemas.productor import VALIDADOR_PRODUCTORES
from aplicacion.esquemas.sesion import VALIDADOR_SESIONES
from aplicacion.esquemas.usuario import VALIDADOR_USUARIOS

VALIDADORES = {
    "usuarios": VALIDADOR_USUARIOS,
    "productores": VALIDADOR_PRODUCTORES,
    "fincas": VALIDADOR_FINCAS,
    "lotes": VALIDADOR_LOTES,
    "contadores": VALIDADOR_CONTADORES,
    "control_demo": VALIDADOR_CONTROL_DEMO,
    "sesiones": VALIDADOR_SESIONES,
}

NIVEL_VALIDACION = "strict"
ACCION_VALIDACION = "error"


def preparar_base(bd):
    """Crea o actualiza colecciones e índices. Se puede correr varias veces.

    Devuelve un resumen con la acción aplicada a cada colección e índice.
    """
    return {"colecciones": _preparar_colecciones(bd), "indices": _preparar_indices(bd)}


def _preparar_colecciones(bd):
    existentes = {c["name"]: c.get("options", {}) for c in bd.list_collections()}
    resumen = []
    for nombre, validador in VALIDADORES.items():
        if nombre not in existentes:
            bd.create_collection(
                nombre,
                validator=validador,
                validationLevel=NIVEL_VALIDACION,
                validationAction=ACCION_VALIDACION,
            )
            accion = "creada"
        elif _misma_validacion(existentes[nombre], validador):
            accion = "sin cambios"
        else:
            bd.command(
                "collMod",
                nombre,
                validator=validador,
                validationLevel=NIVEL_VALIDACION,
                validationAction=ACCION_VALIDACION,
            )
            accion = "validador actualizado"
        resumen.append((nombre, accion))
    return resumen


def _misma_validacion(opciones, validador):
    return (
        opciones.get("validator") == validador
        and opciones.get("validationLevel", "strict") == NIVEL_VALIDACION
        and opciones.get("validationAction", "error") == ACCION_VALIDACION
    )


def _preparar_indices(bd):
    resumen = []
    for coleccion, nombre, claves, opciones in INDICES:
        actual = bd[coleccion].index_information().get(nombre)
        if actual is None:
            accion = "creado"
        elif _mismo_indice(actual, claves, opciones):
            accion = "sin cambios"
        else:
            bd[coleccion].drop_index(nombre)
            accion = "recreado"
        if accion != "sin cambios":
            bd[coleccion].create_index(claves, name=nombre, **opciones)
        resumen.append((coleccion, nombre, accion))
    return resumen


def _mismo_indice(actual, claves, opciones):
    return (
        list(actual["key"]) == list(claves)
        and actual.get("unique", False) == opciones.get("unique", False)
        and actual.get("partialFilterExpression") == opciones.get("partialFilterExpression")
        and actual.get("expireAfterSeconds") == opciones.get("expireAfterSeconds")
        and _misma_collation(actual.get("collation"), opciones.get("collation"))
    )


def _misma_collation(actual, esperada):
    """MongoDB devuelve la intercalación completa: se comparan solo las claves declaradas."""
    if esperada is None:
        return actual is None
    return actual is not None and all(actual.get(clave) == valor for clave, valor in esperada.items())
