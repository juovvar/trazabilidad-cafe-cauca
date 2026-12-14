"""API de sesión: iniciar, cambiar la contraseña y cerrar."""

from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify, request, session, url_for

from aplicacion.extensiones import limitador, obtener_bd
from aplicacion.seguridad.contrasenas import LONGITUD_MAXIMA
from aplicacion.seguridad.decoradores import iniciar_sesion_de, requiere_sesion, sesion_actual_id
from aplicacion.seguridad.limites import (
    LIMITE_LOGIN_IP,
    limite_escritura,
    limpiar_fallos,
    normalizar_correo,
    registrar_fallo,
    segundos_bloqueo,
)
from aplicacion.seguridad.validacion import Campo, ErrorValidacion, leer_json, validar
from aplicacion.servicios import sesiones, usuarios
from aplicacion.utilidades.errores import MENSAJE_DEMASIADOS_INTENTOS, ErrorApi

bp = Blueprint("autenticacion", __name__, url_prefix="/api/sesion")

MENSAJE_CREDENCIALES = "Correo o contraseña incorrectos."

ESQUEMA_INICIO = {
    "correo": Campo(str, maximo=usuarios.LONGITUD_MAXIMA_CORREO),
    "contrasena": Campo(str, maximo=LONGITUD_MAXIMA, recortar=False),
}

ESQUEMA_CAMBIO = {
    "actual": Campo(str, maximo=LONGITUD_MAXIMA, recortar=False),
    "nueva": Campo(str, maximo=LONGITUD_MAXIMA, recortar=False),
    "confirmacion": Campo(str, maximo=LONGITUD_MAXIMA, recortar=False),
}


def _responder_bloqueo():
    """El mismo 429 que el límite por IP, sin los segundos: no revela cuándo se desbloquea."""
    raise ErrorApi(429, MENSAJE_DEMASIADOS_INTENTOS, "demasiados_intentos")


@bp.post("/iniciar")
@limitador.limit(LIMITE_LOGIN_IP)
def iniciar_sesion():
    datos = validar(leer_json(), ESQUEMA_INICIO)
    correo = normalizar_correo(datos["correo"])
    registro = current_app.logger

    # El bloqueo se decide por correo, exista o no: la respuesta no revela qué correos están registrados.
    # Un intento durante el bloqueo responde antes de autenticar: no suma fallos ni alarga el bloqueo.
    if segundos_bloqueo(correo):
        registro.warning("Inicio de sesión rechazado por bloqueo desde %s", request.remote_addr)
        _responder_bloqueo()

    bd = obtener_bd()
    ahora = usuarios.ahora_utc()
    usuario = usuarios.autenticar(bd, correo, datos["contrasena"], ahora)
    if usuario is None:
        registrar_fallo(correo)
        registro.warning("Inicio de sesión fallido desde %s", request.remote_addr)
        segundos = segundos_bloqueo(correo)
        if segundos:
            usuarios.anotar_bloqueo(bd, correo, ahora + timedelta(seconds=segundos))
            _responder_bloqueo()
        raise ErrorApi(401, MENSAJE_CREDENCIALES, "credenciales")

    limpiar_fallos(correo)
    iniciar_sesion_de(usuario)
    registro.info("Inicio de sesión exitoso del usuario %s", usuario["_id"])
    if usuario.get("debe_cambiar_contrasena"):
        destino = url_for("paginas.cambiar_contrasena")
    else:
        destino = url_for("paginas.panel")
    return jsonify({"redirigir": destino})


@bp.post("/contrasena")
@limite_escritura
@requiere_sesion
def cambiar_contrasena():
    datos = validar(leer_json(), ESQUEMA_CAMBIO)
    if datos["nueva"] != datos["confirmacion"]:
        raise ErrorValidacion(
            {"confirmacion": "Las contraseñas no coinciden."},
            "Revisa la confirmación. Las dos contraseñas nuevas deben ser iguales.",
        )
    usuarios.cambiar_contrasena(obtener_bd(), g.usuario["_id"], datos["actual"], datos["nueva"])
    # La versión subió y se borraron sus documentos de `sesiones`: todas las sesiones de la
    # cuenta quedan cerradas, también esta. No se abre una nueva: el usuario vuelve a entrar
    # con la contraseña nueva, y ese inicio de sesión crea su documento.
    session.clear()
    current_app.logger.info("Cambio de contraseña del usuario %s", g.usuario["_id"])
    return jsonify({"redirigir": url_for("paginas.iniciar_sesion", motivo="contrasena_cambiada")})


@bp.post("/cerrar")
@limite_escritura
@requiere_sesion
def cerrar_sesion():
    if g.usuario.get("es_demo"):
        # La cuenta la comparten varios visitantes: subir version_sesion los
        # expulsaría a todos. Solo se borra la cookie de quien sale (flujos.md, 10).
        session.clear()
        current_app.logger.info("Cierre de sesión (solo la cookie) de la cuenta demo %s", g.usuario["_id"])
        return "", 204
    # Solo esta sesión: se borra su documento, y una copia de esta cookie deja de servir.
    # Las demás siguen abiertas; se cierran desde «Perfil» (flujos.md, caso 12).
    sesiones.cerrar_actual(obtener_bd(), g.usuario["_id"], sesion_actual_id())
    session.clear()
    current_app.logger.info("Cierre de sesión del usuario %s", g.usuario["_id"])
    return "", 204
