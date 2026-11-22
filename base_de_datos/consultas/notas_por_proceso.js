// Generado por herramientas/crear_colecciones.py desde aplicacion/servicios/reportes.py;
// no editar a mano (modelo de datos, sección 8).
//
// 8.7 ¿Qué notas de sabor salen más en cada proceso?
// Sin pantalla en la app: consulta de ejemplo con $unwind sobre el arreglo cata.notas.
// Índice: lotes_cata_fecha (cata.fecha); para un productor, también lotes_productor_actividad.
//
// Uso en mongosh (o en la terminal de Compass): use <nombre_de_la_base>
// y luego load("notas_por_proceso.js"), o pegar el archivo completo. El arreglo `pipeline`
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
  {"$unwind": "$cata.notas"},
  {"$group": {"_id": {"proceso": "$proceso", "nota": "$cata.notas"}, "veces": {"$sum": 1}}},
  {"$sort": {"_id.proceso": 1, "veces": -1, "_id.nota": 1}},
  {"$project": {"_id": 0, "proceso": "$_id.proceso", "nota": "$_id.nota", "veces": 1}},
];

printjson(db.lotes.aggregate(pipeline).toArray());
