"""Registro de los blueprints."""

from aplicacion.rutas import (
    autenticacion,
    catas,
    demostracion,
    fincas,
    lotes,
    paginas,
    panel,
    perfil,
    productores,
    reportes,
    salud,
    usuarios,
)


def registrar_rutas(app):
    app.register_blueprint(salud.bp)
    app.register_blueprint(paginas.bp)
    app.register_blueprint(autenticacion.bp)
    app.register_blueprint(demostracion.bp)
    app.register_blueprint(productores.bp)
    app.register_blueprint(usuarios.bp)
    app.register_blueprint(fincas.bp)
    app.register_blueprint(lotes.bp)
    app.register_blueprint(catas.bp)
    app.register_blueprint(reportes.bp)
    app.register_blueprint(panel.bp)
    app.register_blueprint(perfil.bp)
