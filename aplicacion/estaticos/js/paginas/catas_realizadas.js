// «Catas realizadas»: las catas del catador en sesión, a ciegas.

import { pedir } from "../api.js";
import { filaRealizada } from "../cata_ciega.js";
import { buscar, mostrar, ocultar, ponerTexto } from "../dom.js";
import { contar } from "../formato.js";
import { mostrarAlerta, textoDeError } from "../formularios.js";

const caja = buscar("#caja-tabla");
const vacio = buscar("#estado-vacio");

async function cargar() {
  try {
    const datos = await pedir("GET", "/api/catas/realizadas");
    ponerTexto(buscar("#cuenta"), contar(datos.total_general, "cata", "catas"));
    buscar("#tabla-realizadas tbody").replaceChildren(...datos.lotes.map(filaRealizada));
    if (datos.lotes.length === 0) {
      ocultar(caja);
      mostrar(vacio);
    } else {
      ocultar(vacio);
      mostrar(caja);
    }
  } catch (error) {
    if (error.estado === 401) return;
    ponerTexto(buscar("#cuenta"), "");
    mostrarAlerta(buscar("#alerta-lista"), "No pudimos cargar tus catas.", textoDeError(error));
  }
}

// Aviso después de guardar una cata (lo pone registrar_cata.js en la dirección).
const parametros = new URLSearchParams(window.location.search);
const catado = parametros.get("catado");
if (catado) {
  mostrarAlerta(buscar("#alerta-ok"), "Cata guardada.", `Se registró la cata del lote ${catado.slice(0, 13)}.`);
  window.history.replaceState(null, "", window.location.pathname);
}

cargar();
