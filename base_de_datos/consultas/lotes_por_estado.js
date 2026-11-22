// Generado por herramientas/crear_colecciones.py desde aplicacion/servicios/reportes.py;
// no editar a mano (modelo de datos, sección 8).
//
// 8.4 ¿Cuántos lotes hay en cada estado?
// Foto del día, sin rango. El $in con los cinco estados no descarta ningún lote,
// pero permite contar desde el índice sin leer los documentos.
// Índice: lotes_estado_actividad (estado); para un productor, lotes_productor_actividad.
//
// Uso en mongosh (o en la terminal de Compass): use <nombre_de_la_base>
// y luego load("lotes_por_estado.js"), o pegar el archivo completo. El arreglo `pipeline`
// también se puede pegar en la pestaña Aggregations de Compass, cambiando las variables.
// Se usa var (no const) para poder cargar varios archivos en la misma sesión.

// Administrador: {}. Productor: { productor_id: ObjectId("<id del productor>") }.
var alcance = {};

var pipeline = [
  {
    "$match": {
      ...alcance,
      "estado": {"$in": ["en_proceso", "listo_para_cata", "catado", "en_venta", "vendido"]},
    },
  },
  {"$group": {"_id": "$estado", "lotes": {"$sum": 1}}},
  {"$project": {"_id": 0, "estado": "$_id", "lotes": 1}},
];

printjson(db.lotes.aggregate(pipeline).toArray());
