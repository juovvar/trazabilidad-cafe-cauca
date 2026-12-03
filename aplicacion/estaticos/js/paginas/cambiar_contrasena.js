// Pantalla «Crea tu contraseña» (capturas 23, 24 y 25).

import { irA, pedir } from "../api.js";
import { buscar, limpiarError, marcarError, mostrar, ocultar, ponerTexto } from "../dom.js";
import { conectarCerrarSesion, conectarMostrar } from "../sesion.js";
import { faltanCaracteres } from "../validacion.js";

const formulario = buscar("#form-contrasena");
const actual = buscar("#actual");
const nueva = buscar("#nueva");
const confirmacion = buscar("#confirmacion");
const boton = buscar("#boton-guardar");
const alerta = buscar("#alerta-error");
const requisito = buscar("#requisito-nueva");
const campos = { actual, nueva, confirmacion };

let confirmacionRevisada = false;

function mostrarAlerta(titulo, texto = "") {
  ponerTexto(buscar("[data-titulo]", alerta), titulo);
  ponerTexto(buscar("[data-texto]", alerta), texto);
  mostrar(alerta);
}

function limpiarTodo() {
  ocultar(alerta);
  for (const campo of Object.values(campos)) limpiarError(campo);
}

function actualizarRequisito() {
  const faltan = faltanCaracteres(nueva.value);
  const cumple = faltan === 0;
  requisito.classList.toggle("requisito--cumple", cumple);
  (cumple ? ocultar : mostrar)(buscar("[data-nodo-pendiente]", requisito));
  (cumple ? mostrar : ocultar)(buscar("[data-nodo-cumple]", requisito));
  ponerTexto(buscar("[data-estado]", requisito), cumple ? "cumple" : `faltan ${faltan}`);
  if (cumple) limpiarError(nueva);
}

function revisarConfirmacion() {
  if (!confirmacionRevisada) return true;
  if (confirmacion.value && confirmacion.value !== nueva.value) {
    marcarError(confirmacion, "Las contraseñas no coinciden.");
    return false;
  }
  limpiarError(confirmacion);
  return true;
}

nueva.addEventListener("input", () => {
  actualizarRequisito();
  revisarConfirmacion();
});
confirmacion.addEventListener("input", revisarConfirmacion);
confirmacion.addEventListener("blur", () => {
  if (confirmacion.value) confirmacionRevisada = true;
  revisarConfirmacion();
});
actual.addEventListener("input", () => limpiarError(actual));

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  limpiarTodo();
  confirmacionRevisada = true;

  let valido = true;
  if (!actual.value) {
    marcarError(actual, "Escribe la contraseña que te dio la cooperativa.");
    valido = false;
  }
  if (faltanCaracteres(nueva.value) > 0) {
    marcarError(nueva, "La nueva contraseña debe tener al menos 10 caracteres.");
    valido = false;
  }
  if (!confirmacion.value || confirmacion.value !== nueva.value) {
    marcarError(confirmacion, "Las contraseñas no coinciden.");
    mostrarAlerta("Revisa la confirmación.", "Las dos contraseñas nuevas deben ser iguales.");
    valido = false;
  }
  if (!valido) {
    formulario.querySelector('[aria-invalid="true"]')?.focus();
    return;
  }

  boton.disabled = true;
  try {
    const respuesta = await pedir("POST", "/api/sesion/contrasena", {
      actual: actual.value,
      nueva: nueva.value,
      confirmacion: confirmacion.value,
    });
    // El backend cerró la sesión: se vuelve a entrar con la contraseña nueva.
    irA(respuesta?.redirigir, "/iniciar-sesion?motivo=contrasena_cambiada");
  } catch (error) {
    boton.disabled = false;
    if (error.estado === 401) return; // api.js ya muestra «Tu sesión expiró».
    for (const [nombre, mensaje] of Object.entries(error.campos)) {
      if (campos[nombre]) marcarError(campos[nombre], mensaje);
    }
    if (error.codigo === "csrf") {
      mostrarAlerta("La página caducó.", "Recárgala e inténtalo otra vez.");
    } else {
      mostrarAlerta(error.message);
    }
    formulario.querySelector('[aria-invalid="true"]')?.focus();
  }
});

conectarMostrar();
actualizarRequisito();

// «Volver al inicio de sesión» solo existe para quien está obligado a cambiarla:
// cierra la sesión con POST /api/sesion/cerrar y lleva a /iniciar-sesion.
const volverLogin = document.querySelector("#boton-volver-login");
if (volverLogin) conectarCerrarSesion(volverLogin, document.querySelector("#error-volver-login"));
