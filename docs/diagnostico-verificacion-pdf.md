# Diagnóstico de la creación y revisión visual del PDF

| Evidencia | Consecuencia |
| --- | --- |
| La primera petición pedía crear una investigación con portada moderna y el agente preguntó qué PDF editar. El detector de portada interpretaba «moderna» como una petición de edición aunque se pidiera un documento nuevo. | La investigación empezó tras una aclaración innecesaria. |
| La petición de ordenar información y rehacer la portada salió por la edición de portada. La siguiente revisión guardó el Markdown y después el archivo .tex, sin entregar en ese turno un PDF recompilado. | La fuente y el PDF mostrado quedaron desfasados. |
| La compilación encontró la clave inválida «toccolor» de hyperref y faltaba cargar TikZ. Después de corregir ambos, la segunda pasada usó un comando que ocultaba la salida y ejecutaba la copia aunque el compilador fallara. | La fuente guardada o una copia anterior podían parecer una entrega exitosa. |
| Los pasos 12 y 13 generaron dos PNG del PDF intermedio en el Escritorio. El paso 14 capturó la pantalla completa y el análisis informó que una ventana superpuesta impedía evaluar la portada. La orden de abrir el PDF final llegó en el paso 15. | Se generaron imágenes válidas y se analizaron los píxeles de otra superficie. La captura indicó éxito aunque la revisión no se pudo realizar. |
| El turno terminó en el paso 16 con «Verificar el PDF visualmente» en progreso. El log no registra un reintento dirigido a la imagen ni una inspección de las demás páginas. | Se entregó el archivo con el paso visual pendiente. |
| La traza incluye «AnÃ¡lisis» y una salida de consola con «n�mero». | La primera cadena es un literal mal codificado del catálogo. La segunda procede de la salida de cmd. |

El PDF adjunto se renderiza en ocho hojas A4. El título y el cono se ven sin superposición en la imagen de la portada. El índice y las secciones se distinguen en el resultado final. La última hoja contiene únicamente el cierre de las conclusiones.

## Correcciones previstas

- Distinguir creación con portada, edición exclusiva de portada y edición combinada de contenido y portada. Al editar la fuente documental, publicar también el PDF recompilado.
- Priorizar la compilación gestionada con dos pasadas verificadas y conservar las fuentes y capturas intermedias en la caché de la sesión.
- Extender la captura a PDF e imágenes. Renderizar el PDF final por páginas, reintentar con otro motor cuando falle y analizar las imágenes con el perfil de visión. Mantener la apertura de archivos y la captura de ventanas para los casos que requieren el visor.
- Distinguir captura obtenida, inspección realizada y revisión aprobada. Asociar la evidencia a la versión del archivo e impedir que el cierre del turno sustituya al paso visual pendiente.
- Reproducir la clasificación y la revisión, comprobar los reintentos, y verificar la compatibilidad con la captura web y la apertura existentes.

## Reproducción y resultados

1. Adjunta el PDF final al chat y pide «Revisa visualmente el PDF adjunto. Comprueba la portada, el índice y las secciones completas».
2. Comprueba que Capturas recibe las imágenes de las hojas y que el informe indica cuántas se inspeccionaron. Si falta analizar una hoja, «Reanuda la revisión visual» retoma las hojas pendientes mientras la versión del PDF siga siendo la misma.
3. Para mostrar también el archivo en el visor predeterminado, pide «Abre el PDF adjunto y revisa visualmente su portada».

La prueba con el chat Qt y la API real de DeepSeek Flash inspeccionó las ocho hojas del informe de VLC. La hoja 5 necesitó un segundo intento. También se abrió una copia en el visor de Windows y se revisó su portada desde la misma petición. La prueba de MiKTeX reprodujo un error en la segunda pasada y comprobó que el PDF anterior se conservó hasta compilar correctamente ambas pasadas.

En Windows se ejecutó esta selección. Pasaron 130 pruebas y la de OCR quedó omitida por falta de Tesseract. Las pruebas de puertos y MiKTeX requirieron acceso al sistema fuera del sandbox. Al incluir la suite de planes también se reprodujo el fallo preexistente de formato en test_plan_crear_marcar, cuya expectativa omite la numeración.

~~~powershell
.\.venv\Scripts\python.exe -m unittest -q tests.test_pdf_documental tests.test_tareas_documentos tests.test_capturas tests.test_ejecutar tests.test_tools.VerificadorVisualTests tests.test_tools.ToolsSistemaTests tests.test_tools.BucleTests
~~~
