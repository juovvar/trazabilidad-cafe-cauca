// «Registrar finca» y «Editar finca» (capturas 37 y 39). Solo el productor.
// El productor_id nunca se envía: la API lo toma de la sesión.
// La validación de aquí es solo para avisar rápido; la que cuenta es la del backend.

import { irA, pedir } from "../api.js";
import { buscar, crear, icono, ocultar } from "../dom.js";
import { ETIQUETAS_VARIEDAD, formatearNumero, soloDigitos } from "../formato.js";
import {
  enfocarPrimerError,
  errorEnCampo,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";

const MAXIMO_VARIEDADES = 5;
// Hasta 2 enteros y hasta 2 decimales, con coma o con punto: «2», «3,5», «12.25».
const PATRON_HECTAREAS = /^\d{1,2}([.,]\d{1,2})?$/;

const formulario = buscar("#form-finca");
const fincaId = formulario.dataset.fincaId ?? null;
const alertaForm = buscar("#alerta-form");
const botonGuardar = buscar("#boton-guardar");
const contenedorVariedades = buscar("#opciones-variedades");
const errorVariedades = buscar("#error-variedades");
const campos = {
  nombre: buscar("#nombre"),
  vereda: buscar("#vereda"),
  municipio: buscar("#municipio"),
  altura_msnm: buscar("#altura_msnm"),
  hectareas_cafe: buscar("#hectareas_cafe"),
};

// ---------- Variedades ----------

function etiquetaVariedad(codigo, texto) {
  const casilla = crear("input", { atributos: { type: "checkbox", name: "variedades", value: codigo } });
  casilla.addEventListener("change", () => ocultar(errorVariedades));
  return crear(
    "label",
    { clase: "etiqueta" },
    casilla,
    icono("mas", "etiqueta__mas"),
    icono("chulo", "etiqueta__ok"),
    crear("span", { texto }),
  );
}

contenedorVariedades.append(
  ...Object.entries(ETIQUETAS_VARIEDAD).map(([codigo, texto]) => etiquetaVariedad(codigo, texto)),
);

function variedadesElegidas() {
  return [...contenedorVariedades.querySelectorAll("input:checked")].map((casilla) => casilla.value);
}

// ---------- Datos ----------

function leerHectareas(texto) {
  const limpio = texto.trim();
  return PATRON_HECTAREAS.test(limpio) ? Number(limpio.replace(",", ".")) : Number.NaN;
}

function leerDatos() {
  const altura = soloDigitos(campos.altura_msnm.value);
  return {
    nombre: campos.nombre.value.trim(),
    vereda: campos.vereda.value.trim(),
    municipio: campos.municipio.value,
    altura_msnm: altura ? Number.parseInt(altura, 10) : Number.NaN,
    hectareas_cafe: leerHectareas(campos.hectareas_cafe.value),
    variedades: variedadesElegidas(),
  };
}

function rellenar(finca) {
  campos.nombre.value = finca.nombre;
  campos.vereda.value = finca.vereda;
  campos.municipio.value = finca.municipio;
  campos.altura_msnm.value = formatearNumero(finca.altura_msnm);
  campos.hectareas_cafe.value = formatearNumero(finca.hectareas_cafe, 1, 2);
  for (const casilla of contenedorVariedades.querySelectorAll("input")) {
    casilla.checked = finca.variedades.includes(casilla.value);
  }
}

/** Validación rápida del navegador. */
function revisar(datos) {
  const errores = {};
  if (datos.nombre.length < 2) errores.nombre = "Escribe el nombre de la finca (mínimo 2 caracteres).";
  if (datos.vereda.length < 2) errores.vereda = "Escribe la vereda (mínimo 2 caracteres).";
  if (!datos.municipio) errores.municipio = "Elige el municipio.";
  if (!Number.isInteger(datos.altura_msnm) || datos.altura_msnm < 1200 || datos.altura_msnm > 2300) {
    errores.altura_msnm = "La altura debe estar entre 1.200 y 2.300 msnm.";
  }
  if (!Number.isFinite(datos.hectareas_cafe) || datos.hectareas_cafe < 0.1 || datos.hectareas_cafe > 50) {
    errores.hectareas_cafe = "Escribe de 0,1 a 50 hectáreas, con hasta 2 decimales.";
  }
  if (datos.variedades.length === 0) errores.variedades = "Elige al menos una variedad.";
  else if (datos.variedades.length > MAXIMO_VARIEDADES) errores.variedades = "Puedes elegir como máximo 5.";
  for (const [nombre, mensaje] of Object.entries(errores)) errorEnCampo(nombre, mensaje);
  return Object.keys(errores).length === 0;
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  limpiarErrores(formulario);
  ocultar(alertaForm);

  const datos = leerDatos();
  if (!revisar(datos)) {
    enfocarPrimerError(formulario);
    return;
  }

  botonGuardar.disabled = true;
  try {
    if (fincaId) await pedir("PUT", `/api/fincas/${encodeURIComponent(fincaId)}`, datos);
    else await pedir("POST", "/api/fincas", datos);
    irA("/fincas");
  } catch (error) {
    botonGuardar.disabled = false;
    if (error.estado === 401) return;
    mostrarErroresCampos(error.campos);
    mostrarAlerta(alertaForm, textoDeError(error));
    enfocarPrimerError(formulario);
  }
});

for (const campo of Object.values(campos)) {
  campo.addEventListener("input", () => {
    campo.removeAttribute("aria-invalid");
    const mensaje = document.getElementById(`error-${campo.id}`);
    if (mensaje) ocultar(mensaje);
  });
}

async function cargarFinca() {
  botonGuardar.disabled = true;
  try {
    const { finca } = await pedir("GET", `/api/fincas/${encodeURIComponent(fincaId)}`);
    rellenar(finca);
    botonGuardar.disabled = false;
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaForm, "No pudimos cargar la finca.", textoDeError(error));
  }
}

if (fincaId) cargarFinca();
