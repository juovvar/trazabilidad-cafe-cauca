"""Límites de peticiones (propuesta, sección 4.8) y bloqueo por correo.

Por IP, con flask-limiter:
- Inicio de sesión: 5 por minuto y 20 por hora.
- Entrada a la demostración con un botón: 10 por minuto y 60 por hora. No se
  prueba ninguna contraseña, y un salón o un jurado puede compartir la IP.
- Rutas que modifican datos: 30 por minuto (límite compartido).
- Resto: 100 por minuto (límite por defecto, en extensiones.py).

Bloqueo por correo: los fallos de inicio de sesión se cuentan por correo
normalizado, exista o no, en el mismo almacenamiento del limitador. Tras
5 fallos seguidos el correo queda bloqueado hasta 5 minutos. La respuesta
es la misma para un correo registrado que para uno inventado.
"""

import math
import time

from flask import request
from limits import parse

from aplicacion.extensiones import limitador

LIMITE_LOGIN_IP = "5 per minute;20 per hour"
LIMITE_DEMO_IP = "10 per minute;60 per hour"
LIMITE_ESCRITURA = "30 per minute"
LIMITE_FALLOS_CORREO = parse("5 per 5 minutes")
FALLOS_PARA_BLOQUEO = LIMITE_FALLOS_CORREO.amount
ESPACIO_FALLOS = "fallos-login"

METODOS_DE_LECTURA = ("GET", "HEAD", "OPTIONS")

limite_escritura = limitador.shared_limit(
    LIMITE_ESCRITURA,
    scope="escritura",
    exempt_when=lambda: request.method in METODOS_DE_LECTURA,
)


def normalizar_correo(correo: str) -> str:
    return correo.strip().lower()


def segundos_bloqueo(correo: str) -> int:
    """Segundos que faltan para desbloquear el correo, o 0 si no está bloqueado."""
    estrategia = limitador.limiter
    if estrategia.test(LIMITE_FALLOS_CORREO, ESPACIO_FALLOS, correo):
        return 0
    reinicio = estrategia.get_window_stats(LIMITE_FALLOS_CORREO, ESPACIO_FALLOS, correo).reset_time
    return max(1, math.ceil(reinicio - time.time()))


def registrar_fallo(correo: str) -> None:
    limitador.limiter.hit(LIMITE_FALLOS_CORREO, ESPACIO_FALLOS, correo)


def limpiar_fallos(correo: str) -> None:
    """Un ingreso exitoso reinicia la cuenta: el bloqueo es por fallos seguidos."""
    limitador.limiter.clear(LIMITE_FALLOS_CORREO, ESPACIO_FALLOS, correo)
