# Despliegue

## Entorno local

### Requisitos

- Python 3.14, la misma versión que fija `.python-version` para Render.
- MongoDB Community 8.0 encendido en `localhost:27017` (como servicio de Windows o con `mongod`), configurado como **replica set de un nodo** (ver abajo).

### MongoDB como replica set de un nodo

Activar o desactivar un productor y su cuenta usa una transacción (`modelo_de_datos.md`, sección 5.5), y un MongoDB standalone no admite transacciones. Atlas ya es replica set y el CI levanta uno; en local se configura una sola vez:

1. Edita `mongod.cfg` como administrador. En Windows suele estar en `C:\Program Files\MongoDB\Server\8.0\bin\mongod.cfg` (en macOS y Linux, `/etc/mongod.conf`). Agrega, o completa si ya existe la sección:

   ```yaml
   replication:
     replSetName: rs0
   ```

2. Reinicia el servicio: en Windows, `Restart-Service MongoDB` en una PowerShell como administrador (en Linux, `sudo systemctl restart mongod`).
3. Inicia el replica set anunciando el host `localhost:27017` (el mismo que usa la URI; con el nombre del equipo, los clientes intentarían conectarse a ese nombre):

   ```powershell
   mongosh --eval "rs.initiate({ _id: 'rs0', members: [{ _id: 0, host: 'localhost:27017' }] })"
   ```

   Solo la primera vez: el set queda guardado en la base `local` y sobrevive a los reinicios. En PowerShell 5.1, el JavaScript va entre comillas dobles y sus textos entre comillas simples (las comillas dobles internas se perderían al llamar a `mongosh`).
4. Comprueba que el nodo es PRIMARY (tarda unos segundos):

   ```powershell
   mongosh --quiet --eval "rs.status().members[0].stateStr"
   ```

5. Usa `MONGODB_URI=mongodb://localhost:27017/?replicaSet=rs0` en el `.env`, y la misma cadena en Compass.

Si el servidor no es replica set, el fixture `bd` de `pruebas/conftest.py` detiene las pruebas con un aviso, y la app responde 503 `sin_transacciones` en las operaciones con transacción (ver «Problemas conocidos»).

### 1. Crear y activar el entorno virtual

Desde la raíz del proyecto:

```bash
python -m venv .venv
```

Para activarlo:

| Terminal | Comando |
|---|---|
| PowerShell | `.venv\Scripts\Activate.ps1` |
| Git Bash | `source .venv/Scripts/activate` |

### 2. Instalar las dependencias

```bash
pip install -r requirements.txt
```

### 3. Crear la configuración

Copia `.env.ejemplo` a `.env` y ajusta los valores. Para desarrollo local, `MONGODB_URI=mongodb://localhost:27017/?replicaSet=rs0` y `NOMBRE_BD=bitacora_cafetera_dev`. El archivo `.env` nunca se sube al repositorio.

### 4. Crear las colecciones e índices

```bash
python -m herramientas.crear_colecciones
```

El script:

- Regenera `base_de_datos/validadores/*.json` y `base_de_datos/indices/crear_indices.js` a partir del código de `aplicacion/esquemas/`.
- Crea las colecciones con sus validadores `$jsonSchema`, o actualiza el validador con `collMod` si la colección ya existe.
- Crea los índices con sus nombres.
- Al final muestra qué se creó, qué se actualizó y qué quedó sin cambios.

Se puede ejecutar todas las veces que haga falta, por ejemplo después de cambiar el modelo. Con `--solo-exportar`, regenera los archivos sin conectarse a MongoDB.

> **Si la base ya tenía usuarios de antes del campo `version_sesion`:** el validador nuevo lo exige, y `collMod` no corrige los documentos que ya existen. En Compass o en mongosh:
>
> ```js
> db.usuarios.updateMany({ version_sesion: { $exists: false } }, { $set: { version_sesion: 0 } })
> ```

### 5. Crear el primer administrador

```bash
python -m herramientas.crear_administrador
```

El script:

- Pide el nombre y el correo.
- Pide la contraseña dos veces, sin mostrarla en pantalla. Debe tener al menos 10 caracteres.
- Crea el usuario con rol `administrador`. Como la contraseña la elige él mismo, no se le pide cambiarla en el primer ingreso.
- Si el correo ya existe, lo avisa y no crea nada.

Los demás usuarios los crea el administrador desde la aplicación, con una contraseña temporal.

### 6. Arrancar la aplicación

```bash
flask --app wsgi run --debug
```

Queda en `http://127.0.0.1:5000`. Con `--debug` se recarga sola al guardar cambios; no se usa en producción. Gunicorn no funciona en Windows, así que en local se usa el servidor de Flask.

### 7. Correr las pruebas

```bash
python -m pytest
```

Las pruebas de base de datos usan la base `bitacora_cafetera_pruebas`. Se crea al iniciar y se borra al terminar, así que no tocan los datos de `NOMBRE_BD`. Necesitan el servidor de MongoDB encendido y como replica set: si no lo es, el fixture `bd` detiene las pruebas con un aviso (las de transacciones no podrían correr).

**Guardia de MongoDB local.** `load_dotenv` no pisa una variable que ya existe, así que una terminal que tenga la `MONGODB_URI` de Atlas haría que las pruebas crearan y borraran `bitacora_cafetera_pruebas` en el clúster. Para evitarlo, `pytest_configure` (en `pruebas/conftest.py`) detiene la sesión antes de recolectar si la URI usa `mongodb+srv://` (se revisa como texto, sin DNS), está mal formada o tiene algún host distinto de `localhost`, `127.0.0.1` o `::1`. El mensaje no muestra la URI: basta con cerrar esa terminal y abrir una nueva, o definir `MONGODB_URI=mongodb://localhost:27017/?replicaSet=rs0` en ella. El `pytest.ini` de la raíz (`testpaths = pruebas`) hace que `conftest.py` cargue al inicio también con `python -m pytest` sin argumentos, y así el aviso sale limpio y no como error de recolección.

> **Docker Compose (paso 8):** las pruebas no se corren dentro de Compose, y la guardia no cambia: `HOSTS_LOCALES` sigue con `localhost`, `127.0.0.1` y `::1`. Si algún día se corren ahí, el host del servicio (`mongo`) se aceptará de forma explícita (en `HOSTS_LOCALES` o con una variable dedicada), sin relajar la guardia. Tampoco se apuntan las pruebas al MongoDB de Compose publicado en `localhost:27018`: aunque la guardia lo aceptaría, las pruebas usan el MongoDB local del 27017. Ver [Docker Compose (local)](#docker-compose-local).

GitHub Actions corre las mismas pruebas en cada push y pull request a `main` y `desarrollo`: ver [Integración continua](#integración-continua-github-actions).

**Pruebas del navegador (Playwright).** Están en `pruebas_e2e/`, fuera de `testpaths`, y sus dependencias en `requirements-dev.txt` (Render instala solo `requirements.txt`):

```bash
pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest pruebas_e2e
```

- `pruebas_e2e/conftest.py` reutiliza la guardia de MongoDB local y las fixtures `bd` y `bd_limpia` de `pruebas/conftest.py`, así que usan la misma base y el mismo chequeo de replica set.
- Levanta la app con el servidor de werkzeug en un hilo de pytest (un servidor por sesión, una app nueva por prueba) y carga los datos con `cargar` de `herramientas/cargar_demostracion.py`.
- El reloj está fijo en `MOMENTO` (20 nov 2026, 10:00 en Colombia): en el navegador con `context.clock` y en el servidor con `monkeypatch` de `ahora_utc`.
- `--headed` muestra el navegador. `--tracing retain-on-failure` guarda el trace de lo que falle en `test-results/`.

### 8. Cargar los datos de demostración (opcional)

Después de `crear_colecciones` (paso 4). **Si actualizaste el código** (por ejemplo, cuando llegó `es_demo` al validador de `usuarios`), vuelve a correr primero `python -m herramientas.crear_colecciones`, que actualiza los validadores con `collMod`. Si el validador de la base no es el de la aplicación, el script se niega a correr («Faltan colecciones o validadores al día (usuarios)»).

```bash
python -m herramientas.cargar_demostracion
```

El script (`herramientas/cargar_demostracion.py`, con los datos en `base_de_datos/semillas/generar_datos.py`):

- **Solo corre si `NOMBRE_BD` termina en `_dev`.** Para otra base, ver «Datos de demostración en Atlas».
- Pide dos veces una contraseña, sin mostrarla, para los 7 usuarios de demostración. No la guarda ni la imprime, y los usuarios no tienen que cambiarla al entrar. Anótala: el repositorio es público y no hay ninguna contraseña en él.
- Carga 5 productores con su usuario, 7 fincas en 6 municipios, 2 catadores y 30 lotes en los cinco estados. No crea administrador: se entra con el del paso 5.
- Revisa antes que las colecciones tengan sus validadores. Todo se inserta pasando por ellos.
- Al final muestra los lotes por estado y los correos de los usuarios.

Usuarios (todos con la contraseña que escribiste):

| Rol | Correo |
|---|---|
| Productor (Inzá), **cuenta pública** | `rosa.chicangana@bitacora.example` |
| Productor (Cajibío) | `jesus.quilindo@bitacora.example` |
| Productor (El Tambo) | `maria.ledezma@bitacora.example` |
| Productor (Popayán y Timbío) | `hernan.guzman@bitacora.example` |
| Productor (Piendamó) | `luz.pito@bitacora.example` |
| Catador, **cuenta pública** | `claudia.munoz@bitacora.example` |
| Catador | `oscar.realpe@bitacora.example` |

`bitacora.example` es un dominio reservado (RFC 2606) que no pertenece a nadie. Las dos cuentas públicas (`CORREO_DEMO_PRODUCTOR` y `CORREO_DEMO_CATADOR` en `aplicacion/catalogos.py`) son las que se abrirán al público. Para probar los botones de entrada sin contraseña en local, pon `DEMO_HABILITADA=true` en tu `.env` y reinicia la app. Rosa tiene 7 lotes en los cinco estados y dos fincas; Claudia tiene 10 catas y ve los 5 lotes que esperan cata. No hay administrador de demostración.

**Cómo se reconocen los datos de demostración.** Los usuarios que crea el script llevan `es_demo: true`. Es el único campo de demostración que admite un validador, porque todos usan `additionalProperties: false`. Para borrar no se usa esa marca, sino lo de siempre, así `--reiniciar` limpia también las cargas anteriores a `es_demo`:

- usuarios: el correo termina en `@bitacora.example` (tengan o no `es_demo`);
- productores: los vinculados a esos usuarios que además tienen una de las cédulas de la demo;
- fincas y lotes: los de esos productores (las catas van dentro de los lotes).

**Si ya hay datos de demostración**, el script se detiene sin escribir nada. Con `--reiniciar`, pide escribir el nombre de la base, borra solo lo anterior y vuelve a cargar:

```bash
python -m herramientas.cargar_demostracion --reiniciar
```

- No borra índices, validadores ni la colección `contadores`, ni toca usuarios, productores o lotes que no sean de demostración.
- También borra lo que los usuarios de demostración hayan creado desde la app (por ejemplo, un lote registrado durante la presentación).
- **Los códigos son fijos:** los 30 lotes son siempre `CAU-2026-0002` a `CAU-2026-0031`, en orden de registro, en cualquier base y en cualquier fecha (el `0001` queda como hueco). Así coinciden con los que cita el README. La carga deja el contador `lotes-2026` en 31 como mínimo (`$max`), para que los lotes reales nunca choquen con ellos, y `--reiniciar` no gasta números. Si un lote que no es de la demo ya usa uno de esos códigos, el script se detiene sin cambiar nada. Desde 2027, algunos lotes demo llevarán 2026 en el código aunque su fecha sea de 2027: es una excepción de la demo (`flujos.md`, sección 10.3).
- Si la carga se detiene a la mitad (por ejemplo, se cae la conexión), vuelve a correrlo con `--reiniciar`.

**Reiniciar solo los datos (`--solo-datos`).** Deja las fincas y los lotes de los 5 productores demo como en la carga, sin tocar las cuentas:

```bash
python -m herramientas.cargar_demostracion --solo-datos
```

- No pide contraseña y no escribe en `usuarios` ni en `productores`: las 7 cuentas conservan su `_id`, su contraseña y su `version_sesion`, así que las sesiones abiertas siguen valiendo.
- Pide escribir el nombre de la base, también en una base `_dev`, y en otra base exige `--permitir-otra-base`, como `--reiniciar`. Las dos opciones no se combinan.
- Borra y vuelve a cargar las fincas y los lotes de los productores demo (también lo que los visitantes registraron o eliminaron) con las fechas relativas a hoy, y ajusta los contadores: cada `lotes-<año>` sin lotes que no sean de la demo baja a 31 (2026) o a 0 (los demás años). Si hay un lote real de ese año, el contador no se toca y el resumen lo dice.
- Si faltan las cuentas demo, se detiene sin cambiar nada: usa `--reiniciar`. Si se detiene a la mitad, basta con volver a correrlo.
- Al final muestra cuántas fincas y lotes borró y cargó, y cómo quedó cada contador. Es el mismo servicio (`aplicacion/servicios/demostracion.py`) que usa el reinicio automático.
**Cambiar la contraseña de las cuentas demo (`--cambiar-contrasena`).** Pone una contraseña nueva en las cuentas con `es_demo: true`, sin recrearlas:

```bash
python -m herramientas.cargar_demostracion --cambiar-contrasena
```

- Pide escribir el nombre de la base (también en `_dev`; en otra base exige `--permitir-otra-base`) y luego la contraseña dos veces, con `getpass`. No la muestra ni la guarda. No se combina con `--reiniciar` ni con `--solo-datos`.
- Conserva el `_id`, los datos, las fincas y los lotes. Sube `version_sesion` (cierra las sesiones abiertas de esas cuentas, también las de los visitantes), deja `debe_cambiar_contrasena` en `false` y limpia `intentos_fallidos` y `bloqueado_hasta`. Nunca toca una cuenta sin `es_demo` ni un administrador.
- **Sirve para desatascar** una cuenta demo que quedó con `debe_cambiar_contrasena: true` (por ejemplo, restablecida desde Compass): el botón «Probar como…» vuelve a entrar.
- Al final dice cuántas cuentas cambió, cuántas tenían que cambiar la contraseña y cuántas están inactivas (esas se activan desde «Usuarios»; el script no las activa). Sin cuentas demo, no cambia nada y sale con error.
- El bloqueo por correo del login normal vive en la memoria de la app y no se limpia desde aquí; no afecta al botón, y vence solo a los 5 minutos.
- Desde la app, el administrador **no puede** editar, restablecer la contraseña ni desactivar una cuenta demo, ni editar o desactivar su productor (403 `cuenta_demo`; `flujos.md`, 10.4). Sí puede activarlas.

- **Reinicio automático:** con `DEMO_HABILITADA`, el botón «Probar como …» hace lo mismo solo, antes de abrir la sesión, si pasó una hora desde el último, si no queda ningún lote demo esperando cata o si el contador del año pasa de 500 (`flujos.md`, 10.3). Guarda la fecha y el candado en la colección `control_demo`. El reinicio a mano no actualiza esa fecha, así que el siguiente botón puede volver a reiniciar (es inofensivo).

**Las fechas son relativas al día de la carga.** Cada lote empieza su cosecha un número fijo de días antes de hoy (de 3 a 175), y las etapas siguen en orden: cosecha → beneficio → secado → cata → venta. Toda cata y toda venta cae entre 1 y 145 días antes, dentro del rango por defecto de «Reportes» (seis meses), y ninguna fecha queda en el futuro. Los datos secundarios (kilos, humedad, compradores…) salen de una semilla fija.

Así, con el rango por defecto, estas cifras son siempre las mismas:

| Reporte | Resultado |
|---|---|
| Puntaje por municipio | Inzá 87,55 (5 catas) · Cajibío 85,25 · Timbío 84,75 · Popayán 84,00 · El Tambo 83,06 · Piendamó 80,00 · Todos 84,16 (20 catas) |
| Precio por proceso | Natural $35.229/kg · Honey $32.747/kg · Lavado $27.448/kg · Todos $31.517/kg (11 ventas, 2.565 kg, $80.834.130) |
| Lotes por estado | En proceso 5 · Listo para cata 5 · Catado 5 · En venta 4 · Vendido 11 (30) |

En «Kilos vendidos por mes» el total es siempre 2.565 kg en 11 ventas, pero el reparto entre meses depende del día de la carga. Con la carga del 20 de noviembre de 2026: julio 794 kg (3 ventas), agosto 592 (3), septiembre 719 (3), octubre 237 (1) y noviembre 224 (1). Si pasan semanas entre la carga y la presentación, las ventas más antiguas pueden salir del rango por defecto: vuelve a cargar con `--solo-datos` (o `--reiniciar`) o elige el rango a mano.

## Docker Compose (local)

Corre la aplicación completa en un equipo con `docker compose up --build`, sin Python ni MongoDB instalados: MongoDB, los datos de demostración, los botones demo y un administrador local. Es para quien clona el repositorio (por ejemplo, para revisar el portafolio) y **solo para uso local**. Las instrucciones para el usuario están en el README, en «Probar con Docker».

**Render no cambia.** El servicio de Render se creó con el runtime nativo de Python. El runtime se elige al crear el servicio y no hay `render.yaml`, así que Render ignora el `Dockerfile` y sigue con `pip install -r requirements.txt` y `gunicorn wsgi:app --workers 1 --threads 4`. Para desplegar con Docker habría que crear otro servicio.

### Archivos

| Archivo | Qué hace |
|---|---|
| `Dockerfile` | `python:3.14-slim`, solo `requirements.txt` (sin `requirements-dev.txt`), usuario sin privilegios `bitacora` (uid 10001), `PORT=8000`. Arranca con `python -m herramientas.arrancar_docker`. |
| `.dockerignore` | Deja fuera `.env`, `.venv`, `.git`, `.github`, las pruebas (`pruebas`, `pruebas_e2e`, `test-results`), `disenos`, `documentacion`, los respaldos y los `.md`. |
| `docker-compose.yml` | Servicios `mongo`, `inicializacion` y `app`, y volúmenes `datos_mongo` y `credenciales`. |
| `herramientas/inicializar_docker.py` | La inicialización de una sola vez, sin preguntas. |
| `herramientas/arrancar_docker.py` | Lee la `SECRET_KEY` del volumen y reemplaza el proceso por Gunicorn, con la misma configuración que Render. Gunicorn escucha en `0.0.0.0:$PORT`. Está en Python y no en `.sh` para evitar problemas de fin de línea en Windows. |
| `herramientas/comprobar_docker.py` | La prueba de humo: `/salud`, el inicio de sesión del administrador y la entrada demo del productor, con su CSRF y `/api/panel`. Usa solo la biblioteca estándar. |

### Servicios

1. **`mongo`**: `mongo:8.0` con `--replSet rs0 --bind_ip_all` y `hostname: mongo`. Los datos quedan en el volumen `datos_mongo`.
   - El healthcheck inicia el replica set la primera vez (`rs.initiate` con el miembro `mongo:27017`, resoluble desde los otros contenedores) y solo da por sano el servicio cuando el nodo es primario.
   - No publica el 27017 del equipo, donde corre el MongoDB local de desarrollo. Para Compass publica `127.0.0.1:27018`; la conexión es `mongodb://localhost:27018/?directConnection=true`. `directConnection` hace falta porque el miembro se llama `mongo:27017`, un nombre que el equipo no resuelve.
2. **`inicializacion`**: construye la imagen (`bitacora-cafetera:local`) y corre `python -m herramientas.inicializar_docker` cuando `mongo` está sano. Termina con 0 o con 1.
3. **`app`**: la misma imagen (`pull_policy: never`). Arranca después de que `inicializacion` termina bien.
   - Publica `127.0.0.1:8000`, para no chocar con `flask run` en el 5000.
   - Monta `credenciales` en solo lectura.
   - Su healthcheck consulta `/salud`.

Variables comunes:
- `MONGODB_URI=mongodb://mongo:27017/?replicaSet=rs0`
- `NOMBRE_BD=bitacora_cafetera_dev`
- `ENTORNO=desarrollo`
- `ADMIN_PRINCIPAL_CORREO=admin@bitacora.test`
- `BITACORA_DOCKER=1`

Solo la app lleva además `DEMO_HABILITADA=true`. La `SECRET_KEY` no está en el archivo: sale del volumen. **Si cambian las variables obligatorias** (`VARIABLES_OBLIGATORIAS`), también se agregan aquí.

### Por qué `ENTORNO=desarrollo`

La app se sirve por `http://localhost`, sin proxy delante. Con `produccion` pasaría esto:
- La cookie de sesión sería `Secure`, y algunos clientes (curl, urllib, Safari) no la envían por http.
- HSTS fijaría https para `localhost` en el navegador por un año.
- `upgrade-insecure-requests` haría que el navegador pidiera los recursos por https.
- Con `ProxyFix(x_for=3)` sin proxy, cualquiera podría falsear su IP con `X-Forwarded-For` y saltarse el rate limit.

`desarrollo` **no** activa el depurador, porque `DEBUG` es siempre `False`. Las demás defensas no cambian: CSP, CSRF, rate limit, validadores, permisos y cookies `HttpOnly` y `SameSite=Lax`.

### Inicialización y credenciales

`inicializar_docker` reutiliza las piezas de los scripts normales:
- `preparar_base`.
- `buscar_datos_demo`, `hay_datos_demo` y `cargar`, de `cargar_demostracion`.
- `crear_usuario`.

En cada `up` hace esto:

1. Lee `/credenciales/locales.json` del volumen `credenciales`. La primera vez lo genera con `secrets` (`SECRET_KEY`, la contraseña del administrador y la de las cuentas demo) con permisos 600.
2. Crea o actualiza las colecciones, los validadores y los índices.
3. Carga la demo **si no está**. Si ya está, no la toca, porque los botones la restablecen cada hora.
4. Crea el administrador `admin@bitacora.test` **si no existe**, sin obligarlo a cambiar la contraseña. Es el administrador principal. `.test` es un dominio reservado (RFC 2606), distinto del dominio de la demo, así que `cargar_demostracion --reiniciar` no lo borra.
5. Imprime un resumen y el bloque «Credenciales locales (solo para este equipo)». Nunca imprime la URI.

Así, un segundo `up` no falla ni duplica nada, y muestra las mismas credenciales. Si la carga falla a medias, el mensaje indica empezar desde cero con `docker compose down -v`, que borra los dos volúmenes.

**Las contraseñas no están en el repositorio.** Se generan en cada equipo, así que gitleaks no encuentra nada y no se pueden reutilizar en producción. Por eso no se agregaron opciones no interactivas a `crear_administrador` ni a `cargar_demostracion`: siguen pidiendo las contraseñas con `getpass`. `inicializar_docker` se niega a correr si falta cualquiera de estas condiciones:
- `BITACORA_DOCKER=1`.
- `ENTORNO=desarrollo`.
- Una base cuyo nombre termine en `_dev`.
- Una URI `mongodb://`. Con `mongodb+srv://` (Atlas) se niega.

Pruebas en `pruebas/test_inicializar_docker.py` (contra el MongoDB local, sin Docker).

### Comandos útiles

| Comando | Para qué |
|---|---|
| `docker compose up --build` | Construir y levantar en primer plano (Ctrl+C para parar). |
| `docker compose up -d --build --wait app` | Levantar en segundo plano y esperar a que la app esté sana. |
| `docker compose logs inicializacion` | Ver otra vez las credenciales locales. |
| `docker compose exec -T app python -m herramientas.comprobar_docker` | Prueba de humo. |
| `docker compose down` | Parar sin borrar datos. |
| `docker compose down -v` | Borrar también la base y las credenciales (empezar desde cero). |

## Render

Guía paso a paso del despliegue en producción: MongoDB Atlas como base de datos y Render como servidor. Se hace una vez; después, cada `push` a `main` vuelve a desplegar solo.

### 1. MongoDB Atlas

#### 1.1 Crear el cluster gratuito

1. Entra a [cloud.mongodb.com](https://cloud.mongodb.com) y crea un proyecto, por ejemplo `bitacora-cafetera`.
2. **Create** → plan **Free (M0)**.
3. Proveedor **AWS** y región **N. Virginia (us-east-1)**, para que quede cerca de la región de Render que se elige en el paso 3. Así cada consulta recorre menos distancia.
4. Ponle un nombre, por ejemplo `Cluster0`, y créalo.

#### 1.2 Crear los dos usuarios de base de datos

En **Security → Database & Network Access → Database Users → Add New Database User**:

| Usuario | Privilegios sobre `bitacora_cafetera` | Para qué |
|---|---|---|
| `bitacora_app` | `readWrite` | Lo usa Render. Lee y escribe datos, pero no puede cambiar validadores, borrar colecciones ni tocar otras bases. |
| `bitacora_admin` | `readWrite` y `dbAdmin` | Lo usan los scripts y Compass. `crear_colecciones` necesita `dbAdmin` porque actualiza los validadores con `collMod`. |

Para cada uno:

1. Método **Password**. Usa **Autogenerate Secure Password** y guárdala en tu gestor de contraseñas. Las contraseñas generadas solo tienen letras y números. Si escribes una propia con `@`, `:`, `/` o `%`, tendrás que codificarla en la URI (por ejemplo, `@` se escribe `%40`).
2. En **Database User Privileges**, elige **Specific Privileges** (no un rol integrado como «Read and write to any database», que daría acceso a todas las bases).
3. Agrega cada rol de la tabla con **Database** = `bitacora_cafetera` y deja **Collection** vacío.

Así, si alguien obtuviera la `MONGODB_URI` de Render, solo podría leer y escribir datos. No podría quitar los validadores `$jsonSchema` ni borrar la base.

#### 1.3 Acceso de red

En **Network Access → Add IP Address**, agrega `0.0.0.0/0` (**Allow access from anywhere**).

¿Por qué? Render (sobre todo en el plan gratuito) no da a cada servicio una IP de salida propia y fija. Sale por un rango de IP compartido con otros clientes de la misma región, y ese rango puede cambiar. Restringir a esas IP casi no protege, porque cualquier otro servicio de Render en la región saldría por las mismas, y si cambian, la app pierde la conexión sin aviso.

La protección real está en otras capas:

- La conexión siempre va cifrada con TLS (`mongodb+srv://`).
- Las contraseñas son largas y aleatorias.
- Cada usuario tiene los privilegios mínimos (paso 1.2).

Si tu PC tiene una IP fija y quieres más control, puedes agregarla aparte, pero Render igual necesita `0.0.0.0/0`.

#### 1.4 Obtener las cadenas de conexión

**Clusters → Connect → Drivers → Python**. Atlas muestra una cadena así:

```
mongodb+srv://<usuario>:<contraseña>@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0
```

Arma dos: una con `bitacora_admin` y otra con `bitacora_app`. El nombre de la base **no** va en la URI: lo da `NOMBRE_BD`.

### 2. Inicializar la base de producción desde tu PC

Las colecciones, los validadores, los índices y el primer administrador se crean con los mismos scripts del entorno local. Ninguno de los dos modifica tu `.env`.

Los scripts y la app cargan `.env` con `load_dotenv` **sin** `override`: si una variable ya está definida en la terminal, esa gana y el `.env` no la reemplaza. Por eso basta con definirlas en una terminal temporal.

1. Abre una **terminal nueva de PowerShell** en la raíz del proyecto, solo para esto.
2. Activa el entorno virtual:

   ```powershell
   .venv\Scripts\Activate.ps1
   ```

3. Define las variables. La URI se pide con `Read-Host` para que la contraseña no quede en el historial de PowerShell (lo que se escribe con `$env:X = "..."` sí queda guardado en `ConsoleHost_history.txt`):

   ```powershell
   $env:MONGODB_URI = Read-Host "URI de bitacora_admin"
   $env:NOMBRE_BD = "bitacora_cafetera"
   $env:ENTORNO = "produccion"
   ```

   Pega la cadena de **`bitacora_admin`** cuando la pida. Los scripts no leen `ENTORNO`, pero definirlo evita que la terminal herede el `desarrollo` del `.env` si después corres algo más en ella.

4. Crea las colecciones, los validadores y los índices:

   ```powershell
   python -m herramientas.crear_colecciones
   ```

   Revisa que diga `Base de datos: bitacora_cafetera`. Si dice `bitacora_cafetera_dev`, la variable no quedó definida: detente y repite el paso 3.

5. Crea el primer administrador (la pantalla también confirma el nombre de la base):

   ```powershell
   python -m herramientas.crear_administrador
   ```

6. **Cierra esa terminal.** Las variables `$env:` solo existen en ella, así que al cerrarla desaparecen y tus otras terminales siguen usando el `.env` local.

Para revisar el resultado, conéctate desde **Compass** con la URI de `bitacora_admin`. Deben aparecer las colecciones con sus validadores (pestaña *Validation*) y un usuario en `usuarios`.

#### Datos de demostración en Atlas

Para que la app publicada tenga datos (los mismos del paso 8 del entorno local):

1. Abre otra terminal temporal y define las variables como en el paso 3, con la URI de **`bitacora_admin`** y `NOMBRE_BD = "bitacora_cafetera"`.
2. Si el código cambió desde la última vez (por ejemplo, el campo `es_demo` de `usuarios` o la colección `control_demo` del reinicio automático), corre primero `python -m herramientas.crear_colecciones` en esa misma terminal. Sin el validador al día, el script siguiente se niega a cargar.
3. Corre el script con la opción para bases que no terminan en `_dev`:

   ```powershell
   python -m herramientas.cargar_demostracion --permitir-otra-base
   ```

4. Revisa que diga `Base de datos: bitacora_cafetera` y **escribe ese nombre** cuando lo pida. Si no coincide, sale sin conectarse y sin cambiar nada.
5. Escribe la contraseña de los usuarios de demostración. Usa una distinta de la de tu `.env` local.
6. Para volver a cargarlos: `--permitir-otra-base --reiniciar` (pide el nombre una sola vez). Para reiniciar solo las fincas y los lotes, sin contraseña ni tocar las cuentas: `--permitir-otra-base --solo-datos`.
7. **Cierra la terminal.**

**Cambiar la contraseña demo en Atlas** (o desatascar una cuenta demo que quedó obligada a cambiarla):

1. Abre una **terminal temporal nueva** de PowerShell en la raíz del proyecto y activa el entorno virtual (`.venv\Scripts\Activate.ps1`).
2. Define las variables como en el paso 3, con la URI de **`bitacora_admin`** (pedida con `Read-Host`) y `NOMBRE_BD = "bitacora_cafetera"`.
3. Corre:

   ```powershell
   python -m herramientas.cargar_demostracion --permitir-otra-base --cambiar-contrasena
   ```

4. Revisa que diga `Base de datos: bitacora_cafetera`, **escribe ese nombre** para confirmar y luego la contraseña nueva dos veces.
5. Revisa el resumen: deben ser 7 cuentas. Si alguna está inactiva, actívala desde «Usuarios».
6. **Cierra la terminal.** Las sesiones demo abiertas se cerraron; el botón «Probar como…» sigue entrando, porque no usa la contraseña.

Sin `--permitir-otra-base`, el script se niega a escribir en `bitacora_cafetera`, así que una terminal con las variables de producción olvidadas no carga datos por error.

### 3. Crear el Web Service en Render

1. En [dashboard.render.com](https://dashboard.render.com): **New → Web Service**. Conecta tu cuenta de GitHub y elige el repositorio (puede ser privado).
2. Configura:

   | Campo | Valor |
   |---|---|
   | Name | `bitacora-cafetera` (define la URL `https://bitacora-cafetera.onrender.com`; si está tomado, Render agrega un sufijo) |
   | Region | **Virginia (US East)**, la misma zona del cluster de Atlas |
   | Branch | `main` |
   | Root Directory | vacío |
   | Runtime / Language | **Python 3** |
   | Build Command | `pip install -r requirements.txt` |
   | Start Command | `gunicorn wsgi:app --workers 1 --threads 4` |
   | Instance Type | **Free** |

   - Render lee `.python-version` (`3.14`) y usa la última versión 3.14.x. No definas la variable `PYTHON_VERSION`: tiene prioridad sobre el archivo y exige la versión completa.
   - Gunicorn escucha solo en el puerto que asigna Render (variable `PORT`), así que el comando no lleva `--bind`.
   - **Un solo proceso (`--workers 1`) es obligatorio:** los contadores del rate limit y del bloqueo por correo viven en la memoria del proceso. Con varios procesos, cada uno llevaría su propia cuenta y los límites se multiplicarían. Los hilos (`--threads 4`) comparten esa memoria, así que no afectan los límites. Los contadores se reinician con cada despliegue o reinicio, lo cual es aceptable para este proyecto.

3. En **Environment Variables**, agrega las cuatro obligatorias y, si quieres, `ADMIN_PRINCIPAL_CORREO` y `DEMO_HABILITADA` (ver abajo):

   | Variable | Valor |
   |---|---|
   | `MONGODB_URI` | La cadena de **`bitacora_app`** (no la de `bitacora_admin`) |
   | `NOMBRE_BD` | `bitacora_cafetera` |
   | `SECRET_KEY` | Una nueva, generada solo para producción (ver abajo) |
   | `ENTORNO` | `produccion` |
   | `ADMIN_PRINCIPAL_CORREO` | Opcional: el correo del administrador principal (ver abajo) |
   | `DEMO_HABILITADA` | Opcional, `true` o `false` (falsa si falta): los botones de entrada a la demostración (ver abajo) |

   Para generar la `SECRET_KEY`:

   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Da 64 caracteres; la app exige al menos 32 en producción. Pégala directamente en Render. No la guardes en el repositorio, y no reutilices la de tu `.env`: si alguien la conoce, puede firmar cookies de sesión válidas.

   `ADMIN_PRINCIPAL_CORREO` es el correo de la única cuenta de administrador que puede crear, desactivar, activar, restablecer la contraseña y editar (nombre o correo) a otros administradores. Nadie la modifica a ella desde la app, y ninguna otra cuenta puede tomar ese correo (`flujos.md`, caso 4.5). Si no la defines, la app arranca igual, pero ningún administrador puede crear ni modificar a otro (el primero se crea con `crear_administrador`). Si cambias el correo de esa cuenta por Compass, actualiza también la variable.

   `DEMO_HABILITADA` muestra en el inicio de sesión los botones «Probar como productor» y «Probar como catador», que entran a las cuentas públicas de demostración sin contraseña (`flujos.md`, sección 10). Ya se puede activar en Render: cada botón reinicia los datos demo cuando hace falta (como máximo cada hora, salvo que la cola de cata quede vacía o el contador pase de 500; `flujos.md`, 10.3), así que lo que registran los visitantes no se acumula. Antes de activarla:

   - **Corre `crear_colecciones` en Atlas con `bitacora_admin`** («2. Inicializar la base de producción desde tu PC», paso 4) para crear la colección `control_demo` con su validador. Hazlo **antes** de activarla (sin la variable, la app nunca escribe en `control_demo`): `bitacora_app` solo tiene `readWrite`, así que la primera entrada crearía la colección sola pero **sin validador**. Si eso pasó, `crear_colecciones` le pone el validador con `collMod`.
   - La base de producción debe tener las cuentas públicas (ver «Datos de demostración en Atlas»); si no, los botones responden «La demostración no está disponible en este momento.». Si un reinicio falla, el botón responde lo mismo y el error queda en *Logs*; la siguiente entrada lo reintenta.
   - Cada reinicio deja en *Logs* el motivo, la duración y el resumen («Reinicio automático de la demo (motivo: intervalo) en 0.84 s: …»).

   Un valor distinto de `true`, `false`, `1` o `0` impide arrancar.

   Si falta alguna variable obligatoria, la app no arranca y el registro (*Logs*) dice cuál, sin mostrar valores.

4. En **Advanced → Health Check Path**, escribe `/salud`.
   - Render la consulta para saber si el servicio está vivo, y no da por terminado un despliegue hasta que responda 200.
   - La ruta hace un ping a MongoDB con un tiempo de espera propio de 2 segundos (`TIEMPO_PING_S` en `aplicacion/rutas/salud.py`). Responde 200 si la base contesta y 503 si no, con un cuerpo genérico (`{"estado": "no_disponible"}`). El detalle del error queda solo en *Logs*. Ver «Problemas conocidos».
   - Usa el cliente de MongoDB que la app crea una sola vez al arrancar, así que no abre una conexión nueva en cada chequeo. No usa sesión ni CSRF y está exenta del rate limit.

5. **Create Web Service.** El primer despliegue tarda unos minutos; en *Logs* debe verse el arranque de Gunicorn.

> **Plan gratuito:** el servicio se apaga tras unos 15 minutos sin visitas, y la primera petición después tarda cerca de un minuto en despertarlo. Al despertar, los contadores del rate limit empiezan en cero.

### 4. Qué revisar después de desplegar

Abre `https://<tu-servicio>.onrender.com` con las herramientas de desarrollador del navegador (F12).

1. **HTTPS:** la página carga con candado. Si entras por `http://`, Render redirige a `https://`.
2. **Cabeceras:** en *Network*, selecciona el documento de la página y revisa *Response Headers*. También puedes hacerlo desde la terminal con `curl.exe -sI https://<tu-servicio>.onrender.com/salud`. Deben estar:
   - `Content-Security-Policy`, que termina en `upgrade-insecure-requests`.
   - `Strict-Transport-Security: max-age=31536000; includeSubDomains`.
   - `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy` y `Cache-Control: no-store`.
3. **`/salud`:** responde `{"estado": "ok"}`, lo que también confirma que la app llega a Atlas. En el panel de Render, el servicio aparece como *Live*.
4. **Inicio de sesión:** entra con el administrador creado en el paso 2 y llega al panel. Prueba también cerrar sesión, el cambio de contraseña y «Sesiones activas» en «Perfil» (con una segunda ventana privada, ciérrala desde la primera; ver paso 7).
5. **Cookie:** en *Application → Cookies*, la cookie `session` tiene marcadas **HttpOnly** y **Secure**, y `SameSite` es **Lax**.
6. **Bloqueo:** con un correo inventado, falla el ingreso 5 veces seguidas. El quinto debe responder «Demasiados intentos. Espera unos minutos e inténtalo de nuevo.», sin minutos ni cuenta regresiva, y los intentos siguientes reciben el mismo aviso durante unos minutos (no alargan el bloqueo). Esta prueba también gasta el límite por IP del inicio de sesión (5 por minuto y 20 por hora): espera unos minutos antes de volver a entrar con tu usuario.
7. **CSP:** en *Console*, recarga cada pantalla (inicio de sesión, cambio de contraseña y panel). No debe aparecer ningún aviso de `Content Security Policy` ni de recursos bloqueados.
8. **ProxyFix:** el valor ya está verificado (paso 5).
9. **Caché de estáticos:** en *Network*, recarga la página. `bitacora.css` y los `.js` responden **304** con `Cache-Control: no-cache`, y las fuentes salen de la caché sin petición. Después de un despliegue, la primera carga los recibe con **200** y un `ETag` nuevo. Desde la terminal: `curl.exe -sI https://<tu-servicio>.onrender.com/estaticos/css/bitacora.css`, y luego lo mismo con `-H 'If-None-Match: <etag>'`, que responde 304 (ver paso 6).

### 5. ProxyFix

En producción la app usa `ProxyFix(x_for=PROXIES_X_FOR, x_proto=1)` (constante en `aplicacion/configuracion.py`). ProxyFix toma como IP del usuario la entrada número `x_for` de `X-Forwarded-For`, contando desde la derecha, y de esa IP depende el rate limit.

- **Valor verificado:** `PROXIES_X_FOR = 3` (20 de noviembre de 2026). Una petición normal trae 3 entradas: la que agrega Cloudflare con la IP del cliente, la de un nodo de Cloudflare y la del balanceador de Render. La app toma la IP real, que coincide con `CF-Connecting-IP`; con `X-Forwarded-For: 6.6.6.6` llegan 4 entradas y la app sigue tomando la IP real.
- **Si Render cambia su infraestructura, hay que volver a medirlo.** Un valor menor haría que todos los usuarios compartan la IP de un proxy en el rate limit; uno mayor permitiría falsear la IP escribiendo la cabecera.

### 6. Caché de los archivos estáticos

Objetivo: después de cada despliegue el navegador usa el JS, el CSS y el JSON nuevos sin que el usuario fuerce la recarga. Flask sirve los estáticos también bajo Gunicorn, y la política está en `aplicacion/seguridad/cabeceras.py` (`politica_cache_estatico`, en el mismo `after_request` de las cabeceras de seguridad):

| Archivos | `Cache-Control` | Por qué |
|---|---|---|
| `.js`, `.css`, `.json`, `.svg` y cualquier otro | `no-cache` | El navegador guarda el archivo, pero lo revalida en cada carga con `ETag`/`Last-Modified`: responde 304 sin cuerpo si no cambió y 200 con el archivo nuevo si cambió. El sprite `iconos.svg` va aquí porque gana íconos. |
| `.woff2` | `public, max-age=2592000` (30 días) | Las fuentes no cambian. **Si se reemplaza una, se le cambia el nombre** (y el `@font-face` de `bitacora.css`); sin eso, quien ya la tenga la seguiría usando hasta 30 días. |
| Páginas y API | `no-store` | Sin cambios: nada de la sesión queda en caché. |

- **Cómo invalida un despliegue:** el `ETag` de Werkzeug depende de la fecha de modificación y el tamaño del archivo. Render clona el repositorio en cada despliegue, así que todos los `ETag` cambian y la primera carga baja los archivos nuevos. Un reinicio sin despliegue no los cambia. El borde de Render puede debilitar el `ETag` (`W/"…"`) al comprimir; Werkzeug lo compara en forma débil y sigue respondiendo 304.
- **Por qué no se versionan las URL** (`?v=<hash>` con caché inmutable): los módulos JS se importan entre sí con rutas relativas (`import … from "./dom.js"`) que no heredan el `?v=` de la página, y lo mismo pasa con las fuentes que pide el CSS y con el `fetch` de `guia.json`. Versionarlo todo exigiría un paso de build o un import map; la revalidación cuesta solo peticiones condicionales pequeñas.
- `SEND_FILE_MAX_AGE_DEFAULT` queda en `None` (en `aplicacion/__init__.py`) para que `send_file` no ponga `max-age` ni `Expires` propios.
- Pruebas en `pruebas/test_cache_estaticos.py`: cabecera por tipo, 304 con `If-None-Match` (también débil) y con `If-Modified-Since`, 200 con un ETag viejo y la CSP presente en el 304.

### 7. Sesiones activas: colección `sesiones` antes del despliegue

La versión con «Sesiones activas» en Perfil (`flujos.md`, caso 12; `modelo_de_datos.md`, 2.8) agrega la colección `sesiones`, con su validador, el índice `sesiones_usuario` y el índice TTL `sesiones_inicio_ttl` (8 horas). El orden importa:

1. **Antes del merge a `main`**, corre `crear_colecciones` en Atlas con `bitacora_admin` desde una terminal temporal («2. Inicializar la base de producción desde tu PC», pasos 1 a 4 y 6). Debe mostrar `sesiones creada` y los dos índices `creado`. La colección vacía no afecta a la versión que está publicada, que no la usa.
2. **Después**, el merge a `main` y el despliegue en Render.
3. Revisa en Compass (*Indexes* de `sesiones`) que `sesiones_inicio_ttl` tenga **TTL 28800 s**.

*Por qué en ese orden:* si la app nueva escribe primero, MongoDB crea `sesiones` sola en el primer `insert_one` (un inicio de sesión), **sin validador ni TTL**: `bitacora_app` solo tiene `readWrite`, y la app nunca crea colecciones ni índices. Los documentos no expirarían hasta correr `crear_colecciones`, que después corrige la colección con `collMod` y crea los índices. El TTL borra también los documentos que ya existían, y la app no depende de él para validar (también compara la hora de inicio).

**Todos entran de nuevo una vez.** Las cookies emitidas antes del despliegue no traen `sesion_id`, así que cada cuenta normal recibe «Tu sesión expiró» en su siguiente petición y vuelve a entrar. Las cuentas demo no cambian: no registran sesiones. Al revisar el despliegue (paso 4), entra de nuevo con el administrador, abre «Perfil» y comprueba que «Sesiones activas» muestra «Esta sesión».

## Integración continua (GitHub Actions)

El workflow `.github/workflows/pruebas.yml` («Pruebas») corre en cada `push` y `pull_request` a `main` y `desarrollo`, y a mano desde la pestaña *Actions* (*Run workflow*). Si llega un push nuevo a la misma rama, cancela la ejecución anterior. Solo tiene permiso de lectura sobre el repositorio y **no usa ningún secret de GitHub**.

Es independiente de Render: Render despliega `main` aunque el CI esté en rojo, salvo que se active la protección de rama en GitHub y se exija el check «pruebas».

### Job `pruebas`

- `ubuntu-latest`, Python de `.python-version` (3.14, la misma de Render) con la caché de pip basada en `requirements.txt`. Instala `requirements.txt` y corre `python -m pytest` completo.
- MongoDB **8.0** (`mongo:8.0`, la versión de Atlas M0 en producción) como **replica set de un nodo**, porque las transacciones no funcionan en un standalone. No va como contenedor de servicio (`services:`), que no permite cambiar el comando del contenedor y por tanto no admite `--replSet`. Lo levanta el paso «Levantar MongoDB como replica set de un nodo» con el script `.github/scripts/levantar_mongodb.sh` (el mismo en el job `navegador`), solo con `docker` y `mongosh` del contenedor, sin acciones de terceros:
  1. `docker run -d --name mongodb -p 27017:27017 mongo:8.0 --replSet rs0 --bind_ip_all`.
  2. Espera a que responda el `ping` (hasta 60 s).
  3. `rs.initiate` con el miembro `localhost:27017`, que en el runner es el puerto publicado.
  4. Espera a que `db.hello().isWritablePrimary` sea `true` (hasta 60 s) y muestra el estado (`PRIMARY`).
  Si una espera se agota, el paso muestra `docker logs mongodb` y falla.
- Las pruebas de `explain()` buscan las etapas a cualquier profundidad del plan, así que no dependen de la forma exacta que tenga en cada versión.
- Variables escritas en el propio workflow, solo de prueba: `MONGODB_URI=mongodb://localhost:27017/?replicaSet=rs0`, `NOMBRE_BD=bitacora_cafetera_ci`, una `SECRET_KEY` que dice que no es secreta y `ENTORNO=desarrollo`. Sin `ADMIN_PRINCIPAL_CORREO` ni `DEMO_HABILITADA`. No hay `.env`: `load_dotenv` no hace nada y la configuración sale del entorno.
- Las pruebas usan siempre la base `bitacora_cafetera_pruebas` (`pruebas/conftest.py`), que se niega a correr si `NOMBRE_BD` tiene ese mismo nombre; por eso `NOMBRE_BD` es otro.
- **Si cambian las variables obligatorias** (`VARIABLES_OBLIGATORIAS` en `aplicacion/configuracion.py`), hay que agregarlas al `env` del workflow.

### Job `navegador`

- Separado de `pruebas`, con las mismas variables y el mismo MongoDB (el script `.github/scripts/levantar_mongodb.sh`).
- Instala `requirements-dev.txt` (caché de pip sobre los dos archivos de requisitos) y Chromium con `python -m playwright install --with-deps chromium`. Los navegadores se guardan con `actions/cache` en `~/.cache/ms-playwright`, con una clave que cambia con `requirements-dev.txt` (la versión de Playwright fija la de Chromium); con la caché, el paso solo instala las dependencias del sistema.
- Corre `python -m pytest pruebas_e2e --tracing retain-on-failure --screenshot only-on-failure --output test-results`.
- Si algo falla, sube `test-results/` como el artefacto **`resultados-playwright`** (7 días): por prueba fallida, `trace.zip` y la captura final.

### Job `calidad`

- Sin MongoDB: instala `requirements-dev.txt` y corre `python -m ruff check .` y `python -m mypy`, con la configuración de `pyproject.toml` (las versiones están fijas en `requirements-dev.txt`).
- **ruff** solo activa reglas que detectan errores o riesgos, no estilo: `F` (pyflakes), `E9` (sintaxis), `B` (bugs comunes) y `S` (seguridad). No se usa `ruff format`. En `pruebas/` y `pruebas_e2e/` se ignoran `S101` (`assert`), `F811` (fixtures importadas de otro módulo) y `S105`/`S106` (contraseñas de prueba). Cada `# noqa` lleva su motivo.
- **mypy** solo revisa `aplicacion/seguridad` (firmas completas obligatorias, decoradores con `ParamSpec`) y `aplicacion/servicios` (revisa el código de las funciones sin exigir anotaciones). El resto del proyecto queda fuera.
- En local: `python -m ruff check .` y `python -m mypy` desde la raíz. `pyproject.toml` solo configura herramientas: no cambia cómo instala Render (`pip install -r requirements.txt`).

### Job `secretos`

- Descarga el repositorio con todo el historial (`fetch-depth: 0`) y corre **gitleaks** (`gitleaks git --redact`) sobre todos los commits, no solo los nuevos.
- Usa el binario oficial de una versión fija (`GITLEAKS_VERSION`) y comprueba su SHA-256 (`GITLEAKS_SHA256`) antes de ejecutarlo. Para actualizarlo, se cambian las dos variables con los datos del release nuevo. No se usa `gitleaks-action` porque en `push` y `pull_request` solo revisa los commits nuevos.
- No hay lista de permitidos (`.gitleaks.toml`): un hallazgo hace fallar el job.

### Job `compose` (workflow `docker`)

- Es otro workflow, `.github/workflows/docker.yml`. Corre en `push` y `pull_request` a **`main`** y a mano (*Run workflow*), **no en `desarrollo`**. Así solo gasta sus 2 o 3 minutos al integrar, que es cuando importa que el entorno de Docker siga funcionando.
- Pasos:
  1. `docker compose up -d --build --wait --wait-timeout 180 app`.
  2. La prueba de humo: `docker compose exec -T app python -m herramientas.comprobar_docker`.
  3. Si falla, `docker compose logs`.
  4. Siempre, al final, `docker compose down -v`.
- No usa secrets. Las credenciales se generan dentro de la ejecución y se borran con ella; si algo falla, salen en el log, pero solo valen para ese contenedor efímero.

### Cómo leer un fallo

1. En GitHub, pestaña **Actions** → ejecución en rojo → el job que falló (`pruebas`, `navegador`, `calidad` o `secretos`) → el paso marcado con ✗.
2. **Falla «Correr las pruebas»:** al final del log, pytest resume las pruebas fallidas con líneas `FAILED pruebas/test_x.py::test_y - motivo`. Más arriba está el detalle de cada una (el `assert` y los valores). Para reproducirla en local: `python -m pytest pruebas/test_x.py::test_y`.
   - Si pasa en local y falla en el CI, sospechar de algo propio de la máquina: rutas o mayúsculas en nombres de archivo (Linux las distingue), un valor que viene del `.env`, la zona horaria del sistema o la versión de MongoDB.
   - «No se pudo conectar a MongoDB» o «no es replica set»: el contenedor o el replica set no quedaron listos. Revisar el paso «Levantar MongoDB como replica set de un nodo» y volver a correr (*Re-run jobs*).
3. **Falla «Correr las pruebas del navegador» (job `navegador`):** el log muestra `FAILED pruebas_e2e/test_x.py::test_y[chromium]` y el motivo: el localizador que no apareció (con una foto del árbol de accesibilidad) o «El navegador mostró errores», con el mensaje de la consola (JavaScript o CSP). Para verlo paso a paso, en el resumen de la ejecución descarga el artefacto `resultados-playwright`, descomprímelo y abre el `trace.zip` de la prueba con `python -m playwright show-trace trace.zip` (o arrástralo a [trace.playwright.dev](https://trace.playwright.dev), que lo abre en el navegador sin subirlo). El trace tiene cada acción con su captura, la consola y las peticiones. En local: `python -m pytest pruebas_e2e/test_x.py --headed`.
4. **Falla «Levantar MongoDB como replica set de un nodo»:** el log dice qué espera se agotó (ping o PRIMARY) y muestra `docker logs mongodb`. Si fue la descarga de la imagen o un arranque lento, basta con *Re-run jobs*.
5. **Falla «Revisar el código con ruff» o «Revisar los tipos con mypy» (job `calidad`):** el log muestra el archivo, la línea y la regla (ruff además lo anota en la pestaña *Files changed* del pull request). Se reproduce en local con `python -m ruff check .` o `python -m mypy`. Si es un falso positivo, se suprime en esa línea con `# noqa: REGLA - motivo` o `# type: ignore[código]` y su motivo, nunca sin explicación.
6. **Falla «Instalar dependencias»:** una versión de `requirements.txt` (o de `requirements-dev.txt`) no existe o no tiene paquete para Python 3.14.
7. **Falla «Buscar secretos»:** el log muestra, por hallazgo, la regla (`RuleID`), el archivo, la línea y el commit, con el valor oculto (`REDACTED`).
   - **Si es un secreto real:** hay que rotarlo (cambiar la contraseña o la clave en Atlas o en Render). Borrarlo en un commit nuevo no basta, porque sigue en el historial.
   - **Si es un falso positivo:** se decide de forma explícita si se agrega a una lista de permitidos (`.gitleaks.toml`), con el commit o la ruta concretos.
8. **Falla «Instalar gitleaks»:** el hash no coincide o la descarga falló. No se debe quitar la verificación: revisar la versión y el hash en la página del release.
9. **Falla el workflow `docker`:** el paso «Registros de Compose» muestra los logs de los tres servicios.
   - Si `inicializacion` terminó con 1, su log dice el motivo (guardia, conexión o carga).
   - Si `app` no quedó sana, el problema está en el arranque de Gunicorn o en `/salud`.
   - Si falla la prueba de humo, el log dice qué paso falló y con qué código.

   Para reproducirlo en local, sigue los comandos de [Docker Compose (local)](#docker-compose-local).

## Problemas conocidos

### 500 al iniciar sesión con `ServerSelectionTimeoutError`

- **Síntoma:** iniciar sesión en producción responde 500. En los *Logs* de Render aparece `pymongo.errors.ServerSelectionTimeoutError` con «No replica set members found yet», los tres servidores del clúster en `Unknown` y `Timeout: 5.0s`. Mientras tanto, Compass sí se conecta al mismo clúster.
- **Causa probable:** después de un mantenimiento de Atlas M0, el proceso de Gunicorn se queda con una topología vieja del clúster y no vuelve a encontrar los servidores. No es un problema de red ni de credenciales: Compass conecta y Network Access sigue con `0.0.0.0/0`.
- **Solución manual:** en Render, **Manual Deploy → Restart service**. El proceso arranca con un cliente de MongoDB nuevo y vuelve a descubrir el clúster.
- **Prevención:** `/salud` hace un ping a MongoDB y responde **503** si la base no contesta en 2 segundos. Antes respondía 200 aunque la base no estuviera disponible, así que Render no detectaba nada. Ahora el health check falla y Render ve el servicio en mal estado. El cuerpo del 503 es genérico; el detalle (hosts, mensaje de la excepción) queda solo en *Logs*.
- **Sobre Network Access:** `0.0.0.0/0` es una decisión consciente, no la causa de este problema. Render gratuito no tiene una IP de salida fija (paso 1.3). La protección está en el usuario `bitacora_app`, con privilegios mínimos, y en su contraseña larga y aleatoria, además del TLS de `mongodb+srv://`.

### 503 `sin_transacciones` al activar o desactivar un productor o un usuario

- **Síntoma:** activar o desactivar un productor o un usuario responde 503 con «No se pudo completar la acción en este momento. Inténtalo más tarde.» y el código `sin_transacciones`. En el registro del servidor aparece «MongoDB no admite transacciones: debe correr como replica set». El resto de la app funciona.
- **Causa:** el MongoDB es standalone (código de error 20 de MongoDB, «Transaction numbers are only allowed on a replica set member or mongos»). Pasa en local si falta la configuración de replica set, nunca en Atlas.
- **Solución:** configurar el replica set de un nodo ([«MongoDB como replica set de un nodo»](#mongodb-como-replica-set-de-un-nodo)). No se revisa al arrancar ni en `/salud`: un problema de configuración que solo afecta a esas dos operaciones no debe dejar fuera de servicio la app entera ni hacer que Render la reinicie en bucle.
- **Variante:** si la URI lleva `?replicaSet=rs0` pero el servidor es standalone, falla **todo** con `ServerSelectionTimeoutError` (el cliente no encuentra un miembro de `rs0`) y `/salud` responde 503. La solución es la misma.
