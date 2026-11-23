"""Paneles de los tres roles (paso 7b; modelo de datos, sección 8.5).

Sobre los diez lotes conocidos de test_reportes.py se agregan cuatro de Aurelio
con actividad en noviembre de 2026 (el mes del corte, «hoy» es el 19 nov):

    A8  CAU-2026-0011 catado     cata 85,00 el 3 nov (del catador de la prueba)
    A9  CAU-2026-0012 en venta   cata 85,01 el 10 nov  → promedio 85,005 → 85,01
    A10 CAU-2026-0013 listo para cata, secado 9 abr (empata con B3, CAU-2026-0010)
    A11 CAU-2026-0014 listo para cata pero ya con cata (oct): no espera cata

Las ventas del mes son las de Rosa: B1 (50 kg, 19 nov) y B2 (60 kg, 20 nov).
Se comprueba también:
- el alcance: el productor solo ve lo suyo y no recibe el nombre del productor;
- los planes (explain): el productor usa lotes_productor_actividad y el
  administrador hace COLLSCAN (decidido y documentado);
- la cata a ciegas del panel del catador, en claves y valores;
- roles, sesión, parámetros y la CSP de la página.
"""

from datetime import date
from pathlib import Path

import pytest

from aplicacion.servicios import panel as servicio_panel
from aplicacion.servicios import reportes
from aplicacion.utilidades import fechas
from pruebas import datos_ejemplo
from pruebas.conftest import token_csrf
from pruebas.datos_ejemplo import utc
from pruebas.test_catas import CLAVES_PROHIBIDAS, _claves, _valores
from pruebas.test_reportes import (
    HOY,
    ID_AURELIO,
    ID_ROSA,
    ORIGEN_AURELIO,
    ORIGEN_ROSA_CAJIBIO,
    ORIGEN_ROSA_INZA,
    _entrar,
    _etapas_del_plan,
    _explain,
    _lote,
    datos,  # noqa: F401 (fixture)
    hoy_fijo,  # noqa: F401 (fixture con autouse: «hoy» es el 19 nov 2026)
)

RAIZ = Path(__file__).resolve().parent.parent
FINCA_AURELIO = datos_ejemplo.ID_FINCA_LA_ESPERANZA
CORREO_CATADOR = "catador-10.71.0.4@ejemplo.co"
INICIO_MES, INICIO_SIGUIENTE = servicio_panel.limites_del_mes(HOY)


def _lotes_de_noviembre():
    a8 = _lote(11, ID_AURELIO, FINCA_AURELIO, ORIGEN_AURELIO, "lavado", "catado",
               (85.00, utc(2026, 11, 3, 15), ["panela"]))
    a8["actualizado_en"] = utc(2026, 11, 3, 15)
    a9 = _lote(12, ID_AURELIO, FINCA_AURELIO, ORIGEN_AURELIO, "honey", "en_venta",
               (85.01, utc(2026, 11, 10, 15), ["floral"]))
    a9["actualizado_en"] = utc(2026, 11, 10, 15)
    # El mismo fin de secado que B3 (9 abr): desempata el código, y B3 (0010) va primero.
    a10 = _lote(13, ID_AURELIO, FINCA_AURELIO, ORIGEN_AURELIO, "natural", "listo_para_cata")
    a10["actualizado_en"] = utc(2026, 11, 12)
    # Listo para cata, pero con cata (corrección por Compass): no cuenta como «espera cata»,
    # aunque su secado terminó antes que el de los otros dos.
    a11 = _lote(14, ID_AURELIO, FINCA_AURELIO, ORIGEN_AURELIO, "lavado", "listo_para_cata",
                (83.00, utc(2026, 10, 5, 15), ["caramelo"]))
    a11["etapas"]["secado"]["fecha_fin"] = utc(2026, 4, 8)
    a11["actualizado_en"] = utc(2026, 10, 5, 15)
    return a8, a9, a10, a11


@pytest.fixture
def datos_panel(datos):  # noqa: F811
    a8, a9, a10, a11 = _lotes_de_noviembre()
    datos.lotes.insert_many([a8, a9, a10, a11])
    # B3 se vuelve a insertar después de A10: así el orden natural no decide el desempate.
    b3 = datos.lotes.find_one_and_delete({"codigo": "CAU-2026-0010"})
    datos.lotes.insert_one(b3)
    # La «otra Rosa» sin lotes queda inactiva: 2 productores activos de 3.
    datos.productores.update_one({"_id": {"$nin": [ID_AURELIO, ID_ROSA]}}, {"$set": {"activo": False}})
    return datos


@pytest.fixture
def como_admin(app, datos_panel):
    return _entrar(app, datos_panel, "administrador", "10.71.0.1")


@pytest.fixture
def como_aurelio(app, datos_panel):
    return _entrar(app, datos_panel, "productor", "10.71.0.2", ID_AURELIO)


@pytest.fixture
def como_rosa(app, datos_panel):
    return _entrar(app, datos_panel, "productor", "10.71.0.3", ID_ROSA)


@pytest.fixture
def como_catador(app, datos_panel):
    cliente = _entrar(app, datos_panel, "catador", "10.71.0.4")
    catador_id = datos_panel.usuarios.find_one({"correo": CORREO_CATADOR})["_id"]
    # A8 (noviembre) y A11 (octubre) son catas suyas; las demás, de otro catador.
    datos_panel.lotes.update_many(
        {"codigo": {"$in": ["CAU-2026-0011", "CAU-2026-0014"]}},
        {"$set": {"cata.catador_id": catador_id}},
    )
    return cliente


def _panel(cliente):
    respuesta = cliente.get("/api/panel")
    assert respuesta.status_code == 200, respuesta.get_json()
    return respuesta.get_json()


def _codigos(panel):
    return [lote["codigo"] for lote in panel["recientes"]]


# ---------- Administrador ----------


def test_cifras_del_administrador(como_admin):
    panel = _panel(como_admin)
    assert panel["fecha_corte"] == "2026-11-19"
    # Sin vender: A3, A4, A5, B3, A8, A9, A10 y A11, en La Esperanza y Los Naranjos.
    assert panel["activos"] == {"lotes": 8, "fincas": 2}
    # (85,00 + 85,01) / 2 = 85,005 → 85,01 con 0,5 hacia arriba ($round daría 85,0).
    assert panel["catados_mes"] == {"lotes": 2, "puntaje_promedio": 85.01}
    # B1 (19 nov) y B2 (20 nov): el mes entero, no solo hasta hoy.
    assert panel["vendido_mes"] == {"ventas": 2, "kg_vendidos": 110}
    assert panel["productores"] == {"activos": 2, "registrados": 3}


def test_esperan_cata_desempata_por_codigo_y_exige_que_no_haya_cata(como_admin):
    esperan = _panel(como_admin)["esperan_cata"]
    # A11 tiene el secado más antiguo, pero ya tiene cata: no cuenta.
    assert esperan["lotes"] == 2
    assert esperan["mas_antiguo"] == "CAU-2026-0010"
    assert esperan["desde"].startswith("2026-04-09T05:00:00")


def test_esperan_cata_coincide_con_las_catas_pendientes(datos_panel):
    from aplicacion.servicios import catas

    pendientes = catas.listar_pendientes(datos_panel, {})
    panel = servicio_panel.generar(datos_panel, {"rol": "administrador"})
    assert panel["esperan_cata"]["lotes"] == pendientes["total_general"]
    assert panel["esperan_cata"]["mas_antiguo"] == pendientes["mas_antiguo"]["codigo"]


def test_lotes_recientes_del_administrador(como_admin):
    panel = _panel(como_admin)
    # Por última actividad; los empatados del 1 nov, por _id descendente (como la lista de lotes).
    assert _codigos(panel) == ["CAU-2026-0013", "CAU-2026-0012", "CAU-2026-0011", "CAU-2026-0010", "CAU-2026-0009"]
    primero = panel["recientes"][0]
    assert set(primero) == {
        "_id", "codigo", "finca", "municipio", "productor", "proceso", "tipo_honey",
        "estado", "etapa_actual", "actualizado_en",
    }
    assert primero["productor"] == "Aurelio Muñoz Daza"
    assert primero["etapa_actual"] == {"etapa": "secado", "estado": "completada"}


def test_el_panel_es_una_sola_agregacion_sobre_lotes(datos_panel, monkeypatch):
    llamadas = []
    original = type(datos_panel.lotes).aggregate

    def contar(coleccion, pipeline, *args, **kwargs):
        llamadas.append(coleccion.name)
        return original(coleccion, pipeline, *args, **kwargs)

    monkeypatch.setattr(type(datos_panel.lotes), "aggregate", contar)
    servicio_panel.generar(datos_panel, {"rol": "administrador"})
    assert llamadas == ["lotes", "productores"]


# ---------- Productor ----------


def test_cifras_de_aurelio(como_aurelio):
    panel = _panel(como_aurelio)
    assert panel["activos"] == {"lotes": 7, "fincas": 1}
    assert panel["catados_mes"] == {"lotes": 2, "puntaje_promedio": 85.01}
    assert panel["vendido_mes"] == {"ventas": 0, "kg_vendidos": 0}
    assert panel["esperan_cata"]["lotes"] == 1
    assert panel["esperan_cata"]["mas_antiguo"] == "CAU-2026-0013"
    assert _codigos(panel) == ["CAU-2026-0013", "CAU-2026-0012", "CAU-2026-0011", "CAU-2026-0007", "CAU-2026-0006"]
    assert "productores" not in panel


def test_cifras_de_rosa(como_rosa):
    panel = _panel(como_rosa)
    assert panel["activos"] == {"lotes": 1, "fincas": 1}
    assert panel["catados_mes"] == {"lotes": 0, "puntaje_promedio": None}
    assert panel["vendido_mes"] == {"ventas": 2, "kg_vendidos": 110}
    assert panel["esperan_cata"]["mas_antiguo"] == "CAU-2026-0010"
    assert _codigos(panel) == ["CAU-2026-0010", "CAU-2026-0009", "CAU-2026-0008"]


def test_el_productor_no_recibe_el_nombre_del_productor_ni_datos_de_otros(como_rosa):
    respuesta = como_rosa.get("/api/panel")
    assert all("productor" not in lote for lote in respuesta.get_json()["recientes"])
    texto = respuesta.get_data(as_text=True)
    for ajeno in ("La Esperanza", "Aurelio", "Siberia", str(ID_AURELIO), "CAU-2026-0013"):
        assert ajeno not in texto


def test_productor_sin_lotes(app, datos_panel):
    from pruebas.conftest import crear_productor_prueba

    otra = crear_productor_prueba(datos_panel, nombre="Sin Lotes", documento="11111111", telefono="3000000000")
    panel = _panel(_entrar(app, datos_panel, "productor", "10.71.0.9", otra))
    assert panel["activos"] == {"lotes": 0, "fincas": 0}
    assert panel["catados_mes"] == {"lotes": 0, "puntaje_promedio": None}
    assert panel["vendido_mes"] == {"ventas": 0, "kg_vendidos": 0}
    assert panel["esperan_cata"] == {"lotes": 0, "mas_antiguo": None, "desde": None}
    assert panel["recientes"] == []


def test_el_productor_no_puede_elegir_el_alcance(como_rosa):
    for consulta in (f"?productor_id={ID_AURELIO}", "?alcance=todos", "?productor_id[$ne]=x", "?$where=1"):
        assert como_rosa.get(f"/api/panel{consulta}").status_code == 400, consulta


# ---------- Catador (a ciegas) ----------


def test_panel_del_catador(como_catador):
    panel = _panel(como_catador)
    assert set(panel) == {"fecha_corte", "por_catar", "mas_antiguo", "pendientes", "mis_catas"}
    assert panel["por_catar"] == 2
    assert panel["mas_antiguo"]["codigo"] == "CAU-2026-0010"
    assert [lote["codigo"] for lote in panel["pendientes"]] == ["CAU-2026-0010", "CAU-2026-0013"]
    # Solo sus catas: A8 este mes y A11 en octubre.
    assert panel["mis_catas"] == {"este_mes": 1, "total": 2}


def test_el_catador_ve_como_mucho_tres_pendientes(como_catador, datos_panel):
    for numero in (15, 16, 17):
        datos_panel.lotes.insert_one(_lote(numero, ID_ROSA, datos_ejemplo.ID_FINCA_LA_ESPERANZA, ORIGEN_ROSA_INZA,
                                           "lavado", "listo_para_cata"))
    panel = _panel(como_catador)
    assert panel["por_catar"] == 5
    assert len(panel["pendientes"]) == servicio_panel.PENDIENTES_PANEL == 3


def test_el_panel_del_catador_es_a_ciegas(como_catador, datos_panel):
    claves_lote = {"_id", "codigo", "proceso", "tipo_honey", "variedad", "humedad_final", "listo_desde", "muestra_g"}
    identificadores, alturas = set(), set()
    for origen in (ORIGEN_AURELIO, ORIGEN_ROSA_INZA, ORIGEN_ROSA_CAJIBIO):
        identificadores |= {origen["finca"], origen["vereda"], origen["municipio"], origen["productor"]}
        alturas.add(origen["altura_msnm"])
    for lote in datos_panel.lotes.find({}, {"productor_id": 1, "finca_id": 1}):
        identificadores |= {str(lote["productor_id"]), str(lote["finca_id"])}

    api = como_catador.get("/api/panel")
    cuerpo = api.get_json()
    assert not CLAVES_PROHIBIDAS & set(_claves(cuerpo))
    assert not alturas & set(_valores(cuerpo))
    assert set(cuerpo["mas_antiguo"]) == claves_lote
    assert all(set(lote) == claves_lote for lote in cuerpo["pendientes"])
    assert set(cuerpo["mis_catas"]) == {"este_mes", "total"}

    pagina = como_catador.get("/panel")
    assert pagina.status_code == 200
    for respuesta, descripcion in ((api, "api"), (pagina, "página")):
        texto = respuesta.get_data(as_text=True)
        for valor in identificadores:
            assert valor not in texto, f"{descripcion}: aparece «{valor}»"


def test_el_catador_no_corre_el_facet(datos_panel, monkeypatch):
    def prohibido(*args, **kwargs):
        raise AssertionError("El panel del catador no debe usar pipeline_panel")

    monkeypatch.setattr(servicio_panel, "pipeline_panel", prohibido)
    catador = {"rol": "catador", "_id": datos_ejemplo.ID_PRODUCTOR_AURELIO}
    assert servicio_panel.generar(datos_panel, catador)["por_catar"] == 2


def test_catador_sin_pendientes_ni_catas(app, bd_limpia):
    cliente = _entrar(app, bd_limpia, "catador", "10.71.0.8")
    panel = _panel(cliente)
    assert panel["por_catar"] == 0
    assert panel["mas_antiguo"] is None
    assert panel["pendientes"] == []
    assert panel["mis_catas"] == {"este_mes": 0, "total": 0}


# ---------- Planes (explain) ----------


def test_el_productor_usa_su_indice(datos_panel):
    pipeline = reportes.pipeline_panel({"productor_id": ID_AURELIO}, INICIO_MES, INICIO_SIGUIENTE)
    etapas, indices = _etapas_del_plan(_explain(datos_panel, pipeline))
    assert "IXSCAN" in etapas, etapas
    assert "COLLSCAN" not in etapas, etapas
    assert indices == {"lotes_productor_actividad"}, indices


def test_el_administrador_hace_collscan(datos_panel):
    # Decidido (modelo de datos, sección 8.5): los sub-pipelines de $facet no usan
    # índices y el panel necesita todos los lotes. Si esto cambia, hay que documentarlo.
    pipeline = reportes.pipeline_panel({}, INICIO_MES, INICIO_SIGUIENTE)
    etapas, _ = _etapas_del_plan(_explain(datos_panel, pipeline))
    assert "COLLSCAN" in etapas, etapas


def test_las_catas_del_catador_usan_su_indice(datos_panel):
    pipeline = servicio_panel.pipeline_mis_catas(ID_AURELIO, INICIO_MES, INICIO_SIGUIENTE)
    etapas, indices = _etapas_del_plan(_explain(datos_panel, pipeline))
    assert "IXSCAN" in etapas and "COLLSCAN" not in etapas, etapas
    assert indices == {"lotes_catador"}, indices


def test_el_alcance_va_antes_del_facet():
    pipeline = reportes.pipeline_panel({"productor_id": ID_AURELIO}, INICIO_MES, INICIO_SIGUIENTE)
    assert pipeline[0] == {"$match": {"productor_id": ID_AURELIO}}
    assert list(pipeline[1]) == ["$facet"]
    assert reportes.pipeline_panel({}, INICIO_MES, INICIO_SIGUIENTE)[0] == {"$match": {}}


def test_los_recientes_usan_la_proyeccion_de_las_listas():
    from aplicacion.servicios.lotes import PROYECCION_LOTE_LISTA

    facetas = reportes.pipeline_panel({}, INICIO_MES, INICIO_SIGUIENTE)[1]["$facet"]
    assert facetas["recientes"][-1] == {"$project": PROYECCION_LOTE_LISTA}
    assert facetas["esperan_cata"][0] == {"$match": {"estado": "listo_para_cata", "cata": {"$exists": False}}}


def test_limites_del_mes():
    assert servicio_panel.limites_del_mes(date(2026, 11, 19)) == (utc(2026, 11, 1), utc(2026, 12, 1))
    assert servicio_panel.limites_del_mes(date(2026, 12, 31)) == (utc(2026, 12, 1), utc(2027, 1, 1))


# ---------- Roles, sesión y página ----------


def test_sin_sesion(cliente, datos_panel):
    assert cliente.get("/api/panel").status_code == 401
    respuesta = cliente.get("/panel")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/iniciar-sesion")


def test_sesion_invalidada(como_aurelio, datos_panel):
    token_csrf(como_aurelio)
    datos_panel.usuarios.update_many({"rol": "productor"}, {"$inc": {"version_sesion": 1}})
    assert como_aurelio.get("/api/panel").status_code == 401


def test_la_api_no_acepta_escrituras(como_admin):
    token = token_csrf(como_admin)
    for metodo in ("POST", "PUT", "PATCH", "DELETE"):
        respuesta = como_admin.open("/api/panel", method=metodo, json={}, headers={"X-CSRFToken": token})
        assert respuesta.status_code == 405, metodo


@pytest.mark.parametrize("rol", ["administrador", "productor", "catador"])
def test_pagina_del_panel(app, datos_panel, rol):
    cliente = _entrar(app, datos_panel, rol, "10.71.0.20", ID_AURELIO if rol == "productor" else None)
    pagina = cliente.get("/panel").get_data(as_text=True)
    assert "provisional" not in pagina
    assert "js/paginas/panel.js" in pagina
    assert f'data-rol="{rol}"' in pagina
    # Las cifras no van en el HTML: las trae el JS desde la API.
    for dato in ("CAU-2026", "Cajibío", "La Esperanza"):
        assert dato not in pagina


def test_encabezado_con_saludo_y_fecha():
    assert fechas.formatear_dia_largo(date(2026, 11, 19)) == "jueves 19 nov 2026"
    assert fechas.saludo(5) == fechas.saludo(11) == "Buenos días"
    assert fechas.saludo(12) == fechas.saludo(18) == "Buenas tardes"
    assert fechas.saludo(19) == fechas.saludo(0) == fechas.saludo(4) == "Buenas noches"


def test_la_plantilla_y_el_js_respetan_la_csp():
    archivos = [
        RAIZ / "aplicacion" / "plantillas" / "panel.html",
        RAIZ / "aplicacion" / "estaticos" / "js" / "paginas" / "panel.js",
        RAIZ / "aplicacion" / "estaticos" / "js" / "filas_lote.js",
    ]
    for archivo in archivos:
        texto = archivo.read_text(encoding="utf-8")
        for prohibido in ("innerHTML", "outerHTML", "insertAdjacentHTML", "style=", "onclick", "onsubmit", "eval(", "<style", "<script>"):
            assert prohibido not in texto, f"{archivo.name}: {prohibido}"
