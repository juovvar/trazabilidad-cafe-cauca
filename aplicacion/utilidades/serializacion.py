"""Conversión de los tipos de MongoDB a JSON.

`ObjectId` pasa a texto y las fechas a ISO 8601 en UTC (terminadas en Z).
"""

from datetime import date, datetime, timezone

from bson import ObjectId
from flask.json.provider import DefaultJSONProvider


def valor_json(valor):
    """Convierte un valor suelto; devuelve el mismo valor si no hace falta convertirlo."""
    if isinstance(valor, ObjectId):
        return str(valor)
    if isinstance(valor, datetime):
        if valor.tzinfo is None:
            valor = valor.replace(tzinfo=timezone.utc)
        return valor.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


def a_json(objeto):
    """Copia `objeto` (dict, lista o valor) con los tipos de MongoDB ya convertidos."""
    if isinstance(objeto, dict):
        return {clave: a_json(valor) for clave, valor in objeto.items()}
    if isinstance(objeto, (list, tuple)):
        return [a_json(valor) for valor in objeto]
    return valor_json(objeto)


class ProveedorJson(DefaultJSONProvider):
    """Proveedor JSON de Flask que entiende ObjectId y fechas."""

    sort_keys = False
    ensure_ascii = False

    @staticmethod
    def default(objeto):
        convertido = valor_json(objeto)
        if convertido is not objeto:
            return convertido
        return DefaultJSONProvider.default(objeto)
