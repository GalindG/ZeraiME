# Canvas 2D — técnicas para que se vea BONITO

Para personajes/escenas 2D (juegos, menús, ilustración en canvas).

## 1. Sombreado y volumen (evita el "flat")
- No uses un solo `fill` plano por forma. Pinta: color base → sombra (mismo tono más oscuro/desaturado) → luz (más claro) → brillo especular.
- Usa `createLinearGradient` / `createRadialGradient` para piel, pelo y ropa.
- Sombra proyectada en el suelo: `ellipse` con `globalAlpha` bajo.

## 2. Silueta y proporciones anime
- Cabeza grande, mentón redondeado, ojos grandes con iris + pupila + 1-2 brillos blancos, cejas, boca pequeña, rubor suave.
- Cabello por CAPAS con `bezierCurveTo` (flequillo, mechones laterales, coleta), no un círculo.
- Cuerpo por piezas: torso con curvas, brazos/piernas con `lineCap='round'` y grosor variable.

## 3. Detalle que se nota
- Contorno (line art): traza las formas con `stroke` oscuro fino encima del relleno.
- Highlights: arcos blancos con alpha en pelo/ojos.
- Accesorios: listones, aretes, patrones en la ropa (rayas, degradados).
- Animación: `sin()` para respiración/balanceo, parpadeo con temporizador, cabello con ligero vaivén.

## 4. Fondo y atmósfera
- Degradado radial de fondo + estrellas/partículas + plataforma con anillo emisivo.
- Viñeta (`radialGradient` oscuro en bordes), glow con `shadowBlur`.

## 5. Nitidez (dpr)
- Escala el canvas por `devicePixelRatio` y `ctx.setTransform(dpr,0,0,dpr,0,0)`; si no, sale borroso.

## 6. Paleta
- 3-5 colores coherentes (base, acento, acento2, sombra, luz). Aplica `globalAlpha` para armonizar.
