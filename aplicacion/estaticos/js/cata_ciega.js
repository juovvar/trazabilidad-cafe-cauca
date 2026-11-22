// Piezas comunes de las pantallas del catador: «Catas pendientes», «Catas
// realizadas» y «Buscar». Los datos llegan a ciegas desde la API (sin productor
// ni finca) y todo se pinta con createElement y textContent.

import { crear, icono } from "./dom.js";
import {
  ETIQUETAS_NOTA,
  ETIQUETAS_VARIEDAD,
  formatearFecha,
  formatearProceso,
  formatearPuntaje,
  NOMBRES_CLASIFICACION,
} from "./formato.js";

/** «Honey rojo · Caturra». */
export function procesoYVariedad(lote) {
  return `${formatearProceso(lote.proceso, lote.tipo_honey)} · ${ETIQUETAS_VARIEDAD[lote.variedad] ?? lote.variedad}`;
}

/** «Listo desde 10 nov 2026». */
export function listoDesde(lote) {
  return lote.listo_desde ? `Listo desde ${formatearFecha(lote.listo_desde)}` : "Listo para cata";
}

/** Tarjeta de un lote pendiente que lleva al formulario de cata (captura 31). */
export function tarjetaPendiente(lote, posicion, total) {
  const fila = crear(
    "span",
    { clase: "tarjeta__fila" },
    crear("span", { clase: "tarjeta__codigo", texto: lote.codigo }),
    crear("span", { clase: "mono peq sec", texto: `${posicion}/${total}` }),
  );
  const enlace = crear(
    "a",
    {
      clase: "tarjeta",
      atributos: {
        href: `/catas/pendientes/${encodeURIComponent(lote._id)}`,
        "aria-label": `Catar el lote ${lote.codigo}`,
      },
    },
    icono("nodo-pendiente", "icono tarjeta__icono"),
    crear(
      "span",
      { clase: "tarjeta__cuerpo" },
      fila,
      crear("span", { clase: "tarjeta__meta", texto: procesoYVariedad(lote) }),
      crear("span", { texto: listoDesde(lote) }),
    ),
    icono("flecha-der"),
  );
  return crear("li", {}, enlace);
}

function celda(etiqueta, ...hijos) {
  return crear("td", { atributos: { "data-etiqueta": etiqueta } }, ...hijos);
}

/** Fila de «Catas realizadas»: lote a ciegas y el resultado de su propia cata. */
export function filaRealizada(lote) {
  const { cata } = lote;
  const puntaje = celda("Puntaje", formatearPuntaje(cata.puntaje));
  puntaje.className = "num";
  const fecha = celda("Fecha", formatearFecha(cata.fecha));
  fecha.className = "num";
  const notas = cata.notas.length
    ? cata.notas.map((nota) => ETIQUETAS_NOTA[nota] ?? nota).join(", ")
    : "Sin notas";
  return crear(
    "tr",
    {},
    crear("td", {}, crear("span", { clase: "codigo", texto: lote.codigo })),
    celda("Proceso", procesoYVariedad(lote)),
    puntaje,
    celda("Clasificación", NOMBRES_CLASIFICACION[cata.clasificacion] ?? cata.clasificacion),
    celda("Notas", notas),
    fecha,
  );
}
