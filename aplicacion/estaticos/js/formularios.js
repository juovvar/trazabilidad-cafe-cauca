// Ayudas comunes de los formularios y alertas de las pantallas del administrador.

import { buscar, limpiarError, marcarError, mostrar, ocultar, ponerTexto } from "./dom.js";

/** Muestra una alerta (.alerta con [data-titulo] y [data-texto]). */
export function mostrarAlerta(alerta, titulo, texto = "") {
  ponerTexto(buscar("[data-titulo]", alerta), titulo);
  ponerTexto(buscar("[data-texto]", alerta), texto);
  mostrar(alerta);
}

/** Quita las marcas de error de los campos y los mensajes de un formulario. */
export function limpiarErrores(formulario) {
  for (const campo of formulario.querySelectorAll('[aria-invalid="true"]')) limpiarError(campo);
  for (const mensaje of formulario.querySelectorAll(".campo__error")) ocultar(mensaje);
}

/** Marca un campo por su id. Si no es un input (por ejemplo, un grupo de radios), solo muestra el mensaje. */
export function errorEnCampo(nombre, mensaje) {
  const campo = document.getElementById(nombre);
  if (campo && "value" in campo) {
    marcarError(campo, mensaje);
    return true;
  }
  const error = document.getElementById(`error-${nombre}`);
  if (!error) return false;
  ponerTexto(buscar("[data-texto]", error), mensaje);
  mostrar(error);
  return true;
}

/** Marca los errores por campo que devolvió la API. Devuelve cuántos pudo mostrar. */
export function mostrarErroresCampos(campos) {
  let mostrados = 0;
  for (const [nombre, mensaje] of Object.entries(campos ?? {})) {
    if (errorEnCampo(nombre, mensaje)) mostrados += 1;
  }
  return mostrados;
}

/** Lleva el foco al primer campo con error. */
export function enfocarPrimerError(formulario) {
  formulario.querySelector('[aria-invalid="true"]')?.focus();
}

/** Mensaje para un error de la API (CSRF, sin conexión o el del servidor). */
export function textoDeError(error) {
  if (error.codigo === "csrf") return "La página caducó. Recárgala e inténtalo otra vez.";
  return error.message;
}
