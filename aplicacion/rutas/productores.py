"""API de productores. Solo el administrador (propuesta, sección 4.7)."""

from flask import Blueprint, current_app, g, jsonify, request

from aplicacion.catalogos import ROL_ADMINISTRADOR
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.decoradores import requiere_rol
from aplicacion.seguridad.limites import limite_escritura
from aplicacion.seguridad.validacion import a_object_id, leer_json, validar
from aplicacion.servicios import productores

bp = Blueprint("productores", __name__, url_prefix="/api/productores")


def _registrar(accion, productor_id):
    current_app.logger.info("El administrador %s %s el productor %s", g.usuario["_id"], accion, productor_id)


@bp.get("")
@requiere_rol(ROL_ADMINISTRADOR)
def listar():
    filtros = validar(request.args.to_dict(), productores.ESQUEMA_FILTROS)
    return jsonify(productores.listar(obtener_bd(), filtros))


@bp.get("/sin-cuenta")
@requiere_rol(ROL_ADMINISTRADOR)
def sin_cuenta():
    return jsonify(productores=productores.listar_sin_cuenta(obtener_bd()))


@bp.post("")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def crear():
    productor = productores.crear(obtener_bd(), leer_json())
    _registrar("creó", productor["_id"])
    return jsonify(productor=productor), 201


@bp.put("/<productor_id>")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def editar(productor_id):
    productor_id = a_object_id(productor_id)
    productor = productores.editar(obtener_bd(), productor_id, leer_json())
    _registrar("editó", productor_id)
    return jsonify(productor=productor)


@bp.post("/<productor_id>/desactivar")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def desactivar(productor_id):
    productor_id = a_object_id(productor_id)
    productor = productores.cambiar_estado(obtener_bd(), productor_id, False)
    _registrar("desactivó", productor_id)
    return jsonify(productor=productor)


@bp.post("/<productor_id>/activar")
@limite_escritura
@requiere_rol(ROL_ADMINISTRADOR)
def activar(productor_id):
    productor_id = a_object_id(productor_id)
    productor = productores.cambiar_estado(obtener_bd(), productor_id, True)
    _registrar("activó", productor_id)
    return jsonify(productor=productor)
