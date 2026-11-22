"""API de reportes (modelo de datos, sección 8). Solo lectura.

- Administrador: todos los lotes.
- Productor: solo los suyos (el productor_id de la sesión va en el primer $match).
- Catador: sin acceso (403). Sus cifras, siempre a ciegas, están en sus propias pantallas.
"""

from flask import Blueprint, g, jsonify, request

from aplicacion.catalogos import ROL_ADMINISTRADOR, ROL_PRODUCTOR
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.decoradores import requiere_rol
from aplicacion.servicios import reportes

bp = Blueprint("reportes", __name__, url_prefix="/api/reportes")


@bp.get("")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def generar():
    return jsonify(reportes.generar(obtener_bd(), g.usuario, request.args.to_dict()))
