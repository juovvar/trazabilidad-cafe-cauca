"""Configuración de la aplicación a partir de las variables de entorno.

En local las variables vienen del archivo .env; en Render, de su panel.
Los mensajes de error nombran la variable que falla, pero nunca su valor.
"""

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent

ENTORNO_DESARROLLO = "desarrollo"
ENTORNO_PRODUCCION = "produccion"
ENTORNOS = (ENTORNO_DESARROLLO, ENTORNO_PRODUCCION)

VARIABLES_OBLIGATORIAS = ("MONGODB_URI", "NOMBRE_BD", "SECRET_KEY", "ENTORNO")
LONGITUD_MINIMA_SECRET_KEY = 32

DURACION_SESION = timedelta(hours=8)

# Proxies de Render que agregan una entrada a X-Forwarded-For (lo usa ProxyFix).
# Verificado en Render el 20 de noviembre de 2026, también con una IP falsa en la cabecera:
# Cloudflare (con la IP del cliente), un nodo de Cloudflare y el balanceador de Render.
# Si Render cambia su infraestructura, hay que volver a medirlo (documentacion/despliegue.md,
# «ProxyFix»).
PROXIES_X_FOR = 3


class ErrorConfiguracion(Exception):
    """La configuración está incompleta o no es válida."""


def cargar_configuracion(sobrescribir=None):
    """Devuelve el diccionario de configuración de Flask.

    `sobrescribir` reemplaza valores después de leer el entorno (lo usan las pruebas).
    """
    load_dotenv(RAIZ / ".env")
    sobrescribir = dict(sobrescribir or {})

    valores = {}
    faltantes = []
    for nombre in VARIABLES_OBLIGATORIAS:
        valor = sobrescribir.pop(nombre, None) or os.environ.get(nombre, "").strip()
        if not valor:
            faltantes.append(nombre)
        valores[nombre] = valor
    if faltantes:
        raise ErrorConfiguracion(
            f"Faltan variables de entorno: {', '.join(faltantes)} (ver .env.ejemplo)."
        )

    entorno = valores["ENTORNO"]
    if entorno not in ENTORNOS:
        raise ErrorConfiguracion(f"ENTORNO debe ser uno de: {', '.join(ENTORNOS)}.")
    produccion = entorno == ENTORNO_PRODUCCION
    if produccion and len(valores["SECRET_KEY"]) < LONGITUD_MINIMA_SECRET_KEY:
        raise ErrorConfiguracion(
            f"SECRET_KEY debe tener al menos {LONGITUD_MINIMA_SECRET_KEY} caracteres en producción."
        )

    # Opcional. El administrador principal es el único que puede desactivar, activar,
    # restablecer o cambiar el correo de otros administradores, y nadie lo modifica a él
    # desde la app. Sin ella, ningún administrador toca a otro (flujos.md, caso 4).
    if "ADMIN_PRINCIPAL_CORREO" in sobrescribir:
        principal = sobrescribir.pop("ADMIN_PRINCIPAL_CORREO")
    else:
        principal = os.environ.get("ADMIN_PRINCIPAL_CORREO")
    principal = (principal or "").strip().lower() or None

    configuracion = {
        **valores,
        "ADMIN_PRINCIPAL_CORREO": principal,
        "PRODUCCION": produccion,
        "DEBUG": False,
        # Cookie de sesión
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": produccion,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PERMANENT_SESSION_LIFETIME": DURACION_SESION,
        # La sesión dura 8 horas desde el ingreso, no desde la última petición.
        "SESSION_REFRESH_EACH_REQUEST": False,
        # Tamaño máximo del cuerpo de una petición
        "MAX_CONTENT_LENGTH": 100 * 1024,
        # CSRF: el token vive lo que vive la sesión
        "WTF_CSRF_TIME_LIMIT": None,
        # Rate limit. En memoria: Gunicorn debe correr con un solo proceso (ver despliegue.md).
        "RATELIMIT_ENABLED": True,
        "RATELIMIT_STORAGE_URI": "memory://",
        "RATELIMIT_STRATEGY": "moving-window",
        "RATELIMIT_HEADERS_ENABLED": True,
    }
    configuracion.update(sobrescribir)
    return configuracion
