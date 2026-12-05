"""Tablas del administrador sin columnas inalcanzables y formularios en un diálogo (paso 9B).

- A 1440×900 y a 1280×800, el encabezado «Acciones» y los botones de una fila de
  Usuarios y Productores quedan dentro de la parte visible: ni la ventana ni la
  caja de la tabla los recortan. Las demás tablas del administrador, igual con
  su última columna.
- Crear un usuario desde el diálogo, hasta ver la contraseña temporal.
- Esc cierra el formulario sin guardar y el foco vuelve al botón que lo abrió.
- En el celular (390×844), el diálogo «Nuevo productor» no se sale de la ventana
  y su botón de guardar se alcanza.
"""

import re

import pytest
from playwright.sync_api import expect

from aplicacion.servicios import productores as servicio_productores
from aplicacion.servicios.usuarios import crear_usuario
from pruebas.conftest import CONTRASENA_PRUEBA
from pruebas_e2e.conftest import entrar_como_administrador

VENTANAS = [{"width": 1440, "height": 900}, {"width": 1280, "height": 800}]
VENTANA_CELULAR = {"width": 390, "height": 844}

# Nombres y correos largos a propósito: son los que más ensanchan la tabla.
CATADOR = "María de los Ángeles Restrepo Quintero"
CORREO_CATADOR = "maria.angeles.restrepo.quintero@cooperativa.test"
PRODUCTOR = "Aurelio Benavides Muñoz"

# Un elemento se ve si su caja está dentro de la ventana y de cada ancestro que recorta
# en horizontal (la caja de la tabla tiene overflow-x: auto). Devuelve el motivo o "".
FUERA_DE_LA_VISTA = """
(elemento) => {
  const caja = elemento.getBoundingClientRect();
  if (caja.left < 0 || caja.right > window.innerWidth + 0.5) {
    return `fuera de la ventana: ${caja.left}–${caja.right} de ${window.innerWidth}`;
  }
  for (let padre = elemento.parentElement; padre; padre = padre.parentElement) {
    const desborde = getComputedStyle(padre).overflowX;
    if (desborde === "visible") continue;
    const limite = padre.getBoundingClientRect();
    if (caja.left < limite.left - 0.5 || caja.right > limite.right + 0.5) {
      return `recortado por ${padre.tagName.toLowerCase()}: ${caja.left}–${caja.right} de ${limite.left}–${limite.right}`;
    }
  }
  return "";
}
"""


def _se_ve_entero(locator):
    motivo = locator.evaluate(FUERA_DE_LA_VISTA)
    assert motivo == "", f"{locator}: {motivo}"


def _datos_con_filas_completas(bd):
    """Un catador y un productor que no son de la demo: sus filas muestran todos los botones."""
    crear_usuario(bd, nombre=CATADOR, correo=CORREO_CATADOR, contrasena=CONTRASENA_PRUEBA, rol="catador")
    servicio_productores.crear(
        bd, {"nombre": PRODUCTOR, "documento": "10203040", "municipio": "Santander de Quilichao", "telefono": "3105551234"}
    )


PANTALLAS_CON_ACCIONES = [
    ("/usuarios", "Tabla de usuarios", CATADOR, ["Editar", "Restablecer contraseña", "Desactivar"]),
    ("/productores", "Tabla de productores", PRODUCTOR, ["Editar", "Desactivar"]),
]


@pytest.mark.parametrize("ventana", VENTANAS, ids=lambda v: f"{v['width']}x{v['height']}")
@pytest.mark.parametrize("ruta, region, nombre, botones", PANTALLAS_CON_ACCIONES, ids=["usuarios", "productores"])
def test_acciones_dentro_de_la_vista(page, datos_demo, ventana, ruta, region, nombre, botones):
    _datos_con_filas_completas(datos_demo)
    page.set_viewport_size(ventana)
    entrar_como_administrador(page, datos_demo)
    page.goto(ruta)

    tabla = page.get_by_role("region", name=region)
    fila = tabla.get_by_role("row").filter(has_text=nombre)
    expect(fila).to_be_visible()

    _se_ve_entero(tabla.get_by_role("columnheader", name="Acciones"))
    for texto in botones:
        _se_ve_entero(fila.get_by_role("button", name=texto, exact=True))
    # Y la caja no necesita desplazarse: la tabla cabe entera.
    assert tabla.evaluate("(caja) => caja.scrollWidth <= caja.clientWidth")


PANTALLAS_DE_CONSULTA = [
    ("/lotes", re.compile(r"CAU-2026-\d{4}")),
    ("/fincas", "Alto de los Andes"),
    ("/catas", re.compile(r"CAU-2026-\d{4}")),
    ("/reportes", "Inzá"),
    ("/panel", re.compile(r"CAU-2026-\d{4}")),
]


@pytest.mark.parametrize("ventana", VENTANAS, ids=lambda v: f"{v['width']}x{v['height']}")
@pytest.mark.parametrize("ruta, dato", PANTALLAS_DE_CONSULTA, ids=lambda valor: str(valor).strip("/"))
def test_ultima_columna_dentro_de_la_vista(page, datos_demo, ventana, ruta, dato):
    page.set_viewport_size(ventana)
    entrar_como_administrador(page, datos_demo)
    page.goto(ruta)
    expect(page.get_by_role("main").get_by_text(dato).first).to_be_visible()

    tablas = page.get_by_role("table")
    assert tablas.count() > 0
    for indice in range(tablas.count()):
        _se_ve_entero(tablas.nth(indice).get_by_role("columnheader").last)


# ---------- Formulario en un diálogo ----------


def test_crear_usuario_desde_el_dialogo(page, bd_limpia):
    entrar_como_administrador(page, bd_limpia)
    page.goto("/usuarios")
    abrir = page.get_by_role("button", name="Crear usuario")
    abrir.click()

    dialogo = page.get_by_role("dialog", name="Crear usuario")
    expect(dialogo).to_be_visible()
    expect(dialogo.get_by_label("Nombre completo")).to_be_focused()

    # Validación del navegador: el error sale en el campo y el diálogo sigue abierto.
    dialogo.get_by_role("button", name="Crear usuario").click()
    expect(dialogo.get_by_text("Escribe el nombre completo (mínimo 3 caracteres).")).to_be_visible()
    expect(dialogo.get_by_label("Nombre completo")).to_be_focused()

    dialogo.get_by_label("Nombre completo").fill("Nueva Catadora")
    dialogo.get_by_label("Correo").fill("nueva.catadora@cooperativa.test")
    dialogo.get_by_role("radio", name=re.compile(r"^Catador")).check()
    with page.expect_response(lambda r: r.url.endswith("/api/usuarios") and r.request.method == "POST") as respuesta:
        dialogo.get_by_role("button", name="Crear usuario").click()
    assert respuesta.value.status == 201

    expect(dialogo).to_be_hidden()
    temporal = page.get_by_role("alertdialog", name="Contraseña temporal de Nueva Catadora")
    expect(temporal).to_be_visible()
    expect(temporal.get_by_label("Contraseña temporal")).to_have_value(re.compile(r"\S{8,}"))
    temporal.get_by_role("button", name="Listo").click()

    expect(temporal).to_be_hidden()
    expect(abrir).to_be_focused()
    lista = page.get_by_role("region", name="Tabla de usuarios")
    expect(lista.get_by_role("row").filter(has_text="Nueva Catadora")).to_contain_text("nueva.catadora@cooperativa.test")


def test_escape_cierra_el_formulario_sin_guardar(page, bd_limpia):
    entrar_como_administrador(page, bd_limpia)
    page.goto("/productores")
    abrir = page.get_by_role("button", name="Nuevo productor")
    abrir.click()

    dialogo = page.get_by_role("dialog", name="Nuevo productor")
    dialogo.get_by_label("Nombre completo").fill("A medias")
    page.keyboard.press("Escape")
    expect(dialogo).to_be_hidden()
    expect(abrir).to_be_focused()

    # Al volver a abrirlo, el formulario empieza vacío.
    abrir.click()
    expect(dialogo.get_by_label("Nombre completo")).to_have_value("")
    dialogo.get_by_role("button", name="Cancelar").click()
    expect(dialogo).to_be_hidden()
    assert bd_limpia.productores.count_documents({}) == 0


def test_dialogo_en_el_celular(page, bd_limpia):
    page.set_viewport_size(VENTANA_CELULAR)
    entrar_como_administrador(page, bd_limpia)
    page.goto("/productores")
    page.get_by_role("button", name="Nuevo productor").click()

    dialogo = page.get_by_role("dialog", name="Nuevo productor")
    expect(dialogo).to_be_visible()
    caja = dialogo.bounding_box()
    assert caja["x"] >= 0 and caja["y"] >= 0
    assert caja["x"] + caja["width"] <= VENTANA_CELULAR["width"]
    assert caja["y"] + caja["height"] <= VENTANA_CELULAR["height"]

    # El botón se alcanza desplazando el contenido del diálogo, que no se sale de la ventana.
    guardar = dialogo.get_by_role("button", name="Guardar productor")
    guardar.scroll_into_view_if_needed()
    expect(guardar).to_be_in_viewport()
    boton = guardar.bounding_box()
    caja = dialogo.bounding_box()
    assert caja["y"] <= boton["y"] and boton["y"] + boton["height"] <= caja["y"] + caja["height"]
    assert caja["x"] <= boton["x"] and boton["x"] + boton["width"] <= caja["x"] + caja["width"]
