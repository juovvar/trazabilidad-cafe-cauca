// Opciones tipo tarjeta (radio dentro de un .opcion), comunes a «Registrar lote»
// y «Registrar etapa». Todo se arma con createElement: los textos nunca se
// interpretan como HTML.

import { buscar, crear, icono, ocultar } from "./dom.js";

/**
 * Tarjeta con un radio.
 * @param {object} o
 * @param {string} o.nombre name del radio (y sufijo de su #error-<nombre>).
 * @param {string} o.valor
 * @param {string} o.titulo
 * @param {Array<string|Node>} [o.lineas] líneas de detalle bajo el título.
 * @param {string} [o.nombreIcono] ícono del sprite a la izquierda.
 * @param {boolean} [o.inactiva] tarjeta deshabilitada (borde punteado).
 * @param {boolean} [o.mono] título en letra monoespaciada (códigos de lote).
 */
export function tarjeta({ nombre, valor, titulo, lineas = [], nombreIcono, inactiva = false, mono = false }) {
  const entrada = crear("input", { atributos: { type: "radio", name: nombre, value: valor } });
  if (inactiva) entrada.disabled = true;
  entrada.addEventListener("change", () => {
    const error = document.getElementById(`error-${nombre}`);
    if (error) ocultar(error);
  });
  const texto = crear(
    "span",
    { clase: "opcion__texto" },
    crear("span", { clase: mono ? "opcion__titulo mono" : "opcion__titulo", texto: titulo }),
    ...lineas.map((linea) => crear("span", { clase: "opcion__det" }, linea)),
  );
  return crear(
    "label",
    { clase: inactiva ? "opcion opcion--inactiva" : "opcion" },
    entrada,
    ...(nombreIcono ? [icono(nombreIcono)] : []),
    texto,
    icono("chulo", "icono opcion__ok"),
  );
}

/** Tarjeta sencilla: título, un detalle opcional y un ícono opcional. */
export function opcion(nombre, valor, titulo, detalle, nombreIcono) {
  return tarjeta({ nombre, valor, titulo, lineas: detalle ? [detalle] : [], nombreIcono });
}

/** Valor del radio elegido de un grupo, o "" si no hay. */
export function elegido(raiz, nombre) {
  return raiz.querySelector(`input[name="${nombre}"]:checked`)?.value ?? "";
}

/** Marca el radio con ese valor (si existe). */
export function elegir(raiz, nombre, valor) {
  for (const entrada of raiz.querySelectorAll(`input[name="${nombre}"]`)) {
    entrada.checked = entrada.value === valor;
  }
}

/** Reemplaza las opciones de un contenedor. */
export function ponerOpciones(selector, opciones) {
  buscar(selector).replaceChildren(...opciones);
}
