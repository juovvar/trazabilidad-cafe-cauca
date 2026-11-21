"""Decoradores @requiere_sesion y @requiere_rol."""

import pytest
from flask import Blueprint, g, jsonify

from aplicacion.seguridad.decoradores import requiere_rol, requiere_sesion
from pruebas.conftest import crear_usuario_prueba, iniciar, nuevo_cliente


@pytest.fixture
def app_con_rutas(app):
    """Agrega rutas solo para las pruebas, antes de la primera petición."""
    bp = Blueprint("pruebas_permisos", __name__)

    @bp.get("/api/pruebas/con-sesion")
    @requiere_sesion
    def api_con_sesion():
        return jsonify(usuario=g.usuario)

    @bp.get("/api/pruebas/solo-admin")
    @requiere_rol("administrador")
    def api_solo_admin():
        return jsonify(ok=True)

    @bp.get("/pruebas/solo-admin")
    @requiere_rol("administrador")
    def pagina_solo_admin():
        return "ok"

    app.register_blueprint(bp)
    return app


@pytest.fixture
def cliente(app_con_rutas):
    return nuevo_cliente(app_con_rutas)


def test_sin_sesion_la_api_responde_401(cliente, bd_limpia):
    respuesta = cliente.get("/api/pruebas/con-sesion")
    assert respuesta.status_code == 401
    assert respuesta.get_json()["codigo"] == "sin_sesion"


def test_sin_sesion_la_pagina_redirige_al_login(cliente, bd_limpia):
    respuesta = cliente.get("/panel")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/iniciar-sesion")


def test_rol_incorrecto_responde_403(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador")
    iniciar(cliente, "catador@ejemplo.co")

    api = cliente.get("/api/pruebas/solo-admin")
    assert api.status_code == 403
    assert "error" in api.get_json()

    pagina = cliente.get("/pruebas/solo-admin")
    assert pagina.status_code == 403
    assert "No tienes permiso" in pagina.get_data(as_text=True)


def test_rol_correcto_entra(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, "administrador")
    iniciar(cliente, "administrador@ejemplo.co")
    assert cliente.get("/api/pruebas/solo-admin").status_code == 200


def test_el_usuario_en_sesion_sale_sin_datos_sensibles(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "productor")
    iniciar(cliente, "productor@ejemplo.co")

    usuario = cliente.get("/api/pruebas/con-sesion").get_json()["usuario"]

    assert usuario["_id"] == str(usuario_id)
    assert isinstance(usuario["productor_id"], str)
    assert usuario["creado_en"].endswith("Z")
    for campo in ("hash_contrasena", "intentos_fallidos", "bloqueado_hasta"):
        assert campo not in usuario


def test_contrasena_temporal_obliga_a_cambiarla(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")

    pagina = cliente.get("/panel")
    assert pagina.status_code == 302
    assert pagina.headers["Location"].endswith("/cambiar-contrasena")

    api = cliente.get("/api/pruebas/con-sesion")
    assert api.status_code == 403
    assert api.get_json()["codigo"] == "debe_cambiar_contrasena"

    assert cliente.get("/cambiar-contrasena").status_code == 200


def test_usuario_desactivado_pierde_el_acceso_de_inmediato(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    iniciar(cliente, "catador@ejemplo.co")
    assert cliente.get("/api/pruebas/con-sesion").status_code == 200

    bd_limpia.usuarios.update_one({"_id": usuario_id}, {"$set": {"activo": False}})

    respuesta = cliente.get("/api/pruebas/con-sesion")
    assert respuesta.status_code == 401
    assert respuesta.get_json()["codigo"] == "sesion_expirada"


def test_cambio_de_rol_invalida_la_sesion(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "administrador")
    iniciar(cliente, "administrador@ejemplo.co")

    bd_limpia.usuarios.update_one({"_id": usuario_id}, {"$set": {"rol": "catador"}})

    assert cliente.get("/api/pruebas/solo-admin").status_code == 401


def test_la_sesion_vence_a_las_8_horas(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    iniciar(cliente, "catador@ejemplo.co")
    with cliente.session_transaction() as sesion:
        sesion["inicio"] -= 8 * 3600 + 1

    respuesta = cliente.get("/panel")
    assert respuesta.status_code == 302
    assert "motivo=expirada" in respuesta.headers["Location"]
