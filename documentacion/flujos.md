# Flujos de los casos de uso

**Proyecto:** Bitácora Cafetera, trazabilidad de café para pequeños productores del Cauca
**Fecha:** 22 de noviembre de 2026

Este documento describe, para cada caso de uso, qué pasa cuando todo sale bien (**flujo normal**), qué variantes válidas existen (**flujos alternativos**) y qué hace el sistema cuando algo no se puede (**flujos excepcionales**). Cada regla lleva su porqué, para poder defenderla en la sustentación.

Los nueve casos están construidos y probados (pasos 4a a 6). La sección 10 reúne las reglas de las cuentas de demostración, la 11 describe la guía de uso y la 12, el perfil de cada cuenta.

| # | Caso de uso | Actor | Estado |
|---|---|---|---|
| 1 | [Iniciar sesión](#1-iniciar-sesión) | Todos | Construido |
| 2 | [Cambiar la contraseña temporal](#2-cambiar-la-contraseña-temporal) | Todos | Construido |
| 3 | [Gestionar productores](#3-gestionar-productores) | Administrador | Construido |
| 4 | [Gestionar usuarios](#4-gestionar-usuarios) | Administrador | Construido |
| 5 | [Gestionar fincas](#5-gestionar-fincas) | Productor (administrador, solo consulta) | Construido |
| 6 | [Gestionar lotes](#6-gestionar-lotes) | Productor (administrador, solo consulta) | Construido (paso 4c) |
| 7 | [Registrar etapas](#7-registrar-etapas-beneficio-y-secado) | Productor dueño del lote | Construido (paso 4d) |
| 8 | [Registrar la cata](#8-registrar-la-cata) | Catador (administrador y productor, solo consulta) | Construido (paso 5) |
| 9 | [Registrar la venta](#9-registrar-la-venta) | Productor dueño del lote (administrador, solo consulta) | Construido (paso 6) |
| 10 | [Cuentas de demostración](#10-cuentas-de-demostración) | Visitantes con una cuenta `es_demo` | Construido (paso C: guardia y topes; paso D: entrada con un botón) |
| 11 | [Guía de uso](#11-guía-de-uso) | Todos | Construido (paso G) |
| 12 | [Perfil](#12-perfil) | Todos | Construido |

**Convenciones.** Las rutas `/api/...` responden JSON. Todo `POST`, `PUT`, `PATCH` y `DELETE` lleva el token CSRF. Si falta o caducó, la respuesta es 400 y la pantalla dice «La página caducó. Recárgala e inténtalo otra vez.». Por la misma razón, ningún flujo de abajo repite el caso del CSRF.

**Avisos.** Los avisos informativos y de éxito («Tu sesión expiró», «Cata guardada», «Se eliminó el lote …», «Se guardaron los cambios de …», «Nombre guardado.» y «Sesión cerrada.» de «Perfil») se difuminan y se ocultan solos a los 10 segundos. La cuenta se pausa mientras el puntero está encima o el foco está dentro, y con «reducir movimiento» se ocultan sin animación. Los errores, las advertencias que piden una acción (como «Demasiados intentos») y los elementos fijos (la franja de la demostración, las pistas de la guía, «Protegida», «N lotes esperan cata») se quedan. Cuando el aviso llega por un parámetro de la dirección (`motivo`, `eliminado`, `catado`, `aviso`), la pantalla lo quita después de mostrarlo, sin recargar y conservando los demás parámetros, así que al recargar no vuelve a salir. *Por qué:* un aviso que ya se leyó no debe estorbar, pero un error sí tiene que seguir a la vista hasta que la persona lo resuelva.

---

## 1. Iniciar sesión

- **Actor:** cualquier persona con cuenta (administrador, productor o catador).
- **Precondición:** el administrador creó la cuenta. No hay registro abierto, porque la cooperativa decide quién entra.
- **Dónde está:** pantalla `/iniciar-sesion`, API `POST /api/sesion/iniciar` (`aplicacion/rutas/autenticacion.py`).

**Flujo normal**
1. La persona escribe su correo y su contraseña.
2. El sistema normaliza el correo (minúsculas y sin espacios) y comprueba que no esté bloqueado.
3. Verifica la contraseña contra el hash guardado y que la cuenta esté activa.
4. Crea la sesión con el `_id`, el rol y la `version_sesion` del usuario, y reinicia el contador de fallos de ese correo. Fuera de la demo, registra además la sesión en la colección `sesiones` (navegador resumido, hora de entrada) y guarda su id en la cookie (`sesion_id`; ver «Sesiones activas», caso 12).
5. Lleva a la persona a `/panel`, con el menú de su rol.

**Flujos alternativos**
- **A1. Primer ingreso o contraseña restablecida.** Si la cuenta tiene `debe_cambiar_contrasena`, en el paso 5 va a `/cambiar-contrasena` (caso 2). Hasta que la cambie, cualquier otra página la devuelve a esa pantalla y la API responde 403 con «Primero cambia tu contraseña temporal.». *Por qué:* la contraseña temporal la vio el administrador, así que no debe seguir sirviendo.
- **A2. Viene de una sesión vencida.** Si llega con `?motivo=expirada`, la pantalla avisa que la sesión expiró. El aviso se oculta solo y el parámetro sale de la dirección (ver «Avisos» en las convenciones). Entra igual que en el flujo normal.

**Flujos excepcionales**
- **E1. Correo o contraseña incorrectos, o cuenta inactiva.** Responde 401 con «Correo o contraseña incorrectos.» y suma un fallo al correo. *Por qué un solo mensaje:* así nadie puede averiguar qué correos existen ni cuáles están desactivados. Cuando el correo no existe, se verifica contra un hash simulado para que la respuesta tarde lo mismo.
- **E2. Cinco fallos seguidos con el mismo correo.** El correo queda bloqueado hasta 5 minutos. Responde 429 `demasiados_intentos` con «Demasiados intentos. Espera unos minutos e inténtalo de nuevo.» (`MENSAJE_DEMASIADOS_INTENTOS`), sin los segundos que faltan, y la pantalla muestra ese aviso sin minutos ni cuenta regresiva; el botón «Entrar» sigue habilitado. La respuesta es idéntica con un correo inventado. Un intento durante el bloqueo (aun con la contraseña correcta) recibe el mismo 429 antes de verificar la contraseña: no suma fallos, no cambia `intentos_fallidos` ni `bloqueado_hasta` y no alarga el bloqueo. *Por qué por correo y no solo por IP:* frena a quien prueba contraseñas contra una cuenta desde varias IP. *Por qué sin el tiempo:* el mensaje no revela si el correo existe, cuántos intentos quedan ni cuándo se desbloquea.
- **E3. Demasiados intentos desde la misma IP** (5 por minuto o 20 por hora). Responde el mismo 429 y el mismo mensaje que E2, sin `segundos` en el cuerpo (sí con la cabecera estándar `Retry-After`, que pone flask-limiter). Las demás rutas con límite siguen enviando `segundos`. *Por qué:* frena los ataques de diccionario que van cambiando de correo.

**Postcondición:** sesión válida por **8 horas** desde el ingreso (la actividad no la alarga), en una cookie `HttpOnly`, `Secure` y `SameSite=Lax`. En cada petición se vuelve a leer el usuario: si lo desactivaron o cambió su `version_sesion`, la sesión deja de servir. Fuera de la demo, también deja de servir si su documento de `sesiones` ya no existe (se cerró desde «Perfil» o con «Cerrar sesión»). Una cookie de antes de esa colección no trae `sesion_id` y se rechaza: el usuario entra de nuevo una sola vez.

---

## 2. Cambiar la contraseña temporal

- **Actor:** la persona que acaba de entrar con una contraseña temporal. También cualquier usuario que quiera cambiar la suya.
- **Precondición:** sesión iniciada.
- **Dónde está:** pantalla `/cambiar-contrasena`, API `POST /api/sesion/contrasena`.

**Flujo normal**
1. La persona escribe la contraseña actual (la temporal), la nueva y la confirmación. La pantalla muestra en vivo si la nueva cumple el mínimo de 10 caracteres.
2. El sistema comprueba que la actual sea correcta, que la nueva tenga de 10 a 128 caracteres, que sea distinta de la actual y que la confirmación coincida.
3. Guarda el hash de la nueva, quita `debe_cambiar_contrasena` y suma 1 a `version_sesion`.
4. **No mantiene la sesión:** borra todos los documentos de `sesiones` de la cuenta, hace `session.clear()` y, como la versión subió, quedan cerradas **todas** las sesiones de la cuenta, también la propia. No abre una sesión nueva: la del paso 6 crea su documento.
5. Redirige a `/iniciar-sesion?motivo=contrasena_cambiada`, donde aparece «Tu contraseña se cambió. Entra con la nueva.».
6. La persona entra con la contraseña nueva (caso 1).

*Por qué se cierra la sesión:* así se comprueba en el momento que la persona recuerda la contraseña nueva, y se cierra cualquier sesión que hubiera quedado abierta en otro equipo, por ejemplo una iniciada con la temporal.

**Flujos alternativos**
- **A1. Cambio voluntario.** Un usuario sin contraseña temporal sigue los mismos pasos. Es la forma en que el administrador cambia su propia contraseña, porque no puede restablecérsela a sí mismo (caso 4, E5). Si se arrepiente, «Volver al panel» lo lleva a `/panel` **sin cerrar la sesión**. *Por qué:* su sesión sigue valiendo y el panel lo deja pasar; cerrarla sería una sorpresa, y desde el panel ya tiene «Cerrar sesión».
- **A2. Salir sin cambiarla (contraseña temporal).** Debajo de «Guardar contraseña» está «Volver al inicio de sesión», con la nota «Se cerrará tu sesión y podrás entrar con otra cuenta.». El botón usa el cierre de siempre (`POST /api/sesion/cerrar` con el token CSRF de la meta, el mismo del armazón, permitido con la contraseña temporal): borra el documento de esta sesión y la cookie, y lleva a `/iniciar-sesion`, que ahora se muestra sin redirigir. La contraseña no cambia y la cuenta sigue con `debe_cambiar_contrasena`, así que en el próximo ingreso vuelve aquí. *Por qué no un enlace simple:* con la sesión abierta, `/iniciar-sesion` lleva al panel y el panel devuelve a esta pantalla.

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
1. El administrador pulsa «Nuevo productor», en el encabezado de la lista. Se abre un diálogo con el formulario y el foco va a «Nombre completo».
2. Llena nombre, cédula, municipio (del catálogo del Cauca) y celular.
3. El sistema valida con lista blanca: nombre de 3 a 80 caracteres, cédula de 6 a 10 dígitos, municipio del catálogo y celular de 10 dígitos que empiece por 3. Los errores salen en cada campo y el diálogo sigue abierto.
4. Guarda el productor activo, cierra el diálogo, y la lista lo muestra con la cédula enmascarada (`CC •••• 4821`).

**Flujo alternativo A0: cancelar.** «Cancelar» o Esc cierran el diálogo sin guardar y el foco vuelve al botón que lo abrió. Al abrirlo otra vez, el formulario empieza vacío.

*Por qué un diálogo:* con el formulario al lado, la tabla no cabía en un escritorio de 1280 o 1440 px y la columna de acciones quedaba fuera de la vista. Así la tabla usa todo el ancho.

*Por qué se enmascara:* la cédula completa nunca sale al navegador, para reducir la exposición de datos personales.

**Flujos excepcionales**
- **E1. Datos inválidos.** Responde 400 con el error en cada campo. También se rechazan los campos que no están en la lista blanca y las claves que empiezan con `$` (inyección NoSQL).
- **E2. Cédula repetida.** Responde 409 con «Ya existe un productor con esa cédula.». El índice único `productores_documento_unico` es la defensa final.

### 3.2 Editar un productor y su cédula

**Flujo normal: se registró con la cédula correcta.** «Editar», en la fila, abre el mismo diálogo («Editar productor») con los datos actuales. Al guardar, el diálogo se cierra y el foco vuelve al «Editar» de esa fila. Al editar, el campo de la cédula queda vacío y solo se cambian nombre, municipio o teléfono. Dejar la cédula vacía significa «conservar la actual».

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
2. El productor queda inactivo. **Si tiene cuenta, su usuario también se desactiva** y se cierran sus sesiones (`version_sesion` +1 y se borran sus documentos de `sesiones`).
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
1. El administrador pulsa «Crear usuario», en el encabezado de la lista. Se abre un diálogo con el formulario (como en 3.1: Cancelar o Esc lo cierran sin guardar).
2. Escribe nombre y correo, y elige el rol: productor o catador. La opción administrador solo aparece para el administrador principal (ver 4.5).
3. El sistema valida, genera una **contraseña temporal** al azar (por ejemplo `k7Pq-x3Mz-9tRw`), guarda solo su hash y marca `debe_cambiar_contrasena`.
4. Cierra el formulario y muestra la contraseña **una sola vez**, en otro diálogo con un botón «Copiar». Al pulsar «Listo», se borra de la pantalla y el foco vuelve a «Crear usuario». Esc no cierra ese diálogo, para no perderla por accidente.
5. El administrador se la entrega a la persona, que la cambia en su primer ingreso (caso 2).

*Por qué la genera el sistema:* así el administrador no inventa contraseñas débiles ni repetidas, y en la base solo queda el hash.

**Flujos alternativos**
- **A1. Rol productor.** Aparece el selector con los productores **activos que todavía no tienen cuenta**, y debajo «¿No está? Regístralo primero en Productores», con enlace a `/productores`. *Por qué:* la persona tiene que existir como productor (cédula, municipio) antes de tener cuenta.
- **A2. Rol productor sin productores disponibles.** El aviso «Todos los productores activos ya tienen cuenta.» y el enlace a Productores reemplazan al selector. Si se intenta guardar, el error dice «Primero registra al productor en Productores».
- **A3. Rol administrador (solo el principal).** Antes de crear la cuenta se pide confirmación, en un diálogo encima del formulario: «Vas a crear una cuenta con acceso total al sistema. ¿Continuar?». Si cancela, no se crea nada y el formulario sigue abierto. *Por qué:* es el rol con más poder, y un clic equivocado en el selector no debería bastar para crearlo.

**Flujos excepcionales**
- **E1. Correo repetido.** Responde 409 con «Ya existe un usuario con ese correo.».
- **E2. El productor elegido ya tiene cuenta, o lo desactivaron mientras tanto.** Responde 409 con «Ese productor ya tiene cuenta.» o 400 con «El productor no existe o está inactivo.». La pantalla vuelve a cargar el selector.
- **E3. Se envía `productor_id` con otro rol.** Responde 400 con «Solo el rol productor tiene productor asociado.».
- **E9. Correo reservado.** El correo es `ADMIN_PRINCIPAL_CORREO` (sin distinguir mayúsculas), exista o no esa cuenta: responde 409 con «Ese correo está reservado para el administrador principal.» (ver 4.5).
- **E10. Crear un administrador sin ser el principal.** Si el rol pedido es administrador y quien opera no es el principal (o `ADMIN_PRINCIPAL_CORREO` no está definida), responde 403 `cuenta_protegida` con «Solo el administrador principal crea cuentas de administrador.» y no crea nada. La pantalla muestra ese mensaje. Va después de la validación (400) y del correo reservado (409, E9 y E11).
- **E11. Dominio de la demostración.** El correo termina en `@bitacora.example` (`DOMINIO_DEMO` y `es_correo_demo` en `catalogos.py`, sin distinguir mayúsculas ni espacios de los extremos): responde 409 `correo_reservado` con «Los correos @bitacora.example están reservados para las cuentas de demostración.» y no crea nada. *Por qué:* `cargar_demostracion --reiniciar` borra los usuarios de ese dominio, así que una cuenta real con él desaparecería en el siguiente reinicio. La regla está en `crear_con_temporal` y `editar` (solo la API), no en `crear_usuario`: `cargar_demostracion` crea las cuentas demo con `crear_usuario` directo. La CLI `crear_administrador` también rechaza el dominio.

### 4.2 Editar

**Flujo normal:** «Editar», en la fila, abre el diálogo «Editar a …» con el nombre y el correo actuales. Se cambian **solo el nombre y el correo**. El rol no se cambia nunca. *Por qué:* cambiar de rol a una cuenta mezclaría historiales (por ejemplo, las catas de alguien que pasa a productor). Si hace falta otro rol, se crea otra cuenta.

**Flujos alternativos**
- **A1. Cambia el correo.** Se cierran todas las sesiones de esa cuenta (`version_sesion` +1 y se borran sus documentos de `sesiones`), porque el correo es el dato con que se entra.
- **A2. El administrador cambia su propio correo.** Su sesión también se cierra (`session.clear()`, sin documentos en `sesiones`) y la respuesta lo lleva a `/iniciar-sesion?motivo=expirada`. No se abre una sesión nueva: entra con el correo nuevo, y ese ingreso crea su documento.

**Flujos excepcionales**
- **E4.** El correo ya lo usa otra cuenta (409).
- **E8.** Editar (nombre o correo) un administrador protegido (403, ver 4.5).
- **E9.** Poner el correo del principal a cualquier otra cuenta, incluida la propia (409, ver 4.5).
- **E11.** Cambiar el correo a uno de `@bitacora.example` (409 `correo_reservado`, como en 4.1). Solo si el correo cambia: una cuenta que ya lo tiene y solo corrige el nombre no recibe el 409 (si es demo, sigue el 403 `cuenta_demo` de 10.4).

*Perfil (caso 12):* cada cuenta, incluido el principal, cambia su propio nombre desde «Perfil». Es la única vía para el nombre del principal; su correo sigue fijo (4.5).

### 4.3 Restablecer la contraseña

**Flujo normal**
1. El administrador confirma «¿Restablecer la contraseña de …?».
2. El sistema genera otra temporal, marca `debe_cambiar_contrasena` y cierra las sesiones de esa cuenta (`version_sesion` +1 y se borran sus documentos de `sesiones`).
3. La muestra una sola vez, como al crear.

**Flujos excepcionales**
- **E5. Su propia cuenta.** Responde 409 con «Para tu cuenta usa Cambiar contraseña.». *Por qué:* si no, el administrador vería su propia temporal, que es una contraseña conocida por la pantalla.
- **E8.** Un administrador protegido (403, ver 4.5).

### 4.4 Desactivar y activar

**Flujo normal:** desactivar impide entrar y cierra sus sesiones. Si es productor, su registro en `productores` también queda inactivo, y al activarlo se reactivan los dos.

**Flujos excepcionales**
- **E6. Su propia cuenta.** Responde 409 con «No puedes desactivar tu propia cuenta.».
- **E7. El último administrador activo.** Responde 409 con «Debe quedar al menos un administrador activo.». *Por qué:* sin administrador nadie podría crear usuarios ni reactivar cuentas, y el sistema quedaría huérfano.
- **E8.** Desactivar o activar un administrador protegido (403, ver 4.5).

### 4.5 El administrador principal

Crear, desactivar, activar, restablecer la contraseña y editar (nombre o correo) siguen una regla aparte cuando la cuenta es de un administrador. El administrador principal es la cuenta cuyo correo coincide con la variable de entorno opcional `ADMIN_PRINCIPAL_CORREO`, sin distinguir mayúsculas.

- Nadie modifica al principal desde «Usuarios», ni siquiera él mismo (ni el nombre ni el correo). Si cambiara el correo, dejaría de coincidir con la variable y perdería su condición sin darse cuenta. Su propio nombre sí lo cambia desde «Perfil» (caso 12), que solo toca el nombre.
- Solo el principal crea o modifica a **otros** administradores. Crear uno sin ser el principal responde 403 (E10 de 4.1). La CLI `crear_administrador` no pasa por la API y sigue siendo la vía para crear al principal.
- Si la variable no está definida, ningún administrador crea ni modifica a otro desde la app.
- Sobre productores y catadores, todo sigue igual para cualquier administrador. Un administrador que no es el principal edita su propio nombre y correo.
- **El correo del principal está reservado.** La API no crea una cuenta con ese correo ni se lo pone a otra (incluida la propia), exista o no la cuenta del principal: responde 409 `correo_reservado` (E9). Si no, cualquiera podría convertirse en principal. La cuenta del principal se crea solo con la CLI `crear_administrador`.

**Excepcional E8. Cuenta de administrador protegida.** Responde **403** con «Esta cuenta de administrador no se puede modificar desde la aplicación.», y la base no cambia.
- La condición va en el filtro de la escritura: excluye el correo principal (expresión regular anclada, sin distinguir mayúsculas) y, si quien opera no es el principal, excluye `rol: administrador`. Así la comprobación y el cambio son una sola operación atómica. Si el filtro no coincide, una segunda lectura elige entre 404 y 403.
- La lista (`GET /api/usuarios`) envía `acceso_modificable` en cada fila, calculado con la misma regla, y la pantalla oculta «Editar», «Restablecer contraseña», «Desactivar» y «Activar» donde daría 403 (en su lugar muestra «Protegida», o solo «Tu cuenta» en la fila del principal). La API sigue siendo la que decide.
- La página `/usuarios` recibe `puede_crear_administradores` (`servicios/usuarios.py`, calculado con la misma regla) y solo con ese dato dibuja la opción de rol administrador. El JavaScript no repite la regla.
- Lo excepcional (por ejemplo, cambiar el correo del principal) se hace por Compass con `bitacora_admin`, actualizando también la variable en Render.

*Por qué:* sin esta regla, un administrador podría desactivar a los demás, o reactivar una cuenta que el principal desactivó a propósito, y quedarse con el control. Con la regla, el principal es la única cuenta que no se puede perder desde la app. Las demás cuentas de administrador dependen de él, y sin principal definido ninguna puede actuar contra otra.

---

## 5. Gestionar fincas

- **Actores:** el productor, sobre sus propias fincas, y el administrador, solo para consultar. El catador no tiene acceso: ni la pantalla ni la API (403).
- **Dónde está:** pantallas `/fincas`, `/fincas/registrar` y `/fincas/<id>/editar`, API `/api/fincas` (`aplicacion/rutas/fincas.py`, `aplicacion/servicios/fincas.py`).
- **Idea clave, la propiedad:** el `productor_id` de la finca sale **siempre** del usuario en sesión, que se vuelve a leer de la base en cada petición. Nunca viene del cuerpo ni de la URL. Todas las consultas del productor llevan ese campo en el filtro.

*Por qué el administrador solo consulta:* la propuesta dice que el productor es quien «registra sus fincas» y que la cooperativa «ve toda la información». Así, la regla de propiedad no tiene excepciones: ninguna petición puede decidir de quién es una finca.

### 5.1 Registrar una finca (productor)

**Flujo normal**
1. En «Mis fincas», el productor pulsa «Registrar finca».
2. Llena el nombre, la vereda, el municipio (del catálogo del Cauca), la altura en msnm, las hectáreas en café y las variedades (de una a cinco).
3. El sistema valida con lista blanca:
   - nombre y vereda de 2 a 80 caracteres;
   - municipio del catálogo;
   - altura entera de 1.200 a 2.300;
   - hectáreas de 0,1 a 50, con hasta 2 decimales;
   - variedades del catálogo, sin repetir.
4. Recorta los espacios de los extremos y deja uno solo entre palabras («  La   Esperanza » queda «La Esperanza»).
5. Guarda la finca con el `productor_id` de la sesión y la fecha de creación. Las hectáreas se guardan siempre como decimal (`double`), aunque lleguen como entero.
6. Vuelve a «Mis fincas», donde aparece la finca nueva.

### 5.2 Editar una finca (productor)

**Flujo normal**
1. En «Mis fincas», el productor pulsa «Editar» en una de sus fincas.
2. El formulario se llena con los datos actuales.
3. El sistema aplica las mismas validaciones del registro.
4. Actualiza con un `update_one` cuyo filtro es `{_id, productor_id de la sesión}` y cuyo `$set` lleva solo los campos de la lista blanca. Nunca reemplaza el documento, así que `productor_id` y `creado_en` no cambian.

*Por qué editar no cambia los lotes:* cada lote guarda en `origen` una copia de la finca (nombre, vereda, municipio y altura) del momento en que se registró (`modelo_de_datos.md`, sección 3.4). Si se corrige la altura de la finca, los lotes ya registrados conservan la que tenían, como pide la trazabilidad (EUDR).

*Por qué no se pueden borrar:* los diseños solo permiten editarlas (`modelo_de_datos.md`, sección 5.3), y una finca con lotes es parte de su historia.

### 5.3 Listar

**Flujo normal del productor.** «Mis fincas» muestra solo sus fincas, ordenadas por nombre, con la vereda, el municipio, la altura, las hectáreas y las variedades. Arriba, la cuenta: «2 fincas · 5,5 ha en café». En el celular, la tabla se ve como tarjetas.

**Flujo normal del administrador.** «Fincas» muestra las de todos los productores, con una columna «Productor». No tiene «Registrar finca» ni «Editar». Puede filtrar por productor; el selector incluye a todos, también a los inactivos, marcados con «(inactivo)».

**Flujos alternativos**
- **A1. Productor sin fincas.** En lugar de la tabla aparece «Todavía no tienes fincas» con el botón «Registrar mi primera finca».
- **A2. Filtro del administrador sin resultados.** Si el productor elegido no tiene fincas, la API responde 200 con la lista vacía, y la pantalla dice «Este productor no tiene fincas».

### 5.4 Flujos excepcionales

- **E1. Datos inválidos.** Responde 400 con el error en cada campo, por ejemplo «Puede tener como máximo 2 decimales.» o «Elige al menos 1.». La pantalla los marca debajo de cada campo.
- **E2. Campos extra.** Cualquier campo fuera de la lista blanca, incluidos `productor_id`, `creado_en` y `_id`, responde 400 con «Campo no permitido.» y no se guarda nada. Las claves que empiezan con `$` o tienen `.` también se rechazan (inyección NoSQL). Al productor no se le acepta ningún parámetro en la lista: `?productor_id=` responde 400.
- **E3. Nombre repetido.** Responde 409 con «Ya tienes una finca con ese nombre.». La comparación no distingue mayúsculas ni tildes: «El Mirador», «el mirador» y «El Miradór» son la misma finca. La ñ sí cuenta como otra letra: «Peña» y «Pena» son distintas. Los espacios internos también cuentan: «Finca 1» y «Finca1» son distintas (los de los extremos y los repetidos ya se normalizaron en el paso 4). Dos productores sí pueden tener fincas con el mismo nombre. *Por qué:* la defensa final es el índice único `fincas_productor_nombre_unico`, con intercalación española de nivel 1.
- **E4. Finca ajena o inexistente.** `GET` y `PUT` responden **404** con el mismo cuerpo («No se encontró la finca.»), y la página de edición muestra el mismo 404. *Por qué:* así un productor no puede averiguar qué fincas existen cambiando el id en la URL.
- **E5. Identificador mal formado.** En la API responde 400 sin consultar la base. En la página de edición responde 404, como cualquier enlace que no existe.
- **E6. Sesión vencida o invalidada.** Después de 8 horas, al cerrarla desde «Perfil» en otro equipo, al cambiar la contraseña o si desactivan la cuenta, la API responde 401 y la pantalla muestra «Tu sesión expiró».
- **E7. Rol no autorizado.** El catador recibe 403 en las pantallas y en la API. El administrador recibe 403 al registrar o editar, tanto en la API (`POST` y `PUT`) como en las páginas de los formularios.
- **E8. CSRF ausente o inválido.** Como en todas las escrituras, responde 400 (ver «Convenciones»).

---

## 6. Gestionar lotes

- **Actores:** el productor, sobre sus propios lotes, y el administrador, solo para consultar. El catador no tiene acceso: ni las pantallas ni la API (403). Su búsqueda (`/buscar`) llegará con la cata, a ciegas.
- **Dónde está:** pantallas `/lotes`, `/lotes/registrar` y `/lotes/<id>`, API `/api/lotes` (`aplicacion/rutas/lotes.py`, `aplicacion/servicios/lotes.py`).
- **Idea clave, la propiedad:** igual que en las fincas, el `productor_id` del lote sale **siempre** del usuario en sesión, releído de la base en cada petición. Nunca viene del cuerpo ni de la URL. Todas las consultas del productor llevan ese campo en el filtro.

*Por qué el administrador solo consulta:* la propuesta dice que el productor «registra sus fincas y sus lotes» y que la cooperativa «ve toda la información». Así, la regla de propiedad no tiene excepciones: ninguna petición puede decidir de quién es un lote. Por eso el menú del administrador no tiene «Registrar lote» ni «Registrar etapa».

### 6.1 Registrar un lote (productor)

**Flujo normal**
1. En «Mis lotes», el productor pulsa «Registrar lote». Se abre un asistente de cuatro pasos.
2. **Finca:** elige una de sus fincas. La lista sale de `GET /api/fincas`, que ya filtra por la sesión.
3. **Variedad y proceso:** elige la variedad (del catálogo) y el **proceso**: lavado, honey o natural.
4. **Cosecha:**
   - fecha de inicio y fecha de fin (opcional; si se deja vacía, la cosecha fue de un solo día);
   - kg de cereza (más de 0 y hasta 100.000, con hasta 2 decimales);
   - % de cereza madura (de 0 a 100, con hasta 2 decimales).
5. **Confirmar:** ve un resumen y el «Código que se asignará», que es `valor + 1` del contador, leído sin incrementarlo (`GET /api/lotes/siguiente-codigo`).
6. Al guardar (`POST /api/lotes`), el sistema:
   - valida con lista blanca;
   - comprueba que la finca sea suya (`{_id, productor_id de la sesión}`);
   - asigna el código `CAU-AAAA-NNNN` con un contador atómico por año (el año de Colombia);
   - copia el `origen` (finca, vereda, municipio, altura y nombre del productor) leyéndolo de la base;
   - crea el lote `en_proceso`, con la cosecha **completada**.
7. Lleva al detalle del lote nuevo.

*Por qué el proceso es fijo:* define qué campos lleva el Beneficio, que es el esquema flexible de MongoDB. Cambiarlo dejaría datos que no corresponden. Ninguna ruta lo modifica, y el `oneOf` del validador lo respalda.

*Por qué `origen` es una copia:* si mañana se corrige la altura o el nombre de la finca, los lotes ya registrados conservan lo que tenían, como pide la trazabilidad (EUDR). Un lote nuevo sí toma los datos actuales de la finca.

**Flujos alternativos**
- **A1. Productor sin fincas.** El primer paso muestra «Primero registra una finca» y el botón «Registrar mi primera finca», en lugar de la lista. No se puede avanzar. *Por qué:* todo lote sale de una finca; sin ella no hay origen que copiar.
- **A2. Otro lote se guardó en medio.** El código de «Confirmar» era una vista previa. Si otro productor guardó antes, este lote recibe el número siguiente, y el detalle muestra el código asignado de verdad.
- **A3. Cosecha de un solo día.** Sin fecha de fin, la fecha de fin es igual a la de inicio.

**Flujos excepcionales**
- **E1. Finca ajena o inexistente.** Responde **404** con el mismo cuerpo en los dos casos («No se encontró la finca.»), y no se gasta ningún número del contador. *Por qué:* así un productor no puede averiguar qué fincas existen probando identificadores.
- **E2. Datos inválidos.** Responde 400 con el error en cada campo, y el asistente vuelve al paso donde está el campo. Por ejemplo:
  - kilos en 0 («Debe ser mayor que 0.»), más de 100.000 o con más de 2 decimales;
  - porcentaje fuera de 0 a 100 (en pantalla: «Va de 0 a 100. Escribiste 120.»);
  - proceso o variedad fuera del catálogo;
  - una fecha futura («La fecha no puede ser futura.»), una fecha que no existe (`2026-02-30`) o una fecha de fin anterior a la de inicio;
  - un `finca_id` mal formado («Elige una de tus fincas.»).
- **E2b. Cosecha fuera de los límites de fechas** (`ANTIGUEDAD_MAXIMA_COSECHA_DIAS` y `DURACION_MAXIMA_COSECHA_DIAS` en `aplicacion/catalogos.py`). Responde 400 con el error en el campo:
  - inicio de hace más de 180 días («No puede ser anterior al 06 jun 2026: la cosecha debe ser de los últimos 180 días.»; justo 180 sí se acepta);
  - una cosecha de más de 7 días entre el inicio y el fin («La cosecha no puede durar más de 7 días.»).

  *Por qué:* el Cauca tiene dos cosechas al año, separadas unos seis meses, así que 180 días deja registrar tarde la cosecha anterior sin convertir la trazabilidad en historia. Un lote es un pase de recolección, y mezclar cereza de muchos días da maduración dispareja y fermentación de la que esperó. Los límites corren al registrar: los lotes ya guardados no se revalidan. El formulario pone los mismos `min` y `max` en los campos de fecha (`data-limites` del `<form>`, desde `limites_fechas()`).
- **E3. Campos que pone el backend.** `productor_id`, `codigo`, `estado`, `origen`, `etapas`, `_id` o `creado_en` en el cuerpo responden 400 con «Campo no permitido.». Las claves que empiezan con `$` o tienen `.` también se rechazan (inyección NoSQL). *Por qué:* nadie puede registrar un lote a nombre de otro productor ni inventar su código.
- **E4. Peticiones simultáneas.** Si dos productores guardan a la vez, el `find_one_and_update` con `$inc` les da números distintos. Si el contador del año todavía no existe, los dos intentan crearlo y uno puede fallar por clave duplicada: ese reintenta una vez y recibe el número siguiente. El índice único `lotes_codigo_unico` es la defensa final.
- **E5. Se llegó a 9.999 lotes en el año.** El validador del contador lo impide y la respuesta es 409 con «Se alcanzó el máximo de 9.999 lotes de este año.».

### 6.2 Listar y buscar

**Flujo normal del productor.** «Mis lotes» muestra solo sus lotes, del más reciente al más antiguo por «Última actividad». Cada fila tiene:
- el código, con enlace al detalle;
- la finca y su municipio;
- el proceso («Honey rojo»);
- la etapa actual («Beneficio · pendiente», «Secado · en curso»…);
- la fecha de la última actividad.

Puede filtrar por finca, proceso y estado, y buscar por código. En el celular, la tabla se ve como tarjetas.

**Flujo normal del administrador.** «Lotes» muestra los de todos, con una columna «Productor», y no tiene «Registrar lote».
- Puede filtrar por municipio, proceso y estado (incluido «Activos», que son los que no se han vendido) y buscar por código o por nombre del productor.
- El buscador «Buscar lote» de la barra lateral lleva aquí con la búsqueda escrita, y la opción «Buscar» de la barra inferior también lleva a esta lista.

**En las dos listas:**
- Arriba aparece la cuenta, por ejemplo «6 lotes con estos filtros · 76 en total».
- Los filtros activos se ven como etiquetas que se quitan una por una o con «Quitar todos».
- Los filtros quedan en la dirección, así que recargar la página los conserva.

**Flujos alternativos**
- **A1. Productor sin lotes.** En lugar de la tabla aparece «Aún no tienes lotes registrados» con el botón «Registrar mi primer lote».
- **A2. Filtros sin resultados.** La API responde 200 con la lista vacía, y la pantalla dice «Ningún lote coincide con estos filtros» con el botón «Quitar filtros».
- **A3. Administrador sin lotes en el sistema.** «Todavía no hay lotes. Cada productor registra sus lotes desde su cuenta.».

**Flujos excepcionales**
- **E1. Filtros inválidos.** Un estado, proceso o municipio fuera del catálogo, o un texto de más de 40 caracteres, responde 400. Al productor no se le aceptan `municipio` ni `productor_id`, y al administrador no se le acepta `finca_id`: también 400. *Por qué:* lista blanca de parámetros, igual que en los cuerpos.
- **E2. Búsqueda con caracteres especiales.** El texto se escapa con `re.escape()` antes de usarlo en `$regex`: buscar `.*` no lista todos los lotes.
- **E3. Filtro por una finca ajena.** El filtro de propiedad sigue en la consulta: la lista sale vacía, sin revelar nada de esa finca.

### 6.3 Ver el detalle

**Flujo normal.** El detalle (`/lotes/<id>`) muestra:
- el sello del lote: código, «Cosecha oct 2026», finca, vereda y municipio, y el estado;
- los datos del origen: productor, municipio, variedad, altura, proceso y, cuando exista, el pergamino seco;
- la **línea de trazabilidad** con las cuatro etapas (completada, en curso o pendiente), sus fechas y sus datos, con «Ver todo» cuando una etapa tiene muchos datos, y la cuenta «1 de 4 etapas completadas»;
- la cata, cuando exista.

**Flujo alternativo A1: lote recién registrado.** Solo la cosecha está completada. El Beneficio aparece como etapa actual, «Pendiente», y el Secado y la Venta como pendientes.

**Flujos excepcionales**
- **E1. Lote ajeno o inexistente.** La API responde **404** con el mismo cuerpo («No se encontró el lote.»), y la página muestra el mismo 404. *Por qué:* así un productor no puede averiguar qué lotes existen cambiando el id en la URL.
- **E2. Identificador mal formado.** En la API responde 400 sin consultar la base. En la página responde 404, como cualquier enlace que no existe.

### 6.4 Eliminar un lote (productor dueño)

**Flujo normal**
1. En el detalle, el productor dueño ve «Eliminar lote» solo si el lote **no tiene cata ni venta** (la API envía `se_puede_eliminar`).
2. Confirma en el diálogo «¿Eliminar el lote CAU-2026-0158? Se borran la cosecha y todas las etapas registradas del lote. No se puede deshacer.».
3. El sistema hace un `delete_one` cuyo filtro lleva la condición completa: `{_id, productor_id de la sesión, cata: {$exists: false}, "etapas.venta": {$exists: false}}`.
4. Vuelve a «Mis lotes» con el aviso «Se eliminó el lote …».

*Por qué la condición va en el filtro:* el borrado es atómico. Si la cata se registra en el mismo instante, el filtro ya no coincide y el lote no se borra; nunca se lee primero y se borra después.

*Por qué el número no se reutiliza:* el código eliminado queda como hueco en el consecutivo. Así un código impreso en un saco nunca puede apuntar a otro lote.

**Flujos excepcionales**
- **E1. El lote ya tiene cata o venta.** Responde **409** con «Este lote ya tiene cata o venta y no se puede eliminar.», y no se borra nada. Si de verdad hay que retirarlo, es un caso excepcional que corrige la cooperativa por Compass con `bitacora_admin`, dejando registro (`modelo_de_datos.md`, sección 5.3).
- **E2. Lote ajeno, inexistente o ya eliminado.** Responde 404, igual en los tres casos.
- **E3. El administrador o el catador intentan eliminar.** Responde 403. El administrador ve el detalle, pero nunca el botón: para él `se_puede_eliminar` es siempre falso.

### 6.5 Excepcionales comunes

- **E1. Sesión vencida o invalidada.** Después de 8 horas, al cerrarla desde «Perfil» en otro equipo, al cambiar la contraseña o si desactivan la cuenta, la API responde 401 y la pantalla muestra «Tu sesión expiró».
- **E2. Rol no autorizado.**
  - El catador recibe 403 en todas las pantallas y en toda la API de lotes.
  - El administrador recibe 403 al registrar o eliminar (`POST` y `DELETE`), en `siguiente-codigo` y en la página `/lotes/registrar`.
- **E3. CSRF ausente o inválido.** Como en todas las escrituras, `POST` y `DELETE` responden 400 (ver «Convenciones»).
- **E4. Demasiadas escrituras.** Más de 30 por minuto desde la misma IP responden 429.

## 7. Registrar etapas: beneficio y secado

- **Actor:** el productor dueño del lote. El administrador solo consulta (caso 6) y el catador no tiene acceso.
- **Dónde está:** pantalla `/etapas/registrar` (con `?lote=<id>` desde el detalle) y API `PUT /api/lotes/<id>/etapas/<beneficio|secado>` (`aplicacion/servicios/etapas.py`).
- **Idea clave, la transición atómica:** la condición completa va en el filtro del `update_one`: dueño, proceso, lote `en_proceso`, etapa anterior completada, orden de las fechas, y la etapa inexistente o en curso. Nunca se lee el lote para decidir y se escribe después (`modelo_de_datos.md`, sección 5.1).

**Flujo normal**
1. El productor entra por «Registrar etapa» (menú o barra inferior) o por el botón del mismo nombre en el detalle del lote. Ese botón solo aparece para el dueño y si hay una etapa disponible (`etapa_registrable`).
2. **Lote:** elige uno de sus lotes **en proceso**, que son justo los que tienen beneficio o secado por registrar (la lista incluye también los catados y en venta, para la venta del caso 9). Cada tarjeta muestra el código, la finca, el proceso y «Sigue: Beneficio» o «En curso: Secado».
3. **Etapa:** ve las cuatro etapas. Solo puede elegir la que toca; las demás aparecen inactivas con su motivo: «Completada · 17 nov 2026», «Pendiente · primero el beneficio», o para la Venta «Pendiente · primero la cata».
4. **Datos:**
   - El proceso aparece fijo, con un candado: «Proceso: Honey rojo · definido al registrar el lote».
   - Elige «Sigue en curso» o «Ya terminó».
   - Escribe la fecha de inicio (se sugiere el fin de la etapa anterior). Si eligió «Ya terminó», escribe también la fecha de fin.
   - Llena los campos:
     - **Lavado:** horas de fermentación, tipo de tanque, número de lavadas, % de flotes retirados y pergamino húmedo (opcional).
     - **Honey:** tipo (amarillo, rojo o negro), % de mucílago conservado y pergamino húmedo (opcional).
     - **Natural:** días de secado en cereza y método (camas africanas, marquesina o patio).
     - **Secado:** método (marquesina, patio o secador mecánico), días (de 1 a 60), humedad final y kg de pergamino seco.
5. **Confirmar:** ve un resumen y un solo botón, «Guardar en curso» o «Completar etapa», según lo que eligió.
6. El sistema valida con la lista blanca de **esa etapa y ese proceso**, arma el subdocumento y lo escribe con `$set` en un `update_one` cuyo filtro lleva la condición completa. También actualiza `actualizado_en`.
7. **Al completar el secado,** el lote pasa a `listo_para_cata` **en la misma escritura**.
8. Lleva al detalle del lote, con la línea de trazabilidad actualizada.

*Por qué la elección va en «Datos» y no en «Confirmar»:* la fecha de fin solo existe si la etapa terminó. Elegir antes de llenar los datos permite mostrar ese campo y marcar todo como obligatorio en el mismo paso.

*Por qué una lista blanca por proceso:* es el esquema flexible de MongoDB visto desde el backend. Un lote lavado no puede recibir `tipo_honey`. El `oneOf` del validador repite la regla como segunda defensa.

*Por qué completar el secado cambia el estado en la misma escritura:* así nunca existe un instante con el secado completo y el lote todavía «en proceso».

**Flujos alternativos**
- **A1. Guardar en curso varias veces.** Por ejemplo, el secado en el día 15 con humedad de 13,4 %. Mientras la etapa está en curso, los campos propios son opcionales y la humedad puede ir de 0 a 100. Cada guardado reemplaza el subdocumento completo, y el asistente precarga lo ya guardado. *Por qué:* el productor registra lo que sabe a medida que avanza, sin esperar a que la etapa termine.
- **A2. Completar sin pasar por «en curso».** Si la etapa ya terminó cuando la registra, la completa de una vez.
- **A3. Llegar desde el detalle.** Con `?lote=<id>`, el lote llega elegido y el asistente abre el paso «Etapa». Si ese lote ya no tiene etapas por registrar (o no es suyo), avisa y deja elegir otro de la lista.
- **A4. Sin lotes en proceso.** El primer paso muestra «No tienes lotes con etapas por registrar», con enlaces a «Mis lotes» y «Registrar lote».

**Flujos excepcionales**
- **E1. Orden incorrecto.** Por ejemplo, el secado sin el beneficio completado. Responde **409** con «Primero completa el beneficio.» y no escribe nada. El validador lo respalda con `dependencies`.
- **E2. Etapa completada o lote fuera de proceso.** Responde **409**:
  - si la etapa ya está completada: «Esta etapa ya está completada y no se puede cambiar.»;
  - si el lote está `listo_para_cata` o más adelante: «El lote ya no está en proceso: sus etapas ya no se pueden cambiar.».

  *Por qué:* una etapa completada es un registro de trazabilidad. Una corrección excepcional se hace por Compass con `bitacora_admin`, como el borrado de un lote con cata (`modelo_de_datos.md`, sección 5.3).
- **E3. Fechas inválidas.** Responden **400** con el error en el campo:
  - fecha futura según la hora de Colombia, o que no existe;
  - fecha de fin anterior a la de inicio;
  - fecha de fin al guardar en curso («La fecha de fin solo va al completar la etapa.»);
  - falta la fecha de fin al completar;
  - inicio anterior al fin de la etapa anterior («Debe ser igual o posterior al fin de la cosecha (17 nov 2026).»).

  *Por qué:* la línea de trazabilidad debe ser cronológica. La condición del orden también va en el filtro (`fecha_fin` de la etapa anterior `$lte` el nuevo inicio).
- **E3b. Fechas fuera de los límites del proceso** (`aplicacion/catalogos.py`: `ESPERA_MAXIMA_DIAS`, `DURACION_BENEFICIO_DIAS`, `DURACION_SECADO_DIAS` y `TOLERANCIA_DIAS_ETAPA`). Responden **400** con el error en el campo:

  | Regla | Límite | Campo | Por qué |
  |---|---|---|---|
  | Espera cosecha → beneficio | hasta 1 día después del fin de la cosecha | `fecha_inicio` | La cereza se despulpa (o se tiende, en natural) el mismo día o al siguiente: si espera, se fermenta en el costal. |
  | Beneficio lavado | 0 a 5 días | `fecha_fin` | Despulpado, fermentación (el campo admite hasta 120 h) y lavado. |
  | Beneficio honey | 0 a 2 días | `fecha_fin` | Despulpado y al secado con el mucílago, sin fermentar en tanque. |
  | Beneficio natural | 7 a 60 días | `fecha_fin` | Es el secado en cereza: toma de 15 a 35 días al sol, y menos de una semana no alcanza. 60 es el tope de `dias_secado_cereza`. |
  | Espera beneficio → secado | hasta 2 días después del fin del beneficio | `fecha_inicio` | El pergamino húmedo se pone a secar enseguida para evitar moho; un día de margen por clima o transporte. |
  | Secado | 1 a 60 días | `fecha_fin` | Secador mecánico: 1 o 2 días; patio o marquesina: de 8 a 25, hasta 40 con lluvia. 60 es el tope de `dias`. No termina el mismo día que empieza. |
  | Días escritos a mano (`dias_secado_cereza`, `dias`) | a lo sumo 1 día de diferencia con fin − inicio | el campo de días | Son el mismo dato dicho dos veces: si no coinciden, uno de los dos está mal. |

  Mensajes: «Debe ser a más tardar 1 día después del fin de la cosecha (17 nov 2026).», «El beneficio no puede durar más de 5 días.», «El secado dura al menos 1 día: revisa la fecha de fin.», «No coincide con las fechas: del 01 nov 2026 al 20 nov 2026 son 19 días.».

  La duración y la coherencia de los días solo se revisan **al completar**, porque en curso no hay fecha de fin: una etapa en curso desde hace tiempo se completa con una fecha de fin dentro del límite. La espera se revisa también en curso, y vuelve a revisarse cada vez que se guarda. La espera también va en el filtro (`fecha_fin` de la etapa anterior `$gte` el inicio menos la espera); la duración y los días no, porque dependen solo de lo que llega en la petición. Las etapas ya guardadas no se revalidan. El asistente pone los mismos `min` y `max` en las fechas y avisa antes de enviar.
- **E4. Humedad fuera de 10 a 12 % al completar el secado.** Responde **400**: el pergamino todavía no está seco. En curso sí se acepta.
- **E5. Kilos incoherentes.** Responden **400** si:
  - el pergamino húmedo supera los kg de cereza;
  - el pergamino seco supera al húmedo o, si no hay húmedo, a la cereza.

  Se revisa también en curso, siempre que el dato venga. *Por qué no va en el filtro:* los valores con los que se compara no pueden cambiar entre la lectura y la escritura (la cosecha no se edita y el secado exige el beneficio completado).
- **E6. Datos inválidos.** Responden **400** con el error en cada campo:
  - un campo de otro proceso o de otra etapa («Campo no permitido.»);
  - completar sin un campo obligatorio («Este campo es obligatorio.»);
  - un valor fuera de rango, de otro tipo o con más de 2 decimales;
  - campos que pone el backend (`estado`, `productor_id`, `proceso`, `etapas`, `actualizado_en`);
  - claves con `$` o `.`.
- **E7. Lote ajeno o inexistente.** Responde **404** con el mismo cuerpo («No se encontró el lote.»), sin revelar que existe. El nombre de etapa `cosecha` o cualquier otro que no sea `beneficio`, `secado` o `venta` también da 404. La venta se describe en el caso 9.
- **E8. Lectura desactualizada o peticiones simultáneas.** Si el lote cambió entre la lectura previa y la escritura (otra pestaña, dos clics), el filtro ya no coincide y no se escribe nada. Una segunda lectura solo elige la respuesta: 404 o 409 con el motivo. Con cinco «Completar» simultáneos, exactamente uno gana. El asistente muestra el aviso y vuelve a cargar los lotes.
- **E9. Rol no autorizado.** El administrador y el catador reciben 403, tanto en la API como en la página `/etapas/registrar`. Sin sesión, la API responde 401 y la página lleva al inicio de sesión.

## 8. Registrar la cata

- **Actor:** el catador. El administrador consulta las catas en «Catas» y el productor ve la de sus lotes en el detalle; ninguno de los dos registra catas.
- **Dónde está:** páginas `/catas/pendientes`, `/catas/pendientes/<id>` (formulario), `/catas/realizadas`, `/buscar` (catador) y `/catas` (administrador). API `/api/catas/...` (`aplicacion/servicios/catas.py`).
- **Idea clave, la cata a ciegas:** todo lo que recibe el catador (listas, formulario, búsqueda, respuesta al guardar y errores) sale de `PROYECCION_CATA_CIEGA`, una proyección de inclusión, y se arma otra vez en Python con solo las claves permitidas. Nunca recibe el productor, la finca, la vereda, el municipio ni la altura, ni antes ni después de catar (`modelo_de_datos.md`, sección 9.3).
- **Sin asignación:** todos los catadores ven todos los lotes listos para cata. El primero que guarda gana.

**Flujo normal**
1. El catador entra a «Catas pendientes» (menú o barra inferior). Ve cuántos lotes esperan, desde cuándo espera el más antiguo y la lista, del que más tiempo lleva esperando al más nuevo. Cada tarjeta muestra el código, el proceso y la variedad («Honey rojo · Caturra») y «Listo desde 10 nov 2026».
2. Elige un lote, o pulsa «Catar el siguiente lote» (el más antiguo).
3. El formulario muestra el sello «Cata a ciegas»: código, proceso, variedad, humedad final y muestra (350 g). Al lado: «No ves el productor ni la finca: así la calificación no se ve influida».
4. Escribe el puntaje SCA (de 0 a 100, con hasta dos decimales; acepta «84,50» o «84.50»). Mientras escribe, ve la clasificación y la escala resaltada. Es solo una guía.
5. Marca las notas de sabor (panela, cítrico, caramelo, chocolate, frutos rojos, floral; ninguna, algunas o todas) y escribe observaciones (opcionales, hasta 1.000 caracteres; 200 en una cuenta de demostración). El `maxlength` del campo lo pone el servidor con `maximo_observaciones(usuario)` de `servicios/catas.py`, la misma función que valida.
6. Pulsa «Guardar cata». El sistema valida con la lista blanca (`puntaje`, `notas`, `observaciones`), calcula la clasificación, pone el catador y la fecha, y escribe la cata con `$set` en un `update_one` cuyo filtro es `{_id, estado: "listo_para_cata", cata: {$exists: false}}`. **En la misma escritura** el lote pasa a `catado` y cambia `actualizado_en`.
7. Lleva a «Catas realizadas» con el aviso «Cata guardada».

*Por qué a ciegas:* el puntaje no debe depender de quién es el productor ni de la fama de la finca. El código `CAU-AAAA-NNNN` sí se muestra: solo dice el año y el consecutivo, no el origen. El riesgo que queda (un catador que conozca el código impreso en un saco) está aceptado y documentado.

*Por qué la clasificación la calcula el servidor:* así no se puede guardar «Excepcional» con 70 puntos. Los límites son < 80 «No especial», 80 a 84,99 «Muy bueno», 85 a 89,99 «Excelente» y 90 a 100 «Excepcional».

*Por qué no hay lectura previa:* la validación no depende del lote, así que basta la escritura con la condición en el filtro. Nunca se lee para decidir y se escribe después.

*Por qué la cata no se corrige:* es un registro de calidad hecho por alguien distinto al productor. Una cata registrada por error la corrige la cooperativa por Compass con `bitacora_admin`, dejando constancia (`modelo_de_datos.md`, sección 5.3).

**Flujos alternativos**
- **A1. Sin lotes por catar.** «Por catar: 0» y el aviso «No hay lotes por catar. Cuando un productor complete el secado de un lote, aparecerá aquí.», con el enlace a «Catas realizadas». La API responde 200 con la lista vacía.
- **A2. Búsqueda sin resultados.** «Buscar» (barra inferior) busca **solo por código**, entre sus pendientes y sus catas realizadas, con `re.escape()` y hasta 40 caracteres. Sin resultados: «Ningún lote con ese código». Buscar el nombre de un productor o de una finca nunca encuentra nada. *Por qué:* buscar por productor revelaría de quién es cada lote. Por eso el catador tampoco tiene el buscador «Código o productor» de la barra lateral.
- **A3. Sin catas realizadas.** «Todavía no has registrado catas», con el enlace a «Catas pendientes».
- **A4. Catas realizadas.** Muestra solo las suyas (filtro `cata.catador_id` de la sesión, índice `lotes_catador`), de la más reciente a la más antigua: código, proceso, variedad, puntaje, clasificación, notas y fecha. Siguen a ciegas, aunque el lote ya esté en venta.
- **A5. Lo que ven los demás.** El productor ve la cata en el detalle de su lote, con el nombre del catador y la fecha, y el lote ya no se puede eliminar. El administrador ve «Catas»: el aviso «N lotes esperan cata. El más antiguo, …, desde el …» y la tabla de catas con su origen y enlace al detalle. Esa lista se filtra por la existencia de la cata, no por el estado, para que los lotes en venta o vendidos sigan apareciendo.

**Flujos excepcionales**
- **E1. El lote ya tiene cata.** Responde **409** («Este lote ya fue catado.») y no escribe nada. El formulario vuelve a «Catas pendientes» con el aviso «Ese lote ya no está pendiente».
- **E2. El lote no está listo o no existe.** Si existe pero no está `listo_para_cata` (por ejemplo, en proceso), el registro responde **409** («Este lote no está listo para cata.»); si no existe, **404**. Las lecturas del catador (la API del lote pendiente y la página del formulario) responden **404** igual para un lote inexistente, ya catado o no listo. *Por qué:* el catador solo ve lo que le toca catar. El 409 de la escritura no lleva ningún dato del lote, y los identificadores no se pueden adivinar.
- **E3. Dos catas al mismo tiempo.** Dos o más catadores guardan el mismo lote a la vez: el filtro lleva la condición completa, así que exactamente una escritura coincide y las demás reciben 409. Con cinco catas simultáneas, exactamente una responde 200.
- **E4. Datos inválidos.** Responden **400** con el error en el campo: puntaje fuera de 0 a 100, con más de dos decimales, como texto, booleano o ausente; notas repetidas, fuera del catálogo o más de seis; observaciones de más de 1.000 caracteres (200 en una cuenta de demostración: «Puede tener como máximo 200 caracteres.»); campos que pone el backend (`clasificacion`, `catador_id`, `catador_nombre`, `fecha`, `estado`); claves con `$` o `.`. El validador `$jsonSchema` de `cata` repite la regla como segunda defensa (con el máximo general de 1.000: el de la demo solo lo aplica el backend).
- **E5. Rol no autorizado.** El administrador y el productor reciben **403** al registrar una cata y en las páginas y la API del catador. El catador recibe 403 en «Catas» del administrador y en toda la API de lotes.
- **E6. Sesión vencida o invalidada.** Después de 8 horas, al cerrarla desde «Perfil» en otro equipo o si desactivan la cuenta, la API responde 401 y la pantalla muestra «Tu sesión expiró». Las páginas llevan al inicio de sesión.
- **E7. CSRF ausente o inválido.** Responde 400 (ver «Convenciones») y no escribe nada.
- **E8. Demasiadas escrituras.** Más de 30 por minuto desde la misma IP responden 429.

## 9. Registrar la venta

- **Actor:** el productor dueño del lote. El administrador solo consulta (caso 6) y el catador no tiene acceso.
- **Dónde está:** el mismo asistente del caso 7, `/etapas/registrar` (con `?lote=<id>` desde el detalle), y la misma API, `PUT /api/lotes/<id>/etapas/venta` (`aplicacion/servicios/etapas.py`).
- **Idea clave, la transición atómica:** la condición completa va en el filtro del `update_one`: dueño, lote `catado` o `en_venta`, secado completado, cata con fecha anterior al día siguiente del inicio, y venta inexistente o en curso. El nuevo estado del lote se escribe en la misma operación (`modelo_de_datos.md`, sección 5.1).
- **Una sola venta por lote:** la venta es un subdocumento, `etapas.venta`, y no un arreglo. Se puede vender menos de lo disponible, pero al completarla el lote queda `vendido` y el resto no se puede vender en la app. *Por qué:* es lo que pasa en la práctica (el pergamino de un lote se le vende a un comprador), y así los reportes cuentan una venta por lote.

**Flujo normal**
1. Cuando el catador registra la cata, el lote queda `catado` y el detalle muestra «Registrar etapa» (`etapa_registrable: "venta"`). El productor entra por ese botón o por «Registrar etapa» del menú.
2. **Lote:** ve sus lotes en proceso, catados y en venta. El asistente pide `GET /api/lotes?estado=activos` y descarta los `listo_para_cata`, que esperan al catador. La tarjeta dice «Sigue: Venta» o «En curso: Venta».
3. **Etapa:** la Venta es la única activa; las otras tres aparecen completadas.
4. **Datos de la venta** (captura 19):
   - Elige «Sigue en curso» o «Ya terminó».
   - Escribe la fecha de inicio (se sugiere el día de la cata) y, si terminó, la fecha de fin.
   - Escribe el comprador, los kilos vendidos («Disponible: 236 kg de pergamino seco.») y el precio por kilo en pesos («31.200» o «31200»).
   - Ve el «Total de la venta» mientras escribe. Es solo una guía.
5. **Confirmar:** ve el resumen con el total y un solo botón, «Guardar en curso» o «Completar etapa». Si va a completar, se le avisa que la venta ya no se podrá cambiar y que el lote quedará vendido.
6. El sistema valida con la lista blanca de la venta (`comprador`, `kg_vendidos`, `precio_kg` y las fechas), calcula el total y escribe `etapas.venta` con `$set`, junto con el estado y `actualizado_en`, en un `update_one` cuyo filtro lleva la condición completa.
7. Guardar en curso deja el lote **`en_venta`**; completar lo deja **`vendido`**, en la misma escritura.
8. Lleva al detalle, que muestra la venta en la línea de trazabilidad: «4 de 4 etapas completadas», con comprador, precio, kilos y total.

*Por qué el total lo calcula el servidor:* `round(kg × precio)` en pesos enteros, redondeado con 0,5 hacia arriba y calculado en `Decimal`, nunca con lo que envíe el navegador. Si llega `total` en el cuerpo, se rechaza. Así nadie puede registrar un total que no corresponde.

*Por qué pesos enteros:* el peso colombiano no usa centavos en la práctica. Con enteros, las sumas de los reportes son exactas.

*Por qué el estado cambia en la misma escritura:* así nunca hay un lote con la venta completada y el estado `catado`.

**Flujos alternativos**
- **A1. Guardar en curso varias veces.** Por ejemplo, con el comprador y el precio ofrecido antes de pesar. Los campos son opcionales en curso. Cada guardado reemplaza el subdocumento completo, y el asistente precarga lo ya guardado. El total se guarda solo cuando hay kilos y precio. *Por qué:* la negociación con el comprador toma días, y el precio ofrecido ya sirve de registro.
- **A2. Completar sin pasar por «en curso».** Si la venta ya se cerró, la completa de una vez y el lote pasa de `catado` a `vendido`.
- **A3. Llegar desde el detalle.** Con `?lote=<id>`, el lote llega elegido. Si ya no tiene la venta por registrar (por ejemplo, se vendió en otra pestaña), avisa y deja elegir otro.
- **A4. Sin lotes por registrar.** Como en el caso 7: «No tienes lotes con etapas por registrar», con enlaces a «Mis lotes» y «Registrar lote».
- **A5. Lo que ven los demás.** El administrador ve el lote en venta o vendido en «Lotes», en su detalle y en «Catas» (la lista se filtra por la existencia de la cata, no por el estado). El catador sigue viendo su cata a ciegas en «Catas realizadas», sin la venta.

**Flujos excepcionales**
- **E1. Más kilos de los disponibles.** Si `kg_vendidos` pasa de `kg_pergamino_seco`, responde **400** con «No puede ser mayor que los 236 kg de pergamino seco.» en el campo, también en curso. El asistente lo avisa antes. El `$expr` del validador (`REGLA_KILOS_VENDIDOS`) lo repite como última defensa. *Por qué no va en el filtro:* el pergamino seco no cambia después de completar el secado, así que la lectura previa basta (mismo criterio de la coherencia de kilos del caso 7).
- **E2. El lote todavía no tiene cata.** En proceso o listo para cata, responde **409** con «Primero la cata: el lote todavía no tiene cata.» y no escribe nada. El filtro exige `cata.fecha`, no solo el estado: un lote marcado `catado` sin cata (por ejemplo, por un error en Compass) también da 409. *Por qué:* la cata va antes de la venta, porque el puntaje SCA define el precio del café especial.
- **E3. Venta ya completada.** Responde **409** con «Esta etapa ya está completada y no se puede cambiar.», tanto al guardar como al completar. *Por qué:* una venta cerrada es un registro de trazabilidad. Una corrección excepcional se hace por Compass con `bitacora_admin` (`modelo_de_datos.md`, sección 5.3).
- **E4. Fechas inválidas.** Responden **400** con el error en el campo, con las mismas reglas del caso 7 (no futuras, fin ≥ inicio, fin solo al completar y obligatoria al completar). Además, el inicio no puede ser anterior al día de la cata en Colombia: «Debe ser igual o posterior a la cata (21 nov 2026).». El mismo día sí se acepta. *Por qué:* no se vende un café antes de catarlo. La condición se repite en el filtro (`cata.fecha` < inicio + 1 día), porque la cata tiene hora y el inicio es la medianoche de Colombia.
- **E4b. Venta de más de 90 días** (`DURACION_VENTA_DIAS` en `aplicacion/catalogos.py`). Al completar, responde **400** con «La venta no puede durar más de 90 días.» en `fecha_fin`. No hay espera máxima entre la cata y el inicio de la venta. *Por qué:* la negociación, el pesaje, la entrega y el pago caben en tres meses; más tiempo ya es otra venta. En cambio, el pergamino seco reposa y se almacena varios meses antes de venderse, así que la espera desde la cata no se limita.
- **E5. Datos inválidos.** Responden **400** con el error en cada campo:
  - comprador de menos de 2 o más de 120 caracteres, o que no es texto (los espacios de los extremos y los repetidos se normalizan antes de medir);
  - precio que no es un entero de 1 a 1.000.000 (también `31200.5`, `"31200"` o `true`);
  - kilos que no son mayores que 0, que tienen más de 2 decimales o que no son un número;
  - completar sin comprador, kilos o precio («Este campo es obligatorio.»);
  - campos que pone el backend o de otra etapa (`total`, `estado`, `productor_id`, `kg_pergamino_seco`, `cata`…) y claves con `$` o `.`.
- **E6. Lote ajeno o inexistente.** Responde **404** con el mismo cuerpo («No se encontró el lote.»), aunque el lote ajeno esté catado. *Por qué:* no se revela qué lotes existen.
- **E7. Lectura desactualizada o peticiones simultáneas.** Si otra pestaña completó la venta entre la lectura previa y la escritura, el filtro ya no coincide: 409 y no se escribe nada. Con cinco «Completar» simultáneos, exactamente uno gana. Si la cata cambió (corrección por Compass), responde 409 con «La cata cambió. Recarga e inténtalo otra vez.».
- **E8. Eliminar un lote con venta.** Responde **409** («Este lote ya tiene cata o venta y no se puede eliminar.»): el filtro del `delete_one` exige `etapas.venta` inexistente (caso 6.4). El detalle ya no muestra «Eliminar lote».
- **E9. Rol no autorizado o sesión inválida.** El administrador y el catador reciben **403**. Sin sesión, o con la sesión vencida o invalidada (`version_sesion`), la API responde **401** y no escribe nada. Sin token CSRF, 400 (ver «Convenciones»). Más de 30 escrituras por minuto desde la misma IP responden 429.

## 10. Cuentas de demostración

- **Quiénes:** las cuentas con `es_demo: true`, que crea `herramientas/cargar_demostracion.py` (productores y catadores; nunca un administrador). Las comparten visitantes anónimos del portafolio, que entran a la vez con la misma cuenta.
- **Dónde está:** `aplicacion/seguridad/decoradores.py` (`ENDPOINTS_PERMITIDOS_DEMO` y el guardia de `requiere_sesion`), `rutas/autenticacion.py` (cerrar sesión), `rutas/demostracion.py` (entrada con un botón, sección 10.1), los topes en `servicios/fincas.py` y `servicios/lotes.py` (`MAXIMO_FINCAS_DEMO` y `MAXIMO_LOTES_DEMO`, en `aplicacion/catalogos.py`) y el reinicio de los datos en `servicios/demostracion.py` (sección 10.3). Las pruebas están en `pruebas/test_cuentas_demo.py`, `pruebas/test_entrada_demo.py`, `pruebas/test_reinicio_demo.py` y `pruebas/test_reinicio_automatico.py`.
- **Idea clave, la lista blanca:** el visitante recorre el flujo principal de su rol, pero nada de lo que haga afecta cuentas, sesiones de otros visitantes ni la configuración. Las lecturas (`GET`, `HEAD` y `OPTIONS`) pasan como para cualquier usuario. Una escritura solo pasa si su endpoint está en la lista blanca de su rol:

| Rol | Escrituras permitidas |
|---|---|
| Productor | Registrar y editar fincas (`fincas.crear` y `fincas.editar`), registrar y eliminar lotes (`lotes.crear` y `lotes.eliminar`) y registrar las etapas Beneficio, Secado y Venta (`lotes.registrar_etapa`) |
| Catador | Registrar la cata (`catas.registrar`) |
| Administrador | Ninguna en la base (no hay administrador de demostración; si existiera, queda de solo lectura) |
| Todos | Cerrar sesión (`autenticacion.cerrar_sesion`), que en la demo no escribe en la base |

*Por qué una lista blanca y no una negra:* una ruta nueva queda bloqueada para la demo hasta que alguien decida permitirla. La prueba que recorre `app.url_map` falla si aparece una escritura que no esté en la lista blanca, ni entre las públicas, ni bloqueada.

*Por qué el guardia va en `requiere_sesion`:* ahí ya se releyó el usuario de la base, y todas las rutas con sesión pasan por ese decorador (también `requiere_rol`, que lo envuelve). Como corre antes del chequeo de rol, un productor demo que llame a una ruta del administrador recibe también `demo_no_permitido`.

**Flujo normal**
1. El visitante entra con la cuenta de demostración de su rol: con un botón del inicio de sesión (10.1) o, como cualquier usuario, con su correo y su contraseña.
2. Navega todas las pantallas de su rol. En «Mis fincas» y «Mis lotes» registra, edita, elimina y registra etapas como cualquier productor. El catador registra la cata a ciegas.
3. Al «Cerrar sesión», el sistema borra solo su cookie. **No** sube `version_sesion`.

*Por qué cerrar sesión no invalida las demás:* subir la versión expulsaría a todos los visitantes que usan la misma cuenta en ese momento. La contracara es que una cookie copiada antes de salir sigue valiendo hasta las 8 horas. En una cuenta pública eso no importa: cualquiera puede entrar igual.

**Flujos alternativos**
- **A1. Cambiar la contraseña.** La página `/cambiar-contrasena` muestra «Esta acción no está disponible en la cuenta de demostración.» y «Volver al panel», sin el formulario. *Por qué:* si un visitante cambiara la contraseña, dejaría fuera a todos los demás.
- **A2. Perfil y pantallas futuras.** «Perfil» se ve en solo lectura, sin el formulario del nombre ni el enlace a «Cambiar contraseña» (caso 12, A2). El armazón recibe `usuario_armazon.es_demo` para ocultar lo que la demo no puede hacer. La lista blanca vive solo en el backend; el frontend no la duplica.

**Flujos excepcionales**
- **E1. Escritura fuera de la lista blanca.** Responde **403** con `{"error": "Esta acción no está disponible en la cuenta de demostración.", "codigo": "demo_no_permitido"}` y no escribe nada. Si la pantalla llega a hacer la petición, muestra el mensaje del servidor.
- **E2. Tope de fincas.** Si el productor demo ya tiene `MAXIMO_FINCAS_DEMO` (4) fincas, registrar otra responde **409** `tope_demo_fincas` con «La cuenta de demostración admite hasta 4 fincas.». Las fincas no se borran, por eso el tope es bajo (la productora pública empieza con 2).
- **E3. Tope de lotes.** Con `MAXIMO_LOTES_DEMO` (15) lotes, registrar otro responde **409** `tope_demo_lotes` con «La cuenta de demostración admite hasta 15 lotes. Elimina uno para registrar otro.». Se comprueba antes de asignar el código, así que el rechazo no gasta números del contador (la productora pública empieza con 7 lotes).
- **E4. Topes y peticiones simultáneas.** El tope se comprueba con `count_documents` y después se inserta: **no es atómico**. En Render corre un worker con 4 hilos (`despliegue.md`), así que hasta 4 registros simultáneos de la misma cuenta pueden pasar el conteo a la vez y superar el tope en 3 como máximo. *Por qué se acepta:* el exceso está acotado, el rate limit lo frena, y el reinicio de la demo lo limpia. Hacerlo atómico exigiría un contador por productor o una transacción solo para la demostración.

### 10.1 Entrar con un botón

- **Actor:** cualquier visitante, sin sesión y sin conocer la contraseña.
- **Dónde está:** la sección «¿Solo quieres conocer la plataforma?» de `/iniciar-sesion` (`estaticos/js/paginas/iniciar_sesion.js`) y `POST /demo/entrar/<rol>` (`aplicacion/rutas/demostracion.py`).
- **Precondición:** la variable de entorno `DEMO_HABILITADA` es verdadera (falsa por defecto). Sin ella, la sección no se dibuja y la ruta responde 404. En Render se activa junto con el reinicio automático (10.3), que limpia lo que registran los visitantes (`despliegue.md`).

**Flujo normal**
1. Debajo del formulario, separada por una línea con «o», la pantalla muestra «Probar como productor» («Registra lotes y sigue su proceso hasta la venta.»), «Probar como catador» («Califica lotes en cata a ciegas.») y la nota «Los datos de demostración se restablecen cada hora.».
2. El visitante pulsa uno. El JavaScript hace `POST /demo/entrar/productor` (o `catador`) con el token CSRF, como cualquier escritura.
3. El sistema busca la cuenta por el correo público del rol (`CORREOS_DEMO_POR_ROL` en `catalogos.py`) y exige además `es_demo: true`, `activo: true`, el rol esperado y que no deba cambiar la contraseña (`debe_cambiar_contrasena` distinto de `true`, así una cuenta sin el campo no queda fuera).
4. Si hace falta, reinicia los datos de la demo (sección 10.3, «Reinicio automático»). Si otro reinicio está en curso, no espera y sigue.
5. Abre la sesión con `iniciar_sesion_de`, la misma función del login normal (`usuario_id`, `rol`, `version_sesion` e `inicio`), que antes descarta cualquier sesión anterior. Agrega la bandera `mostrar_guia` (sección 11).
6. Responde `{"redirigir": "/panel"}`. El primer panel abre la guía del rol.

*Por qué no pide contraseña ni pasa por el bloqueo por correo:* la contraseña de una cuenta pública no protege nada, y el bloqueo dejaría la demo fuera para todos después de cinco contraseñas erróneas en el login normal. Por eso la ruta no lee ni escribe `intentos_fallidos` ni `bloqueado_hasta`, y el bloqueo del login normal sigue vigente aunque se entre con el botón.

*Por qué no registra `ultimo_ingreso`:* la ruta es pública y no tiene credencial, así que no escribe en `usuarios`: un visitante anónimo no debería poder generar escrituras en la base con cada clic. La única escritura es el reinicio automático (10.3), con candado, como máximo una vez por hora salvo sus otras dos condiciones, y con el límite por IP. Además, en una cuenta compartida ese dato no dice quién entró. El uso queda en el registro del servidor.

**Flujos alternativos**
- **A1. Ya había una sesión abierta** (por ejemplo, la del administrador principal en otra pestaña). La sesión nueva la reemplaza en esa cookie. No sube la `version_sesion` de la otra cuenta, así que sus sesiones en otros equipos siguen abiertas.
- **A2. Entrar con el formulario.** El login normal no cambia: las cuentas demo siguen entrando con su correo y su contraseña, con el bloqueo por correo de siempre.

**Flujos excepcionales**
- **E1. Demo apagada o rol inválido.** `DEMO_HABILITADA` falsa o un rol distinto de `productor` y `catador` (también `administrador`) responden **404**.
- **E2. La cuenta no sirve.** Si no existe, no tiene `es_demo`, está inactiva, tiene otro rol o debe cambiar la contraseña, no se abre sesión y responde **503** `demo_no_disponible` con «La demostración no está disponible en este momento.». El mensaje es el mismo para todos los motivos; el detalle va al registro.
- **E3. Demasiados intentos desde la misma IP** (10 por minuto o 60 por hora, `LIMITE_DEMO_IP`). Responde **429**. Es un límite propio, más alto que el del login porque no se prueba ninguna contraseña y un salón puede compartir la IP; no gasta el del login.
- **E4. CSRF ausente o inválido.** 400, como en todas las escrituras (ver «Convenciones»).
- **E5. Falla el reinicio automático.** Responde **503** `demo_no_disponible` con el mismo mensaje y no abre sesión. El candado queda libre y `ultimo_reinicio` sin cambios, así que la siguiente entrada lo reintenta. El error completo va al registro.

En todos los excepcionales la pantalla muestra el mensaje del servidor en la sección y vuelve a habilitar los botones. Las respuestas de `/demo/` son JSON, como las de `/api/` (`es_api` en `utilidades/errores.py`).

**Postcondición:** la sesión es una sesión demo como cualquier otra: el guardia de la lista blanca, los topes y el cierre de sesión solo con la cookie aplican igual.

### 10.2 Aviso fijo

En una sesión demo (`usuario_armazon.es_demo`), el armazón muestra arriba del contenido de cada pantalla «**Modo demostración:** los datos se restablecen cada hora. Último restablecimiento: hace 12 minutos.» y un botón «Ver guía», que abre la guía con el mismo `data-abrir-guia` de los botones «Guía». En el celular el botón baja de línea. Para cuentas normales no aparece.

La segunda frase la calcula el servidor al cargar la página (`hace_cuanto_ultimo_reinicio` en `servicios/demostracion.py` y `formatear_hace` en `utilidades/fechas.py`) a partir de `ultimo_reinicio` del documento de control: «hace menos de un minuto», «hace 1 minuto», «hace X minutos» o, desde la hora, «hace X h» (siempre hacia abajo). Si no hay documento de control (nunca hubo un reinicio automático), esa frase no se muestra. Solo las sesiones demo leen el documento de control: `navegacion.py` no lo consulta para las demás.

### 10.3 Reinicio de los datos

- **Dónde está:** `reiniciar_datos(bd)` en `aplicacion/servicios/demostracion.py`. Se corre solo al entrar con un botón (ver «Reinicio automático», abajo) y también a mano con `python -m herramientas.cargar_demostracion --solo-datos` (`despliegue.md`). Los datos salen de `base_de_datos/semillas/generar_datos.py`, y la carga inicial usa las mismas piezas (`crear_fincas`, `armar_lotes`, `insertar_lotes`). Las pruebas están en `pruebas/test_reinicio_demo.py`.
- **Qué toca:** solo las fincas y los lotes de los 5 productores demo (las etapas y las catas van dentro de los lotes) y los contadores `lotes-<año>`. Los productores demo se reconocen como en la carga: el usuario del correo de la demo, con `es_demo: true` y rol productor, vinculado a un productor con la cédula de la demo. Los catadores se reconocen por correo, con `es_demo: true`.
- **Qué no toca:** `usuarios` ni `productores`. Las 7 cuentas conservan su `_id`, su hash, su `version_sesion` y su `ultimo_ingreso`, así que las sesiones abiertas siguen valiendo y no hace falta pedir contraseña. Tampoco toca las cuentas sin `es_demo`, al administrador principal ni los datos de otros productores. Por eso, una cata que el catador demo haya registrado en un lote de un productor real no se deshace.

**Flujo normal**
1. Busca las 7 cuentas demo y comprueba que ningún lote ajeno use un código fijo. Hasta aquí no escribe nada.
2. Borra los lotes y las fincas de los productores demo.
3. Crea las 7 fincas con `servicios/fincas.py` y arma los 30 lotes con las fechas relativas a hoy. El origen se copia de la finca y del productor leídos de la base.
4. Inserta los lotes (pasan por el validador) con los **códigos fijos** `CAU-2026-0002` a `CAU-2026-0031`, en orden de registro.
5. Ajusta los contadores y devuelve un resumen para el registro: fincas y lotes borrados y cargados, lotes por estado y cada contador (antes, después, si bajó y por qué no).

*Por qué los códigos son fijos:* las fechas son relativas al día del reinicio. Si el código saliera del contador y del año de `creado_en`, desde enero de 2027 los lotes recientes saldrían como `CAU-2027-…`, y cada reinicio gastaría 30 números nuevos. Con códigos fijos, la demo y el README coinciden siempre. La contracara: desde 2027, algunos lotes demo llevan 2026 en el código aunque su fecha sea de 2027. Es una excepción de la demo; ninguna regla de la app deduce el año a partir del código.

*Contadores:* revisa todos los `lotes-<año>` que existan, y siempre `lotes-2026`. No basta con los años de los lotes borrados, porque un ciclo de registrar y eliminar en 2027 deja el contador alto sin ningún lote que lo delate. Si ningún lote de ese año es de un productor que no sea demo, el contador baja a 31 (2026) o a 0 (los demás años). Si hay alguno, no se toca y el resumen lo informa. La baja es un *compare-and-set* sobre el valor leído: si un lote real gastó un número mientras tanto, no baja. `lotes-2026` queda siempre en 31 como mínimo. Contracara aceptada: un contador sin lotes vivos baja aunque esos números los hubiera gastado un productor real que luego eliminó sus lotes; en la base de la demo eso no pasa.

**Flujos excepcionales**
- **E1. Falta una cuenta demo** (o su productor, o la marca `es_demo`), **o un lote ajeno usa un código fijo.** Lanza `ErrorDemo` antes de borrar nada. Con `--solo-datos`, el script sugiere `--reiniciar` para recrear las cuentas.
- **E2. Falla a mitad de camino** (por ejemplo, se cae la conexión entre el borrado y la inserción). Los productores demo quedan con los datos incompletos o sin ellos hasta la siguiente ejecución. Esa ejecución vuelve a borrar lo que haya y carga todo: como los códigos son fijos, el resultado es idéntico y no se gasta ningún número.

*Por qué no usa transacción:* MongoDB local no es replica set, así que la transacción no podría ser obligatoria. Usarla solo en Atlas exigiría pasar la sesión por `servicios/fincas.py` y mantener dos caminos de código. La idempotencia ya asegura el estado final, y la ventana en que la demo se ve incompleta dura menos de un segundo. El candado del reinicio automático evita dos reinicios a la vez.

#### Reinicio automático

- **Dónde está:** `reiniciar_si_hace_falta(bd)` en `servicios/demostracion.py`, que llama `POST /demo/entrar/<rol>` (10.1) después de encontrar la cuenta y antes de abrir la sesión. El login con contraseña nunca reinicia. Las pruebas están en `pruebas/test_reinicio_automatico.py`.
- **Documento de control:** la colección `control_demo` (`modelo_de_datos.md`, 2.7) con un único documento `{_id: "reinicio", en_curso, en_curso_desde, ultimo_reinicio}`. Si no existe, hace falta reiniciar.
- **Constantes** (`catalogos.py`): `INTERVALO_REINICIO_DEMO` (1 hora), `VENCIMIENTO_CANDADO_DEMO` (5 minutos) y `UMBRAL_CONTADOR_DEMO` (500).

**Flujo normal**
1. Lee el documento de control y decide si hace falta reiniciar. Basta una de estas condiciones, evaluadas en este orden:
   - no hay documento de control, o nunca terminó un reinicio (`sin_control`);
   - pasó más de una hora desde `ultimo_reinicio` (`intervalo`);
   - ningún lote de los productores demo espera cata: la cola del catador quedó vacía (`cola_vacia`);
   - el contador `lotes-<año actual>` supera 500 (`contador`).

   Si no se cumple ninguna, entra directo **sin escribir nada**.
2. Toma el candado con un `find_one_and_update` atómico con upsert: filtro `{_id: "reinicio", $or: [{en_curso: false}, {en_curso_desde: {$lt: ahora − 5 min}}]}` y `$set {en_curso: true, en_curso_desde: ahora}`. Si el candado está tomado y vigente, el upsert choca con el `_id` existente (`DuplicateKeyError`): esta petición **no espera** y entra sin reiniciar.
3. Con el candado, vuelve a evaluar las condiciones con el documento leído al tomarlo. Si otra petición terminó un reinicio mientras tanto, ya no hace falta: suelta el candado y entra.
4. Corre `reiniciar_datos(bd)` y mide la duración.
5. Suelta el candado (`en_curso: false`, sin `en_curso_desde`) y pone `ultimo_reinicio` en la misma escritura. El filtro lleva su propia marca `en_curso_desde`, así que nunca suelta un candado que tomó otro.
6. La ruta registra el motivo, el resumen y la duración en el log y abre la sesión.

*Por qué estas condiciones:* la hora es el ritmo normal. La cola vacía deja al catador sin nada que hacer, así que se repone sin esperar. El contador vigila el ciclo de registrar y eliminar, que gasta números sin dejar lotes: la demo lo deja en 31 (2026) o en 0, un visitante normal (tope de 15 lotes) gasta pocos por hora, y llegar a 500 exige un abuso sostenido (unos 15 minutos desde una IP, con 30 escrituras por minuto), todavía lejos del tope de 9.999. *Contracara aceptada:* si hubiera más de 500 lotes reales del año, el contador no baja («Contadores», arriba) y cada botón reiniciaría; lo acota `LIMITE_DEMO_IP` y el registro lo muestra. En la base de la demo eso no pasa.

*Por qué el candado vence a los 5 minutos:* un reinicio normal tarda unos segundos, así que 5 minutos sobran, y si el proceso muere a la mitad el candado no queda tomado para siempre. Si venciera con un reinicio lento todavía corriendo, el segundo es idempotente.

**Flujos excepcionales**
- **E3. Falla el reinicio** (`ErrorDemo` u otra excepción). Suelta el candado **sin** actualizar `ultimo_reinicio`, así que la siguiente entrada lo reintenta. La ruta registra el error y responde **503** `demo_no_disponible` con el mensaje genérico, sin abrir sesión (10.1, E5).
- **E4. Sesiones abiertas.** `reiniciar_datos` no toca `usuarios`, así que las sesiones demo abiertas antes del reinicio siguen valiendo y ven los datos nuevos.

**Problemas resueltos**
- *Resuelto en el paso E2:* el reinicio solo se corría a mano. Ahora lo dispara el botón, como máximo cada hora salvo las otras dos condiciones, y `ultimo_reinicio` solo se actualiza si termina bien.
- *Resuelto en el paso E1:* cada lote registrado gastaba un número del contador anual (9.999), y un ciclo de registrar y eliminar desde la demo lo iba agotando para todos. El reinicio baja los contadores que solo gastó la demo (10.3).
- *Resuelto en el paso D:* cinco contraseñas erróneas en el login bloqueaban la cuenta demo 5 minutos para todos los visitantes. Con los botones, la entrada no depende de ese bloqueo.

### 10.4 Cuentas demo protegidas del administrador

El administrador gestiona usuarios y productores (4.x), pero varias acciones dejarían la demo inservible para todos los visitantes. Por eso, sobre una cuenta con `es_demo: true`:

| Acción | Qué rompería | Resultado |
|---|---|---|
| Restablecer contraseña | `debe_cambiar_contrasena: true`: el botón da 503 y la cuenta demo no puede cambiarla (guardia C) | **403** `cuenta_demo` |
| Desactivar el usuario | `activo: false`: el botón da 503 y se cierran las sesiones de todos | **403** `cuenta_demo` |
| Editar nombre o correo | El botón y el reinicio buscan la cuenta por correo; el nombre lo ven todos | **403** `cuenta_demo` |
| Editar el productor demo | El reinicio busca el productor por cédula; nombre y municipio pasan al `origen` de los lotes | **403** `cuenta_demo` |
| Desactivar el productor demo | Desactiva también su usuario | **403** `cuenta_demo` |
| Activar el usuario o el productor | Nada: solo repara una cuenta inactiva | Permitido |

- Mensaje: «Las cuentas de demostración no se modifican desde la aplicación: se administran con cargar_demostracion.»
- En `usuarios`, la condición `es_demo: {$ne: true}` va en el filtro de la escritura, como la del administrador principal; si no coincide, una segunda lectura elige 404, 403 `cuenta_demo` o 403 `cuenta_protegida`. En `productores` es una lectura previa del usuario vinculado (la marca no está en `productores` y la app nunca la cambia).
- Las listas de «Usuarios» y «Productores» envían `cuenta_demo` (nunca el campo crudo `es_demo`). La fila dice «Demostración: no se modifica aquí» en lugar de los botones, y solo muestra «Activar» si está inactiva.
- La contraseña de las cuentas demo se cambia con `cargar_demostracion --cambiar-contrasena` (`despliegue.md`, paso 8): conserva las cuentas, cierra sus sesiones y desatasca una cuenta con `debe_cambiar_contrasena: true`.

## 11. Guía de uso

- **Actor:** cualquier usuario con sesión (administrador, productor o catador).
- **Dónde está:** el botón «Guía» del armazón (`plantillas/armazon.html`), el comportamiento en `estaticos/js/guia.js` y el contenido en `estaticos/datos/guia.json`. Las pruebas están en `pruebas/test_guia.py`.
- **Formato:** un modal de bienvenida por rol y una pista por pantalla. No es un recorrido que resalte elementos.

**Flujo normal**
1. La persona pulsa «Guía». En el celular está en la barra superior; en el escritorio, en el pie de la barra lateral, encima de «Cerrar sesión».
2. Se abre el modal de su rol (`role="dialog"`, `aria-modal`) con un resumen del recorrido en pocos pasos, cada uno con el enlace a su pantalla, y los botones «Cerrar» y «Ver pistas en cada pantalla». El foco queda atrapado dentro, Esc lo cierra y al cerrar el foco vuelve al botón «Guía».
3. «Ver pistas en cada pantalla» activa la guía. Desde ahí, cada pantalla muestra arriba de su contenido un recuadro con qué se hace ahí y, casi siempre, el enlace «Siguiente: …» al paso que sigue del flujo.
4. Cada pista tiene «Ocultar esta pista», que la descarta solo en esa pantalla, y «Terminar guía», que apaga todas las pistas.

**Reglas**
- **Contenido en un JSON estático**, con una entrada por rol y por pantalla. Se eligió un JSON y no un módulo JS porque las pruebas de Python lo leen directamente: comprueban que cada pantalla de cada rol tenga su pista y que cada enlace exista. `guia.js` lo pide con `fetch` la primera vez que hace falta (`connect-src 'self'`, así que la CSP no cambia).
- **La pantalla actual la entrega el armazón:** `data-pantalla` es el endpoint de Flask (`request.endpoint`, por ejemplo `paginas.detalle_lote`), no su sección del menú. El JS nunca la deduce de la URL. Las páginas de error dentro del armazón usan `error`, que no tiene pista, para no mostrar la de la pantalla que falló.
- **Estado en `sessionStorage`**, con la clave `bitacora.guia.<rol>`: si la guía está activa y qué pistas se descartaron. Toda lectura y escritura va en try/catch: sin almacenamiento, la guía funciona igual pero no recuerda nada. La clave lleva el rol para que otra cuenta en la misma pestaña no herede el estado.
- **Bandera de un solo uso `mostrar_guia`** (`CLAVE_MOSTRAR_GUIA` en `aplicacion/navegacion.py`). Si la sesión la trae, el armazón pinta `data-abrir-guia-al-cargar="true"`, el modal se abre al cargar y la bandera se borra de la sesión. La borra `consumir_mostrar_guia()`, que solo llama `armazon.html`, para que una página sin armazón (`/cambiar-contrasena`) o la API no la gasten. La pone la entrada con un botón de las cuentas de demostración (10.1).
- **Textos:** dos o tres frases cortas por pista, fieles a este documento y sin códigos de lote concretos. La cata a ciegas se le explica al catador. Al administrador se le explica que solo el principal crea, edita, desactiva, activa o restablece a otros administradores, y que donde no puede actuar la fila dice «Protegida» (caso 4.5).
- **CSP estricta:** sin scripts ni estilos en línea, sin `onclick` y sin `innerHTML`. Los estilos están en el bloque «Guía» de `bitacora.css`, y las acciones de la pista pasan a una columna en un área angosta.

*Resuelto en el paso A2:* la API ya aplica la regla que describe la guía. Solo el administrador principal crea cuentas de administrador: `crear_con_temporal` recibe a quien opera y, si no es el principal, responde 403 `cuenta_protegida` (caso 4.1, E10).

**Qué comprueban las pruebas**
- El armazón tiene los dos botones «Guía» y `data-pantalla` para los tres roles, y no aparecen sin sesión.
- Recorriendo `app.url_map`, las pantallas con armazón de cada rol coinciden exactamente con las pistas del JSON. Por eso la prueba falla si se agrega una pantalla sin pista. Quedan fuera las secciones «Próximamente» (`SECCIONES_PROXIMAS`), hasta que se construyan; hoy no queda ninguna.
- Cada enlace del modal y de «Siguiente» responde 200 al rol.
- La bandera abre la guía una sola vez, y ni `/cambiar-contrasena` ni la API la gastan.
- La CSP es la misma de siempre.

---

## 12. Perfil

- **Actor:** cualquier usuario con sesión (administrador, productor o catador), siempre sobre su propia cuenta.
- **Dónde está:**
  - pantalla `/perfil` (`rutas/paginas.py`, `plantillas/perfil.html`, `estaticos/js/paginas/perfil.js`);
  - API `POST /api/perfil/nombre` (`rutas/perfil.py`, `editar_nombre_propio` en `servicios/usuarios.py`);
  - API de «Sesiones activas»: `GET /api/perfil/sesiones`, `DELETE /api/perfil/sesiones/<id>` y `POST /api/perfil/sesiones/cerrar-demas` (`rutas/perfil.py`, `servicios/sesiones.py`);
  - enlace «Perfil» al final del menú lateral de los tres roles y en la barra inferior del productor y del catador (el administrador lo abre desde «Menú»).
  - Las pruebas están en `pruebas/test_perfil.py`, `pruebas/test_sesiones.py` y `pruebas_e2e/test_perfil.py`.
- **Idea clave:** la cuenta sale **siempre** de la sesión, nunca del cuerpo ni de la URL. No hay forma de cambiar el nombre de otra cuenta desde aquí.

**Flujo normal**
1. La persona abre «Perfil». Ve el nombre de la cuenta, el correo y el rol, con los botones «Ver guía» (abre la guía de su rol, caso 11) y «Cambiar contraseña» (caso 2).
2. En «Cambiar el nombre» escribe el **nombre de la cuenta** y pulsa «Guardar nombre».
3. El sistema valida con la misma regla de «Usuarios» (4.1): lista blanca con solo `nombre`, texto de 3 a 80 caracteres, con los espacios de los extremos recortados.
4. Actualiza con un `update_one` cuyo filtro es `{_id de la sesión, activo: true, es_demo: {$ne: true}}` y cuyo `$set` lleva solo `nombre`.
5. La pantalla muestra «Nombre guardado.» (se cierra solo, ver «Avisos») y cambia el nombre y las iniciales en la barra lateral y en los avatares sin recargar.

*Qué no cambia:* el correo, el rol y `version_sesion`. La sesión sigue abierta: la cookie no guarda el nombre (solo el id, el rol, la versión, la hora de ingreso y el `sesion_id`), y el armazón lo relee de la base en cada petición.

**Flujos alternativos**
- **A1. El administrador principal.** Cambia su propio nombre aquí, aunque «Usuarios» no le deje tocar su cuenta (4.5). *Por qué:* el nombre no decide quién es el principal (lo decide el correo), así que corregirlo no le hace perder esa condición.
- **A2. Cuenta de demostración.** La regla depende de `es_demo` en la cuenta, no de cómo se entró: vale igual con «Probar como…» que con el correo y la contraseña. La pantalla es de solo lectura (nombre, correo, rol y «Ver guía») con el aviso fijo «No disponible. En la cuenta de demostración el perfil no se edita.». No muestra el formulario, «Cambiar contraseña» ni «Sesiones activas», y no carga el JavaScript.
- **A3. Productor.** Debajo del campo aparece «El nombre en el registro de productores lo actualiza el administrador.» (ver «Nombre de la cuenta y nombre del registro», abajo).
- **A4. El mismo nombre.** Guardar el nombre que ya tenía responde 200. *Por qué:* la respuesta se decide con `matched_count`, no con `modified_count`.

**Flujos excepcionales**
- **E1. Nombre inválido** (menos de 3 o más de 80 caracteres, vacío o no texto): responde 400 con el error en el campo.
- **E2. Campos extra** (`correo`, `rol`, `_id`…) o claves con `$` o `.`: responden 400 y no se guarda nada.
- **E3. Cuenta de demostración que envía el POST a mano.** Responde **403** `demo_no_permitido` (caso 10, E1): el endpoint `perfil.editar_nombre` no está en la lista blanca. Si la guardia faltara, el filtro tampoco coincide y responde 403 `cuenta_demo`.
- **E4. Sesión vencida o invalidada:** 401, como en todas las rutas.

### Sesiones activas

Cada inicio de sesión de una cuenta normal deja un documento en `sesiones` (`modelo_de_datos.md`, 2.8), y la cookie guarda su id. La sección «Sesiones activas» del Perfil los lista para que la persona vea dónde tiene la cuenta abierta y cierre lo que no reconozca.

**Flujo normal**
1. Al abrir «Perfil», la pantalla pide `GET /api/perfil/sesiones` y muestra una fila por sesión vigente: el navegador resumido («Chrome en Windows»), «Inició» y «Última actividad», con fecha y hora de Colombia. La actual va primero, marcada «Esta sesión» y sin botón.
2. **Cerrar otra sesión.** «Cerrar», en su fila, envía `DELETE /api/perfil/sesiones/<id>`. El sistema borra el documento con el filtro `{_id, usuario_id de la sesión}` y responde 204. La pantalla avisa «Sesión cerrada.» (se cierra solo) y vuelve a leer la lista. En el otro equipo, la siguiente petición responde 401 y la siguiente página lleva a `/iniciar-sesion` con «Tu sesión expiró».
3. **Cerrar las demás sesiones.** El botón (solo visible si hay otras) envía `POST /api/perfil/sesiones/cerrar-demas`: borra todas las del usuario menos la actual y responde `{cerradas: N}`. **No** sube `version_sesion`, así que la actual sigue abierta.

**Reglas**
- **Cerrar sesión cierra solo esta sesión.** «Cerrar sesión», en el armazón, borra el documento de la sesión actual y la cookie, sin subir `version_sesion`. Una copia de esa cookie tampoco sirve, porque su documento ya no existe. Las demás siguen abiertas; para cerrarlas está esta sección.
- **`version_sesion` sigue siendo el interruptor general.** Cambiar la contraseña o el correo, restablecer la contraseña y desactivar la cuenta (o su productor) suben la versión y además borran todos los documentos del usuario.
- **Duración.** 8 horas desde el ingreso. Un índice TTL borra el documento a esa hora; como MongoDB lo borra con retraso, la validación también compara la hora de inicio.
- **Última actividad.** Se anota como mucho cada 5 minutos, no en cada petición.
- **Navegador.** Se resume con reglas simples sobre el User-Agent y solo se guardan etiquetas fijas (nunca el User-Agent ni la IP). La pantalla lo pinta con `textContent`.

**Flujos excepcionales**
- **E5. Sesión de otra cuenta o inexistente.** `DELETE` responde **404**, igual en los dos casos: no revela si el id existe. Un id mal formado responde 400.
- **E6. La sesión actual.** `DELETE` con el id de la propia sesión responde **409** `sesion_actual` («Para esta sesión usa «Cerrar sesión».»). La pantalla no ofrece ese botón.
- **E7. Cuenta de demostración.** Sus sesiones no se registran (la cuenta la comparten varios visitantes) y la sección no aparece. Los tres endpoints responden **403** `demo_no_permitido`: las escrituras no están en `ENDPOINTS_PERMITIDOS_DEMO`, y la lista lo responde en la propia ruta.
- **E8. Sin token CSRF:** 400, como en todas las escrituras. Más de 30 escrituras por minuto desde la misma IP: 429.

### Nombre de la cuenta y nombre del registro

Un productor tiene **dos nombres independientes**, y la app no los sincroniza:

| Nombre | Dónde vive | Qué es | Quién lo cambia |
|---|---|---|---|
| Nombre de la cuenta | `usuarios.nombre` | Cómo se ve la persona en la app (saludo del panel, barra lateral, lista de «Usuarios», `catador_nombre` de las catas nuevas) | La propia persona en «Perfil», o el administrador en «Usuarios» (4.2) |
| Nombre del registro | `productores.nombre` | El nombre del productor ligado a su cédula, el que se copia en `lotes.origen` al registrar un lote | Solo el administrador, en «Productores» (3.2) |

*Por qué no se sincronizan:* el registro de productores es un dato de la cooperativa, ligado a la cédula y a la trazabilidad (EUDR). Que cambie solo porque la persona ajustó cómo la saluda la app sería un cambio de identidad sin control. Los lotes ya registrados conservan siempre su copia en `origen`, cambie o no cualquiera de los dos.
