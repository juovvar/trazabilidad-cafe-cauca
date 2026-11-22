// Reportes (capturas 34 y 35). Las cifras llegan ya calculadas y redondeadas
// desde /api/reportes (servicios/reportes.py); aquí solo se les da formato.
// Cada reporte se pinta como tabla (escritorio) y como lista (área angosta),
// siempre con createElement y textContent.

import { pedir } from "../api.js";
import { buscar, crear, icono, ponerTexto } from "../dom.js";
import {
  ETIQUETAS_ESTADO_LOTE,
  ETIQUETAS_PROCESO,
  formatearDia,
  formatearNumero,
  formatearPesos,
  formatearPuntaje,
} from "../formato.js";
import {
  enfocarPrimerError,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";

const MESES_LARGOS = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];

// Insignia de cada estado del lote, como en la captura 34.
const INSIGNIAS_ESTADO = {
  en_proceso: ["insignia insignia--pendiente", "nodo-pendiente"],
  listo_para_cata: ["insignia insignia--pendiente", "nodo-pendiente"],
  catado: ["insignia", "chulo"],
  en_venta: ["insignia insignia--curso", "nodo-curso"],
  vendido: ["insignia insignia--solida", "chulo"],
};

const pagina = buscar("#pagina-reportes");
const formulario = buscar("#form-rango");
const campoDesde = buscar("#desde");
const campoHasta = buscar("#hasta");
const esAdministrador = pagina.dataset.rol === "administrador";

const kilos = (valor) => formatearNumero(valor);
const precio = (valor) => (valor === null || valor === undefined ? "—" : formatearPesos(valor));
const puntaje = (valor) => (valor === null || valor === undefined ? "—" : formatearPuntaje(valor));

/** «Noviembre (al 19)», «Junio (desde el 15)», «Enero 2027» si el rango cruza de año. */
function nombreMes(fila, variosAnios) {
  let nombre = MESES_LARGOS[fila.mes - 1];
  if (variosAnios) nombre += ` ${fila.anio}`;
  if (fila.desde_dia && fila.hasta_dia) return `${nombre} (del ${fila.desde_dia} al ${fila.hasta_dia})`;
  if (fila.hasta_dia) return `${nombre} (al ${fila.hasta_dia})`;
  if (fila.desde_dia) return `${nombre} (desde el ${fila.desde_dia})`;
  return nombre;
}

function insigniaEstado(estado) {
  const [clase, nombreIcono] = INSIGNIAS_ESTADO[estado] ?? ["insignia", "chulo"];
  return crear("span", { clase }, icono(nombreIcono), crear("span", { texto: ETIQUETAS_ESTADO_LOTE[estado] ?? estado }));
}

// ---------- Piezas: tabla y lista ----------

/** Celda: texto o nodo; las numéricas van alineadas a la derecha. */
function celda(etiqueta, contenido, numerica = false) {
  return crear(etiqueta, { clase: numerica ? "num" : undefined }, contenido);
}

/**
 * Tabla de un reporte.
 * @param {string} titulo  texto del <caption> (oculto)
 * @param {Array<[string, boolean]>} columnas  [encabezado, numérica]
 * @param {Array<Array<string|Node>>} filas
 * @param {Array<string|Node>} total
 */
function tabla(titulo, columnas, filas, total) {
  const cabeza = crear("tr", {}, ...columnas.map(([texto, numerica]) => {
    const th = celda("th", texto, numerica);
    th.setAttribute("scope", "col");
    return th;
  }));
  const cuerpo = filas.map((valores) => crear("tr", {}, ...valores.map((valor, i) => celda("td", valor, columnas[i][1]))));
  const pie = crear("tr", {}, ...total.map((valor, i) => celda("td", valor, columnas[i][1])));
  return crear(
    "div",
    { clase: "tabla-caja reporte__tabla" },
    crear(
      "table",
      { clase: "tabla" },
      crear("caption", { clase: "oculto", texto: titulo }),
      crear("thead", {}, cabeza),
      crear("tbody", {}, ...cuerpo),
      crear("tfoot", {}, pie),
    ),
  );
}

/**
 * Lista del celular: cada elemento es [principal, detalle, valor].
 * @param {Array<[string|Node, string, string]>} elementos
 * @param {[string, string]} total  [texto, valor]
 */
function lista(elementos, total) {
  const items = elementos.map(([principal, detalle, valor]) =>
    crear(
      "li",
      {},
      crear("div", { clase: "pila pila--1" },
        typeof principal === "string" ? crear("strong", { texto: principal }) : principal,
        detalle ? crear("span", { clase: "sec", texto: detalle }) : ""),
      crear("span", { clase: "valor", texto: valor }),
    ));
  items.push(crear("li", { clase: "total" }, crear("span", { texto: total[0] }), crear("span", { clase: "valor", texto: total[1] })));
  return crear("ul", { clase: "reporte-lista reporte__lista" }, ...items);
}

function vacio(texto) {
  return crear("p", { clase: "vacio", texto });
}

// ---------- Cada reporte ----------

function pintarMunicipios(datos) {
  if (datos.filas.length === 0) return [vacio("Sin catas en este rango.")];
  const total = datos.total;
  return [
    tabla(
      "Puntaje promedio por municipio",
      [["Municipio", false], ["Lotes catados", true], ["Puntaje promedio", true]],
      datos.filas.map((f) => [f.municipio, String(f.lotes_catados), puntaje(f.puntaje_promedio)]),
      ["Todos", String(total.lotes_catados), puntaje(total.puntaje_promedio)],
    ),
    lista(
      datos.filas.map((f) => [f.municipio, `${f.lotes_catados} ${f.lotes_catados === 1 ? "lote catado" : "lotes catados"}`, puntaje(f.puntaje_promedio)]),
      [`Todos · ${total.lotes_catados} ${total.lotes_catados === 1 ? "lote" : "lotes"}`, puntaje(total.puntaje_promedio)],
    ),
  ];
}

function pintarMeses(datos) {
  if (datos.total.ventas === 0) return [vacio("Sin ventas en este rango.")];
  const variosAnios = new Set(datos.filas.map((f) => f.anio)).size > 1;
  const total = datos.total;
  return [
    tabla(
      "Kilos vendidos por mes",
      [["Mes", false], ["Ventas", true], ["Kg vendidos", true]],
      datos.filas.map((f) => [nombreMes(f, variosAnios), String(f.ventas), kilos(f.kg_vendidos)]),
      ["Total", String(total.ventas), kilos(total.kg_vendidos)],
    ),
    lista(
      datos.filas.map((f) => [nombreMes(f, variosAnios), `${f.ventas} ${f.ventas === 1 ? "venta" : "ventas"}`, `${kilos(f.kg_vendidos)} kg`]),
      [`Total · ${total.ventas} ${total.ventas === 1 ? "venta" : "ventas"}`, `${kilos(total.kg_vendidos)} kg`],
    ),
  ];
}

function pintarProcesos(datos) {
  if (datos.filas.length === 0) return [vacio("Sin ventas en este rango.")];
  const total = datos.total;
  return [
    tabla(
      "Precio promedio por proceso",
      [["Proceso", false], ["Kg vendidos", true], ["Precio promedio", true]],
      datos.filas.map((f) => [ETIQUETAS_PROCESO[f.proceso] ?? f.proceso, kilos(f.kg_vendidos), precio(f.precio_promedio)]),
      ["Todos", kilos(total.kg_vendidos), precio(total.precio_promedio)],
    ),
    lista(
      datos.filas.map((f) => [ETIQUETAS_PROCESO[f.proceso] ?? f.proceso, `${kilos(f.kg_vendidos)} kg vendidos`, precio(f.precio_promedio)]),
      ["Todos", precio(total.precio_promedio)],
    ),
  ];
}

function pintarEstados(datos) {
  ponerTexto(buscar("#corte-estados"), `Estado al ${formatearDia(datos.fecha_corte)}.`);
  const total = datos.total.lotes;
  return [
    tabla(
      "Lotes por estado",
      [["Estado", false], ["Lotes", true], ["Porcentaje", true]],
      datos.filas.map((f) => [insigniaEstado(f.estado), String(f.lotes), `${f.porcentaje} %`]),
      ["Total", String(total), total ? "100 %" : "0 %"],
    ),
    lista(
      datos.filas.map((f) => [insigniaEstado(f.estado), `${f.porcentaje} %`, String(f.lotes)]),
      ["Total", String(total)],
    ),
  ];
}

const PINTORES = {
  municipios: pintarMunicipios,
  meses: pintarMeses,
  procesos: pintarProcesos,
  estados: pintarEstados,
};

// ---------- Carga ----------

function textoDelRango(rango) {
  const alcance = esAdministrador ? "todos los municipios" : "tu producción";
  return `${formatearDia(rango.desde)} – ${formatearDia(rango.hasta)} · ${alcance}`;
}

async function cargar(parametros) {
  const contenedor = buscar("#reportes");
  contenedor.setAttribute("aria-busy", "true");
  limpiarErrores(formulario);
  buscar("#alerta-reportes").hidden = true;
  try {
    const consulta = new URLSearchParams(parametros).toString();
    const datos = await pedir("GET", `/api/reportes${consulta ? `?${consulta}` : ""}`);
    campoDesde.value = datos.rango.desde;
    campoHasta.value = datos.rango.hasta;
    ponerTexto(buscar("#cuenta"), textoDelRango(datos.rango));
    for (const [nombre, pintar] of Object.entries(PINTORES)) {
      buscar(`[data-reporte="${nombre}"]`).replaceChildren(...pintar(datos[nombre]));
    }
    // El rango queda en la dirección: sobrevive a la recarga y se puede compartir.
    const url = new URL(window.location.href);
    url.search = new URLSearchParams(datos.rango).toString();
    window.history.replaceState(null, "", url);
  } catch (error) {
    if (error.estado === 401) return;
    if (error.estado === 400 && mostrarErroresCampos(error.campos) > 0) {
      enfocarPrimerError(formulario);
      return;
    }
    ponerTexto(buscar("#cuenta"), "");
    mostrarAlerta(buscar("#alerta-reportes"), "No pudimos cargar los reportes.", textoDeError(error));
  } finally {
    contenedor.setAttribute("aria-busy", "false");
  }
}

formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const parametros = {};
  if (campoDesde.value) parametros.desde = campoDesde.value;
  if (campoHasta.value) parametros.hasta = campoHasta.value;
  cargar(parametros);
});

// Primer pintado: el rango de la dirección (?desde=&hasta=) o el de por defecto del servidor.
const inicial = new URLSearchParams(window.location.search);
const parametrosIniciales = {};
for (const nombre of ["desde", "hasta"]) {
  const valor = inicial.get(nombre);
  if (valor) parametrosIniciales[nombre] = valor;
}
cargar(parametrosIniciales);
