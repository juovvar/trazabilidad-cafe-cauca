"""Cata a ciegas con la catadora demo (flujos.md, caso 8)."""

import re

from playwright.sync_api import expect

from pruebas_e2e.conftest import entrar_demo


def test_registra_una_cata_a_ciegas(page, datos_demo):
    entrar_demo(page, "catador")
    page.goto("/catas/pendientes")
    primero = page.get_by_role("link", name=re.compile(r"^Catar el lote CAU-")).first
    codigo = primero.get_attribute("aria-label").removeprefix("Catar el lote ")
    primero.click()

    expect(page.get_by_role("heading", name="Registrar cata")).to_be_visible()
    lote = datos_demo.lotes.find_one({"codigo": codigo})
    contenido = page.locator("main")
    expect(contenido).to_contain_text(codigo)
    expect(contenido).not_to_contain_text(lote["origen"]["productor"])
    expect(contenido).not_to_contain_text(lote["origen"]["finca"])

    page.get_by_label("Puntaje total SCA").fill("86,50")
    expect(page.get_by_text("Excelente · rango 85 a 89,99")).to_be_visible()
    page.get_by_role("checkbox", name="Chocolate").check()
    with page.expect_response(re.compile(r"/api/catas/")) as respuesta:
        page.get_by_role("button", name="Guardar cata").click()
    assert respuesta.value.ok

    expect(page).to_have_url(re.compile(r"/catas/realizadas$"))
    aviso = page.get_by_role("status").filter(has_text="Cata guardada.")
    expect(aviso).to_contain_text(codigo)
    assert datos_demo.lotes.find_one({"codigo": codigo})["cata"]["puntaje"] == 86.5
