"""Reportes con pipelines de agregación (modelo de datos, sección 8).

Cada reporte es un pipeline sobre `lotes` que se arma con una función
`pipeline_*`. La app y los archivos de `base_de_datos/consultas/` usan las
mismas funciones (herramientas/crear_colecciones.py los exporta y una prueba
comprueba que estén al día), así que lo que se corre en Compass o mongosh
durante la presentación es exactamente lo que corre la aplicación.

Alcance por rol, dentro del propio pipeline:
- Administrador: `alcance = {}`, ve todos los lotes.
- Productor: `alcance = {"productor_id": <de la sesión>}`. Va en el primer
  `$match`, así que el productor nunca agrega datos de otros.
- Catador: no tiene reportes (la ruta responde 403).

Redondeo: el `$round` de MongoDB redondea al par («banker's rounding»:
85,005 → 85,0). El proyecto redondea con 0,5 hacia arriba, igual que el total
de la venta, así que los pipelines devuelven sumas y conteos exactos y Python
redondea con Decimal y ROUND_HALF_UP. La fila «Todos» sale de las mismas sumas.
Los porcentajes de 8.4 se reparten por mayor residuo para que sumen 100.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from aplicacion.catalogos import (
    ESTADO_LISTO_PARA_CATA,
    ESTADO_VENDIDO,
    ESTADOS_LOTE,
    ETAPA_COMPLETADA,
    ROL_PRODUCTOR,
)
from aplicacion.seguridad.validacion import Campo, ErrorValidacion, validar
from aplicacion.servicios.lotes import PROYECCION_LOTE_LISTA
from aplicacion.utilidades import fechas

# Desfase fijo de Colombia (sin horario de verano), igual que fechas.ZONA_COLOMBIA.
# No depende de la base de zonas horarias del servidor de MongoDB.
ZONA_MONGO = "-05:00"

# Rango por defecto: del día 1 del mes de hace cinco meses hasta hoy (seis meses
# de calendario, como la captura 34: «1 jun – 19 nov 2026»).
MESES_POR_DEFECTO = 6

ESQUEMA_RANGO = {
    "desde": Campo(date, obligatorio=False),
    "hasta": Campo(date, obligatorio=False),
}

CENTESIMA = Decimal("0.01")
UNIDAD = Decimal("1")


# ---------- Pipelines ----------
# alcance: {} o {"productor_id": ...}. desde y hasta_exclusivo: datetime UTC.


def pipeline_puntaje_por_municipio(alcance, desde, hasta_exclusivo):
    """8.1 ¿Qué municipio saca mejor puntaje? Lotes catados en el rango, vendidos incluidos."""
    return [
        {"$match": {**alcance, "cata.fecha": {"$gte": desde, "$lt": hasta_exclusivo}}},
        {"$group": {
            "_id": "$origen.municipio",
            "lotes_catados": {"$sum": 1},
            "suma_puntajes": {"$sum": "$cata.puntaje"},
        }},
        {"$project": {
            "_id": 0,
            "municipio": "$_id",
            "lotes_catados": 1,
            "suma_puntajes": 1,
            # Sin redondear: sirve para ordenar y para leerlo en Compass.
            "puntaje_promedio": {"$divide": ["$suma_puntajes", "$lotes_catados"]},
        }},
        {"$sort": {"puntaje_promedio": -1, "municipio": 1}},
    ]


def _match_ventas(alcance, desde, hasta_exclusivo):
    return {"$match": {
        **alcance,
        "etapas.venta.estado": ETAPA_COMPLETADA,
        "etapas.venta.fecha_fin": {"$gte": desde, "$lt": hasta_exclusivo},
    }}


def pipeline_kilos_por_mes(alcance, desde, hasta_exclusivo):
    """8.2 ¿Cuántos kilos se vendieron cada mes? Ventas completadas, por mes de Colombia."""
    return [
        _match_ventas(alcance, desde, hasta_exclusivo),
        {"$group": {
            "_id": {
                "anio": {"$year": {"date": "$etapas.venta.fecha_fin", "timezone": ZONA_MONGO}},
                "mes": {"$month": {"date": "$etapas.venta.fecha_fin", "timezone": ZONA_MONGO}},
            },
            "ventas": {"$sum": 1},
            "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"},
        }},
        {"$project": {"_id": 0, "anio": "$_id.anio", "mes": "$_id.mes", "ventas": 1, "kg_vendidos": 1}},
        {"$sort": {"anio": 1, "mes": 1}},
    ]


def pipeline_precio_por_proceso(alcance, desde, hasta_exclusivo):
    """8.3 ¿Qué proceso se paga mejor? Ingresos y kilos por proceso (precio ponderado por kilos)."""
    return [
        _match_ventas(alcance, desde, hasta_exclusivo),
        {"$group": {
            "_id": "$proceso",
            "ventas": {"$sum": 1},
            "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"},
            "ingresos": {"$sum": "$etapas.venta.total"},
        }},
        {"$project": {"_id": 0, "proceso": "$_id", "ventas": 1, "kg_vendidos": 1, "ingresos": 1}},
        {"$sort": {"kg_vendidos": -1, "proceso": 1}},
    ]


def pipeline_lotes_por_estado(alcance):
    """8.4 ¿Cuántos lotes hay en cada estado? Foto del día, sin rango.

    El `$in` con todos los estados no descarta ningún lote (el validador solo
    admite esos cinco), pero le permite al planificador usar el índice
    lotes_estado_actividad: el conteo sale del índice, sin leer los documentos.
    """
    return [
        {"$match": {**alcance, "estado": {"$in": list(ESTADOS_LOTE)}}},
        {"$group": {"_id": "$estado", "lotes": {"$sum": 1}}},
        {"$project": {"_id": 0, "estado": "$_id", "lotes": 1}},
    ]


def pipeline_notas_por_proceso(alcance, desde, hasta_exclusivo):
    """8.7 Notas de sabor más frecuentes por proceso, con $unwind sobre el arreglo de notas."""
    return [
        {"$match": {**alcance, "cata.fecha": {"$gte": desde, "$lt": hasta_exclusivo}}},
        {"$unwind": "$cata.notas"},
        {"$group": {"_id": {"proceso": "$proceso", "nota": "$cata.notas"}, "veces": {"$sum": 1}}},
        {"$sort": {"_id.proceso": 1, "veces": -1, "_id.nota": 1}},
        {"$project": {"_id": 0, "proceso": "$_id.proceso", "nota": "$_id.nota", "veces": 1}},
    ]


# Filas de «Lotes recientes» del panel.
RECIENTES_PANEL = 5


def pipeline_panel(alcance, inicio_mes, inicio_mes_siguiente):
    """8.5 Cifras del panel del administrador y del productor, en una sola ida a la base.

    Para el productor, el `$match` con su productor_id va antes del `$facet` y usa
    el índice lotes_productor_actividad. Para el administrador el `$match` queda
    vacío: los sub-pipelines de un `$facet` no usan índices, así que hace COLLSCAN.
    Se acepta porque el panel necesita de todos modos todos los lotes (activos,
    recientes y los del mes), son cientos y es una sola consulta en vez de cinco.
    Las sumas salen exactas; Python divide y redondea (sección 8).
    """
    return [
        {"$match": {**alcance}},
        {"$facet": {
            # «Lotes activos: 37, en 22 fincas»
            "activos": [
                {"$match": {"estado": {"$ne": ESTADO_VENDIDO}}},
                {"$group": {"_id": None, "lotes": {"$sum": 1}, "fincas": {"$addToSet": "$finca_id"}}},
                {"$project": {"_id": 0, "lotes": 1, "fincas": {"$size": "$fincas"}}},
            ],
            # «Catados este mes: 14, promedio 85,10» (también los ya vendidos)
            "catados_mes": [
                {"$match": {"cata.fecha": {"$gte": inicio_mes, "$lt": inicio_mes_siguiente}}},
                {"$group": {"_id": None, "lotes": {"$sum": 1}, "suma_puntajes": {"$sum": "$cata.puntaje"}}},
                {"$project": {"_id": 0}},
            ],
            # «Kg vendidos este mes: 3.412, 9 ventas»
            "vendido_mes": [
                {"$match": {
                    "etapas.venta.estado": ETAPA_COMPLETADA,
                    "etapas.venta.fecha_fin": {"$gte": inicio_mes, "$lt": inicio_mes_siguiente},
                }},
                {"$group": {"_id": None, "ventas": {"$sum": 1}, "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"}}},
                {"$project": {"_id": 0}},
            ],
            # «4 lotes esperan cata. El más antiguo, CAU-2026-0161, desde el 10 nov.»
            # El mismo filtro y el mismo orden de servicios/catas.py.
            "esperan_cata": [
                {"$match": {"estado": ESTADO_LISTO_PARA_CATA, "cata": {"$exists": False}}},
                {"$sort": {"etapas.secado.fecha_fin": 1, "codigo": 1}},
                {"$group": {
                    "_id": None,
                    "lotes": {"$sum": 1},
                    "mas_antiguo": {"$first": "$codigo"},
                    "desde": {"$first": "$etapas.secado.fecha_fin"},
                }},
                {"$project": {"_id": 0}},
            ],
            # Tabla «Lotes recientes»: el mismo orden de la lista de lotes.
            "recientes": [
                {"$sort": {"actualizado_en": -1, "_id": -1}},
                {"$limit": RECIENTES_PANEL},
                {"$project": dict(PROYECCION_LOTE_LISTA)},
            ],
        }},
    ]


# ---------- Redondeo ----------


def a_decimal(valor, cuanto=CENTESIMA):
    """Suma de valores con hasta 2 decimales → Decimal exacto.

    Sumar doubles deja ruido binario (172.01 puede llegar como 172.00999…);
    se cuantiza a la centésima antes de dividir para que no cambie el redondeo.
    """
    return Decimal(repr(float(valor))).quantize(cuanto, rounding=ROUND_HALF_UP)


def redondear_mitad_arriba(valor, cuanto=UNIDAD):
    """Decimal → redondeado con 0,5 hacia arriba (no al par, como $round)."""
    return valor.quantize(cuanto, rounding=ROUND_HALF_UP)


def _promedio_puntaje(suma, lotes):
    return float(redondear_mitad_arriba(a_decimal(suma) / lotes, CENTESIMA))


def _precio(ingresos, kg):
    if kg == 0:
        return None
    return int(redondear_mitad_arriba(Decimal(int(ingresos)) / kg))


def _kilos(kg):
    return int(redondear_mitad_arriba(kg))


def porcentajes_que_suman_100(conteos):
    """Porcentajes enteros que suman exactamente 100, por el método del mayor residuo.

    Redondear cada uno por separado puede dar 99 o 102. Aquí se toma el piso de
    cada porcentaje y los puntos que faltan se reparten, uno por uno, a los de
    mayor parte decimal. Si empatan, gana el primero en el orden recibido (el de
    ESTADOS_LOTE). Todo con enteros: c·100 // total es el piso y c·100 % total,
    la parte decimal multiplicada por el total, así que no hay errores de redondeo.
    Sin lotes, todos son 0.
    """
    conteos = list(conteos)
    total = sum(conteos)
    if total == 0:
        return [0] * len(conteos)
    porcentajes = [conteo * 100 // total for conteo in conteos]
    residuos = [conteo * 100 % total for conteo in conteos]
    faltan = 100 - sum(porcentajes)
    orden = sorted(range(len(conteos)), key=lambda i: (-residuos[i], i))
    for i in orden[:faltan]:
        porcentajes[i] += 1
    return porcentajes


# ---------- Rango ----------


def _restar_meses(dia, meses):
    indice = dia.year * 12 + (dia.month - 1) - meses
    return date(indice // 12, indice % 12 + 1, 1)


def leer_rango(parametros):
    """?desde=&hasta= (AAAA-MM-DD) → (desde, hasta) como date, con los valores por defecto."""
    datos = validar(parametros, ESQUEMA_RANGO)
    hoy = fechas.hoy_colombia()
    hasta = datos.get("hasta") or hoy
    desde = datos.get("desde") or _restar_meses(hasta, MESES_POR_DEFECTO - 1)
    errores = {}
    if hasta > hoy:
        errores["hasta"] = "La fecha no puede ser futura."
    if desde > hasta:
        errores["desde"] = "Debe ser igual o anterior a la fecha «Hasta»."
    if errores:
        raise ErrorValidacion(errores)
    return desde, hasta


def limites_utc(desde, hasta):
    """Días de Colombia → (desde, hasta_exclusivo) en UTC: el fin es la medianoche del día siguiente."""
    return fechas.a_fecha_utc(desde), fechas.a_fecha_utc(hasta + timedelta(days=1))


def alcance_de(usuario):
    """El filtro de propietario que va dentro del primer $match."""
    if usuario["rol"] == ROL_PRODUCTOR:
        return {"productor_id": usuario["productor_id"]}
    return {}


# ---------- Reportes ----------


def puntaje_por_municipio(bd, alcance, desde_utc, hasta_utc):
    filas = []
    suma_total = Decimal(0)
    lotes_total = 0
    for fila in bd.lotes.aggregate(pipeline_puntaje_por_municipio(alcance, desde_utc, hasta_utc)):
        suma = a_decimal(fila["suma_puntajes"])
        suma_total += suma
        lotes_total += fila["lotes_catados"]
        filas.append({
            "municipio": fila["municipio"],
            "lotes_catados": fila["lotes_catados"],
            "puntaje_promedio": _promedio_puntaje(fila["suma_puntajes"], fila["lotes_catados"]),
        })
    # El pipeline ordena por el promedio exacto; aquí se reordena por el redondeado
    # mostrado (con el municipio para desempatar), para que la tabla no se vea desordenada.
    filas.sort(key=lambda f: (-f["puntaje_promedio"], f["municipio"]))
    total = {
        "lotes_catados": lotes_total,
        "puntaje_promedio": (
            float(redondear_mitad_arriba(suma_total / lotes_total, CENTESIMA)) if lotes_total else None
        ),
    }
    return {"filas": filas, "total": total}


def _meses_del_rango(desde, hasta):
    anio, mes = desde.year, desde.month
    while (anio, mes) <= (hasta.year, hasta.month):
        yield anio, mes
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)


def _ultimo_dia(anio, mes):
    siguiente = date(anio + 1, 1, 1) if mes == 12 else date(anio, mes + 1, 1)
    return (siguiente - timedelta(days=1)).day


def kilos_por_mes(bd, alcance, desde, hasta, desde_utc, hasta_utc):
    """Un mes por fila, también los meses sin ventas (en 0), con el Total."""
    encontrados = {
        (fila["anio"], fila["mes"]): fila
        for fila in bd.lotes.aggregate(pipeline_kilos_por_mes(alcance, desde_utc, hasta_utc))
    }
    filas = []
    kg_total = Decimal(0)
    ventas_total = 0
    meses = list(_meses_del_rango(desde, hasta))
    for anio, mes in meses:
        fila = encontrados.get((anio, mes), {"ventas": 0, "kg_vendidos": 0})
        kg = a_decimal(fila["kg_vendidos"])
        kg_total += kg
        ventas_total += fila["ventas"]
        filas.append({
            "anio": anio,
            "mes": mes,
            "ventas": fila["ventas"],
            "kg_vendidos": _kilos(kg),
            # «Noviembre (al 19)» o «Junio (desde el 15)» cuando el rango corta el mes.
            "desde_dia": desde.day if (anio, mes) == (desde.year, desde.month) and desde.day != 1 else None,
            "hasta_dia": (
                hasta.day
                if (anio, mes) == (hasta.year, hasta.month) and hasta.day != _ultimo_dia(anio, mes)
                else None
            ),
        })
    return {"filas": filas, "total": {"ventas": ventas_total, "kg_vendidos": _kilos(kg_total)}}


def precio_por_proceso(bd, alcance, desde_utc, hasta_utc):
    """Precio promedio por kg ponderado por kilos: ingresos ÷ kg vendidos, en pesos enteros."""
    filas = []
    kg_total = Decimal(0)
    ingresos_total = 0
    ventas_total = 0
    for fila in bd.lotes.aggregate(pipeline_precio_por_proceso(alcance, desde_utc, hasta_utc)):
        kg = a_decimal(fila["kg_vendidos"])
        ingresos = int(fila["ingresos"])
        kg_total += kg
        ingresos_total += ingresos
        ventas_total += fila["ventas"]
        filas.append({
            "proceso": fila["proceso"],
            "ventas": fila["ventas"],
            "kg_vendidos": _kilos(kg),
            "ingresos": ingresos,
            "precio_promedio": _precio(ingresos, kg),
        })
    total = {
        "ventas": ventas_total,
        "kg_vendidos": _kilos(kg_total),
        "ingresos": ingresos_total,
        "precio_promedio": _precio(ingresos_total, kg_total),
    }
    return {"filas": filas, "total": total}


def lotes_por_estado(bd, alcance):
    """Los cinco estados en el orden del proceso, con 0 si no hay lotes, y su porcentaje.

    Los porcentajes suman exactamente 100 (mayor residuo).
    """
    encontrados = {fila["estado"]: fila["lotes"] for fila in bd.lotes.aggregate(pipeline_lotes_por_estado(alcance))}
    conteos = [encontrados.get(estado, 0) for estado in ESTADOS_LOTE]
    total = sum(conteos)
    filas = [
        {"estado": estado, "lotes": lotes, "porcentaje": porcentaje}
        for estado, lotes, porcentaje in zip(ESTADOS_LOTE, conteos, porcentajes_que_suman_100(conteos), strict=True)
    ]
    return {"filas": filas, "total": {"lotes": total}, "fecha_corte": fechas.hoy_colombia().isoformat()}


def notas_por_proceso(bd, alcance, desde_utc, hasta_utc):
    """8.7: sin pantalla; queda como consulta de ejemplo (base_de_datos/consultas/notas_por_proceso.js)."""
    return list(bd.lotes.aggregate(pipeline_notas_por_proceso(alcance, desde_utc, hasta_utc)))


def generar(bd, usuario, parametros):
    """Los cuatro reportes de la pantalla «Reportes» (capturas 34 y 35)."""
    desde, hasta = leer_rango(parametros)
    desde_utc, hasta_utc = limites_utc(desde, hasta)
    alcance = alcance_de(usuario)
    return {
        "rango": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "municipios": puntaje_por_municipio(bd, alcance, desde_utc, hasta_utc),
        "meses": kilos_por_mes(bd, alcance, desde, hasta, desde_utc, hasta_utc),
        "procesos": precio_por_proceso(bd, alcance, desde_utc, hasta_utc),
        "estados": lotes_por_estado(bd, alcance),
    }
