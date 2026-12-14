"""Sesiones activas (modelo de datos, sección 2.8; flujos.md, caso 12).

Cada inicio de sesión de una cuenta que no es de demostración crea un documento
en `sesiones`, y la cookie guarda su `_id` (`sesion_id`). En cada petición,
`usuario_de_la_sesion` (seguridad/decoradores.py) exige que el documento exista,
sea del mismo usuario, tenga su `version_sesion` actual y no haya pasado la
duración de la sesión. Las cuentas demo no tienen documentos (flujos.md, 10).

`version_sesion` sigue siendo el interruptor general: lo que la sube también
borra los documentos del usuario (`borrar_todas`), y si ese borrado faltara, la
versión copiada en cada documento lo deja sin valor igual.

Reloj: estas fechas usan el reloj real (`ahora_real`) y no `fechas.ahora_utc()`.
La duración de la sesión se mide con el reloj real: la cookie con `time.time()` y
el índice TTL con el del servidor MongoDB. Con un reloj simulado (las pruebas del
navegador lo fijan en el pasado) el TTL borraría las sesiones recién creadas.
"""

from datetime import datetime, timezone

from aplicacion.configuracion import DURACION_SESION, INTERVALO_ACTIVIDAD_SESION
from aplicacion.esquemas.sesion import LONGITUD_MAXIMA_NAVEGADOR
from aplicacion.utilidades.errores import ErrorApi

# Cuánto del User-Agent se mira. Lo manda el cliente: puede ser enorme o traer cualquier cosa.
LONGITUD_MAXIMA_USER_AGENT = 512
NAVEGADOR_DESCONOCIDO = "Navegador desconocido"

# Reglas simples, en orden: la primera que coincide gana. Edge, Opera y Samsung
# también dicen «Chrome» y «Safari», y Chrome dice «Safari»; por eso van antes.
REGLAS_NAVEGADOR = (
    ("Edge", ("Edg/", "EdgA/", "EdgiOS/")),
    ("Opera", ("OPR/", "Opera")),
    ("Samsung Internet", ("SamsungBrowser/",)),
    ("Firefox", ("Firefox/", "FxiOS/")),
    ("Chrome", ("Chrome/", "CriOS/")),
    ("Safari", ("Version/",)),  # además exige «Safari/» (ver _navegador)
)
# Android dice «Linux», y el iPhone «like Mac OS X»: van antes.
REGLAS_SISTEMA = (
    ("Android", ("Android",)),
    ("iOS", ("iPhone", "iPad", "iPod")),
    ("Windows", ("Windows",)),
    ("ChromeOS", ("CrOS",)),
    ("macOS", ("Mac OS X", "Macintosh")),
    ("Linux", ("Linux",)),
)

MENSAJE_SESION_ACTUAL = "Para esta sesión usa «Cerrar sesión»."


def ahora_real():
    """El momento actual en UTC, con el reloj real (ver el docstring del módulo)."""
    return datetime.now(timezone.utc)


def _en_utc(momento):
    """Las fechas leídas sin tz_aware llegan sin zona: son UTC."""
    return momento if momento.tzinfo is not None else momento.replace(tzinfo=timezone.utc)


# ---------- Navegador resumido ----------


def _primera(reglas, texto):
    for etiqueta, marcas in reglas:
        if any(marca in texto for marca in marcas):
            return etiqueta
    return None


def _navegador(texto):
    etiqueta = _primera(REGLAS_NAVEGADOR, texto)
    if etiqueta == "Safari" and "Safari/" not in texto:
        return None
    return etiqueta


def resumir_navegador(user_agent):
    """User-Agent → «Chrome en Windows», «Safari en iOS» o «Navegador desconocido».

    Devuelve solo etiquetas de REGLAS_NAVEGADOR y REGLAS_SISTEMA: ningún carácter
    del User-Agent (texto del cliente, no confiable) llega a la base ni a la pantalla.
    """
    if not isinstance(user_agent, str):
        return NAVEGADOR_DESCONOCIDO
    texto = user_agent[:LONGITUD_MAXIMA_USER_AGENT]
    navegador = _navegador(texto) or NAVEGADOR_DESCONOCIDO
    sistema = _primera(REGLAS_SISTEMA, texto)
    resumen = f"{navegador} en {sistema}" if sistema else navegador
    return resumen[:LONGITUD_MAXIMA_NAVEGADOR]


# ---------- Registro y validación ----------


def _filtro_vigente(usuario, ahora):
    """Sesiones que todavía valen: del usuario, con su versión actual y dentro de la duración.

    El filtro por `inicio` no deja pasar una sesión vencida que el TTL aún no borró.
    """
    return {
        "usuario_id": usuario["_id"],
        "version_sesion": usuario["version_sesion"],
        "inicio": {"$gt": ahora - DURACION_SESION},
    }


def registrar(bd, usuario, user_agent):
    """Crea el documento de una sesión nueva y devuelve su _id."""
    ahora = ahora_real()
    return bd.sesiones.insert_one(
        {
            "usuario_id": usuario["_id"],
            "version_sesion": usuario["version_sesion"],
            "inicio": ahora,
            "ultima_actividad": ahora,
            "navegador": resumir_navegador(user_agent),
        }
    ).inserted_id


def validar(bd, sesion_id, usuario):
    """True si la sesión existe y vale. Anota la actividad como mucho cada INTERVALO_ACTIVIDAD_SESION."""
    ahora = ahora_real()
    sesion = bd.sesiones.find_one({"_id": sesion_id, **_filtro_vigente(usuario, ahora)}, {"ultima_actividad": 1})
    if sesion is None:
        return False
    limite = ahora - INTERVALO_ACTIVIDAD_SESION
    if _en_utc(sesion["ultima_actividad"]) < limite:
        # La condición va también en el filtro: con varios hilos, solo uno la escribe.
        bd.sesiones.update_one(
            {"_id": sesion_id, "ultima_actividad": {"$lt": limite}},
            {"$set": {"ultima_actividad": ahora}},
        )
    return True


# ---------- Perfil: listar y cerrar ----------


def listar(bd, usuario, actual_id):
    """Sesiones vigentes del usuario, la actual primero y luego por última actividad."""
    cursor = bd.sesiones.find(
        _filtro_vigente(usuario, ahora_real()),
        {"inicio": 1, "ultima_actividad": 1, "navegador": 1},
    ).sort("ultima_actividad", -1)
    sesiones = [
        {
            "id": sesion["_id"],
            "inicio": sesion["inicio"],
            "ultima_actividad": sesion["ultima_actividad"],
            "navegador": sesion["navegador"],
            "actual": sesion["_id"] == actual_id,
        }
        for sesion in cursor
    ]
    sesiones.sort(key=lambda sesion: not sesion["actual"])  # estable: conserva el orden por actividad
    return sesiones


def cerrar(bd, usuario_id, sesion_id, actual_id):
    """Cierra otra sesión del propio usuario.

    La actual no se cierra aquí (409): para eso está «Cerrar sesión». Una sesión
    de otro usuario responde igual que una inexistente (404): el filtro lleva
    `usuario_id` y no se distingue cuál de los dos casos fue.
    """
    if sesion_id == actual_id:
        raise ErrorApi(409, MENSAJE_SESION_ACTUAL, "sesion_actual")
    if bd.sesiones.delete_one({"_id": sesion_id, "usuario_id": usuario_id}).deleted_count == 0:
        raise ErrorApi(404)


def cerrar_actual(bd, usuario_id, sesion_id):
    """«Cerrar sesión»: borra solo el documento de esta sesión (no sube version_sesion)."""
    bd.sesiones.delete_one({"_id": sesion_id, "usuario_id": usuario_id})


def cerrar_demas(bd, usuario_id, actual_id):
    """Cierra todas las sesiones del usuario menos la actual. Devuelve cuántas cerró."""
    return bd.sesiones.delete_many({"usuario_id": usuario_id, "_id": {"$ne": actual_id}}).deleted_count


def borrar_todas(bd, usuario_id, sesion=None):
    """Borra todas las sesiones del usuario. Acompaña cada subida de version_sesion.

    `sesion` es la de la transacción, si la hay (no es una sesión de usuario).
    """
    bd.sesiones.delete_many({"usuario_id": usuario_id}, session=sesion)
