"""API del perfil: cada cuenta cambia su propio nombre (flujos.md, caso 12).

Los tres roles la usan sobre su propia cuenta: el usuario sale siempre de la
sesión, nunca del cuerpo ni de la URL. No está en ENDPOINTS_PERMITIDOS_DEMO:
una cuenta de demostración recibe 403 `demo_no_permitido` antes de llegar aquí.
"""

from flask import Blueprint, current_app, g, jsonify

from aplicacion.extensiones import obtener_bd
from aplicacion.navegacion import iniciales
from aplicacion.seguridad.decoradores import requiere_sesion
from aplicacion.seguridad.limites import limite_escritura
from aplicacion.seguridad.validacion import leer_json
from aplicacion.servicios import usuarios

bp = Blueprint("perfil", __name__, url_prefix="/api/perfil")


@bp.post("/nombre")
@limite_escritura
@requiere_sesion
def editar_nombre():
    nombre = usuarios.editar_nombre_propio(obtener_bd(), g.usuario["_id"], leer_json())
    current_app.logger.info("El usuario %s cambió su nombre", g.usuario["_id"])
    # Las iniciales del avatar del armazón, calculadas con la misma función de la plantilla.
    return jsonify(nombre=nombre, iniciales=iniciales(nombre))
