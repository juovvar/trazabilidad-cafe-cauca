"""Cabeceras de seguridad (propuesta, secciones 4.1 y 4.2).

Se agregan en un solo `after_request`, para que no dependan de cada ruta.
"""

from pathlib import PurePosixPath

from flask import Flask, Response, request

# Caché de los archivos estáticos (documentacion/despliegue.md, «Caché de los archivos
# estáticos»). Por defecto, `no-cache`: el navegador guarda el archivo, pero lo revalida en
# cada carga con el ETag (304 si no cambió). El ETag de Werkzeug depende del mtime del
# archivo, y cada despliegue en Render clona el repositorio, así que un despliegue invalida
# todo. No se versionan las URL (?v=): los import relativos entre módulos, las fuentes del
# CSS y el fetch de la guía no heredarían la versión.
CACHE_ESTATICOS = "no-cache"
# Las fuentes no cambian: si se reemplaza una, se le cambia el nombre (y el @font-face).
CACHE_ESTATICOS_POR_EXTENSION = {".woff2": "public, max-age=2592000"}

DIRECTIVAS_CSP = (
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
)

CABECERAS_COMUNES = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


def politica_csp(produccion: bool) -> str:
    # upgrade-insecure-requests en http://localhost pediría el CSS y el JS por https y los rompería.
    directivas = DIRECTIVAS_CSP + (("upgrade-insecure-requests",) if produccion else ())
    return "; ".join(directivas)


def politica_cache_estatico(nombre_archivo: str | None) -> str:
    """Cache-Control de un archivo estático según su extensión (lo desconocido, `no-cache`)."""
    extension = PurePosixPath(nombre_archivo or "").suffix.lower()
    return CACHE_ESTATICOS_POR_EXTENSION.get(extension, CACHE_ESTATICOS)


def registrar_limpieza_retry_after(app: Flask) -> None:
    """flask-limiter pone Retry-After en toda respuesta con límite, aunque sea 200.

    Solo tiene sentido en un 429. Flask corre los `after_request` en orden inverso al
    registro, así que esta función debe registrarse ANTES de `limitador.init_app`
    para correr después de que el limitador agregue la cabecera.
    """

    @app.after_request
    def quitar_retry_after(respuesta: Response) -> Response:
        if respuesta.status_code != 429:
            respuesta.headers.pop("Retry-After", None)
        return respuesta


def registrar_cabeceras(app: Flask) -> None:
    produccion = app.config["PRODUCCION"]
    csp = politica_csp(produccion)

    @app.after_request
    def poner_cabeceras(respuesta: Response) -> Response:
        respuesta.headers["Content-Security-Policy"] = csp
        for nombre, valor in CABECERAS_COMUNES.items():
            respuesta.headers[nombre] = valor
        if produccion:
            respuesta.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # Páginas y API no se guardan en caché: con «atrás» no se ve el panel tras cerrar sesión.
        # Los estáticos siguen la política de arriba (también en el 304 y en el 404).
        if request.endpoint == "static":
            nombre = (request.view_args or {}).get("filename", "")
            respuesta.headers["Cache-Control"] = politica_cache_estatico(nombre)
        else:
            respuesta.headers["Cache-Control"] = "no-store"
        return respuesta
