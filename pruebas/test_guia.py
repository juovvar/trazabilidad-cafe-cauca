"""Guía de uso (flujos.md, sección 11): botón «Guía», contenido por rol y pantalla,
bandera de un solo uso `mostrar_guia` y CSP sin cambios.

No hay pruebas de frontend: aquí se revisa lo que se puede desde Python. El
contenido vive en `estaticos/datos/guia.json`, que también lee `js/guia.js`.
"""

import json
import re
from pathlib import Path

import pytest
from bson import ObjectId

from aplicacion.navegacion import CLAVE_MOSTRAR_GUIA, SECCIONES_PROXIMAS
from pruebas.conftest import crear_usuario_prueba, iniciar, nuevo_cliente
from pruebas.test_seguridad import CSP_ESPERADA

RAIZ = Path(__file__).resolve().parent.parent / "aplicacion"
RUTA_GUIA = RAIZ / "estaticos" / "datos" / "guia.json"
GUIA = json.loads(RUTA_GUIA.read_text(encoding="utf-8"))
ROLES = ("administrador", "productor", "catador")
IPS = {"administrador": "10.80.0.1", "productor": "10.80.0.2", "catador": "10.80.0.3"}


def _cliente_con_sesion(app, bd, rol):
    cliente = nuevo_cliente(app, IPS[rol])
    crear_usuario_prueba(bd, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    return cliente


def _pantalla(html):
    coincidencia = re.search(r'id="armazon"[^>]*data-pantalla="([^"]*)"', html)
    return coincidencia.group(1) if coincidencia else None


def _abre_al_cargar(html):
    coincidencia = re.search(r'data-abrir-guia-al-cargar="(true|false)"', html)
    assert coincidencia, "El armazón no trae data-abrir-guia-al-cargar"
    return coincidencia.group(1) == "true"


def _pantallas_del_rol(app, cliente):
    """Endpoints de `paginas` que el rol ve dentro del armazón, sacados de url_map.

    Cada regla GET se pide con un ObjectId cualquiera en sus parámetros:
    - 403: el rol no tiene acceso;
    - 200 con el armazón, o 404 (la ruta con id ya pasó requiere_rol y no halló
      el documento): es una pantalla del rol;
    - 302 (por ejemplo /buscar del administrador) o 200 sin armazón
      (/cambiar-contrasena): no es una pantalla con pista.
    Las secciones «Próximamente» quedan fuera hasta que se construyan.
    """
    pantallas = set()
    for regla in app.url_map.iter_rules():
        if not regla.endpoint.startswith("paginas.") or "GET" not in regla.methods:
            continue
        if regla.endpoint.removeprefix("paginas.") in SECCIONES_PROXIMAS:
            continue
        ruta = regla.build({argumento: str(ObjectId()) for argumento in regla.arguments})[1]
        respuesta = cliente.get(ruta)
        if respuesta.status_code == 404 or (
            respuesta.status_code == 200 and 'id="armazon"' in respuesta.get_data(as_text=True)
        ):
            pantallas.add(regla.endpoint)
    return pantallas


# ---------- Botón «Guía» y pantalla actual ----------


@pytest.mark.parametrize("rol", ROLES)
def test_el_armazon_tiene_el_boton_guia_y_la_pantalla(app, bd_limpia, rol):
    cliente = _cliente_con_sesion(app, bd_limpia, rol)
    pagina = cliente.get("/panel").get_data(as_text=True)
    # Dos botones: barra superior (celular) y pie de la barra lateral (escritorio).
    assert pagina.count("data-abrir-guia>") == 2
    assert 'aria-label="Guía"' in pagina
    assert '<span class="nav-item__txt">Guía</span>' in pagina
    assert "js/guia.js" in pagina
    assert _pantalla(pagina) == "paginas.panel"
    assert f'data-rol="{rol}"' in pagina


def test_la_pantalla_es_el_endpoint_exacto_y_no_la_seccion(app, bd_limpia):
    cliente = _cliente_con_sesion(app, bd_limpia, "productor")
    # registrar_finca pertenece a la sección «fincas» en el menú, pero tiene su propia pista.
    assert _pantalla(cliente.get("/fincas").get_data(as_text=True)) == "paginas.fincas"
    assert _pantalla(cliente.get("/fincas/registrar").get_data(as_text=True)) == "paginas.registrar_finca"


@pytest.mark.parametrize("ruta", ["/no-existe", f"/lotes/{ObjectId()}", "/usuarios"])
def test_una_pagina_de_error_no_muestra_la_pista_de_la_pantalla(app, bd_limpia, ruta):
    cliente = _cliente_con_sesion(app, bd_limpia, "productor")
    respuesta = cliente.get(ruta)
    assert respuesta.status_code in (403, 404)
    assert _pantalla(respuesta.get_data(as_text=True)) == "error"


def test_sin_sesion_no_hay_guia(cliente, bd_limpia):
    pagina = cliente.get("/iniciar-sesion").get_data(as_text=True)
    assert "data-abrir-guia" not in pagina
    assert "guia.js" not in pagina


# ---------- Contenido: pantallas y enlaces reales ----------


def test_el_contenido_tiene_los_tres_roles():
    assert set(GUIA["roles"]) == set(ROLES)
    for rol in ROLES:
        bienvenida = GUIA["roles"][rol]["bienvenida"]
        assert bienvenida["titulo"].strip() and bienvenida["texto"].strip()
        assert bienvenida["pasos"], rol


@pytest.mark.parametrize("rol", ROLES)
def test_cada_pantalla_del_rol_tiene_su_pista_y_ninguna_sobra(app, bd_limpia, rol):
    cliente = _cliente_con_sesion(app, bd_limpia, rol)
    pantallas = _pantallas_del_rol(app, cliente)
    assert "paginas.panel" in pantallas  # La detección funciona.
    pistas = set(GUIA["roles"][rol]["pistas"])
    assert pantallas - pistas == set(), "Pantallas sin pista en guia.json"
    assert pistas - pantallas == set(), "Pistas de pantallas que no existen o no son del rol"


@pytest.mark.parametrize("rol", ROLES)
def test_los_enlaces_de_la_guia_existen_para_el_rol(app, bd_limpia, rol):
    cliente = _cliente_con_sesion(app, bd_limpia, rol)
    contenido = GUIA["roles"][rol]
    rutas = {paso["ruta"] for paso in contenido["bienvenida"]["pasos"]}
    rutas |= {pista["siguiente"]["ruta"] for pista in contenido["pistas"].values() if "siguiente" in pista}
    for ruta in rutas:
        assert cliente.get(ruta).status_code == 200, ruta


def _textos():
    for rol, contenido in GUIA["roles"].items():
        bienvenida = contenido["bienvenida"]
        yield rol, bienvenida["titulo"]
        yield rol, bienvenida["texto"]
        yield rol, bienvenida.get("nota", "")
        for paso in bienvenida["pasos"]:
            yield rol, paso["texto"]
            yield rol, paso["enlace"]
        for pista in contenido["pistas"].values():
            yield rol, pista["titulo"]
            yield rol, pista["texto"]
            if "siguiente" in pista:
                yield rol, pista["siguiente"]["texto"]


def test_las_pistas_son_breves_y_completas():
    for rol, contenido in GUIA["roles"].items():
        for pantalla, pista in contenido["pistas"].items():
            assert pista["titulo"].strip() and pista["texto"].strip(), (rol, pantalla)
            frases = [f for f in re.split(r"(?<=\.)\s+", pista["texto"].strip()) if f]
            assert len(frases) <= 3, (rol, pantalla)


def test_los_textos_no_nombran_lotes_concretos():
    for rol, texto in _textos():
        assert not re.search(r"CAU-\d{4}-\d{4}", texto), (rol, texto)


def test_la_cata_a_ciegas_se_explica_al_catador():
    catador = GUIA["roles"]["catador"]
    assert "productor ni la finca" in catador["bienvenida"]["texto"]
    assert "productor ni la finca" in catador["pistas"]["paginas.catas_pendientes"]["texto"]


def test_el_administrador_conoce_la_regla_del_principal():
    administrador = GUIA["roles"]["administrador"]
    regla = "Solo el administrador principal crea, edita, desactiva, activa o restablece a otros administradores"
    assert regla in administrador["bienvenida"]["nota"]
    assert regla in administrador["pistas"]["paginas.usuarios"]["texto"]
    assert "«Protegida»" in administrador["pistas"]["paginas.usuarios"]["texto"]


# ---------- Bandera de un solo uso ----------


def test_mostrar_guia_abre_la_guia_una_sola_vez(app, bd_limpia):
    cliente = _cliente_con_sesion(app, bd_limpia, "catador")
    assert not _abre_al_cargar(cliente.get("/panel").get_data(as_text=True))

    with cliente.session_transaction() as sesion:
        sesion[CLAVE_MOSTRAR_GUIA] = True
    assert _abre_al_cargar(cliente.get("/panel").get_data(as_text=True))
    with cliente.session_transaction() as sesion:
        assert CLAVE_MOSTRAR_GUIA not in sesion
        assert "usuario_id" in sesion  # La sesión sigue abierta.

    assert not _abre_al_cargar(cliente.get("/catas/pendientes").get_data(as_text=True))


def test_una_pagina_sin_armazon_no_gasta_la_bandera(app, bd_limpia):
    cliente = _cliente_con_sesion(app, bd_limpia, "productor")
    with cliente.session_transaction() as sesion:
        sesion[CLAVE_MOSTRAR_GUIA] = True
    pagina = cliente.get("/cambiar-contrasena")
    assert pagina.status_code == 200
    assert 'id="armazon"' not in pagina.get_data(as_text=True)
    with cliente.session_transaction() as sesion:
        assert sesion.get(CLAVE_MOSTRAR_GUIA) is True
    assert _abre_al_cargar(cliente.get("/panel").get_data(as_text=True))


def test_la_api_no_gasta_la_bandera(app, bd_limpia):
    cliente = _cliente_con_sesion(app, bd_limpia, "catador")
    with cliente.session_transaction() as sesion:
        sesion[CLAVE_MOSTRAR_GUIA] = True
    assert cliente.get("/api/panel").status_code == 200
    with cliente.session_transaction() as sesion:
        assert sesion.get(CLAVE_MOSTRAR_GUIA) is True


# ---------- CSP y archivos ----------


@pytest.mark.parametrize("rol", ROLES)
def test_la_csp_no_cambia_con_la_guia(app, bd_limpia, rol):
    cliente = _cliente_con_sesion(app, bd_limpia, rol)
    assert cliente.get("/panel").headers["Content-Security-Policy"] == CSP_ESPERADA


def test_el_contenido_se_sirve_como_json(cliente):
    respuesta = cliente.get("/estaticos/datos/guia.json")
    assert respuesta.status_code == 200
    assert respuesta.mimetype == "application/json"
    assert respuesta.get_json() == GUIA


@pytest.mark.parametrize(
    "archivo",
    ["plantillas/armazon.html", "estaticos/js/guia.js", "estaticos/datos/guia.json"],
)
def test_sin_estilos_ni_scripts_en_linea(archivo):
    texto = (RAIZ / archivo).read_text(encoding="utf-8")
    assert "style=" not in texto
    assert not re.search(r"\bon[a-z]+\s*=", texto)
    # El uso, no la palabra: el comentario de guia.js dice «nunca con innerHTML».
    assert not re.search(r"\.(innerHTML|outerHTML)\b|insertAdjacentHTML|document\.write", texto)
    assert not re.search(r"\beval\s*\(|new Function\s*\(", texto)
    for etiqueta in re.findall(r"<script\b[^>]*>", texto):
        assert "src=" in etiqueta, etiqueta
