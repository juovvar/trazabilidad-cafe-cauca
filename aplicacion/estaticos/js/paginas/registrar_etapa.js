// «Registrar etapa» (capturas 12 a 18). Solo el productor dueño, en sus lotes en proceso.
// Cuatro pasos: Lote, Etapa, Datos y Confirmar. En «Datos» se elige si la etapa
// sigue en curso (datos parciales) o ya terminó (todos los datos y la fecha de fin).
// La validación de aquí es solo para avisar rápido; la que cuenta es la del backend.

import { irA, pedir } from "../api.js";
import { crearAsistente } from "../asistente.js";
import { buscar, crear, icono, mostrar, ocultar, ponerTexto } from "../dom.js";
import {
  DESCRIPCIONES_METODO_SECADO,
  DESCRIPCIONES_TIPO_HONEY,
  ETIQUETAS_ETAPA,
  ETIQUETAS_METODO_SECADO,
  ETIQUETAS_TANQUE,
  ETIQUETAS_TIPO_HONEY,
  diaColombia,
  formatearDia,
  formatearFecha,
  formatearNumero,
  formatearProceso,
  hoyColombia,
  leerDecimal,
} from "../formato.js";
import {
  enfocarPrimerError,
  errorEnCampo,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";
import { elegido as elegidoEn, elegir, opcion, ponerOpciones, tarjeta } from "../opciones.js";

const PASO_LOTE = 0;
const PASO_ETAPA = 1;
const PASO_DATOS = 2;
const PASO_CONFIRMAR = 3;
const ORDEN_ETAPAS = ["cosecha", "beneficio", "secado", "venta"];
const GUARDAR = "guardar";
const COMPLETAR = "completar";
const HUMEDAD_MINIMA = 10;
const HUMEDAD_MAXIMA = 12;

// Campos de cada formulario: [nombre, tipo]. Los grupos visibles salen de aquí.
const CAMPOS = {
  lavado: [
    ["horas_fermentacion", "entero"],
    ["tipo_tanque", "select"],
    ["numero_lavadas", "entero"],
    ["porcentaje_flotes", "decimal"],
    ["kg_pergamino_humedo", "decimal"],
  ],
  honey: [
    ["tipo_honey", "radio"],
    ["porcentaje_mucilago", "decimal"],
    ["kg_pergamino_humedo", "decimal"],
  ],
  natural: [
    ["dias_secado_cereza", "entero"],
    ["metodo_secado_cereza", "radio"],
  ],
  secado: [
    ["metodo", "radio"],
    ["dias", "entero"],
    ["humedad_final", "decimal"],
    ["kg_pergamino_seco", "decimal"],
  ],
};
const GRUPOS = { lavado: ["lavado", "humedo"], honey: ["honey", "humedo"], natural: ["natural"], secado: ["secado"] };
// kg de pergamino húmedo: opcional también al completar.
const OPCIONALES = new Set(["kg_pergamino_humedo"]);

// [rótulo, formato] de cada campo en el resumen de «Confirmar».
const kilos = (valor) => `${formatearNumero(valor, 0, 2)} kg`;
const porcentaje = (valor) => `${formatearNumero(valor, 0, 2)} %`;
const RESUMEN = {
  horas_fermentacion: ["Fermentación", (h) => `${h} h`],
  tipo_tanque: ["Tanque", (t) => ETIQUETAS_TANQUE[t] ?? t],
  numero_lavadas: ["Lavadas", String],
  porcentaje_flotes: ["Flotes retirados", porcentaje],
  tipo_honey: ["Tipo de honey", (t) => ETIQUETAS_TIPO_HONEY[t] ?? t],
  porcentaje_mucilago: ["Mucílago conservado", porcentaje],
  dias_secado_cereza: ["Días de secado en cereza", String],
  metodo_secado_cereza: ["Método", (m) => ETIQUETAS_METODO_SECADO[m] ?? m],
  kg_pergamino_humedo: ["Pergamino húmedo", kilos],
  metodo: ["Método", (m) => ETIQUETAS_METODO_SECADO[m] ?? m],
  dias: ["Días de secado", String],
  humedad_final: ["Humedad", porcentaje],
  kg_pergamino_seco: ["Pergamino seco", kilos],
};

const formulario = buscar("#form-etapa");
const asistente = crearAsistente(buscar("#asistente-etapa"));
const alertaForm = buscar("#alerta-form");
const botonCancelar = buscar("#boton-cancelar");
const botonAtras = buscar("#boton-atras");
const botonSiguiente = buscar("#boton-siguiente");
const pasoDatos = buscar("#paso-datos");
const fechaInicio = buscar("#fecha_inicio");
const fechaFin = buscar("#fecha_fin");

let lotes = [];
let lote = null; // detalle del lote elegido (GET /api/lotes/<id>)
let precargado = ""; // «lote:etapa» cuyos datos ya se pusieron en el formulario
let guardando = false;

const elegido = (nombre) => elegidoEn(formulario, nombre);
const etapaElegida = () => elegido("etapa");
const accionElegida = () => elegido("accion") || GUARDAR;
const formularioDe = (etapa) => (etapa === "beneficio" ? lote.proceso : "secado");

// ---------- Opciones fijas ----------

ponerOpciones(
  "#opciones-accion",
  [
    opcion("accion", GUARDAR, "Sigue en curso", "Guardas lo que llevas y la completas después"),
    opcion("accion", COMPLETAR, "Ya terminó", "Se piden todos los datos y la fecha de fin"),
  ],
);
elegir(formulario, "accion", GUARDAR);

ponerOpciones(
  "#opciones-metodo",
  ["marquesina", "patio", "secador_mecanico"].map((m) =>
    opcion("metodo", m, ETIQUETAS_METODO_SECADO[m], DESCRIPCIONES_METODO_SECADO[m]),
  ),
);
ponerOpciones(
  "#opciones-metodo_secado_cereza",
  ["camas_africanas", "marquesina", "patio"].map((m) =>
    opcion("metodo_secado_cereza", m, ETIQUETAS_METODO_SECADO[m], DESCRIPCIONES_METODO_SECADO[m]),
  ),
);

/** Tarjeta en columna del tipo de honey: nivel de mucílago, nombre, descripción y radio abajo. */
function opcionHoney(tipo, nombreIcono) {
  const entrada = crear("input", { atributos: { type: "radio", name: "tipo_honey", value: tipo } });
  entrada.addEventListener("change", () => ocultar(buscar("#error-tipo_honey")));
  return crear(
    "label",
    { clase: "opcion opcion--columna" },
    icono(nombreIcono, "nivel"),
    crear(
      "span",
      { clase: "opcion__texto" },
      crear("span", { clase: "opcion__titulo", texto: ETIQUETAS_TIPO_HONEY[tipo] }),
      crear("span", { clase: "opcion__det", texto: DESCRIPCIONES_TIPO_HONEY[tipo] }),
    ),
    crear("span", { clase: "opcion__pie" }, entrada, icono("chulo", "icono opcion__ok")),
  );
}
ponerOpciones("#opciones-tipo_honey", [
  opcionHoney("amarillo", "honey-amarillo"),
  opcionHoney("rojo", "honey-rojo"),
  opcionHoney("negro", "honey-negro"),
]);

// ---------- Paso 1: lote ----------

function lineaEtapa(actual) {
  const prefijo = actual.estado === "en_curso" ? "En curso: " : "Sigue: ";
  return crear("span", {}, prefijo, crear("strong", { texto: ETIQUETAS_ETAPA[actual.etapa] ?? actual.etapa }));
}

function tarjetaLote(fila) {
  return tarjeta({
    nombre: "lote_id",
    valor: fila._id,
    titulo: fila.codigo,
    mono: true,
    lineas: [`${fila.finca} · ${formatearProceso(fila.proceso, fila.tipo_honey)}`, lineaEtapa(fila.etapa_actual)],
    nombreIcono: fila.etapa_actual.estado === "en_curso" ? "nodo-curso" : "nodo-pendiente",
  });
}

async function cargarLotes() {
  mostrar(buscar("#cargando-lotes"));
  try {
    const datos = await pedir("GET", "/api/lotes?estado=en_proceso");
    // Los lotes en proceso son los que tienen beneficio o secado por registrar.
    lotes = datos.lotes;
    ocultar(buscar("#cargando-lotes"));
    if (lotes.length === 0) {
      mostrar(buscar("#sin-lotes"));
      ocultar(buscar("#lote_id"));
      botonSiguiente.disabled = true;
      return;
    }
    ponerOpciones("#opciones-lote", lotes.map(tarjetaLote));
    if (lotes.length === 1) elegir(formulario, "lote_id", lotes[0]._id);
    mostrar(buscar("#lote_id"));
    botonSiguiente.disabled = false;
  } catch (error) {
    if (error.estado === 401) return;
    ocultar(buscar("#cargando-lotes"));
    mostrarAlerta(alertaForm, "No pudimos cargar tus lotes.", textoDeError(error));
  }
}

async function cargarLote(loteId) {
  const datos = await pedir("GET", `/api/lotes/${encodeURIComponent(loteId)}`);
  return datos.lote;
}

// ---------- Paso 2: etapa ----------

function textoContexto(extra) {
  const partes = [lote.origen.finca, extra].filter(Boolean).join(" · ");
  return [crear("span", { clase: "mono", texto: lote.codigo }), ` · ${partes}`];
}

function ponerContexto(extra) {
  for (const elemento of formulario.querySelectorAll("[data-contexto]")) {
    elemento.replaceChildren(...textoContexto(extra));
  }
}

/** Detalle de cada etapa en el paso 2 (captura 14). */
function detalleEtapa(nombre, etapa, registrable) {
  if (etapa?.estado === "completada") return `Completada · ${formatearFecha(etapa.fecha_fin)}`;
  if (etapa?.estado === "en_curso") return `En curso desde ${formatearFecha(etapa.fecha_inicio)} · la continúas`;
  if (registrable) return "Pendiente · es la que sigue";
  if (nombre === "secado") return "Pendiente · primero el beneficio";
  if (nombre === "venta") return "Pendiente · primero la cata";
  return "Pendiente";
}

function nodoEtapa(estado) {
  if (estado === "completada") return "nodo-cumple";
  if (estado === "en_curso") return "nodo-curso";
  return "nodo-pendiente";
}

function pintarEtapas() {
  ponerContexto(formatearProceso(lote.proceso, lote.etapas.beneficio?.tipo_honey));
  ponerOpciones(
    "#opciones-etapa",
    ORDEN_ETAPAS.map((nombre) => {
      const etapa = lote.etapas[nombre];
      const registrable = nombre === lote.etapa_registrable;
      return tarjeta({
        nombre: "etapa",
        valor: nombre,
        titulo: ETIQUETAS_ETAPA[nombre],
        lineas: [detalleEtapa(nombre, etapa, registrable)],
        nombreIcono: nodoEtapa(etapa?.estado),
        inactiva: !registrable,
      });
    }),
  );
  elegir(formulario, "etapa", lote.etapa_registrable ?? "");
}

// ---------- Paso 3: datos ----------

/** «AAAA-MM-DD» del fin de la etapa anterior (el mínimo de la fecha de inicio). */
function finAnterior(etapa) {
  const anterior = lote.etapas[etapa === "beneficio" ? "cosecha" : "beneficio"];
  return diaColombia(anterior?.fecha_fin);
}

function valorParaCampo(valor) {
  // Sin separador de miles: leerDecimal lo leería como decimales.
  return typeof valor === "number" ? String(valor).replace(".", ",") : String(valor ?? "");
}

function limpiarCampos() {
  for (const lista of Object.values(CAMPOS)) {
    for (const [nombre, tipo] of lista) {
      if (tipo === "radio") elegir(formulario, nombre, "");
      else buscar(`#${nombre}`).value = "";
    }
  }
  fechaFin.value = "";
  elegir(formulario, "accion", GUARDAR);
}

/** Pone en el formulario lo que ya tiene la etapa en curso; si no hay nada, sugiere la fecha de inicio. */
function precargar(etapa) {
  const clave = `${lote._id}:${etapa}`;
  if (precargado === clave) return;
  precargado = clave;
  limpiarCampos();
  const guardada = lote.etapas[etapa];
  fechaInicio.value = guardada ? diaColombia(guardada.fecha_inicio) : finAnterior(etapa);
  if (!guardada) return;
  for (const [nombre, tipo] of CAMPOS[formularioDe(etapa)]) {
    if (guardada[nombre] === undefined) continue;
    if (tipo === "radio") elegir(formulario, nombre, guardada[nombre]);
    else buscar(`#${nombre}`).value = valorParaCampo(guardada[nombre]);
  }
}

function actualizarFechaFin() {
  const completar = accionElegida() === COMPLETAR;
  buscar("#campo-fecha-fin").hidden = !completar;
  if (!completar) fechaFin.value = "";
}

function prepararDatos() {
  const etapa = etapaElegida();
  const cual = formularioDe(etapa);
  const nombreEtapa = etapa === "beneficio" ? "beneficio" : "secado";
  pasoDatos.dataset.nombre = `Datos de ${nombreEtapa}`;
  ponerContexto(ETIQUETAS_ETAPA[etapa]);

  const esBeneficio = etapa === "beneficio";
  buscar("#proceso-fijo").hidden = !esBeneficio;
  ponerTexto(buscar("#proceso-fijo-nombre"), formatearProceso(lote.proceso, lote.etapas.beneficio?.tipo_honey));
  const titulo = esBeneficio
    ? `Datos del beneficio ${formatearProceso(lote.proceso).toLowerCase()}`
    : "Datos del secado";
  ponerTexto(buscar("#titulo-paso-datos"), titulo);

  const visibles = new Set(GRUPOS[cual]);
  for (const grupo of formulario.querySelectorAll("[data-grupo]")) grupo.hidden = !visibles.has(grupo.dataset.grupo);

  precargar(etapa);
  const minimo = finAnterior(etapa);
  const hoy = hoyColombia();
  fechaInicio.min = minimo;
  fechaInicio.max = hoy;
  fechaFin.max = hoy;
  const anterior = etapa === "beneficio" ? "la cosecha" : "el beneficio";
  ponerTexto(buscar("#ayuda-fecha-inicio"), minimo ? `Desde el fin de ${anterior}: ${formatearDia(minimo)}.` : "");
  actualizarFechaFin();
}

/** Lee un campo según su tipo. Devuelve undefined si está vacío y NaN si no se entiende. */
function leerCampo(nombre, tipo) {
  if (tipo === "radio") return elegido(nombre) || undefined;
  const texto = buscar(`#${nombre}`).value.trim();
  if (!texto) return undefined;
  if (tipo === "select") return texto;
  if (tipo === "entero") return /^\d{1,3}$/.test(texto) ? Number(texto) : Number.NaN;
  return leerDecimal(texto);
}

function leerDatos() {
  const etapa = etapaElegida();
  const accion = accionElegida();
  const datos = { accion, fecha_inicio: fechaInicio.value };
  if (accion === COMPLETAR && fechaFin.value) datos.fecha_fin = fechaFin.value;
  for (const [nombre, tipo] of CAMPOS[formularioDe(etapa)]) {
    const valor = leerCampo(nombre, tipo);
    // Un número ilegible viaja como null: la API lo trata como vacío y el paso ya lo marcó.
    if (valor !== undefined) datos[nombre] = Number.isNaN(valor) ? null : valor;
  }
  return datos;
}

function erroresDeDatos() {
  const errores = {};
  const etapa = etapaElegida();
  const completar = accionElegida() === COMPLETAR;
  const hoy = hoyColombia();
  const minimo = finAnterior(etapa);
  const inicio = fechaInicio.value;
  if (!inicio) errores.fecha_inicio = "Escribe la fecha en que empezó la etapa.";
  else if (inicio > hoy) errores.fecha_inicio = "La fecha no puede ser futura.";
  else if (minimo && inicio < minimo) errores.fecha_inicio = `Debe ser igual o posterior a ${formatearDia(minimo)}.`;
  if (completar) {
    const fin = fechaFin.value;
    if (!fin) errores.fecha_fin = "Escribe la fecha en que terminó la etapa.";
    else if (fin > hoy) errores.fecha_fin = "La fecha no puede ser futura.";
    else if (inicio && fin < inicio) errores.fecha_fin = "Debe ser igual o posterior a la fecha de inicio.";
  }
  for (const [nombre, tipo] of CAMPOS[formularioDe(etapa)]) {
    const valor = leerCampo(nombre, tipo);
    if (Number.isNaN(valor)) {
      errores[nombre] = tipo === "entero" ? "Escribe un número entero." : "Escribe un número con hasta 2 decimales.";
    } else if (valor === undefined && completar && !OPCIONALES.has(nombre)) {
      errores[nombre] = "Este campo es obligatorio para completar la etapa.";
    }
  }
  const humedad = leerCampo("humedad_final", "decimal");
  if (etapa === "secado" && completar && Number.isFinite(humedad) && (humedad < HUMEDAD_MINIMA || humedad > HUMEDAD_MAXIMA)) {
    errores.humedad_final = `Para completar el secado, la humedad debe estar entre ${HUMEDAD_MINIMA} y ${HUMEDAD_MAXIMA} %.`;
  }
  return errores;
}

// ---------- Paso 4: confirmar ----------

function dato(rotulo, valor, mono = false) {
  return crear("div", {}, crear("dt", { texto: rotulo }), crear("dd", { clase: mono ? "mono" : undefined, texto: valor }));
}

function prepararConfirmacion() {
  const etapa = etapaElegida();
  const datos = leerDatos();
  const completar = datos.accion === COMPLETAR;
  ponerTexto(buscar("#confirmar-codigo"), `${lote.codigo} · ${ETIQUETAS_ETAPA[etapa]}`);
  ponerTexto(buscar("#confirmar-lugar"), `${lote.origen.finca} · vereda ${lote.origen.vereda}, ${lote.origen.municipio}`);
  const fechas = completar && datos.fecha_fin !== datos.fecha_inicio
    ? `${formatearDia(datos.fecha_inicio)} al ${formatearDia(datos.fecha_fin)}`
    : formatearDia(datos.fecha_inicio);
  const filas = [
    dato("Proceso", formatearProceso(lote.proceso, datos.tipo_honey ?? lote.etapas.beneficio?.tipo_honey)),
    dato("Queda", completar ? "Completada" : "En curso"),
    dato(completar ? "Fechas" : "Desde", fechas, true),
  ];
  for (const [nombre] of CAMPOS[formularioDe(etapa)]) {
    if (datos[nombre] === undefined || datos[nombre] === null) continue;
    const [rotulo, formato] = RESUMEN[nombre];
    filas.push(dato(rotulo, formato(datos[nombre]), typeof datos[nombre] === "number"));
  }
  buscar("#resumen-etapa").replaceChildren(...filas);
  buscar("#aviso-completar").hidden = !completar;
}

// ---------- Navegación ----------

function actualizarBotones() {
  const paso = asistente.actual;
  botonCancelar.hidden = paso !== PASO_LOTE;
  botonAtras.hidden = paso === PASO_LOTE;
  const ultimo = paso === PASO_CONFIRMAR;
  const texto = accionElegida() === COMPLETAR ? "Completar etapa" : "Guardar en curso";
  ponerTexto(buscar("[data-texto]", botonSiguiente), ultimo ? texto : "Siguiente");
  buscar("[data-icono-siguiente]", botonSiguiente).hidden = ultimo;
  buscar("[data-icono-guardar]", botonSiguiente).hidden = !ultimo;
}

function irAPaso(paso, opciones) {
  ocultar(alertaForm);
  if (paso === PASO_ETAPA) pintarEtapas();
  if (paso === PASO_DATOS) prepararDatos();
  if (paso === PASO_CONFIRMAR) prepararConfirmacion();
  asistente.ir(paso, opciones);
  actualizarBotones();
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

/** Paso 1 → 2: trae el detalle del lote elegido. */
async function elegirLote(loteId) {
  botonSiguiente.disabled = true;
  try {
    lote = await cargarLote(loteId);
  } catch (error) {
    botonSiguiente.disabled = false;
    if (error.estado === 401) return false;
    mostrarAlerta(alertaForm, "No pudimos cargar el lote.", textoDeError(error));
    if (error.estado === 404) cargarLotes();
    return false;
  }
  botonSiguiente.disabled = false;
  if (!lote.etapa_registrable) {
    mostrarAlerta(alertaForm, `El lote ${lote.codigo} ya no tiene etapas por registrar.`, "Elige otro lote.");
    cargarLotes();
    return false;
  }
  return true;
}

async function guardar() {
  guardando = true;
  botonSiguiente.disabled = true;
  const etapa = etapaElegida();
  try {
    await pedir("PUT", `/api/lotes/${encodeURIComponent(lote._id)}/etapas/${etapa}`, leerDatos());
    irA(`/lotes/${encodeURIComponent(lote._id)}`);
  } catch (error) {
    guardando = false;
    botonSiguiente.disabled = false;
    if (error.estado === 401) return;
    if (mostrarErroresCampos(error.campos) > 0) {
      // Lleva al paso que tenga el primer campo con error.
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
    if (error.estado === 409 || error.estado === 404) {
      // El lote cambió (otra pestaña, otra persona) o ya no está: se vuelve a empezar.
      precargado = "";
      lote = null;
      irAPaso(PASO_LOTE, { enfocar: false });
      cargarLotes();
    }
    mostrarAlerta(alertaForm, "No se pudo guardar la etapa.", textoDeError(error));
  }
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  if (guardando) return;
  limpiarErrores(formulario);
  ocultar(alertaForm);
  const paso = asistente.actual;
  if (paso === PASO_LOTE) {
    const loteId = elegido("lote_id");
    if (!loteId) {
      avisarErrores({ lote_id: "Elige el lote." });
      return;
    }
    if (await elegirLote(loteId)) irAPaso(PASO_ETAPA);
    return;
  }
  if (paso === PASO_ETAPA) {
    if (!etapaElegida()) {
      avisarErrores({ etapa: "Elige la etapa." });
      return;
    }
    irAPaso(PASO_DATOS);
    return;
  }
  if (paso === PASO_DATOS) {
    const errores = erroresDeDatos();
    if (Object.keys(errores).length > 0) {
      avisarErrores(errores);
      return;
    }
    irAPaso(PASO_CONFIRMAR);
    return;
  }
  guardar();
});

botonAtras.addEventListener("click", () => irAPaso(asistente.actual - 1));
buscar("#boton-cambiar").addEventListener("click", () => irAPaso(PASO_DATOS));
for (const entrada of formulario.querySelectorAll('input[name="accion"]')) {
  entrada.addEventListener("change", actualizarFechaFin);
}
for (const campo of formulario.querySelectorAll(".input, .select")) {
  campo.addEventListener("input", () => {
    campo.removeAttribute("aria-invalid");
    const error = document.getElementById(`error-${campo.id}`);
    if (error) ocultar(error);
  });
}

// ---------- Inicio ----------

async function iniciar() {
  irAPaso(PASO_LOTE, { enfocar: false });
  await cargarLotes();
  // Desde el detalle del lote: ?lote=<id> llega con el lote ya elegido.
  const pedido = new URLSearchParams(window.location.search).get("lote");
  if (!pedido || lotes.length === 0) return;
  if (!lotes.some((fila) => fila._id === pedido)) {
    mostrarAlerta(alertaForm, "Ese lote no tiene etapas por registrar.", "Elige uno de la lista.");
    return;
  }
  elegir(formulario, "lote_id", pedido);
  if (await elegirLote(pedido)) irAPaso(PASO_ETAPA, { enfocar: false });
}

iniciar();
