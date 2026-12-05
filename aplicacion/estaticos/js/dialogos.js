// Diálogos modales armados con createElement (nunca innerHTML):
// - confirmar(): «¿Desactivar a …?» (captura 47);
// - mostrarContrasenaTemporal(): la contraseña temporal, que se muestra una sola vez;
// - abrir(): la base de los dos, que también usan la guía (guia.js) y los formularios
//   de Productores y Usuarios (el <form> de la página se mueve al diálogo).

import { buscar, crear, icono } from "./dom.js";

let contador = 0;

/** Mantiene el foco del teclado dentro del diálogo. */
function atraparFoco(evento, dialogo) {
  // Sin los deshabilitados ni los ocultos (getClientRects vacío: hidden o display: none).
  const enfocables = [...dialogo.querySelectorAll("button, input, select, textarea, a[href]")].filter(
    (e) => !e.disabled && e.getClientRects().length > 0,
  );
  if (enfocables.length === 0) return;
  const primero = enfocables[0];
  const ultimo = enfocables[enfocables.length - 1];
  if (evento.shiftKey && document.activeElement === primero) {
    evento.preventDefault();
    ultimo.focus();
  } else if (!evento.shiftKey && document.activeElement === ultimo) {
    evento.preventDefault();
    primero.focus();
  }
}

/**
 * Abre un diálogo modal. `alEscape` decide qué pasa con Esc (null: no hace nada).
 * `rol` es "alertdialog" (confirmaciones) o "dialog" (la guía y los formularios).
 * `texto` y `acciones` son opcionales: un formulario trae su texto y sus botones.
 * Al cerrar, el foco vuelve a `devolverA` o, si no se indica, al elemento que lo
 * tenía al abrir. Devuelve la función que lo cierra.
 */
export function abrir({
  titulo, texto = "", iconoNombre, contenido = [], acciones = [], alEscape, rol = "alertdialog", devolverA = null,
}) {
  contador += 1;
  const idTitulo = `dialogo-titulo-${contador}`;
  const idTexto = `dialogo-texto-${contador}`;
  const anterior = devolverA ?? document.activeElement;

  const atributos = { role: rol, "aria-modal": "true", "aria-labelledby": idTitulo };
  if (texto) atributos["aria-describedby"] = idTexto;
  const dialogo = crear(
    "div",
    { clase: "dialogo", atributos },
    ...(iconoNombre ? [icono(iconoNombre, "icono icono--lg")] : []),
    crear("h2", { clase: "dialogo__titulo", texto: titulo, atributos: { id: idTitulo } }),
    ...(texto ? [crear("p", { texto, atributos: { id: idTexto } })] : []),
    ...contenido,
    ...(acciones.length ? [crear("div", { clase: "dialogo__acciones" }, ...acciones)] : []),
  );
  const velo = crear("div", { clase: "velo" }, dialogo);

  function tecla(evento) {
    // Con dos diálogos abiertos (el formulario y su confirmación), solo responde el de arriba.
    const velos = document.querySelectorAll("body > .velo");
    if (velos[velos.length - 1] !== velo) return;
    if (evento.key === "Escape" && alEscape) {
      evento.preventDefault();
      alEscape();
    } else if (evento.key === "Tab") {
      atraparFoco(evento, dialogo);
    }
  }

  function cerrar() {
    document.removeEventListener("keydown", tecla);
    velo.remove();
    if (anterior && document.contains(anterior)) anterior.focus();
  }

  document.addEventListener("keydown", tecla);
  buscar("body").append(velo);
  return cerrar;
}

function boton(texto, clase, nombreIcono) {
  const hijos = [];
  if (nombreIcono) hijos.push(icono(nombreIcono, "icono icono--sm"));
  hijos.push(crear("span", { texto }));
  return crear("button", { clase: `btn ${clase}`, atributos: { type: "button" } }, ...hijos);
}

/**
 * Pide confirmación. Resuelve true si la persona acepta.
 * @param {{titulo: string, texto: string, textoBoton: string, iconoNombre?: string, peligro?: boolean}} opciones
 */
export function confirmar({ titulo, texto, textoBoton, iconoNombre = "prohibido", peligro = true }) {
  return new Promise((resolver) => {
    const cancelar = boton("Cancelar", "btn--secundario");
    const aceptar = boton(textoBoton, peligro ? "btn--peligro" : "btn--principal", iconoNombre);
    let cerrar = null;
    const terminar = (valor) => {
      cerrar();
      resolver(valor);
    };
    cerrar = abrir({
      titulo,
      texto,
      iconoNombre,
      acciones: [cancelar, aceptar],
      alEscape: () => terminar(false),
    });
    cancelar.addEventListener("click", () => terminar(false));
    aceptar.addEventListener("click", () => terminar(true));
    cancelar.focus();
  });
}

/**
 * Muestra la contraseña temporal UNA sola vez, con un botón para copiarla.
 * Al cerrar, se borra del diálogo. Resuelve cuando la persona pulsa «Listo».
 */
export function mostrarContrasenaTemporal({ titulo, contrasena }) {
  return new Promise((resolver) => {
    const campo = crear("input", {
      clase: "input input--mono",
      atributos: {
        type: "text",
        readonly: "",
        "aria-label": "Contraseña temporal",
        autocomplete: "off",
        spellcheck: "false",
      },
    });
    campo.value = contrasena;
    const copiar = boton("Copiar", "btn--secundario", "copiar");
    const estado = crear("p", { clase: "campo__ayuda", atributos: { role: "status" } });
    const listo = boton("Listo", "btn--principal", "chulo");

    const cerrar = abrir({
      titulo,
      texto: "Entrégasela a la persona. No se volverá a mostrar: si se pierde, restablécela. " +
        "La cambiará la primera vez que entre.",
      iconoNombre: "llave",
      contenido: [crear("div", { clase: "grupo" }, campo, copiar), estado],
      acciones: [listo],
      alEscape: null, // Se cierra solo con «Listo», para no perderla por accidente.
    });

    copiar.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(campo.value);
        estado.textContent = "Copiada. Ya puedes pegarla donde la necesites.";
      } catch {
        campo.focus();
        campo.select();
        estado.textContent = "No se pudo copiar sola: ya está seleccionada, cópiala con Ctrl+C.";
      }
    });
    listo.addEventListener("click", () => {
      campo.value = "";
      cerrar();
      resolver();
    });
    campo.addEventListener("focus", () => campo.select());
    copiar.focus();
  });
}
