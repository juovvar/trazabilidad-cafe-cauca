// «Buscar» del catador: solo por código y a ciegas. Consulta sus pendientes y
// sus catas realizadas con ?q=; la API escapa el texto y nunca busca por
// productor ni por finca.

import { pedir } from "../api.js";
import { filaRealizada, tarjetaPendiente } from "../cata_ciega.js";
import { buscar, mostrar, ocultar, ponerTexto } from "../dom.js";
import { contar } from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

const ESPERA_BUSQUEDA_MS = 300;

const campo = buscar("#buscar-q");
const seccionPendientes = buscar("#seccion-pendientes");
const seccionRealizadas = buscar("#seccion-realizadas");
const vacio = buscar("#estado-vacio");
const alerta = buscar("#alerta-lista");

let ultimaPeticion = 0;
let temporizador = null;

function mostrarVacio(titulo, texto) {
  ponerTexto(buscar("#vacio-titulo"), titulo);
  ponerTexto(buscar("#vacio-texto"), texto);
  mostrar(vacio);
}

function pintar(pendientes, realizadas) {
  buscar("#lista-pendientes").replaceChildren(
    ...pendientes.lotes.map((lote, i) => tarjetaPendiente(lote, i + 1, pendientes.lotes.length)),
  );
  ponerTexto(buscar("#cuenta-pendientes"), contar(pendientes.total, "lote", "lotes"));
  seccionPendientes.hidden = pendientes.total === 0;

  buscar("#tabla-realizadas tbody").replaceChildren(...realizadas.lotes.map(filaRealizada));
  ponerTexto(buscar("#cuenta-realizadas"), contar(realizadas.total, "cata", "catas"));
  seccionRealizadas.hidden = realizadas.total === 0;

  if (pendientes.total === 0 && realizadas.total === 0) {
    mostrarVacio("Ningún lote con ese código", "Revisa el código o búscalo en tus catas pendientes.");
  } else {
    ocultar(vacio);
  }
}

async function cargar() {
  const numero = ++ultimaPeticion;
  const q = campo.value.trim();
  window.history.replaceState(null, "", q ? `?${new URLSearchParams({ q })}` : window.location.pathname);
  if (!q) {
    ocultar(seccionPendientes);
    ocultar(seccionRealizadas);
    ocultar(alerta);
    mostrarVacio("Escribe un código", "Por ejemplo, CAU-2026-0161 o solo 0161.");
    return;
  }
  const parametros = new URLSearchParams({ q });
  try {
    const [pendientes, realizadas] = await Promise.all([
      pedir("GET", `/api/catas/pendientes?${parametros}`),
      pedir("GET", `/api/catas/realizadas?${parametros}`),
    ]);
    if (numero !== ultimaPeticion) return; // Llegó una respuesta más nueva.
    ocultar(alerta);
    pintar(pendientes, realizadas);
  } catch (error) {
    if (numero !== ultimaPeticion || error.estado === 401) return;
    mostrarAlerta(alerta, "No pudimos hacer la búsqueda.", textoDeError(error));
  }
}

buscar("#form-buscar").addEventListener("submit", (evento) => {
  evento.preventDefault();
  clearTimeout(temporizador);
  cargar();
});
campo.addEventListener("input", () => {
  clearTimeout(temporizador);
  temporizador = setTimeout(cargar, ESPERA_BUSQUEDA_MS);
});

cargar();
