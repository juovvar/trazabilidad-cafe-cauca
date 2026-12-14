"""Guardia de las cuentas de demostración (`es_demo: true`, flujos.md, sección 10).

Una cuenta demo lee todo lo de su rol, pero solo escribe en los endpoints de
ENDPOINTS_PERMITIDOS_DEMO. Cerrar sesión borra solo su cookie, y los topes
limitan cuántos lotes y fincas puede tener el productor demo.
"""

import itertools
from datetime import timedelta

import pytest
from bson import ObjectId
from flask import g, url_for

from aplicacion.catalogos import MAXIMO_FINCAS_DEMO, MAXIMO_LOTES_DEMO, ROL_CATADOR, ROL_PRODUCTOR
from aplicacion.navegacion import datos_del_armazon
from aplicacion.seguridad.decoradores import ENDPOINTS_PERMITIDOS_DEMO
from aplicacion.seguridad.limites import METODOS_DE_LECTURA
from aplicacion.servicios.usuarios import crear_usuario
from aplicacion.utilidades import fechas
from pruebas import datos_ejemplo
from pruebas.conftest import CONTRASENA_PRUEBA, crear_usuario_prueba, enviar, iniciar, nuevo_cliente, token_csrf

CORREO_PRODUCTOR_DEMO = "productor.demo@bitacora.example"
CORREO_CATADOR_DEMO = "catador.demo@bitacora.example"
CODIGO_DEMO = "demo_no_permitido"

# Escrituras sin sesión, o endpoints que no exigen sesión. Una ruta nueva que no
# esté aquí ni en la lista blanca de su rol tiene que responder 403 de demo.
ENDPOINTS_PUBLICOS = frozenset(
    {"autenticacion.iniciar_sesion", "demostracion.entrar", "salud.salud", "static"}
)

# Cada petición sale con su propia IP: así ningún límite por IP se cruza en las pruebas.
_ips = (f"10.77.{n // 250}.{n % 250 + 1}" for n in itertools.count())


def _ip():
    return next(_ips)


def _crear_productor_demo(bd):
    bd.productores.insert_one(datos_ejemplo.productor_aurelio())
    bd.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    return crear_usuario(
        bd, nombre="Productora demo", correo=CORREO_PRODUCTOR_DEMO, contrasena=CONTRASENA_PRUEBA,
        rol=ROL_PRODUCTOR, productor_id=datos_ejemplo.ID_PRODUCTOR_AURELIO, debe_cambiar=False, es_demo=True,
    )


def _crear_catador_demo(bd):
    return crear_usuario(
        bd, nombre="Catadora demo", correo=CORREO_CATADOR_DEMO, contrasena=CONTRASENA_PRUEBA,
        rol=ROL_CATADOR, debe_cambiar=False, es_demo=True,
    )


def _datos_lote():
    inicio = fechas.hoy_colombia() - timedelta(days=3)
    return {
        "finca_id": str(datos_ejemplo.ID_FINCA_LA_ESPERANZA), "variedad": "castillo", "proceso": "lavado",
        "fecha_inicio": inicio.isoformat(), "kg_cereza": 500, "porcentaje_madura": 90,
    }


FINCA_NUEVA = {
    "nombre": "El Mirador", "vereda": "Siberia", "municipio": "Cajibío",
    "altura_msnm": 1700, "hectareas_cafe": 1.5, "variedades": ["castillo"],
}


def _entrar(app, correo):
    cliente = nuevo_cliente(app, ip=_ip())
    assert iniciar(cliente, correo).status_code == 200
    return cliente


@pytest.fixture
def productor_demo(app, bd_limpia):
    """(cliente con sesión, _id del usuario) de un productor demo con la finca La Esperanza."""
    usuario_id = _crear_productor_demo(bd_limpia)
    return _entrar(app, CORREO_PRODUCTOR_DEMO), usuario_id


@pytest.fixture
def catador_demo(app, bd_limpia):
    usuario_id = _crear_catador_demo(bd_limpia)
    return _entrar(app, CORREO_CATADOR_DEMO), usuario_id


def _escrituras(app):
    """(endpoint, método, ruta) de cada regla con métodos que escriben, salvo las públicas."""
    with app.test_request_context():
        for regla in app.url_map.iter_rules():
            if regla.endpoint in ENDPOINTS_PUBLICOS:
                continue
            valores = {nombre: "beneficio" if nombre == "etapa" else str(ObjectId()) for nombre in regla.arguments}
            ruta = url_for(regla.endpoint, **valores)
            for metodo in sorted(regla.methods - set(METODOS_DE_LECTURA)):
                yield regla.endpoint, metodo, ruta


# ---------- Guardia sobre todas las rutas ----------


def test_hay_escrituras_que_revisar(app):
    # Si el recorrido no encontrara rutas, la prueba de abajo pasaría sin probar nada.
    endpoints = {endpoint for endpoint, _, _ in _escrituras(app)}
    assert {"lotes.crear", "catas.registrar", "usuarios.crear", "autenticacion.cambiar_contrasena"} <= endpoints


@pytest.mark.parametrize("rol", [ROL_PRODUCTOR, ROL_CATADOR])
def test_el_guardia_cubre_todas_las_escrituras(app, bd_limpia, rol):
    if rol == ROL_PRODUCTOR:
        _crear_productor_demo(bd_limpia)
        correo = CORREO_PRODUCTOR_DEMO
    else:
        _crear_catador_demo(bd_limpia)
        correo = CORREO_CATADOR_DEMO
    permitidos = ENDPOINTS_PERMITIDOS_DEMO[rol]
    cliente = _entrar(app, correo)
    token = token_csrf(cliente)
    revisadas = 0

    for endpoint, metodo, ruta in _escrituras(app):
        if endpoint == "autenticacion.cerrar_sesion":
            continue  # Cierra la sesión; tiene sus propias pruebas abajo.
        respuesta = enviar(cliente, ruta, {}, token=token, ip=_ip(), metodo=metodo)
        cuerpo = respuesta.get_json(silent=True) or {}
        if endpoint in permitidos:
            assert cuerpo.get("codigo") != CODIGO_DEMO, f"{metodo} {ruta} ({endpoint}) no debería bloquearse"
        else:
            assert respuesta.status_code == 403, f"{metodo} {ruta} ({endpoint}) respondió {respuesta.status_code}"
            assert cuerpo.get("codigo") == CODIGO_DEMO, f"{metodo} {ruta} ({endpoint}) no pasó por el guardia"
            assert cuerpo["error"] == "Esta acción no está disponible en la cuenta de demostración."
        revisadas += 1

    assert revisadas > len(permitidos)


def test_la_lista_blanca_solo_nombra_endpoints_que_existen(app):
    existentes = {regla.endpoint for regla in app.url_map.iter_rules()}
    for rol, endpoints in ENDPOINTS_PERMITIDOS_DEMO.items():
        assert endpoints <= existentes, f"{rol}: {endpoints - existentes}"


def test_la_lista_blanca_solo_tiene_escrituras_propias_del_rol():
    assert ENDPOINTS_PERMITIDOS_DEMO[ROL_PRODUCTOR] == {
        "autenticacion.cerrar_sesion", "fincas.crear", "fincas.editar",
        "lotes.crear", "lotes.eliminar", "lotes.registrar_etapa",
    }
    assert ENDPOINTS_PERMITIDOS_DEMO[ROL_CATADOR] == {"autenticacion.cerrar_sesion", "catas.registrar"}
    assert ENDPOINTS_PERMITIDOS_DEMO["administrador"] == {"autenticacion.cerrar_sesion"}


def test_las_lecturas_no_se_bloquean(productor_demo, catador_demo):
    cliente_p, _ = productor_demo
    cliente_c, _ = catador_demo
    for ruta in ("/api/lotes", "/api/fincas", "/api/panel", "/api/reportes", "/lotes", "/panel"):
        assert cliente_p.get(ruta).status_code == 200, ruta
    for ruta in ("/api/catas/pendientes", "/api/catas/realizadas", "/catas/pendientes", "/panel"):
        assert cliente_c.get(ruta).status_code == 200, ruta


def test_el_productor_demo_recorre_su_flujo(productor_demo, bd_limpia):
    cliente, _ = productor_demo
    creado = enviar(cliente, "/api/lotes", _datos_lote(), ip=_ip())
    assert creado.status_code == 201
    lote_id = creado.get_json()["lote"]["_id"]

    finca = enviar(cliente, "/api/fincas", FINCA_NUEVA, ip=_ip())
    assert finca.status_code == 201
    editada = {**FINCA_NUEVA, "vereda": "La Venta"}
    finca_id = finca.get_json()["finca"]["_id"]
    assert enviar(cliente, f"/api/fincas/{finca_id}", editada, ip=_ip(), metodo="PUT").status_code == 200

    etapa = enviar(cliente, f"/api/lotes/{lote_id}/etapas/beneficio", {"accion": "guardar"}, ip=_ip(), metodo="PUT")
    assert etapa.get_json().get("codigo") != CODIGO_DEMO

    assert enviar(cliente, f"/api/lotes/{lote_id}", ip=_ip(), metodo="DELETE").status_code == 204


def test_un_usuario_normal_no_pasa_por_el_guardia(cliente, admin, bd_limpia):
    respuesta = enviar(cliente, "/api/usuarios", {"nombre": "Persona nueva", "correo": "nueva@ejemplo.co", "rol": "catador"})
    assert respuesta.status_code == 201


# ---------- Cerrar sesión ----------


def test_cerrar_sesion_demo_no_expulsa_a_otros_visitantes(app, productor_demo, bd_limpia):
    cliente_a, usuario_id = productor_demo
    cliente_b = _entrar(app, CORREO_PRODUCTOR_DEMO)
    version = bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"]

    assert enviar(cliente_a, "/api/sesion/cerrar", ip=_ip()).status_code == 204

    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"] == version
    assert cliente_b.get("/api/panel").status_code == 200
    # Quien salió ya no tiene sesión.
    assert cliente_a.get("/api/panel").status_code == 401


def test_cerrar_sesion_normal_cierra_solo_la_actual(app, bd_limpia):
    # Fuera de la demo, «Cerrar sesión» borra solo el documento de esta sesión
    # (flujos.md, caso 12); las demás se cierran desde «Perfil».
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    cliente_a = nuevo_cliente(app, ip=_ip())
    cliente_b = nuevo_cliente(app, ip=_ip())
    iniciar(cliente_a, "catador@ejemplo.co")
    iniciar(cliente_b, "catador@ejemplo.co")

    assert enviar(cliente_a, "/api/sesion/cerrar").status_code == 204

    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"] == 0
    assert bd_limpia.sesiones.count_documents({"usuario_id": usuario_id}) == 1
    assert cliente_a.get("/api/panel").status_code == 401
    assert cliente_b.get("/api/panel").status_code == 200


# ---------- Cambiar contraseña ----------


def test_cambiar_contrasena_demo_responde_403_y_no_cambia_el_hash(catador_demo, bd_limpia):
    cliente, usuario_id = catador_demo
    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})
    nueva = "otra-contrasena-larga"

    respuesta = enviar(cliente, "/api/sesion/contrasena",
                       {"actual": CONTRASENA_PRUEBA, "nueva": nueva, "confirmacion": nueva}, ip=_ip())

    assert respuesta.status_code == 403
    assert respuesta.get_json()["codigo"] == CODIGO_DEMO
    despues = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert despues["hash_contrasena"] == antes["hash_contrasena"]
    assert despues["version_sesion"] == antes["version_sesion"]
    # La sesión sigue valiendo.
    assert cliente.get("/api/panel").status_code == 200


def test_la_pagina_de_contrasena_demo_muestra_el_aviso(catador_demo):
    cliente, _ = catador_demo
    pagina = cliente.get("/cambiar-contrasena")
    html = pagina.get_data(as_text=True)

    assert pagina.status_code == 200
    assert "no está disponible en la cuenta de demostración" in html
    assert 'id="form-contrasena"' not in html
    assert "cambiar_contrasena.js" not in html


def test_la_pagina_de_contrasena_normal_tiene_el_formulario(cliente, admin):
    html = cliente.get("/cambiar-contrasena").get_data(as_text=True)
    assert 'id="form-contrasena"' in html
    assert "cambiar_contrasena.js" in html


def test_el_armazon_recibe_es_demo(app):
    with app.test_request_context("/panel"):
        g.usuario = {"nombre": "Ana Ruiz", "rol": ROL_PRODUCTOR, "es_demo": True}
        assert datos_del_armazon()["usuario_armazon"]["es_demo"] is True
        g.usuario = {"nombre": "Ana Ruiz", "rol": ROL_PRODUCTOR}
        assert datos_del_armazon()["usuario_armazon"]["es_demo"] is False


# ---------- Topes ----------


def _finca(numero):
    return {
        **datos_ejemplo.finca_la_esperanza(),
        "_id": ObjectId(),
        "nombre": f"Finca {numero}",
    }


def _lote(numero):
    return {**datos_ejemplo.lote_0152_honey(), "_id": ObjectId(), "codigo": f"CAU-2020-{numero:04d}"}


def test_tope_de_fincas_demo(productor_demo, bd_limpia):
    cliente, _ = productor_demo
    bd_limpia.fincas.insert_many([_finca(n) for n in range(MAXIMO_FINCAS_DEMO - 1)])  # + La Esperanza
    assert bd_limpia.fincas.count_documents({}) == MAXIMO_FINCAS_DEMO

    respuesta = enviar(cliente, "/api/fincas", FINCA_NUEVA, ip=_ip())

    assert respuesta.status_code == 409
    assert respuesta.get_json()["codigo"] == "tope_demo_fincas"
    assert f"hasta {MAXIMO_FINCAS_DEMO} fincas" in respuesta.get_json()["error"]
    assert bd_limpia.fincas.count_documents({}) == MAXIMO_FINCAS_DEMO


def test_tope_de_lotes_demo(productor_demo, bd_limpia):
    cliente, _ = productor_demo
    bd_limpia.lotes.insert_many([_lote(n) for n in range(MAXIMO_LOTES_DEMO)])

    respuesta = enviar(cliente, "/api/lotes", _datos_lote(), ip=_ip())

    assert respuesta.status_code == 409
    assert respuesta.get_json()["codigo"] == "tope_demo_lotes"
    assert bd_limpia.lotes.count_documents({}) == MAXIMO_LOTES_DEMO
    # El código se asigna después del tope: no se gastó ningún número.
    assert bd_limpia.contadores.count_documents({}) == 0


def test_bajo_el_tope_el_productor_demo_registra(productor_demo, bd_limpia):
    cliente, _ = productor_demo
    bd_limpia.lotes.insert_many([_lote(n) for n in range(MAXIMO_LOTES_DEMO - 1)])
    assert enviar(cliente, "/api/lotes", _datos_lote(), ip=_ip()).status_code == 201


def test_un_productor_normal_no_tiene_tope(app, bd_limpia):
    crear_usuario_prueba(bd_limpia, "productor")
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    bd_limpia.lotes.insert_many([_lote(n) for n in range(MAXIMO_LOTES_DEMO)])
    cliente = nuevo_cliente(app, ip=_ip())
    iniciar(cliente, "productor@ejemplo.co")
    assert enviar(cliente, "/api/lotes", _datos_lote()).status_code == 201
