"""Datos de demostración (paso 8): herramientas/cargar_demostracion.py.

Se cargan sobre la base de pruebas con una referencia fija y se comprueba que:
- todo pasa los validadores $jsonSchema y las reglas del backend (fechas,
  kilos, total, origen, cata y códigos con su contador);
- hay lotes en los cinco estados y los reportes del 7a cuentan la historia
  prevista (Inzá con el mejor puntaje, natural > honey > lavado en precio);
- correrlo dos veces no duplica nada, y --reiniciar borra solo la demo;
- se niega a escribir en una base que no termine en _dev sin la opción y la
  confirmación escrita.
"""

import re
from collections import Counter
from datetime import date, timedelta

import pytest

from aplicacion.catalogos import CORREO_DEMO_CATADOR, CORREO_DEMO_PRODUCTOR, ETAPA_COMPLETADA, ESTADOS_LOTE
from aplicacion.esquemas import VALIDADORES
from aplicacion.servicios import reportes
from aplicacion.servicios.demostracion import ErrorDemo
from aplicacion.servicios.catas import clasificar
from aplicacion.servicios.etapas import calcular_total
from aplicacion.utilidades import fechas
from base_de_datos.semillas import generar_datos as datos
from herramientas import cargar_demostracion as cargador
from pruebas import datos_ejemplo
from pruebas.conftest import CONTRASENA_PRUEBA, NOMBRE_BD_PRUEBAS, crear_usuario_prueba

REFERENCIA = date(2026, 11, 20)
ORDEN_ETAPAS = ("cosecha", "beneficio", "secado", "venta")


@pytest.fixture
def hoy_fijo(monkeypatch):
    monkeypatch.setattr(fechas, "hoy_colombia", lambda: REFERENCIA)


@pytest.fixture
def cargado(bd_limpia, hoy_fijo):
    cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA)
    return bd_limpia


def _lotes(bd):
    return list(bd.lotes.find())


def _conteos(bd):
    return {nombre: bd[nombre].count_documents({}) for nombre in VALIDADORES}


# ---------- Validadores y conteos ----------


def test_todo_cumple_los_validadores(cargado):
    # La inserción ya pasó por los validadores (strict/error); además se consulta con ellos.
    for nombre, validador in VALIDADORES.items():
        assert cargado[nombre].count_documents({"$nor": [validador]}) == 0, nombre
    assert _conteos(cargado) == {"usuarios": 7, "productores": 5, "fincas": 7, "lotes": 30, "contadores": 1, "control_demo": 0, "sesiones": 0}


def test_lotes_en_los_cinco_estados_y_los_tres_procesos(cargado):
    lotes = _lotes(cargado)
    assert Counter(lote["estado"] for lote in lotes) == {
        "en_proceso": 5, "listo_para_cata": 5, "catado": 5, "en_venta": 4, "vendido": 11,
    }
    assert Counter(lote["proceso"] for lote in lotes) == {"lavado": 13, "honey": 9, "natural": 8}
    assert {lote["origen"]["municipio"] for lote in lotes} == {
        "Inzá", "Cajibío", "El Tambo", "Popayán", "Timbío", "Piendamó",
    }


def test_usuarios_de_demostracion(cargado):
    usuarios = list(cargado.usuarios.find())
    assert all(usuario["correo"].endswith("@bitacora.example") for usuario in usuarios)
    assert Counter(usuario["rol"] for usuario in usuarios) == {"productor": 5, "catador": 2}
    assert not any(usuario["debe_cambiar_contrasena"] for usuario in usuarios)
    # Todas llevan la marca, y ninguna es de administrador.
    assert all(usuario.get("es_demo") is True for usuario in usuarios)
    assert cargado.usuarios.count_documents({"es_demo": True, "rol": "administrador"}) == 0
    # La contraseña escrita sirve para entrar; solo se guarda su hash.
    from aplicacion.seguridad.contrasenas import verificar

    assert all(verificar(usuario["hash_contrasena"], CONTRASENA_PRUEBA) for usuario in usuarios)
    assert all(CONTRASENA_PRUEBA not in usuario["hash_contrasena"] for usuario in usuarios)


def test_cuentas_publicas(cargado):
    # La productora pública tiene lotes en los cinco estados.
    productora = cargado.usuarios.find_one({"correo": CORREO_DEMO_PRODUCTOR})
    assert productora["rol"] == "productor" and productora["es_demo"] is True
    assert CORREO_DEMO_PRODUCTOR in {productor["correo"] for productor in datos.PRODUCTORES}
    estados = {lote["estado"] for lote in cargado.lotes.find({"productor_id": productora["productor_id"]})}
    assert estados == set(ESTADOS_LOTE)

    # La catadora pública tiene catas y hay lotes que esperan cata (todos los catadores los ven).
    catadora = cargado.usuarios.find_one({"correo": CORREO_DEMO_CATADOR})
    assert catadora["rol"] == "catador" and catadora["es_demo"] is True
    assert CORREO_DEMO_CATADOR in {catador["correo"] for catador in datos.CATADORES}
    assert cargado.lotes.count_documents({"cata.catador_id": catadora["_id"]}) == 10
    assert cargado.lotes.count_documents({"estado": "listo_para_cata", "cata": {"$exists": False}}) == 5


# ---------- Reglas del backend ----------


def _es_medianoche_colombia(fecha):
    return (fecha.hour, fecha.minute, fecha.second, fecha.microsecond) == (5, 0, 0, 0)


def test_fechas_en_orden_en_el_pasado_y_a_las_cinco_utc(cargado):
    limite = fechas.a_fecha_utc(REFERENCIA).replace(tzinfo=None)  # PyMongo devuelve UTC sin zona
    for lote in _lotes(cargado):
        etapas = lote["etapas"]
        anterior = None
        for nombre in ORDEN_ETAPAS:
            if nombre not in etapas:
                # Las etapas existen en orden: si falta una, faltan las siguientes.
                assert not any(siguiente in etapas for siguiente in ORDEN_ETAPAS[ORDEN_ETAPAS.index(nombre):])
                break
            etapa = etapas[nombre]
            inicio = etapa["fecha_inicio"]
            assert _es_medianoche_colombia(inicio)
            if nombre == "venta":
                # La venta empieza el día de la cata o después.
                assert lote["cata"]["fecha"] < inicio + timedelta(days=1)
                assert lote["cata"]["fecha"] >= anterior
            elif anterior is not None:
                assert inicio >= anterior, (lote["codigo"], nombre)
            if "fecha_fin" in etapa:
                assert etapa["estado"] == ETAPA_COMPLETADA
                assert _es_medianoche_colombia(etapa["fecha_fin"])
                assert etapa["fecha_fin"] >= inicio
            anterior = etapa.get("fecha_fin", inicio)

        todas = [lote["creado_en"], lote["actualizado_en"]]
        todas += [valor for etapa in etapas.values() for clave, valor in etapa.items() if clave.startswith("fecha")]
        if "cata" in lote:
            todas.append(lote["cata"]["fecha"])
        assert max(todas) < limite, lote["codigo"]
        assert lote["creado_en"] <= lote["actualizado_en"]


def test_kilos_humedad_y_total(cargado):
    for lote in _lotes(cargado):
        etapas = lote["etapas"]
        cereza = etapas["cosecha"]["kg_cereza"]
        humedo = etapas.get("beneficio", {}).get("kg_pergamino_humedo")
        if humedo is not None:
            assert humedo <= cereza
        secado = etapas.get("secado", {})
        if "kg_pergamino_seco" in secado:
            assert secado["kg_pergamino_seco"] <= (humedo if humedo is not None else cereza)
        if secado.get("estado") == ETAPA_COMPLETADA:
            assert 10 <= secado["humedad_final"] <= 12
            assert secado["dias"] == (secado["fecha_fin"] - secado["fecha_inicio"]).days
        venta = etapas.get("venta", {})
        if "kg_vendidos" in venta:
            assert venta["kg_vendidos"] <= secado["kg_pergamino_seco"]
            assert venta["total"] == calcular_total(venta["kg_vendidos"], venta["precio_kg"])
        if lote["proceso"] == "natural" and etapas.get("beneficio", {}).get("estado") == ETAPA_COMPLETADA:
            beneficio = etapas["beneficio"]
            assert beneficio["dias_secado_cereza"] == (beneficio["fecha_fin"] - beneficio["fecha_inicio"]).days


def test_estado_coherente_con_las_etapas(cargado):
    for lote in _lotes(cargado):
        etapas, estado = lote["etapas"], lote["estado"]
        tiene_cata = "cata" in lote
        assert tiene_cata == (estado in ("catado", "en_venta", "vendido"))
        if estado == "listo_para_cata":
            assert etapas["secado"]["estado"] == ETAPA_COMPLETADA
        if estado == "en_proceso":
            assert etapas.get("secado", {}).get("estado") != ETAPA_COMPLETADA
        assert ("venta" in etapas) == (estado in ("en_venta", "vendido"))
        if "venta" in etapas:
            assert (etapas["venta"]["estado"] == ETAPA_COMPLETADA) == (estado == "vendido")


def test_origen_y_cata_vienen_de_la_base(cargado):
    catadores = {usuario["_id"]: usuario["nombre"] for usuario in cargado.usuarios.find({"rol": "catador"})}
    for lote in _lotes(cargado):
        finca = cargado.fincas.find_one({"_id": lote["finca_id"]})
        productor = cargado.productores.find_one({"_id": lote["productor_id"]})
        assert finca["productor_id"] == lote["productor_id"]
        assert lote["origen"] == {
            "finca": finca["nombre"], "vereda": finca["vereda"], "municipio": finca["municipio"],
            "altura_msnm": finca["altura_msnm"], "productor": productor["nombre"],
        }
        if "cata" in lote:
            cata = lote["cata"]
            assert catadores[cata["catador_id"]] == cata["catador_nombre"]
            assert cata["clasificacion"] == clasificar(cata["puntaje"])
            assert 78 <= cata["puntaje"] <= 90
    # Los dos catadores participan.
    assert len({lote["cata"]["catador_id"] for lote in _lotes(cargado) if "cata" in lote}) == 2


def test_codigos_fijos_en_orden_de_registro_y_contador(cargado):
    lotes = sorted(_lotes(cargado), key=lambda lote: lote["creado_en"])
    assert [lote["codigo"] for lote in lotes] == [f"CAU-2026-{numero:04d}" for numero in range(2, 32)]
    assert [lote["codigo"] for lote in lotes] == list(datos.CODIGOS_DEMO)
    # El 0001 queda como hueco; el contador llega al último código fijo.
    assert list(cargado.contadores.find()) == [{"_id": "lotes-2026", "valor": 31}]


def test_los_codigos_fijos_no_dependen_del_contador(bd_limpia, hoy_fijo):
    bd_limpia.contadores.insert_one({"_id": "lotes-2026", "valor": 170})
    cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA)
    assert sorted(lote["codigo"] for lote in _lotes(bd_limpia)) == list(datos.CODIGOS_DEMO)
    # Un contador más alto no baja: los lotes reales siguen sin chocar.
    assert bd_limpia.contadores.find_one({"_id": "lotes-2026"})["valor"] == 170


def test_se_detiene_si_un_lote_ajeno_usa_un_codigo_fijo(bd_limpia, hoy_fijo):
    bd_limpia.lotes.insert_one({**datos_ejemplo.lote_0152_honey(), "codigo": "CAU-2026-0005"})
    with pytest.raises(ErrorDemo):
        cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA)
    assert _conteos(bd_limpia)["usuarios"] == 0


def test_la_referencia_no_puede_ser_futura(bd_limpia, hoy_fijo):
    with pytest.raises(ValueError):
        cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA + timedelta(days=1))
    assert _conteos(bd_limpia)["usuarios"] == 0


@pytest.mark.parametrize("dias", range(0, 730, 9))
def test_el_generador_sirve_para_cualquier_dia(dias):
    """Ninguna referencia deja fechas futuras ni catas o ventas fuera del rango de los reportes."""
    referencia = date(2026, 1, 1) + timedelta(days=dias)
    catador = {"_id": datos_ejemplo.ID_USUARIA_LUZ_MARINA, "nombre": "Luz Marina Ordóñez"}
    for indice in range(len(datos.LOTES)):
        datos.armar_lote(indice, referencia, {}, catador)  # revisar_lote lanza ValueError si algo falla


def test_es_determinista(bd_limpia, hoy_fijo):
    def huella():
        return sorted(
            (lote["codigo"][-4:], lote["etapas"]["cosecha"]["kg_cereza"],
             lote["etapas"].get("venta", {}).get("total"), lote.get("cata", {}).get("notas"))
            for lote in _lotes(bd_limpia)
        )

    cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA)
    primera = huella()
    cargador.borrar_datos_demo(bd_limpia, cargador.buscar_datos_demo(bd_limpia))
    bd_limpia.contadores.delete_many({})
    cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA)
    assert huella() == primera


# ---------- Reportes del 7a ----------


def test_reportes_del_administrador_cuentan_la_historia(cargado):
    resultado = reportes.generar(cargado, {"rol": "administrador"}, {})
    assert resultado["rango"] == {"desde": "2026-06-01", "hasta": "2026-11-20"}

    municipios = resultado["municipios"]
    assert [(fila["municipio"], fila["lotes_catados"], fila["puntaje_promedio"]) for fila in municipios["filas"]] == [
        ("Inzá", 5, 87.55),
        ("Cajibío", 3, 85.25),
        ("Timbío", 2, 84.75),
        ("Popayán", 2, 84.0),
        ("El Tambo", 4, 83.06),
        ("Piendamó", 4, 80.0),
    ]
    assert municipios["total"] == {"lotes_catados": 20, "puntaje_promedio": 84.16}

    procesos = resultado["procesos"]
    por_proceso = {fila["proceso"]: fila for fila in procesos["filas"]}
    assert {proceso: fila["ventas"] for proceso, fila in por_proceso.items()} == {
        "lavado": 5, "honey": 3, "natural": 3,
    }
    # Natural y honey se pagan mejor que lavado (no depende del día de la carga).
    assert {proceso: fila["precio_promedio"] for proceso, fila in por_proceso.items()} == {
        "natural": 35229, "honey": 32747, "lavado": 27448,
    }
    assert procesos["total"] == {"ventas": 11, "kg_vendidos": 2565, "ingresos": 80834130, "precio_promedio": 31517}

    # El reparto por mes sí depende de la referencia (aquí, 20 nov 2026).
    meses = resultado["meses"]
    assert [(fila["mes"], fila["ventas"], fila["kg_vendidos"]) for fila in meses["filas"]] == [
        (6, 0, 0), (7, 3, 794), (8, 3, 592), (9, 3, 719), (10, 1, 237), (11, 1, 224),
    ]
    assert meses["total"] == {"ventas": 11, "kg_vendidos": 2565}

    estados = {fila["estado"]: fila["lotes"] for fila in resultado["estados"]["filas"]}
    assert all(estados[estado] > 0 for estado in ESTADOS_LOTE)
    assert resultado["estados"]["total"]["lotes"] == 30
    # Mayor residuo: antes, redondeando uno por uno, el administrador veía 102 %.
    assert sum(fila["porcentaje"] for fila in resultado["estados"]["filas"]) == 100

    desde, hasta = reportes.limites_utc(date(2026, 6, 1), REFERENCIA)
    assert reportes.notas_por_proceso(cargado, {}, desde, hasta)


def test_reportes_de_un_productor_solo_con_lo_suyo(cargado):
    rosa = cargado.productores.find_one({"documento": datos.PRODUCTORES[0]["documento"]})
    resultado = reportes.generar(cargado, {"rol": "productor", "productor_id": rosa["_id"]}, {})
    assert [fila["municipio"] for fila in resultado["municipios"]["filas"]] == ["Inzá"]
    assert resultado["procesos"]["filas"]
    assert resultado["meses"]["total"]["ventas"] == 3
    assert resultado["estados"]["total"]["lotes"] == 7
    assert sum(fila["porcentaje"] for fila in resultado["estados"]["filas"]) == 100


# ---------- Segunda corrida, --reiniciar y destino ----------


@pytest.fixture
def consola(monkeypatch, bd_limpia, hoy_fijo):
    """main() contra la base de pruebas, con la confirmación y la contraseña simuladas."""
    monkeypatch.setenv("NOMBRE_BD", NOMBRE_BD_PRUEBAS)
    monkeypatch.setattr("builtins.input", lambda pregunta="": NOMBRE_BD_PRUEBAS)
    monkeypatch.setattr(cargador, "getpass", lambda pregunta="": CONTRASENA_PRUEBA)
    return bd_limpia


def test_correrlo_dos_veces_no_duplica_y_reiniciar_borra_solo_la_demo(consola, capsys):
    bd = consola
    ajeno = crear_usuario_prueba(bd, "productor", correo="aurelio@ejemplo.co")
    catador_real = crear_usuario_prueba(bd, "catador", correo="catadora@ejemplo.co")
    lote_ajeno = bd.lotes.insert_one(datos_ejemplo.lote_0152_honey()).inserted_id
    bd.contadores.insert_one({"_id": "lotes-2026", "valor": 152})
    indices_antes = {nombre: bd[nombre].index_information() for nombre in VALIDADORES}

    assert cargador.main(["--permitir-otra-base"]) == 0
    despues_de_cargar = _conteos(bd)
    assert despues_de_cargar["lotes"] == 31
    assert CONTRASENA_PRUEBA not in capsys.readouterr().out

    # Segunda corrida sin --reiniciar: se detiene y no cambia nada.
    assert cargador.main(["--permitir-otra-base"]) == 1
    assert "Ya hay datos de demostración" in capsys.readouterr().out
    assert _conteos(bd) == despues_de_cargar

    # Con --reiniciar: borra la demo y la vuelve a cargar, sin tocar lo ajeno.
    contador_antes = bd.contadores.find_one({"_id": "lotes-2026"})["valor"]
    assert cargador.main(["--permitir-otra-base", "--reiniciar"]) == 0
    assert _conteos(bd) == despues_de_cargar
    assert bd.usuarios.find_one({"_id": ajeno}) is not None
    assert bd.usuarios.find_one({"_id": catador_real}) is not None
    assert bd.productores.find_one({"_id": datos_ejemplo.ID_PRODUCTOR_AURELIO}) is not None
    assert bd.lotes.find_one({"_id": lote_ajeno}) is not None
    # Los códigos son fijos: --reiniciar no gasta números del contador.
    assert bd.contadores.find_one({"_id": "lotes-2026"})["valor"] == contador_antes == 152
    assert sorted(lote["codigo"] for lote in bd.lotes.find({"_id": {"$ne": lote_ajeno}})) == list(datos.CODIGOS_DEMO)
    # Los validadores e índices siguen ahí.
    assert cargador.colecciones_sin_validador(bd) == []
    assert {nombre: bd[nombre].index_information() for nombre in VALIDADORES} == indices_antes


def test_reiniciar_borra_cuentas_demo_con_y_sin_es_demo(consola, capsys):
    bd = consola
    principal = crear_usuario_prueba(bd, "administrador", correo="principal@ejemplo.co")
    ajeno = crear_usuario_prueba(bd, "catador", correo="catadora@ejemplo.co")
    assert cargador.main(["--permitir-otra-base"]) == 0
    # Como una carga anterior a la marca: algunas cuentas de la demo sin es_demo.
    sin_marca = bd.usuarios.update_many(
        {"correo": {"$in": [CORREO_DEMO_PRODUCTOR, CORREO_DEMO_CATADOR]}}, {"$unset": {"es_demo": ""}}
    )
    assert sin_marca.modified_count == 2
    antes = {usuario_id: bd.usuarios.find_one({"_id": usuario_id}) for usuario_id in (principal, ajeno)}
    viejos = {usuario["_id"] for usuario in bd.usuarios.find(cargador.FILTRO_USUARIOS_DEMO, {"_id": 1})}

    assert cargador.main(["--permitir-otra-base", "--reiniciar"]) == 0
    assert "Borrado: 30 lotes, 7 fincas, 7 usuarios, 5 productores" in capsys.readouterr().out
    demo = list(bd.usuarios.find(cargador.FILTRO_USUARIOS_DEMO))
    assert len(demo) == 7
    assert not viejos & {usuario["_id"] for usuario in demo}
    assert all(usuario["es_demo"] is True for usuario in demo)
    # El principal y la cuenta ajena siguen iguales, sin la marca.
    for usuario_id, documento in antes.items():
        assert bd.usuarios.find_one({"_id": usuario_id}) == documento
        assert "es_demo" not in documento


def test_se_detiene_si_una_cedula_de_la_demo_ya_esta_ocupada(consola, capsys):
    bd = consola
    bd.productores.insert_one({**datos_ejemplo.productor_aurelio(), "documento": datos.CEDULAS_DEMO[0]})
    assert cargador.main(["--permitir-otra-base"]) == 1
    assert _conteos(bd)["usuarios"] == 0
    assert _conteos(bd)["productores"] == 1


def test_exige_las_colecciones_con_validador(consola, monkeypatch, capsys):
    monkeypatch.setattr(cargador, "colecciones_sin_validador", lambda bd: ["lotes"])
    assert cargador.main(["--permitir-otra-base"]) == 1
    assert "crear_colecciones" in capsys.readouterr().out
    assert _conteos(consola)["usuarios"] == 0


def _no_debe_llamarse(*args, **kwargs):
    raise AssertionError("no debía llegar hasta aquí")


@pytest.mark.parametrize("nombre_bd", ["bitacora_cafetera", "bitacora_cafetera_dev_copia", "dev"])
def test_verificar_destino_rechaza_otra_base_sin_la_opcion(nombre_bd):
    assert cargador.verificar_destino(nombre_bd, permitir_otra=False, reiniciar=False, leer=_no_debe_llamarse) is False


def test_verificar_destino_con_la_opcion_exige_el_nombre_exacto():
    assert cargador.verificar_destino("bitacora_cafetera", True, False, leer=lambda _: "bitacora") is False
    assert cargador.verificar_destino("bitacora_cafetera", True, False, leer=lambda _: "") is False
    assert cargador.verificar_destino("bitacora_cafetera", True, False, leer=lambda _: " bitacora_cafetera ") is True


def test_verificar_destino_en_dev():
    assert cargador.verificar_destino("bitacora_cafetera_dev", False, False, leer=_no_debe_llamarse) is True
    # --reiniciar también pide confirmación en dev.
    assert cargador.verificar_destino("bitacora_cafetera_dev", False, True, leer=lambda _: "si") is False
    assert cargador.verificar_destino(
        "bitacora_cafetera_dev", False, True, leer=lambda _: "bitacora_cafetera_dev"
    ) is True


@pytest.mark.parametrize(
    "argumentos, respuesta",
    [([], None), (["--reiniciar"], "bitacora_cafetera"), (["--permitir-otra-base"], "bitacora_cafetera_dev")],
)
def test_main_no_se_conecta_a_produccion_sin_confirmar(monkeypatch, capsys, argumentos, respuesta):
    monkeypatch.setenv("MONGODB_URI", "mongodb://no-existe.invalid:1")
    monkeypatch.setenv("NOMBRE_BD", "bitacora_cafetera")
    monkeypatch.setattr("builtins.input", (lambda _="": respuesta) if respuesta else _no_debe_llamarse)
    monkeypatch.setattr(cargador, "getpass", _no_debe_llamarse)
    monkeypatch.setattr(cargador, "MongoClient", _no_debe_llamarse)
    assert cargador.main(argumentos) == 1
    salida = capsys.readouterr().out
    assert "no-existe" not in salida
    assert re.search(r"Base de datos: bitacora_cafetera\n", salida)
