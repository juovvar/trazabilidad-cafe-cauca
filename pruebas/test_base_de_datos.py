"""Pruebas de los validadores $jsonSchema y los índices contra MongoDB real.

Corresponden a la sección 6.6 de documentacion/modelo_de_datos.md.
"""

import json

import pytest
from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, WriteError

from aplicacion.esquemas import VALIDADORES, preparar_base
from herramientas.crear_colecciones import (
    ARCHIVO_INDICES,
    CARPETA_VALIDADORES,
    texto_indices_js,
)
from pruebas import datos_ejemplo as ej

FALLA_VALIDACION = 121  # DocumentValidationFailure
CLAVE_DUPLICADA = 11000


# ---------- Documentos válidos ----------

VALIDOS = [
    ("productor", "productores", ej.productor_aurelio),
    ("usuario productor", "usuarios", ej.usuario_productor),
    ("usuario catador", "usuarios", ej.usuario_catador),
    ("usuario de demostración", "usuarios", lambda: {**ej.usuario_catador(), "es_demo": True}),
    ("usuario con es_demo false", "usuarios", lambda: {**ej.usuario_productor(), "es_demo": False}),
    ("finca", "fincas", ej.finca_la_esperanza),
    ("lote 0147 en venta", "lotes", ej.lote_0147_en_venta),
    ("lote 0147 vendido", "lotes", ej.lote_0147_vendido),
    ("lote 0152 honey, secado en curso", "lotes", ej.lote_0152_honey),
    ("lote 0158 natural", "lotes", ej.lote_0158_natural),
]


@pytest.mark.parametrize("coleccion, crear", [v[1:] for v in VALIDOS], ids=[v[0] for v in VALIDOS])
def test_documento_valido_se_acepta(bd_limpia, coleccion, crear):
    documento = crear()
    bd_limpia[coleccion].insert_one(documento)
    assert bd_limpia[coleccion].count_documents({"_id": documento["_id"]}) == 1


# ---------- Documentos inválidos ----------


def _modificado(crear, cambio):
    """Devuelve una función que crea el documento válido y le aplica el cambio."""

    def construir():
        documento = crear()
        cambio(documento)
        return documento

    return construir


def _venta_con_kilos(kg):
    def cambio(lote):
        lote["etapas"]["venta"]["kg_vendidos"] = kg
        lote["etapas"]["venta"]["total"] = round(kg * lote["etapas"]["venta"]["precio_kg"])

    return cambio


INVALIDOS = [
    # Tabla 6.6
    (
        "lavado con tipo_honey",
        "lotes",
        _modificado(ej.lote_0147_en_venta, lambda l: l["etapas"]["beneficio"].update(tipo_honey="rojo")),
    ),
    (
        "natural con horas_fermentacion",
        "lotes",
        _modificado(ej.lote_0158_natural, lambda l: l["etapas"]["beneficio"].update(horas_fermentacion=18)),
    ),
    (
        "secado sin beneficio",
        "lotes",
        _modificado(ej.lote_0152_honey, lambda l: l["etapas"].pop("beneficio")),
    ),
    (
        "secado completado con humedad 13,4",
        "lotes",
        _modificado(ej.lote_0147_en_venta, lambda l: l["etapas"]["secado"].update(humedad_final=13.4)),
    ),
    (
        "venta de 300 kg con 248 disponibles",
        "lotes",
        _modificado(ej.lote_0147_vendido, _venta_con_kilos(300.0)),
    ),
    (
        "codigo con formato incorrecto",
        "lotes",
        _modificado(ej.lote_0147_en_venta, lambda l: l.update(codigo="CAU-26-147")),
    ),
    (
        "puntaje de cata 101",
        "lotes",
        _modificado(ej.lote_0147_en_venta, lambda l: l["cata"].update(puntaje=101)),
    ),
    (
        "catador con productor_id",
        "usuarios",
        _modificado(ej.usuario_catador, lambda u: u.update(productor_id=ej.ID_PRODUCTOR_AURELIO)),
    ),
    (
        "usuario sin version_sesion",
        "usuarios",
        _modificado(ej.usuario_productor, lambda u: u.pop("version_sesion")),
    ),
    (
        "version_sesion negativa",
        "usuarios",
        _modificado(ej.usuario_catador, lambda u: u.update(version_sesion=-1)),
    ),
    (
        "es_demo como texto",
        "usuarios",
        _modificado(ej.usuario_catador, lambda u: u.update(es_demo="true")),
    ),
    (
        "es_demo como número",
        "usuarios",
        _modificado(ej.usuario_catador, lambda u: u.update(es_demo=1)),
    ),
    (
        "es_demo nulo",
        "usuarios",
        _modificado(ej.usuario_catador, lambda u: u.update(es_demo=None)),
    ),
    # Campos que el modelo no define
    (
        "campo extra en la raíz",
        "usuarios",
        _modificado(ej.usuario_productor, lambda u: u.update(es_admin=True)),
    ),
    (
        "campo extra dentro del secado",
        "lotes",
        _modificado(ej.lote_0147_en_venta, lambda l: l["etapas"]["secado"].update(notas_extra="x")),
    ),
    # Kilos en 0 (deben ser mayores que 0)
    (
        "kg_cereza en 0",
        "lotes",
        _modificado(ej.lote_0147_en_venta, lambda l: l["etapas"]["cosecha"].update(kg_cereza=0.0)),
    ),
    (
        "kg_pergamino_humedo en 0",
        "lotes",
        _modificado(ej.lote_0147_en_venta, lambda l: l["etapas"]["beneficio"].update(kg_pergamino_humedo=0.0)),
    ),
    (
        "kg_pergamino_seco en 0",
        "lotes",
        _modificado(ej.lote_0152_honey, lambda l: l["etapas"]["secado"].update(kg_pergamino_seco=0.0)),
    ),
    (
        "kg_vendidos en 0",
        "lotes",
        _modificado(ej.lote_0147_vendido, _venta_con_kilos(0.0)),
    ),
]


@pytest.mark.parametrize("coleccion, crear", [c[1:] for c in INVALIDOS], ids=[c[0] for c in INVALIDOS])
def test_documento_invalido_se_rechaza(bd_limpia, coleccion, crear):
    with pytest.raises(WriteError) as error:
        bd_limpia[coleccion].insert_one(crear())
    assert error.value.code == FALLA_VALIDACION


# ---------- Índices únicos ----------


def _con_id_nuevo(documento, **cambios):
    documento["_id"] = ObjectId()
    documento.update(cambios)
    return documento


def test_correo_repetido(bd_limpia):
    bd_limpia.usuarios.insert_one(ej.usuario_catador())
    with pytest.raises(DuplicateKeyError) as error:
        bd_limpia.usuarios.insert_one(_con_id_nuevo(ej.usuario_catador(), nombre="Otra Persona"))
    assert error.value.code == CLAVE_DUPLICADA


def test_codigo_de_lote_repetido(bd_limpia):
    bd_limpia.lotes.insert_one(ej.lote_0147_en_venta())
    with pytest.raises(DuplicateKeyError) as error:
        bd_limpia.lotes.insert_one(_con_id_nuevo(ej.lote_0147_en_venta()))
    assert error.value.code == CLAVE_DUPLICADA


def test_un_productor_solo_tiene_una_cuenta(bd_limpia):
    bd_limpia.usuarios.insert_one(ej.usuario_productor())
    otra_cuenta = _con_id_nuevo(ej.usuario_productor(), correo="aurelio.otro@ejemplo.co")
    with pytest.raises(DuplicateKeyError) as error:
        bd_limpia.usuarios.insert_one(otra_cuenta)
    assert error.value.code == CLAVE_DUPLICADA


def test_varios_usuarios_sin_productor_no_chocan(bd_limpia):
    """El índice de productor_id es parcial: no aplica a quien no tiene el campo."""
    bd_limpia.usuarios.insert_one(ej.usuario_catador())
    bd_limpia.usuarios.insert_one(_con_id_nuevo(ej.usuario_catador(), correo="otro.catador@ejemplo.co"))
    assert bd_limpia.usuarios.count_documents({"rol": "catador"}) == 2


# ---------- Contador del código de lote ----------


def test_contador_da_numeros_distintos(bd_limpia):
    valores = []
    for _ in range(2):
        contador = bd_limpia.contadores.find_one_and_update(
            {"_id": "lotes-2026"},
            {"$inc": {"valor": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        valores.append(contador["valor"])
    assert valores == [1, 2]


# ---------- Control del reinicio de la demo ----------


@pytest.mark.parametrize(
    "documento",
    [
        {"_id": "reinicio", "en_curso": False},
        {"_id": "reinicio", "en_curso": True, "en_curso_desde": ej.utc(2026, 11, 20, 15)},
        {"_id": "reinicio", "en_curso": False, "ultimo_reinicio": ej.utc(2026, 11, 20, 15)},
    ],
)
def test_control_demo_valido_se_acepta(bd_limpia, documento):
    bd_limpia.control_demo.insert_one(documento)
    assert bd_limpia.control_demo.count_documents({}) == 1


@pytest.mark.parametrize(
    "documento",
    [
        {"_id": "otro", "en_curso": False},
        {"_id": "reinicio"},
        {"_id": "reinicio", "en_curso": "no"},
        {"_id": "reinicio", "en_curso": False, "ultimo_reinicio": "2026-11-20"},
        {"_id": "reinicio", "en_curso": False, "extra": 1},
    ],
    ids=["otro_id", "sin_en_curso", "en_curso_texto", "fecha_texto", "campo_extra"],
)
def test_control_demo_invalido_se_rechaza(bd_limpia, documento):
    with pytest.raises(WriteError) as error:
        bd_limpia.control_demo.insert_one(documento)
    assert error.value.code == FALLA_VALIDACION


# ---------- Script idempotente y archivos exportados ----------


def test_preparar_base_es_idempotente(bd):
    resumen = preparar_base(bd)
    acciones = [accion for _, accion in resumen["colecciones"]]
    acciones += [accion for _, _, accion in resumen["indices"]]
    assert set(acciones) == {"sin cambios"}


@pytest.mark.parametrize("nombre", list(VALIDADORES))
def test_validador_exportado_al_dia(nombre):
    ruta = CARPETA_VALIDADORES / f"{nombre}.json"
    assert ruta.exists(), "Corre: python -m herramientas.crear_colecciones --solo-exportar"
    assert json.loads(ruta.read_text(encoding="utf-8")) == VALIDADORES[nombre]


def test_indices_exportados_al_dia():
    assert ARCHIVO_INDICES.read_text(encoding="utf-8") == texto_indices_js()


# ---------- Nombre de finca único sin distinguir mayúsculas ni tildes ----------


def test_indice_de_fincas_usa_collation_espanola(bd):
    indice = bd.fincas.index_information()["fincas_productor_nombre_unico"]
    assert indice["unique"] is True
    assert indice["collation"]["locale"] == "es"
    assert indice["collation"]["strength"] == 1


def test_nombres_de_finca_que_solo_difieren_en_mayusculas_o_tildes_chocan(bd_limpia):
    bd_limpia.fincas.insert_one(ej.finca_la_esperanza())
    for nombre in ("la esperanza", "LA ESPERANZÁ"):
        with pytest.raises(DuplicateKeyError):
            bd_limpia.fincas.insert_one(_con_id_nuevo(ej.finca_la_esperanza(), nombre=nombre))


def test_la_enie_es_otra_letra(bd_limpia):
    bd_limpia.fincas.insert_one(_con_id_nuevo(ej.finca_la_esperanza(), nombre="Peña"))
    bd_limpia.fincas.insert_one(_con_id_nuevo(ej.finca_la_esperanza(), nombre="Pena"))
    assert bd_limpia.fincas.count_documents({}) == 2


def test_preparar_base_recrea_el_indice_viejo_sin_collation(bd):
    bd.fincas.drop_index("fincas_productor_nombre_unico")
    bd.fincas.create_index([("productor_id", 1), ("nombre", 1)], name="fincas_productor_nombre_unico", unique=True)

    acciones = {nombre: accion for _, nombre, accion in preparar_base(bd)["indices"]}
    assert acciones["fincas_productor_nombre_unico"] == "recreado"
    acciones = {nombre: accion for _, nombre, accion in preparar_base(bd)["indices"]}
    assert acciones["fincas_productor_nombre_unico"] == "sin cambios"
    assert bd.fincas.index_information()["fincas_productor_nombre_unico"]["collation"]["strength"] == 1
