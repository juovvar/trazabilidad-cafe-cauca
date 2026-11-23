"""Panel de cada rol (paso 7b; modelo de datos, sección 8.5). Solo lectura.

- Administrador: un solo `$facet` sobre todos los lotes (pipeline_panel con
  alcance vacío) y una agregación sobre `productores` para «Productores activos».
- Productor: el mismo `$facet`, con su productor_id (de la sesión) en el `$match`
  que va antes; usa el índice lotes_productor_actividad.
- Catador: solo cifras a ciegas. Nunca corre el `$facet` (sus filas llevan el
  origen): los pendientes salen de servicios/catas.py (PROYECCION_CATA_CIEGA y
  _para_catador) y sus catas, de un conteo por cata.catador_id (índice lotes_catador).

Los promedios y los kilos se redondean en Python con 0,5 hacia arriba, igual
que en los reportes.
"""

from datetime import date

from aplicacion.catalogos import ROL_ADMINISTRADOR, ROL_CATADOR
from aplicacion.servicios import catas as servicio_catas
from aplicacion.servicios.lotes import _para_lista
from aplicacion.servicios.reportes import (
    CENTESIMA,
    a_decimal,
    alcance_de,
    pipeline_panel,
    redondear_mitad_arriba,
)
from aplicacion.utilidades import fechas

# Pendientes que muestra el panel del catador (captura 31); «Ver los N» lleva a todos.
PENDIENTES_PANEL = 3


def limites_del_mes(hoy):
    """Mes de Colombia de `hoy` → (inicio, inicio del mes siguiente) en UTC."""
    inicio = date(hoy.year, hoy.month, 1)
    siguiente = date(hoy.year + 1, 1, 1) if hoy.month == 12 else date(hoy.year, hoy.month + 1, 1)
    return fechas.a_fecha_utc(inicio), fechas.a_fecha_utc(siguiente)


def pipeline_productores():
    """«Productores activos: 26 de 29 registrados», en una sola agregación."""
    return [
        {"$group": {
            "_id": None,
            "registrados": {"$sum": 1},
            "activos": {"$sum": {"$cond": ["$activo", 1, 0]}},
        }},
        {"$project": {"_id": 0}},
    ]


def pipeline_mis_catas(catador_id, inicio_mes, inicio_mes_siguiente):
    """Catas del catador en sesión: cuántas en total y cuántas este mes. Solo conteos."""
    en_el_mes = {"$and": [
        {"$gte": ["$cata.fecha", inicio_mes]},
        {"$lt": ["$cata.fecha", inicio_mes_siguiente]},
    ]}
    return [
        {"$match": {"cata.catador_id": catador_id}},
        {"$group": {
            "_id": None,
            "total": {"$sum": 1},
            "este_mes": {"$sum": {"$cond": [en_el_mes, 1, 0]}},
        }},
        {"$project": {"_id": 0}},
    ]


def _primero(lista, vacio):
    """Cada faceta devuelve un arreglo; sin documentos, los valores en cero."""
    return lista[0] if lista else vacio


def _panel_con_lotes(bd, usuario, inicio, siguiente):
    resultado = next(bd.lotes.aggregate(pipeline_panel(alcance_de(usuario), inicio, siguiente)))
    es_administrador = usuario["rol"] == ROL_ADMINISTRADOR

    catados = _primero(resultado["catados_mes"], {"lotes": 0, "suma_puntajes": 0})
    vendido = _primero(resultado["vendido_mes"], {"ventas": 0, "kg_vendidos": 0})
    esperan = _primero(resultado["esperan_cata"], {"lotes": 0, "mas_antiguo": None, "desde": None})
    promedio = None
    if catados["lotes"]:
        promedio = float(redondear_mitad_arriba(a_decimal(catados["suma_puntajes"]) / catados["lotes"], CENTESIMA))

    panel = {
        "activos": _primero(resultado["activos"], {"lotes": 0, "fincas": 0}),
        "catados_mes": {"lotes": catados["lotes"], "puntaje_promedio": promedio},
        "vendido_mes": {
            "ventas": vendido["ventas"],
            "kg_vendidos": int(redondear_mitad_arriba(a_decimal(vendido["kg_vendidos"]))),
        },
        "esperan_cata": {
            "lotes": esperan["lotes"],
            "mas_antiguo": esperan["mas_antiguo"],
            "desde": esperan["desde"],
        },
        # El nombre del productor solo sale en el panel del administrador.
        "recientes": [_para_lista(lote, es_administrador) for lote in resultado["recientes"]],
    }
    if es_administrador:
        panel["productores"] = _primero(list(bd.productores.aggregate(pipeline_productores())), {
            "registrados": 0,
            "activos": 0,
        })
    return panel


def _panel_catador(bd, usuario, inicio, siguiente):
    """Todo a ciegas: los lotes salen de _para_catador y sus catas son solo conteos."""
    pendientes = servicio_catas.listar_pendientes(bd, {})
    mis_catas = _primero(
        list(bd.lotes.aggregate(pipeline_mis_catas(usuario["_id"], inicio, siguiente))),
        {"total": 0, "este_mes": 0},
    )
    return {
        "por_catar": pendientes["total_general"],
        "mas_antiguo": pendientes["mas_antiguo"],
        "pendientes": pendientes["lotes"][:PENDIENTES_PANEL],
        "mis_catas": {"este_mes": mis_catas["este_mes"], "total": mis_catas["total"]},
    }


def generar(bd, usuario):
    hoy = fechas.hoy_colombia()
    inicio, siguiente = limites_del_mes(hoy)
    if usuario["rol"] == ROL_CATADOR:
        panel = _panel_catador(bd, usuario, inicio, siguiente)
    else:
        panel = _panel_con_lotes(bd, usuario, inicio, siguiente)
    return {"fecha_corte": hoy.isoformat(), **panel}
