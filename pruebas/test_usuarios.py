"""API y pantalla de usuarios (solo el administrador)."""

import logging

import pytest
from bson import ObjectId

from aplicacion.servicios.usuarios import generar_contrasena_temporal
from pruebas.conftest import (
    CONTRASENA_PRUEBA,
    crear_cuenta_de_productor,
    crear_productor_prueba,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
)

CATADORA = {"nombre": "Doris Amparo Quilindo", "correo": "doris.quilindo@ejemplo.co", "rol": "catador"}
ID_FALSO = str(ObjectId())

RUTAS = [
    ("GET", "/api/usuarios"),
    ("POST", "/api/usuarios"),
    ("PUT", f"/api/usuarios/{ID_FALSO}"),
    ("POST", f"/api/usuarios/{ID_FALSO}/restablecer-contrasena"),
    ("POST", f"/api/usuarios/{ID_FALSO}/desactivar"),
    ("POST", f"/api/usuarios/{ID_FALSO}/activar"),
]


def _pedir(cliente, metodo, ruta, datos=None):
    if metodo == "GET":
        return cliente.get(ruta)
    return enviar(cliente, ruta, datos, metodo=metodo)


def _otro_cliente(app, correo, contrasena=CONTRASENA_PRUEBA, ip="10.90.0.1"):
    """Un navegador aparte con la sesión de otra persona."""
    otro = nuevo_cliente(app, ip=ip)
    assert iniciar(otro, correo, contrasena).status_code == 200
    return otro


# ---------- Permisos ----------


@pytest.mark.parametrize("metodo,ruta", RUTAS)
def test_sin_sesion_responde_401(cliente, bd_limpia, metodo, ruta):
    assert _pedir(cliente, metodo, ruta, CATADORA).status_code == 401


@pytest.mark.parametrize("rol", ["productor", "catador"])
@pytest.mark.parametrize("metodo,ruta", RUTAS)
def test_otros_roles_reciben_403(cliente, bd_limpia, rol, metodo, ruta):
    crear_usuario_prueba(bd_limpia, rol)
    iniciar(cliente, f"{rol}@ejemplo.co")
    assert _pedir(cliente, metodo, ruta, CATADORA).status_code == 403


@pytest.mark.parametrize("rol", ["productor", "catador"])
def test_la_pagina_es_solo_del_administrador(cliente, bd_limpia, rol):
    crear_usuario_prueba(bd_limpia, rol)
    iniciar(cliente, f"{rol}@ejemplo.co")
    assert cliente.get("/usuarios").status_code == 403


def test_la_pagina_del_administrador(cliente, admin):
    pagina = cliente.get("/usuarios")
    assert pagina.status_code == 200
    assert "Crear usuario" in pagina.get_data(as_text=True)


def test_crear_usuario_tiene_el_atajo_a_productores(cliente, admin):
    texto = cliente.get("/usuarios").get_data(as_text=True)
    assert "¿No está? Regístralo primero en" in texto
    assert 'href="/productores"' in texto


# ---------- Lista ----------


def test_la_lista_no_trae_datos_sensibles(cliente, admin, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador")
    datos = cliente.get("/api/usuarios").get_json()
    assert (datos["total"], datos["activos"]) == (2, 2)
    assert datos["tu_id"] == str(admin)
    for usuario in datos["usuarios"]:
        assert set(usuario) <= {"_id", "nombre", "correo", "rol", "activo", "ultimo_ingreso", "productor_id"}
    assert "scrypt" not in cliente.get("/api/usuarios").get_data(as_text=True)


# ---------- Crear ----------


def test_crear_usuario_muestra_la_temporal_una_sola_vez(app, cliente, admin, bd_limpia, caplog):
    caplog.set_level(logging.DEBUG)
    respuesta = enviar(cliente, "/api/usuarios", CATADORA)

    assert respuesta.status_code == 201
    cuerpo = respuesta.get_json()
    temporal = cuerpo["contrasena_temporal"]
    assert len(temporal) >= 10
    assert cuerpo["usuario"]["correo"] == CATADORA["correo"]
    assert "hash_contrasena" not in cuerpo["usuario"]

    # En la base solo está el hash, y debe cambiarla al entrar.
    guardado = bd_limpia.usuarios.find_one({"correo": CATADORA["correo"]})
    assert guardado["hash_contrasena"] != temporal
    assert temporal not in str(guardado)
    assert guardado["debe_cambiar_contrasena"] is True
    # No vuelve a aparecer en la lista ni en los registros.
    assert temporal not in cliente.get("/api/usuarios").get_data(as_text=True)
    assert temporal not in caplog.text

    # Sirve para entrar, y lleva a cambiarla.
    nueva = nuevo_cliente(app, ip="10.91.0.1")
    entrada = iniciar(nueva, CATADORA["correo"], temporal)
    assert entrada.get_json() == {"redirigir": "/cambiar-contrasena"}


def test_temporales_distintas():
    temporales = {generar_contrasena_temporal() for _ in range(50)}
    assert len(temporales) == 50
    for temporal in temporales:
        assert len(temporal) == 14
        assert not set(temporal) & set("0O1lI")


def test_crear_usuario_productor(cliente, admin, bd_limpia):
    productor_id = crear_productor_prueba(bd_limpia)
    datos = {"nombre": "Rosa Elvira Chicangana", "correo": "rosa@ejemplo.co", "rol": "productor",
             "productor_id": str(productor_id)}
    respuesta = enviar(cliente, "/api/usuarios", datos)
    assert respuesta.status_code == 201
    assert bd_limpia.usuarios.find_one({"correo": "rosa@ejemplo.co"})["productor_id"] == productor_id
    # Ya no aparece en el selector.
    assert cliente.get("/api/productores/sin-cuenta").get_json()["productores"] == []


def test_un_productor_no_puede_tener_dos_cuentas(cliente, admin, bd_limpia):
    productor_id = crear_productor_prueba(bd_limpia)
    crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    datos = {"nombre": "Otra cuenta", "correo": "otra@ejemplo.co", "rol": "productor",
             "productor_id": str(productor_id)}
    respuesta = enviar(cliente, "/api/usuarios", datos)
    assert respuesta.status_code == 409
    assert "productor_id" in respuesta.get_json()["campos"]


@pytest.mark.parametrize(
    "datos,campo",
    [
        ({**CATADORA, "correo": "sin-arroba"}, "correo"),
        ({**CATADORA, "rol": "superusuario"}, "rol"),
        ({**CATADORA, "nombre": "Do"}, "nombre"),
        ({**CATADORA, "rol": "productor"}, "productor_id"),
        ({**CATADORA, "productor_id": ID_FALSO}, "productor_id"),
        ({**CATADORA, "rol": "productor", "productor_id": ID_FALSO}, "productor_id"),
        ({**CATADORA, "contrasena": "elegida-por-mi-123"}, "contrasena"),
        ({**CATADORA, "activo": False}, "activo"),
    ],
)
def test_validaciones_al_crear(cliente, admin, bd_limpia, datos, campo):
    respuesta = enviar(cliente, "/api/usuarios", datos)
    assert respuesta.status_code == 400
    assert campo in respuesta.get_json()["campos"]
    assert bd_limpia.usuarios.count_documents({}) == 1


def test_productor_inactivo_no_se_puede_vincular(cliente, admin, bd_limpia):
    productor_id = crear_productor_prueba(bd_limpia, activo=False)
    datos = {**CATADORA, "rol": "productor", "productor_id": str(productor_id)}
    respuesta = enviar(cliente, "/api/usuarios", datos)
    assert respuesta.status_code == 400
    assert "productor_id" in respuesta.get_json()["campos"]


def test_correo_repetido_responde_409(cliente, admin, bd_limpia):
    assert enviar(cliente, "/api/usuarios", CATADORA).status_code == 201
    respuesta = enviar(cliente, "/api/usuarios", {**CATADORA, "correo": CATADORA["correo"].upper()})
    assert respuesta.status_code == 409
    assert "correo" in respuesta.get_json()["campos"]


# ---------- Editar ----------


def test_editar_nombre_no_cierra_sesiones(app, cliente, admin, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    sesion = _otro_cliente(app, "catador@ejemplo.co")

    datos = {"nombre": "Luz Marina Ordóñez", "correo": "catador@ejemplo.co"}
    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}", datos, metodo="PUT")

    assert respuesta.status_code == 200
    assert respuesta.get_json()["usuario"]["nombre"] == "Luz Marina Ordóñez"
    assert sesion.get("/panel").status_code == 200


def test_cambiar_el_correo_cierra_sus_sesiones(app, cliente, admin, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    sesion = _otro_cliente(app, "catador@ejemplo.co")

    datos = {"nombre": "Persona catador", "correo": "Nuevo.Correo@ejemplo.co"}
    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}", datos, metodo="PUT")

    assert respuesta.status_code == 200
    assert "redirigir" not in respuesta.get_json()
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert usuario["correo"] == "nuevo.correo@ejemplo.co"
    assert usuario["version_sesion"] == 1
    assert sesion.get("/panel").status_code == 302
    # El administrador sigue con su sesión.
    assert cliente.get("/usuarios").status_code == 200


def test_cambiar_su_propio_correo_cierra_su_sesion(cliente, admin, bd_limpia):
    datos = {"nombre": "Persona administrador", "correo": "admin.nuevo@ejemplo.co"}
    respuesta = enviar(cliente, f"/api/usuarios/{admin}", datos, metodo="PUT")

    assert respuesta.status_code == 200
    assert respuesta.get_json()["redirigir"] == "/iniciar-sesion?motivo=expirada"
    assert cliente.get("/usuarios").status_code == 302
    assert iniciar(cliente, "admin.nuevo@ejemplo.co").status_code == 200


def test_editar_con_correo_ajeno_responde_409(cliente, admin, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    datos = {"nombre": "Persona catador", "correo": "administrador@ejemplo.co"}
    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}", datos, metodo="PUT")
    assert respuesta.status_code == 409
    assert "correo" in respuesta.get_json()["campos"]


def test_editar_no_cambia_el_rol(cliente, admin, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    datos = {"nombre": "Persona catador", "correo": "catador@ejemplo.co", "rol": "administrador"}
    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}", datos, metodo="PUT")
    assert respuesta.status_code == 400
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["rol"] == "catador"


def test_editar_usuario_inexistente_responde_404(cliente, admin):
    datos = {"nombre": "Nadie Nadie", "correo": "nadie@ejemplo.co"}
    assert enviar(cliente, f"/api/usuarios/{ID_FALSO}", datos, metodo="PUT").status_code == 404


# ---------- Restablecer contraseña ----------


def test_restablecer_contrasena_cierra_sesiones_y_obliga_a_cambiarla(app, cliente, admin, bd_limpia, caplog):
    caplog.set_level(logging.DEBUG)
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    sesion = _otro_cliente(app, "catador@ejemplo.co")

    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}/restablecer-contrasena")

    assert respuesta.status_code == 200
    temporal = respuesta.get_json()["contrasena_temporal"]
    assert temporal not in caplog.text
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert usuario["debe_cambiar_contrasena"] is True
    assert usuario["version_sesion"] == 1
    assert sesion.get("/panel").status_code == 302

    nueva = nuevo_cliente(app, ip="10.92.0.1")
    assert iniciar(nueva, "catador@ejemplo.co", CONTRASENA_PRUEBA).status_code == 401
    assert iniciar(nueva, "catador@ejemplo.co", temporal).get_json() == {"redirigir": "/cambiar-contrasena"}


def test_no_se_restablece_la_propia_contrasena(cliente, admin, bd_limpia):
    respuesta = enviar(cliente, f"/api/usuarios/{admin}/restablecer-contrasena")
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "Para tu cuenta usa Cambiar contraseña."
    assert bd_limpia.usuarios.find_one({"_id": admin})["version_sesion"] == 0


# ---------- Activar y desactivar ----------


def test_desactivar_cierra_sesiones_y_desactiva_el_productor(app, cliente, admin, bd_limpia):
    productor_id = crear_productor_prueba(bd_limpia)
    usuario_id = crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    sesion = _otro_cliente(app, "rosa@ejemplo.co")

    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}/desactivar")

    assert respuesta.status_code == 200
    assert respuesta.get_json()["usuario"]["activo"] is False
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"] == 1
    assert bd_limpia.productores.find_one({"_id": productor_id})["activo"] is False
    assert sesion.get("/panel").status_code == 302

    assert enviar(cliente, f"/api/usuarios/{usuario_id}/activar").status_code == 200
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["activo"] is True
    assert bd_limpia.productores.find_one({"_id": productor_id})["activo"] is True


def test_no_puede_desactivarse_a_si_mismo(cliente, admin, bd_limpia):
    respuesta = enviar(cliente, f"/api/usuarios/{admin}/desactivar")
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "No puedes desactivar tu propia cuenta."
    assert bd_limpia.usuarios.find_one({"_id": admin})["activo"] is True


def test_siempre_queda_un_administrador_activo(cliente, admin, bd_limpia):
    otro_admin = crear_usuario_prueba(bd_limpia, "administrador", correo="otra.admin@ejemplo.co")
    # Con dos administradores activos, se puede desactivar al otro.
    assert enviar(cliente, f"/api/usuarios/{otro_admin}/desactivar").status_code == 200
    assert enviar(cliente, f"/api/usuarios/{otro_admin}/activar").status_code == 200

    # Si en la base el actor ya no cuenta como administrador activo (por ejemplo,
    # lo cambiaron desde Compass), el último activo no se puede desactivar.
    bd_limpia.usuarios.update_one({"_id": admin}, {"$set": {"activo": False}})
    with cliente.application.app_context():
        from aplicacion.servicios.usuarios import cambiar_estado
        from aplicacion.utilidades.errores import ErrorApi

        with pytest.raises(ErrorApi) as error:
            cambiar_estado(bd_limpia, admin, otro_admin, False)
    assert error.value.codigo == "ultimo_administrador"
    assert bd_limpia.usuarios.find_one({"_id": otro_admin})["activo"] is True


def test_desactivar_usuario_inexistente_responde_404(cliente, admin):
    assert enviar(cliente, f"/api/usuarios/{ID_FALSO}/desactivar").status_code == 404
