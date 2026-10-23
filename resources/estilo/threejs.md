# Three.js — técnicas para que se vea BONITO (no básico)

Aplica SIEMPRE que el resultado deba verse bonito (juegos 3D, escenas, avatares).

## 1. Materiales y sombreado (anime/cel-shading)
- Usa `MeshToonMaterial` con una `gradientMap` (textura de 3-4 pasos) para el look cel-shaded.
- Combina con `MeshStandardMaterial` para metales (roughness bajo, metalness alto).
- Añade EMISIVOS a acentos (neones, luces, ojos): `emissive` + `emissiveIntensity`.
- Contorno tipo dibujo: copia la malla con `BackSide`, escala ~1.03 y material negro → efecto línea (outline).

## 2. Iluminación (esto es lo que más "sube" la calidad)
- 3 puntos: `AmbientLight` tenue + `DirectionalLight` clave (con `castShadow`) + luz de RIM de color opuesto para separar del fondo.
- `HemisphereLight` (cielo/suelo de distinto color) en vez de solo ambiente.
- Sombras: `renderer.shadowMap.enabled = true`, `PCFSoftShadowMap`, ajusta `shadow.camera`.
- Entorno con reflejos: `PMREMGenerator` + `RoomEnvironment`, o una `CubeTexture`/gradiente como `scene.environment`.

## 3. Construcción de personajes "complejos" (no un cilindro con cabeza)
- NADA de cuerpo = 1 cápsula. Divide: cabeza, cuello, torso, cadera, 2 brazos (hombro/codo/mano), 2 piernas (muslo/pantorrilla/pie).
- Da SILUETA y proporciones anime (cabeza algo grande, cintura marcada) y usa `scale` por pieza.
- Detalles que se notan: cabello por CAPAS (bang, mechones laterales, coleta), ojos con iris+pupila+brillo, accesorios (aretes, listones, cinturón), zapatos.
- Un `THREE.Group` por extremidad con pivote en la articulación ⇒ animar es rotar el grupo.
- Animación: `requestAnimationFrame` con `Math.sin` para respiración/carrera/parpadeo (no estático).

## 4. Escenario y composición
- Piso con material + reflejo tenue (`roughness` bajo o `Reflector`).
- Atmósfera: `scene.fog` del color del cielo, partículas (`Points`) de polvo/estrellas, anillos/plataformas con emisivo.
- Fondo con gradiente (esfera `BackSide` con shader o `scene.background` = color + fog).

## 5. Cámara y post-proceso
- Cámara con leve `lookAt` a la altura del pecho (1.4-1.6) y ligero movimiento/parallax.
- Post-proceso (EffectComposer): `UnrealBloomPass` suave para los emisivos, `OutlinePass` para el look cómic.
- `renderer.toneMapping = ACESFilmicToneMapping`, `outputEncoding = sRGBEncoding`.

## 6. UI/UX del juego
- HUD legible con tipografía fuerte, contador, minimapa; menús con feedback (hover/scale).
- Precarga y pantalla de carga; transiciones suaves.

## Paleta
- Define 3-5 colores coherentes (base, acento, acento2, sombra, luz) y ÚSALOS en todo.
