"""Fixtures de las pruebas del navegador (Playwright).

Corren con `python -m pytest pruebas_e2e`, fuera de `testpaths`: `python -m pytest`
sigue corriendo solo la suite de `pruebas/`. `capturas_readme.py` (las capturas
del README) no empieza por `test_`: solo corre si se pasa de forma explícita.

- La guardia de MongoDB local y las fixtures `bd` y `bd_limpia` son las de
  `pruebas/conftest.py`: la misma base `bitacora_cafetera_pruebas`, el mismo
  chequeo de replica set y la misma limpieza después de cada prueba.
- Un solo servidor WSGI (werkzeug, en un hilo) para toda la sesión. Cada prueba
  le pone una app nueva, así que el limitador en memoria empieza vacío.
- Reloj fijo: MOMENTO en el navegador (`context.clock`) y en el servidor
  (`monkeypatch` de `ahora_utc`). Nada depende del día en que corra la suite.
- Toda prueba falla si el navegador muestra un error de JavaScript o una
  violación de la CSP en la consola.
"""

import re
import threading
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect
from werkzeug.serving import WSGIRequestHandler, make_server

from aplicacion import crear_app
from aplicacion.servicios import usuarios
from aplicacion.servicios.usuarios import crear_usuario
from aplicacion.utilidades import fechas
from herramientas.cargar_demostracion import cargar
from pruebas import conftest as base
from pruebas.conftest import CONTRASENA_PRUEBA, NOMBRE_BD_PRUEBAS

# Viernes 20 de noviembre de 2026, 10:00 en Colombia. Una constante, nunca «hoy».
MOMENTO = datetime(2026, 11, 20, 15, 0, tzinfo=timezone.utc)
DIA_MOMENTO = fechas.a_dia_colombia(MOMENTO)

# Las respuestas 4xx de la API son parte de algunos flujos (401, 409, 429): el
# navegador las anota como «Failed to load resource», y no son errores de JS.
PREFIJOS_RESPUESTAS_ESPERADAS = ("/api/", "/demo/")

# ---------- Guardia y base de datos (las de pruebas/conftest.py) ----------


def pytest_configure(config):
    base.pytest_configure(config)
    # Aviso interno de pytest-playwright 0.10 con pytest 9 (su fixture base_url), no de este código.
    config.addinivalue_line(
        "filterwarnings", "ignore:Session-scoped fixtures defined as instance methods:pytest.PytestRemovedIn10Warning"
    )


bd = base.bd
bd_limpia = base.bd_limpia


# ---------- Servidor ----------


class AppIntercambiable:
    """Aplicación WSGI que delega en la app de la prueba en curso."""

    def __init__(self):
        self.app = None

    def __call__(self, entorno, iniciar_respuesta):
        return self.app(entorno, iniciar_respuesta)


class ManejadorSilencioso(WSGIRequestHandler):
    """Sin una línea por petición en la salida: los fallos ya traen el registro de Playwright."""

    def log_request(self, *args, **kwargs):
        pass


@pytest.fixture(scope="session")
def servidor():
    envoltorio = AppIntercambiable()
    wsgi = make_server("127.0.0.1", 0, envoltorio, threaded=True, request_handler=ManejadorSilencioso)
    hilo = threading.Thread(target=wsgi.serve_forever, daemon=True)
    hilo.start()
    envoltorio.url = f"http://127.0.0.1:{wsgi.server_port}"
    yield envoltorio
    wsgi.shutdown()
    hilo.join(timeout=5)


@pytest.fixture(autouse=True)
def reloj_servidor(monkeypatch):
    """El servidor corre en este proceso: su «ahora» es MOMENTO."""
    monkeypatch.setattr(fechas, "ahora_utc", lambda: MOMENTO)
    monkeypatch.setattr(usuarios, "ahora_utc", lambda: MOMENTO)


@pytest.fixture(autouse=True)
def app_e2e(servidor, bd_limpia, reloj_servidor):
    """App nueva por prueba, con la entrada demo habilitada y sin administrador principal."""
    aplicacion = crear_app(
        {"NOMBRE_BD": NOMBRE_BD_PRUEBAS, "TESTING": True, "ADMIN_PRINCIPAL_CORREO": None, "DEMO_HABILITADA": True}
    )
    servidor.app = aplicacion
    yield aplicacion
    servidor.app = None
    aplicacion.extensions["mongo"].close()


# ---------- Navegador ----------


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args, servidor):
    return {**browser_context_args, "base_url": servidor.url, "locale": "es-CO", "timezone_id": "America/Bogota"}


def _es_respuesta_esperada(mensaje):
    url = (mensaje.location or {}).get("url", "")
    return mensaje.text.startswith("Failed to load resource") and any(
        prefijo in url for prefijo in PREFIJOS_RESPUESTAS_ESPERADAS
    )


@pytest.fixture(autouse=True)
def errores_navegador(context):
    """Instala el reloj y anota los errores de JS y de la CSP. Si hay alguno, la prueba falla."""
    context.clock.install(time=MOMENTO)
    errores = []

    def al_mensaje(mensaje):
        if mensaje.type == "error" and not _es_respuesta_esperada(mensaje):
            errores.append(f"consola: {mensaje.text}")

    context.on("console", al_mensaje)
    context.on("weberror", lambda error: errores.append(f"JavaScript: {error.error}"))
    yield errores
    assert not errores, "El navegador mostró errores:\n" + "\n".join(errores)


# ---------- Datos ----------


@pytest.fixture
def datos_demo(bd_limpia):
    """Los datos de la demostración (cargar_demostracion) con MOMENTO como día de referencia."""
    cargar(bd_limpia, CONTRASENA_PRUEBA, DIA_MOMENTO)
    return bd_limpia


# ---------- Ayudas ----------

GUIA_POR_ROL = {"productor": "Guía del productor", "catador": "Guía del catador"}
CORREO_ADMIN = "administracion@cooperativa.test"


def iniciar_sesion(page, correo, contrasena=CONTRASENA_PRUEBA):
    page.goto("/iniciar-sesion")
    page.get_by_label("Correo").fill(correo)
    page.get_by_label("Contraseña", exact=True).fill(contrasena)
    with page.expect_response("**/api/sesion/iniciar"):
        page.get_by_role("button", name="Entrar").click()


def entrar_demo(page, rol):
    """Entra con el botón «Probar como …» y cierra la guía que se abre sola."""
    page.goto("/iniciar-sesion")
    page.get_by_role("button", name=f"Probar como {rol}").click()
    expect(page).to_have_url(re.compile(r"/panel$"))
    guia = page.get_by_role("dialog", name=GUIA_POR_ROL[rol])
    expect(guia).to_be_visible()
    guia.get_by_role("button", name="Cerrar").click()
    expect(guia).to_be_hidden()


def entrar_como_administrador(page, bd):
    """Crea el administrador (sin contraseña temporal) y entra con él hasta el panel."""
    crear_usuario(
        bd,
        nombre="Ana Lucía Bolaños",
        correo=CORREO_ADMIN,
        contrasena=CONTRASENA_PRUEBA,
        rol="administrador",
        debe_cambiar=False,
    )
    iniciar_sesion(page, CORREO_ADMIN)
    expect(page).to_have_url(re.compile(r"/panel$"))
