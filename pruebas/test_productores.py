"""API y pantalla de productores (solo el administrador)."""

import json

import pytest
from bson import ObjectId

from pruebas import datos_ejemplo
from pruebas.conftest import (
    crear_cuenta_de_productor,
    crear_productor_prueba,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
)

NUEVO = {"nombre": "Hernán Darío Papamija", "documento": "76334120", "municipio": "Totoró", "telefono": "3104558823"}
ID_FALSO = str(ObjectId())

RUTAS = [
    ("GET", "/api/productores"),
    ("GET", "/api/productores/sin-cuenta"),
    ("POST", "/api/productores"),
    ("PUT", f"/api/productores/{ID_FALSO}"),
    ("POST", f"/api/productores/{ID_FALSO}/desactivar"),
    ("POST", f"/api/productores/{ID_FALSO}/activar"),
]


def _pedir(cliente, metodo, ruta, datos=None):
    if metodo == "GET":
        return cliente.get(ruta)
    return enviar(cliente, ruta, datos, metodo=metodo)


# ---------- Permisos ----------


@pytest.mark.parametrize("metodo,ruta", RUTAS)
def test_sin_sesion_responde_401(cliente, bd_limpia, metodo, ruta):
    assert _pedir(cliente, metodo, ruta, NUEVO).status_code == 401


@pytest.mark.parametrize("rol", ["productor", "catador"])
@pytest.mark.parametrize("metodo,ruta", RUTAS)
def test_otros_roles_reciben_403(cliente, bd_limpia, rol, metodo, ruta):
    crear_usuario_prueba(bd_limpia, rol)
    iniciar(cliente, f"{rol}@ejemplo.co")
    assert _pedir(cliente, metodo, ruta, NUEVO).status_code == 403


@pytest.mark.parametrize("rol", ["productor", "catador"])
def test_la_pagina_es_solo_del_administrador(cliente, bd_limpia, rol):
    crear_usuario_prueba(bd_limpia, rol)
    iniciar(cliente, f"{rol}@ejemplo.co")
    assert cliente.get("/productores").status_code == 403


def test_la_pagina_del_administrador(cliente, admin):
    pagina = cliente.get("/productores")
    assert pagina.status_code == 200
    texto = pagina.get_data(as_text=True)
    assert "Nuevo productor" in texto
    # Paso 9B: tabla a todo el ancho y formulario en un diálogo (lo abre #boton-nuevo).
    assert 'id="boton-nuevo"' in texto
    assert 'id="contenedor-form" hidden' in texto
    assert "col-ancha" not in texto
    assert '<option value="Cajibío">' in texto


# ---------- Crear y validar ----------


def test_crear_productor(cliente, admin, bd_limpia):
    respuesta = enviar(cliente, "/api/productores", NUEVO)
    assert respuesta.status_code == 201
    productor = respuesta.get_json()["productor"]
    assert productor["documento_final"] == "4120"
    assert "documento" not in productor
    assert productor["activo"] is True
    guardado = bd_limpia.productores.find_one({"_id": ObjectId(productor["_id"])})
    assert guardado["documento"] == "76334120"


@pytest.mark.parametrize(
    "cambio,campo",
    [
        ({"documento": "12345"}, "documento"),
        ({"documento": "12345678901"}, "documento"),
        ({"documento": "12a45678"}, "documento"),
        ({"telefono": "2104558823"}, "telefono"),
        ({"telefono": "310455882"}, "telefono"),
        ({"municipio": "Bogotá"}, "municipio"),
        ({"nombre": "Al"}, "nombre"),
        ({"nombre": {"$ne": None}}, "nombre"),
        ({"es_admin": True}, "es_admin"),
    ],
)
def test_validaciones(cliente, admin, bd_limpia, cambio, campo):
    respuesta = enviar(cliente, "/api/productores", {**NUEVO, **cambio})
    assert respuesta.status_code == 400
    cuerpo = respuesta.get_json()
    assert campo in cuerpo.get("campos", {}) or cuerpo["codigo"] == "validacion"
    assert bd_limpia.productores.count_documents({}) == 0


def test_claves_con_dolar_se_rechazan(cliente, admin, bd_limpia):
    respuesta = enviar(cliente, "/api/productores", {**NUEVO, "$where": "1"})
    assert respuesta.status_code == 400
    assert bd_limpia.productores.count_documents({}) == 0


def test_cedula_repetida_responde_409(cliente, admin, bd_limpia):
    crear_productor_prueba(bd_limpia, documento=NUEVO["documento"])
    respuesta = enviar(cliente, "/api/productores", NUEVO)
    assert respuesta.status_code == 409
    assert "documento" in respuesta.get_json()["campos"]


# ---------- Lista ----------


def test_la_cedula_completa_nunca_sale(cliente, admin, bd_limpia):
    crear_productor_prueba(bd_limpia, documento="34563307")
    respuesta = cliente.get("/api/productores")
    texto = respuesta.get_data(as_text=True)
    assert "34563307" not in texto
    productor = respuesta.get_json()["productores"][0]
    assert productor["documento_final"] == "3307"
    assert set(productor) == {
        "_id", "nombre", "documento_final", "municipio", "telefono", "activo", "fincas", "lotes_activos",
        "cedula_editable", "cuenta_demo",
    }


def test_columnas_fincas_y_lotes_activos(cliente, admin, bd_limpia):
    bd_limpia.productores.insert_one(datos_ejemplo.productor_aurelio())
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    bd_limpia.lotes.insert_many(
        [datos_ejemplo.lote_0147_vendido(), datos_ejemplo.lote_0152_honey(), datos_ejemplo.lote_0158_natural()]
    )
    crear_productor_prueba(bd_limpia)

    datos = cliente.get("/api/productores").get_json()
    por_nombre = {p["nombre"]: p for p in datos["productores"]}
    aurelio = por_nombre["Aurelio Muñoz Daza"]
    assert (aurelio["fincas"], aurelio["lotes_activos"]) == (1, 2)
    assert aurelio["cedula_editable"] is False
    rosa = por_nombre["Rosa Elvira Chicangana"]
    assert (rosa["fincas"], rosa["lotes_activos"]) == (0, 0)
    assert rosa["cedula_editable"] is True
    assert (datos["total"], datos["activos"]) == (2, 2)


def test_busqueda_y_filtros(cliente, admin, bd_limpia):
    crear_productor_prueba(bd_limpia, "Rosa Elvira Chicangana", "34563307", "Inzá")
    crear_productor_prueba(bd_limpia, "Arley Samboní", "10616612", "El Tambo", activo=False)
    crear_productor_prueba(bd_limpia, "María Eugenia Ledezma", "25279154", "Timbío")

    def nombres(consulta):
        respuesta = cliente.get(f"/api/productores?{consulta}")
        assert respuesta.status_code == 200
        return [p["nombre"] for p in respuesta.get_json()["productores"]]

    assert nombres("q=rosa") == ["Rosa Elvira Chicangana"]
    assert nombres("q=10616612") == ["Arley Samboní"]
    assert nombres("q=1061") == []  # la cédula se busca exacta
    assert nombres("municipio=Timbío") == ["María Eugenia Ledezma"]
    assert nombres("estado=inactivo") == ["Arley Samboní"]
    assert len(nombres("estado=activo")) == 2
    # El texto se escapa: un regex no se interpreta.
    assert nombres("q=.*") == []


@pytest.mark.parametrize("consulta", ["municipio=Bogotá", "estado=borrado", "otro=1", "q=" + "a" * 81])
def test_filtros_invalidos(cliente, admin, consulta):
    assert cliente.get(f"/api/productores?{consulta}").status_code == 400


# ---------- Editar ----------


def test_editar_sin_cedula_la_conserva(cliente, admin, bd_limpia):
    productor_id = crear_productor_prueba(bd_limpia, documento="34563307")
    datos = {"nombre": "Rosa E. Chicangana", "municipio": "Páez", "telefono": "3001112233"}
    respuesta = enviar(cliente, f"/api/productores/{productor_id}", datos, metodo="PUT")
    assert respuesta.status_code == 200
    guardado = bd_limpia.productores.find_one({"_id": productor_id})
    assert guardado["documento"] == "34563307"
    assert guardado["municipio"] == "Páez"


def test_editar_cedula_sin_fincas_ni_lotes_la_reemplaza(cliente, admin, bd_limpia):
    """Flujo alternativo: un error de digitación se corrige mientras no haya fincas ni lotes."""
    productor_id = crear_productor_prueba(bd_limpia, documento="34563307")
    datos = {**NUEVO, "documento": "1234567"}
    respuesta = enviar(cliente, f"/api/productores/{productor_id}", datos, metodo="PUT")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["productor"]["documento_final"] == "4567"
    assert bd_limpia.productores.find_one({"_id": productor_id})["documento"] == "1234567"


def _aurelio_con_finca(bd):
    productor = datos_ejemplo.productor_aurelio()
    bd.productores.insert_one(productor)
    bd.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    return productor


def _pedir_cambio_de_cedula(cliente, productor, documento="1234567"):
    datos = {
        "nombre": productor["nombre"],
        "documento": documento,
        "municipio": productor["municipio"],
        "telefono": productor["telefono"],
    }
    return enviar(cliente, f"/api/productores/{productor['_id']}", datos, metodo="PUT")


def _revisar_409_cedula_fija(respuesta):
    assert respuesta.status_code == 409
    cuerpo = respuesta.get_json()
    mensaje = "La cédula no se puede cambiar porque el productor ya tiene fincas o lotes."
    assert cuerpo["error"] == mensaje
    assert cuerpo["campos"]["documento"] == mensaje


def test_editar_cedula_con_fincas_responde_409(cliente, admin, bd_limpia):
    """Flujo excepcional: aunque alguien envíe el campo a mano, la cédula no cambia."""
    productor = _aurelio_con_finca(bd_limpia)
    _revisar_409_cedula_fija(_pedir_cambio_de_cedula(cliente, productor))
    assert bd_limpia.productores.find_one({"_id": productor["_id"]})["documento"] == productor["documento"]


def test_editar_cedula_con_lotes_responde_409(cliente, admin, bd_limpia):
    """Un lote vendido no cuenta en «Lotes activos», pero igual fija la cédula."""
    productor = datos_ejemplo.productor_aurelio()
    bd_limpia.productores.insert_one(productor)
    bd_limpia.lotes.insert_one(datos_ejemplo.lote_0147_vendido())
    _revisar_409_cedula_fija(_pedir_cambio_de_cedula(cliente, productor))
    assert bd_limpia.productores.find_one({"_id": productor["_id"]})["documento"] == productor["documento"]


def test_reenviar_la_misma_cedula_con_fincas_no_falla(cliente, admin, bd_limpia):
    productor = _aurelio_con_finca(bd_limpia)
    respuesta = _pedir_cambio_de_cedula(cliente, productor, documento=productor["documento"])
    assert respuesta.status_code == 200


def test_con_fincas_se_editan_los_demas_datos(cliente, admin, bd_limpia):
    productor = _aurelio_con_finca(bd_limpia)
    datos = {"nombre": productor["nombre"], "municipio": "Páez", "telefono": "3001112233"}
    respuesta = enviar(cliente, f"/api/productores/{productor['_id']}", datos, metodo="PUT")
    assert respuesta.status_code == 200
    assert bd_limpia.productores.find_one({"_id": productor["_id"]})["municipio"] == "Páez"


def test_editar_productor_inexistente_responde_404(cliente, admin):
    respuesta = enviar(cliente, f"/api/productores/{ID_FALSO}", NUEVO, metodo="PUT")
    assert respuesta.status_code == 404
    assert respuesta.get_json()["error"] == "No se encontró lo que buscas."


def test_id_invalido_responde_400(cliente, admin):
    assert enviar(cliente, "/api/productores/no-es-un-id/desactivar").status_code == 400


# ---------- Activar y desactivar ----------


def test_desactivar_productor_desactiva_su_cuenta_y_cierra_sesiones(app, cliente, admin, bd_limpia):
    productor_id = crear_productor_prueba(bd_limpia)
    usuario_id = crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    del_productor = nuevo_cliente(app, ip="10.80.0.1")
    iniciar(del_productor, "rosa@ejemplo.co")
    assert del_productor.get("/panel").status_code == 200

    respuesta = enviar(cliente, f"/api/productores/{productor_id}/desactivar")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["productor"]["activo"] is False
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert usuario["activo"] is False
    assert usuario["version_sesion"] == 1
    assert del_productor.get("/panel").status_code == 302

    assert enviar(cliente, f"/api/productores/{productor_id}/activar").status_code == 200
    assert bd_limpia.productores.find_one({"_id": productor_id})["activo"] is True
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["activo"] is True


def test_desactivar_productor_sin_cuenta(cliente, admin, bd_limpia):
    productor_id = crear_productor_prueba(bd_limpia)
    assert enviar(cliente, f"/api/productores/{productor_id}/desactivar").status_code == 200
    assert bd_limpia.productores.find_one({"_id": productor_id})["activo"] is False


# ---------- Productores sin cuenta ----------


def test_sin_cuenta_solo_activos_sin_usuario(cliente, admin, bd_limpia):
    con_cuenta = crear_productor_prueba(bd_limpia, "Con Cuenta", "11111111")
    crear_cuenta_de_productor(bd_limpia, con_cuenta, "concuenta@ejemplo.co")
    crear_productor_prueba(bd_limpia, "Inactivo Sin Cuenta", "22222222", activo=False)
    libre = crear_productor_prueba(bd_limpia, "Libre Sin Cuenta", "33333333")

    productores = cliente.get("/api/productores/sin-cuenta").get_json()["productores"]
    assert [p["_id"] for p in productores] == [str(libre)]
    assert set(productores[0]) == {"_id", "nombre", "municipio"}
    assert "33333333" not in json.dumps(productores)
