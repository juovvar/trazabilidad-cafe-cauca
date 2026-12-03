"""Cuentas de demostración protegidas de las acciones del administrador (paso 2C).

El administrador no edita, no restablece ni desactiva una cuenta `es_demo`, ni
edita ni desactiva su productor: 403 `cuenta_demo`, sin escribir nada (flujos.md,
sección 10.4). Activarlas sí se puede. Las mismas acciones sobre una cuenta
normal siguen funcionando. La contraseña de la demo se cambia con
`cargar_demostracion --cambiar-contrasena` (pruebas al final).
"""

import pytest
from bson import ObjectId

from aplicacion import crear_app
from aplicacion.catalogos import CORREO_DEMO_CATADOR, CORREO_DEMO_PRODUCTOR, ROL_CATADOR, ROL_PRODUCTOR
from aplicacion.servicios import demostracion
from aplicacion.servicios.usuarios import MENSAJE_CUENTA_DEMO, buscar_cuenta_demo, crear_usuario
from base_de_datos.semillas import generar_datos as datos
from herramientas import cargar_demostracion as cargador
from pruebas import datos_ejemplo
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

CONTRASENA_NUEVA = "nueva-clave-demo-2026"
PRODUCTOR_EDITADO = {"nombre": "Otro Nombre", "municipio": "Inzá", "telefono": "3216042285"}


def _crear_demo(bd, rol):
    """Cuenta demo del rol (con su productor si es productora). Devuelve el _id del usuario."""
    if rol == ROL_PRODUCTOR:
        productor_id = bd.productores.insert_one(datos_ejemplo.productor_aurelio()).inserted_id
        return crear_usuario(
            bd, nombre="Rosa Elvira Chicangana", correo=CORREO_DEMO_PRODUCTOR, contrasena=CONTRASENA_PRUEBA,
            rol=ROL_PRODUCTOR, productor_id=productor_id, debe_cambiar=False, es_demo=True,
        )
    return crear_usuario(
        bd, nombre="Claudia Muñoz", correo=CORREO_DEMO_CATADOR, contrasena=CONTRASENA_PRUEBA,
        rol=ROL_CATADOR, debe_cambiar=False, es_demo=True,
    )


def _crear_normal(bd, rol):
    return crear_usuario_prueba(bd, rol)


def _sin_cambios(bd, usuario_id, antes):
    assert bd.usuarios.find_one({"_id": usuario_id}) == antes


def _es_403_demo(respuesta):
    assert respuesta.status_code == 403
    cuerpo = respuesta.get_json()
    assert cuerpo["codigo"] == "cuenta_demo"
    assert cuerpo["error"] == MENSAJE_CUENTA_DEMO


# ---------- Usuarios ----------

ACCIONES_USUARIO = {
    "editar": ("PUT", "/api/usuarios/{id}", {"nombre": "Nombre Cambiado", "correo": "cambiado@ejemplo.co"}),
    "restablecer": ("POST", "/api/usuarios/{id}/restablecer-contrasena", None),
    "desactivar": ("POST", "/api/usuarios/{id}/desactivar", None),
}


def _accion(cliente, nombre, usuario_id):
    metodo, ruta, cuerpo = ACCIONES_USUARIO[nombre]
    return enviar(cliente, ruta.format(id=usuario_id), cuerpo, metodo=metodo)


@pytest.mark.parametrize("rol", [ROL_PRODUCTOR, ROL_CATADOR])
@pytest.mark.parametrize("accion", list(ACCIONES_USUARIO))
def test_accion_bloqueada_sobre_cuenta_demo(cliente, admin, bd_limpia, rol, accion):
    usuario_id = _crear_demo(bd_limpia, rol)
    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})
    productores_antes = list(bd_limpia.productores.find())

    _es_403_demo(_accion(cliente, accion, usuario_id))
    _sin_cambios(bd_limpia, usuario_id, antes)
    assert list(bd_limpia.productores.find()) == productores_antes


@pytest.mark.parametrize("rol", [ROL_PRODUCTOR, ROL_CATADOR])
@pytest.mark.parametrize("accion", list(ACCIONES_USUARIO))
def test_la_misma_accion_sobre_cuenta_normal_funciona(cliente, admin, bd_limpia, rol, accion):
    usuario_id = _crear_normal(bd_limpia, rol)
    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert _accion(cliente, accion, usuario_id).status_code == 200
    assert bd_limpia.usuarios.find_one({"_id": usuario_id}) != antes


def test_activar_una_cuenta_demo_si_se_puede(cliente, admin, bd_limpia):
    usuario_id = _crear_demo(bd_limpia, ROL_PRODUCTOR)
    productor_id = bd_limpia.usuarios.find_one({"_id": usuario_id})["productor_id"]
    bd_limpia.usuarios.update_one({"_id": usuario_id}, {"$set": {"activo": False}})
    bd_limpia.productores.update_one({"_id": productor_id}, {"$set": {"activo": False}})

    respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}/activar")
    assert respuesta.status_code == 200
    assert respuesta.get_json()["usuario"]["cuenta_demo"] is True
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["activo"] is True
    assert bd_limpia.productores.find_one({"_id": productor_id})["activo"] is True


def test_inexistente_sigue_dando_404(cliente, admin, bd_limpia):
    for accion in ACCIONES_USUARIO:
        assert _accion(cliente, accion, ObjectId()).status_code == 404


def test_la_lista_marca_las_cuentas_demo_sin_enviar_es_demo(cliente, admin, bd_limpia):
    demo = _crear_demo(bd_limpia, ROL_CATADOR)
    normal = _crear_normal(bd_limpia, ROL_CATADOR)
    lista = {u["_id"]: u for u in cliente.get("/api/usuarios").get_json()["usuarios"]}
    assert lista[str(demo)]["cuenta_demo"] is True
    assert lista[str(normal)]["cuenta_demo"] is False
    assert lista[str(admin)]["cuenta_demo"] is False
    assert all("es_demo" not in usuario for usuario in lista.values())


# ---------- Productores ----------


def _productor_demo(bd):
    usuario_id = _crear_demo(bd, ROL_PRODUCTOR)
    return usuario_id, bd.usuarios.find_one({"_id": usuario_id})["productor_id"]


@pytest.mark.parametrize(
    "metodo,ruta,cuerpo",
    [("PUT", "/api/productores/{id}", PRODUCTOR_EDITADO), ("POST", "/api/productores/{id}/desactivar", None)],
    ids=["editar", "desactivar"],
)
def test_productor_demo_bloqueado(cliente, admin, bd_limpia, metodo, ruta, cuerpo):
    usuario_id, productor_id = _productor_demo(bd_limpia)
    usuario_antes = bd_limpia.usuarios.find_one({"_id": usuario_id})
    productor_antes = bd_limpia.productores.find_one({"_id": productor_id})

    _es_403_demo(enviar(cliente, ruta.format(id=productor_id), cuerpo, metodo=metodo))
    _sin_cambios(bd_limpia, usuario_id, usuario_antes)
    assert bd_limpia.productores.find_one({"_id": productor_id}) == productor_antes


@pytest.mark.parametrize(
    "metodo,ruta,cuerpo",
    [("PUT", "/api/productores/{id}", PRODUCTOR_EDITADO), ("POST", "/api/productores/{id}/desactivar", None)],
    ids=["editar", "desactivar"],
)
def test_productor_normal_sigue_funcionando(cliente, admin, bd_limpia, metodo, ruta, cuerpo):
    productor_id = crear_productor_prueba(bd_limpia)
    crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    antes = bd_limpia.productores.find_one({"_id": productor_id})
    assert enviar(cliente, ruta.format(id=productor_id), cuerpo, metodo=metodo).status_code == 200
    assert bd_limpia.productores.find_one({"_id": productor_id}) != antes


def test_activar_productor_demo_si_se_puede(cliente, admin, bd_limpia):
    usuario_id, productor_id = _productor_demo(bd_limpia)
    bd_limpia.productores.update_one({"_id": productor_id}, {"$set": {"activo": False}})
    bd_limpia.usuarios.update_one({"_id": usuario_id}, {"$set": {"activo": False}})
    assert enviar(cliente, f"/api/productores/{productor_id}/activar").status_code == 200
    assert bd_limpia.productores.find_one({"_id": productor_id})["activo"] is True
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["activo"] is True


def test_la_lista_de_productores_marca_los_de_la_demo(cliente, admin, bd_limpia):
    _, demo = _productor_demo(bd_limpia)
    normal = crear_productor_prueba(bd_limpia, documento="76334120")
    lista = {p["_id"]: p for p in cliente.get("/api/productores").get_json()["productores"]}
    assert lista[str(demo)]["cuenta_demo"] is True
    assert lista[str(normal)]["cuenta_demo"] is False


# ---------- El botón «Probar como…» sigue entrando ----------


@pytest.fixture
def app_demo(bd_limpia, monkeypatch):
    monkeypatch.setattr(
        demostracion, "reiniciar_si_hace_falta",
        lambda bd: {"reiniciado": False, "motivo": None, "resumen": None, "duracion": None},
    )
    aplicacion = crear_app({"NOMBRE_BD": NOMBRE_BD_PRUEBAS, "TESTING": True, "DEMO_HABILITADA": True})
    yield aplicacion
    aplicacion.extensions["mongo"].close()


def test_tras_el_intento_de_restablecer_la_demo_sigue_entrando(app_demo, bd_limpia):
    catador = _crear_demo(bd_limpia, ROL_CATADOR)
    crear_usuario_prueba(bd_limpia, "administrador")
    administrador = nuevo_cliente(app_demo, ip="10.77.0.1")
    assert iniciar(administrador, "administrador@ejemplo.co").status_code == 200
    _es_403_demo(enviar(administrador, f"/api/usuarios/{catador}/restablecer-contrasena"))

    visitante = nuevo_cliente(app_demo, ip="10.77.0.2")
    assert enviar(visitante, f"/demo/entrar/{ROL_CATADOR}", {}).status_code == 200


# ---------- cargar_demostracion --cambiar-contrasena ----------


@pytest.fixture
def consola(monkeypatch, bd_limpia):
    """main() contra la base de pruebas, con la confirmación y la contraseña simuladas."""
    monkeypatch.setenv("NOMBRE_BD", NOMBRE_BD_PRUEBAS)
    monkeypatch.setattr("builtins.input", lambda pregunta="": NOMBRE_BD_PRUEBAS)
    contrasenas = {"actual": CONTRASENA_PRUEBA}
    monkeypatch.setattr(cargador, "getpass", lambda pregunta="": contrasenas["actual"])
    return bd_limpia, contrasenas


@pytest.fixture
def cargada(consola):
    bd, contrasenas = consola
    assert cargador.main(["--permitir-otra-base"]) == 0
    contrasenas["actual"] = CONTRASENA_NUEVA
    return bd


def _cuentas_demo(bd):
    return {usuario["_id"]: usuario for usuario in bd.usuarios.find({"es_demo": True})}


def test_cambiar_contrasena_conserva_las_cuentas_y_cierra_sesiones(cargada, app, capsys):
    bd = cargada
    capsys.readouterr()
    ajena = crear_usuario_prueba(bd, "catador", correo="catadora@ejemplo.co")
    administrador = crear_usuario_prueba(bd, "administrador")
    otras_antes = {i: bd.usuarios.find_one({"_id": i}) for i in (ajena, administrador)}
    antes = _cuentas_demo(bd)
    fincas, lotes = bd.fincas.count_documents({}), bd.lotes.count_documents({})

    assert cargador.main(["--permitir-otra-base", "--cambiar-contrasena"]) == 0
    salida = capsys.readouterr().out
    assert "Contraseña cambiada en 7 cuentas de demostración (0 tenían que cambiarla)" in salida
    assert CONTRASENA_NUEVA not in salida

    despues = _cuentas_demo(bd)
    assert despues.keys() == antes.keys()
    for usuario_id, viejo in antes.items():
        nuevo = despues[usuario_id]
        assert nuevo["version_sesion"] == viejo["version_sesion"] + 1
        assert nuevo["hash_contrasena"] != viejo["hash_contrasena"]
        assert nuevo["debe_cambiar_contrasena"] is False
        for campo in ("nombre", "correo", "rol", "activo", "creado_en"):
            assert nuevo[campo] == viejo[campo]
    for usuario_id, documento in otras_antes.items():
        assert bd.usuarios.find_one({"_id": usuario_id}) == documento
    assert (bd.fincas.count_documents({}), bd.lotes.count_documents({})) == (fincas, lotes)

    correo = datos.CATADORES[0]["correo"]
    assert iniciar(nuevo_cliente(app, ip="10.78.0.1"), correo, CONTRASENA_PRUEBA).status_code == 401
    assert iniciar(nuevo_cliente(app, ip="10.78.0.2"), correo, CONTRASENA_NUEVA).status_code == 200


def test_cambiar_contrasena_desatasca_una_cuenta(cargada, capsys):
    bd = cargada
    capsys.readouterr()
    bd.usuarios.update_one(
        {"correo": CORREO_DEMO_PRODUCTOR},
        {"$set": {"debe_cambiar_contrasena": True, "intentos_fallidos": 4,
                  "bloqueado_hasta": datos_ejemplo.utc(2026, 12, 3)}},
    )
    assert buscar_cuenta_demo(bd, CORREO_DEMO_PRODUCTOR, ROL_PRODUCTOR) is None

    assert cargador.main(["--permitir-otra-base", "--cambiar-contrasena"]) == 0
    assert "(1 tenían que cambiarla)" in capsys.readouterr().out
    rosa = bd.usuarios.find_one({"correo": CORREO_DEMO_PRODUCTOR})
    assert rosa["debe_cambiar_contrasena"] is False
    assert rosa["intentos_fallidos"] == 0
    assert rosa["bloqueado_hasta"] is None
    assert buscar_cuenta_demo(bd, CORREO_DEMO_PRODUCTOR, ROL_PRODUCTOR) is not None


def test_cambiar_contrasena_avisa_las_inactivas(cargada, capsys):
    bd = cargada
    capsys.readouterr()
    bd.usuarios.update_one({"correo": CORREO_DEMO_CATADOR}, {"$set": {"activo": False}})
    assert cargador.main(["--permitir-otra-base", "--cambiar-contrasena"]) == 0
    assert "1 están inactivas" in capsys.readouterr().out
    # No las activa: eso lo decide el administrador.
    assert bd.usuarios.find_one({"correo": CORREO_DEMO_CATADOR})["activo"] is False


def test_cambiar_contrasena_sin_cuentas_demo(consola, capsys):
    bd, contrasenas = consola
    contrasenas["actual"] = CONTRASENA_NUEVA
    normal = crear_usuario_prueba(bd, "catador")
    antes = bd.usuarios.find_one({"_id": normal})
    assert cargador.main(["--permitir-otra-base", "--cambiar-contrasena"]) == 1
    assert "No hay cuentas de demostración" in capsys.readouterr().out
    assert bd.usuarios.find_one({"_id": normal}) == antes


def test_verificar_destino_pide_confirmacion_en_dev_para_cambiar_contrasena():
    nombre = "bitacora_cafetera_dev"
    assert cargador.verificar_destino(nombre, False, False, leer=lambda _: "si", cambiar_contrasena=True) is False
    assert cargador.verificar_destino(nombre, False, False, leer=lambda _: nombre, cambiar_contrasena=True) is True


def test_cambiar_contrasena_no_se_conecta_sin_confirmar(monkeypatch, capsys):
    def _no_debe_llamarse(*args, **kwargs):
        raise AssertionError("no debía llegar hasta aquí")

    monkeypatch.setenv("MONGODB_URI", "mongodb://no-existe.invalid:1")
    monkeypatch.setenv("NOMBRE_BD", "bitacora_cafetera")
    monkeypatch.setattr("builtins.input", lambda _="": "bitacora_cafetera_dev")
    monkeypatch.setattr(cargador, "getpass", _no_debe_llamarse)
    monkeypatch.setattr(cargador, "MongoClient", _no_debe_llamarse)
    assert cargador.main(["--permitir-otra-base", "--cambiar-contrasena"]) == 1
    assert "no-existe" not in capsys.readouterr().out


@pytest.mark.parametrize("otra", ["--reiniciar", "--solo-datos"])
def test_cambiar_contrasena_es_excluyente(otra):
    with pytest.raises(SystemExit):
        cargador.main(["--cambiar-contrasena", otra])
