"""Bitácora Cafetera: fábrica de la aplicación Flask."""

import logging
import mimetypes

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from aplicacion.configuracion import PROXIES_X_FOR, cargar_configuracion
from aplicacion.extensiones import csrf, iniciar_mongo, limitador
from aplicacion.navegacion import registrar_navegacion
from aplicacion.rutas import registrar_rutas
from aplicacion.seguridad.cabeceras import registrar_cabeceras, registrar_limpieza_retry_after
from aplicacion.utilidades.errores import registrar_errores
from aplicacion.utilidades.serializacion import ProveedorJson

# En Windows el registro puede asociar .js a text/plain; con nosniff el navegador
# se negaría a ejecutar los módulos. Se fijan los tipos de los archivos estáticos.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")


def crear_app(sobrescribir=None):
    app = Flask(__name__, template_folder="plantillas", static_folder="estaticos")
    app.config.update(cargar_configuracion(sobrescribir))
    # Sin max-age ni Expires propios de send_file: la caché de los estáticos la fija
    # seguridad/cabeceras.py (politica_cache_estatico).
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = None
    app.json = ProveedorJson(app)
    app.logger.setLevel(logging.INFO)

    if app.config["PRODUCCION"]:
        # Render pone proxies delante: sin esto todos compartirían la IP del proxy
        # en el rate limit. En local no se usa, porque permitiría falsear la IP.
        # x_for: ver PROXIES_X_FOR y documentacion/despliegue.md.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=PROXIES_X_FOR, x_proto=1)

    iniciar_mongo(app)
    csrf.init_app(app)
    # Antes del limitador, para correr después de él (ver la función).
    registrar_limpieza_retry_after(app)
    limitador.init_app(app)

    registrar_cabeceras(app)
    registrar_errores(app)
    registrar_rutas(app)
    registrar_navegacion(app)
    return app
