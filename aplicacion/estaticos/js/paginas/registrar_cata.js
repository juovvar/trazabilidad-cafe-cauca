// «Registrar cata» (capturas 30 y 32). El lote llega a ciegas desde la API.
// La clasificación que se muestra al escribir es solo una guía; la API valida
// todo otra vez y calcula la clasificación que se guarda.

import { irA, pedir } from "../api.js";
import { buscar, crear, icono, limpiarError, marcarError, mostrar, ocultar, ponerTexto } from "../dom.js";
import {
  clasificarPuntaje,
  ETIQUETAS_CLASIFICACION,
  ETIQUETAS_NOTA,
  ETIQUETAS_VARIEDAD,
  formatearNumero,
  formatearProceso,
  leerDecimal,
} from "../formato.js";
import {
  enfocarPrimerError,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";

const pagina = buscar("#pagina-cata");
const loteId = pagina.dataset.loteId;
const formulario = buscar("#form-cata");
const campoPuntaje = buscar("#puntaje");
const clasif = buscar("#clasif");
const alerta = buscar("#alerta-form");
const botonGuardar = buscar("#boton-guardar");

// ---------- Datos del lote (a ciegas) ----------

function pintarLote(lote) {
  ponerTexto(buscar("#dato-proceso"), formatearProceso(lote.proceso, lote.tipo_honey));
  ponerTexto(buscar("#dato-variedad"), ETIQUETAS_VARIEDAD[lote.variedad] ?? lote.variedad);
  ponerTexto(
    buscar("#dato-humedad"),
    Number.isFinite(lote.humedad_final) ? `${formatearNumero(lote.humedad_final, 0, 2)} %` : "–",
  );
  ponerTexto(buscar("#dato-muestra"), `${lote.muestra_g} g`);
}

async function cargarLote() {
  try {
    const { lote } = await pedir("GET", `/api/catas/pendientes/${encodeURIComponent(loteId)}`);
    pintarLote(lote);
  } catch (error) {
    if (error.estado === 401) return;
    if (error.estado === 404) {
      irA("/catas/pendientes?aviso=ya_catado");
      return;
    }
    mostrarAlerta(alerta, "No pudimos cargar el lote.", textoDeError(error));
  }
}

// ---------- Notas de sabor ----------

function etiquetaNota(valor, texto) {
  const entrada = crear("input", { atributos: { type: "checkbox", name: "notas", value: valor } });
  entrada.addEventListener("change", () => ocultar(buscar("#error-notas")));
  return crear(
    "label",
    { clase: "etiqueta" },
    entrada,
    icono("mas", "etiqueta__mas"),
    icono("chulo", "etiqueta__ok"),
    crear("span", { clase: "etiqueta__txt", texto }),
  );
}

buscar("#opciones-notas").replaceChildren(
  ...Object.entries(ETIQUETAS_NOTA).map(([valor, texto]) => etiquetaNota(valor, texto)),
);

// ---------- Puntaje y clasificación en vivo ----------

function actualizarClasificacion() {
  const puntaje = leerDecimal(campoPuntaje.value);
  const valido = Number.isFinite(puntaje) && puntaje >= 0 && puntaje <= 100;
  const clasificacion = valido ? clasificarPuntaje(puntaje) : null;
  for (const elemento of buscar("#escala").querySelectorAll("li")) {
    elemento.setAttribute("aria-current", String(elemento.dataset.clasificacion === clasificacion));
  }
  if (clasificacion) {
    ponerTexto(buscar("[data-texto]", clasif), ETIQUETAS_CLASIFICACION[clasificacion]);
    mostrar(clasif);
  } else {
    ocultar(clasif);
  }
}

campoPuntaje.addEventListener("input", () => {
  limpiarError(campoPuntaje);
  actualizarClasificacion();
});

// ---------- Guardar ----------

function leerFormulario() {
  const puntaje = leerDecimal(campoPuntaje.value);
  const notas = [...formulario.querySelectorAll('input[name="notas"]:checked')].map((entrada) => entrada.value);
  const datos = { puntaje, notas };
  const observaciones = buscar("#observaciones").value.trim();
  if (observaciones) datos.observaciones = observaciones;
  return datos;
}

function validarEnPantalla(datos) {
  if (campoPuntaje.value.trim() === "") {
    marcarError(campoPuntaje, "Escribe el puntaje.");
    return false;
  }
  if (!Number.isFinite(datos.puntaje) || datos.puntaje < 0 || datos.puntaje > 100) {
    marcarError(campoPuntaje, "Escribe un número de 0 a 100, con hasta dos decimales. Ejemplo: 84,50");
    return false;
  }
  return true;
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  limpiarErrores(formulario);
  ocultar(alerta);
  const datos = leerFormulario();
  if (!validarEnPantalla(datos)) {
    enfocarPrimerError(formulario);
    return;
  }

  botonGuardar.disabled = true;
  try {
    const { lote } = await pedir("POST", `/api/catas/${encodeURIComponent(loteId)}`, datos);
    irA(`/catas/realizadas?catado=${encodeURIComponent(lote.codigo)}`);
  } catch (error) {
    botonGuardar.disabled = false;
    if (error.estado === 401) return;
    if (error.estado === 409 || error.estado === 404) {
      irA("/catas/pendientes?aviso=ya_catado");
      return;
    }
    const mostrados = mostrarErroresCampos(error.campos);
    if (mostrados > 0) {
      enfocarPrimerError(formulario);
      return;
    }
    mostrarAlerta(alerta, "No se pudo guardar la cata.", textoDeError(error));
  }
});

actualizarClasificacion();
cargarLote();
