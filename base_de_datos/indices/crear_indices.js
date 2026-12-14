// Generado por herramientas/crear_colecciones.py; no editar a mano.
// Crea los índices de Bitácora Cafetera (modelo de datos, sección 7).
// Uso en mongosh: use <nombre_de_la_base>  y luego  load("crear_indices.js")

// usuarios
db.usuarios.createIndex({"correo": 1}, {"name": "usuarios_correo_unico", "unique": true});
db.usuarios.createIndex({"productor_id": 1}, {"name": "usuarios_productor_unico", "unique": true, "partialFilterExpression": {"productor_id": {"$exists": true}}});

// productores
db.productores.createIndex({"documento": 1}, {"name": "productores_documento_unico", "unique": true});

// fincas
db.fincas.createIndex({"productor_id": 1, "nombre": 1}, {"name": "fincas_productor_nombre_unico", "unique": true, "collation": {"locale": "es", "strength": 1}});

// lotes
db.lotes.createIndex({"codigo": 1}, {"name": "lotes_codigo_unico", "unique": true});
db.lotes.createIndex({"productor_id": 1, "actualizado_en": -1}, {"name": "lotes_productor_actividad"});
db.lotes.createIndex({"estado": 1, "actualizado_en": -1}, {"name": "lotes_estado_actividad"});
db.lotes.createIndex({"origen.municipio": 1}, {"name": "lotes_municipio"});
db.lotes.createIndex({"proceso": 1}, {"name": "lotes_proceso"});
db.lotes.createIndex({"cata.catador_id": 1}, {"name": "lotes_catador"});
db.lotes.createIndex({"cata.fecha": 1}, {"name": "lotes_cata_fecha"});
db.lotes.createIndex({"etapas.venta.fecha_fin": 1}, {"name": "lotes_venta_fecha"});

// sesiones
db.sesiones.createIndex({"usuario_id": 1, "inicio": -1}, {"name": "sesiones_usuario"});
db.sesiones.createIndex({"inicio": 1}, {"name": "sesiones_inicio_ttl", "expireAfterSeconds": 28800});
