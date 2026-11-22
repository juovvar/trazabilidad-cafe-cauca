// «Catas pendientes» del catador (captura 31). La API envía los lotes a ciegas,
// del que más tiempo lleva esperando al más nuevo.

import { pedir } from "../api.js";
import { tarjetaPendiente } from "../cata_ciega.js";
import { buscar, mostrar, ocultar, ponerTexto } from "../dom.js";
import { contar, formatearFecha } from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

const lista = buscar("#lista-pendientes");
const vacio = buscar("#estado-vacio");
const siguiente = buscar("#catar-siguiente");

function pintar(datos) {
  ponerTexto(buscar("#cifra-pendientes"), String(datos.total_general));
  ponerTexto(buscar("#cuenta"), contar(datos.total_general, "lote", "lotes"));
  const antiguo = datos.mas_antiguo;
  ponerTexto(
    buscar("#nota-antiguo"),
    antiguo?.listo_desde ? `El más antiguo espera desde el ${formatearFecha(antiguo.listo_desde)}.` : "",
  );

  lista.replaceChildren(...datos.lotes.map((lote, i) => tarjetaPendiente(lote, i + 1, datos.lotes.length)));
  if (datos.lotes.length === 0) {
    ocultar(lista);
    ocultar(siguiente);
    mostrar(vacio);
    return;
  }
  ocultar(vacio);
  mostrar(lista);
  siguiente.setAttribute("href", `/catas/pendientes/${encodeURIComponent(datos.lotes[0]._id)}`);
  mostrar(siguiente);
}

async function cargar() {
  try {
    pintar(await pedir("GET", "/api/catas/pendientes"));
  } catch (error) {
    if (error.estado === 401) return;
    ponerTexto(buscar("#cuenta"), "");
    mostrarAlerta(buscar("#alerta-lista"), "No pudimos cargar los lotes por catar.", textoDeError(error));
  }
}

// Aviso que deja el formulario cuando otro catador ganó el lote.
const parametros = new URLSearchParams(window.location.search);
if (parametros.get("aviso") === "ya_catado") {
  mostrarAlerta(
    buscar("#alerta-ok"),
    "Ese lote ya no está pendiente.",
    "Otro catador registró su cata primero. Elige otro lote de la lista.",
  );
  window.history.replaceState(null, "", window.location.pathname);
}

cargar();
