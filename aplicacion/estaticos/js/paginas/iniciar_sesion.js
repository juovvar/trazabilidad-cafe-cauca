// Pantalla «Iniciar sesión» (capturas 20, 21 y 22).

import { irA, pedir } from "../api.js";
import { buscar, crear, mostrar, ocultar, ponerTexto, quitarDeLaDireccion } from "../dom.js";
import { conectarMostrar } from "../sesion.js";

const formulario = buscar("#form-login");
const correo = buscar("#correo");
const contrasena = buscar("#contrasena");
const boton = buscar("#boton-entrar");
const textoBoton = buscar("[data-texto]", boton);
const candado = buscar("[data-icono-candado]", boton);
const alertaError = buscar("#alerta-error");
const alertaEspera = buscar("#alerta-espera");
const alertaExpirada = buscar("#alerta-expirada");
const alertaContrasenaCambiada = buscar("#alerta-contrasena-cambiada");

// El servidor ya dibujó el aviso de ?motivo= (sesión expirada o contraseña cambiada):
// se quita de la dirección para que al recargar no vuelva a salir.
quitarDeLaDireccion("motivo");

let finEspera = 0;
let intervalo = null;

function ocultarAlertas() {
  for (const alerta of [alertaError, alertaEspera, alertaExpirada, alertaContrasenaCambiada]) ocultar(alerta);
}

function mostrarError(titulo, texto) {
  ocultarAlertas();
  ponerTexto(buscar("[data-titulo]", alertaError), titulo);
  ponerTexto(buscar("[data-texto]", alertaError), texto);
  mostrar(alertaError);
}

function formatoTiempo(segundos) {
  const minutos = Math.floor(segundos / 60);
  return `${minutos}:${String(segundos % 60).padStart(2, "0")}`;
}

function actualizarEspera() {
  const restantes = Math.ceil((finEspera - Date.now()) / 1000);
  if (restantes <= 0) {
    terminarEspera();
    return;
  }
  textoBoton.replaceChildren("Entrar · espera ", crear("span", { clase: "mono", texto: formatoTiempo(restantes) }));
}

function iniciarEspera(segundos) {
  ocultarAlertas();
  const minutos = Math.max(1, Math.ceil(segundos / 60));
  ponerTexto(
    buscar("[data-texto]", alertaEspera),
    `Intenta de nuevo en ${minutos} ${minutos === 1 ? "minuto" : "minutos"}.`,
  );
  mostrar(alertaEspera);
  finEspera = Date.now() + segundos * 1000;
  boton.disabled = true;
  mostrar(candado);
  clearInterval(intervalo);
  actualizarEspera();
  intervalo = setInterval(actualizarEspera, 1000);
}

function terminarEspera() {
  clearInterval(intervalo);
  intervalo = null;
  boton.disabled = false;
  ocultar(candado);
  ponerTexto(textoBoton, "Entrar");
  ocultar(alertaEspera);
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  if (intervalo) return;

  const datos = { correo: correo.value.trim(), contrasena: contrasena.value };
  if (!datos.correo || !datos.contrasena) {
    mostrarError("Faltan datos.", "Escribe tu correo y tu contraseña.");
    (datos.correo ? contrasena : correo).focus();
    return;
  }

  boton.disabled = true;
  try {
    const respuesta = await pedir("POST", "/api/sesion/iniciar", datos, { manejarSesion: false });
    irA(respuesta?.redirigir, "/panel");
  } catch (error) {
    boton.disabled = false;
    if (error.estado === 429) {
      iniciarEspera(error.segundos ?? 60);
    } else if (error.estado === 401) {
      mostrarError("Correo o contraseña incorrectos.", "Revisa e inténtalo otra vez.");
      contrasena.focus();
    } else if (error.codigo === "csrf") {
      mostrarError("La página caducó.", "Recárgala e inténtalo otra vez.");
    } else if (error.estado === 400) {
      mostrarError("Revisa los datos.", "Escribe un correo y una contraseña válidos.");
    } else {
      mostrarError("No pudimos iniciar sesión.", error.message);
    }
  }
});

// ---------- Entrada a la demostración (solo si la página dibujó la sección) ----------
// POST /demo/entrar/<rol> con el token CSRF (pedir lo envía). Si el servidor responde
// con error (cuenta no disponible, demasiados intentos, página caducada), se muestra su mensaje.

const botonesDemo = [...document.querySelectorAll("[data-entrar-demo]")];
const alertaDemo = document.querySelector("#alerta-demo");

for (const botonDemo of botonesDemo) {
  botonDemo.addEventListener("click", async () => {
    if (botonesDemo.some((b) => b.disabled)) return;
    for (const b of botonesDemo) b.disabled = true;
    ocultar(alertaDemo);
    try {
      const respuesta = await pedir("POST", `/demo/entrar/${botonDemo.dataset.entrarDemo}`, {}, { manejarSesion: false });
      irA(respuesta?.redirigir, "/panel");
    } catch (error) {
      for (const b of botonesDemo) b.disabled = false;
      ponerTexto(buscar("[data-texto]", alertaDemo), error.message);
      mostrar(alertaDemo);
    }
  });
}

conectarMostrar();
