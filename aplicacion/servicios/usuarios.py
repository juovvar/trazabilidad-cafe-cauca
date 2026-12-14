"""Consultas y reglas de la colección `usuarios`.

El hash de la contraseña solo se lee aquí, en `autenticar` y en
`cambiar_contrasena`, con consultas propias que nunca se envían al frontend.
Todo lo demás usa PROYECCION_USUARIO (modelo de datos, sección 9.1).

Las contraseñas temporales (crear y restablecer) se generan aquí, se guardan
solo como hash y se devuelven una única vez a quien llama. Nunca van a los
registros.
"""

import re
import secrets
from datetime import datetime, timezone
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from aplicacion.catalogos import DOMINIO_DEMO, ROL_ADMINISTRADOR, ROL_PRODUCTOR, ROLES, es_correo_demo
from aplicacion.seguridad.contrasenas import (
    cifrar,
    error_contrasena_nueva,
    verificar,
    verificar_simulado,
)
from aplicacion.seguridad.validacion import Campo, ErrorValidacion, a_object_id, validar
from aplicacion.servicios import sesiones
from aplicacion.utilidades.errores import ErrorApi
from aplicacion.utilidades.transacciones import en_transaccion

PROYECCION_USUARIO = {"hash_contrasena": 0, "intentos_fallidos": 0, "bloqueado_hasta": 0}

# Lista de usuarios del administrador: de inclusión, solo lo que muestra la pantalla.
PROYECCION_LISTA_USUARIOS = {
    "nombre": 1,
    "correo": 1,
    "rol": 1,
    "activo": 1,
    "ultimo_ingreso": 1,
    "productor_id": 1,
    "es_demo": 1,
}

# Cuentas de demostración (flujos.md, sección 10.4): el administrador no las edita,
# no les restablece la contraseña ni las desactiva (sí puede activarlas). La
# condición va en el filtro de la escritura, como la del principal.
FILTRO_NO_DEMO = {"es_demo": {"$ne": True}}

# Sin caracteres que se confunden al dictarlos o copiarlos a mano (0/O, 1/l/I).
ALFABETO_TEMPORAL = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
GRUPOS_TEMPORAL = 3
LARGO_GRUPO_TEMPORAL = 4

PATRON_CORREO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LONGITUD_MAXIMA_CORREO = 254

ESQUEMA_USUARIO_NUEVO = {
    "nombre": Campo(str, minimo=3, maximo=80),
    "correo": Campo(str, maximo=LONGITUD_MAXIMA_CORREO),
    "rol": Campo(str, opciones=ROLES),
}

ESQUEMA_CREAR_DESDE_API = {
    **ESQUEMA_USUARIO_NUEVO,
    "productor_id": Campo(str, obligatorio=False, maximo=24),
}

ESQUEMA_EDITAR = {
    "nombre": ESQUEMA_USUARIO_NUEVO["nombre"],
    "correo": ESQUEMA_USUARIO_NUEVO["correo"],
}

# Perfil (flujos.md, caso 12): cada cuenta cambia solo su propio nombre, con la misma regla.
ESQUEMA_NOMBRE_PROPIO = {"nombre": ESQUEMA_USUARIO_NUEVO["nombre"]}

MENSAJE_CORREO_DUPLICADO = "Ya existe un usuario con ese correo."
MENSAJE_PRODUCTOR_CON_CUENTA = "Ese productor ya tiene cuenta."
MENSAJE_CUENTA_PROTEGIDA = "Esta cuenta de administrador no se puede modificar desde la aplicación."
MENSAJE_SOLO_PRINCIPAL_CREA = "Solo el administrador principal crea cuentas de administrador."
MENSAJE_CORREO_RESERVADO = "Ese correo está reservado para el administrador principal."
MENSAJE_DOMINIO_DEMO = f"Los correos @{DOMINIO_DEMO} están reservados para las cuentas de demostración."
MENSAJE_CUENTA_DEMO = (
    "Las cuentas de demostración no se modifican desde la aplicación: se administran con cargar_demostracion."
)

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


def buscar_cuenta_demo(bd, correo, rol):
    """La cuenta pública de demostración del rol, lista para entrar, o None.

    Solo lectura: la entrada con un botón no escribe en la base (ni
    `ultimo_ingreso` ni el contador de fallos; flujos.md, sección 10).
    `$ne: True` y no `False`, para que una cuenta sin el campo no quede fuera.
    """
    return bd.usuarios.find_one(
        {
            "correo": correo,
            "rol": rol,
            "es_demo": True,
            "activo": True,
            "debe_cambiar_contrasena": {"$ne": True},
        },
        PROYECCION_USUARIO,
    )


def anotar_bloqueo(bd, correo, hasta):
    """Registra en el usuario (si existe) hasta cuándo está bloqueado su correo."""
    bd.usuarios.update_one({"correo": correo}, {"$set": {"bloqueado_hasta": hasta}})


def cambiar_contrasena(bd, usuario_id, actual, nueva):
    """Cambia la contraseña y devuelve la nueva `version_sesion`.

    Subir la versión invalida todas las sesiones abiertas con esta cuenta,
    incluida la de quien hizo el cambio, y sus documentos de `sesiones` se borran.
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
    sesiones.borrar_todas(bd, usuario_id)
    return actualizado["version_sesion"]


def crear_usuario(bd, nombre, correo, contrasena, rol, productor_id=None, debe_cambiar=True, es_demo=False):
    """Valida los datos, crea el usuario y devuelve su _id.

    Lanza ErrorValidacion si algún dato no sirve, y DuplicateKeyError si el
    correo ya existe. `es_demo` solo lo pasa cargar_demostracion (la API no lo
    acepta) y nunca con el rol administrador: eso es un error de programación
    (ValueError), no un dato del usuario.
    """
    if es_demo and rol == ROL_ADMINISTRADOR:
        raise ValueError("No hay cuentas de demostración con rol administrador.")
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
    if es_demo:
        documento["es_demo"] = True
    return bd.usuarios.insert_one(documento).inserted_id


# ---------- Administración de usuarios ----------


def generar_contrasena_temporal():
    """Contraseña temporal al azar, por ejemplo «k7Pq-x3Mz-9tRw» (14 caracteres)."""
    grupos = (
        "".join(secrets.choice(ALFABETO_TEMPORAL) for _ in range(LARGO_GRUPO_TEMPORAL))
        for _ in range(GRUPOS_TEMPORAL)
    )
    return "-".join(grupos)


def _error_duplicado(campo):
    if campo == "productor_id":
        mensaje = MENSAJE_PRODUCTOR_CON_CUENTA
    else:
        campo, mensaje = "correo", MENSAJE_CORREO_DUPLICADO
    return ErrorApi(409, mensaje, "duplicado", {"campos": {campo: mensaje}})


def _campo_duplicado(error):
    """Qué índice único rechazó la escritura: el del correo o el del productor."""
    clave = (error.details or {}).get("keyPattern") or {}
    return "productor_id" if "productor_id" in clave else "correo"


# ---------- Administrador principal (flujos.md, caso 4, E8) ----------
#
# Crear, desactivar, activar, restablecer la contraseña y editar (nombre o correo) a
# un administrador solo lo hace el principal (ADMIN_PRINCIPAL_CORREO), y al principal
# no lo toca nadie desde la app, ni él mismo. Sin la variable, nadie crea ni modifica
# administradores desde la app. Su correo queda reservado: la API no deja crear ni
# editar otra cuenta con él (solo la CLI `crear_administrador` lo crea).
# `principal` llega ya en minúsculas, o None si la variable no está definida.


def es_principal(usuario, principal):
    return principal is not None and usuario["correo"].lower() == principal


def puede_crear_administradores(actor, principal):
    """Solo el principal crea cuentas de administrador. La página de usuarios lo usa
    para mostrar u ocultar ese rol; `crear_con_temporal` lo vuelve a comprobar."""
    return es_principal(actor, principal)


def _filtro_protegido(actor, usuario_id, principal):
    """Condiciones que el usuario objetivo debe cumplir para que `actor` le cambie el acceso.

    Van en el filtro de la escritura, para que la comprobación y el cambio sean una
    sola operación atómica. El correo se compara sin distinguir mayúsculas: el
    validador no obliga a guardarlo en minúsculas (alguien pudo editarlo en Compass).
    """
    # Anotado: mypy inferiría el tipo del primer valor (un patrón) y rechazaría el segundo.
    filtro: dict[str, Any] = {}
    if principal is not None:
        filtro["correo"] = {"$not": re.compile(f"^{re.escape(principal)}$", re.IGNORECASE)}
    if usuario_id != actor["_id"] and not es_principal(actor, principal):
        filtro["rol"] = {"$ne": ROL_ADMINISTRADOR}
    return filtro


def puede_cambiar_acceso(actor, usuario, principal):
    """Lo mismo que `_filtro_protegido`, en Python: solo para que la lista oculte botones
    (Editar, Restablecer contraseña, Desactivar y Activar)."""
    if es_principal(usuario, principal):
        return False
    if usuario["_id"] == actor["_id"]:
        return True
    return usuario["rol"] != ROL_ADMINISTRADOR or es_principal(actor, principal)


def error_cuenta_demo():
    return ErrorApi(403, MENSAJE_CUENTA_DEMO, "cuenta_demo")


def _no_coincidio(bd, usuario_id, sesion=None):
    """El filtro protegido no coincidió: 404 si no existe, 403 si es demo o está protegido."""
    usuario = bd.usuarios.find_one({"_id": usuario_id}, {"es_demo": 1}, session=sesion)
    if usuario is None:
        return ErrorApi(404)
    if usuario.get("es_demo") is True:
        return error_cuenta_demo()
    return ErrorApi(403, MENSAJE_CUENTA_PROTEGIDA, "cuenta_protegida")


def _para_lista(usuario):
    """Fila de la lista: `cuenta_demo` (siempre presente) en lugar del campo crudo `es_demo`."""
    if usuario is not None:
        usuario["cuenta_demo"] = usuario.pop("es_demo", False) is True
    return usuario


def _correo_reservado(correo, principal):
    """El correo (ya en minúsculas) es el del principal. Igual exista o no su cuenta."""
    return principal is not None and correo == principal


def _error_correo_reservado(mensaje=MENSAJE_CORREO_RESERVADO):
    return ErrorApi(409, mensaje, "correo_reservado", {"campos": {"correo": mensaje}})


# ---------- Dominio de la demostración (flujos.md, 4.1 E11) ----------
#
# `cargar_demostracion --reiniciar` borra los usuarios cuyo correo es de DOMINIO_DEMO.
# Para que no se lleve una cuenta real, la API no crea ni edita cuentas con ese dominio
# (409 `correo_reservado`). La regla va aquí y no en `crear_usuario`, porque
# `cargar_demostracion` crea sus cuentas con `crear_usuario` directo.


def listar(bd, actor, principal):
    usuarios = list(bd.usuarios.find({}, PROYECCION_LISTA_USUARIOS).sort("nombre", 1))
    for usuario in usuarios:
        usuario["acceso_modificable"] = puede_cambiar_acceso(actor, usuario, principal)
        _para_lista(usuario)
    return {
        "usuarios": usuarios,
        "total": len(usuarios),
        "activos": sum(1 for usuario in usuarios if usuario["activo"]),
    }


def buscar_para_lista(bd, usuario_id):
    return _para_lista(bd.usuarios.find_one({"_id": usuario_id}, PROYECCION_LISTA_USUARIOS))


def crear_con_temporal(bd, actor, datos, principal):
    """Crea el usuario con una contraseña temporal y devuelve (usuario, temporal).

    Si el rol es productor, exige un productor activo que todavía no tenga
    cuenta. El índice único parcial sobre productor_id es la defensa final.
    El correo del principal y el dominio de la demostración están reservados:
    esta ruta no crea cuentas con ellos (409). Una cuenta de administrador solo
    la crea el principal (403); sin principal definido, nadie la crea por la API.
    """
    datos = validar(datos, ESQUEMA_CREAR_DESDE_API)
    if _correo_reservado(datos["correo"].lower(), principal):
        raise _error_correo_reservado()
    if es_correo_demo(datos["correo"]):
        raise _error_correo_reservado(MENSAJE_DOMINIO_DEMO)
    if datos["rol"] == ROL_ADMINISTRADOR and not puede_crear_administradores(actor, principal):
        raise ErrorApi(403, MENSAJE_SOLO_PRINCIPAL_CREA, "cuenta_protegida")
    productor_id = None
    if datos["rol"] == ROL_PRODUCTOR:
        if "productor_id" not in datos:
            raise ErrorValidacion({"productor_id": "Elige el productor de esta cuenta."})
        productor_id = a_object_id(datos["productor_id"])
        if bd.productores.find_one({"_id": productor_id, "activo": True}, {"_id": 1}) is None:
            raise ErrorValidacion({"productor_id": "El productor no existe o está inactivo."})
        if bd.usuarios.find_one({"productor_id": productor_id}, {"_id": 1}) is not None:
            raise _error_duplicado("productor_id")
    elif "productor_id" in datos:
        raise ErrorValidacion({"productor_id": "Solo el rol productor tiene productor asociado."})

    temporal = generar_contrasena_temporal()
    try:
        usuario_id = crear_usuario(
            bd,
            nombre=datos["nombre"],
            correo=datos["correo"],
            contrasena=temporal,
            rol=datos["rol"],
            productor_id=productor_id,
            debe_cambiar=True,
        )
    except DuplicateKeyError as error:
        raise _error_duplicado(_campo_duplicado(error)) from None
    return buscar_para_lista(bd, usuario_id), temporal


def editar(bd, actor, usuario_id, datos, principal):
    """Cambia nombre y correo. Devuelve (usuario, sesiones_cerradas).

    Editar sigue la regla del administrador principal, cambie o no el correo: la
    condición va siempre en el filtro del update_one. La lectura previa no decide
    permisos; solo dice si el correo cambia (y si pasa al dominio de la demostración,
    409). El correo es el dato de inicio de
    sesión: si cambia, se cierran todas las sesiones de la cuenta (sube
    version_sesion y se borran sus documentos de `sesiones`).
    """
    datos = validar(datos, ESQUEMA_EDITAR)
    datos["correo"] = datos["correo"].lower()
    if not correo_valido(datos["correo"]):
        raise ErrorValidacion({"correo": "Escribe un correo válido."})

    actual = bd.usuarios.find_one({"_id": usuario_id}, {"correo": 1})
    if actual is None:
        raise ErrorApi(404)
    # Al propio principal lo frena el filtro (403); a cualquier otra cuenta, la reserva.
    if _correo_reservado(datos["correo"], principal) and not es_principal(actual, principal):
        raise _error_correo_reservado()
    # Solo si el correo cambia: una cuenta demo que conserva el suyo llega al filtro (403 `cuenta_demo`).
    if es_correo_demo(datos["correo"]) and datos["correo"] != actual["correo"].lower():
        raise _error_correo_reservado(MENSAJE_DOMINIO_DEMO)
    cambio = {"$set": datos}
    filtro = {"_id": usuario_id, **_filtro_protegido(actor, usuario_id, principal), **FILTRO_NO_DEMO}
    cierra_sesiones = datos["correo"] != actual["correo"]
    if cierra_sesiones:
        cambio["$inc"] = {"version_sesion": 1}
    try:
        resultado = bd.usuarios.update_one(filtro, cambio)
    except DuplicateKeyError as error:
        raise _error_duplicado(_campo_duplicado(error)) from None
    if resultado.matched_count == 0:
        raise _no_coincidio(bd, usuario_id)
    if cierra_sesiones:
        sesiones.borrar_todas(bd, usuario_id)
    return buscar_para_lista(bd, usuario_id), cierra_sesiones


def editar_nombre_propio(bd, usuario_id, datos):
    """Perfil: la cuenta de la sesión cambia su propio nombre y lo devuelve (flujos.md, caso 12).

    Solo `usuarios.nombre`: el nombre del registro de productores (`productores.nombre`,
    ligado a la cédula) lo sigue editando el administrador. No sigue la regla del
    principal (él también corrige su nombre aquí) ni cambia el correo, el rol o
    `version_sesion`. Una cuenta demo no llega aquí (403 `demo_no_permitido` en
    requiere_sesion); el filtro la excluye otra vez (403 `cuenta_demo`).
    """
    datos = validar(datos, ESQUEMA_NOMBRE_PROPIO)
    resultado = bd.usuarios.update_one(
        {"_id": usuario_id, "activo": True, **FILTRO_NO_DEMO},
        {"$set": {"nombre": datos["nombre"]}},
    )
    # matched_count y no modified_count: guardar el mismo nombre también es un éxito.
    if resultado.matched_count == 0:
        usuario = bd.usuarios.find_one({"_id": usuario_id, "activo": True}, {"es_demo": 1})
        if usuario is not None and usuario.get("es_demo") is True:
            raise error_cuenta_demo()
        raise ErrorApi(404)
    return datos["nombre"]


def restablecer_contrasena(bd, actor, usuario_id, principal):
    """Pone una contraseña temporal nueva, obliga a cambiarla y cierra sus sesiones.

    Nunca sobre una cuenta demo (403 `cuenta_demo`): quedaría con
    `debe_cambiar_contrasena` y el botón «Probar como…» dejaría de entrar.
    """
    if usuario_id == actor["_id"]:
        raise ErrorApi(409, "Para tu cuenta usa Cambiar contraseña.", "propia_cuenta")
    temporal = generar_contrasena_temporal()
    resultado = bd.usuarios.update_one(
        {"_id": usuario_id, **_filtro_protegido(actor, usuario_id, principal), **FILTRO_NO_DEMO},
        {
            "$set": {"hash_contrasena": cifrar(temporal), "debe_cambiar_contrasena": True},
            "$inc": {"version_sesion": 1},
        },
    )
    if resultado.matched_count == 0:
        raise _no_coincidio(bd, usuario_id)
    sesiones.borrar_todas(bd, usuario_id)
    return temporal


def cambiar_estado(bd, actor, usuario_id, activo, principal):
    """Activa o desactiva un usuario (modelo de datos, sección 5.3).

    - Sobre un administrador, solo lo hace el principal; al principal, nadie.
    - Nadie se desactiva a sí mismo.
    - Siempre queda al menos un administrador activo.
    - Desactivar cierra sus sesiones (sube version_sesion y borra sus documentos de `sesiones`).
    - Una cuenta demo no se desactiva (403 `cuenta_demo`), pero sí se activa.
    - Si es productor, su documento en `productores` sigue el mismo estado.

    Todo va en una transacción (modelo de datos, sección 5.5): el usuario, su
    `version_sesion` y su productor cambian juntos o no cambia ninguno. Los
    filtros atómicos (principal y demo) siguen dentro de ella.
    """
    cambio = {"$set": {"activo": activo}}
    filtro = {"_id": usuario_id, **_filtro_protegido(actor, usuario_id, principal)}
    if not activo:
        cambio["$inc"] = {"version_sesion": 1}
        # Una cuenta demo no se desactiva desde la app; activarla sí (solo la repara).
        filtro.update(FILTRO_NO_DEMO)

    def operacion(sesion):
        usuario = bd.usuarios.find_one({"_id": usuario_id}, {"rol": 1, "productor_id": 1}, session=sesion)
        if usuario is None:
            raise ErrorApi(404)
        if not activo:
            if usuario_id == actor["_id"]:
                raise ErrorApi(409, "No puedes desactivar tu propia cuenta.", "propia_cuenta")
            if usuario["rol"] == ROL_ADMINISTRADOR:
                otros = bd.usuarios.count_documents(
                    {"rol": ROL_ADMINISTRADOR, "activo": True, "_id": {"$ne": usuario_id}}, session=sesion
                )
                if otros == 0:
                    raise ErrorApi(409, "Debe quedar al menos un administrador activo.", "ultimo_administrador")

        resultado = bd.usuarios.update_one(filtro, cambio, session=sesion)
        if resultado.matched_count == 0:
            raise _no_coincidio(bd, usuario_id, sesion)
        if not activo:
            sesiones.borrar_todas(bd, usuario_id, sesion)
        if usuario.get("productor_id") is not None:
            bd.productores.update_one({"_id": usuario["productor_id"]}, {"$set": {"activo": activo}}, session=sesion)

    en_transaccion(bd, operacion)
    return buscar_para_lista(bd, usuario_id)
