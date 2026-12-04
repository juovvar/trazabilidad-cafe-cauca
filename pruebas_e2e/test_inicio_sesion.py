"""Inicio de sesión en el navegador (flujos.md, caso 1)."""

import re

from playwright.sync_api import expect

from aplicacion.seguridad.limites import FALLOS_PARA_BLOQUEO
from aplicacion.utilidades.errores import MENSAJE_DEMASIADOS_INTENTOS
from pruebas.conftest import crear_usuario_prueba
from pruebas_e2e.conftest import iniciar_sesion

CORREO = "catador@ejemplo.co"


def test_entra_con_la_contrasena_correcta(page, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador", correo=CORREO)
    iniciar_sesion(page, CORREO)
    expect(page).to_have_url(re.compile(r"/panel$"))
    expect(page.get_by_role("heading", level=1)).to_be_visible()


def test_contrasena_incorrecta_muestra_un_error_que_no_se_cierra_solo(page, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador", correo=CORREO)
    iniciar_sesion(page, CORREO, "no-es-la-contrasena")
    error = page.get_by_role("alert").filter(has_text="Correo o contraseña incorrectos.")
    expect(error).to_be_visible()
    expect(page).to_have_url(re.compile(r"/iniciar-sesion$"))

    page.clock.run_for(30_000)
    expect(error).to_be_visible()


def test_el_bloqueo_no_dice_cuanto_falta(page, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador", correo=CORREO)
    for _ in range(FALLOS_PARA_BLOQUEO - 1):
        iniciar_sesion(page, CORREO, "no-es-la-contrasena")
        expect(page.get_by_role("alert").filter(has_text="Correo o contraseña incorrectos.")).to_be_visible()

    # El quinto fallo ya bloquea (como en test_autenticacion.py).
    iniciar_sesion(page, CORREO, "no-es-la-contrasena")
    bloqueo = page.get_by_role("alert").filter(has_text="Demasiados intentos.")
    expect(bloqueo).to_be_visible()

    # Ni la contraseña correcta entra durante el bloqueo, y el mensaje es el mismo.
    iniciar_sesion(page, CORREO)
    expect(bloqueo).to_be_visible()
    expect(bloqueo).to_have_text(MENSAJE_DEMASIADOS_INTENTOS)
    expect(bloqueo).not_to_have_text(re.compile(r"\d|segundo", re.IGNORECASE))

    # Sin cuenta regresiva: el texto no cambia con el tiempo.
    page.clock.run_for(60_000)
    expect(bloqueo).to_have_text(MENSAJE_DEMASIADOS_INTENTOS)
    expect(page).to_have_url(re.compile(r"/iniciar-sesion$"))
