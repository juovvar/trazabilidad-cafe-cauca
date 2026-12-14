"""Control de sesión y de rol (propuesta, secciones 4.5 y 4.7).

La sesión de Flask vive en una cookie firmada. Por eso, en cada petición:
- se vuelve a leer el usuario de la base (sigue activo y con el mismo rol);
- se compara `version_sesion` con la de la base: cambiar la contraseña o el
  correo, restablecerla o desactivar la cuenta la incrementa, y las cookies
  copiadas antes dejan de servir;
- fuera de la demo, se exige el documento de la sesión en `sesiones`
  (servicios/sesiones.py): «Cerrar sesión» y «Sesiones activas» lo borran;
- se rechaza la sesión si pasaron 8 horas desde el ingreso.

Cuentas de demostración (`es_demo: true`, flujos.md, sección 10): las comparten
visitantes anónimos. Leen todo lo de su rol, pero solo escriben (cualquier
método distinto de GET, HEAD y OPTIONS) en los endpoints de
ENDPOINTS_PERMITIDOS_DEMO; el resto responde 403 `demo_no_permitido`.
"""

import time
from collections.abc import Callable
from functools import wraps

from bson import ObjectId
from bson.errors import InvalidId
from flask import g, redirect, request, session, url_for
from werkzeug.wrappers import Response as RespuestaWerkzeug

from aplicacion.catalogos import ROL_ADMINISTRADOR, ROL_CATADOR, ROL_PRODUCTOR
from aplicacion.configuracion import DURACION_SESION
from aplicacion.extensiones import obtener_bd
from aplicacion.seguridad.limites import METODOS_DE_LECTURA
from aplicacion.servicios import sesiones
from aplicacion.servicios.usuarios import buscar_por_id
from aplicacion.utilidades.errores import ErrorApi, es_api
from aplicacion.utilidades.tipos import Documento

# Lo único que puede usar quien todavía tiene la contraseña temporal.
ENDPOINTS_CONTRASENA_TEMPORAL = frozenset(
    {
        "paginas.cambiar_contrasena",
        "autenticacion.cambiar_contrasena",
        "autenticacion.cerrar_sesion",
    }
)

# Escrituras que puede hacer una cuenta de demostración, por rol: el flujo
# principal de cada uno. Cerrar sesión solo borra la cookie (rutas/autenticacion.py).
# Fuera quedan la contraseña, los productores y los usuarios.
_COMUNES_DEMO = frozenset({"autenticacion.cerrar_sesion"})
ENDPOINTS_PERMITIDOS_DEMO = {
    ROL_PRODUCTOR: _COMUNES_DEMO
    | {
        "fincas.crear",
        "fincas.editar",
        "lotes.crear",
        "lotes.eliminar",
        "lotes.registrar_etapa",
    },
    ROL_CATADOR: _COMUNES_DEMO | {"catas.registrar"},
    # No hay administrador de demostración; si existiera, no escribe en la base.
    ROL_ADMINISTRADOR: _COMUNES_DEMO,
}
MENSAJE_DEMO = "Esta acción no está disponible en la cuenta de demostración."


def demo_no_permitido(usuario: Documento) -> bool:
    """True si es una cuenta de demostración que intenta una escritura fuera de su lista blanca."""
    return (
        bool(usuario.get("es_demo"))
        and request.method not in METODOS_DE_LECTURA
        and request.endpoint not in ENDPOINTS_PERMITIDOS_DEMO.get(usuario["rol"], frozenset())
    )


def iniciar_sesion_de(usuario: Documento) -> None:
    """Crea una sesión nueva para el usuario. Descarta cualquier dato anterior.

    Fuera de la demo, registra la sesión en `sesiones` y guarda su id en la cookie.
    """
    session.clear()
    session.permanent = True
    session["usuario_id"] = str(usuario["_id"])
    session["rol"] = usuario["rol"]
    session["version_sesion"] = usuario["version_sesion"]
    session["inicio"] = time.time()
    if not usuario.get("es_demo"):
        sesion_id = sesiones.registrar(obtener_bd(), usuario, request.user_agent.string)
        session["sesion_id"] = str(sesion_id)


def sesion_actual_id() -> ObjectId | None:
    """El id de la sesión de la cookie, o None si falta o no es un ObjectId."""
    try:
        return ObjectId(session["sesion_id"])
    except (KeyError, TypeError, InvalidId):
        return None


def usuario_de_la_sesion() -> Documento | None:
    """El usuario de la sesión, releído de la base, o None si la sesión ya no vale.

    Una cuenta que no es demo necesita además su documento en `sesiones`. Una
    cookie de antes de esa colección no trae `sesion_id`: se rechaza y el usuario
    entra de nuevo una vez.
    """
    try:
        usuario_id = ObjectId(session["usuario_id"])
        rol = session["rol"]
        version = session["version_sesion"]
        inicio = float(session["inicio"])
    except (KeyError, TypeError, ValueError, InvalidId):
        return None
    if time.time() - inicio > DURACION_SESION.total_seconds():
        return None

    bd = obtener_bd()
    usuario = buscar_por_id(bd, usuario_id)
    if (
        usuario is None
        or not usuario["activo"]
        or usuario["rol"] != rol
        or usuario["version_sesion"] != version
    ):
        return None
    if not usuario.get("es_demo"):
        sesion_id = sesion_actual_id()
        if sesion_id is None or not sesiones.validar(bd, sesion_id, usuario):
            return None
    return usuario


def _rechazar_sesion() -> RespuestaWerkzeug:
    habia_sesion = "usuario_id" in session
    session.clear()
    if es_api():
        if habia_sesion:
            raise ErrorApi(401, "Tu sesión expiró. Vuelve a iniciar sesión.", "sesion_expirada")
        raise ErrorApi(401, "Necesitas iniciar sesión.", "sin_sesion")
    if habia_sesion:
        return redirect(url_for("paginas.iniciar_sesion", motivo="expirada"))
    return redirect(url_for("paginas.iniciar_sesion"))


# Los decoradores conservan la firma de la vista (ParamSpec); pueden devolver,
# además, la redirección al inicio de sesión o a cambiar la contraseña.
def requiere_sesion[**P, R](vista: Callable[P, R]) -> Callable[P, R | RespuestaWerkzeug]:
    @wraps(vista)
    def con_sesion(*args: P.args, **kwargs: P.kwargs) -> R | RespuestaWerkzeug:
        usuario = usuario_de_la_sesion()
        if usuario is None:
            return _rechazar_sesion()
        g.usuario = usuario

        # .get: una cuenta sin el campo (escrita sin el validador) no debe cambiarla.
        if usuario.get("debe_cambiar_contrasena") and request.endpoint not in ENDPOINTS_CONTRASENA_TEMPORAL:
            if es_api():
                raise ErrorApi(403, "Primero cambia tu contraseña temporal.", "debe_cambiar_contrasena")
            return redirect(url_for("paginas.cambiar_contrasena"))
        if demo_no_permitido(usuario):
            raise ErrorApi(403, MENSAJE_DEMO, "demo_no_permitido")
        return vista(*args, **kwargs)

    return con_sesion


def requiere_rol[**P, R](*roles: str) -> Callable[[Callable[P, R]], Callable[P, R | RespuestaWerkzeug]]:
    """Exige sesión y uno de los roles indicados. Si el rol no está, responde 403."""

    def decorador(vista: Callable[P, R]) -> Callable[P, R | RespuestaWerkzeug]:
        @wraps(vista)
        def con_rol(*args: P.args, **kwargs: P.kwargs) -> R:
            if g.usuario["rol"] not in roles:
                raise ErrorApi(403)
            return vista(*args, **kwargs)

        return requiere_sesion(con_rol)

    return decorador
