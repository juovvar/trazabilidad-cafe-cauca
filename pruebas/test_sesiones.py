"""Sesiones activas (modelo de datos, sección 2.8; flujos.md, caso 12).

Cada inicio de sesión de una cuenta normal crea un documento en `sesiones`, y la
cookie guarda su id. Sin el documento (cerrado, vencido o de otra versión) la
sesión no vale. Las cuentas demo no registran sesiones.
"""

import itertools
from datetime import timedelta

import pytest
from bson import ObjectId
from pymongo.errors import WriteError

from aplicacion.configuracion import DURACION_SESION, INTERVALO_ACTIVIDAD_SESION
from aplicacion.esquemas.sesion import LONGITUD_MAXIMA_NAVEGADOR
from aplicacion.servicios import sesiones
from aplicacion.servicios.sesiones import NAVEGADOR_DESCONOCIDO, REGLAS_NAVEGADOR, REGLAS_SISTEMA
from aplicacion.servicios.usuarios import crear_usuario
from pruebas.conftest import CONTRASENA_PRUEBA, crear_usuario_prueba, enviar, iniciar, nuevo_cliente

NUEVA = "otra-clave-segura-123"
CORREO_DEMO = "catador.demo@bitacora.example"
CHROME_WINDOWS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

# Cada cliente sale con su propia IP: ningún límite por IP se cruza en las pruebas.
_ips = (f"10.88.{n // 250}.{n % 250 + 1}" for n in itertools.count())


def _entrar(app, correo, contrasena=CONTRASENA_PRUEBA, user_agent=None):
    cliente = nuevo_cliente(app, ip=next(_ips))
    if user_agent:
        cliente.environ_base["HTTP_USER_AGENT"] = user_agent
    assert iniciar(cliente, correo, contrasena).status_code == 200
    return cliente


def _sesion_id(cliente):
    with cliente.session_transaction() as sesion:
        return sesion.get("sesion_id")


def _documentos(bd, usuario_id):
    return list(bd.sesiones.find({"usuario_id": usuario_id}))


def _vale(cliente):
    return cliente.get("/api/panel").status_code == 200


def _expirada(cliente):
    respuesta = cliente.get("/api/panel")
    return respuesta.status_code == 401 and respuesta.get_json()["codigo"] == "sesion_expirada"


def _crear_catador_demo(bd):
    return crear_usuario(
        bd, nombre="Catadora demo", correo=CORREO_DEMO, contrasena=CONTRASENA_PRUEBA,
        rol="catador", debe_cambiar=False, es_demo=True,
    )


# ---------- Registro al entrar ----------


def test_entrar_registra_la_sesion(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co", user_agent=CHROME_WINDOWS)

    documentos = _documentos(bd_limpia, usuario_id)
    assert len(documentos) == 1
    documento = documentos[0]
    assert str(documento["_id"]) == _sesion_id(cliente)
    assert documento["navegador"] == "Chrome en Windows"
    assert documento["version_sesion"] == 0
    assert documento["inicio"] == documento["ultima_actividad"]
    # No guarda la IP ni el User-Agent.
    assert set(documento) == {"_id", "usuario_id", "version_sesion", "inicio", "ultima_actividad", "navegador"}
    assert _vale(cliente)


def test_cada_ingreso_es_una_sesion_distinta(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    a = _entrar(app, "catador@ejemplo.co")
    b = _entrar(app, "catador@ejemplo.co")
    assert len(_documentos(bd_limpia, usuario_id)) == 2
    assert _sesion_id(a) != _sesion_id(b)
    assert _vale(a) and _vale(b)


def test_la_demo_no_registra_sesiones(app, bd_limpia):
    _crear_catador_demo(bd_limpia)
    cliente = _entrar(app, CORREO_DEMO)
    assert bd_limpia.sesiones.count_documents({}) == 0
    assert _sesion_id(cliente) is None
    # Y su sesión vale sin documento.
    assert _vale(cliente)


# ---------- Validación de cada petición ----------


def test_una_cookie_cuyo_documento_se_borro_se_rechaza(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    bd_limpia.sesiones.delete_many({"usuario_id": usuario_id})

    assert _expirada(cliente)
    pagina = _entrar(app, "catador@ejemplo.co")
    bd_limpia.sesiones.delete_many({"usuario_id": usuario_id})
    respuesta = pagina.get("/panel")
    assert respuesta.status_code == 302
    assert "motivo=expirada" in respuesta.headers["Location"]


def test_una_cookie_sin_identificador_se_rechaza(app, bd_limpia):
    # Una cookie de antes de la colección `sesiones`: obliga a entrar de nuevo una vez.
    crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    with cliente.session_transaction() as sesion:
        del sesion["sesion_id"]
    assert _expirada(cliente)


def test_un_identificador_mal_formado_se_rechaza(app, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    with cliente.session_transaction() as sesion:
        sesion["sesion_id"] = "no-es-un-id"
    assert _expirada(cliente)


def test_la_sesion_de_otro_usuario_no_sirve(app, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador")
    crear_usuario_prueba(bd_limpia, "administrador")
    catador = _entrar(app, "catador@ejemplo.co")
    admin = _entrar(app, "administrador@ejemplo.co")
    with catador.session_transaction() as sesion:
        sesion["sesion_id"] = _sesion_id(admin)
    assert _expirada(catador)


def test_un_documento_vencido_no_vale_aunque_el_ttl_no_lo_haya_borrado(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    vencido = sesiones.ahora_real() - DURACION_SESION - timedelta(minutes=1)
    bd_limpia.sesiones.update_many({"usuario_id": usuario_id}, {"$set": {"inicio": vencido}})
    assert _expirada(cliente)


def test_un_documento_de_otra_version_no_vale(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    bd_limpia.sesiones.update_many({"usuario_id": usuario_id}, {"$set": {"version_sesion": 7}})
    assert _expirada(cliente)


def test_ultima_actividad_respeta_el_intervalo(app, bd_limpia, monkeypatch):
    usuario_id = crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    entrada = sesiones.ahora_real()
    bd_limpia.sesiones.update_many({"usuario_id": usuario_id}, {"$set": {"ultima_actividad": entrada}})

    def actividad():
        return _documentos(bd_limpia, usuario_id)[0]["ultima_actividad"]

    antes = actividad()
    monkeypatch.setattr(sesiones, "ahora_real", lambda: entrada + INTERVALO_ACTIVIDAD_SESION - timedelta(seconds=30))
    assert _vale(cliente)
    assert actividad() == antes

    despues = entrada + INTERVALO_ACTIVIDAD_SESION + timedelta(seconds=30)
    monkeypatch.setattr(sesiones, "ahora_real", lambda: despues)
    assert _vale(cliente)
    nueva = actividad()
    assert nueva > antes
    # Mongo guarda milisegundos, sin zona en el cliente de pruebas.
    assert abs((nueva - despues.replace(tzinfo=None)).total_seconds()) < 0.01
    # Otra petición en el mismo momento no vuelve a escribir.
    assert _vale(cliente)
    assert actividad() == nueva


# ---------- Perfil: listar y cerrar ----------


def test_listar_marca_la_actual_primero(app, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    otro = _entrar(app, "catador@ejemplo.co", user_agent=CHROME_WINDOWS)
    cliente = _entrar(app, "catador@ejemplo.co")

    respuesta = cliente.get("/api/perfil/sesiones")

    assert respuesta.status_code == 200
    lista = respuesta.get_json()["sesiones"]
    assert len(lista) == 2
    assert lista[0]["actual"] is True and lista[0]["id"] == _sesion_id(cliente)
    assert lista[1]["actual"] is False and lista[1]["id"] == _sesion_id(otro)
    assert lista[1]["navegador"] == "Chrome en Windows"
    assert set(lista[0]) == {"id", "inicio", "ultima_actividad", "navegador", "actual"}


def test_listar_no_muestra_sesiones_ajenas_ni_vencidas(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    crear_usuario_prueba(bd_limpia, "administrador")
    _entrar(app, "administrador@ejemplo.co")
    _entrar(app, "catador@ejemplo.co")
    cliente = _entrar(app, "catador@ejemplo.co")
    vencido = sesiones.ahora_real() - DURACION_SESION - timedelta(minutes=1)
    bd_limpia.sesiones.update_one(
        {"usuario_id": usuario_id, "_id": {"$ne": ObjectId(_sesion_id(cliente))}}, {"$set": {"inicio": vencido}}
    )

    lista = cliente.get("/api/perfil/sesiones").get_json()["sesiones"]
    assert [sesion["id"] for sesion in lista] == [_sesion_id(cliente)]


def test_cerrar_otra_sesion_propia(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    otro = _entrar(app, "catador@ejemplo.co")
    cliente = _entrar(app, "catador@ejemplo.co")

    respuesta = enviar(cliente, f"/api/perfil/sesiones/{_sesion_id(otro)}", metodo="DELETE")

    assert respuesta.status_code == 204
    assert _expirada(otro)
    assert _vale(cliente)
    assert [str(d["_id"]) for d in _documentos(bd_limpia, usuario_id)] == [_sesion_id(cliente)]


def test_cerrar_una_sesion_ajena_o_inexistente_responde_404_igual(app, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    crear_usuario_prueba(bd_limpia, "administrador")
    ajeno = _entrar(app, "administrador@ejemplo.co")
    cliente = _entrar(app, "catador@ejemplo.co")

    de_otro = enviar(cliente, f"/api/perfil/sesiones/{_sesion_id(ajeno)}", metodo="DELETE")
    inexistente = enviar(cliente, f"/api/perfil/sesiones/{ObjectId()}", metodo="DELETE")

    assert de_otro.status_code == inexistente.status_code == 404
    assert de_otro.get_json() == inexistente.get_json()
    # La del administrador sigue abierta.
    assert _vale(ajeno)


def test_la_sesion_actual_no_se_cierra_desde_la_lista(app, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    respuesta = enviar(cliente, f"/api/perfil/sesiones/{_sesion_id(cliente)}", metodo="DELETE")
    assert respuesta.status_code == 409
    assert respuesta.get_json()["codigo"] == "sesion_actual"
    assert _vale(cliente)


def test_un_identificador_invalido_responde_400(app, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    cliente = _entrar(app, "catador@ejemplo.co")
    assert enviar(cliente, "/api/perfil/sesiones/xyz", metodo="DELETE").status_code == 400


def test_cerrar_sin_token_csrf_falla(app, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    otro = _entrar(app, "catador@ejemplo.co")
    cliente = _entrar(app, "catador@ejemplo.co")
    assert cliente.delete(f"/api/perfil/sesiones/{_sesion_id(otro)}").status_code == 400
    assert cliente.post("/api/perfil/sesiones/cerrar-demas", json={}).status_code == 400
    assert _vale(otro)


def test_cerrar_las_demas_deja_viva_la_actual(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    crear_usuario_prueba(bd_limpia, "administrador")
    otros = [_entrar(app, "catador@ejemplo.co") for _ in range(2)]
    ajeno = _entrar(app, "administrador@ejemplo.co")
    cliente = _entrar(app, "catador@ejemplo.co")

    respuesta = enviar(cliente, "/api/perfil/sesiones/cerrar-demas")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"cerradas": 2}
    assert _vale(cliente)
    assert all(_expirada(otro) for otro in otros)
    assert _vale(ajeno)
    # Sin subir version_sesion.
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"] == 0
    assert len(_documentos(bd_limpia, usuario_id)) == 1


def test_sin_sesion_responde_401(cliente, bd_limpia):
    assert cliente.get("/api/perfil/sesiones").status_code == 401


# ---------- Lo que cierra todas las sesiones ----------


def test_cerrar_sesion_borra_solo_la_actual(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    otro = _entrar(app, "catador@ejemplo.co")
    cliente = _entrar(app, "catador@ejemplo.co")
    actual = _sesion_id(cliente)

    assert enviar(cliente, "/api/sesion/cerrar").status_code == 204

    restantes = [str(d["_id"]) for d in _documentos(bd_limpia, usuario_id)]
    assert restantes == [_sesion_id(otro)]
    assert actual not in restantes
    assert _vale(otro)
    assert bd_limpia.usuarios.find_one({"_id": usuario_id})["version_sesion"] == 0


@pytest.mark.parametrize("temporal", [True, False], ids=["temporal", "voluntario"])
def test_cambiar_la_contrasena_borra_todas_y_no_abre_otra(app, bd_limpia, temporal):
    usuario_id = crear_usuario_prueba(bd_limpia, debe_cambiar=temporal)
    otro = _entrar(app, "catador@ejemplo.co")
    cliente = _entrar(app, "catador@ejemplo.co")

    respuesta = enviar(cliente, "/api/sesion/contrasena", {"actual": CONTRASENA_PRUEBA, "nueva": NUEVA, "confirmacion": NUEVA})

    # El mismo comportamiento de antes: redirige al inicio de sesión, sin sesión nueva.
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"redirigir": "/iniciar-sesion?motivo=contrasena_cambiada"}
    assert _documentos(bd_limpia, usuario_id) == []
    assert _sesion_id(cliente) is None
    assert cliente.get("/api/panel").status_code == 401
    assert _expirada(otro)

    nuevo = _entrar(app, "catador@ejemplo.co", NUEVA)
    documentos = _documentos(bd_limpia, usuario_id)
    assert len(documentos) == 1
    assert str(documentos[0]["_id"]) == _sesion_id(nuevo)
    assert documentos[0]["version_sesion"] == 1
    assert _vale(nuevo)


def test_el_administrador_cambia_su_propio_correo(app, bd_limpia):
    admin_id = crear_usuario_prueba(bd_limpia, "administrador")
    otro = _entrar(app, "administrador@ejemplo.co")
    cliente = _entrar(app, "administrador@ejemplo.co")

    datos = {"nombre": "Persona administrador", "correo": "admin.nuevo@ejemplo.co"}
    respuesta = enviar(cliente, f"/api/usuarios/{admin_id}", datos, metodo="PUT")

    # Igual que antes: redirige al inicio de sesión y no abre una sesión nueva.
    assert respuesta.status_code == 200
    assert respuesta.get_json()["redirigir"] == "/iniciar-sesion?motivo=expirada"
    assert _documentos(bd_limpia, admin_id) == []
    assert _sesion_id(cliente) is None
    assert cliente.get("/api/panel").status_code == 401
    assert _expirada(otro)

    nuevo = _entrar(app, "admin.nuevo@ejemplo.co")
    documentos = _documentos(bd_limpia, admin_id)
    assert len(documentos) == 1
    assert str(documentos[0]["_id"]) == _sesion_id(nuevo)


def test_el_administrador_cambia_el_correo_de_otro(app, bd_limpia):
    crear_usuario_prueba(bd_limpia, "administrador")
    catador_id = crear_usuario_prueba(bd_limpia)
    admin = _entrar(app, "administrador@ejemplo.co")
    catador = _entrar(app, "catador@ejemplo.co")

    datos = {"nombre": "Persona catador", "correo": "catador.nuevo@ejemplo.co"}
    assert enviar(admin, f"/api/usuarios/{catador_id}", datos, metodo="PUT").status_code == 200

    assert _documentos(bd_limpia, catador_id) == []
    assert _expirada(catador)
    assert _vale(admin)


def test_restablecer_la_contrasena_borra_sus_sesiones(app, bd_limpia):
    crear_usuario_prueba(bd_limpia, "administrador")
    catador_id = crear_usuario_prueba(bd_limpia)
    admin = _entrar(app, "administrador@ejemplo.co")
    catador = _entrar(app, "catador@ejemplo.co")

    assert enviar(admin, f"/api/usuarios/{catador_id}/restablecer-contrasena").status_code == 200

    assert _documentos(bd_limpia, catador_id) == []
    assert _expirada(catador)


def test_desactivar_el_usuario_borra_sus_sesiones(app, bd_limpia):
    crear_usuario_prueba(bd_limpia, "administrador")
    catador_id = crear_usuario_prueba(bd_limpia)
    admin = _entrar(app, "administrador@ejemplo.co")
    catadores = [_entrar(app, "catador@ejemplo.co") for _ in range(2)]

    assert enviar(admin, f"/api/usuarios/{catador_id}/desactivar").status_code == 200

    assert _documentos(bd_limpia, catador_id) == []
    assert all(_expirada(c) for c in catadores)
    assert len(_documentos(bd_limpia, bd_limpia.usuarios.find_one({"rol": "administrador"})["_id"])) == 1


def test_desactivar_el_productor_borra_las_sesiones_de_su_cuenta(app, bd_limpia):
    crear_usuario_prueba(bd_limpia, "administrador")
    productor_usuario_id = crear_usuario_prueba(bd_limpia, "productor")
    productor_id = bd_limpia.usuarios.find_one({"_id": productor_usuario_id})["productor_id"]
    admin = _entrar(app, "administrador@ejemplo.co")
    productor = _entrar(app, "productor@ejemplo.co")

    assert enviar(admin, f"/api/productores/{productor_id}/desactivar").status_code == 200

    assert _documentos(bd_limpia, productor_usuario_id) == []
    assert _expirada(productor)


# ---------- Cuentas demo ----------


def test_la_demo_recibe_403_en_las_sesiones(app, bd_limpia):
    _crear_catador_demo(bd_limpia)
    cliente = _entrar(app, CORREO_DEMO)

    for respuesta in (
        cliente.get("/api/perfil/sesiones"),
        enviar(cliente, f"/api/perfil/sesiones/{ObjectId()}", metodo="DELETE"),
        enviar(cliente, "/api/perfil/sesiones/cerrar-demas"),
    ):
        assert respuesta.status_code == 403
        assert respuesta.get_json()["codigo"] == "demo_no_permitido"


def test_el_perfil_demo_no_muestra_las_sesiones(app, bd_limpia):
    _crear_catador_demo(bd_limpia)
    html = _entrar(app, CORREO_DEMO).get("/perfil").get_data(as_text=True)
    assert "Sesiones activas" not in html
    assert "lista-sesiones" not in html


def test_el_perfil_normal_muestra_las_sesiones(app, bd_limpia):
    crear_usuario_prueba(bd_limpia)
    html = _entrar(app, "catador@ejemplo.co").get("/perfil").get_data(as_text=True)
    assert "Sesiones activas" in html
    assert 'id="lista-sesiones"' in html
    assert "Cerrar las demás sesiones" in html


# ---------- Navegador resumido ----------


@pytest.mark.parametrize(
    "user_agent, esperado",
    [
        (CHROME_WINDOWS, "Chrome en Windows"),
        (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
            "Edge en Windows",
        ),
        ("Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0", "Firefox en Linux"),
        (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/18.1 Mobile/15E148 Safari/604.1",
            "Safari en iOS",
        ),
        (
            "Mozilla/5.0 (Linux; Android 14; SM-A146M) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Mobile Safari/537.36",
            "Chrome en Android",
        ),
        (
            "Mozilla/5.0 (Linux; Android 14; SM-A146M) AppleWebKit/537.36 (KHTML, like Gecko) "
            "SamsungBrowser/26.0 Chrome/122.0.0.0 Mobile Safari/537.36",
            "Samsung Internet en Android",
        ),
        (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/18.1 Safari/605.1.15",
            "Safari en macOS",
        ),
        ("Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
         "Chrome en ChromeOS"),
        ("Mozilla/5.0 (Windows NT 10.0) Chrome/131.0.0.0 Safari/537.36 OPR/115.0.0.0", "Opera en Windows"),
        ("curl/8.5.0", NAVEGADOR_DESCONOCIDO),
        ("Mozilla/5.0 (Windows NT 10.0)", "Navegador desconocido en Windows"),
        ("", NAVEGADOR_DESCONOCIDO),
        (None, NAVEGADOR_DESCONOCIDO),
        (12345, NAVEGADOR_DESCONOCIDO),
    ],
)
def test_resumir_navegador(user_agent, esperado):
    assert sesiones.resumir_navegador(user_agent) == esperado


ETIQUETAS = {etiqueta for etiqueta, _ in REGLAS_NAVEGADOR} | {NAVEGADOR_DESCONOCIDO}
SISTEMAS = {etiqueta for etiqueta, _ in REGLAS_SISTEMA}


@pytest.mark.parametrize(
    "user_agent",
    [
        "A" * 10_000,
        "<script>alert(1)</script> Firefox/1",
        "Chrome/1 \x00\x1b[31m‮ Windows 🙂☕",
        "Mozilla/5.0 " + "(" * 5000 + "Windows" + ")" * 5000,
        "Firefox/" + "x" * 600,
    ],
)
def test_un_user_agent_raro_solo_da_etiquetas_del_catalogo(user_agent):
    resumen = sesiones.resumir_navegador(user_agent)
    assert len(resumen) <= LONGITUD_MAXIMA_NAVEGADOR
    navegador, _, sistema = resumen.partition(" en ")
    assert navegador in ETIQUETAS
    assert sistema == "" or sistema in SISTEMAS


def test_solo_se_mira_el_principio_del_user_agent():
    # Lo que viene después de los primeros 512 caracteres no se lee.
    assert sesiones.resumir_navegador("x" * 600 + " Firefox/133.0 Windows") == NAVEGADOR_DESCONOCIDO


def test_un_user_agent_raro_al_entrar_se_guarda_resumido(app, bd_limpia):
    usuario_id = crear_usuario_prueba(bd_limpia)
    _entrar(app, "catador@ejemplo.co", user_agent="<b>Firefox/1</b> " + "z" * 3000)
    assert _documentos(bd_limpia, usuario_id)[0]["navegador"] == "Firefox"


# ---------- Colección, validador e índices ----------


def test_el_indice_ttl_calza_con_la_duracion_de_la_sesion(bd):
    indices = bd.sesiones.index_information()
    ttl = indices["sesiones_inicio_ttl"]
    assert ttl["key"] == [("inicio", 1)]
    assert ttl["expireAfterSeconds"] == DURACION_SESION.total_seconds() == 8 * 3600
    assert indices["sesiones_usuario"]["key"] == [("usuario_id", 1), ("inicio", -1)]


def _sesion_valida():
    ahora = sesiones.ahora_real()
    return {
        "usuario_id": ObjectId(), "version_sesion": 0, "inicio": ahora,
        "ultima_actividad": ahora, "navegador": "Chrome en Windows",
    }


def test_el_validador_acepta_una_sesion_valida(bd_limpia):
    bd_limpia.sesiones.insert_one(_sesion_valida())
    assert bd_limpia.sesiones.count_documents({}) == 1


@pytest.mark.parametrize(
    "cambio",
    [
        {"ip": "10.0.0.1"},
        {"user_agent": "Mozilla/5.0"},
        {"navegador": "x" * (LONGITUD_MAXIMA_NAVEGADOR + 1)},
        {"navegador": ""},
        {"inicio": "2026-12-14"},
        {"usuario_id": "abc"},
        {"version_sesion": -1},
    ],
)
def test_el_validador_rechaza_una_sesion_invalida(bd_limpia, cambio):
    with pytest.raises(WriteError):
        bd_limpia.sesiones.insert_one({**_sesion_valida(), **cambio})
