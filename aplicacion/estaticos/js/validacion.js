// Validaciones rápidas del frontend. Solo dan mensajes inmediatos:
// la validación que cuenta es la del backend.

export const LONGITUD_MINIMA_CONTRASENA = 10;

/** Cuántos caracteres le faltan a la contraseña (cuenta caracteres, no bytes). */
export function faltanCaracteres(texto) {
  return Math.max(0, LONGITUD_MINIMA_CONTRASENA - [...texto].length);
}
