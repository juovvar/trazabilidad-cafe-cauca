// Panel provisional: solo conecta «Cerrar sesión».

import { buscar } from "../dom.js";
import { conectarCerrarSesion } from "../sesion.js";

conectarCerrarSesion(buscar("#boton-cerrar-sesion"), buscar("#error-cerrar"));
