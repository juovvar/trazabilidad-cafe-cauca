"""Entrada a las cuentas de demostración con un botón (flujos.md, sección 10).

POST /demo/entrar/<rol> abre la sesión de la cuenta pública del rol sin
contraseña, solo con DEMO_HABILITADA. No escribe en `usuarios`, no pasa por el
bloqueo por correo y deja la bandera para abrir la guía en el primer panel.
El reinicio automático de los datos se prueba en test_reinicio_automatico.py:
aquí se reemplaza por uno sin efecto, porque solo existen una o dos cuentas.
"""

import itertools

import pytest

from aplicacion import crear_app
from aplicacion.catalogos import CORREO_DEMO_CATADOR, CORREO_DEMO_PRODUCTOR, ROL_CATADOR, ROL_PRODUCTOR
from aplicacion.seguridad.limites import FALLOS_PARA_BLOQUEO
from aplicacion.servicios import demostracion
from aplicacion.servicios.usuarios import crear_usuario
from pruebas import datos_ejemplo
from pruebas.conftest import (
    CONTRASENA_PRUEBA,
    NOMBRE_BD_PRUEBAS,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
    token_csrf,
)

MENSAJE_NO_DISPONIBLE = "La demostración no está disponible en este momento."
TITULO_SECCION = "¿Solo quieres conocer la plataforma?"
CORREO_PRINCIPAL = "principal@ejemplo.co"

# Cada cliente sale con su propia IP: ningún límite por IP se cruza entre pruebas.
_ips = (f"10.88.{n // 250}.{n % 250 + 1}" for n in itertools.count())


def _ip():
    return next(_ips)


@pytest.fixture(autouse=True)
def sin_reinicio(monkeypatch):
    monkeypatch.setattr(
        demostracion, "reiniciar_si_hace_falta",
        lambda bd: {"reiniciado": False, "motivo": None, "resumen": None, "duracion": None},
    )


@pytest.fixture
def app_demo(bd_limpia):
    """App de pruebas con DEMO_HABILITADA y un administrador principal definido."""
    aplicacion = crear_app(
        {
            "NOMBRE_BD": NOMBRE_BD_PRUEBAS,
            "TESTING": True,
            "ADMIN_PRINCIPAL_CORREO": CORREO_PRINCIPAL,
            "DEMO_HABILITADA": True,
        }
    )
    yield aplicacion
    aplicacion.extensions["mongo"].close()


def _cliente(app):
    return nuevo_cliente(app, ip=_ip())


def _crear_rosa(bd, **opciones):
    """La productora demo (Rosa), con su productor. `opciones` cambia rol, es_demo o debe_cambiar."""
    rol = opciones.pop("rol", ROL_PRODUCTOR)
    productor_id = None
    if rol == ROL_PRODUCTOR:
        productor_id = bd.productores.insert_one(datos_ejemplo.productor_aurelio()).inserted_id
    return crear_usuario(
        bd, nombre="Rosa Elvira Chicangana", correo=CORREO_DEMO_PRODUCTOR, contrasena=CONTRASENA_PRUEBA,
        rol=rol, productor_id=productor_id, debe_cambiar=opciones.pop("debe_cambiar", False),
        es_demo=opciones.pop("es_demo", True),
    )


def _crear_claudia(bd):
    return crear_usuario(
        bd, nombre="Claudia Muñoz", correo=CORREO_DEMO_CATADOR, contrasena=CONTRASENA_PRUEBA,
        rol=ROL_CATADOR, debe_cambiar=False, es_demo=True,
    )


def _entrar_demo(cliente, rol, token=None):
    return enviar(cliente, f"/demo/entrar/{rol}", {}, token=token)


def _sesion(cliente):
    with cliente.session_transaction() as sesion:
        return dict(sesion)


def _abre_guia(pagina):
    return 'data-abrir-guia-al-cargar="true"' in pagina


# ---------- Con DEMO_HABILITADA falsa ----------


@pytest.mark.parametrize("rol", [ROL_PRODUCTOR, ROL_CATADOR])
def test_apagada_la_ruta_responde_404(app, bd_limpia, rol):
    _crear_rosa(bd_limpia)
    _crear_claudia(bd_limpia)
    cliente = nuevo_cliente(app, ip=_ip())
    respuesta = _entrar_demo(cliente, rol)
    assert respuesta.status_code == 404
    assert "error" in respuesta.get_json()
    assert "usuario_id" not in _sesion(cliente)


def test_apagada_el_login_no_dibuja_la_seccion(cliente):
    pagina = cliente.get("/iniciar-sesion").get_data(as_text=True)
    assert "data-entrar-demo" not in pagina
    assert TITULO_SECCION not in pagina
    assert 'id="form-login"' in pagina


# ---------- Con DEMO_HABILITADA verdadera ----------


def test_encendida_el_login_dibuja_la_seccion(app_demo):
    pagina = _cliente(app_demo).get("/iniciar-sesion").get_data(as_text=True)
    assert TITULO_SECCION in pagina
    assert 'data-entrar-demo="productor"' in pagina
    assert 'data-entrar-demo="catador"' in pagina
    assert "Probar como productor" in pagina
    assert "Registra lotes y sigue su proceso hasta la venta." in pagina
    assert "Probar como catador" in pagina
    assert "Califica lotes en cata a ciegas." in pagina
    assert "Los datos de demostración se restablecen cada hora." in pagina
    # El formulario normal sigue igual, antes de la sección.
    assert pagina.index('id="form-login"') < pagina.index(TITULO_SECCION)
    assert " style=" not in pagina and "onclick" not in pagina


@pytest.mark.parametrize(
    ("rol", "crear"), [(ROL_PRODUCTOR, _crear_rosa), (ROL_CATADOR, _crear_claudia)]
)
def test_entrar_abre_la_sesion_del_rol_y_la_guia_una_vez(app_demo, bd_limpia, rol, crear):
    usuario_id = crear(bd_limpia)
    cliente = _cliente(app_demo)

    respuesta = _entrar_demo(cliente, rol)
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"redirigir": "/panel"}

    sesion = _sesion(cliente)
    usuario = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert sesion["usuario_id"] == str(usuario_id)
    assert sesion["rol"] == rol
    assert sesion["version_sesion"] == usuario["version_sesion"]
    assert isinstance(sesion["inicio"], float)
    assert sesion["mostrar_guia"] is True

    primero = cliente.get("/panel")
    assert primero.status_code == 200
    assert _abre_guia(primero.get_data(as_text=True))
    assert not _abre_guia(cliente.get("/panel").get_data(as_text=True))


@pytest.mark.parametrize("rol", ["administrador", "xyz", "PRODUCTOR"])
def test_rol_invalido_responde_404(app_demo, bd_limpia, rol):
    _crear_rosa(bd_limpia)
    cliente = _cliente(app_demo)
    respuesta = _entrar_demo(cliente, rol)
    assert respuesta.status_code == 404
    assert "usuario_id" not in _sesion(cliente)


def test_sin_csrf_se_rechaza(app_demo, bd_limpia):
    _crear_rosa(bd_limpia)
    cliente = _cliente(app_demo)
    respuesta = cliente.post("/demo/entrar/productor", json={})
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    assert "usuario_id" not in _sesion(cliente)


def test_con_csrf_falso_se_rechaza(app_demo, bd_limpia):
    _crear_rosa(bd_limpia)
    cliente = _cliente(app_demo)
    token_csrf(cliente)
    respuesta = _entrar_demo(cliente, ROL_PRODUCTOR, token="token-inventado")
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"


# ---------- Cuentas que no sirven para la demo ----------


def _sin_es_demo(bd):
    _crear_rosa(bd, es_demo=False)


def _inactiva(bd):
    usuario_id = _crear_rosa(bd)
    bd.usuarios.update_one({"_id": usuario_id}, {"$set": {"activo": False}})


def _otro_rol(bd):
    # El correo público del productor, pero la cuenta es de catador.
    _crear_rosa(bd, rol=ROL_CATADOR)


def _debe_cambiar(bd):
    _crear_rosa(bd, debe_cambiar=True)


@pytest.mark.parametrize(
    "preparar",
    [lambda bd: None, _sin_es_demo, _inactiva, _otro_rol, _debe_cambiar],
    ids=["no_existe", "sin_es_demo", "inactiva", "otro_rol", "debe_cambiar"],
)
def test_no_abre_sesion_si_la_cuenta_no_sirve(app_demo, bd_limpia, preparar):
    preparar(bd_limpia)
    cliente = _cliente(app_demo)
    respuesta = _entrar_demo(cliente, ROL_PRODUCTOR)
    assert respuesta.status_code == 503
    assert respuesta.get_json() == {"error": MENSAJE_NO_DISPONIBLE, "codigo": "demo_no_disponible"}
    assert "usuario_id" not in _sesion(cliente)
    assert cliente.get("/panel").status_code == 302


def test_cuenta_sin_el_campo_debe_cambiar_contrasena_si_entra(app_demo, bd_limpia):
    # El validador exige el campo: solo falta si se escribió sin él (Compass).
    usuario_id = _crear_rosa(bd_limpia)
    bd_limpia.usuarios.update_one(
        {"_id": usuario_id}, {"$unset": {"debe_cambiar_contrasena": ""}}, bypass_document_validation=True
    )
    assert "debe_cambiar_contrasena" not in bd_limpia.usuarios.find_one({"_id": usuario_id})

    cliente = _cliente(app_demo)
    assert _entrar_demo(cliente, ROL_PRODUCTOR).status_code == 200
    panel = cliente.get("/panel")
    assert panel.status_code == 200
    assert _abre_guia(panel.get_data(as_text=True))


# ---------- Sin bloqueo por correo y sin escrituras ----------

CAMPOS_DE_INGRESO = ("intentos_fallidos", "bloqueado_hasta", "ultimo_ingreso", "version_sesion")


def test_el_bloqueo_del_login_no_afecta_al_boton_y_el_boton_no_escribe(app_demo, bd_limpia):
    usuario_id = _crear_rosa(bd_limpia)

    # Cinco contraseñas erróneas, cada una desde otra IP: el correo queda bloqueado.
    for _ in range(FALLOS_PARA_BLOQUEO):
        iniciar(_cliente(app_demo), CORREO_DEMO_PRODUCTOR, "contrasena-equivocada")
    bloqueado = iniciar(_cliente(app_demo), CORREO_DEMO_PRODUCTOR)
    assert bloqueado.status_code == 429

    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert antes["intentos_fallidos"] == FALLOS_PARA_BLOQUEO
    assert antes["bloqueado_hasta"] is not None

    cliente = _cliente(app_demo)
    assert _entrar_demo(cliente, ROL_PRODUCTOR).status_code == 200
    assert cliente.get("/panel").status_code == 200

    despues = bd_limpia.usuarios.find_one({"_id": usuario_id})
    for campo in CAMPOS_DE_INGRESO:
        assert despues.get(campo) == antes.get(campo), campo
    # El bloqueo del login normal sigue vigente: el botón no lo limpió.
    assert iniciar(_cliente(app_demo), CORREO_DEMO_PRODUCTOR).status_code == 429


def test_el_boton_no_escribe_ultimo_ingreso(app_demo, bd_limpia):
    usuario_id = _crear_rosa(bd_limpia)
    antes = bd_limpia.usuarios.find_one({"_id": usuario_id})
    assert _entrar_demo(_cliente(app_demo), ROL_PRODUCTOR).status_code == 200
    assert bd_limpia.usuarios.find_one({"_id": usuario_id}) == antes


def test_el_login_normal_sigue_sirviendo_a_la_cuenta_demo(app_demo, bd_limpia):
    _crear_rosa(bd_limpia)
    cliente = _cliente(app_demo)
    respuesta = iniciar(cliente, CORREO_DEMO_PRODUCTOR)
    assert respuesta.status_code == 200
    assert respuesta.get_json()["redirigir"] == "/panel"


# ---------- Rate limit propio ----------


def test_el_limite_por_ip_responde_429(app_demo, bd_limpia):
    # Sin cuenta: cada intento responde 503 y no cambia la sesión, así el token sirve para todos.
    cliente = _cliente(app_demo)
    token = token_csrf(cliente)
    for _ in range(10):
        assert _entrar_demo(cliente, ROL_PRODUCTOR, token=token).status_code == 503
    respuesta = _entrar_demo(cliente, ROL_PRODUCTOR, token=token)
    assert respuesta.status_code == 429
    assert respuesta.get_json()["codigo"] == "demasiados_intentos"
    # Es un límite propio: el login normal desde la misma IP no se gastó.
    crear_usuario_prueba(bd_limpia, "catador")
    assert iniciar(cliente, "catador@ejemplo.co").status_code == 200


# ---------- Guardia del paso C y aviso fijo ----------


def test_el_guardia_de_la_demo_aplica_a_la_sesion_del_boton(app_demo, bd_limpia):
    _crear_rosa(bd_limpia)
    cliente = _cliente(app_demo)
    assert _entrar_demo(cliente, ROL_PRODUCTOR).status_code == 200
    token = token_csrf(cliente)

    cambio = enviar(cliente, "/api/sesion/contrasena", {"actual": "x", "nueva": "y", "confirmacion": "y"}, token=token)
    assert cambio.status_code == 403
    assert cambio.get_json()["codigo"] == "demo_no_permitido"
    usuarios = enviar(cliente, "/api/usuarios", {}, token=token)
    assert usuarios.status_code == 403
    assert usuarios.get_json()["codigo"] == "demo_no_permitido"


@pytest.mark.parametrize(
    ("rol", "crear"), [(ROL_PRODUCTOR, _crear_rosa), (ROL_CATADOR, _crear_claudia)]
)
def test_el_aviso_fijo_aparece_en_la_sesion_demo(app_demo, bd_limpia, rol, crear):
    crear(bd_limpia)
    cliente = _cliente(app_demo)
    assert _entrar_demo(cliente, rol).status_code == 200
    pagina = cliente.get("/panel").get_data(as_text=True)
    assert 'class="franja-demo"' in pagina
    assert "<strong>Modo demostración:</strong> los datos se restablecen cada hora.</span>" in pagina
    assert 'data-abrir-guia>Ver guía</button>' in pagina
    # Los dos botones «Guía» del armazón más el del aviso.
    assert pagina.count("data-abrir-guia>") == 3


def test_el_aviso_no_aparece_en_cuentas_normales(app_demo, bd_limpia):
    crear_usuario_prueba(bd_limpia, "catador")
    cliente = _cliente(app_demo)
    assert iniciar(cliente, "catador@ejemplo.co").status_code == 200
    pagina = cliente.get("/panel").get_data(as_text=True)
    assert "franja-demo" not in pagina
    assert "Modo demostración" not in pagina


# ---------- Sesión anterior ----------


def test_entrar_reemplaza_la_sesion_anterior(app_demo, bd_limpia):
    principal_id = crear_usuario_prueba(bd_limpia, "administrador", correo=CORREO_PRINCIPAL)
    rosa_id = _crear_rosa(bd_limpia)
    cliente = _cliente(app_demo)
    assert iniciar(cliente, CORREO_PRINCIPAL).status_code == 200
    assert _sesion(cliente)["usuario_id"] == str(principal_id)
    assert cliente.get("/usuarios").status_code == 200

    assert _entrar_demo(cliente, ROL_PRODUCTOR).status_code == 200
    sesion = _sesion(cliente)
    assert sesion["usuario_id"] == str(rosa_id)
    assert sesion["rol"] == ROL_PRODUCTOR
    assert cliente.get("/usuarios").status_code == 403
    # Reemplazar la cookie no cierra las otras sesiones del principal.
    principal = bd_limpia.usuarios.find_one({"_id": principal_id})
    assert principal["version_sesion"] == 0
