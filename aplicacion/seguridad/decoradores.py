"""Control de sesión y de rol (propuesta, secciones 4.5 y 4.7).

La sesión de Flask vive en una cookie firmada. Por eso, en cada petición:
- se vuelve a leer el usuario de la base (sigue activo y con el mismo rol);
- se compara `version_sesion` con la de la base: cerrar sesión o cambiar la
  contraseña la incrementa, y las cookies copiadas antes dejan de servir;
- se rechaza la sesión si pasaron 8 horas desde el ingreso.
"""

import time
from functools import wraps

from bson import ObjectId
from bson.errors import InvalidId
from flask import g, redirect, request, session, url_for

from aplicacion.configuracion import DURACION_SESION
from aplicacion.extensiones import obtener_bd
from aplicacion.servicios.usuarios import buscar_por_id
from aplicacion.utilidades.errores import ErrorApi, es_api

# Lo único que puede usar quien todavía tiene la contraseña temporal.
ENDPOINTS_CONTRASENA_TEMPORAL = frozenset(
    {
        "paginas.cambiar_contrasena",
        "autenticacion.cambiar_contrasena",
        "autenticacion.cerrar_sesion",
    }
)


def iniciar_sesion_de(usuario):
    """Crea una sesión nueva para el usuario. Descarta cualquier dato anterior."""
    session.clear()
    session.permanent = True
    session["usuario_id"] = str(usuario["_id"])
    session["rol"] = usuario["rol"]
    session["version_sesion"] = usuario["version_sesion"]
    session["inicio"] = time.time()


def usuario_de_la_sesion():
    """El usuario de la sesión, releído de la base, o None si la sesión ya no vale."""
    try:
        usuario_id = ObjectId(session["usuario_id"])
        rol = session["rol"]
        version = session["version_sesion"]
        inicio = float(session["inicio"])
    except (KeyError, TypeError, ValueError, InvalidId):
        return None
    if time.time() - inicio > DURACION_SESION.total_seconds():
        return None

    usuario = buscar_por_id(obtener_bd(), usuario_id)
    if (
        usuario is None
        or not usuario["activo"]
        or usuario["rol"] != rol
        or usuario["version_sesion"] != version
    ):
        return None
    return usuario


def _rechazar_sesion():
    habia_sesion = "usuario_id" in session
    session.clear()
    if es_api():
        if habia_sesion:
            raise ErrorApi(401, "Tu sesión expiró. Vuelve a iniciar sesión.", "sesion_expirada")
        raise ErrorApi(401, "Necesitas iniciar sesión.", "sin_sesion")
    if habia_sesion:
        return redirect(url_for("paginas.iniciar_sesion", motivo="expirada"))
    return redirect(url_for("paginas.iniciar_sesion"))


def requiere_sesion(vista):
    @wraps(vista)
    def con_sesion(*args, **kwargs):
        usuario = usuario_de_la_sesion()
        if usuario is None:
            return _rechazar_sesion()
        g.usuario = usuario

        if usuario["debe_cambiar_contrasena"] and request.endpoint not in ENDPOINTS_CONTRASENA_TEMPORAL:
            if es_api():
                raise ErrorApi(403, "Primero cambia tu contraseña temporal.", "debe_cambiar_contrasena")
            return redirect(url_for("paginas.cambiar_contrasena"))
        return vista(*args, **kwargs)

    return con_sesion


def requiere_rol(*roles):
    """Exige sesión y uno de los roles indicados. Si el rol no está, responde 403."""

    def decorador(vista):
        @wraps(vista)
        def con_rol(*args, **kwargs):
            if g.usuario["rol"] not in roles:
                raise ErrorApi(403)
            return vista(*args, **kwargs)

        return requiere_sesion(con_rol)

    return decorador
