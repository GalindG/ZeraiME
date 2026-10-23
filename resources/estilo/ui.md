# UI / Diseño web — que se vea profesional y atractivo

## 1. Sistema de diseño
- Variables CSS (`:root`) para color, espaciado, radios y sombras. Paleta coherente de 3-5 colores + neutros.
- Tipografía: 1-2 familias, jerarquía clara (títulos grandes y gruesos, cuerpo legible).
- Espaciado consistente (escala de 4/8px). Nada pegado a los bordes.

## 2. Profundidad y feedback
- Sombras suaves multicapa, `border-radius` generoso, bordes sutiles.
- `backdrop-filter: blur()` para paneles "glass".
- Estados hover/active/focus con transiciones (0.15-0.3s). Focus visible para accesibilidad.
- Botones con gradiente y sombra de color; `:active` con `translateY`.

## 3. Layout
- Flex/Grid real, responsive. Contenedores centrados con `max-width`.
- Espacio en blanco: no satures; agrupa con tarjetas/paneles.

## 4. Detalles premium
- Microanimaciones (keyframes: pop, slide, shimmer).
- Iconos y tipografía cuidada; nada de texto plano gigante.
- Fondo con gradiente/profundidad (nunca un color liso aburrido).
- Feedback de estado: loading, success, error visibles.

## 5. Accesibilidad y robustez
- Contraste suficiente, tamaños táctiles ≥40px, labels en inputs.
- Maneja estados vacíos y errores con mensajes claros.
