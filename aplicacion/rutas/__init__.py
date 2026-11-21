"""Registro de los blueprints."""

from aplicacion.rutas import autenticacion, paginas


def registrar_rutas(app):
    app.register_blueprint(paginas.bp)
    app.register_blueprint(autenticacion.bp)
