// Ayudas para crear y cambiar elementos sin innerHTML (propuesta, sección 4.3).
// Todo texto se asigna con textContent: nunca se interpreta como HTML.

const RUTA_ICONOS = "/estaticos/img/iconos.svg";
const ESPACIO_SVG = "http://www.w3.org/2000/svg";

/**
 * Crea un elemento.
 * @param {string} etiqueta
 * @param {{clase?: string, texto?: string, atributos?: Object<string, string>}} [opciones]
 * @param {...Node} hijos
 */
export function crear(etiqueta, { clase, texto, atributos } = {}, ...hijos) {
  const elemento = document.createElement(etiqueta);
  if (clase) elemento.className = clase;
  if (texto !== undefined && texto !== null) elemento.textContent = String(texto);
  for (const [nombre, valor] of Object.entries(atributos ?? {})) {
    elemento.setAttribute(nombre, valor);
  }
  elemento.append(...hijos);
  return elemento;
}

/** Ícono del sprite propio. */
export function icono(nombre, clase = "icono") {
  const svg = document.createElementNS(ESPACIO_SVG, "svg");
  svg.setAttribute("class", clase);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  const uso = document.createElementNS(ESPACIO_SVG, "use");
  uso.setAttribute("href", `${RUTA_ICONOS}#${nombre}`);
  svg.append(uso);
  return svg;
}

/** Busca un elemento y falla con un mensaje claro si la plantilla no lo tiene. */
export function buscar(selector, raiz = document) {
  const elemento = raiz.querySelector(selector);
  if (!elemento) throw new Error(`No se encontró ${selector}`);
  return elemento;
}

export function mostrar(elemento) {
  elemento.hidden = false;
}

export function ocultar(elemento) {
  elemento.hidden = true;
}

export function ponerTexto(elemento, texto) {
  elemento.textContent = texto ?? "";
}

/**
 * Quita de la dirección los parámetros que solo sirven para mostrar un aviso
 * (por ejemplo, ?motivo=expirada), sin recargar y conservando los demás (filtros).
 * Así, al recargar, el aviso no vuelve a salir.
 */
export function quitarDeLaDireccion(...nombres) {
  const parametros = new URLSearchParams(window.location.search);
  const antes = parametros.toString();
  for (const nombre of nombres) parametros.delete(nombre);
  const resto = parametros.toString();
  if (resto === antes) return;
  const { pathname, hash } = window.location;
  window.history.replaceState(window.history.state, "", `${pathname}${resto ? `?${resto}` : ""}${hash}`);
}

/** Marca un campo con error y muestra el mensaje debajo (p.campo__error#error-<id>). */
export function marcarError(input, mensaje) {
  input.setAttribute("aria-invalid", "true");
  const error = document.getElementById(`error-${input.id}`);
  if (error) {
    ponerTexto(buscar("[data-texto]", error), mensaje);
    mostrar(error);
  }
}

export function limpiarError(input) {
  input.removeAttribute("aria-invalid");
  const error = document.getElementById(`error-${input.id}`);
  if (error) ocultar(error);
}
