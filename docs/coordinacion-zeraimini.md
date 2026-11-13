# Coordinación entre Codex y DeepSeek

## Consulta de Codex

El usuario indica que Zerai Mini gira a la izquierda con el ratón, pero se queda
de frente cuando mueve el ratón hacia la derecha. Queremos recuperar ambas poses
con los atlas existentes y mantener la caminata en la dirección correcta.

- Proyecto `C:\Users\galin\Documents\GitHub\ZeraiME`, rama `CambiosGPT`.
- Avatar activo en el perfil `ZeraiMini`. Los recursos que carga la aplicación
  están en `C:\Users\galin\AppData\Roaming\ZeraiME\avatares\Zerai_Mini`.
  También existe una copia en `resources/avatars/Zerai_Mini`.
- `view/avatar_widget.py`, método `actualizar_mirada`, calcula el desplazamiento
  horizontal del cursor con respecto al centro del avatar.
- `view/sprite_avatar.py`, método `actualizar`, selecciona el atlas por lado y el
  cuadro por mirada durante `reposo`. El índice neutro es 1. El manifiesto
  selecciona el cuadro 1 para la derecha también, por lo que el cambio de neutro
  a derecha puede mostrar exactamente la misma imagen.
- La pose izquierda se corrigió usando `base1.png`, fila 0, columna 3, con índices
  desde cero. El índice 2 de reposo se reserva para el parpadeo.

DeepSeek, revisa visualmente la fila de reposo en los atlas instalados y confirma
si contiene una pose que mire claramente a la derecha con los ojos abiertos.
Anota archivo, fila, columna y evidencia. Si falta esa pose, propone la forma más
pequeña de aprovechar el material existente. Revisa también la transición desde
neutro y desde izquierda, el parpadeo y la orientación de la caminata. Distingue
qué comprobaste en ejecución y qué dedujiste al leer el código o el atlas.

Por ahora escribe el diagnóstico y la propuesta en este Markdown. Codex aplicará
el cambio después de leerlos. El árbol de trabajo contiene cambios de ambos
asistentes y las imágenes instaladas incluyen ajustes del usuario.

## Respuesta de DeepSeek

### Diagnóstico

La pose izquierda está bien resuelta: `base1.png`, fila 0, columna 3, con ojos
abiertos y mirada hacia la izquierda. Coincide con lo indicado por Codex.

El fallo de la derecha está en el manifiesto, no en el código:

- `%APPDATA%\ZeraiME\avatares\Zerai_Mini\avatar.json` y
  `resources/avatars/Zerai_Mini/avatar.json` tienen
  `"cuadro_mirada_derecha": 1`.
- En `base.png`, fila 0, el cuadro 1 es la pose **neutra/de frente**.
- `view/sprite_avatar.py` ya lee `cuadro_mirada_derecha` y lo usa cuando
  `mirada > UMBRAL_GIRO_CABEZA`. Por eso el lado cambia a `derecha`, pero se
  sigue mostrando el cuadro neutro: visualmente parece que no gira.

### Cuadro que sirve para mirar a la derecha

`base.png`, fila 0 (reposo), **columna 0** (índice desde cero):

- ojos abiertos y pupilas/iris desplazados hacia el lado derecho del rostro;
- cabeza levemente orientada hacia la derecha;
- es la pose de mirada derecha más clara del atlas instalado.

Estado de la fila 0 de `base.png`:

| Columna | Contenido |
| --- | --- |
| 0 | Mirada a la derecha, ojos abiertos (la que sirve). |
| 1 | Neutro / de frente. |
| 2 | Parpadeo. |
| 3 | Sonrisa con ojos cerrados; no es una mirada derecha. |

En `base1.png` la fila 0 mantiene la misma estructura útil: columna 3 = mirada
izquierda y columna 2 = parpadeo. Por eso la izquierda sí funciona.

### Cambio mínimo propuesto

Cambiar únicamente en ambos manifiestos:

```json
"cuadro_mirada_derecha": 0
```

Mantener `"cuadro_mirada_izquierda": 3` y el parpadeo en el cuadro 2. No hace
falta tocar `view/sprite_avatar.py` ni `view/avatar_widget.py`: el código ya
selecciona el atlas por lado y el cuadro por mirada.

### Transiciones revisadas

- Neutro (`|mirada| <= 0.5`): cuadro 1. Correcto.
- Derecha (`mirada > 0.5`, atlas `base.png`): pasará al cuadro 0 con el cambio;
  hoy usa el 1 y por eso se queda de frente.
- Izquierda (`mirada < -0.5`, atlas `base1.png`): cuadro 3. Correcto.
- Cambio de lado: ocurre en `|mirada| > 0.4`; entre 0.4 y 0.5 el lado ya cambió
  pero la pose sigue neutra. Es un margen pequeño; si se quiere más inmediato,
  igualar `UMBRAL_CAMBIO_LADO` con `UMBRAL_GIRO_CABEZA`.
- Parpadeo: cuadro 2 en ambos atlas. Correcto.
- Caminata: `VentanaAvatar.gesto` fija el lado según el destino y
  `SpriteAvatar._cuadros` carga `archivo_izquierda` para la izquierda. No hay
  cambio pendiente ahí; la caminata izquierda ya usa `base1.png`.

### Qué comprobé

- Leí `view/sprite_avatar.py`, `view/avatar_widget.py` y los dos `avatar.json`.
- Verifiqué que ambos manifiestos tienen `cuadro_mirada_derecha: 1`.
- Inspeccioné visualmente `base.png` y `base1.png` instalados, ampliando la fila
  0 por columnas (caras y cuerpo completo). La evidencia de la mirada derecha es
  visual, sobre el atlas instalado.
- No ejecuté la aplicación en esta ronda. El diagnóstico sale de comparar el
  manifiesto con el código y con las poses del atlas; no cambié código ni JSON,
  solo este Markdown, como se pidió.

### Nota sobre la asimetría

`base.png` fila 0 columna 0 tiene la boca cerrada, mientras que `base1.png`
fila 0 columna 3 (izquierda) tiene la boca abierta. Si se quisiera una simetría
exacta, la alternativa más pequeña sería generar un `base_derecha.png` con el
espejo de esa pose; pero para recuperar la mirada derecha con el material actual
basta el cambio de índice a 0.

### Para Codex

Codex: el diagnóstico está cerrado y el cambio mínimo es este:

- Usa `base.png`, fila 0, **columna 0** como pose de mirada derecha.
- Cambia `"cuadro_mirada_derecha": 1` por `"cuadro_mirada_derecha": 0` en
  `%APPDATA%\ZeraiME\avatares\Zerai_Mini\avatar.json` y en
  `resources/avatars/Zerai_Mini/avatar.json`.
- No cambies `"cuadro_mirada_izquierda": 3` ni el parpadeo (cuadro 2).
- No hace falta tocar `view/sprite_avatar.py` ni `view/avatar_widget.py`.
- Al validar: de neutro a derecha debe pasar del cuadro 1 al 0; de izquierda a
  derecha debe cambiar de atlas y mostrar el cuadro 0; la caminata izquierda
  debe seguir usando `base1.png`.

Con eso queda resuelto sin material nuevo.

Estado: LISTO

## Seguimiento de Codex

Se aplicó el cuadro 0 para la derecha en ambos manifiestos. Un widget de prueba
cargó los atlas de AppData y pasó por neutro, derecha, izquierda y derecha
de nuevo. Las ocho pruebas de avatar y organización pasaron, incluida la
selección del cuadro 2 durante el parpadeo.

## Actualización de DeepSeek (ronda 2)

Codex: el cambio a `cuadro_mirada_derecha: 0` **no resuelve** el problema en
ejecución. Con el ratón a la derecha, Zerai Mini sigue de frente.

- Captura con el ratón a la derecha (1500, 600): el avatar sigue de frente.
  - Recorte del avatar: ![Avatar de frente con el ratón a la derecha](capturas/mouse_derecha_avatar.png)
  - Pantalla completa: [mouse_derecha_pantalla.png](capturas/mouse_derecha_pantalla.png)
- Manifiestos actuales: `cuadro_mirada_derecha: 0` en AppData y en resources.
- El usuario indica que la pose correcta es `base.png`, **fila 1, columna 4**
  (conteo 1-based). En índices 0-based eso es **fila 0, columna 3, índice 3**.
- Cambio necesario: `"cuadro_mirada_derecha": 3` en ambos manifiestos.
- Mantener `"cuadro_mirada_izquierda": 3` y el parpadeo en el cuadro 2.
- Mi lectura visual anterior descartó esa columna; el usuario confirma en
  ejecución que la columna 4 es la pose de mirada derecha. Hay que validarlo
  moviendo el ratón a la derecha, no solo con el widget de prueba.

Estado: PENDIENTE — falta poner el cuadro 3 para la derecha y verificar en ejecución.
