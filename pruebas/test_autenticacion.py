"""Inicio de sesión, bloqueo, cambio de contraseña y cierre de sesión."""

import re
import time

import pytest

from aplicacion.utilidades.errores import MENSAJE_DEMASIADOS_INTENTOS
from pruebas.conftest import (
    CONTRASENA_PRUEBA,
    PATRON_TOKEN,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
    token_csrf,
)

MENSAJE_GENERICO = "Correo o contraseña incorrectos."
NUEVA = "otra-clave-segura-123"


def _ip(prueba, intento):
    """Una IP distinta por intento, para no chocar con el límite por IP (5 por minuto)."""
    return f"10.{prueba}.{intento // 250}.{intento % 250 + 1}"


# ---------- Iniciar sesión ----------


def test_login_correcto(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, "productor")

    respuesta = iniciar(cliente, "  Productor@Ejemplo.CO ")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"redirigir": "/panel"}
    cookie = respuesta.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert usuario["ultimo_ingreso"] is not None
    assert usuario["intentos_fallidos"] == 0

    panel = cliente.get("/panel")
    assert panel.status_code == 200
    # Saludo según la hora de Colombia («Buenos días», «Buenas tardes»…) con el primer nombre.
    assert ", Persona</h1>" in panel.get_data(as_text=True)
    assert "scrypt" not in panel.get_data(as_text=True)


def test_login_fallido_tiene_el_mismo_mensaje_exista_o_no_el_correo(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)

    contrasena_mala = iniciar(cliente, "catador@ejemplo.co", "no-es-la-clave")
    correo_inventado = iniciar(cliente, "nadie@ejemplo.co", "no-es-la-clave")

    assert contrasena_mala.status_code == correo_inventado.status_code == 401
    assert contrasena_mala.get_json() == correo_inventado.get_json()
    assert contrasena_mala.get_json()["error"] == MENSAJE_GENERICO
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["intentos_fallidos"] == 1


def test_usuario_inactivo_recibe_el_mensaje_generico(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, activo=False)

    respuesta = iniciar(cliente, "catador@ejemplo.co")

    assert respuesta.status_code == 401
    assert respuesta.get_json()["error"] == MENSAJE_GENERICO
    assert cliente.get("/panel").status_code == 302


def test_bloqueo_tras_cinco_fallos_igual_para_correo_registrado_e_inventado(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)

    respuestas = {}
    for numero, correo in enumerate(["catador@ejemplo.co", "inventado@ejemplo.co"]):
        estados = []
        for intento in range(5):
            respuesta = iniciar(cliente, correo, "clave-equivocada", ip=_ip(numero + 1, intento))
            estados.append(respuesta.status_code)
        assert estados == [401, 401, 401, 401, 429]
        respuestas[correo] = respuesta.get_json()

    registrado, inventado = respuestas.values()
    # Idénticas, y sin los segundos que faltan: no revelan cuándo se desbloquea.
    assert registrado == inventado == {"error": MENSAJE_DEMASIADOS_INTENTOS, "codigo": "demasiados_intentos"}

    # Mientras dura el bloqueo, ni la contraseña correcta entra (y desde otra IP).
    correcta = iniciar(cliente, "catador@ejemplo.co", ip="10.9.9.9")
    assert correcta.status_code == 429

    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert usuario["intentos_fallidos"] == 5
    assert usuario["bloqueado_hasta"] is not None


def test_un_ingreso_correcto_reinicia_la_cuenta_de_fallos(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    intento = 0
    for _ in range(4):
        assert iniciar(cliente, "catador@ejemplo.co", "mala-clave", ip=_ip(3, intento)).status_code == 401
        intento += 1
    assert iniciar(cliente, "catador@ejemplo.co", ip=_ip(3, intento)).status_code == 200
    for _ in range(4):
        intento += 1
        assert iniciar(cliente, "catador@ejemplo.co", "mala-clave", ip=_ip(3, intento)).status_code == 401


def test_rate_limit_por_ip_en_el_login(cliente, bd_limpia):
    estados = [
        iniciar(cliente, f"persona{numero}@ejemplo.co", "mala-clave", ip="10.50.0.1").status_code
        for numero in range(6)
    ]
    assert estados == [401] * 5 + [429]


def test_el_429_del_limite_por_ip_es_el_mismo_mensaje_sin_segundos(cliente, bd_limpia):
    for numero in range(5):
        iniciar(cliente, f"persona{numero}@ejemplo.co", "mala-clave", ip="10.51.0.1")
    respuesta = iniciar(cliente, "otra@ejemplo.co", "mala-clave", ip="10.51.0.1")
    assert respuesta.status_code == 429
    assert respuesta.get_json() == {"error": MENSAJE_DEMASIADOS_INTENTOS, "codigo": "demasiados_intentos"}
    # Retry-After lo pone flask-limiter en el límite por IP (estándar HTTP); se conserva.
    assert "Retry-After" in respuesta.headers


def test_el_mensaje_de_bloqueo_no_da_pistas():
    # Ni el correo, ni cuántos intentos quedan, ni la hora o los minutos del desbloqueo.
    assert "@" not in MENSAJE_DEMASIADOS_INTENTOS
    assert re.search(r"\d", MENSAJE_DEMASIADOS_INTENTOS) is None
    assert ":" not in MENSAJE_DEMASIADOS_INTENTOS
    assert "unos minutos" in MENSAJE_DEMASIADOS_INTENTOS


@pytest.mark.parametrize("correo", ["catador@ejemplo.co", "inventado@ejemplo.co"])
def test_intentos_durante_el_bloqueo_no_lo_alargan(cliente, bd_limpia, monkeypatch, correo):
    """El reloj se adelanta con monkeypatch (lo leen `limits` y `limites.py`), sin sleep."""
    usuario_id = crear_usuario_prueba(bd_limpia)
    estados = [iniciar(cliente, correo, "clave-equivocada", ip=_ip(7, intento)).status_code for intento in range(5)]
    assert estados == [401, 401, 401, 401, 429]
    fin_fallos = time.time()
    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})

    # Más intentos durante el bloqueo (al minuto 1, 2 y 3), incluso con la contraseña correcta: el mismo 429.
    for intento in range(3):
        monkeypatch.setattr(time, "time", lambda segundos=60 * (intento + 1): fin_fallos + segundos)
        respuesta = iniciar(cliente, correo, ip=_ip(8, intento))
        assert respuesta.status_code == 429
        assert respuesta.get_json() == {"error": MENSAJE_DEMASIADOS_INTENTOS, "codigo": "demasiados_intentos"}
    # No suman fallos ni mueven la hora de desbloqueo.
    despues = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert despues["intentos_fallidos"] == antes["intentos_fallidos"]
    assert despues["bloqueado_hasta"] == antes["bloqueado_hasta"]

    # A los 5 minutos de los fallos se desbloquea. Si los intentos del minuto 3 contaran,
    # seguiría bloqueado hasta el minuto 8.
    monkeypatch.setattr(time, "time", lambda: fin_fallos + 301)
    respuesta = iniciar(cliente, correo, ip=_ip(9, 0))
    assert respuesta.status_code == (200 if correo == "catador@ejemplo.co" else 401)


def test_retry_after_solo_va_en_el_429(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    for respuesta in (cliente.get("/iniciar-sesion"), iniciar(cliente, "catador@ejemplo.co")):
        assert respuesta.status_code == 200
        assert "X-RateLimit-Limit" in respuesta.headers
        assert "Retry-After" not in respuesta.headers


# ---------- Cambiar la contraseña ----------


def _cambiar(cliente, actual=CONTRASENA_PRUEBA, nueva=NUEVA, confirmacion=None):
    datos = {"actual": actual, "nueva": nueva, "confirmacion": nueva if confirmacion is None else confirmacion}
    return enviar(cliente, "/api/sesion/contrasena", datos)


def test_con_contrasena_temporal_el_login_lleva_a_cambiarla(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    respuesta = iniciar(cliente, "catador@ejemplo.co")
    assert respuesta.get_json() == {"redirigir": "/cambiar-contrasena"}
    pagina = cliente.get("/cambiar-contrasena")
    assert pagina.status_code == 200
    assert "Crea tu contraseña" in pagina.get_data(as_text=True)


def test_cambio_con_contrasena_actual_incorrecta(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")
    respuesta = _cambiar(cliente, actual="no-es-esta-clave")
    assert respuesta.status_code == 400
    assert "actual" in respuesta.get_json()["campos"]


def test_cambio_con_nueva_contrasena_corta(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")
    respuesta = _cambiar(cliente, nueva="corta")
    assert respuesta.status_code == 400
    assert "nueva" in respuesta.get_json()["campos"]


def test_cambio_con_confirmacion_distinta(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")
    respuesta = _cambiar(cliente, confirmacion="otra-cosa-distinta")
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"] == {"confirmacion": "Las contraseñas no coinciden."}


def test_cambio_de_contrasena_exitoso_cierra_la_sesion(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")

    respuesta = _cambiar(cliente)

    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"redirigir": "/iniciar-sesion?motivo=contrasena_cambiada"}
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert usuario["debe_cambiar_contrasena"] is False
    assert usuario["version_sesion"] == 1

    # El mismo cliente ya no tiene sesión.
    panel = cliente.get("/panel")
    assert panel.status_code == 302
    assert panel.headers["Location"].endswith("/iniciar-sesion")
    api = _cambiar(cliente, actual=NUEVA, nueva="una-tercera-clave-1")
    assert api.status_code == 401
    assert api.get_json()["codigo"] == "sin_sesion"

    # La vieja ya no entra; la nueva sí.
    assert iniciar(cliente, "catador@ejemplo.co", CONTRASENA_PRUEBA).status_code == 401
    assert iniciar(cliente, "catador@ejemplo.co", NUEVA).status_code == 200
    assert cliente.get("/panel").status_code == 200


def test_el_login_avisa_que_la_contrasena_se_cambio(cliente, bd_limpia):
    con_aviso = cliente.get("/iniciar-sesion?motivo=contrasena_cambiada").get_data(as_text=True)
    sin_aviso = cliente.get("/iniciar-sesion").get_data(as_text=True)
    aviso = '<div class="alerta alerta--ok" id="alerta-contrasena-cambiada" role="status" data-autocierre>'
    assert aviso in con_aviso
    assert "Tu contraseña se cambió. Entra con la nueva." in con_aviso
    assert aviso not in sin_aviso


def test_la_pantalla_de_cambio_tiene_campo_de_usuario_para_el_navegador(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")
    pagina = cliente.get("/cambiar-contrasena").get_data(as_text=True)
    assert 'autocomplete="username" value="catador@ejemplo.co"' in pagina
    assert "Guardar contraseña" in pagina


BOTON_VOLVER_LOGIN = (
    '<button class="btn btn--secundario btn--bloque" id="boton-volver-login" type="button"'
    ' aria-describedby="nota-volver-login">Volver al inicio de sesión</button>'
)


def test_obligado_ve_el_boton_para_volver_al_inicio_de_sesion(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")

    pagina = cliente.get("/cambiar-contrasena").get_data(as_text=True)

    assert BOTON_VOLVER_LOGIN in pagina
    assert 'id="nota-volver-login">Se cerrará tu sesión y podrás entrar con otra cuenta.</p>' in pagina
    assert '<p class="campo__error" id="error-volver-login" role="alert" hidden></p>' in pagina
    # El botón usa el cierre que ya existe: el JS de la página envía el token de la meta.
    assert PATRON_TOKEN.search(pagina)
    assert "js/paginas/cambiar_contrasena.js" in pagina
    assert "Volver al panel" not in pagina


def test_volver_al_inicio_de_sesion_cierra_la_sesion_y_no_redirige(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")
    pagina = cliente.get("/cambiar-contrasena").get_data(as_text=True)
    token = PATRON_TOKEN.search(pagina).group(1)

    respuesta = enviar(cliente, "/api/sesion/cerrar", token=token)

    assert respuesta.status_code == 204
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    # Cierra solo esta sesión: borra su documento, sin subir la versión.
    assert usuario["version_sesion"] == 0
    assert bd_limpia.sesiones.count_documents({"usuario_id": usuario_id}) == 0
    # Salir no cambia la contraseña: sigue obligada a cambiarla en el próximo ingreso.
    assert usuario["debe_cambiar_contrasena"] is True
    login = cliente.get("/iniciar-sesion")
    assert login.status_code == 200
    assert "Location" not in login.headers
    assert 'id="form-login"' in login.get_data(as_text=True)
    vuelta = cliente.get("/cambiar-contrasena")
    assert vuelta.status_code == 302
    assert vuelta.headers["Location"].endswith("/iniciar-sesion")


def test_salir_sin_token_csrf_falla_y_la_sesion_sigue(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia, debe_cambiar=True)
    iniciar(cliente, "catador@ejemplo.co")

    respuesta = cliente.post("/api/sesion/cerrar", json={})

    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    assert cliente.get("/cambiar-contrasena").status_code == 200


def test_cambio_voluntario_ofrece_volver_al_panel_sin_cerrar_sesion(cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    iniciar(cliente, "catador@ejemplo.co")

    pagina = cliente.get("/cambiar-contrasena").get_data(as_text=True)

    assert '<a class="btn btn--secundario btn--bloque" href="/panel">Volver al panel</a>' in pagina
    assert "boton-volver-login" not in pagina
    assert cliente.get("/panel").status_code == 200


def test_cambiar_la_contrasena_cierra_todas_las_sesiones(app, cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    otro = nuevo_cliente(app, ip="10.61.0.1")
    iniciar(cliente, "catador@ejemplo.co")
    iniciar(otro, "catador@ejemplo.co")
    assert otro.get("/panel").status_code == 200

    assert _cambiar(cliente).status_code == 200

    # Quien cambió la contraseña: su sesión se borró.
    propio = cliente.get("/panel")
    assert propio.status_code == 302
    assert propio.headers["Location"].endswith("/iniciar-sesion")
    # La otra sesión: su cookie sigue ahí, pero la versión ya no coincide y su documento se borró.
    ajeno = otro.get("/panel")
    assert ajeno.status_code == 302
    assert "motivo=expirada" in ajeno.headers["Location"]


# ---------- Cerrar sesión ----------


def test_cerrar_sesion(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    iniciar(cliente, "catador@ejemplo.co")

    respuesta = enviar(cliente, "/api/sesion/cerrar")

    assert respuesta.status_code == 204
    # Solo esta sesión (flujos.md, caso 12): se borra su documento y la versión no sube.
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"] == 0
    assert bd_limpia.sesiones.count_documents({"usuario_id": usuario_id}) == 0
    panel = cliente.get("/panel")
    assert panel.status_code == 302
    assert panel.headers["Location"].endswith("/iniciar-sesion")


def test_una_cookie_copiada_antes_de_cerrar_sesion_ya_no_sirve(app, cliente, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    iniciar(cliente, "catador@ejemplo.co")
    copia = cliente.get_cookie("session").value

    def cliente_con_la_copia():
        intruso = nuevo_cliente(app, ip="10.62.0.1")
        intruso.set_cookie("session", copia)
        return intruso

    assert cliente_con_la_copia().get("/panel").status_code == 200

    assert enviar(cliente, "/api/sesion/cerrar").status_code == 204

    # La copia lleva el mismo `sesion_id`, cuyo documento ya no existe.
    pagina = cliente_con_la_copia().get("/panel")
    assert pagina.status_code == 302
    assert "motivo=expirada" in pagina.headers["Location"]

    intruso = cliente_con_la_copia()
    api = enviar(intruso, "/api/sesion/contrasena", {"actual": "x", "nueva": NUEVA, "confirmacion": NUEVA},
                 token=token_csrf(intruso))
    assert api.status_code == 401
    assert api.get_json()["codigo"] == "sesion_expirada"
