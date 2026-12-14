# Modelo de datos en MongoDB

**Proyecto:** Bitácora Cafetera, trazabilidad de café para pequeños productores del Cauca
**Base de datos:** MongoDB Atlas (cluster gratuito), con acceso desde PyMongo y MongoDB Compass
**Fecha:** 19 de noviembre de 2026

Este documento define las colecciones, los campos, qué va embebido y qué va como referencia, los validadores `$jsonSchema`, los índices y las consultas de los reportes. Está basado en `propuesta.md` y en las pantallas de `disenos/capturas/`.

---

## Contenido

1. [Colecciones](#1-colecciones)
2. [Campos y documentos de ejemplo](#2-campos-y-documentos-de-ejemplo)
3. [Embebido vs. referencia](#3-embebido-vs-referencia)
4. [El esquema flexible del Beneficio](#4-el-esquema-flexible-del-beneficio)
5. [Reglas de negocio y dónde se validan](#5-reglas-de-negocio-y-dónde-se-validan)
6. [Validadores `$jsonSchema`](#6-validadores-jsonschema)
7. [Índices](#7-índices)
8. [Reportes: preguntas de negocio y pipelines](#8-reportes-preguntas-de-negocio-y-pipelines)
9. [Seguridad en el modelo](#9-seguridad-en-el-modelo)

---

## 1. Colecciones

| Colección | Qué representa |
|---|---|
| `usuarios` | Cuentas de acceso: administrador, productor y catador. |
| `productores` | Datos del caficultor (nombre, cédula, municipio y teléfono). Puede existir sin cuenta. |
| `fincas` | Fincas de cada productor. |
| `lotes` | El lote con toda su historia: origen, las cuatro etapas y la cata, todo en un solo documento. |
| `contadores` | Consecutivo anual que genera el código del lote sin repetirlo. |
| `control_demo` | Un solo documento con la fecha del último reinicio automático de la demo y su candado (`flujos.md`, 10.3). |
| `sesiones` | Una por inicio de sesión de una cuenta que no es de demostración: «Sesiones activas» en Perfil (`flujos.md`, caso 12). Expiran solas con un índice TTL. |

No hay colecciones `etapas` ni `catas`: las dos van embebidas en el lote (ver la sección 3).

### Catálogos fijos

Los catálogos no tienen colección propia. Son constantes del backend, en `aplicacion/catalogos.py`. Los validadores `$jsonSchema` arman sus `enum` importando esas mismas constantes, así que solo existe una lista de cada catálogo.

| Catálogo | Valores guardados |
|---|---|
| Municipios del Cauca (`MUNICIPIOS_CAUCA`) | Los 42 municipios, con su nombre tal como se muestra: `"Cajibío"`, `"Inzá"`, `"Piendamó"`, `"Timbío"`, `"El Tambo"`, `"Totoró"`, etc. |
| Variedades | `castillo`, `colombia`, `caturra`, `tabi`, `cenicafe_1` |
| Procesos | `lavado`, `honey`, `natural` |
| Notas de sabor | `panela`, `citrico`, `caramelo`, `chocolate`, `frutos_rojos`, `floral` |
| Roles | `administrador`, `productor`, `catador` |

Los códigos (`cenicafe_1`, `frutos_rojos`…) son los que se guardan. Las etiquetas con tildes y mayúsculas («Cenicafé 1», «Frutos rojos») las pone el frontend.

### Convenciones de tipos

| Tipo lógico | `bsonType` en el validador | En el backend |
|---|---|---|
| Entero | `["int", "long"]` | Se convierte con `int()` antes de guardar. |
| Decimal | `["int", "long", "double"]` | Se convierte con `float()` antes de guardar. |
| Texto | `"string"` | Se exige `str` y se recortan los espacios. |
| Fecha | `"date"` | `datetime` con zona UTC. |
| Referencia | `"objectId"` | `ObjectId(...)` dentro de un `try`; si falla, se responde 400. |

¿Por qué los decimales aceptan también enteros? PyMongo guarda un `int` de Python como `int` o `long` de BSON según su tamaño, y nunca como `double`. Si el validador exigiera solo `double`, un valor como `248` kg se rechazaría. El backend convierte de todos modos con `float()`, pero el validador no debe depender de eso.

**Fechas:** se guardan en UTC. Los reportes agrupan con `timezone: "America/Bogota"`, para que una venta del 30 de noviembre a las 9 p. m. no quede en diciembre.

---

## 2. Campos y documentos de ejemplo

En las tablas, «Obl.» indica si el campo es obligatorio.

### 2.1 `usuarios`

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `_id` | objectId | sí | Lo genera PyMongo. |
| `nombre` | string | sí | De 3 a 80 caracteres. |
| `correo` | string | sí | En minúsculas, máximo 254 caracteres y único. |
| `hash_contrasena` | string | sí | Generado con `generate_password_hash` (scrypt). Nunca sale al frontend. |
| `rol` | string | sí | `administrador`, `productor` o `catador`. |
| `productor_id` | objectId | según el rol | Obligatorio si el rol es `productor`; prohibido en los otros roles. |
| `activo` | bool | sí | Si es `false`, el usuario no puede iniciar sesión. |
| `debe_cambiar_contrasena` | bool | sí | Es `true` al crear el usuario y pasa a `false` cuando cambia la contraseña temporal. |
| `intentos_fallidos` | entero | sí | Se reinicia a 0 en cada ingreso exitoso. Es un registro: la respuesta del inicio de sesión no depende de él (ver la nota de abajo). |
| `version_sesion` | entero | sí | Empieza en 0. La sesión guarda el valor al iniciar, y cada petición lo compara con el de la base. Es el interruptor general: cambiar la contraseña o el correo, restablecer la contraseña o desactivar la cuenta lo incrementa (y borra sus documentos de `sesiones`, sección 2.8), así que las cookies emitidas antes dejan de servir. Al cambiar la contraseña se cierran todas las sesiones, también la de quien la cambió, que vuelve a entrar con la nueva. «Cerrar sesión» ya no lo incrementa: borra solo el documento de esa sesión. |
| `bloqueado_hasta` | date o null | no | Registro de cuándo termina el bloqueo después de 5 fallos seguidos. |
| `ultimo_ingreso` | date o null | no | |
| `creado_en` | date | sí | |
| `es_demo` | bool | no | Marca las cuentas de demostración. Solo lo pone `herramientas/cargar_demostracion.py` (siempre `true`, nunca en un administrador). Sin el campo, la cuenta no es de demostración. La API no lo acepta al crear ni al editar (400, «Campo no permitido»). |

```js
{
  _id: ObjectId("6650a1f0c2b7e4a1d0000011"),
  nombre: "Aurelio Muñoz Daza",
  correo: "aurelio.munoz@ejemplo.co",
  hash_contrasena: "scrypt:32768:8:1$Qm9...$7f3c...",   // recortado
  rol: "productor",
  productor_id: ObjectId("6650a1f0c2b7e4a1d0000101"),
  activo: true,
  debe_cambiar_contrasena: false,
  intentos_fallidos: 0,
  version_sesion: 3,
  bloqueado_hasta: null,
  ultimo_ingreso: ISODate("2026-11-19T12:40:00Z"),
  creado_en: ISODate("2026-06-02T14:00:00Z")
}
```

```js
{
  _id: ObjectId("6650a1f0c2b7e4a1d0000014"),
  nombre: "Luz Marina Ordóñez",
  correo: "luz.ordonez@ejemplo.co",
  hash_contrasena: "scrypt:32768:8:1$...",
  rol: "catador",                    // sin productor_id
  activo: true,
  debe_cambiar_contrasena: false,
  intentos_fallidos: 0,
  version_sesion: 1,
  bloqueado_hasta: null,
  ultimo_ingreso: ISODate("2026-11-19T13:05:00Z"),
  creado_en: ISODate("2026-06-02T14:10:00Z")
}
```

**Bloqueo por intentos fallidos.** El bloqueo no se decide con `intentos_fallidos` ni con `bloqueado_hasta`. El backend cuenta los fallos por correo normalizado (en minúsculas y sin espacios) en el almacenamiento de `flask-limiter`, exista o no el correo. Después de 5 fallos seguidos, el correo queda bloqueado hasta 5 minutos y responde 429 con un mensaje fijo, sin el tiempo que falta; los intentos durante el bloqueo no lo alargan. Así, un correo inventado y uno registrado reciben exactamente la misma respuesta, y nadie puede averiguar qué correos existen. Los dos campos del usuario se actualizan solo como registro, para consultarlos desde Compass.

### 2.2 `productores`

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `_id` | objectId | sí | |
| `nombre` | string | sí | De 3 a 80 caracteres. |
| `documento` | string | sí | Cédula de 6 a 10 dígitos, solo números y única. Se guarda como texto para no perder ceros. Se puede corregir desde la app solo mientras el productor no tenga fincas ni lotes (sección 5.4). |
| `municipio` | string | sí | Del catálogo. |
| `telefono` | string | sí | Celular de 10 dígitos. |
| `activo` | bool | sí | Si el productor tiene usuario, se desactiva junto con él. |
| `creado_en` | date | sí | |

```js
{
  _id: ObjectId("6650a1f0c2b7e4a1d0000101"),
  nombre: "Aurelio Muñoz Daza",
  documento: "10614821",
  municipio: "Cajibío",
  telefono: "3128450917",
  activo: true,
  creado_en: ISODate("2026-06-02T13:50:00Z")
}
```

### 2.3 `fincas`

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `_id` | objectId | sí | |
| `productor_id` | objectId | sí | Dueño de la finca. Lo pone el backend desde la sesión y no cambia nunca. |
| `nombre` | string | sí | De 2 a 80 caracteres y único entre las fincas del mismo productor, sin distinguir mayúsculas ni tildes (la ñ sí cuenta: «Peña» ≠ «Pena»). Los espacios internos sí cuentan: «Finca 1» y «Finca1» son nombres distintos (los de los extremos y los repetidos se normalizan antes de guardar). |
| `vereda` | string | sí | De 2 a 80 caracteres. |
| `municipio` | string | sí | Del catálogo. |
| `altura_msnm` | entero | sí | Entre 1.200 y 2.300. |
| `hectareas_cafe` | decimal | sí | De 0,1 a 50, con hasta 2 decimales. Se guarda siempre como `double`, aunque llegue como entero. |
| `variedades` | array de string | sí | Del catálogo; al menos 1, como máximo 5 y sin repetidas. |
| `creado_en` | date | sí | |

```js
{
  _id: ObjectId("6650a1f0c2b7e4a1d0000201"),
  productor_id: ObjectId("6650a1f0c2b7e4a1d0000101"),
  nombre: "La Esperanza",
  vereda: "Siberia",
  municipio: "Cajibío",
  altura_msnm: 1780,
  hectareas_cafe: 3.5,
  variedades: ["castillo", "caturra"],
  creado_en: ISODate("2026-06-03T15:00:00Z")
}
```

Antes de guardar, el backend recorta los espacios de los extremos del nombre y de la vereda y deja uno solo entre palabras («  La   Esperanza » queda «La Esperanza»). Solo el productor dueño registra y edita sus fincas; el administrador las consulta todas, pero no las crea ni las edita (`flujos.md`, caso 5).

### 2.4 `lotes`

#### Campos de la raíz

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `_id` | objectId | sí | |
| `codigo` | string | sí | `CAU-AAAA-NNNN`. Lo genera el backend y es único. |
| `productor_id` | objectId | sí | Dueño del lote. Es el campo del filtro por propietario. |
| `finca_id` | objectId | sí | Finca de origen. |
| `origen` | object | sí | Copia del origen al registrar el lote (ver abajo). |
| `variedad` | string | sí | Del catálogo. |
| `proceso` | string | sí | `lavado`, `honey` o `natural`. **No cambia después de crear el lote.** |
| `estado` | string | sí | `en_proceso`, `listo_para_cata`, `catado`, `en_venta` o `vendido`. Solo lo cambia el backend. |
| `etapas` | object | sí | `cosecha` (siempre), `beneficio`, `secado` y `venta` (a medida que se registran). |
| `cata` | object | no | Aparece cuando el catador la registra. |
| `creado_en` | date | sí | |
| `actualizado_en` | date | sí | Cambia con cada etapa o cata. En las listas es la columna «Última actividad». |

#### `origen`

| Campo | Tipo | Contenido |
|---|---|---|
| `finca` | string | Nombre de la finca. |
| `vereda` | string | Vereda. |
| `municipio` | string | Municipio. |
| `altura_msnm` | entero | Altura de la finca. |
| `productor` | string | Nombre del productor. |

El backend arma `origen` leyendo la finca y el productor desde la base. Nunca lo toma de lo que envía el navegador.

#### Campos comunes de las etapas

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `estado` | string | sí | `en_curso` o `completada`. |
| `fecha_inicio` | date | sí | Llega como `AAAA-MM-DD` y se guarda a las 05:00 UTC (medianoche en Colombia). No puede ser futura según la hora de Colombia. |
| `fecha_fin` | date | al completar | Igual o posterior a `fecha_inicio` y no futura (lo revisa el backend). |

Mientras una etapa está **en curso**, sus campos propios son opcionales. Por ejemplo, el secado puede ir en el día 15 con una humedad parcial de 13,4 %. Para **completarla** se exigen todos.

#### Campos propios de cada etapa

| Etapa | Campo | Tipo | Regla |
|---|---|---|---|
| `cosecha` | `kg_cereza` | decimal | Mayor que 0 y como máximo 100.000, con hasta 2 decimales. |
| | `porcentaje_madura` | decimal | De 0 a 100, con hasta 2 decimales. |
| `beneficio` | según el proceso | | Ver la sección 4. |
| `secado` | `metodo` | string | `marquesina`, `patio` o `secador_mecanico`. |
| | `dias` | entero | De 1 a 60. |
| | `humedad_final` | decimal | De 0 a 100 mientras está en curso; **de 10 a 12** para completarlo. |
| | `kg_pergamino_seco` | decimal | Mayor que 0. Son los kilos disponibles para vender. |
| `venta` | `comprador` | string | De 2 a 120 caracteres. Se recortan los extremos y los espacios repetidos. |
| | `kg_vendidos` | decimal | Mayor que 0, con hasta 2 decimales, y **como máximo `secado.kg_pergamino_seco`**. |
| | `precio_kg` | entero | COP por kg, de 1 a 1.000.000. Mientras la venta está en curso es el «precio ofrecido». |
| | `total` | entero | `round(kg_vendidos × precio_kg)` en pesos, con 0,5 hacia arriba. Lo calcula el backend cuando hay kilos y precio (también en curso). |

**Dinero en pesos enteros.** El peso colombiano no usa centavos en la práctica (ni el precio del café ni los pagos). Con enteros, las sumas de los reportes son exactas y no hace falta `Decimal128`. El total se calcula con `Decimal(repr(kg)) × precio` y `ROUND_HALF_UP`, no con `round()` de Python, que redondea al par y arrastra el error del `float`. Si pasa de 2³¹, PyMongo lo guarda como `long`, que el validador admite.

**La fecha de inicio de la venta** debe ser igual o posterior al día de la cata en Colombia (que ya es posterior al fin del secado). **Hay una sola venta por lote:** se puede vender menos de lo disponible, pero al completarla el lote queda `vendido`.

La cosecha se registra junto con el lote, en los pasos 3 y 4 de «Registrar lote», y queda **completada** de una vez. La fecha de fin es opcional en el formulario: si no llega, se guarda igual a la de inicio (cosecha de un solo día). Los kilos y porcentajes llegan con hasta 2 decimales (mismo criterio `repr` que las hectáreas) y se guardan como `double`, aunque se escriban como enteros.

#### `cata`

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `puntaje` | decimal | sí | Puntaje SCA de 0 a 100, redondeado a 2 decimales. |
| `clasificacion` | string | sí | `no_especial`, `muy_bueno`, `excelente` o `excepcional`. La calcula el backend a partir del puntaje. |
| `notas` | array de string | sí | Del catálogo, sin repetidas, de 0 a 6. |
| `observaciones` | string | no | Máximo 1.000 caracteres. En una cuenta de demostración el backend la limita a 200 (`MAXIMO_OBSERVACIONES_DEMO`); el validador mantiene el máximo general. |
| `catador_id` | objectId | sí | Usuario que registró la cata. |
| `catador_nombre` | string | sí | Se muestra en el detalle: «Luz Marina Ordóñez · 03 nov 2026». |
| `fecha` | date | sí | |

#### Ejemplo completo: `CAU-2026-0147` (lavado, en venta)

Son los datos de la captura `01_detalle_de_lote_escritorio.png`. La hora `05:00Z` equivale a la medianoche en Colombia (UTC−5).

```js
{
  _id: ObjectId("6650a1f0c2b7e4a1d0000147"),
  codigo: "CAU-2026-0147",
  productor_id: ObjectId("6650a1f0c2b7e4a1d0000101"),
  finca_id: ObjectId("6650a1f0c2b7e4a1d0000201"),
  origen: {
    finca: "La Esperanza",
    vereda: "Siberia",
    municipio: "Cajibío",
    altura_msnm: 1780,
    productor: "Aurelio Muñoz Daza"
  },
  variedad: "castillo",
  proceso: "lavado",
  estado: "en_venta",
  etapas: {
    cosecha: {
      estado: "completada",
      fecha_inicio: ISODate("2026-10-06T05:00:00Z"),
      fecha_fin: ISODate("2026-10-08T05:00:00Z"),
      kg_cereza: 1240.0,
      porcentaje_madura: 92.0
    },
    beneficio: {
      estado: "completada",
      fecha_inicio: ISODate("2026-10-08T05:00:00Z"),
      fecha_fin: ISODate("2026-10-09T05:00:00Z"),
      kg_pergamino_humedo: 512.0,
      horas_fermentacion: 18,
      tipo_tanque: "baldosa",
      numero_lavadas: 3,
      porcentaje_flotes: 2.0
    },
    secado: {
      estado: "completada",
      fecha_inicio: ISODate("2026-10-09T05:00:00Z"),
      fecha_fin: ISODate("2026-10-26T05:00:00Z"),
      metodo: "marquesina",
      dias: 17,
      humedad_final: 11.2,
      kg_pergamino_seco: 248.0
    },
    venta: {
      estado: "en_curso",
      fecha_inicio: ISODate("2026-11-12T05:00:00Z"),
      comprador: "Exportadora Origen Andino",
      precio_kg: 31200                 // precio ofrecido; aún sin kg ni total
    }
  },
  cata: {
    puntaje: 86.25,
    clasificacion: "excelente",
    notas: ["panela", "citrico", "caramelo"],
    observaciones: "Acidez brillante tipo mandarina, cuerpo medio y sedoso. Final largo y dulce, a panela.",
    catador_id: ObjectId("6650a1f0c2b7e4a1d0000014"),
    catador_nombre: "Luz Marina Ordóñez",
    fecha: ISODate("2026-11-03T15:30:00Z")
  },
  creado_en: ISODate("2026-10-08T21:00:00Z"),
  actualizado_en: ISODate("2026-11-12T16:20:00Z")
}
```

Cuando la venta se complete con los datos de la captura 19, el subdocumento queda así y el lote pasa a `vendido`:

```js
venta: {
  estado: "completada",
  fecha_inicio: ISODate("2026-11-12T05:00:00Z"),
  fecha_fin: ISODate("2026-11-20T05:00:00Z"),
  comprador: "Exportadora Origen Andino",
  kg_vendidos: 248.0,
  precio_kg: 31200,
  total: 7737600
}
```

#### Beneficio de otros procesos

`CAU-2026-0152`, honey rojo (captura 16):

```js
beneficio: {
  estado: "completada",
  fecha_inicio: ISODate("2026-10-20T05:00:00Z"),
  fecha_fin: ISODate("2026-10-21T05:00:00Z"),
  kg_pergamino_humedo: 470.0,
  tipo_honey: "rojo",
  porcentaje_mucilago: 60.0
}
```

`CAU-2026-0158`, natural (captura 17). Así quedará cuando se complete; hoy su beneficio está pendiente:

```js
beneficio: {
  estado: "completada",
  fecha_inicio: ISODate("2026-11-18T05:00:00Z"),
  fecha_fin: ISODate("2026-12-12T05:00:00Z"),
  dias_secado_cereza: 24,
  metodo_secado_cereza: "camas_africanas"
}
```

### 2.5 `contadores`

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `_id` | string | sí | `lotes-AAAA`, un documento por año. |
| `valor` | entero | sí | Último número asignado, de 0 a 9999. |

```js
{ _id: "lotes-2026", valor: 170 }
```

### 2.6 Datos que no se guardan

| Dato en pantalla | De dónde sale |
|---|---|
| «Honey rojo» en listas y detalle | `proceso` más `etapas.beneficio.tipo_honey`. |
| «Etapa actual» («Beneficio · pendiente», «Secado · en curso»…) | Se calcula de `etapas`. Si la última etapa está en curso, se muestra esa. Si la última completada es la cosecha o el beneficio, se muestra la siguiente como «pendiente». Si el secado está completado, se muestra «Secado · completada» mientras espera cata. |
| «3 de 4 etapas completadas» | Se cuentan las etapas con `estado: "completada"`. |
| «Cosecha oct 2026» (sello del detalle) | Mes y año de `etapas.cosecha.fecha_inicio`. No se distingue entre mitaca y cosecha principal; el rótulo «Cosecha Mitaca 2026» de la maqueta se ajusta en la plantilla. |
| Muestra de cata «350 g» | Constante `MUESTRA_CATA_G = 350` del backend. |
| «Listo desde 10 nov» (catador) | `etapas.secado.fecha_fin`. |
| «Disponible: 248 kg» (venta) | `etapas.secado.kg_pergamino_seco`. |
| «CC •••• 4821» | Los últimos 4 dígitos de `documento`, recortados en el backend. |

### 2.7 `control_demo`

Un único documento que usa el reinicio automático de los datos de demostración (`flujos.md`, 10.3). Solo lo escribe `POST /demo/entrar/<rol>` y solo lo leen esa ruta y el aviso del armazón en las sesiones demo. Si no existe, el siguiente botón reinicia y lo crea.

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `_id` | string | sí | Siempre `"reinicio"`. |
| `en_curso` | bool | sí | `true` mientras un reinicio tiene el candado. |
| `en_curso_desde` | date | no | Cuándo se tomó el candado. Vence a los 5 minutos; al soltarlo se borra. |
| `ultimo_reinicio` | date | no | Cuándo terminó bien el último reinicio automático. Si falla, no cambia. |

```js
{ _id: "reinicio", en_curso: false, ultimo_reinicio: ISODate("2026-11-28T15:04:12Z") }
```

*Por qué una colección propia:* el validador de `contadores` exige `_id` `lotes-AAAA` y `valor`, y todos los validadores usan `additionalProperties: false`, así que el candado no cabe en ninguna colección existente sin debilitar su esquema.

### 2.8 `sesiones`

Un documento por cada inicio de sesión de una cuenta que **no** es de demostración (`aplicacion/servicios/sesiones.py`). La cookie firmada guarda su `_id` como `sesion_id`. Lo usa la sección «Sesiones activas» de Perfil (`flujos.md`, caso 12).

| Campo | Tipo | Obl. | Regla |
|---|---|---|---|
| `_id` | objectId | sí | Es el `sesion_id` de la cookie. |
| `usuario_id` | objectId | sí | Dueño de la sesión. Toda consulta del Perfil lo lleva en el filtro. |
| `version_sesion` | entero | sí | Copia de `usuarios.version_sesion` al entrar. Si la del usuario sube, el documento ya no vale aunque no se haya borrado. |
| `inicio` | date | sí | Cuándo se entró. La sesión dura 8 horas desde aquí (duración absoluta: la actividad no la renueva). El índice TTL lo usa para borrar el documento. |
| `ultima_actividad` | date | sí | Se actualiza como mucho cada 5 minutos (`INTERVALO_ACTIVIDAD_SESION`), no en cada petición. |
| `navegador` | string | sí | Resumen como «Chrome en Windows» (1 a 60 caracteres). Solo etiquetas fijas del backend: el User-Agent no se guarda. |

```js
{
  _id: ObjectId("6b1f821f76070c4b2319075b"),
  usuario_id: ObjectId("6b1f821e76070c4b23190759"),
  version_sesion: 2,
  inicio: ISODate("2026-12-14T13:05:12Z"),
  ultima_actividad: ISODate("2026-12-14T14:20:47Z"),
  navegador: "Firefox en Linux"
}
```

- **No se guarda la IP ni el User-Agent.** `resumir_navegador` lee como mucho 512 caracteres del User-Agent con reglas simples (`Edg/`, `OPR/`, `Firefox/`, `Chrome/`, `Safari/`, `Android`, `iPhone`, `Windows`…) y devuelve solo etiquetas de su catálogo; lo demás queda en «Navegador desconocido».
- **Validación de cada petición** (`usuario_de_la_sesion`): además de la versión, el rol y el estado del usuario, exige un documento con `{_id: sesion_id, usuario_id, version_sesion, inicio: {$gt: ahora − 8 h}}`. El filtro por `inicio` no depende del TTL, que borra con retraso (su monitor corre cada 60 s). Una cookie sin `sesion_id` (de antes de esta colección) se rechaza: el usuario entra de nuevo una vez.
- **Cuentas demo:** no tienen documentos ni pasan por esta validación. La cuenta la comparten varios visitantes y su lista no tendría sentido.
- **Reloj:** estas fechas usan el reloj real (`sesiones.ahora_real()`), no `fechas.ahora_utc()`, porque la duración se mide con el reloj real (la cookie con `time.time()` y el TTL con el del servidor MongoDB).
- **Qué la borra:** «Cerrar sesión» (solo el documento actual), «Cerrar» y «Cerrar las demás sesiones» del Perfil, todo lo que sube `version_sesion` (todos los del usuario) y el TTL a las 8 horas de `inicio`.

---

## 3. Embebido vs. referencia

### 3.1 Etapas: subdocumentos con nombre, no un arreglo

Las etapas van en `etapas.cosecha`, `etapas.beneficio`, `etapas.secado` y `etapas.venta`, no en un arreglo `etapas: [{nombre: "secado", ...}]`. Las razones:

- **Cada etapa ocurre una sola vez.** Con nombres fijos no puede haber dos secados. Con un arreglo habría que impedir los repetidos con código.
- **Cada etapa tiene campos distintos.** Con nombres fijos, el validador describe cada una por separado. En un arreglo haría falta un `oneOf` por nombre de etapa en cada elemento.
- **Las consultas son directas.** `"etapas.secado.kg_pergamino_seco"` se lee y se filtra sin `$elemMatch` ni `$unwind`. La condición del orden de las etapas cabe en el filtro de un `update_one` (ver la sección 5).
- **El orden es fijo** (Cosecha → Beneficio → Secado → Venta), así que no hace falta guardar una posición: el orden lo da el código.
- **Embebidas y no en otra colección,** porque las etapas solo existen dentro de su lote, siempre se leen con él y nunca crecen sin límite (son cuatro como máximo). Además, todo el lote se actualiza de forma atómica con un solo `update_one`.

### 3.2 Cata: embebida en el lote

- Hay **una sola cata por lote**, y el detalle del lote siempre la muestra junto con las etapas.
- Los reportes por municipio y el panel la leen sin `$lookup`.
- Registrar la cata y cambiar el estado a `catado` es una sola operación atómica.
- **La cata a ciegas no depende de dónde se guarde.** Lo que la hace ciega es lo que el backend le envía al catador: sus rutas usan una proyección fija sin productor ni finca (sección 9.3). Una colección aparte no lo haría más seguro: igual habría que consultar el lote para mostrarle el proceso, la variedad y la humedad.

### 3.3 Usuario y productor: dos colecciones unidas por `usuarios.productor_id`

- **Un productor puede existir sin cuenta.** La cooperativa registra a sus productores, y no todos usan la aplicación. En los diseños, «Nuevo productor» y «Crear usuario» son formularios distintos.
- **Los datos personales quedan separados de la cuenta.** La cédula y el teléfono no están en el mismo documento que el hash de la contraseña.
- **Filtro por propietario sencillo.** En cada petición se carga el usuario en sesión, que trae su `productor_id`. Ese valor se agrega a todos los filtros de fincas y lotes, sin consultas extra.
- **Una cuenta por productor**, garantizada con un índice único parcial sobre `usuarios.productor_id`.
- **La referencia va en el usuario, no en el productor,** porque el que inicia sesión es el usuario y desde él se llega al productor en un paso.

Al crear un usuario con rol productor, el administrador elige a qué productor existente vincularlo.

**Dos nombres, sin sincronizar.** `usuarios.nombre` es el **nombre de la cuenta**: cómo se ve la persona en la app. Lo cambia ella misma en «Perfil» o el administrador en «Usuarios». `productores.nombre` es el **nombre del registro**, ligado a la cédula y copiado en `lotes.origen.productor`; solo lo cambia el administrador en «Productores». Ninguna escritura toca los dos a la vez, así que no hace falta una transacción. Los lotes conservan su copia en `origen` (sección 3.4). Detalle en `flujos.md`, caso 12.

### 3.4 Finca y productor dentro del lote: referencias más una copia en `origen`

El lote guarda `productor_id` y `finca_id` para filtrar y para verificar la propiedad. Además, `origen` copia el nombre de la finca, la vereda, el municipio, la altura y el nombre del productor en el momento de registrar el lote.

- **Trazabilidad:** el origen del lote queda fijo, como pide el reglamento EUDR. Si mañana se corrige la altura de la finca, los lotes ya registrados conservan la que tenían.
- **Simplicidad:** las listas de lotes y los reportes por municipio no necesitan `$lookup` a `fincas` ni a `productores`.

### 3.5 Fincas: colección propia

Las fincas se listan, se editan y se eligen al registrar un lote. Si estuvieran embebidas en el productor, editar una sería actualizar un elemento de un arreglo, y listar «todas las fincas» exigiría `$unwind`. Como colección aparte, con `productor_id`, todo es una consulta normal.

---

## 4. El esquema flexible del Beneficio

Este es el argumento central para usar MongoDB: **lotes de la misma colección guardan datos distintos según su proceso**, y la base valida esa diferencia.

### 4.1 Campos por proceso

| Proceso | Campo | Tipo | Regla |
|---|---|---|---|
| **Lavado** | `kg_pergamino_humedo` | decimal | Opcional, mayor que 0. |
| | `horas_fermentacion` | entero | De 1 a 120. |
| | `tipo_tanque` | string | `baldosa`, `plastico` o `acero_inoxidable`. |
| | `numero_lavadas` | entero | De 1 a 10. |
| | `porcentaje_flotes` | decimal | De 0 a 100. |
| **Honey** | `kg_pergamino_humedo` | decimal | Opcional, mayor que 0. |
| | `tipo_honey` | string | `amarillo`, `rojo` o `negro`. |
| | `porcentaje_mucilago` | decimal | De 0 a 100. La guía (amarillo hasta 50 %, rojo de 50 a 80 %, negro más de 80 %) solo se muestra; no se valida. |
| **Natural** | `dias_secado_cereza` | entero | De 1 a 60. |
| | `metodo_secado_cereza` | string | `camas_africanas`, `marquesina` o `patio`. |

Los tres procesos comparten `estado`, `fecha_inicio` y `fecha_fin`. El natural no tiene `kg_pergamino_humedo`, porque el café se seca en cereza y no pasa por pergamino húmedo.

### 4.2 Cómo se guarda

Los campos del proceso van **directamente dentro de `etapas.beneficio`**, sin un subdocumento intermedio. Un lote lavado y uno natural, en la misma colección:

```js
// CAU-2026-0147
{ proceso: "lavado",  etapas: { beneficio: { estado: "completada", ..., horas_fermentacion: 18, tipo_tanque: "baldosa", numero_lavadas: 3, porcentaje_flotes: 2.0 } } }

// CAU-2026-0158
{ proceso: "natural", etapas: { beneficio: { estado: "completada", ..., dias_secado_cereza: 24, metodo_secado_cereza: "camas_africanas" } } }
```

### 4.3 Cómo se valida: `oneOf` según el proceso

El `$jsonSchema` de `lotes` tiene en la raíz un `oneOf` con **tres ramas, una por proceso**:

- Cada rama fija el valor de `proceso` con un `enum` de un solo elemento.
- Cada rama describe `etapas.beneficio` con **solo** los campos de ese proceso y `additionalProperties: false`.
- Como el valor de `proceso` es distinto en cada rama, un documento válido coincide con **exactamente una**.

**Consecuencias:**
- Un lote `lavado` con `tipo_honey` no cumple la rama de lavado, porque tiene un campo de más. Tampoco cumple las otras dos, porque el proceso no coincide. **MongoDB rechaza la escritura**, aunque el backend haya fallado.
- Un lote sin beneficio todavía cumple la rama de su proceso, porque las ramas no exigen que exista `etapas.beneficio`.

Dentro de cada rama, un `anyOf` sobre `estado` permite datos parciales mientras el beneficio está `en_curso` y exige todos los campos del proceso cuando está `completada`.

El fragmento completo está en la sección 6.4.

---

## 5. Reglas de negocio y dónde se validan

El backend es la defensa principal. El validador de la base es la segunda línea: atrapa lo que se cuele por un error de programación o por una edición manual en Compass.

| Regla | Backend | Validador de MongoDB |
|---|---|---|
| **El proceso es fijo** | Se elige al crear el lote. No hay «Editar lote»: ninguna ruta modifica `proceso`, `codigo`, `finca_id`, `productor_id` ni `origen` después de crearlo. | **Parcial.** El `oneOf` impide un `proceso` que no coincida con los campos del beneficio ya guardado. Un validador revisa cada documento por separado y no compara con su versión anterior, así que la inmutabilidad completa solo la puede garantizar el backend. |
| **Orden de las etapas** | Cada cambio de etapa es un `update_one` atómico cuyo filtro exige la etapa anterior completada (sección 5.1). Si `matched_count == 0`, se responde 409 con «Primero completa el beneficio». | `dependencies` en `etapas`: `beneficio` exige `cosecha`, `secado` exige `beneficio` y `venta` exige `secado`. |
| **La cata va antes de la venta** | El filtro de la venta exige `estado` en `catado` o `en_venta` y `cata.fecha` menor que el inicio más un día: así exige la cata y que la venta no empiece antes del día de la cata. La lectura previa da el 400 en `fecha_inicio`. | No se valida. |
| **kg vendidos ≤ kg disponibles** | Se valida con la lectura previa, también en curso, y responde 400 en `kg_vendidos`. **No va en el filtro:** el pergamino seco no cambia después de completar el secado (mismo criterio de la coherencia de kilos). | `$expr` junto al `$jsonSchema`: si existe `venta.kg_vendidos`, debe ser ≤ `secado.kg_pergamino_seco`. Es la última defensa. |
| **Coherencia de kilos** | `kg_pergamino_humedo` ≤ `cosecha.kg_cereza`, y `kg_pergamino_seco` ≤ `kg_pergamino_humedo` si existe; si no (natural, o lavado y honey sin el dato), ≤ `kg_cereza`. Se usa ≤ y no <: rechaza lo absurdo sin inventar rendimientos. Se revisa siempre que el dato llegue, también en curso, y responde 400 con el error en el campo. **No va en el filtro:** los valores con los que se compara no cambian entre la lectura y la escritura (no hay «Editar lote» y el secado exige el beneficio completado). | No se valida: es una regla de rendimiento que una corrección legítima por Compass podría necesitar saltar. |
| **Total de la venta** | `round(kg × precio)` con `ROUND_HALF_UP`, en pesos enteros. Nunca se acepta del cliente: si llega `total`, 400. | Entero ≥ 0. |
| **Escala SCA** | Número entre 0 y 100, redondeado con `round(x, 2)`. Se rechazan valores con más de 2 decimales. La clasificación se calcula en el servidor. | `minimum: 0`, `maximum: 100` y `enum` en `clasificacion`. No se usa `multipleOf: 0.01`, porque con decimales binarios falla en valores válidos como 84,57. |
| **Humedad final del secado** | En curso, de 0 a 100. Para completarlo, de 10 a 12: si el pergamino no está en ese rango, el secado no ha terminado. | La rama `completada` del secado exige de 10 a 12. |
| **Formato `CAU-AAAA-NNNN`** | El backend genera el código; nunca lo recibe del cliente. | `pattern: "^CAU-[0-9]{4}-[0-9]{4}$"`. |
| **Consecutivo sin repetirse** | Contador atómico (sección 5.2). | Índice único sobre `codigo`. |
| **Una sola cata, solo con el lote listo** | Filtro `{_id, estado: "listo_para_cata", cata: {$exists: false}}`. | Esquema de `cata`. |
| **`productor_id` según el rol** | Se valida al crear el usuario. | `anyOf` según `rol` (sección 6.1). |
| **La cédula no cambia si hay fincas o lotes** | Al editar, si llega una cédula distinta y el productor tiene al menos una finca o un lote (de cualquier estado, también vendido), se responde 409 con «La cédula no se puede cambiar porque el productor ya tiene fincas o lotes». La lista de productores envía `cedula_editable` para que el formulario bloquee el campo. | No se valida (requiere comparar con otras colecciones y con la versión anterior del documento). |
| **Nombre de finca único por productor** | Se normalizan los espacios antes de guardar. Si el índice rechaza el nombre, se responde 409 con «Ya tienes una finca con ese nombre.». | Índice único `fincas_productor_nombre_unico` con intercalación española de nivel 1: no distingue mayúsculas ni tildes, pero sí la ñ (sección 7). |
| **Hectáreas con hasta 2 decimales** | Se rechaza (400) un valor con más de 2 decimales. Se cuentan los decimales de la representación más corta del número (`repr`), así que no influye el ruido binario: 1,15 pasa y 1,234 no. | `minimum: 0.1`, `maximum: 50`. Por la misma razón que en el puntaje SCA, no se usa `multipleOf`. |
| **La finca solo la edita su dueño, y `productor_id` no cambia** | `update_one({_id, productor_id de la sesión}, {"$set": campos de la lista blanca})`, nunca `replace_one`. Si `matched_count == 0`, se responde 404, exista o no la finca. `productor_id` y `creado_en` no están en la lista blanca: si llegan en el cuerpo, se responde 400. | No se valida (requiere comparar con la versión anterior del documento). |
| **Editar una finca no cambia sus lotes** | Ninguna ruta copia los cambios de la finca a `lotes.origen` (sección 3.4). | No aplica. |
| **La finca pertenece al productor del lote** | Al crear el lote se busca `{_id: finca_id, productor_id}`. Si no aparece, se responde 404, con el mismo cuerpo exista o no la finca. | No se valida (requiere comparar dos colecciones). |
| **Fechas de las etapas** | `AAAA-MM-DD`, guardadas a las 05:00 UTC. Ninguna puede ser futura (hora de Colombia), `fecha_fin` ≥ `fecha_inicio`, y `fecha_fin` solo llega al completar la etapa (en «guardar en curso» responde 400). El `fecha_inicio` de cada etapa debe ser ≥ el `fecha_fin` de la anterior (en la venta, ≥ el día de la cata): se revisa con la lectura previa (400 con el error en el campo) y se repite en el filtro del `update_one` (sección 5.1). | No se valida (requiere comparar campos y la hora actual). |
| **Límites de fechas del lote** (paso 2E) | Constantes en `aplicacion/catalogos.py`: cosecha de los últimos 180 días (`ANTIGUEDAD_MAXIMA_COSECHA_DIAS`) y de hasta 7 días (`DURACION_MAXIMA_COSECHA_DIAS`); inicio a lo sumo 1 día (beneficio) o 2 días (secado) después del fin de la etapa anterior (`ESPERA_MAXIMA_DIAS`); duración del beneficio según el proceso (lavado 0–5, honey 0–2, natural 7–60), del secado 1–60 y de la venta 0–90 días (`duracion_dias`); y `dias` o `dias_secado_cereza` a lo sumo 1 día de diferencia con fin − inicio (`TOLERANCIA_DIAS_ETAPA`). 400 con el error en el campo (`flujos.md`, 6.1 E2b, 7 E3b y 9 E4b). La espera se repite en el filtro (`$gte`, sección 5.1); la duración y los días no, porque dependen solo de la petición. Corren al registrar el lote y al guardar o completar una etapa: lo ya guardado no se revalida. Los formularios reciben las mismas cifras con `limites_fechas()` (`data-limites`). | **No se valida.** Lo relativo a «hoy» (antigüedad, no futura) no cabe: el validador no conoce la fecha actual. `$jsonSchema` no compara dos campos; las duraciones y las esperas solo podrían ir en un `$expr` con `$dateDiff`, como `REGLA_KILOS_VENDIDOS`, pero dependen del proceso, un error de `$expr` no dice qué campo falló y, con `validationLevel: "strict"`, cualquier `$set` sobre un documento antiguo fuera de los límites fallaría, incluidas las correcciones por Compass. Mismo criterio que la coherencia de kilos. El esquema sigue validando el tipo `date` y la `fecha_fin` obligatoria de una etapa completada. |
| **Kilos y porcentajes con hasta 2 decimales** | Igual que las hectáreas: se rechaza (400) un valor con más de 2 decimales y se guarda como `double`. | Rangos `minimum`/`maximum`, sin `multipleOf`. |

### 5.1 Transiciones del lote

| Acción | Condición en el filtro del `update_one` | Qué escribe | Estado del lote |
|---|---|---|---|
| Registrar lote | No aplica (es un `insert_one`). | Lote con `cosecha` completada. | `en_proceso` |
| Guardar en curso o completar el beneficio | Dueño, `proceso`, `estado: "en_proceso"`, `etapas.cosecha.estado: "completada"`, `etapas.cosecha.fecha_fin` entre inicio − 1 día e inicio y beneficio inexistente o en curso. | `etapas.beneficio` | `en_proceso` |
| Guardar en curso o completar el secado | Dueño, `proceso`, `estado: "en_proceso"`, `etapas.beneficio.estado: "completada"`, `etapas.beneficio.fecha_fin` entre inicio − 2 días e inicio y secado inexistente o en curso. | `etapas.secado` | `en_proceso`, o `listo_para_cata` al completarlo (misma escritura). |
| Registrar la cata | `estado: "listo_para_cata"` y `cata` inexistente. | `cata` | `catado` |
| Guardar en curso la venta | Dueño, `estado` en `catado` o `en_venta`, `etapas.secado.estado: "completada"`, `cata.fecha` < inicio + 1 día y venta inexistente o en curso. | `etapas.venta` en curso | `en_venta` (misma escritura) |
| Completar la venta | El mismo filtro. | `etapas.venta` completada | `vendido` (misma escritura) |

Cada transición actualiza también `actualizado_en`. Una etapa completada ya no vuelve a `en_curso`.

Guardar y completar usan **el mismo filtro**; lo que cambia es el `$set`. Ejemplo, completar el secado (`aplicacion/servicios/etapas.py`):

```python
inicio = a_fecha_utc(fecha_inicio)                          # 05:00Z del día de Colombia
resultado = db.lotes.update_one(
    {
        "_id": lote_id,
        "productor_id": productor_id,                       # siempre el de la sesión
        "proceso": proceso,                                 # el de la lectura previa
        "estado": "en_proceso",                             # descarta listo_para_cata, catado...
        "etapas.beneficio.estado": "completada",
        "etapas.beneficio.fecha_fin": {                     # orden de las fechas y espera máxima
            "$lte": inicio,
            "$gte": inicio - timedelta(days=ESPERA_MAXIMA_DIAS["secado"]),  # 2 días
        },
        "$or": [
            {"etapas.secado": {"$exists": False}},
            {"etapas.secado.estado": "en_curso"},
        ],
    },
    {"$set": {
        "etapas.secado": secado_validado,                   # dict armado con la lista blanca
        "estado": "listo_para_cata",                        # solo al completar el secado
        "actualizado_en": ahora,
    }},
)
if resultado.matched_count == 0:
    ...  # segunda lectura {_id, productor_id}: 404 si no existe o es ajeno; 409 con el motivo
```

Para el beneficio, el filtro es el mismo con `cosecha` en lugar de `beneficio` y `beneficio` en lugar de `secado`, y el `$set` no cambia `estado`.

Para la venta, el filtro no depende del proceso sino de la cata:

```python
{
    "_id": lote_id,
    "productor_id": productor_id,
    "estado": {"$in": ["catado", "en_venta"]},
    "etapas.secado.estado": "completada",
    "cata.fecha": {"$lt": inicio + timedelta(days=1)},  # hay cata y su día ≤ inicio
    "$or": [
        {"etapas.venta": {"$exists": False}},
        {"etapas.venta.estado": "en_curso"},
    ],
}
```

La cata tiene hora (por ejemplo, 15:30Z) y el inicio es la medianoche de Colombia (05:00Z), así que «inicio ≥ día de la cata» se escribe como `cata.fecha < inicio + 1 día`. El `$set` lleva `etapas.venta` (con `total` si hay kilos y precio), `estado` (`en_venta` al guardar, `vendido` al completar) y `actualizado_en`. La lectura previa trae también `cata.fecha` para el 400 en `fecha_inicio`.

**Antes del `update_one`** hay una lectura previa `{_id, productor_id}`. Sirve para dos cosas: saber el `proceso` (qué lista blanca aplicar) y dar errores 400 por campo (fechas y kilos). **No decide la transición:** si el lote cambió entre la lectura y la escritura, el filtro ya no coincide y no se escribe nada (409).

Volver a guardar una etapa en curso **reemplaza el subdocumento completo**. Por eso el asistente precarga lo ya guardado.

**Mensajes del 409**, elegidos con la segunda lectura, en este orden:
- «El lote ya no está en proceso: sus etapas ya no se pueden cambiar.»
- «Esta etapa ya está completada y no se puede cambiar.»
- «Primero completa la cosecha.» o «Primero completa el beneficio.»
- «La etapa anterior cambió. Recarga e inténtalo otra vez.» (la fecha de fin de la etapa anterior cambió entre la lectura y la escritura)

**Mensajes del 409 de la venta**, en este orden:
- «Esta etapa ya está completada y no se puede cambiar.» (venta completada o lote `vendido`)
- «Primero la cata: el lote todavía no tiene cata.» (sin cata, o el lote en proceso o listo para cata)
- «La cata cambió. Recarga e inténtalo otra vez.» (la fecha de la cata cambió entre la lectura y la escritura)

**Registrar la cata** (`aplicacion/servicios/catas.py`) no tiene lectura previa: la validación no depende del lote. El filtro es `{_id, estado: "listo_para_cata", cata: {$exists: false}}` y el `$set` lleva `cata`, `estado: "catado"` y `actualizado_en` (igual a `cata.fecha`). No hay asignación: cualquier catador puede catar cualquier lote listo, y si dos guardan a la vez, solo uno coincide con el filtro. Si no coincide, una segunda lectura `{_id}` elige la respuesta, sin datos del lote en el mensaje:
- no existe: 404 «No se encontró el lote.»;
- ya tiene cata: 409 «Este lote ya fue catado.»;
- otro estado (por ejemplo, en proceso): 409 «Este lote no está listo para cata.».

**Consecuencia para las pantallas:** «Registrar etapa» elige entre «Sigue en curso» y «Ya terminó» en el paso «Datos», porque la fecha de fin solo aparece al completar. «Confirmar» muestra solo el botón que corresponde: «Guardar en curso» o «Completar etapa». El detalle del lote envía `etapa_registrable` (`"beneficio"`, `"secado"`, `"venta"` o `null`) para mostrar el botón «Registrar etapa». Solo es distinto de `null` para el dueño: con el lote `en_proceso` es el beneficio o el secado; con el lote `catado` o `en_venta`, la venta.

### 5.2 Generación del código del lote

```python
anio = ahora_colombia.year
contador = db.contadores.find_one_and_update(
    {"_id": f"lotes-{anio}"},
    {"$inc": {"valor": 1}},
    upsert=True,
    return_document=ReturnDocument.AFTER,
)
codigo = f"CAU-{anio}-{contador['valor']:04d}"
```

- **Es atómico:** si dos productores guardan al mismo tiempo, MongoDB incrementa el contador dos veces y cada uno recibe un número distinto. Calcular «el mayor código + 1» con una consulta no sería seguro.
- **Se reinicia cada año,** porque el año forma parte del código y del `_id` del contador.
- **Nunca se reutiliza un número.** Si se borra un lote, su número queda como hueco. Así un código impreso en un saco nunca puede apuntar a otro lote.
- **Defensa final:** el índice único sobre `codigo`.
- **Paso «Confirmar» de «Registrar lote»:** la pantalla muestra «Código que se asignará» leyendo `valor + 1` sin incrementar el contador. El código definitivo se asigna al guardar; si otro lote se guardó en medio, puede ser el siguiente número.
- **Carrera al crear el contador:** si dos registros del primer lote del año llegan a la vez, los dos `upsert` intentan insertar `lotes-AAAA` y uno falla con `DuplicateKeyError` sobre `_id`. Ese reintenta una vez: el documento ya existe y el `$inc` le da el número siguiente.
- **El número se pide después de validar.** Un registro rechazado (datos inválidos o finca ajena) no gasta número.
- **Límite:** 9.999 lotes por año, de sobra para una cooperativa. El validador de `contadores` impide pasar de ahí, y el backend responde 409 («Se alcanzó el máximo de 9.999 lotes de este año.»).
- **Datos de demostración (excepción):** los 30 lotes demo tienen códigos fijos, `CAU-2026-0002` a `CAU-2026-0031` en orden de `creado_en`, sin importar la fecha, y la carga deja `lotes-2026` en 31 como mínimo. El reinicio de los datos borra y vuelve a crear esos lotes con los mismos códigos, y baja cada contador que solo gastó la demo: a 31 en 2026 y a 0 en los demás años, siempre que no haya lotes de otros productores de ese año. Es la única excepción a «nunca se reutiliza un número», y solo afecta números de lotes demo (`flujos.md`, sección 10.3; `despliegue.md`, paso 8).

### 5.3 Borrado y desactivación

- **Eliminar lote:** es un borrado físico (`delete_one`). La confirmación del diseño dice «no se puede deshacer». **Solo lo hace el productor dueño**, y solo mientras el lote no tenga cata ni venta. La condición completa va en el filtro, para que el borrado sea atómico (nunca se lee y luego se borra):

  ```python
  resultado = db.lotes.delete_one({
      "_id": lote_id,
      "productor_id": usuario["productor_id"],
      "cata": {"$exists": False},
      "etapas.venta": {"$exists": False},
  })
  ```

  Si `deleted_count == 0`, se busca `{_id, productor_id}` solo para elegir la respuesta: 404 si no existe o es ajeno, 409 («Este lote ya tiene cata o venta y no se puede eliminar.») si existe. El detalle envía `se_puede_eliminar`, que es falso para el administrador y para cualquiera que no sea el dueño.
- **El administrador no elimina lotes** (403): su acceso a lotes es de solo lectura. Un caso excepcional (por ejemplo, un lote con cata registrado por error) lo corrige la cooperativa por Compass con el usuario `bitacora_admin`, como la cédula (sección 5.4), dejando constancia de qué se borró y por qué.
- **La cata no se corrige ni se borra en la app.** Es un registro de calidad hecho por alguien distinto al productor. Si se registró por error, la cooperativa la corrige por Compass con `bitacora_admin` (por ejemplo, `$unset` de `cata` y `estado` de vuelta a `listo_para_cata`, solo si el lote no tiene venta), dejando constancia de qué cambió y por qué.
- **Usuarios y productores:** no se borran, se desactivan (`activo: false`), para no dejar lotes huérfanos. Al desactivar el usuario de un productor, el backend marca también `productores.activo = false`, y lo revierte al activarlo. Las dos escrituras van en una transacción (sección 5.5).
- **Fincas:** los diseños no tienen opción de borrarlas ni de desactivarlas, solo de editarlas, y la app no lo implementa. Una finca con lotes es parte de la historia de esos lotes.

### 5.4 Corregir una cédula cuando el productor ya tiene fincas o lotes

**Por qué no se hace desde la app.** Con fincas o lotes, la cédula ya identifica al productor ante compradores y certificadoras: los lotes vendidos y los registros de trazabilidad (EUDR) se apoyan en ella. Un cambio desde un formulario sería demasiado fácil de hacer por error y no dejaría constancia. Por eso la app lo impide (409) y la corrección es un procedimiento aparte, hecho a conciencia y con registro.

**Quién lo hace:** una persona de la cooperativa con acceso a Compass, conectada con la URI de **`bitacora_admin`** (nunca con `bitacora_app`, ver `despliegue.md`).

1. **Soporte.** Tener a mano la copia de la cédula del productor que demuestra el número correcto.
2. **Ubicar el productor.** En Compass, colección `productores`, filtrar por la cédula errada (`{ documento: "10614812" }`) o por el nombre (`{ nombre: /Aurelio Muñoz/i }`) y anotar su `_id`.
3. **Comprobar que la cédula correcta no exista:** `{ documento: "10614821" }` debe devolver 0 documentos. Si existe, hay un productor duplicado y el caso se revisa antes de seguir.
4. **Editar solo `documento`** y guardar. El validador `$jsonSchema` rechaza un formato inválido y el índice único `productores_documento_unico` rechaza un duplicado. En mongosh:
   ```js
   db.productores.updateOne(
     { _id: ObjectId("6650a1f0c2b7e4a1d0000101"), documento: "10614812" },  // exige la cédula errada
     { $set: { documento: "10614821" } }
   )  // debe responder matchedCount: 1, modifiedCount: 1
   ```
5. **Dejar registro** en la bitácora de correcciones de la cooperativa (fuera de la base, porque el validador usa `additionalProperties: false` y no admite campos de auditoría en el productor): fecha y hora, quién lo hizo, `_id` del productor, últimos 4 dígitos antes y después, motivo y referencia del soporte.

**Nada más que actualizar:** `origen` de los lotes copia el nombre del productor, pero no su cédula (sección 3.4), y `usuarios` se une por `productor_id`.

### 5.5 Transacciones

**Regla:** se usa una transacción solo cuando una operación escribe en más de un documento y tiene que quedar todo o nada. Lo que escribe un solo documento sigue con la condición completa en el filtro (`update_one`, `delete_one`, `find_one_and_update`), que ya es atómico y es más barato.

**Qué operaciones la usan:**

| Operación | Escrituras | Qué evita |
|---|---|---|
| Desactivar o activar un productor (`productores.cambiar_estado`) | `productores.activo` y, si tiene cuenta, `usuarios.activo` más `version_sesion` +1 y el borrado de sus `sesiones` al desactivar | Un productor desactivado con la cuenta activa y las sesiones abiertas, o al revés. |
| Desactivar o activar un usuario (`usuarios.cambiar_estado`) | `usuarios.activo` (+ `version_sesion` y el borrado de sus `sesiones` al desactivar) y, si es productor, `productores.activo` | Lo mismo, en el orden inverso. |

**Cómo se hace** (`aplicacion/utilidades/transacciones.py`, `en_transaccion(bd, operacion)`):

- La sesión sale de `bd.client.start_session()`, así que los servicios no cambian de firma, y `session.with_transaction(...)` corre la operación. Esta reintenta solo los errores que el driver marca como transitorios (`TransientTransactionError`, `UnknownTransactionCommitResult`); por eso la operación vuelve a leer todo con `session=` y se puede repetir.
- Las lecturas que deciden la respuesta (existe o no, es demo, último administrador) y los filtros atómicos de siempre (`_filtro_protegido` del principal, `FILTRO_NO_DEMO`) van **dentro** de la transacción. Un 404, 403 o 409 se lanza dentro: aborta la transacción y llega igual que antes.
- Un MongoDB standalone responde con el código 20 (IllegalOperation). `en_transaccion` lo convierte en un **503 `sin_transacciones`** con mensaje genérico, y el motivo exacto va al registro del servidor (`despliegue.md`, «Problemas conocidos»). Atlas y el CI son replica set; en local se configura uno de un nodo.

**Qué no la usa y por qué:**

- **Crear un lote** (contador + `insert_one`, sección 5.2): un número perdido queda como hueco por diseño, y meter el contador en la transacción solo agregaría conflictos de escritura sobre un documento muy disputado.
- **Reiniciar la demostración** (`delete_many` + `insert_many` + contadores) y `cargar_demostracion`: son idempotentes; si fallan a medias, se vuelven a correr.
- **Crear el usuario de un productor:** una sola escritura; el índice único parcial de `productor_id` evita la doble cuenta.
- **Etapas, venta, cata, eliminar un lote, fincas, editar y restablecer usuarios, cambiar la contraseña, el inicio de sesión y el candado de `control_demo`:** un solo documento con la condición en el filtro.
- **Borrar las `sesiones` al cambiar la contraseña o el correo, o al restablecerla:** va después de subir `version_sesion`, sin transacción. Si el borrado fallara, los documentos ya no valen por la versión copiada (sección 2.8) y el TTL los borra a las 8 horas.

**Límite conocido (*write skew*):** la transacción usa aislamiento de instantánea, que detecta dos escrituras sobre el **mismo** documento, pero no dos que leen lo mismo y escriben documentos distintos. Por eso no impide que dos administradores se desactiven entre sí a la vez y no quede ninguno activo, ni que se cree la cuenta de un productor mientras otro administrador lo desactiva. Son casos de muy baja probabilidad en una cooperativa y se corrigen por Compass con `bitacora_admin`.

---

## 6. Validadores `$jsonSchema`

**Dónde están:**

| Qué | Dónde |
|---|---|
| Validadores en Python (la fuente) | `aplicacion/esquemas/`, un módulo por colección, más `tipos.py` con las piezas comunes. |
| Script que los aplica | `herramientas/crear_colecciones.py`. |
| Copia exportada en JSON, para verla o pegarla en Compass | `base_de_datos/validadores/*.json`. La genera el script; no se edita a mano. |

Todas las colecciones se crean con:

```python
db.create_collection(nombre, validator=validador, validationLevel="strict", validationAction="error")
```

Cada esquema usa `additionalProperties: false` en la raíz. Por eso **`_id` se declara en `properties` de todas las colecciones**: si no se declara, MongoDB rechaza cualquier inserción.

En los fragmentos, `ENTERO` significa `["int", "long"]` y `DECIMAL` significa `["int", "long", "double"]`. En el script de creación serán constantes de Python. Las listas largas (municipios y variedades) se toman de las constantes del backend.

### 6.1 `usuarios`

```js
{ $jsonSchema: {
  bsonType: "object",
  required: ["nombre", "correo", "hash_contrasena", "rol", "activo",
             "debe_cambiar_contrasena", "intentos_fallidos", "version_sesion", "creado_en"],
  additionalProperties: false,
  properties: {
    _id:                     { bsonType: "objectId" },
    nombre:                  { bsonType: "string", minLength: 3, maxLength: 80 },
    correo:                  { bsonType: "string", maxLength: 254, pattern: "^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$" },
    hash_contrasena:         { bsonType: "string", minLength: 20 },
    rol:                     { enum: ["administrador", "productor", "catador"] },
    productor_id:            { bsonType: "objectId" },
    activo:                  { bsonType: "bool" },
    debe_cambiar_contrasena: { bsonType: "bool" },
    intentos_fallidos:       { bsonType: ENTERO, minimum: 0 },
    version_sesion:          { bsonType: ENTERO, minimum: 0 },
    bloqueado_hasta:         { bsonType: ["date", "null"] },
    ultimo_ingreso:          { bsonType: ["date", "null"] },
    creado_en:               { bsonType: "date" },
    es_demo:                 { bsonType: "bool" }        // opcional: solo las cuentas de demostración
  },
  anyOf: [
    { properties: { rol: { enum: ["productor"] } }, required: ["productor_id"] },
    { properties: { rol: { enum: ["administrador", "catador"] } }, not: { required: ["productor_id"] } }
  ]
} }
```

### 6.2 `productores`

```js
{ $jsonSchema: {
  bsonType: "object",
  required: ["nombre", "documento", "municipio", "telefono", "activo", "creado_en"],
  additionalProperties: false,
  properties: {
    _id:       { bsonType: "objectId" },
    nombre:    { bsonType: "string", minLength: 3, maxLength: 80 },
    documento: { bsonType: "string", pattern: "^[0-9]{6,10}$" },
    municipio: { enum: MUNICIPIOS_CAUCA },
    telefono:  { bsonType: "string", pattern: "^3[0-9]{9}$" },
    activo:    { bsonType: "bool" },
    creado_en: { bsonType: "date" }
  }
} }
```

### 6.3 `fincas`

```js
{ $jsonSchema: {
  bsonType: "object",
  required: ["productor_id", "nombre", "vereda", "municipio", "altura_msnm",
             "hectareas_cafe", "variedades", "creado_en"],
  additionalProperties: false,
  properties: {
    _id:            { bsonType: "objectId" },
    productor_id:   { bsonType: "objectId" },
    nombre:         { bsonType: "string", minLength: 2, maxLength: 80 },
    vereda:         { bsonType: "string", minLength: 2, maxLength: 80 },
    municipio:      { enum: MUNICIPIOS_CAUCA },
    altura_msnm:    { bsonType: ENTERO, minimum: 1200, maximum: 2300 },
    hectareas_cafe: { bsonType: DECIMAL, minimum: 0.1, maximum: 50 },
    variedades:     { bsonType: "array", minItems: 1, maxItems: 5, uniqueItems: true,
                      items: { enum: VARIEDADES } },
    creado_en:      { bsonType: "date" }
  }
} }
```

### 6.4 `lotes`

El validador combina el `$jsonSchema` con un `$expr`. El `$expr` resuelve la única regla que compara dos campos del mismo documento: los kg vendidos contra los kg disponibles.

```js
{ $and: [
  { $jsonSchema: ESQUEMA_LOTE },
  { $expr: { $or: [
      { $eq: [ { $type: "$etapas.venta.kg_vendidos" }, "missing" ] },
      { $lte: [ "$etapas.venta.kg_vendidos", "$etapas.secado.kg_pergamino_seco" ] }
  ] } }
] }
```

Si `kg_vendidos` existe y `kg_pergamino_seco` no, la comparación da falso y la escritura se rechaza.

`ESQUEMA_LOTE`:

```js
{
  bsonType: "object",
  required: ["codigo", "productor_id", "finca_id", "origen", "variedad", "proceso",
             "estado", "etapas", "creado_en", "actualizado_en"],
  additionalProperties: false,
  properties: {
    _id:          { bsonType: "objectId" },
    codigo:       { bsonType: "string", pattern: "^CAU-[0-9]{4}-[0-9]{4}$" },
    productor_id: { bsonType: "objectId" },
    finca_id:     { bsonType: "objectId" },
    origen: {
      bsonType: "object",
      required: ["finca", "vereda", "municipio", "altura_msnm", "productor"],
      additionalProperties: false,
      properties: {
        finca:       { bsonType: "string", maxLength: 80 },
        vereda:      { bsonType: "string", maxLength: 80 },
        municipio:   { enum: MUNICIPIOS_CAUCA },
        altura_msnm: { bsonType: ENTERO },
        productor:   { bsonType: "string", maxLength: 80 }
      }
    },
    variedad: { enum: VARIEDADES },
    proceso:  { enum: ["lavado", "honey", "natural"] },
    estado:   { enum: ["en_proceso", "listo_para_cata", "catado", "en_venta", "vendido"] },

    etapas: {
      bsonType: "object",
      required: ["cosecha"],
      additionalProperties: false,
      dependencies: {                      // orden de las etapas
        beneficio: ["cosecha"],
        secado:    ["beneficio"],
        venta:     ["secado"]
      },
      properties: {

        cosecha: {
          bsonType: "object",
          required: ["estado", "fecha_inicio", "fecha_fin", "kg_cereza", "porcentaje_madura"],
          additionalProperties: false,
          properties: {
            estado:            { enum: ["completada"] },
            fecha_inicio:      { bsonType: "date" },
            fecha_fin:         { bsonType: "date" },
            kg_cereza:         { bsonType: DECIMAL, minimum: 0, exclusiveMinimum: true, maximum: 100000 },
            porcentaje_madura: { bsonType: DECIMAL, minimum: 0, maximum: 100 }
          }
        },

        beneficio: {                       // los campos propios los define el oneOf
          bsonType: "object",
          required: ["estado", "fecha_inicio"],
          properties: {
            estado:       { enum: ["en_curso", "completada"] },
            fecha_inicio: { bsonType: "date" },
            fecha_fin:    { bsonType: "date" }
          }
        },

        secado: {
          bsonType: "object",
          required: ["estado", "fecha_inicio"],
          additionalProperties: false,
          properties: {
            estado:            { enum: ["en_curso", "completada"] },
            fecha_inicio:      { bsonType: "date" },
            fecha_fin:         { bsonType: "date" },
            metodo:            { enum: ["marquesina", "patio", "secador_mecanico"] },
            dias:              { bsonType: ENTERO, minimum: 1, maximum: 60 },
            humedad_final:     { bsonType: DECIMAL, minimum: 0, maximum: 100 },
            kg_pergamino_seco: { bsonType: DECIMAL, minimum: 0, exclusiveMinimum: true, maximum: 100000 }
          },
          anyOf: [
            { properties: { estado: { enum: ["en_curso"] } } },
            { properties: { estado: { enum: ["completada"] },
                            humedad_final: { minimum: 10, maximum: 12 } },
              required: ["fecha_fin", "metodo", "dias", "humedad_final", "kg_pergamino_seco"] }
          ]
        },

        venta: {
          bsonType: "object",
          required: ["estado", "fecha_inicio"],
          additionalProperties: false,
          properties: {
            estado:       { enum: ["en_curso", "completada"] },
            fecha_inicio: { bsonType: "date" },
            fecha_fin:    { bsonType: "date" },
            comprador:    { bsonType: "string", minLength: 2, maxLength: 120 },
            kg_vendidos:  { bsonType: DECIMAL, minimum: 0, exclusiveMinimum: true, maximum: 100000 },
            precio_kg:    { bsonType: ENTERO, minimum: 1, maximum: 1000000 },
            total:        { bsonType: ENTERO, minimum: 0 }
          },
          anyOf: [
            { properties: { estado: { enum: ["en_curso"] } } },
            { properties: { estado: { enum: ["completada"] } },
              required: ["fecha_fin", "comprador", "kg_vendidos", "precio_kg", "total"] }
          ]
        }
      }
    },

    cata: {
      bsonType: "object",
      required: ["puntaje", "clasificacion", "notas", "catador_id", "catador_nombre", "fecha"],
      additionalProperties: false,
      properties: {
        puntaje:        { bsonType: DECIMAL, minimum: 0, maximum: 100 },
        clasificacion:  { enum: ["no_especial", "muy_bueno", "excelente", "excepcional"] },
        notas:          { bsonType: "array", maxItems: 6, uniqueItems: true, items: { enum: NOTAS_SABOR } },
        observaciones:  { bsonType: "string", maxLength: 1000 },
        catador_id:     { bsonType: "objectId" },
        catador_nombre: { bsonType: "string", maxLength: 80 },
        fecha:          { bsonType: "date" }
      }
    },

    creado_en:      { bsonType: "date" },
    actualizado_en: { bsonType: "date" }
  },

  // ===== Esquema flexible del Beneficio: una rama por proceso =====
  oneOf: [

    { properties: {
        proceso: { enum: ["lavado"] },
        etapas: { properties: { beneficio: {
          additionalProperties: false,
          properties: {
            estado:              { enum: ["en_curso", "completada"] },
            fecha_inicio:        { bsonType: "date" },
            fecha_fin:           { bsonType: "date" },
            kg_pergamino_humedo: { bsonType: DECIMAL, minimum: 0, exclusiveMinimum: true, maximum: 100000 },
            horas_fermentacion:  { bsonType: ENTERO, minimum: 1, maximum: 120 },
            tipo_tanque:         { enum: ["baldosa", "plastico", "acero_inoxidable"] },
            numero_lavadas:      { bsonType: ENTERO, minimum: 1, maximum: 10 },
            porcentaje_flotes:   { bsonType: DECIMAL, minimum: 0, maximum: 100 }
          },
          anyOf: [
            { properties: { estado: { enum: ["en_curso"] } } },
            { properties: { estado: { enum: ["completada"] } },
              required: ["fecha_fin", "horas_fermentacion", "tipo_tanque",
                         "numero_lavadas", "porcentaje_flotes"] }
          ]
        } } }
    } },

    { properties: {
        proceso: { enum: ["honey"] },
        etapas: { properties: { beneficio: {
          additionalProperties: false,
          properties: {
            estado:              { enum: ["en_curso", "completada"] },
            fecha_inicio:        { bsonType: "date" },
            fecha_fin:           { bsonType: "date" },
            kg_pergamino_humedo: { bsonType: DECIMAL, minimum: 0, exclusiveMinimum: true, maximum: 100000 },
            tipo_honey:          { enum: ["amarillo", "rojo", "negro"] },
            porcentaje_mucilago: { bsonType: DECIMAL, minimum: 0, maximum: 100 }
          },
          anyOf: [
            { properties: { estado: { enum: ["en_curso"] } } },
            { properties: { estado: { enum: ["completada"] } },
              required: ["fecha_fin", "tipo_honey", "porcentaje_mucilago"] }
          ]
        } } }
    } },

    { properties: {
        proceso: { enum: ["natural"] },
        etapas: { properties: { beneficio: {
          additionalProperties: false,
          properties: {
            estado:               { enum: ["en_curso", "completada"] },
            fecha_inicio:         { bsonType: "date" },
            fecha_fin:            { bsonType: "date" },
            dias_secado_cereza:   { bsonType: ENTERO, minimum: 1, maximum: 60 },
            metodo_secado_cereza: { enum: ["camas_africanas", "marquesina", "patio"] }
          },
          anyOf: [
            { properties: { estado: { enum: ["en_curso"] } } },
            { properties: { estado: { enum: ["completada"] } },
              required: ["fecha_fin", "dias_secado_cereza", "metodo_secado_cereza"] }
          ]
        } } }
    } }
  ]
}
```

### 6.5 `contadores`

```js
{ $jsonSchema: {
  bsonType: "object",
  required: ["_id", "valor"],
  additionalProperties: false,
  properties: {
    _id:   { bsonType: "string", pattern: "^lotes-[0-9]{4}$" },
    valor: { bsonType: ENTERO, minimum: 0, maximum: 9999 }
  }
} }
```

### 6.6 Pruebas del validador

Las pruebas están en `pruebas/test_base_de_datos.py` y corren contra una base aparte, `bitacora_cafetera_pruebas`. Insertan los ejemplos de este documento, que deben pasar, y estos casos, que deben fallar con el código 121 (`DocumentValidationFailure`). Además, cada campo de kilos en 0 debe fallar.

| Caso inválido | Regla que lo rechaza |
|---|---|
| Lote `lavado` con `etapas.beneficio.tipo_honey` | `oneOf` del beneficio |
| Lote `natural` con `horas_fermentacion` | `oneOf` del beneficio |
| Lote con `secado` pero sin `beneficio` | `dependencies` |
| Secado `completada` con `humedad_final: 13.4` | `anyOf` del secado |
| Venta con `kg_vendidos: 300` y `kg_pergamino_seco: 248` | `$expr` |
| `codigo: "CAU-26-147"` | `pattern` |
| `cata.puntaje: 101` | `maximum` |
| Usuario `catador` con `productor_id` | `anyOf` del rol |
| Cualquier documento con un campo extra, como `{"$where": ...}` o `es_admin: true` | `additionalProperties: false` |
| `control_demo` con otro `_id`, sin `en_curso` o con una fecha como texto | `enum`, `required` y `bsonType` |
| `sesiones` con `ip` o `user_agent`, un `navegador` vacío o de más de 60 caracteres, o `version_sesion` negativa | `additionalProperties`, `minLength`/`maxLength` y `minimum` (`pruebas/test_sesiones.py`) |

### 6.7 `control_demo`

```js
{ $jsonSchema: {
  bsonType: "object",
  required: ["_id", "en_curso"],
  additionalProperties: false,
  properties: {
    _id:             { bsonType: "string", enum: ["reinicio"] },
    en_curso:        { bsonType: "bool" },
    en_curso_desde:  { bsonType: "date" },
    ultimo_reinicio: { bsonType: "date" }
  }
} }
```

### 6.8 `sesiones`

```js
{ $jsonSchema: {
  bsonType: "object",
  required: ["_id", "usuario_id", "version_sesion", "inicio", "ultima_actividad", "navegador"],
  additionalProperties: false,
  properties: {
    _id:              { bsonType: "objectId" },
    usuario_id:       { bsonType: "objectId" },
    version_sesion:   { bsonType: ENTERO, minimum: 0 },
    inicio:           { bsonType: "date" },
    ultima_actividad: { bsonType: "date" },
    navegador:        { bsonType: "string", minLength: 1, maxLength: 60 }
  }
} }
```

---

## 7. Índices

| Colección | Nombre | Índice | Opciones | Para qué sirve |
|---|---|---|---|---|
| `usuarios` | `usuarios_correo_unico` | `{correo: 1}` | único | Inicio de sesión; no puede haber correos repetidos. |
| `usuarios` | `usuarios_productor_unico` | `{productor_id: 1}` | único y parcial: `{productor_id: {$exists: true}}` | Cada productor tiene como máximo una cuenta. Los administradores y catadores no tienen el campo y no chocan entre sí. |
| `productores` | `productores_documento_unico` | `{documento: 1}` | único | Cédulas sin repetir; búsqueda exacta por documento. |
| `fincas` | `fincas_productor_nombre_unico` | `{productor_id: 1, nombre: 1}` | único, `collation: {locale: "es", strength: 1}` | «Mis fincas» y la lista de fincas al registrar un lote. Un productor no puede tener dos fincas con el mismo nombre, sin distinguir mayúsculas ni tildes («La Esperanza» = «la esperanza» = «La Ésperanza»). En la intercalación española la ñ es otra letra, así que «Peña» y «Pena» no chocan. La lista se ordena con la misma intercalación. |
| `lotes` | `lotes_codigo_unico` | `{codigo: 1}` | único | Búsqueda por código y defensa final del consecutivo. |
| `lotes` | `lotes_productor_actividad` | `{productor_id: 1, actualizado_en: -1}` | | «Mis lotes» y panel del productor, ordenados por última actividad. |
| `lotes` | `lotes_estado_actividad` | `{estado: 1, actualizado_en: -1}` | | Filtro por estado de la lista del administrador, catas pendientes y lotes activos. |
| `lotes` | `lotes_municipio` | `{"origen.municipio": 1}` | | Filtro por municipio y reporte por municipio. |
| `lotes` | `lotes_proceso` | `{proceso: 1}` | | Filtro por proceso y reporte de precio por proceso. |
| `lotes` | `lotes_catador` | `{"cata.catador_id": 1}` | | «Catas realizadas» de cada catador y el conteo «Tus catas» de su panel (8.5). |
| `lotes` | `lotes_cata_fecha` | `{"cata.fecha": 1}` | | Reportes por rango de fechas de cata: puntaje por municipio (8.1) y notas por proceso (8.7). Desde el paso 7a. |
| `lotes` | `lotes_venta_fecha` | `{"etapas.venta.fecha_fin": 1}` | | Reportes por rango de fechas de venta: kilos por mes (8.2) y precio por proceso (8.3). `fecha_fin` solo existe con la venta completada. Desde el paso 7a. |
| `sesiones` | `sesiones_usuario` | `{usuario_id: 1, inicio: -1}` | | «Sesiones activas» del Perfil y el borrado de todas las sesiones de un usuario (2.8). |
| `sesiones` | `sesiones_inicio_ttl` | `{inicio: 1}` | TTL: `expireAfterSeconds: 28800` | Borra cada sesión 8 horas después de `inicio`, la duración real de la sesión (`DURACION_SESION`). MongoDB borra con retraso, así que la validación también filtra por `inicio` (2.8). Si cambia la duración, el script recrea el índice. |

Los índices están definidos en `aplicacion/esquemas/indices.py`. El script los crea con estos nombres y genera la versión en mongosh, `base_de_datos/indices/crear_indices.js`. Si un índice ya existe con otras opciones (por ejemplo, `fincas_productor_nombre_unico` sin `collation`, como estaba antes del paso 4b, o el TTL con otro `expireAfterSeconds`), el script lo borra y lo vuelve a crear, y lo informa como «recreado». Si en ese momento hubiera dos fincas del mismo productor cuyo nombre solo difiere en mayúsculas o tildes, la recreación fallaría por duplicado, y habría que corregir una de las dos antes.

Con el volumen esperado (cientos de lotes), MongoDB respondería rápido aun sin índices. Los índices de apoyo siguen los patrones de consulta reales de las pantallas, como pide la sección 4.10 de la propuesta. Los **únicos** sí son indispensables, porque garantizan reglas de negocio.

---

## 8. Reportes: preguntas de negocio y pipelines

Los reportes (pantalla «Reportes», capturas 34 y 35) son pipelines de agregación sobre `lotes`, implementados en `aplicacion/servicios/reportes.py` (paso 7a). Cada pipeline se arma con una función `pipeline_*`, y la misma función genera su archivo en `base_de_datos/consultas/` para correrlo en mongosh o Compass durante la presentación:

| Reporte | Función | Archivo |
|---|---|---|
| 8.1 Puntaje por municipio | `pipeline_puntaje_por_municipio` | `puntaje_por_municipio.js` |
| 8.2 Kilos vendidos por mes | `pipeline_kilos_por_mes` | `kilos_por_mes.js` |
| 8.3 Precio por proceso | `pipeline_precio_por_proceso` | `precio_por_proceso.js` |
| 8.4 Lotes por estado | `pipeline_lotes_por_estado` | `lotes_por_estado.js` |
| 8.5 Panel (`$facet`) | `pipeline_panel` | `panel.js` |
| 8.7 Notas por proceso | `pipeline_notas_por_proceso` | `notas_por_proceso.js` |

Los `.js` se regeneran con `python -m herramientas.crear_colecciones --solo-exportar` (`herramientas/exportar_consultas.py`). Las funciones se llaman con marcadores en lugar de los valores, así que las fechas (`desde` y `hasta_exclusivo`, o `inicio_mes` e `inicio_mes_siguiente` en el panel) y `...alcance` quedan como variables de mongosh al inicio del archivo. Cada archivo termina con `printjson(db.lotes.aggregate(pipeline).toArray())`. El arreglo `pipeline` también se puede pegar en la pestaña Aggregations de Compass. La prueba `test_consultas_exportadas_al_dia` (`pruebas/test_reportes.py`) falla si el archivo y la app dejan de coincidir.

**API:** `GET /api/reportes?desde=AAAA-MM-DD&hasta=AAAA-MM-DD`, solo lectura, para el administrador y el productor. El catador recibe 403: sus cifras, siempre a ciegas, están en sus propias pantallas. La página es `/reportes` (`plantillas/reportes.html` y `js/paginas/reportes.js`). No tiene gráficas: las capturas solo muestran tablas, y la propuesta deja fuera las «gráficas elaboradas».

### Reglas comunes

- **Alcance por rol, dentro del pipeline:**
  - El primer paso de cada pipeline es un `$match` que empieza con `alcance`.
  - Para el administrador, `alcance = {}`.
  - Para el productor, `alcance = {"productor_id": <de la sesión>}`. Nunca sale de la URL: cualquier parámetro que no sea `desde` o `hasta` responde 400.
- **Rango de fechas:**
  - El backend valida `desde` y `hasta` como fechas y arma `desde` y `hasta_exclusivo` (el día siguiente a «hasta»), en UTC, a partir de la medianoche de Colombia (05:00Z).
  - Sin parámetros, el rango va del día 1 del mes de hace cinco meses hasta hoy: seis meses de calendario, como la captura 34 (1 jun – 19 nov).
  - `hasta` no puede ser futura, y `desde` no puede ser posterior a `hasta` (400 en el campo).
- **Zona horaria:** `$year` y `$month` usan `timezone: "-05:00"`, el mismo desfase fijo de `aplicacion/utilidades/fechas.py`. Colombia no tiene horario de verano, y así no se depende de la base de zonas horarias del servidor.
- **Redondeo explícito, con 0,5 hacia arriba:**
  - `$round` de MongoDB redondea al par («banker's rounding»): 85,005 → 85,00 y 300,5 → 300.
  - El proyecto redondea con `ROUND_HALF_UP`, igual que el total de la venta. Por eso los pipelines devuelven **sumas y conteos exactos**, y Python divide y redondea con `Decimal`.
  - Antes de dividir, cada suma de valores con 2 decimales se cuantiza a la centésima, para que el ruido binario del `double` (172.00999…) no cambie el redondeo.
  - Puntajes, a 2 decimales. Kilos, a entero. Precios, a pesos enteros. Porcentajes, a entero por el método del mayor residuo, para que sumen 100 (8.4).
- **Totales:** la fila «Todos» o «Total» se calcula en Python con las mismas sumas de las filas: el promedio total se pondera por número de lotes (8.1) o por kilos (8.3), no es un promedio de promedios.
- **Lotes vendidos:** siguen contando. 8.1 y 8.7 filtran por la fecha de la cata, no por el estado. 8.2 y 8.3, por la venta completada. 8.4 incluye `vendido`.

**Resumen de `explain()`** (MongoDB 7.0.43 local, datos de `pruebas/test_reportes.py`: 10 lotes, 7 de Aurelio, rango 1 jun – 19 nov 2026). La prueba `test_cada_pipeline_usa_un_indice` exige `IXSCAN`, sin `COLLSCAN`, con el índice esperado, para cada reporte y cada rol.

| Reporte | Rol | Plan ganador | Claves / docs examinados / devueltos |
|---|---|---|---|
| 8.1 | administrador | `IXSCAN lotes_cata_fecha` → `FETCH` | 5 / 5 / 5 |
| 8.1 | productor | `IXSCAN lotes_cata_fecha` → `FETCH` (filtra `productor_id`) | 5 / 5 / 3 |
| 8.2 y 8.3 | administrador | `IXSCAN lotes_venta_fecha` → `FETCH` | 5 / 5 / 5 |
| 8.2 y 8.3 | productor | `IXSCAN lotes_venta_fecha` → `FETCH` (filtra `productor_id`) | 5 / 5 / 4 |
| 8.4 | administrador | `IXSCAN lotes_estado_actividad` → `PROJECTION_COVERED` | 10 / **0** / 10 |
| 8.4 | productor | `IXSCAN lotes_productor_actividad` → `FETCH` | 7 / 7 / 7 |
| 8.7 | administrador | `IXSCAN lotes_cata_fecha` → `FETCH` | 5 / 5 / 5 |
| 8.7 | productor | `IXSCAN lotes_cata_fecha` → `FETCH` (filtra `productor_id`) | 5 / 5 / 3 |

Notas sobre los planes:
- **El productor con rango de fechas:** el planificador puede elegir `lotes_cata_fecha`/`lotes_venta_fecha` o `lotes_productor_actividad`. Las dos son `IXSCAN`, y con más datos elegirá el más selectivo. La prueba acepta cualquiera de los dos.
- **8.4 del administrador:** la consulta es **cubierta**. El conteo sale del índice sin leer ningún documento.

### 8.1 ¿Qué municipio saca mejor puntaje?

Puntaje promedio por municipio, solo de los lotes catados en el rango (también los vendidos). Índice: `lotes_cata_fecha`.

```python
[
    {"$match": {**alcance, "cata.fecha": {"$gte": desde, "$lt": hasta_exclusivo}}},
    {"$group": {
        "_id": "$origen.municipio",
        "lotes_catados": {"$sum": 1},
        "suma_puntajes": {"$sum": "$cata.puntaje"},
    }},
    {"$project": {
        "_id": 0,
        "municipio": "$_id",
        "lotes_catados": 1,
        "suma_puntajes": 1,
        # Sin redondear: sirve para ordenar y para leerlo en Compass.
        "puntaje_promedio": {"$divide": ["$suma_puntajes", "$lotes_catados"]},
    }},
    {"$sort": {"puntaje_promedio": -1, "municipio": 1}},
]
```

- **Python:** `promedio = (suma cuantizada ÷ lotes)` a 2 decimales con 0,5 hacia arriba. Las filas se ordenan por el promedio mostrado (desempate por municipio).
- **«Todos»:** Σ sumas ÷ Σ lotes.
- **Resultado:** `{municipio: "Inzá", lotes_catados: 9, puntaje_promedio: 86.42}`, …
- **Cambio respecto al diseño inicial:** antes el `$sort` iba antes del `$project` y el promedio se redondeaba con `$round`. Ahora se ordena por el promedio exacto, con desempate.

### 8.2 ¿Cuántos kilos se vendieron cada mes?

Ventas completadas en el rango, por mes de Colombia. Índice: `lotes_venta_fecha`.

```python
[
    {"$match": {
        **alcance,
        "etapas.venta.estado": "completada",
        "etapas.venta.fecha_fin": {"$gte": desde, "$lt": hasta_exclusivo},
    }},
    {"$group": {
        "_id": {
            "anio": {"$year": {"date": "$etapas.venta.fecha_fin", "timezone": "-05:00"}},
            "mes": {"$month": {"date": "$etapas.venta.fecha_fin", "timezone": "-05:00"}},
        },
        "ventas": {"$sum": 1},
        "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"},
    }},
    {"$project": {"_id": 0, "anio": "$_id.anio", "mes": "$_id.mes", "ventas": 1, "kg_vendidos": 1}},
    {"$sort": {"anio": 1, "mes": 1}},
]
```

- **Python:**
  - Rellena con 0 los meses del rango sin ventas, para que la tabla no salte meses.
  - Redondea los kilos a entero.
  - Marca `hasta_dia` en el último mes si el rango lo corta, y `desde_dia` en el primero si no empieza el día 1.
- **Frontend:** pone el nombre del mes, «Noviembre (al 19)» o «Junio (desde el 15)».

### 8.3 ¿Qué proceso se paga mejor?

Precio promedio por kg, **ponderado por kilos**: se suman los ingresos y se dividen entre los kg vendidos. Un promedio simple de precios haría pesar igual una venta de 10 kg y una de 500 kg. Índice: `lotes_venta_fecha`.

```python
[
    {"$match": {  # el mismo de 8.2
        **alcance,
        "etapas.venta.estado": "completada",
        "etapas.venta.fecha_fin": {"$gte": desde, "$lt": hasta_exclusivo},
    }},
    {"$group": {
        "_id": "$proceso",
        "ventas": {"$sum": 1},
        "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"},
        "ingresos": {"$sum": "$etapas.venta.total"},
    }},
    {"$project": {"_id": 0, "proceso": "$_id", "ventas": 1, "kg_vendidos": 1, "ingresos": 1}},
    {"$sort": {"kg_vendidos": -1, "proceso": 1}},
]
```

- **Python:** `precio_promedio = ingresos ÷ kg` (los kg ya cuantizados), en pesos enteros con 0,5 hacia arriba. Ejemplo: (30.000 + 30.001) ÷ 2 kg = 30.000,5 → 30.001, donde `$round` daría 30.000.
- **«Todos»:** Σ ingresos ÷ Σ kg.
- **`ingresos`:** es la suma de los `total` ya redondeados de cada venta, y también va en la respuesta.

### 8.4 ¿Cuántos lotes hay en cada estado?

Es la foto del día, sin rango de fechas. Índice: `lotes_estado_actividad` para el administrador (consulta cubierta) y `lotes_productor_actividad` para el productor.

```python
[
    {"$match": {**alcance, "estado": {"$in": ["en_proceso", "listo_para_cata", "catado", "en_venta", "vendido"]}}},
    {"$group": {"_id": "$estado", "lotes": {"$sum": 1}}},
    {"$project": {"_id": 0, "estado": "$_id", "lotes": 1}},
]
```

- **El `$in`:** lleva los cinco estados de `ESTADOS_LOTE`. No descarta ningún lote, porque el validador solo admite esos cinco. Sin él, el administrador haría `COLLSCAN`; con él, el conteo sale del índice sin leer documentos.
- **Python:**
  - Ordena las filas en el orden del proceso (en proceso → listo para cata → catado → en venta → vendido) y pone 0 en los estados sin lotes.
  - Calcula los porcentajes con `porcentajes_que_suman_100` (ver abajo). Con lotes, suman exactamente 100 y el Total muestra «100 %»; sin lotes, todos son 0, sin dividir por cero.
  - `fecha_corte` es hoy en Colombia («Estado al 19 nov 2026»).

**Porcentajes por mayor residuo.** Redondear cada porcentaje por separado puede no sumar 100. Con los datos de demostración, el administrador veía 102 % y una productora 99 %. Desde el paso 7b se reparte así:

1. Cada porcentaje se redondea hacia abajo: `lotes × 100 // total`.
2. Faltan `100 − Σ pisos` puntos (como mucho, uno menos que el número de estados).
3. Se reparten de a uno a los estados con mayor parte decimal (`lotes × 100 % total`, exacta con enteros). Si empatan, gana el primero en el orden de `ESTADOS_LOTE`.

| Lotes (en proceso / listo / catado / en venta / vendido) | Exactos | Uno por uno | Mayor residuo |
|---|---|---|---|
| 5 / 5 / 5 / 4 / 13 (32) | 15,625 ×3 / 12,5 / 40,625 | 16+16+16+13+41 = **102** | 16 / 16 / 16 / 12 / 40 |
| 1 / 1 / 1 / 1 / 3 (7) | 14,29 ×4 / 42,86 | 14+14+14+14+43 = **99** | 15 / 14 / 14 / 14 / 43 |
| 5 / 5 / 5 / 4 / 11 (30) | 16,67 ×3 / 13,33 / 36,67 | 17+17+17+13+37 = **101** | 17 / 17 / 17 / 13 / 36 |

En el último caso, «vendido» (36,67) queda en 36. Empata en parte decimal con los tres primeros y pierde por el orden. Es la regla de desempate elegida: estable y predecible. Ningún porcentaje se aleja más de un punto de su valor exacto.

### 8.5 Paneles de cada rol (paso 7b)

Pantalla «Panel» de cada rol (capturas 33, 03 y 31). **API:** `GET /api/panel`, solo lectura, para los tres roles. No recibe parámetros: cualquiera responde 400, así nadie elige el alcance desde la URL. Servicio: `aplicacion/servicios/panel.py`. Página: `/panel` (`plantillas/panel.html` y `js/paginas/panel.js`). La plantilla solo lleva el saludo según la hora de Colombia y la fecha; las cifras las pinta el JS con `textContent`.

#### Administrador y productor: un solo `$facet`

Un `aggregate` sobre `lotes` calcula todas las cifras en una ida a la base. `inicio_mes` e `inicio_mes_siguiente` son la medianoche de Colombia del día 1 del mes actual y del siguiente. El mes es entero: una venta registrada con fecha posterior a hoy, dentro del mes, también cuenta.

```python
def pipeline_panel(alcance, inicio_mes, inicio_mes_siguiente):
    return [
        {"$match": {**alcance}},   # {} o {"productor_id": <de la sesión>}
        {"$facet": {
            # «Lotes activos: 37, en 22 fincas»
            "activos": [
                {"$match": {"estado": {"$ne": "vendido"}}},
                {"$group": {"_id": None, "lotes": {"$sum": 1}, "fincas": {"$addToSet": "$finca_id"}}},
                {"$project": {"_id": 0, "lotes": 1, "fincas": {"$size": "$fincas"}}},
            ],
            # «Catados este mes: 14, promedio 85,10» (también los ya vendidos)
            "catados_mes": [
                {"$match": {"cata.fecha": {"$gte": inicio_mes, "$lt": inicio_mes_siguiente}}},
                {"$group": {"_id": None, "lotes": {"$sum": 1}, "suma_puntajes": {"$sum": "$cata.puntaje"}}},
                {"$project": {"_id": 0}},
            ],
            # «Kg vendidos este mes: 3.412, 9 ventas»
            "vendido_mes": [
                {"$match": {
                    "etapas.venta.estado": "completada",
                    "etapas.venta.fecha_fin": {"$gte": inicio_mes, "$lt": inicio_mes_siguiente},
                }},
                {"$group": {"_id": None, "ventas": {"$sum": 1}, "kg_vendidos": {"$sum": "$etapas.venta.kg_vendidos"}}},
                {"$project": {"_id": 0}},
            ],
            # «4 lotes esperan cata. El más antiguo, CAU-2026-0161, desde el 10 nov.»
            "esperan_cata": [
                {"$match": {"estado": "listo_para_cata", "cata": {"$exists": False}}},
                {"$sort": {"etapas.secado.fecha_fin": 1, "codigo": 1}},
                {"$group": {
                    "_id": None,
                    "lotes": {"$sum": 1},
                    "mas_antiguo": {"$first": "$codigo"},
                    "desde": {"$first": "$etapas.secado.fecha_fin"},
                }},
                {"$project": {"_id": 0}},
            ],
            # Tabla «Lotes recientes» / «Mis últimos lotes»
            "recientes": [
                {"$sort": {"actualizado_en": -1, "_id": -1}},
                {"$limit": 5},
                {"$project": PROYECCION_LOTE_LISTA},
            ],
        }},
    ]
```

- **Alcance antes del `$facet`:** para el productor, el primer `$match` lleva el `productor_id` de la sesión, así que ninguna faceta ve lotes ajenos. Para el administrador queda vacío.
- **`esperan_cata`:** usa el mismo filtro de «Catas pendientes» (`servicios/catas.py`), que exige además `cata: {$exists: false}`, y el mismo orden: el secado más antiguo primero y el código para desempatar. La prueba `test_esperan_cata_coincide_con_las_catas_pendientes` lo comprueba.
  - Un `fecha_fin` ausente se ordenaría primero en MongoDB y último en Python. Eso no pasa, porque la app pone `listo_para_cata` en la misma escritura que completa el secado con su `fecha_fin` (el validador no ata el estado del lote a sus etapas).
- **`recientes`:** proyecta con `PROYECCION_LOTE_LISTA` y cada fila se arma con `_para_lista` (`servicios/lotes.py`), igual que la lista de lotes. El nombre del productor solo sale para el administrador.
- **Python:** el promedio de puntajes es la suma cuantizada dividida por los lotes, a 2 decimales con 0,5 hacia arriba (85,00 y 85,01 dan 85,01). Los kilos se redondean a entero. Una faceta vacía (ninguna venta en el mes) se muestra en 0, y el promedio sin catas, como `null`. Ya no se usan `$avg` ni `$round` del diseño inicial.
- **Exportado:** `base_de_datos/consultas/panel.js`, generado desde `pipeline_panel`.

**«Productores activos: 26 de 29 registrados»** (solo administrador) sale de una agregación sobre `productores`, en lugar de dos `count_documents`:

```python
[
    {"$group": {"_id": None, "registrados": {"$sum": 1}, "activos": {"$sum": {"$cond": ["$activo", 1, 0]}}}},
    {"$project": {"_id": 0}},
]
```

El panel del administrador hace así dos idas a la base: el `$facet` y esta agregación.

**El productor** ve el mismo `$facet` con su alcance:
- «Tienes 3 lotes en curso en 2 fincas» sale de `activos`.
- Sus cifras del mes y el aviso de sus lotes que esperan cata.
- «Mis últimos lotes», como tarjetas. La captura 03 muestra «Secado · día 15 · 13,4 %», pero esos datos no están en `PROYECCION_LOTE_LISTA`: la tarjeta muestra la etapa actual («Secado · en curso»), como «Mis lotes».

#### Planes (`explain`)

| Rol | Plan | Por qué |
|---|---|---|
| Administrador | **`COLLSCAN`** | Los sub-pipelines de un `$facet` no usan índices, y el `$match` vacío no filtra nada. Se acepta porque el panel necesita de todos modos todos los lotes (activos, recientes, los del mes), son cientos y es una sola ida a Atlas en vez de cinco consultas con índice. |
| Productor | `IXSCAN lotes_productor_actividad` → `FETCH` | El `$match {productor_id}` va antes del `$facet` y es el que usa el índice: el `$facet` solo recibe los lotes del productor. |
| Catador («Tus catas») | `IXSCAN lotes_catador` | `$match {"cata.catador_id": ...}` y un `$group`. |

`pruebas/test_panel.py` fija los tres planes: si el administrador dejara de hacer `COLLSCAN`, la prueba lo avisa para actualizar esta justificación.

#### Catador: solo cifras a ciegas

El catador **no** corre el `$facet`, porque sus filas llevan el origen. Su panel tiene:
- **«Por catar: 4 lotes. El más antiguo espera desde el 10 nov.»** y los tres primeros pendientes salen de `listar_pendientes` (`servicios/catas.py`). Usa `PROYECCION_CATA_CIEGA` y arma cada lote con `_para_catador`, la misma doble lista blanca de «Catas pendientes» (sección 9.3).
- **«Tus catas: 3 este mes · 12 en total»** sale de un conteo de sus propias catas: solo números, sin puntajes ni lotes.

```python
[
    {"$match": {"cata.catador_id": <de la sesión>}},
    {"$group": {
        "_id": None,
        "total": {"$sum": 1},
        "este_mes": {"$sum": {"$cond": [
            {"$and": [{"$gte": ["$cata.fecha", inicio_mes]}, {"$lt": ["$cata.fecha", inicio_mes_siguiente]}]}, 1, 0,
        ]}},
    }},
    {"$project": {"_id": 0}},
]
```

La respuesta tiene solo `fecha_corte`, `por_catar`, `mas_antiguo`, `pendientes` y `mis_catas`. Las pruebas recorren sus claves y valores (las mismas `CLAVES_PROHIBIDAS` de `test_catas.py`) en la API y en la página.

### 8.6 Columnas «Fincas» y «Lotes activos» de la lista de productores

Son dos agrupaciones que se combinan en Python por `productor_id`:

```python
db.fincas.aggregate([{"$group": {"_id": "$productor_id", "fincas": {"$sum": 1}}}])
db.lotes.aggregate([
    {"$match": {"estado": {"$ne": "vendido"}}},
    {"$group": {"_id": "$productor_id", "lotes_activos": {"$sum": 1}}},
])
```

### 8.7 Notas de sabor más frecuentes por proceso (sin pantalla)

No tiene pantalla en el diseño. Queda como consulta de ejemplo (`notas_por_proceso.js`) y como función del servicio (`notas_por_proceso`), probada con datos conocidos. Muestra el uso de `$unwind` sobre un arreglo embebido. Índice: `lotes_cata_fecha`.

```python
[
    {"$match": {**alcance, "cata.fecha": {"$gte": desde, "$lt": hasta_exclusivo}}},
    {"$unwind": "$cata.notas"},
    {"$group": {"_id": {"proceso": "$proceso", "nota": "$cata.notas"}, "veces": {"$sum": 1}}},
    {"$sort": {"_id.proceso": 1, "veces": -1, "_id.nota": 1}},
    {"$project": {"_id": 0, "proceso": "$_id.proceso", "nota": "$_id.nota", "veces": 1}},
]
```

---

## 9. Seguridad en el modelo

### 9.1 Campos que nunca salen al frontend

Las proyecciones son constantes del backend. Ninguna ruta arma proyecciones a mano ni devuelve un documento completo sin proyectar.

| Constante | Uso | Excluye o limita |
|---|---|---|
| `PROYECCION_USUARIO` | Usuario en sesión (`g.usuario`) y resultado del inicio de sesión; ninguna ruta lo serializa. | Excluye `hash_contrasena`, `intentos_fallidos` y `bloqueado_hasta`. Deja `es_demo`, que necesitará el backend para las cuentas de demostración. |
| `PROYECCION_LISTA_USUARIOS` | Lista de usuarios y respuestas de crear, editar, desactivar y activar. | Es de inclusión: `nombre`, `correo`, `rol`, `activo`, `ultimo_ingreso` y `productor_id`. No envía `es_demo`. |
| `PROYECCION_PRODUCTOR` | Lista de productores. | Incluye `documento`, pero el backend lo reemplaza por sus últimos 4 dígitos (`documento_final: "4821"`) antes de responder. La cédula completa nunca sale. La lista agrega `cedula_editable` (sin fincas ni lotes): solo entonces el administrador puede escribir una cédula nueva; si no, ver la sección 5.4. |
| `PROYECCION_FINCA` | Lista y detalle de fincas. | Es de inclusión: `productor_id`, `nombre`, `vereda`, `municipio`, `altura_msnm`, `hectareas_cafe` y `variedades`. Para el administrador, la lista agrega el nombre del productor, que se lee de `productores` con una sola consulta `$in`. |
| `PROYECCION_LOTE` | Detalle del lote (productor dueño y administrador). | Es de inclusión: `codigo`, `origen`, `variedad`, `proceso`, `estado`, `etapas`, `cata`, `creado_en` y `actualizado_en`. No envía `productor_id` ni `finca_id`. El backend agrega `etapa_actual`, `etapas_completadas` y `se_puede_eliminar`. |
| `PROYECCION_LOTE_LISTA` | Listas de lotes. | Solo lo que muestran las filas: código, finca y municipio de `origen`, proceso, tipo de honey, estado, el estado de cada etapa (para calcular la etapa actual) y `actualizado_en`. El nombre del productor (`origen.productor`) solo sale en la respuesta del administrador. |
| `PROYECCION_CATA_CIEGA` | Todas las rutas del catador. | Ver la sección 9.3. |
| Lista de `sesiones.listar` | «Sesiones activas» del Perfil (`GET /api/perfil/sesiones`). | Es de inclusión: `id`, `inicio`, `ultima_actividad`, `navegador` y `actual`. No envía `usuario_id` ni `version_sesion`, y solo trae sesiones de la cuenta de la sesión. |

El hash solo se lee en el inicio de sesión y en el cambio de contraseña, con una consulta propia que nunca se serializa a JSON.

### 9.2 Filtro por propietario

- **El `productor_id` sale del usuario en sesión,** que se vuelve a leer de la base en cada petición para comprobar que siga activo y con el mismo rol. Nunca se toma del cuerpo, de la URL ni de la cookie directamente.
- **Lecturas y escrituras:** toda consulta del productor sobre `fincas` o `lotes` incluye ese campo en el filtro.

  ```python
  db.lotes.find_one({"_id": lote_id, "productor_id": usuario["productor_id"]}, PROYECCION_LOTE)
  ```

  Si el lote existe pero es de otro productor, la consulta no lo encuentra y se responde **404**. Así no se revela que existe.
- **Creación:** `productor_id` lo pone el backend. Al crear un lote se comprueba primero la finca con `find_one({"_id": finca_id, "productor_id": ...})`. Solo el productor registra lotes: el administrador los consulta, sin crearlos ni modificarlos.
- **El administrador** consulta sin filtro de propietario, pero con las mismas proyecciones.

### 9.3 Cata a ciegas

Todas las rutas del catador (pendientes, formulario de cata y catas realizadas) usan siempre la misma proyección:

```python
PROYECCION_CATA_CIEGA = {
    "_id": 1,
    "codigo": 1,
    "proceso": 1,
    "variedad": 1,
    "etapas.beneficio.tipo_honey": 1, # «Honey rojo · Caturra» en el panel del catador
    "etapas.secado.humedad_final": 1,
    "etapas.secado.fecha_fin": 1,     # «Listo desde 10 nov»
}
# En «Catas realizadas» se agregan solo "cata.puntaje", "cata.clasificacion", "cata.notas" y "cata.fecha".
```

- Es una proyección **de inclusión**: si mañana se agrega un campo al lote, no se filtra al catador por accidente.
- Quedan fuera `origen` (finca, vereda, municipio, altura y productor), `productor_id`, `finca_id`, `estado`, el resto de las etapas y la venta.
- **Doble lista blanca:** además de la proyección, la respuesta se arma en Python (`_para_catador`) copiando solo `_id`, `codigo`, `proceso`, `tipo_honey`, `variedad`, `humedad_final`, `listo_desde` (el `fecha_fin` del secado) y `muestra_g` (`MUESTRA_CATA_G = 350`). En «Catas realizadas» se agrega `cata` con solo `puntaje`, `clasificacion`, `notas` y `fecha`: sin observaciones ni datos del catador.
- **Rutas del catador** (todas con esta proyección):

  | Ruta | Uso |
  |---|---|
  | `GET /api/catas/pendientes?q=` | Lotes `listo_para_cata` sin cata, del que más tiempo lleva esperando al más nuevo (`etapas.secado.fecha_fin`). Trae `total_general` y `mas_antiguo`. |
  | `GET /api/catas/pendientes/<id>` | El lote del formulario. 404 si no existe, ya se cató o no está listo (mismo cuerpo). |
  | `POST /api/catas/<id>` | Registra la cata (sección 5.1). |
  | `GET /api/catas/realizadas?q=` | Sus catas: filtro `{"cata.catador_id": id de la sesión}` (índice `lotes_catador`), de la más reciente a la más antigua. |

- **Búsqueda (`?q=`):** solo sobre `codigo`, escapada con `re.escape()` y de hasta 40 caracteres. Nunca sobre `origen.productor` ni `origen.finca`. Cualquier otro parámetro responde 400. El catador no tiene el buscador «Código o productor» de la barra lateral.
- **Sin asignación:** todos los catadores ven todos los lotes listos para cata.
- **El código del lote sí se muestra.** `CAU-AAAA-NNNN` solo revela el año y el consecutivo, no el origen. Riesgo aceptado: un catador que conozca el código impreso en un saco podría reconocer el lote. Un identificador ciego aparte exigiría un campo más y cambiar el diseño.
- **Escritura:** el catador solo puede hacer un `update_one` con filtro `{_id, estado: "listo_para_cata", cata: {$exists: false}}`. El `$set` contiene únicamente `cata` (armada con la lista blanca: puntaje, notas y observaciones), `estado: "catado"` y `actualizado_en`. `catador_id`, `catador_nombre`, `fecha` y `clasificacion` los pone el backend; si llegan en el cuerpo, se responde 400.
- **Errores:** son los mensajes genéricos («No se encontró el lote.», «Este lote ya fue catado.», «Este lote no está listo para cata.»), sin datos del lote.
- **Prueba:** `pruebas/test_catas.py` recorre cada ruta y página del catador (también los 400, 404 y 409) y falla si aparece una clave de origen a cualquier profundidad o el nombre de la finca, la vereda, el municipio, el productor, la altura o sus identificadores.
- **Diferencia con el diseño:** el texto de la captura 30 dice «No ves el productor ni la finca hasta guardar el puntaje». Aquí se sigue `CLAUDE.md`: el catador **nunca** ve el productor ni la finca, ni siquiera después de guardar. La plantilla dice «No ves el productor ni la finca: así la calificación no se ve influida».
- **Administrador:** `GET /api/catas` (página «Catas», solo lectura) lista las catas con su origen, filtrando por `{cata: {$exists: true}}` y no por el estado, para que los lotes en venta o vendidos sigan apareciendo, ordenadas por `cata.fecha` descendente. Trae también `esperan_cata` (cuántos lotes esperan, el código del más antiguo y desde cuándo).

### 9.4 Entradas y filtros

- **Lista blanca:** cada ruta acepta solo los campos que espera. Cualquier clave que empiece por `$` o contenga `.` se rechaza antes de tocar la base.
- **Tipos:** se convierte cada valor con `int()`, `float()`, `str` o `ObjectId(...)` antes de guardar; un objeto donde se esperaba texto es un error 400.
- **Filtros:** se construyen en el backend con esos valores ya convertidos. El JSON recibido nunca se usa como filtro ni como `$set`.
- **Búsqueda «Código o productor»:** el texto se limita a 40 caracteres y se escapa con `re.escape()` antes de usarlo en `$regex` sobre `codigo` y `origen.productor`.
- **Segunda defensa:** los validadores de la sección 6, con `additionalProperties: false`, rechazan cualquier campo que el backend no haya previsto.
