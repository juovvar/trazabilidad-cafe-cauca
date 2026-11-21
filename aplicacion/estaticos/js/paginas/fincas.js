// Pantalla «Mis fincas» / «Fincas» (capturas 36 y 38).
// Productor: solo sus fincas, con «Editar». Administrador: todas, con su productor
// y un filtro por productor, solo en lectura. La API aplica estos permisos;
// la pantalla solo los refleja.

import { pedir } from "../api.js";
import { buscar, crear, icono, mostrar, ocultar, ponerTexto } from "../dom.js";
import { contar, formatearNumero, formatearVariedades } from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

const pagina = buscar("#pagina-fincas");
const esAdministrador = pagina.dataset.rol === "administrador";

const cuenta = buscar("#cuenta");
const cuerpoTabla = buscar("#tabla-fincas tbody");
const cajaTabla = buscar("#caja-tabla");
const alertaLista = buscar("#alerta-lista");
const vacio = buscar("#estado-vacio");
const vacioTitulo = buscar("#vacio-titulo");
const vacioTexto = buscar("#vacio-texto");
const vacioBoton = esAdministrador ? null : buscar("#vacio-boton");
const filtroProductor = esAdministrador ? buscar("#filtro-productor") : null;

let ultimaPeticion = 0;

function hectareas(valor) {
  return formatearNumero(valor, 1, 2);
}

function celda(etiqueta, texto, clase) {
  return crear("td", { clase, texto, atributos: { "data-etiqueta": etiqueta } });
}

function fila(finca) {
  const celdas = [crear("td", {}, crear("strong", { texto: finca.nombre }))];
  if (esAdministrador) celdas.push(celda("Productor", finca.productor));
  celdas.push(
    celda("Vereda", finca.vereda),
    celda("Municipio", finca.municipio),
    celda("Altura", `${formatearNumero(finca.altura_msnm)} msnm`, "num"),
    celda("Ha en café", hectareas(finca.hectareas_cafe), "num"),
    celda("Variedades", formatearVariedades(finca.variedades)),
  );
  if (!esAdministrador) {
    const editar = crear(
      "a",
      {
        clase: "btn btn--texto",
        atributos: {
          href: `/fincas/${encodeURIComponent(finca._id)}/editar`,
          "aria-label": `Editar ${finca.nombre}`,
        },
      },
      icono("editar", "icono icono--sm"),
      crear("span", { texto: "Editar" }),
    );
    celdas.push(crear("td", { clase: "acciones" }, editar));
  }
  return crear("tr", {}, ...celdas);
}

function mostrarVacio() {
  if (esAdministrador && filtroProductor.value) {
    ponerTexto(vacioTitulo, "Este productor no tiene fincas");
    ponerTexto(vacioTexto, "Elige otro productor o quita el filtro para ver todas.");
  } else if (esAdministrador) {
    ponerTexto(vacioTitulo, "Todavía no hay fincas");
    ponerTexto(vacioTexto, "Cada productor registra sus fincas desde su cuenta.");
  } else {
    ponerTexto(vacioTitulo, "Todavía no tienes fincas");
    ponerTexto(vacioTexto, "Registra tu primera finca para empezar a registrar lotes.");
    mostrar(vacioBoton);
  }
  ocultar(cajaTabla);
  mostrar(vacio);
}

function pintar(datos) {
  ponerTexto(cuenta, `${contar(datos.total, "finca", "fincas")} · ${hectareas(datos.hectareas)} ha en café`);
  cuerpoTabla.replaceChildren(...datos.fincas.map(fila));
  if (datos.fincas.length === 0) {
    mostrarVacio();
  } else {
    ocultar(vacio);
    mostrar(cajaTabla);
  }
}

async function cargar() {
  const numero = ++ultimaPeticion;
  const parametros = new URLSearchParams();
  if (filtroProductor?.value) parametros.set("productor_id", filtroProductor.value);
  try {
    const datos = await pedir("GET", `/api/fincas?${parametros}`);
    if (numero !== ultimaPeticion) return; // Llegó una respuesta más nueva.
    ocultar(alertaLista);
    pintar(datos);
  } catch (error) {
    if (numero !== ultimaPeticion || error.estado === 401) return;
    mostrarAlerta(alertaLista, "No pudimos cargar las fincas.", textoDeError(error));
  }
}

/** Opciones del filtro: todos los productores (la API no pagina), con los inactivos marcados. */
async function cargarProductores() {
  try {
    const datos = await pedir("GET", "/api/productores");
    filtroProductor.append(
      ...datos.productores.map((productor) =>
        crear("option", {
          texto: productor.activo ? productor.nombre : `${productor.nombre} (inactivo)`,
          atributos: { value: productor._id },
        }),
      ),
    );
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaLista, "No pudimos cargar la lista de productores.", textoDeError(error));
  }
}

if (esAdministrador) {
  filtroProductor.addEventListener("change", cargar);
  buscar("#form-filtros").addEventListener("submit", (evento) => {
    evento.preventDefault();
    cargar();
  });
  cargarProductores();
}

cargar();
