Excelente trabajo. El estilo quedó definido con el detalle de lote (escritorio y celular), el panel del productor y la hoja de componentes. Ahora completa las pantallas que faltan.

## Reglas para todas las pantallas nuevas

- Reutiliza **exactamente** los componentes y variables que ya definiste: paleta (`--color-*`), tamaños de fuente (`--fs-*`), botones (principal, secundario, peligro y foco), campos, insignias de estado, línea de trazabilidad, tarjeta plana de lote, alertas, barra lateral y barra inferior. No inventes estilos nuevos si ya existe un componente que sirve.
- Mantén las mismas reglas: un solo acento rojo, estados por forma + ícono + texto, mínimo 48px en controles táctiles, sin sombras, sin degradados y sin Lorem ipsum.
- Usa clases CSS y variables. Evita los estilos en línea en lo posible, porque el sistema final aplica una CSP estricta.
- Continúa con los mismos datos de ejemplo:
  - Productor: Aurelio Muñoz Daza, con las fincas La Esperanza (vereda Siberia, Cajibío) y El Mirador.
  - Lotes: CAU-2026-0147, CAU-2026-0152 y CAU-2026-0158.
  - Catadora: Luz Marina Ordóñez.
  - Agrega 2 o 3 productores más de otros municipios del Cauca para las vistas del administrador.
- Diseña cada pantalla en **celular (390px)** y **escritorio (1440px)**, salvo donde se indique.

## Pantallas a diseñar, en este orden

### 1. Registrar lote y registrar etapa (la más importante)
- Formulario por pasos: **un paso por pantalla en celular** y en una sola columna centrada en escritorio. Indicador de progreso tipo "Paso 2 de 4".
- **Registrar lote:**
  - Paso 1: elegir finca.
  - Paso 2: variedad y proceso.
  - Paso 3: datos de cosecha (fecha, kg de cereza, % de cereza madura).
  - Paso 4: confirmar.
- **Registrar etapa:** elegir el lote, la etapa y sus datos.
- **Los campos de Beneficio cambian según el proceso.** Muestra las 3 variantes, una al lado de la otra:
  - **Lavado:** horas de fermentación, tipo de tanque, número de lavadas y % de flotes retirados.
  - **Honey:** tipo (amarillo, rojo o negro), con selección grande tipo tarjeta, y % de mucílago conservado.
  - **Natural:** días de secado en cereza y método (camas africanas, marquesina o patio).
- **Secado:** método, días y humedad final (con la ayuda "Pergamino seco: entre 10 y 12 %").
- **Venta:** comprador, kg vendidos y precio por kg.
- Incluye un paso con un **error de validación** visible.

### 2. Iniciar sesión
- Nombre y logo del sistema, correo, contraseña con botón para mostrarla, y botón principal.
- Error genérico: "Correo o contraseña incorrectos".
- Estado de bloqueo temporal: "Demasiados intentos. Intenta de nuevo en 5 minutos."
- Sin enlace de registro: los usuarios los crea la cooperativa.

### 3. Lista de lotes
- **Escritorio:** tabla con código, finca, productor, proceso, etapa actual con su insignia y fecha.
- **Celular:** tarjetas planas de lote.
- **Filtros:** municipio, proceso y estado, con chips de filtros activos que se pueden quitar.
- Muestra también el **estado vacío**: "Aún no tienes lotes registrados" + botón "Registrar mi primer lote".
- Muestra también el estado **sin resultados con filtros**.

### 4. Catador
- **Panel del catador (celular):** saludo, número de lotes pendientes y la lista corta. Barra inferior: Pendientes · Realizadas · Buscar.
- **Formulario de cata:**
  - Encabezado tipo sello del lote, sin mostrar el nombre del productor (cata a ciegas).
  - Puntaje total SCA con entrada numérica grande (0 a 100, con dos decimales) y su clasificación automática (por ejemplo "Excelente · rango 85 a 89,99").
  - Notas de sabor como etiquetas seleccionables: panela, cítrico, caramelo, chocolate, frutos rojos, floral.
  - Campo de observaciones.

### 5. Panel del administrador (escritorio)
- 4 cifras clave en estilo de bitácora, no en tarjetas con sombra: lotes activos, lotes catados este mes, kg vendidos este mes y productores activos.
- Una tabla de los lotes recientes.
- Barra lateral con el menú completo: Panel, Lotes, Fincas, Productores, Catas, Reportes y Usuarios.

### 6. Reportes (escritorio y celular)
- 4 reportes como **tablas simples**, sin gráficas:
  - puntaje promedio por municipio
  - kg vendidos por mes
  - precio promedio por proceso
  - lotes por estado
- Un filtro de rango de fechas arriba.
- En celular, cada tabla debe leerse bien sin desplazamiento horizontal. Puede convertirse en lista.

### 7. Fincas
- Lista y formulario: nombre, vereda, municipio, altura (msnm), hectáreas en café y variedades (selección múltiple).

### 8. Productores y usuarios (solo administrador, escritorio)
- **Productores:** lista y formulario (nombre, documento, municipio y teléfono).
- **Usuarios:** lista con rol (Administrador, Productor o Catador) y estado (activo o inactivo, con insignia), un formulario para crear usuario y la acción de desactivar con **confirmación**.

### 9. Estados del sistema
- **Barra lateral contraída** en escritorio (solo íconos), con un submenú abierto como popover.
- **Menú hamburguesa abierto** en celular.
- Página **404** y página **"No tienes permiso"**.
- Aviso de **sesión expirada**.
- Diálogo de **confirmación antes de eliminar** un lote.

## Entregables

- Todas las pantallas anteriores en celular y escritorio (salvo las marcadas como solo escritorio).
- Si agregas componentes nuevos (indicador de pasos, chips de filtro, entrada de puntaje, diálogo de confirmación, tabla de reportes), agrégalos también a la **hoja de componentes**.