// Generado por herramientas/crear_colecciones.py desde aplicacion/servicios/reportes.py;
// no editar a mano (modelo de datos, sección 8).
//
// 8.3 ¿Qué proceso se paga mejor?
// Kilos e ingresos por proceso. Precio promedio = ingresos / kg (ponderado por kilos):
// un promedio simple de precios haría pesar igual una venta de 10 kg y una de 500 kg.
// Índice: lotes_venta_fecha (etapas.venta.fecha_fin); para un productor, también lotes_productor_actividad.
//
// Uso en mongosh (o en la terminal de Compass): use <nombre_de_la_base>
// y luego load("precio_por_proceso.js"), o pegar el archivo completo. El arreglo `pipeline`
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
      "_id": "$proceso",
      "ventas": {"$sum": 1},
      "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"},
      "ingresos": {"$sum": "$etapas.venta.total"},
    },
  },
  {"$project": {"_id": 0, "proceso": "$_id", "ventas": 1, "kg_vendidos": 1, "ingresos": 1}},
  {"$sort": {"kg_vendidos": -1, "proceso": 1}},
];

printjson(db.lotes.aggregate(pipeline).toArray());
