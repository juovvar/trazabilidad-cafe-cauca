"""TEMPORAL: diagnóstico de ProxyFix para el despliegue en Render.

Se quita después de verificar x_for (ver documentacion/despliegue.md,
«Verificar ProxyFix»): borrar este archivo, su registro en rutas/__init__.py,
DIAGNOSTICO_PROXY en configuracion.py y sus pruebas en test_salud.py.

Solo se registra si la variable de entorno DIAGNOSTICO_PROXY vale 1, y solo
lo ve un administrador con sesión. Sin la variable, la ruta no existe (404).
"""

from flask import Blueprint, current_app, jsonify, request

from aplicacion.catalogos import ROL_ADMINISTRADOR
from aplicacion.configuracion import PROXIES_X_FOR
from aplicacion.seguridad.decoradores import requiere_rol

bp = Blueprint("diagnostico", __name__, url_prefix="/api/diagnostico")


@bp.get("/proxy")
@requiere_rol(ROL_ADMINISTRADOR)
def proxy():
    # ProxyFix no modifica la cabecera: aquí llega tal como la dejaron los proxies.
    cabecera = request.headers.get("X-Forwarded-For", "")
    entradas = [entrada.strip() for entrada in cabecera.split(",") if entrada.strip()]
    # La IP que usa el rate limit (get_remote_address lee remote_addr, ya corregido por ProxyFix).
    ip_de_la_app = request.remote_addr
    cf_connecting_ip = request.headers.get("CF-Connecting-IP")
    return jsonify(
        x_for_configurado=PROXIES_X_FOR if current_app.config["PRODUCCION"] else 0,
        entradas_x_forwarded_for=len(entradas),
        x_forwarded_for=entradas,
        ip_que_toma_la_app=ip_de_la_app,
        coincide_con_cf_connecting_ip=(cf_connecting_ip == ip_de_la_app) if cf_connecting_ip else None,
    )
