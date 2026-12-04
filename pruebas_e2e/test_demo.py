"""Entrada a la demostración con un botón (flujos.md, 10.1 y 10.2)."""

import re

import pytest
from playwright.sync_api import expect

from pruebas_e2e.conftest import GUIA_POR_ROL


@pytest.mark.parametrize("rol", ["productor", "catador"])
def test_el_boton_entra_muestra_la_franja_y_abre_la_guia(page, datos_demo, rol):
    page.goto("/iniciar-sesion")
    page.get_by_role("button", name=f"Probar como {rol}").click()

    expect(page).to_have_url(re.compile(r"/panel$"))
    franja = page.get_by_role("complementary", name="Modo demostración")
    expect(franja).to_be_visible()
    expect(franja).to_contain_text("los datos se restablecen cada hora")

    guia = page.get_by_role("dialog", name=GUIA_POR_ROL[rol])
    expect(guia).to_be_visible()
    guia.get_by_role("button", name="Cerrar").click()
    expect(guia).to_be_hidden()

    # La bandera es de un solo uso: al recargar, la guía no vuelve a abrirse.
    page.reload()
    expect(franja).to_be_visible()
    expect(page.get_by_role("dialog")).to_have_count(0)
