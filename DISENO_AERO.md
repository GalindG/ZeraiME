# DISENO_AERO — Sistema visual Frutiger Aero (view_qt, rama CambioUI)

Reescrito desde cero (`view_qt/motor_aero.py`). Se eliminaron `aero_qt.py` y
`temas_qt.py` (un solo sistema visual). Referencias: `FrutigerReferencia.jpg`,
`AeroDarkReferencia.jpg` (escritorio). `AeroMorado.jpg` no estaba en disco; se usó
el concepto amatista con la misma anatomía.

## 0. Causas raíz de bugs (Fase 0)
- **0.1 Esquinas falsas:** `WA_TranslucentBackground` = ventana layered por píxel; DWM
  ignora `DWMWCP_ROUND` y el blur queda rectangular. Fix: `SetWindowRgn`+`CreateRoundRectRgn`
  (elipse=2·radio·dpr) recalculada en show/resize/DPI + borde antialiased; `DWMWCP_ROUND`
  y `DWMWA_SYSTEMBACKDROP_TYPE=3` siempre activos. Radio único `RADIO_VENTANA=14`.
- **0.2 Fantasmas:** `QGraphicsDropShadowEffect` en contenedores cachea pixmap viejo y los
  scroll translúcidos acumulan píxeles. Fix: pintura directa con QPainter (sin caché de
  pantalla), efectos solo en hojas (títulos), fondo estable en `QTextBrowser`.
- **0.3 Botones que cambian:** el menú se destruía/recreaba con `deleteLater` diferido y
  lambdas de captura tardía → referencias colgadas y posiciones desplazadas. Fix: botones
  creados UNA vez con `objectName` único y `functools.partial`, mostrar/ocultar
  (`quick_main`/`quick_mas`). Verificado con mouse: Volumen/Mirar pantalla/Ajustes estables.
- **0.4 Escritura:** `WA_ShowWithoutActivating` impedía el foco. Fix: eliminado;
  `activateWindow()+raise_()+setFocus()` en `mousePressEvent`.

## 1. Tokens por tema (motor_aero.TEMAS)
Comunes: `RADIO_VENTANA=14`, borde ext 1px blanco 70%, borde int 1px oscuro 28%,
línea especular 1px blanco 40%, fuente Segoe UI (contenido 12px, títulos 14 bold,
pestañas 13 bold), sombra exterior del color del tema (no negro).
- **Frutiger Aero (día/agua):** tab #1b86e0, hi #8fd6ff, lo #0d5a9e, orb #2ea8e6,
  master teal #0f8f80→#0a3f46, pills #2f6fd0/#19b8a6, texto contenido #0e3a5c (oscuro),
  tab_texto #fff, vidrio (27,134,224).
- **Aero Dark (noche/bosque):** tab #1f8a3d, hi #8fe8a0, orb #2ecc5e, master #0c4a24→#04160b,
  texto #eafff0, vidrio (31,138,61).
- **Aero Violet (atardecer/amatista):** tab #7a3fbf, hi #d7b0ff, orb #9a5fe0,
  master #4a2a7a→#160b2a, texto #f4ecff, vidrio (122,63,191).

## 2. Anatomía por componente (capas 1-7) y diferencia vs anterior
- **Ventanas/paneles (`glass_panel`):** acrílico→tinte translúcido (8-30%)→degradado
  vertical→reflejo elipse gigante recortada (QPainterPath, blanco 30%→0)→resplandor
  inferior→borde doble+línea especular→contenido. *Dif:* antes degradado plano lechoso;
  ahora reflejo curvo Win7 + borde doble + destellos.
- **Pestañas laterales (`TabLateral`):** cristal pegado al borde, orbe superior, texto
  rotado 90° centrado con QFontMetrics, protuberancia con chevron, iconos win/globe/gear
  abajo, destellos en esquinas. *Dif:* antes botón plano; ahora pestaña física con orbe y
  flecha, texto centrado en área visible (corrige "Chat abajo"/texto hundido).
- **Pestaña inferior (`TabInferior`):** rounded-top, icono chat + texto, brillo superior.
- **Maestro:** cristal teal, orbes (mic/play/gear/close rojo), orbe estrella central,
  pills gel Preguntar/Iniciar, barra de nivel mic glossy. *Dif:* antes plano; ahora orbes
  gel con punto de luz y pills de dos mitades.
- **Botones gel (`Pill`/`BotonGel`):** dos mitades (sup clara/inf saturada)+media luna
  blanca+borde ext oscuro/int blanco+texto con sombra 1px; hover más brillo, pressed
  invierte. *Dif:* antes degradado simple de una pieza.
- **Orbes (`Orbe`):** esfera con gradiente radial, highlight sup, rim doble, icono vectorial.
- **Tarjetas (`TarjetaCristal`):** blanco 25%/borde blanco 60%/radio 10+sombra; texto largo
  sobre tarjeta más opaca. *Dif:* antes grupos sin tarjeta.
- **Campos/combos (QSS):** carril hundido, fondo blanco 75% (claro) o noche translúcido,
  foco borde orb 2px, placeholder 55%.
- **Sliders/progress/mic (QSS):** carril hundido con borde, relleno glossy con brillo sup.
- **Scrollbars (QSS):** finas 6px, carril invisible, manija de cristal (elimina barra morada).
- **Títulos (`titulo_glow`):** halo blanco blur 6 (Vista/7).
- **Ambiente:** destellos `flare` estáticos (4 puntas) en esquinas, sin animación continua.

## 3. Conceptos de tema (no recolores)
Frutiger=día/agua (azul cielo+turquesa+destellos blancos); Dark=noche/bosque (esmeralda+
aurora verde); Violet=atardecer/amatista (púrpura+destellos lilas). Cada uno con tinte,
orbe y flare propios.

## 4. Plan técnico de pintura
QPainter para gloss/reflejo/bordes/orbes/iconos/destellos; QSS solo para layout, texto y
fondo de tarjetas/entradas/scroll. Pintura directa (sin caché de pantalla) para evitar
fantasmas (0.2); iconos vectoriales cacheables como QIcon por (tamaño,tema) con LRU ~64 e
invalidación por tema/dpr si se añaden PNG. Sin timers continuos; transiciones solo hover.

## 5. RAM (criterio Administrador de tareas = conjunto de trabajo privado)
Privado ≈ 49.5-50.3 MB (coincide con tu medición ~50). RSS ≈ 95-103 MB (incluye DLLs
compartidas). Métrica usada: **privado**. <70 MB cumplido.