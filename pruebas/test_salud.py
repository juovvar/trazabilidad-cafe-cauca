"""Health check /salud y diagnóstico temporal de ProxyFix."""

import time

import pytest

from aplicacion import crear_app
from aplicacion.configuracion import PROXIES_X_FOR
from pruebas.conftest import NOMBRE_BD_PRUEBAS, crear_usuario_prueba, iniciar, nuevo_cliente
from pruebas.test_seguridad import CSP_ESPERADA


# ---------- /salud ----------


def test_salud_responde_ok_sin_sesion(cliente):
    respuesta = cliente.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"estado": "ok"}
    # No crea ni toca la sesión.
    assert "Set-Cookie" not in respuesta.headers


def test_salud_tiene_las_cabeceras_de_seguridad(cliente):
    cabeceras = cliente.get("/salud").headers
    assert cabeceras["Content-Security-Policy"] == CSP_ESPERADA
    assert cabeceras["X-Content-Type-Options"] == "nosniff"
    assert cabeceras["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert cabeceras["Cross-Origin-Opener-Policy"] == "same-origin"
    assert cabeceras["Cache-Control"] == "no-store"


def test_salud_esta_exenta_del_rate_limit(cliente):
    # El límite por defecto es 100 por minuto.
    for _ in range(110):
        assert cliente.get("/salud").status_code == 200
    assert "X-RateLimit-Limit" not in cliente.get("/salud").headers


def test_salud_no_consulta_la_base(app):
    class BaseQueFalla:
        def __getattr__(self, nombre):
            raise AssertionError("/salud no debe consultar la base")

        __getitem__ = __getattr__

    app.extensions["bd"] = BaseQueFalla()
    assert nuevo_cliente(app).get("/salud").status_code == 200


# ---------- Diagnóstico de ProxyFix (TEMPORAL: se borra junto con rutas/diagnostico.py) ----------

RUTA_DIAGNOSTICO = "/api/diagnostico/proxy"


def crear_app_diagnostico(**extra):
    return crear_app({"NOMBRE_BD": NOMBRE_BD_PRUEBAS, "TESTING": True, "DIAGNOSTICO_PROXY": True, **extra})


@pytest.fixture
def app_diagnostico(bd_limpia):
    aplicacion = crear_app_diagnostico()
    yield aplicacion
    aplicacion.extensions["mongo"].close()


def test_sin_la_variable_el_diagnostico_no_existe(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, rol="administrador")
    iniciar(cliente, "administrador@ejemplo.co")
    assert cliente.get(RUTA_DIAGNOSTICO).status_code == 404


def test_diagnostico_sin_sesion_responde_401(app_diagnostico):
    assert nuevo_cliente(app_diagnostico).get(RUTA_DIAGNOSTICO).status_code == 401


@pytest.mark.parametrize("rol", ["productor", "catador"])
def test_diagnostico_solo_para_administrador(app_diagnostico, bd_limpia, rol):
    crear_usuario_prueba(bd_limpia, rol=rol)
    cliente = nuevo_cliente(app_diagnostico)
    iniciar(cliente, f"{rol}@ejemplo.co")
    assert cliente.get(RUTA_DIAGNOSTICO).status_code == 403


def test_diagnostico_muestra_entradas_e_ip(app_diagnostico, bd_limpia):
    crear_usuario_prueba(bd_limpia, rol="administrador")
    cliente = nuevo_cliente(app_diagnostico)
    iniciar(cliente, "administrador@ejemplo.co")
    respuesta = cliente.get(RUTA_DIAGNOSTICO, headers={"X-Forwarded-For": "1.1.1.1, 2.2.2.2"})
    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert datos["entradas_x_forwarded_for"] == 2
    assert datos["x_forwarded_for"] == ["1.1.1.1", "2.2.2.2"]
    # En desarrollo no hay ProxyFix: la app toma la IP de la conexión.
    assert datos["ip_que_toma_la_app"] == "10.0.0.1"
    assert datos["coincide_con_cf_connecting_ip"] is None


def test_en_produccion_proxyfix_toma_la_entrada_que_agrega_el_proxy(bd_limpia):
    """ProxyFix confía solo en las PROXIES_X_FOR entradas de la derecha (las que agregan los
    proxies). La de más a la izquierda la inventa el cliente y debe ignorarse."""
    # Lo que llega a la app: la entrada falsa del cliente, su IP real (la agrega Cloudflare)
    # y una entrada por cada proxy restante.
    ip_real = "203.0.113.7"
    proxies_restantes = [f"198.51.100.{i}" for i in range(1, PROXIES_X_FOR)]
    entradas = ["6.6.6.6", ip_real, *proxies_restantes]
    app = crear_app_diagnostico(ENTORNO="produccion", SECRET_KEY="x" * 64)
    usuario_id = crear_usuario_prueba(bd_limpia, rol="administrador")
    # La cookie es Secure en producción: el cliente de pruebas debe usar https.
    cliente = app.test_client()
    with cliente.session_transaction(base_url="https://localhost") as sesion:
        sesion.update(usuario_id=str(usuario_id), rol="administrador", version_sesion=0, inicio=time.time())

    respuesta = cliente.get(
        RUTA_DIAGNOSTICO,
        base_url="https://localhost",
        headers={"X-Forwarded-For": ", ".join(entradas), "CF-Connecting-IP": ip_real},
    )
    assert respuesta.status_code == 200
    datos = respuesta.get_json()
    assert datos["x_for_configurado"] == PROXIES_X_FOR == 3
    assert datos["entradas_x_forwarded_for"] == PROXIES_X_FOR + 1
    assert datos["ip_que_toma_la_app"] == ip_real
    assert datos["coincide_con_cf_connecting_ip"] is True
    app.extensions["mongo"].close()
