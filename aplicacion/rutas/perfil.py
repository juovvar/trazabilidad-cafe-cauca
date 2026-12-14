"""API del perfil: el nombre de la cuenta y sus sesiones activas (flujos.md, caso 12).

Los tres roles la usan sobre su propia cuenta: el usuario sale siempre de la
sesión, nunca del cuerpo ni de la URL. Nada de esto está en
ENDPOINTS_PERMITIDOS_DEMO: una cuenta de demostración recibe 403
`demo_no_permitido` antes de llegar a las escrituras, y la lista de sesiones lo
responde aquí (la demo no registra sesiones).
"""

from flask import Blueprint, current_app, g, jsonify

from aplicacion.extensiones import obtener_bd
from aplicacion.navegacion import iniciales
from aplicacion.seguridad.decoradores import MENSAJE_DEMO, requiere_sesion, sesion_actual_id
from aplicacion.seguridad.limites import limite_escritura
from aplicacion.seguridad.validacion import a_object_id, leer_json
from aplicacion.servicios import sesiones, usuarios
from aplicacion.utilidades.errores import ErrorApi

bp = Blueprint("perfil", __name__, url_prefix="/api/perfil")


@bp.post("/nombre")
@limite_escritura
@requiere_sesion
def editar_nombre():
    nombre = usuarios.editar_nombre_propio(obtener_bd(), g.usuario["_id"], leer_json())
    current_app.logger.info("El usuario %s cambió su nombre", g.usuario["_id"])
    # Las iniciales del avatar del armazón, calculadas con la misma función de la plantilla.
    return jsonify(nombre=nombre, iniciales=iniciales(nombre))


# ---------- Sesiones activas ----------


@bp.get("/sesiones")
@requiere_sesion
def listar_sesiones():
    # La guardia de la demo solo cubre escrituras; esta lectura tampoco es para ella.
    if g.usuario.get("es_demo"):
        raise ErrorApi(403, MENSAJE_DEMO, "demo_no_permitido")
    return jsonify(sesiones=sesiones.listar(obtener_bd(), g.usuario, sesion_actual_id()))


@bp.delete("/sesiones/<sesion_id>")
@limite_escritura
@requiere_sesion
def cerrar_sesion(sesion_id):
    sesion_id = a_object_id(sesion_id)
    sesiones.cerrar(obtener_bd(), g.usuario["_id"], sesion_id, sesion_actual_id())
    current_app.logger.info("El usuario %s cerró su sesión %s", g.usuario["_id"], sesion_id)
    return "", 204


@bp.post("/sesiones/cerrar-demas")
@limite_escritura
@requiere_sesion
def cerrar_demas():
    cerradas = sesiones.cerrar_demas(obtener_bd(), g.usuario["_id"], sesion_actual_id())
    current_app.logger.info("El usuario %s cerró sus otras %s sesiones", g.usuario["_id"], cerradas)
    return jsonify(cerradas=cerradas)
