"""Límites de fechas del lote (paso 2E; flujos.md, 6.1, 7 y 9).

Antigüedad máxima de la cosecha, espera máxima entre etapas, duración de cada
etapa (según el proceso, en el beneficio) y coherencia de los días escritos a
mano con las fechas. Los límites viven en aplicacion/catalogos.py. En cada
borde, el valor exacto pasa y uno más falla, con el error en su campo.

«Hoy» se fija con monkeypatch (HOY), así que no dependen de la fecha real ni de
la zona horaria del sistema.
"""

import html
import json
import re
from datetime import date, timedelta

import pytest
from bson import ObjectId

from aplicacion import catalogos
from aplicacion.servicios import etapas as servicio_etapas
from aplicacion.utilidades import fechas
from base_de_datos.semillas.generar_datos import LOTES, armar_lote
from pruebas import datos_ejemplo
from pruebas.conftest import enviar
from pruebas.test_etapas import _errores, _guardar, _sin_cambios, productor  # noqa: F401 (productor es fixture)
from pruebas.test_venta import _catar_en_la_base

HOY = date(2026, 6, 15)
# La cosecha base empieza y termina hace 150 días: deja espacio para las etapas más largas.
INICIO_BASE = 150


def _dia(dias_atras):
    return (HOY - timedelta(days=dias_atras)).isoformat()


def _formato(dias_atras):
    return fechas.formatear_dia(HOY - timedelta(days=dias_atras))


@pytest.fixture(autouse=True)
def reloj(monkeypatch):
    monkeypatch.setattr(fechas, "hoy_colombia", lambda: HOY)


def _registrar_lote(cliente, proceso="lavado", inicio=INICIO_BASE, fin=None):
    datos = {
        "finca_id": str(datos_ejemplo.ID_FINCA_LA_ESPERANZA),
        "variedad": "castillo",
        "proceso": proceso,
        "kg_cereza": 860,
        "porcentaje_madura": 88,
        "fecha_inicio": _dia(inicio),
    }
    if fin is not None:
        datos["fecha_fin"] = _dia(fin)
    return enviar(cliente, "/api/lotes", datos)


def _lote(cliente, proceso="lavado"):
    respuesta = _registrar_lote(cliente, proceso)
    assert respuesta.status_code == 201, respuesta.get_json()
    return respuesta.get_json()["lote"]["_id"]


DATOS_BENEFICIO = {
    "lavado": {"horas_fermentacion": 18, "tipo_tanque": "baldosa", "numero_lavadas": 3, "porcentaje_flotes": 2},
    "honey": {"tipo_honey": "rojo", "porcentaje_mucilago": 60},
    "natural": {"metodo_secado_cereza": "camas_africanas"},
}


def _beneficio(proceso, inicio, fin=None, **cambios):
    """Beneficio desde `inicio` (días atrás); con `fin`, completado (en natural, con los días de las fechas)."""
    if fin is None:
        return {"accion": "guardar", "fecha_inicio": _dia(inicio), **cambios}
    datos = {"accion": "completar", "fecha_inicio": _dia(inicio), "fecha_fin": _dia(fin), **DATOS_BENEFICIO[proceso]}
    if proceso == "natural":
        datos["dias_secado_cereza"] = inicio - fin
    datos.update(cambios)
    return datos


def _secado(inicio, fin=None, **cambios):
    if fin is None:
        return {"accion": "guardar", "fecha_inicio": _dia(inicio), "metodo": "patio", **cambios}
    datos = {
        "accion": "completar",
        "fecha_inicio": _dia(inicio),
        "fecha_fin": _dia(fin),
        "metodo": "patio",
        "dias": inicio - fin,
        "humedad_final": 11,
        "kg_pergamino_seco": 200,
    }
    datos.update(cambios)
    return datos


def _con_beneficio(cliente):
    """Lote lavado con el beneficio completado de hace 150 a hace 149 días."""
    lote_id = _lote(cliente)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio("lavado", INICIO_BASE, INICIO_BASE - 1))
    assert respuesta.status_code == 200, respuesta.get_json()
    return lote_id


def _catado(cliente, bd, dias_cata=120):
    """Lote con el secado completado (hace 149 a 139 días) y la cata de hace `dias_cata` días."""
    lote_id = _con_beneficio(cliente)
    respuesta = _guardar(cliente, lote_id, "secado", _secado(149, 139))
    assert respuesta.status_code == 200, respuesta.get_json()
    _catar_en_la_base(bd, ObjectId(lote_id), dias_cata)
    return lote_id


# ---------- Cosecha ----------


def test_cosecha_normal(cliente, productor, bd_limpia):
    assert _registrar_lote(cliente, inicio=12, fin=10).status_code == 201


@pytest.mark.parametrize(("dias_atras", "estado"), [(180, 201), (181, 400)])
def test_antiguedad_maxima_de_la_cosecha(cliente, productor, bd_limpia, dias_atras, estado):
    respuesta = _registrar_lote(cliente, inicio=dias_atras)
    assert respuesta.status_code == estado, respuesta.get_json()
    if estado == 400:
        assert _errores(respuesta) == {
            "fecha_inicio": f"No puede ser anterior al {_formato(180)}: la cosecha debe ser de los últimos 180 días."
        }


@pytest.mark.parametrize(("duracion", "estado"), [(7, 201), (8, 400)])
def test_duracion_maxima_de_la_cosecha(cliente, productor, bd_limpia, duracion, estado):
    respuesta = _registrar_lote(cliente, inicio=20, fin=20 - duracion)
    assert respuesta.status_code == estado, respuesta.get_json()
    if estado == 400:
        assert _errores(respuesta) == {"fecha_fin": "La cosecha no puede durar más de 7 días."}


# ---------- Beneficio ----------


@pytest.mark.parametrize(("espera", "estado"), [(0, 200), (1, 200), (2, 400)])
def test_espera_maxima_cosecha_beneficio(cliente, productor, bd_limpia, espera, estado):
    lote_id = _lote(cliente)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio("lavado", INICIO_BASE - espera))
    assert respuesta.status_code == estado, respuesta.get_json()
    if estado == 400:
        assert _errores(respuesta) == {
            "fecha_inicio": f"Debe ser a más tardar 1 día después del fin de la cosecha ({_formato(INICIO_BASE)})."
        }


@pytest.mark.parametrize("proceso", ["lavado", "honey", "natural"])
def test_beneficio_normal_por_proceso(cliente, productor, bd_limpia, proceso):
    duracion = {"lavado": 2, "honey": 1, "natural": 20}[proceso]
    lote_id = _lote(cliente, proceso)
    respuesta = _guardar(cliente, lote_id, "beneficio", _beneficio(proceso, INICIO_BASE, INICIO_BASE - duracion))
    assert respuesta.status_code == 200, respuesta.get_json()


@pytest.mark.parametrize(
    ("proceso", "duracion", "error"),
    [
        ("lavado", 5, None),
        ("lavado", 6, "El beneficio no puede durar más de 5 días."),
        ("honey", 0, None),
        ("honey", 2, None),
        ("honey", 3, "El beneficio no puede durar más de 2 días."),
        ("natural", 7, None),
        ("natural", 6, "El beneficio dura al menos 7 días: revisa la fecha de fin."),
        ("natural", 60, None),
        ("natural", 61, "El beneficio no puede durar más de 60 días."),
    ],
)
def test_duracion_del_beneficio(cliente, productor, bd_limpia, proceso, duracion, error):
    lote_id = _lote(cliente, proceso)
    datos = _beneficio(proceso, INICIO_BASE, INICIO_BASE - duracion)
    if proceso == "natural":
        # Dentro de su rango (1 a 60), para que solo hable la duración.
        datos["dias_secado_cereza"] = min(duracion, 60)
    respuesta = _guardar(cliente, lote_id, "beneficio", datos)
    if error is None:
        assert respuesta.status_code == 200, respuesta.get_json()
    else:
        assert respuesta.status_code == 400
        assert _errores(respuesta) == {"fecha_fin": error}


# ---------- Secado ----------


@pytest.mark.parametrize(("espera", "estado"), [(2, 200), (3, 400)])
def test_espera_maxima_beneficio_secado(cliente, productor, bd_limpia, espera, estado):
    lote_id = _con_beneficio(cliente)  # el beneficio termina hace 149 días
    respuesta = _guardar(cliente, lote_id, "secado", _secado(149 - espera))
    assert respuesta.status_code == estado, respuesta.get_json()
    if estado == 400:
        assert _errores(respuesta) == {
            "fecha_inicio": f"Debe ser a más tardar 2 días después del fin del beneficio ({_formato(149)})."
        }


@pytest.mark.parametrize(
    ("duracion", "error"),
    [
        (0, "El secado dura al menos 1 día: revisa la fecha de fin."),
        (1, None),
        (15, None),
        (60, None),
        (61, "El secado no puede durar más de 60 días."),
    ],
)
def test_duracion_del_secado(cliente, productor, bd_limpia, duracion, error):
    lote_id = _con_beneficio(cliente)
    # `dias` dentro de 1 a 60 para que solo hable la duración.
    respuesta = _guardar(cliente, lote_id, "secado", _secado(149, 149 - duracion, dias=min(max(duracion, 1), 60)))
    if error is None:
        assert respuesta.status_code == 200, respuesta.get_json()
    else:
        assert respuesta.status_code == 400
        assert _errores(respuesta) == {"fecha_fin": error}


def test_en_curso_no_mira_la_duracion(cliente, productor, bd_limpia):
    """Un secado en curso desde hace 149 días se guarda: la duración solo cuenta al completarlo."""
    lote_id = _con_beneficio(cliente)
    assert _guardar(cliente, lote_id, "secado", _secado(149, dias=50)).status_code == 200


def test_filtro_detiene_una_espera_vencida_con_lectura_desactualizada(cliente, productor, bd_limpia, monkeypatch):
    """La lectura previa ve el beneficio terminando más tarde; el $gte del filtro detiene la escritura."""
    lote_id = ObjectId(_con_beneficio(cliente))  # el beneficio termina hace 149 días
    vieja = bd_limpia.lotes.find_one({"_id": lote_id}, servicio_etapas.PROYECCION_LECTURA)
    vieja["etapas"]["beneficio"]["fecha_fin"] = fechas.a_fecha_utc(HOY - timedelta(days=147)).replace(tzinfo=None)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})

    monkeypatch.setattr(servicio_etapas, "_leer_lote", lambda bd, filtro: vieja)
    respuesta = _guardar(cliente, lote_id, "secado", _secado(146))  # 1 día según la lectura, 3 en la base
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "La etapa anterior cambió. Recarga e inténtalo otra vez."
    _sin_cambios(bd_limpia, lote_id, antes)


# ---------- Coherencia de los días con las fechas ----------


@pytest.mark.parametrize(("dias", "estado"), [(10, 200), (9, 200), (11, 200), (8, 400), (12, 400)])
def test_dias_del_secado_coherentes(cliente, productor, bd_limpia, dias, estado):
    lote_id = _con_beneficio(cliente)
    respuesta = _guardar(cliente, lote_id, "secado", _secado(149, 139, dias=dias))  # 10 días entre las fechas
    assert respuesta.status_code == estado, respuesta.get_json()
    if estado == 400:
        assert _errores(respuesta) == {
            "dias": f"No coincide con las fechas: del {_formato(149)} al {_formato(139)} son 10 días."
        }


@pytest.mark.parametrize(("dias", "estado"), [(20, 200), (19, 200), (21, 200), (18, 400), (22, 400)])
def test_dias_de_secado_en_cereza_coherentes(cliente, productor, bd_limpia, dias, estado):
    lote_id = _lote(cliente, "natural")
    datos = _beneficio("natural", INICIO_BASE, INICIO_BASE - 20, dias_secado_cereza=dias)
    respuesta = _guardar(cliente, lote_id, "beneficio", datos)
    assert respuesta.status_code == estado, respuesta.get_json()
    if estado == 400:
        assert _errores(respuesta) == {
            "dias_secado_cereza": (
                f"No coincide con las fechas: del {_formato(INICIO_BASE)} al {_formato(INICIO_BASE - 20)} son 20 días."
            )
        }


def test_dias_en_curso_no_se_comparan(cliente, productor, bd_limpia):
    lote_id = _lote(cliente, "natural")
    assert _guardar(cliente, lote_id, "beneficio", _beneficio("natural", INICIO_BASE, dias_secado_cereza=3)).status_code == 200


# ---------- Venta ----------


def _venta(inicio, fin=None):
    datos = {"accion": "guardar", "fecha_inicio": _dia(inicio), "comprador": "Tostaduría La Ermita", "precio_kg": 30000}
    if fin is not None:
        datos.update({"accion": "completar", "fecha_fin": _dia(fin), "kg_vendidos": 200})
    return datos


def test_venta_normal(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia, dias_cata=120)
    assert _guardar(cliente, lote_id, "venta", _venta(115, 110)).status_code == 200


def test_la_venta_puede_empezar_mucho_despues_de_la_cata(cliente, productor, bd_limpia):
    """Sin espera máxima: el pergamino seco reposa y se almacena meses."""
    lote_id = _catado(cliente, bd_limpia, dias_cata=120)
    assert _guardar(cliente, lote_id, "venta", _venta(5)).status_code == 200


@pytest.mark.parametrize(("duracion", "estado"), [(90, 200), (91, 400)])
def test_duracion_maxima_de_la_venta(cliente, productor, bd_limpia, duracion, estado):
    lote_id = _catado(cliente, bd_limpia, dias_cata=120)
    respuesta = _guardar(cliente, lote_id, "venta", _venta(120, 120 - duracion))
    assert respuesta.status_code == estado, respuesta.get_json()
    if estado == 400:
        assert _errores(respuesta) == {"fecha_fin": "La venta no puede durar más de 90 días."}


# ---------- Constantes y datos de demostración ----------


def test_limites_para_las_plantillas():
    limites = catalogos.limites_fechas()
    assert limites == {
        "antiguedad_cosecha": 180,
        "duracion_cosecha": 7,
        "espera": {"beneficio": 1, "secado": 2},
        "duracion": {
            "beneficio": {"lavado": [0, 5], "honey": [0, 2], "natural": [7, 60]},
            "secado": [1, 60],
            "venta": [0, 90],
        },
        "tolerancia_dias": 1,
    }


@pytest.mark.parametrize("ruta", ["/lotes/registrar", "/etapas/registrar"])
def test_los_formularios_reciben_los_limites(cliente, productor, bd_limpia, ruta):
    """El JS lee min y max de `data-limites`: las cifras no se repiten en el JavaScript."""
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200
    coincidencia = re.search(r"data-limites='([^']*)'", respuesta.get_data(as_text=True))
    assert coincidencia, "falta data-limites en el formulario"
    assert json.loads(html.unescape(coincidencia.group(1))) == catalogos.limites_fechas()


@pytest.mark.parametrize("referencia", [date(2026, 12, 3), date(2028, 2, 29)])
def test_la_demo_cumple_los_limites(referencia):
    """armar_lote llama a revisar_limites: lanzaría ValueError si un lote no cumple."""
    for indice in range(len(LOTES)):
        lote = armar_lote(indice, referencia, {}, {"_id": ObjectId(), "nombre": "Catadora"})
        assert lote["etapas"]["cosecha"]["fecha_inicio"] <= lote["creado_en"]
