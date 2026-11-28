# QualityFixes2 · Documentos PDF con prueba en ZeraiME real

## Resultado

ZeraiME podrá crear, convertir y editar PDF desde sus menús y desde el chat. Cada operación dejará un mensaje automático en la sesión correspondiente. La aceptación se hará en la aplicación de escritorio con el perfil API real, enviando el prompt y los adjuntos desde el chat y observando la ejecución hasta verificar el resultado.

## PDF, edición e historial

- Reutilizar los conversores y herramientas actuales. Verificar las salidas y emitir un único mensaje automático por creación, conversión o modificación que involucre un PDF. Incluir la acción, los archivos y los fallos parciales. Guardarlo como contexto de la sesión que inició la operación. La notificación no invoca al modelo ni activa la voz. Usar el mismo identificador al reanudar.
- Añadir portada opcional al unir o dividir. En la unión precede al resultado. En la división precede a cada archivo. Conservar las salidas actuales cuando se desactiva.
- Permitir agregar texto e imágenes, rellenar formularios y sustituir texto seleccionable cuando la página y la coincidencia sean inequívocas. Editar documentos propios desde su fuente guardada. Para PDF externos, conservar el original y las páginas no modificadas. Comunicar coincidencias múltiples o falta de espacio.
- Aplicar OCR o reconstrucción por solicitud. El OCR conserva la apariencia y añade texto seleccionable. La reconstrucción corrige orientación o recorte, recompone texto editable, conserva figuras y marca fragmentos ilegibles. Usar Tesseract local y visión para interpretar regiones cuando haga falta. Detectar componentes e idiomas disponibles. [Documentación de Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html)

## Adjuntos, fuentes y caché

- Resolver nombres de adjuntos con o sin extensión y sin distinguir mayúsculas. Interpretar números y ordinales como hojas físicas desde 1 salvo indicación de usar la numeración impresa. Pedir precisión ante referencias ambiguas o fuera del PDF.
- Insertar las hojas originales del datasheet en el orden pedido. Leer las imágenes de simulación y explicar lo que muestran. Usar el logo adjunto o extraerlo de la portada indicada como imagen incrustada o región recortada. Obtener los datos académicos de las prácticas y conservar nombres y matrículas localmente cuando solo se necesiten para maquetar.
- Entregar un Markdown junto a cada documento creado con contenido editable, fuentes y registro de producción. Conservar LaTeX, imágenes, recortes y borradores bajo una carpeta temporal de la sesión con subcarpetas por trabajo. Registrar la ruta en `session.json` y el trabajo en el checkpoint. Mantener la carpeta y permisos de los proyectos de código.
- Añadir **Borrar cache** a General. Tras confirmación, vaciar solo la caché documental cuando no hay trabajos activos. Conservar los entregables, originales e historiales. Recuperar el original si se necesita después de limpiar o pedir el insumo que falte.
- Reutilizar `GestorContexto` para procesar evidencia por páginas, imágenes y secciones. Guardar evidencia completa en disco y entregar al modelo extractos de la tarea vigente. Ante exceso de presupuesto, dividir la etapa y continuar desde el checkpoint. Explicar impedimentos reales en términos de la tarea y conservar el avance.

## Verificación

- Ejecutar las regresiones de documentos, conversión, sesiones y código. Añadir comprobaciones de archivos, páginas, OCR y caché sin API simulada.
- Arrancar la aplicación real con `.\.venv\Scripts\python.exe main_qt.py`. En una sesión nueva, probar desde los menús conversión, unión y división con portada, edición externa y OCR. Comprobar el aviso en el chat, abrir el archivo y volver a la sesión.
- Generar capturas de una simulación de un registro de seis bits con carga en flanco ascendente, retención y borrado. Adjuntar estas imágenes, ambas prácticas y `74LS174.PDF` en el chat de ZeraiME. Pedir una Práctica 7 con el perfil API real, reutilizando los datos, la estructura y el logo de la Práctica 5 y añadiendo bibliografía de internet.
- Seguir el chat, la actividad y el JSONL de la sesión en vivo. Verificar selección, lectura, compactación y guardado previo a compilar. Interrumpir la compilación desde el botón de detener y reanudar por chat. Diagnosticar fallos y repetir el recorrido corregido. Si la ejecución normal no activa la compactación, repetirla con un presupuesto menor y el mismo proveedor real.
- Revisar el PDF final visualmente. El marco teórico incluirá la hoja 2, la explicación de la tabla, y luego la hoja 5, identificada como especificaciones del DM74LS175. Verificar ambas páginas contra el original y citar la revisión y el número de documento de Fairchild. Entregar PDF y Markdown en el Escritorio y verificar una edición posterior por chat. [Datasheet de Fairchild Semiconductor](https://eeshop.unl.edu/pdf/74LS174.pdf)

## Registro de implementación

- Plan guardado antes de editar código. La implementación está en `QualityFixes2`.
- El PDF y el Markdown se verifican antes de emitir el aviso. El aviso queda en la sesión que inició el trabajo y se muestra sin invocar al modelo ni disparar la voz.
- La creación con adjuntos conserva los originales por hoja y prepara la portada localmente. Guarda el borrador, las notas visuales, los fragmentos de bibliografía y los archivos de compilación por trabajo. Conserva en la sesión los datos que permiten recuperar la composición si se limpia la caché documental.
- Los menús Qt de conversión y PDF se probaron con archivos desechables. La unión y cada archivo de la división incluyeron portada. La edición conservó el original y su segunda página. El OCR local añadió texto seleccionable y la imagen de la página permaneció idéntica al renderizarla. Los cinco avisos seguían visibles al volver a abrir la sesión.
- La prueba de chat usó `deepseek-flash` y el perfil API de visión configurado. El selector de adjuntos nativo no se dejó automatizar desde el controlador de escritorio. Se ejecutaron los controles propios de la ventana Qt visible, incluidas la entrada del mensaje, los adjuntos y la pulsación de **Detener**. El perfil guardado conservó sus ajustes. La configuración de prueba limitó la ventana en memoria a 14 000 tokens.
- La traza registró las hojas físicas 2 y 5, tres análisis de visión, ocho publicaciones de la búsqueda previa y compactación de 9 383 a 7 151 tokens estimados durante la redacción. Se interrumpió la compilación con el botón y se reanudó desde el chat con el borrador guardado. Después se modificó el título desde la misma sesión.
- Se reprodujeron y corrigieron la inclusión de PNG como páginas, las referencias del modelo a figuras inexistentes, la falta de etapas en el chat, la selección de otra sesión al reanudar y el error de LaTeX sin título. La revisión final también corrigió el crédito del datasheet, la copia del título antiguo en la portada y la numeración de las páginas compuestas.
- La entrega final tiene diez páginas. La hoja 2 está en la página 3, su explicación en la 4 y la hoja 5 en la 5. El texto y el render de ambas hojas coinciden con el adjunto. El marco identifica el DM74LS175 y la bibliografía acredita a Fairchild Semiconductor, revisión de abril de 2000, documento DS006404. [Copia pública del datasheet](https://eeshop.unl.edu/pdf/74LS174.pdf)
- MiKTeX falló al acceder al registro dentro del sandbox y pasó con los permisos normales de la app. Tesseract se extrajo para la prueba desde un paquete verificado, con inglés, español y datos de orientación. No se requirió instalarlo globalmente.
- La selección final de regresiones ejecutó 127 pruebas y todas pasaron, incluidas la edición de formularios e imágenes, el OCR y la reconstrucción local.

## Ampliación · Investigación técnica y diseño de portadas

**Ya verificado.** ZeraiME generó y editó desde el chat la Práctica 7 con la API real. Mostró las etapas, conservó el borrador al detener la compilación, reanudó en la misma sesión y dejó el PDF y el Markdown en el Escritorio. El documento incluyó las hojas originales solicitadas y las tres figuras. También se verificaron conversión, unión y división con portada, edición, OCR y persistencia de los avisos.

- **Investigación técnica.** Para una solicitud sobre un chip, circuito u otro tema técnico, identificar el componente, la variante y el alcance a partir del prompt y los adjuntos. Ejecutar la búsqueda previa de DeepSeek y después el sistema habitual de investigación, incluido Google IA y las publicaciones web que recupera. Priorizar la hoja de datos y las publicaciones del fabricante, contrastar variantes y citar las publicaciones originales.
- **Compactación para redactar.** Guardar los hallazgos y enlaces por trabajo. Preparar una nota compacta con el funcionamiento, las condiciones de operación, los diagramas y tablas pertinentes y las referencias que permitan verificar cada dato. Usarla para explicar el comportamiento con ejemplos, relacionarlo con la simulación o la aplicación pedida y distinguir los resultados observados de las especificaciones del fabricante.
- **Portadas por prompt.** Admitir una instrucción breve como «Haz una portada moderna y bonita». Generar una composición adaptada al documento, sus datos y sus recursos visuales, sin diseños, nombres ni componentes codificados para una prueba concreta. Si el usuario adjunta una portada de referencia y pide continuidad, reproducir su jerarquía, distribución, tipografía, colores y uso del logo con los datos del nuevo documento.
- **Reeditar un PDF existente.** Reproducir el fallo al pedir una portada más moderna con la fuente temporal ausente. Recuperar primero el trabajo registrado y, si hace falta, generar la portada a partir del PDF entregado o adjunto. Conservar las páginas ajenas al cambio. Resolver el destino desde la sesión vigente y anexar al registro el PDF, su Markdown cuando exista y la ruta de trabajo. Buscar los recursos solicitados en el documento y los adjuntos antes de pedir un archivo.
- **Adjuntar por arrastre.** Hacer visible el botón «Adjuntar» y aceptar archivos locales de cualquier formato al soltarlos en el chat o en el avatar. Mostrar los adjuntos en el chat y dejar que el usuario redacte el mensaje antes de enviarlos.
- **Prueba de aceptación pendiente.** Ejecutar en el chat visible de ZeraiME con la API real y entregar el PDF y el Markdown en el Escritorio. Verificar en la traza que se usaron la búsqueda previa, la investigación habitual y la nota compactada. Revisar que la explicación técnica vaya más allá de describir el componente, que conserve las hojas solicitadas y que cite las fuentes comprobadas. Probar y revisar visualmente una portada generada con una instrucción breve y otra que siga el estilo de un adjunto.
- Probar también la petición de edición tal como se reportó, el cambio de portada de un PDF sin fuentes editables y el arrastre de PDF y de un archivo con una extensión ajena al selector anterior.

### Resultados del 28 de noviembre

- En ZeraiME visible, se envió la petición de portada tal como se reportó, con un PDF registrado y sus fuentes editables ausentes. Se entregó una portada moderna y después una versión que siguió el diseño de un adjunto. También se editó un PDF externo sin borrador ni Markdown. Las nueve páginas de contenido coincidieron con el original al extraer texto y renderizarlas.
- Los eventos de soltar en el avatar y el historial del chat se probaron sobre la ventana real. El avatar recibió un archivo con extensión ajena al selector anterior y un PDF de referencia. El chat recibió el datasheet, la práctica de referencia y las tres figuras. El botón «Adjuntar» quedó junto al campo de mensaje.
- El flujo técnico ejecutó antes de redactar la búsqueda nativa de DeepSeek, el resumen de Google IA y la consulta de páginas web. DeepSeek devolvió siete publicaciones. Las búsquedas adicionales de esa pasada no aportaron una página válida y SearXNG local no respondió. El flujo continuó con los otros resultados y el datasheet adjunto. El resumen guardado incluyó seis referencias verificables en el material original.
- La entrega técnica dejó PDF y Markdown en el Escritorio. Se verificó la secuencia de hojas 2, explicación y 5, las tres figuras, los valores de preparación y retención y la distinción del DM74LS175. La primera compilación usó el generador alterno al encontrar Ω. Se corrigió la conversión de símbolos y se recompiló desde el mismo chat con LaTeX. La entrega final tiene 12 páginas y 10 enlaces activos.
- La selección ampliada ejecutó 196 pruebas, con 188 aprobadas y 8 omitidas. Después pasaron las comprobaciones dirigidas de recuperación, portadas, símbolos y bibliografía.

### Seguimiento · Ediciones de portada y razonamiento

- Reproducir el último pedido del chat sobre presentar los nombres como una lista con diseño. Resolver las referencias a la portada en los turnos siguientes, aplicar el cambio al PDF y verificar su primera hoja antes de anunciar la edición.
- Permitir que la composición agrupe los integrantes con jerarquía, numeración, columnas y separadores cuando encaje con la instrucción. Conservar los datos originales y las páginas de contenido.
- Activar el razonamiento de DeepSeek Flash para el flujo de conversación y el diseño de portada. Verificar con el proveedor real y registrar la activación sin guardar su razonamiento interno en la traza de prueba.

**Verificado en la aplicación.** El pedido sobre los nombres había caído en el chat sin invocar la edición del PDF. Se enviaron en la ventana real el pedido breve de modernizar la portada y después el mensaje exacto sobre la lista con diseño. DeepSeek Flash devolvió razonamiento con esfuerzo alto en ambos turnos. El PDF de prueba mostró cinco filas numeradas con sus matrículas. La primera hoja cambió y el render, el texto y los enlaces de las otras once hojas coincidieron con el original. Pasaron 151 pruebas de PDF, API, generación, compactación y documentos en Windows con salida UTF-8. La primera ejecución con la codificación de consola de Windows produjo errores de codificación en mensajes de diagnóstico.

## Reproducción en Windows

En PowerShell, desde la raíz del repositorio, con la API de texto y visión configurada:

```powershell
.\.venv\Scripts\python.exe main_qt.py
.\.venv\Scripts\python.exe scripts\simular_registro_pdf.py appdata\prueba-pdf\capturas
.\.venv\Scripts\python.exe scripts\probar_menus_pdf_qt.py appdata\prueba-pdf\menus
.\.venv\Scripts\python.exe scripts\probar_pdf_qt.py ruta\peticion.txt ruta\ficha.pdf ruta\referencia.pdf ruta\figura.png --detener --ventana 14000 --editar ruta\edicion.txt
.\.venv\Scripts\python.exe -m unittest tests.test_pdf_documental tests.test_tareas_documentos tests.test_mcp_acciones tests.test_sesiones_mensajes tests.test_session_runtime tests.test_agent_files tests.test_context_manager tests.test_chat_ui tests.test_sessions_manager tests.test_sessions_ui tests.test_tool_runtime
```

Para las comprobaciones de OCR, pon Tesseract en `PATH` y confirma los idiomas con `tesseract --list-langs`. La traza de chat se guarda en `%APPDATA%\ZeraiME\trazas\<sesión>.jsonl`. El Markdown de entrega indica la carpeta del trabajo y las hojas originales insertadas.
