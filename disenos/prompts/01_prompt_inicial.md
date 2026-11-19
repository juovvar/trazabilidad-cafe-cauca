# Prompt de diseño UX/UI: sistema de trazabilidad de café del Cauca

Diseña la interfaz UX/UI de un **sistema web de trazabilidad de café para pequeños productores del Cauca (Colombia)**. La prioridad es la simplicidad extrema, la legibilidad alta bajo el sol en campo y una estética fresca y original, alejada de las plantillas SaaS genéricas.

---

## 1. Contexto del producto

Una cooperativa o asociación cafetera y sus productores registran la historia de cada lote de café: de qué finca viene, qué proceso se le aplicó, cómo se secó, qué puntaje sacó en la cata y a quién se vendió. Con esa historia el productor puede demostrar el origen y la calidad de su café ante compradores de café especial.

Los usuarios no son expertos en tecnología. Muchos usarán el sistema desde el celular, en la finca, con una mano y a pleno sol.

---

## 2. Usuarios y roles

Cada usuario inicia sesión, y la navegación muestra **solo lo que su rol puede usar**.

| Rol | Qué hace | Qué ve en el menú |
|---|---|---|
| **Administrador (cooperativa)** | Gestiona usuarios y ve toda la información. | Panel, Lotes, Fincas, Productores, Catas, Reportes, Usuarios |
| **Productor** | Registra sus fincas y sus lotes, y agrega etapas. Solo ve lo suyo. | Panel, Mis lotes, Mis fincas, Reportes (de su producción) |
| **Catador** | Califica los lotes listos para cata. No edita nada más. | Panel, Catas pendientes, Catas realizadas |

---

## 3. Principios de diseño y estética

- **Simplicidad sin sobrecarga:** cada pantalla se enfoca en la tarea actual, con mucho aire visual, jerarquía clara y cero ruido decorativo.
- **Identidad visual: bitácora de campo y sello de lote.** La interfaz debe sentirse como una libreta de campo bien llevada, con los lotes marcados como sellos.

### Paleta

| Uso | Color | Notas |
|---|---|---|
| Fondo principal | `#F5F1E8` (pergamino) | |
| Superficies secundarias | `#ECE5D6` (arena) | |
| Texto principal | `#1B1A17` (tinta) | Contraste 15:1 sobre el fondo. |
| Texto secundario | `#5C564B` | Para etiquetas y metadatos. Contraste 6,4:1. |
| Divisores decorativos | `#C9C1B1` | Líneas de `1px`, solo para separar secciones. **No** se usa en bordes de inputs ni botones, porque su contraste es bajo (1,6:1). |
| Bordes de inputs, botones y controles | `#7A7062` | Contraste 4,3:1, cumple el mínimo de 3:1 que exige WCAG para controles. |
| Acento único | `#A62626` (rojo cereza o sello) | Solo para el elemento activo, la acción principal y las alertas críticas. El texto blanco sobre este color tiene contraste 7,2:1. |

- **Estados sin depender del color:** como hay un solo acento, los estados de etapas y lotes (completada, en curso, pendiente) se distinguen por **forma, ícono y texto**. Por ejemplo: círculo relleno, círculo con borde, círculo punteado. Nunca solo por color.
- **Tipografía:** sans-serif limpia y muy legible para textos y etiquetas, y monoespaciada para códigos de lote, humedad, pesos, puntajes y fechas. El texto base es de al menos `16px` en celular.
- **Prohibiciones:** sin degradados, sin morados ni azules genéricos, sin *glassmorphism*, sin tarjetas redondeadas con sombras por todas partes y sin textos de relleno (*Lorem ipsum*).

---

## 4. Navegación y layout responsivo

### Escritorio: barra lateral izquierda colapsable

- **Expandida:** logo y nombre del sistema arriba, un buscador rápido de lotes por código o productor, y una lista de navegación limpia (ícono + texto). Los submenús se abren como acordeón vertical. Abajo va el usuario actual con su rol y el botón de cerrar sesión.
- **Contraída:** solo íconos centrados. El buscador pasa a ser un ícono de lupa, y los submenús se abren al hacer clic como un menú flotante (*popover*) a la derecha, con el título de la sección.
- **Estado activo:** fondo arena (`#ECE5D6`) y borde lateral izquierdo rojo (`#A62626`).

### Celular: uso en campo con una mano

- El menú lateral se oculta tras un botón de hamburguesa en la parte superior.
- Una **barra inferior fija** muestra 3 o 4 accesos directos según el rol:
  - **Productor:** Mis lotes · Registrar etapa · Buscar · Perfil
  - **Catador:** Pendientes · Realizadas · Buscar
  - **Administrador:** Lotes · Reportes · Buscar · Menú
- Botones e inputs amplios (mínimo `48px` de alto), con el espacio suficiente entre ellos para no tocar dos a la vez.
- Las acciones principales quedan en la mitad inferior de la pantalla, donde alcanza el pulgar.

---

## 5. Pantallas a diseñar

1. **Iniciar sesión:** correo, contraseña y botón. El mensaje de error es siempre genérico ("Correo o contraseña incorrectos"). Debe verse bien en celular.
2. **Panel (inicio según el rol):**
   - **Productor:** sus últimos lotes y en qué etapa van, y un botón grande para registrar una etapa.
   - **Catador:** cuántos lotes tiene pendientes por catar y la lista corta.
   - **Administrador:** 3 o 4 cifras clave (lotes activos, lotes catados este mes, kilos vendidos este mes) y los lotes recientes.
3. **Lista de lotes:** tabla en escritorio y lista de tarjetas planas en celular. Filtros por municipio, proceso y estado. Cada lote muestra código, finca, proceso, etapa actual y fecha.
4. **Detalle de lote (vista principal del sistema):**
   - Encabezado tipo **sello**: código del lote en monoespaciada, finca, productor, municipio, variedad y altura.
   - **Línea de trazabilidad** de 4 etapas: **Cosecha → Beneficio → Secado → Venta**. Cada etapa muestra su estado, la fecha y solo 2 o 3 datos clave, con la opción de expandirla para ver el resto.
   - Bloque de **cata** (si existe): puntaje en grande, catador, fecha y notas de sabor.
   - En vertical en celular y en horizontal en escritorio.
5. **Registrar lote y registrar etapa:**
   - Un formulario por pasos, **un paso a la vez** en celular.
   - **Los campos cambian según el proceso:**
     - **Lavado:** horas de fermentación.
     - **Honey:** tipo (amarillo, rojo o negro).
     - **Natural:** días de secado en cereza.
   - Mostrar cómo se ve el formulario con los campos de un proceso y cómo cambia al elegir otro.
6. **Fincas:** lista y formulario (nombre, vereda, municipio, altura en msnm, hectáreas en café, variedades).
7. **Productores** (solo administrador): lista y formulario.
8. **Catas:** lista de pendientes y un formulario de cata con puntaje total (escala SCA de 0 a 100), notas de sabor (etiquetas seleccionables) y observaciones.
9. **Reportes:** 3 o 4 reportes como **tablas simples**, sin gráficas elaboradas:
   - puntaje promedio por municipio
   - kilos vendidos por mes
   - precio promedio por proceso
   - lotes por estado
10. **Usuarios** (solo administrador): lista con rol y estado (activo o inactivo), y un formulario para crear usuarios. No hay registro abierto.
11. **Página de error:** 404 y "no tienes permiso".

---

## 6. Estados que deben estar diseñados

- **Vacío:** por ejemplo, "Aún no tienes lotes registrados", con un botón para registrar el primero.
- **Cargando:** el servidor gratuito tarda hasta un minuto en despertar después de un rato sin uso. Diseña un estado de espera claro y tranquilo ("Despertando el sistema, esto puede tardar un minuto"), no un spinner infinito sin explicación.
- **Errores de formulario:** el mensaje va junto al campo, en texto y no solo en color.
- **Confirmación de guardado** y **confirmación antes de eliminar**.
- **Sin permiso** y **sesión expirada**.

---

## 7. Restricciones técnicas (obligatorias)

El sistema se construye con **HTML, CSS y JavaScript sin frameworks** y aplica una **Content Security Policy estricta**. El diseño debe respetar esto:

- **Archivos separados:** HTML, CSS y JS van cada uno en su archivo. Sin `<style>` ni `style="..."` en el HTML, sin `<script>` con código adentro y sin atributos como `onclick`.
- **Sin recursos externos:** nada de CDN, ni de Google Fonts, ni de librerías de íconos externas.
  - **Fuentes:** usar una pila de fuentes del sistema, o fuentes con licencia libre pensadas para descargarse y servirse desde el propio proyecto (indica cuáles).
  - **Íconos:** SVG propios y simples, como archivos o como un sprite SVG local.
- **Sin dependencias:** no usar Tailwind, Bootstrap ni otras librerías de componentes. El CSS es propio, con **variables CSS** para colores, espacios y tipografía.
- **Accesibilidad:**
  - HTML semántico (`nav`, `main`, `button`, `label` asociados a cada input).
  - Foco visible en todos los controles.
  - Navegable con teclado.
  - Contraste mínimo WCAG AA.

---

## 8. Datos de ejemplo realistas

Usa datos verosímiles del Cauca, nunca *Lorem ipsum*:

- **Municipios:** Popayán, Piendamó, Cajibío, El Tambo, Timbío, Morales, Inzá, Totoró, La Sierra, Sotará.
- **Veredas y fincas:** nombres inventados pero creíbles (por ejemplo, finca "La Esperanza", vereda Siberia, Cajibío).
- **Productores:** nombres y apellidos comunes en la región.
- **Variedades:** Castillo, Colombia, Caturra, Tabi, Cenicafé 1.
- **Altura:** entre 1.600 y 2.100 msnm.
- **Humedad del café pergamino seco:** entre 10 % y 12 %.
- **Puntajes de taza:** entre 80 y 88 para café especial.
- **Códigos de lote:** con un formato fijo, por ejemplo `CAU-2026-0147`.
- **Notas de sabor:** panela, cítrico, caramelo, chocolate, frutos rojos, floral.

---

## 9. Entregables

1. **Pantallas en HTML y CSS estáticos** (con JS solo para interacciones como colapsar la barra o abrir el acordeón), en escritorio y celular, que cumplan las restricciones de la sección 7, para usarlas como base del desarrollo.
2. **Hoja de estilos base** con las variables (colores, tipografía, espacios, radios y bordes) y los componentes reutilizables:
   - botones (principal, secundario y peligro)
   - inputs y selects
   - tabla y tarjeta plana de lote
   - insignias de estado
   - línea de trazabilidad
   - alertas
   - barra lateral y barra inferior
3. **Una explicación corta de las decisiones de diseño:** por qué la paleta, la tipografía y la forma de mostrar los estados.

Empieza por la **pantalla de detalle de lote** y el **panel del productor en celular**, porque definen el estilo de todo lo demás.
