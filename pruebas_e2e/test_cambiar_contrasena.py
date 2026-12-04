"""«Volver al inicio de sesión» desde la contraseña temporal (paso 2F; flujos.md, caso 2, A1)."""

import re

from playwright.sync_api import expect

from pruebas.conftest import crear_usuario_prueba
from pruebas_e2e.conftest import iniciar_sesion

CORREO = "nuevo@ejemplo.co"


def test_volver_al_inicio_de_sesion_cierra_la_sesion(page, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador", correo=CORREO, debe_cambiar=True)
    iniciar_sesion(page, CORREO)
    expect(page).to_have_url(re.compile(r"/cambiar-contrasena$"))
    expect(page.get_by_role("heading", name="Crea tu contraseña")).to_be_visible()

    with page.expect_response("**/api/sesion/cerrar"):
        page.get_by_role("button", name="Volver al inicio de sesión").click()
    expect(page).to_have_url(re.compile(r"/iniciar-sesion$"))

    # La sesión quedó cerrada: el panel vuelve a pedir el inicio de sesión.
    page.goto("/panel")
    expect(page).to_have_url(re.compile(r"/iniciar-sesion"))
    expect(page.get_by_role("heading", name="Iniciar sesión")).to_be_visible()
