# Bitácora Cafetera

[![Pruebas](https://github.com/juovvar/trazabilidad-cafe-cauca/actions/workflows/pruebas.yml/badge.svg)](https://github.com/juovvar/trazabilidad-cafe-cauca/actions/workflows/pruebas.yml)

Sistema web de trazabilidad de café para pequeños productores del Cauca (Colombia), construido con Flask y MongoDB.

![Panel del administrador: lotes activos, catados del mes, kilos vendidos y productores activos, un aviso de 5 lotes que esperan cata y la tabla de lotes recientes con finca, productor, proceso y etapa actual](documentacion/capturas/01-panel-administrador.png)

*Panel del administrador con los datos de demostración: las cifras salen de un solo `$facet` sobre la colección `lotes`.*

**Aplicación publicada:** https://bitacora-cafetera.onrender.com

Se puede probar sin contraseña como productor o como catador: ver [Probar la demo](#probar-la-demo).

---

## Probar la demo

Entra a **https://bitacora-cafetera.onrender.com** y, debajo del formulario de inicio de sesión, pulsa uno de los dos botones. No hace falta correo ni contraseña.

| Botón | Entras como | Qué puedes hacer |
|---|---|---|
| **Probar como productor** | Rosa Elvira Chicangana, de Inzá (2 fincas y 7 lotes en los cinco estados) | Registrar y editar fincas, registrar y eliminar lotes, registrar el beneficio, el secado y la venta, y ver los reportes de su producción |
| **Probar como catador** | Claudia Patricia Muñoz (5 lotes esperan cata y ya tiene 10 catas) | Catar a ciegas los lotes pendientes (sin ver productor ni finca) y consultar sus catas realizadas |

- **Guía de uso:** al entrar se abre sola una bienvenida con el recorrido del rol. Para volver a verla, usa el botón «Guía» (en el pie de la barra lateral; en el celular, en la barra superior) o «Ver guía» en la franja «Modo demostración». Desde ahí puedes activar una pista en cada pantalla.
- **Los datos se restablecen cada hora** (y antes, si nadie deja lotes por catar). La franja «Modo demostración» dice cuándo fue el último restablecimiento. Las cuentas se comparten entre todos los visitantes, así que otra persona puede haber avanzado un lote mientras tanto.
- **Qué no se puede hacer en la demo:** cambiar la contraseña, gestionar productores o usuarios, ni entrar como administrador (para eso, ver [Probar con Docker](#probar-con-docker)). La página «Cambiar contraseña» lo avisa sin mostrar el formulario.
- **Topes:** hasta 4 fincas y 15 lotes por cuenta (para registrar otro lote, elimina uno), y observaciones de cata de hasta 200 caracteres.
- **Primera carga lenta:** la aplicación corre en el plan gratuito de Render. El servicio se apaga tras unos 15 minutos sin visitas, y la primera petición después puede tardar alrededor de un minuto en despertarlo.

**¿Y la vista del administrador?** La vista de la cooperativa no está abierta al público, para proteger la gestión de usuarios: un administrador demo podría desactivar cuentas o restablecer contraseñas para todos. Se puede ver en las capturas del [panel](documentacion/capturas/01-panel-administrador.png), de los [reportes](documentacion/capturas/06-reportes.png) y de las [catas con su origen](documentacion/capturas/05-catas-administrador.png). También se puede recorrer completa al instalar la aplicación en local ([Cómo correrlo localmente](#cómo-correrlo-localmente)).

---

## La problemática

El Cauca es una de las regiones cafeteras más importantes de Colombia: unas 91.000 familias cultivan café en el departamento, y el 99 % son pequeños productores con menos de 5 hectáreas. Buena parte de ese café se vende como café especial, donde el precio depende del origen, del proceso, del cuidado en cada etapa y del puntaje de taza.

Muchos productores y asociaciones registran esa historia en cuadernos, hojas sueltas o archivos de Excel dispersos, o no la registran. Por eso:

- No pueden demostrar el origen ni la calidad de un lote ante un comprador;
- La información se pierde o se contradice, porque no hay un solo lugar con la historia del lote;
- La asociación no puede decidir con datos (qué municipio o qué proceso da mejores puntajes, cuánto se vende cada mes);
- Llegan exigencias externas más estrictas, como el reglamento europeo sobre productos libres de deforestación (EUDR), que pide demostrar de qué parcela viene el café.

El detalle y las fuentes están en [`documentacion/propuesta.md`](documentacion/propuesta.md).

## La solución

Una aplicación web sencilla donde la cooperativa y sus productores registran la historia de cada lote en un solo lugar, y un catador certifica su calidad.

El recorrido de un lote:

```
finca → cosecha → beneficio → secado → cata a ciegas → venta
```

- El productor registra el lote en una de sus fincas, con la cosecha. El proceso (lavado, honey o natural) se elige ahí y no cambia después.
- El beneficio pide datos distintos según el proceso: horas de fermentación en el lavado, tipo de honey y % de mucílago en el honey, días de secado en cereza en el natural.
- Al completar el secado, el lote queda listo para cata. El catador registra el puntaje SCA, las notas de sabor y las observaciones, sin ver el productor ni la finca. La clasificación la calcula el servidor.
- Con la cata hecha, el productor registra la venta. El total lo calcula el servidor.

Cada lote recibe un código `CAU-AAAA-NNNN` (por ejemplo, `CAU-2026-0147`) y su detalle muestra la línea de trazabilidad completa.

![Detalle del lote CAU-2026-0011, honey rojo de la finca Alto de los Andes en Inzá: cabecera con productor, variedad, altura y pergamino seco, línea de trazabilidad con cosecha, beneficio, secado y venta completados, y la cata con 89,50 puntos, clasificación Excelente y notas de panela, cítrico y chocolate](documentacion/capturas/02-detalle-lote.png)

*Un lote vendido: cada etapa de la línea de trazabilidad es un subdocumento de `etapas`, y el beneficio muestra los campos del honey (% de mucílago conservado).*

### La cata a ciegas

El catador ve los lotes que esperan cata y sus propias catas con el código, el proceso, la variedad y el puntaje, pero sin finca, municipio ni productor. El administrador ve esas mismas catas con su origen completo. Los códigos coinciden: por ejemplo, `CAU-2026-0021` (81,75 puntos) aparece en «Catas realizadas» del catador sin origen y en «Catas» del administrador como un lavado de la finca Villa Luz, en El Tambo.

![Catas pendientes del catador: cinco lotes listos para cata, cada uno con su código, proceso, variedad y fecha en que quedó listo, sin finca ni productor](documentacion/capturas/03-cata-ciega-catador.png)

*Lo que ve el catador antes de catar: código, proceso y variedad, nada más.*

![Catas realizadas por el catador: tabla de diez catas con código, proceso, puntaje, clasificación, notas de sabor y fecha, sin finca, municipio ni productor](documentacion/capturas/04-catas-realizadas-catador.png)

*Las catas que ya registró el catador siguen sin mostrar el origen del lote.*

![Catas vistas por el administrador: tabla con código, finca, municipio, productor, proceso, puntaje, clasificación, catador y fecha](documentacion/capturas/05-catas-administrador.png)

*El administrador ve las mismas catas (por ejemplo, `CAU-2026-0021`, `CAU-2026-0022` y `CAU-2026-0019`) con la finca, el municipio y el productor.*

### Roles

| Rol | Qué hace |
|---|---|
| **Administrador** (cooperativa) | Gestiona productores y usuarios, consulta todas las fincas, lotes y catas con filtros, y ve los reportes. No registra lotes ni etapas. |
| **Productor** | Registra y edita sus fincas, registra sus lotes y sus etapas, y ve los reportes de su producción. Solo ve lo suyo. |
| **Catador** | Ve los lotes listos para cata y registra la cata a ciegas. |

No hay registro abierto: el administrador crea los usuarios con una contraseña temporal que el sistema genera, y cada usuario debe cambiarla en su primer ingreso.

La interfaz se adapta al celular: el menú lateral se recoge y aparece una barra inferior con las acciones principales del rol.

<img src="documentacion/capturas/07-vista-celular.png" alt="Pantalla «Mis fincas» de un productor en un celular: la finca Alto de los Andes con vereda, municipio, altura, hectáreas y variedades, el botón «Registrar finca» y una barra inferior con Mis lotes, Registrar etapa, Buscar y Perfil" width="320">

*La vista del productor en el celular, con la barra inferior de navegación.*

## Recorrido sugerido

Para quien entra por primera vez a la [aplicación publicada](https://bitacora-cafetera.onrender.com). Los recorridos del productor y del catador se hacen con los botones de [Probar la demo](#probar-la-demo); el del administrador, con las capturas de este README o con una instalación local. Los datos son los de la demostración: 5 productores, 7 fincas en 6 municipios y 30 lotes en los cinco estados, con códigos fijos de `CAU-2026-0002` a `CAU-2026-0031`, que son los mismos después de cada restablecimiento.

### Como administrador (en las capturas o en local)

1. **Panel:** los lotes activos, los catados y los kilos vendidos en el mes, el aviso de los lotes que esperan cata (con el más antiguo) y los lotes recientes (captura de la cabecera).
2. **Reportes:** con el rango por defecto, Inzá saca el mejor puntaje promedio (87,55) y el natural es el proceso que mejor se paga ($35.229/kg). Cambia «Desde» y «Hasta» a un rango más corto y mira cómo cambian las cuatro tablas.
3. **Catas:** las 20 catas con la finca, el municipio y el productor de cada lote, es decir, el origen de lo que el catador calificó a ciegas (compara con las capturas de «La cata a ciegas»).
4. **Productores:** los 5 productores de la demostración con su municipio, sus fincas, sus lotes activos y su estado, y los filtros por municipio y estado. Desde «Lotes» y «Fincas» se puede consultar todo con filtros, pero el administrador no registra lotes ni etapas.

### Como productor (botón «Probar como productor»: Rosa Elvira Chicangana, de Inzá)

1. **Panel:** el resumen de su propia producción; solo ve sus fincas (Alto de los Andes y El Cedro) y sus lotes.
2. **Mis lotes:** sus 7 lotes en distintos estados, del lote en proceso a los vendidos.
3. **Detalle de un lote vendido:** por ejemplo, `CAU-2026-0011`, el honey rojo de Alto de los Andes con 89,50 puntos, con sus 4 etapas completadas en la línea de trazabilidad, la cata y la venta (captura del detalle, arriba).
4. **Registrar una etapa:** abre `CAU-2026-0027`, el lote lavado de El Cedro que está en secado, y usa «Registrar etapa». Puedes guardarlo en curso o completarlo (humedad final entre 10 % y 12 %); al completarlo, el lote queda listo para cata y le aparece al catador.
5. **Registrar la venta:** `CAU-2026-0023` (lavado, ya catado) espera su venta, y `CAU-2026-0012` (natural) tiene una venta en curso por completar. Los kilos no pueden superar el pergamino seco, y el total lo calcula el servidor.

### Como catador (botón «Probar como catador»: Claudia Patricia Muñoz)

1. **Catas pendientes:** los 5 lotes listos para cata con su código, proceso, variedad y fecha, sin finca, municipio ni productor (captura de «La cata a ciegas»).
2. **Catar un lote:** abre uno, por ejemplo el más antiguo con «Catar el siguiente lote», y registra el puntaje SCA, las notas de sabor y las observaciones. La clasificación la calcula el servidor.
3. **Catas realizadas:** el lote recién catado aparece con su puntaje y su clasificación, todavía sin origen. El administrador lo vería en «Catas» con su finca y su productor (captura de «La cata a ciegas»).

Los dos recorridos se cruzan: `CAU-2026-0025`, uno de los pendientes, es un honey de Rosa. Después de catarlo como Claudia, entra como productor y ese lote ya admite «Registrar etapa» para la venta.

> **Nota:** lo que registres queda en la aplicación publicada y lo ven los demás visitantes de la misma cuenta. Una cata o una etapa completada no se deshacen desde la app, pero el restablecimiento de cada hora devuelve los datos de demostración a su estado inicial. Si un lote del recorrido ya no está donde dice esta guía, es que otro visitante lo avanzó: prueba con otro o vuelve después del siguiente restablecimiento.

## Por qué MongoDB y cómo se aprovecha

Lotes de la misma colección guardan datos distintos según su proceso. MongoDB permite guardar cada lote como un solo documento con toda su historia, y validar esa diferencia en la base.

- **Un documento por lote, con las etapas embebidas.** `etapas.cosecha`, `etapas.beneficio`, `etapas.secado`, `etapas.venta` y `cata` son subdocumentos con nombre, no un arreglo: cada etapa ocurre una sola vez, se consulta directo (`"etapas.secado.kg_pergamino_seco"`) y todo el lote se actualiza de forma atómica.
- **Validadores `$jsonSchema` en todas las colecciones**, con `additionalProperties: false`. El de `lotes` tiene un `oneOf` con una rama por proceso: un lote lavado con un campo de honey no cumple ninguna rama y MongoDB rechaza la escritura, aunque el backend hubiera fallado.
- **El origen se copia como snapshot.** El lote guarda `productor_id` y `finca_id`, y además `origen` copia la finca, la vereda, el municipio, la altura y el productor al registrarlo. Si después se corrige la finca, la historia del lote no cambia, y las listas y reportes no necesitan `$lookup`.
- **Transiciones atómicas con la condición en el filtro.** Cada paso del lote es un `update_one` cuyo filtro lleva todas las condiciones (dueño, estado, etapa anterior completada, fechas en orden) y cuyo `$set` escribe la etapa y el nuevo estado en la misma operación. Si el filtro no coincide, no se escribe nada y la API responde 404 o 409.
- **Cata a ciegas con proyecciones de inclusión.** Todas las respuestas al catador usan `PROYECCION_CATA_CIEGA`, que solo lista los campos permitidos (código, proceso, variedad, humedad…). Ni el productor ni la finca salen de la base.
- **Índices pensados por consulta.** Cada índice responde a una pantalla o a un reporte (por ejemplo, `lotes_productor_actividad` para «Mis lotes», `lotes_cata_fecha` y `lotes_venta_fecha` para los reportes por rango). Las pruebas comprueban con `explain()` que cada reporte use `IXSCAN` con el índice esperado; el conteo de lotes por estado del administrador es una consulta cubierta.
- **Pipelines de agregación para los reportes:** puntaje por municipio, kilos vendidos por mes, precio por proceso, lotes por estado y notas de sabor por proceso.
- **Un solo `$facet` para el panel** del administrador y del productor.
- **Contador atómico** para el código del lote, con `find_one_and_update` y `upsert`.

![Página de reportes del administrador entre el 1 de junio y el 22 de noviembre de 2026: puntaje promedio por municipio, kilos vendidos por mes, precio promedio por proceso y lotes por estado con sus porcentajes](documentacion/capturas/06-reportes.png)

*Cada tabla es un pipeline de agregación; las cifras son las de la tabla de la demostración más abajo (Inzá 87,55, natural $35.229/kg, 30 lotes).*

Los pipelines están exportados en [`base_de_datos/consultas/`](base_de_datos/consultas/) para correrlos en Compass o en mongosh. Se generan con las mismas funciones que usa la aplicación, y una prueba falla si dejan de coincidir. En mongosh, abierto desde la raíz del repositorio:

```js
use bitacora_cafetera_dev
load("base_de_datos/consultas/puntaje_por_municipio.js")
```

Los índices también están en [`base_de_datos/indices/crear_indices.js`](base_de_datos/indices/crear_indices.js), y los validadores en [`base_de_datos/validadores/`](base_de_datos/validadores/).

## Seguridad

- **CSP estricta**, sin scripts ni estilos en línea, y cabeceras de seguridad en todas las respuestas (HSTS, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP).
- **Token CSRF** en todo `POST`, `PUT`, `PATCH` y `DELETE`.
- **Sesiones** de 8 horas en cookies `HttpOnly`, `Secure` y `SameSite=Lax`, que se invalidan al cerrar sesión (salvo en las cuentas de demostración, que solo borran su cookie), cambiar la contraseña o desactivar la cuenta.
- **Contraseñas** con `generate_password_hash` (scrypt); el hash nunca sale al frontend. Bloqueo temporal tras 5 fallos seguidos con el mismo correo.
- **Roles y propiedad:** cada ruta declara sus roles con un decorador, y toda consulta del productor lleva su `productor_id`. Un recurso ajeno responde igual que uno inexistente (404).
- **Cuentas de demostración** (`es_demo`): leen todo lo de su rol, pero solo escriben en una **lista blanca** por rol (el flujo principal); lo demás responde 403, y una ruta nueva queda bloqueada hasta agregarla ahí (una prueba recorre todas las rutas). Tienen tope de lotes y fincas, y cerrar sesión solo borra la cookie, para no expulsar a otros visitantes de la misma cuenta.
- **Entrada sin contraseña** con los botones de la demo: solo para las cuentas demo de productor y catador (nunca administrador), con token CSRF y un límite propio por IP. No pasa por el bloqueo por correo, para que nadie pueda dejar la demo fuera, y no escribe en `usuarios`. El detalle está en [`flujos.md`, sección 10](documentacion/flujos.md#10-cuentas-de-demostración).
- **Rate limit** con `flask-limiter` y `ProxyFix` para obtener la IP real detrás de Render.
- **Validación por lista blanca** en cada ruta, con tipos forzados y rechazo de claves que empiezan por `$` o contienen `.` (inyección NoSQL). En el frontend, los datos se muestran con `textContent`, nunca con `innerHTML`.

Los criterios completos están en la sección 4 de [`documentacion/propuesta.md`](documentacion/propuesta.md).

## Stack

| Capa | Tecnología |
|---|---|
| Base de datos | MongoDB Atlas (cluster gratuito M0), administrada también con MongoDB Compass |
| Backend | Python 3.14, Flask y PyMongo (driver oficial, sin ODM) |
| Frontend | HTML, CSS y JavaScript sin frameworks, servidos por Flask desde el mismo dominio |
| Librerías | `flask-limiter`, `flask-wtf` (CSRF), `werkzeug.security`, `python-dotenv` |
| Producción | Gunicorn en Render (plan gratuito) |
| Pruebas | pytest, en GitHub Actions con MongoDB 8.0 (replica set de un nodo) en un contenedor, gitleaks, y ruff y mypy |

Las fuentes (Atkinson Hyperlegible e IBM Plex Mono, licencia OFL) y los íconos (sprite SVG propio) se sirven desde la propia aplicación, sin CDN.

## Probar con Docker

Con un solo comando tienes la aplicación completa en tu equipo: MongoDB, los datos de demostración, los botones demo y **un administrador**, que en la versión publicada no es público.

**Requisitos:** Docker Desktop (Windows o macOS) o Docker Engine con Compose v2 (Linux). No hace falta Python ni MongoDB.

```powershell
git clone https://github.com/juovvar/trazabilidad-cafe-cauca.git
cd trazabilidad-cafe-cauca
docker compose up --build
```

- Abre **http://localhost:8000** cuando el registro muestre el bloque de credenciales y Gunicorn diga `Listening at: http://0.0.0.0:8000`. La primera construcción tarda unos minutos.
- **Credenciales locales:** se generan al azar la primera vez y aparecen en el registro del servicio `inicializacion`, en el bloque «Credenciales locales (solo para este equipo)». Para verlas otra vez: `docker compose logs inicializacion`.
  - El administrador es `admin@bitacora.test` y es el administrador principal, así que puede crear otros administradores.
  - A las cuentas demo también se entra con los botones «Probar como productor» y «Probar como catador».
- **Compass (opcional):** conéctate a `mongodb://localhost:27018/?directConnection=true`. Usa el puerto 27018 para no chocar con un MongoDB local en el 27017.
- **Parar:** `Ctrl+C`, o `docker compose down` si lo levantaste con `-d`. Los datos se conservan.
- **Empezar desde cero:** `docker compose down -v` borra la base y las credenciales. El siguiente `docker compose up` las vuelve a crear.

Es solo para uso local:
- Los puertos solo se abren en `127.0.0.1`.
- La app corre sin HTTPS (`ENTORNO=desarrollo`, sin depurador).
- Las credenciales son propias de cada equipo.

Detalles en [`documentacion/despliegue.md`](documentacion/despliegue.md#docker-compose-local).

## Cómo correrlo localmente

### Requisitos

- **Python 3.14**, la versión que fija `.python-version`.
- **MongoDB Community** encendido en `localhost:27017` como **replica set de un nodo** (las transacciones lo necesitan; ver el paso 5). El proyecto se probó con MongoDB 8.0, la versión de Atlas y del CI.
- Opcional: MongoDB Compass o mongosh para revisar los datos.

### Pasos en Windows (PowerShell)

1. Clona el repositorio y entra en la carpeta:

   ```powershell
   git clone https://github.com/juovvar/trazabilidad-cafe-cauca.git
   cd trazabilidad-cafe-cauca
   ```

2. Crea y activa el entorno virtual:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

   Si PowerShell no permite ejecutar el script de activación, habilítalo para tu usuario con `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

3. Instala las dependencias:

   ```powershell
   pip install -r requirements.txt
   ```

4. Copia la configuración de ejemplo:

   ```powershell
   Copy-Item .env.ejemplo .env
   ```

   Y ajusta cada variable en `.env`:

   | Variable | Qué poner |
   |---|---|
   | `MONGODB_URI` | La cadena de conexión de MongoDB. En local, `mongodb://localhost:27017/?replicaSet=rs0`. |
   | `NOMBRE_BD` | El nombre de la base. En local, `bitacora_cafetera_dev` (los datos de demostración solo se cargan en bases que terminan en `_dev`). |
   | `SECRET_KEY` | Un valor largo y aleatorio. Puedes generarlo con `python -c "import secrets; print(secrets.token_hex(32))"`. En producción la app exige al menos 32 caracteres. |
   | `ENTORNO` | `desarrollo` en local (`produccion` en el servidor). |
   | `ADMIN_PRINCIPAL_CORREO` | Opcional. El correo del administrador principal, el único que puede crear, desactivar, activar, restablecer o editar a otros administradores. Ninguna otra cuenta puede tomar ese correo. Si falta, ningún administrador crea ni modifica a otro. |
   | `DEMO_HABILITADA` | Opcional, `false` por defecto. Con `true`, el inicio de sesión muestra los botones «Probar como productor» y «Probar como catador» (hace falta cargar antes los datos de demostración del paso 8). |

   El archivo `.env` está en `.gitignore` y nunca se sube al repositorio.

5. Configura MongoDB como replica set de un nodo (una sola vez). Activar o desactivar un productor y su cuenta usa una transacción, y un MongoDB standalone no las admite:

   1. En `mongod.cfg` (suele estar en `C:\Program Files\MongoDB\Server\8.0\bin\`), edítalo como administrador y agrega:

      ```yaml
      replication:
        replSetName: rs0
      ```

   2. Reinicia el servicio en una PowerShell como administrador: `Restart-Service MongoDB`.
   3. Inicia el replica set, con el host `localhost:27017`:

      ```powershell
      mongosh --eval "rs.initiate({ _id: 'rs0', members: [{ _id: 0, host: 'localhost:27017' }] })"
      ```

   4. Comprueba que el nodo es PRIMARY: `mongosh --quiet --eval "rs.status().members[0].stateStr"` debe responder `PRIMARY`.

   La `MONGODB_URI` del `.env` es entonces `mongodb://localhost:27017/?replicaSet=rs0`. Más detalle en [`documentacion/despliegue.md`](documentacion/despliegue.md#mongodb-como-replica-set-de-un-nodo).

6. Crea las colecciones con sus validadores `$jsonSchema` y sus índices:

   ```powershell
   python -m herramientas.crear_colecciones
   ```

   Se puede correr varias veces: lo que ya está al día queda «sin cambios».

7. Crea el primer administrador. El script pide el nombre, el correo y la contraseña (dos veces, sin mostrarla; al menos 10 caracteres):

   ```powershell
   python -m herramientas.crear_administrador
   ```

8. Opcional: carga los datos de demostración.

   ```powershell
   python -m herramientas.cargar_demostracion
   ```

   - Carga 5 productores con su usuario, 7 fincas en 6 municipios, 2 catadores y 30 lotes en los cinco estados (en proceso, listo para cata, catado, en venta y vendido). No crea administrador: se entra con el del paso 7.
   - Pide una contraseña para los 7 usuarios de demostración, sin mostrarla, y no la guarda ni la imprime. **Las contraseñas de demostración no están en el repositorio:** anótala.
   - Los correos de demostración usan el dominio reservado `bitacora.example` y el script los muestra al terminar.
   - Solo corre en bases cuyo nombre termina en `_dev`. Si ya hay datos de demostración, se detiene; con `--reiniciar` borra solo la demostración y la vuelve a cargar, con `--solo-datos` restablece solo sus fincas y sus lotes, sin tocar las cuentas, y con `--cambiar-contrasena` cambia solo la contraseña de las cuentas de demostración, sin recrearlas.
   - Las fechas son relativas al día de la carga, así que con el rango por defecto de «Reportes» las cifras son siempre las mismas (ver la tabla de abajo).

9. Arranca la aplicación:

   ```powershell
   flask --app wsgi run --debug
   ```

   Queda en **http://127.0.0.1:5000**. Gunicorn no funciona en Windows, así que en local se usa el servidor de Flask.

### macOS y Linux

Los pasos son los mismos, con dos cambios: el entorno se activa con `source .venv/bin/activate` y la configuración se copia con `cp .env.ejemplo .env`. Según la instalación, puede que Python se llame `python3`. Para el replica set del paso 5, el archivo de configuración suele ser `/etc/mongod.conf` y el servicio se reinicia con `sudo systemctl restart mongod`; el resto (`replSetName: rs0`, `rs.initiate` con el host `localhost:27017` y comprobar que el nodo es PRIMARY) es igual.

### Cifras de los reportes con los datos de demostración

Con el rango por defecto de «Reportes» (seis meses):

| Reporte | Resultado |
|---|---|
| Puntaje por municipio | Inzá 87,55 (5 catas) · Cajibío 85,25 · Timbío 84,75 · Popayán 84,00 · El Tambo 83,06 · Piendamó 80,00 · Todos 84,16 (20 catas) |
| Precio por proceso | Natural $35.229/kg · Honey $32.747/kg · Lavado $27.448/kg · Todos $31.517/kg (11 ventas, 2.565 kg, $80.834.130) |
| Lotes por estado | En proceso 5 · Listo para cata 5 · Catado 5 · En venta 4 · Vendido 11 (30) |
| Kilos vendidos por mes | 2.565 kg en 11 ventas; el reparto entre meses depende del día de la carga |

Si pasan semanas entre la carga y la consulta, las ventas más antiguas pueden salir del rango por defecto: vuelve a cargar con `--reiniciar` o elige el rango a mano.

## Pruebas

```powershell
python -m pytest
```

- Son **más de 1200 pruebas automatizadas** y tardan unos minutos.
- Necesitan MongoDB encendido como replica set de un nodo (paso 5) y el `.env` con `MONGODB_URI`; si el servidor no es replica set, las pruebas se detienen con un aviso.
- Usan una base aparte, `bitacora_cafetera_pruebas`, que se crea al iniciar y se borra al terminar. No tocan la base de `NOMBRE_BD`.
- GitHub Actions las corre en cada push y pull request a `main` y `desarrollo`, contra MongoDB 8.0 en un contenedor como replica set de un nodo y sin secretos, y gitleaks revisa todo el historial en busca de secretos filtrados. Detalles y cómo leer un fallo en [`documentacion/despliegue.md`](documentacion/despliegue.md#integración-continua-github-actions).
- Cubren los validadores e índices, la seguridad (cabeceras, CSRF, permisos, validación), cada flujo de la API, las cifras exactas de los reportes y de la demostración, los planes de `explain()` y que las consultas exportadas estén al día.

### Lint y tipos

```powershell
pip install -r requirements-dev.txt
python -m ruff check .
python -m mypy
```

- **ruff** solo con reglas que detectan errores o riesgos (pyflakes, sintaxis, bugs comunes y seguridad), sin reglas de estilo ni formateo.
- **mypy** solo en `aplicacion/seguridad` (firmas tipadas) y `aplicacion/servicios`, donde un error de tipos tiene consecuencias.
- La configuración está en `pyproject.toml`, y el CI los corre en el job `calidad`.

### Pruebas del navegador (Playwright)

Unas pocas pruebas de flujos completos en Chromium prueban el JavaScript de las pantallas sobre la app real: inicio de sesión y bloqueo, entrada a la demo con la guía, registrar un lote, la cata a ciegas, los avisos que se cierran solos y los límites de fechas. Cada una falla si la consola del navegador muestra un error de JavaScript o una violación de la CSP. Están en `pruebas_e2e/`, fuera de la suite anterior: `python -m pytest` no las corre.

```powershell
pip install -r requirements-dev.txt        # Playwright y pytest-playwright (Render no los instala)
python -m playwright install chromium      # una sola vez: descarga Chromium
python -m pytest pruebas_e2e
```

- Usan el mismo MongoDB local como replica set, la misma base `bitacora_cafetera_pruebas` y la misma guardia que la suite principal. La app corre en un hilo del propio pytest: no hace falta arrancar Flask.
- `--headed` muestra el navegador mientras corren.
- Para revisar un fallo: `python -m pytest pruebas_e2e --tracing retain-on-failure`, y luego `python -m playwright show-trace test-results/<prueba>/trace.zip`.
- En GitHub Actions las corre el job `navegador`, que sube el trace y las capturas como artefacto si algo falla.

#### Capturas del README

Las capturas de `documentacion/capturas/` (de `01-inicio-sesion-demo.png` a `09-vista-celular.png`) se generan con la misma infraestructura, siempre iguales: ventana de 1440×900 (390×844 la del celular), Chromium en español de Colombia, la fecha fija del 20 de noviembre de 2026 y los datos de demostración. Si la consola muestra un error de JavaScript o de la CSP, la generación falla.

```powershell
python -m pytest pruebas_e2e/capturas_readme.py
```

`python -m pytest pruebas_e2e` y el CI no las generan: el archivo no empieza por `test_` y solo corre cuando se nombra.

## Estructura del proyecto

```
.
├── aplicacion/            Aplicación Flask
│   ├── esquemas/          Validadores $jsonSchema e índices, definidos en Python
│   ├── rutas/             Rutas de la API y de las páginas
│   ├── servicios/         Reglas de negocio y consultas a MongoDB
│   ├── seguridad/         Cabeceras, CSRF, rate limit, validación y decoradores de rol
│   ├── utilidades/        Fechas de Colombia, errores y serialización
│   ├── plantillas/        Plantillas Jinja
│   └── estaticos/         CSS, JavaScript, fuentes e íconos
├── base_de_datos/
│   ├── consultas/         Pipelines de los reportes y del panel, para Compass o mongosh
│   ├── indices/           Índices en formato mongosh
│   ├── validadores/       Validadores $jsonSchema exportados en JSON
│   └── semillas/          Generador de los datos de demostración
├── herramientas/          Scripts: crear colecciones, crear el administrador y cargar la demostración
├── pruebas/               Pruebas con pytest
├── pruebas_e2e/           Pruebas del navegador con Playwright
├── documentacion/         Propuesta, modelo de datos, flujos y despliegue
├── disenos/               Maquetas, capturas de las 52 pantallas y prompts del diseño
├── wsgi.py                Punto de entrada (Flask en local, Gunicorn en Render)
├── requirements.txt       Dependencias con versiones fijas
├── pyproject.toml         Configuración de ruff y mypy
└── requirements-dev.txt   Dependencias de desarrollo (Playwright, ruff y mypy)
```

Los archivos de `base_de_datos/validadores/`, `base_de_datos/indices/` y `base_de_datos/consultas/` se generan desde el código con `python -m herramientas.crear_colecciones` (o con `--solo-exportar`, sin conectarse a MongoDB).

## Documentación

- [Propuesta](documentacion/propuesta.md): problemática, solución, stack y criterios de seguridad.
- [Modelo de datos](documentacion/modelo_de_datos.md): colecciones, embebido frente a referencia, validadores, índices, reglas de negocio y pipelines de los reportes.
- [Flujos de los casos de uso](documentacion/flujos.md): flujo normal, alternativos y excepcionales de cada caso, con el porqué de cada regla.
- [Despliegue](documentacion/despliegue.md): entorno local, MongoDB Atlas, Render y problemas conocidos.

## Decisiones y límites conocidos

- **Una sola venta por lote.** El lote se vende completo a un comprador; no hay ventas parciales a varios compradores.
- **El catador ve el código del lote.** La cata es a ciegas respecto al productor y la finca, que nunca salen de la base hacia el catador, pero el código `CAU-AAAA-NNNN` sí se muestra para identificar la muestra.
- **Mantenimientos de Atlas M0.** Después de un mantenimiento del cluster gratuito, el proceso de Gunicorn puede quedarse sin encontrar los servidores. `/salud` hace un ping a MongoDB y responde 503 para que Render lo detecte; la solución manual es reiniciar el servicio (ver «Problemas conocidos» en [`despliegue.md`](documentacion/despliegue.md)).
- **Un solo proceso de Gunicorn.** Los contadores del rate limit y del bloqueo por correo viven en memoria, así que el servicio corre con `--workers 1` y los contadores se reinician con cada despliegue.
- **La cata y las cédulas con historial no se corrigen desde la app.** Los casos excepcionales se corrigen en Compass con un usuario de base de datos administrativo (`modelo_de_datos.md`, secciones 5.3 y 5.4).
- **Una demo pública que se restablece sola.** Al entrar con un botón, la app recarga las fincas y los lotes de la demo si pasó una hora, si la cola de cata quedó vacía o si el contador de códigos del año creció de más. Un candado atómico en la colección `control_demo` (`find_one_and_update` con upsert y vencimiento) evita que dos visitantes reinicien a la vez. El reinicio no toca `usuarios`, así que las sesiones abiertas siguen valiendo ([`flujos.md`, 10.3](documentacion/flujos.md#103-reinicio-de-los-datos)).
- **Guía de uso dentro de la app.** Cada rol tiene un modal de bienvenida y una pista por pantalla. El contenido está en un JSON, y una prueba falla si una pantalla queda sin pista ([`flujos.md`, sección 11](documentacion/flujos.md#11-guía-de-uso)).
- **Fuera del alcance:** gráficas elaboradas, recuperación de contraseña por correo, registro abierto y carga de fotos.

### Mejoras futuras

- Un código de muestra aleatorio para la cata, distinto del código del lote, para que el catador no pueda relacionar la muestra con el lote.
- Ventas parciales de un mismo lote a varios compradores.
- Un almacén compartido para el rate limit, que permita correr varios procesos.
- Gráficas en los reportes.

## Autor

**Juan José Oviedo Varona** · [github.com/juovvar](https://github.com/juovvar)

## Licencia

Distribuido bajo la licencia MIT. Ver [`LICENSE`](LICENSE).
