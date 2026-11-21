// Comportamientos comunes de las pantallas de sesión.

import { irA, pedir } from "./api.js";
import { buscar, mostrar, ocultar, ponerTexto } from "./dom.js";

/** Conecta los botones «Mostrar» (data-mostrar="<id del input>") de la página. */
export function conectarMostrar(raiz = document) {
  for (const boton of raiz.querySelectorAll("[data-mostrar]")) {
    const campo = document.getElementById(boton.dataset.mostrar);
    if (!campo) continue;
    boton.addEventListener("click", () => {
      const visible = campo.type === "password";
      campo.type = visible ? "text" : "password";
      boton.setAttribute("aria-pressed", String(visible));
      ponerTexto(buscar("[data-texto]", boton), visible ? "Ocultar" : "Mostrar");
      (visible ? ocultar : mostrar)(buscar("[data-icono-ojo]", boton));
      (visible ? mostrar : ocultar)(buscar("[data-icono-ojo-cerrado]", boton));
    });
  }
}

/** Conecta un botón de «Cerrar sesión». */
export function conectarCerrarSesion(boton, mensajeError) {
  boton.addEventListener("click", async () => {
    boton.disabled = true;
    try {
      await pedir("POST", "/api/sesion/cerrar", undefined, { manejarSesion: false });
      irA("/iniciar-sesion");
    } catch (error) {
      if (error.estado === 401) {
        // La sesión ya no valía: el resultado es el mismo.
        irA("/iniciar-sesion");
        return;
      }
      boton.disabled = false;
      if (mensajeError) {
        ponerTexto(mensajeError, error.message);
        mostrar(mensajeError);
      }
    }
  });
}
