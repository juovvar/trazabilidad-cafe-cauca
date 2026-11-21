// Formatos para mostrar datos. Los valores guardados no cambian; solo su presentación.

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const ZONA = "America/Bogota";

export const ETIQUETAS_ROL = {
  administrador: "Administrador",
  productor: "Productor",
  catador: "Catador",
};

/** Deja solo los dígitos: «76 334 120» → «76334120». */
export function soloDigitos(texto) {
  return String(texto ?? "").replace(/\D/g, "");
}

/** «3128450917» → «312 845 0917». */
export function formatearTelefono(telefono) {
  const digitos = soloDigitos(telefono);
  if (digitos.length !== 10) return telefono ?? "";
  return `${digitos.slice(0, 3)} ${digitos.slice(3, 6)} ${digitos.slice(6)}`;
}

/** Fecha ISO (UTC) → «19 nov 2026», en la hora de Colombia. */
export function formatearFecha(iso) {
  if (!iso) return "";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return "";
  const partes = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { timeZone: ZONA, year: "numeric", month: "numeric", day: "2-digit" })
      .formatToParts(fecha)
      .map((parte) => [parte.type, parte.value]),
  );
  return `${partes.day} ${MESES[Number(partes.month) - 1]} ${partes.year}`;
}

/** «1 productor», «29 productores». */
export function contar(cantidad, singular, plural) {
  return `${cantidad} ${cantidad === 1 ? singular : plural}`;
}

// Etiquetas de las variedades, en el orden del catálogo (aplicacion/catalogos.py, VARIEDADES).
export const ETIQUETAS_VARIEDAD = {
  castillo: "Castillo",
  colombia: "Colombia",
  caturra: "Caturra",
  tabi: "Tabi",
  cenicafe_1: "Cenicafé 1",
};

/** ["castillo", "cenicafe_1"] → «Castillo, Cenicafé 1». */
export function formatearVariedades(variedades) {
  return (variedades ?? []).map((codigo) => ETIQUETAS_VARIEDAD[codigo] ?? codigo).join(", ");
}

/** Número con separadores de Colombia: 1780 → «1.780»; 3.5 con minimo 1 → «3,5». */
export function formatearNumero(numero, minimo = 0, maximo = minimo) {
  if (!Number.isFinite(numero)) return "";
  return new Intl.NumberFormat("es-CO", {
    minimumFractionDigits: minimo,
    maximumFractionDigits: Math.max(minimo, maximo),
  }).format(numero);
}
