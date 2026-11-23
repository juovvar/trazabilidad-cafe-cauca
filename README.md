# Bitácora Cafetera

Sistema web de trazabilidad de café para pequeños productores del Cauca (Colombia), construido con Flask y MongoDB.

**Aplicación publicada:** https://bitacora-cafetera.onrender.com

Credenciales de demostración disponibles a solicitud.

> La aplicación corre en el plan gratuito de Render: el servicio se apaga tras unos 15 minutos sin visitas, y la primera petición después puede tardar cerca de un minuto en despertarlo.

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

### Roles

| Rol | Qué hace |
|---|---|
| **Administrador** (cooperativa) | Gestiona productores y usuarios, consulta todas las fincas, lotes y catas con filtros, y ve los reportes. No registra lotes ni etapas. |
| **Productor** | Registra y edita sus fincas, registra sus lotes y sus etapas, y ve los reportes de su producción. Solo ve lo suyo. |
| **Catador** | Ve los lotes listos para cata y registra la cata a ciegas. |

No hay registro abierto: el administrador crea los usuarios con una contraseña temporal que el sistema genera, y cada usuario debe cambiarla en su primer ingreso.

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

Los pipelines están exportados en [`base_de_datos/consultas/`](base_de_datos/consultas/) para correrlos en Compass o en mongosh. Se generan con las mismas funciones que usa la aplicación, y una prueba falla si dejan de coincidir. En mongosh, abierto desde la raíz del repositorio:

```js
use bitacora_cafetera_dev
load("base_de_datos/consultas/puntaje_por_municipio.js")
```

Los índices también están en [`base_de_datos/indices/crear_indices.js`](base_de_datos/indices/crear_indices.js), y los validadores en [`base_de_datos/validadores/`](base_de_datos/validadores/).

## Seguridad

- **CSP estricta**, sin scripts ni estilos en línea, y cabeceras de seguridad en todas las respuestas (HSTS, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP).
- **Token CSRF** en todo `POST`, `PUT`, `PATCH` y `DELETE`.
- **Sesiones** de 8 horas en cookies `HttpOnly`, `Secure` y `SameSite=Lax`, que se invalidan al cerrar sesión, cambiar la contraseña o desactivar la cuenta.
- **Contraseñas** con `generate_password_hash` (scrypt); el hash nunca sale al frontend. Bloqueo temporal tras 5 fallos seguidos con el mismo correo.
- **Roles y propiedad:** cada ruta declara sus roles con un decorador, y toda consulta del productor lleva su `productor_id`. Un recurso ajeno responde igual que uno inexistente (404).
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
| Pruebas | pytest |

Las fuentes (Atkinson Hyperlegible e IBM Plex Mono, licencia OFL) y los íconos (sprite SVG propio) se sirven desde la propia aplicación, sin CDN.

## Cómo correrlo localmente

### Requisitos

- **Python 3.14**, la versión que fija `.python-version`.
- **MongoDB Community** encendido en `localhost:27017`. El proyecto se probó con MongoDB 7.0.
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
   | `MONGODB_URI` | La cadena de conexión de MongoDB. En local, `mongodb://localhost:27017`. |
   | `NOMBRE_BD` | El nombre de la base. En local, `bitacora_cafetera_dev` (los datos de demostración solo se cargan en bases que terminan en `_dev`). |
   | `SECRET_KEY` | Un valor largo y aleatorio. Puedes generarlo con `python -c "import secrets; print(secrets.token_hex(32))"`. En producción la app exige al menos 32 caracteres. |
   | `ENTORNO` | `desarrollo` en local (`produccion` en el servidor). |

   El archivo `.env` está en `.gitignore` y nunca se sube al repositorio.

5. Enciende MongoDB (como servicio de Windows o con `mongod`).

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
   - Solo corre en bases cuyo nombre termina en `_dev`. Si ya hay datos de demostración, se detiene; con `--reiniciar` borra solo la demostración y la vuelve a cargar.
   - Las fechas son relativas al día de la carga, así que con el rango por defecto de «Reportes» las cifras son siempre las mismas (ver la tabla de abajo).

9. Arranca la aplicación:

   ```powershell
   flask --app wsgi run --debug
   ```

   Queda en **http://127.0.0.1:5000**. Gunicorn no funciona en Windows, así que en local se usa el servidor de Flask.

### macOS y Linux

Los pasos son los mismos, con dos cambios: el entorno se activa con `source .venv/bin/activate` y la configuración se copia con `cp .env.ejemplo .env`. Según la instalación, puede que Python se llame `python3`.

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

- Son **1002 pruebas** (contadas con `pytest --collect-only -q`) y tardan unos minutos.
- Necesitan MongoDB encendido y el `.env` con `MONGODB_URI`.
- Usan una base aparte, `bitacora_cafetera_pruebas`, que se crea al iniciar y se borra al terminar. No tocan la base de `NOMBRE_BD`.
- Cubren los validadores e índices, la seguridad (cabeceras, CSRF, permisos, validación), cada flujo de la API, las cifras exactas de los reportes y de la demostración, los planes de `explain()` y que las consultas exportadas estén al día.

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
├── documentacion/         Propuesta, modelo de datos, flujos y despliegue
├── disenos/               Maquetas, capturas de las 52 pantallas e identidad visual
├── wsgi.py                Punto de entrada (Flask en local, Gunicorn en Render)
└── requirements.txt       Dependencias con versiones fijas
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
