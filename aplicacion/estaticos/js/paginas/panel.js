// Panel de cada rol (capturas 33, 03 y 31). Las cifras llegan de /api/panel,
// que aplica el alcance del rol (y la cata a ciegas para el catador); aquí solo
// se les da formato. Todo se pinta con createElement y textContent.

import { pedir } from "../api.js";
import { tarjetaPendiente } from "../cata_ciega.js";
import { buscar, mostrar, ocultar, ponerTexto } from "../dom.js";
import { filaLote, tarjetaLote } from "../filas_lote.js";
import { contar, formatearFecha, formatearNumero, formatearPuntaje } from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

const pagina = buscar("#pagina-panel");
const rol = pagina.dataset.rol;

/** «10 nov» (sin el año), como en el aviso de la captura 33. */
function diaYMes(iso) {
  return formatearFecha(iso).split(" ").slice(0, 2).join(" ");
}

// ---------- Administrador y productor ----------

function pintarCifrasDelMes(datos) {
  const { catados_mes: catados, vendido_mes: vendido } = datos;
  ponerTexto(buscar("#cifra-catados"), formatearNumero(catados.lotes));
  ponerTexto(
    buscar("#nota-catados"),
    catados.puntaje_promedio === null ? "sin catas todavía" : `promedio ${formatearPuntaje(catados.puntaje_promedio)}`,
  );
  ponerTexto(buscar("#cifra-kg"), formatearNumero(vendido.kg_vendidos));
  ponerTexto(buscar("#nota-kg"), contar(vendido.ventas, "venta", "ventas"));
}

function pintarEsperanCata(esperan) {
  const aviso = buscar("#aviso-esperan");
  if (esperan.lotes === 0) {
    ocultar(aviso);
    return;
  }
  const titulo = esperan.lotes === 1 ? "1 lote espera cata." : `${esperan.lotes} lotes esperan cata.`;
  ponerTexto(buscar("#esperan-titulo"), titulo);
  const desde = esperan.desde ? `, desde el ${diaYMes(esperan.desde)}` : "";
  ponerTexto(
    buscar("#esperan-texto"),
    esperan.lotes === 1 ? `Es el ${esperan.mas_antiguo}${desde}.` : `El más antiguo, ${esperan.mas_antiguo}${desde}.`,
  );
  mostrar(aviso);
}

function pintarAdministrador(datos) {
  ponerTexto(buscar("#cifra-activos"), formatearNumero(datos.activos.lotes));
  ponerTexto(buscar("#nota-activos"), `en ${contar(datos.activos.fincas, "finca", "fincas")}`);
  pintarCifrasDelMes(datos);
  ponerTexto(buscar("#cifra-productores"), formatearNumero(datos.productores.activos));
  ponerTexto(buscar("#nota-productores"), `de ${formatearNumero(datos.productores.registrados)} registrados`);
  pintarEsperanCata(datos.esperan_cata);

  buscar("#tabla-recientes tbody").replaceChildren(...datos.recientes.map((lote) => filaLote(lote, true)));
  const hayLotes = datos.recientes.length > 0;
  buscar("#caja-recientes").hidden = !hayLotes;
  buscar("#estado-vacio").hidden = hayLotes;
}

function pintarProductor(datos) {
  const { lotes, fincas } = datos.activos;
  ponerTexto(
    buscar("#resumen-activos"),
    lotes === 0
      ? "No tienes lotes en curso."
      : `Tienes ${contar(lotes, "lote", "lotes")} en curso en ${contar(fincas, "finca", "fincas")}.`,
  );
  pintarCifrasDelMes(datos);
  pintarEsperanCata(datos.esperan_cata);

  buscar("#lista-recientes").replaceChildren(...datos.recientes.map(tarjetaLote));
  const hayLotes = datos.recientes.length > 0;
  buscar("#lista-recientes").hidden = !hayLotes;
  buscar("#estado-vacio").hidden = hayLotes;
  buscar("#bloque-registrar").hidden = !hayLotes;
}

// ---------- Catador (a ciegas) ----------

function pintarCatador(datos) {
  ponerTexto(buscar("#cifra-pendientes"), formatearNumero(datos.por_catar));
  ponerTexto(buscar("#unidad-pendientes"), datos.por_catar === 1 ? "lote" : "lotes");
  const antiguo = datos.mas_antiguo;
  ponerTexto(
    buscar("#nota-antiguo"),
    antiguo?.listo_desde ? `El más antiguo espera desde el ${diaYMes(antiguo.listo_desde)}.` : "",
  );

  const lista = buscar("#lista-pendientes");
  const siguiente = buscar("#catar-siguiente");
  const verTodos = buscar("#ver-pendientes");
  lista.replaceChildren(...datos.pendientes.map((lote, i) => tarjetaPendiente(lote, i + 1, datos.por_catar)));
  ponerTexto(verTodos, `Ver los ${datos.por_catar}`);
  if (datos.pendientes.length === 0) {
    ocultar(lista);
    ocultar(siguiente);
    ocultar(verTodos);
    mostrar(buscar("#estado-vacio"));
  } else {
    ocultar(buscar("#estado-vacio"));
    mostrar(lista);
    mostrar(verTodos);
    siguiente.setAttribute("href", `/catas/pendientes/${encodeURIComponent(datos.pendientes[0]._id)}`);
    mostrar(siguiente);
  }

  const { este_mes: esteMes, total } = datos.mis_catas;
  ponerTexto(buscar("#mis-catas"), `Tus catas: ${esteMes} este mes · ${total} en total`);
}

// ---------- Carga ----------

const PINTORES = { administrador: pintarAdministrador, productor: pintarProductor, catador: pintarCatador };

async function cargar() {
  try {
    PINTORES[rol](await pedir("GET", "/api/panel"));
  } catch (error) {
    if (error.estado === 401) return;
    const resumen = document.getElementById("resumen-activos");
    if (resumen) ponerTexto(resumen, "");
    mostrarAlerta(buscar("#alerta-panel"), "No pudimos cargar las cifras del panel.", textoDeError(error));
  }
}

cargar();
