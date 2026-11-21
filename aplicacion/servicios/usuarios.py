"""Consultas y reglas de la colección `usuarios`.

El hash de la contraseña solo se lee aquí, en `autenticar` y en
`cambiar_contrasena`, con consultas propias que nunca se envían al frontend.
Todo lo demás usa PROYECCION_USUARIO (modelo de datos, sección 9.1).
"""

import re
from datetime import datetime, timezone

from bson import ObjectId
from pymongo import ReturnDocument

from aplicacion.catalogos import ROL_PRODUCTOR, ROLES
from aplicacion.seguridad.contrasenas import (
    cifrar,
    error_contrasena_nueva,
    verificar,
    verificar_simulado,
)
from aplicacion.seguridad.validacion import Campo, ErrorValidacion, validar

PROYECCION_USUARIO = {"hash_contrasena": 0, "intentos_fallidos": 0, "bloqueado_hasta": 0}

PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LONGITUD_MAXIMA_CORREO = 254

ESQUEMA_USUARIO_NUEVO = {
    "nombre": Campo(str, minimo=3, maximo=80),
    "correo": Campo(str, maximo=LONGITUD_MAXIMA_CORREO),
    "rol": Campo(str, opciones=ROLES),
}

ETIQUETAS_ROL = {
    "administrador": "Administrador",
    "productor": "Productor",
    "catador": "Catador",
}


def ahora_utc():
    return datetime.now(timezone.utc)


def correo_valido(correo):
    return (
        isinstance(correo, str)
        and len(correo) <= LONGITUD_MAXIMA_CORREO
        and PATRON_CORREO.fullmatch(correo) is not None
    )


def buscar_por_id(bd, usuario_id):
    return bd.usuarios.find_one({"_id": usuario_id}, PROYECCION_USUARIO)


def autenticar(bd, correo, contrasena, ahora):
    """Devuelve el usuario (sin hash) si el correo y la contraseña son correctos.

    Devuelve None en cualquier otro caso: correo inexistente, contraseña
    incorrecta o usuario inactivo. Quien llama no puede distinguirlos.
    """
    usuario = bd.usuarios.find_one({"correo": correo}, {"hash_contrasena": 1, "activo": 1})
    if usuario is None:
        return verificar_simulado(contrasena) or None

    if not verificar(usuario["hash_contrasena"], contrasena) or not usuario["activo"]:
        # Solo como registro: la respuesta no depende de este contador.
        bd.usuarios.update_one({"_id": usuario["_id"]}, {"$inc": {"intentos_fallidos": 1}})
        return None

    return bd.usuarios.find_one_and_update(
        {"_id": usuario["_id"], "activo": True},
        {"$set": {"intentos_fallidos": 0, "bloqueado_hasta": None, "ultimo_ingreso": ahora}},
        projection=PROYECCION_USUARIO,
        return_document=ReturnDocument.AFTER,
    )


def anotar_bloqueo(bd, correo, hasta):
    """Registra en el usuario (si existe) hasta cuándo está bloqueado su correo."""
    bd.usuarios.update_one({"correo": correo}, {"$set": {"bloqueado_hasta": hasta}})


def cambiar_contrasena(bd, usuario_id, actual, nueva):
    """Cambia la contraseña y devuelve la nueva `version_sesion`.

    Subir la versión invalida todas las sesiones abiertas con esta cuenta,
    incluida la de quien hizo el cambio.
    """
    usuario = bd.usuarios.find_one({"_id": usuario_id, "activo": True}, {"hash_contrasena": 1})
    if usuario is None or not verificar(usuario["hash_contrasena"], actual):
        raise ErrorValidacion(
            {"actual": "La contraseña actual no es correcta."},
            "La contraseña actual no es correcta.",
        )
    error = error_contrasena_nueva(nueva)
    if error:
        raise ErrorValidacion({"nueva": error}, error)
    if nueva == actual:
        mensaje = "La nueva contraseña debe ser distinta de la actual."
        raise ErrorValidacion({"nueva": mensaje}, mensaje)

    actualizado = bd.usuarios.find_one_and_update(
        {"_id": usuario_id},
        {
            "$set": {"hash_contrasena": cifrar(nueva), "debe_cambiar_contrasena": False},
            "$inc": {"version_sesion": 1},
        },
        projection={"version_sesion": 1},
        return_document=ReturnDocument.AFTER,
    )
    return actualizado["version_sesion"]


def invalidar_sesiones(bd, usuario_id):
    """Sube `version_sesion`: toda cookie emitida antes deja de servir."""
    bd.usuarios.update_one({"_id": usuario_id}, {"$inc": {"version_sesion": 1}})


def crear_usuario(bd, nombre, correo, contrasena, rol, productor_id=None, debe_cambiar=True):
    """Valida los datos, crea el usuario y devuelve su _id.

    Lanza ErrorValidacion si algún dato no sirve, y DuplicateKeyError si el
    correo ya existe.
    """
    datos = validar({"nombre": nombre, "correo": correo, "rol": rol}, ESQUEMA_USUARIO_NUEVO)
    datos["correo"] = datos["correo"].lower()

    errores = {}
    if not correo_valido(datos["correo"]):
        errores["correo"] = "Escribe un correo válido."
    error = error_contrasena_nueva(contrasena)
    if error:
        errores["contrasena"] = error
    if datos["rol"] == ROL_PRODUCTOR and not isinstance(productor_id, ObjectId):
        errores["productor_id"] = "El productor es obligatorio para este rol."
    if datos["rol"] != ROL_PRODUCTOR and productor_id is not None:
        errores["productor_id"] = "Solo el rol productor tiene productor asociado."
    if errores:
        raise ErrorValidacion(errores)

    documento = {
        "nombre": datos["nombre"],
        "correo": datos["correo"],
        "hash_contrasena": cifrar(contrasena),
        "rol": datos["rol"],
        "activo": True,
        "debe_cambiar_contrasena": bool(debe_cambiar),
        "intentos_fallidos": 0,
        "version_sesion": 0,
        "bloqueado_hasta": None,
        "ultimo_ingreso": None,
        "creado_en": ahora_utc(),
    }
    if productor_id is not None:
        documento["productor_id"] = productor_id
    return bd.usuarios.insert_one(documento).inserted_id
