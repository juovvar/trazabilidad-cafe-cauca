// Generado por herramientas/crear_colecciones.py desde aplicacion/servicios/reportes.py;
// no editar a mano (modelo de datos, sección 8).
//
// 8.5 Cifras del panel del administrador y del productor
// Un solo aggregate con $facet: lotes activos y sus fincas, catados del mes (suma de puntajes),
// kilos vendidos del mes, lotes que esperan cata (el más antiguo) y los 5 lotes recientes.
// La app divide y redondea en Python con 0,5 hacia arriba: $round de MongoDB redondea al par.
// Los sub-pipelines de un $facet no usan índices. El administrador hace COLLSCAN: el panel
// necesita todos los lotes y es una sola ida a la base en vez de cinco.
// Índice: productor: lotes_productor_actividad, por el $match que va antes del $facet; administrador: ninguno.
//
// Uso en mongosh (o en la terminal de Compass): use <nombre_de_la_base>
// y luego load("panel.js"), o pegar el archivo completo. El arreglo `pipeline`
// también se puede pegar en la pestaña Aggregations de Compass, cambiando las variables.
// Se usa var (no const) para poder cargar varios archivos en la misma sesión.

// Mes actual: noviembre de 2026, en la medianoche de Colombia (05:00Z).
var inicio_mes = ISODate("2026-11-01T05:00:00Z");
var inicio_mes_siguiente = ISODate("2026-12-01T05:00:00Z");
// Administrador: {}. Productor: { productor_id: ObjectId("<id del productor>") }.
var alcance = {};

var pipeline = [
  {"$match": {...alcance}},
  {
    "$facet": {
      "activos": [
        {"$match": {"estado": {"$ne": "vendido"}}},
        {"$group": {"_id": null, "lotes": {"$sum": 1}, "fincas": {"$addToSet": "$finca_id"}}},
        {"$project": {"_id": 0, "lotes": 1, "fincas": {"$size": "$fincas"}}},
      ],
      "catados_mes": [
        {"$match": {"cata.fecha": {"$gte": inicio_mes, "$lt": inicio_mes_siguiente}}},
        {"$group": {"_id": null, "lotes": {"$sum": 1}, "suma_puntajes": {"$sum": "$cata.puntaje"}}},
        {"$project": {"_id": 0}},
      ],
      "vendido_mes": [
        {
          "$match": {
            "etapas.venta.estado": "completada",
            "etapas.venta.fecha_fin": {"$gte": inicio_mes, "$lt": inicio_mes_siguiente},
          },
        },
        {
          "$group": {
            "_id": null,
            "ventas": {"$sum": 1},
            "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"},
          },
        },
        {"$project": {"_id": 0}},
      ],
      "esperan_cata": [
        {"$match": {"estado": "listo_para_cata", "cata": {"$exists": false}}},
        {"$sort": {"etapas.secado.fecha_fin": 1, "codigo": 1}},
        {
          "$group": {
            "_id": null,
            "lotes": {"$sum": 1},
            "mas_antiguo": {"$first": "$codigo"},
            "desde": {"$first": "$etapas.secado.fecha_fin"},
          },
        },
        {"$project": {"_id": 0}},
      ],
      "recientes": [
        {"$sort": {"actualizado_en": -1, "_id": -1}},
        {"$limit": 5},
        {
          "$project": {
            "codigo": 1,
            "origen.finca": 1,
            "origen.municipio": 1,
            "origen.productor": 1,
            "proceso": 1,
            "etapas.beneficio.tipo_honey": 1,
            "estado": 1,
            "etapas.cosecha.estado": 1,
            "etapas.beneficio.estado": 1,
            "etapas.secado.estado": 1,
            "etapas.venta.estado": 1,
            "actualizado_en": 1,
          },
        },
      ],
    },
  },
];

printjson(db.lotes.aggregate(pipeline).toArray());
