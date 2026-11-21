"""Registro de los blueprints."""

from aplicacion.rutas import autenticacion, diagnostico, paginas, salud


def registrar_rutas(app):
    app.register_blueprint(salud.bp)
    app.register_blueprint(paginas.bp)
    app.register_blueprint(autenticacion.bp)
    # TEMPORAL: se quita al verificar ProxyFix en Render (ver diagnostico.py).
    if app.config["DIAGNOSTICO_PROXY"]:
        app.register_blueprint(diagnostico.bp)
