// Generado por herramientas/crear_colecciones.py desde aplicacion/servicios/reportes.py;
// no editar a mano (modelo de datos, sección 8).
//
// 8.1 ¿Qué municipio saca mejor puntaje?
// Puntaje promedio por municipio de los lotes catados en el rango (también los vendidos).
// La app redondea el promedio en Python con 0,5 hacia arriba: $round de MongoDB redondea al par.
// Índice: lotes_cata_fecha (cata.fecha); para un productor, también lotes_productor_actividad.
//
// Uso en mongosh (o en la terminal de Compass): use <nombre_de_la_base>
// y luego load("puntaje_por_municipio.js"), o pegar el archivo completo. El arreglo `pipeline`
// también se puede pegar en la pestaña Aggregations de Compass, cambiando las variables.
// Se usa var (no const) para poder cargar varios archivos en la misma sesión.

// Rango: del 1 jun al 19 nov 2026, en la medianoche de Colombia (05:00Z).
// hasta_exclusivo es el día siguiente a «hasta».
var desde = ISODate("2026-06-01T05:00:00Z");
var hasta_exclusivo = ISODate("2026-11-20T05:00:00Z");
// Administrador: {}. Productor: { productor_id: ObjectId("<id del productor>") }.
var alcance = {};

var pipeline = [
  {"$match": {...alcance, "cata.fecha": {"$gte": desde, "$lt": hasta_exclusivo}}},
  {
    "$group": {
      "_id": "$origen.municipio",
      "lotes_catados": {"$sum": 1},
      "suma_puntajes": {"$sum": "$cata.puntaje"},
    },
  },
  {
    "$project": {
      "_id": 0,
      "municipio": "$_id",
      "lotes_catados": 1,
      "suma_puntajes": 1,
      "puntaje_promedio": {"$divide": ["$suma_puntajes", "$lotes_catados"]},
    },
  },
  {"$sort": {"puntaje_promedio": -1, "municipio": 1}},
];

printjson(db.lotes.aggregate(pipeline).toArray());
