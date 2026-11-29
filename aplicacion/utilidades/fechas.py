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


MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
MESES_LARGOS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def a_dia_colombia(fecha):
    """Una fecha guardada (datetime UTC, con o sin zona) → el día de Colombia (date)."""
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(ZONA_COLOMBIA).date()


def formatear_hace(momento, ahora=None):
    """Tiempo transcurrido: «hace menos de un minuto», «hace 12 minutos» o «hace 3 h».

    Se redondea hacia abajo. Un momento futuro (relojes desfasados) cuenta como
    «hace menos de un minuto».
    """
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    minutos = int(((ahora or ahora_utc()) - momento).total_seconds() // 60)
    if minutos < 1:
        return "hace menos de un minuto"
    if minutos < 60:
        return "hace 1 minuto" if minutos == 1 else f"hace {minutos} minutos"
    return f"hace {minutos // 60} h"


def formatear_dia(dia):
    """date → «17 nov 2026», como lo muestran las pantallas."""
    return f"{dia.day:02d} {MESES[dia.month - 1]} {dia.year}"


def formatear_dia_largo(dia):
    """date → «jueves 19 nov 2026» (encabezado del panel)."""
    return f"{DIAS_SEMANA[dia.weekday()]} {dia.day} {MESES[dia.month - 1]} {dia.year}"


def saludo(hora):
    """Hora de Colombia (0–23) → «Buenos días», «Buenas tardes» o «Buenas noches»."""
    if 5 <= hora < 12:
        return "Buenos días"
    if 12 <= hora < 19:
        return "Buenas tardes"
    return "Buenas noches"
