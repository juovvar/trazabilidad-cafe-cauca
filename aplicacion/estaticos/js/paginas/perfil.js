// «Perfil» (flujos.md, caso 12): cambiar el nombre de la propia cuenta y ver o
// cerrar sus sesiones activas. No se carga en las cuentas de demostración. El
// usuario sale de la sesión en el backend; aquí solo se envía el nombre. La
// validación de aquí es para avisar rápido; la que cuenta es la del backend
// (3 a 80 caracteres).

import { pedir } from "../api.js";
import { buscar, crear, icono, mostrar, ocultar, ponerTexto } from "../dom.js";
import { formatearFechaHora } from "../formato.js";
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

// ---------- Sesiones activas ----------
// La actual se marca «Esta sesión» y no tiene botón: se cierra con «Cerrar sesión».
// El navegador es una etiqueta del servidor (nunca el User-Agent); igual va con textContent.

const listaSesiones = buscar("#lista-sesiones");
const cargandoSesiones = buscar("#cargando-sesiones");
const alertaSesiones = buscar("#alerta-sesiones");
const alertaSesionesOk = buscar("#alerta-sesiones-ok");
const botonCerrarDemas = buscar("#boton-cerrar-demas");

function filaSesion(sesion) {
  const titulo = crear("span", { clase: "fuerte", texto: sesion.navegador });
  const fechas = crear("span", {
    clase: "tarjeta__meta",
    texto: `Inició: ${formatearFechaHora(sesion.inicio)} · Última actividad: ${formatearFechaHora(sesion.ultima_actividad)}`,
  });
  const cuerpo = crear("div", { clase: "tarjeta__cuerpo" }, titulo, fechas);
  const fila = crear("div", { clase: "sesion" }, cuerpo);

  if (sesion.actual) {
    fila.append(crear("span", { clase: "insignia insignia--curso", texto: "Esta sesión" }));
  } else {
    const boton = crear(
      "button",
      { clase: "btn btn--secundario", atributos: { type: "button", "aria-label": `Cerrar la sesión de ${sesion.navegador}` } },
      icono("cerrar", "icono icono--sm"),
      crear("span", { texto: "Cerrar" }),
    );
    boton.addEventListener("click", () => cerrarSesion(sesion.id, boton));
    fila.append(boton);
  }
  return crear("li", { atributos: { "data-sesion": sesion.id } }, fila);
}

function pintarSesiones(sesiones) {
  listaSesiones.replaceChildren(...sesiones.map(filaSesion));
  ocultar(cargandoSesiones);
  mostrar(listaSesiones);
  botonCerrarDemas.hidden = !sesiones.some((sesion) => !sesion.actual);
}

async function cargarSesiones() {
  try {
    const respuesta = await pedir("GET", "/api/perfil/sesiones");
    pintarSesiones(respuesta.sesiones);
  } catch (error) {
    if (error.estado === 401) return;
    ocultar(cargandoSesiones);
    mostrarAlerta(alertaSesiones, textoDeError(error));
  }
}

async function cerrarSesion(id, boton) {
  ocultar(alertaSesiones);
  ocultar(alertaSesionesOk);
  boton.disabled = true;
  try {
    await pedir("DELETE", `/api/perfil/sesiones/${encodeURIComponent(id)}`);
    mostrarAlerta(alertaSesionesOk, "Sesión cerrada.", "Ese equipo tendrá que volver a entrar.");
  } catch (error) {
    if (error.estado === 401) return;
    // 404: ya estaba cerrada (o venció). Igual se vuelve a leer la lista.
    if (error.estado !== 404) mostrarAlerta(alertaSesiones, textoDeError(error));
  }
  await cargarSesiones();
  // El botón de la fila ya no existe: el foco pasa a un lugar estable de la sección.
  if (botonCerrarDemas.hidden) buscar("#titulo-sesiones").focus();
  else botonCerrarDemas.focus();
}

botonCerrarDemas.addEventListener("click", async () => {
  ocultar(alertaSesiones);
  ocultar(alertaSesionesOk);
  botonCerrarDemas.disabled = true;
  try {
    const respuesta = await pedir("POST", "/api/perfil/sesiones/cerrar-demas");
    const texto = respuesta.cerradas === 1 ? "Se cerró 1 sesión." : `Se cerraron ${respuesta.cerradas} sesiones.`;
    mostrarAlerta(alertaSesionesOk, texto, "Esta sesión sigue abierta.");
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaSesiones, textoDeError(error));
  } finally {
    botonCerrarDemas.disabled = false;
  }
  await cargarSesiones();
});

cargarSesiones();
