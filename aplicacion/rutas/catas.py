"""API de catas (flujos.md, caso 8).

- Catador: lotes pendientes y sus catas realizadas, siempre a ciegas
  (servicios/catas.py), y registrar la cata.
- Administrador: consulta las catas registradas, con su origen (solo lectura).
- Productor: sin acceso (403). Ve la cata en el detalle de sus lotes.
"""

from flask import Blueprint, current_app, g, jsonify, request

from aplicacion.catalogos import ROL_ADMINISTRADOR, ROL_CATADOR
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.decoradores import requiere_rol
from aplicacion.seguridad.limites import limite_escritura
from aplicacion.seguridad.validacion import a_object_id, leer_json
from aplicacion.servicios import catas

bp = Blueprint("catas", __name__, url_prefix="/api/catas")


@bp.get("")
@requiere_rol(ROL_ADMINISTRADOR)
def listar():
    return jsonify(catas.listar_para_admin(obtener_bd()))


@bp.get("/pendientes")
@requiere_rol(ROL_CATADOR)
def pendientes():
    return jsonify(catas.listar_pendientes(obtener_bd(), request.args.to_dict()))


@bp.get("/pendientes/<lote_id>")
@requiere_rol(ROL_CATADOR)
def pendiente(lote_id):
    lote_id = a_object_id(lote_id)
    return jsonify(lote=catas.obtener_pendiente(obtener_bd(), lote_id))


@bp.get("/realizadas")
@requiere_rol(ROL_CATADOR)
def realizadas():
    return jsonify(catas.listar_realizadas(obtener_bd(), g.usuario, request.args.to_dict()))


@bp.post("/<lote_id>")
@limite_escritura
@requiere_rol(ROL_CATADOR)
def registrar(lote_id):
    lote_id = a_object_id(lote_id)
    lote = catas.registrar(obtener_bd(), g.usuario, lote_id, leer_json())
    current_app.logger.info("El usuario %s registró la cata del lote %s %s", g.usuario["_id"], lote_id, lote["codigo"])
    return jsonify(lote=lote)
