# Sistema de trazabilidad de café para pequeños productores del Cauca

**Fecha del documento:** 19 de noviembre de 2026

---

## 1. Problemática

El Cauca es una de las regiones cafeteras más importantes de Colombia. Según el Comité de Cafeteros del Cauca, unas **91.000 familias** cultivan café en el departamento, el mayor número de caficultores del país. El **99 %** de ellas son pequeños productores con menos de 5 hectáreas, de comunidades campesinas, indígenas y afrodescendientes [1].

Gran parte de ese café se vende como **café especial**, y en ese mercado el precio no depende solo del peso. También cuentan el origen (finca, municipio, altura), el proceso (lavado, honey, natural), el cuidado en cada etapa y el puntaje de taza que le da un catador. Si el productor no puede demostrar esa historia, su café se vende como café corriente y pierde el valor que trabajó.

Hoy, muchos pequeños productores y asociaciones registran esa información en **cuadernos, hojas sueltas o archivos de Excel dispersos**, o simplemente no la registran. Esto trae varios problemas:

- **No se puede demostrar el origen ni la calidad** de un lote ante un comprador.
- **La información se pierde o se contradice:** cada persona anota distinto y no hay un solo lugar con la historia completa del lote.
- **La asociación no puede tomar decisiones con datos.** No sabe qué municipio o qué proceso da mejores puntajes, ni cuánto se vendió cada mes.
- **Vienen exigencias externas más estrictas.** La Unión Europea, uno de los grandes compradores de café, aprobó el Reglamento sobre productos libres de deforestación (EUDR), que exige demostrar de qué parcela viene el café. Se aplicará desde el **30 de diciembre de 2026** a los operadores grandes y desde el **30 de junio de 2027** a los micro y pequeños [2]. Quienes compran y revenden el café deberán conservar y transmitir las referencias que permitan mantener la trazabilidad [3]. Un productor sin registros ordenados queda en desventaja frente a esas exigencias.

> El problema central es que los pequeños productores no tienen una forma sencilla y confiable de registrar y demostrar la historia de su café, desde la finca hasta la venta.

---

## 2. Cómo se va a solucionar

La solución es una **aplicación web sencilla** donde la asociación o cooperativa y sus productores registran la historia de cada lote de café, de forma ordenada y en un solo lugar.

**Qué hace el sistema:**

1. **Registra las fincas y sus productores:** dónde está la finca, a qué altura y quién es el dueño.
2. **Registra cada lote de café paso a paso:** cosecha, beneficio, secado y venta. El proceso del lote (lavado, honey o natural) se define al registrarlo y no cambia después. Cada proceso pide la información que le corresponde. Por ejemplo, un café lavado pide las horas de fermentación y uno natural pide los días de secado.
3. **Permite que un catador califique el lote:** el catador registra el puntaje y las notas de sabor, de modo que la calidad la certifica alguien distinto al productor.
4. **Permite consultar la historia completa de un lote:** de qué finca viene, qué se le hizo, cómo se calificó y a quién se vendió.
5. **Muestra reportes para tomar decisiones:** qué municipios sacan mejor puntaje, qué proceso se paga mejor y cuánto se vende cada mes.

**Quién usa el sistema:**

| Usuario | Qué hace |
|---|---|
| **Administrador (cooperativa o asociación)** | Crea los usuarios, ve toda la información y consulta todos los reportes. |
| **Productor** | Registra sus fincas y sus lotes. Solo ve su propia información. |
| **Catador** | Califica los lotes listos para cata. No puede modificar nada más. |

Cada persona entra con su usuario y contraseña, y solo puede ver y hacer lo que le corresponde según su papel.

**Por qué una base de datos no relacional (MongoDB):** cada lote tiene una historia distinta según su proceso, así que no todos los lotes guardan los mismos datos. MongoDB permite guardar cada lote como un solo documento con toda su historia adentro, sin obligar a que todos tengan la misma estructura.

---

## 3. Stack tecnológico

| Capa | Tecnología | Para qué se usa |
|---|---|---|
| **Base de datos** | MongoDB Atlas (cluster gratuito) | Guardar fincas, productores, lotes y usuarios. Se administra también desde **MongoDB Compass**. |
| **Backend** | Python con **Flask** | Recibir las peticiones del navegador, aplicar las reglas de seguridad y consultar la base de datos. |
| **Driver de base de datos** | **PyMongo** (driver oficial de MongoDB) | Ejecutar desde Python las consultas, inserciones, actualizaciones y agregaciones. |
| **Frontend** | HTML, CSS y JavaScript sin frameworks | Pantallas, formularios y tablas. Se comunica con el backend usando `fetch`. Flask sirve estos archivos, así todo queda en el mismo dominio. |
| **Servidor de producción** | **Gunicorn** | Ejecutar Flask de forma estable en producción (no se usa `flask run`). |
| **Despliegue** | **Render** (web service gratuito) | Publicar la aplicación en internet con HTTPS. |
| **Control de versiones** | Git y **GitHub** | Guardar el código y presentarlo como proyecto de portafolio. |

**Librerías de apoyo previstas:**

- `flask-limiter`: límite de peticiones (rate limit)
- `flask-wtf`: protección CSRF
- `werkzeug.security` (incluida con Flask): cifrado de contraseñas
- `python-dotenv`: variables de entorno en desarrollo local

**Pantallas:** inicio de sesión, cambio de contraseña (primer ingreso), panel según el rol, fincas, productores, usuarios, lotes, consulta y detalle de lote, registro de lote y de etapas, registro de cata y reportes. Lo que ve cada usuario depende de su rol.

**Fuera del alcance inicial:** gráficas elaboradas, recuperación de contraseña por correo, registro abierto (los usuarios los crea el administrador) y carga de fotos.

---

## 4. Criterios de seguridad

La regla general es **nunca confiar en lo que llega del navegador**. Toda validación y todo control de permisos se hace en el backend. Lo que se oculte en el frontend es solo comodidad para el usuario, no seguridad.

### 4.1 Content Security Policy (CSP) estricta

El backend envía esta cabecera en todas las respuestas:

```
Content-Security-Policy:
  default-src 'self';
  script-src 'self';
  style-src 'self';
  img-src 'self' data:;
  font-src 'self';
  connect-src 'self';
  object-src 'none';
  base-uri 'self';
  form-action 'self';
  frame-ancestors 'none';
  upgrade-insecure-requests
```

Esto implica las siguientes **reglas de desarrollo:**

- **Sin JavaScript en línea:** no se usan etiquetas `<script>` con código adentro ni atributos como `onclick="..."`. Todo el JavaScript va en archivos `.js` y los eventos se conectan con `addEventListener`.
- **Sin estilos en línea:** no se usa `style="..."` en el HTML ni `<style>` dentro de las páginas. Todo el CSS va en archivos `.css`.
- **Sin código dinámico:** no se usan `eval()`, `new Function()` ni `setTimeout` con texto.
- **Sin dependencias de CDN:** no se cargan scripts, estilos ni fuentes de otros dominios. Si se necesita una librería, se descarga y se sirve desde el propio servidor.

### 4.2 Otras cabeceras de seguridad

| Cabecera | Valor | Para qué |
|---|---|---|
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` | Obligar al navegador a usar siempre HTTPS. |
| `X-Content-Type-Options` | `nosniff` | Evitar que el navegador interprete archivos con un tipo distinto al declarado. |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | No filtrar URLs internas a otros sitios. |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | Desactivar funciones del navegador que la aplicación no usa. |
| `Cross-Origin-Opener-Policy` | `same-origin` | Aislar la aplicación de ventanas de otros sitios. |

Estas cabeceras se agregan en un solo lugar del backend (un `after_request` de Flask), para que no dependan de cada ruta.

### 4.3 Validación y sanitización de entradas

- **Lista blanca de campos:** cada ruta define qué campos acepta, de qué tipo, con qué longitud máxima y con qué valores permitidos. Por ejemplo, `proceso` solo puede ser `lavado`, `honey` o `natural`, y el `puntaje` debe ser un número entre 0 y 100. Todo lo demás se rechaza.
- **Prevención de inyección NoSQL:**
  - Nunca se pasa el JSON recibido directamente como filtro de una consulta. Los filtros se construyen en el backend con los valores ya validados.
  - Se rechaza cualquier clave que empiece por `$` o contenga `.`, para que nadie pueda colar operadores como `{"$ne": null}`.
  - Se fuerzan los tipos: si se espera un texto, se exige `str`, y si se espera un número, `int` o `float`. Un objeto donde se esperaba un texto es un error.
- **Búsquedas por texto:** si se usa `$regex`, el texto del usuario se escapa con `re.escape()` y se limita su longitud.
- **Identificadores:** los `_id` recibidos se convierten a `ObjectId` dentro de un `try`. Si no son válidos, se responde con un error 400 sin consultar la base.
- **Tamaño de las peticiones:** se limita el tamaño máximo del cuerpo (`MAX_CONTENT_LENGTH`, por ejemplo 100 KB) y la cantidad de elementos en arreglos como las etapas o las notas de cata.
- **Validación también en la base de datos:** cada colección tiene un validador `$jsonSchema` en MongoDB, como segunda línea de defensa. Así, si algún dato se cuela por el backend, la base lo rechaza.
- **Salida segura en el frontend (prevención de XSS):**
  - Los datos se muestran con `textContent` o creando elementos con `document.createElement`. **Nunca se usa `innerHTML`** con datos que vengan de la base o del usuario.
  - La validación del frontend existe solo para dar mensajes rápidos al usuario. La que cuenta es la del backend.

### 4.4 Autenticación y contraseñas

- **Contraseñas cifradas:** se guardan con `generate_password_hash` (Werkzeug usa scrypt por defecto) y se verifican con `check_password_hash`. Nunca se guardan ni se muestran en texto plano.
- **Política mínima:** al menos 10 caracteres.
- **Contraseña temporal:** el administrador crea cada usuario con una contraseña temporal, y el sistema obliga a cambiarla en el primer ingreso. Mientras no la cambie, el usuario solo puede acceder a la pantalla de cambio de contraseña.
- **Mensajes genéricos:** si el inicio de sesión falla, el mensaje siempre es "Correo o contraseña incorrectos", sin revelar si el correo existe.
- **Bloqueo temporal:** después de varios intentos fallidos seguidos, la cuenta se bloquea por unos minutos.
- **Datos sensibles fuera de las respuestas:** el hash de la contraseña nunca se envía al frontend. Las consultas de usuarios usan proyecciones que lo excluyen.
- **Correos únicos:** el correo tiene un índice único en la colección `usuarios`.

### 4.5 Sesiones y cookies

- La sesión se maneja con la `session` de Flask (cookie firmada con `SECRET_KEY`).
- **Configuración de la cookie:**
  - `SESSION_COOKIE_HTTPONLY = True`: JavaScript no puede leer la cookie.
  - `SESSION_COOKIE_SECURE = True`: solo viaja por HTTPS (en producción).
  - `SESSION_COOKIE_SAMESITE = "Lax"`: no se envía en peticiones originadas por otros sitios.
  - Duración limitada (`PERMANENT_SESSION_LIFETIME`, por ejemplo 8 horas).
- **Al iniciar sesión** se limpia la sesión anterior y se crea una nueva. **Al cerrar sesión** se borra por completo.
- **Cambios de rol:** como la sesión de Flask vive en la cookie, en cada petición se verifica contra la base que el usuario siga activo y con el mismo rol. Así, si el administrador desactiva a alguien, pierde el acceso de inmediato.

### 4.6 Protección CSRF

- Todas las peticiones que modifican datos (`POST`, `PUT`, `PATCH` y `DELETE`) exigen un **token CSRF** con `flask-wtf`.
- El frontend lo envía en la cabecera `X-CSRFToken` en cada `fetch`.
- Las peticiones `GET` nunca modifican datos.

### 4.7 Autorización (roles y propiedad de los datos)

- **Rol por ruta:** cada ruta declara qué roles pueden usarla con un decorador, por ejemplo `@requiere_rol("admin")`.
- **Propiedad de los datos:** cuando un productor consulta o modifica algo, el backend agrega su `productor_id` al filtro de la consulta. Un productor no puede ver ni editar fincas o lotes ajenos aunque cambie un ID en la URL.
- **Permisos del catador:** solo puede escribir los campos de cata del lote y nada más.
- **Mínimo privilegio:** cada rol tiene solo los permisos que necesita.
- **Cuentas de demostración (`es_demo: true`):** las comparten visitantes anónimos del portafolio.
  - `@requiere_sesion` deja pasar sus lecturas, pero cualquier `POST`, `PUT`, `PATCH` o `DELETE` debe estar en la lista blanca de su rol (`ENDPOINTS_PERMITIDOS_DEMO`). Si no está, responde `403` con el código `demo_no_permitido`.
  - Quedan fuera la contraseña, los productores y los usuarios.
  - Cerrar sesión solo borra su cookie, sin subir `version_sesion`, para no expulsar a los demás visitantes.
  - Los detalles están en `flujos.md`, sección 10.
- **Respuestas de error:**
  - `401` si no ha iniciado sesión.
  - `403` si no tiene permiso.
  - `404` si el recurso no existe o pertenece a otro usuario. Así no se revela que existe.

### 4.8 Límite de peticiones (rate limit)

Se implementa con `flask-limiter`, por dirección IP:

| Ruta | Límite sugerido |
|---|---|
| Inicio de sesión | 5 por minuto y 20 por hora |
| Rutas que modifican datos | 30 por minuto |
| Resto de la API | 100 por minuto |

- Al superar el límite se responde `429 Too Many Requests`.
- Como Render pone un proxy delante de la aplicación, se usa `ProxyFix` de Werkzeug para obtener la IP real del usuario. Sin eso, todos los usuarios compartirían el mismo límite.

### 4.9 Secretos y configuración

- La cadena de conexión de Atlas y la `SECRET_KEY` van en **variables de entorno**: en Render, en su panel de configuración, y en local, en un archivo `.env`.
- El archivo `.env` está en `.gitignore` y **nunca se sube a GitHub**. En el repositorio solo va un `.env.example` sin valores reales.
- La `SECRET_KEY` es larga y aleatoria, generada con `secrets.token_hex(32)`.
- Si un secreto se filtra alguna vez, se cambia de inmediato. Borrarlo del repositorio no basta, porque queda en el historial.

### 4.10 Base de datos (MongoDB Atlas)

- **Usuario de base de datos dedicado** para la aplicación, con permiso `readWrite` **solo** sobre la base del proyecto, nunca como administrador del cluster. Para Compass se usa otro usuario distinto.
- **Contraseña del usuario de base de datos** larga y aleatoria.
- **Acceso de red:** Render no tiene IP fija en el plan gratuito, así que se permite `0.0.0.0/0`. Por eso la contraseña del usuario de base de datos debe ser fuerte, y la conexión va siempre cifrada con TLS (Atlas lo exige por defecto).
- **Índices:** único sobre el correo de usuarios, y de apoyo para las consultas más frecuentes (lotes por productor, por municipio y por proceso).
- **Respaldos:** como el cluster gratuito no incluye respaldos automáticos, se exporta la base periódicamente con `mongodump` o desde Compass.

### 4.11 Manejo de errores y registros

- En producción, **`DEBUG` desactivado** siempre.
- Al usuario se le muestran **mensajes de error genéricos**. Los detalles técnicos (trazas, consultas, rutas internas) solo van a los registros del servidor.
- Se registran los inicios de sesión, exitosos y fallidos, y las acciones del administrador, **sin guardar nunca contraseñas ni tokens** en los registros.

### 4.12 HTTPS y CORS

- Render entrega la aplicación por **HTTPS**, y todo el tráfico HTTP se redirige a HTTPS.
- Como Flask sirve el frontend y la API desde el mismo dominio, **no se habilita CORS**. Esto evita que otros sitios llamen a la API desde el navegador de un usuario.

### 4.13 Dependencias

- Las versiones de las librerías quedan fijas en `requirements.txt`.
- Antes de cada entrega se revisan las dependencias con `pip-audit`, y se activa **Dependabot** en GitHub para recibir avisos de vulnerabilidades.

---

## 5. Lista de verificación de seguridad

- [ ] CSP estricta activa, sin errores en la consola del navegador
- [ ] Sin JavaScript ni estilos en línea
- [ ] Cabeceras de seguridad presentes (verificables en securityheaders.com)
- [ ] Validación de lista blanca en todas las rutas
- [ ] Rechazo de claves con `$` o `.`
- [ ] Validadores `$jsonSchema` en todas las colecciones
- [ ] Ningún uso de `innerHTML` con datos
- [ ] Contraseñas cifradas y hash excluido de las respuestas
- [ ] Cookies con `HttpOnly`, `Secure` y `SameSite`
- [ ] Token CSRF en todas las peticiones que modifican datos
- [ ] Permisos por rol y filtro por propietario en el backend
- [ ] Rate limit activo, con IP real obtenida mediante `ProxyFix`
- [ ] Secretos solo en variables de entorno y `.env` fuera de Git
- [ ] Usuario de Atlas con permisos mínimos
- [ ] `DEBUG` desactivado en producción
- [ ] Dependencias revisadas con `pip-audit`

---

## Fuentes

1. Comité Departamental de Cafeteros del Cauca, *Informe de gestión*. https://cauca.federaciondecafeteros.org/app/uploads/sites/2/2021/04/INFORME-DE-GESTIÓN-con-enlaces.pdf
2. Fairtrade Ibérica, *Retraso de un año en la EUDR* (diciembre de 2025). https://www.fairtrade.net/iberica-es/actualidad/blog/Retraso-de-un-a-o-en-la-EUDR.html
3. El Español, *La UE cambia las normas en diciembre para el cacao y el café* (octubre de 2026). https://www.elespanol.com/ciencia/20261006/ue-cambia-normas-diciembre-cacao-cafe-nuevas-exigencias-entrar-espana/1003744405782_0.html
