"""Reinicio de los datos de demostración (paso E1): aplicacion/servicios/demostracion.py.

Se carga la demo con una referencia fija, se cambia como lo haría un
visitante y se comprueba que el reinicio:
- deja las fincas y los lotes de los 5 productores demo como en la carga,
  con los códigos fijos 0002 a 0031;
- no toca las 7 cuentas (las sesiones abiertas siguen valiendo), ni los
  datos de otros productores, ni al administrador principal;
- baja los contadores que solo gastó la demo, y no los que usan lotes reales;
- se puede repetir, también después de fallar a mitad de camino.
También prueba la opción --solo-datos del cargador.
"""

from datetime import date, timedelta

import pytest

from aplicacion.catalogos import CORREO_DEMO_PRODUCTOR
from aplicacion.servicios import demostracion
from aplicacion.servicios import fincas as servicio_fincas
from aplicacion.servicios.demostracion import ErrorDemo
from aplicacion.utilidades import fechas
from base_de_datos.semillas import generar_datos as datos
from herramientas import cargar_demostracion as cargador
from pruebas import datos_ejemplo
from pruebas.conftest import CONTRASENA_PRUEBA, NOMBRE_BD_PRUEBAS, crear_usuario_prueba, iniciar

REFERENCIA = date(2026, 11, 20)


@pytest.fixture
def hoy_fijo(monkeypatch):
    monkeypatch.setattr(fechas, "hoy_colombia", lambda: REFERENCIA)


@pytest.fixture
def cargado(bd_limpia, hoy_fijo):
    cargador.cargar(bd_limpia, CONTRASENA_PRUEBA, REFERENCIA)
    return bd_limpia


def _reiniciar(bd):
    return demostracion.reiniciar_datos(bd, REFERENCIA)


def _ids_demo(bd):
    return demostracion.buscar_cuentas_demo(bd)["productores"].values()


def _huella(bd):
    """Fincas y lotes de la demo sin sus _id (que cambian al reiniciar)."""
    productores = list(_ids_demo(bd))
    nombres = {}
    fincas = []
    for finca in bd.fincas.find({"productor_id": {"$in": productores}}):
        nombres[finca.pop("_id")] = finca["nombre"]
        fincas.append(finca)
    lotes = []
    for lote in bd.lotes.find({"productor_id": {"$in": productores}}):
        del lote["_id"]
        lote["finca_id"] = nombres.get(lote["finca_id"])
        lotes.append(lote)
    return sorted(fincas, key=lambda finca: finca["nombre"]), sorted(lotes, key=lambda lote: lote["codigo"])


def _contador(bd, anio=2026):
    return (bd.contadores.find_one({"_id": f"lotes-{anio}"}) or {}).get("valor")


def _rosa(bd):
    return bd.usuarios.find_one({"correo": CORREO_DEMO_PRODUCTOR})


def _jugar_como_visitante(bd):
    """Lo que puede hacer un visitante: registrar, eliminar, avanzar etapas y catar."""
    rosa = _rosa(bd)
    # Una finca nueva, con la sesión demo (tope incluido).
    servicio_fincas.crear(bd, {"rol": "productor", "productor_id": rosa["productor_id"], "es_demo": True}, {
        "nombre": "La Nueva", "vereda": "Turminá", "municipio": "Inzá", "altura_msnm": 1800,
        "hectareas_cafe": 1.0, "variedades": ["castillo"],
    })
    # Un lote nuevo con el contador real (0032).
    nuevo = bd.lotes.find_one({"productor_id": rosa["productor_id"], "estado": "en_proceso"}, {"_id": 0})
    valor = bd.contadores.find_one_and_update({"_id": "lotes-2026"}, {"$inc": {"valor": 1}}, return_document=True)
    bd.lotes.insert_one({**nuevo, "codigo": f"CAU-2026-{valor['valor']:04d}"})
    # Un lote eliminado (sin cata ni venta).
    bd.lotes.delete_one({"productor_id": rosa["productor_id"], "estado": "listo_para_cata"})
    # Una cata nueva y una etapa avanzada.
    catadora = bd.usuarios.find_one({"rol": "catador", "es_demo": True})
    bd.lotes.update_one({"estado": "listo_para_cata", "cata": {"$exists": False}}, {"$set": {
        "estado": "catado",
        "cata": {"puntaje": 86.0, "clasificacion": "excelente", "notas": ["panela"], "observaciones": "Prueba.",
                 "catador_id": catadora["_id"], "catador_nombre": catadora["nombre"],
                 "fecha": fechas.a_fecha_utc(REFERENCIA - timedelta(days=1))},
    }})
    bd.lotes.update_one({"etapas.beneficio.estado": "en_curso"}, {"$set": {"etapas.beneficio.horas_fermentacion": 99}})


# ---------- Deja la demo como en la carga ----------


def test_reiniciar_deja_las_fincas_y_los_lotes_originales(cargado):
    original = _huella(cargado)
    _jugar_como_visitante(cargado)
    assert _huella(cargado) != original

    resumen = _reiniciar(cargado)

    assert _huella(cargado) == original
    fincas, lotes = original
    assert [lote["codigo"] for lote in lotes] == [f"CAU-2026-{numero:04d}" for numero in range(2, 32)]
    assert resumen["fincas"] == {"borradas": 8, "cargadas": 7}
    assert resumen["lotes"]["borrados"] == 30 and resumen["lotes"]["cargados"] == 30
    assert resumen["lotes"]["por_estado"] == {
        "en_proceso": 5, "listo_para_cata": 5, "catado": 5, "en_venta": 4, "vendido": 11,
    }
    # El 0032 del visitante desaparece y el contador vuelve al último código fijo.
    assert cargado.lotes.count_documents({"codigo": "CAU-2026-0032"}) == 0
    assert _contador(cargado) == 31
    assert resumen["contadores"] == [{"anio": 2026, "antes": 32, "despues": 31, "bajado": True, "motivo": None}]


def test_cada_productor_demo_tiene_exactamente_lo_suyo(cargado):
    _jugar_como_visitante(cargado)
    _reiniciar(cargado)
    productores = demostracion.buscar_cuentas_demo(cargado)["productores"]
    for clave, productor_id in productores.items():
        esperadas = {finca["nombre"] for finca in datos.FINCAS if finca["productor"] == clave}
        assert {finca["nombre"] for finca in cargado.fincas.find({"productor_id": productor_id})} == esperadas
        claves_fincas = {finca["clave"] for finca in datos.FINCAS if finca["productor"] == clave}
        esperados = sum(1 for lote in datos.LOTES if lote["finca"] in claves_fincas)
        assert cargado.lotes.count_documents({"productor_id": productor_id}) == esperados
    assert cargado.lotes.count_documents({}) == 30


def test_dos_veces_seguidas_deja_lo_mismo(cargado):
    _jugar_como_visitante(cargado)
    _reiniciar(cargado)
    primera = _huella(cargado)
    segunda_vez = _reiniciar(cargado)
    assert _huella(cargado) == primera
    assert segunda_vez["fincas"] == {"borradas": 7, "cargadas": 7}
    assert segunda_vez["lotes"]["borrados"] == 30
    assert segunda_vez["contadores"] == [{"anio": 2026, "antes": 31, "despues": 31, "bajado": False, "motivo": None}]


def test_si_falla_despues_de_borrar_la_siguiente_lo_completa(cargado, monkeypatch):
    original = _huella(cargado)

    def falla(bd, lotes):
        bd.lotes.insert_many(lotes[:5])  # a medias
        raise RuntimeError("se cayó la conexión")

    monkeypatch.setattr(demostracion, "insertar_lotes", falla)
    with pytest.raises(RuntimeError):
        _reiniciar(cargado)
    assert cargado.lotes.count_documents({}) == 5
    monkeypatch.undo()
    monkeypatch.setattr(fechas, "hoy_colombia", lambda: REFERENCIA)

    _reiniciar(cargado)
    assert _huella(cargado) == original


# ---------- No toca cuentas ni datos ajenos ----------


def test_las_cuentas_no_cambian_y_la_sesion_sigue_valiendo(app, cargado):
    cuentas = {usuario["_id"]: usuario for usuario in cargado.usuarios.find({"es_demo": True})}
    productores = list(cargado.productores.find())
    assert len(cuentas) == 7
    cliente = app.test_client()
    assert iniciar(cliente, CORREO_DEMO_PRODUCTOR).status_code == 200
    cuentas = {usuario["_id"]: usuario for usuario in cargado.usuarios.find({"es_demo": True})}  # con ultimo_ingreso

    _jugar_como_visitante(cargado)
    _reiniciar(cargado)

    assert {usuario["_id"]: usuario for usuario in cargado.usuarios.find({"es_demo": True})} == cuentas
    assert list(cargado.productores.find()) == productores
    respuesta = cliente.get("/api/lotes")
    assert respuesta.status_code == 200
    assert len(respuesta.get_json()["lotes"]) == 7


def test_no_toca_a_otros_productores_ni_al_principal(cargado):
    principal = crear_usuario_prueba(cargado, "administrador", correo="principal@ejemplo.co")
    ajeno = crear_usuario_prueba(cargado, "productor", correo="aurelio@ejemplo.co")
    cargado.fincas.insert_one(datos_ejemplo.finca_la_esperanza())
    lote_ajeno = cargado.lotes.insert_one(datos_ejemplo.lote_0152_honey()).inserted_id
    antes = {
        "usuarios": list(cargado.usuarios.find({"_id": {"$in": [principal, ajeno]}})),
        "productor": cargado.productores.find_one({"_id": datos_ejemplo.ID_PRODUCTOR_AURELIO}),
        "finca": cargado.fincas.find_one({"_id": datos_ejemplo.ID_FINCA_LA_ESPERANZA}),
        "lote": cargado.lotes.find_one({"_id": lote_ajeno}),
    }
    _reiniciar(cargado)
    assert list(cargado.usuarios.find({"_id": {"$in": [principal, ajeno]}})) == antes["usuarios"]
    assert cargado.productores.find_one({"_id": datos_ejemplo.ID_PRODUCTOR_AURELIO}) == antes["productor"]
    assert cargado.fincas.find_one({"_id": datos_ejemplo.ID_FINCA_LA_ESPERANZA}) == antes["finca"]
    assert cargado.lotes.find_one({"_id": lote_ajeno}) == antes["lote"]


# ---------- Contadores ----------


def test_con_un_lote_ajeno_del_anio_el_contador_no_baja(cargado):
    cargado.lotes.insert_one(datos_ejemplo.lote_0152_honey())
    cargado.contadores.update_one({"_id": "lotes-2026"}, {"$set": {"valor": 152}})
    resumen = _reiniciar(cargado)
    assert _contador(cargado) == 152
    fila = resumen["contadores"][0]
    assert fila["bajado"] is False and "CAU-2026-0152" in fila["motivo"]


def test_sin_lotes_ajenos_el_contador_baja_al_ultimo_codigo_fijo(cargado):
    cargado.contadores.update_one({"_id": "lotes-2026"}, {"$set": {"valor": 40}})
    _reiniciar(cargado)
    assert _contador(cargado) == 31


def test_un_lote_demo_de_otro_anio_desaparece_y_su_contador_vuelve_a_cero(cargado):
    rosa = _rosa(cargado)
    lote = cargado.lotes.find_one({"productor_id": rosa["productor_id"]}, {"_id": 0})
    cargado.lotes.insert_one({**lote, "codigo": "CAU-2027-0001"})
    cargado.contadores.insert_one({"_id": "lotes-2027", "valor": 1})
    resumen = _reiniciar(cargado)
    assert cargado.lotes.count_documents({"codigo": "CAU-2027-0001"}) == 0
    assert _contador(cargado, 2027) == 0
    assert resumen["contadores"][1] == {"anio": 2027, "antes": 1, "despues": 0, "bajado": True, "motivo": None}


def test_un_contador_alto_sin_lotes_de_ese_anio_vuelve_a_cero(cargado):
    # Un ciclo de registrar y eliminar en 2027 lo dejó alto sin ningún lote.
    cargado.contadores.insert_one({"_id": "lotes-2027", "valor": 500})
    _reiniciar(cargado)
    assert _contador(cargado, 2027) == 0


def test_con_un_lote_ajeno_de_otro_anio_su_contador_no_cambia(cargado):
    cargado.lotes.insert_one({**datos_ejemplo.lote_0152_honey(), "codigo": "CAU-2027-0007"})
    cargado.contadores.insert_one({"_id": "lotes-2027", "valor": 7})
    resumen = _reiniciar(cargado)
    assert _contador(cargado, 2027) == 7
    assert "CAU-2027-0007" in resumen["contadores"][1]["motivo"]


def test_crea_el_contador_si_no_existe(cargado):
    cargado.contadores.delete_many({})
    resumen = _reiniciar(cargado)
    assert _contador(cargado) == 31
    assert resumen["contadores"] == [{"anio": 2026, "antes": None, "despues": 31, "bajado": False, "motivo": None}]


# ---------- Se detiene sin cambiar nada ----------


def test_un_codigo_fijo_ocupado_por_un_lote_ajeno_no_borra_nada(cargado):
    original = _huella(cargado)
    cargado.lotes.update_one({"codigo": "CAU-2026-0010"}, {"$set": {"codigo": "CAU-2026-0900"}})
    cargado.lotes.insert_one({**datos_ejemplo.lote_0152_honey(), "codigo": "CAU-2026-0010"})
    antes = _huella(cargado)
    with pytest.raises(ErrorDemo, match="CAU-2026-0010"):
        _reiniciar(cargado)
    assert _huella(cargado) == antes != original


def _sin_es_demo(bd):
    bd.usuarios.update_one({"correo": CORREO_DEMO_PRODUCTOR}, {"$set": {"es_demo": False}})


def _otra_cedula(bd):
    bd.productores.update_one({"_id": _rosa(bd)["productor_id"]}, {"$set": {"documento": "99999999"}})


@pytest.mark.parametrize("preparar", [_sin_es_demo, _otra_cedula])
def test_si_falta_una_cuenta_demo_no_borra_nada(cargado, preparar):
    preparar(cargado)
    with pytest.raises(ErrorDemo, match=CORREO_DEMO_PRODUCTOR):
        _reiniciar(cargado)
    assert cargado.lotes.count_documents({}) == 30 and cargado.fincas.count_documents({}) == 7


def test_la_referencia_no_puede_ser_futura(cargado):
    with pytest.raises(ValueError):
        demostracion.reiniciar_datos(cargado, REFERENCIA + timedelta(days=1))
    assert cargado.lotes.count_documents({}) == 30


# ---------- Códigos estables ----------


@pytest.mark.parametrize("referencia", [date(2026, 11, 20), date(2027, 3, 1), date(2027, 12, 31)])
def test_los_codigos_no_dependen_del_dia(referencia):
    catador = {"_id": datos_ejemplo.ID_USUARIA_LUZ_MARINA, "nombre": "Luz Marina Ordóñez"}

    def codigos(dia):
        lotes = [{**datos.armar_lote(indice, dia, {}, catador), "indice": indice} for indice in range(len(datos.LOTES))]
        return {lote["indice"]: lote["codigo"] for lote in datos.ordenar_y_codificar(lotes)}

    assert codigos(referencia) == codigos(date(2026, 11, 20))


# ---------- --solo-datos ----------


def _no_debe_llamarse(*args, **kwargs):
    raise AssertionError("no debía llegar hasta aquí")


@pytest.fixture
def consola(monkeypatch, cargado):
    monkeypatch.setenv("NOMBRE_BD", NOMBRE_BD_PRUEBAS)
    monkeypatch.setattr("builtins.input", lambda pregunta="": NOMBRE_BD_PRUEBAS)
    monkeypatch.setattr(cargador, "getpass", _no_debe_llamarse)
    return cargado


def test_solo_datos_reinicia_sin_pedir_contrasena(consola, capsys):
    original = _huella(consola)
    usuarios = list(consola.usuarios.find())
    _jugar_como_visitante(consola)
    assert cargador.main(["--permitir-otra-base", "--solo-datos"]) == 0
    salida = capsys.readouterr().out
    assert "8 borradas, 7 cargadas" in salida
    assert "lotes-2026: 32 → 31" in salida
    assert _huella(consola) == original
    assert list(consola.usuarios.find()) == usuarios


def test_solo_datos_sin_cuentas_sugiere_reiniciar(consola, capsys):
    consola.usuarios.delete_many({"rol": "catador"})
    assert cargador.main(["--permitir-otra-base", "--solo-datos"]) == 1
    assert "--reiniciar" in capsys.readouterr().out
    assert consola.lotes.count_documents({}) == 30


def test_solo_datos_sin_confirmar_no_se_conecta(monkeypatch, capsys):
    monkeypatch.setenv("MONGODB_URI", "mongodb://no-existe.invalid:1")
    monkeypatch.setenv("NOMBRE_BD", "bitacora_cafetera_dev")
    monkeypatch.setattr("builtins.input", lambda _="": "otra")
    monkeypatch.setattr(cargador, "getpass", _no_debe_llamarse)
    monkeypatch.setattr(cargador, "MongoClient", _no_debe_llamarse)
    # También en una base _dev pide escribir el nombre.
    assert cargador.main(["--solo-datos"]) == 1
    assert "no-existe" not in capsys.readouterr().out


def test_solo_datos_y_reiniciar_son_excluyentes():
    with pytest.raises(SystemExit):
        cargador.main(["--solo-datos", "--reiniciar"])
