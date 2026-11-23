// Piezas comunes para mostrar un lote en una lista: la fila de tabla de «Lotes»
// y del panel del administrador, y la tarjeta de «Mis últimos lotes» del panel
// del productor. Los datos llegan de la API ya armados por _para_lista
// (servicios/lotes.py) y se pintan con createElement y textContent.

import { crear, icono } from "./dom.js";
import { ETIQUETAS_ESTADO_ETAPA, ETIQUETAS_ETAPA, formatearFecha, formatearProceso } from "./formato.js";

/** Insignia «Beneficio · en curso», «Beneficio · pendiente» o «Secado · completada». */
export function insigniaEtapa(actual) {
  const texto = `${ETIQUETAS_ETAPA[actual.etapa]} · ${ETIQUETAS_ESTADO_ETAPA[actual.estado]}`;
  if (actual.estado === "en_curso") {
    return crear("span", { clase: "insignia insignia--curso" }, icono("nodo-curso"), crear("span", { texto }));
  }
  if (actual.estado === "pendiente") {
    return crear("span", { clase: "insignia insignia--pendiente" }, icono("nodo-pendiente"), crear("span", { texto }));
  }
  return crear("span", { clase: "insignia" }, icono("chulo"), crear("span", { texto }));
}

function celda(etiqueta, ...hijos) {
  return crear("td", { atributos: { "data-etiqueta": etiqueta } }, ...hijos);
}

function rutaDelLote(lote) {
  return `/lotes/${encodeURIComponent(lote._id)}`;
}

/** Fila de la tabla de lotes. La columna «Productor» solo va para el administrador. */
export function filaLote(lote, conProductor) {
  const enlace = crear("a", { clase: "codigo", texto: lote.codigo, atributos: { href: rutaDelLote(lote) } });
  const celdas = [
    crear("td", {}, enlace),
    celda("Finca", crear("span", { clase: "persona" }, crear("strong", { texto: lote.finca }), crear("span", { texto: lote.municipio }))),
  ];
  if (conProductor) celdas.push(celda("Productor", lote.productor));
  celdas.push(
    celda("Proceso", formatearProceso(lote.proceso, lote.tipo_honey)),
    celda("Etapa actual", insigniaEtapa(lote.etapa_actual)),
  );
  const fecha = celda("Última actividad", formatearFecha(lote.actualizado_en));
  fecha.className = "num";
  celdas.push(fecha);
  return crear("tr", {}, ...celdas);
}

const ICONOS_ESTADO_ETAPA = { en_curso: "nodo-curso", pendiente: "nodo-pendiente", completada: "chulo" };

/** Tarjeta de «Mis últimos lotes» (captura 03): código, fecha, finca · proceso y etapa actual. */
export function tarjetaLote(lote) {
  const actual = lote.etapa_actual;
  const clase = actual.estado === "en_curso" ? "icono tarjeta__icono nodo--curso" : "icono tarjeta__icono";
  const etapa = crear(
    "span",
    {},
    crear("strong", { texto: ETIQUETAS_ETAPA[actual.etapa] ?? actual.etapa }),
    crear("span", { texto: ` · ${ETIQUETAS_ESTADO_ETAPA[actual.estado] ?? actual.estado}` }),
  );
  const enlace = crear(
    "a",
    { clase: "tarjeta", atributos: { href: rutaDelLote(lote), "aria-label": `Ver el lote ${lote.codigo}` } },
    icono(ICONOS_ESTADO_ETAPA[actual.estado] ?? "nodo-pendiente", clase),
    crear(
      "span",
      { clase: "tarjeta__cuerpo" },
      crear(
        "span",
        { clase: "tarjeta__fila" },
        crear("span", { clase: "tarjeta__codigo", texto: lote.codigo }),
        crear("span", { clase: "mono peq sec", texto: formatearFecha(lote.actualizado_en) }),
      ),
      crear("span", { clase: "tarjeta__meta", texto: `${lote.finca} · ${formatearProceso(lote.proceso, lote.tipo_honey)}` }),
      etapa,
    ),
    icono("flecha-der"),
  );
  return crear("li", {}, enlace);
}
