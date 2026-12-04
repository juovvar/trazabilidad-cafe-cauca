"""API y pantallas de lotes (paso 4c).

Productor: registra lotes en sus fincas, ve solo los suyos y los elimina
mientras no tengan cata ni venta. Administrador: ve todos, solo en lectura.
Catador: sin acceso. Las etapas Beneficio y Secado son del paso 4d.
"""

import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from aplicacion.servicios import lotes as servicio_lotes
from aplicacion.utilidades import fechas
from pruebas import datos_ejemplo
from pruebas.conftest import (
    crear_cuenta_de_productor,
    crear_productor_prueba,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
)

AURELIO = datos_ejemplo.ID_PRODUCTOR_AURELIO
LA_ESPERANZA = datos_ejemplo.ID_FINCA_LA_ESPERANZA
ID_FALSO = str(ObjectId())
ORIGEN_LA_ESPERANZA = {
    "finca": "La Esperanza",
    "vereda": "Siberia",
    "municipio": "Cajibío",
    "altura_msnm": 1780,
    "productor": "Aurelio Muñoz Daza",
}

RUTAS_API = [
    ("GET", "/api/lotes"),
    ("GET", "/api/lotes/siguiente-codigo"),
    ("GET", f"/api/lotes/{ID_FALSO}"),
    ("POST", "/api/lotes"),
    ("DELETE", f"/api/lotes/{ID_FALSO}"),
]


def _dias_atras(dias):
    return (fechas.hoy_colombia() - timedelta(days=dias)).isoformat()


def _nuevo(**cambios):
    datos = {
        "finca_id": str(LA_ESPERANZA),
        "variedad": "castillo",
        "proceso": "lavado",
        "fecha_inicio": _dias_atras(3),
        "fecha_fin": _dias_atras(1),
        "kg_cereza": 860,
        "porcentaje_madura": 88,
    }
    datos.update(cambios)
    return {clave: valor for clave, valor in datos.items() if valor is not None}


def _crear(cliente, **cambios):
    return enviar(cliente, "/api/lotes", _nuevo(**cambios))


def _codigo(numero, anio=None):
    return f"CAU-{anio or fechas.anio_colombia()}-{numero:04d}"


def _medianoche_utc(texto):
    """«AAAA-MM-DD» → la medianoche de Colombia en UTC, sin zona (como la devuelve la base de pruebas)."""
    dia = datetime.fromisoformat(texto)
    return datetime(dia.year, dia.month, dia.day, 5, 0)


def _pedir(cliente, metodo, ruta, datos=None):
    if metodo == "GET":
        return cliente.get(ruta)
    return enviar(cliente, ruta, datos, metodo=metodo)


def _entrar(cliente, bd, rol):
    usuario_id = crear_usuario_prueba(bd, rol)
    assert iniciar(cliente, f"{rol}@ejemplo.co").status_code == 200
    return usuario_id


def _insertar_lote(bd, base=datos_ejemplo.lote_0152_honey, **cambios):
    """Inserta un lote de ejemplo con otro _id y los cambios dados. Devuelve su _id."""
    lote = base()
    lote.update({"_id": ObjectId(), **cambios})
    return bd.lotes.insert_one(lote).inserted_id


@pytest.fixture
def productor(cliente, bd_limpia):
    """Aurelio, con su finca La Esperanza y la sesión iniciada en `cliente`. Devuelve su usuario."""
    usuario_id = _entrar(cliente, bd_limpia, "productor")
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    return usuario_id


@pytest.fixture
def otro(app, bd_limpia):
    """Rosa: otra productora, con su finca Los Naranjos y su propio cliente."""
    productor_id = crear_productor_prueba(bd_limpia)
    crear_cuenta_de_productor(bd_limpia, productor_id, "rosa@ejemplo.co")
    finca_id = bd_limpia.fincas.insert_one(
        {
            **datos_ejemplo.finca_la_esperanza(),
            "_id": ObjectId(),
            "productor_id": productor_id,
            "nombre": "Los Naranjos",
            "municipio": "Inzá",
        }
    ).inserted_id
    cliente_b = nuevo_cliente(app, ip="10.90.0.2")
    assert iniciar(cliente_b, "rosa@ejemplo.co").status_code == 200
    return cliente_b, productor_id, finca_id


def _lote_de_rosa(bd, otro, **cambios):
    _, productor_id, finca_id = otro
    origen = {**ORIGEN_LA_ESPERANZA, "finca": "Los Naranjos", "municipio": "Inzá", "productor": "Rosa Elvira Chicangana"}
    return _insertar_lote(bd, productor_id=productor_id, finca_id=finca_id, origen=origen, **cambios)


# ---------- Permisos y sesión ----------


@pytest.mark.parametrize("metodo,ruta", RUTAS_API)
def test_sin_sesion_responde_401(cliente, bd_limpia, metodo, ruta):
    assert _pedir(cliente, metodo, ruta, _nuevo()).status_code == 401


@pytest.mark.parametrize("metodo,ruta", RUTAS_API)
def test_el_catador_recibe_403(cliente, bd_limpia, metodo, ruta):
    _entrar(cliente, bd_limpia, "catador")
    assert _pedir(cliente, metodo, ruta, _nuevo()).status_code == 403


@pytest.mark.parametrize(
    "metodo,ruta",
    [("POST", "/api/lotes"), ("DELETE", "lote"), ("GET", "/api/lotes/siguiente-codigo")],
)
def test_el_administrador_no_registra_ni_elimina(cliente, admin, bd_limpia, metodo, ruta):
    lote_id = _insertar_lote(bd_limpia, base=datos_ejemplo.lote_0158_natural)
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    if ruta == "lote":
        ruta = f"/api/lotes/{lote_id}"
    assert _pedir(cliente, metodo, ruta, _nuevo()).status_code == 403
    assert bd_limpia.lotes.count_documents({}) == 1
    assert bd_limpia.contadores.count_documents({}) == 0


@pytest.mark.parametrize("ruta", ["/lotes", "/lotes/registrar", f"/lotes/{ID_FALSO}"])
def test_el_catador_no_ve_las_paginas(cliente, bd_limpia, ruta):
    _entrar(cliente, bd_limpia, "catador")
    assert cliente.get(ruta).status_code == 403


@pytest.mark.parametrize("ruta", ["/lotes", "/lotes/registrar", f"/lotes/{ID_FALSO}"])
def test_sin_sesion_las_paginas_llevan_al_login(cliente, bd_limpia, ruta):
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 302
    assert "/iniciar-sesion" in respuesta.headers["Location"]


def test_el_administrador_no_ve_el_formulario(cliente, admin):
    assert cliente.get("/lotes/registrar").status_code == 403


def test_sesion_invalidada_responde_401(cliente, productor, bd_limpia):
    bd_limpia.usuarios.update_one({"_id": productor}, {"$inc": {"version_sesion": 1}})
    respuesta = cliente.get("/api/lotes")
    assert respuesta.status_code == 401
    assert respuesta.get_json()["codigo"] == "sesion_expirada"


@pytest.mark.parametrize("metodo", ["POST", "DELETE"])
@pytest.mark.parametrize("token", [None, "token-inventado"], ids=["sin token", "token falso"])
def test_escrituras_exigen_csrf(cliente, productor, bd_limpia, metodo, token):
    lote_id = _insertar_lote(bd_limpia, base=datos_ejemplo.lote_0158_natural)
    ruta = "/api/lotes" if metodo == "POST" else f"/api/lotes/{lote_id}"
    cabeceras = {"X-CSRFToken": token} if token else {}
    respuesta = cliente.open(ruta, method=metodo, json=_nuevo(), headers=cabeceras)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    assert bd_limpia.lotes.count_documents({}) == 1


# ---------- Registrar ----------


def test_registrar_lote(cliente, productor, bd_limpia):
    datos = _nuevo()
    respuesta = enviar(cliente, "/api/lotes", datos)
    assert respuesta.status_code == 201
    lote = respuesta.get_json()["lote"]
    assert lote["codigo"] == _codigo(1)
    assert re.fullmatch(r"CAU-[0-9]{4}-[0-9]{4}", lote["codigo"])
    assert lote["estado"] == "en_proceso"
    assert lote["origen"] == ORIGEN_LA_ESPERANZA
    assert lote["etapa_actual"] == {"etapa": "beneficio", "estado": "pendiente"}
    assert lote["etapas_completadas"] == 1
    assert lote["se_puede_eliminar"] is True
    assert "productor_id" not in lote and "finca_id" not in lote

    guardado = bd_limpia.lotes.find_one({"_id": ObjectId(lote["_id"])})
    assert guardado["productor_id"] == AURELIO
    assert guardado["finca_id"] == LA_ESPERANZA
    assert guardado["origen"] == ORIGEN_LA_ESPERANZA
    assert guardado["variedad"] == "castillo" and guardado["proceso"] == "lavado"
    assert guardado["etapas"] == {
        "cosecha": {
            "estado": "completada",
            "fecha_inicio": _medianoche_utc(datos["fecha_inicio"]),
            "fecha_fin": _medianoche_utc(datos["fecha_fin"]),
            "kg_cereza": 860.0,
            "porcentaje_madura": 88.0,
        }
    }
    assert guardado["creado_en"] == guardado["actualizado_en"]
    assert "cata" not in guardado


def test_los_decimales_se_guardan_como_double(cliente, productor, bd_limpia):
    # Llegan como enteros (860 y 88), pero el esquema pide decimales: se guardan como double.
    assert _crear(cliente).status_code == 201
    assert bd_limpia.lotes.count_documents({"etapas.cosecha.kg_cereza": {"$type": "double"}}) == 1
    assert bd_limpia.lotes.count_documents({"etapas.cosecha.porcentaje_madura": {"$type": "double"}}) == 1


def test_acepta_dos_decimales(cliente, productor, bd_limpia):
    assert _crear(cliente, kg_cereza=860.25, porcentaje_madura=88.5).status_code == 201
    assert bd_limpia.lotes.find_one()["etapas"]["cosecha"]["kg_cereza"] == 860.25


def test_sin_fecha_de_fin_la_cosecha_es_de_un_dia(cliente, productor, bd_limpia):
    respuesta = _crear(cliente, fecha_inicio=_dias_atras(2), fecha_fin=None)
    assert respuesta.status_code == 201
    cosecha = bd_limpia.lotes.find_one()["etapas"]["cosecha"]
    assert cosecha["fecha_inicio"] == cosecha["fecha_fin"] == _medianoche_utc(_dias_atras(2))


def test_la_cosecha_de_hoy_se_acepta(cliente, productor):
    hoy = fechas.hoy_colombia().isoformat()
    assert _crear(cliente, fecha_inicio=hoy, fecha_fin=hoy).status_code == 201


@pytest.mark.parametrize("proceso", ["lavado", "honey", "natural"])
def test_registrar_con_cada_proceso(cliente, productor, bd_limpia, proceso):
    assert _crear(cliente, proceso=proceso).status_code == 201
    assert bd_limpia.lotes.find_one()["proceso"] == proceso


# ---------- Código del lote ----------


def test_dos_registros_seguidos_son_consecutivos(cliente, productor, bd_limpia):
    primero = _crear(cliente).get_json()["lote"]["codigo"]
    segundo = _crear(cliente).get_json()["lote"]["codigo"]
    assert (primero, segundo) == (_codigo(1), _codigo(2))
    assert bd_limpia.contadores.find_one({"_id": f"lotes-{fechas.anio_colombia()}"})["valor"] == 2


def test_sigue_el_contador_existente(cliente, productor, bd_limpia):
    bd_limpia.contadores.insert_one({"_id": f"lotes-{fechas.anio_colombia()}", "valor": 169})
    assert _crear(cliente).get_json()["lote"]["codigo"] == _codigo(170)


def test_el_codigo_previo_no_incrementa_el_contador(cliente, productor, bd_limpia):
    assert cliente.get("/api/lotes/siguiente-codigo").get_json() == {"codigo": _codigo(1)}
    assert cliente.get("/api/lotes/siguiente-codigo").get_json() == {"codigo": _codigo(1)}
    assert bd_limpia.contadores.count_documents({}) == 0
    assert _crear(cliente).get_json()["lote"]["codigo"] == _codigo(1)
    assert cliente.get("/api/lotes/siguiente-codigo").get_json() == {"codigo": _codigo(2)}


def test_un_lote_eliminado_deja_su_numero_como_hueco(cliente, productor, bd_limpia):
    _crear(cliente)
    segundo = _crear(cliente).get_json()["lote"]
    assert enviar(cliente, f"/api/lotes/{segundo['_id']}", metodo="DELETE").status_code == 204
    assert _crear(cliente).get_json()["lote"]["codigo"] == _codigo(3)


def test_un_registro_rechazado_no_gasta_numero(cliente, productor, bd_limpia):
    assert _crear(cliente, kg_cereza=0).status_code == 400
    assert _crear(cliente, finca_id=ID_FALSO).status_code == 404
    assert bd_limpia.contadores.count_documents({}) == 0
    assert _crear(cliente).get_json()["lote"]["codigo"] == _codigo(1)


def test_registros_simultaneos_con_el_contador_sin_crear(bd_limpia):
    """Diez registros a la vez, cuando el contador del año todavía no existe."""
    bd_limpia.productores.insert_one(datos_ejemplo.productor_aurelio())
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    usuario = {"rol": "productor", "productor_id": AURELIO}
    cantidad = 10
    salida = threading.Barrier(cantidad)

    def registrar(_):
        salida.wait()
        return servicio_lotes.crear(bd_limpia, usuario, _nuevo())["codigo"]

    with ThreadPoolExecutor(max_workers=cantidad) as hilos:
        codigos = list(hilos.map(registrar, range(cantidad)))

    assert sorted(codigos) == [_codigo(numero) for numero in range(1, cantidad + 1)]
    assert bd_limpia.lotes.count_documents({}) == cantidad
    assert bd_limpia.contadores.find_one()["valor"] == cantidad


def test_si_el_contador_choca_al_crearse_reintenta_una_vez(bd_limpia, monkeypatch):
    original = servicio_lotes._incrementar_contador
    llamadas = []

    def choca_la_primera_vez(bd, anio):
        llamadas.append(anio)
        if len(llamadas) == 1:
            raise DuplicateKeyError("E11000 duplicate key error collection: contadores index: _id_")
        return original(bd, anio)

    monkeypatch.setattr(servicio_lotes, "_incrementar_contador", choca_la_primera_vez)
    assert servicio_lotes._asignar_codigo(bd_limpia, 2031) == "CAU-2031-0001"
    assert llamadas == [2031, 2031]


def test_si_el_contador_choca_dos_veces_no_insiste(bd_limpia, monkeypatch):
    def siempre_choca(bd, anio):
        raise DuplicateKeyError("E11000 duplicate key error")

    monkeypatch.setattr(servicio_lotes, "_incrementar_contador", siempre_choca)
    with pytest.raises(DuplicateKeyError):
        servicio_lotes._asignar_codigo(bd_limpia, 2031)


def test_el_anio_del_codigo_es_el_de_colombia(cliente, productor, bd_limpia, monkeypatch):
    # 1 de enero a las 04:30 en UTC: en Colombia todavía es el 31 de diciembre a las 23:30.
    monkeypatch.setattr(fechas, "ahora_utc", lambda: datetime(2027, 1, 1, 4, 30, tzinfo=timezone.utc))
    respuesta = _crear(cliente, fecha_inicio="2026-12-30", fecha_fin="2026-12-31")
    assert respuesta.get_json()["lote"]["codigo"] == "CAU-2026-0001"

    monkeypatch.setattr(fechas, "ahora_utc", lambda: datetime(2027, 1, 1, 5, 30, tzinfo=timezone.utc))
    assert _crear(cliente, fecha_inicio="2026-12-30").get_json()["lote"]["codigo"] == "CAU-2027-0001"


def test_contador_del_anio_lleno_responde_409(cliente, productor, bd_limpia):
    bd_limpia.contadores.insert_one({"_id": f"lotes-{fechas.anio_colombia()}", "valor": 9999})
    respuesta = _crear(cliente)
    assert respuesta.status_code == 409
    assert respuesta.get_json()["codigo"] == "contador_lleno"
    assert bd_limpia.lotes.count_documents({}) == 0


# ---------- Origen: copia de la finca ----------


def test_editar_la_finca_no_cambia_el_origen_del_lote(cliente, productor, bd_limpia):
    lote = _crear(cliente).get_json()["lote"]
    cambios = {
        "nombre": "La Esperanza Alta",
        "vereda": "El Cairo",
        "municipio": "Popayán",
        "altura_msnm": 1900,
        "hectareas_cafe": 4.0,
        "variedades": ["castillo"],
    }
    assert enviar(cliente, f"/api/fincas/{LA_ESPERANZA}", cambios, metodo="PUT").status_code == 200

    detalle = cliente.get(f"/api/lotes/{lote['_id']}").get_json()["lote"]
    assert detalle["origen"] == ORIGEN_LA_ESPERANZA
    assert bd_limpia.lotes.find_one()["origen"] == ORIGEN_LA_ESPERANZA
    # Un lote nuevo sí toma los datos actuales de la finca.
    nuevo = _crear(cliente).get_json()["lote"]
    assert nuevo["origen"]["finca"] == "La Esperanza Alta"
    assert nuevo["origen"]["altura_msnm"] == 1900


# ---------- Validación ----------


@pytest.mark.parametrize("campo", ["productor_id", "codigo", "estado", "origen", "_id", "creado_en", "etapas"])
def test_campos_que_pone_el_backend_se_rechazan(cliente, productor, bd_limpia, campo):
    respuesta = enviar(cliente, "/api/lotes", {**_nuevo(), campo: "x"})
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"][campo] == "Campo no permitido."
    assert bd_limpia.lotes.count_documents({}) == 0


def test_productor_id_ajeno_en_el_cuerpo_no_se_cuela(cliente, productor, otro, bd_limpia):
    _, rosa_id, _ = otro
    respuesta = enviar(cliente, "/api/lotes", {**_nuevo(), "productor_id": str(rosa_id)})
    assert respuesta.status_code == 400
    assert bd_limpia.lotes.count_documents({"productor_id": rosa_id}) == 0


@pytest.mark.parametrize(
    "datos",
    [{"$where": "1"}, {"finca_id": {"$ne": None}}, {"kg_cereza": {"$gt": 0}}],
    ids=["operador en la raíz", "operador en finca_id", "operador en kilos"],
)
def test_operadores_se_rechazan(cliente, productor, bd_limpia, datos):
    assert enviar(cliente, "/api/lotes", {**_nuevo(), **datos}).status_code == 400
    assert bd_limpia.lotes.count_documents({}) == 0


@pytest.mark.parametrize(
    "campo,valor",
    [
        ("proceso", "fermentado"),
        ("proceso", "Lavado"),
        ("variedad", "geisha"),
        ("kg_cereza", 0),
        ("kg_cereza", -5),
        ("kg_cereza", 100000.01),
        ("kg_cereza", 860.123),
        ("kg_cereza", "860"),
        ("kg_cereza", True),
        ("porcentaje_madura", 120),
        ("porcentaje_madura", -1),
        ("porcentaje_madura", 88.555),
        ("fecha_inicio", "18/11/2026"),
        ("fecha_inicio", "2026-02-30"),
        ("fecha_inicio", 20261118),
        ("finca_id", "no-es-un-id"),
        ("finca_id", ""),
    ],
)
def test_datos_invalidos_responden_400(cliente, productor, bd_limpia, campo, valor):
    respuesta = _crear(cliente, **{campo: valor})
    assert respuesta.status_code == 400
    assert campo in respuesta.get_json()["campos"]
    assert bd_limpia.lotes.count_documents({}) == 0


def test_mensajes_de_rango(cliente, productor):
    campos = _crear(cliente, kg_cereza=0, porcentaje_madura=120).get_json()["campos"]
    assert campos["kg_cereza"] == "Debe ser mayor que 0."
    assert campos["porcentaje_madura"] == "Debe ser como máximo 100."


@pytest.mark.parametrize("campo", ["finca_id", "variedad", "proceso", "fecha_inicio", "kg_cereza", "porcentaje_madura"])
def test_campos_obligatorios(cliente, productor, bd_limpia, campo):
    respuesta = enviar(cliente, "/api/lotes", {k: v for k, v in _nuevo().items() if k != campo})
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"][campo] == "Este campo es obligatorio."


def test_fecha_de_inicio_futura(cliente, productor, bd_limpia):
    manana = (fechas.hoy_colombia() + timedelta(days=1)).isoformat()
    respuesta = _crear(cliente, fecha_inicio=manana, fecha_fin=None)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"]["fecha_inicio"] == "La fecha no puede ser futura."


def test_fecha_de_fin_futura(cliente, productor, bd_limpia):
    manana = (fechas.hoy_colombia() + timedelta(days=1)).isoformat()
    respuesta = _crear(cliente, fecha_fin=manana)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"]["fecha_fin"] == "La fecha no puede ser futura."


# 21:30 del 3 de diciembre en Colombia: en UTC ya es el 4 (paso 2H).
NOCHE_EN_COLOMBIA = datetime(2026, 12, 4, 2, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("instante", "dia"),
    [
        (NOCHE_EN_COLOMBIA, date(2026, 12, 3)),
        (datetime(2026, 12, 4, 4, 59, tzinfo=timezone.utc), date(2026, 12, 3)),
        (datetime(2026, 12, 4, 5, 0, tzinfo=timezone.utc), date(2026, 12, 4)),
    ],
    ids=["21:30 en Colombia", "23:59 en Colombia", "medianoche en Colombia"],
)
def test_hoy_es_el_dia_de_colombia_no_el_de_utc(monkeypatch, instante, dia):
    monkeypatch.setattr(fechas, "ahora_utc", lambda: instante)
    assert fechas.hoy_colombia() == dia


def test_de_noche_manana_en_colombia_es_futuro_aunque_en_utc_sea_hoy(cliente, productor, bd_limpia, monkeypatch):
    """A las 21:30 del 3 en Colombia (02:30Z del 4), el 4 es futuro y el 3 es hoy."""
    monkeypatch.setattr(fechas, "ahora_utc", lambda: NOCHE_EN_COLOMBIA)
    respuesta = _crear(cliente, fecha_inicio="2026-12-03", fecha_fin="2026-12-04")
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"] == {"fecha_fin": "La fecha no puede ser futura."}
    assert bd_limpia.lotes.count_documents({}) == 0
    respuesta = _crear(cliente, fecha_inicio="2026-12-03", fecha_fin="2026-12-03")
    assert respuesta.status_code == 201, respuesta.get_json()


def test_fecha_de_fin_anterior_al_inicio(cliente, productor, bd_limpia):
    respuesta = _crear(cliente, fecha_inicio=_dias_atras(1), fecha_fin=_dias_atras(3))
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"]["fecha_fin"] == "Debe ser igual o posterior a la fecha de inicio."
    assert bd_limpia.lotes.count_documents({}) == 0


def test_cuerpo_que_no_es_objeto(cliente, productor):
    assert enviar(cliente, "/api/lotes", [_nuevo()]).status_code == 400


# ---------- Aislamiento entre productores ----------


def test_finca_ajena_responde_igual_que_una_inexistente(cliente, productor, otro, bd_limpia):
    _, _, finca_rosa = otro
    ajena = _crear(cliente, finca_id=str(finca_rosa))
    inexistente = _crear(cliente, finca_id=ID_FALSO)
    assert ajena.status_code == inexistente.status_code == 404
    assert ajena.get_json() == inexistente.get_json() == {"error": "No se encontró la finca."}
    assert bd_limpia.lotes.count_documents({}) == 0


def test_cada_productor_ve_solo_sus_lotes(cliente, productor, otro, bd_limpia):
    propio = _crear(cliente).get_json()["lote"]["_id"]
    _lote_de_rosa(bd_limpia, otro, codigo="CAU-2026-0161")
    datos = cliente.get("/api/lotes").get_json()
    assert [lote["_id"] for lote in datos["lotes"]] == [propio]
    assert datos["total"] == datos["total_general"] == 1

    cliente_b, _, _ = otro
    de_rosa = cliente_b.get("/api/lotes").get_json()["lotes"]
    assert [lote["codigo"] for lote in de_rosa] == ["CAU-2026-0161"]


def test_lote_ajeno_responde_igual_que_uno_inexistente(cliente, productor, otro, bd_limpia):
    ajeno = _lote_de_rosa(bd_limpia, otro, codigo="CAU-2026-0161")
    respuesta_ajeno = cliente.get(f"/api/lotes/{ajeno}")
    respuesta_falso = cliente.get(f"/api/lotes/{ID_FALSO}")
    assert respuesta_ajeno.status_code == respuesta_falso.status_code == 404
    assert respuesta_ajeno.get_json() == respuesta_falso.get_json() == {"error": "No se encontró el lote."}


def test_no_se_elimina_un_lote_ajeno(cliente, productor, otro, bd_limpia):
    ajeno = _lote_de_rosa(bd_limpia, otro, codigo="CAU-2026-0161")
    respuesta = enviar(cliente, f"/api/lotes/{ajeno}", metodo="DELETE")
    assert respuesta.status_code == 404
    assert respuesta.get_json() == {"error": "No se encontró el lote."}
    assert bd_limpia.lotes.count_documents({"_id": ajeno}) == 1


@pytest.mark.parametrize("cual", ["ajeno", "inexistente", "mal formado"])
def test_pagina_de_detalle_404(cliente, productor, otro, bd_limpia, cual):
    ruta = {
        "ajeno": f"/lotes/{_lote_de_rosa(bd_limpia, otro, codigo='CAU-2026-0161')}",
        "inexistente": f"/lotes/{ID_FALSO}",
        "mal formado": "/lotes/no-es-un-id",
    }[cual]
    respuesta = cliente.get(ruta)
    assert respuesta.status_code == 404
    assert "Esta página no existe" in respuesta.get_data(as_text=True)


def test_filtro_por_finca_ajena_no_muestra_nada(cliente, productor, otro, bd_limpia):
    _, _, finca_rosa = otro
    _lote_de_rosa(bd_limpia, otro, codigo="CAU-2026-0161")
    datos = cliente.get(f"/api/lotes?finca_id={finca_rosa}").get_json()
    assert datos["lotes"] == []


def test_id_mal_formado_en_la_api_responde_400(cliente, productor):
    assert cliente.get("/api/lotes/no-es-un-id").status_code == 400
    assert enviar(cliente, "/api/lotes/no-es-un-id", metodo="DELETE").status_code == 400


# ---------- Lista y filtros ----------


@pytest.fixture
def varios(bd_limpia, otro):
    """Cinco lotes: cuatro de Aurelio (dos fincas) y uno de Rosa, con distinta actividad."""
    d = datos_ejemplo
    ids = {
        "0147": _insertar_lote(bd_limpia, d.lote_0147_en_venta),
        "0139": _insertar_lote(bd_limpia, d.lote_0147_vendido, codigo="CAU-2026-0139", actualizado_en=d.utc(2026, 9, 30)),
        "0152": _insertar_lote(bd_limpia, d.lote_0152_honey),
        "0158": _insertar_lote(bd_limpia, d.lote_0158_natural),
        "0161": _lote_de_rosa(
            bd_limpia, otro, base=d.lote_0158_natural, codigo="CAU-2026-0161", proceso="natural",
            estado="listo_para_cata", actualizado_en=d.utc(2026, 11, 10),
        ),
    }
    return ids


def _codigos(respuesta):
    assert respuesta.status_code == 200, respuesta.get_json()
    return [lote["codigo"] for lote in respuesta.get_json()["lotes"]]


def test_lista_del_administrador(cliente, admin, varios):
    datos = cliente.get("/api/lotes").get_json()
    # Del más reciente al más antiguo por última actividad.
    assert [lote["codigo"] for lote in datos["lotes"]] == [
        "CAU-2026-0158", "CAU-2026-0152", "CAU-2026-0147", "CAU-2026-0161", "CAU-2026-0139",
    ]
    assert datos["total"] == datos["total_general"] == 5
    honey = next(lote for lote in datos["lotes"] if lote["codigo"] == "CAU-2026-0152")
    assert honey == {
        "_id": str(varios["0152"]),
        "codigo": "CAU-2026-0152",
        "finca": "La Esperanza",
        "municipio": "Cajibío",
        "proceso": "honey",
        "tipo_honey": "rojo",
        "estado": "en_proceso",
        "etapa_actual": {"etapa": "secado", "estado": "en_curso"},
        "actualizado_en": "2026-11-19T14:00:00Z",
        "productor": "Aurelio Muñoz Daza",
    }


def test_la_lista_del_productor_no_trae_productor(cliente, productor, varios):
    datos = cliente.get("/api/lotes").get_json()
    assert datos["total_general"] == 4
    assert all("productor" not in lote for lote in datos["lotes"])


@pytest.mark.parametrize(
    "consulta,esperados",
    [
        ("municipio=Inzá", ["CAU-2026-0161"]),
        ("proceso=natural", ["CAU-2026-0158", "CAU-2026-0161"]),
        ("estado=vendido", ["CAU-2026-0139"]),
        ("estado=activos", ["CAU-2026-0158", "CAU-2026-0152", "CAU-2026-0147", "CAU-2026-0161"]),
        ("estado=listo_para_cata&municipio=Inzá", ["CAU-2026-0161"]),
        ("q=cau-2026-015", ["CAU-2026-0158", "CAU-2026-0152"]),
        ("q=0147", ["CAU-2026-0147"]),
        ("q=rosa elvira", ["CAU-2026-0161"]),
        ("q=.*", []),
        ("proceso=honey&estado=vendido", []),
    ],
)
def test_filtros_del_administrador(cliente, admin, varios, consulta, esperados):
    respuesta = cliente.get(f"/api/lotes?{consulta}")
    assert _codigos(respuesta) == esperados
    assert respuesta.get_json()["total"] == len(esperados)
    assert respuesta.get_json()["total_general"] == 5


@pytest.mark.parametrize(
    "consulta,esperados",
    [
        (f"finca_id={datos_ejemplo.ID_FINCA_EL_MIRADOR}", ["CAU-2026-0158"]),
        ("proceso=lavado", ["CAU-2026-0147", "CAU-2026-0139"]),
        ("estado=activos", ["CAU-2026-0158", "CAU-2026-0152", "CAU-2026-0147"]),
        ("q=0139", ["CAU-2026-0139"]),
        # El productor busca solo por código: su nombre no es un criterio.
        ("q=Aurelio", []),
        ("q=0161", []),
    ],
)
def test_filtros_del_productor(cliente, productor, varios, consulta, esperados):
    assert _codigos(cliente.get(f"/api/lotes?{consulta}")) == esperados


@pytest.mark.parametrize(
    "consulta",
    ["estado=perdido", "proceso=fermentado", "municipio=Bogotá", f"q={'x' * 41}", "productor_id=1", "finca_id=1", "$where=1"],
)
def test_filtros_invalidos_del_administrador(cliente, admin, consulta):
    assert cliente.get(f"/api/lotes?{consulta}").status_code == 400


@pytest.mark.parametrize("consulta", ["municipio=Cajibío", "productor_id=1", "finca_id=no-es-un-id", "estado=perdido"])
def test_filtros_invalidos_del_productor(cliente, productor, consulta):
    assert cliente.get(f"/api/lotes?{consulta}").status_code == 400


def test_lista_vacia(cliente, productor):
    assert cliente.get("/api/lotes").get_json() == {"lotes": [], "total": 0, "total_general": 0}


# ---------- Etapa actual (datos calculados) ----------


def _con(base, **cambios):
    lote = base()
    lote.update(cambios)
    return lote


def _solo_cosecha():
    lote = datos_ejemplo.lote_0158_natural()
    del lote["etapas"]["beneficio"]
    return lote


def _beneficio_en_curso():
    lote = datos_ejemplo.lote_0158_natural()
    lote["etapas"]["beneficio"] = {"estado": "en_curso", "fecha_inicio": datos_ejemplo.utc(2026, 11, 18)}
    return lote


def _listo_para_cata():
    lote = datos_ejemplo.lote_0152_honey()
    lote["estado"] = "listo_para_cata"
    lote["etapas"]["secado"].update(
        estado="completada", fecha_fin=datos_ejemplo.utc(2026, 11, 20), humedad_final=11.0, kg_pergamino_seco=236.0
    )
    return lote


def _catado():
    lote = datos_ejemplo.lote_0147_en_venta()
    del lote["etapas"]["venta"]
    lote["estado"] = "catado"
    return lote


@pytest.mark.parametrize(
    "lote,esperado,completadas",
    [
        (_solo_cosecha(), {"etapa": "beneficio", "estado": "pendiente"}, 1),
        (_beneficio_en_curso(), {"etapa": "beneficio", "estado": "en_curso"}, 1),
        (datos_ejemplo.lote_0158_natural(), {"etapa": "secado", "estado": "pendiente"}, 2),
        (datos_ejemplo.lote_0152_honey(), {"etapa": "secado", "estado": "en_curso"}, 2),
        (_listo_para_cata(), {"etapa": "secado", "estado": "completada"}, 3),
        (_catado(), {"etapa": "venta", "estado": "pendiente"}, 3),
        (datos_ejemplo.lote_0147_en_venta(), {"etapa": "venta", "estado": "en_curso"}, 3),
        (datos_ejemplo.lote_0147_vendido(), {"etapa": "venta", "estado": "completada"}, 4),
    ],
    ids=["solo cosecha", "beneficio en curso", "beneficio completado", "secado en curso",
         "listo para cata", "catado", "venta en curso", "vendido"],
)
def test_etapa_actual(lote, esperado, completadas):
    assert servicio_lotes.etapa_actual(lote) == esperado
    assert servicio_lotes.etapas_completadas(lote) == completadas


# ---------- Detalle ----------


def test_detalle_del_productor(cliente, productor, bd_limpia):
    lote_id = _insertar_lote(bd_limpia, datos_ejemplo.lote_0152_honey)
    lote = cliente.get(f"/api/lotes/{lote_id}").get_json()["lote"]
    assert lote["codigo"] == "CAU-2026-0152"
    assert lote["origen"] == ORIGEN_LA_ESPERANZA
    assert lote["etapas"]["secado"]["humedad_final"] == 13.4
    assert lote["etapa_actual"] == {"etapa": "secado", "estado": "en_curso"}
    assert lote["se_puede_eliminar"] is True
    assert "productor_id" not in lote and "finca_id" not in lote


def test_el_administrador_ve_cualquier_lote_pero_no_puede_eliminarlo(cliente, admin, otro, bd_limpia):
    # Sin cata ni venta: para el dueño sería eliminable; para el administrador, nunca.
    lote_id = _lote_de_rosa(bd_limpia, otro, codigo="CAU-2026-0161")
    respuesta = cliente.get(f"/api/lotes/{lote_id}")
    assert respuesta.status_code == 200
    lote = respuesta.get_json()["lote"]
    assert "cata" not in lote and "venta" not in lote["etapas"]
    assert lote["se_puede_eliminar"] is False
    assert 'id="boton-eliminar"' not in cliente.get(f"/lotes/{lote_id}").get_data(as_text=True)


@pytest.mark.parametrize(
    "base", [datos_ejemplo.lote_0147_en_venta, _catado], ids=["con cata y venta", "con cata"]
)
def test_con_cata_o_venta_no_se_puede_eliminar(cliente, productor, bd_limpia, base):
    lote_id = _insertar_lote(bd_limpia, base)
    assert cliente.get(f"/api/lotes/{lote_id}").get_json()["lote"]["se_puede_eliminar"] is False


# ---------- Eliminar ----------


def test_el_dueno_elimina_su_lote(cliente, productor, bd_limpia):
    lote = _crear(cliente).get_json()["lote"]
    respuesta = enviar(cliente, f"/api/lotes/{lote['_id']}", metodo="DELETE")
    assert respuesta.status_code == 204
    assert bd_limpia.lotes.count_documents({}) == 0
    # La segunda vez ya no existe.
    assert enviar(cliente, f"/api/lotes/{lote['_id']}", metodo="DELETE").status_code == 404


def _sin_cata_con_venta():
    lote = datos_ejemplo.lote_0147_en_venta()
    del lote["cata"]
    return lote


@pytest.mark.parametrize(
    "base",
    [datos_ejemplo.lote_0147_en_venta, _catado, _sin_cata_con_venta, datos_ejemplo.lote_0147_vendido],
    ids=["cata y venta", "solo cata", "solo venta", "vendido"],
)
def test_con_cata_o_venta_responde_409_y_no_borra(cliente, productor, bd_limpia, base):
    lote_id = _insertar_lote(bd_limpia, base)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = enviar(cliente, f"/api/lotes/{lote_id}", metodo="DELETE")
    assert respuesta.status_code == 409
    assert respuesta.get_json() == {
        "error": "Este lote ya tiene cata o venta y no se puede eliminar.",
        "codigo": "no_se_puede_eliminar",
    }
    assert bd_limpia.lotes.find_one({"_id": lote_id}) == antes


def test_si_la_cata_llega_antes_del_borrado_no_se_borra(cliente, productor, bd_limpia):
    """La pantalla mostraba «Eliminar», pero la cata se registró antes: el filtro del delete_one ya no coincide."""
    lote_id = _insertar_lote(bd_limpia, _listo_para_cata)
    bd_limpia.lotes.update_one(
        {"_id": lote_id},
        {"$set": {"cata": datos_ejemplo.lote_0147_en_venta()["cata"], "estado": "catado"}},
    )
    assert enviar(cliente, f"/api/lotes/{lote_id}", metodo="DELETE").status_code == 409
    assert bd_limpia.lotes.count_documents({"_id": lote_id}) == 1


# ---------- Páginas ----------


def test_pagina_mis_lotes(cliente, productor):
    texto = cliente.get("/lotes").get_data(as_text=True)
    assert "Mis lotes" in texto
    assert "Próximamente" not in texto
    assert 'href="/lotes/registrar"' in texto
    assert 'id="filtro-finca"' in texto
    assert 'id="filtro-municipio"' not in texto
    assert "js/paginas/lotes.js" in texto


def test_pagina_lotes_del_administrador(cliente, admin):
    texto = cliente.get("/lotes").get_data(as_text=True)
    assert "Próximamente" not in texto
    assert 'href="/lotes/registrar"' not in texto
    assert 'id="filtro-municipio"' in texto
    assert '<option value="Inzá">' in texto
    assert 'id="filtro-finca"' not in texto


def test_el_buscador_lateral_llena_la_busqueda(cliente, productor):
    texto = cliente.get("/lotes?q=CAU-2026").get_data(as_text=True)
    assert re.search(r'id="filtro-q"[^>]*value="CAU-2026"', texto)


def test_la_busqueda_se_escapa_y_se_recorta(cliente, productor):
    texto = cliente.get('/lotes?q="><script>alert(1)</script>').get_data(as_text=True)
    assert "<script>alert(1)" not in texto
    largo = cliente.get(f"/lotes?q={'9' * 60}").get_data(as_text=True)
    assert f'value="{"9" * 40}"' in largo


def test_pagina_registrar_lote(cliente, productor):
    texto = cliente.get("/lotes/registrar").get_data(as_text=True)
    assert "Registrar lote" in texto
    assert "Próximamente" not in texto
    assert "js/paginas/registrar_lote.js" in texto
    assert 'href="/fincas/registrar"' in texto


def test_pagina_de_detalle_del_productor(cliente, productor, bd_limpia):
    lote_id = _insertar_lote(bd_limpia, datos_ejemplo.lote_0158_natural)
    texto = cliente.get(f"/lotes/{lote_id}").get_data(as_text=True)
    assert f'data-lote-id="{lote_id}"' in texto
    assert 'id="boton-eliminar"' in texto
    assert "Editar lote" not in texto
    # El menú marca «Todos mis lotes» como la sección actual.
    assert re.search(r'href="/lotes"[^>]*aria-current="page"', texto)


def test_el_menu_del_administrador_no_tiene_registro(cliente, admin):
    texto = cliente.get("/lotes").get_data(as_text=True)
    assert 'href="/etapas/registrar"' not in texto
    assert 'href="/lotes/registrar"' not in texto
