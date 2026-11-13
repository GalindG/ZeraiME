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

## Uso del cuadro flotante

- Abre **Preguntar** junto al avatar, desde el menú contextual o con el atajo
  **Ctrl + Alt + Espacio**. **Enter** envía, **Mayús + Enter** inserta una línea y
  **Esc** pliega el cuadro conservando el borrador. El atajo se cambia en Ajustes.
- Elige **Chat** para conversar con la identidad del perfil o **Código → Simple**
  para obtener fragmentos. Para trabajar sobre archivos, selecciona **Constructor**,
  el proyecto y **API**. **Actividad** muestra progreso, permisos y diffs.
- Las imágenes se adjuntan con **Adjuntar…** o arrastrándolas al cuadro. El menú
  **Mira mi pantalla** permite elegir la fuente. El seguimiento indica la fuente y
  el proveedor y se detiene al vencer el plazo o pulsar **Detener**.
- **Acciones de Windows** prepara una vista previa. El permiso identifica la
  carpeta, el comando o el dispositivo. Si Windows requiere elevación para la
  red, abre ZeraiME como administrador y responde a su diálogo. **Reconectar**
  usa el adaptador guardado desde el propio equipo.
- En **General**, elige una paleta y el avatar. **Personalizado** usa los colores
  de `tema_personalizado.json` sobre uno de los tres estilos base. La propuesta
  de la API se revisa antes de guardar y se puede deshacer o restaurar.

## Verificaciones por fase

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

**Fase 5.** DeepSeek creó la app de tareas y, tras cerrar y abrir ZeraiME, retomó
la misma sesión desde el cuadro con el chat oculto. La creación tardó 207,8 s y
la ampliación 254,11 s. Las comprobaciones independientes cubrieron CRUD,
validación, migración de SQLite, persistencia tras reiniciar el servidor,
prioridad y filtros en Chromium. Se guardaron capturas. La ampliación pasó 22
pruebas del proyecto. En un turno adicional, el agente añadió y verificó
`GET /health` y llegó a 23 pruebas. El validador independiente aprobó 18
comprobaciones en ese turno. El ejecutor rechazó la orden para lanzar el script
auxiliar porque quedaba fuera de la lista de comandos autorizados para la prueba.
La ruta se comprobó mediante HTTP y en el navegador. En una carpeta aparte,
la edición final de `math_tools.py` y sus pruebas pasó en 46,83 s desde el
cuadro con el chat oculto. Se verificaron el comportamiento anterior y el
parámetro nuevo, y se registraron los diffs de ambos archivos.
Regresión final: 826 pruebas, 817 aprobadas, 0 fallos y 9 omisiones (159,63 s).
Las omisiones requieren Piston o habilitar los recorridos web en vivo.

La validación se puede repetir desde la raíz con
`python -m unittest discover -s tests -t .`. El programa
`run/acceptance_panel.py` usa un perfil aislado en el directorio de salida y
genera un informe JSON por etapa (`edit`, `create`, `extend`, `audit`, `simple`).

**Pruebas de escritorio.** El Constructor usa el comando de inicio detectado
para abrir la app, comprobar que su ventana responde y guardar una captura en
`cache/capturas`. Si el lanzador falla, devuelve su salida al agente y reserva
hasta ocho pasos adicionales para corregir y repetir la prueba. El Constructor
también puede probar un flujo con teclado, clics y aserciones de ventana. Puede
pedir análisis de la captura si el proveedor elegido admite visión. La apertura
y las acciones mantienen los permisos de herramienta de la sesión.
En la prueba con DeepSeek, Zerai reanudó una sesión pendiente, reprodujo un
error de Tkinter, reparó el lanzador, comprobó el cambio de título al pulsar
Enter y guardó dos capturas. Con una copia corregida de Sakura Rush, la
herramienta comprobó el menú, el inicio de carrera, la aceleración y la pausa.
Las etapas `extend` y `audit` reutilizan la carpeta y la sesión de `create`.

## Recursos de Zerai Mini

Los atlas `base.png` y `gestos.png` se distribuyen en `resources/avatars/Zerai_Mini`
y están instalados en `%APPDATA%/ZeraiME/avatares/Zerai_Mini`. Se generaron con
ImageGen a partir de la referencia del personaje. Los dos encargos de imagen
fueron un atlas transparente 4×4 de cuerpo completo con proporciones naturales,
estética anime de bailarín de escritorio, poses de reposo, pasos, apertura del
cuadro y habla, y un atlas 4×5 del mismo personaje para saludo, búsqueda, orden,
volumen y reacciones de molestia, éxito y error. El manifiesto indica qué celdas
se usan en cada gesto.

## Pendientes del Constructor API

El recorrido de construcción, reanudación y edición con DeepSeek pasó desde
el cuadro. Para probar imágenes y pantalla con un proveedor real, configura un
perfil multimodal para el rol visual. La visión se probó con un proveedor de
prueba. La prueba de reconexión de Windows usó un adaptador simulado para
preservar la conexión de este equipo.

## Pendientes del Constructor local

**Código Simple local.** Qwen 2.5 0.5B generó en CPU un bloque completo de
Fibonacci desde el cuadro y el botón copió su texto exacto. La ejecución
independiente comprobó seis valores. El segundo recorrido tardó 5,39 s con
un mínimo de 901 MiB de RAM disponible. Se usó el modelo pequeño ya instalado
y un contexto de 2 048 en el perfil aislado por la RAM disponible. Queda repetir
la medición con Qwen Coder 3B y los ajustes habituales.

La última regresión de la estabilización registró 807 pruebas, 798 aprobadas,
cero fallos y 9 omisiones. Qwen Coder retomó su sesión en CPU, pero aún queda
cerrar el contrato entre FastAPI, SQLite y la interfaz. Se conservan la
asistencia por módulo, las pruebas y los checkpoints para continuar en la PC
de escritorio.
