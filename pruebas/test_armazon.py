"""Armazón: menú por rol, secciones «Próximamente» y páginas de error con y sin sesión."""

import pytest

from aplicacion.catalogos import ROL_ADMINISTRADOR
from aplicacion.navegacion import BARRAS_INFERIORES, SECCIONES_PROXIMAS, Seccion, iniciales
from aplicacion.rutas.paginas import _vista_proxima
from pruebas.conftest import crear_usuario_prueba, iniciar

ENLACES_POR_ROL = {
    # El administrador solo consulta los lotes: sin «Registrar lote» ni «Registrar etapa».
    "administrador": ["/panel", "/lotes", "/fincas", "/productores", "/catas", "/reportes", "/usuarios", "/perfil"],
    "productor": ["/panel", "/lotes", "/lotes/registrar", "/etapas/registrar", "/fincas", "/reportes", "/perfil"],
    "catador": ["/panel", "/catas/pendientes", "/catas/realizadas", "/perfil"],
}


def _entrar(cliente, bd, rol):
    crear_usuario_prueba(bd, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200


@pytest.mark.parametrize("rol", ENLACES_POR_ROL)
def test_el_menu_depende_del_rol(cliente, bd_limpia, rol):
    _entrar(cliente, bd_limpia, rol)
    pagina = cliente.get("/panel").get_data(as_text=True)

    for ruta in ENLACES_POR_ROL[rol]:
        assert f'href="{ruta}"' in pagina
    ajenos = {r for lista in ENLACES_POR_ROL.values() for r in lista} - set(ENLACES_POR_ROL[rol])
    for ruta in ajenos:
        assert f'href="{ruta}"' not in pagina
    assert 'id="boton-cerrar-sesion"' in pagina
    assert "Persona " + rol in pagina


def test_el_catador_no_tiene_el_buscador_de_lotes(cliente, bd_limpia):
    _entrar(cliente, bd_limpia, "catador")
    assert "Código o productor" not in cliente.get("/panel").get_data(as_text=True)


def test_ya_no_quedan_secciones_proximas():
    # Perfil fue la última; el mecanismo se prueba abajo con una sección inyectada.
    assert SECCIONES_PROXIMAS == {}


@pytest.mark.parametrize("rol", ["administrador", "productor", "catador"])
def test_una_seccion_proxima_responde_al_rol_y_no_da_404(app, cliente, bd_limpia, rol):
    # Sección inventada, registrada solo en la app de esta prueba antes de la primera petición.
    seccion = Seccion("/seccion-de-prueba", "Sección de prueba", (ROL_ADMINISTRADOR,))
    app.add_url_rule(seccion.ruta, "seccion_de_prueba", _vista_proxima(seccion), methods=["GET"])
    _entrar(cliente, bd_limpia, rol)
    respuesta = cliente.get(seccion.ruta)
    if rol in seccion.roles:
        assert respuesta.status_code == 200
        texto = respuesta.get_data(as_text=True)
        assert "Próximamente" in texto
        assert "Sección de prueba" in texto
    else:
        assert respuesta.status_code == 403


@pytest.mark.parametrize("rol", ["productor", "catador"])
def test_la_barra_inferior_lleva_a_perfil(rol):
    # El administrador llega a Perfil desde «Menú», que abre el cajón con la barra lateral.
    assert any(enlace.endpoint == "paginas.perfil" for enlace in BARRAS_INFERIORES[rol])
    assert len(BARRAS_INFERIORES[rol]) == 4


@pytest.mark.parametrize("rol", ["administrador", "productor"])
def test_buscar_lleva_a_la_lista_de_lotes(cliente, bd_limpia, rol):
    _entrar(cliente, bd_limpia, rol)
    respuesta = cliente.get("/buscar")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/lotes")


def test_buscar_del_catador_es_solo_por_codigo(cliente, bd_limpia):
    # Su búsqueda es a ciegas: nunca por productor ni con la finca (pruebas/test_catas.py).
    _entrar(cliente, bd_limpia, "catador")
    respuesta = cliente.get("/buscar")
    assert respuesta.status_code == 200
    pagina = respuesta.get_data(as_text=True)
    assert "Código del lote" in pagina
    assert "productor" not in pagina.lower()


def test_todos_los_enlaces_del_menu_existen(cliente, bd_limpia):
    for rol, rutas in ENLACES_POR_ROL.items():
        crear_usuario_prueba(bd_limpia, rol)
        iniciar(cliente, f"{rol}@ejemplo.co", ip=f"10.70.0.{len(rol)}")
        for ruta in rutas:
            assert cliente.get(ruta).status_code == 200, ruta


def test_secciones_proximas_sin_sesion_llevan_al_login(cliente, bd_limpia):
    respuesta = cliente.get("/lotes")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/iniciar-sesion")


def test_error_con_sesion_usa_el_armazon(cliente, bd_limpia):
    _entrar(cliente, bd_limpia, "catador")
    pagina = cliente.get("/no-existe")
    assert pagina.status_code == 404
    texto = pagina.get_data(as_text=True)
    assert 'id="lateral"' in texto
    assert "Ir a mi panel" in texto


def test_error_por_rol_usa_el_armazon(cliente, bd_limpia):
    _entrar(cliente, bd_limpia, "catador")
    pagina = cliente.get("/usuarios")
    assert pagina.status_code == 403
    assert 'id="lateral"' in pagina.get_data(as_text=True)


def test_error_sin_sesion_no_usa_el_armazon(cliente, bd_limpia):
    texto = cliente.get("/no-existe").get_data(as_text=True)
    assert 'id="lateral"' not in texto
    assert "Iniciar sesión" in texto


def test_con_contrasena_temporal_no_hay_armazon(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")
    assert 'id="lateral"' not in cliente.get("/no-existe").get_data(as_text=True)


def test_iniciales():
    assert iniciales("Aurelio Muñoz") == "AM"
    assert iniciales("Luz Marina Ordóñez") == "LO"
    assert iniciales("Gloria") == "GL"
