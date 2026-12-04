"""Avisos que se cierran solos y dirección limpia (flujos.md, «Convenciones»).

Solo con el reloj de Playwright: `run_for` adelanta el tiempo de la página sin
esperas reales. El margen de 5 s absorbe el tiempo que corre al cargar.
"""

import re

from playwright.sync_api import expect

AVISO = "Tu sesión expiró."


def _abrir_con_aviso(page):
    page.goto("/iniciar-sesion?motivo=expirada")
    aviso = page.get_by_role("status").filter(has_text=AVISO)
    expect(aviso).to_be_visible()
    expect(page).to_have_url(re.compile(r"/iniciar-sesion$"))  # Se quitó ?motivo=.
    return aviso


def test_el_aviso_se_cierra_solo_a_los_diez_segundos(page):
    aviso = _abrir_con_aviso(page)
    page.clock.run_for(5_000)
    expect(aviso).to_be_visible()
    page.clock.run_for(6_000)
    expect(aviso).to_be_hidden()

    page.reload()  # Sin el parámetro, el aviso no vuelve.
    expect(page.get_by_text(AVISO)).to_be_hidden()


def test_el_puntero_encima_pausa_el_cierre(page):
    aviso = _abrir_con_aviso(page)
    aviso.hover()
    page.clock.run_for(30_000)
    expect(aviso).to_be_visible()

    page.get_by_role("heading", name="Iniciar sesión").hover()
    page.clock.run_for(10_500)
    expect(aviso).to_be_hidden()
