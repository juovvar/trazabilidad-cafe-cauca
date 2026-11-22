"""Health check /salud y ProxyFix."""

import logging
import time

from flask import request
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError

from aplicacion import crear_app, extensiones
from aplicacion.configuracion import PROXIES_X_FOR
from aplicacion.rutas.salud import TIEMPO_PING_S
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


class _BaseEspia:
    """Reemplaza la base: registra los comandos y, si se indica, lanza un error."""

    def __init__(self, error=None):
        self.comandos = []
        self.error = error

    def command(self, nombre, *args, **kwargs):
        self.comandos.append(nombre)
        if self.error:
            raise self.error
        return {"ok": 1.0}


# Lo que diría PyMongo con la topología vieja de Atlas: hosts, puertos y el nombre de la base.
DETALLE_INTERNO = (
    "ac-abc123-shard-00-00.xyz9q.mongodb.net:27017: timed out, "
    f"No replica set members found yet, Timeout: 5.0s, Topology Description: <{NOMBRE_BD_PRUEBAS}>"
)
FRAGMENTOS_PROHIBIDOS = (
    "mongodb.net",
    "27017",
    "shard",
    "replica",
    "Timeout",
    "Topology",
    "ServerSelection",
    NOMBRE_BD_PRUEBAS,
    "bitacora",
)


def test_salud_hace_ping_a_la_base(app, monkeypatch):
    espia = _BaseEspia()
    monkeypatch.setitem(app.extensions, "bd", espia)
    respuesta = nuevo_cliente(app).get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"estado": "ok"}
    assert espia.comandos == ["ping"]


def test_salud_responde_503_generico_si_el_ping_falla(app, monkeypatch, caplog):
    monkeypatch.setitem(app.extensions, "bd", _BaseEspia(ServerSelectionTimeoutError(DETALLE_INTERNO)))
    with caplog.at_level(logging.ERROR, logger=app.logger.name):
        respuesta = nuevo_cliente(app).get("/salud")

    assert respuesta.status_code == 503
    assert respuesta.get_json() == {"estado": "no_disponible"}
    cuerpo = respuesta.get_data(as_text=True)
    for fragmento in FRAGMENTOS_PROHIBIDOS:
        assert fragmento.lower() not in cuerpo.lower(), fragmento
    # Sin sesión y con las cabeceras de seguridad, igual que el 200.
    assert "Set-Cookie" not in respuesta.headers
    assert respuesta.headers["Content-Security-Policy"] == CSP_ESPERADA
    assert respuesta.headers["Cache-Control"] == "no-store"
    # El detalle queda solo en el log del servidor.
    assert "No replica set members found yet" in caplog.text


def test_salud_503_tampoco_cuenta_para_el_rate_limit(app, monkeypatch):
    monkeypatch.setitem(app.extensions, "bd", _BaseEspia(ServerSelectionTimeoutError(DETALLE_INTERNO)))
    cliente = nuevo_cliente(app)
    for _ in range(110):
        assert cliente.get("/salud").status_code == 503
    assert "X-RateLimit-Limit" not in cliente.get("/salud").headers


def test_salud_no_se_queda_colgada_si_mongodb_no_responde(app, monkeypatch):
    """Con un servidor inalcanzable y un cliente con 30 s de espera, el ping corta a los ~2 s."""
    inalcanzable = MongoClient("mongodb://127.0.0.1:9/", serverSelectionTimeoutMS=30000, connectTimeoutMS=30000)
    try:
        monkeypatch.setitem(app.extensions, "bd", inalcanzable[NOMBRE_BD_PRUEBAS])
        inicio = time.monotonic()
        respuesta = nuevo_cliente(app).get("/salud")
        duracion = time.monotonic() - inicio
    finally:
        inalcanzable.close()
    assert respuesta.status_code == 503
    assert respuesta.get_json() == {"estado": "no_disponible"}
    assert duracion < TIEMPO_PING_S + 2


def test_salud_no_crea_un_cliente_nuevo_en_cada_chequeo(app, monkeypatch):
    def no_crear(*args, **kwargs):
        raise AssertionError("/salud no debe crear un MongoClient")

    monkeypatch.setattr(extensiones, "MongoClient", no_crear)
    cliente_mongo = app.extensions["mongo"]
    cliente = nuevo_cliente(app)
    for _ in range(5):
        assert cliente.get("/salud").status_code == 200
    assert app.extensions["mongo"] is cliente_mongo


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
