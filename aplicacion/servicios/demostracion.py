"""Fincas, lotes y contador de los datos de demostración (flujos.md, sección 10.3).

Lo usan la carga inicial (`herramientas/cargar_demostracion.py`) y el reinicio
de los datos (`reiniciar_datos`), que deja las fincas y los lotes de los
productores demo como en la carga original. Los datos salen de
`base_de_datos/semillas/generar_datos.py`.

El reinicio:
- Toca solo las fincas y los lotes de los 5 productores demo, y los
  contadores `lotes-<año>`. Nunca escribe en `usuarios` ni en `productores`:
  las 7 cuentas conservan su `_id`, su hash y su `version_sesion`, así que las
  sesiones abiertas siguen valiendo.
- Se puede repetir: si falla a mitad de camino, la siguiente ejecución vuelve
  a borrar lo que haya de la demo y carga todo otra vez. Como los códigos son
  fijos (`CODIGOS_DEMO`), no se gasta ningún número del contador.
- No usa transacción: MongoDB local no es replica set, y la idempotencia ya
  asegura el estado final. Mientras corre, la demo puede verse vacía por un
  momento.

El reinicio automático (`reiniciar_si_hace_falta`) lo llama la entrada con un
botón (`rutas/demostracion.py`) cuando hace falta, con un candado en la
colección `control_demo` para que corra uno solo a la vez.
"""

import re
import time
from collections import Counter
from datetime import timedelta, timezone

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from aplicacion.catalogos import (
    ESTADO_LISTO_PARA_CATA,
    INTERVALO_REINICIO_DEMO,
    ROL_CATADOR,
    ROL_PRODUCTOR,
    UMBRAL_CONTADOR_DEMO,
    VENCIMIENTO_CANDADO_DEMO,
)
from aplicacion.esquemas.control_demo import ID_CONTROL_REINICIO
from aplicacion.servicios import fincas as servicio_fincas
from aplicacion.servicios.lotes import _id_contador
from aplicacion.utilidades import fechas
from base_de_datos.semillas import generar_datos as datos

PATRON_CONTADOR = re.compile(r"lotes-(\d{4})")


class ErrorDemo(Exception):
    """Los datos de demostración no se pueden cargar o reiniciar (sin cambiar nada)."""


# ---------- Piezas comunes de la carga y el reinicio ----------


def alta(referencia):
    """Momento en que se registran productores, usuarios y fincas: DIAS_ALTA antes, a las 14:00Z."""
    return fechas.a_fecha_utc(referencia - timedelta(days=datos.DIAS_ALTA)) + timedelta(hours=14)


def validar_referencia(referencia):
    referencia = referencia or fechas.hoy_colombia()
    if referencia > fechas.hoy_colombia():
        raise ValueError("La referencia no puede ser futura.")
    return referencia


def crear_fincas(bd, productores, momento_alta):
    """Crea las 7 fincas con el servicio de la aplicación. Devuelve {clave: _id}.

    `productores` es {clave del productor: _id}. El usuario que se pasa al
    servicio no lleva `es_demo`, así que el tope de fincas de la demo no aplica.
    """
    fincas = {}
    for indice, finca in enumerate(datos.FINCAS):
        usuario = {"rol": ROL_PRODUCTOR, "productor_id": productores[finca["productor"]]}
        creada = servicio_fincas.crear(bd, usuario, {
            clave: finca[clave]
            for clave in ("nombre", "vereda", "municipio", "altura_msnm", "hectareas_cafe", "variedades")
        })
        bd.fincas.update_one(
            {"_id": creada["_id"]}, {"$set": {"creado_en": momento_alta + timedelta(days=1, minutes=10 * indice)}}
        )
        fincas[finca["clave"]] = creada["_id"]
    return fincas


def armar_lotes(bd, fincas, catadores, referencia):
    """Los 30 lotes listos para insertar, con su código fijo y en orden de registro.

    El origen se copia de la finca y del productor leídos de la base, como en
    `servicios/lotes.py`. Las catas se reparten por turno entre `catadores`
    (dicts con `_id` y `nombre`).
    """
    lotes = []
    turno = 0
    for indice, especificacion in enumerate(datos.LOTES):
        finca = bd.fincas.find_one({"_id": fincas[especificacion["finca"]]})
        productor = bd.productores.find_one({"_id": finca["productor_id"]}, {"nombre": 1})
        catador = catadores[turno % len(catadores)]
        if especificacion["puntaje"] is not None:
            turno += 1
        lote = datos.armar_lote(indice, referencia, datos.origen_de(finca, productor), catador)
        lotes.append({"productor_id": finca["productor_id"], "finca_id": finca["_id"], **lote})
    return datos.ordenar_y_codificar(lotes)


def insertar_lotes(bd, lotes):
    """Inserta los lotes; cada uno pasa por el validador $jsonSchema."""
    bd.lotes.insert_many(lotes, ordered=True)
    return Counter(lote["estado"] for lote in lotes)


def codigos_ocupados(bd, productores_demo):
    """Códigos fijos de la demo que ya usa un lote de otro productor."""
    return sorted(
        lote["codigo"] for lote in bd.lotes.find(
            {"codigo": {"$in": list(datos.CODIGOS_DEMO)}, "productor_id": {"$nin": list(productores_demo)}},
            {"codigo": 1},
        )
    )


def asegurar_contador_demo(bd):
    """El contador del año de los códigos queda al menos en el último código fijo."""
    bd.contadores.update_one(
        {"_id": _id_contador(datos.ANIO_CODIGOS_DEMO)},
        {"$max": {"valor": datos.ULTIMO_NUMERO_DEMO}},
        upsert=True,
    )


# ---------- Reinicio ----------


def buscar_cuentas_demo(bd):
    """Las 7 cuentas demo, sin escribir nada. Lanza ErrorDemo si falta alguna.

    Productores: su usuario (por correo, con `es_demo` y rol productor) y el
    productor vinculado con la cédula de la demo. Catadores: por correo, con
    `es_demo` y rol catador. Devuelve {"productores": {clave: _id},
    "catadores": [{_id, nombre}]} en el orden de generar_datos.
    """
    productores = {}
    for persona in datos.PRODUCTORES:
        usuario = bd.usuarios.find_one(
            {"correo": persona["correo"], "es_demo": True, "rol": ROL_PRODUCTOR}, {"productor_id": 1}
        )
        productor = usuario and "productor_id" in usuario and bd.productores.find_one(
            {"_id": usuario["productor_id"], "documento": persona["documento"]}, {"_id": 1}
        )
        if not productor:
            raise ErrorDemo(f"Falta la cuenta de demostración {persona['correo']} o su productor")
        productores[persona["clave"]] = productor["_id"]

    catadores = []
    for persona in datos.CATADORES:
        catador = bd.usuarios.find_one(
            {"correo": persona["correo"], "es_demo": True, "rol": ROL_CATADOR}, {"nombre": 1}
        )
        if not catador:
            raise ErrorDemo(f"Falta la cuenta de demostración {persona['correo']}")
        catadores.append(catador)
    return {"productores": productores, "catadores": catadores}


def ajustar_contadores(bd, productores_demo):
    """Baja los contadores que solo gastó la demo. Devuelve una fila por año.

    Revisa todos los `lotes-<año>` existentes (no solo los años de los lotes
    borrados: un ciclo de registrar y eliminar en otro año deja el contador
    alto sin ningún lote) y siempre el del año de los códigos fijos. Si ningún
    lote de ese año es de otro productor, el contador baja al último código
    fijo (año de la demo) o a 0 (los demás). Si hay alguno, no se baja.

    La baja es un compare-and-set sobre el valor leído: si un lote real gastó
    un número mientras tanto, no se toca. Contracara: un contador sin lotes
    vivos baja aunque esos números los hubiera gastado un productor real que
    luego eliminó sus lotes; en la base de la demo eso no ocurre.
    """
    anio_demo = datos.ANIO_CODIGOS_DEMO
    anios = {anio_demo}
    for contador in bd.contadores.find({}, {"_id": 1}):
        coincide = PATRON_CONTADOR.fullmatch(contador["_id"])
        if coincide:
            anios.add(int(coincide.group(1)))

    filas = []
    for anio in sorted(anios):
        id_contador = _id_contador(anio)
        objetivo = datos.ULTIMO_NUMERO_DEMO if anio == anio_demo else 0
        antes = (bd.contadores.find_one({"_id": id_contador}) or {}).get("valor")
        ajeno = bd.lotes.find_one(
            {"codigo": {"$regex": f"^CAU-{anio}-"}, "productor_id": {"$nin": list(productores_demo)}},
            {"codigo": 1},
        )
        fila = {"anio": anio, "antes": antes, "despues": antes, "bajado": False, "motivo": None}
        if ajeno:
            fila["motivo"] = f"hay lotes de {anio} que no son de la demo (por ejemplo, {ajeno['codigo']})"
        elif antes is not None and antes > objetivo:
            cambio = bd.contadores.update_one({"_id": id_contador, "valor": antes}, {"$set": {"valor": objetivo}})
            if cambio.modified_count:
                fila.update(despues=objetivo, bajado=True)
            else:
                fila["motivo"] = "el contador cambió durante el reinicio"
        if anio == anio_demo and (fila["despues"] is None or fila["despues"] < objetivo):
            asegurar_contador_demo(bd)
            fila["despues"] = bd.contadores.find_one({"_id": id_contador})["valor"]
        filas.append(fila)
    return filas


def reiniciar_datos(bd, referencia=None):
    """Deja las fincas, los lotes y los contadores de la demo como en la carga original.

    `referencia` es el día de Colombia desde el que se cuentan las fechas (por
    defecto, hoy). Antes de borrar nada comprueba que existan las 7 cuentas y
    que ningún lote ajeno use un código fijo; si no, lanza ErrorDemo sin
    cambiar nada. Devuelve un resumen para el registro.
    """
    referencia = validar_referencia(referencia)
    cuentas = buscar_cuentas_demo(bd)
    productores = cuentas["productores"]
    ids = list(productores.values())
    ocupados = codigos_ocupados(bd, ids)
    if ocupados:
        raise ErrorDemo(f"Lotes que no son de la demo usan códigos fijos de la demo ({', '.join(ocupados)})")

    lotes_borrados = bd.lotes.delete_many({"productor_id": {"$in": ids}}).deleted_count
    fincas_borradas = bd.fincas.delete_many({"productor_id": {"$in": ids}}).deleted_count

    fincas = crear_fincas(bd, productores, alta(referencia))
    lotes = armar_lotes(bd, fincas, cuentas["catadores"], referencia)
    por_estado = insertar_lotes(bd, lotes)

    return {
        "fincas": {"borradas": fincas_borradas, "cargadas": len(fincas)},
        "lotes": {"borrados": lotes_borrados, "cargados": len(lotes), "por_estado": dict(por_estado)},
        "contadores": ajustar_contadores(bd, ids),
    }


# ---------- Reinicio automático (paso E2) ----------


def leer_control(bd):
    """El documento de control del reinicio, o None si todavía no existe."""
    return bd.control_demo.find_one({"_id": ID_CONTROL_REINICIO})


def _con_zona(momento):
    """Las fechas leídas sin tz_aware llegan sin zona: son UTC."""
    return momento if momento.tzinfo else momento.replace(tzinfo=timezone.utc)


def _cola_de_cata_vacia(bd):
    """¿Ningún lote de los productores demo espera cata? Dos consultas, sin escribir."""
    ids = [
        usuario["productor_id"]
        for usuario in bd.usuarios.find({"es_demo": True, "rol": ROL_PRODUCTOR}, {"productor_id": 1})
        if "productor_id" in usuario
    ]
    lote = bd.lotes.find_one(
        {"estado": ESTADO_LISTO_PARA_CATA, "cata": {"$exists": False}, "productor_id": {"$in": ids}},
        {"_id": 1},
    )
    return lote is None


def motivo_de_reinicio(bd, control, ahora):
    """Por qué hace falta reiniciar, o None. Se evalúa en orden y se detiene en el primero.

    - `sin_control`: no hay documento de control o nunca terminó un reinicio.
    - `intervalo`: pasó más de INTERVALO_REINICIO_DEMO desde el último.
    - `cola_vacia`: ningún lote de los productores demo espera cata.
    - `contador`: el contador del año actual supera UMBRAL_CONTADOR_DEMO.
    """
    if not control or "ultimo_reinicio" not in control:
        return "sin_control"
    if ahora - _con_zona(control["ultimo_reinicio"]) > INTERVALO_REINICIO_DEMO:
        return "intervalo"
    if _cola_de_cata_vacia(bd):
        return "cola_vacia"
    contador = bd.contadores.find_one({"_id": _id_contador(fechas.anio_colombia())}, {"valor": 1})
    if contador and contador["valor"] > UMBRAL_CONTADOR_DEMO:
        return "contador"
    return None


def _tomar_candado(bd, ahora):
    """Toma el candado si está libre o vencido. Devuelve (tomado, control anterior).

    Atómico: el filtro y la escritura van en un solo find_one_and_update. Si el
    documento existe con el candado vigente, el upsert intenta insertar otro
    con el mismo _id y falla con DuplicateKeyError; lo mismo le pasa al
    segundo de dos upserts simultáneos sin documento. Las dos cosas significan
    «otro reinicio está en curso».
    """
    try:
        anterior = bd.control_demo.find_one_and_update(
            {
                "_id": ID_CONTROL_REINICIO,
                "$or": [{"en_curso": False}, {"en_curso_desde": {"$lt": ahora - VENCIMIENTO_CANDADO_DEMO}}],
            },
            {"$set": {"en_curso": True, "en_curso_desde": ahora}},
            upsert=True,
            return_document=ReturnDocument.BEFORE,
        )
    except DuplicateKeyError:
        return False, None
    return True, anterior


def _liberar_candado(bd, marca, ultimo_reinicio=None):
    """Suelta el candado propio (el filtro lleva la marca: no suelta el de otro).

    `ultimo_reinicio` solo se pasa cuando el reinicio terminó bien.
    """
    cambios = {"en_curso": False}
    if ultimo_reinicio is not None:
        cambios["ultimo_reinicio"] = ultimo_reinicio
    bd.control_demo.update_one(
        {"_id": ID_CONTROL_REINICIO, "en_curso": True, "en_curso_desde": marca},
        {"$set": cambios, "$unset": {"en_curso_desde": ""}},
    )


def reiniciar_si_hace_falta(bd):
    """Reinicia los datos demo si hace falta y nadie más lo está haciendo.

    Devuelve {"reiniciado", "motivo", "resumen", "duracion"}. Sin motivo, no
    escribe nada. Con el candado tomado por otro, no espera: `motivo` es
    "en_curso" y no se reinicia. Si `reiniciar_datos` falla, suelta el candado
    sin tocar `ultimo_reinicio` (la siguiente entrada lo reintenta) y relanza.
    """
    ahora = fechas.ahora_utc()
    resultado = {"reiniciado": False, "motivo": None, "resumen": None, "duracion": None}
    if motivo_de_reinicio(bd, leer_control(bd), ahora) is None:
        return resultado

    tomado, anterior = _tomar_candado(bd, ahora)
    if not tomado:
        return {**resultado, "motivo": "en_curso"}
    # Se vuelve a evaluar con lo leído al tomar el candado: si otra petición
    # terminó un reinicio mientras tanto, este ya no hace falta.
    motivo = motivo_de_reinicio(bd, anterior, ahora)
    if motivo is None:
        _liberar_candado(bd, ahora)
        return resultado

    inicio = time.monotonic()
    try:
        resumen = reiniciar_datos(bd)
    except Exception:
        _liberar_candado(bd, ahora)
        raise
    _liberar_candado(bd, ahora, ultimo_reinicio=fechas.ahora_utc())
    return {"reiniciado": True, "motivo": motivo, "resumen": resumen, "duracion": time.monotonic() - inicio}


def hace_cuanto_ultimo_reinicio(bd):
    """«hace 12 minutos» para el aviso del armazón, o None si nunca hubo reinicio automático."""
    control = leer_control(bd)
    if not control or "ultimo_reinicio" not in control:
        return None
    return fechas.formatear_hace(control["ultimo_reinicio"])
