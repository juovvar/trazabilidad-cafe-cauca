"""Cifrado y verificación de contraseñas (propuesta, sección 4.4)."""

import secrets

from werkzeug.security import check_password_hash, generate_password_hash

LONGITUD_MINIMA = 10
LONGITUD_MAXIMA = 128

# Hash de una contraseña al azar. Se verifica contra él cuando el correo no existe,
# para que la respuesta tarde lo mismo y no delate qué correos están registrados.
_HASH_SIMULADO = generate_password_hash(secrets.token_urlsafe(32))


def cifrar(contrasena: str) -> str:
    return generate_password_hash(contrasena)


def verificar(hash_guardado: str, contrasena: str) -> bool:
    return check_password_hash(hash_guardado, contrasena)


def verificar_simulado(contrasena: str) -> bool:
    check_password_hash(_HASH_SIMULADO, contrasena)
    return False


def error_contrasena_nueva(contrasena: object) -> str | None:
    """Devuelve el mensaje de error de una contraseña nueva, o None si sirve."""
    if not isinstance(contrasena, str) or len(contrasena) < LONGITUD_MINIMA:
        return f"La contraseña debe tener al menos {LONGITUD_MINIMA} caracteres."
    if len(contrasena) > LONGITUD_MAXIMA:
        return f"La contraseña puede tener como máximo {LONGITUD_MAXIMA} caracteres."
    return None
