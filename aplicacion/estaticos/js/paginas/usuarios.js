// Pantalla «Usuarios» (capturas 41 y 47). Solo el administrador.
// La contraseña temporal la genera el backend y llega una sola vez, en la
// respuesta de crear o de restablecer. Se muestra en un diálogo y se descarta.
// Crear y editar se hacen en otro diálogo (abrir de dialogos.js): el <form> de la
// plantilla se mueve al diálogo al abrirlo y vuelve a #contenedor-form al cerrarlo.

import { irA, pedir } from "../api.js";
import { buscar, crear, icono, mostrar, ocultar, ponerTexto } from "../dom.js";
import { abrir, confirmar, mostrarContrasenaTemporal } from "../dialogos.js";
import { ETIQUETAS_ROL, contar, formatearFecha } from "../formato.js";
import {
  enfocarPrimerError,
  errorEnCampo,
  limpiarErrores,
  mostrarAlerta,
  mostrarErroresCampos,
  textoDeError,
} from "../formularios.js";

const PATRON_CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

const cuenta = buscar("#cuenta");
const cuerpoTabla = buscar("#tabla-usuarios tbody");
const estadoLista = buscar("#estado-lista");
const avisoLista = buscar("#aviso-lista");
const alertaLista = buscar("#alerta-lista");

const botonNuevo = buscar("#boton-nuevo");
const contenedorForm = buscar("#contenedor-form");
const formulario = buscar("#form-usuario");
const alertaForm = buscar("#alerta-form");
const botonGuardar = buscar("#boton-guardar");
const botonCancelar = buscar("#boton-cancelar");
const grupoRol = buscar("#grupo-rol");
const campoProductor = buscar("#campo-productor");
const selectorProductor = buscar("#productor_id");
const sinProductores = buscar("#sin-productores");
const selectorProductorCaja = buscar("#selector-productor");
const notaTemporal = buscar("#nota-temporal");
const nombre = buscar("#nombre");
const correo = buscar("#correo");

let editando = null;
let cerrarDialogo = null;
let hayProductoresSinCuenta = true;

// ---------- Lista ----------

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

// Pista para las cuentas de demostración, en lugar de los botones que darían 403.
function marcaDemo() {
  return [crear("span", { clase: "peq sec", texto: "Demostración: no se modifica aquí" })];
}

function fila(usuario, esPropia) {
  // `acceso_modificable` lo calcula la API con la regla del administrador principal
  // (también para editar). La API vuelve a comprobarla: aquí solo se ocultan los
  // botones que darían 403.
  const editar = () => botonTexto("Editar", () => empezarEdicion(usuario));
  let acciones;
  if (usuario.cuenta_demo) {
    // Cuenta de demostración: la API responde 403 a editar, restablecer y desactivar.
    // Activarla sí se puede (solo la repara).
    acciones = marcaDemo();
    if (!usuario.activo) acciones.push(botonTexto("Activar", () => cambiarEstado(usuario)));
  } else if (esPropia) {
    acciones = [crear("span", { clase: "peq sec", texto: "Tu cuenta" })];
    if (usuario.acceso_modificable) acciones.push(editar());
  } else if (!usuario.acceso_modificable) {
    acciones = [crear("span", { clase: "peq sec", texto: "Protegida" })];
  } else {
    acciones = [
      editar(),
      botonTexto("Restablecer contraseña", () => restablecer(usuario)),
      botonTexto(usuario.activo ? "Desactivar" : "Activar", () => cambiarEstado(usuario)),
    ];
  }
  // El correo va debajo del nombre, en la misma celda: así la tabla cabe a 1280 px.
  return crear(
    "tr",
    { atributos: { "data-id": usuario._id } },
    crear(
      "td",
      {},
      crear("span", { clase: "persona" }, crear("strong", { texto: usuario.nombre }), crear("span", { clase: "mono", texto: usuario.correo })),
    ),
    crear("td", { texto: ETIQUETAS_ROL[usuario.rol] ?? usuario.rol, atributos: { "data-etiqueta": "Rol" } }),
    crear("td", { atributos: { "data-etiqueta": "Estado" } }, insigniaEstado(usuario.activo)),
    crear("td", {
      clase: "mono",
      texto: usuario.ultimo_ingreso ? formatearFecha(usuario.ultimo_ingreso) : "Nunca",
      atributos: { "data-etiqueta": "Último ingreso" },
    }),
    crear("td", { clase: "acciones" }, crear("div", { clase: "fila fila--acciones" }, ...acciones)),
  );
}

async function cargar() {
  try {
    const datos = await pedir("GET", "/api/usuarios");
    ocultar(alertaLista);
    ponerTexto(
      cuenta,
      `${contar(datos.total, "usuario", "usuarios")} · ${contar(datos.activos, "activo", "activos")}`,
    );
    cuerpoTabla.replaceChildren(...datos.usuarios.map((usuario) => fila(usuario, usuario._id === datos.tu_id)));
    if (datos.usuarios.length === 0) {
      ponerTexto(estadoLista, "Todavía no hay usuarios.");
      mostrar(estadoLista);
    } else {
      ocultar(estadoLista);
    }
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaLista, "No pudimos cargar los usuarios.", textoDeError(error));
  }
}

function avisar(texto) {
  ocultar(alertaLista);
  mostrarAlerta(avisoLista, texto);
}

// ---------- Selector de productores sin cuenta ----------

function rolElegido() {
  return formulario.querySelector('input[name="rol"]:checked')?.value ?? "";
}

async function cargarProductoresSinCuenta() {
  try {
    const { productores } = await pedir("GET", "/api/productores/sin-cuenta");
    const elegido = selectorProductor.value;
    const opciones = productores.map((productor) =>
      crear("option", { texto: `${productor.nombre} · ${productor.municipio}`, atributos: { value: productor._id } }),
    );
    selectorProductor.replaceChildren(crear("option", { texto: "Elige el productor", atributos: { value: "" } }), ...opciones);
    if (productores.some((productor) => productor._id === elegido)) selectorProductor.value = elegido;
    // Sin productores disponibles, el aviso con el atajo a Productores reemplaza al selector.
    hayProductoresSinCuenta = productores.length > 0;
    selectorProductor.disabled = !hayProductoresSinCuenta;
    selectorProductorCaja.hidden = !hayProductoresSinCuenta;
    sinProductores.hidden = hayProductoresSinCuenta;
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaForm, "No pudimos cargar los productores.", textoDeError(error));
  }
}

function actualizarCampoProductor() {
  const esProductor = !editando && rolElegido() === "productor";
  campoProductor.hidden = !esProductor;
  if (esProductor) cargarProductoresSinCuenta();
}

for (const opcion of formulario.querySelectorAll('input[name="rol"]')) {
  opcion.addEventListener("change", () => {
    ocultar(buscar("#error-rol"));
    actualizarCampoProductor();
  });
}

// ---------- Formulario (en un diálogo): crear y editar ----------

function terminarEdicion() {
  editando = null;
  formulario.reset();
  limpiarErrores(formulario);
  ocultar(alertaForm);
  ponerTexto(buscar("[data-texto]", botonGuardar), "Crear usuario");
  mostrar(grupoRol);
  mostrar(notaTemporal);
  actualizarCampoProductor();
}

function abrirFormulario(titulo) {
  cerrarDialogo = abrir({ titulo, contenido: [formulario], rol: "dialog", alEscape: cerrarFormulario });
  nombre.focus();
}

/** Cierra sin guardar (Cancelar, Esc) o después de guardar. El foco vuelve al botón que lo abrió. */
function cerrarFormulario() {
  if (!cerrarDialogo) return;
  const cerrar = cerrarDialogo;
  cerrarDialogo = null;
  terminarEdicion();
  contenedorForm.append(formulario);
  cerrar();
}

/** Tras recargar la tabla, el foco va al «Editar» de la misma fila (o a «Crear usuario»). */
function enfocarFila(id) {
  const fila = cuerpoTabla.querySelector(`tr[data-id="${CSS.escape(id)}"]`);
  const boton = [...(fila?.querySelectorAll("button") ?? [])].find((b) => b.textContent === "Editar");
  (boton ?? botonNuevo).focus();
}

botonNuevo.addEventListener("click", () => {
  terminarEdicion();
  abrirFormulario("Crear usuario");
});

function empezarEdicion(usuario) {
  terminarEdicion();
  editando = usuario;
  nombre.value = usuario.nombre;
  correo.value = usuario.correo;
  ponerTexto(buscar("[data-texto]", botonGuardar), "Guardar cambios");
  // El rol no se cambia nunca: solo nombre y correo.
  ocultar(grupoRol);
  ocultar(notaTemporal);
  campoProductor.hidden = true;
  abrirFormulario(`Editar a ${usuario.nombre}`);
}

function revisar(datos) {
  const errores = {};
  if (datos.nombre.length < 3) errores.nombre = "Escribe el nombre completo (mínimo 3 caracteres).";
  if (!PATRON_CORREO.test(datos.correo)) errores.correo = "Escribe un correo válido.";
  if (!editando) {
    if (!datos.rol) errores.rol = "Elige el rol.";
    else if (datos.rol === "productor" && !datos.productor_id) {
      errores.productor_id = hayProductoresSinCuenta
        ? "Elige el productor de esta cuenta."
        : "Primero registra al productor en Productores.";
    }
  }
  for (const [campo, mensaje] of Object.entries(errores)) errorEnCampo(campo, mensaje);
  return Object.keys(errores).length === 0;
}

async function crearUsuario(datos) {
  const respuesta = await pedir("POST", "/api/usuarios", datos);
  // Primero se cierra el formulario: al pulsar «Listo», el foco vuelve a «Crear usuario».
  cerrarFormulario();
  avisar(`Se creó la cuenta de ${respuesta.usuario.nombre}.`);
  await cargar();
  await mostrarContrasenaTemporal({
    titulo: `Contraseña temporal de ${respuesta.usuario.nombre}`,
    contrasena: respuesta.contrasena_temporal,
  });
}

async function guardarEdicion(datos) {
  const usuario = editando;
  const respuesta = await pedir("PUT", `/api/usuarios/${usuario._id}`, datos);
  if (respuesta.redirigir) {
    // Cambió su propio correo: su sesión se cerró y debe entrar con el nuevo.
    irA(respuesta.redirigir, "/iniciar-sesion");
    return;
  }
  cerrarFormulario();
  const cambioCorreo = datos.correo !== usuario.correo;
  avisar(
    cambioCorreo
      ? `Se guardaron los cambios. Como cambió el correo, se cerraron las sesiones de ${datos.nombre}.`
      : `Se guardaron los cambios de ${datos.nombre}.`,
  );
  await cargar();
  enfocarFila(usuario._id);
}

formulario.addEventListener("submit", async (evento) => {
  evento.preventDefault();
  limpiarErrores(formulario);
  ocultar(alertaForm);

  const datos = { nombre: nombre.value.trim(), correo: correo.value.trim().toLowerCase() };
  if (!editando) {
    datos.rol = rolElegido();
    if (datos.rol === "productor") datos.productor_id = selectorProductor.value;
  }
  if (!revisar(datos)) {
    enfocarPrimerError(formulario);
    // El selector está oculto: el foco va al enlace a Productores.
    if (formulario.querySelector('[aria-invalid="true"]') === selectorProductor && selectorProductorCaja.hidden) {
      buscar("#atajo-productores a").focus();
    }
    return;
  }
  if (!editando && datos.rol === "administrador") {
    const aceptado = await confirmar({
      titulo: "¿Crear una cuenta de administrador?",
      texto: "Vas a crear una cuenta con acceso total al sistema. ¿Continuar?",
      textoBoton: "Sí, crear administrador",
      iconoNombre: "alerta",
    });
    if (!aceptado) return;
  }

  botonGuardar.disabled = true;
  try {
    if (editando) await guardarEdicion(datos);
    else await crearUsuario(datos);
  } catch (error) {
    if (error.estado === 401) return;
    mostrarErroresCampos(error.campos);
    mostrarAlerta(alertaForm, textoDeError(error));
    enfocarPrimerError(formulario);
    if (error.campos?.productor_id) cargarProductoresSinCuenta();
  } finally {
    botonGuardar.disabled = false;
  }
});

botonCancelar.addEventListener("click", cerrarFormulario);

for (const campo of [nombre, correo, selectorProductor]) {
  const evento = campo === selectorProductor ? "change" : "input";
  campo.addEventListener(evento, () => {
    campo.removeAttribute("aria-invalid");
    const mensaje = document.getElementById(`error-${campo.id}`);
    if (mensaje) ocultar(mensaje);
  });
}

// ---------- Restablecer contraseña ----------

async function restablecer(usuario) {
  const aceptado = await confirmar({
    titulo: `¿Restablecer la contraseña de ${usuario.nombre}?`,
    texto: "Se genera una contraseña temporal nueva y se cierran sus sesiones abiertas. " +
      "Tendrá que cambiarla al entrar.",
    textoBoton: "Sí, restablecer",
    iconoNombre: "llave",
    peligro: false,
  });
  if (!aceptado) return;

  try {
    const respuesta = await pedir("POST", `/api/usuarios/${usuario._id}/restablecer-contrasena`);
    avisar(`Se restableció la contraseña de ${usuario.nombre} y se cerraron sus sesiones.`);
    await mostrarContrasenaTemporal({
      titulo: `Contraseña temporal de ${usuario.nombre}`,
      contrasena: respuesta.contrasena_temporal,
    });
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaLista, "No se pudo restablecer la contraseña.", textoDeError(error));
  }
}

// ---------- Activar y desactivar ----------

async function cambiarEstado(usuario) {
  const desactivar = usuario.activo;
  const aceptado = await confirmar(
    desactivar
      ? {
        titulo: `¿Desactivar a ${usuario.nombre}?`,
        texto: "No podrá iniciar sesión y se cierran sus sesiones abiertas. Sus fincas, lotes y catas se " +
          "conservan, y puedes volver a activar la cuenta cuando quieras.",
        textoBoton: "Sí, desactivar",
      }
      : {
        titulo: `¿Activar a ${usuario.nombre}?`,
        texto: "Podrá volver a iniciar sesión con su contraseña.",
        textoBoton: "Sí, activar",
        iconoNombre: "chulo",
        peligro: false,
      },
  );
  if (!aceptado) return;

  try {
    await pedir("POST", `/api/usuarios/${usuario._id}/${desactivar ? "desactivar" : "activar"}`);
    avisar(`La cuenta de ${usuario.nombre} quedó ${desactivar ? "inactiva" : "activa"}.`);
    await cargar();
  } catch (error) {
    if (error.estado === 401) return;
    mostrarAlerta(alertaLista, "No se pudo cambiar el estado.", textoDeError(error));
  }
}

cargar();
