"""API de fincas.

- Productor: lista, consulta, registra y edita solo sus fincas.
- Administrador: solo consulta (todas, con filtro por productor).
- Catador: sin acceso (403).
"""

from flask import Blueprint, current_app, g, jsonify, request

from aplicacion.catalogos import ROL_ADMINISTRADOR, ROL_PRODUCTOR
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.decoradores import requiere_rol
from aplicacion.seguridad.limites import limite_escritura
from aplicacion.seguridad.validacion import a_object_id, leer_json
from aplicacion.servicios import fincas

bp = Blueprint("fincas", __name__, url_prefix="/api/fincas")


def _registrar(accion, finca_id):
    current_app.logger.info("El usuario %s %s la finca %s", g.usuario["_id"], accion, finca_id)


@bp.get("")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def listar():
    return jsonify(fincas.listar(obtener_bd(), g.usuario, request.args.to_dict()))


@bp.get("/<finca_id>")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def consultar(finca_id):
    finca_id = a_object_id(finca_id)
    return jsonify(finca=fincas.obtener(obtener_bd(), g.usuario, finca_id))


@bp.post("")
@limite_escritura
@requiere_rol(ROL_PRODUCTOR)
def crear():
    finca = fincas.crear(obtener_bd(), g.usuario, leer_json())
    _registrar("registró", finca["_id"])
    return jsonify(finca=finca), 201


@bp.put("/<finca_id>")
@limite_escritura
@requiere_rol(ROL_PRODUCTOR)
def editar(finca_id):
    finca_id = a_object_id(finca_id)
    finca = fincas.editar(obtener_bd(), g.usuario, finca_id, leer_json())
    _registrar("editó", finca_id)
    return jsonify(finca=finca)
