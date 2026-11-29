// Avisos que desaparecen solos (CLAUDE.md, «Diseño»; flujos.md, «Convenciones»).
// Solo los avisos informativos y de éxito llevan [data-autocierre] en la plantilla
// (macro alerta(..., autocierre=true)). Los errores, las advertencias que piden una
// acción y los elementos fijos no lo llevan y nunca se ocultan solos.
//
// - A los ESPERA_MS de estar visible, el aviso se difumina (.alerta--difuminando,
//   transición en bitacora.css) y luego se oculta con `hidden`. No se quita del DOM
//   porque las pantallas lo reutilizan (mostrarAlerta).
// - La cuenta se pausa con el puntero encima o el foco dentro, y se reanuda al salir.
// - Con prefers-reduced-motion: reduce, se oculta sin animación.
// - Cada vez que el aviso se vuelve a mostrar o cambia su texto, la cuenta empieza de nuevo.
// No toca role ni aria-live.

const ESPERA_MS = 10000;
const DIFUMINADO_MS = 400; // Igual a la transición de .alerta[data-autocierre] en bitacora.css.
const MINIMO_AL_REANUDAR_MS = 2000;
const CLASE_DIFUMINANDO = "alerta--difuminando";

const sinMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)");

function conectar(aviso) {
  let temporizador = null;
  let finEn = 0;
  let restante = ESPERA_MS;
  let encima = false;
  let conFoco = false;

  function detener() {
    clearTimeout(temporizador);
    temporizador = null;
  }

  function ocultarAviso() {
    detener();
    aviso.hidden = true;
    aviso.classList.remove(CLASE_DIFUMINANDO);
  }

  function vencer() {
    temporizador = null;
    if (sinMovimiento.matches) {
      ocultarAviso();
      return;
    }
    aviso.classList.add(CLASE_DIFUMINANDO);
    temporizador = setTimeout(ocultarAviso, DIFUMINADO_MS);
  }

  function correr(ms) {
    detener();
    restante = ms;
    if (aviso.hidden || encima || conFoco) return; // Queda en pausa con `restante`.
    finEn = Date.now() + ms;
    temporizador = setTimeout(vencer, ms);
  }

  function reiniciar() {
    aviso.classList.remove(CLASE_DIFUMINANDO);
    if (aviso.hidden) {
      detener();
      return;
    }
    correr(ESPERA_MS);
  }

  function pausar() {
    if (temporizador && !aviso.classList.contains(CLASE_DIFUMINANDO)) {
      restante = Math.max(0, finEn - Date.now());
    }
    detener();
    aviso.classList.remove(CLASE_DIFUMINANDO);
  }

  function reanudar() {
    if (encima || conFoco || aviso.hidden) return;
    correr(Math.max(restante, MINIMO_AL_REANUDAR_MS));
  }

  aviso.addEventListener("mouseenter", () => {
    encima = true;
    pausar();
  });
  aviso.addEventListener("mouseleave", () => {
    encima = false;
    reanudar();
  });
  aviso.addEventListener("focusin", () => {
    conFoco = true;
    pausar();
  });
  aviso.addEventListener("focusout", (evento) => {
    if (evento.relatedTarget && aviso.contains(evento.relatedTarget)) return;
    conFoco = false;
    reanudar();
  });

  // Se muestra, se oculta o cambia su texto (por ejemplo, un segundo aviso seguido).
  new MutationObserver(reiniciar).observe(aviso, {
    attributes: true,
    attributeFilter: ["hidden"],
    childList: true,
    characterData: true,
    subtree: true,
  });

  if (!aviso.hidden) correr(ESPERA_MS);
}

for (const aviso of document.querySelectorAll("[data-autocierre]")) conectar(aviso);
