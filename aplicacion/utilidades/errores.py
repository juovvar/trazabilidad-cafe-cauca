"""Respuestas de error genéricas (propuesta, sección 4.11).

En `/api/` y `/demo/` se responde JSON; en las páginas, `error.html`. Los detalles
técnicos van solo al registro del servidor, nunca al usuario.
"""

import math
import time

from flask import g, jsonify, redirect, render_template, request, url_for
from flask_limiter import RateLimitExceeded
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from aplicacion.extensiones import limitador
from aplicacion.seguridad.validacion import ErrorValidacion

# estado: (título de la página, texto para el usuario)
MENSAJES = {
    400: ("Solicitud no válida", "Revisa los datos e inténtalo otra vez."),
    401: ("Inicia sesión", "Necesitas iniciar sesión para continuar."),
    403: (
        "No tienes permiso para ver esta página",
        "Esta sección no está disponible para tu usuario. Si crees que es un error, habla con el administrador.",
    ),
    404: (
        "Esta página no existe",
        "Puede que el enlace esté mal escrito o que el lote ya no esté registrado.",
    ),
    405: ("Acción no permitida", "Esta acción no está disponible aquí."),
    409: ("No se puede hacer ahora", "La acción no corresponde al estado actual de los datos."),
    413: ("Demasiados datos", "La solicitud es demasiado grande."),
    429: ("Demasiados intentos", "Espera unos minutos e inténtalo de nuevo."),
    500: ("Algo salió mal", "Tuvimos un problema. Inténtalo otra vez en unos minutos."),
}

# El 429 de la API. Sin pistas: no dice si el correo existe, cuántos intentos
# quedan ni cuándo se desbloquea (flujos.md, caso 1, E2 y E3).
MENSAJE_DEMASIADOS_INTENTOS = "{}. {}".format(*MENSAJES[429])

# El inicio de sesión no envía `segundos` en su 429 (ni por correo ni por IP).
ENDPOINT_INICIO_SESION = "autenticacion.iniciar_sesion"

# El texto de la página 404 habla de lotes (es el del diseño); la API usa uno genérico.
MENSAJE_404_API = "No se encontró lo que buscas."


class ErrorApi(Exception):
    """Error controlado con su estado HTTP y un mensaje apto para el usuario."""

    def __init__(self, estado, mensaje=None, codigo=None, extra=None):
        super().__init__(mensaje or MENSAJES.get(estado, MENSAJES[500])[1])
        self.estado = estado
        self.mensaje = mensaje
        self.codigo = codigo
        self.extra = extra or {}


# Rutas que responden JSON. /demo/ no está bajo /api/ (es la entrada a la
# demostración), pero la llama el JavaScript del login y muestra su mensaje.
PREFIJOS_JSON = ("/api/", "/demo/")


def es_api():
    return request.path.startswith(PREFIJOS_JSON)


def responder_error(estado, mensaje=None, codigo=None, extra=None):
    titulo, texto = MENSAJES.get(estado, MENSAJES[500])
    if es_api():
        if estado == 404 and not mensaje:
            texto = MENSAJE_404_API
        cuerpo = {"error": mensaje or texto}
        if codigo:
            cuerpo["codigo"] = codigo
        cuerpo.update(extra or {})
        return jsonify(cuerpo), estado
    if estado == 401:
        return redirect(url_for("paginas.iniciar_sesion", motivo="expirada"))
    pagina = render_template(
        "error.html",
        estado=estado,
        titulo=titulo,
        texto=mensaje or texto,
        con_sesion=_usuario_para_la_pagina() is not None,
    )
    return pagina, estado


def _usuario_para_la_pagina():
    """El usuario con sesión válida, para dibujar el armazón en la página de error.

    Si la vista ya lo cargó, está en g. Si no (por ejemplo, un 404 de una ruta
    inexistente), se lee de la sesión. Cualquier falla, incluida una base caída
    que provocó un 500, deja la página sin armazón en vez de romperla.
    """
    usuario = g.get("usuario")
    if usuario is not None:
        return usuario
    try:
        from aplicacion.seguridad.decoradores import usuario_de_la_sesion

        usuario = usuario_de_la_sesion()
    except Exception:
        return None
    if usuario is not None:
        g.usuario = usuario
    return usuario


def segundos_para_reintentar():
    limite = limitador.current_limit
    if limite is None:
        return 60
    # reset_at viene redondeado hacia arriba: se recorta a la ventana del límite.
    return max(1, min(limite.limit.get_expiry(), math.ceil(limite.reset_at - time.time())))


def registrar_errores(app):
    @app.errorhandler(ErrorApi)
    def error_api(error):
        return responder_error(error.estado, error.mensaje, error.codigo, error.extra)

    @app.errorhandler(ErrorValidacion)
    def error_validacion(error):
        return responder_error(400, error.mensaje, "validacion", {"campos": error.campos})

    @app.errorhandler(CSRFError)
    def error_csrf(_error):
        return responder_error(400, "La página caducó. Recárgala e inténtalo otra vez.", "csrf")

    @app.errorhandler(RateLimitExceeded)
    def error_limite(_error):
        extra = {} if request.endpoint == ENDPOINT_INICIO_SESION else {"segundos": segundos_para_reintentar()}
        return responder_error(429, MENSAJE_DEMASIADOS_INTENTOS, "demasiados_intentos", extra)

    @app.errorhandler(HTTPException)
    def error_http(error):
        estado = error.code if error.code in MENSAJES else (500 if (error.code or 500) >= 500 else 400)
        return responder_error(estado)

    @app.errorhandler(Exception)
    def error_inesperado(error):
        app.logger.exception("Error no controlado en %s %s", request.method, request.path)
        return responder_error(500)
