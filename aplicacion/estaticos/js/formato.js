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

/** Fecha ISO (UTC) → {dia: "06", mes: "oct", anio: "2026"}, en la hora de Colombia; null si no es válida. */
function partesFecha(iso) {
  if (!iso) return null;
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return null;
  const partes = Object.fromEntries(
    new Intl.DateTimeFormat("en-CA", { timeZone: ZONA, year: "numeric", month: "numeric", day: "2-digit" })
      .formatToParts(fecha)
      .map((parte) => [parte.type, parte.value]),
  );
  return { dia: partes.day, mes: MESES[Number(partes.month) - 1], anio: partes.year };
}

/** Fecha ISO (UTC) → «19 nov 2026», en la hora de Colombia. */
export function formatearFecha(iso) {
  const p = partesFecha(iso);
  return p ? `${p.dia} ${p.mes} ${p.anio}` : "";
}

/** Fecha ISO (UTC) → «14 dic 2026, 09:05», en la hora de Colombia (reloj de 24 horas). */
export function formatearFechaHora(iso) {
  const p = partesFecha(iso);
  if (!p) return "";
  const hora = new Intl.DateTimeFormat("en-GB", { timeZone: ZONA, hour: "2-digit", minute: "2-digit", hour12: false })
    .format(new Date(iso));
  return `${p.dia} ${p.mes} ${p.anio}, ${hora}`;
}

/** Fecha ISO → «oct 2026» (sello del detalle: «Cosecha oct 2026»). */
export function formatearMes(iso) {
  const p = partesFecha(iso);
  return p ? `${p.mes} ${p.anio}` : "";
}

/** Rango de fechas: «06–08 oct 2026», «28 sep–02 oct 2026» o un solo día. */
export function formatearRango(inicioIso, finIso) {
  const a = partesFecha(inicioIso);
  const b = partesFecha(finIso);
  if (!a) return "";
  if (!b || (a.dia === b.dia && a.mes === b.mes && a.anio === b.anio)) return formatearFecha(inicioIso);
  if (a.anio !== b.anio) return `${formatearFecha(inicioIso)}–${formatearFecha(finIso)}`;
  if (a.mes !== b.mes) return `${a.dia} ${a.mes}–${b.dia} ${b.mes} ${b.anio}`;
  return `${a.dia}–${b.dia} ${b.mes} ${b.anio}`;
}

/** Hoy en Colombia como «AAAA-MM-DD» (el máximo de los campos de fecha). */
export function hoyColombia() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: ZONA, year: "numeric", month: "2-digit", day: "2-digit" })
    .format(new Date());
}

/** Fecha ISO (UTC) → «AAAA-MM-DD» del día de Colombia (para precargar un input date). */
export function diaColombia(iso) {
  if (!iso) return "";
  const fecha = new Date(iso);
  if (Number.isNaN(fecha.getTime())) return "";
  return new Intl.DateTimeFormat("en-CA", { timeZone: ZONA, year: "numeric", month: "2-digit", day: "2-digit" })
    .format(fecha);
}

/** «AAAA-MM-DD» más (o menos) n días, en UTC para no depender de la zona del navegador. */
export function sumarDias(texto, dias) {
  const coincidencia = /^(\d{4})-(\d{2})-(\d{2})$/.exec(texto ?? "");
  if (!coincidencia) return "";
  const fecha = new Date(Date.UTC(Number(coincidencia[1]), Number(coincidencia[2]) - 1, Number(coincidencia[3]) + dias));
  return fecha.toISOString().slice(0, 10);
}

/** Días entre dos «AAAA-MM-DD» (fin − inicio). */
export function diasEntre(inicio, fin) {
  return Math.round((Date.parse(`${fin}T00:00:00Z`) - Date.parse(`${inicio}T00:00:00Z`)) / 86400000);
}

/** La menor de dos «AAAA-MM-DD» (el orden de texto es el de las fechas); ignora las vacías. */
export function fechaMenor(a, b) {
  if (!a) return b;
  if (!b) return a;
  return a < b ? a : b;
}

/** «AAAA-MM-DD» → «18 nov 2026», sin pasar por zonas horarias. */
export function formatearDia(texto) {
  const coincidencia = /^(\d{4})-(\d{2})-(\d{2})$/.exec(texto ?? "");
  if (!coincidencia) return "";
  return `${coincidencia[3]} ${MESES[Number(coincidencia[2]) - 1]} ${coincidencia[1]}`;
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

/**
 * Lee un número escrito con coma o punto decimal y hasta 2 decimales: «3,5» → 3.5.
 * Sin separador de miles: «1.240» tendría 3 decimales y da NaN, así que se pide
 * corregirlo en vez de guardar 1,24 por error. La API vuelve a validarlo.
 */
export function leerDecimal(texto) {
  const limpio = String(texto ?? "").trim();
  return /^\d{1,6}([.,]\d{1,2})?$/.test(limpio) ? Number(limpio.replace(",", ".")) : Number.NaN;
}

/**
 * Lee pesos enteros, con o sin punto de miles: «31.200» o «31200» → 31200.
 * Sin centavos: «31200,5» o «31.20» dan NaN. La API vuelve a validarlo.
 */
export function leerPesos(texto) {
  const limpio = String(texto ?? "").trim();
  return /^(\d{1,7}|\d{1,3}(\.\d{3}){1,2})$/.test(limpio) ? Number(limpio.replaceAll(".", "")) : Number.NaN;
}

/** 7737600 → «$ 7.737.600». */
export function formatearPesos(valor) {
  return `$ ${formatearNumero(valor)}`;
}

// ---------- Lotes ----------

export const ETIQUETAS_PROCESO = { lavado: "Lavado", honey: "Honey", natural: "Natural" };

export const DESCRIPCIONES_PROCESO = {
  lavado: "Fermentado y lavado",
  honey: "Conserva parte del mucílago",
  natural: "Se seca en cereza",
};

export const ETIQUETAS_ESTADO_LOTE = {
  en_proceso: "En proceso",
  listo_para_cata: "Listo para cata",
  catado: "Catado",
  en_venta: "En venta",
  vendido: "Vendido",
};

export const ETIQUETAS_ETAPA = { cosecha: "Cosecha", beneficio: "Beneficio", secado: "Secado", venta: "Venta" };

export const ETIQUETAS_ESTADO_ETAPA = { pendiente: "pendiente", en_curso: "en curso", completada: "completada" };

export const ETIQUETAS_TANQUE = { baldosa: "Baldosa", plastico: "Plástico", acero_inoxidable: "Acero inoxidable" };

export const ETIQUETAS_METODO_SECADO = {
  marquesina: "Marquesina",
  patio: "Patio",
  secador_mecanico: "Secador mecánico",
  camas_africanas: "Camas africanas",
};

// Descripciones de las opciones de «Registrar etapa» (capturas 12, 16 y 18).
export const DESCRIPCIONES_METODO_SECADO = {
  camas_africanas: "Elevadas, con buena ventilación",
  marquesina: "Techo plástico, protege de la lluvia",
  patio: "Sobre piso de cemento",
  secador_mecanico: "Con calor controlado",
};

export const ETIQUETAS_TIPO_HONEY = { amarillo: "Amarillo", rojo: "Rojo", negro: "Negro" };

export const DESCRIPCIONES_TIPO_HONEY = { amarillo: "Poco mucílago", rojo: "Mucílago medio", negro: "Casi todo" };

/** «Honey rojo», «Lavado». */
export function formatearProceso(proceso, tipoHoney) {
  const nombre = ETIQUETAS_PROCESO[proceso] ?? proceso ?? "";
  return proceso === "honey" && tipoHoney ? `${nombre} ${tipoHoney}` : nombre;
}

/** {etapa: "beneficio", estado: "en_curso"} → «Beneficio · en curso». */
export function formatearEtapaActual(actual) {
  if (!actual) return "";
  return `${ETIQUETAS_ETAPA[actual.etapa] ?? actual.etapa} · ${ETIQUETAS_ESTADO_ETAPA[actual.estado] ?? actual.estado}`;
}

// ---------- Cata ----------

export const ETIQUETAS_NOTA = {
  panela: "Panela",
  citrico: "Cítrico",
  caramelo: "Caramelo",
  chocolate: "Chocolate",
  frutos_rojos: "Frutos rojos",
  floral: "Floral",
};

export const ETIQUETAS_CLASIFICACION = {
  no_especial: "No especial · menos de 80",
  muy_bueno: "Muy bueno · rango 80 a 84,99",
  excelente: "Excelente · rango 85 a 89,99",
  excepcional: "Excepcional · rango 90 a 100",
};

// Nombre corto de la clasificación (tablas y tarjetas).
export const NOMBRES_CLASIFICACION = {
  no_especial: "No especial",
  muy_bueno: "Muy bueno",
  excelente: "Excelente",
  excepcional: "Excepcional",
};

/**
 * Clasificación de un puntaje SCA, solo como guía mientras se escribe:
 * la que se guarda la calcula el servidor (servicios/catas.py, clasificar).
 */
export function clasificarPuntaje(puntaje) {
  if (!Number.isFinite(puntaje)) return null;
  if (puntaje < 80) return "no_especial";
  if (puntaje < 85) return "muy_bueno";
  if (puntaje < 90) return "excelente";
  return "excepcional";
}

/** 86.25 → «86,25»; 85 → «85,00». */
export function formatearPuntaje(puntaje) {
  return formatearNumero(puntaje, 2, 2);
}
