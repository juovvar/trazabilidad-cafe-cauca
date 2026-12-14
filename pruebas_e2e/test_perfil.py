"""Perfil (flujos.md, caso 12): cambiar el nombre, cerrar otra sesión y la vista demo en solo lectura.

Cada prueba crea sus propias cuentas sobre la base limpia (`bd_limpia`): no
dependen de la cuenta de `entrar_como_administrador` ni tocan las de la demo
que usan otras pruebas y las capturas del README.
"""

import re

from playwright.sync_api import expect

from aplicacion.servicios.usuarios import crear_usuario
from pruebas.conftest import CONTRASENA_PRUEBA
from pruebas_e2e.conftest import MOMENTO, entrar_demo, iniciar_sesion

CORREO_ADMIN_PERFIL = "perfil.admin@cooperativa.test"
CORREO_CATADOR_PERFIL = "perfil.catador@cooperativa.test"
VENTANA_ESTRECHA = {"width": 360, "height": 740}


def _entrar_nuevo(page, bd, correo, nombre, rol):
    crear_usuario(bd, nombre=nombre, correo=correo, contrasena=CONTRASENA_PRUEBA, rol=rol, debe_cambiar=False)
    iniciar_sesion(page, correo)
    expect(page).to_have_url(re.compile(r"/panel$"))


def test_el_administrador_cambia_el_nombre_de_su_cuenta(page, bd_limpia):
    _entrar_nuevo(page, bd_limpia, CORREO_ADMIN_PERFIL, "Marta Perfil", "administrador")
    page.get_by_role("navigation", name="Secciones").get_by_role("link", name="Perfil").click()
    expect(page).to_have_url(re.compile(r"/perfil$"))
    expect(page.get_by_role("heading", name="Perfil", level=1)).to_be_visible()

    lateral = page.get_by_role("complementary", name="Menú principal")
    expect(lateral).to_contain_text("Marta Perfil")

    campo = page.get_by_label("Nombre de la cuenta")
    campo.fill("Marta Lucía Ordóñez")
    with page.expect_response("**/api/perfil/nombre") as respuesta:
        page.get_by_role("button", name="Guardar nombre").click()
    assert respuesta.value.status == 200

    expect(page.get_by_role("status").filter(has_text="Nombre guardado.")).to_be_visible()
    expect(lateral).to_contain_text("Marta Lucía Ordóñez")
    expect(lateral.get_by_title("Marta Lucía Ordóñez")).to_have_text("MO")

    # Persiste: al recargar, el armazón lo lee de la base.
    page.reload()
    expect(lateral).to_contain_text("Marta Lucía Ordóñez")
    expect(page.get_by_label("Nombre de la cuenta")).to_have_value("Marta Lucía Ordóñez")


def test_un_nombre_corto_muestra_el_error_del_campo(page, bd_limpia):
    _entrar_nuevo(page, bd_limpia, CORREO_ADMIN_PERFIL, "Marta Perfil", "administrador")
    page.goto("/perfil")
    page.get_by_label("Nombre de la cuenta").fill("Al")
    page.get_by_role("button", name="Guardar nombre").click()
    campo = page.get_by_label("Nombre de la cuenta")
    expect(campo).to_have_attribute("aria-invalid", "true")
    expect(campo).to_be_focused()


def test_la_demo_ve_el_perfil_en_solo_lectura(page, datos_demo):
    entrar_demo(page, "productor")
    page.goto("/perfil")

    expect(page.get_by_text("En la cuenta de demostración el perfil no se edita.")).to_be_visible()
    expect(page.get_by_role("button", name="Ver guía").first).to_be_visible()
    expect(page.locator("#contenido").get_by_text("Productor", exact=True)).to_be_visible()
    expect(page.get_by_label("Nombre de la cuenta")).to_have_count(0)
    expect(page.get_by_role("button", name="Guardar nombre")).to_have_count(0)
    expect(page.get_by_role("link", name="Cambiar contraseña")).to_have_count(0)
    expect(page.get_by_role("heading", name="Sesiones activas")).to_have_count(0)
    expect(page.get_by_role("button", name="Cerrar las demás sesiones")).to_have_count(0)


def test_la_barra_inferior_del_catador_cabe_en_360_px(page, bd_limpia):
    page.set_viewport_size(VENTANA_ESTRECHA)
    _entrar_nuevo(page, bd_limpia, CORREO_CATADOR_PERFIL, "Luis Catador", "catador")

    barra = page.get_by_role("navigation", name="Accesos rápidos")
    expect(barra).to_be_visible()
    enlaces = barra.get_by_role("link")
    expect(enlaces).to_have_count(4)
    for enlace in enlaces.all():
        expect(enlace).to_be_in_viewport()

    medidas = barra.evaluate("(nodo) => ({ ancho: nodo.scrollWidth, visible: nodo.clientWidth })")
    assert medidas["ancho"] <= medidas["visible"]
    assert page.evaluate("document.documentElement.scrollWidth") <= VENTANA_ESTRECHA["width"]

    barra.get_by_role("link", name="Perfil").click()
    expect(page).to_have_url(re.compile(r"/perfil$"))


def test_desde_un_navegador_se_cierra_la_sesion_del_otro(page, browser, browser_context_args, bd_limpia):
    """Dos contextos con la misma cuenta: A cierra la sesión de B, y B vuelve al inicio de sesión."""
    _entrar_nuevo(page, bd_limpia, CORREO_ADMIN_PERFIL, "Marta Perfil", "administrador")
    otro_contexto = browser.new_context(**browser_context_args)
    try:
        otro_contexto.clock.install(time=MOMENTO)
        otra = otro_contexto.new_page()
        iniciar_sesion(otra, CORREO_ADMIN_PERFIL)
        expect(otra).to_have_url(re.compile(r"/panel$"))

        page.goto("/perfil")
        lista = page.get_by_role("list", name="Sesiones activas")
        expect(lista.get_by_role("listitem")).to_have_count(2)
        expect(lista.get_by_role("listitem").first).to_contain_text("Esta sesión")
        expect(lista.get_by_text("Esta sesión")).to_have_count(1)

        with page.expect_response(lambda r: "/api/perfil/sesiones/" in r.url and r.request.method == "DELETE") as respuesta:
            lista.get_by_role("button", name=re.compile(r"^Cerrar la sesión de ")).click()
        assert respuesta.value.status == 204
        expect(page.get_by_role("status").filter(has_text="Sesión cerrada.")).to_be_visible()
        expect(lista.get_by_role("listitem")).to_have_count(1)
        expect(page.get_by_role("button", name="Cerrar las demás sesiones")).to_be_hidden()

        # B: su sesión ya no vale; al navegar termina en el inicio de sesión.
        otra.goto("/perfil")
        # (la página quita ?motivo=expirada de la dirección y deja el aviso).
        expect(otra).to_have_url(re.compile(r"/iniciar-sesion$"))
        expect(otra.get_by_role("status").filter(has_text="Tu sesión expiró.")).to_be_visible()
        # A sigue dentro.
        page.reload()
        expect(page.get_by_role("heading", name="Perfil", level=1)).to_be_visible()
    finally:
        otro_contexto.close()
