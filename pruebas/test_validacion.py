"""Lista blanca, rechazo de claves peligrosas, tipos y serialización."""

from datetime import datetime, timezone

import pytest
from bson import ObjectId

from aplicacion.seguridad.validacion import (
    Campo,
    ErrorValidacion,
    a_object_id,
    rechazar_claves_peligrosas,
    validar,
)
from aplicacion.utilidades.serializacion import a_json
from pruebas.conftest import enviar, iniciar

ESQUEMA = {
    "nombre": Campo(str, minimo=3, maximo=10),
    "kilos": Campo(float, minimo=0, maximo=100),
    "lavadas": Campo(int, obligatorio=False, minimo=1, maximo=5),
    "proceso": Campo(str, opciones=("lavado", "honey", "natural")),
    "activo": Campo(bool, obligatorio=False),
}

VALIDOS = {"nombre": "  Lote  ", "kilos": 50, "proceso": "honey"}


def test_datos_validos_se_convierten():
    assert validar(VALIDOS, ESQUEMA) == {"nombre": "Lote", "kilos": 50.0, "proceso": "honey"}
    assert isinstance(validar(VALIDOS, ESQUEMA)["kilos"], float)


@pytest.mark.parametrize(
    "datos",
    [
        {"$where": "1"},
        {"nombre.x": "a"},
        {"filtro": {"$ne": None}},
        {"lista": [{"ok": 1}, {"$gt": 0}]},
    ],
    ids=["dolar en la raiz", "punto", "operador anidado", "operador en lista"],
)
def test_claves_peligrosas_se_rechazan(datos):
    with pytest.raises(ErrorValidacion):
        rechazar_claves_peligrosas(datos)
    with pytest.raises(ErrorValidacion):
        validar({**VALIDOS, **datos}, ESQUEMA)


def test_campo_de_mas_se_rechaza():
    with pytest.raises(ErrorValidacion) as error:
        validar({**VALIDOS, "es_admin": True}, ESQUEMA)
    assert error.value.campos == {"es_admin": "Campo no permitido."}


@pytest.mark.parametrize(
    "cambio, campo",
    [
        ({"nombre": {"texto": "Lote"}}, "nombre"),
        ({"nombre": 123}, "nombre"),
        ({"kilos": True}, "kilos"),
        ({"kilos": "50"}, "kilos"),
        ({"kilos": float("nan")}, "kilos"),
        ({"lavadas": True}, "lavadas"),
        ({"lavadas": 2.5}, "lavadas"),
        ({"activo": "si"}, "activo"),
        ({"proceso": "otro"}, "proceso"),
        ({"nombre": "ab"}, "nombre"),
        ({"nombre": "x" * 11}, "nombre"),
        ({"kilos": 101}, "kilos"),
        ({"lavadas": 0}, "lavadas"),
        ({"nombre": "   "}, "nombre"),
    ],
)
def test_tipos_y_rangos(cambio, campo):
    with pytest.raises(ErrorValidacion) as error:
        validar({**VALIDOS, **cambio}, ESQUEMA)
    assert campo in error.value.campos


def test_campo_obligatorio_faltante():
    with pytest.raises(ErrorValidacion) as error:
        validar({"nombre": "Lote", "proceso": "lavado"}, ESQUEMA)
    assert error.value.campos == {"kilos": "Este campo es obligatorio."}


def test_el_cuerpo_debe_ser_un_objeto():
    with pytest.raises(ErrorValidacion):
        validar([1, 2], ESQUEMA)


def test_profundidad_maxima():
    anidado = {}
    actual = anidado
    for _ in range(20):
        actual["a"] = {}
        actual = actual["a"]
    with pytest.raises(ErrorValidacion):
        rechazar_claves_peligrosas(anidado)


def test_object_id():
    identificador = ObjectId()
    assert a_object_id(str(identificador)) == identificador
    for invalido in ("123", "", None, {"$ne": None}, "z" * 24):
        with pytest.raises(ErrorValidacion):
            a_object_id(invalido)


def test_serializacion_de_tipos_de_mongo():
    identificador = ObjectId()
    fecha = datetime(2026, 11, 20, 14, 30, tzinfo=timezone.utc)
    assert a_json({"_id": identificador, "fechas": [fecha]}) == {
        "_id": str(identificador),
        "fechas": ["2026-11-20T14:30:00Z"],
    }


# ---------- Inyección NoSQL contra la ruta real ----------


@pytest.mark.parametrize(
    "datos",
    [
        {"correo": {"$ne": None}, "contrasena": "x"},
        {"correo": "a@ejemplo.co", "contrasena": {"$gt": ""}},
        {"correo": "a@ejemplo.co", "contrasena": "x", "rol": "administrador"},
    ],
    ids=["operador en correo", "operador en contrasena", "campo de mas"],
)
def test_login_rechaza_inyeccion(cliente, datos):
    respuesta = enviar(cliente, "/api/sesion/iniciar", datos)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "validacion"


def test_login_con_cuerpo_que_no_es_objeto(cliente):
    assert enviar(cliente, "/api/sesion/iniciar", ["a", "b"]).status_code == 400
    assert iniciar(cliente, "", "").status_code == 400
