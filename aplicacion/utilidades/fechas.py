"""Fechas en la hora de Colombia (modelo de datos, «Convenciones de tipos»).

Las fechas se guardan en UTC. Las de las etapas no tienen hora: un día de
Colombia se guarda a las 05:00Z, que es su medianoche (UTC−5). Colombia no
tiene horario de verano, así que basta una zona fija y no hace falta el
paquete tzdata en Windows.
"""

from datetime import datetime, timedelta, timezone

ZONA_COLOMBIA = timezone(timedelta(hours=-5), "America/Bogota")


def ahora_utc():
    return datetime.now(timezone.utc)


def ahora_colombia():
    return ahora_utc().astimezone(ZONA_COLOMBIA)


def hoy_colombia():
    """La fecha de hoy en Colombia: a las 9 p. m. del 30 de noviembre, sigue siendo 30."""
    return ahora_colombia().date()


def anio_colombia():
    return ahora_colombia().year


def a_fecha_utc(dia):
    """Un día de Colombia (date) → su medianoche en UTC (las 05:00Z de ese día)."""
    return datetime(dia.year, dia.month, dia.day, tzinfo=ZONA_COLOMBIA).astimezone(timezone.utc)
