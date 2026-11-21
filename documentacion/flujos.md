# Flujos de los casos de uso

**Proyecto:** Bitácora Cafetera, trazabilidad de café para pequeños productores del Cauca
**Fecha:** 21 de noviembre de 2026

Este documento describe, para cada caso de uso, qué pasa cuando todo sale bien (**flujo normal**), qué variantes válidas existen (**flujos alternativos**) y qué hace el sistema cuando algo no se puede (**flujos excepcionales**). Cada regla lleva su porqué, para poder defenderla en la sustentación.

Los cuatro primeros casos ya están construidos y probados (paso 4a). Los cuatro últimos están **por construir**: se describen con lo que ya está decidido en `modelo_de_datos.md`.

| # | Caso de uso | Actor | Estado |
|---|---|---|---|
| 1 | [Iniciar sesión](#1-iniciar-sesión) | Todos | Construido |
| 2 | [Cambiar la contraseña temporal](#2-cambiar-la-contraseña-temporal) | Todos | Construido |
| 3 | [Gestionar productores](#3-gestionar-productores) | Administrador | Construido |
| 4 | [Gestionar usuarios](#4-gestionar-usuarios) | Administrador | Construido |
| 5 | [Registrar lote](#5-registrar-lote-por-construir) | Productor, administrador | Por construir |
| 6 | [Registrar etapas](#6-registrar-etapas-beneficio-y-secado-por-construir) | Productor, administrador | Por construir |
| 7 | [Registrar la cata](#7-registrar-la-cata-por-construir) | Catador | Por construir |
| 8 | [Registrar la venta](#8-registrar-la-venta-por-construir) | Productor, administrador | Por construir |

**Convenciones.** Las rutas `/api/...` responden JSON. Todo `POST`, `PUT`, `PATCH` y `DELETE` lleva el token CSRF. Si falta o caducó, la respuesta es 400 y la pantalla dice «La página caducó. Recárgala e inténtalo otra vez.». Por la misma razón, ningún flujo de abajo repite el caso del CSRF.

---

## 1. Iniciar sesión

- **Actor:** cualquier persona con cuenta (administrador, productor o catador).
- **Precondición:** el administrador creó la cuenta. No hay registro abierto, porque la cooperativa decide quién entra.
- **Dónde está:** pantalla `/iniciar-sesion`, API `POST /api/sesion/iniciar` (`aplicacion/rutas/autenticacion.py`).

**Flujo normal**
1. La persona escribe su correo y su contraseña.
2. El sistema normaliza el correo (minúsculas y sin espacios) y comprueba que no esté bloqueado.
3. Verifica la contraseña contra el hash guardado y que la cuenta esté activa.
4. Crea la sesión con el `_id`, el rol y la `version_sesion` del usuario, y reinicia el contador de fallos de ese correo.
5. Lleva a la persona a `/panel`, con el menú de su rol.

**Flujos alternativos**
- **A1. Primer ingreso o contraseña restablecida.** Si la cuenta tiene `debe_cambiar_contrasena`, en el paso 5 va a `/cambiar-contrasena` (caso 2). Hasta que la cambie, cualquier otra página la devuelve a esa pantalla y la API responde 403 con «Primero cambia tu contraseña temporal.». *Por qué:* la contraseña temporal la vio el administrador, así que no debe seguir sirviendo.
- **A2. Viene de una sesión vencida.** Si llega con `?motivo=expirada`, la pantalla avisa que la sesión expiró. Entra igual que en el flujo normal.

**Flujos excepcionales**
- **E1. Correo o contraseña incorrectos, o cuenta inactiva.** Responde 401 con «Correo o contraseña incorrectos.» y suma un fallo al correo. *Por qué un solo mensaje:* así nadie puede averiguar qué correos existen ni cuáles están desactivados. Cuando el correo no existe, se verifica contra un hash simulado para que la respuesta tarde lo mismo.
- **E2. Cinco fallos seguidos con el mismo correo.** El correo queda bloqueado hasta 5 minutos. Responde 429 con «Demasiados intentos. Espera un momento e inténtalo otra vez.» y los segundos que faltan, y la pantalla muestra una cuenta regresiva. Pasa igual con un correo inventado. *Por qué por correo y no solo por IP:* frena a quien prueba contraseñas contra una cuenta desde varias IP.
- **E3. Demasiados intentos desde la misma IP** (5 por minuto o 20 por hora). Responde 429. *Por qué:* frena los ataques de diccionario que van cambiando de correo.

**Postcondición:** sesión válida por **8 horas**, en una cookie `HttpOnly`, `Secure` y `SameSite=Lax`. En cada petición se vuelve a leer el usuario: si lo desactivaron o cambió su `version_sesion`, la sesión deja de servir.

---

## 2. Cambiar la contraseña temporal

- **Actor:** la persona que acaba de entrar con una contraseña temporal. También cualquier usuario que quiera cambiar la suya.
- **Precondición:** sesión iniciada.
- **Dónde está:** pantalla `/cambiar-contrasena`, API `POST /api/sesion/contrasena`.

**Flujo normal**
1. La persona escribe la contraseña actual (la temporal), la nueva y la confirmación. La pantalla muestra en vivo si la nueva cumple el mínimo de 10 caracteres.
2. El sistema comprueba que la actual sea correcta, que la nueva tenga de 10 a 128 caracteres, que sea distinta de la actual y que la confirmación coincida.
3. Guarda el hash de la nueva, quita `debe_cambiar_contrasena` y suma 1 a `version_sesion`.
4. **No mantiene la sesión:** hace `session.clear()` y, como la versión subió, quedan cerradas **todas** las sesiones de la cuenta, también la propia.
5. Redirige a `/iniciar-sesion?motivo=contrasena_cambiada`, donde aparece «Tu contraseña se cambió. Entra con la nueva.».
6. La persona entra con la contraseña nueva (caso 1).

*Por qué se cierra la sesión:* así se comprueba en el momento que la persona recuerda la contraseña nueva, y se cierra cualquier sesión que hubiera quedado abierta en otro equipo, por ejemplo una iniciada con la temporal.

**Flujos alternativos**
- **A1. Cambio voluntario.** Un usuario sin contraseña temporal sigue los mismos pasos. Es la forma en que el administrador cambia su propia contraseña, porque no puede restablecérsela a sí mismo (caso 4, E5).

**Flujos excepcionales**
- **E1. La contraseña actual es incorrecta.** Responde 400 con «La contraseña actual no es correcta.».
- **E2. La nueva es corta o es igual a la actual.** Responde 400 con «La contraseña debe tener al menos 10 caracteres.» o con «La nueva contraseña debe ser distinta de la actual.».
- **E3. La confirmación no coincide.** Responde 400 con «Las contraseñas no coinciden.».

En todos los excepcionales la contraseña no cambia y la sesión sigue abierta, para que la persona corrija y vuelva a intentarlo.

**Postcondición:** ninguna sesión anterior sirve, y la cuenta solo abre con la contraseña nueva.

---

## 3. Gestionar productores

- **Actor:** administrador (la cooperativa). Ningún otro rol ve esta pantalla ni su API (403).
- **Dónde está:** pantalla `/productores`, API `/api/productores` (`aplicacion/rutas/productores.py`, `aplicacion/servicios/productores.py`).
- **Idea clave:** el productor es la persona (nombre, cédula, municipio y teléfono) y puede existir sin cuenta. La cuenta es otra colección (`usuarios`), unida por `productor_id`.

### 3.1 Registrar un productor

**Flujo normal**
1. El administrador llena nombre, cédula, municipio (del catálogo del Cauca) y celular.
2. El sistema valida con lista blanca: nombre de 3 a 80 caracteres, cédula de 6 a 10 dígitos, municipio del catálogo y celular de 10 dígitos que empiece por 3.
3. Guarda el productor activo, y la lista lo muestra con la cédula enmascarada (`CC •••• 4821`).

*Por qué se enmascara:* la cédula completa nunca sale al navegador, para reducir la exposición de datos personales.

**Flujos excepcionales**
- **E1. Datos inválidos.** Responde 400 con el error en cada campo. También se rechazan los campos que no están en la lista blanca y las claves que empiezan con `$` (inyección NoSQL).
- **E2. Cédula repetida.** Responde 409 con «Ya existe un productor con esa cédula.». El índice único `productores_documento_unico` es la defensa final.

### 3.2 Editar un productor y su cédula

**Flujo normal: se registró con la cédula correcta.** Al editar, el campo de la cédula queda vacío y solo se cambian nombre, municipio o teléfono. Dejar la cédula vacía significa «conservar la actual».

**Flujo alternativo A1: error de digitación, sin fincas ni lotes.** La lista indica `cedula_editable: true`. El administrador escribe la cédula correcta en «Editar» y el sistema la reemplaza, con las mismas validaciones y la misma revisión de duplicados del registro.

**Flujo excepcional E3: error de digitación, con fincas o lotes.**
1. La lista indica `cedula_editable: false`, porque el productor tiene al menos una finca o un lote de cualquier estado, también vendido.
2. En «Editar», el campo aparece bloqueado con `CC •••• 1234` y la ayuda «No se puede cambiar porque ya tiene fincas o lotes. Si está mal, la cooperativa la corrige directamente en la base de datos.».
3. Si alguien envía la cédula a mano (por ejemplo desde la consola del navegador), la API responde **409** con «La cédula no se puede cambiar porque el productor ya tiene fincas o lotes». Reenviar la misma cédula no es un cambio y no da error.
4. La corrección se hace fuera de la app, por Compass con el usuario `bitacora_admin`, con un soporte y dejando registro (procedimiento en `modelo_de_datos.md`, sección 5.4).

*Por qué:* cuando ya hay fincas o lotes, la cédula identifica al productor ante compradores y en la trazabilidad (EUDR). Un cambio así debe ser deliberado y quedar documentado, no ser un clic en un formulario.

**Otros excepcionales:** E4, el productor no existe (404). E5, el identificador no es válido (400, sin consultar la base).

### 3.3 Desactivar y activar

**Flujo normal**
1. El administrador pulsa «Desactivar» y confirma en el diálogo.
2. El productor queda inactivo. **Si tiene cuenta, su usuario también se desactiva** y se cierran sus sesiones (`version_sesion` +1).
3. Sus fincas y lotes se conservan.

**Flujo alternativo A1: activar.** Activa al productor y también su usuario, si existe. La persona vuelve a entrar con su contraseña de siempre.

*Por qué no se borra:* borrar dejaría lotes sin dueño y rompería la trazabilidad. Desactivar es reversible.

### 3.4 Buscar y filtrar

- **Flujo normal:** buscar por nombre (sin distinguir mayúsculas) o por cédula exacta, y filtrar por municipio y por estado.
- **E1. Filtros inválidos** (un municipio fuera del catálogo, un estado inexistente o un texto de más de 80 caracteres): responde 400. El texto se escapa antes de usarlo en `$regex`, así que `.*` no lista a todos.

---

## 4. Gestionar usuarios

- **Actor:** administrador.
- **Dónde está:** pantalla `/usuarios`, API `/api/usuarios` (`aplicacion/rutas/usuarios.py`, `aplicacion/servicios/usuarios.py`).

### 4.1 Crear un usuario

**Flujo normal**
1. El administrador escribe nombre y correo, y elige el rol: productor, catador o administrador.
2. El sistema valida, genera una **contraseña temporal** al azar (por ejemplo `k7Pq-x3Mz-9tRw`), guarda solo su hash y marca `debe_cambiar_contrasena`.
3. Muestra la contraseña **una sola vez**, en un diálogo con un botón «Copiar». Al pulsar «Listo», se borra de la pantalla. Esc no cierra el diálogo, para no perderla por accidente.
4. El administrador se la entrega a la persona, que la cambia en su primer ingreso (caso 2).

*Por qué la genera el sistema:* así el administrador no inventa contraseñas débiles ni repetidas, y en la base solo queda el hash.

**Flujos alternativos**
- **A1. Rol productor.** Aparece el selector con los productores **activos que todavía no tienen cuenta**, y debajo «¿No está? Regístralo primero en Productores», con enlace a `/productores`. *Por qué:* la persona tiene que existir como productor (cédula, municipio) antes de tener cuenta.
- **A2. Rol productor sin productores disponibles.** El aviso «Todos los productores activos ya tienen cuenta.» y el enlace a Productores reemplazan al selector. Si se intenta guardar, el error dice «Primero registra al productor en Productores».
- **A3. Rol administrador.** Antes de crear la cuenta se pide confirmación: «Vas a crear una cuenta con acceso total al sistema. ¿Continuar?». Si cancela, no se crea nada. *Por qué:* es el rol con más poder, y un clic equivocado en el selector no debería bastar para crearlo.

**Flujos excepcionales**
- **E1. Correo repetido.** Responde 409 con «Ya existe un usuario con ese correo.».
- **E2. El productor elegido ya tiene cuenta, o lo desactivaron mientras tanto.** Responde 409 con «Ese productor ya tiene cuenta.» o 400 con «El productor no existe o está inactivo.». La pantalla vuelve a cargar el selector.
- **E3. Se envía `productor_id` con otro rol.** Responde 400 con «Solo el rol productor tiene productor asociado.».

### 4.2 Editar

**Flujo normal:** se cambian **solo el nombre y el correo**. El rol no se cambia nunca. *Por qué:* cambiar de rol a una cuenta mezclaría historiales (por ejemplo, las catas de alguien que pasa a productor). Si hace falta otro rol, se crea otra cuenta.

**Flujos alternativos**
- **A1. Cambia el correo.** Se cierran todas las sesiones de esa cuenta (`version_sesion` +1), porque el correo es el dato con que se entra.
- **A2. El administrador cambia su propio correo.** Su sesión también se cierra y lo lleva a iniciar sesión con el correo nuevo.

**Excepcional:** E4, el correo ya lo usa otra cuenta (409).

### 4.3 Restablecer la contraseña

**Flujo normal**
1. El administrador confirma «¿Restablecer la contraseña de …?».
2. El sistema genera otra temporal, marca `debe_cambiar_contrasena` y cierra las sesiones de esa cuenta.
3. La muestra una sola vez, como al crear.

**Excepcional E5: su propia cuenta.** Responde 409 con «Para tu cuenta usa Cambiar contraseña.». *Por qué:* si no, el administrador vería su propia temporal, que es una contraseña conocida por la pantalla.

### 4.4 Desactivar y activar

**Flujo normal:** desactivar impide entrar y cierra sus sesiones. Si es productor, su registro en `productores` también queda inactivo, y al activarlo se reactivan los dos.

**Flujos excepcionales**
- **E6. Su propia cuenta.** Responde 409 con «No puedes desactivar tu propia cuenta.».
- **E7. El último administrador activo.** Responde 409 con «Debe quedar al menos un administrador activo.». *Por qué:* sin administrador nadie podría crear usuarios ni reactivar cuentas, y el sistema quedaría huérfano.

---

## 5. Registrar lote *(por construir)*

- **Actor:** productor (en sus propias fincas) y administrador.
- **Lo decidido** (`modelo_de_datos.md`, secciones 2.4 y 5).

**Flujo normal**
1. Elige la finca. El productor solo ve las suyas: el filtro por `productor_id` sale de la sesión, nunca del formulario.
2. Elige la variedad (del catálogo) y el **proceso**: lavado, honey o natural.
3. Registra la cosecha: `kg_cereza` (mayor que 0 y como máximo 100.000) y `% madura` (de 0 a 100).
4. En «Confirmar» ve el código que se asignará (`valor + 1` del contador, sin incrementarlo).
5. Al guardar, el sistema asigna el código `CAU-AAAA-NNNN` con un contador atómico por año, copia el `origen` (finca, vereda, municipio, altura y nombre del productor) leyéndolo de la base, y crea el lote `en_proceso` con la cosecha completada.

*Por qué el proceso es fijo:* define qué campos lleva el Beneficio, que es el esquema flexible de MongoDB. Cambiarlo dejaría datos que no corresponden. Ninguna ruta lo modifica, y el `oneOf` del validador lo respalda.

**Flujo alternativo:** A1, otro lote se guardó en medio y el código final es el siguiente número. La pantalla muestra el código asignado de verdad.

**Flujos excepcionales:** E1, la finca no existe o es de otro productor (404). E2, datos de cosecha fuera de rango (400).

## 6. Registrar etapas: beneficio y secado *(por construir)*

- **Actor:** productor dueño del lote y administrador.

**Flujo normal**
1. Elige el lote. La pantalla muestra el proceso, que no se puede cambiar.
2. **Beneficio**, con campos según el proceso:
   - **Lavado:** horas de fermentación, tipo de tanque, número de lavadas y % de flotes retirados.
   - **Honey:** tipo (amarillo, rojo o negro) y % de mucílago conservado.
   - **Natural:** días de secado en cereza y método (camas africanas, marquesina o patio).
3. **Secado:** método (marquesina, patio o secador mecánico), días (de 1 a 60), humedad final y kg de pergamino seco.
4. Cada etapa se puede «Guardar en curso» (campos opcionales) o «Completar etapa» (todos obligatorios).
5. Al completar el secado, el lote pasa a `listo_para_cata`.

**Flujo alternativo:** A1, guardar en curso varias veces (por ejemplo, el secado en el día 15 con humedad de 13,4 %).

**Flujos excepcionales**
- **E1. Orden incorrecto.** Si no se completó la etapa anterior, responde 409, por ejemplo con «Primero completa el beneficio». El `update_one` exige la etapa anterior en su filtro, y el validador lo respalda con `dependencies`.
- **E2. Humedad fuera de 10 a 12 % al completar el secado.** Responde 400: el pergamino todavía no está seco.
- **E3. Lote ajeno.** Responde 404, sin revelar que existe.
- **E4. Etapa ya completada.** No vuelve a `en_curso` (409).

## 7. Registrar la cata *(por construir)*

- **Actor:** catador.

**Flujo normal**
1. El catador ve solo los lotes `listo_para_cata`, **a ciegas**: sin productor ni finca (`PROYECCION_CATA_CIEGA`, también en la búsqueda `/buscar`).
2. Registra el puntaje SCA (de 0 a 100, con dos decimales), las notas de sabor (panela, cítrico, caramelo, chocolate, frutos rojos, floral) y las observaciones.
3. El sistema calcula la clasificación: menos de 80, «No especial»; de 80 a 84,99, «Muy bueno»; de 85 a 89,99, «Excelente»; de 90 a 100, «Excepcional».
4. El lote pasa a `catado`.

*Por qué a ciegas:* el puntaje no debe depender de quién es el productor ni de la fama de la finca.

**Flujos excepcionales:** E1, el lote ya tiene cata o no está listo (409). E2, el puntaje está fuera de rango o tiene más de dos decimales (400).

## 8. Registrar la venta *(por construir)*

- **Actor:** productor dueño del lote y administrador.

**Flujo normal**
1. Con el lote `catado`, registra el comprador, los kg vendidos y el precio por kg en COP.
2. El sistema calcula el total, `round(kg × precio)`, y nunca lo acepta del navegador.
3. Puede quedar en curso (`en_venta`, con precio ofrecido) o completada (`vendido`).

**Flujos excepcionales**
- **E1. Más kg de los disponibles.** Responde 400 o 409, porque los kg vendidos no pueden pasar de `kg_pergamino_seco`. Se valida en el formulario y en el filtro del `update_one`, y el validador lo respalda con `$expr`.
- **E2. El lote todavía no tiene cata.** Responde 409: la cata va antes de la venta.
