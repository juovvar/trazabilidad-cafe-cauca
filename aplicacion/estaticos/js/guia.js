// Guía de uso (flujos.md, sección 11):
// - el botón «Guía» del armazón abre el modal de bienvenida del rol;
// - «Ver pistas en cada pantalla» activa la guía: cada pantalla muestra arriba su pista,
//   que se puede ocultar o, con «Terminar guía», apagar en todas;
// - si la sesión trae la bandera mostrar_guia, el armazón pinta
//   data-abrir-guia-al-cargar="true" y el modal se abre solo, una vez.
//
// El contenido está en estaticos/datos/guia.json, una entrada por rol y por pantalla.
// La pantalla es el endpoint que pinta el armazón en data-pantalla: aquí no se adivina
// por la URL. Todo se arma con createElement y textContent, nunca con innerHTML.

import { abrir } from "./dialogos.js";
import { buscar, crear, icono } from "./dom.js";

const RUTA_CONTENIDO = "/estaticos/datos/guia.json";
const ESCRITORIO = window.matchMedia("(min-width: 761px)");

const armazon = buscar("#armazon");
const rol = armazon.dataset.rol;
const pantalla = armazon.dataset.pantalla;
const principal = buscar("#contenido");
const botones = [...document.querySelectorAll("[data-abrir-guia]")];
// La clave lleva el rol: si en la misma pestaña entra alguien de otro rol, no hereda el estado.
const CLAVE_ESTADO = `bitacora.guia.${rol}`;

let promesaContenido = null;
let modalAbierto = false;

// ---------- Estado en sessionStorage (tolerante a fallos) ----------
// En modo privado o con el almacenamiento bloqueado, sessionStorage puede lanzar
// un error: la guía funciona igual, solo que no recuerda nada entre pantallas.

function estadoInicial() {
  return { activa: false, descartadas: [] };
}

function leerEstado() {
  try {
    const guardado = JSON.parse(window.sessionStorage.getItem(CLAVE_ESTADO) ?? "null");
    if (guardado && typeof guardado.activa === "boolean" && Array.isArray(guardado.descartadas)) {
      return { activa: guardado.activa, descartadas: guardado.descartadas.filter((p) => typeof p === "string") };
    }
  } catch {
    // Sin almacenamiento o con un valor dañado: se empieza de cero.
  }
  return estadoInicial();
}

function guardarEstado(estado) {
  try {
    window.sessionStorage.setItem(CLAVE_ESTADO, JSON.stringify(estado));
  } catch {
    // Sin almacenamiento: no pasa nada.
  }
}

// ---------- Contenido ----------

/** Contenido del rol ({bienvenida, pistas}). Se pide una sola vez. */
function cargarContenido() {
  if (!promesaContenido) {
    promesaContenido = fetch(RUTA_CONTENIDO, { credentials: "same-origin" })
      .then((respuesta) => {
        if (!respuesta.ok) throw new Error(`guia.json: ${respuesta.status}`);
        return respuesta.json();
      })
      .then((datos) => datos.roles?.[rol] ?? null)
      .catch(() => {
        promesaContenido = null; // Se reintenta la próxima vez.
        return null;
      });
  }
  return promesaContenido;
}

// ---------- Botón «Guía» ----------

/** El botón «Guía» que se ve: el de la barra superior en el celular, el de la barra lateral en el escritorio. */
function botonVisible() {
  const clase = ESCRITORIO.matches ? "armazon__guia" : "armazon__guia-sup";
  return botones.find((boton) => boton.classList.contains(clase)) ?? botones[0] ?? null;
}

function boton(texto, clase) {
  return crear("button", { clase: `btn ${clase}`, atributos: { type: "button" } }, crear("span", { texto }));
}

// ---------- Modal de bienvenida ----------

function pasos(bienvenida) {
  const lista = crear("ol", { clase: "guia__pasos" });
  for (const paso of bienvenida.pasos ?? []) {
    lista.append(
      crear(
        "li",
        {},
        crear("span", { texto: paso.texto }),
        " ",
        crear("a", { clase: "guia__enlace", texto: paso.enlace, atributos: { href: paso.ruta } }),
      ),
    );
  }
  return lista;
}

async function abrirBienvenida(origen) {
  if (modalAbierto) return;
  modalAbierto = true;
  const contenido = await cargarContenido();
  const bienvenida = contenido?.bienvenida;

  const cerrarBoton = boton("Cerrar", "btn--secundario");
  const acciones = [cerrarBoton];
  let verPistas = null;
  if (bienvenida) {
    verPistas = boton("Ver pistas en cada pantalla", "btn--principal");
    acciones.push(verPistas);
  }

  let cerrar = null;
  const terminar = () => {
    cerrar();
    modalAbierto = false;
  };
  cerrar = abrir({
    titulo: bienvenida?.titulo ?? "Guía",
    texto: bienvenida?.texto ?? "No se pudo cargar la guía. Recarga la página e inténtalo otra vez.",
    iconoNombre: "ayuda",
    contenido: bienvenida
      ? [pasos(bienvenida), ...(bienvenida.nota ? [crear("p", { clase: "guia__nota", texto: bienvenida.nota })] : [])]
      : [],
    acciones,
    alEscape: terminar,
    rol: "dialog",
    devolverA: origen,
  });

  cerrarBoton.addEventListener("click", terminar);
  verPistas?.addEventListener("click", () => {
    guardarEstado({ activa: true, descartadas: [] });
    terminar();
    mostrarPista(contenido);
  });
  (verPistas ?? cerrarBoton).focus();
}

// ---------- Pista de la pantalla ----------

function quitarPista() {
  document.getElementById("pista-guia")?.remove();
}

function mostrarPista(contenido) {
  quitarPista();
  const estado = leerEstado();
  const pista = contenido?.pistas?.[pantalla];
  if (!estado.activa || !pista || estado.descartadas.includes(pantalla)) return;

  const ocultar = boton("Ocultar esta pista", "btn--secundario");
  const terminarGuia = boton("Terminar guía", "btn--texto");
  const hijos = [
    crear("p", { clase: "pista__titulo", atributos: { id: "pista-guia-titulo" } }, icono("ayuda"), crear("span", { texto: pista.titulo })),
    crear("p", { texto: pista.texto }),
  ];
  if (pista.siguiente) {
    hijos.push(
      crear(
        "p",
        { clase: "pista__siguiente" },
        crear("span", { texto: "Siguiente: " }),
        crear("a", { texto: pista.siguiente.texto, atributos: { href: pista.siguiente.ruta } }),
      ),
    );
  }
  hijos.push(crear("div", { clase: "pista__acciones" }, ocultar, terminarGuia));
  const aside = crear("aside", { clase: "pista", atributos: { id: "pista-guia", "aria-labelledby": "pista-guia-titulo" } }, ...hijos);

  ocultar.addEventListener("click", () => {
    const actual = leerEstado();
    if (!actual.descartadas.includes(pantalla)) actual.descartadas.push(pantalla);
    guardarEstado(actual);
    quitarPista();
    principal.focus();
  });
  terminarGuia.addEventListener("click", () => {
    guardarEstado(estadoInicial());
    quitarPista();
    principal.focus();
  });

  // Arriba del contenido de la pantalla: dentro de su contenedor, para que quede alineada.
  const destino = principal.querySelector(":scope > .contenedor") ?? principal;
  destino.prepend(aside);
}

// ---------- Inicio ----------

for (const b of botones) {
  b.addEventListener("click", () => abrirBienvenida(b));
}

if (leerEstado().activa) {
  cargarContenido().then(mostrarPista);
}

if (armazon.dataset.abrirGuiaAlCargar === "true") {
  abrirBienvenida(botonVisible());
}
