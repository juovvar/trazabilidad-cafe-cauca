Excelente trabajo, las 49 pantallas están muy completas. Quedan unos ajustes para cerrar el diseño. **No cambies el estilo:** solo corrige lo siguiente.

## 1. Errores visuales

1. **Secado · celular:** la opción "Marquesina" se corta ("Marquesi") porque tres opciones compactas no caben en una fila a 390px. Muéstralas en columna, con el mismo patrón de tarjeta con descripción del método en "Beneficio · Natural" (Marquesina: techo plástico, protege de la lluvia; Patio: sobre piso de cemento; Secador mecánico: con calor controlado).
2. **Panel del catador · celular:** hay un botón rojo que queda medio tapado por la barra inferior. Que quede completo encima de la barra, o quítalo si sobra.

## 2. Cambios de lógica

1. **El proceso se define una sola vez.** El proceso (Lavado, Honey o Natural) se elige al **registrar el lote** y no se puede cambiar después. En el paso de Beneficio de "Registrar etapa" (celular y escritorio), reemplaza el selector "Proceso del lote" por un dato de solo lectura, por ejemplo "Proceso: Natural · definido al registrar el lote". Debajo van solo los campos de ese proceso.
   - Mantén las 3 variantes de Beneficio (Lavado, Honey y Natural), pero cada una con un lote cuyo proceso coincida: CAU-2026-0147 para Lavado, CAU-2026-0152 para Honey rojo y CAU-2026-0158 para Natural.
   - Quita el texto "Prueba a cambiarlo".
2. **Sesión expirada:** cambia el mensaje a "Por seguridad, la sesión se cierra después de 8 horas. Vuelve a entrar para seguir; lo que ya guardaste está a salvo." (en celular y escritorio).
3. **Cambiar contraseña (pantalla nueva):** como el administrador crea usuarios con contraseña temporal, diseña la pantalla que aparece **la primera vez que el usuario entra**:
   - En celular y escritorio, con el mismo estilo del login.
   - Campos: contraseña temporal, nueva contraseña y confirmar nueva contraseña. Cada uno con su botón "Mostrar".
   - Requisito visible: "Mínimo 10 caracteres".
   - Un estado con error: "Las contraseñas no coinciden".
   - Botón principal "Guardar y entrar".

## 3. Rehacer con clases las 4 pantallas originales

"Detalle de lote · escritorio", "Detalle de lote · celular", "Panel del productor · celular" y "Hoja de estilos base · componentes" todavía usan **estilos en línea**. Rehazlas usando solo clases de `bitacora.css` (`.sello`, `.datos`, `.tarjeta`, `.lista`, la línea de trazabilidad, etc.), igual que las pantallas nuevas. Deben verse idénticas a como están.

- Si la línea de trazabilidad del detalle necesita clases que no existen, agrégalas al CSS.
- Al final, ninguna pantalla debe tener atributos `style="..."`.

## 4. Ajustes a `bitacora.css` para producción

1. **Fuentes:** agrega los `@font-face` de Atkinson Hyperlegible (400 y 700) e IBM Plex Mono (400 y 600), apuntando a archivos locales `.woff2` en `/estaticos/fuentes/`, con `font-display: swap`.
2. **Separa lo que es solo de la maqueta:** `.movil` tiene ancho y alto fijos (390 × 844). Para la app real:
   - El layout de celular ocupa el ancho completo (`width: 100%`, `min-height: 100dvh`).
   - Un **media query** activa en pantallas pequeñas lo que hoy hace `.movil`: tamaño de fuente de celular, barra superior y barra inferior fija.
   - Si necesitas una clase con medidas fijas para mostrar las maquetas, déjala aparte y comentada como "solo maqueta".
3. **Capas fijas:** `.velo` (diálogos y menú abierto) debe usar `position: fixed`, no `absolute`. Ten en cuenta la barra inferior fija al calcular los espacios.
4. **Limpieza:**
   - Quita `.atenuado { opacity: 1; }`, que no hace nada.
   - Evita el `!important` de `.opcion--compacta .opcion__ok`.
5. **Respaldo para `:has()`:** agrega un estilo de foco y selección que funcione aunque el navegador no soporte `:has()`, por ejemplo resaltando el `input:checked` mismo, para celulares viejos.

## Entregables

- Las pantallas corregidas y la pantalla nueva de cambiar contraseña.
- `bitacora.css` actualizado (v1.2), con un comentario al inicio que liste los cambios.
