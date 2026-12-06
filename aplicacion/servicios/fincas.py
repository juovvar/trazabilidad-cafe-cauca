"""Consultas y reglas de la colección `fincas`.

Propiedad: el productor solo ve y edita sus fincas. Su `productor_id` sale
del usuario en sesión (releído de la base en cada petición), nunca del
cuerpo ni de la URL. Una finca ajena responde igual que una inexistente
(404), para no revelar qué fincas existen (modelo de datos, sección 9.2).

El administrador solo las consulta: ve todas, con el nombre del productor,
y puede filtrar por productor. No las crea ni las edita.

Editar una finca no cambia los lotes ya registrados: cada lote guarda una
copia del origen en `origen` (modelo de datos, sección 3.4). Las fincas no
se borran (sección 5.3).
"""

from pymongo.errors import DuplicateKeyError

from aplicacion.catalogos import MAXIMO_FINCAS_DEMO, MUNICIPIOS_CAUCA, ROL_ADMINISTRADOR, VARIEDADES
from aplicacion.esquemas.indices import COLLATION_NOMBRES
from aplicacion.seguridad.validacion import Campo, a_object_id, validar
from aplicacion.servicios.usuarios import ahora_utc
from aplicacion.utilidades.errores import ErrorApi

# De inclusión: un campo nuevo en la colección no sale por accidente.
PROYECCION_FINCA = {
    "productor_id": 1,
    "nombre": 1,
    "vereda": 1,
    "municipio": 1,
    "altura_msnm": 1,
    "hectareas_cafe": 1,
    "variedades": 1,
}

# Lista blanca de registrar y editar. productor_id y creado_en los pone el backend:
# si llegan en el cuerpo, se rechazan como cualquier campo desconocido.
ESQUEMA_FINCA = {
    "nombre": Campo(str, minimo=2, maximo=80),
    "vereda": Campo(str, minimo=2, maximo=80),
    "municipio": Campo(str, opciones=MUNICIPIOS_CAUCA),
    "altura_msnm": Campo(int, minimo=1200, maximo=2300),
    "hectareas_cafe": Campo(float, minimo=0.1, maximo=50, decimales=2),
    "variedades": Campo(list, minimo=1, maximo=5, opciones=VARIEDADES),
}

# Filtros de la lista. El productor no tiene ninguno: cualquier parámetro es un 400.
ESQUEMA_FILTROS_ADMIN = {"productor_id": Campo(str, obligatorio=False, maximo=24)}
ESQUEMA_FILTROS_PRODUCTOR: dict[str, Campo] = {}

MENSAJE_DUPLICADO = "Ya tienes una finca con ese nombre."
MENSAJE_NO_ENCONTRADA = "No se encontró la finca."
MENSAJE_TOPE_DEMO = f"La cuenta de demostración admite hasta {MAXIMO_FINCAS_DEMO} fincas."


def es_administrador(usuario):
    return usuario["rol"] == ROL_ADMINISTRADOR


def filtro_propietario(usuario):
    """Filtro base: vacío para el administrador; el productor de la sesión para el productor."""
    if es_administrador(usuario):
        return {}
    return {"productor_id": usuario["productor_id"]}


def _normalizar_espacios(texto):
    """Recorta los extremos y deja un solo espacio entre palabras."""
    return " ".join(texto.split())


def _limpiar(datos):
    datos = validar(datos, ESQUEMA_FINCA)
    datos["nombre"] = _normalizar_espacios(datos["nombre"])
    datos["vereda"] = _normalizar_espacios(datos["vereda"])
    # Aunque llegue 3, se guarda como double (lo hace validar con float()).
    datos["hectareas_cafe"] = float(datos["hectareas_cafe"])
    return datos


def _error_duplicado():
    return ErrorApi(409, MENSAJE_DUPLICADO, "duplicado", {"campos": {"nombre": MENSAJE_DUPLICADO}})


def _no_encontrada():
    return ErrorApi(404, MENSAJE_NO_ENCONTRADA)


def _nombres_de_productores(bd, ids):
    return {
        productor["_id"]: productor["nombre"]
        for productor in bd.productores.find({"_id": {"$in": list(ids)}}, {"nombre": 1})
    }


def listar(bd, usuario, parametros):
    """Fincas visibles para el usuario, con la cuenta y las hectáreas en café."""
    if es_administrador(usuario):
        filtros = validar(parametros, ESQUEMA_FILTROS_ADMIN)
        filtro = {}
        if "productor_id" in filtros:
            filtro["productor_id"] = a_object_id(filtros["productor_id"])
    else:
        validar(parametros, ESQUEMA_FILTROS_PRODUCTOR)
        filtro = filtro_propietario(usuario)

    fincas = list(bd.fincas.find(filtro, PROYECCION_FINCA).sort("nombre", 1).collation(COLLATION_NOMBRES))
    if es_administrador(usuario):
        nombres = _nombres_de_productores(bd, {finca["productor_id"] for finca in fincas})
        for finca in fincas:
            finca["productor"] = nombres.get(finca["productor_id"], "")
    return {
        "fincas": fincas,
        "total": len(fincas),
        "hectareas": round(sum(finca["hectareas_cafe"] for finca in fincas), 2),
    }


def buscar(bd, usuario, finca_id):
    """La finca si el usuario puede verla; si no existe o es ajena, None."""
    return bd.fincas.find_one({"_id": finca_id, **filtro_propietario(usuario)}, PROYECCION_FINCA)


def obtener(bd, usuario, finca_id):
    finca = buscar(bd, usuario, finca_id)
    if finca is None:
        raise _no_encontrada()
    return finca


def crear(bd, usuario, datos):
    """Registra una finca del productor en sesión.

    Una cuenta de demostración tiene tope (MAXIMO_FINCAS_DEMO). Contar y luego
    insertar no es atómico: peticiones simultáneas pueden pasarlo por pocas
    unidades (flujos.md, sección 10), lo que en la demostración no importa.
    """
    datos = _limpiar(datos)
    if usuario.get("es_demo") and bd.fincas.count_documents(
        {"productor_id": usuario["productor_id"]}
    ) >= MAXIMO_FINCAS_DEMO:
        raise ErrorApi(409, MENSAJE_TOPE_DEMO, "tope_demo_fincas")
    documento = {"productor_id": usuario["productor_id"], **datos, "creado_en": ahora_utc()}
    try:
        finca_id = bd.fincas.insert_one(documento).inserted_id
    except DuplicateKeyError:
        raise _error_duplicado() from None
    return obtener(bd, usuario, finca_id)


def editar(bd, usuario, finca_id, datos):
    """Edita una finca del productor en sesión con $set de la lista blanca.

    Nunca reemplaza el documento: productor_id y creado_en no cambian.
    """
    datos = _limpiar(datos)
    try:
        resultado = bd.fincas.update_one({"_id": finca_id, **filtro_propietario(usuario)}, {"$set": datos})
    except DuplicateKeyError:
        raise _error_duplicado() from None
    if resultado.matched_count == 0:
        raise _no_encontrada()
    return obtener(bd, usuario, finca_id)
