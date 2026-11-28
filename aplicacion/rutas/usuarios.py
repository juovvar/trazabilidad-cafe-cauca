"""API de usuarios. Solo el administrador (propuesta, secciones 4.4 y 4.7).

La contraseña temporal sale solo en la respuesta de crear y de restablecer,
una única vez. Los registros guardan los ids, nunca la contraseña.
"""

from flask import Blueprint, current_app, g, jsonify, session, url_for

from aplicacion.catalogos import ROL_ADMINISTRADOR
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.decoradores import requiere_rol
from aplicacion.seguridad.limites import limite_escritura
from aplicacion.seguridad.validacion import a_object_id, leer_json
from aplicacion.servicios import usuarios

bp = Blueprint("usuarios", __name__, url_prefix="/api/usuarios")


def _principal():
    """Correo del administrador principal (en minúsculas), o None si no está definido."""
    return current_app.config.get("ADMIN_PRINCIPAL_CORREO")


def _registrar(accion, usuario_id):
    current_app.logger.info("El administrador %s %s el usuario %s", g.usuario["_id"], accion, usuario_id)


@bp.get("")
@requiere_rol(ROL_ADMINISTRADOR)
def listar():
    datos = usuarios.listar(obtener_bd(), g.usuario, _principal())
    datos["tu_id"] = g.usuario["_id"]
    return jsonify(datos)


@bp.post("")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def crear():
    usuario, temporal = usuarios.crear_con_temporal(obtener_bd(), g.usuario, leer_json(), _principal())
    _registrar("creó", usuario["_id"])
    return jsonify(usuario=usuario, contrasena_temporal=temporal), 201


@bp.put("/<usuario_id>")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def editar(usuario_id):
    usuario_id = a_object_id(usuario_id)
    usuario, sesiones_cerradas = usuarios.editar(obtener_bd(), g.usuario, usuario_id, leer_json(), _principal())
    _registrar("editó", usuario_id)
    if sesiones_cerradas and usuario_id == g.usuario["_id"]:
        # Cambió su propio correo: su sesión también se cerró. Vuelve a entrar con el nuevo.
        session.clear()
        return jsonify(usuario=usuario, redirigir=url_for("paginas.iniciar_sesion", motivo="expirada"))
    return jsonify(usuario=usuario)


@bp.post("/<usuario_id>/restablecer-contrasena")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def restablecer_contrasena(usuario_id):
    usuario_id = a_object_id(usuario_id)
    temporal = usuarios.restablecer_contrasena(obtener_bd(), g.usuario, usuario_id, _principal())
    _registrar("restableció la contraseña de", usuario_id)
    return jsonify(contrasena_temporal=temporal)


@bp.post("/<usuario_id>/desactivar")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def desactivar(usuario_id):
    usuario_id = a_object_id(usuario_id)
    usuario = usuarios.cambiar_estado(obtener_bd(), g.usuario, usuario_id, False, _principal())
    _registrar("desactivó", usuario_id)
    return jsonify(usuario=usuario)


@bp.post("/<usuario_id>/activar")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def activar(usuario_id):
    usuario_id = a_object_id(usuario_id)
    usuario = usuarios.cambiar_estado(obtener_bd(), g.usuario, usuario_id, True, _principal())
    _registrar("activó", usuario_id)
    return jsonify(usuario=usuario)
