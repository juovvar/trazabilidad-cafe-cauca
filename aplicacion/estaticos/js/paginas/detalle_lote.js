// Detalle del lote (capturas 01 y 02): sello con el origen, línea de trazabilidad
// y la cata si ya existe. Todo se pinta con createElement y textContent.
// El botón «Eliminar lote» solo aparece si la API dice se_puede_eliminar
// (productor dueño, sin cata ni venta); la API vuelve a exigirlo al borrar.
// «Registrar etapa» aparece si hay etapa_registrable (dueño, con el lote en
// proceso, catado o en venta).

import { irA, pedir } from "../api.js";
import { confirmar } from "../dialogos.js";
import { buscar, crear, icono, mostrar, ocultar, ponerTexto } from "../dom.js";
import {
  ETIQUETAS_CLASIFICACION,
  ETIQUETAS_ESTADO_LOTE,
  ETIQUETAS_ETAPA,
  ETIQUETAS_METODO_SECADO,
  ETIQUETAS_NOTA,
  ETIQUETAS_TANQUE,
  ETIQUETAS_VARIEDAD,
  formatearFecha,
  formatearMes,
  formatearNumero,
  formatearProceso,
  formatearRango,
} from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

const ORDEN_ETAPAS = ["cosecha", "beneficio", "secado", "venta"];
// Datos visibles de cada etapa antes de «Ver todo».
const DATOS_VISIBLES = 2;

const pagina = buscar("#pagina-lote");
const loteId = pagina.dataset.loteId;
const alertaLote = buscar("#alerta-lote");
const botonEliminar = document.getElementById("boton-eliminar");
const botonRegistrarEtapa = document.getElementById("boton-registrar-etapa");

let codigoLote = "";

// ---------- Formatos ----------

const kilos = (valor) => `${formatearNumero(valor, 0, 2)} kg`;
const porcentaje = (valor) => `${formatearNumero(valor, 0, 2)} %`;
const pesos = (valor) => `$ ${formatearNumero(valor)}`;

/** [rótulo, valor, ¿mono?] de cada dato que tenga la etapa (los que faltan no se muestran). */
function datosDeEtapa(nombre, etapa, lote) {
  const lista = [];
  const agregar = (rotulo, valor, formato, mono = true) => {
    if (valor !== undefined && valor !== null) lista.push([rotulo, formato ? formato(valor) : String(valor), mono]);
  };
  if (nombre === "cosecha") {
    agregar("Cereza recolectada", etapa.kg_cereza, kilos);
    agregar("Cereza madura", etapa.porcentaje_madura, porcentaje);
  } else if (nombre === "beneficio") {
    lista.push(["Proceso", formatearProceso(lote.proceso, etapa.tipo_honey), false]);
    agregar("Fermentación", etapa.horas_fermentacion, (h) => `${h} h`);
    agregar("Mucílago conservado", etapa.porcentaje_mucilago, porcentaje);
    agregar("Días de secado en cereza", etapa.dias_secado_cereza);
    agregar("Método", etapa.metodo_secado_cereza, (m) => ETIQUETAS_METODO_SECADO[m] ?? m, false);
    agregar("Pergamino húmedo", etapa.kg_pergamino_humedo, kilos);
    agregar("Tanque", etapa.tipo_tanque, (t) => ETIQUETAS_TANQUE[t] ?? t, false);
    agregar("Lavadas", etapa.numero_lavadas);
    agregar("Flotes retirados", etapa.porcentaje_flotes, porcentaje);
  } else if (nombre === "secado") {
    agregar("Método", etapa.metodo, (m) => ETIQUETAS_METODO_SECADO[m] ?? m, false);
    agregar("Días de secado", etapa.dias);
    // En curso es la humedad que lleva; «final» solo cuando terminó.
    agregar(etapa.estado === "completada" ? "Humedad final" : "Humedad", etapa.humedad_final, porcentaje);
    agregar("Pergamino seco", etapa.kg_pergamino_seco, kilos);
  } else if (nombre === "venta") {
    agregar("Comprador", etapa.comprador, null, false);
    const rotuloPrecio = etapa.estado === "completada" ? "Precio" : "Precio ofrecido";
    agregar(rotuloPrecio, etapa.precio_kg, (p) => `${pesos(p)} / kg`);
    agregar("Kg vendidos", etapa.kg_vendidos, kilos);
    agregar("Total", etapa.total, pesos);
  }
  return lista;
}

// ---------- Sello ----------

function dato(rotulo, valor, mono = false) {
  return crear("div", {}, crear("dt", { texto: rotulo }), crear("dd", { clase: mono ? "mono" : undefined, texto: valor }));
}

function insignia(texto, enCurso) {
  return crear(
    "span",
    { clase: enCurso ? "insignia insignia--curso" : "insignia" },
    icono(enCurso ? "nodo-curso" : "chulo"),
    crear("span", { texto }),
  );
}

function pintarSello(lote) {
  const { origen, etapas } = lote;
  ponerTexto(buscar("#rotulo-lote"), `LOTE N.º · COSECHA ${formatearMes(etapas.cosecha?.fecha_inicio).toUpperCase()}`);
  ponerTexto(buscar("#codigo-lote"), lote.codigo);
  ponerTexto(buscar("#migas-codigo"), lote.codigo);
  ponerTexto(buscar("#lugar-lote"), `Finca ${origen.finca} · vereda ${origen.vereda}, ${origen.municipio}`);

  const enCurso = lote.estado === "en_proceso" || lote.estado === "en_venta";
  const insignias = [insignia(ETIQUETAS_ESTADO_LOTE[lote.estado] ?? lote.estado, enCurso)];
  if (lote.cata && lote.estado !== "catado") {
    insignias.push(insignia(`Catado · ${formatearNumero(lote.cata.puntaje, 2, 2)}`, false));
  }
  buscar("#insignias-lote").replaceChildren(...insignias);

  const datos = [
    dato("Productor", origen.productor),
    dato("Municipio", origen.municipio),
    dato("Variedad", ETIQUETAS_VARIEDAD[lote.variedad] ?? lote.variedad),
    dato("Altura", `${formatearNumero(origen.altura_msnm)} msnm`, true),
    dato("Proceso", formatearProceso(lote.proceso, etapas.beneficio?.tipo_honey)),
  ];
  if (etapas.secado?.kg_pergamino_seco !== undefined) {
    datos.push(dato("Pergamino seco", kilos(etapas.secado.kg_pergamino_seco), true));
  }
  buscar("#datos-lote").replaceChildren(...datos);
}

// ---------- Línea de trazabilidad ----------

function nodo(estado) {
  if (estado === "completada") return icono("nodo-cumple", "nodo");
  if (estado === "en_curso") return icono("nodo-curso", "nodo nodo--curso");
  return icono("nodo-pendiente", "nodo");
}

function textoEstado(estado) {
  if (estado === "completada") return "Completada";
  if (estado === "en_curso") return "En curso";
  return "Pendiente";
}

function fechaEtapa(etapa) {
  if (!etapa) return "";
  if (etapa.estado === "completada") return formatearRango(etapa.fecha_inicio, etapa.fecha_fin);
  return `desde ${formatearFecha(etapa.fecha_inicio)}`;
}

/** «Ver todo» / «Ver menos» para las etapas con muchos datos. */
function botonVerTodo(lista, ocultos) {
  const texto = crear("span", { texto: "Ver todo" });
  const flecha = icono("chevron", "icono icono--sm");
  const boton = crear(
    "button",
    { clase: "btn btn--texto a-inicio", atributos: { type: "button", "aria-expanded": "false", "aria-controls": lista.id } },
    texto,
    flecha,
  );
  boton.addEventListener("click", () => {
    const abrir = boton.getAttribute("aria-expanded") !== "true";
    boton.setAttribute("aria-expanded", String(abrir));
    for (const elemento of ocultos) elemento.hidden = !abrir;
    ponerTexto(texto, abrir ? "Ver menos" : "Ver todo");
  });
  return boton;
}

function etapaDeLaLinea(nombre, indice, lote) {
  const etapa = lote.etapas[nombre];
  const estado = etapa?.estado ?? "pendiente";
  const ultima = indice === ORDEN_ETAPAS.length - 1;

  const eje = crear("div", { clase: "traza__eje" }, nodo(estado));
  if (!ultima) {
    eje.append(crear("span", { clase: estado === "completada" ? "traza__linea" : "traza__linea traza__linea--pend" }));
  }
  const cabecera = crear(
    "div",
    { clase: "traza__cab" },
    crear("span", { clase: "traza__num", texto: String(indice + 1).padStart(2, "0") }),
    crear("h3", { clase: "traza__nombre", texto: ETIQUETAS_ETAPA[nombre] }),
    crear("span", { clase: estado === "en_curso" ? "traza__estado traza__estado--curso" : "traza__estado", texto: textoEstado(estado) }),
  );
  const fecha = fechaEtapa(etapa);
  if (fecha) cabecera.append(crear("span", { clase: "traza__fecha", texto: fecha }));

  const elemento = crear("li", { clase: "traza__etapa" }, eje, cabecera);
  const actual = lote.etapa_actual;
  if (actual.etapa === nombre && actual.estado !== "completada") elemento.setAttribute("aria-current", "step");

  if (etapa) {
    const datos = datosDeEtapa(nombre, etapa, lote).map(([rotulo, valor, mono]) => dato(rotulo, valor, mono));
    const lista = crear("dl", { clase: "traza__datos", atributos: { id: `datos-${nombre}` } }, ...datos);
    elemento.append(lista);
    const ocultos = datos.slice(DATOS_VISIBLES);
    if (ocultos.length > 0) {
      for (const oculto of ocultos) oculto.hidden = true;
      elemento.append(botonVerTodo(lista, ocultos));
    }
  }
  return elemento;
}

function pintarLinea(lote) {
  ponerTexto(buscar("#cuenta-etapas"), `${lote.etapas_completadas} de 4 etapas completadas`);
  buscar("#traza").replaceChildren(...ORDEN_ETAPAS.map((nombre, i) => etapaDeLaLinea(nombre, i, lote)));
}

// ---------- Cata ----------

function pintarCata(cata) {
  if (!cata) return;
  ponerTexto(buscar("#cata-puntaje"), formatearNumero(cata.puntaje, 2, 2));
  ponerTexto(buscar("#cata-clasificacion"), ETIQUETAS_CLASIFICACION[cata.clasificacion] ?? cata.clasificacion);
  ponerTexto(buscar("#cata-catador"), `${cata.catador_nombre} · ${formatearFecha(cata.fecha)}`);
  buscar("#cata-notas").replaceChildren(
    ...cata.notas.map((nota) => crear("span", { clase: "etiqueta-fija", texto: ETIQUETAS_NOTA[nota] ?? nota })),
  );
  if (cata.observaciones) ponerTexto(buscar("#cata-obs"), cata.observaciones);
  else ocultar(buscar("#cata-obs-caja"));
  mostrar(buscar("#seccion-cata"));
}

// ---------- Eliminar ----------

async function eliminar() {
  const acepta = await confirmar({
    titulo: `¿Eliminar el lote ${codigoLote}?`,
    texto: "Se borran la cosecha y todas las etapas registradas del lote. No se puede deshacer.",
    textoBoton: "Sí, eliminar lote",
    iconoNombre: "basura",
  });
  if (!acepta) return;
  botonEliminar.disabled = true;
  try {
    await pedir("DELETE", `/api/lotes/${encodeURIComponent(loteId)}`);
    irA(`/lotes?eliminado=${encodeURIComponent(codigoLote)}`);
  } catch (error) {
    botonEliminar.disabled = false;
    if (error.estado === 401) return;
    if (error.estado === 409 || error.estado === 404) ocultar(botonEliminar);
    mostrarAlerta(alertaLote, "No se pudo eliminar el lote.", textoDeError(error));
  }
}

// ---------- Carga ----------

async function cargar() {
  try {
    const { lote } = await pedir("GET", `/api/lotes/${encodeURIComponent(loteId)}`);
    codigoLote = lote.codigo;
    pintarSello(lote);
    pintarLinea(lote);
    pintarCata(lote.cata);
    ocultar(buscar("#cargando-lote"));
    mostrar(buscar("#sello-lote"));
    mostrar(buscar("#seccion-traza"));
    if (botonEliminar && lote.se_puede_eliminar) mostrar(botonEliminar);
    if (botonRegistrarEtapa && lote.etapa_registrable) mostrar(botonRegistrarEtapa);
  } catch (error) {
    if (error.estado === 401) return;
    ocultar(buscar("#cargando-lote"));
    mostrarAlerta(alertaLote, "No pudimos cargar el lote.", textoDeError(error));
  }
}

botonEliminar?.addEventListener("click", eliminar);
cargar();
