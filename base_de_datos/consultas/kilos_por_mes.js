// Generado por herramientas/crear_colecciones.py desde aplicacion/servicios/reportes.py;
// no editar a mano (modelo de datos, sección 8).
//
// 8.2 ¿Cuántos kilos se vendieron cada mes?
// Ventas completadas en el rango, agrupadas por el mes de Colombia (UTC-5) de la fecha de venta.
// La app rellena con 0 los meses sin ventas y redondea los kilos a entero.
// Índice: lotes_venta_fecha (etapas.venta.fecha_fin); para un productor, también lotes_productor_actividad.
//
// Uso en mongosh (o en la terminal de Compass): use <nombre_de_la_base>
// y luego load("kilos_por_mes.js"), o pegar el archivo completo. El arreglo `pipeline`
// también se puede pegar en la pestaña Aggregations de Compass, cambiando las variables.
// Se usa var (no const) para poder cargar varios archivos en la misma sesión.

// Rango: del 1 jun al 19 nov 2026, en la medianoche de Colombia (05:00Z).
// hasta_exclusivo es el día siguiente a «hasta».
var desde = ISODate("2026-06-01T05:00:00Z");
var hasta_exclusivo = ISODate("2026-11-20T05:00:00Z");
// Administrador: {}. Productor: { productor_id: ObjectId("<id del productor>") }.
var alcance = {};

var pipeline = [
  {
    "$match": {
      ...alcance,
      "etapas.venta.estado": "completada",
      "etapas.venta.fecha_fin": {"$gte": desde, "$lt": hasta_exclusivo},
    },
  },
  {
    "$group": {
      "_id": {
        "anio": {"$year": {"date": "$etapas.venta.fecha_fin", "timezone": "-05:00"}},
        "mes": {"$month": {"date": "$etapas.venta.fecha_fin", "timezone": "-05:00"}},
      },
      "ventas": {"$sum": 1},
      "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"},
    },
  },
  {"$project": {"_id": 0, "anio": "$_id.anio", "mes": "$_id.mes", "ventas": 1, "kg_vendidos": 1}},
  {"$sort": {"anio": 1, "mes": 1}},
];

printjson(db.lotes.aggregate(pipeline).toArray());
