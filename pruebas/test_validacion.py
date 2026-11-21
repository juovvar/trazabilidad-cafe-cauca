"""Lista blanca, rechazo de claves peligrosas, tipos y serialización."""

from datetime import date, datetime, timezone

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


# ---------- Listas y decimales ----------

ESQUEMA_LISTA = {"variedades": Campo(list, minimo=1, maximo=3, opciones=("a", "b", "c", "d"))}


def test_lista_valida():
    assert validar({"variedades": ["a", "c"]}, ESQUEMA_LISTA) == {"variedades": ["a", "c"]}


@pytest.mark.parametrize(
    "valor",
    [[], "a", ["a", "a"], ["a", "b", "c", "d"], ["z"], [1], [{"x": 1}], None],
    ids=["vacia", "texto", "repetida", "demasiados", "fuera del catalogo", "numero", "objeto", "ausente"],
)
def test_lista_invalida(valor):
    datos = {} if valor is None else {"variedades": valor}
    with pytest.raises(ErrorValidacion) as error:
        validar(datos, ESQUEMA_LISTA)
    assert "variedades" in error.value.campos


ESQUEMA_DECIMALES = {"ha": Campo(float, minimo=0, maximo=100, decimales=2)}


@pytest.mark.parametrize("valor", [1.15, 0.07, 2.35, 50, 50.0, 0.1, 49.99, 3])
def test_decimales_permitidos(valor):
    assert validar({"ha": valor}, ESQUEMA_DECIMALES) == {"ha": float(valor)}


@pytest.mark.parametrize("valor", [1.234, 0.001, 2.355, 1e-05])
def test_demasiados_decimales(valor):
    with pytest.raises(ErrorValidacion) as error:
        validar({"ha": valor}, ESQUEMA_DECIMALES)
    assert error.value.campos == {"ha": "Puede tener como máximo 2 decimales."}


# ---------- Fechas y mínimo exclusivo (paso 4c) ----------

ESQUEMA_FECHA = {"dia": Campo(date), "fin": Campo(date, obligatorio=False)}


def test_fecha_valida_se_convierte_a_date():
    assert validar({"dia": "2026-11-18"}, ESQUEMA_FECHA) == {"dia": date(2026, 11, 18)}


@pytest.mark.parametrize(
    "valor, mensaje",
    [
        ("2026-02-30", "La fecha no existe."),
        ("18/11/2026", "Escribe la fecha como AAAA-MM-DD."),
        ("2026-11-18T00:00", "Escribe la fecha como AAAA-MM-DD."),
        ("2026-11-18\n", "Escribe la fecha como AAAA-MM-DD."),
        ("20261118", "Escribe la fecha como AAAA-MM-DD."),
        (20261118, "Escribe la fecha como AAAA-MM-DD."),
        ({"$gt": ""}, None),
    ],
)
def test_fecha_invalida_se_rechaza(valor, mensaje):
    with pytest.raises(ErrorValidacion) as error:
        validar({"dia": valor}, ESQUEMA_FECHA)
    if mensaje:
        assert error.value.campos["dia"] == mensaje


def test_fecha_opcional_puede_faltar():
    assert validar({"dia": "2026-11-18", "fin": ""}, ESQUEMA_FECHA) == {"dia": date(2026, 11, 18)}


ESQUEMA_KILOS = {"kg": Campo(float, mayor_que=0, maximo=100000, decimales=2)}


@pytest.mark.parametrize("valor", [0, 0.0, -1, -0.01])
def test_mayor_que_excluye_el_limite(valor):
    with pytest.raises(ErrorValidacion) as error:
        validar({"kg": valor}, ESQUEMA_KILOS)
    assert error.value.campos["kg"] == "Debe ser mayor que 0."


@pytest.mark.parametrize("valor", [0.01, 1, 860, 100000])
def test_mayor_que_acepta_lo_que_supera_el_limite(valor):
    assert validar({"kg": valor}, ESQUEMA_KILOS) == {"kg": float(valor)}
