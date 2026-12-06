"""API y pantalla de usuarios (solo el administrador)."""

import logging

import pytest
from bson import ObjectId

from aplicacion.configuracion import cargar_configuracion
from aplicacion.servicios.usuarios import (
    MENSAJE_CORREO_RESERVADO,
    MENSAJE_CUENTA_PROTEGIDA,
    MENSAJE_DOMINIO_DEMO,
    MENSAJE_SOLO_PRINCIPAL_CREA,
    crear_usuario,
    es_principal,
    generar_contrasena_temporal,
)
from herramientas import crear_administrador as cli_crear_administrador
from pruebas.conftest import (
    CONTRASENA_PRUEBA,
    NOMBRE_BD_PRUEBAS,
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
    texto = pagina.get_data(as_text=True)
    assert "Crear usuario" in texto
    # Paso 9B: tabla a todo el ancho y formulario en un diálogo (lo abre #boton-nuevo).
    assert 'id="boton-nuevo"' in texto
    assert 'id="contenedor-form" hidden' in texto
    assert "col-ancha" not in texto
    assert '<th scope="col">Correo</th>' not in texto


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
        assert set(usuario) <= {
            "_id", "nombre", "correo", "rol", "activo", "ultimo_ingreso", "productor_id", "acceso_modificable",
            "cuenta_demo",
        }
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
        ({**CATADORA, "es_demo": True}, "es_demo"),
        ({**CATADORA, "es_demo": False}, "es_demo"),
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


@pytest.mark.parametrize("valor", [True, False])
def test_editar_no_fija_es_demo(cliente, admin, bd_limpia, valor):
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    datos = {"nombre": "Persona catador", "correo": "catador@ejemplo.co", "es_demo": valor}
    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}", datos, metodo="PUT")
    assert respuesta.status_code == 400
    assert "es_demo" in respuesta.get_json()["campos"]
    assert "es_demo" not in bd_limpia.usuarios.find_one({"_id": usuario_id})


def test_es_demo_no_sale_en_las_respuestas(cliente, admin, bd_limpia):
    # El campo crudo no sale: la lista envía `cuenta_demo` (test_proteccion_demo.py).
    catador = crear_usuario_prueba(bd_limpia, "catador")
    bd_limpia.usuarios.update_one({"_id": catador}, {"$set": {"es_demo": True}})

    lista = cliente.get("/api/usuarios").get_json()["usuarios"]
    assert all("es_demo" not in usuario for usuario in lista)

    # Una cuenta demo no se edita (403 cuenta_demo); una normal sí, y tampoco lo envía.
    bd_limpia.usuarios.update_one({"_id": catador}, {"$unset": {"es_demo": ""}})
    datos = {"nombre": "Persona catador", "correo": "catador@ejemplo.co"}
    editado = enviar(cliente, f"/api/usuarios/{catador}", datos, metodo="PUT").get_json()["usuario"]
    assert "es_demo" not in editado
    assert editado["cuenta_demo"] is False

    creado = enviar(cliente, "/api/usuarios", CATADORA)
    assert creado.status_code == 201
    assert "es_demo" not in creado.get_json()["usuario"]
    # Creado desde la API, el documento no lleva la marca.
    assert "es_demo" not in bd_limpia.usuarios.find_one({"correo": CATADORA["correo"]})


def test_no_hay_administrador_de_demostracion(bd_limpia):
    with pytest.raises(ValueError):
        crear_usuario(
            bd_limpia, nombre="Administración Demo", correo="admin@bitacora.example",
            contrasena=CONTRASENA_PRUEBA, rol="administrador", es_demo=True,
        )
    assert bd_limpia.usuarios.count_documents({}) == 0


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


def test_siempre_queda_un_administrador_activo(app, cliente, admin, bd_limpia):
    app.config["ADMIN_PRINCIPAL_CORREO"] = "administrador@ejemplo.co"
    otro_admin = crear_usuario_prueba(bd_limpia, "administrador", correo="otra.admin@ejemplo.co")
    # Con dos administradores activos, el principal puede desactivar al otro.
    assert enviar(cliente, f"/api/usuarios/{otro_admin}/desactivar").status_code == 200
    assert enviar(cliente, f"/api/usuarios/{otro_admin}/activar").status_code == 200

    # Si en la base el actor ya no cuenta como administrador activo (por ejemplo,
    # lo cambiaron desde Compass), el último activo no se puede desactivar.
    bd_limpia.usuarios.update_one({"_id": admin}, {"$set": {"activo": False}})
    with cliente.application.app_context():
        from aplicacion.servicios.usuarios import cambiar_estado
        from aplicacion.utilidades.errores import ErrorApi

        with pytest.raises(ErrorApi) as error:
            actor = bd_limpia.usuarios.find_one({"_id": admin})
            cambiar_estado(bd_limpia, actor, otro_admin, False, "administrador@ejemplo.co")
    assert error.value.codigo == "ultimo_administrador"
    assert bd_limpia.usuarios.find_one({"_id": otro_admin})["activo"] is True


def test_desactivar_usuario_inexistente_responde_404(cliente, admin):
    assert enviar(cliente, f"/api/usuarios/{ID_FALSO}/desactivar").status_code == 404


# ---------- Administrador principal (flujos.md, caso 4, E8) ----------

PRINCIPAL = "administrador@ejemplo.co"  # el correo del fixture `admin`
OTRA_ADMIN = "otra.admin@ejemplo.co"
TERCER_ADMIN = "tercer.admin@ejemplo.co"

# Operaciones que quitan o devuelven el acceso: (método, sufijo de la ruta, cuerpo).
OPERACIONES_DE_ACCESO = [
    ("POST", "/desactivar", None),
    ("POST", "/activar", None),
    ("POST", "/restablecer-contrasena", None),
    ("PUT", "", {"nombre": "Nombre Cambiado", "correo": "correo.nuevo@ejemplo.co"}),
]


def _operar(cliente, usuario_id, metodo, sufijo, datos):
    return enviar(cliente, f"/api/usuarios/{usuario_id}{sufijo}", datos, metodo=metodo)


def _documento(bd, usuario_id):
    return bd.usuarios.find_one({"_id": usuario_id})


def _con_principal(app, correo=PRINCIPAL):
    app.config["ADMIN_PRINCIPAL_CORREO"] = correo


def test_el_principal_modifica_a_otro_administrador(app, cliente, admin, bd_limpia):
    _con_principal(app)
    otra = crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)

    assert enviar(cliente, f"/api/usuarios/{otra}/desactivar").status_code == 200
    assert _documento(bd_limpia, otra)["activo"] is False
    assert enviar(cliente, f"/api/usuarios/{otra}/activar").status_code == 200
    assert _documento(bd_limpia, otra)["activo"] is True

    respuesta = enviar(cliente, f"/api/usuarios/{otra}/restablecer-contrasena")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["contrasena_temporal"]
    assert _documento(bd_limpia, otra)["debe_cambiar_contrasena"] is True

    datos = {"nombre": "Otra Administradora", "correo": "otra.nueva@ejemplo.co"}
    assert enviar(cliente, f"/api/usuarios/{otra}", datos, metodo="PUT").status_code == 200
    assert _documento(bd_limpia, otra)["correo"] == "otra.nueva@ejemplo.co"


@pytest.mark.parametrize("metodo,sufijo,datos", OPERACIONES_DE_ACCESO)
def test_otro_administrador_no_toca_al_principal_ni_a_un_tercero(app, admin, bd_limpia, metodo, sufijo, datos):
    _con_principal(app)
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    tercero = crear_usuario_prueba(bd_limpia, "administrador", correo=TERCER_ADMIN)
    if sufijo == "/activar":
        # Así se prueba que no deshace una desactivación hecha por el principal.
        bd_limpia.usuarios.update_one({"_id": tercero}, {"$set": {"activo": False}})
    otra = _otro_cliente(app, OTRA_ADMIN)

    for objetivo in (admin, tercero):
        antes = _documento(bd_limpia, objetivo)
        respuesta = _operar(otra, objetivo, metodo, sufijo, datos)
        assert respuesta.status_code == 403
        assert respuesta.get_json()["error"] == MENSAJE_CUENTA_PROTEGIDA
        assert _documento(bd_limpia, objetivo) == antes


@pytest.mark.parametrize("metodo,sufijo,datos", OPERACIONES_DE_ACCESO)
def test_sin_principal_ningun_administrador_toca_a_otro(app, cliente, admin, bd_limpia, metodo, sufijo, datos):
    assert app.config["ADMIN_PRINCIPAL_CORREO"] is None
    otra = crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    if sufijo == "/activar":
        bd_limpia.usuarios.update_one({"_id": otra}, {"$set": {"activo": False}})
    antes = _documento(bd_limpia, otra)

    respuesta = _operar(cliente, otra, metodo, sufijo, datos)

    assert respuesta.status_code == 403
    assert respuesta.get_json()["error"] == MENSAJE_CUENTA_PROTEGIDA
    assert _documento(bd_limpia, otra) == antes


@pytest.mark.parametrize(
    "datos",
    [
        {"nombre": "Persona administrador", "correo": "principal.nuevo@ejemplo.co"},
        {"nombre": "Ana Lucía Principal", "correo": PRINCIPAL},  # solo el nombre
    ],
)
def test_el_principal_no_edita_su_propia_cuenta(app, cliente, admin, bd_limpia, datos):
    # Desde «Usuarios», ni el nombre: su nombre lo corrige él mismo en «Perfil» (pruebas/test_perfil.py).
    _con_principal(app)
    antes = _documento(bd_limpia, admin)

    respuesta = enviar(cliente, f"/api/usuarios/{admin}", datos, metodo="PUT")

    assert respuesta.status_code == 403
    assert respuesta.get_json()["error"] == MENSAJE_CUENTA_PROTEGIDA
    assert _documento(bd_limpia, admin) == antes


@pytest.mark.parametrize("principal", [None, PRINCIPAL])
def test_otro_administrador_edita_su_propia_cuenta(app, admin, bd_limpia, principal):
    _con_principal(app, principal)
    otra_id = crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)

    datos = {"nombre": "Otra Administradora", "correo": OTRA_ADMIN}
    assert enviar(otra, f"/api/usuarios/{otra_id}", datos, metodo="PUT").status_code == 200
    assert _documento(bd_limpia, otra_id)["nombre"] == "Otra Administradora"

    datos = {"nombre": "Otra Administradora", "correo": "otra.propia@ejemplo.co"}
    assert enviar(otra, f"/api/usuarios/{otra_id}", datos, metodo="PUT").status_code == 200
    assert _documento(bd_limpia, otra_id)["correo"] == "otra.propia@ejemplo.co"


@pytest.mark.parametrize("objetivo", ["principal", "tercero"])
def test_otro_administrador_no_cambia_el_nombre_de_otro_administrador(app, admin, bd_limpia, objetivo):
    _con_principal(app)
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    tercero = crear_usuario_prueba(bd_limpia, "administrador", correo=TERCER_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)
    usuario_id, correo = (admin, PRINCIPAL) if objetivo == "principal" else (tercero, TERCER_ADMIN)
    antes = _documento(bd_limpia, usuario_id)

    datos = {"nombre": "Nombre Cambiado", "correo": correo}  # mismo correo: solo el nombre
    respuesta = enviar(otra, f"/api/usuarios/{usuario_id}", datos, metodo="PUT")

    assert respuesta.status_code == 403
    assert respuesta.get_json()["error"] == MENSAJE_CUENTA_PROTEGIDA
    assert _documento(bd_limpia, usuario_id) == antes


def test_sin_principal_nadie_cambia_el_nombre_de_otro_administrador(app, cliente, admin, bd_limpia):
    assert app.config["ADMIN_PRINCIPAL_CORREO"] is None
    otra = crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    antes = _documento(bd_limpia, otra)

    datos = {"nombre": "Nombre Cambiado", "correo": OTRA_ADMIN}
    respuesta = enviar(cliente, f"/api/usuarios/{otra}", datos, metodo="PUT")

    assert respuesta.status_code == 403
    assert _documento(bd_limpia, otra) == antes


def test_el_principal_cambia_el_nombre_de_otro_administrador(app, cliente, admin, bd_limpia):
    _con_principal(app)
    otra = crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)

    datos = {"nombre": "Otra Administradora", "correo": OTRA_ADMIN}
    respuesta = enviar(cliente, f"/api/usuarios/{otra}", datos, metodo="PUT")

    assert respuesta.status_code == 200
    documento = _documento(bd_limpia, otra)
    assert documento["nombre"] == "Otra Administradora"
    assert documento["version_sesion"] == 0  # no cambió el correo: sus sesiones siguen


@pytest.mark.parametrize("principal", [None, PRINCIPAL])
def test_otro_administrador_cambia_el_nombre_de_productores_y_catadores(app, admin, bd_limpia, principal):
    _con_principal(app, principal)
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)
    catador = crear_usuario_prueba(bd_limpia, "catador")
    cuenta_productor = crear_cuenta_de_productor(bd_limpia, crear_productor_prueba(bd_limpia), "rosa@ejemplo.co")

    for usuario_id, correo in ((catador, "catador@ejemplo.co"), (cuenta_productor, "rosa@ejemplo.co")):
        datos = {"nombre": "Nombre Corregido", "correo": correo}
        assert enviar(otra, f"/api/usuarios/{usuario_id}", datos, metodo="PUT").status_code == 200
        assert _documento(bd_limpia, usuario_id)["nombre"] == "Nombre Corregido"


# ---------- Correo del principal reservado ----------

PRINCIPAL_SIN_CUENTA = "principal.ausente@ejemplo.co"


def _principal_reservado(app, existe):
    """Fija el principal: el `admin` del fixture (existe) o un correo sin cuenta."""
    correo = PRINCIPAL if existe else PRINCIPAL_SIN_CUENTA
    _con_principal(app, correo)
    return correo


def _es_correo_reservado(respuesta):
    cuerpo = respuesta.get_json()
    return (
        respuesta.status_code == 409
        and cuerpo["codigo"] == "correo_reservado"
        and cuerpo["error"] == MENSAJE_CORREO_RESERVADO
        and cuerpo["campos"] == {"correo": MENSAJE_CORREO_RESERVADO}
    )


@pytest.mark.parametrize("existe", [True, False])
@pytest.mark.parametrize("rol", ["catador", "administrador"])
def test_no_se_crea_una_cuenta_con_el_correo_del_principal(app, cliente, admin, bd_limpia, existe, rol):
    correo = _principal_reservado(app, existe)
    total = bd_limpia.usuarios.count_documents({})

    datos = {"nombre": "Cuenta Impostora", "correo": correo.upper(), "rol": rol}
    respuesta = enviar(cliente, "/api/usuarios", datos)

    assert _es_correo_reservado(respuesta)
    assert bd_limpia.usuarios.count_documents({}) == total


@pytest.mark.parametrize("existe", [True, False])
def test_no_se_edita_otra_cuenta_al_correo_del_principal(app, cliente, admin, bd_limpia, existe):
    correo = _principal_reservado(app, existe)
    catador = crear_usuario_prueba(bd_limpia, "catador")
    antes = _documento(bd_limpia, catador)

    datos = {"nombre": "Persona catador", "correo": correo.title()}
    respuesta = enviar(cliente, f"/api/usuarios/{catador}", datos, metodo="PUT")

    assert _es_correo_reservado(respuesta)
    assert _documento(bd_limpia, catador) == antes


@pytest.mark.parametrize("existe", [True, False])
def test_un_administrador_no_toma_el_correo_del_principal_en_su_cuenta(app, admin, bd_limpia, existe):
    correo = _principal_reservado(app, existe)
    otra_id = crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)
    antes = _documento(bd_limpia, otra_id)

    datos = {"nombre": "Persona administrador", "correo": correo.upper()}
    respuesta = enviar(otra, f"/api/usuarios/{otra_id}", datos, metodo="PUT")

    assert _es_correo_reservado(respuesta)
    assert _documento(bd_limpia, otra_id) == antes
    assert otra.get("/usuarios").status_code == 200  # su sesión sigue abierta


def test_la_cli_si_crea_la_cuenta_del_principal(app, bd_limpia, monkeypatch):
    # La CLI `crear_administrador` (con `crear_usuario` directo) es la vía legítima: no
    # aplica la reserva del correo ni la regla de quién crea administradores.
    _con_principal(app, PRINCIPAL_SIN_CUENTA)
    monkeypatch.setenv("NOMBRE_BD", NOMBRE_BD_PRUEBAS)
    monkeypatch.setenv("ADMIN_PRINCIPAL_CORREO", PRINCIPAL_SIN_CUENTA)
    respuestas = iter(["Ana Lucía Principal", PRINCIPAL_SIN_CUENTA.upper()])
    monkeypatch.setattr("builtins.input", lambda _pregunta: next(respuestas))
    monkeypatch.setattr(cli_crear_administrador, "getpass", lambda _pregunta: CONTRASENA_PRUEBA)

    assert cli_crear_administrador.main() == 0

    documento = bd_limpia.usuarios.find_one({"correo": PRINCIPAL_SIN_CUENTA})
    assert documento["rol"] == "administrador"
    assert documento["debe_cambiar_contrasena"] is False
    assert es_principal(documento, PRINCIPAL_SIN_CUENTA)
    # Y esa cuenta ya entra como principal: puede crear administradores por la API.
    principal = _otro_cliente(app, PRINCIPAL_SIN_CUENTA)
    nueva = {"nombre": "Otra Administradora", "correo": OTRA_ADMIN, "rol": "administrador"}
    assert enviar(principal, "/api/usuarios", nueva).status_code == 201


# ---------- Dominio de la demostración reservado ----------
# `cargar_demostracion --reiniciar` borra los usuarios de ese dominio; la carga de la
# demo (con `crear_usuario` directo) la cubre test_demostracion.py.

CORREOS_DOMINIO_DEMO = ["nueva.persona@bitacora.example", "Nueva.Persona@BITACORA.Example"]


def _es_dominio_demo(respuesta):
    cuerpo = respuesta.get_json()
    return (
        respuesta.status_code == 409
        and cuerpo["codigo"] == "correo_reservado"
        and cuerpo["error"] == MENSAJE_DOMINIO_DEMO
        and cuerpo["campos"] == {"correo": MENSAJE_DOMINIO_DEMO}
    )


@pytest.mark.parametrize("correo", CORREOS_DOMINIO_DEMO)
def test_no_se_crea_una_cuenta_con_el_dominio_demo(cliente, admin, bd_limpia, correo):
    total = bd_limpia.usuarios.count_documents({})

    respuesta = enviar(cliente, "/api/usuarios", {**CATADORA, "correo": f"  {correo} "})

    assert _es_dominio_demo(respuesta)
    assert bd_limpia.usuarios.count_documents({}) == total


@pytest.mark.parametrize("correo", CORREOS_DOMINIO_DEMO)
def test_no_se_edita_una_cuenta_al_dominio_demo(cliente, admin, bd_limpia, correo):
    catador = crear_usuario_prueba(bd_limpia, "catador")
    antes = _documento(bd_limpia, catador)

    respuesta = enviar(cliente, f"/api/usuarios/{catador}", {"nombre": "Persona catador", "correo": correo}, metodo="PUT")

    assert _es_dominio_demo(respuesta)
    assert _documento(bd_limpia, catador) == antes


def test_un_correo_normal_se_crea_y_se_edita(cliente, admin, bd_limpia):
    creada = enviar(cliente, "/api/usuarios", CATADORA)
    assert creada.status_code == 201
    usuario_id = creada.get_json()["usuario"]["_id"]

    datos = {"nombre": "Doris Quilindo", "correo": "doris.q@bitacora-cafe.co"}
    assert enviar(cliente, f"/api/usuarios/{usuario_id}", datos, metodo="PUT").status_code == 200
    assert bd_limpia.usuarios.find_one({"correo": "doris.q@bitacora-cafe.co"}) is not None


def test_una_cuenta_que_ya_tiene_el_dominio_edita_su_nombre(cliente, admin, bd_limpia):
    # Sin `es_demo` (por ejemplo, de una carga anterior a la marca): el correo no cambia, no es 409.
    usuario_id = crear_usuario_prueba(bd_limpia, "catador", correo="vieja@bitacora.example")

    datos = {"nombre": "Nombre Corregido", "correo": "vieja@bitacora.example"}
    assert enviar(cliente, f"/api/usuarios/{usuario_id}", datos, metodo="PUT").status_code == 200
    assert _documento(bd_limpia, usuario_id)["nombre"] == "Nombre Corregido"


def test_la_cli_no_crea_administradores_con_el_dominio_demo(app, bd_limpia, monkeypatch, capsys):
    monkeypatch.setenv("NOMBRE_BD", NOMBRE_BD_PRUEBAS)
    respuestas = iter(["Ana Lucía Admin", "ana@BITACORA.example", "ana@ejemplo.co"])
    monkeypatch.setattr("builtins.input", lambda _pregunta: next(respuestas))
    monkeypatch.setattr(cli_crear_administrador, "getpass", lambda _pregunta: CONTRASENA_PRUEBA)

    assert cli_crear_administrador.main() == 0

    assert MENSAJE_DOMINIO_DEMO in capsys.readouterr().out
    assert bd_limpia.usuarios.find_one({"correo": "ana@ejemplo.co"}) is not None
    assert bd_limpia.usuarios.count_documents({"correo": {"$regex": "bitacora", "$options": "i"}}) == 0


# ---------- Solo el principal crea administradores ----------

NUEVA_ADMIN = {"nombre": "Nueva Administradora", "correo": "nueva.admin@ejemplo.co", "rol": "administrador"}


def _es_creacion_prohibida(respuesta):
    cuerpo = respuesta.get_json()
    return (
        respuesta.status_code == 403
        and cuerpo["codigo"] == "cuenta_protegida"
        and cuerpo["error"] == MENSAJE_SOLO_PRINCIPAL_CREA
    )


def test_el_principal_crea_administradores(app, cliente, admin, bd_limpia):
    _con_principal(app)
    respuesta = enviar(cliente, "/api/usuarios", NUEVA_ADMIN)

    assert respuesta.status_code == 201
    assert respuesta.get_json()["contrasena_temporal"]
    documento = bd_limpia.usuarios.find_one({"correo": NUEVA_ADMIN["correo"]})
    assert documento["rol"] == "administrador"
    assert documento["debe_cambiar_contrasena"] is True


def test_otro_administrador_no_crea_administradores(app, admin, bd_limpia):
    _con_principal(app)
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)
    total = bd_limpia.usuarios.count_documents({})

    respuesta = enviar(otra, "/api/usuarios", NUEVA_ADMIN)

    assert _es_creacion_prohibida(respuesta)
    assert bd_limpia.usuarios.count_documents({}) == total


def test_sin_principal_nadie_crea_administradores(app, cliente, admin, bd_limpia):
    assert app.config["ADMIN_PRINCIPAL_CORREO"] is None
    total = bd_limpia.usuarios.count_documents({})

    respuesta = enviar(cliente, "/api/usuarios", NUEVA_ADMIN)

    assert _es_creacion_prohibida(respuesta)
    assert bd_limpia.usuarios.count_documents({}) == total


@pytest.mark.parametrize("principal", [None, PRINCIPAL])
def test_cualquier_administrador_crea_productores_y_catadores(app, admin, bd_limpia, principal):
    _con_principal(app, principal)
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)  # no es la principal
    productor_id = crear_productor_prueba(bd_limpia)

    assert enviar(otra, "/api/usuarios", CATADORA).status_code == 201
    datos = {"nombre": "Rosa Elvira Chicangana", "correo": "rosa@ejemplo.co", "rol": "productor",
             "productor_id": str(productor_id)}
    assert enviar(otra, "/api/usuarios", datos).status_code == 201
    assert bd_limpia.usuarios.count_documents({"rol": {"$in": ["catador", "productor"]}}) == 2


def test_la_pagina_ofrece_el_rol_administrador_solo_al_principal(app, cliente, admin, bd_limpia):
    opcion = 'value="administrador"'
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)

    _con_principal(app)
    assert opcion in cliente.get("/usuarios").get_data(as_text=True)
    assert opcion not in otra.get("/usuarios").get_data(as_text=True)
    # Sin principal definido, la opción no aparece para nadie.
    _con_principal(app, None)
    assert opcion not in cliente.get("/usuarios").get_data(as_text=True)
    assert opcion not in otra.get("/usuarios").get_data(as_text=True)
    # Productor y catador siguen disponibles.
    texto = otra.get("/usuarios").get_data(as_text=True)
    assert 'value="productor"' in texto and 'value="catador"' in texto


@pytest.mark.parametrize("principal", [None, PRINCIPAL])
def test_productores_y_catadores_siguen_igual_para_cualquier_administrador(app, admin, bd_limpia, principal):
    _con_principal(app, principal)
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)  # no es la principal
    catador = crear_usuario_prueba(bd_limpia, "catador")
    productor_id = crear_productor_prueba(bd_limpia)
    cuenta_productor = crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")

    for usuario_id, correo_nuevo in ((catador, "catador.nuevo@ejemplo.co"), (cuenta_productor, "rosa.nueva@ejemplo.co")):
        for metodo, sufijo, _ in OPERACIONES_DE_ACCESO:
            datos = {"nombre": "Nombre Cambiado", "correo": correo_nuevo} if metodo == "PUT" else None
            assert _operar(otra, usuario_id, metodo, sufijo, datos).status_code == 200
        assert _documento(bd_limpia, usuario_id)["correo"] == correo_nuevo

    assert enviar(otra, f"/api/productores/{productor_id}/desactivar").status_code == 200
    assert _documento(bd_limpia, cuenta_productor)["activo"] is False
    assert enviar(otra, f"/api/productores/{productor_id}/activar").status_code == 200
    assert _documento(bd_limpia, cuenta_productor)["activo"] is True


def test_el_correo_principal_no_distingue_mayusculas(app, admin, bd_limpia):
    obligatorias = {"MONGODB_URI": "mongodb://x", "NOMBRE_BD": "x_dev", "SECRET_KEY": "x", "ENTORNO": "desarrollo"}
    configuracion = cargar_configuracion({**obligatorias, "ADMIN_PRINCIPAL_CORREO": "  Administrador@Ejemplo.CO "})
    assert configuracion["ADMIN_PRINCIPAL_CORREO"] == PRINCIPAL
    vacia = cargar_configuracion({**obligatorias, "ADMIN_PRINCIPAL_CORREO": "  "})
    assert vacia["ADMIN_PRINCIPAL_CORREO"] is None

    _con_principal(app, configuracion["ADMIN_PRINCIPAL_CORREO"])
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    otra = _otro_cliente(app, OTRA_ADMIN)
    # En la base el correo quedó con mayúsculas (por ejemplo, editado desde Compass).
    bd_limpia.usuarios.update_one({"_id": admin}, {"$set": {"correo": "Administrador@EJEMPLO.co"}})
    antes = _documento(bd_limpia, admin)

    for metodo, sufijo, datos in OPERACIONES_DE_ACCESO:
        assert _operar(otra, admin, metodo, sufijo, datos).status_code == 403
    assert _documento(bd_limpia, admin) == antes


def test_la_lista_marca_las_cuentas_que_se_pueden_modificar(app, cliente, admin, bd_limpia):
    _con_principal(app)
    crear_usuario_prueba(bd_limpia, "administrador", correo=OTRA_ADMIN)
    crear_usuario_prueba(bd_limpia, "catador")

    def marcas(sesion):
        datos = sesion.get("/api/usuarios").get_json()
        return {usuario["correo"]: usuario["acceso_modificable"] for usuario in datos["usuarios"]}

    # El principal: a sí mismo no se modifica; a la otra administradora y al catador, sí.
    assert marcas(cliente) == {PRINCIPAL: False, OTRA_ADMIN: True, "catador@ejemplo.co": True}
    # La otra administradora: al principal no; su propia fila no muestra esos botones.
    otra = _otro_cliente(app, OTRA_ADMIN)
    assert marcas(otra) == {PRINCIPAL: False, OTRA_ADMIN: True, "catador@ejemplo.co": True}
    # Sin principal definido, ningún administrador marca a otro como modificable.
    _con_principal(app, None)
    assert marcas(cliente) == {PRINCIPAL: True, OTRA_ADMIN: False, "catador@ejemplo.co": True}


def test_un_id_inexistente_sigue_dando_404(app, cliente, admin):
    _con_principal(app)
    for metodo, sufijo, datos in OPERACIONES_DE_ACCESO:
        assert _operar(cliente, ID_FALSO, metodo, sufijo, datos).status_code == 404
