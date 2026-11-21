"""Páginas HTML. Los datos de cada pantalla los trae su JavaScript desde la API."""

from flask import Blueprint, g, redirect, render_template, request, url_for

from aplicacion.seguridad.decoradores import requiere_sesion, usuario_de_la_sesion
from aplicacion.servicios.usuarios import ETIQUETAS_ROL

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
    )


@bp.get("/cambiar-contrasena")
@requiere_sesion
def cambiar_contrasena():
    return render_template(
        "cambiar_contrasena.html",
        primera_vez=g.usuario["debe_cambiar_contrasena"],
        correo=g.usuario["correo"],
    )


@bp.get("/panel")
@requiere_sesion
def panel():
    return render_template(
        "panel.html",
        nombre=g.usuario["nombre"],
        rol=ETIQUETAS_ROL[g.usuario["rol"]],
    )
