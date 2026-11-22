"""API de lotes.

- Productor: lista, consulta, registra y elimina solo sus lotes, y registra
  sus etapas Beneficio, Secado y Venta.
- Administrador: solo consulta (todos, con filtros).
- Catador: sin acceso (403). Ve los lotes a ciegas en la API de catas
  (rutas/catas.py), que nunca envía el productor ni la finca.
"""

from flask import Blueprint, current_app, g, jsonify, request

from aplicacion.catalogos import ACCION_COMPLETAR, ETAPAS_REGISTRABLES, ROL_ADMINISTRADOR, ROL_PRODUCTOR
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.decoradores import requiere_rol
from aplicacion.seguridad.limites import limite_escritura
from aplicacion.seguridad.validacion import a_object_id, leer_json
from aplicacion.servicios import etapas, lotes
from aplicacion.utilidades.errores import ErrorApi

bp = Blueprint("lotes", __name__, url_prefix="/api/lotes")


def _registrar(accion, lote_id, codigo=""):
    current_app.logger.info("El usuario %s %s el lote %s %s", g.usuario["_id"], accion, lote_id, codigo)


@bp.get("")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def listar():
    return jsonify(lotes.listar(obtener_bd(), g.usuario, request.args.to_dict()))


@bp.get("/siguiente-codigo")
@requiere_rol(ROL_PRODUCTOR)
def siguiente_codigo():
    return jsonify(codigo=lotes.siguiente_codigo(obtener_bd()))


@bp.get("/<lote_id>")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def consultar(lote_id):
    lote_id = a_object_id(lote_id)
    return jsonify(lote=lotes.obtener(obtener_bd(), g.usuario, lote_id))


@bp.post("")
@limite_escritura
@requiere_rol(ROL_PRODUCTOR)
def crear():
    lote = lotes.crear(obtener_bd(), g.usuario, leer_json())
    _registrar("registró", lote["_id"], lote["codigo"])
    return jsonify(lote=lote), 201


@bp.delete("/<lote_id>")
@limite_escritura
@requiere_rol(ROL_PRODUCTOR)
def eliminar(lote_id):
    lote_id = a_object_id(lote_id)
    lotes.eliminar(obtener_bd(), g.usuario, lote_id)
    _registrar("eliminó", lote_id)
    return "", 204


@bp.put("/<lote_id>/etapas/<etapa>")
@limite_escritura
@requiere_rol(ROL_PRODUCTOR)
def registrar_etapa(lote_id, etapa):
    """Guarda en curso o completa el beneficio, el secado o la venta. Otro nombre de etapa: 404."""
    lote_id = a_object_id(lote_id)
    if etapa not in ETAPAS_REGISTRABLES:
        raise ErrorApi(404)
    datos = leer_json()
    lote = etapas.registrar(obtener_bd(), g.usuario, lote_id, etapa, datos)
    accion = "completó" if datos.get("accion") == ACCION_COMPLETAR else "guardó en curso"
    articulo = "la" if etapa == "venta" else "el"
    _registrar(f"{accion} {articulo} {etapa} en", lote_id, lote["codigo"])
    return jsonify(lote=lote)
