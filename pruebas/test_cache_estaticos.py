"""Caché de los archivos estáticos (documentacion/despliegue.md, «Caché de los archivos estáticos»).

JS, CSS, JSON y SVG se revalidan en cada carga (no-cache + ETag, 304 si no cambiaron);
las fuentes se guardan 30 días.
"""

import pytest

from aplicacion.seguridad.cabeceras import politica_cache_estatico
from pruebas.test_seguridad import CSP_ESPERADA

NO_CACHE = "no-cache"
CACHE_FUENTES = "public, max-age=2592000"

REVALIDADOS = [
    "/estaticos/js/api.js",
    "/estaticos/js/paginas/panel.js",
    "/estaticos/css/bitacora.css",
    "/estaticos/datos/guia.json",
    "/estaticos/img/iconos.svg",
]
FUENTES = [
    "/estaticos/fuentes/atkinson-hyperlegible-400.woff2",
    "/estaticos/fuentes/atkinson-hyperlegible-700.woff2",
    "/estaticos/fuentes/ibm-plex-mono-400.woff2",
    "/estaticos/fuentes/ibm-plex-mono-600.woff2",
]
TODOS = [(ruta, NO_CACHE) for ruta in REVALIDADOS] + [(ruta, CACHE_FUENTES) for ruta in FUENTES]


@pytest.mark.parametrize(("ruta", "esperada"), TODOS)
def test_cabeceras_de_cache_por_tipo(cliente, ruta, esperada):
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200
    assert respuesta.headers["Cache-Control"] == esperada
    assert respuesta.headers.get("ETag")
    assert respuesta.headers.get("Last-Modified")
    assert "Expires" not in respuesta.headers
    # Las cabeceras de seguridad también llegan a los estáticos.
    assert respuesta.headers["Content-Security-Policy"] == CSP_ESPERADA
    assert respuesta.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(("ruta", "esperada"), TODOS)
def test_if_none_match_devuelve_304(cliente, ruta, esperada):
    etag = cliente.get(ruta).headers["ETag"]
    respuesta = cliente.get(ruta, headers={"If-None-Match": etag})
    assert respuesta.status_code == 304
    assert respuesta.get_data() == b""
    assert respuesta.headers["Cache-Control"] == esperada
    assert respuesta.headers["ETag"] == etag
    assert respuesta.headers["Content-Security-Policy"] == CSP_ESPERADA
    assert respuesta.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize("ruta", REVALIDADOS)
def test_if_none_match_con_etag_debil_devuelve_304(cliente, ruta):
    # El borde de Render puede debilitar el ETag (W/"...") al comprimir la respuesta.
    etag = cliente.get(ruta).headers["ETag"]
    respuesta = cliente.get(ruta, headers={"If-None-Match": "W/" + etag})
    assert respuesta.status_code == 304


@pytest.mark.parametrize("ruta", REVALIDADOS)
def test_if_modified_since_devuelve_304(cliente, ruta):
    ultima = cliente.get(ruta).headers["Last-Modified"]
    respuesta = cliente.get(ruta, headers={"If-Modified-Since": ultima})
    assert respuesta.status_code == 304
    assert respuesta.headers["Cache-Control"] == NO_CACHE


@pytest.mark.parametrize("ruta", REVALIDADOS)
def test_etag_distinto_devuelve_el_archivo(cliente, ruta):
    # Tras un despliegue el ETag cambia: el navegador recibe la versión nueva completa.
    respuesta = cliente.get(ruta, headers={"If-None-Match": '"version-anterior"'})
    assert respuesta.status_code == 200
    assert respuesta.get_data()
    assert respuesta.headers["Cache-Control"] == NO_CACHE


def test_estatico_inexistente_no_se_guarda_como_valido(cliente):
    respuesta = cliente.get("/estaticos/js/no-existe.js")
    assert respuesta.status_code == 404
    assert respuesta.headers["Cache-Control"] == NO_CACHE


@pytest.mark.parametrize(
    ("nombre", "esperada"),
    [
        ("js/api.js", NO_CACHE),
        ("css/bitacora.css", NO_CACHE),
        ("datos/guia.json", NO_CACHE),
        ("img/iconos.svg", NO_CACHE),
        ("fuentes/OFL-ibm-plex-mono.txt", NO_CACHE),
        ("fuentes/ibm-plex-mono-400.woff2", CACHE_FUENTES),
        ("fuentes/OTRA.WOFF2", CACHE_FUENTES),
        ("sin-extension", NO_CACHE),
        ("", NO_CACHE),
        (None, NO_CACHE),
    ],
)
def test_politica_cache_estatico(nombre, esperada):
    assert politica_cache_estatico(nombre) == esperada
