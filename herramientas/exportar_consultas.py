"""Exporta los pipelines de los reportes y del panel a base_de_datos/consultas/*.js.

Los archivos se generan con las mismas funciones `pipeline_*` que usa la app
(aplicacion/servicios/reportes.py), llamadas con marcadores en lugar de los
valores: las fechas (`desde` y `hasta_exclusivo`, o `inicio_mes` e
`inicio_mes_siguiente`) y `...alcance` quedan como variables de mongosh
declaradas al inicio del archivo. Así lo que se muestra en Compass o
mongosh es exactamente lo que corre la aplicación, y la prueba
`test_consultas_exportadas_al_dia` falla si alguien cambia uno sin el otro.

Se regeneran con:  python -m herramientas.crear_colecciones --solo-exportar
"""

import json
from dataclasses import dataclass
from pathlib import Path

from aplicacion.servicios import reportes

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_CONSULTAS = RAIZ / "base_de_datos" / "consultas"
ANCHO_MAXIMO = 100


@dataclass(frozen=True)
class Variable:
    """Un valor que en el .js es una variable de mongosh (por ejemplo, `desde`)."""

    nombre: str


@dataclass(frozen=True)
class Esparcir:
    """Clave especial de un objeto: en el .js se escribe `...nombre`."""

    nombre: str


@dataclass(frozen=True)
class Consulta:
    funcion: object
    # Variables de fecha que recibe la función después del alcance, en orden:
    # (nombre, ISODate de ejemplo).
    variables: tuple
    pregunta: str
    detalle: tuple
    indices: str
    # Comentario sobre las variables de fecha, antes de declararlas.
    nota_variables: tuple = ()


# El rango de las capturas 34 y 35: del 1 jun al 19 nov 2026.
RANGO = (
    ("desde", "2026-06-01T05:00:00Z"),
    ("hasta_exclusivo", "2026-11-20T05:00:00Z"),
)
NOTA_RANGO = (
    "Rango: del 1 jun al 19 nov 2026, en la medianoche de Colombia (05:00Z).",
    "hasta_exclusivo es el día siguiente a «hasta».",
)
# El mes del corte de la captura 33: noviembre de 2026.
MES = (
    ("inicio_mes", "2026-11-01T05:00:00Z"),
    ("inicio_mes_siguiente", "2026-12-01T05:00:00Z"),
)
NOTA_MES = ("Mes actual: noviembre de 2026, en la medianoche de Colombia (05:00Z).",)


CONSULTAS = {
    "puntaje_por_municipio": Consulta(
        reportes.pipeline_puntaje_por_municipio,
        RANGO,
        "8.1 ¿Qué municipio saca mejor puntaje?",
        (
            "Puntaje promedio por municipio de los lotes catados en el rango (también los vendidos).",
            "La app redondea el promedio en Python con 0,5 hacia arriba: $round de MongoDB redondea al par.",
        ),
        "lotes_cata_fecha (cata.fecha); para un productor, también lotes_productor_actividad.",
        nota_variables=NOTA_RANGO,
    ),
    "kilos_por_mes": Consulta(
        reportes.pipeline_kilos_por_mes,
        RANGO,
        "8.2 ¿Cuántos kilos se vendieron cada mes?",
        (
            "Ventas completadas en el rango, agrupadas por el mes de Colombia (UTC-5) de la fecha de venta.",
            "La app rellena con 0 los meses sin ventas y redondea los kilos a entero.",
        ),
        "lotes_venta_fecha (etapas.venta.fecha_fin); para un productor, también lotes_productor_actividad.",
        nota_variables=NOTA_RANGO,
    ),
    "precio_por_proceso": Consulta(
        reportes.pipeline_precio_por_proceso,
        RANGO,
        "8.3 ¿Qué proceso se paga mejor?",
        (
            "Kilos e ingresos por proceso. Precio promedio = ingresos / kg (ponderado por kilos):",
            "un promedio simple de precios haría pesar igual una venta de 10 kg y una de 500 kg.",
        ),
        "lotes_venta_fecha (etapas.venta.fecha_fin); para un productor, también lotes_productor_actividad.",
        nota_variables=NOTA_RANGO,
    ),
    "lotes_por_estado": Consulta(
        reportes.pipeline_lotes_por_estado,
        (),
        "8.4 ¿Cuántos lotes hay en cada estado?",
        (
            "Foto del día, sin rango. El $in con los cinco estados no descarta ningún lote,",
            "pero permite contar desde el índice sin leer los documentos.",
        ),
        "lotes_estado_actividad (estado); para un productor, lotes_productor_actividad.",
    ),
    "notas_por_proceso": Consulta(
        reportes.pipeline_notas_por_proceso,
        RANGO,
        "8.7 ¿Qué notas de sabor salen más en cada proceso?",
        (
            "Sin pantalla en la app: consulta de ejemplo con $unwind sobre el arreglo cata.notas.",
        ),
        "lotes_cata_fecha (cata.fecha); para un productor, también lotes_productor_actividad.",
        nota_variables=NOTA_RANGO,
    ),
    "panel": Consulta(
        reportes.pipeline_panel,
        MES,
        "8.5 Cifras del panel del administrador y del productor",
        (
            "Un solo aggregate con $facet: lotes activos y sus fincas, catados del mes (suma de puntajes),",
            "kilos vendidos del mes, lotes que esperan cata (el más antiguo) y los 5 lotes recientes.",
            "La app divide y redondea en Python con 0,5 hacia arriba: $round de MongoDB redondea al par.",
            "Los sub-pipelines de un $facet no usan índices. El administrador hace COLLSCAN: el panel",
            "necesita todos los lotes y es una sola ida a la base en vez de cinco.",
        ),
        "productor: lotes_productor_actividad, por el $match que va antes del $facet; administrador: ninguno.",
        nota_variables=NOTA_MES,
    ),
}


# ---------- Serializador a JavaScript ----------


def _clave(clave):
    if isinstance(clave, Esparcir):
        return f"...{clave.nombre}"
    return json.dumps(clave, ensure_ascii=False)


def _compacto(valor):
    if isinstance(valor, Variable):
        return valor.nombre
    if isinstance(valor, dict):
        partes = [_clave(k) if isinstance(k, Esparcir) else f"{_clave(k)}: {_compacto(v)}" for k, v in valor.items()]
        return "{" + ", ".join(partes) + "}"
    if isinstance(valor, list):
        return "[" + ", ".join(_compacto(v) for v in valor) + "]"
    if isinstance(valor, bool) or valor is None:
        return json.dumps(valor)
    if isinstance(valor, (int, float, str)):
        return json.dumps(valor, ensure_ascii=False)
    raise TypeError(f"Valor que no se puede exportar: {valor!r}")


def a_js(valor, sangria=0, prefijo=0):
    """Valor de Python → texto JS: en una línea si cabe; si no, un elemento por línea.

    `sangria` es la de la línea actual y `prefijo`, lo que ya ocupa la clave en ella.
    """
    compacto = _compacto(valor)
    cabe = sangria + prefijo + len(compacto) <= ANCHO_MAXIMO
    if cabe or not isinstance(valor, (dict, list)) or not valor:
        return compacto
    interior = " " * (sangria + 2)
    if isinstance(valor, dict):
        lineas = []
        for clave, valor_hijo in valor.items():
            if isinstance(clave, Esparcir):
                lineas.append(interior + _clave(clave))
            else:
                texto_clave = f"{_clave(clave)}: "
                lineas.append(interior + texto_clave + a_js(valor_hijo, sangria + 2, len(texto_clave)))
        return "{\n" + ",\n".join(lineas) + ",\n" + " " * sangria + "}"
    lineas = [interior + a_js(v, sangria + 2) for v in valor]
    return "[\n" + ",\n".join(lineas) + ",\n" + " " * sangria + "]"


def pipeline_exportado(nombre):
    """El pipeline de la app, con marcadores en lugar de los valores."""
    consulta = CONSULTAS[nombre]
    alcance = {Esparcir("alcance"): None}
    return consulta.funcion(alcance, *(Variable(variable) for variable, _ in consulta.variables))


def texto_consulta_js(nombre):
    consulta = CONSULTAS[nombre]
    lineas = [
        "// Generado por herramientas/crear_colecciones.py desde aplicacion/servicios/reportes.py;",
        "// no editar a mano (modelo de datos, sección 8).",
        "//",
        f"// {consulta.pregunta}",
        *[f"// {linea}" for linea in consulta.detalle],
        f"// Índice: {consulta.indices}",
        "//",
        "// Uso en mongosh (o en la terminal de Compass): use <nombre_de_la_base>",
        f"// y luego load(\"{nombre}.js\"), o pegar el archivo completo. El arreglo `pipeline`",
        "// también se puede pegar en la pestaña Aggregations de Compass, cambiando las variables.",
        "// Se usa var (no const) para poder cargar varios archivos en la misma sesión.",
        "",
    ]
    lineas += [f"// {linea}" for linea in consulta.nota_variables]
    lineas += [f'var {variable} = ISODate("{ejemplo}");' for variable, ejemplo in consulta.variables]
    lineas += [
        "// Administrador: {}. Productor: { productor_id: ObjectId(\"<id del productor>\") }.",
        "var alcance = {};",
        "",
        f"var pipeline = {a_js(pipeline_exportado(nombre))};",
        "",
        "printjson(db.lotes.aggregate(pipeline).toArray());",
    ]
    return "\n".join(lineas) + "\n"


def exportar_consultas():
    CARPETA_CONSULTAS.mkdir(parents=True, exist_ok=True)
    escritos = []
    for nombre in CONSULTAS:
        ruta = CARPETA_CONSULTAS / f"{nombre}.js"
        ruta.write_text(texto_consulta_js(nombre), encoding="utf-8", newline="\n")
        escritos.append(ruta)
    return escritos
