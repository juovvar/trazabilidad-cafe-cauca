"""Menú del armazón según el rol (propuesta, sección 2; capturas 05, 06, 42 y 48).

Mostrar u ocultar un enlace es solo comodidad: cada ruta exige su rol con
@requiere_rol, aunque alguien escriba la dirección a mano.

Las secciones que todavía no existen tienen ya su ruta definitiva y muestran
la página «Próximamente». Cuando se construya cada una, su vista reemplaza a
la provisional con el mismo endpoint, y los enlaces no cambian.
"""

from dataclasses import dataclass

from flask import g, request, session

from aplicacion.catalogos import ROL_ADMINISTRADOR, ROL_CATADOR, ROL_PRODUCTOR, ROLES
from aplicacion.extensiones import obtener_bd
from aplicacion.servicios import demostracion as servicio_demostracion
from aplicacion.servicios.usuarios import ETIQUETAS_ROL

TODOS = ROLES
ADMIN_Y_PRODUCTOR = (ROL_ADMINISTRADOR, ROL_PRODUCTOR)


@dataclass(frozen=True)
class Seccion:
    ruta: str
    titulo: str
    roles: tuple


# endpoint (dentro del blueprint «paginas») → sección provisional. Hoy no queda
# ninguna; el mecanismo se conserva (pruebas/test_armazon.py lo prueba con una inyectada).
SECCIONES_PROXIMAS: dict[str, Seccion] = {}


@dataclass(frozen=True)
class Enlace:
    texto: str
    icono: str | None = None
    endpoint: str | None = None
    hijos: tuple = ()
    # Solo en la barra inferior: "menu" abre el cajón en vez de navegar.
    accion: str | None = None


# Solo el productor registra lotes y etapas: el administrador los consulta.
SUB_LOTES_PRODUCTOR = (
    Enlace("Todos mis lotes", endpoint="paginas.lotes"),
    Enlace("Registrar lote", endpoint="paginas.registrar_lote"),
    Enlace("Registrar etapa", endpoint="paginas.registrar_etapa"),
)


PANEL = Enlace("Panel", "casa", "paginas.panel")
PERFIL = Enlace("Perfil", "perfil", "paginas.perfil")

MENUS = {
    ROL_ADMINISTRADOR: (
        PANEL,
        Enlace("Lotes", "lotes", "paginas.lotes"),
        Enlace("Fincas", "fincas", "paginas.fincas"),
        Enlace("Productores", "productores", "paginas.productores"),
        Enlace("Catas", "catas", "paginas.catas"),
        Enlace("Reportes", "reportes", "paginas.reportes"),
        Enlace("Usuarios", "usuarios", "paginas.usuarios"),
        PERFIL,
    ),
    ROL_PRODUCTOR: (
        PANEL,
        Enlace("Mis lotes", "lotes", hijos=SUB_LOTES_PRODUCTOR),
        Enlace("Mis fincas", "fincas", "paginas.fincas"),
        Enlace("Reportes", "reportes", "paginas.reportes"),
        PERFIL,
    ),
    ROL_CATADOR: (
        PANEL,
        Enlace("Catas pendientes", "reloj", "paginas.catas_pendientes"),
        Enlace("Catas realizadas", "casilla", "paginas.catas_realizadas"),
        PERFIL,
    ),
}

BUSCAR = Enlace("Buscar", "lupa", "paginas.buscar")

BARRAS_INFERIORES = {
    ROL_ADMINISTRADOR: (
        Enlace("Lotes", "lotes", "paginas.lotes"),
        Enlace("Reportes", "reportes", "paginas.reportes"),
        BUSCAR,
        Enlace("Menú", "menu", accion="menu"),
    ),
    ROL_PRODUCTOR: (
        Enlace("Mis lotes", "lotes", "paginas.lotes"),
        Enlace("Registrar etapa", "registrar-etapa", "paginas.registrar_etapa"),
        BUSCAR,
        PERFIL,
    ),
    ROL_CATADOR: (
        Enlace("Pendientes", "reloj", "paginas.catas_pendientes"),
        Enlace("Realizadas", "casilla", "paginas.catas_realizadas"),
        BUSCAR,
        PERFIL,
    ),
}

# Páginas internas de una sección: el menú marca como actual a la sección.
SECCION_DE_ENDPOINT = {
    "paginas.registrar_finca": "paginas.fincas",
    "paginas.editar_finca": "paginas.fincas",
    "paginas.detalle_lote": "paginas.lotes",
    "paginas.registrar_cata": "paginas.catas_pendientes",
}

# Roles con el buscador «Buscar lote · Código o productor» en la barra lateral.
# El catador no: buscar por productor rompería la cata a ciegas.
ROLES_CON_BUSCADOR = ADMIN_Y_PRODUCTOR


# Bandera de un solo uso en la sesión: si está, el armazón abre la guía al cargar
# y la borra (flujos.md, sección 11). La pone la entrada demo (rutas/demostracion.py).
CLAVE_MOSTRAR_GUIA = "mostrar_guia"


def consumir_mostrar_guia():
    """Lee y borra la bandera. Solo la llama armazon.html, para que una página sin
    armazón (por ejemplo /cambiar-contrasena) no la gaste."""
    return bool(session.pop(CLAVE_MOSTRAR_GUIA, False))


def iniciales(nombre):
    """«Aurelio Muñoz» → «AM»: primera letra del primer y del último nombre."""
    partes = [parte for parte in str(nombre).split() if parte]
    if not partes:
        return "?"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


def datos_del_armazon():
    """Variables de las plantillas. Sin usuario válido (o con contraseña temporal), sin armazón."""
    usuario = g.get("usuario")
    if usuario is None or usuario.get("debe_cambiar_contrasena"):
        return {"usuario_armazon": None}
    rol = usuario["rol"]
    es_demo = bool(usuario.get("es_demo"))
    return {
        "usuario_armazon": {
            "nombre": usuario["nombre"],
            "rol": rol,
            "rol_etiqueta": ETIQUETAS_ROL[rol],
            "iniciales": iniciales(usuario["nombre"]),
            "con_buscador": rol in ROLES_CON_BUSCADOR,
            # Para ocultar lo que la cuenta de demostración no puede hacer (por
            # ejemplo «Cambiar contraseña»). La lista blanca vive solo en el backend.
            "es_demo": es_demo,
            # «Último restablecimiento: hace 12 minutos» del aviso demo (flujos.md, 10.2).
            # Solo las sesiones demo leen el documento de control.
            "ultimo_reinicio_demo": (
                servicio_demostracion.hace_cuanto_ultimo_reinicio(obtener_bd()) if es_demo else None
            ),
        },
        "menu": MENUS[rol],
        "barra_inferior": BARRAS_INFERIORES[rol],
        "endpoint_actual": SECCION_DE_ENDPOINT.get(request.endpoint, request.endpoint),
        # Pantalla exacta (no su sección): la guía elige la pista con este dato.
        "pantalla_actual": request.endpoint,
        "consumir_mostrar_guia": consumir_mostrar_guia,
    }


def registrar_navegacion(app):
    app.context_processor(datos_del_armazon)
