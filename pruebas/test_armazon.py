"""Armazón: menú por rol, secciones «Próximamente» y páginas de error con y sin sesión."""

import pytest

from aplicacion.navegacion import SECCIONES_PROXIMAS, iniciales
from pruebas.conftest import crear_usuario_prueba, iniciar

ENLACES_POR_ROL = {
    # El administrador solo consulta los lotes: sin «Registrar lote» ni «Registrar etapa».
    "administrador": ["/panel", "/lotes", "/fincas", "/productores", "/catas", "/reportes", "/usuarios"],
    "productor": ["/panel", "/lotes", "/lotes/registrar", "/etapas/registrar", "/fincas", "/reportes"],
    "catador": ["/panel", "/catas/pendientes", "/catas/realizadas"],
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


@pytest.mark.parametrize("endpoint", SECCIONES_PROXIMAS)
@pytest.mark.parametrize("rol", ["administrador", "productor", "catador"])
def test_secciones_proximas_responden_al_rol_y_no_dan_404(cliente, bd_limpia, endpoint, rol):
    _entrar(cliente, bd_limpia, rol)
    seccion = SECCIONES_PROXIMAS[endpoint]
    respuesta = cliente.get(seccion.ruta)
    if rol in seccion.roles:
        assert respuesta.status_code == 200
        assert "Próximamente" in respuesta.get_data(as_text=True)
    else:
        assert respuesta.status_code == 403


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
