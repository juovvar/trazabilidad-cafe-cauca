"""CSRF, cabeceras, límites de tamaño, errores genéricos y configuración."""

import pytest

from aplicacion import crear_app
from aplicacion.configuracion import ErrorConfiguracion, cargar_configuracion
from aplicacion.seguridad.cabeceras import politica_csp
from pruebas.conftest import NOMBRE_BD_PRUEBAS, token_csrf

CSP_ESPERADA = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)


# ---------- CSRF ----------


def test_post_sin_token_csrf_se_rechaza(cliente):
    respuesta = cliente.post("/api/sesion/iniciar", json={"correo": "a@ejemplo.co", "contrasena": "x"})
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"


def test_post_con_token_csrf_falso_se_rechaza(cliente):
    cliente.get("/iniciar-sesion")
    respuesta = cliente.post(
        "/api/sesion/iniciar",
        json={"correo": "a@ejemplo.co", "contrasena": "x"},
        headers={"X-CSRFToken": "token-inventado"},
    )
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"


# ---------- Cabeceras ----------


@pytest.mark.parametrize("ruta", ["/iniciar-sesion", "/no-existe", "/api/no-existe"])
def test_cabeceras_de_seguridad(cliente, ruta):
    cabeceras = cliente.get(ruta).headers
    assert cabeceras["Content-Security-Policy"] == CSP_ESPERADA
    assert cabeceras["X-Content-Type-Options"] == "nosniff"
    assert cabeceras["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert cabeceras["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    assert cabeceras["Cross-Origin-Opener-Policy"] == "same-origin"
    assert cabeceras["Cache-Control"] == "no-store"
    # HSTS solo en producción.
    assert "Strict-Transport-Security" not in cabeceras


def test_archivos_estaticos_con_su_tipo(cliente):
    js = cliente.get("/estaticos/js/api.js")
    assert js.status_code == 200
    assert js.mimetype == "text/javascript"
    # La política de caché de los estáticos está en test_cache_estaticos.py.
    assert js.headers.get("Cache-Control") == "no-cache"
    assert cliente.get("/estaticos/css/bitacora.css").mimetype == "text/css"


def test_en_produccion_hay_hsts_y_upgrade_insecure_requests():
    app = crear_app(
        {"NOMBRE_BD": NOMBRE_BD_PRUEBAS, "ENTORNO": "produccion", "SECRET_KEY": "x" * 64, "TESTING": True}
    )
    cabeceras = app.test_client().get("/no-existe").headers
    assert cabeceras["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"
    assert cabeceras["Content-Security-Policy"].endswith("; upgrade-insecure-requests")
    app.extensions["mongo"].close()


def test_politica_csp_por_entorno():
    assert politica_csp(False) == CSP_ESPERADA
    assert politica_csp(True) == CSP_ESPERADA + "; upgrade-insecure-requests"


# ---------- Tamaño y errores genéricos ----------


def test_cuerpo_de_mas_de_100_kb_se_rechaza(cliente):
    token = token_csrf(cliente)
    respuesta = cliente.post(
        "/api/sesion/iniciar",
        data=b'{"correo": "' + b"a" * (101 * 1024) + b'"}',
        content_type="application/json",
        headers={"X-CSRFToken": token},
    )
    assert respuesta.status_code == 413
    assert "error" in respuesta.get_json()


def test_404_de_la_api_en_json(cliente):
    respuesta = cliente.get("/api/no-existe")
    assert respuesta.status_code == 404
    assert respuesta.get_json() == {"error": "No se encontró lo que buscas."}


def test_404_de_pagina_en_html(cliente):
    respuesta = cliente.get("/no-existe")
    assert respuesta.status_code == 404
    texto = respuesta.get_data(as_text=True)
    assert "Esta página no existe" in texto
    assert "Puede que el enlace esté mal escrito o que el lote ya no esté registrado." in texto
    assert "Iniciar sesión" in texto


def test_405_generico(cliente):
    respuesta = cliente.get("/api/sesion/iniciar")
    assert respuesta.status_code == 405
    assert respuesta.get_json() == {"error": "Esta acción no está disponible aquí."}


def test_error_inesperado_responde_500_sin_detalles(app, bd_limpia):
    @app.get("/api/pruebas/falla")
    def falla():
        raise RuntimeError("detalle interno que no debe salir")

    respuesta = app.test_client().get("/api/pruebas/falla")
    assert respuesta.status_code == 500
    assert "detalle interno" not in respuesta.get_data(as_text=True)
    assert respuesta.get_json()["error"].startswith("Tuvimos un problema")


# ---------- Configuración ----------

BASE = {"MONGODB_URI": "mongodb://uri-de-prueba-secreta", "NOMBRE_BD": "bd", "ENTORNO": "desarrollo"}


def test_configuracion_de_produccion():
    config = cargar_configuracion({**BASE, "ENTORNO": "produccion", "SECRET_KEY": "s" * 64})
    assert config["SESSION_COOKIE_SECURE"] is True
    assert config["SESSION_COOKIE_HTTPONLY"] is True
    assert config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert config["PERMANENT_SESSION_LIFETIME"].total_seconds() == 8 * 3600
    assert config["DEBUG"] is False
    assert config["MAX_CONTENT_LENGTH"] == 100 * 1024


def test_en_desarrollo_la_cookie_no_exige_https():
    assert cargar_configuracion({**BASE, "SECRET_KEY": "s"})["SESSION_COOKIE_SECURE"] is False


def test_falta_una_variable_dice_cual_sin_mostrar_valores(monkeypatch):
    # Vacía en el entorno: load_dotenv no la sobrescribe con la del .env.
    monkeypatch.setenv("SECRET_KEY", "")
    monkeypatch.setenv("MONGODB_URI", BASE["MONGODB_URI"])
    with pytest.raises(ErrorConfiguracion) as error:
        cargar_configuracion({"NOMBRE_BD": "bd", "ENTORNO": "desarrollo"})
    mensaje = str(error.value)
    assert "SECRET_KEY" in mensaje
    assert "uri-de-prueba-secreta" not in mensaje


def test_entorno_invalido():
    with pytest.raises(ErrorConfiguracion, match="ENTORNO"):
        cargar_configuracion({**BASE, "ENTORNO": "pruebas", "SECRET_KEY": "s"})


def test_secret_key_corta_en_produccion():
    with pytest.raises(ErrorConfiguracion, match="SECRET_KEY"):
        cargar_configuracion({**BASE, "ENTORNO": "produccion", "SECRET_KEY": "corta"})


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [(None, False), ("", False), ("false", False), ("0", False), ("true", True), ("TRUE", True), (" 1 ", True)],
)
def test_demo_habilitada_es_falsa_por_defecto(monkeypatch, valor, esperado):
    monkeypatch.setenv("DEMO_HABILITADA", "")
    sobrescribir = {**BASE, "SECRET_KEY": "s"}
    if valor is not None:
        sobrescribir["DEMO_HABILITADA"] = valor
    assert cargar_configuracion(sobrescribir)["DEMO_HABILITADA"] is esperado


def test_demo_habilitada_invalida():
    with pytest.raises(ErrorConfiguracion, match="DEMO_HABILITADA debe ser true o false") as error:
        cargar_configuracion({**BASE, "SECRET_KEY": "s", "DEMO_HABILITADA": "quizas-secreto"})
    assert "quizas-secreto" not in str(error.value)
