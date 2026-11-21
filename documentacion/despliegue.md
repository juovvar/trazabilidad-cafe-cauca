# Despliegue

## Entorno local

### Requisitos

- Python 3.14, la misma versión que fija `.python-version` para Render.
- MongoDB Community encendido en `localhost:27017` (como servicio de Windows o con `mongod`).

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

Copia `.env.ejemplo` a `.env` y ajusta los valores. Para desarrollo local, `MONGODB_URI=mongodb://localhost:27017` y `NOMBRE_BD=bitacora_cafetera_dev`. El archivo `.env` nunca se sube al repositorio.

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

Las pruebas de base de datos usan la base `bitacora_cafetera_pruebas`. Se crea al iniciar y se borra al terminar, así que no tocan los datos de `NOMBRE_BD`. Necesitan el servidor de MongoDB encendido.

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

3. En **Environment Variables**, agrega las cuatro:

   | Variable | Valor |
   |---|---|
   | `MONGODB_URI` | La cadena de **`bitacora_app`** (no la de `bitacora_admin`) |
   | `NOMBRE_BD` | `bitacora_cafetera` |
   | `SECRET_KEY` | Una nueva, generada solo para producción (ver abajo) |
   | `ENTORNO` | `produccion` |

   Para generar la `SECRET_KEY`:

   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Da 64 caracteres; la app exige al menos 32 en producción. Pégala directamente en Render. No la guardes en el repositorio, y no reutilices la de tu `.env`: si alguien la conoce, puede firmar cookies de sesión válidas.

   Si falta alguna variable, la app no arranca y el registro (*Logs*) dice cuál, sin mostrar valores.

4. En **Advanced → Health Check Path**, escribe `/salud`.
   - Render la consulta para saber si el servicio está vivo, y no da por terminado un despliegue hasta que responda 200.
   - La ruta no consulta la base, no usa sesión y está exenta del rate limit. Así, una caída de Atlas no se confunde con una caída del servidor.

5. **Create Web Service.** El primer despliegue tarda unos minutos; en *Logs* debe verse el arranque de Gunicorn.

> **Plan gratuito:** el servicio se apaga tras unos 15 minutos sin visitas, y la primera petición después tarda cerca de un minuto en despertarlo. Al despertar, los contadores del rate limit empiezan en cero.

### 4. Qué revisar después de desplegar

Abre `https://<tu-servicio>.onrender.com` con las herramientas de desarrollador del navegador (F12).

1. **HTTPS:** la página carga con candado. Si entras por `http://`, Render redirige a `https://`.
2. **Cabeceras:** en *Network*, selecciona el documento de la página y revisa *Response Headers*. También puedes hacerlo desde la terminal con `curl.exe -sI https://<tu-servicio>.onrender.com/salud`. Deben estar:
   - `Content-Security-Policy`, que termina en `upgrade-insecure-requests`.
   - `Strict-Transport-Security: max-age=31536000; includeSubDomains`.
   - `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy` y `Cache-Control: no-store`.
3. **`/salud`:** responde `{"estado": "ok"}`. En el panel de Render, el servicio aparece como *Live*.
4. **Inicio de sesión:** entra con el administrador creado en el paso 2 y llega al panel. Prueba también cerrar sesión y el cambio de contraseña.
5. **Cookie:** en *Application → Cookies*, la cookie `session` tiene marcadas **HttpOnly** y **Secure**, y `SameSite` es **Lax**.
6. **Bloqueo:** con un correo inventado, falla el ingreso 5 veces seguidas. El siguiente intento debe responder «Demasiados intentos» y el formulario queda bloqueado unos minutos. Esta prueba también gasta el límite por IP del inicio de sesión (5 por minuto y 20 por hora): espera unos minutos antes de volver a entrar con tu usuario.
7. **CSP:** en *Console*, recarga cada pantalla (inicio de sesión, cambio de contraseña y panel). No debe aparecer ningún aviso de `Content Security Policy` ni de recursos bloqueados.
8. **ProxyFix:** sigue el paso 5.

### 5. Verificar ProxyFix (temporal)

En producción la app usa `ProxyFix(x_for=PROXIES_X_FOR, x_proto=1)` (la constante está en `aplicacion/configuracion.py`). `x_for` es la cantidad de proxies **de confianza** que agregan una entrada a `X-Forwarded-For`. ProxyFix toma como IP del usuario la entrada número `x_for` contando desde la derecha. De esa IP depende el rate limit:

- **Si `x_for` es menor que el número real de proxies:** la app toma la IP de un proxy, y todos los usuarios comparten el mismo límite.
- **Si `x_for` es mayor:** la app toma una entrada que el propio usuario puede escribir en la cabecera. Así podría falsear su IP y saltarse el límite.

**Qué dice Render (consultado en noviembre de 2026):**

- Todo el tráfico pasa por **Cloudflare** y luego por el **balanceador de Render** antes de llegar a la app. Fuentes: [How Render handles DDoS attacks](https://render.com/articles/how-render-handles-ddos-attacks) y [Host PocketBase on Render](https://render.com/articles/host-pocketbase-on-render).
- Cloudflare **agrega** su entrada a `X-Forwarded-For` en vez de reemplazar la cabecera. Por eso la entrada de más a la izquierda la controla el cliente.
- Ningún documento oficial dice **cuántas** entradas agregan en total. Por eso el valor se verifica con el diagnóstico. El 20 de noviembre de 2026 dio 3 entradas en una petición normal, y `PROXIES_X_FOR` pasó de 1 a 3. Falta confirmarlo en producción (5.2 y 5.3).

#### 5.1 Activar el diagnóstico

1. En Render, **Environment → Add Environment Variable**: `DIAGNOSTICO_PROXY` = `1`. Guardar vuelve a desplegar el servicio.
2. Inicia sesión como administrador y abre `https://<tu-servicio>.onrender.com/api/diagnostico/proxy`.
   - Si la variable no vale `1`, la ruta no existe (404).
   - Sin sesión responde 401, y a un productor o un catador, 403.

La respuesta tiene esta forma:

```json
{
  "x_for_configurado": 1,
  "entradas_x_forwarded_for": 2,
  "x_forwarded_for": ["<tu IP>", "<IP de Cloudflare>"],
  "ip_que_toma_la_app": "...",
  "coincide_con_cf_connecting_ip": true
}
```

#### 5.2 Interpretar el resultado

En una petición normal desde el navegador, sin cabeceras inventadas, **`entradas_x_forwarded_for` es el número de proxies que agregan entrada**, y ese es el valor correcto de `x_for`.

- **Si da 1, `ip_que_toma_la_app` es tu IP pública** (compárala con la que muestra un buscador al escribir «cuál es mi IP») y `coincide_con_cf_connecting_ip` es `true`: el valor actual es correcto.
- **Si da 2 o más**, y `ip_que_toma_la_app` no es tu IP (será la de un nodo de Cloudflare): cambia `PROXIES_X_FOR` en `aplicacion/configuracion.py` por ese número y vuelve a desplegar. Repite hasta que `ip_que_toma_la_app` sea tu IP y `coincide_con_cf_connecting_ip` sea `true`.

#### 5.3 Prueba de falsificación

Comprueba que un usuario no puede elegir su IP enviando la cabecera él mismo.

1. En *Application → Cookies*, copia el valor de la cookie `session`.
2. En PowerShell:

   ```powershell
   curl.exe -s -H "Cookie: session=<valor>" -H "X-Forwarded-For: 6.6.6.6" https://<tu-servicio>.onrender.com/api/diagnostico/proxy
   ```

`x_forwarded_for` debe empezar por `6.6.6.6` (con una entrada más que antes), pero `ip_que_toma_la_app` debe seguir siendo **tu IP**, no `6.6.6.6`. Al terminar, **cierra sesión** en el navegador: eso incrementa `version_sesion` e invalida la cookie copiada.

#### 5.4 Quitar el diagnóstico

Cuando `x_for` esté verificado:

1. En Render, borra la variable `DIAGNOSTICO_PROXY`.
2. En el código, borra:
   - `aplicacion/rutas/diagnostico.py`.
   - Su registro en `aplicacion/rutas/__init__.py`.
   - La clave `DIAGNOSTICO_PROXY` en `aplicacion/configuracion.py`.
   - Las pruebas de la sección «Diagnóstico de ProxyFix» en `pruebas/test_salud.py`.
   - Las líneas de `DIAGNOSTICO_PROXY` en `.env.ejemplo`.
3. En este documento, reemplaza el paso 5 por una nota con el valor verificado de `PROXIES_X_FOR` y la fecha. Actualiza también el comentario de la constante en `configuracion.py`.
