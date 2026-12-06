"""Validación de entradas (propuesta, sección 4.3; modelo de datos, sección 9.4).

Cada ruta declara una lista blanca de campos con su tipo y sus límites.
Lo que no está en la lista, o llega con otro tipo, se rechaza con un 400.
El resultado es un diccionario nuevo armado aquí: el JSON recibido nunca
se usa directamente como filtro ni como $set.
"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast

from bson import ObjectId
from flask import request

MENSAJE_GENERAL = "Revisa los datos enviados."
PROFUNDIDAD_MAXIMA = 10
PATRON_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class ErrorValidacion(Exception):
    """Datos inválidos. `campos` relaciona cada campo con su mensaje de error."""

    def __init__(self, campos: dict[str, str] | None = None, mensaje: str = MENSAJE_GENERAL) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.campos = campos or {}


@dataclass(frozen=True)
class Campo:
    """Regla de un campo.

    `minimo` y `maximo` son longitudes para los textos, valores para los números
    y cantidad de elementos para las listas. En una lista, `opciones` se aplica
    a cada elemento (textos sin repetir). `decimales` limita los decimales de un
    `float`, y `mayor_que` es un mínimo que no se incluye (los kilos deben ser
    mayores que 0). Una fecha (`date`) llega como texto «AAAA-MM-DD».
    """

    tipo: type
    obligatorio: bool = True
    minimo: float | None = None
    maximo: float | None = None
    opciones: tuple | None = None
    recortar: bool = True
    decimales: int | None = None
    mayor_que: float | None = None


def clave_peligrosa(clave: object) -> bool:
    return not isinstance(clave, str) or clave.startswith("$") or "." in clave


def rechazar_claves_peligrosas(valor: object, profundidad: int = 0) -> None:
    """Rechaza claves que empiecen por `$` o contengan `.`, a cualquier profundidad."""
    if profundidad > PROFUNDIDAD_MAXIMA:
        raise ErrorValidacion(mensaje="Los datos tienen demasiados niveles.")
    if isinstance(valor, dict):
        for clave, interno in valor.items():
            if clave_peligrosa(clave):
                raise ErrorValidacion(mensaje="Los datos tienen claves no permitidas.")
            rechazar_claves_peligrosas(interno, profundidad + 1)
    elif isinstance(valor, list):
        for interno in valor:
            rechazar_claves_peligrosas(interno, profundidad + 1)


def leer_json() -> dict[str, Any]:
    """Devuelve el cuerpo de la petición si es un objeto JSON sin claves peligrosas."""
    try:
        datos = request.get_json(silent=True)
    except RecursionError:
        datos = None
    if not isinstance(datos, dict):
        raise ErrorValidacion(mensaje="Se esperaba un objeto JSON.")
    rechazar_claves_peligrosas(datos)
    return datos


def validar(datos: object, esquema: Mapping[str, Campo]) -> dict[str, Any]:
    """Aplica la lista blanca `esquema` ({campo: Campo}) y devuelve los valores convertidos."""
    if not isinstance(datos, dict):
        raise ErrorValidacion(mensaje="Se esperaba un objeto JSON.")
    rechazar_claves_peligrosas(datos)

    errores = {}
    for clave in datos:
        if clave not in esquema:
            errores[clave] = "Campo no permitido."

    limpios = {}
    for nombre, regla in esquema.items():
        try:
            valor = _convertir(datos.get(nombre), regla)
        except ValueError as error:
            errores[nombre] = str(error)
            continue
        if valor is not None:
            limpios[nombre] = valor

    if errores:
        raise ErrorValidacion(errores)
    return limpios


def a_object_id(texto: object) -> ObjectId:
    """Convierte un identificador recibido; si no es válido, responde 400 sin tocar la base."""
    if not isinstance(texto, str) or not ObjectId.is_valid(texto):
        raise ErrorValidacion(mensaje="El identificador no es válido.")
    return ObjectId(texto)


def _convertir(valor: Any, regla: Campo) -> Any:
    if isinstance(valor, str) and regla.tipo is str and regla.recortar:
        valor = valor.strip()
    if valor is None or valor == "":
        if regla.obligatorio:
            raise ValueError("Este campo es obligatorio.")
        return None

    if regla.tipo is str:
        if not isinstance(valor, str):
            raise ValueError("Debe ser un texto.")
        _revisar_rango(len(valor), regla, "caracteres")
    elif regla.tipo is bool:
        if not isinstance(valor, bool):
            raise ValueError("Debe ser verdadero o falso.")
    elif regla.tipo is int:
        # bool es subclase de int en Python: se excluye a propósito.
        if isinstance(valor, bool) or not isinstance(valor, int):
            raise ValueError("Debe ser un número entero.")
        _revisar_rango(valor, regla)
    elif regla.tipo is float:
        if isinstance(valor, bool) or not isinstance(valor, (int, float)):
            raise ValueError("Debe ser un número.")
        valor = float(valor)
        if not math.isfinite(valor):
            raise ValueError("Debe ser un número.")
        _revisar_rango(valor, regla)
        if regla.decimales is not None and _cantidad_decimales(valor) > regla.decimales:
            raise ValueError(f"Puede tener como máximo {regla.decimales} decimales.")
    elif regla.tipo is date:
        if not isinstance(valor, str) or not PATRON_FECHA.fullmatch(valor):
            raise ValueError("Escribe la fecha como AAAA-MM-DD.")
        try:
            valor = date.fromisoformat(valor)
        except ValueError:
            raise ValueError("La fecha no existe.") from None
    elif regla.tipo is list:
        if not isinstance(valor, list):
            raise ValueError("Debe ser una lista.")
        if not valor and regla.obligatorio:
            raise ValueError("Este campo es obligatorio.")
        if regla.minimo is not None and len(valor) < regla.minimo:
            raise ValueError(f"Elige al menos {regla.minimo:g}.")
        if regla.maximo is not None and len(valor) > regla.maximo:
            raise ValueError(f"Puedes elegir como máximo {regla.maximo:g}.")
        if any(not isinstance(elemento, str) for elemento in valor):
            raise ValueError("Los valores deben ser textos.")
        if regla.opciones is not None and any(elemento not in regla.opciones for elemento in valor):
            raise ValueError("Hay un valor que no está permitido.")
        if len(set(valor)) != len(valor):
            raise ValueError("Hay valores repetidos.")
        return list(valor)
    else:
        raise TypeError(f"Tipo no soportado en la lista blanca: {regla.tipo!r}")

    if regla.opciones is not None and valor not in regla.opciones:
        raise ValueError("El valor no está permitido.")
    return valor


def _cantidad_decimales(valor: float) -> int:
    """Decimales de un float tal como se escribió.

    `repr` da la representación decimal más corta que reproduce el float
    (1.15 → «1.15», no 1.149999…), así que no depende del ruido binario.
    """
    # `exponent` solo es 'n', 'N' o 'F' para NaN o infinito, y `_convertir` ya los
    # rechaza con math.isfinite antes de llamar a esta función: aquí siempre es int.
    exponente = cast(int, Decimal(repr(valor)).as_tuple().exponent)
    return max(0, -exponente)


def _revisar_rango(medida: float, regla: Campo, unidad: str | None = None) -> None:
    sufijo = f" {unidad}" if unidad else ""
    if regla.mayor_que is not None and medida <= regla.mayor_que:
        raise ValueError(f"Debe ser mayor que {regla.mayor_que:g}.")
    if regla.minimo is not None and medida < regla.minimo:
        raise ValueError(f"Debe tener al menos {regla.minimo:g}{sufijo}." if unidad else f"Debe ser al menos {regla.minimo:g}.")
    if regla.maximo is not None and medida > regla.maximo:
        raise ValueError(f"Puede tener como máximo {regla.maximo:g}{sufijo}." if unidad else f"Debe ser como máximo {regla.maximo:g}.")
