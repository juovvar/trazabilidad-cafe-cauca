// Pantalla «Lotes» / «Mis lotes» (capturas 26 a 29).
// Productor: solo sus lotes, con filtro por finca. Administrador: todos, con su
// productor y filtro por municipio, solo en lectura. La API aplica estos permisos;
// la pantalla solo los refleja.

import { pedir } from "../api.js";
import { buscar, crear, icono, mostrar, ocultar, ponerTexto } from "../dom.js";
import {
  contar,
  ETIQUETAS_ESTADO_ETAPA,
  ETIQUETAS_ETAPA,
  formatearFecha,
  formatearProceso,
} from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

const ESPERA_BUSQUEDA_MS = 300;

const pagina = buscar("#pagina-lotes");
const esAdministrador = pagina.dataset.rol === "administrador";

const formulario = buscar("#form-filtros");
const cuenta = buscar("#cuenta");
const cuerpoTabla = buscar("#tabla-lotes tbody");
const cajaTabla = buscar("#caja-tabla");
const alertaLista = buscar("#alerta-lista");
const vacio = buscar("#estado-vacio");
const chips = buscar("#chips");
const listaChips = buscar("#lista-chips");
const vacioRegistrar = esAdministrador ? null : buscar("#vacio-registrar");

// Filtros de la pantalla: [nombre del parámetro, select o input, rótulo del chip].
const filtros = [
  ["q", buscar("#filtro-q"), "Búsqueda"],
  esAdministrador ? ["municipio", buscar("#filtro-municipio"), "Municipio"] : ["finca_id", buscar("#filtro-finca"), "Finca"],
  ["proceso", buscar("#filtro-proceso"), "Proceso"],
  ["estado", buscar("#filtro-estado"), "Estado"],
];

let ultimaPeticion = 0;
let temporizador = null;

// ---------- Filtros ----------

function activos() {
  return filtros.filter(([, campo]) => campo.value.trim() !== "");
}

function textoDelValor(campo) {
  if (campo.tagName === "SELECT") return campo.selectedOptions[0]?.textContent ?? campo.value;
  return campo.value.trim();
}

function pintarChips() {
  const lista = activos();
  listaChips.replaceChildren(
    ...lista.map(([, campo, rotulo]) => {
      const quitar = crear(
        "button",
        { clase: "chip__quitar", atributos: { type: "button", "aria-label": `Quitar el filtro ${rotulo}` } },
        icono("cerrar", "icono icono--sm"),
      );
      quitar.addEventListener("click", () => {
        campo.value = "";
        cargar();
      });
      return crear("span", { clase: "chip" }, crear("span", { texto: `${rotulo}: ${textoDelValor(campo)}` }), quitar);
    }),
  );
  chips.hidden = lista.length === 0;
}

function quitarFiltros() {
  for (const [, campo] of filtros) campo.value = "";
  cargar();
}

/** Deja los filtros en la dirección, para que recargar la página los conserve. */
function guardarEnLaDireccion(parametros) {
  const texto = parametros.toString();
  window.history.replaceState(null, "", texto ? `?${texto}` : window.location.pathname);
}

// ---------- Tabla ----------

function celda(etiqueta, ...hijos) {
  return crear("td", { atributos: { "data-etiqueta": etiqueta } }, ...hijos);
}

function insigniaEtapa(actual) {
  const texto = `${ETIQUETAS_ETAPA[actual.etapa]} · ${ETIQUETAS_ESTADO_ETAPA[actual.estado]}`;
  if (actual.estado === "en_curso") {
    return crear("span", { clase: "insignia insignia--curso" }, icono("nodo-curso"), crear("span", { texto }));
  }
  if (actual.estado === "pendiente") {
    return crear("span", { clase: "insignia insignia--pendiente" }, icono("nodo-pendiente"), crear("span", { texto }));
  }
  return crear("span", { clase: "insignia" }, icono("chulo"), crear("span", { texto }));
}

function fila(lote) {
  const enlace = crear("a", {
    clase: "codigo",
    texto: lote.codigo,
    atributos: { href: `/lotes/${encodeURIComponent(lote._id)}` },
  });
  const celdas = [
    crear("td", {}, enlace),
    celda("Finca", crear("span", { clase: "persona" }, crear("strong", { texto: lote.finca }), crear("span", { texto: lote.municipio }))),
  ];
  if (esAdministrador) celdas.push(celda("Productor", lote.productor));
  celdas.push(
    celda("Proceso", formatearProceso(lote.proceso, lote.tipo_honey)),
    celda("Etapa actual", insigniaEtapa(lote.etapa_actual)),
  );
  const fecha = celda("Última actividad", formatearFecha(lote.actualizado_en));
  fecha.className = "num";
  celdas.push(fecha);
  return crear("tr", {}, ...celdas);
}

function mostrarVacio(datos) {
  const conFiltros = activos().length > 0;
  buscar("#vacio-icono-lotes").hidden = conFiltros;
  buscar("#vacio-icono-buscar").hidden = !conFiltros;
  buscar("#vacio-quitar").hidden = !conFiltros;
  if (vacioRegistrar) vacioRegistrar.hidden = conFiltros || datos.total_general > 0;

  if (conFiltros) {
    ponerTexto(buscar("#vacio-titulo"), "Ningún lote coincide con estos filtros");
    ponerTexto(buscar("#vacio-texto"), "Prueba con otros filtros o quítalos para ver todos los lotes.");
  } else if (esAdministrador) {
    ponerTexto(buscar("#vacio-titulo"), "Todavía no hay lotes");
    ponerTexto(buscar("#vacio-texto"), "Cada productor registra sus lotes desde su cuenta.");
  } else {
    ponerTexto(buscar("#vacio-titulo"), "Aún no tienes lotes registrados");
    ponerTexto(buscar("#vacio-texto"), "Registra tu primer lote cuando recojas la cosecha. Toma unos tres minutos.");
  }
  ocultar(cajaTabla);
  mostrar(vacio);
}

function pintar(datos) {
  const total = contar(datos.total_general, "lote", "lotes");
  ponerTexto(
    cuenta,
    activos().length > 0 ? `${contar(datos.total, "lote", "lotes")} con estos filtros · ${datos.total_general} en total` : total,
  );
  cuerpoTabla.replaceChildren(...datos.lotes.map(fila));
  if (datos.lotes.length === 0) {
    mostrarVacio(datos);
  } else {
    ocultar(vacio);
    mostrar(cajaTabla);
  }
}

async function cargar() {
  const numero = ++ultimaPeticion;
  const parametros = new URLSearchParams();
  for (const [nombre, campo] of activos()) parametros.set(nombre, campo.value.trim());
  guardarEnLaDireccion(parametros);
  pintarChips();
  try {
    const datos = await pedir("GET", `/api/lotes?${parametros}`);
    if (numero !== ultimaPeticion) return; // Llegó una respuesta más nueva.
    ocultar(alertaLista);
    pintar(datos);
  } catch (error) {
    if (numero !== ultimaPeticion || error.estado === 401) return;
    mostrarAlerta(alertaLista, "No pudimos cargar los lotes.", textoDeError(error));
  }
}

/** Fincas del productor para el filtro (la misma lista de «Mis fincas»). */
async function cargarFincas(elegida) {
  const selector = buscar("#filtro-finca");
  try {
    const datos = await pedir("GET", "/api/fincas");
    selector.append(
      ...datos.fincas.map((finca) => crear("option", { texto: finca.nombre, atributos: { value: finca._id } })),
    );
    selector.value = elegida;
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaLista, "No pudimos cargar la lista de fincas.", textoDeError(error));
  }
}

// ---------- Eventos ----------

formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  clearTimeout(temporizador);
  cargar();
});
for (const [nombre, campo] of filtros) {
  if (nombre === "q") {
    campo.addEventListener("input", () => {
      clearTimeout(temporizador);
      temporizador = setTimeout(cargar, ESPERA_BUSQUEDA_MS);
    });
  } else {
    campo.addEventListener("change", cargar);
  }
}
buscar("#quitar-todos").addEventListener("click", quitarFiltros);
buscar("#vacio-quitar").addEventListener("click", quitarFiltros);

// Filtros que vienen en la dirección (recarga o buscador de la barra lateral).
const inicial = new URLSearchParams(window.location.search);
for (const [nombre, campo] of filtros) {
  if (inicial.has(nombre) && campo.tagName === "SELECT") campo.value = inicial.get(nombre);
}

// Aviso después de eliminar un lote (lo pone detalle_lote.js en la dirección).
const eliminado = inicial.get("eliminado");
if (eliminado) {
  mostrarAlerta(buscar("#alerta-ok"), "Lote eliminado.", `Se eliminó el lote ${eliminado.slice(0, 13)}.`);
}

// El filtro de finca necesita sus opciones antes de la primera carga.
async function iniciar() {
  if (!esAdministrador) await cargarFincas(inicial.get("finca_id") ?? "");
  cargar();
}

iniciar();
