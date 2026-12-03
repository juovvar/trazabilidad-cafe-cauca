"""Registro de las etapas Beneficio, Secado y Venta (modelo de datos, secciones 2.4, 4 y 5.1).

Solo el productor dueño registra etapas. Cada etapa se puede «guardar en curso»
(datos parciales) o «completar» (todos los datos), y una etapa completada ya no
cambia. Completar el secado deja el lote `listo_para_cata`. La venta exige la
cata: guardarla en curso deja el lote `en_venta` y completarla, `vendido`.

Cómo se registra:

1. Una lectura previa `{_id, productor_id}` da el proceso del lote (qué lista
   blanca aplicar) y los datos de la etapa anterior (o de la cata, para la
   venta), para responder 400 con el error en el campo (fechas y kilos). Esa
   lectura no decide la transición.
2. La transición la decide el filtro del `update_one`, que lleva la condición
   completa: dueño, estado del lote, etapa anterior completada, orden de las
   fechas y etapa inexistente o en curso. Así es atómica: si otra petición
   cambió el lote entre la lectura y la escritura, no se escribe nada.
3. Si el filtro no coincide, una segunda lectura solo elige la respuesta:
   404 si el lote no existe o es ajeno, 409 si existe pero no le toca.

La etapa se escribe con `$set` de un subdocumento armado aquí desde la lista
blanca, nunca con el JSON recibido.
"""

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from aplicacion.catalogos import (
    ACCION_COMPLETAR,
    ACCIONES_ETAPA,
    ESTADO_CATADO,
    ESTADO_EN_PROCESO,
    ESTADO_EN_VENTA,
    ESTADO_LISTO_PARA_CATA,
    ESTADO_VENDIDO,
    ETAPA_COMPLETADA,
    ETAPA_EN_CURSO,
    ETAPAS_REGISTRABLES,
    ESPERA_MAXIMA_DIAS,
    METODOS_SECADO,
    METODOS_SECADO_CEREZA,
    PROCESO_HONEY,
    PROCESO_LAVADO,
    PROCESO_NATURAL,
    TIPOS_HONEY,
    TIPOS_TANQUE,
    TOLERANCIA_DIAS_ETAPA,
    duracion_dias,
)
from aplicacion.seguridad.validacion import Campo, ErrorValidacion, validar
from aplicacion.servicios.lotes import MENSAJE_NO_ENCONTRADO, obtener
from aplicacion.utilidades import fechas
from aplicacion.utilidades.errores import ErrorApi

MAXIMO_KG = 100000
MAXIMO_PRECIO_KG = 1000000
MENSAJE_OBLIGATORIO = "Este campo es obligatorio."

# ---------- Listas blancas ----------
# Todos los campos propios son opcionales en la lista blanca (en curso se
# aceptan datos parciales). Los obligatorios al completar van aparte.


def _kilos():
    return Campo(float, obligatorio=False, mayor_que=0, maximo=MAXIMO_KG, decimales=2)


def _porcentaje():
    return Campo(float, obligatorio=False, minimo=0, maximo=100, decimales=2)


COMUNES = {
    "accion": Campo(str, opciones=ACCIONES_ETAPA),
    "fecha_inicio": Campo(date),
    "fecha_fin": Campo(date, obligatorio=False),
}

# Beneficio: un esquema por proceso (el esquema flexible, sección 4.1).
CAMPOS_BENEFICIO = {
    PROCESO_LAVADO: {
        "kg_pergamino_humedo": _kilos(),
        "horas_fermentacion": Campo(int, obligatorio=False, minimo=1, maximo=120),
        "tipo_tanque": Campo(str, obligatorio=False, opciones=TIPOS_TANQUE),
        "numero_lavadas": Campo(int, obligatorio=False, minimo=1, maximo=10),
        "porcentaje_flotes": _porcentaje(),
    },
    PROCESO_HONEY: {
        "kg_pergamino_humedo": _kilos(),
        "tipo_honey": Campo(str, obligatorio=False, opciones=TIPOS_HONEY),
        "porcentaje_mucilago": _porcentaje(),
    },
    PROCESO_NATURAL: {
        "dias_secado_cereza": Campo(int, obligatorio=False, minimo=1, maximo=60),
        "metodo_secado_cereza": Campo(str, obligatorio=False, opciones=METODOS_SECADO_CEREZA),
    },
}
# kg_pergamino_humedo es opcional también al completar.
OBLIGATORIOS_BENEFICIO = {
    PROCESO_LAVADO: ("horas_fermentacion", "tipo_tanque", "numero_lavadas", "porcentaje_flotes"),
    PROCESO_HONEY: ("tipo_honey", "porcentaje_mucilago"),
    PROCESO_NATURAL: ("dias_secado_cereza", "metodo_secado_cereza"),
}

CAMPOS_SECADO = {
    "metodo": Campo(str, obligatorio=False, opciones=METODOS_SECADO),
    "dias": Campo(int, obligatorio=False, minimo=1, maximo=60),
    "humedad_final": _porcentaje(),
    "kg_pergamino_seco": _kilos(),
}
OBLIGATORIOS_SECADO = tuple(CAMPOS_SECADO)

# Venta: el precio va en pesos enteros (COP sin centavos) y el total lo calcula
# el backend; si llega en el cuerpo, se rechaza como cualquier campo desconocido.
CAMPOS_VENTA = {
    "comprador": Campo(str, obligatorio=False, minimo=2, maximo=120),
    "kg_vendidos": _kilos(),
    "precio_kg": Campo(int, obligatorio=False, minimo=1, maximo=MAXIMO_PRECIO_KG),
}
OBLIGATORIOS_VENTA = tuple(CAMPOS_VENTA)

# Rango normal del pergamino seco: fuera de él, el secado no ha terminado.
HUMEDAD_MINIMA = 10
HUMEDAD_MAXIMA = 12

# Etapa anterior de cada una, con el artículo para los mensajes.
ANTERIOR = {"beneficio": "cosecha", "secado": "beneficio", "venta": "secado"}
CON_ARTICULO = {"cosecha": "la cosecha", "beneficio": "el beneficio"}
DEL_ARTICULO = {"cosecha": "de la cosecha", "beneficio": "del beneficio"}
NOMBRE_ETAPA = {"beneficio": "El beneficio", "secado": "El secado", "venta": "La venta"}

# Estados del lote en los que se registra la venta.
ESTADOS_VENTA = (ESTADO_CATADO, ESTADO_EN_VENTA)

MENSAJE_COMPLETADA = "Esta etapa ya está completada y no se puede cambiar."
MENSAJE_SIN_CATA = "Primero la cata: el lote todavía no tiene cata."

PROYECCION_LECTURA = {"proceso": 1, "estado": 1, "etapas": 1, "cata.fecha": 1}


def _campos(etapa, proceso):
    if etapa == "beneficio":
        return CAMPOS_BENEFICIO[proceso]
    return CAMPOS_SECADO if etapa == "secado" else CAMPOS_VENTA


def _obligatorios(etapa, proceso):
    if etapa == "beneficio":
        return OBLIGATORIOS_BENEFICIO[proceso]
    return OBLIGATORIOS_SECADO if etapa == "secado" else OBLIGATORIOS_VENTA


# ---------- Lecturas ----------


def _leer_lote(bd, filtro):
    """Lectura previa del lote. Está aparte para poder simular una lectura desactualizada."""
    return bd.lotes.find_one(filtro, PROYECCION_LECTURA)


def _numero(valor):
    """1240.5 → «1.240,5»; 470.0 → «470» (formato de Colombia)."""
    texto = f"{valor:,.2f}".rstrip("0").rstrip(".")
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def calcular_total(kg_vendidos, precio_kg):
    """round(kg × precio) en pesos enteros, con 0,5 hacia arriba.

    Se multiplica en Decimal desde la representación corta del kilo (`repr`),
    para que el ruido binario del float no cambie el redondeo.
    """
    total = Decimal(repr(float(kg_vendidos))) * precio_kg
    return int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))


# ---------- Validación ----------


def _validar(datos, etapa, lote):
    """Lista blanca de la etapa y del proceso, y reglas que dependen del lote leído.

    Devuelve (accion, inicio, fin, campos): fechas como date y campos ya convertidos.
    """
    proceso = lote["proceso"]
    campos_permitidos = _campos(etapa, proceso)
    datos = validar(datos, {**COMUNES, **campos_permitidos})
    accion = datos["accion"]
    completar = accion == ACCION_COMPLETAR
    inicio = datos["fecha_inicio"]
    fin = datos.get("fecha_fin")
    campos = {nombre: datos[nombre] for nombre in campos_permitidos if nombre in datos}
    if "comprador" in campos:
        # Un solo espacio entre palabras (los extremos ya los recortó validar).
        campos["comprador"] = " ".join(campos["comprador"].split())

    errores = {}
    hoy = fechas.hoy_colombia()

    # Fechas: no futuras, fin ≥ inicio, y fin solo al completar.
    if inicio > hoy:
        errores["fecha_inicio"] = "La fecha no puede ser futura."
    if completar and fin is None:
        errores["fecha_fin"] = "Escribe la fecha en que terminó la etapa."
    elif not completar and fin is not None:
        errores["fecha_fin"] = "La fecha de fin solo va al completar la etapa."
    elif fin is not None and fin > hoy:
        errores["fecha_fin"] = "La fecha no puede ser futura."
    elif fin is not None and fin < inicio:
        errores["fecha_fin"] = "Debe ser igual o posterior a la fecha de inicio."
    elif fin is not None:
        # Aquí ya se está completando: en curso no hay fecha de fin.
        mensaje = _error_de_duracion(etapa, proceso, inicio, fin)
        if mensaje:
            errores["fecha_fin"] = mensaje
        else:
            errores.update(_errores_de_dias(etapa, campos, inicio, fin))

    # El inicio no puede ser anterior al fin de la etapa anterior (si ya terminó)
    # ni, en la venta, al día de la cata; tampoco muy posterior a ese fin
    # (ESPERA_MAXIMA_DIAS). El filtro del update_one lo repite.
    etapas = lote.get("etapas", {})
    if "fecha_inicio" not in errores:
        mensaje = _error_de_orden(etapa, inicio, lote)
        if mensaje:
            errores["fecha_inicio"] = mensaje

    # Al completar se exigen todos los campos del proceso o de la etapa.
    if completar:
        for nombre in _obligatorios(etapa, proceso):
            if nombre not in campos:
                errores[nombre] = MENSAJE_OBLIGATORIO
        humedad = campos.get("humedad_final")
        if humedad is not None and not HUMEDAD_MINIMA <= humedad <= HUMEDAD_MAXIMA:
            errores["humedad_final"] = (
                f"Para completar el secado, la humedad debe estar entre {HUMEDAD_MINIMA} y {HUMEDAD_MAXIMA} %."
            )

    errores.update(_errores_de_kilos(etapa, campos, etapas))
    if errores:
        raise ErrorValidacion(errores)
    return accion, inicio, fin, campos


def _error_de_orden(etapa, inicio, lote):
    """Mensaje si el inicio es anterior a la etapa anterior (o a la cata, en la venta),
    o si llega más de ESPERA_MAXIMA_DIAS después del fin de la etapa anterior."""
    if etapa == "venta":
        fecha_cata = lote.get("cata", {}).get("fecha")
        if fecha_cata is None:
            return None  # sin cata: lo decide el filtro (409)
        dia_cata = fechas.a_dia_colombia(fecha_cata)
        if inicio < dia_cata:
            return f"Debe ser igual o posterior a la cata ({fechas.formatear_dia(dia_cata)})."
        return None
    nombre_anterior = ANTERIOR[etapa]
    anterior = lote.get("etapas", {}).get(nombre_anterior, {})
    if anterior.get("estado") == ETAPA_COMPLETADA and anterior.get("fecha_fin"):
        fin_anterior = fechas.a_dia_colombia(anterior["fecha_fin"])
        if inicio < fin_anterior:
            return (
                f"Debe ser igual o posterior al fin {DEL_ARTICULO[nombre_anterior]} "
                f"({fechas.formatear_dia(fin_anterior)})."
            )
        espera = ESPERA_MAXIMA_DIAS[etapa]
        if (inicio - fin_anterior).days > espera:
            return (
                f"Debe ser a más tardar {_dias(espera)} después del fin {DEL_ARTICULO[nombre_anterior]} "
                f"({fechas.formatear_dia(fin_anterior)})."
            )
    return None


def _dias(cantidad):
    return "1 día" if cantidad == 1 else f"{cantidad} días"


def _error_de_duracion(etapa, proceso, inicio, fin):
    """Mensaje si los días entre el inicio y el fin salen del rango de la etapa (y del proceso)."""
    minima, maxima = duracion_dias(etapa, proceso)
    duracion = (fin - inicio).days
    nombre = NOMBRE_ETAPA[etapa]
    if duracion < minima:
        return f"{nombre} dura al menos {_dias(minima)}: revisa la fecha de fin."
    if duracion > maxima:
        return f"{nombre} no puede durar más de {_dias(maxima)}."
    return None


# Campos de días que el productor escribe a mano, por etapa.
CAMPOS_DIAS = {"beneficio": "dias_secado_cereza", "secado": "dias"}


def _errores_de_dias(etapa, campos, inicio, fin):
    """Al completar, los días escritos no difieren de los días entre las fechas en más de la tolerancia."""
    nombre = CAMPOS_DIAS.get(etapa)
    dias = campos.get(nombre) if nombre else None
    if dias is None:
        return {}
    entre_fechas = (fin - inicio).days
    if abs(dias - entre_fechas) > TOLERANCIA_DIAS_ETAPA:
        return {
            nombre: (
                f"No coincide con las fechas: del {fechas.formatear_dia(inicio)} "
                f"al {fechas.formatear_dia(fin)} son {_dias(entre_fechas)}."
            )
        }
    return {}


def _errores_de_kilos(etapa, campos, etapas):
    """Coherencia de kilos: vendidos ≤ pergamino seco ≤ pergamino húmedo (si existe) ≤ cereza.

    Se revisa siempre que el dato llegue, también en curso. Los valores con los
    que se compara no cambian entre la lectura y la escritura (la cosecha no se
    edita, y el secado y la venta exigen la etapa anterior completada), así que
    no va en el filtro. kg vendidos ≤ seco lo repite el $expr del validador.
    """
    cereza = etapas.get("cosecha", {}).get("kg_cereza")
    if etapa == "venta":
        vendidos = campos.get("kg_vendidos")
        seco = etapas.get("secado", {}).get("kg_pergamino_seco")
        if vendidos is not None and seco is not None and vendidos > seco:
            return {"kg_vendidos": f"No puede ser mayor que los {_numero(seco)} kg de pergamino seco."}
        return {}
    if etapa == "beneficio":
        humedo = campos.get("kg_pergamino_humedo")
        if humedo is not None and cereza is not None and humedo > cereza:
            return {"kg_pergamino_humedo": f"No puede ser mayor que los {_numero(cereza)} kg de cereza de la cosecha."}
        return {}
    seco = campos.get("kg_pergamino_seco")
    if seco is None:
        return {}
    humedo = etapas.get("beneficio", {}).get("kg_pergamino_humedo")
    if humedo is not None and seco > humedo:
        return {"kg_pergamino_seco": f"No puede ser mayor que los {_numero(humedo)} kg de pergamino húmedo."}
    if humedo is None and cereza is not None and seco > cereza:
        return {"kg_pergamino_seco": f"No puede ser mayor que los {_numero(cereza)} kg de cereza de la cosecha."}
    return {}


# ---------- Escritura ----------


def filtro_de_transicion(lote_id, productor_id, etapa, proceso, inicio_utc):
    """Condición completa para guardar o completar la etapa (modelo de datos, sección 5.1).

    Guardar y completar usan el mismo filtro: lo que cambia es el $set.
    """
    en_curso_o_nueva = {
        "$or": [
            {f"etapas.{etapa}": {"$exists": False}},
            {f"etapas.{etapa}.estado": ETAPA_EN_CURSO},
        ],
    }
    if etapa == "venta":
        return {
            "_id": lote_id,
            "productor_id": productor_id,
            "estado": {"$in": list(ESTADOS_VENTA)},
            "etapas.secado.estado": ETAPA_COMPLETADA,
            # Exige la cata y que el inicio sea ≥ su día en Colombia: la cata tiene
            # hora, y el inicio es la medianoche de Colombia (05:00Z) de ese día.
            "cata.fecha": {"$lt": inicio_utc + timedelta(days=1)},
            **en_curso_o_nueva,
        }
    anterior = ANTERIOR[etapa]
    return {
        "_id": lote_id,
        "productor_id": productor_id,
        "proceso": proceso,
        "estado": ESTADO_EN_PROCESO,
        f"etapas.{anterior}.estado": ETAPA_COMPLETADA,
        # Inicio entre el fin de la etapa anterior y ESPERA_MAXIMA_DIAS después.
        f"etapas.{anterior}.fecha_fin": {
            "$lte": inicio_utc,
            "$gte": inicio_utc - timedelta(days=ESPERA_MAXIMA_DIAS[etapa]),
        },
        **en_curso_o_nueva,
    }


def _subdocumento(etapa, proceso, accion, inicio, fin, campos):
    """La etapa tal como se guarda: estado, fechas y los campos de la lista blanca."""
    completar = accion == ACCION_COMPLETAR
    subdocumento = {
        "estado": ETAPA_COMPLETADA if completar else ETAPA_EN_CURSO,
        "fecha_inicio": fechas.a_fecha_utc(inicio),
    }
    if completar:
        subdocumento["fecha_fin"] = fechas.a_fecha_utc(fin)
    for nombre, regla in _campos(etapa, proceso).items():
        if nombre in campos:
            # Los decimales se guardan como double aunque lleguen como enteros.
            subdocumento[nombre] = float(campos[nombre]) if regla.tipo is float else campos[nombre]
    if etapa == "venta" and "kg_vendidos" in subdocumento and "precio_kg" in subdocumento:
        subdocumento["total"] = calcular_total(subdocumento["kg_vendidos"], subdocumento["precio_kg"])
    return subdocumento


def _nuevo_estado(etapa, accion):
    """Estado del lote que se escribe junto con la etapa, o None si no cambia."""
    completar = accion == ACCION_COMPLETAR
    if etapa == "secado" and completar:
        return ESTADO_LISTO_PARA_CATA
    if etapa == "venta":
        return ESTADO_VENDIDO if completar else ESTADO_EN_VENTA
    return None


def _motivo_del_rechazo(lote, etapa):
    """Por qué el filtro no coincidió, para el mensaje del 409."""
    etapas = lote.get("etapas", {})
    if etapa == "venta":
        if etapas.get("venta", {}).get("estado") == ETAPA_COMPLETADA or lote.get("estado") == ESTADO_VENDIDO:
            return MENSAJE_COMPLETADA
        if "cata" not in lote or lote.get("estado") not in ESTADOS_VENTA:
            return MENSAJE_SIN_CATA
        return "La cata cambió. Recarga e inténtalo otra vez."
    if lote.get("estado") != ESTADO_EN_PROCESO:
        return "El lote ya no está en proceso: sus etapas ya no se pueden cambiar."
    if etapas.get(etapa, {}).get("estado") == ETAPA_COMPLETADA:
        return MENSAJE_COMPLETADA
    anterior = ANTERIOR[etapa]
    if etapas.get(anterior, {}).get("estado") != ETAPA_COMPLETADA:
        return f"Primero completa {CON_ARTICULO[anterior]}."
    return "La etapa anterior cambió. Recarga e inténtalo otra vez."


def registrar(bd, usuario, lote_id, etapa, datos):
    """Guarda en curso o completa el beneficio, el secado o la venta de un lote del productor en sesión.

    Devuelve el detalle del lote ya actualizado.
    """
    if etapa not in ETAPAS_REGISTRABLES:
        raise ErrorApi(404)
    propietario = {"_id": lote_id, "productor_id": usuario["productor_id"]}

    lote = _leer_lote(bd, propietario)
    if lote is None:
        raise ErrorApi(404, MENSAJE_NO_ENCONTRADO)
    proceso = lote["proceso"]
    accion, inicio, fin, campos = _validar(datos, etapa, lote)

    inicio_utc = fechas.a_fecha_utc(inicio)
    cambios = {
        f"etapas.{etapa}": _subdocumento(etapa, proceso, accion, inicio, fin, campos),
        "actualizado_en": fechas.ahora_utc(),
    }
    estado = _nuevo_estado(etapa, accion)
    if estado:
        # En la misma escritura: no hay un instante con la etapa escrita y el estado viejo.
        cambios["estado"] = estado

    resultado = bd.lotes.update_one(
        filtro_de_transicion(lote_id, usuario["productor_id"], etapa, proceso, inicio_utc),
        {"$set": cambios},
    )
    if resultado.matched_count == 0:
        # Solo para elegir la respuesta: la escritura ya no ocurrió.
        actual = bd.lotes.find_one(propietario, PROYECCION_LECTURA)
        if actual is None:
            raise ErrorApi(404, MENSAJE_NO_ENCONTRADO)
        raise ErrorApi(409, _motivo_del_rechazo(actual, etapa), "transicion_invalida")
    return obtener(bd, usuario, lote_id)
