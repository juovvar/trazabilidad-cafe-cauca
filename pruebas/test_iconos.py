"""Sprite de íconos (`estaticos/img/iconos.svg`).

Si el archivo no es XML válido, el navegador deja de leerlo en el error y
desaparecen todos los íconos que vienen después (pasó con un comentario que
tenía «--» dentro). Estas pruebas revisan el XML, que no haya ids repetidos y
que cada ícono que usan las plantillas, el JS y los menús exista en el sprite.
"""

import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

from aplicacion import navegacion

RAIZ = Path(__file__).resolve().parent.parent / "aplicacion"
SPRITE = RAIZ / "estaticos" / "img" / "iconos.svg"
SVG = "{http://www.w3.org/2000/svg}"

# Primer argumento de icono(...) en Jinja y en JS. Puede ser un literal o una
# expresión con varios literales («enCurso ? "nodo-curso" : "chulo"»).
PRIMER_ARGUMENTO = re.compile(r"\bicono\(\s*([^,)]*)")
LITERAL = re.compile(r"""["']([a-z0-9-]+)["']""")
# Condiciones que se descartan antes de leer los literales: «"a" if cond else "b"»
# (Jinja) y «cond ? "a" : "b"» (JS). Sus literales no son nombres de íconos.
CONDICION_JINJA = re.compile(r"\bif\b.*?\belse\b")
CONDICION_JS = re.compile(r"^[^?]*\?")
# Otras formas de pasar el nombre: iconos.svg#nombre, iconoNombre: "x" y el
# último argumento de opcion(...) en registrar_lote.js.
ANCLA = re.compile(r"iconos\.svg(?:'\)\s*\}\})?#([a-z0-9-]+)")
ICONO_NOMBRE = re.compile(r"""iconoNombre\s*[:=]\s*["']([a-z0-9-]+)["']""")
OPCION = re.compile(r"""\bopcion\([^()]*,\s*["']([a-z0-9-]+)["']\)""")


def _archivos():
    yield from sorted((RAIZ / "plantillas").rglob("*.html"))
    yield from sorted((RAIZ / "estaticos" / "js").rglob("*.js"))


def _referencias():
    """{nombre del ícono: [archivos que lo usan]}."""
    usos = {}
    for archivo in _archivos():
        texto = archivo.read_text(encoding="utf-8")
        nombres = set(ANCLA.findall(texto)) | set(ICONO_NOMBRE.findall(texto)) | set(OPCION.findall(texto))
        for argumento in PRIMER_ARGUMENTO.findall(texto):
            argumento = CONDICION_JS.sub("", CONDICION_JINJA.sub("", argumento))
            nombres.update(LITERAL.findall(argumento))
        for nombre in nombres:
            usos.setdefault(nombre, []).append(archivo.relative_to(RAIZ).as_posix())
    # Íconos de los menús (llegan a la plantilla como enlace.icono).
    for enlaces in (*navegacion.MENUS.values(), *navegacion.BARRAS_INFERIORES.values()):
        for enlace in enlaces:
            if enlace.icono:
                usos.setdefault(enlace.icono, []).append("navegacion.py")
    return usos


def _ids():
    raiz = ET.parse(SPRITE).getroot()
    return [elemento.get("id") for elemento in raiz.iter() if elemento.get("id")]


def test_el_sprite_es_xml_valido():
    try:
        raiz = ET.parse(SPRITE).getroot()
    except ET.ParseError as error:
        pytest.fail(f"iconos.svg no es XML válido: {error}")
    assert raiz.tag == f"{SVG}svg"


def test_los_simbolos_estan_dentro_del_svg_raiz():
    raiz = ET.parse(SPRITE).getroot()
    simbolos = list(raiz.iter(f"{SVG}symbol"))
    assert simbolos
    assert all(simbolo in list(raiz) for simbolo in simbolos), "Hay un <symbol> anidado dentro de otro elemento."


def test_no_hay_ids_repetidos():
    repetidos = [nombre for nombre, veces in Counter(_ids()).items() if veces > 1]
    assert not repetidos, f"ids repetidos en iconos.svg: {repetidos}"


def test_la_busqueda_de_referencias_encuentra_los_usos_conocidos():
    # Si las expresiones regulares dejaran de coincidir, la prueba siguiente pasaría sin revisar nada.
    usos = _referencias()
    for nombre in ("marca", "lupa", "contraer", "expandir", "casa", "lotes", "nodo-curso", "basura", "fincas"):
        assert nombre in usos, nombre


def test_cada_icono_usado_existe_en_el_sprite():
    ids = set(_ids())
    faltan = {nombre: archivos for nombre, archivos in _referencias().items() if nombre not in ids}
    assert not faltan, f"Íconos que no existen en iconos.svg: {faltan}"
