// Armazón de las páginas con sesión (capturas 05, 06, 42 y 48):
// - barra lateral que se contrae en escritorio (el estado se recuerda en el navegador);
// - submenús que se pliegan, o se abren como ventana flotante con la barra contraída;
// - cajón lateral con el menú hamburguesa en el celular;
// - «Cerrar sesión» en el pie de la barra;
// - con la barra contraída, la lupa la expande y enfoca «Buscar lote».

import { buscar } from "./dom.js";
import { conectarCerrarSesion } from "./sesion.js";

const CLAVE_CONTRAIDA = "bitacora.barra_contraida";
const ESCRITORIO = window.matchMedia("(min-width: 761px)");

const armazon = buscar("#armazon");
const lateral = buscar("#lateral");
const velo = buscar("[data-velo-cajon]");
const botonContraer = buscar("[data-contraer]");
const grupos = [...lateral.querySelectorAll("[data-grupo]")];

let botonQueAbrioElCajon = null;

// ---------- Preferencia guardada (tolerante a fallos) ----------
// En modo privado o con el almacenamiento bloqueado, localStorage puede lanzar
// un error: la barra funciona igual, solo que no recuerda el estado.

function leerContraida() {
  try {
    return window.localStorage.getItem(CLAVE_CONTRAIDA) === "1";
  } catch {
    return false;
  }
}

function guardarContraida(valor) {
  try {
    window.localStorage.setItem(CLAVE_CONTRAIDA, valor ? "1" : "0");
  } catch {
    // Sin almacenamiento: no pasa nada.
  }
}

// ---------- Submenús ----------

function estaContraida() {
  return lateral.classList.contains("lateral--contraida");
}

function ponerGrupo(grupo, abierto) {
  buscar("[data-grupo-boton]", grupo).setAttribute("aria-expanded", String(abierto));
  buscar("[data-grupo-sub]", grupo).hidden = !abierto;
}

function cerrarPopovers(excepto = null) {
  if (!estaContraida()) return;
  for (const grupo of grupos) if (grupo !== excepto) ponerGrupo(grupo, false);
}

for (const grupo of grupos) {
  const boton = buscar("[data-grupo-boton]", grupo);
  boton.addEventListener("click", () => {
    const abrir = boton.getAttribute("aria-expanded") !== "true";
    cerrarPopovers(grupo);
    ponerGrupo(grupo, abrir);
    if (abrir && estaContraida()) buscar("[data-grupo-sub] a", grupo).focus();
  });
}

document.addEventListener("click", (evento) => {
  if (!estaContraida()) return;
  if (!grupos.some((grupo) => grupo.contains(evento.target))) cerrarPopovers();
});

// ---------- Barra contraída (escritorio) ----------

function aplicarContraida(contraida) {
  // En el celular la barra es un cajón y nunca se contrae.
  const activa = contraida && ESCRITORIO.matches;
  lateral.classList.toggle("lateral--contraida", activa);
  armazon.classList.toggle("armazon--contraida", activa);
  botonContraer.setAttribute("aria-pressed", String(activa));
  botonContraer.setAttribute("aria-label", activa ? "Expandir el menú" : "Contraer el menú");
  buscar("[data-icono-contraer]", botonContraer).hidden = activa;
  buscar("[data-icono-expandir]", botonContraer).hidden = !activa;
  // Contraída: los submenús se abren como ventana flotante, cerrados de entrada.
  // Expandida: se muestran desplegados, como en la captura 05.
  for (const grupo of grupos) ponerGrupo(grupo, !activa);
}

botonContraer.addEventListener("click", () => {
  const contraida = !estaContraida();
  guardarContraida(contraida);
  aplicarContraida(contraida);
});

// Lupa de la barra contraída: expande la barra (y lo recuerda, como el botón
// de expandir) y pone el foco en «Buscar lote». Solo existe para admin y productor.
document.querySelector("[data-abrir-buscador]")?.addEventListener("click", () => {
  guardarContraida(false);
  aplicarContraida(false);
  buscar("#buscar-lote").focus();
});

ESCRITORIO.addEventListener("change", () => {
  cerrarCajon(false);
  aplicarContraida(leerContraida());
});

// ---------- Cajón (celular) ----------

function botonesDelCajon() {
  return document.querySelectorAll("[data-abrir-cajon]");
}

function abrirCajon(boton) {
  botonQueAbrioElCajon = boton;
  armazon.classList.add("armazon--cajon-abierto");
  velo.hidden = false;
  for (const b of botonesDelCajon()) b.setAttribute("aria-expanded", "true");
  buscar("[data-cerrar-cajon]").focus();
}

function cerrarCajon(devolverFoco = true) {
  if (!armazon.classList.contains("armazon--cajon-abierto")) return;
  armazon.classList.remove("armazon--cajon-abierto");
  velo.hidden = true;
  for (const b of botonesDelCajon()) b.setAttribute("aria-expanded", "false");
  if (devolverFoco) botonQueAbrioElCajon?.focus();
  botonQueAbrioElCajon = null;
}

for (const boton of botonesDelCajon()) {
  boton.addEventListener("click", () => abrirCajon(boton));
}
buscar("[data-cerrar-cajon]").addEventListener("click", () => cerrarCajon());
velo.addEventListener("click", () => cerrarCajon());

document.addEventListener("keydown", (evento) => {
  if (evento.key !== "Escape") return;
  if (armazon.classList.contains("armazon--cajon-abierto")) {
    cerrarCajon();
    return;
  }
  const abierto = grupos.find((grupo) => estaContraida() && !buscar("[data-grupo-sub]", grupo).hidden);
  if (abierto) {
    cerrarPopovers();
    buscar("[data-grupo-boton]", abierto).focus();
  }
});

// ---------- Inicio ----------

aplicarContraida(leerContraida());
conectarCerrarSesion(buscar("#boton-cerrar-sesion"), buscar("#error-cerrar"));
