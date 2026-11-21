"""Respuestas de error genéricas (propuesta, sección 4.11).

En `/api/` se responde JSON; en las páginas, `error.html`. Los detalles
técnicos van solo al registro del servidor, nunca al usuario.
"""

import math
import time

from flask import jsonify, redirect, render_template, request, session, url_for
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
    429: ("Demasiados intentos", "Espera un momento e inténtalo otra vez."),
    500: ("Algo salió mal", "Tuvimos un problema. Inténtalo otra vez en unos minutos."),
}


class ErrorApi(Exception):
    """Error controlado con su estado HTTP y un mensaje apto para el usuario."""

    def __init__(self, estado, mensaje=None, codigo=None, extra=None):
        super().__init__(mensaje or MENSAJES.get(estado, MENSAJES[500])[1])
        self.estado = estado
        self.mensaje = mensaje
        self.codigo = codigo
        self.extra = extra or {}


def es_api():
    return request.path.startswith("/api/")


def responder_error(estado, mensaje=None, codigo=None, extra=None):
    titulo, texto = MENSAJES.get(estado, MENSAJES[500])
    if es_api():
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
        con_sesion="usuario_id" in session,
    )
    return pagina, estado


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
        return responder_error(
            429,
            "Demasiados intentos. Espera un momento e inténtalo otra vez.",
            "demasiados_intentos",
            {"segundos": segundos_para_reintentar()},
        )

    @app.errorhandler(HTTPException)
    def error_http(error):
        estado = error.code if error.code in MENSAJES else (500 if (error.code or 500) >= 500 else 400)
        return responder_error(estado)

    @app.errorhandler(Exception)
    def error_inesperado(error):
        app.logger.exception("Error no controlado en %s %s", request.method, request.path)
        return responder_error(500)
