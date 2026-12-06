// «Perfil» (flujos.md, caso 12): cambiar el nombre de la propia cuenta.
// No se carga en las cuentas de demostración. El usuario sale de la sesión en
// el backend; aquí solo se envía el nombre. La validación de aquí es para avisar
// rápido; la que cuenta es la del backend (3 a 80 caracteres).

import { pedir } from "../api.js";
import { buscar, ocultar, ponerTexto } from "../dom.js";
import {
  enfocarPrimerError,
  errorEnCampo,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";

const MINIMO_NOMBRE = 3;

const formulario = buscar("#form-nombre");
const campoNombre = buscar("#nombre");
const botonGuardar = buscar("#boton-guardar");
const alertaForm = buscar("#alerta-form");
const alertaOk = buscar("#alerta-ok");

/** El nombre nuevo, en la tarjeta y en el armazón (barra lateral y avatares). */
function pintarNombre(nombre, iniciales) {
  ponerTexto(buscar("#perfil-nombre"), nombre);
  for (const nodo of document.querySelectorAll("[data-nombre-usuario]")) ponerTexto(nodo, nombre);
  for (const avatar of document.querySelectorAll("[data-avatar-usuario]")) {
    ponerTexto(avatar, iniciales);
    avatar.setAttribute("title", nombre);
  }
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  limpiarErrores(formulario);
  ocultar(alertaForm);
  ocultar(alertaOk);

  const nombre = campoNombre.value.trim();
  if (nombre.length < MINIMO_NOMBRE) {
    errorEnCampo("nombre", "Escribe tu nombre (mínimo 3 caracteres).");
    enfocarPrimerError(formulario);
    return;
  }

  botonGuardar.disabled = true;
  try {
    const respuesta = await pedir("POST", "/api/perfil/nombre", { nombre });
    campoNombre.value = respuesta.nombre;
    pintarNombre(respuesta.nombre, respuesta.iniciales);
    mostrarAlerta(alertaOk, "Nombre guardado.", "Así aparece ahora en la aplicación.");
  } catch (error) {
    if (error.estado === 401) return; // api.js ya muestra «Tu sesión expiró».
    mostrarErroresCampos(error.campos);
    mostrarAlerta(alertaForm, textoDeError(error));
    enfocarPrimerError(formulario);
  } finally {
    botonGuardar.disabled = false;
  }
});

campoNombre.addEventListener("input", () => {
  campoNombre.removeAttribute("aria-invalid");
  ocultar(buscar("#error-nombre"));
});
