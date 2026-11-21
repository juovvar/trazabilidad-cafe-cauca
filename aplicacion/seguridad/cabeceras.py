"""Cabeceras de seguridad (propuesta, secciones 4.1 y 4.2).

Se agregan en un solo `after_request`, para que no dependan de cada ruta.
"""

from flask import request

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


def politica_csp(produccion):
    # upgrade-insecure-requests en http://localhost pediría el CSS y el JS por https y los rompería.
    directivas = DIRECTIVAS_CSP + (("upgrade-insecure-requests",) if produccion else ())
    return "; ".join(directivas)


def registrar_limpieza_retry_after(app):
    """flask-limiter pone Retry-After en toda respuesta con límite, aunque sea 200.

    Solo tiene sentido en un 429. Flask corre los `after_request` en orden inverso al
    registro, así que esta función debe registrarse ANTES de `limitador.init_app`
    para correr después de que el limitador agregue la cabecera.
    """

    @app.after_request
    def quitar_retry_after(respuesta):
        if respuesta.status_code != 429:
            respuesta.headers.pop("Retry-After", None)
        return respuesta


def registrar_cabeceras(app):
    produccion = app.config["PRODUCCION"]
    csp = politica_csp(produccion)

    @app.after_request
    def poner_cabeceras(respuesta):
        respuesta.headers["Content-Security-Policy"] = csp
        for nombre, valor in CABECERAS_COMUNES.items():
            respuesta.headers[nombre] = valor
        if produccion:
            respuesta.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        # Páginas y API no se guardan en caché: con «atrás» no se ve el panel tras cerrar sesión.
        if request.endpoint != "static":
            respuesta.headers["Cache-Control"] = "no-store"
        return respuesta
