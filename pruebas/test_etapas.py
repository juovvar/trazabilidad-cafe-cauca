"""Etapas Beneficio y Secado (paso 4d).

Solo el productor dueño las registra: «guardar en curso» con datos parciales
o «completar» con todos. La transición es atómica (la condición completa va en
el filtro del update_one) y completar el secado deja el lote listo para cata.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from bson import ObjectId

from aplicacion.servicios import etapas as servicio_etapas
from aplicacion.utilidades import fechas
from pruebas import datos_ejemplo
from pruebas.conftest import (
    crear_cuenta_de_productor,
    crear_productor_prueba,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
    token_csrf,
)

AURELIO = datos_ejemplo.ID_PRODUCTOR_AURELIO
# 21:30 del 3 de diciembre en Colombia: en UTC ya es el 4 (paso 2H).
NOCHE_EN_COLOMBIA = datetime(2026, 12, 4, 2, 30, tzinfo=timezone.utc)
ID_FALSO = str(ObjectId())

# Datos de cada etapa: parciales (en curso) y completos.
BENEFICIO_PARCIAL = {
    "lavado": {"horas_fermentacion": 18},
    "honey": {"tipo_honey": "rojo"},
    "natural": {"dias_secado_cereza": 10},
}
BENEFICIO_COMPLETO = {
    "lavado": {
        "kg_pergamino_humedo": 512.5,
        "horas_fermentacion": 18,
        "tipo_tanque": "baldosa",
        "numero_lavadas": 3,
        "porcentaje_flotes": 2,
    },
    "honey": {"kg_pergamino_humedo": 470, "tipo_honey": "rojo", "porcentaje_mucilago": 60},
    "natural": {"dias_secado_cereza": 8, "metodo_secado_cereza": "camas_africanas"},
}
SECADO_PARCIAL = {"metodo": "marquesina", "dias": 15, "humedad_final": 13.4}
SECADO_COMPLETO = {"metodo": "marquesina", "dias": 13, "humedad_final": 11.2, "kg_pergamino_seco": 236}

# Tipos BSON esperados de cada campo.
TIPOS = {
    "kg_pergamino_humedo": "double",
    "horas_fermentacion": "int",
    "tipo_tanque": "string",
    "numero_lavadas": "int",
    "porcentaje_flotes": "double",
    "tipo_honey": "string",
    "porcentaje_mucilago": "double",
    "dias_secado_cereza": "int",
    "metodo_secado_cereza": "string",
    "metodo": "string",
    "dias": "int",
    "humedad_final": "double",
    "kg_pergamino_seco": "double",
    "fecha_inicio": "date",
    "fecha_fin": "date",
}


def _dia(dias_atras):
    return (fechas.hoy_colombia() - timedelta(days=dias_atras)).isoformat()


# Fechas del caso normal, dentro de los límites de catalogos.py: cosecha hace 20 a
# 18 días; beneficio desde hace 18 hasta FIN_BENEFICIO (lavado 3 días, honey 2,
# natural 8, que pide al menos 7); secado desde ahí hasta hace 2 días.
FIN_BENEFICIO = {"lavado": 15, "honey": 16, "natural": 10}


def _cosecha():
    """Se calcula al ejecutar la prueba, no al recolectarla: la suite puede cruzar la medianoche."""
    return {"fecha_inicio": _dia(20), "fecha_fin": _dia(18)}


def _medianoche_utc(texto):
    dia = datetime.fromisoformat(texto)
    return datetime(dia.year, dia.month, dia.day, 5, 0)


def _ruta(lote_id, etapa):
    return f"/api/lotes/{lote_id}/etapas/{etapa}"


def _beneficio(proceso="lavado", accion="completar", **cambios):
    datos = {"accion": accion, "fecha_inicio": _dia(18), **(BENEFICIO_COMPLETO[proceso] if accion == "completar" else BENEFICIO_PARCIAL[proceso])}
    if accion == "completar":
        datos["fecha_fin"] = _dia(FIN_BENEFICIO[proceso])
    datos.update(cambios)
    return {clave: valor for clave, valor in datos.items() if valor is not None}


def _secado(accion="completar", proceso="lavado", **cambios):
    """Secado desde el fin del beneficio del proceso; al completar, `dias` coincide con las fechas."""
    inicio = FIN_BENEFICIO[proceso]
    datos = {"accion": accion, "fecha_inicio": _dia(inicio), **(SECADO_COMPLETO if accion == "completar" else SECADO_PARCIAL)}
    if accion == "completar":
        datos["fecha_fin"] = _dia(2)
        datos["dias"] = inicio - 2
    datos.update(cambios)
    return {clave: valor for clave, valor in datos.items() if valor is not None}


def _guardar(cliente, lote_id, etapa, datos, token=None):
    return enviar(cliente, _ruta(lote_id, etapa), datos, token=token, metodo="PUT")


def _crear_lote(cliente, proceso="lavado", kg_cereza=860, cosecha=None):
    respuesta = enviar(
        cliente,
        "/api/lotes",
        {
            "finca_id": str(datos_ejemplo.ID_FINCA_LA_ESPERANZA),
            "variedad": "castillo",
            "proceso": proceso,
            "kg_cereza": kg_cereza,
            "porcentaje_madura": 88,
            **(cosecha or _cosecha()),
        },
    )
    assert respuesta.status_code == 201, respuesta.get_json()
    return ObjectId(respuesta.get_json()["lote"]["_id"])


def _con_beneficio(cliente, proceso="lavado"):
    lote_id = _crear_lote(cliente, proceso)
    assert _guardar(cliente, lote_id, "beneficio", _beneficio(proceso)).status_code == 200
    return lote_id


def _listo(cliente, proceso="lavado"):
    lote_id = _con_beneficio(cliente, proceso)
    assert _guardar(cliente, lote_id, "secado", _secado(proceso=proceso)).status_code == 200
    return lote_id


def _tipo(bd, lote_id, campo):
    """Tipo BSON guardado de un campo (con $type, para no depender de cómo lo convierte PyMongo)."""
    documento = bd.lotes.aggregate([{"$match": {"_id": lote_id}}, {"$project": {"t": {"$type": f"${campo}"}}}])
    return next(documento)["t"]


def _errores(respuesta):
    return respuesta.get_json().get("campos", {})


@pytest.fixture
def productor(cliente, bd_limpia):
    """Aurelio, con su finca La Esperanza y la sesión iniciada. Devuelve su usuario."""
    usuario_id = crear_usuario_prueba(bd_limpia, "productor")
    assert iniciar(cliente, "productor@ejemplo.co").status_code == 200
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    return usuario_id


@pytest.fixture
def otro(app, bd_limpia):
    """Rosa, otra productora con su propia sesión y un lote suyo recién registrado."""
    productor_id = crear_productor_prueba(bd_limpia)
    crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    bd_limpia.fincas.insert_one(
        {**datos_ejemplo.finca_la_esperanza(), "_id": ObjectId(), "productor_id": productor_id, "nombre": "Los Naranjos"}
    )
    cliente_b = nuevo_cliente(app, ip="10.90.0.2")
    assert iniciar(cliente_b, "rosa@ejemplo.co").status_code == 200
    finca = bd_limpia.fincas.find_one({"productor_id": productor_id})
    respuesta = enviar(
        cliente_b,
        "/api/lotes",
        {"finca_id": str(finca["_id"]), "variedad": "castillo", "proceso": "lavado",
         "kg_cereza": 500, "porcentaje_madura": 90, **_cosecha()},
    )
    assert respuesta.status_code == 201
    return cliente_b, ObjectId(respuesta.get_json()["lote"]["_id"])


# ---------- Caso feliz por proceso ----------


@pytest.mark.parametrize("proceso", ["lavado", "honey", "natural"])
def test_recorrido_completo(cliente, productor, bd_limpia, proceso):
    lote_id = _crear_lote(cliente, proceso)

    # Beneficio en curso con datos parciales.
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(proceso, "guardar"))
    assert respuesta.status_code == 200, respuesta.get_json()
    lote = respuesta.get_json()["lote"]
    assert lote["etapas"]["beneficio"]["estado"] == "en_curso"
    assert lote["etapa_actual"] == {"etapa": "beneficio", "estado": "en_curso"}
    assert lote["etapa_registrable"] == "beneficio"
    guardado = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["beneficio"]
    assert "fecha_fin" not in guardado
    assert guardado == {"estado": "en_curso", "fecha_inicio": _medianoche_utc(_dia(18)), **BENEFICIO_PARCIAL[proceso]}

    # Completar el beneficio.
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(proceso))
    assert respuesta.status_code == 200, respuesta.get_json()
    assert respuesta.get_json()["lote"]["etapa_registrable"] == "secado"
    beneficio = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["beneficio"]
    assert beneficio["estado"] == "completada"
    assert beneficio["fecha_fin"] == _medianoche_utc(_dia(FIN_BENEFICIO[proceso]))
    for campo in BENEFICIO_COMPLETO[proceso]:
        assert _tipo(bd_limpia, lote_id, f"etapas.beneficio.{campo}") == TIPOS[campo], campo

    # Secado en curso con humedad parcial de 13,4 %.
    respuesta = _guardar(cliente, lote_id, "secado", _secado("guardar", proceso))
    assert respuesta.status_code == 200, respuesta.get_json()
    lote = bd_limpia.lotes.find_one({"_id": lote_id})
    assert lote["estado"] == "en_proceso"
    assert lote["etapas"]["secado"]["humedad_final"] == 13.4

    # Completar el secado: el lote queda listo para cata en la misma escritura.
    respuesta = _guardar(cliente, lote_id, "secado", _secado(proceso=proceso))
    assert respuesta.status_code == 200, respuesta.get_json()
    lote = respuesta.get_json()["lote"]
    assert lote["estado"] == "listo_para_cata"
    assert lote["etapa_registrable"] is None
    assert lote["etapas_completadas"] == 3
    for campo in (*SECADO_COMPLETO, "fecha_inicio", "fecha_fin"):
        assert _tipo(bd_limpia, lote_id, f"etapas.secado.{campo}") == TIPOS[campo], campo
    assert bd_limpia.lotes.find_one({"_id": lote_id})["estado"] == "listo_para_cata"


def test_guardar_en_curso_varias_veces_reemplaza_los_datos(cliente, productor, bd_limpia):
    lote_id = _con_beneficio(cliente)
    assert _guardar(cliente, lote_id, "secado", _secado("guardar")).status_code == 200
    segundo = _secado("guardar", dias=16, humedad_final=12.8, metodo="patio")
    assert _guardar(cliente, lote_id, "secado", segundo).status_code == 200
    secado = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["secado"]
    assert secado == {"estado": "en_curso", "fecha_inicio": _medianoche_utc(_dia(15)),
                      "metodo": "patio", "dias": 16, "humedad_final": 12.8}


def test_completar_sin_pasar_por_en_curso(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    assert _guardar(cliente, lote_id, "beneficio", _beneficio()).status_code == 200
    assert bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["beneficio"]["estado"] == "completada"


def test_el_inicio_puede_ser_el_mismo_dia_del_fin_anterior(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    # La cosecha termina hace 18 días y el beneficio empieza ese mismo día.
    assert _guardar(cliente, lote_id, "beneficio", _beneficio(fecha_inicio=_dia(18), fecha_fin=_dia(18))).status_code == 200


def test_actualizado_en_cambia_en_cada_guardado(cliente, productor, bd_limpia, monkeypatch):
    lote_id = _crear_lote(cliente)
    # Relativos a la hora real (ahora_utc también da «hoy»), sin microsegundos: MongoDB guarda milisegundos.
    base = fechas.ahora_utc().replace(microsecond=0)
    instantes = [base + timedelta(seconds=segundos) for segundos in (1, 2, 3)]
    for instante, datos in zip(instantes, [_beneficio(accion="guardar"), _beneficio(), _secado("guardar")], strict=True):
        monkeypatch.setattr(fechas, "ahora_utc", lambda instante=instante: instante)
        assert _guardar(cliente, lote_id, "secado" if "metodo" in datos else "beneficio", datos).status_code == 200
        assert bd_limpia.lotes.find_one({"_id": lote_id})["actualizado_en"] == instante.replace(tzinfo=None)


# ---------- Transiciones inválidas (409) ----------


def _sin_cambios(bd, lote_id, antes):
    assert bd.lotes.find_one({"_id": lote_id}) == antes


def test_secado_sin_beneficio(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _guardar(cliente, lote_id, "secado", _secado("guardar"))
    assert respuesta.status_code == 409
    assert respuesta.get_json() == {"error": "Primero completa el beneficio.", "codigo": "transicion_invalida"}
    _sin_cambios(bd_limpia, lote_id, antes)


def test_secado_con_el_beneficio_en_curso(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    assert _guardar(cliente, lote_id, "beneficio", _beneficio(accion="guardar")).status_code == 200
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _guardar(cliente, lote_id, "secado", _secado())
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "Primero completa el beneficio."
    _sin_cambios(bd_limpia, lote_id, antes)


@pytest.mark.parametrize("accion", ["guardar", "completar"])
def test_beneficio_ya_completado(cliente, productor, bd_limpia, accion):
    lote_id = _con_beneficio(cliente)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(accion=accion))
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "Esta etapa ya está completada y no se puede cambiar."
    _sin_cambios(bd_limpia, lote_id, antes)


@pytest.mark.parametrize("etapa", ["beneficio", "secado"])
@pytest.mark.parametrize("estado", ["listo_para_cata", "catado"])
def test_etapa_en_un_lote_que_ya_no_esta_en_proceso(cliente, productor, bd_limpia, etapa, estado):
    lote_id = _listo(cliente)
    if estado == "catado":
        bd_limpia.lotes.update_one(
            {"_id": lote_id}, {"$set": {"estado": "catado", "cata": datos_ejemplo.lote_0147_en_venta()["cata"]}}
        )
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    datos = _beneficio(accion="guardar") if etapa == "beneficio" else _secado("guardar")
    respuesta = _guardar(cliente, lote_id, etapa, datos)
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "El lote ya no está en proceso: sus etapas ya no se pueden cambiar."
    _sin_cambios(bd_limpia, lote_id, antes)


def test_secado_completado_en_lote_listo(cliente, productor, bd_limpia):
    lote_id = _listo(cliente)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    assert _guardar(cliente, lote_id, "secado", _secado()).status_code == 409
    _sin_cambios(bd_limpia, lote_id, antes)


# ---------- oneOf por proceso ----------


@pytest.mark.parametrize(
    "proceso,ajeno",
    [
        ("lavado", {"tipo_honey": "rojo"}),
        ("lavado", {"dias_secado_cereza": 10}),
        ("honey", {"horas_fermentacion": 18}),
        ("honey", {"metodo_secado_cereza": "patio"}),
        ("natural", {"kg_pergamino_humedo": 300}),
        ("natural", {"tipo_tanque": "baldosa"}),
        ("lavado", {"humedad_final": 11}),
    ],
)
def test_campos_de_otro_proceso_se_rechazan(cliente, productor, bd_limpia, proceso, ajeno):
    lote_id = _crear_lote(cliente, proceso)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(proceso, "guardar", **ajeno))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {next(iter(ajeno)): "Campo no permitido."}
    _sin_cambios(bd_limpia, lote_id, antes)


def test_el_secado_no_acepta_campos_del_beneficio(cliente, productor, bd_limpia):
    lote_id = _con_beneficio(cliente)
    respuesta = _guardar(cliente, lote_id, "secado", _secado("guardar", horas_fermentacion=10))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"horas_fermentacion": "Campo no permitido."}


@pytest.mark.parametrize(
    "proceso,campo",
    [(proceso, campo) for proceso, campos in servicio_etapas.OBLIGATORIOS_BENEFICIO.items() for campo in campos],
)
def test_completar_el_beneficio_sin_un_campo_obligatorio(cliente, productor, bd_limpia, proceso, campo):
    lote_id = _crear_lote(cliente, proceso)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(proceso, **{campo: None}))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {campo: "Este campo es obligatorio."}
    assert "beneficio" not in bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]


@pytest.mark.parametrize("campo", list(SECADO_COMPLETO))
def test_completar_el_secado_sin_un_campo_obligatorio(cliente, productor, bd_limpia, campo):
    lote_id = _con_beneficio(cliente)
    respuesta = _guardar(cliente, lote_id, "secado", _secado(**{campo: None}))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {campo: "Este campo es obligatorio."}


@pytest.mark.parametrize("proceso", ["lavado", "honey"])
def test_kg_humedo_es_opcional_en_lavado_y_honey(cliente, productor, bd_limpia, proceso):
    lote_id = _crear_lote(cliente, proceso)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(proceso, kg_pergamino_humedo=None))
    assert respuesta.status_code == 200, respuesta.get_json()
    assert "kg_pergamino_humedo" not in bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["beneficio"]


def test_en_curso_se_aceptan_datos_vacios(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    datos = {"accion": "guardar", "fecha_inicio": _dia(18)}
    assert _guardar(cliente, lote_id, "beneficio", datos).status_code == 200
    assert bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["beneficio"] == {
        "estado": "en_curso", "fecha_inicio": _medianoche_utc(_dia(18))
    }


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("horas_fermentacion", 0),
        ("horas_fermentacion", 121),
        ("horas_fermentacion", 18.5),
        ("horas_fermentacion", "18"),
        ("tipo_tanque", "madera"),
        ("numero_lavadas", 11),
        ("porcentaje_flotes", 100.5),
        ("porcentaje_flotes", 2.555),
        ("kg_pergamino_humedo", 0),
        ("kg_pergamino_humedo", 300.123),
        ("kg_pergamino_humedo", True),
        ("accion", "borrar"),
        ("accion", None),
        ("fecha_inicio", "2026-02-30"),
        ("fecha_inicio", "18/11/2026"),
        ("fecha_inicio", None),
    ],
)
def test_datos_invalidos_del_beneficio(cliente, productor, bd_limpia, campo, valor):
    lote_id = _crear_lote(cliente)
    respuesta = _guardar(cliente, lote_id, "beneficio", {**_beneficio(), campo: valor} if valor is not None else _beneficio(**{campo: None}))
    assert respuesta.status_code == 400
    assert campo in _errores(respuesta)


@pytest.mark.parametrize(
    "campo,valor",
    [("metodo", "horno"), ("dias", 0), ("dias", 61), ("humedad_final", 101), ("kg_pergamino_seco", 0)],
)
def test_datos_invalidos_del_secado(cliente, productor, bd_limpia, campo, valor):
    lote_id = _con_beneficio(cliente)
    respuesta = _guardar(cliente, lote_id, "secado", _secado("guardar", **{campo: valor}))
    assert respuesta.status_code == 400
    assert campo in _errores(respuesta)


# ---------- Fechas y humedad ----------


def test_inicio_anterior_al_fin_de_la_cosecha(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio("lavado", "guardar", fecha_inicio=_dia(19)))
    assert respuesta.status_code == 400
    fin = fechas.formatear_dia(fechas.hoy_colombia() - timedelta(days=18))
    assert _errores(respuesta) == {"fecha_inicio": f"Debe ser igual o posterior al fin de la cosecha ({fin})."}


def test_inicio_del_secado_anterior_al_fin_del_beneficio(cliente, productor, bd_limpia):
    lote_id = _con_beneficio(cliente)
    respuesta = _guardar(cliente, lote_id, "secado", _secado("guardar", fecha_inicio=_dia(16)))
    assert respuesta.status_code == 400
    assert _errores(respuesta)["fecha_inicio"].startswith("Debe ser igual o posterior al fin del beneficio")


def test_fecha_de_fin_anterior_al_inicio(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(fecha_inicio=_dia(17), fecha_fin=_dia(18)))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"fecha_fin": "Debe ser igual o posterior a la fecha de inicio."}


@pytest.mark.parametrize("campo", ["fecha_inicio", "fecha_fin"])
def test_fecha_futura(cliente, productor, bd_limpia, campo):
    lote_id = _crear_lote(cliente)
    manana = (fechas.hoy_colombia() + timedelta(days=1)).isoformat()
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(**{campo: manana}))
    assert respuesta.status_code == 400
    assert _errores(respuesta)[campo] == "La fecha no puede ser futura."


def test_de_noche_manana_en_colombia_es_futuro_aunque_en_utc_sea_hoy(cliente, productor, bd_limpia, monkeypatch):
    """A las 21:30 del 3 en Colombia (02:30Z del 4), el 4 es futuro y el 3 es hoy."""
    monkeypatch.setattr(fechas, "ahora_utc", lambda: NOCHE_EN_COLOMBIA)
    lote_id = _crear_lote(cliente, cosecha={"fecha_inicio": "2026-12-02", "fecha_fin": "2026-12-02"})
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(accion="guardar", fecha_inicio="2026-12-04"))
    assert respuesta.status_code == 400
    assert _errores(respuesta)["fecha_inicio"] == "La fecha no puede ser futura."
    _sin_cambios(bd_limpia, lote_id, antes)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(accion="guardar", fecha_inicio="2026-12-03"))
    assert respuesta.status_code == 200, respuesta.get_json()


def test_fecha_de_fin_al_guardar_en_curso(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(accion="guardar", fecha_fin=_dia(15)))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"fecha_fin": "La fecha de fin solo va al completar la etapa."}


def test_completar_sin_fecha_de_fin(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(fecha_fin=None))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"fecha_fin": "Escribe la fecha en que terminó la etapa."}


@pytest.mark.parametrize("humedad", [9.9, 12.1])
def test_humedad_fuera_de_rango_al_completar(cliente, productor, bd_limpia, humedad):
    lote_id = _con_beneficio(cliente)
    respuesta = _guardar(cliente, lote_id, "secado", _secado(humedad_final=humedad))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"humedad_final": "Para completar el secado, la humedad debe estar entre 10 y 12 %."}
    assert "secado" not in bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]


@pytest.mark.parametrize("humedad", [10, 12])
def test_humedad_en_los_limites_se_acepta(cliente, productor, bd_limpia, humedad):
    lote_id = _con_beneficio(cliente)
    assert _guardar(cliente, lote_id, "secado", _secado(humedad_final=humedad)).status_code == 200


# ---------- Coherencia de kilos ----------


def test_humedo_mayor_que_la_cereza(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente, kg_cereza=860)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio("lavado", "guardar", kg_pergamino_humedo=860.5))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"kg_pergamino_humedo": "No puede ser mayor que los 860 kg de cereza de la cosecha."}


def test_seco_mayor_que_el_humedo(cliente, productor, bd_limpia):
    lote_id = _con_beneficio(cliente)  # 512,5 kg de pergamino húmedo
    respuesta = _guardar(cliente, lote_id, "secado", _secado("guardar", kg_pergamino_seco=513))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"kg_pergamino_seco": "No puede ser mayor que los 512,5 kg de pergamino húmedo."}


def test_seco_mayor_que_la_cereza_sin_humedo(cliente, productor, bd_limpia):
    lote_id = _con_beneficio(cliente, "natural")
    respuesta = _guardar(cliente, lote_id, "secado", _secado(proceso="natural", kg_pergamino_seco=1000))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"kg_pergamino_seco": "No puede ser mayor que los 860 kg de cereza de la cosecha."}


def test_kilos_iguales_se_aceptan(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    assert _guardar(cliente, lote_id, "beneficio", _beneficio(kg_pergamino_humedo=860)).status_code == 200
    assert _guardar(cliente, lote_id, "secado", _secado(kg_pergamino_seco=860)).status_code == 200


# ---------- Concurrencia ----------


def test_lectura_desactualizada_responde_409_sin_cambios(cliente, productor, bd_limpia, monkeypatch):
    """La lectura previa ve el beneficio en curso, pero en la base ya está completado."""
    lote_id = _crear_lote(cliente)
    assert _guardar(cliente, lote_id, "beneficio", _beneficio(accion="guardar")).status_code == 200
    vieja = bd_limpia.lotes.find_one({"_id": lote_id}, servicio_etapas.PROYECCION_LECTURA)
    assert _guardar(cliente, lote_id, "beneficio", _beneficio()).status_code == 200
    antes = bd_limpia.lotes.find_one({"_id": lote_id})

    monkeypatch.setattr(servicio_etapas, "_leer_lote", lambda bd, filtro: vieja)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(accion="guardar", horas_fermentacion=40))
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "Esta etapa ya está completada y no se puede cambiar."
    _sin_cambios(bd_limpia, lote_id, antes)


def test_fecha_anterior_cambiada_entre_lectura_y_escritura(cliente, productor, bd_limpia, monkeypatch):
    """La lectura previa ve un fin de beneficio viejo: el filtro de fechas lo detiene."""
    lote_id = _con_beneficio(cliente)
    vieja = bd_limpia.lotes.find_one({"_id": lote_id}, servicio_etapas.PROYECCION_LECTURA)
    vieja["etapas"]["beneficio"]["fecha_fin"] = _medianoche_utc(_dia(17))
    antes = bd_limpia.lotes.find_one({"_id": lote_id})

    monkeypatch.setattr(servicio_etapas, "_leer_lote", lambda bd, filtro: vieja)
    respuesta = _guardar(cliente, lote_id, "secado", _secado("guardar", fecha_inicio=_dia(16)))
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "La etapa anterior cambió. Recarga e inténtalo otra vez."
    _sin_cambios(bd_limpia, lote_id, antes)


def test_completar_a_la_vez_solo_uno_gana(bd_limpia):
    """Cinco «completar» simultáneos del mismo secado: exactamente uno escribe."""
    bd_limpia.productores.insert_one(datos_ejemplo.productor_aurelio())
    lote = datos_ejemplo.lote_0152_honey()
    lote["etapas"]["beneficio"]["fecha_fin"] = _medianoche_utc(_dia(15))
    lote["etapas"]["secado"]["fecha_inicio"] = _medianoche_utc(_dia(15))
    lote_id = bd_limpia.lotes.insert_one(lote).inserted_id
    usuario = {"rol": "productor", "productor_id": AURELIO}
    cantidad = 5
    salida = threading.Barrier(cantidad)

    def completar(_):
        salida.wait()
        try:
            servicio_etapas.registrar(bd_limpia, usuario, lote_id, "secado", _secado())
            return 200
        except servicio_etapas.ErrorApi as error:
            return error.estado

    with ThreadPoolExecutor(max_workers=cantidad) as hilos:
        estados = list(hilos.map(completar, range(cantidad)))

    assert sorted(estados) == [200, 409, 409, 409, 409]
    assert bd_limpia.lotes.find_one({"_id": lote_id})["estado"] == "listo_para_cata"


# ---------- Aislamiento, roles y seguridad ----------


@pytest.mark.parametrize("etapa", ["beneficio", "secado"])
def test_lote_ajeno_responde_igual_que_uno_inexistente(cliente, productor, otro, bd_limpia, etapa):
    _, lote_de_rosa = otro
    antes = bd_limpia.lotes.find_one({"_id": lote_de_rosa})
    datos = _beneficio(accion="guardar") if etapa == "beneficio" else _secado("guardar")
    ajeno = _guardar(cliente, lote_de_rosa, etapa, datos)
    inexistente = _guardar(cliente, ID_FALSO, etapa, datos)
    assert ajeno.status_code == inexistente.status_code == 404
    assert ajeno.get_json() == inexistente.get_json() == {"error": "No se encontró el lote."}
    _sin_cambios(bd_limpia, lote_de_rosa, antes)


@pytest.mark.parametrize("etapa", ["cosecha", "xyz", "Beneficio", "Venta"])
def test_otras_etapas_responden_404(cliente, productor, bd_limpia, etapa):
    lote_id = _crear_lote(cliente)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    assert _guardar(cliente, lote_id, etapa, _beneficio()).status_code == 404
    _sin_cambios(bd_limpia, lote_id, antes)


def test_id_mal_formado_responde_400(cliente, productor):
    assert _guardar(cliente, "no-es-un-id", "beneficio", _beneficio()).status_code == 400


def test_sin_sesion_responde_401(cliente, bd_limpia):
    assert _guardar(cliente, ID_FALSO, "beneficio", _beneficio()).status_code == 401


@pytest.mark.parametrize("rol", ["administrador", "catador"])
def test_otros_roles_reciben_403(cliente, bd_limpia, otro, rol):
    _, lote_de_rosa = otro
    antes = bd_limpia.lotes.find_one({"_id": lote_de_rosa})
    crear_usuario_prueba(bd_limpia, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    assert _guardar(cliente, lote_de_rosa, "beneficio", _beneficio()).status_code == 403
    _sin_cambios(bd_limpia, lote_de_rosa, antes)


def test_sesion_invalidada_responde_401(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    token = token_csrf(cliente)
    bd_limpia.usuarios.update_one({"_id": productor}, {"$inc": {"version_sesion": 1}})
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(), token=token)
    assert respuesta.status_code == 401
    assert "beneficio" not in bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]


@pytest.mark.parametrize("token", [None, "token-inventado"], ids=["sin token", "token falso"])
def test_exige_csrf(cliente, productor, bd_limpia, token):
    lote_id = _crear_lote(cliente)
    cabeceras = {"X-CSRFToken": token} if token else {}
    respuesta = cliente.put(_ruta(lote_id, "beneficio"), json=_beneficio(), headers=cabeceras)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    assert "beneficio" not in bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]


@pytest.mark.parametrize(
    "extra",
    [
        {"estado": "completada"},
        {"productor_id": str(ObjectId())},
        {"proceso": "natural"},
        {"etapas": {"beneficio": {}}},
        {"actualizado_en": "2026-01-01"},
        {"$set": {"estado": "vendido"}},
        {"a.b": 1},
    ],
)
def test_campos_extra_y_operadores_se_rechazan(cliente, productor, bd_limpia, extra):
    lote_id = _crear_lote(cliente)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    assert _guardar(cliente, lote_id, "beneficio", {**_beneficio(), **extra}).status_code == 400
    _sin_cambios(bd_limpia, lote_id, antes)


def test_cuerpo_que_no_es_objeto(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    assert _guardar(cliente, lote_id, "beneficio", ["accion"]).status_code == 400


# ---------- etapa_registrable en el detalle ----------


def test_etapa_registrable_del_dueno(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    detalle = lambda: cliente.get(f"/api/lotes/{lote_id}").get_json()["lote"]["etapa_registrable"]
    assert detalle() == "beneficio"
    _guardar(cliente, lote_id, "beneficio", _beneficio())
    assert detalle() == "secado"
    _guardar(cliente, lote_id, "secado", _secado("guardar"))
    assert detalle() == "secado"
    _guardar(cliente, lote_id, "secado", _secado())
    assert detalle() is None


def test_el_administrador_no_tiene_etapa_registrable(cliente, bd_limpia, otro):
    _, lote_de_rosa = otro
    crear_usuario_prueba(bd_limpia, "administrador")
    assert iniciar(cliente, "administrador@ejemplo.co").status_code == 200
    assert cliente.get(f"/api/lotes/{lote_de_rosa}").get_json()["lote"]["etapa_registrable"] is None


# ---------- Páginas ----------


def test_pagina_registrar_etapa(cliente, productor):
    texto = cliente.get("/etapas/registrar").get_data(as_text=True)
    assert "Registrar etapa" in texto
    assert "Próximamente" not in texto
    assert "js/paginas/registrar_etapa.js" in texto


@pytest.mark.parametrize("rol", ["administrador", "catador"])
def test_otros_roles_no_ven_la_pagina(cliente, bd_limpia, rol):
    crear_usuario_prueba(bd_limpia, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    assert cliente.get("/etapas/registrar").status_code == 403


def test_sin_sesion_la_pagina_lleva_al_login(cliente, bd_limpia):
    respuesta = cliente.get("/etapas/registrar")
    assert respuesta.status_code == 302
    assert "/iniciar-sesion" in respuesta.headers["Location"]


def test_el_detalle_del_dueno_tiene_el_boton(cliente, productor, bd_limpia):
    lote_id = _crear_lote(cliente)
    texto = cliente.get(f"/lotes/{lote_id}").get_data(as_text=True)
    assert 'id="boton-registrar-etapa"' in texto


def test_el_detalle_del_administrador_no_tiene_el_boton(cliente, bd_limpia, otro):
    _, lote_de_rosa = otro
    crear_usuario_prueba(bd_limpia, "administrador")
    assert iniciar(cliente, "administrador@ejemplo.co").status_code == 200
    assert 'id="boton-registrar-etapa"' not in cliente.get(f"/lotes/{lote_de_rosa}").get_data(as_text=True)
