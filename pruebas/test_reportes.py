"""Reportes con agregaciones (paso 7a; modelo de datos, sección 8).

Un conjunto de datos conocido, con lotes en los cinco estados y de dos
productores, da cifras exactas calculadas a mano. Se comprueba también:
- el aislamiento del productor (el productor_id va en el primer $match);
- el redondeo con 0,5 hacia arriba, donde $round de MongoDB redondearía al par;
- que cada pipeline usa un índice (explain);
- que los .js de base_de_datos/consultas/ son los mismos pipelines de la app;
- roles, sesión, rango de fechas y CSP de la página.
"""

import copy
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from bson import ObjectId

from aplicacion.servicios import reportes
from aplicacion.utilidades import fechas
from herramientas.exportar_consultas import CARPETA_CONSULTAS, CONSULTAS, texto_consulta_js
from pruebas import datos_ejemplo
from pruebas.conftest import (
    crear_cuenta_de_productor,
    crear_productor_prueba,
    crear_usuario_prueba,
    iniciar,
    nuevo_cliente,
    token_csrf,
)
from pruebas.datos_ejemplo import utc

RAIZ = Path(__file__).resolve().parent.parent
HOY = date(2026, 11, 19)
RANGO = "?desde=2026-06-01&hasta=2026-11-19"

ID_AURELIO = datos_ejemplo.ID_PRODUCTOR_AURELIO
ID_ROSA = ObjectId("6650a1f0c2b7e4a1d0000102")
FINCA_ROSA_INZA = ObjectId("6650a1f0c2b7e4a1d0000203")
FINCA_ROSA_CAJIBIO = ObjectId("6650a1f0c2b7e4a1d0000204")

ORIGEN_AURELIO = {
    "finca": "La Esperanza", "vereda": "Siberia", "municipio": "Cajibío",
    "altura_msnm": 1780, "productor": "Aurelio Muñoz Daza",
}
ORIGEN_ROSA_INZA = {
    "finca": "Los Naranjos", "vereda": "San Isidro", "municipio": "Inzá",
    "altura_msnm": 1850, "productor": "Rosa Elvira Chicangana",
}
# Rosa también tiene una finca en Cajibío: comparte municipio con Aurelio.
ORIGEN_ROSA_CAJIBIO = {
    "finca": "El Recuerdo", "vereda": "La Pedregosa", "municipio": "Cajibío",
    "altura_msnm": 1720, "productor": "Rosa Elvira Chicangana",
}

BENEFICIO_HONEY = {
    "estado": "completada", "fecha_inicio": utc(2026, 4, 8), "fecha_fin": utc(2026, 4, 9),
    "kg_pergamino_humedo": 470.0, "tipo_honey": "rojo", "porcentaje_mucilago": 60.0,
}
BENEFICIO_NATURAL = {
    "estado": "completada", "fecha_inicio": utc(2026, 4, 8), "fecha_fin": utc(2026, 4, 9),
    "dias_secado_cereza": 24, "metodo_secado_cereza": "camas_africanas",
}


def _lote(numero, productor_id, finca_id, origen, proceso, estado, cata=None, venta=None):
    """Un lote válido para el validador, armado sobre CAU-2026-0147.

    cata: (puntaje, fecha, notas). venta: (fecha_fin, kg, precio) completada, o "en_curso".
    """
    lote = datos_ejemplo.lote_0147_en_venta()
    lote.update({
        "_id": ObjectId(),
        "codigo": f"CAU-2026-{numero:04d}",
        "productor_id": productor_id,
        "finca_id": finca_id,
        "origen": copy.deepcopy(origen),
        "proceso": proceso,
        "estado": estado,
        "creado_en": utc(2026, 4, 7),
        "actualizado_en": utc(2026, 11, 1),
    })
    etapas = lote["etapas"]
    for nombre in ("cosecha", "beneficio", "secado"):
        etapas[nombre]["fecha_inicio"] = utc(2026, 4, 1 + 3 * ["cosecha", "beneficio", "secado"].index(nombre))
        etapas[nombre]["fecha_fin"] = utc(2026, 4, 3 + 3 * ["cosecha", "beneficio", "secado"].index(nombre))
    if proceso == "honey":
        etapas["beneficio"] = dict(BENEFICIO_HONEY)
    elif proceso == "natural":
        etapas["beneficio"] = dict(BENEFICIO_NATURAL)

    if estado == "en_proceso":
        del etapas["secado"]
    if estado in ("en_proceso", "listo_para_cata", "catado"):
        del etapas["venta"]
    if cata is None:
        del lote["cata"]
    else:
        puntaje, fecha, notas = cata
        lote["cata"].update({"puntaje": float(puntaje), "fecha": fecha, "notas": notas})
    if isinstance(venta, tuple):
        fecha_fin, kg, precio = venta
        etapas["venta"] = {
            "estado": "completada",
            "fecha_inicio": utc(2026, 5, 1),
            "fecha_fin": fecha_fin,
            "comprador": "Exportadora Origen Andino",
            "kg_vendidos": float(kg),
            "precio_kg": precio,
            "total": int((Decimal(str(kg)) * precio).to_integral_value()),
        }
    return lote


def _datos_conocidos():
    """Diez lotes. Rango de las pruebas: 1 jun – 19 nov 2026.

    Aurelio (Cajibío)                          Rosa
    A1 lavado vendido  cata 85,00 jul  venta ago 100,5 kg × 30.000   B1 lavado Inzá vendido   cata 86,42 1 jun  venta 19 nov 50 kg × 31.000
    A2 honey  vendido  cata 85,01 ago  venta ago 200 kg × 32.001     B2 honey Cajibío vendido cata 80,00 oct    venta 20 nov (fuera del rango)
    A3 lavado catado   cata 88,50 sep                                B3 lavado Inzá listo para cata
    A4 natural en venta  cata fuera del rango (may)
    A5 lavado en proceso
    A6 natural vendido cata fuera (may)  venta sep 1 kg × 30.000
    A7 natural vendido cata fuera (may)  venta sep 1 kg × 30.001
    """
    a, ra = ID_AURELIO, datos_ejemplo.ID_FINCA_LA_ESPERANZA
    lotes = [
        _lote(1, a, ra, ORIGEN_AURELIO, "lavado", "vendido",
              (85.00, utc(2026, 7, 10, 15), ["panela", "citrico"]), (utc(2026, 8, 5), 100.5, 30000)),
        _lote(2, a, ra, ORIGEN_AURELIO, "honey", "vendido",
              (85.01, utc(2026, 8, 1, 15), ["panela"]), (utc(2026, 8, 20), 200, 32001)),
        _lote(3, a, ra, ORIGEN_AURELIO, "lavado", "catado", (88.50, utc(2026, 9, 15, 15), ["panela", "chocolate"])),
        _lote(4, a, ra, ORIGEN_AURELIO, "natural", "en_venta", (90.00, utc(2026, 5, 20, 15), ["floral"])),
        _lote(5, a, ra, ORIGEN_AURELIO, "lavado", "en_proceso"),
        _lote(6, a, ra, ORIGEN_AURELIO, "natural", "vendido",
              (84.00, utc(2026, 5, 1, 15), ["caramelo"]), (utc(2026, 9, 10), 1, 30000)),
        _lote(7, a, ra, ORIGEN_AURELIO, "natural", "vendido",
              (84.00, utc(2026, 5, 2, 15), ["caramelo"]), (utc(2026, 9, 11), 1, 30001)),
        # La cata de B1 es el mismo 1 de junio (límite inferior incluido)
        # y su venta el 19 de noviembre a medianoche de Colombia (último día incluido).
        _lote(8, ID_ROSA, FINCA_ROSA_INZA, ORIGEN_ROSA_INZA, "lavado", "vendido",
              (86.42, utc(2026, 6, 1, 5), ["citrico"]), (utc(2026, 11, 19), 50, 31000)),
        # La venta de B2 es el 20 de noviembre: hasta_exclusivo, fuera del rango.
        _lote(9, ID_ROSA, FINCA_ROSA_CAJIBIO, ORIGEN_ROSA_CAJIBIO, "honey", "vendido",
              (80.00, utc(2026, 10, 10, 15), ["floral"]), (utc(2026, 11, 20), 60, 31000)),
        _lote(10, ID_ROSA, FINCA_ROSA_INZA, ORIGEN_ROSA_INZA, "lavado", "listo_para_cata"),
    ]
    return lotes


@pytest.fixture(autouse=True)
def hoy_fijo(monkeypatch):
    """«Hoy» es el 19 nov 2026, el corte de las capturas: las cifras no dependen del reloj."""
    monkeypatch.setattr(fechas, "hoy_colombia", lambda: HOY)


@pytest.fixture
def datos(bd_limpia):
    bd_limpia.productores.insert_one(datos_ejemplo.productor_aurelio())
    crear_productor_prueba(bd_limpia)  # otra Rosa sin lotes: no debe aparecer en nada
    bd_limpia.productores.insert_one({
        "_id": ID_ROSA, "nombre": "Rosa Elvira Chicangana", "documento": "34563308", "municipio": "Inzá",
        "telefono": "3216042286", "activo": True, "creado_en": utc(2026, 6, 2),
    })
    bd_limpia.lotes.insert_many(_datos_conocidos())
    return bd_limpia


def _entrar(app, bd, rol, ip, productor_id=None):
    correo = f"{rol}-{ip}@ejemplo.co"
    if productor_id is not None:
        crear_cuenta_de_productor(bd, productor_id, correo)
    else:
        crear_usuario_prueba(bd, rol, correo=correo)
    cliente = nuevo_cliente(app, ip=ip)
    assert iniciar(cliente, correo).status_code == 200
    return cliente


@pytest.fixture
def como_admin(app, datos):
    return _entrar(app, datos, "administrador", "10.70.0.1")


@pytest.fixture
def como_aurelio(app, datos):
    return _entrar(app, datos, "productor", "10.70.0.2", ID_AURELIO)


@pytest.fixture
def como_rosa(app, datos):
    return _entrar(app, datos, "productor", "10.70.0.3", ID_ROSA)


@pytest.fixture
def como_catador(app, datos):
    return _entrar(app, datos, "catador", "10.70.0.4")


def _reportes(cliente, consulta=RANGO):
    respuesta = cliente.get(f"/api/reportes{consulta}")
    assert respuesta.status_code == 200, respuesta.get_json()
    return respuesta.get_json()


def _mes(anio, mes, ventas=0, kg=0, desde_dia=None, hasta_dia=None):
    return {"anio": anio, "mes": mes, "ventas": ventas, "kg_vendidos": kg, "desde_dia": desde_dia, "hasta_dia": hasta_dia}


def _estados(conteos, porcentajes):
    """Filas de 8.4 con los porcentajes calculados a mano (mayor residuo)."""
    estados = ("en_proceso", "listo_para_cata", "catado", "en_venta", "vendido")
    return [
        {"estado": estado, "lotes": lotes, "porcentaje": porcentaje}
        for estado, lotes, porcentaje in zip(estados, conteos, porcentajes, strict=True)
    ]


# ---------- Cifras exactas: administrador ----------


def test_administrador_puntaje_por_municipio(como_admin):
    municipios = _reportes(como_admin)["municipios"]
    # Cajibío: A1 85,00 + A2 85,01 + A3 88,50 + B2 80,00 = 338,51 / 4 = 84,6275 → 84,63.
    # El lote vendido A1 cuenta: el filtro es la fecha de la cata, no el estado.
    assert municipios["filas"] == [
        {"municipio": "Inzá", "lotes_catados": 1, "puntaje_promedio": 86.42},
        {"municipio": "Cajibío", "lotes_catados": 4, "puntaje_promedio": 84.63},
    ]
    # Todos: 424,93 / 5 = 84,986 → 84,99 (ponderado por lotes, no promedio de promedios).
    assert municipios["total"] == {"lotes_catados": 5, "puntaje_promedio": 84.99}


def test_administrador_kilos_por_mes(como_admin):
    meses = _reportes(como_admin)["meses"]
    assert meses["filas"] == [
        _mes(2026, 6),
        _mes(2026, 7),
        _mes(2026, 8, 2, 301),  # 100,5 + 200 = 300,5 → 301 ($round daría 300)
        _mes(2026, 9, 2, 2),
        _mes(2026, 10),
        _mes(2026, 11, 1, 50, hasta_dia=19),  # «Noviembre (al 19)»; la venta del 20 no entra
    ]
    assert meses["total"] == {"ventas": 5, "kg_vendidos": 353}  # 352,5 → 353


def test_administrador_precio_por_proceso(como_admin):
    procesos = _reportes(como_admin)["procesos"]
    assert procesos["filas"] == [
        {"proceso": "honey", "ventas": 1, "kg_vendidos": 200, "ingresos": 6400200, "precio_promedio": 32001},
        # (3.015.000 + 1.550.000) / 150,5 = 30.332,23 → 30.332; los kg 150,5 → 151
        {"proceso": "lavado", "ventas": 2, "kg_vendidos": 151, "ingresos": 4565000, "precio_promedio": 30332},
        # (30.000 + 30.001) / 2 = 30.000,5 → 30.001 ($round daría 30.000)
        {"proceso": "natural", "ventas": 2, "kg_vendidos": 2, "ingresos": 60001, "precio_promedio": 30001},
    ]
    # Ponderado por kilos: 11.025.201 / 352,5 = 31.277,17 → 31.277
    assert procesos["total"] == {"ventas": 5, "kg_vendidos": 353, "ingresos": 11025201, "precio_promedio": 31277}


def test_administrador_lotes_por_estado(como_admin):
    estados = _reportes(como_admin)["estados"]
    assert estados["filas"] == [
        {"estado": "en_proceso", "lotes": 1, "porcentaje": 10},
        {"estado": "listo_para_cata", "lotes": 1, "porcentaje": 10},
        {"estado": "catado", "lotes": 1, "porcentaje": 10},
        {"estado": "en_venta", "lotes": 1, "porcentaje": 10},
        {"estado": "vendido", "lotes": 6, "porcentaje": 60},
    ]
    assert estados["total"] == {"lotes": 10}
    assert estados["fecha_corte"] == "2026-11-19"


def test_lotes_por_estado_no_depende_del_rango(como_admin):
    corto = _reportes(como_admin, "?desde=2026-11-01&hasta=2026-11-02")
    assert corto["estados"]["total"] == {"lotes": 10}


def test_rango_devuelto(como_admin):
    assert _reportes(como_admin)["rango"] == {"desde": "2026-06-01", "hasta": "2026-11-19"}


# ---------- Cifras exactas: productores ----------


def test_aurelio_solo_ve_lo_suyo(como_aurelio):
    datos = _reportes(como_aurelio)
    # Sin la cata de Rosa en Cajibío (B2, 80,00): 258,51 / 3 = 86,17.
    assert datos["municipios"] == {
        "filas": [{"municipio": "Cajibío", "lotes_catados": 3, "puntaje_promedio": 86.17}],
        "total": {"lotes_catados": 3, "puntaje_promedio": 86.17},
    }
    assert datos["meses"]["filas"][2] == _mes(2026, 8, 2, 301)
    assert datos["meses"]["filas"][5] == _mes(2026, 11, hasta_dia=19)
    assert datos["meses"]["total"] == {"ventas": 4, "kg_vendidos": 303}  # 302,5 → 303
    assert datos["procesos"]["filas"] == [
        {"proceso": "honey", "ventas": 1, "kg_vendidos": 200, "ingresos": 6400200, "precio_promedio": 32001},
        {"proceso": "lavado", "ventas": 1, "kg_vendidos": 101, "ingresos": 3015000, "precio_promedio": 30000},
        {"proceso": "natural", "ventas": 2, "kg_vendidos": 2, "ingresos": 60001, "precio_promedio": 30001},
    ]
    # 9.475.201 / 302,5 = 31.322,98 → 31.323
    assert datos["procesos"]["total"] == {"ventas": 4, "kg_vendidos": 303, "ingresos": 9475201, "precio_promedio": 31323}
    # 14,29 / 0 / 14,29 / 14,29 / 57,14: los pisos suman 99 y el punto que falta va al
    # primero de los tres empatados en mayor parte decimal (en proceso).
    assert datos["estados"]["filas"] == _estados((1, 0, 1, 1, 4), (15, 0, 14, 14, 57))
    assert datos["estados"]["total"] == {"lotes": 7}


def test_rosa_solo_ve_lo_suyo(como_rosa):
    datos = _reportes(como_rosa)
    # Rosa comparte Cajibío con Aurelio, pero solo cuenta su propia cata (80,00).
    assert datos["municipios"] == {
        "filas": [
            {"municipio": "Inzá", "lotes_catados": 1, "puntaje_promedio": 86.42},
            {"municipio": "Cajibío", "lotes_catados": 1, "puntaje_promedio": 80.0},
        ],
        "total": {"lotes_catados": 2, "puntaje_promedio": 83.21},
    }
    assert [fila["ventas"] for fila in datos["meses"]["filas"]] == [0, 0, 0, 0, 0, 1]
    assert datos["meses"]["total"] == {"ventas": 1, "kg_vendidos": 50}
    assert datos["procesos"]["filas"] == [
        {"proceso": "lavado", "ventas": 1, "kg_vendidos": 50, "ingresos": 1550000, "precio_promedio": 31000},
    ]
    assert datos["estados"]["filas"] == _estados((0, 1, 0, 0, 2), (0, 33, 0, 0, 67))


def test_el_productor_no_ve_textos_de_otros(como_rosa):
    texto = como_rosa.get(f"/api/reportes{RANGO}").get_data(as_text=True)
    for ajeno in ("La Esperanza", "Aurelio", "Siberia", str(ID_AURELIO)):
        assert ajeno not in texto


def test_el_productor_no_puede_pedir_cifras_de_otro(como_rosa):
    for extra in (f"&productor_id={ID_AURELIO}", "&productor_id[$ne]=x", "&alcance=todos"):
        assert como_rosa.get(f"/api/reportes{RANGO}{extra}").status_code == 400


def test_productor_sin_lotes(app, datos):
    otra = crear_productor_prueba(datos, nombre="Sin Lotes", documento="11111111", telefono="3000000000")
    cliente = _entrar(app, datos, "productor", "10.70.0.9", otra)
    vacio = _reportes(cliente)
    assert vacio["municipios"] == {"filas": [], "total": {"lotes_catados": 0, "puntaje_promedio": None}}
    assert vacio["procesos"]["filas"] == []
    assert vacio["procesos"]["total"]["precio_promedio"] is None
    assert vacio["meses"]["total"] == {"ventas": 0, "kg_vendidos": 0}
    assert vacio["estados"]["total"] == {"lotes": 0}
    assert all(fila["porcentaje"] == 0 for fila in vacio["estados"]["filas"])


# ---------- Notas por proceso (8.7, sin pantalla) ----------


def test_notas_por_proceso(datos):
    desde, hasta = reportes.limites_utc(date(2026, 6, 1), HOY)
    assert reportes.notas_por_proceso(datos, {}, desde, hasta) == [
        {"proceso": "honey", "nota": "floral", "veces": 1},
        {"proceso": "honey", "nota": "panela", "veces": 1},
        {"proceso": "lavado", "nota": "citrico", "veces": 2},
        {"proceso": "lavado", "nota": "panela", "veces": 2},
        {"proceso": "lavado", "nota": "chocolate", "veces": 1},
    ]
    assert reportes.notas_por_proceso(datos, {"productor_id": ID_ROSA}, desde, hasta) == [
        {"proceso": "honey", "nota": "floral", "veces": 1},
        {"proceso": "lavado", "nota": "citrico", "veces": 1},
    ]


# ---------- Rango ----------


def test_rango_por_defecto(como_admin):
    # Seis meses de calendario hasta hoy: del 1 jun al 19 nov, como la captura 34.
    assert _reportes(como_admin, "")["rango"] == {"desde": "2026-06-01", "hasta": "2026-11-19"}


def test_rango_por_defecto_cruza_el_anio(como_admin):
    assert _reportes(como_admin, "?hasta=2026-02-10")["rango"] == {"desde": "2025-09-01", "hasta": "2026-02-10"}


def test_solo_desde(como_admin):
    assert _reportes(como_admin, "?desde=2026-08-15")["rango"] == {"desde": "2026-08-15", "hasta": "2026-11-19"}


def test_un_solo_dia_incluye_ese_dia_completo(como_admin):
    # La venta de B1 es a las 05:00Z del 19 nov (medianoche en Colombia).
    datos = _reportes(como_admin, "?desde=2026-11-19&hasta=2026-11-19")
    assert datos["meses"]["filas"] == [_mes(2026, 11, 1, 50, desde_dia=19, hasta_dia=19)]
    # La cata de B1 es el 1 jun a las 05:00Z: entra en un rango que empieza ese día.
    junio = _reportes(como_admin, "?desde=2026-06-01&hasta=2026-06-01")
    assert junio["municipios"]["total"]["lotes_catados"] == 1


def test_el_dia_anterior_no_incluye_la_medianoche_siguiente(como_admin):
    datos = _reportes(como_admin, "?desde=2026-11-18&hasta=2026-11-18")
    assert datos["meses"]["total"]["ventas"] == 0


def test_mes_parcial_al_inicio(como_admin):
    datos = _reportes(como_admin, "?desde=2026-08-10&hasta=2026-09-30")
    assert datos["meses"]["filas"] == [_mes(2026, 8, 1, 200, desde_dia=10), _mes(2026, 9, 2, 2)]


@pytest.mark.parametrize(
    "consulta, campo",
    [
        ("?desde=2026-13-01", "desde"),
        ("?desde=2026-02-30", "desde"),
        ("?desde=01-06-2026", "desde"),
        ("?hasta=2026-11-20", "hasta"),  # futura
        ("?desde=2026-10-02&hasta=2026-10-01", "desde"),
    ],
)
def test_rango_invalido(como_admin, consulta, campo):
    respuesta = como_admin.get(f"/api/reportes{consulta}")
    assert respuesta.status_code == 400
    assert campo in respuesta.get_json()["campos"]


@pytest.mark.parametrize("consulta", ["?municipio=Inzá", "?desde[$gt]=2026-01-01", "?$where=1", "?estado=vendido"])
def test_parametros_desconocidos(como_admin, consulta):
    assert como_admin.get(f"/api/reportes{consulta}").status_code == 400


# ---------- Redondeo ----------


def test_redondeo_con_cinco_hacia_arriba():
    # 85,00 y 85,01: el promedio exacto es 85,005; el double 85.005 es 85,00499…
    assert reportes._promedio_puntaje(85.0 + 85.01, 2) == 85.01
    assert reportes._precio(60001, Decimal(2)) == 30001
    assert reportes._kilos(Decimal("300.5")) == 301


# ---------- Porcentajes por mayor residuo (8.4) ----------


@pytest.mark.parametrize(
    "conteos, esperados",
    [
        # 15,625 ×3 / 12,5 / 40,625: pisos 97; los 3 puntos van a los empatados en
        # 0,625, en el orden de ESTADOS_LOTE (redondear uno por uno daba 16×3+13+41 = 102).
        ((5, 5, 5, 4, 13), (16, 16, 16, 12, 40)),
        # 14,29 ×4 / 42,86: pisos 98; primero vendido (0,86) y luego en proceso (0,29).
        ((1, 1, 1, 1, 3), (15, 14, 14, 14, 43)),
        # 16,67 ×3 / 13,33 / 36,67: pisos 97; empatan cuatro en 0,67 y vendido queda
        # fuera por ser el último en el orden (redondear uno por uno daba 101).
        ((5, 5, 5, 4, 11), (17, 17, 17, 13, 36)),
        ((1, 1, 1, 1, 6), (10, 10, 10, 10, 60)),
        ((0, 1, 0, 0, 2), (0, 33, 0, 0, 67)),
        ((0, 0, 0, 0, 7), (0, 0, 0, 0, 100)),
    ],
)
def test_porcentajes_por_mayor_residuo(conteos, esperados):
    porcentajes = reportes.porcentajes_que_suman_100(conteos)
    assert tuple(porcentajes) == esperados
    assert sum(porcentajes) == 100


def test_porcentajes_sin_lotes():
    assert reportes.porcentajes_que_suman_100([0, 0, 0, 0, 0]) == [0, 0, 0, 0, 0]


def test_porcentajes_siempre_suman_100():
    for a in range(0, 8):
        for b in range(0, 8):
            for c in range(1, 8):
                conteos = [a, b, c, a + b, 2 * c + 1]
                porcentajes = reportes.porcentajes_que_suman_100(conteos)
                assert sum(porcentajes) == 100, conteos
                # Ninguno se aleja más de un punto de su valor exacto.
                total = sum(conteos)
                assert all(abs(p - n * 100 / total) < 1 for p, n in zip(porcentajes, conteos, strict=True)), conteos


def test_la_suma_se_cuantiza_antes_de_dividir():
    suma = 0.1 + 0.2  # 0.30000000000000004
    assert reportes.a_decimal(suma) == Decimal("0.30")


# ---------- Índices (explain) ----------


def _etapas_del_plan(plan):
    """Todas las etapas (stage) y los índices (indexName) de un explain, a cualquier profundidad."""
    etapas, indices = set(), set()

    def recorrer(valor, dentro_de_rechazados=False):
        if isinstance(valor, dict):
            for clave, interno in valor.items():
                if clave == "rejectedPlans":
                    continue
                if clave == "stage" and isinstance(interno, str):
                    etapas.add(interno)
                if clave == "indexName" and isinstance(interno, str):
                    indices.add(interno)
                recorrer(interno)
        elif isinstance(valor, list):
            for interno in valor:
                recorrer(interno)

    recorrer(plan)
    return etapas, indices


def _explain(bd, pipeline):
    return bd.command("explain", {"aggregate": "lotes", "pipeline": pipeline, "cursor": {}}, verbosity="queryPlanner")


DESDE_UTC, HASTA_UTC = reportes.limites_utc(date(2026, 6, 1), HOY)
# Los pipelines reciben dos fechas (el rango o el mes) o ninguna.
VALORES = {0: (), 2: (DESDE_UTC, HASTA_UTC)}
ALCANCES = {"administrador": {}, "productor": {"productor_id": ID_AURELIO}}
INDICES_ESPERADOS = {
    ("puntaje_por_municipio", "administrador"): {"lotes_cata_fecha"},
    ("kilos_por_mes", "administrador"): {"lotes_venta_fecha"},
    ("precio_por_proceso", "administrador"): {"lotes_venta_fecha"},
    ("lotes_por_estado", "administrador"): {"lotes_estado_actividad"},
    ("notas_por_proceso", "administrador"): {"lotes_cata_fecha"},
    ("puntaje_por_municipio", "productor"): {"lotes_cata_fecha", "lotes_productor_actividad"},
    ("kilos_por_mes", "productor"): {"lotes_venta_fecha", "lotes_productor_actividad"},
    ("precio_por_proceso", "productor"): {"lotes_venta_fecha", "lotes_productor_actividad"},
    ("lotes_por_estado", "productor"): {"lotes_productor_actividad", "lotes_estado_actividad"},
    ("notas_por_proceso", "productor"): {"lotes_cata_fecha", "lotes_productor_actividad"},
}


@pytest.mark.parametrize("nombre, rol", sorted(INDICES_ESPERADOS))
def test_cada_pipeline_usa_un_indice(datos, nombre, rol):
    consulta = CONSULTAS[nombre]
    alcance = ALCANCES[rol]
    pipeline = consulta.funcion(alcance, *VALORES[len(consulta.variables)])
    etapas, indices = _etapas_del_plan(_explain(datos, pipeline))
    assert "IXSCAN" in etapas, etapas
    assert "COLLSCAN" not in etapas, etapas
    assert indices and indices <= INDICES_ESPERADOS[(nombre, rol)], indices


def test_el_primer_paso_es_un_match_con_el_alcance():
    for nombre, consulta in CONSULTAS.items():
        alcance = {"productor_id": ID_AURELIO}
        pipeline = consulta.funcion(alcance, *VALORES[len(consulta.variables)])
        primero = pipeline[0]
        assert list(primero) == ["$match"], nombre
        assert primero["$match"]["productor_id"] == ID_AURELIO, nombre


# ---------- Consultas exportadas ----------


@pytest.mark.parametrize("nombre", CONSULTAS)
def test_consultas_exportadas_al_dia(nombre):
    archivo = CARPETA_CONSULTAS / f"{nombre}.js"
    assert archivo.read_text(encoding="utf-8") == texto_consulta_js(nombre), (
        "Regenera con: python -m herramientas.crear_colecciones --solo-exportar"
    )


def test_no_sobran_consultas_exportadas():
    assert {archivo.stem for archivo in CARPETA_CONSULTAS.glob("*.js")} == set(CONSULTAS)


def test_la_consulta_exportada_es_el_pipeline_de_la_app():
    # Los marcadores ocupan el lugar de los valores; lo demás es idéntico.
    texto = texto_consulta_js("precio_por_proceso")
    assert '"$sum": "$etapas.venta.total"' in texto
    assert "...alcance" in texto
    assert '"$gte": desde, "$lt": hasta_exclusivo' in texto
    assert "printjson(db.lotes.aggregate(pipeline).toArray());" in texto


# ---------- Roles y sesión ----------


def test_el_catador_no_tiene_reportes(como_catador):
    for ruta in (f"/api/reportes{RANGO}", "/reportes"):
        respuesta = como_catador.get(ruta)
        assert respuesta.status_code == 403, ruta
        texto = respuesta.get_data(as_text=True)
        # Ni cifras ni datos de origen: la cata a ciegas tampoco se rompe por aquí.
        for dato in ("Cajibío", "Inzá", "La Esperanza", "Los Naranjos", "Aurelio", "Rosa", "lotes_catados", "86.42"):
            assert dato not in texto, f"{ruta}: aparece «{dato}»"


def test_el_menu_del_catador_no_lleva_a_reportes(como_catador):
    assert 'href="/reportes"' not in como_catador.get("/catas/pendientes").get_data(as_text=True)


def test_sin_sesion(cliente, datos):
    assert cliente.get("/api/reportes").status_code == 401
    respuesta = cliente.get("/reportes")
    assert respuesta.status_code == 302
    assert respuesta.headers["Location"].endswith("/iniciar-sesion")


def test_sesion_invalidada(como_aurelio, datos):
    token_csrf(como_aurelio)
    datos.usuarios.update_many({"rol": "productor"}, {"$inc": {"version_sesion": 1}})
    assert como_aurelio.get("/api/reportes").status_code == 401


def test_productor_desactivado(como_aurelio, datos):
    datos.usuarios.update_many({"rol": "productor"}, {"$set": {"activo": False}})
    assert como_aurelio.get("/api/reportes").status_code == 401


def test_la_api_no_acepta_escrituras(como_admin):
    token = token_csrf(como_admin)
    for metodo in ("POST", "PUT", "DELETE"):
        respuesta = como_admin.open("/api/reportes", method=metodo, json={}, headers={"X-CSRFToken": token})
        assert respuesta.status_code == 405, metodo


# ---------- Página ----------


@pytest.mark.parametrize("rol", ["administrador", "productor"])
def test_pagina_de_reportes(app, datos, rol):
    cliente = _entrar(app, datos, rol, "10.70.0.20", ID_AURELIO if rol == "productor" else None)
    pagina = cliente.get("/reportes").get_data(as_text=True)
    assert "Próximamente" not in pagina
    assert "Puntaje promedio por municipio" in pagina
    assert "js/paginas/reportes.js" in pagina
    assert f'data-rol="{rol}"' in pagina
    # Las cifras no van en el HTML: las trae el JS desde la API, que valida rol y alcance.
    assert "Cajibío" not in pagina


def test_reportes_ya_no_es_seccion_proxima():
    from aplicacion.navegacion import SECCIONES_PROXIMAS

    assert "reportes" not in SECCIONES_PROXIMAS


def test_la_plantilla_y_el_js_respetan_la_csp():
    archivos = [
        RAIZ / "aplicacion" / "plantillas" / "reportes.html",
        RAIZ / "aplicacion" / "estaticos" / "js" / "paginas" / "reportes.js",
    ]
    for archivo in archivos:
        texto = archivo.read_text(encoding="utf-8")
        for prohibido in ("innerHTML", "outerHTML", "insertAdjacentHTML", "style=", "onclick", "onsubmit", "eval(", "<style", "<script>"):
            assert prohibido not in texto, f"{archivo.name}: {prohibido}"
