# Contexto del proyecto para Claude Code

Responde siempre en español, tanto en los planes como en los resúmenes.

## Qué es

**Bitácora Cafetera:** sistema web de trazabilidad de café para pequeños productores del Cauca (Colombia). Es el proyecto de la asignatura Administración de Bases de Datos (bases de datos no relacionales con MongoDB), desarrollado de forma individual por un estudiante de Ingeniería de Sistemas. También será proyecto de portafolio: el repositorio se hará público cuando esté calificado.

- El documento completo (problemática, solución, stack y criterios de seguridad) está en `documentacion/propuesta.md`. **Léelo antes de programar.**
- Prioridad: que la solución funcione y sea simple, no que sea elaborada.

## Idioma

**Todo en español:** código (variables, funciones, rutas, colecciones, campos), comentarios, mensajes, documentación y commits. Solo se mantienen en inglés los nombres que exigen las herramientas: `README.md`, `requirements.txt`, `wsgi.py`, `.gitignore` y el prefijo `test_` de pytest.

## Límites de trabajo (obligatorios)

- **No ejecutes comandos de Git ni de GitHub CLI.** El usuario maneja el control de versiones (commits, ramas, push). Cuando termines una tarea, sugiere un mensaje de commit en español y deja que él lo haga.
- **No ejecutes Docker** (ni `docker` ni `docker compose`). Render despliega Flask con su runtime nativo de Python. El entorno Docker Compose es solo local (ver «Entorno Docker»): los comandos los corre el usuario. Tú dale los comandos en orden y lo que debe esperar.
- **No leas ni modifiques `.env`** y no imprimas variables de entorno, ni con comandos ni con scripts (por ejemplo, no hagas `print(os.environ)` ni muestres el contenido de `MONGODB_URI` o `SECRET_KEY`). Si necesitas saber qué variables existen, lee `.env.ejemplo`.
- No intentes rodear estas reglas (por ejemplo con `sh -c`, scripts intermedios u otras formas de invocar los mismos programas). Si algo de esto es necesario, pídeselo al usuario.
- En la verificación corre solo las pruebas relacionadas con el cambio; la suite completa la corre el CI en GitHub Actions. Excepción: si se toca conftest.py, la configuración de la app o la conexión a MongoDB, corre la suite completa en local.
- Si se toca el JavaScript, una plantilla o el CSS de una pantalla que cubren las pruebas del navegador, corre también `python -m pytest pruebas_e2e` (ver «Pruebas del navegador»).

## Stack (decidido, no cambiar)

| Capa | Tecnología |
|---|---|
| Base de datos | MongoDB Atlas (cluster gratuito); se administra también desde MongoDB Compass |
| Backend | Python + Flask + PyMongo (driver oficial) |
| Frontend | HTML, CSS y JavaScript sin frameworks. Flask sirve los archivos, así todo queda en el mismo dominio y no se habilita CORS |
| Producción | Gunicorn en Render (plan gratuito) |
| Librerías | `flask-limiter`, `flask-wtf` (CSRF), `werkzeug.security`, `python-dotenv` |

- Flask se crea con `template_folder="plantillas"` y `static_folder="estaticos"`.
- **No usar** React, Tailwind, Bootstrap, jQuery, CDN, Google Fonts ni ORMs/ODMs (nada de MongoEngine).

## Roles

| Rol | Permisos |
|---|---|
| **Administrador** (cooperativa) | Gestiona usuarios y productores, y ve los reportes. Las fincas y los lotes solo los consulta (todos, con filtros): no registra lotes ni etapas ni elimina lotes (403). |
| **Productor** | Solo sus propias fincas y lotes, y los reportes de su producción. |
| **Catador** | Solo ve los lotes listos para cata y registra la cata. La cata es a ciegas: no ve productor ni finca. |

- No hay registro abierto: el administrador crea los usuarios con una contraseña temporal, y el usuario debe cambiarla en su primer ingreso.

## Reglas de negocio ya decididas

- **Etapas del lote, en este orden:** Cosecha → Beneficio → Secado → Venta.
- **El proceso es fijo.** Se elige al registrar el lote y **no se puede cambiar**. El Beneficio solo lo muestra.
- **Campos del Beneficio según el proceso** (esquema flexible, el argumento central para usar MongoDB):
  - **Lavado:** horas de fermentación, tipo de tanque, número de lavadas y % de flotes retirados.
  - **Honey:** tipo (amarillo, rojo o negro) y % de mucílago conservado.
  - **Natural:** días de secado en cereza y método (camas africanas, marquesina o patio).
- **Secado:** método (marquesina, patio o secador mecánico), días, humedad final (rango normal del pergamino seco: 10 % a 12 %) y kg de pergamino seco.
- **Venta:** comprador, kg vendidos (no más de los disponibles) y precio por kg en COP. El total se calcula.
  - (`aplicacion/servicios/etapas.py`, `PUT /api/lotes/<id>/etapas/venta`) Solo el productor dueño; admin y catador 403. Una sola venta por lote. Exige la cata.
  - Precio y total en pesos enteros; el total es `round(kg × precio)` con `ROUND_HALF_UP`, lo calcula el backend (si llega `total`, 400). kg vendidos ≤ pergamino seco: 400 en el campo, y el `$expr` del validador como última defensa (no va en el filtro).
  - Filtro: dueño, `estado` en `catado`/`en_venta`, secado completado, `cata.fecha` < inicio + 1 día (inicio ≥ día de la cata) y venta inexistente o en curso. Guardar deja `en_venta` y completar `vendido`, en la misma escritura. `etapa_registrable` es `venta` con el lote catado o en venta.
- **Cata:**
  - Puntaje SCA de 0 a 100 con dos decimales.
  - Clasificación automática: < 80 "No especial", 80–84,99 "Muy bueno", 85–89,99 "Excelente", 90–100 "Excepcional".
  - Notas de sabor: panela, cítrico, caramelo, chocolate, frutos rojos, floral.
  - Observaciones: hasta `MAXIMO_OBSERVACIONES` (1.000); en cuentas demo, `MAXIMO_OBSERVACIONES_DEMO` (200), solo en el backend (`maximo_observaciones(usuario)` en `servicios/catas.py`, que también da el `maxlength` de la página; el validador sigue en 1.000).
  - La búsqueda del catador (`/buscar`) debe respetar la cata a ciegas: no muestra productor ni finca y usa `PROYECCION_CATA_CIEGA`.
  - (`aplicacion/servicios/catas.py`, API `/api/catas`) Sin asignación: todos los catadores ven todos los lotes `listo_para_cata`. Toda respuesta del catador usa `PROYECCION_CATA_CIEGA` (de inclusión) y se arma otra vez con `_para_catador`. Ve el código del lote, pero nunca el origen; busca solo por código.
  - Registrar: `update_one` con filtro `{_id, estado: "listo_para_cata", cata: {$exists: false}}` que pone `cata` y `estado: "catado"` en la misma escritura. Si no coincide: 404 si no existe; 409 si ya tiene cata o no está listo. Las lecturas del catador dan 404 a todo lo que no esté pendiente.
  - La clasificación, `catador_id`, `catador_nombre` y `fecha` los pone el backend. La cata no se corrige en la app (Compass con `bitacora_admin`, `modelo_de_datos.md`, sección 5.3).
  - El administrador ve «Catas» en solo lectura (filtro `cata` existente, no por estado). El productor ve la cata en el detalle. Ninguno de los dos registra catas (403).
- **Productores y usuarios:**
  - Desactivar o activar un productor también desactiva o activa su usuario, y viceversa. Desactivar cierra sus sesiones (`version_sesion` +1 y borra sus documentos de `sesiones`). Las escrituras van en una transacción (ver «Transacciones»).
  - La cédula del productor solo se corrige desde «Editar» si no tiene fincas ni lotes (`cedula_editable` en la lista). Con fincas o lotes, la API responde 409 y se corrige por Compass con `bitacora_admin` (`modelo_de_datos.md`, sección 5.4).
  - Del usuario solo se editan el nombre y el correo; el rol no cambia nunca. Cambiar el correo cierra sus sesiones.
  - Dominio de la demostración reservado (`flujos.md`, 4.1 y 4.2, E11): `cargar_demostracion --reiniciar` borra los usuarios `@bitacora.example`, así que la API no crea ni edita cuentas con ese dominio (409 `correo_reservado` con `MENSAJE_DOMINIO_DEMO`, sin distinguir mayúsculas; al editar, solo si el correo cambia). La regla va en `crear_con_temporal` y `editar`, no en `crear_usuario`, que `cargar_demostracion` usa directo. `crear_administrador` también lo rechaza. El dominio vive solo en `DOMINIO_DEMO` y `es_correo_demo` (`catalogos.py`).
  - La contraseña temporal la genera el sistema al crear o restablecer, se guarda solo como hash y se muestra una sola vez al administrador.
  - El administrador no puede desactivarse ni restablecer su propia contraseña (usa «Cambiar contraseña»), y siempre queda al menos un administrador activo.
  - Administrador principal (`ADMIN_PRINCIPAL_CORREO`, opcional; `flujos.md`, 4.5). Crear, desactivar, activar, restablecer y editar (nombre o correo) a un administrador solo lo hace el principal, y al principal nadie lo modifica desde la app, ni él mismo (403). Sin la variable, ningún administrador crea ni toca a otro.
  - Crear: `crear_con_temporal(bd, actor, …)` responde 403 `cuenta_protegida` («Solo el administrador principal crea cuentas de administrador.») después del 400 y del 409 `correo_reservado`, sin insertar. La página `/usuarios` recibe `puede_crear_administradores` y solo con eso dibuja la opción de rol administrador. La condición va siempre en el filtro de la escritura (`_filtro_protegido`), y la lista envía `acceso_modificable` (oculta también «Editar»). El correo del principal está reservado: la API no lo pone al crear ni al editar otra cuenta, exista o no la del principal (409 `correo_reservado`); esa cuenta solo la crea la CLI `crear_administrador`.
- **Fincas:**
  - Solo el productor registra y edita las suyas. Su `productor_id` sale siempre de la sesión, nunca del cuerpo ni de la URL, y no cambia al editar (`$set` con la lista blanca, nunca `replace_one`).
  - Una finca ajena responde igual que una inexistente: 404.
  - Nombre único por productor sin distinguir mayúsculas ni tildes (índice con `collation es`, nivel 1; la ñ sí cuenta). Los espacios internos sí cuentan («Finca 1» ≠ «Finca1»); los de los extremos y los repetidos se normalizan antes de guardar.
  - Hectáreas con hasta 2 decimales, guardadas como `double`.
  - Editar una finca no cambia los lotes ya registrados, porque `lotes.origen` es una copia. Las fincas no se borran ni se desactivan.
- **Lotes:**
  - Solo el productor los registra, en sus fincas. `productor_id` sale de la sesión y `origen` se copia de la finca y del productor leídos de la base. Una finca o un lote ajenos responden igual que uno inexistente: 404.
  - La cosecha nace completada con el lote: fecha de inicio, fecha de fin opcional (si falta, igual al inicio), kg de cereza (> 0 y ≤ 100.000) y % de madura (0 a 100).
  - Fechas `AAAA-MM-DD` guardadas a las 05:00Z (medianoche en Colombia), nunca futuras según la hora de Colombia, y fin ≥ inicio. El inicio de cada etapa ≥ el fin de la anterior (400 por campo y repetido en el filtro), y `fecha_fin` solo al completar.
  - Límites de fechas (paso 2E; `flujos.md`, 6.1 E2b, 7 E3b y 9 E4b): viven solo en `catalogos.py` (`ANTIGUEDAD_MAXIMA_COSECHA_DIAS` 180, `DURACION_MAXIMA_COSECHA_DIAS` 7, `ESPERA_MAXIMA_DIAS` beneficio 1 y secado 2, `DURACION_BENEFICIO_DIAS` lavado 0–5, honey 0–2 y natural 7–60, `DURACION_SECADO_DIAS` 1–60, `DURACION_VENTA_DIAS` 0–90, `TOLERANCIA_DIAS_ETAPA` 1 y `duracion_dias`). Sin espera máxima entre cata y venta. 400 en el campo; la espera va también en el filtro (`$gte`); la duración y los días (`dias`, `dias_secado_cereza` vs. fin − inicio) solo al completar. No van en `$jsonSchema` ni en `$expr`. Lo ya guardado no se revalida. Los formularios leen `data-limites` (`limites_fechas()`, pasado por `rutas/paginas.py`) para sus `min`/`max`. `revisar_limites` de `generar_datos.py` comprueba que la demo cumple. Pruebas en `pruebas/test_limites_fechas.py`.
  - «Hoy» siempre se obtiene con `fechas.hoy_colombia()` (y «ahora» con `fechas.ahora_utc()`), nunca con `date.today()` ni `datetime.now()`. En las pruebas, las fechas relativas se calculan dentro de la prueba, nunca en `parametrize` ni en constantes de módulo (se fijan al recolectar y fallan si la suite cruza la medianoche de Colombia), y los casos de noche se fijan con `monkeypatch` sobre `fechas.ahora_utc` (`NOCHE_EN_COLOMBIA`).
  - Kilos y porcentajes con hasta 2 decimales, guardados como `double`.
  - No hay «Editar lote». Una etapa en curso se puede volver a guardar (reemplaza el subdocumento completo); una completada no cambia.
- **Etapas Beneficio y Secado** (`aplicacion/servicios/etapas.py`, `PUT /api/lotes/<id>/etapas/<beneficio|secado>`):
  - Solo el productor dueño; admin y catador 403. Otro nombre de etapa (cosecha, venta…) → 404. `accion` es `guardar` (en curso, datos parciales) o `completar` (todos los datos).
  - Lista blanca por etapa y por proceso; `kg_pergamino_humedo` es opcional en lavado y honey, también al completar. Humedad de 10 a 12 % solo para completar el secado.
  - La condición completa va en el filtro del `update_one` (dueño, proceso, lote `en_proceso`, etapa anterior completada, `fecha_fin` anterior ≤ inicio, etapa inexistente o en curso). La lectura previa solo da el proceso y los 400 por campo; si el filtro no coincide, una segunda lectura elige 404 o 409. Completar el secado pone `listo_para_cata` en la misma escritura.
  - Kilos: húmedo ≤ cereza y seco ≤ húmedo (o ≤ cereza si no hay húmedo), también en curso; 400. Ni en el filtro ni en el validador (`modelo_de_datos.md`, sección 5).
  - El detalle envía `etapa_registrable` (`beneficio`, `secado`, `venta` o `null`; solo el dueño con el lote en proceso, catado o en venta) para el botón «Registrar etapa». En el asistente, «Sigue en curso / Ya terminó» se elige en «Datos».
  - Solo el dueño elimina un lote, y solo sin cata ni venta: la condición va en el filtro del `delete_one` (si no coincide, 409). `se_puede_eliminar` es falso para cualquiera que no sea el dueño. Lo excepcional se corrige por Compass con `bitacora_admin` (`modelo_de_datos.md`, sección 5.3).
- **Códigos de lote:** formato `CAU-AAAA-NNNN`, por ejemplo `CAU-2026-0147`. Contador atómico por año de Colombia (`find_one_and_update` con upsert; ante `DuplicateKeyError` al crear el contador, reintenta una vez). Un número eliminado queda como hueco; el tope es 9.999 por año (409). Excepción de la demo: sus 30 lotes tienen códigos fijos `CAU-2026-0002` a `0031` (`CODIGOS_DEMO` en `generar_datos.py`), sin importar la fecha, y el reinicio los reutiliza (`flujos.md`, 10.3).
- **Sesión:** dura 8 horas desde el ingreso (absoluta; la actividad no la renueva).
- **Sesiones activas** (`servicios/sesiones.py`, `modelo_de_datos.md` 2.8, `flujos.md` caso 12):
  - Colección `sesiones`, un documento por ingreso de una cuenta no demo: `usuario_id`, `version_sesion` (copia de la del usuario), `inicio`, `ultima_actividad` y `navegador`. Sin IP ni User-Agent: `resumir_navegador` lee como mucho 512 caracteres y devuelve solo etiquetas de su catálogo («Chrome en Windows», ≤ 60). Validador en `esquemas/sesion.py`; índices `sesiones_usuario` y TTL `sesiones_inicio_ttl` (`DURACION_SESION`; `_mismo_indice` compara `expireAfterSeconds`).
  - `iniciar_sesion_de` registra el documento y guarda `sesion_id` en la cookie. `usuario_de_la_sesion` exige, fuera de la demo, el documento con `{_id, usuario_id, version_sesion, inicio > ahora − 8 h}` (no depende del borrado del TTL); sin `sesion_id` (cookie de antes del cambio) se rechaza y se entra una vez de nuevo. `ultima_actividad` se escribe como mucho cada `INTERVALO_ACTIVIDAD_SESION` (5 min, `configuracion.py`), con la condición en el filtro.
  - Excepción a `fechas.ahora_utc()`: las fechas de la sesión usan el reloj real (`sesiones.ahora_real()`), porque la cookie mide con `time.time()` y el TTL con el reloj de MongoDB; con `MOMENTO` (Playwright) el TTL borraría las sesiones. En pytest se cambia con `monkeypatch` sobre `sesiones.ahora_real`.
  - «Cerrar sesión» normal borra solo el documento actual, sin subir `version_sesion`. Lo que sube `version_sesion` (cambiar la contraseña o el correo, restablecerla, desactivar el usuario o su productor) también llama a `sesiones.borrar_todas` (dentro de la transacción al desactivar). Tras `session.clear()` al cambiar la contraseña o el propio correo no se abre otra sesión: se redirige al inicio de sesión como antes.
  - API en `rutas/perfil.py`: `GET /api/perfil/sesiones` (la actual primero, `actual: true`), `DELETE /api/perfil/sesiones/<id>` (ajena o inexistente 404 igual; la actual 409 `sesion_actual`; id mal formado 400) y `POST /api/perfil/sesiones/cerrar-demas` (`{cerradas}`, sin subir la versión). Demo: sin documentos ni sección, los tres responden 403 `demo_no_permitido` (el GET lo lanza la ruta).
  - Pantalla: sección «Sesiones activas» de `perfil.html` (solo no demo), pintada por `perfil.js` con `crear`/`textContent` y `formatearFechaHora` (`formato.js`, hora de Colombia). Pruebas en `pruebas/test_sesiones.py` y `pruebas_e2e/test_perfil.py` (dos contextos).
- **Cuentas de demostración** (`es_demo: true`; `flujos.md`, sección 10):
  - Guardia en `requiere_sesion` (`seguridad/decoradores.py`), después del chequeo de la contraseña temporal. Toda escritura (método distinto de GET, HEAD y OPTIONS) debe estar en `ENDPOINTS_PERMITIDOS_DEMO[rol]`; si no, 403 `demo_no_permitido`. Corre antes del chequeo de rol.
  - Lista blanca: productor `fincas.crear`, `fincas.editar`, `lotes.crear`, `lotes.eliminar` y `lotes.registrar_etapa`; catador `catas.registrar`; todos `autenticacion.cerrar_sesion`. El administrador no escribe en la base. Una ruta nueva queda bloqueada para la demo hasta agregarla ahí.
  - Cerrar sesión en la demo solo borra la cookie (no sube `version_sesion` y no hay documento en `sesiones`). Cambiar la contraseña está bloqueado, y la página `/cambiar-contrasena` muestra un aviso sin el formulario.
  - Topes en `catalogos.py`: `MAXIMO_LOTES_DEMO` 15 y `MAXIMO_FINCAS_DEMO` 4 (409 `tope_demo_lotes` / `tope_demo_fincas`). El de lotes va antes de `_asignar_codigo`. Se cuenta y luego se inserta, así que no es atómico (exceso de 3 como máximo con 4 hilos), y se acepta.
  - El armazón recibe `usuario_armazon.es_demo` para ocultar lo bloqueado sin duplicar la lista blanca en JS.
  - Protegidas del administrador (`flujos.md`, 10.4): editar, restablecer la contraseña y desactivar un usuario `es_demo`, y editar o desactivar su productor, dan 403 `cuenta_demo` sin escribir. Activarlos sí se puede. En `usuarios` la condición va en el filtro de la escritura (`FILTRO_NO_DEMO`, `_no_coincidio` elige 404/`cuenta_demo`/`cuenta_protegida`); en `productores`, lectura previa (`_es_productor_demo`). Las listas envían `cuenta_demo` y la fila muestra «Demostración: no se modifica aquí» (y «Activar» si está inactiva). Pruebas en `pruebas/test_proteccion_demo.py`.
  - La contraseña demo se cambia con `cargar_demostracion --cambiar-contrasena` (excluyente con `--reiniciar` y `--solo-datos`, pide el nombre de la base y la contraseña con `getpass`): solo cuentas `es_demo` no administradoras, conserva `_id` y datos, sube `version_sesion`, deja `debe_cambiar_contrasena` en false y limpia `intentos_fallidos` y `bloqueado_hasta`; desatasca una cuenta obligada a cambiarla (`despliegue.md`, paso 8 y «Datos de demostración en Atlas»).
  - `pruebas/test_cuentas_demo.py` recorre `app.url_map`: cada escritura nueva debe estar en la lista blanca, ser pública (`ENDPOINTS_PUBLICOS`) o responder 403 de demo.
  - Entrada con un botón (`rutas/demostracion.py`, `POST /demo/entrar/<productor|catador>`; `flujos.md`, 10.1). Solo con `DEMO_HABILITADA` (falsa por defecto; en Render, solo con el reinicio automático); si no, o con otro rol, 404.
    - `buscar_cuenta_demo` busca por `CORREOS_DEMO_POR_ROL` y exige `es_demo`, `activo`, el rol y `debe_cambiar_contrasena: {$ne: true}`. Si no la encuentra, 503 `demo_no_disponible` («La demostración no está disponible en este momento.»).
    - Sin contraseña ni bloqueo por correo, y sin escribir en `usuarios` (ni `ultimo_ingreso`). Solo escribe el reinicio automático (abajo), después de `buscar_cuenta_demo` y antes de abrir la sesión. Sesión con `iniciar_sesion_de` (descarta la anterior) más `mostrar_guia`. CSRF global y `LIMITE_DEMO_IP` (10/min, 60/h).
    - `/demo/` responde JSON como `/api/` (`es_api`). El login dibuja la sección con `demo_habilitada`; el armazón muestra la franja «Modo demostración» con «Ver guía» (`data-abrir-guia`) si `usuario_armazon.es_demo`. Pruebas en `pruebas/test_entrada_demo.py`.
  - Reinicio de los datos (`servicios/demostracion.py`, `reiniciar_datos`; `flujos.md`, 10.3). A mano: `cargar_demostracion --solo-datos` (confirma el nombre de la base, sin contraseña; excluyente con `--reiniciar`).
    - Solo borra y recarga las fincas y los lotes de los 5 productores demo (`buscar_cuentas_demo`: correo, `es_demo`, rol y cédula) y ajusta los contadores. Nunca escribe en `usuarios` ni `productores`: las sesiones siguen valiendo.
    - Antes de borrar, `ErrorDemo` si falta una cuenta o un lote ajeno usa un código fijo. Idempotente, sin transacción: si falla, se vuelve a correr.
    - `ajustar_contadores` revisa todos los `lotes-<año>` (y siempre 2026): sin lotes de otros productores de ese año, baja a 31 (2026) o a 0, con *compare-and-set*; si los hay, no lo toca y lo informa. Devuelve un resumen para el registro.
    - La carga inicial usa las mismas piezas (`crear_fincas`, `armar_lotes`, `insertar_lotes`, `asegurar_contador_demo`). Pruebas en `pruebas/test_reinicio_demo.py`.
  - Reinicio automático (`reiniciar_si_hace_falta` en `servicios/demostracion.py`; `flujos.md`, 10.3). Solo desde el botón demo; el login con contraseña nunca reinicia.
    - Colección `control_demo` (validador en `esquemas/control_demo.py`), un documento `_id: "reinicio"` con `en_curso`, `en_curso_desde` y `ultimo_reinicio`. Sin documento, hace falta reiniciar.
    - Reinicia si (en orden) no hay control, pasó `INTERVALO_REINICIO_DEMO` (1 h), ningún lote de los productores demo espera cata, o el contador `lotes-<año actual>` supera `UMBRAL_CONTADOR_DEMO` (500). Si no, entra sin escribir nada.
    - Candado con `find_one_and_update` + upsert (`en_curso` falso o `en_curso_desde` vencido, `VENCIMIENTO_CANDADO_DEMO` 5 min); `DuplicateKeyError` = tomado: entra sin esperar ni reiniciar. Con el candado vuelve a evaluar con el documento leído en la toma. Se suelta con la propia marca en el filtro.
    - Bien: `ultimo_reinicio` y candado libre en la misma escritura, y log con motivo, duración y resumen. Falla: candado libre, `ultimo_reinicio` sin cambios, log del error y 503 `demo_no_disponible` sin sesión.
    - Aviso del armazón: «Modo demostración: los datos se restablecen cada hora. Último restablecimiento: hace X minutos.» (`usuario_armazon.ultimo_reinicio_demo`, `fechas.formatear_hace`); sin control, sin la segunda frase. Las cuentas normales no leen el control. Pruebas en `pruebas/test_reinicio_automatico.py`.
- **Guía de uso** (`flujos.md`, sección 11):
  - Botón «Guía» en el armazón (barra superior en el celular, pie de la barra lateral en el escritorio), modal de bienvenida por rol y una pista por pantalla. El comportamiento está en `js/guia.js`.
  - El contenido está en `estaticos/datos/guia.json`, con una entrada por rol y por endpoint. **Cada pantalla nueva con armazón necesita su pista ahí**: `pruebas/test_guia.py` recorre `app.url_map` y falla si falta o si sobra. Las secciones de `SECCIONES_PROXIMAS` quedan fuera.
  - La pantalla es `data-pantalla` en `#armazon` (`pantalla_actual`, el `request.endpoint` exacto). `error.html` la cambia por `error`.
  - Estado en `sessionStorage` (`bitacora.guia.<rol>`), siempre con try/catch.
  - Bandera de un solo uso `mostrar_guia` (`CLAVE_MOSTRAR_GUIA`): la consume `consumir_mostrar_guia()` solo desde `armazon.html`. La pone la entrada demo con un botón.
  - Textos de dos o tres frases cortas, sin códigos de lote concretos y fieles a `flujos.md`. Si cambia una regla que la guía menciona, se actualiza el JSON.

## Seguridad

La sección 4 de `documentacion/propuesta.md` es **obligatoria**. Lo esencial:

- **CSP estricta:**
  - Sin `<script>` ni `<style>` en línea.
  - Sin atributos `style="..."` ni `onclick` en el HTML.
  - Sin `eval()`.
  - Los eventos se conectan con `addEventListener`.
- **Validación en el backend:**
  - Lista blanca de campos en cada ruta.
  - Rechazar claves que empiecen con `$` o contengan `.` (inyección NoSQL).
  - Forzar tipos.
  - Nunca pasar el JSON recibido directamente como filtro de una consulta.
- **Validadores `$jsonSchema`** en todas las colecciones, como segunda defensa.
- **Frontend:** mostrar datos con `textContent` o `createElement`. **Nunca `innerHTML`** con datos.
- **Contraseñas** cifradas con `generate_password_hash`. El hash nunca se envía al frontend.
- **Cookies** con `HttpOnly`, `Secure` y `SameSite=Lax`, y **token CSRF** en todo `POST`, `PUT`, `PATCH` y `DELETE`.
- **Permisos** por rol con un decorador, y filtro por propietario en todas las consultas del productor.
- **Rate limit** con `flask-limiter`, usando `ProxyFix` para obtener la IP real detrás de Render.
- **Secretos** solo en variables de entorno. `.env` nunca va al repositorio.
- **En producción:** `DEBUG` desactivado y mensajes de error genéricos.
- **Transacciones** (`modelo_de_datos.md`, sección 5.5): solo cuando una operación escribe en más de un documento y debe quedar todo o nada (hoy, solo `cambiar_estado` de productores y de usuarios, que al desactivar borran también las `sesiones` dentro de ella). Se usa `en_transaccion(bd, operacion)` de `utilidades/transacciones.py` (`with_transaction`, reintenta solo lo transitorio), con `session=` en cada lectura y escritura de la operación, los filtros atómicos de siempre dentro y los `ErrorApi` lanzados dentro. Lo de un solo documento sigue con la condición en el filtro. Sin replica set (código 20): 503 `sin_transacciones` y el motivo al log; no se revisa al arrancar ni en `/salud`. MongoDB local, Atlas y el CI son replica set (`?replicaSet=rs0` en local); el fixture `bd` de `conftest.py` se detiene si no lo es. Pruebas en `pruebas/test_transacciones.py`.
- **Pruebas solo contra MongoDB local:** `pytest_configure` de `pruebas/conftest.py` (`motivo_uri_no_local`, `HOSTS_LOCALES`) detiene la sesión si `MONGODB_URI` usa `mongodb+srv://`, está mal formada o tiene un host distinto de `localhost`, `127.0.0.1` o `::1`, sin mostrar la URI. `pytest.ini` (`testpaths = pruebas`) es lo que hace que el aviso salga limpio también sin argumentos. Las pruebas no se corren en Docker Compose y `HOSTS_LOCALES` no cambia. Si algún día se corren ahí, el host `mongo` se acepta de forma explícita, sin relajar la guardia (`despliegue.md`, «7. Correr las pruebas»). Pruebas en `pruebas/test_guardia_mongodb.py`.
- **Caché** (`despliegue.md`, Render, paso 6): páginas y API con `no-store`; estáticos con `no-cache` + `ETag` (304 si no cambiaron) y fuentes `.woff2` 30 días, en `politica_cache_estatico` (`seguridad/cabeceras.py`). Sin `?v=` en las URL. Si se reemplaza una fuente, se le cambia el nombre. Pruebas en `pruebas/test_cache_estaticos.py`.

## Lint y tipos (ruff y mypy)

- Configuración en `pyproject.toml`, que solo configura herramientas: sin `[project]` ni `[build-system]`, así que Render sigue con `pip install -r requirements.txt`. Las versiones de ruff y mypy están fijas en `requirements-dev.txt`.
- **ruff** solo con reglas que detectan errores o riesgos: `F`, `E9`, `B` y `S`. No se agregan reglas de estilo (ni `I`), ni se usa `ruff format`.
  - En `pruebas/` y `pruebas_e2e/` se ignoran `S101`, `F811` (fixtures importadas), `S105` y `S106`; en `test_iconos.py`, `S314`.
- **mypy** solo en `aplicacion/seguridad` y `aplicacion/servicios` (overrides por módulo):
  - En `seguridad`, toda función nueva lleva la firma completa. Los decoradores usan `ParamSpec` para conservar la firma de la vista, y el alias `Documento` está en `utilidades/tipos.py`.
  - En `servicios`, solo `check_untyped_defs`: no se anotan firmas ni variables que mypy ya infiere, solo donde no infiere bien.
- Nunca `# noqa` ni `# type: ignore` sin un motivo en la misma línea (o en la de arriba). Si mypy pide cambiar la lógica, no se cambia en silencio: se le reporta al usuario.
- Comandos: `python -m ruff check .` y `python -m mypy`. Se corren cuando se toca Python, y el CI los corre en el job `calidad` (`despliegue.md`, «Job `calidad`»).

## Pruebas del navegador (Playwright)

- En `pruebas_e2e/`, fuera de `testpaths`: `python -m pytest` corre solo `pruebas/`, y estas se corren con `python -m pytest pruebas_e2e`. Dependencias en `requirements-dev.txt` (`playwright`, `pytest-playwright`), nunca en `requirements.txt`; Chromium con `python -m playwright install chromium`.
- `pruebas_e2e/conftest.py` reutiliza `pytest_configure` (guardia de MongoDB local), `bd` y `bd_limpia` de `pruebas/conftest.py`, sin duplicarlos. Un servidor werkzeug por sesión en un hilo (`AppIntercambiable`) y una app nueva por prueba (limitador vacío). Los datos salen de `cargar` (`herramientas/cargar_demostracion.py`) o de `crear_usuario_prueba`.
- Reloj fijo `MOMENTO` (20 nov 2026, 10:00 en Colombia): `context.clock.install` en el navegador (con `timezone_id="America/Bogota"`) y `monkeypatch` de `fechas.ahora_utc` y `usuarios.ahora_utc` en el servidor. Las fechas de las pruebas son constantes o se calculan desde `MOMENTO` dentro de la prueba, nunca desde «hoy».
- La fixture autouse `errores_navegador` hace fallar la prueba con cualquier error de consola o de JS (incluidas las violaciones de la CSP); solo ignora «Failed to load resource» de `/api/` y `/demo/` (respuestas 4xx esperadas). `test_vigilancia.py` comprueba que la detecta.
- Pocos flujos completos y estables: localizadores por rol, etiqueta o texto visible (nunca clases CSS), sin `sleep` ni esperas reales (`expect`, `page.expect_response`, `page.clock.run_for`).
- CI: job `navegador` (`.github/workflows/pruebas.yml`), con MongoDB desde `.github/scripts/levantar_mongodb.sh` (compartido con `pruebas`), caché de `~/.cache/ms-playwright` y el artefacto `resultados-playwright` (trace y capturas) si falla (`despliegue.md`, «Job `navegador`»).
- **Capturas del README** (`pruebas_e2e/capturas_readme.py`): `python -m pytest pruebas_e2e/capturas_readme.py` escribe en `documentacion/capturas/` de `01-inicio-sesion-demo.png` a `09-vista-celular.png` (1440×900, el detalle de página completa y el celular en 390×844; Chromium con `--lang=es-CO`, `MOMENTO` y datos demo). Sin el prefijo `test_`: `python -m pytest pruebas_e2e` y el CI no lo recolectan. Reutiliza el conftest, vigilancia de la consola incluida.
  - **Si cambia la interfaz de alguna de esas pantallas** (inicio de sesión, panel del productor, registrar lote, detalle de lote, formulario de cata, reportes, usuarios, guía o «Mis fincas» en el celular), se regeneran y se revisan los PNG antes del commit.
  - Son deterministas (paso 9C): `capturar()` fuerza un redibujado completo (`_redibujar_todo`: `zoom` por CSSOM y una captura descartada), porque Chromium reutiliza teselas y, tras los `fill()`, el antialiasing de algunas esquinas redondeadas variaba entre corridas. Toda captura nueva pasa por `capturar()`.
  - `python -m herramientas.comprobar_capturas` genera dos veces en carpetas temporales (`CARPETA_CAPTURAS`), sale con 1 si algún hash cambia entre corridas y lista las que difieren de `documentacion/capturas/`, sin tocarlas. Se corre cuando se toca la interfaz o el generador.
  - El README las muestra todas en la sección «Capturas» (tabla HTML de dos columnas; la del celular, más estrecha). Las capturas viejas hechas a mano ya se borraron.

## Entorno Docker (solo local)

Detalles en `despliegue.md`, «Docker Compose (local)», y en el README, «Probar con Docker».

- `docker compose up --build` levanta tres servicios:
  - `mongo`: `mongo:8.0`, replica set `rs0` iniciado por el healthcheck, con el miembro `mongo:27017`. Para Compass se publica solo en `127.0.0.1:27018` y se conecta con `directConnection=true`; nunca usa el 27017.
  - `inicializacion`: corre `herramientas/inicializar_docker.py` una sola vez por cada `up`.
  - `app`: Gunicorn de `herramientas/arrancar_docker.py` (1 proceso y 4 hilos, como en Render), en `127.0.0.1:8000` y con `DEMO_HABILITADA=true`.
- **`ENTORNO=desarrollo` en el contenedor.** Se sirve por http sin proxy. `produccion` activaría la cookie `Secure`, HSTS, `upgrade-insecure-requests` y `ProxyFix`, que sin proxy deja falsear la IP. `DEBUG` sigue siempre en `False`.
- **Credenciales:** `SECRET_KEY`, la contraseña del administrador y la de la demo se generan al azar en el volumen `credenciales` (`/credenciales/locales.json`, 600). Se muestran en `docker compose logs inicializacion` y **nunca van al repositorio ni a `docker-compose.yml`** (gitleaks).
- **Administrador local:** `admin@bitacora.test` (`ADMIN_LOCAL_CORREO`), que también es `ADMIN_PRINCIPAL_CORREO`.
- **`inicializar_docker`:**
  - Es idempotente: carga la demo solo si falta y crea el administrador solo si no existe.
  - Solo corre con `BITACORA_DOCKER=1`, `ENTORNO=desarrollo`, una base `_dev` y una URI `mongodb://`.
  - `crear_administrador` y `cargar_demostracion` siguen con `getpass`, sin opciones no interactivas.
  - Pruebas en `pruebas/test_inicializar_docker.py`.
- **`docker compose down -v`** empieza desde cero: borra la base y las credenciales.
- **Variables:** si cambian las `VARIABLES_OBLIGATORIAS`, se actualizan también `docker-compose.yml` (ancla `x-entorno`) y el `env` de `pruebas.yml`.
- **Render** ignora el `Dockerfile`: su runtime nativo de Python se fijó al crear el servicio.
- **CI:** el workflow `docker.yml` (job `compose`) construye, levanta Compose y corre `herramientas/comprobar_docker.py` (salud, administrador y demo productor). Solo corre con `push` o `pull_request` a `main` y con `workflow_dispatch`.

## Diseño (cerrado)

- **`aplicacion/estaticos/css/bitacora.css` es la fuente de verdad del estilo** (desde el paso 3). Es el único CSS de la aplicación; los cambios de estilo se hacen ahí.
  - Se migró desde `disenos/maquetas/bitacora.css` (v1.2), sin el bloque «SOLO MAQUETA» ni las clases `.doc-*`, y con el respaldo de `:has()` corregido.
  - `disenos/maquetas/bitacora.css` queda solo como registro histórico del diseño: no se edita ni se usa en la aplicación.
- **Avisos** (`flujos.md`, «Convenciones»):
  - Solo los informativos y de éxito se cierran solos: llevan `data-autocierre` (macro `alerta(id, "alerta--ok", autocierre=true)`, o el atributo a mano como en `iniciar_sesion.html`). Hoy: «Tu sesión expiró» y «Tu contraseña se cambió» del login, `#alerta-ok` de «Lotes», de las dos pantallas de catas y de «Perfil», `#alerta-sesiones-ok` de «Perfil» y `#aviso-lista` de «Productores» y «Usuarios».
  - `js/autocierre.js` (cargado en `base.html`) los difumina a los 10 s (`.alerta--difuminando`, transición en `bitacora.css`) y luego les pone `hidden`; pausa con el puntero encima o el foco dentro, sin animación con `prefers-reduced-motion`, y reinicia la cuenta cada vez que el aviso se vuelve a mostrar o cambia su texto. No toca `role` ni `aria-live`.
  - Nunca se cierran solos: errores (`alerta--error`, `role="alert"`, `.campo__error`), advertencias que piden una acción («Demasiados intentos») ni elementos fijos (franja demo, pistas de la guía, «Protegida», «N lotes esperan cata», aviso «No disponible» de la demo).
  - Los parámetros que solo muestran un aviso (`motivo`, `eliminado`, `catado`, `aviso`) se quitan con `quitarDeLaDireccion(...)` de `dom.js` (`history.replaceState`, conserva los demás). Un aviso nuevo con parámetro debe hacer lo mismo. Pruebas en `pruebas/test_avisos.py`.
- **Íconos:** sprite propio en `aplicacion/estaticos/img/iconos.svg`, usado con `<use href="…#nombre">` desde Jinja (`_macros.html`) y desde JS (`dom.js`).
- **`disenos/maquetas/Trazabilidad_de_cafe_del_Cauca.html`** contiene las 52 pantallas.
  - Es un archivo exportado de la herramienta de diseño, empaquetado y con React. **No copiarlo tal cual:** se usa solo como referencia del marcado y de las clases.
  - Las capturas de cada pantalla están en `disenos/capturas/`.
- **Fuentes:** Atkinson Hyperlegible (400 y 700) e IBM Plex Mono (400 y 600), con licencia OFL.
  - Están en `aplicacion/estaticos/fuentes/` (ya descargadas, con sus licencias OFL), con los nombres que espera el CSS: `atkinson-hyperlegible-400.woff2`, `atkinson-hyperlegible-700.woff2`, `ibm-plex-mono-400.woff2` e `ibm-plex-mono-600.woff2`.
- **Íconos:** SVG propios, sin librerías externas.

## Estado actual

- **Hecho:**
  - Propuesta, estructura de carpetas, diseño completo y fuentes.
  - Paso 1: `documentacion/modelo_de_datos.md`.
  - Paso 2: validadores `$jsonSchema`, índices y sus pruebas.
  - Paso 3: base del backend con configuración, extensiones y seguridad transversal (CSP, cabeceras, CSRF, rate limit, validación, decoradores de sesión y rol), autenticación con bloqueo por correo y `version_sesion`, `crear_administrador`, CSS migrado y pantallas de inicio de sesión, cambio de contraseña, error y un panel provisional (reemplazado en el 7b).
  - Despliegue temprano en Render.
  - Paso 4a: armazón (`armazon.html`, `js/armazon.js`, menú por rol en `aplicacion/navegacion.py`), productores y usuarios (API, pantallas y pruebas). `error.html` usa el armazón solo con sesión. Las secciones que faltaban tenían ya su ruta definitiva y mostraban «Próximamente» (`SECCIONES_PROXIMAS`, hoy vacía); cada pantalla nueva reemplaza esa vista con el mismo endpoint.
  - Paso 4b: fincas (API, pantallas «Mis fincas», registrar y editar, vista de solo lectura del administrador y pruebas). `Campo` admite listas (`list`) y `decimales`. El índice de fincas usa `collation es`, y `preparar_base` recrea un índice cuando cambian sus opciones.
  - Paso 4c: lotes (API, «Mis lotes» y la lista del administrador con filtros, asistente «Registrar lote», detalle con la línea de trazabilidad, eliminar y pruebas). `Campo` admite fechas (`date`) y `mayor_que`; las fechas de Colombia están en `aplicacion/utilidades/fechas.py`, y el asistente de pasos en `js/asistente.js`. `/buscar` lleva a `/lotes` para admin y productor.
  - Paso 4d: etapas Beneficio y Secado (API, asistente «Registrar etapa» en `/etapas/registrar` con `?lote=`, botón en el detalle y `pruebas/test_etapas.py`). Las tarjetas de opción están en `js/opciones.js` y los íconos `honey-*` en el sprite.
  - Paso 5: cata a ciegas («Catas pendientes», formulario en `/catas/pendientes/<id>`, «Catas realizadas», `/buscar` del catador, «Catas» del administrador y `pruebas/test_catas.py`). Las piezas comunes del catador están en `js/cata_ciega.js`.
  - Paso 6: venta (`PUT /api/lotes/<id>/etapas/venta` en `servicios/etapas.py`, el mismo asistente «Registrar etapa» y `pruebas/test_venta.py`).
  - Paso 7a: reportes (`modelo_de_datos.md`, sección 8).
    - `servicios/reportes.py` con los pipelines 8.1–8.4 y 8.7, `GET /api/reportes?desde=&hasta=` (administrador y productor; catador 403) y la página `/reportes` (`js/paginas/reportes.js`, tabla en escritorio y lista en celular, sin gráficas).
    - El alcance va en el primer `$match` (`productor_id` de la sesión). Los promedios se redondean en Python con `ROUND_HALF_UP` (`$round` redondea al par).
    - Índices nuevos: `lotes_cata_fecha` y `lotes_venta_fecha`.
    - Los pipelines se exportan a `base_de_datos/consultas/*.js` con `herramientas/exportar_consultas.py` (vía `crear_colecciones --solo-exportar`).
    - `pruebas/test_reportes.py` comprueba las cifras exactas, el aislamiento, `explain()` con IXSCAN y que los `.js` estén al día.
  - Paso 8: datos de demostración (`despliegue.md`, paso 8 y «Datos de demostración en Atlas»).
    - Datos en `base_de_datos/semillas/generar_datos.py` (puro, sin base): 5 productores, 7 fincas en 6 municipios, 2 catadores y 30 lotes en los cinco estados, con fechas relativas al día de la carga y semilla fija. Comando en `herramientas/cargar_demostracion.py`; productores, usuarios y fincas se crean con los servicios de la app, y los lotes llevan los códigos fijos `CODIGOS_DEMO` (el contador queda en `$max` 31).
    - Los usuarios que crea el script llevan `es_demo: true` (booleano opcional en el validador; sin el campo, la cuenta no es demo). La API no lo acepta (400) y `crear_usuario` lanza `ValueError` con `es_demo` y rol administrador: no hay administrador demo. `PROYECCION_USUARIO` lo deja en `g.usuario`; las respuestas de `/api/usuarios` no envían el campo crudo, sino `cuenta_demo` (paso 2C).
    - El borrado (`--reiniciar`) no usa `es_demo`: sigue por correo `@bitacora.example` (dominio reservado, RFC 2606), sus productores (con cédula de la demo) y las fincas y lotes de esos productores, así que limpia también cargas anteriores a la marca.
    - Cuentas públicas en `aplicacion/catalogos.py` (`CORREO_DEMO_PRODUCTOR`: Rosa, con 7 lotes en los cinco estados; `CORREO_DEMO_CATADOR`: Claudia, con 10 catas). `generar_datos.py` las importa. Tras cambiar un validador, `crear_colecciones` va antes que `cargar_demostracion`, que si no se niega a correr.
    - Solo corre en bases `*_dev`; otra base exige `--permitir-otra-base` y escribir su nombre. Si ya hay demo se detiene; `--reiniciar` (con la misma confirmación) borra solo la demo, sin tocar índices ni validadores (los códigos fijos no gastan contador). Una sola contraseña pedida con `getpass`, nunca en el repositorio.
    - `pruebas/test_demostracion.py` fija las cifras de los reportes (Inzá 87,55 el mejor puntaje; natural > honey > lavado en precio).
  - Paso 7b: paneles de los tres roles (`modelo_de_datos.md`, sección 8.5).
    - `GET /api/panel` (`rutas/panel.py`, `servicios/panel.py`; sin parámetros, 400 si llega alguno) y `/panel` (`js/paginas/panel.js`).
    - Administrador y productor: un solo `$facet` (`reportes.pipeline_panel`) con el alcance en el `$match` de antes. El administrador hace COLLSCAN (justificado); el productor usa `lotes_productor_actividad`. Productores activos: un `$group` sobre `productores`.
    - Catador: a ciegas, sin el `$facet`. Usa `listar_pendientes` y un conteo de sus catas (`lotes_catador`).
    - `esperan_cata` exige `cata: {$exists: false}` y desempata por código, como `servicios/catas.py`. `recientes` usa `PROYECCION_LOTE_LISTA` y `_para_lista`. La fila y la tarjeta de lote están en `js/filas_lote.js`.
    - Reporte 8.4: porcentajes por mayor residuo (`porcentajes_que_suman_100`), que suman 100.
    - `base_de_datos/consultas/panel.js` (el exportador admite variables de fecha por consulta) y `pruebas/test_panel.py`.
  - README y LICENSE (MIT, 2026, Juan José Oviedo Varona).
    - `README.md` (versión final para el portafolio), en este orden: título con badges (Pruebas, Docker y licencia), resumen en inglés, «Probar la demo» (botones, recorrido corto con códigos fijos, topes y aviso del plan gratuito), «Capturas» (las 9), «Probar con Docker», «Qué hace», «Stack y decisiones técnicas» (MongoDB, seguridad, límites conocidos y documentación), «Cómo correrlo localmente», «Pruebas y calidad» (comandos y jobs del CI), «Cómo se construyó» (texto del autor, en primera persona: no se reescribe), «Trabajo futuro», estructura, autor y licencia.
    - Enlaza a `documentacion/` en vez de copiarla: las variables, el replica set y las cifras de la demo viven en `despliegue.md`. Sin contraseñas, sin correos demo en el texto y sin «pasos» numerados del desarrollo. Cantidades que cambian con «más de N» («más de 1400» pruebas; el resumen en inglés dice «1,400+»).
    - La reescritura final cubrió también el paso F (sección de las cuentas de demostración).
    - Si cambian los comandos, los topes o los jobs del CI, se actualiza el README (el número de pruebas solo si baja de 1400).
  - Paso C: guardia de las cuentas de demostración (lista blanca por rol, cierre de sesión solo con la cookie, contraseña bloqueada y topes; ver «Reglas de negocio» y `flujos.md`, sección 10).
  - Paso D: entrada a las cuentas demo con un botón, franja «Modo demostración» en el armazón y apertura de la guía (ver «Reglas de negocio» y `flujos.md`, 10.1 y 10.2).
  - Paso E1: servicio de reinicio de los datos demo (fincas, lotes y contadores) con códigos fijos y la opción `--solo-datos` (ver «Reglas de negocio» y `flujos.md`, 10.3).
  - Paso E2: reinicio automático de los datos demo al entrar con un botón, con candado, aviso «cada hora» con el último restablecimiento y observaciones de cata de 200 caracteres en la demo (ver «Reglas de negocio» y `flujos.md`, 10.3). En Atlas hay que correr `crear_colecciones` (colección `control_demo`) antes de activar `DEMO_HABILITADA` en Render.
  - Paso G: guía de uso para los tres roles (ver «Reglas de negocio» y `flujos.md`, sección 11). `abrir()` de `js/dialogos.js` se exporta, con las opciones `rol` y `devolverA`.
  - Avisos que se cierran solos y dirección limpia (ver «Diseño», «Avisos»).
  - Integración continua (`despliegue.md`, «Integración continua (GitHub Actions)»).
    - `.github/workflows/pruebas.yml`: job `pruebas` (pytest completo en `ubuntu-latest`, Python de `.python-version`, `mongo:8.0`, la versión de Atlas, levantado con `docker run --replSet rs0` como replica set de un nodo, porque `services:` no admite cambiar el comando) y job `secretos` (gitleaks fijo con SHA-256 sobre todo el historial, sin lista de permitidos). Sin secrets de GitHub; variables de prueba en el propio workflow (`NOMBRE_BD=bitacora_cafetera_ci`, distinta de la base de pruebas).
    - Una prueba nueva no puede depender del `.env`, de Windows (rutas, mayúsculas de archivos) ni de la zona horaria del sistema. Si cambian `VARIABLES_OBLIGATORIAS` de `configuracion.py`, se actualiza el `env` del workflow.
  - Paso 2A: caché de estáticos explícita (ver «Seguridad», «Caché»).
  - Paso 2B: guardia de MongoDB local en `conftest.py` y `pytest.ini` (ver «Seguridad», «Pruebas solo contra MongoDB local»).
  - Paso 2C: cuentas demo protegidas de las acciones del administrador (403 `cuenta_demo`) y `cargar_demostracion --cambiar-contrasena` (ver «Reglas de negocio», «Cuentas de demostración», y `flujos.md`, 10.4).
  - Paso 2D: dominio `@bitacora.example` reservado en la API (ver «Productores y usuarios») y mensaje de bloqueo del inicio de sesión sin pistas: el 429 por correo y por IP es idéntico («Demasiados intentos. Espera unos minutos e inténtalo de nuevo.», `MENSAJE_DEMASIADOS_INTENTOS` en `utilidades/errores.py`), sin `segundos` y sin cuenta regresiva en la pantalla. Un intento durante el bloqueo no suma fallos ni lo alarga (`flujos.md`, caso 1, E2 y E3; pruebas en `test_autenticacion.py`).
  - Paso 2E: límites de fechas del lote (antigüedad y duración de la cosecha, espera entre etapas, duración por etapa y proceso, y coherencia de los días escritos con las fechas), con `min`/`max` en los formularios (ver «Lotes»). Las fechas de `test_etapas.py` dependen del proceso (`FIN_BENEFICIO`).
  - Paso 2F: en `/cambiar-contrasena`, quien está obligado (contraseña temporal) tiene «Volver al inicio de sesión», que reutiliza `POST /api/sesion/cerrar` y `conectarCerrarSesion` (`js/sesion.js`), sin rutas nuevas; el cambio voluntario ofrece «Volver al panel» sin cerrar la sesión, y la vista demo no cambia (`flujos.md`, caso 2, A1 y A2; pruebas en `test_autenticacion.py`).
  - Paso 2G: transacción al desactivar o activar un productor y su usuario (y al revés), con 503 `sin_transacciones` si el servidor no es replica set, MongoDB del CI como replica set de un nodo y la guía de configuración local en el README y `despliegue.md` (ver «Seguridad», «Transacciones»).
  - Paso 2H: «hoy» de Colombia en las pruebas de fechas. La app ya usaba `hoy_colombia`; el fallo del CI venía de fechas calculadas al recolectar (`parametrize` de `test_venta.py` y `COSECHA` de `test_etapas.py`, ahora `_cosecha()`). Pruebas con el reloj fijo a las 21:30 de Colombia (`NOCHE_EN_COLOMBIA`) en `test_venta`, `test_etapas` y `test_lotes` (ver «Lotes»).
  - Paso 3: pruebas del navegador con Playwright en `pruebas_e2e/` (inicio de sesión y bloqueo, entrada demo con la guía, registrar un lote, cata a ciegas, avisos que se cierran solos, «Volver al inicio de sesión» y límite de antigüedad de la cosecha) y job `navegador` en el CI (ver «Pruebas del navegador»).
  - Paso 8 (Docker): `Dockerfile`, `.dockerignore`, `docker-compose.yml` con MongoDB como replica set, inicialización idempotente con credenciales locales generadas, prueba de humo y workflow `docker` solo en `main` (ver «Entorno Docker»).
  - Paso 9A: capturas del README generadas con Playwright (ver «Pruebas del navegador», «Capturas del README»).
  - Paso 9C: capturas deterministas (mismos bytes en cada corrida) y `herramientas/comprobar_capturas.py`.
  - Paso 9B: tablas del administrador sin columnas cortadas (`flujos.md`, 3.1, 3.2, 4.1 y 4.2).
    - En «Productores» y «Usuarios», la tabla va a todo el ancho y el formulario de crear y editar se abre en un diálogo con `abrir()` de `js/dialogos.js` (botón `#boton-nuevo` en el encabezado). El `<form>` vive en `#contenedor-form` (`hidden`) y el JS lo mueve al diálogo y lo devuelve al cerrar. Cancelar o Esc cierran sin guardar; el foco vuelve al botón que lo abrió (tras editar, al «Editar» de la fila, por `data-id`). Al crear un usuario, el formulario se cierra antes del diálogo de la contraseña temporal.
    - `abrir()` acepta `texto` y `acciones` opcionales, atrapa el foco también en `select` y `textarea` (sin los ocultos) y, con dos diálogos abiertos, solo responde el de arriba.
    - En «Usuarios», el correo va debajo del nombre (`.persona`). Las acciones pasan a otra línea si hace falta. `.tabla-caja` es enfocable (`tabindex="0"`, región con nombre) por si la tabla desborda. Ya no existe `.panel-lateral`; `.col-ancha` sigue para «Registrar cata».
    - `entrar_como_administrador` está en `pruebas_e2e/conftest.py`. Pruebas en `pruebas_e2e/test_tablas_administrador.py`: «Acciones» y los botones dentro de la vista a 1440×900 y 1280×800 (y la última columna de Lotes, Fincas, Catas, Reportes y Panel), alta de usuario desde el diálogo, Esc y el diálogo en 390×844.
  - Perfil (`flujos.md`, caso 12): `/perfil` para los tres roles (al final del menú lateral y en la barra inferior del productor y del catador) con nombre, correo, rol, «Ver guía» y «Cambiar contraseña».
    - `POST /api/perfil/nombre` (`rutas/perfil.py`, `editar_nombre_propio` en `servicios/usuarios.py`): solo `usuarios.nombre` de la cuenta de la sesión, con `ESQUEMA_NOMBRE_PROPIO` (la misma regla de «Usuarios»). El filtro lleva `activo` y `FILTRO_NO_DEMO`, y la respuesta se decide con `matched_count` (el mismo nombre da 200). No sigue la regla del principal, que corrige aquí su nombre (nunca su correo), y no sube `version_sesion`.
    - `productores.nombre` (nombre del registro) no cambia: lo sigue editando el administrador, y la página se lo avisa al productor. Los dos nombres son independientes (`modelo_de_datos.md`, 3.3).
    - Demo (por `es_demo`, no por cómo se entró): solo lectura, sin formulario, sin «Cambiar contraseña» y sin JS. El endpoint no está en la lista blanca: 403 `demo_no_permitido`.
    - `perfil.js` actualiza el nombre y las iniciales del armazón (`data-nombre-usuario`, `data-avatar-usuario`) con `textContent`. `SECCIONES_PROXIMAS` queda vacía, y `test_armazon.py` prueba el mecanismo con una sección inyectada.
  - Lint y tipos mínimos: ruff (`F`, `E9`, `B`, `S`), mypy en `seguridad` (firmas) y `servicios` (cuerpos), y el job `calidad` en el CI (ver «Lint y tipos»).
  - `DEMO_HABILITADA` activo en Render.
  - Sesiones activas en «Perfil» (ver «Reglas de negocio», «Sesiones activas»). Despliegue: `crear_colecciones` en Atlas con `bitacora_admin` **antes** del merge a `main`, para que `sesiones` nazca con validador y TTL; las cookies viejas obligan a entrar una vez (`despliegue.md`, Render, paso 7).
- **Pendiente:**
  1. Pruebas finales de extremo a extremo. Incluir la revisión de los paneles con los datos de demostración cargados.
