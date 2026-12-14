# Bitácora Cafetera

[![Pruebas](https://github.com/juovvar/trazabilidad-cafe-cauca/actions/workflows/pruebas.yml/badge.svg)](https://github.com/juovvar/trazabilidad-cafe-cauca/actions/workflows/pruebas.yml)
[![Docker](https://github.com/juovvar/trazabilidad-cafe-cauca/actions/workflows/docker.yml/badge.svg)](https://github.com/juovvar/trazabilidad-cafe-cauca/actions/workflows/docker.yml)
[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)

Sistema web de trazabilidad de café especial para pequeños productores del Cauca (Colombia): la historia de cada lote, de la finca a la venta, en un solo lugar.

> **English summary.** Traceability system for specialty coffee from smallholder farmers in Cauca, Colombia. Each lot's history (origin, processing, drying, blind cupping score and sale) is recorded step by step, so producers and buyers can trust the process behind the price. Built with Flask and MongoDB (replica set, multi-document transactions, `$jsonSchema` validators), strict CSP, 1,400+ pytest tests, Playwright end-to-end tests and CI on GitHub Actions. **[Live demo](https://bitacora-cafetera.onrender.com)** · Run it locally with `docker compose up`. The rest of this README is in Spanish.

---

## Probar la demo

Entra a **https://bitacora-cafetera.onrender.com** y, debajo del formulario de inicio de sesión, pulsa uno de los dos botones. No hace falta correo ni contraseña.

| Botón | Entras como | Qué puedes hacer |
|---|---|---|
| **Probar como productor** | Rosa Elvira Chicangana, de Inzá (2 fincas y 7 lotes) | Registrar fincas y lotes, registrar el beneficio, el secado y la venta, y ver los reportes de su producción |
| **Probar como catador** | Claudia Patricia Muñoz (5 lotes esperan cata) | Catar a ciegas, sin ver productor ni finca, y consultar sus catas |

> **Primera carga lenta:** la aplicación corre en el plan gratuito de Render. El servicio se apaga tras unos 15 minutos sin visitas, y la primera petición puede tardar alrededor de un minuto en despertarlo.

Un recorrido corto:

- **Un lote completo:** como productor, abre `CAU-2026-0011` (honey rojo, 89,50 puntos) y mira su línea de trazabilidad con las cuatro etapas, la cata y la venta.
- **Completar una etapa:** `CAU-2026-0027` está en secado. Con «Registrar etapa» complétalo (humedad final entre 10 % y 12 %) y quedará listo para cata.
- **Registrar una venta:** `CAU-2026-0023` ya está catado y espera su venta. El total lo calcula el servidor.
- **Los dos roles cruzados:** cata `CAU-2026-0025` como Claudia, vuelve a entrar como Rosa y ese mismo lote ya admite la venta.

Qué tener en cuenta:

- **Los datos se restablecen cada hora** (y antes, si no quedan lotes por catar). Las cuentas se comparten entre visitantes, así que otra persona puede haber avanzado un lote.
- **Topes de la demo:** 4 fincas y 15 lotes por cuenta, y observaciones de cata de hasta 200 caracteres. No se puede cambiar la contraseña.
- **Guía de uso:** al entrar se abre una bienvenida con el recorrido del rol; el botón «Guía» la vuelve a mostrar y activa una pista en cada pantalla.
- **La vista del administrador no es pública**, para que nadie pueda desactivar cuentas ni restablecer contraseñas de los demás visitantes. Se ve en las [capturas](#capturas) o completa con [Docker](#probar-con-docker).

## Capturas

<table>
  <tr>
    <td width="50%">
      <img src="documentacion/capturas/01-inicio-sesion-demo.png" width="100%" alt="Pantalla de inicio de sesión con los campos de correo y contraseña y, debajo, los botones «Probar como productor» y «Probar como catador» con el aviso de que los datos se restablecen cada hora">
      <br><sub><b>Inicio de sesión</b> con la entrada a la demo en un clic.</sub>
    </td>
    <td width="50%">
      <img src="documentacion/capturas/02-panel-productor.png" width="100%" alt="Panel de la productora Rosa: franja «Modo demostración», lotes catados y kilos vendidos en el mes, aviso de un lote que espera cata y la lista de sus últimos lotes con código, finca, proceso y etapa">
      <br><sub><b>Panel del productor:</b> su producción del mes y sus últimos lotes.</sub>
    </td>
  </tr>
  <tr>
    <td>
      <img src="documentacion/capturas/03-registrar-lote.png" width="100%" alt="Asistente «Registrar lote» en el paso 3 de 4, Cosecha: fechas de inicio y fin, kilos de cereza recolectada y porcentaje de cereza madura">
      <br><sub><b>Registrar lote:</b> asistente de cuatro pasos; aquí, la cosecha.</sub>
    </td>
    <td>
      <img src="documentacion/capturas/04-detalle-lote.png" width="100%" alt="Detalle del lote CAU-2026-0011, honey rojo de la finca Alto de los Andes en Inzá: cabecera con productor, variedad, altura y pergamino seco, línea de trazabilidad con cosecha, beneficio, secado y venta completados, y la cata con 89,50 puntos, clasificación Excelente y notas de panela, cítrico y chocolate">
      <br><sub><b>Detalle de un lote vendido:</b> la línea de trazabilidad completa y la cata.</sub>
    </td>
  </tr>
  <tr>
    <td>
      <img src="documentacion/capturas/05-cata-ciega.png" width="100%" alt="Formulario «Registrar cata» del lote CAU-2026-0025: puntaje 86,50 clasificado como Excelente, notas de sabor panela y chocolate, observaciones y una tarjeta «Cata a ciegas» con proceso, variedad, humedad y muestra, sin productor ni finca">
      <br><sub><b>Cata a ciegas:</b> el catador ve el proceso y la variedad, nunca el origen.</sub>
    </td>
    <td>
      <img src="documentacion/capturas/06-reportes.png" width="100%" alt="Reportes del administrador entre el 1 de junio y el 20 de noviembre de 2026: puntaje promedio por municipio, con Inzá en 87,55, y kilos vendidos por mes">
      <br><sub><b>Reportes del administrador:</b> cada tabla es un pipeline de agregación.</sub>
    </td>
  </tr>
  <tr>
    <td>
      <img src="documentacion/capturas/07-usuarios.png" width="100%" alt="Lista de usuarios del administrador con nombre y correo, rol, estado y último ingreso; las cuentas de demostración muestran «Demostración: no se modifica aquí» en lugar de las acciones">
      <br><sub><b>Usuarios:</b> las cuentas de demostración están protegidas.</sub>
    </td>
    <td>
      <img src="documentacion/capturas/08-guia.png" width="100%" alt="Diálogo «Guía del productor» sobre el panel, con los seis pasos del recorrido y enlaces a cada pantalla, y los botones «Cerrar» y «Ver pistas en cada pantalla»">
      <br><sub><b>Guía de uso</b> por rol, con una pista en cada pantalla.</sub>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="documentacion/capturas/09-vista-celular.png" width="260" alt="Pantalla «Mis fincas» en un celular: la finca Alto de los Andes con vereda, municipio, altura, hectáreas y variedades, el botón «Registrar finca» y una barra inferior con Mis lotes, Registrar etapa, Buscar y Perfil">
      <br><sub><b>En el celular:</b> el menú se recoge y aparece una barra inferior con las acciones del rol.</sub>
    </td>
  </tr>
</table>

Las capturas se generan con Playwright, con los datos de demostración y una fecha fija (ver [Pruebas y calidad](#pruebas-y-calidad)).

## Probar con Docker

La aplicación completa en tu equipo con un solo comando: MongoDB, los datos de demostración, los botones demo y **un administrador**, que en la versión publicada no es público. Solo hace falta Docker Desktop (Windows o macOS) o Docker Engine con Compose v2 (Linux).

```powershell
git clone https://github.com/juovvar/trazabilidad-cafe-cauca.git
cd trazabilidad-cafe-cauca
docker compose up --build
```

- Abre **http://localhost:8000** cuando Gunicorn diga `Listening at: http://0.0.0.0:8000`. La primera construcción tarda unos minutos.
- **Credenciales:** se generan al azar la primera vez y aparecen en el registro del servicio `inicializacion` (`docker compose logs inicializacion`). El administrador es `admin@bitacora.test`.
- **Compass (opcional):** `mongodb://localhost:27018/?directConnection=true`.
- **Parar:** `Ctrl+C` o `docker compose down` (los datos se conservan). **Desde cero:** `docker compose down -v` borra la base y las credenciales.

Es solo para uso local: los puertos se abren en `127.0.0.1` y la app corre sin HTTPS. Detalles en [`despliegue.md`](documentacion/despliegue.md#docker-compose-local).

## Qué hace

| Rol | Qué hace |
|---|---|
| **Administrador** (cooperativa) | Gestiona productores y usuarios, consulta todas las fincas, lotes y catas con filtros, y ve los reportes. No registra lotes ni etapas. |
| **Productor** | Registra sus fincas, sus lotes y sus etapas, y ve los reportes de su producción. Solo ve lo suyo. |
| **Catador** | Ve los lotes listos para cata y registra la cata a ciegas. |

El recorrido de un lote:

```
finca → lote (cosecha) → beneficio → secado → cata a ciegas → venta
```

- **Lote:** el productor lo registra en una de sus fincas, con la cosecha. El proceso (lavado, honey o natural) se elige ahí y no cambia después. Cada lote recibe un código `CAU-AAAA-NNNN`.
- **Beneficio:** pide datos distintos según el proceso (horas de fermentación en el lavado, % de mucílago en el honey, días de secado en cereza en el natural).
- **Secado:** al completarlo, con la humedad final entre 10 % y 12 %, el lote queda listo para cata.
- **Cata a ciegas:** el catador registra el puntaje SCA, las notas de sabor y las observaciones sin ver el productor ni la finca. La clasificación la calcula el servidor.
- **Venta:** con la cata hecha, el productor registra el comprador, los kilos y el precio. El total lo calcula el servidor.

No hay registro abierto: el administrador crea los usuarios con una contraseña temporal que cada uno cambia en su primer ingreso. En «Perfil», cada cuenta corrige su nombre y ve sus sesiones activas (navegador, inicio y última actividad), y puede cerrar una o todas las demás. La problemática completa, con sus fuentes, está en [`propuesta.md`](documentacion/propuesta.md).

## Stack y decisiones técnicas

| Capa | Tecnología |
|---|---|
| Base de datos | MongoDB Atlas (cluster gratuito), MongoDB 8.0 |
| Backend | Python 3.14, Flask y PyMongo (driver oficial, sin ODM) |
| Frontend | HTML, CSS y JavaScript sin frameworks ni CDN, servidos por Flask desde el mismo dominio |
| Producción | Gunicorn en Render (plan gratuito) |
| Calidad | pytest, Playwright, ruff, mypy y GitHub Actions |

### MongoDB

- **Un documento por lote** con sus etapas como subdocumentos con nombre: el lote completo se lee de una vez y cada paso se actualiza de forma atómica.
- **Validadores `$jsonSchema`** en todas las colecciones, como segunda defensa. El de `lotes` tiene un `oneOf` con una rama por proceso: un lote lavado con un campo de honey no se guarda, aunque el backend fallara.
- **Condiciones en el filtro:** cada paso del lote es un `update_one` cuyo filtro lleva todas las reglas (dueño, estado, etapa anterior, fechas). Si no coincide, no se escribe nada.
- **Replica set y transacciones:** desactivar un productor y su usuario es todo o nada. MongoDB corre como replica set también en local y en el CI.
- **Índices pensados por consulta**, y pruebas que comprueban con `explain()` que cada reporte usa el índice esperado.
- **Agregaciones** para los reportes y un solo `$facet` para el panel. Los pipelines están exportados en [`base_de_datos/consultas/`](base_de_datos/consultas/) para correrlos en Compass o mongosh.

Detalle en [`modelo_de_datos.md`](documentacion/modelo_de_datos.md): [transacciones](documentacion/modelo_de_datos.md#55-transacciones), [validadores](documentacion/modelo_de_datos.md#6-validadores-jsonschema), [índices](documentacion/modelo_de_datos.md#7-índices) y [reportes](documentacion/modelo_de_datos.md#8-reportes-preguntas-de-negocio-y-pipelines).

### Seguridad

- **CSP estricta**, sin scripts, estilos ni eventos en línea, y los datos siempre con `textContent`, nunca con `innerHTML`.
- **Token CSRF** en toda escritura y **validación por lista blanca** en cada ruta, con tipos forzados y rechazo de claves con `$` o `.` (inyección NoSQL).
- **Límites de intentos:** bloqueo temporal tras 5 fallos con el mismo correo y rate limit por IP con `flask-limiter`.
- **Sesiones** de 8 horas en cookies `HttpOnly`, `Secure` y `SameSite=Lax`. Cada una queda registrada en la colección `sesiones` (con índice TTL, sin IP ni User-Agent), así que se puede cerrar una sola desde «Perfil»; cambiar la contraseña o desactivar la cuenta las cierra todas.
- **Roles y propiedad:** cada ruta declara sus roles, y un recurso ajeno responde igual que uno inexistente (404).
- **Cuentas demo protegidas:** solo escriben en una lista blanca de rutas por rol (una prueba recorre todas las rutas), y el administrador no puede modificarlas.

Criterios completos en [`propuesta.md`, sección 4](documentacion/propuesta.md#4-criterios-de-seguridad), y las cuentas demo en [`flujos.md`, sección 10](documentacion/flujos.md#10-cuentas-de-demostración).

### Límites conocidos

- **Una sola venta por lote**, a un solo comprador.
- **El catador ve el código del lote** para identificar la muestra, pero nunca el productor ni la finca.
- **Un solo proceso de Gunicorn:** el rate limit y el bloqueo por correo viven en memoria.
- **Atlas M0:** tras un mantenimiento del cluster, `/salud` responde 503 y el servicio se reinicia a mano ([problemas conocidos](documentacion/despliegue.md#problemas-conocidos)).
- **La cata y las cédulas con historial no se corrigen desde la app,** sino en Compass con un usuario administrativo.

### Documentación

- [Propuesta](documentacion/propuesta.md): problemática, solución, stack y criterios de seguridad.
- [Modelo de datos](documentacion/modelo_de_datos.md): colecciones, embebido frente a referencia, validadores, índices, reglas y pipelines.
- [Flujos](documentacion/flujos.md): flujo normal, alternativo y excepcional de cada caso de uso.
- [Despliegue](documentacion/despliegue.md): entorno local, Docker, Atlas, Render, CI y problemas conocidos.

## Cómo correrlo localmente

Requisitos: **Python 3.14** y **MongoDB 8.0** en `localhost:27017` configurado como **replica set de un nodo** (las transacciones lo necesitan; [cómo configurarlo](documentacion/despliegue.md#mongodb-como-replica-set-de-un-nodo)).

```powershell
git clone https://github.com/juovvar/trazabilidad-cafe-cauca.git
cd trazabilidad-cafe-cauca
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.ejemplo .env                     # y ajusta las variables
python -m herramientas.crear_colecciones        # validadores e índices
python -m herramientas.crear_administrador      # primer administrador
python -m herramientas.cargar_demostracion      # opcional: datos de demostración
flask --app wsgi run --debug                    # http://127.0.0.1:5000
```

En macOS y Linux, el entorno se activa con `source .venv/bin/activate` y la configuración se copia con `cp`. Las variables, las opciones de la demo y sus cifras esperadas están en [`despliegue.md`](documentacion/despliegue.md#entorno-local).

## Pruebas y calidad

```powershell
pip install -r requirements-dev.txt
python -m pytest                                # más de 1400 pruebas
python -m playwright install chromium           # una sola vez
python -m pytest pruebas_e2e                    # pruebas del navegador
python -m ruff check .                          # lint (errores y seguridad)
python -m mypy                                  # tipos
python -m pytest pruebas_e2e/capturas_readme.py # regenera las capturas
python -m herramientas.comprobar_capturas       # comprueba que sean deterministas
```

- Las pruebas usan una base aparte, `bitacora_cafetera_pruebas`, y se niegan a correr contra algo que no sea un MongoDB local.
- Las pruebas del navegador fallan si la consola muestra un error de JavaScript o una violación de la CSP.

Lo que corre el CI en GitHub Actions:

| Job | Cuándo | Qué hace |
|---|---|---|
| `pruebas` | Cada push y PR a `main` y `desarrollo` | pytest contra MongoDB 8.0 como replica set de un nodo |
| `navegador` | Igual | Playwright en Chromium; sube el trace si algo falla |
| `calidad` | Igual | ruff y mypy |
| `secretos` | Igual | gitleaks sobre todo el historial |
| `compose` | Push y PR a `main` | Levanta Docker Compose y hace una prueba de humo |

Detalles y cómo leer un fallo en [`despliegue.md`](documentacion/despliegue.md#integración-continua-github-actions).

## Cómo se construyó

### Por qué este problema

Nació como proyecto de la materia Administración de Bases de Datos, donde había que resolver un problema real con una base de datos no relacional. Elegí el café especial del Cauca porque su precio no depende solo del peso: depende del origen, del proceso y de la calificación del catador, es decir, de la historia de cada lote. Hoy esa historia se lleva en cuadernos y hojas de Excel, donde la información se pierde o se contradice. Bitácora Cafetera la centraliza, para que el productor y el comprador tengan certeza del proceso y una justificación del precio.

### Cómo trabajé con la IA

No fue vibecoding. El código lo escribió Claude Code, pero ningún cambio entró sin pasar por mí. Para cada paso yo definía qué hacer y Claude Code proponía un plan en Plan Mode. Ese plan lo revisaba con una segunda IA en paralelo, para tener otra mirada y decidir mejor. Pedía ajustes, comprobaba que llegaran al plan y solo entonces lo aprobaba. Después venían las pruebas, la revisión en el navegador y el commit, que siempre hago yo: Claude Code tiene prohibido usar Git, tanto en sus instrucciones (`CLAUDE.md`) como en sus permisos (`.claude/settings.json`). No escribí el código a mano, pero mi experiencia previa programando sin IA es lo que me dio criterio para revisar cada plan y decidir.

### Qué aprendí

Aprendí a trabajar con dos ramas: `desarrollo` para el trabajo diario y `main` para producción, que es la que despliega Render. Empecé haciendo los commits con GitHub Desktop, pero me quedaba corto, así que aprendí a usar Git desde la terminal (Git Bash); fue de las mejores decisiones del proyecto. También aprendí a escribir workflows de GitHub Actions: en cada push corren las pruebas, las del navegador, el lint y los tipos, y un escaneo de secretos, y al integrar a `main` se comprueba que la app levanta con Docker. Así nada llega a producción sin pasar por esos controles. Y del lado de la base de datos, para usar transacciones convertí mi MongoDB local en un replica set de un nodo, y de paso lo migré de la 7.0 a la 8.0 con respaldo y restauración (`mongodump` y `mongorestore`), para tener la misma versión en mi equipo, en el CI y en Atlas.

### Momentos que muestran el proceso

- **Un error que solo vio el CI.** Una prueba falló en GitHub Actions y nunca en mi equipo. La causa: calculaba «mañana» al cargar los archivos, y esa corrida cruzó la medianoche de Colombia, así que su «mañana» ya era «hoy» para el servidor. La app estaba bien; corregí la prueba y agregué pruebas con el reloj fijo en la noche colombiana, cuando en UTC ya es el día siguiente.
- **Permisos que funcionaron.** Claude Code intentó ejecutar comandos de Git y de Docker sin mi autorización, y los permisos de `.claude/settings.json` los bloquearon. Las instrucciones de `CLAUDE.md` reducen los intentos; los permisos frenan los que se escapan.
- **Un error de diseño que encontraron las capturas.** Al generar las capturas del README con Playwright a 1440 px, vi que la tabla de Usuarios dejaba la columna «Acciones» fuera de la vista. Pasé los formularios a un diálogo, dejé la tabla a todo el ancho y agregué una prueba que comprueba que ninguna columna quede fuera a 1440 ni a 1280 px.
- **Ajustes que comprobé.** Cuando pedía un cambio a un plan, no lo daba por hecho: revisaba que el plan corregido lo incluyera antes de aprobarlo. Así entraron, por ejemplo, la validación de que los días de secado coincidan con las fechas y la prueba del diálogo en el celular.

## Trabajo futuro

- Geolocalización de la finca (punto y polígono con índice 2dsphere, útil para requisitos de trazabilidad como la EUDR).
- Gráficas SVG en los reportes.
- Aviso en vivo en la venta (por ejemplo, con change streams de MongoDB).
- Recorrido guiado sobre las pistas de la guía.
- Un código de muestra aleatorio para la cata, distinto del código del lote.
- Ventas parciales de un mismo lote a varios compradores.
- Un almacén compartido para el rate limit, que permita correr varios procesos de Gunicorn.

## Estructura del proyecto

```
.
├── aplicacion/       Aplicación Flask: rutas, servicios, seguridad, esquemas, plantillas y estáticos
├── base_de_datos/    Validadores, índices y pipelines exportados, y el generador de la demo
├── herramientas/     Scripts: crear colecciones, crear el administrador, cargar la demo, Docker
├── pruebas/          Pruebas con pytest
├── pruebas_e2e/      Pruebas del navegador y capturas con Playwright
├── documentacion/    Propuesta, modelo de datos, flujos, despliegue y capturas
├── disenos/          Maquetas y capturas del diseño
└── .github/          Workflows de GitHub Actions
```

## Autor

**Juan José Oviedo Varona** · [GitHub](https://github.com/juovvar) · [LinkedIn](https://www.linkedin.com/in/juanjoseoviedovarona)

## Licencia

Distribuido bajo la licencia MIT. Ver [`LICENSE`](LICENSE).
