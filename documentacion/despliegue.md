# Despliegue

## Entorno local

### Requisitos

- Python 3.12 o superior.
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

Notas para el despliegue (se completan en el paso 6):

- **Comando de inicio:** `gunicorn wsgi:app --workers 1 --threads 4`. Debe ser **un solo proceso**: los contadores del rate limit y del bloqueo por correo viven en la memoria del proceso. Con varios, cada uno llevaría su propia cuenta y los límites se multiplicarían. Los contadores se reinician con cada despliegue o reinicio, lo cual es aceptable para este proyecto.
- **Variables de entorno:** `MONGODB_URI`, `NOMBRE_BD`, `SECRET_KEY` (al menos 32 caracteres, por ejemplo `python -c "import secrets; print(secrets.token_hex(32))"`) y `ENTORNO=produccion`. Si falta alguna, la app no arranca y el registro dice cuál, sin mostrar valores.
- **ProxyFix y la IP real:** en producción la app usa `ProxyFix(x_for=1, x_proto=1)`, es decir, confía en **un** proxy delante. Al desplegar hay que verificar cuántos proxies hay de verdad entre el usuario y la app (por ejemplo, registrando temporalmente cuántas IP trae `X-Forwarded-For` en una petición de prueba) y ajustar `x_for` en `aplicacion/__init__.py`. El rate limit por IP depende de eso: con un valor bajo, todos compartirían la IP del proxy; con uno alto, un usuario podría falsear su IP.
