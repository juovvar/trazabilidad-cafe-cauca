"""Asistente «Registrar lote» (flujos.md, caso 6), con la productora demo."""

import re
from datetime import timedelta

from playwright.sync_api import expect

from aplicacion.catalogos import ANTIGUEDAD_MAXIMA_COSECHA_DIAS
from aplicacion.utilidades import fechas
from pruebas_e2e.conftest import DIA_MOMENTO, entrar_demo

# La demo deja el contador de 2026 en 31.
CODIGO_NUEVO = "CAU-2026-0032"


def _siguiente(page):
    page.get_by_role("button", name="Siguiente").click()


def test_registra_un_lote_completo_y_aparece_en_mis_lotes(page, datos_demo):
    entrar_demo(page, "productor")
    page.goto("/lotes/registrar")
    expect(page.get_by_role("heading", name="Registrar lote", level=1)).to_be_visible()

    # 1. Finca
    page.get_by_role("radio", name=re.compile("Alto de los Andes")).check()
    _siguiente(page)
    # 2. Variedad y proceso
    page.get_by_role("radio", name=re.compile("Castillo")).check()
    page.get_by_role("radio", name=re.compile("Lavado")).check()
    _siguiente(page)
    # 3. Cosecha (fechas fijas: MOMENTO es el 20 nov 2026)
    page.get_by_label("Inicio de la cosecha").fill("2026-11-17")
    page.get_by_label("Fin de la cosecha").fill("2026-11-18")
    page.get_by_label("Cereza recolectada").fill("1200")
    page.get_by_label("Cereza madura").fill("90")
    _siguiente(page)
    # 4. Confirmar
    expect(page.get_by_role("heading", name="Revisa y guarda")).to_be_visible()
    expect(page.get_by_text(CODIGO_NUEVO)).to_be_visible()
    with page.expect_response("**/api/lotes") as respuesta:
        page.get_by_role("button", name="Guardar lote").click()
    assert respuesta.value.status == 201

    expect(page).to_have_url(re.compile(r"/lotes/[0-9a-f]{24}$"))
    expect(page.get_by_role("heading", level=1)).to_contain_text(CODIGO_NUEVO)

    page.goto("/lotes")
    expect(page.get_by_role("heading", name="Mis lotes")).to_be_visible()
    expect(page.get_by_text(CODIGO_NUEVO).first).to_be_visible()


def test_la_cosecha_antigua_se_rechaza_sin_ir_al_servidor(page, datos_demo):
    entrar_demo(page, "productor")
    page.goto("/lotes/registrar")
    page.get_by_role("radio", name=re.compile("Alto de los Andes")).check()
    _siguiente(page)
    page.get_by_role("radio", name=re.compile("Castillo")).check()
    page.get_by_role("radio", name=re.compile("Lavado")).check()
    _siguiente(page)

    escrituras = []
    page.on("request", lambda peticion: peticion.method != "GET" and escrituras.append(peticion.url))

    mas_antigua = DIA_MOMENTO - timedelta(days=ANTIGUEDAD_MAXIMA_COSECHA_DIAS)
    demasiado_antigua = mas_antigua - timedelta(days=1)
    page.get_by_label("Inicio de la cosecha").fill(demasiado_antigua.isoformat())
    page.get_by_label("Cereza recolectada").fill("1200")
    page.get_by_label("Cereza madura").fill("90")
    _siguiente(page)

    dia = f"{mas_antigua.day:02d} {fechas.MESES[mas_antigua.month - 1]} {mas_antigua.year}"
    expect(page.get_by_text(
        f"No puede ser anterior al {dia}: la cosecha debe ser de los últimos {ANTIGUEDAD_MAXIMA_COSECHA_DIAS} días."
    )).to_be_visible()
    expect(page.get_by_role("alert").filter(has_text="Revisa 1 dato.")).to_be_visible()
    expect(page.get_by_label("Inicio de la cosecha")).to_be_visible()  # Sigue en el paso 3.
    assert escrituras == []
