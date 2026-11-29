"""Cata a ciegas (modelo de datos, secciones 2.4, 5.1 y 9.3; flujos.md, caso 8).

- Catador: ve todos los lotes `listo_para_cata` (no hay asignación) y sus
  propias catas realizadas, siempre a ciegas: nunca recibe el productor, la
  finca, la vereda, el municipio ni la altura.
- Administrador: consulta las catas registradas, con su origen (solo lectura).
- Productor: ve la cata en el detalle de sus lotes (servicios/lotes.py).

Cata a ciegas con doble lista blanca:
1. Toda consulta del catador usa `PROYECCION_CATA_CIEGA`, que es de inclusión:
   un campo nuevo en el lote no le llega por accidente.
2. La respuesta se arma en `_para_catador()`, que copia solo las claves
   permitidas. Aunque alguien ampliara la proyección por error, nada más saldría.

Registrar la cata es atómico: la condición completa (lote listo y sin cata)
va en el filtro del update_one, y en la misma escritura el lote pasa a
`catado`. Si dos catadores guardan a la vez, solo uno coincide con el filtro.
Una cata registrada no se corrige en la app: un error excepcional lo corrige
la cooperativa por Compass con `bitacora_admin` (modelo de datos, sección 5.3).
"""

import re

from aplicacion.catalogos import MAXIMO_OBSERVACIONES, MAXIMO_OBSERVACIONES_DEMO, NOTAS_SABOR
from aplicacion.seguridad.validacion import Campo, validar
from aplicacion.utilidades import fechas
from aplicacion.utilidades.errores import ErrorApi

ESTADO_LISTO = "listo_para_cata"
ESTADO_CATADO = "catado"

# Muestra de cata «350 g» (modelo de datos, sección 2.6).
MUESTRA_CATA_G = 350

# De inclusión (modelo de datos, sección 9.3). Sin origen, productor_id ni finca_id.
PROYECCION_CATA_CIEGA = {
    "_id": 1,
    "codigo": 1,
    "proceso": 1,
    "variedad": 1,
    "etapas.beneficio.tipo_honey": 1,  # «Honey rojo · Caturra»
    "etapas.secado.humedad_final": 1,
    "etapas.secado.fecha_fin": 1,  # «Listo desde 10 nov»
}
# «Catas realizadas»: lo mismo más el resultado de su propia cata.
PROYECCION_CATA_REALIZADA = {
    **PROYECCION_CATA_CIEGA,
    "cata.puntaje": 1,
    "cata.clasificacion": 1,
    "cata.notas": 1,
    "cata.fecha": 1,
}
# Vista «Catas» del administrador: él sí ve el origen.
PROYECCION_CATA_ADMIN = {
    "codigo": 1,
    "origen.finca": 1,
    "origen.municipio": 1,
    "origen.productor": 1,
    "proceso": 1,
    "etapas.beneficio.tipo_honey": 1,
    "estado": 1,
    "cata.puntaje": 1,
    "cata.clasificacion": 1,
    "cata.catador_nombre": 1,
    "cata.fecha": 1,
}

# Lista blanca de «Registrar cata». clasificacion, catador_id, catador_nombre
# y fecha los pone el backend: si llegan en el cuerpo, se rechazan (400).
ESQUEMA_CATA_ENTRADA = {
    "puntaje": Campo(float, minimo=0, maximo=100, decimales=2),
    "notas": Campo(list, obligatorio=False, maximo=len(NOTAS_SABOR), opciones=NOTAS_SABOR),
    "observaciones": Campo(str, obligatorio=False, maximo=MAXIMO_OBSERVACIONES),
}

LARGO_BUSQUEDA = 40
ESQUEMA_BUSQUEDA = {"q": Campo(str, obligatorio=False, maximo=LARGO_BUSQUEDA)}

MENSAJE_NO_ENCONTRADO = "No se encontró el lote."
MENSAJE_YA_CATADO = "Este lote ya fue catado."
MENSAJE_NO_LISTO = "Este lote no está listo para cata."


# ---------- Clasificación ----------


def clasificar(puntaje):
    """Puntaje SCA → clasificación: < 80, 80–84,99, 85–89,99 y 90–100."""
    if puntaje < 80:
        return "no_especial"
    if puntaje < 85:
        return "muy_bueno"
    if puntaje < 90:
        return "excelente"
    return "excepcional"


# ---------- Respuestas a ciegas ----------


def _para_catador(lote):
    """Lote a ciegas: solo estas claves, sea cual sea la proyección usada."""
    etapas = lote.get("etapas", {})
    fila = {
        "_id": lote["_id"],
        "codigo": lote["codigo"],
        "proceso": lote["proceso"],
        "tipo_honey": etapas.get("beneficio", {}).get("tipo_honey"),
        "variedad": lote["variedad"],
        "humedad_final": etapas.get("secado", {}).get("humedad_final"),
        "listo_desde": etapas.get("secado", {}).get("fecha_fin"),
        "muestra_g": MUESTRA_CATA_G,
    }
    return fila


def _cata_para_catador(cata):
    """Resultado de la cata para el catador: sin observaciones ni datos del catador."""
    return {
        "puntaje": cata["puntaje"],
        "clasificacion": cata["clasificacion"],
        "notas": list(cata.get("notas", [])),
        "fecha": cata["fecha"],
    }


def _filtro_busqueda(parametros):
    """Búsqueda solo por código: nunca por productor ni por finca. El texto se escapa."""
    filtros = validar(parametros, ESQUEMA_BUSQUEDA)
    if "q" not in filtros:
        return {}
    return {"codigo": {"$regex": re.escape(filtros["q"]), "$options": "i"}}


def _orden_listo(lote):
    """Del que más tiempo lleva esperando al más nuevo (con el código para desempatar)."""
    fin = lote.get("etapas", {}).get("secado", {}).get("fecha_fin")
    return (fin is None, fin or 0, lote["codigo"])


# ---------- Catador ----------


def listar_pendientes(bd, parametros):
    """Lotes listos para cata, a ciegas, del más antiguo al más nuevo.

    `total_general` y `mas_antiguo` son de todos los pendientes, con o sin búsqueda.
    """
    busqueda = _filtro_busqueda(parametros)
    base = {"estado": ESTADO_LISTO, "cata": {"$exists": False}}
    todos = sorted(bd.lotes.find(base, PROYECCION_CATA_CIEGA), key=_orden_listo)
    if busqueda:
        encontrados = sorted(bd.lotes.find({**base, **busqueda}, PROYECCION_CATA_CIEGA), key=_orden_listo)
    else:
        encontrados = todos
    lotes = [_para_catador(lote) for lote in encontrados]
    return {
        "lotes": lotes,
        "total": len(lotes),
        "total_general": len(todos),
        "mas_antiguo": _para_catador(todos[0]) if todos else None,
    }


def buscar_pendiente(bd, lote_id):
    """El lote a ciegas si está pendiente de cata; si no existe, ya se cató o no está listo, None."""
    lote = bd.lotes.find_one(
        {"_id": lote_id, "estado": ESTADO_LISTO, "cata": {"$exists": False}},
        PROYECCION_CATA_CIEGA,
    )
    return _para_catador(lote) if lote else None


def obtener_pendiente(bd, lote_id):
    lote = buscar_pendiente(bd, lote_id)
    if lote is None:
        # Inexistente, ya catado o no listo: la misma respuesta.
        raise ErrorApi(404, MENSAJE_NO_ENCONTRADO)
    return lote


def listar_realizadas(bd, usuario, parametros):
    """Catas del catador en sesión (índice lotes_catador), de la más reciente a la más antigua."""
    busqueda = _filtro_busqueda(parametros)
    base = {"cata.catador_id": usuario["_id"]}
    cursor = bd.lotes.find({**base, **busqueda}, PROYECCION_CATA_REALIZADA).sort(
        [("cata.fecha", -1), ("_id", -1)]
    )
    lotes = [{**_para_catador(lote), "cata": _cata_para_catador(lote["cata"])} for lote in cursor]
    return {"lotes": lotes, "total": len(lotes), "total_general": bd.lotes.count_documents(base)}


def maximo_observaciones(usuario):
    """Largo máximo de las observaciones: más corto en las cuentas de demostración.

    Lo usan la validación y la página «Registrar cata» (maxlength), así la regla
    vive en un solo lugar.
    """
    return MAXIMO_OBSERVACIONES_DEMO if usuario.get("es_demo") else MAXIMO_OBSERVACIONES


def _armar_cata(datos, usuario):
    esquema = {
        **ESQUEMA_CATA_ENTRADA,
        "observaciones": Campo(str, obligatorio=False, maximo=maximo_observaciones(usuario)),
    }
    datos = validar(datos, esquema)
    puntaje = float(datos["puntaje"])
    cata = {
        "puntaje": puntaje,  # double, aunque llegue como entero
        "clasificacion": clasificar(puntaje),
        "notas": datos.get("notas", []),
        "catador_id": usuario["_id"],
        "catador_nombre": usuario["nombre"],
        "fecha": fechas.ahora_utc(),
    }
    if "observaciones" in datos:
        cata["observaciones"] = datos["observaciones"]
    return cata


def registrar(bd, usuario, lote_id, datos):
    """Registra la cata y deja el lote `catado` en una sola escritura atómica.

    No hay lectura previa: la validación no depende del lote. Si el filtro no
    coincide, una segunda lectura solo elige la respuesta (404 o 409), sin
    datos del lote en el mensaje.
    """
    cata = _armar_cata(datos, usuario)
    resultado = bd.lotes.update_one(
        {"_id": lote_id, "estado": ESTADO_LISTO, "cata": {"$exists": False}},
        {"$set": {"cata": cata, "estado": ESTADO_CATADO, "actualizado_en": cata["fecha"]}},
    )
    if resultado.matched_count == 0:
        actual = bd.lotes.find_one({"_id": lote_id}, {"estado": 1, "cata": 1})
        if actual is None:
            raise ErrorApi(404, MENSAJE_NO_ENCONTRADO)
        if "cata" in actual:
            raise ErrorApi(409, MENSAJE_YA_CATADO, "ya_catado")
        raise ErrorApi(409, MENSAJE_NO_LISTO, "no_listo_para_cata")

    lote = bd.lotes.find_one({"_id": lote_id}, PROYECCION_CATA_CIEGA)
    return {**_para_catador(lote), "cata": _cata_para_catador(cata)}


# ---------- Administrador ----------


def listar_para_admin(bd):
    """Catas registradas, de la más reciente a la más antigua, y los lotes que esperan cata.

    Se filtra por la existencia de la cata, no por el estado: un lote en venta
    o vendido conserva su cata y sigue apareciendo.
    """
    cursor = bd.lotes.find({"cata": {"$exists": True}}, PROYECCION_CATA_ADMIN).sort(
        [("cata.fecha", -1), ("_id", -1)]
    )
    catas = []
    for lote in cursor:
        origen = lote.get("origen", {})
        cata = lote["cata"]
        catas.append(
            {
                "lote_id": lote["_id"],
                "codigo": lote["codigo"],
                "finca": origen.get("finca", ""),
                "municipio": origen.get("municipio", ""),
                "productor": origen.get("productor", ""),
                "proceso": lote["proceso"],
                "tipo_honey": lote.get("etapas", {}).get("beneficio", {}).get("tipo_honey"),
                "estado": lote["estado"],
                "puntaje": cata["puntaje"],
                "clasificacion": cata["clasificacion"],
                "catador": cata["catador_nombre"],
                "fecha": cata["fecha"],
            }
        )

    pendientes = sorted(
        bd.lotes.find({"estado": ESTADO_LISTO, "cata": {"$exists": False}}, {"codigo": 1, "etapas.secado.fecha_fin": 1}),
        key=_orden_listo,
    )
    esperan = {"lotes": len(pendientes), "mas_antiguo": None, "desde": None}
    if pendientes:
        esperan["mas_antiguo"] = pendientes[0]["codigo"]
        esperan["desde"] = pendientes[0].get("etapas", {}).get("secado", {}).get("fecha_fin")
    return {"catas": catas, "total": len(catas), "esperan_cata": esperan}
