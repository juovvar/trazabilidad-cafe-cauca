// Llamadas a la API con fetch: envía el token CSRF en X-CSRFToken y convierte
// las respuestas de error en ErrorApi (propuesta, sección 4.6).

import { buscar, crear, icono } from "./dom.js";

const TIEMPO_MAXIMO_MS = 15000;
const MENSAJE_SIN_CONEXION = "No hay conexión con el servidor. Revisa tu internet e inténtalo otra vez.";

export class ErrorApi extends Error {
  constructor(estado, cuerpo = {}) {
    super(cuerpo.error || "Algo salió mal. Inténtalo otra vez.");
    this.estado = estado;
    this.codigo = cuerpo.codigo ?? null;
    this.campos = cuerpo.campos ?? {};
    this.segundos = Number.isFinite(cuerpo.segundos) ? cuerpo.segundos : null;
  }
}

function tokenCsrf() {
  return document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") ?? "";
}

/**
 * Hace una petición a la API y devuelve el JSON de la respuesta (o null si no tiene cuerpo).
 * @param {string} metodo
 * @param {string} ruta
 * @param {object} [datos]
 * @param {{manejarSesion?: boolean}} [opciones] con manejarSesion en false, un 401 no abre el diálogo.
 */
export async function pedir(metodo, ruta, datos, { manejarSesion = true } = {}) {
  const cabeceras = { Accept: "application/json", "X-CSRFToken": tokenCsrf() };
  if (datos !== undefined) cabeceras["Content-Type"] = "application/json";

  const controlador = new AbortController();
  const temporizador = setTimeout(() => controlador.abort(), TIEMPO_MAXIMO_MS);
  let respuesta;
  try {
    respuesta = await fetch(ruta, {
      method: metodo,
      credentials: "same-origin",
      headers: cabeceras,
      body: datos === undefined ? undefined : JSON.stringify(datos),
      signal: controlador.signal,
    });
  } catch {
    throw new ErrorApi(0, { error: MENSAJE_SIN_CONEXION });
  } finally {
    clearTimeout(temporizador);
  }

  let cuerpo = null;
  if (respuesta.status !== 204) {
    try {
      cuerpo = await respuesta.json();
    } catch {
      cuerpo = null;
    }
  }
  if (respuesta.ok) return cuerpo;

  const error = new ErrorApi(respuesta.status, cuerpo ?? {});
  if (error.segundos === null) {
    const reintentar = Number.parseInt(respuesta.headers.get("Retry-After") ?? "", 10);
    if (Number.isFinite(reintentar)) error.segundos = reintentar;
  }
  if (manejarSesion && error.estado === 401) mostrarSesionExpirada();
  if (error.estado === 403 && error.codigo === "debe_cambiar_contrasena") {
    window.location.assign("/cambiar-contrasena");
  }
  throw error;
}

/** Acepta solo rutas internas, para no redirigir nunca a otro sitio. */
export function irA(ruta, porDefecto = "/") {
  const interna = typeof ruta === "string" && ruta.startsWith("/") && !ruta.startsWith("//");
  window.location.assign(interna ? ruta : porDefecto);
}

/** Diálogo «Tu sesión expiró» (captura 45). */
export function mostrarSesionExpirada() {
  if (document.getElementById("dialogo-sesion-expirada")) return;

  const titulo = crear("h2", { clase: "fila texto-lg", atributos: { id: "titulo-sesion-expirada" } },
    icono("reloj"), crear("span", { texto: "Tu sesión expiró" }));
  const texto = crear("p", {
    texto: "Por seguridad, la sesión se cierra después de 8 horas o al salir desde otro lugar. " +
      "Vuelve a entrar para seguir; lo que ya guardaste está a salvo.",
    atributos: { id: "texto-sesion-expirada" },
  });
  const enlace = crear("a", { clase: "btn btn--principal", atributos: { href: "/iniciar-sesion" } },
    icono("entrar", "icono icono--sm"), crear("span", { texto: "Volver a entrar" }));
  const dialogo = crear("div", {
    clase: "dialogo",
    atributos: {
      role: "alertdialog",
      "aria-modal": "true",
      "aria-labelledby": "titulo-sesion-expirada",
      "aria-describedby": "texto-sesion-expirada",
    },
  }, titulo, texto, crear("div", { clase: "dialogo__acciones" }, enlace));
  const velo = crear("div", { clase: "velo", atributos: { id: "dialogo-sesion-expirada" } }, dialogo);

  buscar("body").append(velo);
  enlace.focus();
}
