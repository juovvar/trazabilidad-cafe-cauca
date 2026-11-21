"""Health check /salud y ProxyFix."""

from flask import request

from aplicacion import crear_app
from aplicacion.configuracion import PROXIES_X_FOR
from pruebas.conftest import NOMBRE_BD_PRUEBAS, nuevo_cliente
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


# ---------- ProxyFix ----------


def test_en_produccion_proxyfix_ignora_la_ip_falsa_de_la_izquierda(bd_limpia):
    """ProxyFix confía solo en las PROXIES_X_FOR entradas de la derecha (las que agregan los
    proxies). La de más a la izquierda la inventa el cliente y debe ignorarse."""
    app = crear_app({"NOMBRE_BD": NOMBRE_BD_PRUEBAS, "TESTING": True, "ENTORNO": "produccion", "SECRET_KEY": "x" * 64})
    # Ruta solo de esta prueba: devuelve la IP que ve la app (la misma que usa el rate limit).
    app.add_url_rule("/prueba/ip", "prueba_ip", lambda: request.remote_addr)
    cliente = app.test_client()

    # Lo que llega a la app: la entrada falsa del cliente, su IP real (la agrega Cloudflare)
    # y una entrada por cada proxy restante.
    ip_real = "203.0.113.7"
    proxies_restantes = [f"198.51.100.{i}" for i in range(1, PROXIES_X_FOR)]
    assert PROXIES_X_FOR == 3
    for falsa in ("6.6.6.6", "7.7.7.7"):
        entradas = [falsa, ip_real, *proxies_restantes]
        respuesta = cliente.get(
            "/prueba/ip", base_url="https://localhost", headers={"X-Forwarded-For": ", ".join(entradas)}
        )
        assert respuesta.get_data(as_text=True) == ip_real
    app.extensions["mongo"].close()
