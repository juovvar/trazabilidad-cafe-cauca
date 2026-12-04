"""Registrar la venta (paso 6; flujos.md, caso 9).

La venta es la cuarta etapa y exige la cata. Solo el productor dueño la
registra: guardarla en curso deja el lote `en_venta` y completarla, `vendido`,
en la misma escritura. La condición completa va en el filtro del update_one
(dueño, estado catado o en venta, secado completado, cata con fecha ≤ inicio
y venta inexistente o en curso). El total lo calcula el backend.
"""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from bson import ObjectId

from aplicacion.servicios import etapas as servicio_etapas
from aplicacion.utilidades import fechas
from pruebas.conftest import crear_usuario_prueba, enviar, iniciar, nuevo_cliente, token_csrf
from pruebas.test_etapas import (  # noqa: F401 (productor y otro son fixtures)
    NOCHE_EN_COLOMBIA,
    SECADO_COMPLETO,
    _crear_lote,
    _dia,
    _errores,
    _guardar,
    _medianoche_utc,
    _listo,
    _ruta,
    _sin_cambios,
    _tipo,
    otro,
    productor,
)

ID_FALSO = str(ObjectId())
SECO = SECADO_COMPLETO["kg_pergamino_seco"]  # 236 kg disponibles para vender
COMPRADOR = "Exportadora Origen Andino"
PRECIO = 31200
MENSAJE_SIN_CATA = "Primero la cata: el lote todavía no tiene cata."
MENSAJE_COMPLETADA = "Esta etapa ya está completada y no se puede cambiar."


def _venta(accion="completar", **cambios):
    """Venta del caso normal: empieza ayer (el día de la cata) y termina hoy."""
    datos = {"accion": accion, "fecha_inicio": _dia(1), "comprador": COMPRADOR, "precio_kg": PRECIO}
    if accion == "completar":
        datos["kg_vendidos"] = SECO
        datos["fecha_fin"] = _dia(0)
    datos.update(cambios)
    return {clave: valor for clave, valor in datos.items() if valor is not None}


def _catar_en_la_base(bd, lote_id, dias_atras=1):
    """La cata del paso 5, escrita en la base: fecha a las 10:30 de Colombia de ese día."""
    dia = fechas.hoy_colombia() - timedelta(days=dias_atras)
    bd.lotes.update_one(
        {"_id": lote_id},
        {"$set": {
            "estado": "catado",
            "cata": {
                "puntaje": 86.25,
                "clasificacion": "excelente",
                "notas": ["panela", "caramelo"],
                "catador_id": ObjectId(),
                "catador_nombre": "Luz Marina Ordóñez",
                "fecha": fechas.a_fecha_utc(dia) + timedelta(hours=10, minutes=30),
            },
        }},
    )


def _catado(cliente, bd, dias_atras=1):
    lote_id = _listo(cliente)
    _catar_en_la_base(bd, lote_id, dias_atras)
    return lote_id


def _vender(cliente, lote_id, datos):
    return _guardar(cliente, lote_id, "venta", datos)


def _detalle(cliente, lote_id):
    return cliente.get(f"/api/lotes/{lote_id}").get_json()["lote"]


# ---------- Caso feliz ----------


def test_recorrido_completo(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    assert _detalle(cliente, lote_id)["etapa_registrable"] == "venta"

    # 1. En curso con el precio ofrecido: el lote pasa a en_venta, aún sin total.
    respuesta = _vender(cliente, lote_id, _venta("guardar"))
    assert respuesta.status_code == 200, respuesta.get_json()
    lote = respuesta.get_json()["lote"]
    assert lote["estado"] == "en_venta"
    assert lote["etapa_actual"] == {"etapa": "venta", "estado": "en_curso"}
    assert lote["etapa_registrable"] == "venta"
    venta = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["venta"]
    assert venta["estado"] == "en_curso"
    assert "fecha_fin" not in venta and "total" not in venta and "kg_vendidos" not in venta
    assert _tipo(bd_limpia, lote_id, "etapas.venta.precio_kg") == "int"

    # 2. Otra vez en curso, ya con kilos: el total se calcula también en curso.
    respuesta = _vender(cliente, lote_id, _venta("guardar", kg_vendidos=100.5))
    assert respuesta.status_code == 200
    venta = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["venta"]
    assert venta["total"] == 3135600
    assert _tipo(bd_limpia, lote_id, "etapas.venta.kg_vendidos") == "double"
    assert _tipo(bd_limpia, lote_id, "etapas.venta.total") == "int"

    # 3. Completar: el lote queda vendido en la misma escritura.
    respuesta = _vender(cliente, lote_id, _venta())
    assert respuesta.status_code == 200
    lote = respuesta.get_json()["lote"]
    assert lote["estado"] == "vendido"
    assert lote["etapas_completadas"] == 4
    assert lote["etapa_actual"] == {"etapa": "venta", "estado": "completada"}
    assert lote["etapa_registrable"] is None
    assert lote["se_puede_eliminar"] is False

    guardado = bd_limpia.lotes.find_one({"_id": lote_id})
    venta = guardado["etapas"]["venta"]
    assert venta["estado"] == "completada"
    assert venta["comprador"] == COMPRADOR
    assert venta["kg_vendidos"] == SECO
    assert venta["precio_kg"] == PRECIO
    assert venta["total"] == SECO * PRECIO
    assert venta["fecha_inicio"] == _medianoche_utc(_dia(1))
    assert venta["fecha_fin"] == _medianoche_utc(_dia(0))
    tipos = {
        "kg_vendidos": "double",
        "precio_kg": "int",
        "total": "int",
        "comprador": "string",
        "fecha_inicio": "date",
        "fecha_fin": "date",
    }
    for campo, tipo in tipos.items():
        assert _tipo(bd_limpia, lote_id, f"etapas.venta.{campo}") == tipo, campo
    assert guardado["actualizado_en"] > guardado["cata"]["fecha"]


def test_completar_sin_pasar_por_en_curso(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    respuesta = _vender(cliente, lote_id, _venta())
    assert respuesta.status_code == 200
    assert respuesta.get_json()["lote"]["estado"] == "vendido"


def test_en_curso_se_aceptan_datos_vacios(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    respuesta = _vender(cliente, lote_id, {"accion": "guardar", "fecha_inicio": _dia(1)})
    assert respuesta.status_code == 200
    venta = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["venta"]
    assert set(venta) == {"estado", "fecha_inicio"}


def test_guardar_otra_vez_reemplaza_la_venta_en_curso(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    _vender(cliente, lote_id, _venta("guardar", kg_vendidos=100))
    assert _vender(cliente, lote_id, _venta("guardar", comprador="Otro comprador", precio_kg=None)).status_code == 200
    venta = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["venta"]
    assert venta["comprador"] == "Otro comprador"
    assert "precio_kg" not in venta and "kg_vendidos" not in venta and "total" not in venta


def test_vender_todo_lo_disponible_se_acepta(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    assert _vender(cliente, lote_id, _venta(kg_vendidos=SECO)).status_code == 200


def test_vender_menos_de_lo_disponible_se_acepta(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    assert _vender(cliente, lote_id, _venta(kg_vendidos=120.25)).status_code == 200
    venta = bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["venta"]
    assert venta["total"] == 3751800


def test_el_comprador_se_normaliza(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    _vender(cliente, lote_id, _venta("guardar", comprador="  Exportadora   Origen  Andino "))
    assert bd_limpia.lotes.find_one({"_id": lote_id})["etapas"]["venta"]["comprador"] == COMPRADOR


# ---------- Total ----------


@pytest.mark.parametrize(
    ("kg", "precio", "total"),
    [
        (248, 31200, 7737600),
        (0.5, 1, 1),  # 0,5 sube
        (1.25, 2, 3),  # 2,5 sube (round() de Python daría 2)
        (0.01, 1000000, 10000),
        (0.29, 3, 1),  # 0,87
        (100000, 1000000, 100000000000),  # pasa de int32: se guarda como long
    ],
)
def test_calcular_total(kg, precio, total):
    assert servicio_etapas.calcular_total(kg, precio) == total


def test_el_total_no_se_acepta_del_navegador(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta(total=1))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"total": "Campo no permitido."}
    _sin_cambios(bd_limpia, lote_id, antes)


# ---------- Transiciones inválidas (409) ----------


def _en_proceso(cliente, bd):
    return _crear_lote(cliente)


def _listo_sin_cata(cliente, bd):
    return _listo(cliente)


def _catado_sin_cata(cliente, bd):
    """Estado catado pero sin el subdocumento: el filtro exige la cata, no solo el estado."""
    lote_id = _listo(cliente)
    bd.lotes.update_one({"_id": lote_id}, {"$set": {"estado": "catado"}})
    return lote_id


@pytest.mark.parametrize("preparar", [_en_proceso, _listo_sin_cata, _catado_sin_cata])
@pytest.mark.parametrize("accion", ["guardar", "completar"])
def test_venta_sin_cata_responde_409_sin_cambios(cliente, productor, bd_limpia, preparar, accion):
    lote_id = preparar(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta(accion))
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == MENSAJE_SIN_CATA
    _sin_cambios(bd_limpia, lote_id, antes)


@pytest.mark.parametrize("accion", ["guardar", "completar"])
def test_venta_completada_responde_409(cliente, productor, bd_limpia, accion):
    lote_id = _catado(cliente, bd_limpia)
    assert _vender(cliente, lote_id, _venta()).status_code == 200
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta(accion, comprador="Otro comprador"))
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == MENSAJE_COMPLETADA
    _sin_cambios(bd_limpia, lote_id, antes)


def test_beneficio_y_secado_ya_no_cambian_en_un_lote_catado(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    datos = {"accion": "guardar", "fecha_inicio": _dia(15)}
    respuesta = _guardar(cliente, lote_id, "secado", datos)
    assert respuesta.status_code == 409
    _sin_cambios(bd_limpia, lote_id, antes)


# ---------- Datos inválidos (400) ----------


@pytest.mark.parametrize("accion", ["guardar", "completar"])
def test_kg_vendidos_mayor_que_el_pergamino_seco(cliente, productor, bd_limpia, accion):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta(accion, kg_vendidos=SECO + 0.01))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"kg_vendidos": "No puede ser mayor que los 236 kg de pergamino seco."}
    _sin_cambios(bd_limpia, lote_id, antes)


def test_inicio_anterior_a_la_cata(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia, dias_atras=1)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta("guardar", fecha_inicio=_dia(2)))
    assert respuesta.status_code == 400
    mensaje = _errores(respuesta)["fecha_inicio"]
    assert mensaje.startswith("Debe ser igual o posterior a la cata (")
    _sin_cambios(bd_limpia, lote_id, antes)


def test_el_inicio_puede_ser_el_mismo_dia_de_la_cata(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia, dias_atras=1)
    assert _vender(cliente, lote_id, _venta("guardar", fecha_inicio=_dia(1))).status_code == 200


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        # Un entero son días atrás y se convierte al ejecutar la prueba, no al recolectarla:
        # si la suite cruza la medianoche de Colombia, «mañana» ya sería «hoy» (paso 2H).
        ({"fecha_inicio": -1}, "fecha_inicio"),
        ({"fecha_fin": -1}, "fecha_fin"),
        ({"fecha_inicio": 0, "fecha_fin": 1}, "fecha_fin"),
        ({"fecha_fin": None}, "fecha_fin"),
        ({"fecha_inicio": "2026-02-30"}, "fecha_inicio"),
        ({"fecha_inicio": "22/11/2026"}, "fecha_inicio"),
    ],
    ids=["inicio futuro", "fin futuro", "fin antes del inicio", "completar sin fin", "no existe", "otro formato"],
)
def test_fechas_invalidas(cliente, productor, bd_limpia, cambios, campo):
    cambios = {clave: _dia(valor) if isinstance(valor, int) else valor for clave, valor in cambios.items()}
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta(**cambios))
    assert respuesta.status_code == 400
    assert campo in _errores(respuesta)
    _sin_cambios(bd_limpia, lote_id, antes)


@pytest.mark.parametrize("campo", ["fecha_inicio", "fecha_fin"])
def test_de_noche_manana_en_colombia_es_futuro_aunque_en_utc_sea_hoy(cliente, productor, bd_limpia, monkeypatch, campo):
    """El caso del CI: a las 21:30 del 3 en Colombia (02:30Z del 4), el 4 es futuro y el 3 es hoy."""
    monkeypatch.setattr(fechas, "ahora_utc", lambda: NOCHE_EN_COLOMBIA)
    lote_id = _catado(cliente, bd_limpia)  # cata el 2 de diciembre
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta(**{campo: "2026-12-04"}))
    assert respuesta.status_code == 400
    assert _errores(respuesta)[campo] == "La fecha no puede ser futura."
    _sin_cambios(bd_limpia, lote_id, antes)

    respuesta = _vender(cliente, lote_id, _venta(fecha_inicio="2026-12-03", fecha_fin="2026-12-03"))
    assert respuesta.status_code == 200, respuesta.get_json()
    assert respuesta.get_json()["lote"]["estado"] == "vendido"


def test_fecha_de_fin_al_guardar_en_curso(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    respuesta = _vender(cliente, lote_id, _venta("guardar", fecha_fin=_dia(0)))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"fecha_fin": "La fecha de fin solo va al completar la etapa."}


@pytest.mark.parametrize("campo", ["comprador", "kg_vendidos", "precio_kg"])
def test_completar_sin_un_campo_obligatorio(cliente, productor, bd_limpia, campo):
    lote_id = _catado(cliente, bd_limpia)
    respuesta = _vender(cliente, lote_id, _venta(**{campo: None}))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {campo: "Este campo es obligatorio."}


def test_comprador_solo_con_espacios_al_completar(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    respuesta = _vender(cliente, lote_id, _venta(comprador="   "))
    assert respuesta.status_code == 400
    assert _errores(respuesta) == {"comprador": "Este campo es obligatorio."}


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("comprador", "A"),
        ("comprador", "x" * 121),
        ("comprador", 123),
        ("precio_kg", 0),
        ("precio_kg", 1000001),
        ("precio_kg", 31200.5),
        ("precio_kg", 31200.0),
        ("precio_kg", "31200"),
        ("precio_kg", True),
        ("kg_vendidos", 0),
        ("kg_vendidos", -1),
        ("kg_vendidos", 10.123),
        ("kg_vendidos", "10"),
        ("kg_vendidos", True),
    ],
)
def test_datos_invalidos(cliente, productor, bd_limpia, campo, valor):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente, lote_id, _venta("guardar", **{campo: valor}))
    assert respuesta.status_code == 400
    assert campo in _errores(respuesta)
    _sin_cambios(bd_limpia, lote_id, antes)


@pytest.mark.parametrize(
    "extra",
    [
        {"estado": "vendido"},
        {"productor_id": str(ObjectId())},
        {"kg_pergamino_seco": 9999},
        {"horas_fermentacion": 18},
        {"cata": {}},
        {"$set": {"estado": "vendido"}},
        {"a.b": 1},
    ],
)
def test_campos_extra_y_operadores_se_rechazan(cliente, productor, bd_limpia, extra):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    assert _vender(cliente, lote_id, {**_venta(), **extra}).status_code == 400
    _sin_cambios(bd_limpia, lote_id, antes)


# ---------- Concurrencia ----------


def test_lectura_desactualizada_responde_409_sin_cambios(cliente, productor, bd_limpia, monkeypatch):
    """La lectura previa ve el lote catado, pero en la base la venta ya se completó."""
    lote_id = _catado(cliente, bd_limpia)
    vieja = bd_limpia.lotes.find_one({"_id": lote_id}, servicio_etapas.PROYECCION_LECTURA)
    assert _vender(cliente, lote_id, _venta()).status_code == 200
    antes = bd_limpia.lotes.find_one({"_id": lote_id})

    monkeypatch.setattr(servicio_etapas, "_leer_lote", lambda bd, filtro: vieja)
    respuesta = _vender(cliente, lote_id, _venta("guardar", comprador="Otro comprador"))
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == MENSAJE_COMPLETADA
    _sin_cambios(bd_limpia, lote_id, antes)


def test_cata_cambiada_entre_lectura_y_escritura(cliente, productor, bd_limpia, monkeypatch):
    """La lectura previa ve una cata vieja: el filtro de la fecha de la cata lo detiene."""
    lote_id = _catado(cliente, bd_limpia, dias_atras=1)
    vieja = bd_limpia.lotes.find_one({"_id": lote_id}, servicio_etapas.PROYECCION_LECTURA)
    vieja["cata"]["fecha"] -= timedelta(days=3)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})

    monkeypatch.setattr(servicio_etapas, "_leer_lote", lambda bd, filtro: vieja)
    respuesta = _vender(cliente, lote_id, _venta("guardar", fecha_inicio=_dia(2)))
    assert respuesta.status_code == 409
    assert respuesta.get_json()["error"] == "La cata cambió. Recarga e inténtalo otra vez."
    _sin_cambios(bd_limpia, lote_id, antes)


def test_completar_a_la_vez_solo_uno_gana(cliente, productor, bd_limpia):
    """Cinco «completar» simultáneos de la misma venta: exactamente uno escribe."""
    lote_id = _catado(cliente, bd_limpia)
    usuario = {"rol": "productor", "productor_id": bd_limpia.lotes.find_one({"_id": lote_id})["productor_id"]}
    cantidad = 5
    salida = threading.Barrier(cantidad)

    def completar(indice):
        salida.wait()
        try:
            servicio_etapas.registrar(bd_limpia, usuario, lote_id, "venta", _venta(comprador=f"Comprador {indice}"))
            return 200
        except servicio_etapas.ErrorApi as error:
            return error.estado

    with ThreadPoolExecutor(max_workers=cantidad) as hilos:
        estados = list(hilos.map(completar, range(cantidad)))

    assert sorted(estados) == [200, 409, 409, 409, 409]
    lote = bd_limpia.lotes.find_one({"_id": lote_id})
    assert lote["estado"] == "vendido"
    assert lote["etapas"]["venta"]["comprador"].startswith("Comprador ")


# ---------- Lo que pasa después ----------


@pytest.mark.parametrize("accion", ["guardar", "completar"])
def test_un_lote_con_venta_no_se_puede_eliminar(cliente, productor, bd_limpia, accion):
    lote_id = _catado(cliente, bd_limpia)
    assert _vender(cliente, lote_id, _venta(accion)).status_code == 200
    assert _detalle(cliente, lote_id)["se_puede_eliminar"] is False
    respuesta = enviar(cliente, f"/api/lotes/{lote_id}", metodo="DELETE")
    assert respuesta.status_code == 409
    assert bd_limpia.lotes.find_one({"_id": lote_id}) is not None


def test_el_lote_vendido_sigue_en_las_catas_del_administrador(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    assert _vender(cliente, lote_id, _venta()).status_code == 200
    crear_usuario_prueba(bd_limpia, "administrador")
    assert iniciar(cliente, "administrador@ejemplo.co").status_code == 200
    catas = cliente.get("/api/catas").get_json()["catas"]
    assert [cata["lote_id"] for cata in catas] == [str(lote_id)]
    assert catas[0]["estado"] == "vendido"


def test_venta_despues_de_una_cata_real(app, cliente, productor, bd_limpia):
    """Con la cata registrada por un catador hoy, la venta empieza hoy, no antes."""
    lote_id = _listo(cliente)
    crear_usuario_prueba(bd_limpia, "catador")
    catador = nuevo_cliente(app, ip="10.60.0.3")
    assert iniciar(catador, "catador@ejemplo.co").status_code == 200
    cata = {"puntaje": 84.5, "notas": ["panela"], "observaciones": ""}
    assert enviar(catador, f"/api/catas/{lote_id}", cata).status_code == 200

    assert _vender(cliente, lote_id, _venta("guardar", fecha_inicio=_dia(1))).status_code == 400
    respuesta = _vender(cliente, lote_id, _venta(fecha_inicio=_dia(0)))
    assert respuesta.status_code == 200
    assert respuesta.get_json()["lote"]["estado"] == "vendido"


# ---------- Aislamiento, roles y seguridad ----------


def test_lote_ajeno_responde_igual_que_uno_inexistente(cliente, productor, otro, bd_limpia):
    cliente_rosa, lote_de_rosa = otro
    antes = bd_limpia.lotes.find_one({"_id": lote_de_rosa})
    ajeno = _vender(cliente, lote_de_rosa, _venta())
    inexistente = _vender(cliente, ID_FALSO, _venta())
    assert ajeno.status_code == inexistente.status_code == 404
    assert ajeno.get_json() == inexistente.get_json() == {"error": "No se encontró el lote."}
    _sin_cambios(bd_limpia, lote_de_rosa, antes)


def test_el_lote_catado_de_otro_no_se_vende(cliente, productor, otro, bd_limpia):
    """Aunque el lote del otro productor esté catado, Aurelio recibe 404."""
    lote_id = _catado(cliente, bd_limpia)
    cliente_rosa, _ = otro
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    respuesta = _vender(cliente_rosa, lote_id, _venta())
    assert respuesta.status_code == 404
    _sin_cambios(bd_limpia, lote_id, antes)


@pytest.mark.parametrize("rol", ["administrador", "catador"])
def test_otros_roles_reciben_403(app, cliente, productor, bd_limpia, rol):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    crear_usuario_prueba(bd_limpia, rol)
    otro_cliente = nuevo_cliente(app, ip="10.60.0.4")
    assert iniciar(otro_cliente, f"{rol}@ejemplo.co").status_code == 200
    assert _vender(otro_cliente, lote_id, _venta()).status_code == 403
    _sin_cambios(bd_limpia, lote_id, antes)


def test_sin_sesion_responde_401(cliente, bd_limpia):
    assert _vender(cliente, ID_FALSO, _venta()).status_code == 401


def test_sesion_invalidada_responde_401(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    token = token_csrf(cliente)
    bd_limpia.usuarios.update_one({"_id": productor}, {"$inc": {"version_sesion": 1}})
    assert _guardar(cliente, lote_id, "venta", _venta(), token=token).status_code == 401
    _sin_cambios(bd_limpia, lote_id, antes)


@pytest.mark.parametrize("token", [None, "token-inventado"], ids=["sin token", "token falso"])
def test_exige_csrf(cliente, productor, bd_limpia, token):
    lote_id = _catado(cliente, bd_limpia)
    antes = bd_limpia.lotes.find_one({"_id": lote_id})
    cabeceras = {"X-CSRFToken": token} if token else {}
    respuesta = cliente.put(_ruta(lote_id, "venta"), json=_venta(), headers=cabeceras)
    assert respuesta.status_code == 400
    assert respuesta.get_json()["codigo"] == "csrf"
    _sin_cambios(bd_limpia, lote_id, antes)


# ---------- etapa_registrable en el detalle ----------


def test_etapa_registrable_del_dueno_en_cada_estado(cliente, productor, bd_limpia):
    lote_id = _listo(cliente)
    assert _detalle(cliente, lote_id)["etapa_registrable"] is None  # espera la cata
    _catar_en_la_base(bd_limpia, lote_id)
    assert _detalle(cliente, lote_id)["etapa_registrable"] == "venta"
    _vender(cliente, lote_id, _venta("guardar"))
    assert _detalle(cliente, lote_id)["etapa_registrable"] == "venta"
    _vender(cliente, lote_id, _venta())
    assert _detalle(cliente, lote_id)["etapa_registrable"] is None


def test_el_administrador_no_tiene_etapa_registrable(cliente, productor, bd_limpia):
    lote_id = _catado(cliente, bd_limpia)
    crear_usuario_prueba(bd_limpia, "administrador")
    assert iniciar(cliente, "administrador@ejemplo.co").status_code == 200
    detalle = _detalle(cliente, lote_id)
    assert detalle["etapa_registrable"] is None
    assert detalle["se_puede_eliminar"] is False


def test_la_lista_de_activos_incluye_los_lotes_para_vender(cliente, productor, bd_limpia):
    """«Registrar etapa» pide los activos y descarta en el navegador los listos para cata."""
    en_proceso = _crear_lote(cliente)
    listo = _listo(cliente)
    catado = _catado(cliente, bd_limpia)
    en_venta = _catado(cliente, bd_limpia)
    _vender(cliente, en_venta, _venta("guardar"))
    vendido = _catado(cliente, bd_limpia)
    _vender(cliente, vendido, _venta())

    filas = cliente.get("/api/lotes?estado=activos").get_json()["lotes"]
    estados = {fila["_id"]: fila["estado"] for fila in filas}
    assert estados == {
        str(en_proceso): "en_proceso",
        str(listo): "listo_para_cata",
        str(catado): "catado",
        str(en_venta): "en_venta",
    }
    assert str(vendido) not in estados


def test_la_pagina_tiene_el_formulario_de_venta(cliente, productor):
    texto = cliente.get("/etapas/registrar").get_data(as_text=True)
    for fragmento in ('data-grupo="venta"', 'id="comprador"', 'id="kg_vendidos"', 'id="precio_kg"', 'id="total-venta"'):
        assert fragmento in texto
