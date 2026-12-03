"""Consultas y reglas de la colección `lotes` (modelo de datos, secciones 2.4, 5 y 9).

Propiedad: el productor solo ve y elimina sus lotes, y solo registra lotes en
sus fincas. Su `productor_id` sale del usuario en sesión (releído de la base
en cada petición), nunca del cuerpo ni de la URL. Un lote ajeno responde igual
que uno inexistente (404), para no revelar qué lotes existen.

El administrador solo los consulta: ve todos, con filtros, pero no registra,
no registra etapas y no elimina (flujos.md, caso 6). Las etapas Beneficio,
Secado y Venta se registran en `aplicacion/servicios/etapas.py`.

`origen` es una copia de la finca y del productor en el momento de registrar
el lote: editar la finca después no cambia los lotes ya registrados.
"""

import re
from datetime import date, timedelta

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure

from aplicacion.catalogos import (
    ANTIGUEDAD_MAXIMA_COSECHA_DIAS,
    DURACION_MAXIMA_COSECHA_DIAS,
    ETAPA_COMPLETADA,
    ETAPA_EN_CURSO,
    ETAPAS,
    ESTADO_CATADO,
    ESTADO_EN_PROCESO,
    ESTADO_EN_VENTA,
    ESTADO_VENDIDO,
    ESTADOS_LOTE,
    FILTRO_ACTIVOS,
    MAXIMO_LOTES_DEMO,
    MUNICIPIOS_CAUCA,
    PROCESOS,
    ROL_PRODUCTOR,
    VARIEDADES,
)
from aplicacion.seguridad.validacion import Campo, ErrorValidacion, a_object_id, validar
from aplicacion.servicios.fincas import es_administrador, filtro_propietario
from aplicacion.utilidades import fechas
from aplicacion.utilidades.errores import ErrorApi

# De inclusión: un campo nuevo en la colección no sale por accidente.
# productor_id y finca_id no salen: la propiedad ya va en el filtro de la consulta.
PROYECCION_LOTE = {
    "codigo": 1,
    "origen": 1,
    "variedad": 1,
    "proceso": 1,
    "estado": 1,
    "etapas": 1,
    "cata": 1,
    "creado_en": 1,
    "actualizado_en": 1,
}

# Lo que necesitan las listas (son los campos de «Lotes recientes», sección 8.5).
PROYECCION_LOTE_LISTA = {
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
}

# Lista blanca de «Registrar lote». productor_id, codigo, estado y origen los pone
# el backend: si llegan en el cuerpo, se rechazan como cualquier campo desconocido.
ESQUEMA_REGISTRO = {
    "finca_id": Campo(str, maximo=24),
    "variedad": Campo(str, opciones=VARIEDADES),
    "proceso": Campo(str, opciones=PROCESOS),
    "fecha_inicio": Campo(date),
    "fecha_fin": Campo(date, obligatorio=False),
    "kg_cereza": Campo(float, mayor_que=0, maximo=100000, decimales=2),
    "porcentaje_madura": Campo(float, minimo=0, maximo=100, decimales=2),
}

LARGO_BUSQUEDA = 40
_ESTADOS_FILTRO = (*ESTADOS_LOTE, FILTRO_ACTIVOS)
_FILTROS_COMUNES = {
    "proceso": Campo(str, obligatorio=False, opciones=PROCESOS),
    "estado": Campo(str, obligatorio=False, opciones=_ESTADOS_FILTRO),
    "q": Campo(str, obligatorio=False, maximo=LARGO_BUSQUEDA),
}
ESQUEMA_FILTROS_ADMIN = {"municipio": Campo(str, obligatorio=False, opciones=MUNICIPIOS_CAUCA), **_FILTROS_COMUNES}
ESQUEMA_FILTROS_PRODUCTOR = {"finca_id": Campo(str, obligatorio=False, maximo=24), **_FILTROS_COMUNES}

MAXIMO_POR_ANIO = 9999
MENSAJE_NO_ENCONTRADO = "No se encontró el lote."
MENSAJE_FINCA_NO_ENCONTRADA = "No se encontró la finca."
MENSAJE_NO_SE_PUEDE_ELIMINAR = "Este lote ya tiene cata o venta y no se puede eliminar."
MENSAJE_TOPE_DEMO = (
    f"La cuenta de demostración admite hasta {MAXIMO_LOTES_DEMO} lotes. Elimina uno para registrar otro."
)


# ---------- Datos calculados ----------


def etapa_actual(lote):
    """La etapa que se muestra como «actual» (modelo de datos, sección 2.6).

    - Si la última etapa registrada está en curso, es esa.
    - Si la última completada es la cosecha o el beneficio, la siguiente, «pendiente».
    - Si el secado está completado, «Secado · completada» mientras espera la cata;
      con la cata ya hecha, «Venta · pendiente».
    - Con la venta completada, «Venta · completada».
    """
    etapas = lote.get("etapas", {})
    registradas = [nombre for nombre in ETAPAS if nombre in etapas]
    if not registradas:
        return {"etapa": "cosecha", "estado": "pendiente"}
    ultima = registradas[-1]
    if etapas[ultima].get("estado") == ETAPA_EN_CURSO:
        return {"etapa": ultima, "estado": ETAPA_EN_CURSO}
    if ultima in ("cosecha", "beneficio"):
        return {"etapa": ETAPAS[ETAPAS.index(ultima) + 1], "estado": "pendiente"}
    if ultima == "secado" and "cata" not in lote and lote.get("estado") != ESTADO_CATADO:
        return {"etapa": "secado", "estado": ETAPA_COMPLETADA}
    if ultima == "secado":
        return {"etapa": "venta", "estado": "pendiente"}
    return {"etapa": "venta", "estado": ETAPA_COMPLETADA}


def etapa_registrable(lote):
    """La etapa que el dueño puede registrar ahora: "beneficio", "secado", "venta" o None.

    - En proceso: el beneficio o el secado, el primero que no esté completado.
    - Listo para cata: nada (espera la cata).
    - Catado o en venta: la venta (pendiente o en curso).
    - Vendido: nada.
    """
    estado = lote.get("estado")
    if estado in (ESTADO_CATADO, ESTADO_EN_VENTA):
        return "venta"
    if estado != ESTADO_EN_PROCESO:
        return None
    etapas = lote.get("etapas", {})
    for nombre in ("beneficio", "secado"):
        if etapas.get(nombre, {}).get("estado") != ETAPA_COMPLETADA:
            return nombre
    return None


def etapas_completadas(lote):
    etapas = lote.get("etapas", {})
    return sum(1 for nombre in ETAPAS if etapas.get(nombre, {}).get("estado") == ETAPA_COMPLETADA)


def _para_lista(lote, con_productor):
    """Fila de la lista: solo lo que se muestra, ya calculado."""
    origen = lote.get("origen", {})
    fila = {
        "_id": lote["_id"],
        "codigo": lote["codigo"],
        "finca": origen.get("finca", ""),
        "municipio": origen.get("municipio", ""),
        "proceso": lote["proceso"],
        "tipo_honey": lote.get("etapas", {}).get("beneficio", {}).get("tipo_honey"),
        "estado": lote["estado"],
        "etapa_actual": etapa_actual(lote),
        "actualizado_en": lote["actualizado_en"],
    }
    if con_productor:
        fila["productor"] = origen.get("productor", "")
    return fila


# ---------- Código del lote ----------


def _id_contador(anio):
    return f"lotes-{anio}"


def _formatear_codigo(anio, numero):
    return f"CAU-{anio}-{numero:04d}"


def siguiente_codigo(bd):
    """El código que tendría el próximo lote, sin incrementar el contador.

    Es solo una vista previa (paso «Confirmar»): si otro lote se guarda antes,
    el código definitivo será el siguiente número (modelo de datos, sección 5.2).
    """
    anio = fechas.anio_colombia()
    contador = bd.contadores.find_one({"_id": _id_contador(anio)}) or {}
    return _formatear_codigo(anio, contador.get("valor", 0) + 1)


def _incrementar_contador(bd, anio):
    return bd.contadores.find_one_and_update(
        {"_id": _id_contador(anio)},
        {"$inc": {"valor": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )


def _asignar_codigo(bd, anio):
    """Asigna el siguiente consecutivo del año de forma atómica.

    Si dos registros llegan a la vez cuando el contador del año todavía no
    existe, los dos intentan crearlo y uno falla por clave duplicada sobre
    `_id`. Ese reintenta una vez: para entonces el documento ya existe y el
    $inc simplemente suma.
    """
    for intento in range(2):
        try:
            contador = _incrementar_contador(bd, anio)
            break
        except DuplicateKeyError:
            if intento == 1:
                raise
        except OperationFailure as error:
            # El validador de contadores limita el valor a 9.999 (código 121).
            if error.code == 121:
                raise ErrorApi(409, "Se alcanzó el máximo de 9.999 lotes de este año.", "contador_lleno") from None
            raise
    return _formatear_codigo(anio, contador["valor"])


# ---------- Consultas ----------


def _regex(texto):
    """Búsqueda parcial sin distinguir mayúsculas. El texto se escapa: «.*» no lista todo."""
    return {"$regex": re.escape(texto), "$options": "i"}


def _filtro_de_lista(usuario, parametros):
    base = filtro_propietario(usuario)
    administrador = es_administrador(usuario)
    filtros = validar(parametros, ESQUEMA_FILTROS_ADMIN if administrador else ESQUEMA_FILTROS_PRODUCTOR)

    filtro = dict(base)
    if "finca_id" in filtros:
        filtro["finca_id"] = a_object_id(filtros["finca_id"])
    if "municipio" in filtros:
        filtro["origen.municipio"] = filtros["municipio"]
    if "proceso" in filtros:
        filtro["proceso"] = filtros["proceso"]
    if filtros.get("estado") == FILTRO_ACTIVOS:
        filtro["estado"] = {"$ne": ESTADO_VENDIDO}
    elif "estado" in filtros:
        filtro["estado"] = filtros["estado"]
    if "q" in filtros:
        if administrador:
            filtro["$or"] = [{"codigo": _regex(filtros["q"])}, {"origen.productor": _regex(filtros["q"])}]
        else:
            filtro["codigo"] = _regex(filtros["q"])
    return base, filtro


def listar(bd, usuario, parametros):
    """Lotes visibles para el usuario, del más reciente al más antiguo.

    `total` cuenta los que cumplen los filtros y `total_general` todos los
    que puede ver («6 lotes con estos filtros · 76 en total»).
    """
    base, filtro = _filtro_de_lista(usuario, parametros)
    cursor = bd.lotes.find(filtro, PROYECCION_LOTE_LISTA).sort([("actualizado_en", -1), ("_id", -1)])
    con_productor = es_administrador(usuario)
    lotes = [_para_lista(lote, con_productor) for lote in cursor]
    return {"lotes": lotes, "total": len(lotes), "total_general": bd.lotes.count_documents(base)}


def buscar(bd, usuario, lote_id):
    """El lote si el usuario puede verlo; si no existe o es ajeno, None."""
    return bd.lotes.find_one({"_id": lote_id, **filtro_propietario(usuario)}, PROYECCION_LOTE)


def obtener(bd, usuario, lote_id):
    """Detalle del lote con los datos calculados.

    `se_puede_eliminar` solo es verdadero para el productor dueño (el único que
    llega hasta aquí con ese rol) y si el lote no tiene cata ni venta.
    `etapa_registrable` es None para cualquiera que no sea el dueño.
    """
    lote = buscar(bd, usuario, lote_id)
    if lote is None:
        raise ErrorApi(404, MENSAJE_NO_ENCONTRADO)
    lote["etapa_actual"] = etapa_actual(lote)
    lote["etapas_completadas"] = etapas_completadas(lote)
    es_dueno = usuario["rol"] == ROL_PRODUCTOR
    lote["se_puede_eliminar"] = es_dueno and "cata" not in lote and "venta" not in lote["etapas"]
    lote["etapa_registrable"] = etapa_registrable(lote) if es_dueno else None
    return lote


# ---------- Registrar ----------


def _limpiar_registro(datos):
    """Aplica la lista blanca y las reglas de fechas. Devuelve (finca_id, datos)."""
    datos = validar(datos, ESQUEMA_REGISTRO)
    if not ObjectId.is_valid(datos["finca_id"]):
        raise ErrorValidacion({"finca_id": "Elige una de tus fincas."})

    # Sin fecha de fin, la cosecha fue de un solo día.
    datos.setdefault("fecha_fin", datos["fecha_inicio"])
    hoy = fechas.hoy_colombia()
    errores = {}
    if datos["fecha_inicio"] > hoy:
        errores["fecha_inicio"] = "La fecha no puede ser futura."
    if datos["fecha_fin"] > hoy:
        errores["fecha_fin"] = "La fecha no puede ser futura."
    elif datos["fecha_fin"] < datos["fecha_inicio"]:
        errores["fecha_fin"] = "Debe ser igual o posterior a la fecha de inicio."
    elif (datos["fecha_fin"] - datos["fecha_inicio"]).days > DURACION_MAXIMA_COSECHA_DIAS:
        errores["fecha_fin"] = f"La cosecha no puede durar más de {DURACION_MAXIMA_COSECHA_DIAS} días."
    mas_antigua = hoy - timedelta(days=ANTIGUEDAD_MAXIMA_COSECHA_DIAS)
    if "fecha_inicio" not in errores and datos["fecha_inicio"] < mas_antigua:
        errores["fecha_inicio"] = (
            f"No puede ser anterior al {fechas.formatear_dia(mas_antigua)}: "
            f"la cosecha debe ser de los últimos {ANTIGUEDAD_MAXIMA_COSECHA_DIAS} días."
        )
    if errores:
        raise ErrorValidacion(errores)
    return ObjectId(datos.pop("finca_id")), datos


def crear(bd, usuario, datos):
    """Registra un lote del productor en sesión, en una de sus fincas.

    La cosecha queda completada desde el registro. El código se asigna al final,
    ya validado todo, para no gastar números en registros que se rechazan.

    Una cuenta de demostración tiene tope (MAXIMO_LOTES_DEMO), comprobado antes
    de asignar el código. Contar y luego insertar no es atómico: peticiones
    simultáneas pueden pasarlo por pocas unidades (flujos.md, sección 10).
    """
    finca_id, datos = _limpiar_registro(datos)
    productor_id = usuario["productor_id"]

    finca = bd.fincas.find_one(
        {"_id": finca_id, "productor_id": productor_id},
        {"nombre": 1, "vereda": 1, "municipio": 1, "altura_msnm": 1},
    )
    productor = bd.productores.find_one({"_id": productor_id}, {"nombre": 1})
    if finca is None or productor is None:
        # Ajena o inexistente: la misma respuesta, para no revelar qué fincas existen.
        raise ErrorApi(404, MENSAJE_FINCA_NO_ENCONTRADA)
    if usuario.get("es_demo") and bd.lotes.count_documents({"productor_id": productor_id}) >= MAXIMO_LOTES_DEMO:
        raise ErrorApi(409, MENSAJE_TOPE_DEMO, "tope_demo_lotes")

    ahora = fechas.ahora_utc()
    documento = {
        "codigo": _asignar_codigo(bd, fechas.anio_colombia()),
        "productor_id": productor_id,
        "finca_id": finca_id,
        # Copia del momento del registro (modelo de datos, sección 3.4).
        "origen": {
            "finca": finca["nombre"],
            "vereda": finca["vereda"],
            "municipio": finca["municipio"],
            "altura_msnm": finca["altura_msnm"],
            "productor": productor["nombre"],
        },
        "variedad": datos["variedad"],
        "proceso": datos["proceso"],
        "estado": ESTADO_EN_PROCESO,
        "etapas": {
            "cosecha": {
                "estado": ETAPA_COMPLETADA,
                "fecha_inicio": fechas.a_fecha_utc(datos["fecha_inicio"]),
                "fecha_fin": fechas.a_fecha_utc(datos["fecha_fin"]),
                # validar ya los convirtió con float(): se guardan como double.
                "kg_cereza": float(datos["kg_cereza"]),
                "porcentaje_madura": float(datos["porcentaje_madura"]),
            }
        },
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    try:
        lote_id = bd.lotes.insert_one(documento).inserted_id
    except DuplicateKeyError:
        # El índice único de código es la defensa final; con el contador no debería pasar.
        raise ErrorApi(409, "No se pudo asignar el código del lote. Inténtalo otra vez.") from None
    return obtener(bd, usuario, lote_id)


# ---------- Eliminar ----------


def eliminar(bd, usuario, lote_id):
    """Elimina un lote del productor en sesión, solo si no tiene cata ni venta.

    La condición va en el filtro del delete_one, así que es atómica: si en el
    mismo instante se registra la cata, el borrado no ocurre. Si no se borró
    nada, se averigua por qué solo para elegir la respuesta: 404 si no existe
    o es ajeno, 409 si existe pero ya tiene cata o venta.
    El número del código queda como hueco: nunca se reutiliza (sección 5.2).
    """
    propietario = {"_id": lote_id, "productor_id": usuario["productor_id"]}
    resultado = bd.lotes.delete_one(
        {**propietario, "cata": {"$exists": False}, "etapas.venta": {"$exists": False}}
    )
    if resultado.deleted_count == 1:
        return
    if bd.lotes.find_one(propietario, {"_id": 1}) is None:
        raise ErrorApi(404, MENSAJE_NO_ENCONTRADO)
    raise ErrorApi(409, MENSAJE_NO_SE_PUEDE_ELIMINAR, "no_se_puede_eliminar")
