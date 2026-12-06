"""Páginas HTML. Los datos de cada pantalla los trae su JavaScript desde la API."""

from bson import ObjectId
from flask import Blueprint, current_app, g, redirect, render_template, request, url_for

from aplicacion.catalogos import MUNICIPIOS_CAUCA, ROL_ADMINISTRADOR, ROL_CATADOR, ROL_PRODUCTOR, limites_fechas
from aplicacion.extensiones import obtener_bd
from aplicacion.navegacion import SECCIONES_PROXIMAS
from aplicacion.seguridad.decoradores import MENSAJE_DEMO, requiere_rol, requiere_sesion, usuario_de_la_sesion
from aplicacion.servicios import catas as servicio_catas
from aplicacion.servicios import fincas as servicio_fincas
from aplicacion.servicios import lotes as servicio_lotes
from aplicacion.servicios import usuarios as servicio_usuarios
from aplicacion.utilidades import fechas
from aplicacion.utilidades.errores import ErrorApi

bp = Blueprint("paginas", __name__)


@bp.get("/")
def inicio():
    if usuario_de_la_sesion():
        return redirect(url_for("paginas.panel"))
    return redirect(url_for("paginas.iniciar_sesion"))


@bp.get("/iniciar-sesion")
def iniciar_sesion():
    if usuario_de_la_sesion():
        return redirect(url_for("paginas.panel"))
    motivo = request.args.get("motivo")
    return render_template(
        "iniciar_sesion.html",
        sesion_expirada=motivo == "expirada",
        contrasena_cambiada=motivo == "contrasena_cambiada",
        # Botones «Probar como …» (POST /demo/entrar/<rol>); sin la variable, no se dibujan.
        demo_habilitada=current_app.config["DEMO_HABILITADA"],
    )


@bp.get("/cambiar-contrasena")
@requiere_sesion
def cambiar_contrasena():
    # En una cuenta de demostración la API lo rechaza (403 demo_no_permitido):
    # la página muestra el aviso en lugar del formulario.
    return render_template(
        "cambiar_contrasena.html",
        primera_vez=bool(g.usuario.get("debe_cambiar_contrasena")),
        correo=g.usuario["correo"],
        es_demo=bool(g.usuario.get("es_demo")),
        mensaje_demo=MENSAJE_DEMO,
    )


@bp.get("/panel")
@requiere_sesion
def panel():
    # Solo el saludo y la fecha van en el HTML; las cifras las trae paginas/panel.js
    # desde /api/panel, que aplica el alcance y la cata a ciegas de cada rol.
    ahora = fechas.ahora_colombia()
    hoy = fechas.hoy_colombia()
    return render_template(
        "panel.html",
        rol=g.usuario["rol"],
        primer_nombre=(g.usuario["nombre"].split() or [""])[0],
        saludo=fechas.saludo(ahora.hour),
        fecha_larga=fechas.formatear_dia_largo(hoy),
        mes_largo=f"{fechas.MESES_LARGOS[hoy.month - 1]} {hoy.year}",
        corte=f"{hoy.day} {fechas.MESES[hoy.month - 1]}",
    )


@bp.get("/productores")
@requiere_rol(ROL_ADMINISTRADOR)
def productores():
    return render_template("productores.html", municipios=MUNICIPIOS_CAUCA)


@bp.get("/usuarios")
@requiere_rol(ROL_ADMINISTRADOR)
def usuarios():
    # El rol administrador solo se ofrece al principal; la API lo vuelve a comprobar.
    principal = current_app.config.get("ADMIN_PRINCIPAL_CORREO")
    return render_template(
        "usuarios.html",
        puede_crear_administradores=servicio_usuarios.puede_crear_administradores(g.usuario, principal),
    )


# Texto de la página 404 de una finca: el genérico habla de lotes.
TEXTO_FINCA_NO_ENCONTRADA = "Puede que el enlace esté mal escrito."


@bp.get("/fincas")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def fincas():
    return render_template("fincas.html", es_administrador=g.usuario["rol"] == ROL_ADMINISTRADOR)


@bp.get("/fincas/registrar")
@requiere_rol(ROL_PRODUCTOR)
def registrar_finca():
    return render_template("finca_formulario.html", municipios=MUNICIPIOS_CAUCA, finca_id=None)


@bp.get("/fincas/<finca_id>/editar")
@requiere_rol(ROL_PRODUCTOR)
def editar_finca(finca_id):
    # Un id mal formado, una finca inexistente o una ajena dan la misma página 404.
    if not ObjectId.is_valid(finca_id) or servicio_fincas.buscar(obtener_bd(), g.usuario, ObjectId(finca_id)) is None:
        raise ErrorApi(404, TEXTO_FINCA_NO_ENCONTRADA)
    return render_template("finca_formulario.html", municipios=MUNICIPIOS_CAUCA, finca_id=finca_id)


@bp.get("/lotes")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def lotes():
    # El buscador de la barra lateral llega aquí con ?q=; la API lo vuelve a validar.
    return render_template(
        "lotes.html",
        es_administrador=g.usuario["rol"] == ROL_ADMINISTRADOR,
        municipios=MUNICIPIOS_CAUCA,
        q=request.args.get("q", "")[: servicio_lotes.LARGO_BUSQUEDA],
    )


@bp.get("/lotes/registrar")
@requiere_rol(ROL_PRODUCTOR)
def registrar_lote():
    # Los límites de fechas (catalogos.py) van al formulario para sus min y max.
    return render_template("registrar_lote.html", limites=limites_fechas())


@bp.get("/lotes/<lote_id>")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def detalle_lote(lote_id):
    # Un id mal formado, un lote inexistente o uno ajeno dan la misma página 404.
    if not ObjectId.is_valid(lote_id) or servicio_lotes.buscar(obtener_bd(), g.usuario, ObjectId(lote_id)) is None:
        raise ErrorApi(404)
    return render_template(
        "detalle_lote.html",
        lote_id=lote_id,
        es_administrador=g.usuario["rol"] == ROL_ADMINISTRADOR,
    )


@bp.get("/etapas/registrar")
@requiere_rol(ROL_PRODUCTOR)
def registrar_etapa():
    # ?lote=<id> (desde el detalle) lo lee el JS; si el lote no está entre los
    # disponibles, el asistente lo avisa y se queda en el primer paso.
    return render_template("registrar_etapa.html", limites=limites_fechas())


@bp.get("/buscar")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR, ROL_CATADOR)
def buscar():
    # El catador busca solo por código y a ciegas (PROYECCION_CATA_CIEGA):
    # nunca por productor ni por finca. Los demás usan la lista de lotes.
    if g.usuario["rol"] == ROL_CATADOR:
        return render_template("buscar_catador.html", q=request.args.get("q", "")[: servicio_catas.LARGO_BUSQUEDA])
    return redirect(url_for("paginas.lotes"))


# ---------- Catas ----------


@bp.get("/catas")
@requiere_rol(ROL_ADMINISTRADOR)
def catas():
    return render_template("catas.html")


@bp.get("/catas/pendientes")
@requiere_rol(ROL_CATADOR)
def catas_pendientes():
    return render_template("catas_pendientes.html")


@bp.get("/catas/pendientes/<lote_id>")
@requiere_rol(ROL_CATADOR)
def registrar_cata(lote_id):
    # Un id mal formado, un lote inexistente, ya catado o no listo dan la misma página 404.
    # La consulta es la misma de la API, a ciegas: la página solo recibe el código.
    lote = servicio_catas.buscar_pendiente(obtener_bd(), ObjectId(lote_id)) if ObjectId.is_valid(lote_id) else None
    if lote is None:
        raise ErrorApi(404)
    # El maxlength de «Observaciones» sale del servicio, que es quien valida (200 en la demo).
    return render_template(
        "registrar_cata.html",
        lote_id=lote_id,
        codigo=lote["codigo"],
        maximo_observaciones=servicio_catas.maximo_observaciones(g.usuario),
    )


@bp.get("/catas/realizadas")
@requiere_rol(ROL_CATADOR)
def catas_realizadas():
    return render_template("catas_realizadas.html")


# ---------- Reportes ----------


@bp.get("/reportes")
@requiere_rol(ROL_ADMINISTRADOR, ROL_PRODUCTOR)
def reportes():
    # Las cifras las trae paginas/reportes.js desde /api/reportes, que valida el rango.
    return render_template("reportes.html", es_administrador=g.usuario["rol"] == ROL_ADMINISTRADOR)


# ---------- Perfil ----------

# Aviso de la cuenta de demostración en «Perfil» (flujos.md, caso 12, A2).
MENSAJE_PERFIL_DEMO = "En la cuenta de demostración el perfil no se edita."


@bp.get("/perfil")
@requiere_sesion
def perfil():
    # Los datos salen de g.usuario, releído de la base en esta petición. La demo
    # depende de es_demo en la cuenta, no de cómo se entró: ve el perfil sin
    # formulario ni enlace a la contraseña (la API lo rechaza igual).
    rol = g.usuario["rol"]
    return render_template(
        "perfil.html",
        nombre=g.usuario["nombre"],
        correo=g.usuario["correo"],
        rol_etiqueta=servicio_usuarios.ETIQUETAS_ROL[rol],
        es_productor=rol == ROL_PRODUCTOR,
        es_demo=bool(g.usuario.get("es_demo")),
        mensaje_demo=MENSAJE_PERFIL_DEMO,
        maximo_nombre=int(servicio_usuarios.ESQUEMA_NOMBRE_PROPIO["nombre"].maximo),
    )


# ---------- Secciones que todavía no existen ----------
# Tienen ya su ruta y su endpoint definitivos (ver aplicacion/navegacion.py):
# el menú nunca lleva a un 404, y cuando se construya cada pantalla su vista
# reemplaza a esta con el mismo nombre.


def _vista_proxima(seccion):
    @requiere_rol(*seccion.roles)
    def vista():
        return render_template("proximamente.html", titulo=seccion.titulo)

    return vista


for _endpoint, _seccion in SECCIONES_PROXIMAS.items():
    bp.add_url_rule(_seccion.ruta, _endpoint, _vista_proxima(_seccion), methods=["GET"])
