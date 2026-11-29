"""Reinicio automático de la demo al entrar con un botón (paso E2; flujos.md, 10.3).

POST /demo/entrar/<rol> reinicia las fincas, los lotes y los contadores de la
demo antes de abrir la sesión si no hay documento de control, si pasó la hora,
si la cola de cata de la demo quedó vacía o si el contador del año supera el
umbral. Un candado en `control_demo` deja correr uno solo a la vez y vence solo.
El login con contraseña nunca reinicia. El aviso del armazón dice hace cuánto
fue el último reinicio.
"""

import itertools
from datetime import date, datetime, timedelta, timezone

import pytest

from aplicacion import crear_app
from aplicacion.catalogos import (
    CORREO_DEMO_CATADOR,
    CORREO_DEMO_PRODUCTOR,
    UMBRAL_CONTADOR_DEMO,
    VENCIMIENTO_CANDADO_DEMO,
)
from aplicacion.esquemas import VALIDADORES
from aplicacion.servicios import demostracion
from aplicacion.utilidades import fechas
from herramientas import cargar_demostracion as cargador
from pruebas.conftest import CONTRASENA_PRUEBA, NOMBRE_BD_PRUEBAS, crear_usuario_prueba, enviar, iniciar, nuevo_cliente

REFERENCIA = date(2026, 11, 20)
MENSAJE_NO_DISPONIBLE = "La demostración no está disponible en este momento."

_ips = (f"10.89.{n // 250}.{n % 250 + 1}" for n in itertools.count())


@pytest.fixture
def cargado(bd_limpia, monkeypatch):
    monkeypatch.setattr(fechas, "hoy_colombia", lambda: REFERENCIA)
    cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA)
    return bd_limpia


@pytest.fixture
def app_demo(cargado):
    aplicacion = crear_app(
        {"NOMBRE_BD": NOMBRE_BD_PRUEBAS, "TESTING": True, "ADMIN_PRINCIPAL_CORREO": None, "DEMO_HABILITADA": True}
    )
    yield aplicacion
    aplicacion.extensions["mongo"].close()


@pytest.fixture
def llamadas(monkeypatch):
    """Espía sobre reiniciar_datos: cuenta las llamadas y deja correr la real."""
    lista = []
    original = demostracion.reiniciar_datos

    def espia(bd, referencia=None):
        lista.append(1)
        return original(bd, referencia)

    monkeypatch.setattr(demostracion, "reiniciar_datos", espia)
    return lista


def _cliente(app):
    return nuevo_cliente(app, ip=next(_ips))


def _entrar(cliente, rol="productor"):
    return enviar(cliente, f"/demo/entrar/{rol}", {})


def _sesion(cliente):
    with cliente.session_transaction() as sesion:
        return dict(sesion)


def _ahora():
    return datetime.now(timezone.utc)


def _utc(momento):
    """Las fechas leídas en las pruebas llegan sin zona (el cliente no es tz_aware)."""
    return momento.replace(tzinfo=timezone.utc) if momento.tzinfo is None else momento


def _control(bd):
    return bd.control_demo.find_one({"_id": "reinicio"})


def _fijar_control(bd, **campos):
    bd.control_demo.replace_one({"_id": "reinicio"}, {"en_curso": False, **campos}, upsert=True)


def _todo(bd):
    return {nombre: sorted(bd[nombre].find(), key=lambda d: str(d["_id"])) for nombre in VALIDADORES}


def _pendientes_demo(bd):
    return bd.lotes.count_documents({"estado": "listo_para_cata", "cata": {"$exists": False}})


def _anio_actual():
    return fechas.anio_colombia()


# ---------- Cuándo reinicia ----------


def test_sin_documento_de_control_el_primer_boton_reinicia(app_demo, cargado, llamadas):
    antes = _ahora()
    respuesta = _entrar(_cliente(app_demo))
    assert respuesta.status_code == 200
    assert llamadas == [1]
    control = _control(cargado)
    assert control["en_curso"] is False
    assert "en_curso_desde" not in control
    assert _utc(control["ultimo_reinicio"]) >= antes - timedelta(seconds=1)


def test_dentro_de_la_hora_no_reinicia_ni_escribe(app_demo, cargado, llamadas):
    _fijar_control(cargado, ultimo_reinicio=_ahora() - timedelta(minutes=10))
    antes = _todo(cargado)
    cliente = _cliente(app_demo)
    assert _entrar(cliente).status_code == 200
    assert llamadas == []
    assert _todo(cargado) == antes
    assert "usuario_id" in _sesion(cliente)


def test_pasada_la_hora_reinicia_y_actualiza_ultimo_reinicio(app_demo, cargado, llamadas):
    viejo = _ahora() - timedelta(minutes=61)
    _fijar_control(cargado, ultimo_reinicio=viejo)
    assert _entrar(_cliente(app_demo), "catador").status_code == 200
    assert llamadas == [1]
    assert _utc(_control(cargado)["ultimo_reinicio"]) > viejo + timedelta(minutes=60)


def test_cola_de_cata_vacia_reinicia_aunque_no_pase_la_hora(app_demo, cargado, llamadas):
    _fijar_control(cargado, ultimo_reinicio=_ahora() - timedelta(minutes=5))
    cargado.lotes.delete_many({"estado": "listo_para_cata"})
    assert _pendientes_demo(cargado) == 0
    assert _entrar(_cliente(app_demo), "catador").status_code == 200
    assert llamadas == [1]
    assert _pendientes_demo(cargado) == 5


def test_contador_sobre_el_umbral_reinicia(app_demo, cargado, llamadas):
    _fijar_control(cargado, ultimo_reinicio=_ahora() - timedelta(minutes=5))
    id_contador = f"lotes-{_anio_actual()}"
    cargado.contadores.update_one({"_id": id_contador}, {"$set": {"valor": UMBRAL_CONTADOR_DEMO + 1}}, upsert=True)
    assert _entrar(_cliente(app_demo)).status_code == 200
    assert llamadas == [1]
    assert cargado.contadores.find_one({"_id": id_contador})["valor"] <= 31


def test_contador_en_el_umbral_no_reinicia(app_demo, cargado, llamadas):
    _fijar_control(cargado, ultimo_reinicio=_ahora() - timedelta(minutes=5))
    cargado.contadores.update_one(
        {"_id": f"lotes-{_anio_actual()}"}, {"$set": {"valor": UMBRAL_CONTADOR_DEMO}}, upsert=True
    )
    assert _entrar(_cliente(app_demo)).status_code == 200
    assert llamadas == []


# ---------- Candado ----------


def test_candado_vigente_entra_sin_reiniciar(app_demo, cargado, llamadas):
    _fijar_control(
        cargado, en_curso=True, en_curso_desde=_ahora() - timedelta(seconds=10),
        ultimo_reinicio=_ahora() - timedelta(hours=3),
    )
    antes = _todo(cargado)
    cliente = _cliente(app_demo)
    assert _entrar(cliente).status_code == 200
    assert llamadas == []
    assert _todo(cargado) == antes
    assert "usuario_id" in _sesion(cliente)


def test_candado_vencido_se_toma_y_reinicia(app_demo, cargado, llamadas):
    _fijar_control(
        cargado, en_curso=True, en_curso_desde=_ahora() - VENCIMIENTO_CANDADO_DEMO - timedelta(minutes=1),
        ultimo_reinicio=_ahora() - timedelta(hours=3),
    )
    assert _entrar(_cliente(app_demo)).status_code == 200
    assert llamadas == [1]
    control = _control(cargado)
    assert control["en_curso"] is False and "en_curso_desde" not in control
    assert _utc(control["ultimo_reinicio"]) > _ahora() - timedelta(minutes=1)


def test_si_otro_termino_mientras_tanto_no_repite(cargado, llamadas, monkeypatch):
    """Al tomar el candado se vuelve a evaluar con lo leído en la toma."""
    reciente = _ahora() - timedelta(minutes=1)
    _fijar_control(cargado, ultimo_reinicio=_ahora() - timedelta(hours=2))
    leer_original = demostracion.leer_control

    def leer_y_que_otro_termine(bd):
        control = leer_original(bd)
        _fijar_control(bd, ultimo_reinicio=reciente)  # otro reinicio terminó justo ahora
        return control

    monkeypatch.setattr(demostracion, "leer_control", leer_y_que_otro_termine)
    resultado = demostracion.reiniciar_si_hace_falta(cargado)
    assert resultado["reiniciado"] is False
    assert llamadas == []
    control = _control(cargado)
    assert control["en_curso"] is False
    assert abs(_utc(control["ultimo_reinicio"]) - reciente) < timedelta(seconds=1)


# ---------- Fallo del reinicio ----------


def test_fallo_responde_503_libera_el_candado_y_la_siguiente_lo_reintenta(app_demo, cargado, monkeypatch):
    viejo = _ahora() - timedelta(hours=2)
    _fijar_control(cargado, ultimo_reinicio=viejo)
    original = demostracion.reiniciar_datos

    def falla(bd, referencia=None):
        raise RuntimeError("se cayó la conexión")

    monkeypatch.setattr(demostracion, "reiniciar_datos", falla)
    cliente = _cliente(app_demo)
    respuesta = _entrar(cliente)
    assert respuesta.status_code == 503
    assert respuesta.get_json() == {"error": MENSAJE_NO_DISPONIBLE, "codigo": "demo_no_disponible"}
    assert "usuario_id" not in _sesion(cliente)
    control = _control(cargado)
    assert control["en_curso"] is False and "en_curso_desde" not in control
    assert abs(_utc(control["ultimo_reinicio"]) - viejo) < timedelta(seconds=1)

    monkeypatch.setattr(demostracion, "reiniciar_datos", original)
    assert _entrar(cliente).status_code == 200
    assert "usuario_id" in _sesion(cliente)
    assert _utc(_control(cargado)["ultimo_reinicio"]) > _ahora() - timedelta(minutes=1)


# ---------- Login normal y sesiones abiertas ----------


def test_el_login_con_contrasena_nunca_reinicia(app_demo, cargado, llamadas):
    for correo in (CORREO_DEMO_PRODUCTOR, CORREO_DEMO_CATADOR):
        assert iniciar(_cliente(app_demo), correo).status_code == 200
    assert llamadas == []
    assert _control(cargado) is None


def test_una_sesion_demo_abierta_sigue_valida_despues_del_reinicio(app_demo, cargado, llamadas):
    primero = _cliente(app_demo)
    assert _entrar(primero).status_code == 200
    _fijar_control(cargado, ultimo_reinicio=_ahora() - timedelta(hours=2))
    assert _entrar(_cliente(app_demo)).status_code == 200
    assert llamadas == [1, 1]
    respuesta = primero.get("/api/lotes")
    assert respuesta.status_code == 200
    assert len(respuesta.get_json()["lotes"]) == 7


# ---------- Aviso del armazón ----------


def _aviso(pagina):
    inicio = pagina.index('<aside class="franja-demo"')
    return pagina[inicio:pagina.index("</aside>", inicio)]


def test_el_aviso_dice_hace_cuanto_fue_el_ultimo_reinicio(app_demo, cargado):
    _fijar_control(cargado, ultimo_reinicio=_ahora() - timedelta(minutes=12, seconds=30))
    cliente = _cliente(app_demo)
    assert _entrar(cliente).status_code == 200
    aviso = _aviso(cliente.get("/panel").get_data(as_text=True))
    assert "<strong>Modo demostración:</strong> los datos se restablecen cada hora." in aviso
    assert "Último restablecimiento: hace 12 minutos." in aviso


def test_sin_documento_de_control_el_aviso_no_dice_la_hora(app_demo, cargado):
    cliente = _cliente(app_demo)
    assert iniciar(cliente, CORREO_DEMO_PRODUCTOR).status_code == 200  # sin reinicio: no hay control
    aviso = _aviso(cliente.get("/panel").get_data(as_text=True))
    assert "los datos se restablecen cada hora.</span>" in aviso
    assert "Último restablecimiento" not in aviso


def test_con_una_cuenta_normal_no_hay_aviso_ni_se_lee_el_control(app_demo, cargado, monkeypatch):
    _fijar_control(cargado, ultimo_reinicio=_ahora())
    crear_usuario_prueba(cargado, "catador")
    cliente = _cliente(app_demo)
    assert iniciar(cliente, "catador@ejemplo.co").status_code == 200

    def no_debe_leerse(bd):
        raise AssertionError("una cuenta normal no lee el control de la demo")

    monkeypatch.setattr(demostracion, "leer_control", no_debe_leerse)
    pagina = cliente.get("/panel").get_data(as_text=True)
    assert "franja-demo" not in pagina
    assert "Último restablecimiento" not in pagina


def test_el_login_dice_cada_hora(app_demo):
    pagina = _cliente(app_demo).get("/iniciar-sesion").get_data(as_text=True)
    assert "Los datos de demostración se restablecen cada hora." in pagina


# ---------- Texto «hace …» ----------

AHORA = datetime(2026, 11, 20, 15, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("atras", "texto"),
    [
        (timedelta(0), "hace menos de un minuto"),
        (timedelta(seconds=59), "hace menos de un minuto"),
        (timedelta(minutes=1), "hace 1 minuto"),
        (timedelta(minutes=12, seconds=59), "hace 12 minutos"),
        (timedelta(minutes=59, seconds=59), "hace 59 minutos"),
        (timedelta(minutes=60), "hace 1 h"),
        (timedelta(hours=3, minutes=40), "hace 3 h"),
        (-timedelta(minutes=5), "hace menos de un minuto"),
    ],
)
def test_formatear_hace(atras, texto):
    assert fechas.formatear_hace(AHORA - atras, AHORA) == texto


def test_formatear_hace_acepta_fechas_sin_zona():
    assert fechas.formatear_hace((AHORA - timedelta(minutes=5)).replace(tzinfo=None), AHORA) == "hace 5 minutos"
