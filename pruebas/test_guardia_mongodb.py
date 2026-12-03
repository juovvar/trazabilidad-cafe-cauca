"""Guardia de conftest.py: las pruebas solo corren contra un MongoDB local.

Sin base de datos: la guardia es una función pura sobre el texto de la URI.
"""

import pytest

from pruebas.conftest import motivo_uri_no_local, pytest_configure

URIS_LOCALES = [
    "mongodb://localhost",
    "mongodb://localhost:27017",
    "mongodb://127.0.0.1:27017/bitacora",
    "mongodb://[::1]:27017",
    "mongodb://[::1]",
    "mongodb://usuario:clave@localhost:27017/?authSource=admin",
    "mongodb://localhost:27017/?replicaSet=rs0&directConnection=true",
    "mongodb://localhost:27017,127.0.0.1:27018/?replicaSet=rs0",
    "  mongodb://localhost:27017  ",
]

URIS_REMOTAS = [
    "mongodb+srv://usuario:clave@cluster0.abc12.mongodb.net/",
    "MONGODB+SRV://usuario:clave@cluster0.abc12.mongodb.net/",
    "mongodb://usuario:clave@servidor.ejemplo.com:27017",
    "mongodb://10.0.0.5:27017",
    "mongodb://localhost:27017,remoto.ejemplo.com:27017/?replicaSet=rs0",
    "mongodb://mongo:27017",  # Nombre de servicio de Docker Compose: todavía no se acepta.
]

URIS_MAL_FORMADAS = [
    "",
    "localhost:27017",
    "http://localhost",
    "mongodb://",
    "mongodb://localhost:puerto",
    "MONGODB://LOCALHOST",  # pymongo exige el esquema en minúsculas.
    "mongodb://usuario:clave@localhost:27017,remoto:1/?directConnection=true",
]


@pytest.mark.parametrize("uri", URIS_LOCALES)
def test_acepta_uris_locales(uri):
    assert motivo_uri_no_local(uri) is None


@pytest.mark.parametrize("uri", URIS_REMOTAS + URIS_MAL_FORMADAS)
def test_rechaza_uris_remotas_o_mal_formadas(uri):
    assert motivo_uri_no_local(uri)


def test_srv_no_resuelve_dns(monkeypatch):
    def prohibido(*_args, **_kwargs):
        raise AssertionError("no debe analizar una URI mongodb+srv")

    monkeypatch.setattr("pruebas.conftest.parse_uri", prohibido)
    assert "mongodb+srv" in motivo_uri_no_local("mongodb+srv://u:p@cluster0.abc12.mongodb.net/")


@pytest.mark.parametrize("uri", URIS_REMOTAS + URIS_MAL_FORMADAS[1:])
def test_el_motivo_no_muestra_la_uri(uri):
    motivo = motivo_uri_no_local(uri)
    for pedazo in ("usuario", "clave", "cluster0", "ejemplo.com", "10.0.0.5", "mongo:27017", "puerto", "otro:1"):
        assert pedazo not in motivo


def test_el_hook_detiene_la_sesion_sin_mostrar_la_uri(monkeypatch):
    uri = "mongodb+srv://usuario:clave@cluster0.abc12.mongodb.net/"
    monkeypatch.setenv("MONGODB_URI", uri)  # load_dotenv no la pisa.
    with pytest.raises(pytest.UsageError) as error:
        pytest_configure(None)
    mensaje = str(error.value)
    assert "mongodb+srv" in mensaje and "localhost" in mensaje
    for pedazo in ("usuario", "clave", "cluster0"):
        assert pedazo not in mensaje


def test_el_hook_deja_pasar_una_uri_local(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost:27017")
    assert pytest_configure(None) is None
