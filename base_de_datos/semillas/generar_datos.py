"""Datos de demostración de Bitácora Cafetera (paso 8).

Este módulo solo arma los datos: no se conecta a MongoDB. Los carga
`herramientas/cargar_demostracion.py`, que crea los usuarios con los
servicios de la aplicación, y `aplicacion/servicios/demostracion.py`, que
crea las fincas y los lotes (en la carga y en cada reinicio de los datos).

Los datos son deterministas:
- Las cifras que importan para los reportes (municipio, proceso, estado,
  puntaje y precio de cada lote) están fijas en `LOTES`.
- Los datos secundarios (kilos, humedad, horas de fermentación...) salen de
  `random.Random` con una semilla fija por lote.
- Las fechas son relativas a `referencia` (el día de la carga): cada lote
  guarda cuántos días atrás empezó su cosecha, y la cadena cosecha → beneficio
  → secado → cata → venta se arma hacia adelante. Toda cata y toda venta cae
  entre 1 y 145 días antes de la referencia, dentro del rango por defecto de
  los reportes (seis meses de calendario), y nada queda en el futuro.
- Los códigos son fijos (`CODIGOS_DEMO`, de CAU-2026-0002 a CAU-2026-0031) y
  no dependen de la referencia: siguen el orden de registro, que es el mismo
  para cualquier día. Así el README y la demo coinciden siempre, también
  después de cada reinicio (aplicacion/servicios/demostracion.py). La
  contracara: desde 2027, algunos lotes llevan 2026 en el código aunque su
  fecha sea de 2027. Es una excepción de la demo; ninguna regla de la app
  deduce el año a partir del código.

Los correos usan DOMINIO_DEMO (`bitacora.example`), un dominio reservado
(RFC 2606) que no pertenece a nadie; la app no deja usarlo en otras cuentas.
El cargador marca además cada usuario con `es_demo: true`, pero borra la demo
por el dominio y las cédulas, para limpiar también las cargas anteriores a
esa marca. Las dos cuentas públicas (CORREO_DEMO_PRODUCTOR
y CORREO_DEMO_CATADOR) están en aplicacion/catalogos.py.
"""

import random
from datetime import timedelta

from aplicacion.catalogos import (
    ANTIGUEDAD_MAXIMA_COSECHA_DIAS,
    CORREO_DEMO_CATADOR,
    CORREO_DEMO_PRODUCTOR,
    DOMINIO_DEMO,
    DURACION_MAXIMA_COSECHA_DIAS,
    ESPERA_MAXIMA_DIAS,
    ETAPA_COMPLETADA,
    ETAPA_EN_CURSO,
    ESTADO_CATADO,
    ESTADO_EN_PROCESO,
    ESTADO_EN_VENTA,
    ESTADO_LISTO_PARA_CATA,
    ESTADO_VENDIDO,
    METODOS_SECADO,
    METODOS_SECADO_CEREZA,
    NOTAS_SABOR,
    PROCESO_HONEY,
    PROCESO_LAVADO,
    PROCESO_NATURAL,
    TIPOS_TANQUE,
    TOLERANCIA_DIAS_ETAPA,
    duracion_dias,
)
from aplicacion.servicios.catas import clasificar
from aplicacion.servicios.etapas import calcular_total
from aplicacion.servicios.lotes import _formatear_codigo
from aplicacion.utilidades.fechas import a_dia_colombia, a_fecha_utc

SEMILLA = 2026
# Días antes de la referencia en que se registran productores, usuarios y fincas.
DIAS_ALTA = 185
# Máximo de días hacia atrás de una cata o una venta (el rango por defecto
# de los reportes empieza al menos 151 días antes de hoy).
DIAS_MAXIMOS_CATA_VENTA = 145
# Códigos fijos de los 30 lotes. Empiezan en 0002 porque la primera carga en
# Atlas encontró el 0001 ya gastado (queda como hueco); así no cambian los
# códigos que ya cita el README.
ANIO_CODIGOS_DEMO = 2026
PRIMER_NUMERO_DEMO = 2

# ---------- Personas ----------

PRODUCTORES = (
    {"clave": "rosa", "nombre": "Rosa Elvira Chicangana", "documento": "25281734",
     "municipio": "Inzá", "telefono": "3127745210", "correo": CORREO_DEMO_PRODUCTOR},
    {"clave": "jesus", "nombre": "Jesús Antonio Quilindo", "documento": "10547823",
     "municipio": "Cajibío", "telefono": "3146083371", "correo": f"jesus.quilindo@{DOMINIO_DEMO}"},
    {"clave": "maria", "nombre": "María Fernanda Ledezma", "documento": "34329561",
     "municipio": "El Tambo", "telefono": "3205518946", "correo": f"maria.ledezma@{DOMINIO_DEMO}"},
    {"clave": "hernan", "nombre": "Hernán Darío Guzmán", "documento": "76318420",
     "municipio": "Popayán", "telefono": "3113972604", "correo": f"hernan.guzman@{DOMINIO_DEMO}"},
    {"clave": "luz", "nombre": "Luz Dary Pito", "documento": "25482917",
     "municipio": "Piendamó", "telefono": "3168820453", "correo": f"luz.pito@{DOMINIO_DEMO}"},
)

CEDULAS_DEMO = tuple(productor["documento"] for productor in PRODUCTORES)

CATADORES = (
    {"nombre": "Claudia Patricia Muñoz", "correo": CORREO_DEMO_CATADOR},
    {"nombre": "Óscar Iván Realpe", "correo": f"oscar.realpe@{DOMINIO_DEMO}"},
)

# Inzá tiene las fincas más altas y los mejores puntajes; Piendamó, la más baja.
FINCAS = (
    {"clave": "alto_andes", "productor": "rosa", "nombre": "Alto de los Andes", "vereda": "Turminá",
     "municipio": "Inzá", "altura_msnm": 1880, "hectareas_cafe": 2.8, "variedades": ["castillo", "tabi"]},
    {"clave": "el_cedro", "productor": "rosa", "nombre": "El Cedro", "vereda": "San Miguel",
     "municipio": "Inzá", "altura_msnm": 1760, "hectareas_cafe": 1.5, "variedades": ["caturra", "colombia"]},
    {"clave": "el_diviso", "productor": "jesus", "nombre": "El Diviso", "vereda": "La Pedregosa",
     "municipio": "Cajibío", "altura_msnm": 1790, "hectareas_cafe": 3.2, "variedades": ["castillo", "caturra"]},
    {"clave": "villa_luz", "productor": "maria", "nombre": "Villa Luz", "vereda": "Uribe",
     "municipio": "El Tambo", "altura_msnm": 1690, "hectareas_cafe": 4.0, "variedades": ["castillo", "cenicafe_1"]},
    {"clave": "los_naranjos", "productor": "hernan", "nombre": "Los Naranjos", "vereda": "Santa Bárbara",
     "municipio": "Popayán", "altura_msnm": 1740, "hectareas_cafe": 2.5, "variedades": ["colombia", "castillo"]},
    {"clave": "la_primavera", "productor": "hernan", "nombre": "La Primavera", "vereda": "Las Piedras",
     "municipio": "Timbío", "altura_msnm": 1710, "hectareas_cafe": 1.8, "variedades": ["caturra"]},
    {"clave": "san_isidro", "productor": "luz", "nombre": "San Isidro", "vereda": "Tunía",
     "municipio": "Piendamó", "altura_msnm": 1640, "hectareas_cafe": 3.6, "variedades": ["castillo", "colombia"]},
)

# ---------- Lotes ----------

# Hasta dónde llega cada lote en proceso.
SOLO_COSECHA = "solo_cosecha"
BENEFICIO_EN_CURSO = "beneficio_en_curso"
BENEFICIO_COMPLETADO = "beneficio_completado"
SECADO_EN_CURSO = "secado_en_curso"
# Venta en curso: solo comprador y precio ofrecido, o también los kilos.
OFRECIDO = "ofrecido"
CON_KILOS = "con_kilos"


def _lote(finca, variedad, proceso, estado, dias, puntaje=None, precio=None, detalle=None, fraccion=1.0):
    return {
        "finca": finca, "variedad": variedad, "proceso": proceso, "estado": estado,
        "dias": dias, "puntaje": puntaje, "precio": precio, "detalle": detalle, "fraccion": fraccion,
    }


L, H, N = PROCESO_LAVADO, PROCESO_HONEY, PROCESO_NATURAL

# `dias`: cuántos días antes de la referencia empieza la cosecha.
# Precios en COP por kg de pergamino seco: natural y honey se pagan mejor que lavado.
LOTES = (
    # Vendidos (11): ventas completadas en cinco meses distintos.
    _lote("alto_andes", "tabi", N, ESTADO_VENDIDO, 175, 88.25, 36500),
    _lote("villa_luz", "castillo", L, ESTADO_VENDIDO, 158, 82.5, 26800),
    _lote("san_isidro", "castillo", L, ESTADO_VENDIDO, 150, 80.25, 26000, fraccion=0.85),
    _lote("el_diviso", "caturra", H, ESTADO_VENDIDO, 140, 85.25, 32500),
    _lote("el_cedro", "caturra", L, ESTADO_VENDIDO, 128, 86.5, 29500),
    _lote("la_primavera", "caturra", N, ESTADO_VENDIDO, 118, 85.5, 35000),
    _lote("los_naranjos", "colombia", L, ESTADO_VENDIDO, 115, 83.25, 27200),
    _lote("villa_luz", "cenicafe_1", H, ESTADO_VENDIDO, 104, 83.75, 31000, fraccion=0.85),
    _lote("san_isidro", "colombia", N, ESTADO_VENDIDO, 95, 81.5, 33800),
    _lote("alto_andes", "castillo", H, ESTADO_VENDIDO, 88, 89.5, 34500),
    _lote("el_diviso", "castillo", L, ESTADO_VENDIDO, 50, 84.5, 28000),
    # En venta (4): venta en curso.
    _lote("el_cedro", "colombia", N, ESTADO_EN_VENTA, 75, 87.75, 37000, OFRECIDO),
    _lote("san_isidro", "castillo", L, ESTADO_EN_VENTA, 55, 78.5, 25500, OFRECIDO),
    _lote("el_diviso", "castillo", H, ESTADO_EN_VENTA, 48, 86.0, 33000, CON_KILOS),
    _lote("villa_luz", "castillo", L, ESTADO_EN_VENTA, 40, 81.75, 27000, OFRECIDO),
    # Catados (5).
    _lote("los_naranjos", "castillo", N, ESTADO_CATADO, 58, 84.75),
    _lote("san_isidro", "colombia", H, ESTADO_CATADO, 45, 79.75),
    _lote("la_primavera", "caturra", L, ESTADO_CATADO, 42, 84.0),
    _lote("villa_luz", "cenicafe_1", L, ESTADO_CATADO, 38, 84.25),
    _lote("alto_andes", "tabi", L, ESTADO_CATADO, 34, 85.75),
    # Listos para cata (5).
    _lote("villa_luz", "castillo", N, ESTADO_LISTO_PARA_CATA, 52),
    _lote("el_diviso", "caturra", N, ESTADO_LISTO_PARA_CATA, 50),
    _lote("los_naranjos", "colombia", L, ESTADO_LISTO_PARA_CATA, 30),
    _lote("alto_andes", "castillo", H, ESTADO_LISTO_PARA_CATA, 28),
    _lote("la_primavera", "caturra", H, ESTADO_LISTO_PARA_CATA, 26),
    # En proceso (5).
    _lote("el_cedro", "caturra", L, ESTADO_EN_PROCESO, 18, detalle=SECADO_EN_CURSO),
    _lote("los_naranjos", "colombia", H, ESTADO_EN_PROCESO, 12, detalle=SECADO_EN_CURSO),
    _lote("villa_luz", "cenicafe_1", H, ESTADO_EN_PROCESO, 7, detalle=BENEFICIO_COMPLETADO),
    _lote("el_diviso", "castillo", L, ESTADO_EN_PROCESO, 4, detalle=BENEFICIO_EN_CURSO),
    _lote("san_isidro", "castillo", N, ESTADO_EN_PROCESO, 3, detalle=SOLO_COSECHA),
)

CODIGOS_DEMO = tuple(
    _formatear_codigo(ANIO_CODIGOS_DEMO, PRIMER_NUMERO_DEMO + posicion) for posicion in range(len(LOTES))
)
ULTIMO_NUMERO_DEMO = PRIMER_NUMERO_DEMO + len(LOTES) - 1

COMPRADORES = (
    "Exportadora Origen Andino",
    "Tostaduría La Ermita",
    "Compradora Valle de Pubenza",
    "Café de Altura Importaciones",
)

# La primera nota de cada proceso aparece siempre; así el reporte 8.7 muestra
# frutos rojos en el natural, panela en el honey y cítrico en el lavado.
NOTAS_POR_PROCESO = {
    PROCESO_NATURAL: ("frutos_rojos", "chocolate", "floral", "panela"),
    PROCESO_HONEY: ("panela", "caramelo", "chocolate", "citrico"),
    PROCESO_LAVADO: ("citrico", "floral", "panela", "caramelo"),
}

OBSERVACIONES = {
    "no_especial": (
        "Taza limpia pero plana, acidez baja y final corto.",
        "Cuerpo ligero; se percibe algo de astringencia al final.",
    ),
    "muy_bueno": (
        "Dulzor agradable a panela, acidez media y cuerpo redondo.",
        "Taza balanceada y limpia, con final dulce de mediana duración.",
    ),
    "excelente": (
        "Acidez brillante tipo mandarina, cuerpo medio y sedoso. Final largo y dulce.",
        "Aroma intenso y complejo; dulzor alto y acidez jugosa bien integrada.",
    ),
    "excepcional": (
        "Taza muy compleja y limpia, con dulzor persistente y acidez vibrante.",
    ),
}

RANGOS_HONEY = {"amarillo": (30, 50), "rojo": (55, 80), "negro": (85, 98)}


# ---------- Armado ----------


def _hora(dia, horas):
    """Un día de Colombia más unas horas, en UTC (05:00Z es la medianoche)."""
    return a_fecha_utc(dia) + timedelta(hours=horas)


def _decimal(valor, decimales=1):
    return float(round(valor, decimales))


def _cosecha(rng, inicio):
    fin = inicio + timedelta(days=rng.randint(0, 2))
    return fin, {
        "estado": ETAPA_COMPLETADA,
        "fecha_inicio": a_fecha_utc(inicio),
        "fecha_fin": a_fecha_utc(fin),
        "kg_cereza": float(rng.randrange(700, 1601, 10)),
        "porcentaje_madura": _decimal(rng.uniform(86, 96)),
    }


def _beneficio(rng, proceso, inicio, kg_cereza, completado):
    """Beneficio según el proceso (esquema flexible). Devuelve (fin, subdocumento)."""
    beneficio = {"estado": ETAPA_COMPLETADA if completado else ETAPA_EN_CURSO, "fecha_inicio": a_fecha_utc(inicio)}
    if proceso == PROCESO_NATURAL:
        dias = rng.randint(18, 25)
        fin = inicio + timedelta(days=dias)
        beneficio["dias_secado_cereza"] = dias
        beneficio["metodo_secado_cereza"] = rng.choice(METODOS_SECADO_CEREZA)
    else:
        fin = inicio + timedelta(days=1)
        beneficio["kg_pergamino_humedo"] = _decimal(kg_cereza * rng.uniform(0.40, 0.43))
        if proceso == PROCESO_LAVADO:
            beneficio["horas_fermentacion"] = rng.randint(14, 30)
            beneficio["tipo_tanque"] = rng.choice(TIPOS_TANQUE)
            if completado:
                beneficio["numero_lavadas"] = rng.randint(2, 4)
                beneficio["porcentaje_flotes"] = _decimal(rng.uniform(1, 4))
        else:
            tipo = rng.choice(tuple(RANGOS_HONEY))
            beneficio["tipo_honey"] = tipo
            beneficio["porcentaje_mucilago"] = float(rng.randint(*RANGOS_HONEY[tipo]))
    if completado:
        beneficio["fecha_fin"] = a_fecha_utc(fin)
    return fin, beneficio


def _secado(rng, inicio, kg_cereza, referencia, completado):
    secado = {
        "estado": ETAPA_COMPLETADA if completado else ETAPA_EN_CURSO,
        "fecha_inicio": a_fecha_utc(inicio),
        "metodo": rng.choice(METODOS_SECADO),
    }
    if not completado:
        # Va en el día N, con una humedad todavía alta.
        secado["dias"] = (referencia - inicio).days
        secado["humedad_final"] = _decimal(rng.uniform(13, 22))
        return None, secado
    dias = rng.randint(12, 20)
    fin = inicio + timedelta(days=dias)
    secado["fecha_fin"] = a_fecha_utc(fin)
    secado["dias"] = dias
    secado["humedad_final"] = _decimal(rng.uniform(10.5, 11.8))
    secado["kg_pergamino_seco"] = _decimal(kg_cereza * rng.uniform(0.19, 0.22))
    return fin, secado


def _cata(rng, especificacion, fin_secado, catador):
    dia = fin_secado + timedelta(days=rng.randint(3, 8))
    puntaje = especificacion["puntaje"]
    clasificacion = clasificar(puntaje)
    primera, *resto = NOTAS_POR_PROCESO[especificacion["proceso"]]
    elegidas = {primera, *rng.sample(resto, rng.randint(1, 2))}
    cata = {
        "puntaje": puntaje,
        "clasificacion": clasificacion,
        "notas": [nota for nota in NOTAS_SABOR if nota in elegidas],
        "observaciones": rng.choice(OBSERVACIONES[clasificacion]),
        "catador_id": catador["_id"],
        "catador_nombre": catador["nombre"],
        "fecha": _hora(dia, rng.randint(9, 12)),  # entre las 14:00 y las 17:00Z
    }
    return dia, cata


def _venta(rng, especificacion, dia_cata, kg_seco):
    inicio = dia_cata + timedelta(days=rng.randint(2, 6))
    venta = {
        "estado": ETAPA_EN_CURSO,
        "fecha_inicio": a_fecha_utc(inicio),
        "comprador": rng.choice(COMPRADORES),
        "precio_kg": especificacion["precio"],
    }
    if especificacion["estado"] == ESTADO_EN_VENTA and especificacion["detalle"] == OFRECIDO:
        return inicio, venta
    kg_vendidos = _decimal(kg_seco * especificacion["fraccion"])
    venta["kg_vendidos"] = kg_vendidos
    venta["total"] = calcular_total(kg_vendidos, especificacion["precio"])
    if especificacion["estado"] == ESTADO_VENDIDO:
        fin = inicio + timedelta(days=rng.randint(3, 8))
        venta["estado"] = ETAPA_COMPLETADA
        venta["fecha_fin"] = a_fecha_utc(fin)
        # El orden de las claves sigue el del modelo de datos.
        venta = {clave: venta[clave] for clave in
                 ("estado", "fecha_inicio", "fecha_fin", "comprador", "kg_vendidos", "precio_kg", "total")}
        return fin, venta
    return inicio, venta


def armar_lote(indice, referencia, origen, catador):
    """El lote `LOTES[indice]` para el día `referencia`, sin código ni referencias.

    `origen` es la copia de la finca y del productor (leídos de la base) y
    `catador`, un dict con `_id` y `nombre`. El cargador agrega `codigo`,
    `productor_id` y `finca_id`.
    """
    especificacion = LOTES[indice]
    rng = random.Random(SEMILLA * 1000 + indice)  # noqa: S311 - datos de demostración reproducibles, no criptografía
    estado = especificacion["estado"]
    detalle = especificacion["detalle"]
    proceso = especificacion["proceso"]

    fin_cosecha, cosecha = _cosecha(rng, referencia - timedelta(days=especificacion["dias"]))
    etapas = {"cosecha": cosecha}
    creado_en = _hora(fin_cosecha, 16)
    actualizado_en = creado_en
    lote = {
        "origen": origen,
        "variedad": especificacion["variedad"],
        "proceso": proceso,
        "estado": estado,
        "etapas": etapas,
    }

    if detalle != SOLO_COSECHA:
        fin_beneficio, etapas["beneficio"] = _beneficio(
            rng, proceso, fin_cosecha, cosecha["kg_cereza"], completado=detalle != BENEFICIO_EN_CURSO
        )
        actualizado_en = _hora(fin_beneficio if detalle != BENEFICIO_EN_CURSO else fin_cosecha, 16)
        if detalle not in (BENEFICIO_EN_CURSO, BENEFICIO_COMPLETADO):
            fin_secado, etapas["secado"] = _secado(
                rng, fin_beneficio, cosecha["kg_cereza"], referencia, completado=detalle != SECADO_EN_CURSO
            )
            actualizado_en = _hora(fin_secado or referencia - timedelta(days=1), 16)
            if estado in (ESTADO_CATADO, ESTADO_EN_VENTA, ESTADO_VENDIDO):
                dia_cata, lote["cata"] = _cata(rng, especificacion, fin_secado, catador)
                actualizado_en = lote["cata"]["fecha"]
                if estado != ESTADO_CATADO:
                    dia_venta, etapas["venta"] = _venta(
                        rng, especificacion, dia_cata, etapas["secado"]["kg_pergamino_seco"]
                    )
                    actualizado_en = _hora(dia_venta, 16)

    lote["creado_en"] = creado_en
    lote["actualizado_en"] = actualizado_en
    revisar_lote(lote, referencia)
    return lote


def revisar_lote(lote, referencia):
    """Defensa del generador: fechas en orden y en el pasado. Lanza ValueError si algo no cuadra."""
    etapas = lote["etapas"]
    anterior = None
    for nombre in ("cosecha", "beneficio", "secado", "venta"):
        etapa = etapas.get(nombre)
        if etapa is None:
            break
        if anterior is not None and etapa["fecha_inicio"] < anterior:
            raise ValueError(f"{nombre} empieza antes de que termine lo anterior")
        anterior = etapa.get("fecha_fin", etapa["fecha_inicio"])
        if nombre == "secado" and "cata" in lote:
            if lote["cata"]["fecha"] < anterior:
                raise ValueError("la cata es anterior al fin del secado")
            # La venta empieza el día de la cata o después.
            anterior = a_fecha_utc(a_dia_colombia(lote["cata"]["fecha"]))

    fechas_del_lote = [lote["creado_en"], lote["actualizado_en"]]
    fechas_del_lote += [
        valor for etapa in etapas.values() for clave, valor in etapa.items() if clave.startswith("fecha")
    ]
    if "cata" in lote:
        fechas_del_lote.append(lote["cata"]["fecha"])
    if max(fechas_del_lote) >= a_fecha_utc(referencia):
        raise ValueError("el lote tiene fechas desde la referencia en adelante")

    limite_reportes = a_fecha_utc(referencia - timedelta(days=DIAS_MAXIMOS_CATA_VENTA))
    for fecha in (lote.get("cata", {}).get("fecha"), etapas.get("venta", {}).get("fecha_inicio")):
        if fecha is not None and fecha < limite_reportes:
            raise ValueError("la cata o la venta quedan fuera del rango por defecto de los reportes")
    revisar_limites(lote)


def revisar_limites(lote):
    """Los límites de fechas que la app exige al registrar (catalogos.py; flujos.md, 6.1 y 7).

    La antigüedad se mide el día del registro (`creado_en`), como la mediría la API.
    """
    etapas = lote["etapas"]
    cosecha = etapas["cosecha"]
    inicio_cosecha = a_dia_colombia(cosecha["fecha_inicio"])
    if (a_dia_colombia(lote["creado_en"]) - inicio_cosecha).days > ANTIGUEDAD_MAXIMA_COSECHA_DIAS:
        raise ValueError("la cosecha era demasiado antigua al registrar el lote")
    if (a_dia_colombia(cosecha["fecha_fin"]) - inicio_cosecha).days > DURACION_MAXIMA_COSECHA_DIAS:
        raise ValueError("la cosecha dura más de lo permitido")
    anterior = "cosecha"
    for nombre in ("beneficio", "secado", "venta"):
        etapa = etapas.get(nombre)
        if etapa is None:
            break
        inicio = a_dia_colombia(etapa["fecha_inicio"])
        if nombre in ESPERA_MAXIMA_DIAS:
            espera = (inicio - a_dia_colombia(etapas[anterior]["fecha_fin"])).days
            if espera > ESPERA_MAXIMA_DIAS[nombre]:
                raise ValueError(f"{nombre} empieza demasiado tarde")
        if "fecha_fin" in etapa:
            dias = (a_dia_colombia(etapa["fecha_fin"]) - inicio).days
            minima, maxima = duracion_dias(nombre, lote["proceso"])
            if not minima <= dias <= maxima:
                raise ValueError(f"{nombre} dura {dias} días, fuera de {minima}–{maxima}")
            escritos = etapa.get("dias_secado_cereza", etapa.get("dias"))
            if escritos is not None and abs(escritos - dias) > TOLERANCIA_DIAS_ETAPA:
                raise ValueError(f"los días de {nombre} no coinciden con sus fechas")
        anterior = nombre


def ordenar_y_codificar(lotes):
    """Ordena los lotes armados (en el orden de `LOTES`) y les pone su código fijo.

    El orden es el de registro (`creado_en`), con el índice para desempatar.
    No depende de la referencia: todas las fechas se desplazan lo mismo y el
    azar tiene semilla fija por lote. Devuelve una lista nueva con `codigo`
    primero.
    """
    if len(lotes) != len(LOTES):
        raise ValueError("Se esperaban los lotes de LOTES, en su orden.")
    orden = sorted(range(len(lotes)), key=lambda indice: (lotes[indice]["creado_en"], indice))
    return [{"codigo": CODIGOS_DEMO[posicion], **lotes[indice]} for posicion, indice in enumerate(orden)]


def origen_de(finca, productor):
    """La copia `origen` del lote, como la arma `servicios/lotes.py`."""
    return {
        "finca": finca["nombre"],
        "vereda": finca["vereda"],
        "municipio": finca["municipio"],
        "altura_msnm": finca["altura_msnm"],
        "productor": productor["nombre"],
    }
