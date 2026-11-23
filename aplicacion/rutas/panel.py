"""API del panel (modelo de datos, sección 8.5). Solo lectura, para los tres roles.

- Administrador: todos los lotes y los productores.
- Productor: solo sus lotes (el productor_id de la sesión va antes del $facet).
- Catador: solo cifras a ciegas, sin ningún dato de origen.
No recibe parámetros: cualquiera responde 400, así nadie elige el alcance desde la URL.
"""

from flask import Blueprint, g, jsonify, request

from aplicacion.catalogos import ROLES
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.decoradores import requiere_rol
from aplicacion.seguridad.validacion import validar
from aplicacion.servicios import panel

bp = Blueprint("panel", __name__, url_prefix="/api/panel")


@bp.get("")
@requiere_rol(*ROLES)
def generar():
    validar(request.args.to_dict(), {})
    return jsonify(panel.generar(obtener_bd(), g.usuario))
