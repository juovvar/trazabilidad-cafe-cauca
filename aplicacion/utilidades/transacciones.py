"""Transacciones de MongoDB (modelo de datos, sección 5.5).

Solo para las operaciones que escriben en más de un documento y deben ser todo o
nada (hoy: activar o desactivar un productor y su usuario). Lo de un solo
documento sigue con la condición en el filtro, que ya es atómico.

- La sesión sale de `bd.client`, así que los servicios no cambian de firma.
- `with_transaction` reintenta solo lo que PyMongo marca como transitorio
  (`TransientTransactionError` y `UnknownTransactionCommitResult`). Por eso la
  operación debe poder repetirse: vuelve a leer todo con `session=`.
- Un `ErrorApi` (404, 403, 409) lanzado dentro aborta la transacción y llega
  igual a quien llama.
- Un MongoDB standalone no admite transacciones: el servidor responde con el
  código 20 (IllegalOperation). Se convierte en un 503 `sin_transacciones` con
  mensaje genérico, y el motivo exacto va solo al registro del servidor.
"""

import logging

from pymongo.errors import OperationFailure

from aplicacion.utilidades.errores import ErrorApi

# «Transaction numbers are only allowed on a replica set member or mongos».
CODIGO_SIN_REPLICA_SET = 20
MENSAJE_SIN_TRANSACCIONES = "No se pudo completar la acción en este momento. Inténtalo más tarde."
REGISTRO_SIN_REPLICA_SET = (
    "MongoDB no admite transacciones: debe correr como replica set "
    "(ver documentacion/despliegue.md, «MongoDB como replica set de un nodo»)."
)

registro = logging.getLogger(__name__)


def en_transaccion(bd, operacion):
    """Corre `operacion(sesion)` dentro de una transacción y devuelve su resultado."""
    try:
        with bd.client.start_session() as sesion:
            return sesion.with_transaction(operacion)
    except OperationFailure as error:
        if error.code != CODIGO_SIN_REPLICA_SET:
            raise
        registro.error(REGISTRO_SIN_REPLICA_SET)
        raise ErrorApi(503, MENSAJE_SIN_TRANSACCIONES, "sin_transacciones") from None
