// Asistente por pasos («Registrar lote» y, en el paso 4d, «Registrar etapa»).
// Cada paso es un elemento [data-paso] con data-nombre; el indicador es .pasos
// (capturas 07 a 18). Solo se muestra el paso actual; los demás quedan hidden.

import { buscar, ponerTexto } from "./dom.js";

/**
 * @param {HTMLElement} raiz elemento que contiene el indicador .pasos y los [data-paso].
 */
export function crearAsistente(raiz) {
  const secciones = [...raiz.querySelectorAll("[data-paso]")];
  const barra = [...raiz.querySelectorAll(".pasos__barra li")];
  const nombres = [...raiz.querySelectorAll(".pasos__nombres span")];
  const numero = buscar("[data-paso-numero]", raiz);
  const nombre = buscar("[data-paso-nombre]", raiz);
  let actual = 0;

  /** Muestra el paso `indice` y, si se pide, lleva el foco a su título. */
  function ir(indice, { enfocar = true } = {}) {
    actual = indice;
    secciones.forEach((seccion, i) => {
      seccion.hidden = i !== indice;
    });
    barra.forEach((elemento, i) => {
      elemento.classList.toggle("hecho", i < indice);
      if (i === indice) elemento.setAttribute("aria-current", "step");
      else elemento.removeAttribute("aria-current");
    });
    nombres.forEach((elemento, i) => elemento.classList.toggle("actual", i === indice));
    ponerTexto(numero, String(indice + 1));
    ponerTexto(nombre, secciones[indice].dataset.nombre);
    if (enfocar) secciones[indice].querySelector("[data-titulo-paso]")?.focus();
  }

  return {
    ir,
    get actual() {
      return actual;
    },
    total: secciones.length,
    /** Índice del paso que contiene un elemento (por ejemplo, un campo con error); -1 si ninguno. */
    pasoDe(elemento) {
      return secciones.findIndex((seccion) => seccion.contains(elemento));
    },
  };
}
