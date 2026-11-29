"""Cata a ciegas (paso 5; flujos.md, caso 8).

Todos los catadores ven todos los lotes listos para cata, siempre a ciegas:
ninguna respuesta del catador (lista, detalle, búsqueda, escritura ni errores)
lleva el productor, la finca, la vereda, el municipio ni la altura. Registrar
la cata es atómico: la condición va en el filtro del update_one y el lote pasa
a `catado` en la misma escritura. El administrador consulta las catas en solo
lectura y el productor las ve en el detalle de sus lotes.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from bson import ObjectId

from aplicacion.servicios import catas as servicio_catas
from aplicacion.servicios.usuarios import crear_usuario
from aplicacion.utilidades import fechas
from pruebas import datos_ejemplo
from pruebas.conftest import (
    CONTRASENA_PRUEBA,
    crear_cuenta_de_productor,
    crear_productor_prueba,
    crear_usuario_prueba,
    enviar,
    iniciar,
    nuevo_cliente,
    token_csrf,
)
from pruebas.test_etapas import _crear_lote, _guardar, _listo, _secado, _tipo

ID_FALSO = str(ObjectId())
CATA = {"puntaje": 84.5, "notas": ["panela", "caramelo", "chocolate"], "observaciones": "Cuerpo redondo, acidez media."}

# Claves que nunca pueden llegarle al catador, a ninguna profundidad.
CLAVES_PROHIBIDAS = {"origen", "productor", "productor_id", "finca", "finca_id", "vereda", "municipio", "altura_msnm"}


def _ruta(lote_id):
    return f"/api/catas/{lote_id}"


def _catar(cliente, lote_id, datos=None, token=None):
    return enviar(cliente, _ruta(lote_id), CATA if datos is None else datos, token=token)


@pytest.fixture
def productor(app, bd_limpia):
    """Aurelio, con su finca La Esperanza y su propia sesión. Devuelve su cliente."""
    crear_usuario_prueba(bd_limpia, "productor")
    bd_limpia.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    cliente_p = nuevo_cliente(app, ip="10.80.0.1")
    assert iniciar(cliente_p, "productor@ejemplo.co").status_code == 200
    return cliente_p


@pytest.fixture
def listo(productor):
    """Un lote de Aurelio recién llegado a listo_para_cata."""
    return _listo(productor)


@pytest.fixture
def catador(cliente, bd_limpia):
    """Un catador con la sesión iniciada en `cliente`. Devuelve su _id."""
    usuario_id = crear_usuario_prueba(bd_limpia, "catador")
    assert iniciar(cliente, "catador@ejemplo.co").status_code == 200
    return usuario_id


def _entrar_como(app, bd, rol, ip):
    """Otro usuario con su propia sesión. Un productor nuevo es Rosa (Aurelio ya existe)."""
    correo = f"{rol}-{ip}@ejemplo.co"
    if rol == "productor":
        crear_cuenta_de_productor(bd, crear_productor_prueba(bd), correo)
    else:
        crear_usuario_prueba(bd, rol, correo=correo)
    cliente_r = nuevo_cliente(app, ip=ip)
    assert iniciar(cliente_r, correo).status_code == 200
    return cliente_r


def _sin_cambios(bd, lote_id, antes):
    assert bd.lotes.find_one({"_id": lote_id}) == antes


# ---------- Caso feliz ----------


def test_registrar_la_cata(cliente, catador, listo, bd_limpia):
    antes = bd_limpia.lotes.find_one({"_id": listo})
    respuesta = _catar(cliente, listo)
    assert respuesta.status_code == 200, respuesta.get_json()

    lote = bd_limpia.lotes.find_one({"_id": listo})
    assert lote["estado"] == "catado"
    assert lote["actualizado_en"] > antes["actualizado_en"]
    cata = lote["cata"]
    assert cata["puntaje"] == 84.5
    assert cata["clasificacion"] == "muy_bueno"
    assert cata["notas"] == ["panela", "caramelo", "chocolate"]
    assert cata["observaciones"] == "Cuerpo redondo, acidez media."
    assert cata["catador_id"] == catador
    assert cata["catador_nombre"] == "Persona catador"
    assert cata["fecha"] == lote["actualizado_en"]
    for campo, tipo in {
        "cata.puntaje": "double",
        "cata.notas": "array",
        "cata.fecha": "date",
        "cata.catador_id": "objectId",
        "cata.clasificacion": "string",
    }.items():
        assert _tipo(bd_limpia, listo, campo) == tipo, campo
    # El resto del lote no cambia.
    for campo in ("etapas", "origen", "productor_id", "finca_id", "codigo", "proceso"):
        assert lote[campo] == antes[campo]

    cuerpo = respuesta.get_json()["lote"]
    assert cuerpo["codigo"] == lote["codigo"]
    assert cuerpo["cata"]["clasificacion"] == "muy_bueno"


def test_un_puntaje_entero_se_guarda_como_double(cliente, catador, listo, bd_limpia):
    assert _catar(cliente, listo, {"puntaje": 85}).status_code == 200
    assert _tipo(bd_limpia, listo, "cata.puntaje") == "double"
    cata = bd_limpia.lotes.find_one({"_id": listo})["cata"]
    assert cata["clasificacion"] == "excelente"
    # Sin notas ni observaciones: notas vacías y sin el campo observaciones.
    assert cata["notas"] == []
    assert "observaciones" not in cata


@pytest.mark.parametrize(
    "puntaje,clasificacion",
    [
        (0, "no_especial"),
        (79.99, "no_especial"),
        (80, "muy_bueno"),
        (84.99, "muy_bueno"),
        (85, "excelente"),
        (89.99, "excelente"),
        (90, "excepcional"),
        (100, "excepcional"),
    ],
)
def test_clasificacion_en_los_limites(puntaje, clasificacion):
    assert servicio_catas.clasificar(float(puntaje)) == clasificacion


@pytest.mark.parametrize("puntaje,clasificacion", [(79.99, "no_especial"), (90, "excepcional")])
def test_la_clasificacion_la_calcula_el_servidor(cliente, catador, listo, bd_limpia, puntaje, clasificacion):
    assert _catar(cliente, listo, {"puntaje": puntaje}).status_code == 200
    assert bd_limpia.lotes.find_one({"_id": listo})["cata"]["clasificacion"] == clasificacion


# ---------- Datos inválidos ----------


@pytest.mark.parametrize(
    "datos",
    [
        {"puntaje": 100.01},
        {"puntaje": -1},
        {"puntaje": 84.567},
        {"puntaje": "85"},
        {"puntaje": True},
        {"puntaje": None},
        {},
        {"puntaje": 85, "notas": ["panela", "panela"]},
        {"puntaje": 85, "notas": ["mango"]},
        {"puntaje": 85, "notas": "panela"},
        {"puntaje": 85, "notas": ["panela", "citrico", "caramelo", "chocolate", "frutos_rojos", "floral", "panela"]},
        {"puntaje": 85, "observaciones": "x" * 1001},
        {"puntaje": 85, "observaciones": 3},
    ],
)
def test_datos_invalidos_responden_400_sin_cambios(cliente, catador, listo, bd_limpia, datos):
    antes = bd_limpia.lotes.find_one({"_id": listo})
    respuesta = _catar(cliente, listo, datos)
    assert respuesta.status_code == 400
    _sin_cambios(bd_limpia, listo, antes)


def test_nan_se_rechaza(cliente, catador, listo, bd_limpia):
    respuesta = cliente.post(
        _ruta(listo),
        data='{"puntaje": NaN}',
        content_type="application/json",
        headers={"X-CSRFToken": token_csrf(cliente)},
    )
    assert respuesta.status_code == 400
    assert bd_limpia.lotes.find_one({"_id": listo})["estado"] == "listo_para_cata"


def test_las_seis_notas_y_mil_caracteres_se_aceptan(cliente, catador, listo, bd_limpia):
    notas = ["panela", "citrico", "caramelo", "chocolate", "frutos_rojos", "floral"]
    assert _catar(cliente, listo, {"puntaje": 88, "notas": notas, "observaciones": "x" * 1000}).status_code == 200


# ---------- Observaciones en la cuenta de demostración (200 caracteres) ----------


@pytest.fixture
def catador_demo(cliente, bd_limpia):
    """Un catador con es_demo y la sesión iniciada en `cliente`."""
    usuario_id = crear_usuario(
        bd_limpia, nombre="Catadora demo", correo="catadora-demo@ejemplo.co", contrasena=CONTRASENA_PRUEBA,
        rol="catador", debe_cambiar=False, es_demo=True,
    )
    assert iniciar(cliente, "catadora-demo@ejemplo.co").status_code == 200
    return usuario_id


def test_demo_con_201_caracteres_responde_400_en_el_campo(cliente, catador_demo, listo, bd_limpia):
    antes = bd_limpia.lotes.find_one({"_id": listo})
    respuesta = _catar(cliente, listo, {"puntaje": 85, "observaciones": "x" * 201})
    assert respuesta.status_code == 400
    assert respuesta.get_json()["campos"]["observaciones"] == "Puede tener como máximo 200 caracteres."
    _sin_cambios(bd_limpia, listo, antes)


def test_demo_con_200_caracteres_se_acepta(cliente, catador_demo, listo, bd_limpia):
    assert _catar(cliente, listo, {"puntaje": 85, "observaciones": "x" * 200}).status_code == 200
    assert bd_limpia.lotes.find_one({"_id": listo})["cata"]["observaciones"] == "x" * 200


def test_el_formulario_trae_el_maxlength_de_la_cuenta_demo(cliente, catador_demo, listo):
    pagina = cliente.get(f"/catas/pendientes/{listo}").get_data(as_text=True)
    assert 'id="observaciones" name="observaciones" maxlength="200"' in pagina


def test_el_formulario_trae_el_maxlength_de_la_cuenta_normal(cliente, catador, listo):
    pagina = cliente.get(f"/catas/pendientes/{listo}").get_data(as_text=True)
    assert 'id="observaciones" name="observaciones" maxlength="1000"' in pagina


@pytest.mark.parametrize(
    "extra",
    [
        {"clasificacion": "excepcional"},
        {"catador_id": str(ObjectId())},
        {"catador_nombre": "Otra persona"},
        {"fecha": "2026-01-01"},
        {"estado": "vendido"},
        {"$set": {"estado": "vendido"}},
        {"a.b": 1},
    ],
)
def test_campos_del_backend_y_operadores_se_rechazan(cliente, catador, listo, bd_limpia, extra):
    antes = bd_limpia.lotes.find_one({"_id": listo})
    assert _catar(cliente, listo, {**CATA, **extra}).status_code == 400
    _sin_cambios(bd_limpia, listo, antes)


def test_cuerpo_que_no_es_objeto(cliente, catador, listo):
    assert _catar(cliente, listo, ["puntaje"]).status_code == 400


# ---------- Transiciones ----------


def test_un_lote_en_proceso_no_se_cata(cliente, catador, productor, bd_limpia):
    lote_id = _crear_lote(productor)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _catar(cliente, lote_id)
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "Este lote no está listo para cata."
    _sin_cambios(bd_limpia, lote_id, antes)


def test_un_lote_ya_catado_no_se_vuelve_a_catar(cliente, catador, listo, bd_limpia):
    assert _catar(cliente, listo).status_code == 200
    antes = bd_limpia.lotes.find_one({"_id": listo})
    respuesta = _catar(cliente, listo, {"puntaje": 95})
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "Este lote ya fue catado."
    _sin_cambios(bd_limpia, listo, antes)


def test_lote_inexistente_responde_404(cliente, catador):
    respuesta = _catar(cliente, ID_FALSO)
    assert respuesta.status_code == 404
    assert respuesta.get_json() == {"error": "No se encontró el lote."}


def test_id_mal_formado_responde_400(cliente, catador):
    assert _catar(cliente, "no-es-un-id").status_code == 400
    assert cliente.get("/api/catas/pendientes/no-es-un-id").status_code == 400


def test_catar_a_la_vez_solo_uno_gana(listo, bd_limpia):
    """Cinco catadores guardan la cata del mismo lote al mismo tiempo: exactamente uno escribe."""
    cantidad = 5
    catadores = [{"_id": ObjectId(), "nombre": f"Catador {i}", "rol": "catador"} for i in range(cantidad)]
    salida = threading.Barrier(cantidad)

    def catar(usuario):
        salida.wait()
        try:
            servicio_catas.registrar(bd_limpia, usuario, listo, {"puntaje": 86.25, "notas": ["citrico"]})
            return usuario["_id"], 200
        except servicio_catas.ErrorApi as error:
            return usuario["_id"], error.estado

    with ThreadPoolExecutor(max_workers=cantidad) as hilos:
        resultados = list(hilos.map(catar, catadores))

    estados = sorted(estado for _, estado in resultados)
    assert estados == [200, 409, 409, 409, 409]
    ganador = next(usuario_id for usuario_id, estado in resultados if estado == 200)
    lote = bd_limpia.lotes.find_one({"_id": listo})
    assert lote["estado"] == "catado"
    assert lote["cata"]["catador_id"] == ganador


def test_cinco_catas_simultaneas_por_la_api(app, listo, bd_limpia):
    """Lo mismo, con cinco catadores con sesión propia haciendo POST a la vez."""
    clientes = [_entrar_como(app, bd_limpia, "catador", f"10.81.0.{i}") for i in range(5)]
    tokens = [token_csrf(c) for c in clientes]
    salida = threading.Barrier(len(clientes))

    def catar(indice):
        salida.wait()
        return _catar(clientes[indice], listo, token=tokens[indice]).status_code

    with ThreadPoolExecutor(max_workers=len(clientes)) as hilos:
        estados = sorted(hilos.map(catar, range(len(clientes))))
    assert estados == [200, 409, 409, 409, 409]


# ---------- Relación con los pasos 4c y 4d ----------


def test_despues_de_la_cata_no_se_puede_eliminar(cliente, catador, productor, listo, bd_limpia):
    assert _catar(cliente, listo).status_code == 200
    respuesta = enviar(productor, f"/api/lotes/{listo}", metodo="DELETE")
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "Este lote ya tiene cata o venta y no se puede eliminar."
    assert bd_limpia.lotes.find_one({"_id": listo}) is not None


def test_despues_de_la_cata_las_etapas_no_cambian(cliente, catador, productor, listo, bd_limpia):
    assert _catar(cliente, listo).status_code == 200
    antes = bd_limpia.lotes.find_one({"_id": listo})
    assert _guardar(productor, listo, "secado", _secado()).status_code == 409
    _sin_cambios(bd_limpia, listo, antes)


def test_el_productor_ve_la_cata_en_el_detalle(cliente, catador, productor, listo):
    assert _catar(cliente, listo).status_code == 200
    lote = productor.get(f"/api/lotes/{listo}").get_json()["lote"]
    assert lote["estado"] == "catado"
    assert lote["cata"]["puntaje"] == 84.5
    assert lote["cata"]["catador_nombre"] == "Persona catador"
    assert lote["se_puede_eliminar"] is False
    assert lote["etapa_registrable"] == "venta"
    assert lote["etapa_actual"] == {"etapa": "venta", "estado": "pendiente"}


# ---------- Cata a ciegas ----------


def _claves(valor):
    """Todas las claves de un JSON, a cualquier profundidad."""
    if isinstance(valor, dict):
        for clave, interno in valor.items():
            yield clave
            yield from _claves(interno)
    elif isinstance(valor, list):
        for interno in valor:
            yield from _claves(interno)


def _valores(valor):
    if isinstance(valor, dict):
        for interno in valor.values():
            yield from _valores(interno)
    elif isinstance(valor, list):
        for interno in valor:
            yield from _valores(interno)
    else:
        yield valor


def _revisar_ciega(respuesta, identificadores, altura, descripcion):
    """Falla si la respuesta lleva una clave o un valor que identifique el origen."""
    texto = respuesta.get_data(as_text=True)
    for valor in identificadores:
        assert valor not in texto, f"{descripcion}: aparece «{valor}»"
    if respuesta.is_json:
        cuerpo = respuesta.get_json()
        prohibidas = CLAVES_PROHIBIDAS & set(_claves(cuerpo))
        assert not prohibidas, f"{descripcion}: claves {prohibidas}"
        assert altura not in list(_valores(cuerpo)), f"{descripcion}: aparece la altura"


def test_ninguna_respuesta_del_catador_identifica_el_origen(cliente, catador, listo, bd_limpia):
    lote = bd_limpia.lotes.find_one({"_id": listo})
    origen = lote["origen"]
    identificadores = [
        origen["finca"],
        origen["vereda"],
        origen["municipio"],
        origen["productor"],
        str(lote["productor_id"]),
        str(lote["finca_id"]),
    ]
    altura = origen["altura_msnm"]
    codigo = lote["codigo"]

    def revisar(respuesta, descripcion, estado):
        assert respuesta.status_code == estado, descripcion
        _revisar_ciega(respuesta, identificadores, altura, descripcion)

    # Antes de catar.
    revisar(cliente.get("/api/catas/pendientes"), "pendientes", 200)
    revisar(cliente.get(f"/api/catas/pendientes?q={codigo[-4:]}"), "pendientes con q", 200)
    revisar(cliente.get(f"/api/catas/pendientes/{listo}"), "detalle pendiente", 200)
    revisar(cliente.get(f"/api/catas/pendientes/{ID_FALSO}"), "detalle inexistente", 404)
    revisar(cliente.get("/api/catas/pendientes/no-es-un-id"), "id mal formado", 400)
    revisar(cliente.get("/catas/pendientes"), "página pendientes", 200)
    revisar(cliente.get(f"/catas/pendientes/{listo}"), "página del formulario", 200)
    revisar(cliente.get("/buscar?q=CAU"), "página buscar", 200)
    revisar(_catar(cliente, listo, {"puntaje": 101}), "cata inválida", 400)

    # Registrar y después.
    revisar(_catar(cliente, listo), "registrar cata", 200)
    revisar(_catar(cliente, listo), "cata repetida", 409)
    revisar(cliente.get(f"/api/catas/pendientes/{listo}"), "detalle ya catado", 404)
    revisar(cliente.get(f"/catas/pendientes/{listo}"), "página de un lote ya catado", 404)
    revisar(cliente.get("/api/catas/realizadas"), "realizadas", 200)
    revisar(cliente.get(f"/api/catas/realizadas?q={codigo}"), "realizadas con q", 200)
    revisar(cliente.get("/catas/realizadas"), "página realizadas", 200)

    # Y en el resto de sus pantallas.
    revisar(cliente.get("/panel"), "panel", 200)
    revisar(cliente.get("/api/panel"), "api del panel", 200)


def test_las_listas_del_catador_solo_tienen_campos_ciegos(cliente, catador, listo, bd_limpia):
    claves_lote = {"_id", "codigo", "proceso", "tipo_honey", "variedad", "humedad_final", "listo_desde", "muestra_g"}
    pendientes = cliente.get("/api/catas/pendientes").get_json()
    assert set(pendientes["lotes"][0]) == claves_lote
    assert set(pendientes["mas_antiguo"]) == claves_lote
    detalle = cliente.get(f"/api/catas/pendientes/{listo}").get_json()["lote"]
    assert set(detalle) == claves_lote
    assert detalle["muestra_g"] == 350
    assert detalle["humedad_final"] == 11.2

    assert _catar(cliente, listo).status_code == 200
    realizada = cliente.get("/api/catas/realizadas").get_json()["lotes"][0]
    assert set(realizada) == claves_lote | {"cata"}
    assert set(realizada["cata"]) == {"puntaje", "clasificacion", "notas", "fecha"}


def test_la_proyeccion_ciega_es_de_inclusion():
    assert all(valor == 1 for valor in servicio_catas.PROYECCION_CATA_CIEGA.values())
    assert all(valor == 1 for valor in servicio_catas.PROYECCION_CATA_REALIZADA.values())
    assert not any(campo.startswith(("origen", "productor", "finca")) for campo in servicio_catas.PROYECCION_CATA_REALIZADA)


# ---------- Listas y búsqueda ----------


def test_pendientes_del_mas_antiguo_al_mas_nuevo(cliente, catador, productor, bd_limpia):
    primero = _listo(productor)
    segundo = _listo(productor)
    bd_limpia.lotes.update_one(
        {"_id": segundo},
        {"$set": {"etapas.secado.fecha_fin": fechas.a_fecha_utc(fechas.hoy_colombia() - timedelta(days=5))}},
    )
    datos = cliente.get("/api/catas/pendientes").get_json()
    assert [lote["_id"] for lote in datos["lotes"]] == [str(segundo), str(primero)]
    assert datos["mas_antiguo"]["_id"] == str(segundo)
    assert datos["total"] == datos["total_general"] == 2


def test_solo_salen_los_lotes_listos(cliente, catador, productor, listo):
    _crear_lote(productor)  # en proceso: no sale
    datos = cliente.get("/api/catas/pendientes").get_json()
    assert [lote["_id"] for lote in datos["lotes"]] == [str(listo)]


def test_sin_lotes_por_catar(cliente, catador):
    datos = cliente.get("/api/catas/pendientes").get_json()
    assert datos == {"lotes": [], "total": 0, "total_general": 0, "mas_antiguo": None}


def test_buscar_por_codigo(cliente, catador, listo, bd_limpia):
    codigo = bd_limpia.lotes.find_one({"_id": listo})["codigo"]
    datos = cliente.get(f"/api/catas/pendientes?q={codigo[-4:]}").get_json()
    assert [lote["codigo"] for lote in datos["lotes"]] == [codigo]


@pytest.mark.parametrize("q", ["Aurelio", "Muñoz", "La Esperanza", "Cajib", "Siberia", ".*"])
def test_la_busqueda_no_encuentra_por_productor_ni_por_finca(cliente, catador, listo, q):
    for ruta in ("/api/catas/pendientes", "/api/catas/realizadas"):
        respuesta = cliente.get(ruta, query_string={"q": q})
        assert respuesta.status_code == 200
        assert respuesta.get_json()["lotes"] == [], (ruta, q)


@pytest.mark.parametrize("parametros", [{"q": "x" * 41}, {"productor": "Aurelio"}, {"estado": "catado"}])
def test_parametros_invalidos_de_busqueda(cliente, catador, parametros):
    assert cliente.get("/api/catas/pendientes", query_string=parametros).status_code == 400
    assert cliente.get("/api/catas/realizadas", query_string=parametros).status_code == 400


def test_realizadas_solo_muestra_las_catas_propias(app, cliente, catador, productor, bd_limpia):
    mio = _listo(productor)
    ajeno = _listo(productor)
    assert _catar(cliente, mio).status_code == 200
    otro = _entrar_como(app, bd_limpia, "catador", "10.82.0.1")
    assert _catar(otro, ajeno).status_code == 200

    mias = cliente.get("/api/catas/realizadas").get_json()
    assert [lote["_id"] for lote in mias["lotes"]] == [str(mio)]
    assert mias["total_general"] == 1
    # El lote catado por otro ya no está pendiente: 404 como uno inexistente.
    assert cliente.get(f"/api/catas/pendientes/{ajeno}").get_json() == {"error": "No se encontró el lote."}


def test_sin_catas_realizadas(cliente, catador):
    assert cliente.get("/api/catas/realizadas").get_json() == {"lotes": [], "total": 0, "total_general": 0}


def test_detalle_de_un_lote_no_listo_responde_404(cliente, catador, productor):
    en_proceso = _crear_lote(productor)
    respuesta = cliente.get(f"/api/catas/pendientes/{en_proceso}")
    inexistente = cliente.get(f"/api/catas/pendientes/{ID_FALSO}")
    assert respuesta.status_code == inexistente.status_code == 404
    assert respuesta.get_json() == inexistente.get_json()
    assert cliente.get(f"/catas/pendientes/{en_proceso}").status_code == 404
    assert cliente.get("/catas/pendientes/no-es-un-id").status_code == 404


# ---------- Administrador ----------


def test_el_administrador_ve_las_catas_con_su_origen(app, cliente, catador, productor, listo, bd_limpia):
    pendiente = _listo(productor)
    assert _catar(cliente, listo).status_code == 200
    admin = _entrar_como(app, bd_limpia, "administrador", "10.83.0.1")

    datos = admin.get("/api/catas").get_json()
    lote = bd_limpia.lotes.find_one({"_id": listo})
    assert datos["total"] == 1
    cata = datos["catas"][0]
    assert cata["lote_id"] == str(listo)
    assert cata["codigo"] == lote["codigo"]
    assert cata["finca"] == "La Esperanza"
    assert cata["productor"] == lote["origen"]["productor"]
    assert cata["puntaje"] == 84.5
    assert cata["catador"] == "Persona catador"
    assert datos["esperan_cata"]["lotes"] == 1
    assert datos["esperan_cata"]["mas_antiguo"] == bd_limpia.lotes.find_one({"_id": pendiente})["codigo"]
    assert admin.get("/catas").status_code == 200


def test_un_lote_en_venta_sigue_en_las_catas_del_administrador(app, cliente, catador, listo, bd_limpia):
    assert _catar(cliente, listo).status_code == 200
    # Lo que hará la venta (paso siguiente), escrito directamente en la base.
    bd_limpia.lotes.update_one(
        {"_id": listo},
        {"$set": {
            "estado": "en_venta",
            "etapas.venta": {
                "estado": "en_curso",
                "fecha_inicio": fechas.a_fecha_utc(fechas.hoy_colombia()),
                "comprador": "Exportadora Origen Andino",
                "precio_kg": 31200,
            },
        }},
    )
    admin = _entrar_como(app, bd_limpia, "administrador", "10.83.0.2")
    catas = admin.get("/api/catas").get_json()["catas"]
    assert [cata["lote_id"] for cata in catas] == [str(listo)]
    assert catas[0]["estado"] == "en_venta"


def test_catas_del_administrador_de_la_mas_reciente(app, cliente, catador, productor, bd_limpia):
    primero = _listo(productor)
    segundo = _listo(productor)
    assert _catar(cliente, primero).status_code == 200
    assert _catar(cliente, segundo).status_code == 200
    admin = _entrar_como(app, bd_limpia, "administrador", "10.83.0.3")
    catas = admin.get("/api/catas").get_json()["catas"]
    assert [cata["lote_id"] for cata in catas] == [str(segundo), str(primero)]


def test_sin_catas_el_administrador_ve_la_lista_vacia(cliente, admin):
    datos = cliente.get("/api/catas").get_json()
    assert datos == {"catas": [], "total": 0, "esperan_cata": {"lotes": 0, "mas_antiguo": None, "desde": None}}


# ---------- Roles, sesión y CSRF ----------

RUTAS_CATADOR = ["/api/catas/pendientes", "/api/catas/realizadas", f"/api/catas/pendientes/{ID_FALSO}"]
PAGINAS_CATADOR = ["/catas/pendientes", "/catas/realizadas", f"/catas/pendientes/{ID_FALSO}"]


@pytest.mark.parametrize("rol", ["administrador", "productor"])
def test_admin_y_productor_no_registran_catas(app, listo, bd_limpia, rol):
    antes = bd_limpia.lotes.find_one({"_id": listo})
    otro = _entrar_como(app, bd_limpia, rol, "10.84.0.1")
    respuesta = _catar(otro, listo)
    assert respuesta.status_code == 403
    _sin_cambios(bd_limpia, listo, antes)
    for ruta in RUTAS_CATADOR + PAGINAS_CATADOR:
        assert otro.get(ruta).status_code == 403, ruta


def test_el_productor_no_ve_las_catas_del_administrador(productor):
    assert productor.get("/api/catas").status_code == 403
    assert productor.get("/catas").status_code == 403


def test_el_catador_no_ve_las_catas_del_administrador(cliente, catador):
    assert cliente.get("/api/catas").status_code == 403
    assert cliente.get("/catas").status_code == 403


def test_el_catador_no_ve_los_lotes(cliente, catador, listo):
    assert cliente.get("/api/lotes").status_code == 403
    assert cliente.get(f"/api/lotes/{listo}").status_code == 403
    assert cliente.get(f"/lotes/{listo}").status_code == 403


def test_sin_sesion(cliente, listo, bd_limpia):
    assert _catar(cliente, listo).status_code == 401
    for ruta in RUTAS_CATADOR + ["/api/catas"]:
        assert cliente.get(ruta).status_code == 401, ruta
    for ruta in PAGINAS_CATADOR + ["/catas"]:
        respuesta = cliente.get(ruta)
        assert respuesta.status_code == 302, ruta
        assert respuesta.headers["Location"].endswith("/iniciar-sesion")
    assert bd_limpia.lotes.find_one({"_id": listo})["estado"] == "listo_para_cata"


def test_sesion_invalidada_responde_401(cliente, catador, listo, bd_limpia):
    token = token_csrf(cliente)
    bd_limpia.usuarios.update_one({"_id": catador}, {"$inc": {"version_sesion": 1}})
    assert _catar(cliente, listo, token=token).status_code == 401
    assert bd_limpia.lotes.find_one({"_id": listo})["estado"] == "listo_para_cata"


def test_catador_desactivado_pierde_el_acceso(cliente, catador, listo, bd_limpia):
    token = token_csrf(cliente)
    bd_limpia.usuarios.update_one({"_id": catador}, {"$set": {"activo": False}})
    assert _catar(cliente, listo, token=token).status_code == 401
    assert cliente.get("/api/catas/pendientes").status_code == 401


@pytest.mark.parametrize("token", [None, "token-inventado"], ids=["sin token", "token falso"])
def test_exige_csrf(cliente, catador, listo, bd_limpia, token):
    cabeceras = {"X-CSRFToken": token} if token else {}
    respuesta = cliente.post(_ruta(listo), json=CATA, headers=cabeceras)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    assert "cata" not in bd_limpia.lotes.find_one({"_id": listo})


# ---------- Páginas ----------


def test_paginas_del_catador(cliente, catador, listo, bd_limpia):
    codigo = bd_limpia.lotes.find_one({"_id": listo})["codigo"]
    formulario = cliente.get(f"/catas/pendientes/{listo}").get_data(as_text=True)
    assert codigo in formulario
    assert "CATA A CIEGAS" in formulario
    assert "No ves el productor ni la finca" in formulario
    assert "hasta guardar" not in formulario
    for ruta in ("/catas/pendientes", "/catas/realizadas", "/buscar"):
        pagina = cliente.get(ruta).get_data(as_text=True)
        assert "Próximamente" not in pagina, ruta


def test_las_plantillas_nuevas_no_tienen_estilos_ni_eventos_en_linea():
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent / "aplicacion"
    archivos = [
        raiz / "plantillas" / nombre
        for nombre in ("catas.html", "catas_pendientes.html", "registrar_cata.html", "catas_realizadas.html", "buscar_catador.html")
    ] + [
        raiz / "estaticos" / "js" / ruta
        for ruta in (
            "cata_ciega.js",
            "paginas/catas.js",
            "paginas/catas_pendientes.js",
            "paginas/registrar_cata.js",
            "paginas/catas_realizadas.js",
            "paginas/buscar_catador.js",
        )
    ]
    for archivo in archivos:
        texto = archivo.read_text(encoding="utf-8")
        for prohibido in ("innerHTML", "style=", "onclick", "eval(", "<style", "<script>"):
            assert prohibido not in texto, f"{archivo.name}: {prohibido}"
