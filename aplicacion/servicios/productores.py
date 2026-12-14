"""Consultas y reglas de la colección `productores`.

La cédula completa nunca sale al frontend: `a_publico` la cambia por sus
últimos 4 dígitos (modelo de datos, sección 9.1).

La cédula solo se corrige desde «Editar» mientras el productor no tenga fincas
ni lotes. Después queda fija: la API responde 409, y la corrección se hace por
Compass con su registro (modelo de datos, sección 5.4).
"""

import re

from pymongo.errors import DuplicateKeyError

from aplicacion.catalogos import MUNICIPIOS_CAUCA
from aplicacion.seguridad.validacion import Campo, ErrorValidacion, validar
from aplicacion.servicios import sesiones
from aplicacion.servicios.usuarios import ahora_utc, error_cuenta_demo
from aplicacion.utilidades.errores import ErrorApi
from aplicacion.utilidades.transacciones import en_transaccion

# De inclusión: un campo nuevo en la colección no sale por accidente.
PROYECCION_PRODUCTOR = {"nombre": 1, "documento": 1, "municipio": 1, "telefono": 1, "activo": 1}

PATRON_DOCUMENTO = re.compile(r"[0-9]{6,10}")
PATRON_TELEFONO = re.compile(r"3[0-9]{9}")
LONGITUD_MAXIMA_BUSQUEDA = 80

ESTADO_ACTIVO = "activo"
ESTADO_INACTIVO = "inactivo"

ESQUEMA_CREAR = {
    "nombre": Campo(str, minimo=3, maximo=80),
    "documento": Campo(str, maximo=10),
    "municipio": Campo(str, opciones=MUNICIPIOS_CAUCA),
    "telefono": Campo(str, maximo=10),
}

# Al editar, el documento vacío significa «conservar el actual».
ESQUEMA_EDITAR = {**ESQUEMA_CREAR, "documento": Campo(str, obligatorio=False, maximo=10)}

ESQUEMA_FILTROS = {
    "q": Campo(str, obligatorio=False, maximo=LONGITUD_MAXIMA_BUSQUEDA),
    "municipio": Campo(str, obligatorio=False, opciones=MUNICIPIOS_CAUCA),
    "estado": Campo(str, obligatorio=False, opciones=(ESTADO_ACTIVO, ESTADO_INACTIVO)),
}

MENSAJE_DOCUMENTO = "La cédula debe tener de 6 a 10 dígitos, solo números."
MENSAJE_TELEFONO = "El celular debe tener 10 dígitos y empezar por 3."
MENSAJE_DUPLICADO = "Ya existe un productor con esa cédula."
MENSAJE_CEDULA_FIJA = "La cédula no se puede cambiar porque el productor ya tiene fincas o lotes."


def documento_final(documento):
    return documento[-4:]


def a_publico(productor):
    """Copia del productor para el frontend, con la cédula recortada a 4 dígitos."""
    publico = {clave: valor for clave, valor in productor.items() if clave != "documento"}
    publico["documento_final"] = documento_final(productor["documento"])
    return publico


def _revisar_formatos(datos):
    errores = {}
    if "documento" in datos and not PATRON_DOCUMENTO.fullmatch(datos["documento"]):
        errores["documento"] = MENSAJE_DOCUMENTO
    if not PATRON_TELEFONO.fullmatch(datos["telefono"]):
        errores["telefono"] = MENSAJE_TELEFONO
    if errores:
        raise ErrorValidacion(errores)


def _error_duplicado():
    return ErrorApi(409, MENSAJE_DUPLICADO, "duplicado", {"campos": {"documento": MENSAJE_DUPLICADO}})


def _error_cedula_fija():
    return ErrorApi(409, MENSAJE_CEDULA_FIJA, "cedula_fija", {"campos": {"documento": MENSAJE_CEDULA_FIJA}})


def _es_productor_demo(bd, productor_id, sesion=None):
    """¿El productor es de una cuenta de demostración? (flujos.md, sección 10.4)

    La marca `es_demo` vive en `usuarios`, así que es una lectura previa y no
    una condición del filtro. No hay carrera: la app nunca pone ni quita esa marca.
    """
    filtro = {"productor_id": productor_id, "es_demo": True}
    return bd.usuarios.find_one(filtro, {"_id": 1}, session=sesion) is not None


def _productores_demo(bd):
    return set(bd.usuarios.distinct("productor_id", {"es_demo": True}))


def _tiene_fincas_o_lotes(bd, productor_id):
    filtro = {"productor_id": productor_id}
    return bool(bd.fincas.count_documents(filtro, limit=1) or bd.lotes.count_documents(filtro, limit=1))


def _filtro(filtros):
    filtro = {}
    texto = filtros.get("q")
    if texto:
        if texto.isdigit():
            filtro["documento"] = texto
        else:
            filtro["nombre"] = {"$regex": re.escape(texto), "$options": "i"}
    if "municipio" in filtros:
        filtro["municipio"] = filtros["municipio"]
    if "estado" in filtros:
        filtro["activo"] = filtros["estado"] == ESTADO_ACTIVO
    return filtro


def _conteos(bd):
    """Columnas «Fincas» y «Lotes activos» (modelo de datos, sección 8.6).

    `con_lotes` cuenta todos los lotes, también los vendidos: con cualquiera de
    ellos la cédula ya no se puede cambiar.
    """
    fincas = {
        fila["_id"]: fila["fincas"]
        for fila in bd.fincas.aggregate([{"$group": {"_id": "$productor_id", "fincas": {"$sum": 1}}}])
    }
    lotes = {
        fila["_id"]: fila["lotes_activos"]
        for fila in bd.lotes.aggregate(
            [
                {"$match": {"estado": {"$ne": "vendido"}}},
                {"$group": {"_id": "$productor_id", "lotes_activos": {"$sum": 1}}},
            ]
        )
    }
    con_lotes = set(bd.lotes.distinct("productor_id"))
    return fincas, lotes, con_lotes


def listar(bd, filtros):
    """Productores que cumplen los filtros ya validados, con sus conteos y los totales."""
    fincas, lotes, con_lotes = _conteos(bd)
    demo = _productores_demo(bd)
    productores = []
    for productor in bd.productores.find(_filtro(filtros), PROYECCION_PRODUCTOR).sort("nombre", 1):
        publico = a_publico(productor)
        publico["fincas"] = fincas.get(productor["_id"], 0)
        publico["lotes_activos"] = lotes.get(productor["_id"], 0)
        publico["cedula_editable"] = publico["fincas"] == 0 and productor["_id"] not in con_lotes
        publico["cuenta_demo"] = productor["_id"] in demo
        productores.append(publico)
    return {
        "productores": productores,
        "total": bd.productores.count_documents({}),
        "activos": bd.productores.count_documents({"activo": True}),
    }


def buscar(bd, productor_id):
    productor = bd.productores.find_one({"_id": productor_id}, PROYECCION_PRODUCTOR)
    return a_publico(productor) if productor else None


def crear(bd, datos):
    datos = validar(datos, ESQUEMA_CREAR)
    _revisar_formatos(datos)
    documento = {**datos, "activo": True, "creado_en": ahora_utc()}
    try:
        productor_id = bd.productores.insert_one(documento).inserted_id
    except DuplicateKeyError:
        raise _error_duplicado() from None
    return buscar(bd, productor_id)


def editar(bd, productor_id, datos):
    datos = validar(datos, ESQUEMA_EDITAR)
    _revisar_formatos(datos)
    actual = bd.productores.find_one({"_id": productor_id}, {"documento": 1})
    if actual is None:
        raise ErrorApi(404)
    if _es_productor_demo(bd, productor_id):
        raise error_cuenta_demo()
    # Reenviar la misma cédula no es un cambio; otra distinta solo se acepta sin fincas ni lotes.
    if "documento" in datos and datos["documento"] != actual["documento"] and _tiene_fincas_o_lotes(bd, productor_id):
        raise _error_cedula_fija()
    try:
        resultado = bd.productores.update_one({"_id": productor_id}, {"$set": datos})
    except DuplicateKeyError:
        raise _error_duplicado() from None
    if resultado.matched_count == 0:
        raise ErrorApi(404)
    return buscar(bd, productor_id)


def cambiar_estado(bd, productor_id, activo):
    """Activa o desactiva el productor y, si tiene cuenta, también su usuario.

    Desactivar cierra las sesiones abiertas de esa cuenta (sube version_sesion y
    borra sus documentos de `sesiones`).
    Un productor de la demo no se desactiva (403 `cuenta_demo`), pero sí se activa.
    Las dos escrituras van en una transacción: o cambian ambas o ninguna
    (modelo de datos, sección 5.5).
    """
    cambio = {"$set": {"activo": activo}}
    if not activo:
        cambio["$inc"] = {"version_sesion": 1}

    def operacion(sesion):
        if not activo and _es_productor_demo(bd, productor_id, sesion):
            raise error_cuenta_demo()
        resultado = bd.productores.update_one({"_id": productor_id}, {"$set": {"activo": activo}}, session=sesion)
        if resultado.matched_count == 0:
            raise ErrorApi(404)
        bd.usuarios.update_one({"productor_id": productor_id}, cambio, session=sesion)
        if not activo:
            usuario = bd.usuarios.find_one({"productor_id": productor_id}, {"_id": 1}, session=sesion)
            if usuario is not None:
                sesiones.borrar_todas(bd, usuario["_id"], sesion)

    en_transaccion(bd, operacion)
    return buscar(bd, productor_id)


def listar_sin_cuenta(bd):
    """Productores activos que todavía no tienen usuario (selector de «Crear usuario»)."""
    con_cuenta = bd.usuarios.distinct("productor_id")
    cursor = bd.productores.find(
        {"activo": True, "_id": {"$nin": con_cuenta}},
        {"nombre": 1, "municipio": 1},
    ).sort("nombre", 1)
    return list(cursor)
