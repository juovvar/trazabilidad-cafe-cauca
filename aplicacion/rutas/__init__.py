"""Registro de los blueprints."""

from aplicacion.rutas import autenticacion, fincas, paginas, productores, salud, usuarios


def registrar_rutas(app):
    app.register_blueprint(salud.bp)
    app.register_blueprint(paginas.bp)
    app.register_blueprint(autenticacion.bp)
    app.register_blueprint(productores.bp)
    app.register_blueprint(usuarios.bp)
    app.register_blueprint(fincas.bp)
