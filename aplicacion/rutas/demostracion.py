"""Entrada a las cuentas de demostración con un botón (flujos.md, sección 10).

Los visitantes del portafolio entran a la cuenta pública de su rol sin conocer
la contraseña. Solo existe con DEMO_HABILITADA; si no, responde 404.

- No pide contraseña ni pasa por el bloqueo por correo: no lee ni escribe
  `intentos_fallidos` ni `bloqueado_hasta`. Así cinco contraseñas erróneas en
  el login normal no dejan la demo fuera para todos.
- No escribe nada en la base (tampoco `ultimo_ingreso`): es una ruta pública,
  y en una cuenta compartida ese dato no dice quién entró.
- Arma la sesión con `iniciar_sesion_de`, la misma del login normal, que
  descarta cualquier sesión anterior, y deja la bandera para abrir la guía.
- CSRF global (CSRFProtect) y un límite propio por IP.
"""

from flask import Blueprint, current_app, jsonify, request, session, url_for

from aplicacion.catalogos import CORREOS_DEMO_POR_ROL
from aplicacion.extensiones import limitador, obtener_bd
from aplicacion.navegacion import CLAVE_MOSTRAR_GUIA
from aplicacion.seguridad.decoradores import iniciar_sesion_de
from aplicacion.seguridad.limites import LIMITE_DEMO_IP
from aplicacion.servicios import usuarios
from aplicacion.utilidades.errores import ErrorApi

bp = Blueprint("demostracion", __name__, url_prefix="/demo")

MENSAJE_DEMO_NO_DISPONIBLE = "La demostración no está disponible en este momento."


@bp.post("/entrar/<rol>")
@limitador.limit(LIMITE_DEMO_IP)
def entrar(rol):
    if not current_app.config["DEMO_HABILITADA"] or rol not in CORREOS_DEMO_POR_ROL:
        raise ErrorApi(404)

    usuario = usuarios.buscar_cuenta_demo(obtener_bd(), CORREOS_DEMO_POR_ROL[rol], rol)
    if usuario is None:
        # El mismo mensaje para todos los motivos: no existe, no es demo, está
        # inactiva o debe cambiar la contraseña. El detalle se revisa en la base.
        current_app.logger.warning("Entrada demo rechazada (%s): cuenta no disponible", rol)
        raise ErrorApi(503, MENSAJE_DEMO_NO_DISPONIBLE, "demo_no_disponible")

    iniciar_sesion_de(usuario)
    session[CLAVE_MOSTRAR_GUIA] = True
    current_app.logger.info("Entrada demo (%s) del usuario %s desde %s", rol, usuario["_id"], request.remote_addr)
    return jsonify({"redirigir": url_for("paginas.panel")})
