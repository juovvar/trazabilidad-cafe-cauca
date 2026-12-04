"""La vigilancia de la consola detecta de verdad una violación de la CSP."""

from playwright.sync_api import expect


def test_un_script_en_linea_se_bloquea_y_queda_anotado(page, errores_navegador):
    page.goto("/iniciar-sesion")
    expect(page.get_by_role("heading", name="Iniciar sesión")).to_be_visible()
    with page.expect_console_message(lambda mensaje: "Content Security Policy" in mensaje.text):
        page.evaluate("""() => {
            const script = document.createElement("script");
            script.textContent = "window.enLinea = true";
            document.body.append(script);
        }""")
    assert page.evaluate("window.enLinea") is None
    assert any("Content Security Policy" in error for error in errores_navegador), errores_navegador
    errores_navegador.clear()  # Eran esperados: la prueba pasa.
