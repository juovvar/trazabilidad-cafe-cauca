// «Registrar lote» (capturas 07 a 11). Solo el productor, en una de sus fincas.
// Cuatro pasos: Finca, Variedad y proceso, Cosecha y Confirmar. Al guardar, la API
// asigna el código, copia el origen de la finca y deja la cosecha completada.
// La validación de aquí es solo para avisar rápido; la que cuenta es la del backend.

import { irA, pedir } from "../api.js";
import { crearAsistente } from "../asistente.js";
import { buscar, crear, mostrar, ocultar, ponerTexto } from "../dom.js";
import {
  DESCRIPCIONES_PROCESO,
  ETIQUETAS_PROCESO,
  ETIQUETAS_VARIEDAD,
  diasEntre,
  fechaMenor,
  formatearDia,
  formatearNumero,
  hoyColombia,
  leerDecimal,
  sumarDias,
} from "../formato.js";
import {
  enfocarPrimerError,
  errorEnCampo,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";
import { elegido as elegidoEn, opcion } from "../opciones.js";

const PASO_CONFIRMAR = 3;
const MAXIMO_KG = 100000;

const formulario = buscar("#form-lote");
// Límites de fechas de aplicacion/catalogos.py (limites_fechas), puestos por la plantilla.
const LIMITES = JSON.parse(formulario.dataset.limites);
const asistente = crearAsistente(buscar("#asistente-lote"));
const alertaForm = buscar("#alerta-form");
const botonCancelar = buscar("#boton-cancelar");
const botonAtras = buscar("#boton-atras");
const botonSiguiente = buscar("#boton-siguiente");
const campoFincas = buscar("#finca_id");
const opcionesFinca = buscar("#opciones-finca");
const campos = {
  fecha_inicio: buscar("#fecha_inicio"),
  fecha_fin: buscar("#fecha_fin"),
  kg_cereza: buscar("#kg_cereza"),
  porcentaje_madura: buscar("#porcentaje_madura"),
};

let fincas = [];

const elegido = (nombre) => elegidoEn(formulario, nombre);
let guardando = false;

// ---------- Opciones tipo tarjeta ----------

function detalleFinca(finca) {
  return `vereda ${finca.vereda} · ${finca.municipio} · ${formatearNumero(finca.altura_msnm)} msnm`;
}

buscar("#opciones-variedad").append(
  ...Object.entries(ETIQUETAS_VARIEDAD).map(([codigo, texto]) => opcion("variedad", codigo, texto)),
);
buscar("#opciones-proceso").append(
  ...Object.entries(ETIQUETAS_PROCESO).map(([codigo, texto]) =>
    opcion("proceso", codigo, texto, DESCRIPCIONES_PROCESO[codigo]),
  ),
);

// ---------- Datos ----------

function leerDatos() {
  const datos = {
    finca_id: elegido("finca_id"),
    variedad: elegido("variedad"),
    proceso: elegido("proceso"),
    fecha_inicio: campos.fecha_inicio.value,
    kg_cereza: leerDecimal(campos.kg_cereza.value),
    porcentaje_madura: leerDecimal(campos.porcentaje_madura.value),
  };
  // Sin fecha de fin, la API toma la de inicio (cosecha de un solo día).
  if (campos.fecha_fin.value) datos.fecha_fin = campos.fecha_fin.value;
  return datos;
}

function fincaElegida() {
  return fincas.find((finca) => finca._id === elegido("finca_id"));
}

/** Errores del paso actual (validación rápida del navegador). */
function erroresDelPaso(paso, datos) {
  const errores = {};
  if (paso === 0 && !datos.finca_id) errores.finca_id = "Elige la finca del lote.";
  if (paso === 1) {
    if (!datos.variedad) errores.variedad = "Elige la variedad.";
    if (!datos.proceso) errores.proceso = "Elige el proceso.";
  }
  if (paso === 2) {
    const hoy = hoyColombia();
    if (!datos.fecha_inicio) errores.fecha_inicio = "Escribe la fecha en que empezó la cosecha.";
    else if (datos.fecha_inicio > hoy) errores.fecha_inicio = "La fecha no puede ser futura.";
    else if (datos.fecha_inicio < masAntigua()) {
      errores.fecha_inicio = `No puede ser anterior al ${formatearDia(masAntigua())}: la cosecha debe ser de los últimos ${LIMITES.antiguedad_cosecha} días.`;
    }
    if (datos.fecha_fin && datos.fecha_fin > hoy) errores.fecha_fin = "La fecha no puede ser futura.";
    else if (datos.fecha_fin && datos.fecha_inicio && datos.fecha_fin < datos.fecha_inicio) {
      errores.fecha_fin = "Debe ser igual o posterior a la fecha de inicio.";
    } else if (datos.fecha_fin && datos.fecha_inicio && diasEntre(datos.fecha_inicio, datos.fecha_fin) > LIMITES.duracion_cosecha) {
      errores.fecha_fin = `La cosecha no puede durar más de ${LIMITES.duracion_cosecha} días.`;
    }
    if (!Number.isFinite(datos.kg_cereza) || datos.kg_cereza <= 0 || datos.kg_cereza > MAXIMO_KG) {
      errores.kg_cereza = "Escribe los kg de cereza: más de 0 y hasta 100.000, con hasta 2 decimales.";
    }
    const madura = datos.porcentaje_madura;
    if (!Number.isFinite(madura)) errores.porcentaje_madura = "Escribe un número de 0 a 100, con hasta 2 decimales.";
    else if (madura < 0 || madura > 100) {
      errores.porcentaje_madura = `Va de 0 a 100. Escribiste ${formatearNumero(madura, 0, 2)}.`;
    }
  }
  return errores;
}

function avisarErrores(errores) {
  for (const [nombre, mensaje] of Object.entries(errores)) errorEnCampo(nombre, mensaje);
  const cantidad = Object.keys(errores).length;
  mostrarAlerta(
    alertaForm,
    cantidad === 1 ? "Revisa 1 dato." : `Revisa ${cantidad} datos.`,
    "Corrígelo para pasar al siguiente paso.",
  );
  enfocarPrimerError(formulario);
}

// ---------- Pasos ----------

function actualizarBotones() {
  const paso = asistente.actual;
  botonCancelar.hidden = paso !== 0;
  botonAtras.hidden = paso === 0;
  const ultimo = paso === PASO_CONFIRMAR;
  ponerTexto(buscar("[data-texto]", botonSiguiente), ultimo ? "Guardar lote" : "Siguiente");
  buscar("[data-icono-siguiente]", botonSiguiente).hidden = ultimo;
  buscar("[data-icono-guardar]", botonSiguiente).hidden = !ultimo;
}

function irAPaso(paso, opciones) {
  ocultar(alertaForm);
  asistente.ir(paso, opciones);
  actualizarBotones();
  if (paso === 1) ponerTexto(buscar("#resumen-finca"), resumenFinca());
  if (paso === PASO_CONFIRMAR) prepararConfirmacion();
}

function resumenFinca() {
  const finca = fincaElegida();
  return finca ? `${finca.nombre} · vereda ${finca.vereda}, ${finca.municipio}` : "";
}

function dato(rotulo, valor, mono = false) {
  return crear("div", {}, crear("dt", { texto: rotulo }), crear("dd", { clase: mono ? "mono" : undefined, texto: valor }));
}

async function prepararConfirmacion() {
  const datos = leerDatos();
  const fin = datos.fecha_fin && datos.fecha_fin !== datos.fecha_inicio ? ` al ${formatearDia(datos.fecha_fin)}` : "";
  buscar("#resumen-lote").replaceChildren(
    dato("Finca", fincaElegida()?.nombre ?? ""),
    dato("Variedad", ETIQUETAS_VARIEDAD[datos.variedad] ?? ""),
    dato("Proceso", ETIQUETAS_PROCESO[datos.proceso] ?? ""),
    dato("Cosecha", `${formatearDia(datos.fecha_inicio)}${fin}`, true),
    dato("Cereza", `${formatearNumero(datos.kg_cereza, 0, 2)} kg`, true),
    dato("Madura", `${formatearNumero(datos.porcentaje_madura, 0, 2)} %`, true),
  );
  try {
    const { codigo } = await pedir("GET", "/api/lotes/siguiente-codigo");
    ponerTexto(buscar("#codigo-previo"), codigo);
  } catch (error) {
    if (error.estado === 401) return;
    ponerTexto(buscar("#codigo-previo"), "Se asigna al guardar");
  }
}

async function guardar() {
  guardando = true;
  botonSiguiente.disabled = true;
  try {
    const { lote } = await pedir("POST", "/api/lotes", leerDatos());
    irA(`/lotes/${encodeURIComponent(lote._id)}`);
  } catch (error) {
    guardando = false;
    botonSiguiente.disabled = false;
    if (error.estado === 401) return;
    if (mostrarErroresCampos(error.campos) > 0) {
      // Lleva al primer paso que tenga un campo con error.
      const primero = formulario.querySelector(".campo__error:not([hidden])");
      const paso = primero ? asistente.pasoDe(primero) : -1;
      if (paso >= 0) {
        asistente.ir(paso, { enfocar: false });
        actualizarBotones();
      }
      mostrarAlerta(alertaForm, textoDeError(error));
      enfocarPrimerError(formulario);
      return;
    }
    if (error.estado === 404) {
      // La finca ya no está disponible: se vuelven a cargar las fincas.
      irAPaso(0);
      cargarFincas();
    }
    mostrarAlerta(alertaForm, textoDeError(error));
  }
}

formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  if (guardando) return;
  limpiarErrores(formulario);
  ocultar(alertaForm);
  const paso = asistente.actual;
  if (paso === PASO_CONFIRMAR) {
    guardar();
    return;
  }
  const errores = erroresDelPaso(paso, leerDatos());
  if (Object.keys(errores).length > 0) {
    avisarErrores(errores);
    return;
  }
  irAPaso(paso + 1);
});

botonAtras.addEventListener("click", () => irAPaso(asistente.actual - 1));
buscar("#boton-cambiar").addEventListener("click", () => irAPaso(0));

/** El día más antiguo en que puede empezar la cosecha. */
function masAntigua() {
  return sumarDias(hoyColombia(), -LIMITES.antiguedad_cosecha);
}

/** min y max de las fechas: la antigüedad, hoy y la duración máxima desde el inicio. */
function ajustarLimitesFechas() {
  const hoy = hoyColombia();
  const inicio = campos.fecha_inicio.value;
  campos.fecha_inicio.min = masAntigua();
  campos.fecha_inicio.max = hoy;
  campos.fecha_fin.min = inicio || masAntigua();
  campos.fecha_fin.max = inicio ? fechaMenor(hoy, sumarDias(inicio, LIMITES.duracion_cosecha)) : hoy;
}

ajustarLimitesFechas();
campos.fecha_inicio.addEventListener("input", ajustarLimitesFechas);
for (const campo of Object.values(campos)) {
  campo.addEventListener("input", () => {
    campo.removeAttribute("aria-invalid");
    ocultar(buscar(`#error-${campo.id}`));
  });
}

// ---------- Fincas ----------

async function cargarFincas() {
  try {
    const datos = await pedir("GET", "/api/fincas");
    fincas = datos.fincas;
    ocultar(buscar("#cargando-fincas"));
    if (fincas.length === 0) {
      mostrar(buscar("#sin-fincas"));
      ocultar(campoFincas);
      ocultar(buscar("#otra-finca"));
      botonSiguiente.disabled = true;
      return;
    }
    opcionesFinca.replaceChildren(
      ...fincas.map((finca) => opcion("finca_id", finca._id, finca.nombre, detalleFinca(finca), "fincas")),
    );
    if (fincas.length === 1) opcionesFinca.querySelector("input").checked = true;
    mostrar(campoFincas);
    mostrar(buscar("#otra-finca"));
    botonSiguiente.disabled = false;
  } catch (error) {
    if (error.estado === 401) return;
    ocultar(buscar("#cargando-fincas"));
    mostrarAlerta(alertaForm, "No pudimos cargar tus fincas.", textoDeError(error));
  }
}

irAPaso(0, { enfocar: false });
cargarFincas();
