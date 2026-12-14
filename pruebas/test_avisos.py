"""Avisos que desaparecen solos y dirección limpia (CLAUDE.md, «Diseño»; flujos.md, «Convenciones»).

Solo los avisos informativos o de éxito llevan `data-autocierre`; los errores, las
advertencias que piden una acción y los elementos fijos no. El comportamiento en el
navegador (difuminado, pausa, reduced motion) se prueba a mano.
"""

import re

import pytest

from pruebas.conftest import RAIZ, crear_usuario_prueba, iniciar

PLANTILLAS = RAIZ / "aplicacion" / "plantillas"
JS = RAIZ / "aplicacion" / "estaticos" / "js"
CSS = RAIZ / "aplicacion" / "estaticos" / "css" / "bitacora.css"

# Etiqueta de apertura de cada elemento con data-autocierre en un HTML.
PATRON_AUTOCIERRE = re.compile(r"<[a-z]+\b[^>]*\bdata-autocierre\b[^>]*>")


def _etiqueta(html, id_):
    coincidencia = re.search(rf'<[a-z]+\b[^>]*\bid="{id_}"[^>]*>', html)
    assert coincidencia, f"no está #{id_}"
    return coincidencia.group(0)


def _comprobar_solo_informativos(html):
    """Todo aviso con autocierre es de estado (role=status) y nunca de error."""
    etiquetas = PATRON_AUTOCIERRE.findall(html)
    for etiqueta in etiquetas:
        assert "alerta--error" not in etiqueta, etiqueta
        assert 'role="alert"' not in etiqueta, etiqueta
        assert 'role="status"' in etiqueta, etiqueta
        assert "alerta--ok" in etiqueta or "alerta--espera" in etiqueta, etiqueta
    return etiquetas


# ---------- Inicio de sesión ----------

@pytest.mark.parametrize("motivo,id_", [("expirada", "alerta-expirada"), ("contrasena_cambiada", "alerta-contrasena-cambiada")])
def test_el_aviso_del_motivo_se_cierra_solo(cliente, motivo, id_):
    html = cliente.get(f"/iniciar-sesion?motivo={motivo}").get_data(as_text=True)
    etiqueta = _etiqueta(html, id_)
    assert "data-autocierre" in etiqueta
    assert " hidden" not in etiqueta  # El servidor lo dibuja visible.
    assert 'role="status"' in etiqueta


def test_los_errores_del_inicio_de_sesion_no_se_cierran_solos(cliente):
    html = cliente.get("/iniciar-sesion?motivo=expirada").get_data(as_text=True)
    for id_ in ("alerta-error", "alerta-espera"):
        assert "data-autocierre" not in _etiqueta(html, id_)
    assert len(_comprobar_solo_informativos(html)) == 2


def test_el_aviso_de_la_demo_no_se_cierra_solo(app, cliente):
    app.config["DEMO_HABILITADA"] = True
    html = cliente.get("/iniciar-sesion").get_data(as_text=True)
    assert "data-autocierre" not in _etiqueta(html, "alerta-demo")


# ---------- Pantallas con armazón ----------

@pytest.mark.parametrize(
    "rol,ruta,ids",
    [
        ("administrador", "/productores", ["aviso-lista"]),
        ("administrador", "/usuarios", ["aviso-lista"]),
        ("administrador", "/lotes", ["alerta-ok"]),
        ("productor", "/lotes", ["alerta-ok"]),
        ("catador", "/catas/pendientes", ["alerta-ok"]),
        ("catador", "/catas/realizadas", ["alerta-ok"]),
        ("catador", "/perfil", ["alerta-ok", "alerta-sesiones-ok"]),
    ],
)
def test_solo_los_avisos_de_exito_se_cierran_solos(cliente, bd_limpia, rol, ruta, ids):
    crear_usuario_prueba(bd_limpia, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 200
    html = respuesta.get_data(as_text=True)
    etiquetas = _comprobar_solo_informativos(html)
    assert len(etiquetas) == len(ids)
    for id_ in ids:
        assert "data-autocierre" in _etiqueta(html, id_)
    # Los errores de la misma pantalla y la franja o avisos fijos no.
    for id_ in ("alerta-lista", "alerta-form"):
        if f'id="{id_}"' in html:
            assert "data-autocierre" not in _etiqueta(html, id_)


@pytest.mark.parametrize("rol", ["administrador", "productor", "catador"])
def test_el_panel_no_tiene_avisos_que_se_cierren_solos(cliente, bd_limpia, rol):
    crear_usuario_prueba(bd_limpia, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    html = cliente.get("/panel").get_data(as_text=True)
    # «N lotes esperan cata» y el error del panel se quedan.
    assert PATRON_AUTOCIERRE.findall(html) == []


def test_ninguna_plantilla_marca_un_error_o_un_elemento_fijo():
    # El macro de _macros.html se revisa por sus usos en la prueba siguiente.
    for archivo in PLANTILLAS.glob("*.html"):
        texto = archivo.read_text(encoding="utf-8")
        for etiqueta in [] if archivo.name == "_macros.html" else PATRON_AUTOCIERRE.findall(texto):
            assert "alerta--error" not in etiqueta, f"{archivo.name}: {etiqueta}"
            assert 'role="alert"' not in etiqueta, f"{archivo.name}: {etiqueta}"
        for fijo in ("franja-demo", 'id="aviso-esperan"', 'id="alerta-espera"', 'id="aviso-completar"', 'id="aviso-demo"'):
            for linea in texto.splitlines():
                if fijo in linea:
                    assert "data-autocierre" not in linea, f"{archivo.name}: {linea.strip()}"


def test_el_macro_solo_pone_el_atributo_si_se_pide():
    macros = (PLANTILLAS / "_macros.html").read_text(encoding="utf-8")
    assert 'autocierre=false' in macros
    assert "{% if autocierre %} data-autocierre{% endif %}" in macros
    usos = re.findall(r"\{\{ alerta\([^)]*\) \}\}", "".join(p.read_text(encoding="utf-8") for p in PLANTILLAS.glob("*.html")))
    for uso in usos:
        if "autocierre=true" in uso:
            assert '"alerta--ok"' in uso, uso


# ---------- Módulo común y CSS ----------

def test_la_base_carga_el_modulo_de_autocierre(cliente):
    html = cliente.get("/iniciar-sesion").get_data(as_text=True)
    assert '<script type="module" src="/estaticos/js/autocierre.js"></script>' in html


def test_el_css_difumina_y_respeta_reduced_motion():
    css = CSS.read_text(encoding="utf-8")
    assert ".alerta[data-autocierre] { transition: opacity" in css
    assert ".alerta--difuminando { opacity: 0; }" in css
    bloque = css.split("@media (prefers-reduced-motion: reduce)", 1)[1].split("}", 1)[0]
    assert ".alerta[data-autocierre]" in bloque and "transition: none" in bloque


def test_el_modulo_usa_diez_segundos_y_pausa():
    texto = (JS / "autocierre.js").read_text(encoding="utf-8")
    assert "ESPERA_MS = 10000" in texto
    for evento in ("mouseenter", "mouseleave", "focusin", "focusout"):
        assert f'"{evento}"' in texto
    assert "prefers-reduced-motion: reduce" in texto
    assert "MutationObserver" in texto
    # No toca la accesibilidad que ya tiene cada aviso.
    assert "setAttribute" not in texto and "removeAttribute" not in texto


# ---------- Dirección limpia ----------

@pytest.mark.parametrize(
    "archivo,parametro",
    [
        ("paginas/iniciar_sesion.js", "motivo"),
        ("paginas/lotes.js", "eliminado"),
        ("paginas/catas_pendientes.js", "aviso"),
        ("paginas/catas_realizadas.js", "catado"),
    ],
)
def test_las_paginas_quitan_el_parametro_del_aviso(archivo, parametro):
    texto = (JS / archivo).read_text(encoding="utf-8")
    assert f'quitarDeLaDireccion("{parametro}")' in texto
    # Ya no borran toda la consulta (perdería los demás parámetros).
    assert "replaceState(null, \"\", window.location.pathname)" not in texto


def test_quitar_de_la_direccion_conserva_los_demas_parametros():
    texto = (JS / "dom.js").read_text(encoding="utf-8")
    funcion = texto.split("export function quitarDeLaDireccion", 1)[1].split("\n}\n", 1)[0]
    assert "parametros.delete(nombre)" in funcion
    assert "replaceState(" in funcion and "hash" in funcion
    assert "location.reload" not in funcion and "location.href =" not in funcion


# ---------- CSP ----------

@pytest.mark.parametrize(
    "archivo",
    [
        JS / "autocierre.js",
        JS / "dom.js",
        JS / "paginas" / "iniciar_sesion.js",
        JS / "paginas" / "lotes.js",
        JS / "paginas" / "catas_pendientes.js",
        JS / "paginas" / "catas_realizadas.js",
        PLANTILLAS / "_macros.html",
        PLANTILLAS / "base.html",
        PLANTILLAS / "iniciar_sesion.html",
    ],
)
def test_los_archivos_respetan_la_csp(archivo):
    texto = archivo.read_text(encoding="utf-8")
    assert "style=" not in texto
    assert not re.search(r"\.style\.", texto)
    assert not re.search(r"\bon[a-z]+\s*=\s*[\"']", texto)
    # El uso, no la palabra: dom.js dice «sin innerHTML» en su comentario.
    assert not re.search(r"\.(innerHTML|outerHTML)\b|insertAdjacentHTML|document\.write", texto)
    assert not re.search(r"\beval\s*\(|new Function\s*\(", texto)
    for etiqueta in re.findall(r"<script\b[^>]*>", texto):
        assert "src=" in etiqueta, etiqueta
