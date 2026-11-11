# ZeraiME en CambiosGPT

El cuadro flotante comparte las sesiones con el chat y sirve para conversar,
pedir código copiable, construir proyectos y usar acciones de Windows. La
aceptación integral del Constructor local se hará en la PC de escritorio.

1. **Cuadro, modos y Markdown.** Botón junto al avatar, menú y atajo global
   configurable. Chat con la identidad del perfil, Código Simple en Markdown
   y Constructor con proyecto, adjuntos, permisos, progreso y recuperación.
   Selector Local/API por turno. Renderizado y copia de todos los bloques,
   incluidos parciales. Temas Morado, Aero azul y Oscuro minimalista.
2. **Imágenes y edición API.** Adjuntos arrastrados o seleccionados, vista
   previa, perfil visual y visión local apagada inicialmente. Captura de
   ventana, monitor o escritorio por petición. Seguimiento visible, cancelable,
   hasta 60 segundos y máximo una imagen cada tres segundos. Editar un archivo
   con API desde el cuadro y comprobar el diff y las pruebas.
3. **Avatar.** Compatibilidad con capas, importación GIF y sprites, burbuja,
   posición y escala. Zerai Mini mantiene los rasgos del personaje actual.
   Gestos de apertura, caminata, saludo, habla, código, búsqueda, orden,
   volumen, éxito y error. Ahorro a unos 5 FPS y movimiento reducido.
4. **Orden reversible.** Instrucciones, carpeta y vista previa. Guardar el
   estado inicial en JSON antes de mover. Conservar o Deshacer desde el widget,
   con verificación de colisiones, cambios externos y recuperación.
5. **Fase 4B, Personalizado y Windows.** El estilo base aporta distribución,
   tamaños y colores. El JSON personalizado aporta solo colores validados.
   Propuesta API, vista previa, confirmación, restauración y deshacer. Menú
   de archivos, programas, espacio de trabajo, diagnóstico, red, sonido y CMD.
   Confirmación concreta antes de cada acción y comando, ligada a sus parámetros.
6. **Fase 5, Constructor API.** Ejecutar desde el cuadro un proyecto existente
   y el recorrido FastAPI/SQLite/Playwright. Retomar para prioridad y filtros.
   Comprobar cortes, permisos rechazados, diffs, pruebas y escrituras
   interrumpidas. Publicar CambiosGPT en origin al cerrar la verificación y
   avisar en el chat.

Cada fase requiere comprobaciones específicas y regresión completa. Se anotarán
los resultados y las omisiones por separado.

**Fase 1.** Envío desde el cuadro con el chat oculto y copia exacta de los
bloques verificados con widgets reales. Regresión completa: 808 pruebas,
799 aprobadas, 0 fallos y 9 omisiones, 167,28 s.

**Fase 2.** DeepSeek editó el módulo adjunto y sus pruebas desde el cuadro con
el chat cerrado. El validador independiente y los diffs pasaron (56,34 s).
La ruta multimodal se verificó con un proveedor de prueba. El perfil real de
este equipo admite texto, por lo que la prueba multimodal real sigue pendiente.
Regresión completa: 811 pruebas, 802 aprobadas, 0 fallos y 9 omisiones, 159,94 s.

**Fases 3 y 4.** Paquete Zerai Mini con dos atlas transparentes de cuatro
cuadros por gesto, instalados junto al avatar original. Se verificaron la
importación GIF, la conciliación de un movimiento interrumpido y el conflicto
ante cambios externos. Regresión completa: 815 pruebas, 806 aprobadas,
0 fallos y 9 omisiones, 189,19 s.

**Fase 4B.** CMD real conservó sus operadores, propagó el código de salida y
se pudo cancelar. La búsqueda se detuvo ante una denegación. La reconexión se
comprobó con un adaptador simulado y sin invocar el modelo. DeepSeek propuso
la paleta Aero azul con acento #8B345A y pasó la validación de colores.
Regresión completa: 822 pruebas, 813 aprobadas, 0 fallos y 9 omisiones, 142,88 s.

Referencias de Windows: [CMD](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/cmd),
[desactivar adaptador](https://learn.microsoft.com/en-us/powershell/module/netadapter/disable-netadapter/),
[habilitar adaptador](https://learn.microsoft.com/en-us/powershell/module/netadapter/enable-netadapter/).

## Pendientes del Constructor API

La creación y la ampliación de la app de tareas con DeepSeek ya pasaron el
validador independiente antes de este plan. Hay que repetir ambas sobre la
versión final, desde el cuadro con la pestaña de chat cerrada, y probar la edición
de código existente y el flujo de permisos. La visión real requiere un perfil
multimodal configurado.

## Pendientes del Constructor local

La última regresión de la estabilización registró 807 pruebas, 798 aprobadas,
cero fallos y 9 omisiones. Qwen Coder retomó su sesión en CPU, pero aún queda
cerrar el contrato entre FastAPI, SQLite y la interfaz. Se conservan la
asistencia por módulo, las pruebas y los checkpoints. En este equipo se
verificará Código Simple local, incluido Fibonacci y copia del bloque.
