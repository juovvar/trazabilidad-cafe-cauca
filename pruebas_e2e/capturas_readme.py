"""Capturas del README, generadas con Playwright.

Solo corren cuando se piden de forma explícita:

    python -m pytest pruebas_e2e/capturas_readme.py

El archivo no empieza por `test_`, así que `python -m pytest pruebas_e2e` (y el
CI) no lo recolecta. Reutiliza todo `pruebas_e2e/conftest.py`: servidor en un
hilo, MOMENTO fijo en el navegador y en el servidor, datos de la demostración y
vigilancia de la consola (un error de JS o de la CSP hace fallar la captura).

Escribe los PNG en `documentacion/capturas/` (o en la carpeta de la variable
`CARPETA_CAPTURAS`), siempre con la misma ventana, la misma fecha y los mismos
datos. Si cambia la interfaz de una de estas pantallas, se vuelven a generar.

Son deterministas: dos corridas dan los mismos bytes. Para comprobarlo sin
tocar las del repositorio:

    python -m herramientas.comprobar_capturas
"""

import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect

from pruebas_e2e.conftest import GUIA_POR_ROL, entrar_como_administrador, entrar_demo

CARPETA = Path(
    os.environ.get("CARPETA_CAPTURAS") or Path(__file__).resolve().parents[1] / "documentacion" / "capturas"
)

VENTANA = {"width": 1440, "height": 900}
VENTANA_CELULAR = {"width": 390, "height": 844}

LOTE_VENDIDO = "CAU-2026-0011"  # Honey rojo de Alto de los Andes, con sus 4 etapas y la cata.
LOTE_POR_CATAR = "CAU-2026-0025"  # Honey de Rosa, listo para cata.


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    """Chromium en español: los campos de fecha se dibujan como dd/mm/aaaa."""
    return {**browser_type_launch_args, "args": [*browser_type_launch_args.get("args", []), "--lang=es-CO"]}


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    """La ventana fija de las capturas, sobre la configuración del conftest (es-CO, Bogotá)."""
    return {
        **browser_context_args,
        "viewport": VENTANA,
        "device_scale_factor": 1,
        "reduced_motion": "reduce",
        "color_scheme": "light",
    }


# ---------- Ayudas ----------


def _redibujar_todo(page):
    """Obliga a Chromium a rasterizar de nuevo toda la pantalla.

    Chromium reutiliza las teselas ya dibujadas. Después de llenar campos con
    `fill()`, el antialiasing de algunas esquinas redondeadas dependía de cuántos
    cuadros alcanzó a dibujar entre un campo y otro (una carrera de tiempos), y
    la captura cambiaba 2 o 3 píxeles de una corrida a otra. Un cuadro con otra
    escala descarta todas las teselas; al volver, todo se dibuja desde cero.
    `style.zoom` desde JS es CSSOM: la CSP no lo bloquea. Sin esperas reales:
    la captura descartada es la que fuerza ese cuadro.
    """
    page.evaluate("() => { document.documentElement.style.zoom = '1.01'; }")
    page.screenshot()
    page.evaluate("() => { document.documentElement.style.zoom = ''; }")


def capturar(page, nombre, pagina_completa=False):
    """Redibujada desde cero, sin puntero encima de nada (lo deja sobre el título) ni foco visible."""
    _redibujar_todo(page)
    titulo = page.get_by_role("heading", level=1).first.bounding_box()
    page.mouse.move(titulo["x"] + 2, titulo["y"] + 2)
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    page.screenshot(path=CARPETA / nombre, full_page=pagina_completa, animations="disabled", caret="hide")


def _siguiente(page):
    page.get_by_role("button", name="Siguiente").click()


# ---------- Capturas, en el orden del README ----------


def test_captura_01_inicio_sesion_demo(page, datos_demo):
    page.goto("/iniciar-sesion")
    expect(page.get_by_role("button", name="Probar como productor")).to_be_visible()
    expect(page.get_by_role("button", name="Probar como catador")).to_be_visible()
    capturar(page, "01-inicio-sesion-demo.png")


def test_captura_02_panel_productor(page, datos_demo):
    entrar_demo(page, "productor")
    recientes = page.get_by_role("region", name="Mis últimos lotes")
    expect(recientes.get_by_text(re.compile(r"CAU-2026-\d{4}")).first).to_be_visible()
    capturar(page, "02-panel-productor.png")


def test_captura_03_registrar_lote(page, datos_demo):
    entrar_demo(page, "productor")
    page.goto("/lotes/registrar")
    page.get_by_role("radio", name=re.compile("Alto de los Andes")).check()
    _siguiente(page)
    page.get_by_role("radio", name=re.compile("Castillo")).check()
    page.get_by_role("radio", name=re.compile("Lavado")).check()
    _siguiente(page)
    page.get_by_label("Inicio de la cosecha").fill("2026-11-17")
    page.get_by_label("Fin de la cosecha").fill("2026-11-18")
    page.get_by_label("Cereza recolectada").fill("1200")
    page.get_by_label("Cereza madura").fill("90")
    capturar(page, "03-registrar-lote.png")


def test_captura_04_detalle_lote(page, datos_demo):
    entrar_demo(page, "productor")
    # Después de entrar: la entrada demo reinicia los datos y los lotes cambian de _id.
    lote = datos_demo.lotes.find_one({"codigo": LOTE_VENDIDO}, {"_id": 1})
    page.goto(f"/lotes/{lote['_id']}")
    expect(page.get_by_role("heading", level=1)).to_contain_text(LOTE_VENDIDO)
    expect(page.get_by_role("heading", name="Línea de trazabilidad")).to_be_visible()
    expect(page.get_by_role("heading", name="Cata")).to_be_visible()
    capturar(page, "04-detalle-lote.png", pagina_completa=True)  # La línea completa no cabe en la ventana.


def test_captura_05_cata_ciega(page, datos_demo):
    entrar_demo(page, "catador")
    page.goto("/catas/pendientes")
    page.get_by_role("link", name=f"Catar el lote {LOTE_POR_CATAR}").click()
    expect(page.get_by_role("heading", name="Registrar cata")).to_be_visible()
    page.get_by_label("Puntaje total SCA").fill("86,50")
    expect(page.get_by_text("Excelente · rango 85 a 89,99")).to_be_visible()
    page.get_by_role("checkbox", name="Panela").check()
    page.get_by_role("checkbox", name="Chocolate").check()
    page.get_by_label("Observaciones").fill("Dulzor de panela, acidez media y cuerpo cremoso.")
    capturar(page, "05-cata-ciega.png")


def test_captura_06_reportes(page, datos_demo):
    entrar_como_administrador(page, datos_demo)
    page.goto("/reportes")
    municipios = page.get_by_role("region", name="Puntaje promedio por municipio")
    expect(municipios.get_by_text("Inzá").first).to_be_visible()
    capturar(page, "06-reportes.png")


def test_captura_07_usuarios(page, datos_demo):
    entrar_como_administrador(page, datos_demo)
    page.goto("/usuarios")
    lista = page.get_by_role("region", name="Lista de usuarios")
    expect(lista.get_by_text("Rosa Elvira Chicangana").first).to_be_visible()
    capturar(page, "07-usuarios.png")


def test_captura_08_guia(page, datos_demo):
    page.goto("/iniciar-sesion")
    page.get_by_role("button", name="Probar como productor").click()
    expect(page).to_have_url(re.compile(r"/panel$"))
    expect(page.get_by_role("dialog", name=GUIA_POR_ROL["productor"])).to_be_visible()
    capturar(page, "08-guia.png")


def test_captura_09_vista_celular(page, datos_demo):
    page.set_viewport_size(VENTANA_CELULAR)
    entrar_demo(page, "productor")
    page.goto("/fincas")
    lista = page.get_by_role("region", name="Lista de fincas")
    expect(lista.get_by_text("Alto de los Andes").first).to_be_visible()
    capturar(page, "09-vista-celular.png")
