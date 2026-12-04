"""Transacciones al activar o desactivar un productor y su usuario (modelo de datos, sección 5.5).

Los fallos se simulan con monkeypatch sobre `Collection.update_one`: la segunda
escritura de la transacción falla y se comprueba que la primera se revirtió.
El servidor sin replica set también se simula (código 20 de MongoDB), así que
no hace falta levantar otro MongoDB standalone.
"""

import logging

import pytest
from pymongo.collection import Collection
from pymongo.errors import OperationFailure

from aplicacion.servicios import productores, usuarios
from aplicacion.utilidades.transacciones import (
    CODIGO_SIN_REPLICA_SET,
    MENSAJE_SIN_TRANSACCIONES,
)
from pruebas.conftest import crear_cuenta_de_productor, crear_productor_prueba, enviar

UPDATE_ONE_ORIGINAL = Collection.update_one


def _fallar_en(monkeypatch, coleccion, error=None, veces=None):
    """Hace fallar `update_one` sobre `coleccion` (las primeras `veces`, o siempre).

    Devuelve la lista de llamadas a esa colección, para contar los reintentos.
    """
    llamadas = []

    def envoltorio(self, filtro, cambio, *args, **kwargs):
        if self.name == coleccion:
            llamadas.append(filtro)
            if veces is None or len(llamadas) <= veces:
                raise error or OperationFailure("Fallo simulado", code=8000)
        return UPDATE_ONE_ORIGINAL(self, filtro, cambio, *args, **kwargs)

    monkeypatch.setattr(Collection, "update_one", envoltorio)
    return llamadas


def _transitorio():
    return OperationFailure(
        "Conflicto simulado", code=112, details={"code": 112, "errorLabels": ["TransientTransactionError"]}
    )


def _sin_replica_set():
    return OperationFailure(
        "Transaction numbers are only allowed on a replica set member or mongos", code=CODIGO_SIN_REPLICA_SET
    )


@pytest.fixture
def productor_con_cuenta(bd_limpia):
    """(productor_id, usuario_id), ambos activos y con version_sesion 0."""
    productor_id = crear_productor_prueba(bd_limpia)
    usuario_id = crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    return productor_id, usuario_id


def _estado(bd, productor_id, usuario_id):
    productor = bd.productores.find_one({"_id": productor_id})
    usuario = bd.usuarios.find_one({"_id": usuario_id})
    return productor["activo"], usuario["activo"], usuario["version_sesion"]


def _actor(bd, admin_id):
    return bd.usuarios.find_one({"_id": admin_id})


# ---------- Atomicidad: si la segunda escritura falla, nada cambia ----------


def test_desactivar_productor_revierte_si_falla_el_usuario(bd_limpia, productor_con_cuenta, monkeypatch):
    productor_id, usuario_id = productor_con_cuenta
    _fallar_en(monkeypatch, "usuarios")
    with pytest.raises(OperationFailure):
        productores.cambiar_estado(bd_limpia, productor_id, False)
    assert _estado(bd_limpia, productor_id, usuario_id) == (True, True, 0)


def test_activar_productor_revierte_si_falla_el_usuario(bd_limpia, productor_con_cuenta, monkeypatch):
    productor_id, usuario_id = productor_con_cuenta
    bd_limpia.productores.update_one({"_id": productor_id}, {"$set": {"activo": False}})
    bd_limpia.usuarios.update_one({"_id": usuario_id}, {"$set": {"activo": False}})
    _fallar_en(monkeypatch, "usuarios")
    with pytest.raises(OperationFailure):
        productores.cambiar_estado(bd_limpia, productor_id, True)
    assert _estado(bd_limpia, productor_id, usuario_id) == (False, False, 0)


def test_desactivar_usuario_revierte_si_falla_el_productor(bd_limpia, productor_con_cuenta, admin, monkeypatch):
    productor_id, usuario_id = productor_con_cuenta
    actor = _actor(bd_limpia, admin)
    _fallar_en(monkeypatch, "productores")
    with pytest.raises(OperationFailure):
        usuarios.cambiar_estado(bd_limpia, actor, usuario_id, False, None)
    assert _estado(bd_limpia, productor_id, usuario_id) == (True, True, 0)


def test_activar_usuario_revierte_si_falla_el_productor(bd_limpia, productor_con_cuenta, admin, monkeypatch):
    productor_id, usuario_id = productor_con_cuenta
    bd_limpia.productores.update_one({"_id": productor_id}, {"$set": {"activo": False}})
    bd_limpia.usuarios.update_one({"_id": usuario_id}, {"$set": {"activo": False}})
    actor = _actor(bd_limpia, admin)
    _fallar_en(monkeypatch, "productores")
    with pytest.raises(OperationFailure):
        usuarios.cambiar_estado(bd_limpia, actor, usuario_id, True, None)
    assert _estado(bd_limpia, productor_id, usuario_id) == (False, False, 0)


def test_por_la_api_un_fallo_responde_500_sin_dejar_nada_a_medias(cliente, admin, bd_limpia, productor_con_cuenta,
                                                                    monkeypatch):
    productor_id, usuario_id = productor_con_cuenta
    _fallar_en(monkeypatch, "usuarios")
    respuesta = enviar(cliente, f"/api/productores/{productor_id}/desactivar")
    assert respuesta.status_code == 500
    assert "Fallo simulado" not in respuesta.get_data(as_text=True)
    assert _estado(bd_limpia, productor_id, usuario_id) == (True, True, 0)


# ---------- Reintentos: solo los errores transitorios ----------


def test_un_error_transitorio_se_reintenta(bd_limpia, productor_con_cuenta, monkeypatch):
    productor_id, usuario_id = productor_con_cuenta
    llamadas = _fallar_en(monkeypatch, "usuarios", _transitorio(), veces=1)
    productores.cambiar_estado(bd_limpia, productor_id, False)
    assert len(llamadas) == 2
    # Una sola subida de version_sesion: el primer intento se revirtió.
    assert _estado(bd_limpia, productor_id, usuario_id) == (False, False, 1)


def test_un_error_no_transitorio_no_se_reintenta(bd_limpia, productor_con_cuenta, monkeypatch):
    productor_id, _usuario_id = productor_con_cuenta
    llamadas = _fallar_en(monkeypatch, "usuarios", veces=1)
    with pytest.raises(OperationFailure):
        productores.cambiar_estado(bd_limpia, productor_id, False)
    assert len(llamadas) == 1


# ---------- Servidor sin replica set (simulado) ----------


def test_productor_sin_replica_set_responde_503_claro(cliente, admin, bd_limpia, productor_con_cuenta, monkeypatch,
                                                      caplog):
    productor_id, usuario_id = productor_con_cuenta
    _fallar_en(monkeypatch, "productores", _sin_replica_set())
    with caplog.at_level(logging.ERROR):
        respuesta = enviar(cliente, f"/api/productores/{productor_id}/desactivar")
    assert respuesta.status_code == 503
    assert respuesta.get_json() == {"error": MENSAJE_SIN_TRANSACCIONES, "codigo": "sin_transacciones"}
    assert "replica set" in caplog.text
    assert _estado(bd_limpia, productor_id, usuario_id) == (True, True, 0)


def test_usuario_sin_replica_set_responde_503_claro(cliente, admin, bd_limpia, productor_con_cuenta, monkeypatch,
                                                    caplog):
    productor_id, usuario_id = productor_con_cuenta
    _fallar_en(monkeypatch, "usuarios", _sin_replica_set())
    with caplog.at_level(logging.ERROR):
        respuesta = enviar(cliente, f"/api/usuarios/{usuario_id}/desactivar")
    assert respuesta.status_code == 503
    assert respuesta.get_json()["codigo"] == "sin_transacciones"
    assert "replica set" in caplog.text
    assert _estado(bd_limpia, productor_id, usuario_id) == (True, True, 0)


def test_otros_errores_de_mongodb_no_se_confunden_con_el_replica_set(bd_limpia, productor_con_cuenta, monkeypatch):
    productor_id, _usuario_id = productor_con_cuenta
    _fallar_en(monkeypatch, "productores", OperationFailure("Otro error", code=2))
    with pytest.raises(OperationFailure):
        productores.cambiar_estado(bd_limpia, productor_id, False)
