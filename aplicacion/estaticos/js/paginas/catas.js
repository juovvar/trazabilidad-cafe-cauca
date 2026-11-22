// «Catas» del administrador, solo lectura: las catas registradas con su origen
// y el aviso de los lotes que esperan cata. Se pinta con createElement y textContent.

import { pedir } from "../api.js";
import { buscar, crear, mostrar, ocultar, ponerTexto } from "../dom.js";
import { contar, formatearFecha, formatearProceso, formatearPuntaje, NOMBRES_CLASIFICACION } from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

function celda(etiqueta, ...hijos) {
  return crear("td", { atributos: { "data-etiqueta": etiqueta } }, ...hijos);
}

function fila(cata) {
  const enlace = crear("a", {
    clase: "codigo",
    texto: cata.codigo,
    atributos: { href: `/lotes/${encodeURIComponent(cata.lote_id)}` },
  });
  const puntaje = celda("Puntaje", formatearPuntaje(cata.puntaje));
  puntaje.className = "num";
  const fecha = celda("Fecha", formatearFecha(cata.fecha));
  fecha.className = "num";
  return crear(
    "tr",
    {},
    crear("td", {}, enlace),
    celda("Finca", crear("span", { clase: "persona" }, crear("strong", { texto: cata.finca }), crear("span", { texto: cata.municipio }))),
    celda("Productor", cata.productor),
    celda("Proceso", formatearProceso(cata.proceso, cata.tipo_honey)),
    puntaje,
    celda("Clasificación", NOMBRES_CLASIFICACION[cata.clasificacion] ?? cata.clasificacion),
    celda("Catador", cata.catador),
    fecha,
  );
}

function pintarEsperan(esperan) {
  const aviso = buscar("#aviso-esperan");
  if (!esperan.lotes) {
    ponerTexto(buscar("#esperan-titulo"), "Ningún lote espera cata.");
    ponerTexto(buscar("#esperan-texto"), "");
  } else {
    ponerTexto(
      buscar("#esperan-titulo"),
      `${contar(esperan.lotes, "lote espera", "lotes esperan")} cata.`,
    );
    const desde = esperan.desde ? `, desde el ${formatearFecha(esperan.desde)}` : "";
    ponerTexto(buscar("#esperan-texto"), `El más antiguo, ${esperan.mas_antiguo}${desde}.`);
  }
  mostrar(aviso);
}

async function cargar() {
  try {
    const datos = await pedir("GET", "/api/catas");
    ponerTexto(buscar("#cuenta"), contar(datos.total, "cata registrada", "catas registradas"));
    pintarEsperan(datos.esperan_cata);
    buscar("#tabla-catas tbody").replaceChildren(...datos.catas.map(fila));
    if (datos.catas.length === 0) {
      ocultar(buscar("#caja-tabla"));
      mostrar(buscar("#estado-vacio"));
    } else {
      ocultar(buscar("#estado-vacio"));
      mostrar(buscar("#caja-tabla"));
    }
  } catch (error) {
    if (error.estado === 401) return;
    ponerTexto(buscar("#cuenta"), "");
    mostrarAlerta(buscar("#alerta-lista"), "No pudimos cargar las catas.", textoDeError(error));
  }
}

cargar();
