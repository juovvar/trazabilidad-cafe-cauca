"""Reglas de bitacora.css que evitan el desplazamiento horizontal de la página.

Solo revisan que las reglas existan; cómo se ven a cada ancho se comprueba en
el navegador (390, 768, 800, 1024 y 1440 px, con la barra expandida y contraída).
"""

import re
from pathlib import Path

import pytest

CSS = (Path(__file__).resolve().parent.parent / "aplicacion" / "estaticos" / "css" / "bitacora.css").read_text(
    encoding="utf-8"
)


def _reglas(selector):
    """Cuerpos de las reglas cuyo selector es exactamente `selector`."""
    patron = re.compile(r"(?:^|[}\s])" + re.escape(selector) + r"\s*\{([^}]*)\}", re.MULTILINE)
    return patron.findall(CSS)


def _bloque(inicio):
    """Texto de un bloque @... completo (con llaves anidadas) que empieza con `inicio`."""
    posicion = CSS.index(inicio)
    abierta = CSS.index("{", posicion)
    nivel = 0
    for indice in range(abierta, len(CSS)):
        nivel += {"{": 1, "}": -1}.get(CSS[indice], 0)
        if nivel == 0:
            return CSS[abierta : indice + 1]
    raise AssertionError(f"Bloque sin cerrar: {inicio}")


def test_el_area_principal_es_contenedor_de_consultas():
    reglas = " ".join(_reglas(".armazon__main"))
    assert re.search(r"container-type:\s*inline-size", reglas)
    assert re.search(r"container-name:\s*principal", reglas)


def test_lista_y_formulario_pasan_a_una_columna_segun_el_contenido():
    bloque = _bloque("@container principal")
    assert re.search(r"\.col-ancha\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)", bloque)


def test_hay_respaldo_sin_container_queries():
    bloque = _bloque("@supports not (container-type: inline-size)")
    assert re.search(r"\.col-ancha\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)", bloque)


def test_los_hijos_de_la_rejilla_no_fuerzan_el_ancho():
    assert any(re.search(r"min-width:\s*0", cuerpo) for cuerpo in _reglas(".col-ancha > *"))


def test_col_ancha_nunca_usa_1fr_sin_minimo():
    # «1fr» equivale a minmax(auto, 1fr): la tabla ensancharía la página.
    assert not re.search(r"\.col-ancha\s*\{[^}]*grid-template-columns:\s*1fr\s*[;}]", CSS)


PLANTILLAS = Path(__file__).resolve().parent.parent / "aplicacion" / "plantillas"


def test_la_caja_de_la_tabla_desplaza_y_contiene_lo_oculto():
    reglas = " ".join(_reglas(".tabla-caja"))
    assert re.search(r"overflow-x:\s*auto", reglas)
    assert re.search(r"max-width:\s*100%", reglas)
    # .oculto es position: absolute; sin esto, el caption y «Acciones» escapan del recorte.
    assert re.search(r"position:\s*relative", reglas)


def test_en_area_angosta_las_filas_pasan_a_tarjetas():
    inicio = CSS.index("@container principal (max-width: 640px)")
    bloque = CSS[inicio:]
    assert re.search(r"\.tabla--tarjetas thead\s*\{\s*display:\s*none", bloque)
    assert re.search(r"\.tabla--tarjetas td\[data-etiqueta\]::before\s*\{[^}]*content:\s*attr\(data-etiqueta\)", bloque)


@pytest.mark.parametrize("pagina", ["productores", "usuarios"])
def test_las_tablas_estan_dentro_de_su_caja_y_usan_tarjetas(pagina):
    html = (PLANTILLAS / f"{pagina}.html").read_text(encoding="utf-8")
    # La caja es enfocable (tabindex y región con nombre): si la tabla desborda, se desplaza con el teclado.
    assert re.search(
        rf'<div class="tabla-caja" tabindex="0" role="region" aria-label="[^"]+">\s*'
        rf'<table class="tabla tabla--tarjetas" id="tabla-{pagina}">',
        html,
    )
