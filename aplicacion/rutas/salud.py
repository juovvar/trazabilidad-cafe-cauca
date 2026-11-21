"""Health check de Render.

No consulta la base ni revela nada: solo dice que el proceso responde.
Sin sesión y exenta del rate limit, para que Render pueda consultarla
cada pocos segundos. Las cabeceras de seguridad se agregan igual que en
cualquier otra respuesta (after_request de seguridad/cabeceras.py).
"""

from flask import Blueprint, jsonify

from aplicacion.extensiones import limitador

bp = Blueprint("salud", __name__)


@bp.get("/salud")
@limitador.exempt
def salud():
    return jsonify(estado="ok")
