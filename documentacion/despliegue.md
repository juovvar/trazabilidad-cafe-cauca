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

### 5. Correr las pruebas

```bash
python -m pytest
```

Las pruebas de base de datos usan la base `bitacora_cafetera_pruebas`. Se crea al iniciar y se borra al terminar, así que no tocan los datos de `NOMBRE_BD`. Necesitan el servidor de MongoDB encendido.
