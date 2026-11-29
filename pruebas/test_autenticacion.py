"""Inicio de sesión, bloqueo, cambio de contraseña y cierre de sesión."""

from pruebas.conftest import (
    CONTRASENA_PRUEBA,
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
    assert registrado.keys() == inventado.keys()
    assert registrado["error"] == inventado["error"]
    assert registrado["codigo"] == inventado["codigo"] == "demasiados_intentos"
    assert 0 < registrado["segundos"] <= 300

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


def test_el_429_del_limite_por_ip_trae_los_segundos(cliente, bd_limpia):
    for numero in range(5):
        iniciar(cliente, f"persona{numero}@ejemplo.co", "mala-clave", ip="10.51.0.1")
    respuesta = iniciar(cliente, "otra@ejemplo.co", "mala-clave", ip="10.51.0.1")
    assert respuesta.status_code == 429
    assert 0 < respuesta.get_json()["segundos"] <= 60
    assert "Retry-After" in respuesta.headers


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
    # La otra sesión: su cookie sigue ahí, pero la versión ya no coincide.
    ajeno = otro.get("/panel")
    assert ajeno.status_code == 302
    assert "motivo=expirada" in ajeno.headers["Location"]


# ---------- Cerrar sesión ----------


def test_cerrar_sesion(cliente, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    iniciar(cliente, "catador@ejemplo.co")

    respuesta = enviar(cliente, "/api/sesion/cerrar")

    assert respuesta.status_code == 204
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"] == 1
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

    pagina = cliente_con_la_copia().get("/panel")
    assert pagina.status_code == 302
    assert "motivo=expirada" in pagina.headers["Location"]

    intruso = cliente_con_la_copia()
    api = enviar(intruso, "/api/sesion/contrasena", {"actual": "x", "nueva": NUEVA, "confirmacion": NUEVA},
                 token=token_csrf(intruso))
    assert api.status_code == 401
    assert api.get_json()["codigo"] == "sesion_expirada"
