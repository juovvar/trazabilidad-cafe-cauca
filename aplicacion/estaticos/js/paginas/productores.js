// Pantalla «Productores» (captura 40). Solo el administrador.
// La cédula completa nunca llega al navegador: la API envía sus últimos 4 dígitos.
// Si el productor ya tiene fincas o lotes (cedula_editable: false), la cédula queda
// bloqueada en el formulario; la API también lo impide (409).

import { pedir } from "../api.js";
import { buscar, crear, icono, mostrar, ocultar, ponerTexto } from "../dom.js";
import { confirmar } from "../dialogos.js";
import { contar, formatearTelefono, soloDigitos } from "../formato.js";
import {
  enfocarPrimerError,
  errorEnCampo,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";

const ESPERA_FILTRO_MS = 300;
const PATRON_DOCUMENTO = /^\d{6,10}$/;
const PATRON_TELEFONO = /^3\d{9}$/;

const cuenta = buscar("#cuenta");
const cuerpoTabla = buscar("#tabla-productores tbody");
const estadoLista = buscar("#estado-lista");
const avisoLista = buscar("#aviso-lista");
const alertaLista = buscar("#alerta-lista");

const filtroTexto = buscar("#filtro-q");
const filtroMunicipio = buscar("#filtro-municipio");
const filtroEstado = buscar("#filtro-estado");

const formulario = buscar("#form-productor");
const tituloForm = buscar("#titulo-form");
const alertaForm = buscar("#alerta-form");
const botonGuardar = buscar("#boton-guardar");
const botonCancelar = buscar("#boton-cancelar");
const ayudaDocumento = buscar("#ayuda-documento");
const campos = {
  nombre: buscar("#nombre"),
  documento: buscar("#documento"),
  municipio: buscar("#municipio"),
  telefono: buscar("#telefono"),
};

let editando = null;
let cedulaBloqueada = false;
let ultimaPeticion = 0;
let temporizadorFiltro = null;

// ---------- Lista ----------

function hayFiltros() {
  return Boolean(filtroTexto.value.trim() || filtroMunicipio.value || filtroEstado.value);
}

function parametrosDeFiltro() {
  const parametros = new URLSearchParams();
  const texto = filtroTexto.value.trim();
  // Una cédula escrita con espacios o puntos se busca solo con sus dígitos.
  if (texto) parametros.set("q", /^[\d\s.]+$/.test(texto) ? soloDigitos(texto) : texto);
  if (filtroMunicipio.value) parametros.set("municipio", filtroMunicipio.value);
  if (filtroEstado.value) parametros.set("estado", filtroEstado.value);
  return parametros;
}

function insigniaEstado(activo) {
  return activo
    ? crear("span", { clase: "insignia insignia--solida" }, icono("chulo"), crear("span", { texto: "Activo" }))
    : crear("span", { clase: "insignia insignia--pendiente" }, icono("prohibido"), crear("span", { texto: "Inactivo" }));
}

function botonTexto(texto, alHacerClic) {
  const boton = crear("button", { clase: "btn btn--texto", texto, atributos: { type: "button" } });
  boton.addEventListener("click", alHacerClic);
  return boton;
}

function botonesDe(productor) {
  if (productor.cuenta_demo) {
    // Productor de la demo: la API responde 403 a editar y desactivar. Activarlo sí se puede.
    const botones = [crear("span", { clase: "peq sec", texto: "Demostración: no se modifica aquí" })];
    if (!productor.activo) botones.push(botonTexto("Activar", () => cambiarEstado(productor)));
    return botones;
  }
  return [
    botonTexto("Editar", () => empezarEdicion(productor)),
    botonTexto(productor.activo ? "Desactivar" : "Activar", () => cambiarEstado(productor)),
  ];
}

function fila(productor) {
  const acciones = crear("div", { clase: "fila fila--acciones" }, ...botonesDe(productor));
  return crear(
    "tr",
    {},
    crear("td", {}, crear("strong", { texto: productor.nombre })),
    crear("td", { clase: "mono", texto: `CC •••• ${productor.documento_final}`, atributos: { "data-etiqueta": "Documento" } }),
    crear("td", { texto: productor.municipio, atributos: { "data-etiqueta": "Municipio" } }),
    crear("td", { clase: "mono", texto: formatearTelefono(productor.telefono), atributos: { "data-etiqueta": "Teléfono" } }),
    crear("td", { clase: "num", texto: productor.fincas, atributos: { "data-etiqueta": "Fincas" } }),
    crear("td", { clase: "num", texto: productor.lotes_activos, atributos: { "data-etiqueta": "Lotes activos" } }),
    crear("td", { atributos: { "data-etiqueta": "Estado" } }, insigniaEstado(productor.activo)),
    crear("td", { clase: "acciones" }, acciones),
  );
}

function pintar(datos) {
  ponerTexto(
    cuenta,
    `${contar(datos.total, "productor", "productores")} · ${contar(datos.activos, "activo", "activos")}`,
  );
  cuerpoTabla.replaceChildren(...datos.productores.map(fila));
  if (datos.productores.length === 0) {
    ponerTexto(
      estadoLista,
      hayFiltros()
        ? "No hay productores con esos filtros."
        : "Todavía no hay productores. Registra el primero con el formulario.",
    );
    mostrar(estadoLista);
  } else {
    ocultar(estadoLista);
  }
}

async function cargar() {
  const numero = ++ultimaPeticion;
  try {
    const datos = await pedir("GET", `/api/productores?${parametrosDeFiltro()}`);
    if (numero !== ultimaPeticion) return; // Llegó una respuesta más nueva.
    ocultar(alertaLista);
    pintar(datos);
  } catch (error) {
    if (numero !== ultimaPeticion || error.estado === 401) return;
    mostrarAlerta(alertaLista, "No pudimos cargar los productores.", textoDeError(error));
  }
}

function avisar(texto) {
  ocultar(alertaLista);
  mostrarAlerta(avisoLista, texto);
}

// ---------- Formulario ----------

function terminarEdicion() {
  editando = null;
  bloquearCedula(false);
  formulario.reset();
  limpiarErrores(formulario);
  ocultar(alertaForm);
  ponerTexto(tituloForm, "Nuevo productor");
  ponerTexto(buscar("[data-texto]", botonGuardar), "Guardar productor");
  ocultar(botonCancelar);
  ocultar(ayudaDocumento);
}

function bloquearCedula(bloquear) {
  cedulaBloqueada = bloquear;
  campos.documento.readOnly = bloquear;
  if (bloquear) campos.documento.setAttribute("aria-readonly", "true");
  else campos.documento.removeAttribute("aria-readonly");
}

function empezarEdicion(productor) {
  terminarEdicion();
  editando = productor;
  campos.nombre.value = productor.nombre;
  campos.municipio.value = productor.municipio;
  campos.telefono.value = formatearTelefono(productor.telefono);
  ponerTexto(tituloForm, "Editar productor");
  ponerTexto(buscar("[data-texto]", botonGuardar), "Guardar cambios");
  if (productor.cedula_editable) {
    campos.documento.value = "";
    ponerTexto(
      ayudaDocumento,
      `Actual: CC •••• ${productor.documento_final}. Escribe una cédula solo si quieres corregirla.`,
    );
  } else {
    bloquearCedula(true);
    campos.documento.value = `CC •••• ${productor.documento_final}`;
    ponerTexto(
      ayudaDocumento,
      "No se puede cambiar porque ya tiene fincas o lotes. Si está mal, la cooperativa la corrige " +
        "directamente en la base de datos.",
    );
  }
  mostrar(ayudaDocumento);
  mostrar(botonCancelar);
  tituloForm.scrollIntoView({ block: "nearest" });
  campos.nombre.focus();
}

/** Validación rápida del navegador. La que cuenta es la del backend. */
function revisar(datos, documentoEscrito) {
  const errores = {};
  if (datos.nombre.length < 3) errores.nombre = "Escribe el nombre completo (mínimo 3 caracteres).";
  if (documentoEscrito && !/^[\d\s.]+$/.test(documentoEscrito)) {
    errores.documento = "Escribe solo números.";
  } else if ("documento" in datos && !PATRON_DOCUMENTO.test(datos.documento)) {
    errores.documento = "La cédula debe tener de 6 a 10 dígitos.";
  }
  if (!datos.municipio) errores.municipio = "Elige el municipio.";
  if (!PATRON_TELEFONO.test(datos.telefono)) errores.telefono = "El celular debe tener 10 dígitos y empezar por 3.";
  for (const [nombre, mensaje] of Object.entries(errores)) errorEnCampo(nombre, mensaje);
  return Object.keys(errores).length === 0;
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  limpiarErrores(formulario);
  ocultar(alertaForm);

  const documentoEscrito = cedulaBloqueada ? "" : campos.documento.value.trim();
  const datos = {
    nombre: campos.nombre.value.trim(),
    municipio: campos.municipio.value,
    telefono: soloDigitos(campos.telefono.value),
  };
  // Al editar, la cédula vacía (o bloqueada) significa «conservar la actual».
  if (!editando || documentoEscrito) datos.documento = soloDigitos(documentoEscrito);

  if (!revisar(datos, documentoEscrito)) {
    enfocarPrimerError(formulario);
    return;
  }

  botonGuardar.disabled = true;
  try {
    if (editando) {
      await pedir("PUT", `/api/productores/${editando._id}`, datos);
      avisar(`Se guardaron los cambios de ${datos.nombre}.`);
    } else {
      await pedir("POST", "/api/productores", datos);
      avisar(`${datos.nombre} quedó registrado.`);
    }
    terminarEdicion();
    await cargar();
  } catch (error) {
    if (error.estado === 401) return;
    mostrarErroresCampos(error.campos);
    mostrarAlerta(alertaForm, textoDeError(error));
    enfocarPrimerError(formulario);
  } finally {
    botonGuardar.disabled = false;
  }
});

botonCancelar.addEventListener("click", terminarEdicion);

// ---------- Activar y desactivar ----------

async function cambiarEstado(productor) {
  const desactivar = productor.activo;
  const aceptado = await confirmar(
    desactivar
      ? {
        titulo: `¿Desactivar a ${productor.nombre}?`,
        texto: "Sus fincas y lotes se conservan. Si tiene cuenta, también se desactiva y se cierran sus " +
          "sesiones. Puedes volver a activarlo cuando quieras.",
        textoBoton: "Sí, desactivar",
      }
      : {
        titulo: `¿Activar a ${productor.nombre}?`,
        texto: "Si tiene cuenta, también se activa y podrá volver a iniciar sesión.",
        textoBoton: "Sí, activar",
        iconoNombre: "chulo",
        peligro: false,
      },
  );
  if (!aceptado) return;

  try {
    await pedir("POST", `/api/productores/${productor._id}/${desactivar ? "desactivar" : "activar"}`);
    if (editando?._id === productor._id) terminarEdicion();
    avisar(`${productor.nombre} quedó ${desactivar ? "inactivo" : "activo"}.`);
    await cargar();
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaLista, "No se pudo cambiar el estado.", textoDeError(error));
  }
}

// ---------- Filtros ----------

filtroTexto.addEventListener("input", () => {
  clearTimeout(temporizadorFiltro);
  temporizadorFiltro = setTimeout(cargar, ESPERA_FILTRO_MS);
});
filtroMunicipio.addEventListener("change", cargar);
filtroEstado.addEventListener("change", cargar);
buscar("#form-filtros").addEventListener("submit", (evento) => {
  evento.preventDefault();
  clearTimeout(temporizadorFiltro);
  cargar();
});

for (const campo of Object.values(campos)) {
  campo.addEventListener("input", () => {
    campo.removeAttribute("aria-invalid");
    const mensaje = document.getElementById(`error-${campo.id}`);
    if (mensaje) ocultar(mensaje);
  });
}

cargar();
