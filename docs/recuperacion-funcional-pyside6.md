# Recuperación funcional de ZeraiME en PySide6

Guía de implementación y revisión para OpenCode. **La entrega conserva la interfaz nueva en PySide6, el motor Frutiger Aero, el acrílico, las esquinas redondeadas, los orbes, los botones de cristal y la estética de `CambioUI`.** Recupera el comportamiento de `CambiosGPT` dentro de esa interfaz. La densidad de controles se resuelve con grupos compactos y menús desplegables, manteniendo accesibles todas las funciones.

## 1. Base de comparación y alcance

| Referencia | Uso |
| --- | --- |
| `CambioUI` en `13e4e3f` | Estado del rediseño auditado. Ya contiene la recuperación parcial R4b. |
| `CambiosGPT` y `origin/CambiosGPT` en `65756e5` | Respaldo inmediato antes de PySide6. Referencia principal de funciones, controles y comportamiento. |
| `main3` en `8c9e755` | Antecedente de voz, micrófono, perfiles, programas, investigación y modo código. Las ampliaciones posteriores se toman de `65756e5`. |
| `main` en `1644748` y las ramas históricas de investigación y optimización | Referencias para localizar el origen de funciones antiguas cuando haga falta. Usar el respaldo más reciente para restaurar su comportamiento. |
| `dc03f31`, `74e6fc4`, `3db30ce`, `6d77ff3`, `5a107d8`, `13e4e3f` | Migración inicial, motor Aero y restauraciones parciales de avatar, cuadro y chat. |

La comparación de `view/`, `services/`, `model/` y `tests/` entre el respaldo y el commit auditado dio **cero diferencias**. La migración agregó `view_qt/` y cambió `launcher.pyw` para iniciar `main_qt.py` cuando PySide6 está disponible. PySide6 estaba instalado en este entorno. Las funciones anteriores siguen en los archivos de referencia. Los huecos que se describen aquí están en el camino que ejecuta el acceso directo.

```powershell
git diff --exit-code 65756e5 13e4e3f -- view services model tests
git diff 65756e5 13e4e3f -- launcher.pyw main_qt.py view_qt
git show 65756e5:view/tabs/chat_tab.py
git show 65756e5:view/tabs/general_tab.py
git show 65756e5:view/tabs/programs_tab.py
git show 65756e5:view/entrada_avatar.py
git show 65756e5:view/cuadro_rapido.py
git show 65756e5:view/avatar_widget.py
```

El inventario describe el comportamiento encontrado en el respaldo y marca las propuestas para integrarlo en Qt. Una acción se considera recuperada cuando se puede llegar a ella desde la interfaz nueva, responde al clic o atajo, llama al servicio correcto y muestra su resultado. Un botón visible, una señal declarada o una función conservada en Tk por sí solos no demuestran esa recuperación.

## 2. Superficies que deben coexistir

| Superficie | Comportamiento de referencia |
| --- | --- |
| Cuadro maestro | Controles globales, escucha continua, vistas de visibilidad, Preguntar, Inicio, minimizar, restaurar y cerrar. |
| Pestañas General, Programas y Chat | Cajones accesibles desde los bordes de la pantalla, con apertura y cierre. Menú de tamaño, posición y fijación. Posibilidad de ampliar y regresar al cajón. |
| Entrada compacta junto al avatar | Aparece al pasar el cursor, ofrece una petición breve y acciones contextuales. Se desplaza **con** el avatar. |
| Cuadro completo de Preguntar | Ventana flotante con editor, Chat/Código, Local/API, Simple/Constructor, adjuntos, actividad, proyecto y reanudación. **Zerai camina junto a esta ventana** cuando se abre o se mueve. |
| Globo de Zerai | Muestra respuesta o progreso junto a la figura. Ofrece cierre y acceso a la respuesta completa. Sigue a la figura. |
| Chat principal | Conversación, herramientas del chat, configuración de API y panel de actividad. Puede separarse y regresar a la pestaña con el mismo estado. |

El usuario puede completar una petición desde la entrada junto al avatar o desde Preguntar con la pestaña Chat cerrada. Chat, Preguntar y entrada compacta comparten sesión, proveedor por rol y ejecución. Cada superficie tiene su propósito y su geometría.

## 3. Inventario de la pestaña Chat

Referencia principal en [`view/tabs/chat_tab.py`](../view/tabs/chat_tab.py). Revisar `_construir_widgets`, `_abrir_menu_overflow`, `_abrir_menu_extra` y `enviar_turno`. Mantener el diseño de [`view_qt/tabs_qt.py`](../view_qt/tabs_qt.py), con las acciones accesibles en vista estrecha y ampliada.

### Barra superior

| Control anterior | Comportamiento que debe recuperar Qt |
| --- | --- |
| Estado del modelo | Indicador con Dormido, Despertando, Listo, Pensando, Investigando, Generando, Ejecutando herramienta, Esperando permiso, Reconectando, Interrumpido, Pendiente y Terminado. Los estados proceden de la ejecución real. |
| Escuchando | Indica la escucha continua y explica la palabra de activación en el tooltip. |
| ⚡ Despertar | Carga el modelo de chat local en memoria y muestra progreso o error. |
| 💤 Apagar | Descarga el modelo y actualiza su estado. |
| ⏹ Detener | Cancela la ejecución activa, guarda el estado recuperable y desbloquea el compositor. Se habilita durante el trabajo. |
| 🧹 Liberar RAM/VRAM | Invoca la liberación real de recursos y muestra el resultado. |
| 🔊/🔇 Voz | Habilita o silencia la voz sintetizada, guarda la preferencia y detiene la reproducción activa al silenciar. Mostrar el estado también al iniciar y al cambiar de perfil. |
| 🌐 API Chat | Cambia únicamente el rol Chat. Muestra el estado y lo sincroniza con Preguntar y el avatar. |
| 🧩 API Código | Cambia el rol Código, compartido por Simple y Constructor. Mantenerlo independiente de Chat. |
| ⚙ Configuración API | Acceso visible desde Chat al editor de proveedores y recursos. Puede estar en un menú accesible al reducir la ventana. |
| ⋯ superior | **Nuevo chat**, **Copiar chat completo**, **Regenerar última respuesta** y, cuando corresponde, **Volver a pedir permisos**. Copiar permanece disponible durante la generación y puede incluir el parcial visible. Nuevo/regenerar se controlan según la ejecución activa. |
| Sesiones | «＋ Nueva sesión» y sesiones existentes con etiquetas legibles. Seleccionar cambia la sesión real, recupera mensajes, proyecto, plan, pendientes y parcial. |
| Separar, volver a pestaña y ocultar | Mantener la mejora Qt de separar. Conservar conversación, posición de lectura, borrador, adjuntos, modo y actividad al cambiar de tamaño o superficie. |

Dar tooltip y nombre accesible a todos los orbes y botones de icono. Usar `setToolTip` y `setAccessibleName` con textos concretos y, cuando aplique, actualizados al cambiar el estado. Ejemplos: «Detener generación», «Silenciar voz de Zerai», «Proveedores de IA», «Mostrar actividad del agente», «Copiar chat completo». La barra debe envolver o usar un menú de desbordamiento cuando no quepa. **Enviar**, los selectores y los indicadores de modo y proveedor deben seguir legibles.

### Conversación y compositor

- El estado vacío tenía una bienvenida. Cada burbuja distingue usuario, asistente y sistema, con autor, hora y alineación. Conservar el ajuste de ancho, scroll y las actualizaciones de un mismo mensaje durante el streaming. El nombre del asistente proviene del perfil. Mantener la selección de texto que permite el renderer Qt.
- Acciones por mensaje del historial: copiar el texto exacto, repetir en voz alta con la voz/velocidad/tono/dinamismo configurados y editar el mensaje guardado. Regenerar usa la última petición y su modo/contexto. La copia completa usa los mensajes reales con hora/autor y el parcial visible si lo hay.
- Interpretar **todos** los bloques cercados de Markdown en orden, con lenguaje separado, saltos en blanco y sangría intacta. Cada bloque tiene **Copiar código**. Mostrar cercas abiertas como parciales; conservar el texto y mantenerlo copiable. Usar el análisis de bloques de [`view/markdown_view.py`](../view/markdown_view.py) y `model/code_editor.py` como referencia. El HTML de Qt debe escapar texto y mantener espacios. Ofrecer **Copiar Markdown** y **Ampliar** en la respuesta flotante.
- 📎 Adjuntar abre un selector múltiple. Aceptar arrastrar documentos e imágenes, mostrar chips, retirar cada adjunto y ofrecer vista previa de imagen donde correspondía. Permitir enviar solo adjuntos. El respaldo admite hasta ocho archivos y evita duplicar una ruta. Entre los formatos están PDF, DOCX, XLSX, Markdown, texto, CSV, JSON, archivos de código e imágenes PNG/JPEG/GIF/WebP/BMP. Resolver y leer los documentos con `utils/file_reader.py`. El argumento `texto_adjunto` contiene el **contenido** con el nombre del archivo. Usar la ruta relativa al proyecto cuando procede. Mostrar errores de lectura sin inventar contenido.
- Las imágenes usan `preparar_vision` y `analizar_imagen_elegida` del backend. El rol, modelo y capacidad deben respetar el perfil elegido. Local sigue sujeto al interruptor de visión local y a un modelo instalado. Ante proveedor incompatible, mostrar el motivo y una vía a Configuración API.
- 🎙 **Hablar ahora** inicia y termina la grabación manual y transcribe con el micrófono elegido. Recuperar estados de grabación y transcripción, y el diálogo de confirmación para dictado dudoso, con texto editable, **Enviar** y **Cancelar**. Las correcciones pueden alimentar el vocabulario.
- ➤ **Enviar** y Enter envían. Mantener los chips y el borrador hasta que el envío haya sido aceptado. Deshabilitar envíos simultáneos o definir explícitamente una sustitución que cancele el turno anterior; mantener Copiar chat disponible. Preguntar y la entrada compacta conservan Mayús + Enter para salto de línea.
- **⋯ de la entrada**, distinto del superior: Modo código, Código simple, Constructor, Buscar en internet (investigación), Enviar imagen…, Buscador de archivos… y Depurador de código…. El chip de Código deja visible el modo elegido y permite cambiarlo.
- **Depurador**: instrucción, lenguaje (`java`, `python`, `cpp`, `csharp`), editor para pegar código y Enviar a Zerai. También existía reparación rápida desde bloques. Encauzar la petición como revisión/solución copiable o Constructor según la intención elegida.
- **Enviar imagen…**: pregunta opcional, selector, vista previa y envío al proveedor compatible. El flujo de adjuntos puede compartir componentes con este diálogo.
- **Buscador de archivos**: carpeta y estado de indexado, árbol con nombre/tamaño/detalle, apertura de carpetas, copiar ruta, filtro rápido por nombre sin IA y consulta semántica (nombre, tipo, fecha o tamaño) con selector de modelo. Restaurar alcance y realimentación; el índice general queda fuera de las consultas internas normales del Constructor.
- **Investigación**: flujo dedicado con tema y estado, búsqueda, fuentes y resultado con estructura, citas y confianza cuando están disponibles. Copia del informe y apertura de enlaces según el renderer. Mantener el flujo con API explícita desde el avatar y Preguntar y la investigación configurada desde Chat. Abrir la página de Google con una consulta es otra acción.
- **Tarjetas de archivos y artefactos**: mostrar nombre, operación, diff cuando lo haya, abrir archivo/carpeta y vista de capturas. Resolver rutas en el proyecto de la ejecución para evitar abrir un archivo homónimo de otra sesión.

## 4. Qué significa cada modo y qué mostraba «Pensamiento»

### Modos

| Modo | Local | API | Contrato |
| --- | --- | --- | --- |
| **Chat** | Modelo local de conversación configurado. | Perfil del rol Chat. | Conversación y roleplay con nombre del usuario, personaje, personalidad y tono. Respeta la libertad del modelo local. Acciones básicas explícitas, como hora, clima o un control del equipo, mantienen su ruta propia y permisos cuando corresponda. |
| **Código → Simple** | Qwen Coder o el modelo de código local configurado. | Perfil del rol Código. | Explicar, escribir o revisar fragmentos. Devuelve Markdown copiable. Pedir Fibonacci permite comprobar que la salida está completa. El modo no modifica el proyecto. |
| **Código → Constructor** | Agente asistido con contexto acotado, archivos relevantes, acciones estructuradas y verificaciones. La aceptación integral local queda pendiente en el equipo de escritorio. | Agente que usa las capacidades del perfil, con herramientas nativas cuando son compatibles y protocolo textual cuando corresponde. | Inspecciona el proyecto, organiza el plan, cambia archivos, muestra diff y ejecuta las comprobaciones. Puede reanudar con el contexto guardado. |

En `65756e5` la entrada normal de las superficies pasaba `_interaccion=chat/simple/constructor` en la configuración capturada por turno. El valor booleano `modo_codigo` queda como compatibilidad para entradas antiguas. Para portar a Qt, pasar el modo explícito junto con el proveedor, perfil, carpeta, ID de sesión y adjuntos. Usar `RunContext.crear` en el controlador y entregarlo a `invocar_ia(..., ejecucion=run)`. Llamar a `actual()` en el hilo Qt no permite cancelar un contexto creado dentro del trabajador.

**Constructor en detalle.** Mantener el flujo de [`services/tools/bucle.py`](../services/tools/bucle.py) y [`services/ai_agent.py`](../services/ai_agent.py): conserva el objetivo original, prioriza la petición actual, localiza archivos/símbolos y contratos, selecciona evidencia dentro del presupuesto de contexto, planifica, aplica cambios pequeños y verifica con la receta del proyecto. Las herramientas reportan resultados concretos. Los diagnósticos reales vuelven al agente para que corrija. Agotar pasos, falta de progreso, cancelación o problema del proveedor deja un pendiente con estado recuperable. Consultas o auditorías que no requieren escritura pueden entregar su informe sin inventar cambios.

El entorno de proyecto conserva Python del entorno virtual, instalación de dependencias, descargas autorizadas, consola con códigos de salida, procesos/puertos, pruebas y artefactos. La verificación web usa Playwright y la de escritorio abre la app del proyecto, comprueba la ventana, captura y cierra. Puede realizar clics, teclado y aserciones, y pedir análisis visual si está disponible. Un fallo de arranque devuelve la salida real y puede activar rondas de reparación. Una prueba de sintaxis o la mera apertura de la ventana solo acredita lo que efectivamente comprobó.

### Capas de información que se veían durante el trabajo

1. **Estado resumido** en la píldora del chat y en Preguntar. «Pensando…» e «Investigando…» tenían animación de espera. El estado cambiaba con el trabajo, las herramientas, los permisos, la reconexión y el cierre.
2. **Burbuja de respuesta en vivo**. Se preparaba al iniciar y se actualizaba con el último snapshot, con marcador de herramienta cuando procedía. El protocolo crudo y los JSON de control se excluyen de la respuesta visible. El mismo parcial se reflejaba en Preguntar.
3. **Panel Agente Zerai** fijo al lado de la conversación. Control manual de mostrar/ocultar, detener, plegar y conmutar detalle de razonamiento. Estado, contador de tiempo, contexto/razonamiento, **Etapas** con checklist numerado, **Actividad** y **Archivos**. El plan aparecía al emitirlo y se restauraba al retomar. Mostrar herramienta y parámetros pertinentes, inicio, fin, duración, error, paso, diff y verificación; nunca enseñar secretos en la traza.
4. **Texto de razonamiento expuesto por el proveedor**. `on_reasoning_cb` recibe deltas aparte y acumula solo los del `run_id` actual. El panel mostraba el progreso y el tramo reciente cuando estaba visible. En proveedores que no exponen ese canal, mostrar fase, actividad y respuesta pública en curso con su etiqueta correspondiente. No atribuir contenido inventado a un pensamiento interno.
5. **Código y diffs durante el trabajo**. El panel mostraba lenguaje, líneas y tasa aproximada, resaltaba cambios y conservaba la salida al terminar; una cerca incompleta se indicaba como tal. Las tarjetas de archivos y capturas se podían abrir desde el panel. Referencias en [`view/tabs/panel_agente.py`](../view/tabs/panel_agente.py) y [`view/tabs/agent_trace.py`](../view/tabs/agent_trace.py).

### Continuidad, estado y permisos

- Conservar `ResultadoGeneracion`, motivo de cierre, uso, texto, razonamiento expuesto y llamadas. `services/api_client.py` reúne SSE fragmentado y argumentos por llamada. `services/continuation.py` y el bucle manejan límite de tokens, razonamiento sin respuesta, desconexión, salida vacía, rechazo y cancelación. Hacen reintentos acotados, unen texto sin repetir y evitan ejecutar llamadas truncadas. Mantener el tratamiento de DeepSeek cuando agota el presupuesto pensando y la información real del error.
- Mantener plan, objetivo original, archivos, verificación, respuesta parcial y pendientes en los checkpoints de `services/session_checkpoint.py`. Al retomar, conciliar el disco y las operaciones en vuelo. Una escritura sin resultado confirmado se inspecciona antes de repetir. Una prueba pendiente de escritorio puede reproducirse al iniciar la reanudación.
- La GUI conserva el objeto de ejecución, usa colas/señales de Qt y verifica `run_id` en texto, razonamiento, traza, permisos, resultado y eventos de voz. Cerrar, cancelar o cambiar de sesión invalida las actualizaciones tardías. El historial y la carpeta se toman de ese turno, no de lo que muestre el selector después.
- **Autorizar**, **Autorizar todo** y **Denegar**. Presentar herramienta y detalles efectivos: comando, directorio, fuente de captura, alcance, lista de acciones o dispositivo. Autorizar todo aplica a la pareja carpeta/sesión activa, dura en memoria y se puede revocar en ambos menús. Cerrar, cancelar, vencer el plazo o cambiar de sesión debe despertar al trabajador con denegación. Reutilizar `services/confirmaciones.py`, `services/tools/permisos.py` y los ejecutores con confirmación interna. Revisar las llamadas directas del menú Qt para que las acciones sensibles utilicen la ruta autorizada.
- La revisión visual humana es opcional en recursos del agente. Si se habilita, el diálogo presenta la captura de esa ejecución y permite aprobar o pedir cambios con un motivo. Las pruebas, capturas y diagnósticos propios del agente siguen formando parte del Constructor.

## 5. Configuración API y recursos

Portar el contenido de [`view/api_settings.py`](../view/api_settings.py) y [`view/agent_settings.py`](../view/agent_settings.py) a diálogos PySide6, reutilizando `model/provider_config.py` y `model/runtime_settings.py`.

- Selector y nombre de perfil; crear otro proveedor escribiendo un nombre nuevo. URL base compatible con OpenAI, clave enmascarada, requisito de clave configurable, modelos Chat/Código/Visión, ventana de contexto, máximo de salida, timeout y parámetro de tokens compatible. Preservar perfiles existentes y endpoints locales que admiten uso sin clave.
- Capacidad visual automática/activada/desactivada; herramientas nativas auto/sí/no; parámetros adicionales JSON validados; proveedor asignado independientemente a Chat, Código y Visión.
- Modos activos de API para Chat, Código, clima, reacciones e investigación. **Guardar perfil**, **Probar conexión** y listado opcional de modelos. Pruebas asíncronas, estado visible y errores accionables. Invalidar clientes cuando cambie el perfil y mantener inmutable una generación en curso.
- Recursos locales: URL Ollama, contexto de Chat y Código, tokens por cambio, lote de inferencia, caché adicional, pasos locales y API, solo CPU, clasificación de intención ambigua, acciones de código guiadas por JSON, revisión visual y visión local. Visión local desactivada inicialmente en este equipo. Conservar presupuestos, validaciones y aplicación al siguiente turno.
- El selector de proveedor del Chat y el botón del cuadro usan una sola fuente de verdad por perfil/rol. Al pasar de Chat a Código deben reflejar la preferencia del otro rol. Cambiar Local/API se hace visible antes de enviar, con espacio para ambos textos. Verificar el modelo que recibió la llamada mediante un stub o el registro del backend, además de revisar la etiqueta.

## 6. Inventario de la pestaña General

Referencia principal en [`view/tabs/general_tab.py`](../view/tabs/general_tab.py). Construir secciones con scroll. Qt ya ofrece parte de Perfil, Avatar e Identidad. Conservar el scroll del panel y ampliar el contenido siguiendo esta tabla.

| Sección | Controles y conducta de `65756e5` | Integración y prueba |
| --- | --- | --- |
| Perfil activo | Selector con activación real. **Nuevo**, **Duplicar** y **Eliminar**, diálogos de nombre, avisos. Nuevo hereda datos del usuario, voz y micrófono con `crear_perfil_heredando`. Duplicar copia la configuración. Impedir borrar el único perfil. | Usar `establecer_perfil_activo` y recargar datos de General, avatar, voz, Programas y opciones de proveedor. Probar alternar entre dos perfiles de prueba con datos distintos. |
| Avatar | Elegir avatares instalados. Texto que explica la carpeta y los archivos por capas: cuerpo, fondo de ojos, pupilas y bocas. Slider **Tamaño del avatar**, 55–160 %, valor visible. Persistencia al soltar y aplicación en pantalla. | `avatar_escala` se guarda como factor (`1.0` = 100 %), con normalización al leer perfiles existentes. El slider Qt puede usar enteros como representación visual. Convertir una sola vez. Cargar el factor y el avatar real del perfil. |
| Identidad | Nombre de la IA, tu nombre, sexo/género gramatical del asistente y usuario, editor de personalidad, tono de respuesta. | Mantener campos y persistencia. Confirmar que el nombre y el tono llegan a un turno nuevo, incluido roleplay, y que el cambio de perfil actualiza los controles. |
| Mensajes automáticos | Textos para acción completada, batería baja y recordatorio. | Guardar `mensaje_exito`, `mensaje_bateria` y `mensaje_recordatorio`. Verificar el mensaje local inmediato y las alertas en la interfaz/voz cuando corresponda. |
| Voz de la IA | Selector de voces offline Piper, **Actualizar voces**, advertencia de voces incompletas, **Reparar**, estado de instalación y progreso. Archivos por voz `.onnx` y `.onnx.json`. | Usar `services/voice/voice_output.py` y `services/voice/voice_model_downloader.py`. Escaneo, descarga y reparación en trabajador, feedback en Qt y selección persistida. Mantener voces instaladas por el usuario. |
| Tono y velocidad de voz | **Velocidad** de 0,5× a 2,0×, **Tono** de −6 a +6 semitonos, **Dinamismo** de 0 a 1,5, valor de cada deslizador y **Probar voz**. Aviso de FFmpeg cuando falta para el tono. | Guardar `voz_velocidad`, `voz_tono`, `voz_dinamismo`, `voz_tts`. Hacer audible la prueba con el dispositivo de salida y la voz elegida. Aplicar la misma configuración a respuestas y a Repetir. |
| Escucha continua | Interruptor, explicación nombre + petición, sensibilidad Baja/Media/Alta, palabra propia opcional con botón de guardar y palabra efectiva (nombre de la IA cuando el campo queda vacío). | Restaurar el listener con `services/voice/wake_word.py`, sincronizar icono del maestro y píldora del chat. El micrófono manual es otra función. |
| Pruebas de voz de entrada | **Probar micrófono (4s)** con nivel/RMS y transcripción. **Probar activación (10s)** con estados y diagnóstico. | Probar con micrófono de prueba o fuente aislada. Indicar falta de señal/modelo y detener el trabajo al cerrar. |
| Micrófono de entrada | Selector del dispositivo y opción predeterminada, actualizar dispositivos, dispositivo en uso, nivel de audio, aviso de falta de señal o micrófono virtual. | Usar el dispositivo elegido en grabación, escucha continua y perfil de voz. Aplicar el cambio de forma asíncrona y actualizar estado. |
| Carpeta de trabajo (Archivos) | Campo de ruta, **Examinar…** y confirmación al guardar. Carpeta de operaciones de archivos y de proyecto según el flujo. | Mantener `ruta_archivos`, el selector de proyecto en Preguntar y el aislamiento por ejecución. Seleccionar otra carpeta después de enviar conserva la carpeta del turno en curso. |
| Perfil de voz (micrófono) | **Configurar mi voz**, grabación de muestra, estado y resultado. Sirve para identificar al usuario en comandos de voz. | Recuperar la ruta de grabación de referencia. Separar claramente esta muestra del selector de voz sintética. |
| Vocabulario aprendido | Lista, **Actualizar lista**, campo para palabra nueva, **Agregar** y eliminar entradas. Incorporación de nombres y palabras corregidas durante el dictado. | Reutilizar `vocabulario_extra` y la integración de voz existente. Probar agregar, refrescar, eliminar y que el reconocimiento reciba el vocabulario. |
| Memoria personal | **Lo que recuerda de ti**, **Actualizar lista**, clave/valor, **Agregar dato** y eliminar cada dato. | Usar el servicio de memoria que ya emplea el chat. Probar con datos ficticios y verificar persistencia y borrado. |
| Guardado y avisos | **Guardar cambios**, estado temporal, recarga del perfil y actualización de las preferencias dependientes. | La UI Qt puede separar guardado inmediato de deslizadores y guardado explícito. Cada control debe tener realimentación y conservar sus datos al reiniciar. |

### Ajustes adicionales accesibles desde el escritorio

- **Ajustes del avatar** en Preguntar: importar GIF, importar carpeta de sprites, vista previa, escala, movimiento reducido y **Usar avatar**. Leer avatares de la carpeta de datos del usuario y los recursos distribuidos. Conservar el formato antiguo por capas y los manifiestos de Zerai Mini. Importar una variante no requiere sustituir el avatar original.
- **Personalizar interfaz** en el maestro y los menús: selector de tema, acrílico de Windows, transparencia, tamaño de pestañas y velocidad de animación. **Tema y atajo**: tema y atajo global de Preguntar, con validación, aviso de colisión y persistencia.
- El respaldo tenía Frutiger Aero, Aero Dark, Aero Violet, Morado, Aero azul, Oscuro minimalista y Personalizado. Mantener el motor visual Qt para las variantes y resolver las preferencias existentes mediante mapeo explícito o temas equivalentes. Recuperar **Personalizado** con `tema_personalizado.json` sobre un estilo base, propuesta de colores con API, contraste, vista previa, **Aplicar**, **Deshacer** y **Restaurar paleta base**. Referencias en [`view/dialogo_personalizacion.py`](../view/dialogo_personalizacion.py), [`view/personalizado_panel.py`](../view/personalizado_panel.py) y `model/paleta_usuario.py`.
- Al cambiar tema deben actualizarse maestro, pestañas, paneles, botones, burbuja, cuadro, controles y diálogos ya abiertos. Mantener el borrador y las ejecuciones. El deslizador de transparencia debe cambiar el efecto real. Medirlo con una captura antes y después.

## 7. Inventario de la pestaña Programas

Referencia en [`view/tabs/programs_tab.py`](../view/tabs/programs_tab.py) y `model/config_manager.py`.

1. **Agregar nuevo programa**: nombre corto/alias y ruta. Ejemplos visibles como Godot, Edge y Discord. **Examinar…** selecciona ejecutable y sugiere el nombre del archivo si el alias está vacío. Qt ya admite seleccionar `.lnk`; puede conservarse si la ejecución lo admite.
2. **Agregar Programa**: requiere ambos campos y ruta existente. Muestra error en caso de dato incompleto o ruta inválida, y éxito con el alias. Guarda por perfil mediante `agregar_programa` y actualiza la lista sin reiniciar.
3. **Programas configurados**: lista desplazable, ordenada, con inicial/avatar de fila, alias **y ruta completa legible**, más **Eliminar** por entrada. Mostrar «Aún no has agregado ningún programa» en el estado vacío. Eliminar quita el alias, conserva el ejecutable y refresca.
4. **Uso posterior del alias**: el alias lo consume el asistente para abrir programas, además de la acción de Windows «Abrir programa». Mantener la confirmación con objetivo concreto y respetar el perfil seleccionado. La pestaña de referencia era un administrador de alias. La acción de apertura estaba en el asistente y las utilidades.
5. Al cambiar de perfil, refrescar automáticamente. Probar una lista larga en el panel estrecho, una ruta con espacios, un alias con ruta que no existe y una apertura autorizada de un programa de prueba.

## 8. Maestro, pestañas, avatar y seguimiento

### Cuadro maestro y pestañas

Tomar como referencia [`view/app_window.py`](../view/app_window.py), en especial `_construir_boton_maestro`, `_menu_minimizar`, `_construir_avatar`, `_cambiar_vista` y `CajonDeslizante`.

- **Micrófono** para pausar/reanudar escucha continua, con icono/tooltip que explique el estado. El maestro se puede arrastrar. Doble clic en el orbe central alterna avatar. Flechas anterior/siguiente navegan por las vistas.
- **Minimizar todo** y **Minimizar solo este cuadro**. En el menú contextual del primero: solo maestro, todo menos avatar, todo incluido avatar, restaurar, personalizar. El maestro reducido se recupera desde su orbe/píldora. Restaurar devuelve los controles y las superficies según el estado. Cerrar detiene escucha, trabajo y timers y libera recursos.
- **Preguntar** abre el cuadro completo y enfoca su editor. **Inicio** devuelve a Zerai a su posición inicial y guarda la posición. Dejar separación visible entre botones.
- El respaldo tenía cuatro estados en `_cambiar_vista`. Orden: (0) pestañas y avatar, (1) pestañas con avatar oculto, (2) pestañas y avatar ocultos, (3) avatar visible con pestañas ocultas. El tercer avance desde 0 entra a la vista centrada en el avatar. En esa vista el maestro se atenúa al apartar el cursor y se vuelve sólido al pasar sobre él. Aplicar la opacidad a la ventana Qt del maestro; su avatar y cuadro conservan su propia opacidad.
- **Maestro compacto**: la rama Qt auditada llama a `resize(250, 210)` aunque el contenido ocupa bastante menos en altura. Ajustar al `sizeHint()` del layout una vez medido, con márgenes compactos y una fila de acciones cómoda. No usar el espacio sobrante para ocultar controles. Todos los orbes/píldoras tienen tooltip. Los orbes nuevos `play` y `gear` deben hacer su acción explicada; si reemplazan un control, asegurar la equivalencia en el inventario.
- Cajones de General, Programas y Chat en sus bordes. Menú de clic derecho con tamaños Pequeña, Mediana y Grande, mover a izquierda/derecha/abajo, fijar/desfijar, abrir/cerrar. Recuperar los botones de ampliar/restaurar y de cerrar cada cajón. La vista ampliada permite trabajar cómodo y vuelve al cajón conservando estado.
- Al iniciar, comprobar disponibilidad de Ollama para los roles locales sin bloquear la GUI, reflejar problemas de dependencias, activar escucha si está configurada y preparar la integración con Docker/Piston según la configuración. La UI sigue disponible si el motor local falla. Al cerrar, recuperar los pasos de `_cerrar_aplicacion`: cancelar, cerrar superficies y atajos, detener procesos registrados y cerrar el navegador de trabajo.

### Avatar y límites de pantalla

Referencias en [`view/avatar_widget.py`](../view/avatar_widget.py), [`view/sprite_avatar.py`](../view/sprite_avatar.py) y `model/avatar_assets.py`. En Qt se implementa en [`view_qt/avatar_qt.py`](../view_qt/avatar_qt.py).

- **Centralizar todos los movimientos** en un método de colocación que calcule el rectángulo permitido. El Tk anterior limitaba x/y en `_ubicar`. En Qt seleccionar pantalla según puntero o rectángulo de referencia, usar `QScreen.availableGeometry()` y coordenadas globales lógicas, con origen real del monitor. Ajustar el avatar completo dentro del área. Si la figura no cabe a la escala elegida, limitar su tamaño efectivo o indicar el ajuste. Aplicar también al restaurar posición, escalar, iniciar, animar, mover de monitor y cambiar geometría/DPI. Probar un monitor con origen negativo y barra de tareas a un lado.
- **Guardar posición por perfil** al terminar un arrastre del usuario y al usar Inicio. Una caminata temporal junto a Preguntar no debe sobrescribir la posición elegida. Al escalar, conservar el pie como ancla cuando haya espacio. Si desaparece un monitor, recolocar.
- Restaurar avatar por capas, GIF, sprites/atlas, caché acotada de frames, posición y escala, mirada, parpadeo, boca sincronizada con voz y gestos. Usar el frame de mirada del manifiesto y mantenerlo una vez completado para izquierda/derecha. Los gestos que requieren parpadeo conservan sus ciclos. En Qt conviene comparar `(acción, lado, frame)`, ya que dos direcciones pueden tener el mismo número de frame y requerir un pixmap distinto. Limitar FPS y pausar al ocultar. Movimiento reducido conserva la colocación funcional.
- Gestos conservados en el respaldo: reposo, caminar, abrir, hablar, código, saludo, búsqueda, ordenar, volumen, éxito, error y molestia. Para volumen, acercarse a la zona de la barra del sistema. Para ordenar o acompañar una ventana, elegir un lateral libre de esa ventana. Usar el manifiesto existente y un gesto de respaldo cuando falte un recurso.
- **Globo de respuesta/progreso** asociado al personaje, con posición limitada, legibilidad, cierre y acceso a ampliar. Respuestas breves visibles ahí, códigos y diffs completos en Preguntar. Voz y globo deben poder funcionar de forma independiente. Emitir señales Qt para cambios que nacen en trabajadores de voz y de agente.

### Movimiento A · la entrada compacta sigue al avatar

Referencia en [`view/entrada_avatar.py`](../view/entrada_avatar.py), `actualizar_hover`, `_rect_avatar`, `_colocar` y `mostrar`.

1. Pasar sobre la silueta visible muestra una burbuja discreta, redondeada, con contorno transparente y el tema activo. Aparece sin tomar el foco de la app que el usuario esté usando. Un clic posterior permite escribir. Usar límites de la figura, incluyendo transparencias del sprite donde se pueda.
2. Ubicar a la derecha de Zerai cuando quepa, a la izquierda cuando falte espacio y limitar x/y al área de trabajo. El mismo posicionamiento se actualiza cuando **se arrastra el avatar**, camina, cambia de tamaño o cambia de monitor. El globo también se recoloca. En Qt conectar una señal de geometría del avatar o su `moveEvent`/`resizeEvent` a la colocación del overlay. `quick_show` por sí sola solo calcula una posición al abrir.
3. Pasar el cursor del avatar al editor sin que desaparezca. Dar una breve tolerancia al cruzar el espacio entre ambos. Al salir del avatar y de la burbuja, plegarla aunque tenga un borrador o el menú desplegado. El borrador reaparece en el siguiente hover. Evitar que Esc o × la vuelvan a abrir de inmediato mientras el cursor siga sobre la figura.
4. Editor de una línea inicial que crece hasta seis y después desplaza internamente. Al crecer aparece **×** y se mantiene mientras se escribe. **Enter** envía, **Mayús + Enter** inserta línea, **Esc** y **×** pliegan conservando borrador.
5. El hover muestra solo el editor y **×**. El primer clic derecho sobre Zerai despliega opciones debajo y el segundo vuelve al campo compacto. Ambos estados se pliegan cuando el cursor sale. **Chat/Código** y **API/Local** se muestran en las opciones. Código desde la burbuja usa **Simple**. **Preguntar** lleva el borrador al cuadro completo. Doble clic también puede abrir Preguntar.

### Movimiento B · Zerai acompaña al cuadro completo

Referencia en [`view/cuadro_rapido.py`](../view/cuadro_rapido.py), `mostrar`, `ocultar`, `_al_mover_ventana`, `_seguir_con_avatar`, y `view/avatar_widget.py::caminar_junto_a`.

1. **Preguntar**, doble clic en el avatar o **Ctrl + Alt + Espacio** abren el cuadro completo. El atajo es global, configurable, y alterna mostrar/plegar. Abrir guarda la posición anterior del avatar, muestra el editor y le da foco. Zerai camina hacia el lateral libre del cuadro y hace el gesto de apertura.
2. Mover **el cuadro completo** actualiza el destino de Zerai. El respaldo agrupaba cambios de posición en un plazo de unos 160 ms, escogía lado y alineaba cerca del borde inferior del cuadro. En Qt usar `moveEvent` con `QTimer` de disparo único, reusar la animación y limitar los dos rectángulos a la pantalla. Filtrar eventos de resize si la posición y el destino no cambiaron.
3. Si el usuario **arrastra a Zerai** mientras escribe en una superficie anclada a ella, la entrada compacta o el compositor en modo anclado se recoloca con la figura. Si el cuadro completo queda en modo independiente, al volver a moverlo toma el control del destino del avatar. Mantener una sola dirección de seguimiento por evento (arrastre de avatar → overlay anclado; arrastre del cuadro completo → destino de Zerai). Evitar un bucle de movimientos recíprocos y que la animación interrumpa un arrastre manual.
4. Plegar cancela el seguimiento pendiente y, cuando corresponde, devuelve a Zerai al punto que tenía antes de abrir. Con movimiento reducido el avatar puede colocarse directamente en el destino. El borrador, adjuntos y resultados se conservan. Cerrar el chat principal no debe cerrar el cuadro ni impedir usarlo.
5. El cuadro completo tenía **Ajustes**, **Plegar**, editor multilínea, **Chat/Código**, **API**, **Simple/Constructor**, **Acciones**, **Adjuntar…**, **Enviar** y **Detener**. En Constructor mostraba carpeta, **Proyecto…**, **Sesiones**, **Reanudar**. Al responder ofrecía **Copiar Markdown**, **Ampliar**, **Actividad**, **Plegar respuesta** y copia exacta por bloque. Paneles de acciones incrustados permitían volver al compositor. Replicar capacidades dentro del diseño Qt.

### Puntos de integración en Qt

| Evento | Dueño del movimiento | Cambio que debe producir |
| --- | --- | --- |
| Hover sobre avatar | Avatar | Mostrar editor compacto con geometría derivada de la figura. |
| Arrastre o animación del avatar | Avatar | Recolocar entrada y globo. Si el cuadro está anclado a la figura, moverlo sin programar una caminata de vuelta. |
| Abrir Preguntar desde el maestro o el atajo | Cuadro completo | Mostrar y enfocar, guardar posición previa y emitir un destino de caminata para Zerai. |
| Arrastrar Preguntar por su cabecera | Cuadro completo | Recalcular el lateral libre y actualizar el destino de la animación con un timer cancelable. |
| Inicio, plegar o ocultar | Controlador de ventanas | Cancelar seguimiento y aplicar el destino correspondiente. Conservar el borrador y recolocar los overlays visibles. |

Para limitar un rectángulo en Qt, usar el mínimo del área en cada eje y como máximo el extremo exclusivo del área menos el tamaño de la ventana. Si el tamaño supera el área, ajustar el tamaño primero. Para elegir lateral, evaluar candidatos a derecha e izquierda usando la figura o cuadro completos, preferir el que quepa y ajustar el candidato si ambos rebasan. Reutilizar ese cálculo para hover, globo y destino de caminata. Mantener separado el estado de geometría temporal y el de posición persistida.

## 9. Acciones del avatar y utilidades

Restaurar la jerarquía de [`view/entrada_avatar.py`](../view/entrada_avatar.py), [`view/cuadro_rapido.py`](../view/cuadro_rapido.py) y [`view/menu_local.py`](../view/menu_local.py). En vista compacta mostrar pocas opciones contextuales y un nivel «Más acciones». El catálogo completo permanece accesible sin exigir que el usuario abra Chat.

| Entrada | Función y resultado |
| --- | --- |
| Chat → **Volumen** | Escribir en el mismo campo. `40` fija el 40 %, `+10` o `-10` ajustan puntos, y una petición explícita de volumen también se puede interpretar. Enter aplica al dispositivo predeterminado y muestra el nivel. Limitar a 0–100 y conservar la entrada inválida. El panel completo permite elegir dispositivo. Abrir configuración de sonido es una acción distinta. |
| Chat → **Mirar pantalla** | Escribir una pregunta, conservar el objetivo de ventana obtenido antes de dar foco a Zerai, identificar fuente y proveedor, mostrar Autorizar/Cancelar, capturar y entregar análisis. |
| **Opciones de pantalla** | Ventana activa, monitor o escritorio completo, **Capturar y analizar**, **Seguir 60 s** y **Detener**. Sesión visible, hasta 60 segundos por activación, máximo una captura cada tres segundos, una inferencia a la vez y omisión de imágenes idénticas. Validar archivo y capacidad, mostrar errores. [Referencia](../view/pantalla_panel.py). |
| Código → **Revisar archivo** | Abre Preguntar en Simple y selecciona el archivo que se va a leer. |
| Código → **Constructor** | Abre Preguntar en Constructor, conserva borrador, muestra proyecto y permisos. |
| Código → **Investigar con API** | Usa el tema escrito, ejecuta investigación con el perfil de Código y presenta fuentes e informe sin cambiar la preferencia del resto de mensajes. |
| **Archivos** | Buscar archivos, abrir carpeta elegida, ordenar y recuperar carpetas, crear Excel. Buscar puede filtrar por nombre, tipo, fecha o contenido según el flujo; mostrar resultados copiables y abrir ubicación. |
| **Ordenar carpeta** | Elegir carpeta y escribir reglas, vista previa, validar rutas y colisiones, guardar inventario inicial JSON y registrar cada movimiento. **Aplicar**, **Conservar**, **Deshacer** y recuperar un diario tras reiniciar. Mostrar conflictos de cambios externos. [Panel](../view/orden_panel.py) y [diario](../services/orden_carpetas.py). |
| **Sistema** | Volumen, diagnóstico de RAM/disco/procesos/puertos/conectividad/Git según alcance, administrador de tareas y adaptadores. |
| **Configuración de Windows** | WiFi, Bluetooth, batería, pantalla, sonido, Windows Update, modo avión, aplicaciones, fecha y hora, almacenamiento, privacidad y cuentas. |
| **Adaptador de red / Reconectar** | Elegir adaptador y mostrar efecto. Guardar estado al desactivar y ofrecer **Reconectar** local aunque la API ya no esté disponible. Respetar elevación de Windows. |
| **Internet** | Búsqueda directa en Google con la consulta del usuario e investigación con API como operación separada. |
| **Herramientas** | Recordatorios, pantalla, CMD literal, liberar memoria del modelo e instalar/activar Quality Gate (Docker) según disponibilidad y permisos. |
| **Abrir programa / preparar espacio** | Revisar alias, aplicación y carpeta antes de abrir. Una propuesta API pasa por validación de acción y parámetros. |
| **CMD literal** | Mostrar el comando exacto y la carpeta antes de ejecutar, resultado, salida de error, código de salida, plazo y Detener. Conservar PowerShell en los flujos que ya lo usan. |
| **Ajustes** | Avatar, tema y atajo, personalización de interfaz, y revocación de permisos cuando corresponda. |

El [panel de acciones](../view/acciones_panel.py) ofrecía **Proponer con API**, **CMD literal**, **Buscar nombre**, **Abrir programa**, **Diagnóstico**, **Volumen**, **Adaptador de red**, **Recordatorio** y **Reconectar**. Tiene selector de carpeta/dispositivo donde aplica, vista previa de acción, permiso, cancelar, salida copiable y apertura de ubicación. Reusar [`services/windows_actions.py`](../services/windows_actions.py) y el registro; limitarse a propuestas validadas con sus parámetros concretos. Preservar la confirmación para acciones sensibles y el caso de volumen explícito aceptado desde el propio campo con Enter.

### Catálogo del backend de referencia

El registro de `65756e5` tiene **55 declaraciones de herramientas** en [`services/tools/catalogo.py`](../services/tools/catalogo.py). La cifra de 42 del README describe un momento anterior. Los nombres siguientes corresponden al respaldo auditado. El catálogo se expone según el modo, los permisos y las capacidades del proveedor.

| Área | Herramientas |
| --- | --- |
| Archivos del proyecto | `leer`, `listar`, `crear`, `editar`, `agregar`, `mover`, `mkdir`, `eliminar`, `buscar`, `localizar`, `simbolos`, `buscar_archivos`. |
| Ejecución, entornos y datos | `verificar`, `ejecutar_python`, `ejecutar`, `procesos_agente`, `entorno`, `instalar`, `descargar`, `probar`, `sql_ejecutar`. |
| Equipo y UI | `procesos`, `info_sistema`, `finalizar_proceso`, `capturar_pagina`, `capturar_pantalla`, `ui_web`, `ui_escritorio`. |
| Memoria, tareas, datos actuales | `memoria_leer`, `memoria_guardar`, `tarea_crear`, `tarea_listar`, `hora`, `clima`. |
| Internet y recursos | `buscar_web`, `leer_web`, `buscar_imagenes`. |
| Plan y notas | `plan`, `plan_marcar`, `plan_eliminar`, `plan_leer`, `notas_guardar`, `notas_leer`. |
| Acciones de escritorio | `volumen`, `abrir_carpeta`, `abrir_programa`, `abrir`, `red`, `diagnosticar`, `recordatorio`, `excel`, `organizar_archivos`, `control_sistema`, `investigar`, `buscar_archivo`. |

Mantener una validación de parámetros común para herramientas textuales y nativas. Mostrar denegación, cancelación, timeout, fallo y éxito como resultados distintos. Mantener sugerencias ante nombres inválidos. Los artefactos de la herramienta se vinculan con su ejecución y proyecto. Los botones de utilidades reutilizan servicios deterministas cuando la petición no necesita un modelo.

## 10. Plan de restauración para OpenCode

### Fase 1 · Controlador de turnos y correcciones inmediatas

1. Trabajar sobre `CambioUI`, usando los widgets de `view_qt` y el motor visual actual. Inventariar las señales conectadas y extraer las que deban compartir Chat, entrada compacta y Preguntar.
2. Corregir el botón Local/API con `setText` y `update` cuando corresponda al pintado personalizado. Darle ancho basado en su texto, tamaño mínimo y `sizePolicy`. Cargar las preferencias actuales y volver a leerlas al cambiar de rol/perfil. Hacer que el selector de Chat afecte el envío. Probar ambos roles con un proveedor simulado.
3. Crear un controlador de turno que reciba modo explícito, backend, carpeta, sesión y adjuntos y cree un `RunContext`. Pasar callbacks con ID a Qt. Conservar el objeto para Detener y filtrar señales tardías. Portar preparación de adjuntos y distinguir los tres modos.
4. Corregir la altura del maestro, separación de Preguntar/Inicio y tooltips. Añadir Configuración API a Chat y restaurar el menú superior con Copiar chat disponible durante streaming.
5. Portar selección real de sesiones, persistencia y permisos con detalles, autorización única/total y cancelación. Prueba mínima de dos turnos y de detener y reenviar.

### Fase 2 · Avatar, entrada compacta y Preguntar

1. Implementar el método común de límites de pantalla y señales de geometría. Probar extremos, cambios de tamaño y monitores antes de habilitar el seguimiento.
2. Crear una burbuja Qt compacta junto al avatar, con editor expandible, foco bajo demanda, borrador y menú contextual. Conectar movimiento A y globo.
3. Portar cuadro completo con contenido y modo dinámicos, atajo global, foco y borrador. Conectar movimiento B, retorno al plegar y posicionamiento del modo anclado. Confirmar ambas direcciones de movimiento sin realimentación.
4. Integrar importación, escala y posición de avatar y gestos, estado de voz, modo de movimiento reducido y pausa del timer. Restaurar vistas de visibilidad, maestro reducido y retorno a Inicio.

### Fase 3 · Paridad de los paneles y utilidades

1. Completar Chat, Markdown y las acciones de ambos menús. Renderizar actividad estructurada, pensamiento cuando lo exponga el proveedor, progreso, diffs y capturas.
2. Portar el editor API y recursos del agente, además de General con todas sus secciones de voz, micrófono, memoria, carpeta y perfiles. Completar Programas con validaciones y una lista utilizable.
3. Conectar menús y paneles de Windows, pantalla, orden reversible y reanudación de diarios. Probar autorización y denegación con dobles de servicio antes de acciones sobre el equipo.
4. Integrar personalización y temas en el motor Aero, incluida la paleta por JSON. Verificar ventanas abiertas, estado de los controles y contraste en todos los temas.

### Fase 4 · Constructor real y entrega

1. Con un proyecto de prueba, enviar desde Preguntar con Chat cerrado. Probar flujo local simple de Fibonacci y un proyecto real con API. Comprobar que Simple no cambia archivos y que Constructor crea o edita, muestra diff, ejecuta pruebas y entrega artefactos.
2. Validar continuación por corte, salida vacía, reconexión y cancelación con proveedor simulado. Probar una edición real con API y reanudar desde el mismo checkpoint. Confirmar que no se repiten escrituras confirmadas o inciertas.
3. Para escritorio, reproducir un error de lanzador y corregirlo en el mismo turno. Probar la interacción, aserción, captura y cierre. Para web, verificar recorrido real, cambios, persistencia y consola. Si el entorno omite una prueba, registrar el motivo.
4. Ejecutar regresión de backend y recorridos PySide6. Adjuntar resultados por sección y capturas de General, Programas, Chat, maestro compacto, hover, Preguntar y seguimiento, en vista estrecha y ampliada.

### Matriz mínima de aceptación

| ID | Prueba | Resultado verificable |
| --- | --- | --- |
| Q01 | Iniciar desde el acceso directo. | Se usa Qt y se ven los temas nuevos. Los iconos tienen tooltip y nombres accesibles. Maestro sin hueco inferior innecesario. |
| Q02 | Hover, mover avatar, pasar al campo, escribir más de seis líneas, plegar y reabrir. | Sigue la figura y permanece en pantalla. El hover preserva el foco ajeno. Se conserva el borrador y el scroll interno. |
| Q03 | Abrir Preguntar por botón, doble clic y atajo; arrastrarlo a dos lados. | Zerai camina al lado disponible, sigue el cuadro, no se sale y retorna al plegarlo. |
| Q04 | Arrastrar avatar hacia cuatro bordes y entre monitores; ajustar escala. | La figura permanece visible y la ubicación y escala sobreviven al reinicio. Probar escala de Windows de 125 %. |
| Q05 | Clic derecho en Zerai y vistas del maestro. | Menú compacto contextual. Tercer avance oculta pestañas y recupera avatar. El maestro cambia de opacidad con hover. |
| Q06 | Cambiar Local/API en Chat y Código desde las tres superficies. | Estado sincronizado por rol. La llamada usa el modelo correspondiente y un cambio posterior no afecta el turno en curso. |
| Q07 | Abrir Configuración API, guardar dos perfiles y probar conexión. | Se respetan Chat/Código/Visión, credenciales enmascaradas, endpoint local opcional y los recursos de agente. |
| Q08 | Chat con identidad, Código Simple y Constructor desde el cuadro. | Roleplay con identidad del perfil; Markdown completo copiable; Constructor muestra proyecto, actividad, diff y prueba. |
| Q09 | Enviar dos bloques y una cerca parcial; copiar bloque y chat durante streaming. | Copia exacta sin etiqueta de lenguaje dentro del código, sin perder líneas, y parcial visible. |
| Q10 | Arrastrar documentos e imagen; retirar uno y enviar. | Se usa el contenido y el proveedor visual válido, sin enviar el adjunto retirado. |
| Q11 | Detener, cambiar sesión, reabrir y reanudar. | Sin señales de trabajadores anteriores. Contexto, conversación, permisos y operaciones se asignan a su sesión. |
| Q12 | Denegar, Autorizar y Autorizar todo; cambiar de sesión. | Solo se ejecutan las acciones aprobadas. Se ven los parámetros reales. La autorización total se puede revocar. |
| Q13 | Abrir General, cambiar perfil y probar voz, micrófono y activación. | Los campos se actualizan. Se conservan voz, tono, dinamismo, velocidad, dispositivo, vocabulario, memoria y carpeta. |
| Q14 | Agregar/retirar programa, validar ruta inexistente y abrir alias autorizado. | Lista desplazable con rutas y estado correcto, persistencia por perfil. |
| Q15 | Volumen, pantalla, CMD, búsqueda y orden reversible. | Volumen informa nivel; pantalla pide permiso; CMD informa código; búsqueda muestra resultados; orden restaura desde el diario. |
| Q16 | Cambiar tema con ventanas abiertas y una petición escrita. | Colores y efectos se actualizan; el borrador y el funcionamiento se conservan. Personalizado puede aplicarse, deshacerse y restaurarse. |
| Q17 | Constructor API con fallo de arranque y captura. | Guarda error, repara y verifica. La captura corresponde a la ventana del proyecto. Cierra procesos y conserva evidencia. |

### Criterios de tamaño y animación añadidos tras la Fase 4

- Mantener cristal y colores de Aero con dimensiones compactas en píxeles lógicos de Qt. Referencias de la implementación: burbuja inicial de 246 × 34; menú contextual de 246 × 84; Cuadro rápido vacío de 360 × 150; cajones de 308 × 370; Chat de 600 × 450 con panel de agente; pestañas laterales de 28 × 156 e inferior de 90 × 26. El contenido largo crece hasta el límite de su editor o se desplaza. Ampliar Chat queda como acción explícita.
- Ampliar Q02 y Q05 con el ciclo completo: hover → clic derecho → segundo clic derecho → salir. Comprobar que Cerrar, × y Esc pliegan y conservan el borrador. **Preguntar abre el Cuadro rápido** (ventana independiente); se pliega con Cerrar, × o Esc.
- Verificar que el desplazamiento activo usa la secuencia caminar orientada hacia el destino y que pasa a abrir al llegar a Preguntar. Comprobar que las poses de izquierda/derecha mantienen su cuadro final, mientras la mirada central puede parpadear. Probar también hablar, saludo, molestia, búsqueda, código, orden, volumen, éxito y error.

Usar como referencia `tests/test_chat_ui.py`, `tests/test_session_runtime.py`, `tests/test_generation_runtime.py`, `tests/test_avatar_y_orden.py`, `tests/test_acciones_windows.py`, `tests/test_escritorio.py`, `tests/test_acceptance_regressions.py` y `run/acceptance_panel.py`. Los recorridos históricos de UI prueban principalmente Tk. Agregar pruebas Qt para las conexiones nuevas y un recorrido Windows con el acceso directo. Las pruebas con mocks sirven para casos deterministas y deben distinguirse de las comprobaciones de ventana, audio o proveedor en vivo.

## 11. Auditoría final · qué se perdió en el camino Qt

**Lectura de código de `13e4e3f`.** Los defectos observados por el usuario se atribuyen aquí a conexiones o flujos concretos. Además se reprodujo el error de Local/API con widgets PySide6 en modo offscreen y el guardado simulado. La preferencia cambió a API, ocurrió `AttributeError` por `set_text` y la etiqueta siguió mostrando «Local». La matriz anterior define cómo verificar cada flujo una vez portado.

| Área | Lo que existe en Qt | Pérdida o regresión confirmada por código |
| --- | --- | --- |
| Arranque | `launcher.pyw` inicia PySide6 y el motor nuevo. | Las pantallas de Tk siguen guardadas y ya no están en el camino del usuario cuando Qt inicia. Un arreglo hecho únicamente en `view/` no arregla ese acceso. |
| Maestro y tooltips | Orbes, Preguntar, Iniciar, cierre, 250×210. | `o_mic`, `o_play`, `o_gear`, `o_left`, `o_star` y `o_right` carecen de sus conexiones funcionales en `ZeraiApp._construir`. Altura fija, sin ciclo de visibilidad, atenuación, menús completos de minimizar/restaurar ni tooltips equivalentes. |
| Pestañas | Tres pestañas y cajones. Chat se puede ampliar y volver. | Falta el menú de fijar, mover y tamaño, y la paridad de maximizar/cerrar en las otras pestañas. |
| Avatar | Lee atlas, mueve la ventana, tiene mirada, parpadeo y timer. | `mouseMoveEvent` llama a `move` sin límites; `cargar` ignora escala y posición persistida, y `escala` no está conectada al slider. El slider escribe enteros donde el respaldo usa factores. Falta flujo de importación, capas, movimiento reducido y gestos de acompañamiento. |
| Entrada compacta | Clic derecho y doble clic abren `quick_show`. | No existe la superficie de hover, borrador creciente ni ancla con señales de geometría. Clic derecho abre un cuadro independiente en vez del menú compacto. |
| Preguntar | `self.quick` es un compositor básico con menús en línea. | `quick_show` coloca el cuadro una vez junto al avatar. No hay `moveEvent` de seguimiento, destino de caminata, retorno al plegar ni atajo. Faltan opciones de Constructor, proyecto, adjuntos, sesiones, reanudar, actividad, detener, respuesta/copia y gestión de borrador. |
| Proveedor del cuadro | Botón «Local» y preferencia escrita. | `_quick_toggle_api` guarda la preferencia y llama `self.quick_api.set_text`. `BotonGel` hereda de `Pill`/`QPushButton`, cuyo método es `setText`. El fallo sucede después de guardar, por lo que etiqueta y configuración pueden divergir. También falta refrescar el valor al entrar o cambiar de rol. |
| Chat y Configuración API | Combo Chat/Código, combo Local/API y algunos iconos recuperados. | `chk_api` no participa en el envío ni tiene conexión a preferencias. El worker solo recibe `es_codigo` y falta el modo explícito. El editor de proveedores y los controles por rol no se exponen en Qt. |
| Chat y permisos | Ventana Sí/No para una acción. | `_permiso` recibe detalles y emite solo el nombre. Faltan alcance, comando/ruta, Autorizar todo y revocación. Algunas acciones rápidas ejecutan servicios directamente y deben revisarse. |
| Copia y herramientas del chat | Voz, detener, panel, adjunto, separar, combo y Enviar están visibles. | Faltan ambos menús ⋯, copiar chat, nuevo/regenerar, micrófono manual, acciones por mensaje, recursos, búsquedas, investigación, depurador y envío visual completo. |
| Streaming y pensamiento | Puente `token`, `traza`, `respuesta`; área de agente. | `_on_token` solo asigna `_buf` y no repinta. No se pasa `on_reasoning_cb`. `set_traza` agrega `str(evento)`: el plan, pensamiento, checklist, duraciones, diffs, artefactos y estados no tienen representación funcional equivalente. |
| Cancelación | Botón Detener conectado. | `_detener` consulta `actual()` en el hilo de UI, mientras la generación crea su contexto en el trabajador. No conserva un `RunContext` que pueda cancelar. También faltan ID en las señales y filtrado de eventos tardíos. |
| Adjuntos y Markdown | Un selector de archivo y un renderer de cercas básico. | Se pasa una ruta como `texto_adjunto`. Faltan extracción de contenido, vista previa, arrastre, adjuntos múltiples y visión. La cerca se parte por texto literal, sin parser de lenguaje/parcial ni copia por bloque. |
| Sesiones | Combo y lectura de mensajes por ID. | `_cargar_sesion` repinta; no activa ni retoma el contexto. Faltan estado real de proyecto, plan, parcial, permisos y Reanudar. |
| General | Perfil, avatar, escala visual, nombres, géneros y personalidad. | El selector de perfil carece de conexión a activación. El avatar se lista desde recursos y su escala no llega a la vista. Faltan tono, textos automáticos, TTS, voz de entrada, wake word, pruebas, dispositivos, carpeta de trabajo, perfil de voz, vocabulario y memoria. |
| Programas | Agregar, Examinar, listar alias y Eliminar. | Faltan validación de ruta, sugerencia de alias, avisos, ruta visible, estado vacío, orden y scroll de lista. |
| Acciones de Windows | Volumen abre ajustes de sonido; Pantalla abre ajustes; Internet abre Google y Archivos abre Descargas. | Los botones son accesos básicos. Faltan entrada de volumen real, captura/seguimiento, consulta web, búsqueda de archivos, orden reversible, diagnóstico, red con recuperación, programas, recordatorios, CMD y sus permisos/resultados desde el avatar. |
| Personalización | Tres temas Aero y slider de transparencia. | El slider guarda un valor pero el acrílico Qt recibe una opacidad fija en el fallback. Faltan ajuste funcional del efecto, paleta Personalizado, tamaño de pestañas, velocidad, atajo y propagación de preferencias antiguas. |
| Respuesta junto a Zerai | Hay clase `Globo` y callbacks de animación de voz. | `_on_respuesta` solo añade al chat; el globo no recibe la respuesta/progreso normal. Las llamadas de voz deben pasar por el hilo UI. |
| Verificación del Constructor | Los servicios y herramientas permanecen en la rama. | La vista Qt no ofrece la orquestación completa de modo, proyecto, controles, aprobación, captura, diffs, resultados y reanudación para usar y verificar esas capacidades. |

### Instrucción lista para OpenCode

> Implementa este documento en `CambioUI` con PySide6. Conserva el diseño Frutiger Aero actual y toma `65756e5` como fuente del comportamiento. Empieza por el controlador compartido, los controles sin conexión y los dos movimientos de seguimiento. Después porta cada sección de Chat, General, Programas y las utilidades con sus servicios reales. Recorre Q01–Q17 y registra qué comprobaste y qué requiere un dispositivo o proveedor real. La entrega se evalúa desde el acceso directo que inicia Qt.

## 12. Recorrido Q01–Q17 (CambioUI, PySide6)

Comprobado con `scripts/check_qt.py`, capturas en `docs/capturas_qt/` y el script offscreen de verificación (`Q01–Q16` simulados salvo nota). RAM en reposo ~54 MB privada; con General+Programas+Chat+cuadro+personalizar abiertos ~95 MB privada (aviso >70 MB solo con todo abierto).

| Q | Estado | Comprobación | Requiere dispositivo/proveedor real |
| --- | --- | --- | --- |
| Q01 | PASS | `launcher.pyw`/`main_qt.main()` inician Qt; tooltips y nombres accesibles; maestro compacto. | No |
| Q02 | PASS (simulado) | Entrada multilinea con autoaltura y borrador conservado al ocultar/mostrar. | Hover/foco y scroll fino en vivo |
| Q03 | PASS (simulado) | `quick_show`, arrastre y `_lado_libre` devuelven posiciones distintas dentro de pantalla. | Caminata visible y dos monitores |
| Q04 | Parcial | Límites y persistencia de avatar implementados. | Arrastre a 4 bordes, multimonitor y DPI 125 % |
| Q05 | PASS (simulado) | Vistas del maestro ocultan pestañas/avatar; toggle de avatar. | Menú contextual y opacidad hover en vivo |
| Q06 | PASS (simulado) | Local/API sincronizado por rol desde cuadro y chat; turno en curso aislado por `run_id`. | Llamada real al proveedor |
| Q07 | Parcial | `DialogoApiQt` construye y guarda perfiles. | Probar conexión con credenciales reales |
| Q08 | PASS (simulado) | Chat/Código/Constructor desde cuadro; fila de proyecto en Constructor. | Roleplay/Constructor con proveedor |
| Q09 | PASS (simulado) | `_md` conserva cercas completas y parciales; copia por bloques en menú ⋯. | Copiar al portapapeles durante streaming en vivo |
| Q10 | PASS (simulado) | Adjuntos múltiples, chips y retiro; drag&drop aceptado. | Visión con proveedor y archivos reales |
| Q11 | PASS (simulado) | Sesiones listadas/retomadas; `_detener` cancela `RunContext` y filtra señales tardías. | Reanudar tras cierre real con trabajo largo |
| Q12 | PASS (simulado) | Permiso con Autorizar/Autorizar todo/Denegar y revocación. | Diálogo en vivo con acción riesgosa |
| Q13 | PASS (simulado) | General guarda identidad, voz, mic, carpeta, vocabulario y memoria. | Pruebas de voz/micrófono/activación con audio |
| Q14 | PASS (simulado) | Ruta inexistente rechazada, alias sugerido, lista con ruta y estado vacío. | Abrir alias autorizado en vivo |
| Q15 | Parcial | Captura, orden reversible y búsqueda conectados a servicios. | Volumen/CMD/orden sobre archivos reales |
| Q16 | PASS (simulado) | Cambio de tema con ventanas abiertas; Personalizado aplica/deshace/restaura. | Petición escrita a API de código |
| Q17 | Pendiente | Servicios de verificación disponibles. | Constructor API con fallo de arranque y captura real |

## 13. Fase 4 · resultados en vivo (CambioUI)

Entorno: Windows, DPR 1.25, 1 monitor, perfil API `deepseek-flash`, `vision_local=False`. Scripts reproducibles: `scripts/fase4_check.py`, `scripts/fase4_constructor_smoke.py`, `scripts/fase4_web_smoke.py`.

### Recorridos

- **Hover y foco (Q02–Q03, en vivo).** Burbuja compacta en 150 ms sin robar foco (Bloc de notas siguió en primer plano), sigue al avatar, conserva el borrador al plegarse y el clic le da foco. El cuadro completo enfoca el editor y Zerai camina al abrirlo y al moverlo. Captura: `docs/capturas_qt/fase4_hover.png`.
- **Voz (Q13, en vivo).** Piper `es-hikari-medium` listo y reproducción sin errores; micrófono captura (RMS 0.00011 en silencio); dictado por tubería real estado `confirmar` con audio sintetizado; wake con voz sintética poco fiable. Falta voz humana real para dictado/wake.
- **Visión y API (Q07, Q10, en vivo).** Perfiles chat/código/visión disponibles. La imagen de prueba (cuadrado rojo, círculo azul) se describe correctamente por API. `vision_local` permanece desactivado.
- **Constructor API de escritorio (Q08, Q11, Q17, en vivo headless).** Proyecto aislado con `lanzador.bat` roto: error real `ModuleNotFoundError: config_app`; el agente creó `config_app.py`, reescribió `app.py`, abrió la app real, pulsó el botón, guardó `captura_verificacion.png` y cerró el proceso. Checkpoint con plan 8/8 y `ui_escritorio` completo. Interrupción a los 25 s con estado `interrumpido`; reanudación en 84 s con `run_id` nuevo, objetivo conservado y sin bloqueo de repetición. Evidencia: `docs/capturas_qt/fase4_constructor_smoke.json`, `fase4_constructor_smoke.log` y `fase4_constructor_capture.png`.
- **Web FastAPI+SQLite (Q08/Q11/Q17 web, en vivo).** Se crearon `app.py`, estáticos, pruebas y `tareas.db`; prioridad y filtros por estado/prioridad presentes en código y en navegador (`fase4_web_capture.png`). La migración `init_db()` se ejecutó dos veces (idempotente): añadió `prioridad` y conservó la fila existente con `media`. El turno de reanudación alcanzó el límite de 300 s y quedó interrumpido, por lo que la migración de `tareas.db` no se aplicó sola antes del corte. Evidencia: `docs/capturas_qt/fase4_web_smoke.json`, `fase4_web_smoke.log`.
- **Escala, bordes y DPI (Q04).** DPR real 1.25; límites de avatar y posición persistida verificados. La posición guardada acepta la clave antigua `avatar_posicion`. Multimonitor queda pendiente (1 monitor).

### RAM (medida en vivo)

| Estado | RSS | Privada |
| --- | --- | --- |
| Reposo | ~99 MB | ~55 MB |
| General + Programas + Chat | ~171 MB | ~88 MB |
| Todos + cuadro + personalizar | ~181 MB | ~92 MB |

La voz/wake no estaban cargados durante la medición. Con todos los paneles abiertos se supera el aviso de 70 MB privada; en reposo se mantiene cerca del objetivo. El JSON `fase4_check.json` guarda además una medición offscreen (47,6 MB privada en reposo) que no sustituye a la medición en vivo.

### Regresión

- `scripts/fase4_check.py`: 17/17 PASS (Qt offscreen + servicios deterministas).
- Suite completa: 922 tests, 917 OK, 5 fallos **previos** confirmados con `git stash` en `374bf19` (no introducidos por Fase 4): `test_api_mode` (2 historiales técnicos), `test_tool_runtime` (esquemas 55 != 43), `test_tools` (typos y cirugía puntual). El modo local se dejó funcionando sin pruebas locales, según indicación.
- Commits: `a853f4b` (burbuja), `84a06c6` (región DPI + captura hover), `fbddf3f` (visión API), `374bf19` (escala avatar); el commit de verificación Fase 4 añade scripts, informes y capturas.

### Q01–Q17 actualizado

| Q | En vivo | Simulación | Pendiente |
| --- | --- | --- | --- |
| Q01 | Lanzador Qt y captura | — | — |
| Q02 | Hover sin robar foco, borrador, foco al clic | Altura multilínea | Bordes de burbuja en multimonitor |
| Q03 | Camina al abrir y mover | Anclaje por geometría | — |
| Q04 | DPI 125 % y límites | Posición persistida | Multimonitor |
| Q05 | — | Vistas y avatar | Opacidad hover y menú contextual en vivo |
| Q06 | API por rol disponible | Toggle Local/API | Turno real desde UI |
| Q07 | Perfiles chat/código/visión OK | Diálogo y guardado | Credenciales reales del usuario |
| Q08 | Constructor desde cuadro con Chat cerrado | Fila de proyecto | Diff visual en chat |
| Q09 | — | Cercas completas/parciales | Copia durante streaming |
| Q10 | Visión API real | Adjuntos y chips | Imagen del usuario con su proveedor |
| Q11 | Corte y reanudación (84 s) | Checkpoint no repite escritura | Reanudar web bajo límite |
| Q12 | — | Autorizar todo/revocar | Diálogo con acción riesgosa |
| Q13 | Piper, mic, dictado sintetizado | Prueba de activación | Voz humana y wake real |
| Q14 | — | Validación y lista | Abrir alias real |
| Q15 | Orden reversible real en temporal | Captura/volumen | CMD y archivos del usuario |
| Q16 | Cambio de tema en vivo | Personalizado/deshacer | Petición API de paleta |
| Q17 | Constructor de escritorio con captura y cierre | Migración web manual | Migración automática al reanudar web |

## 14. Chat con panel de agente y Constructor API (Fase 4+)

- **Chat 600×450 con split derecho** (`QSplitter`): historial a la izquierda y `PanelAgenteQt` visible por defecto a la derecha, con tarjetas desplazables de **Etapas**, **Razonamiento** (colapsable), **Actividad**, **Archivos**, **Diffs** y **Capturas**. El botón de panel lo oculta/muestra; al plegar permanece el estado.
- **Selector Simple/Constructor arriba-derecha** en la cabecera del Chat, con el mismo estilo compacto. `Simple` produce markdown copiable sin herramientas; `Constructor` entrega herramientas, proyecto y verificación. El selector se sincroniza con Chat/Código.
- **Constructor local desactivado por defecto** (`config["agente"]["constructor_local"]=False`). En Local+Constructor se deshabilita la opción y, como salvaguarda, el envío cae a Simple con aviso. Existe un switch **Constructor local (GPU potente)** en Personalizar. API y Constructor no requieren el switch.
- **Proyecto…** en Chat abre la carpeta de trabajo y actualiza `ruta_archivos`; el Constructor escribe ahí. `leer`/`listar` aceptan rutas absolutas fuera del proyecto **con autorización** (solo lectura); las escrituras siguen confinadas.
- **Prueba API del juego**: primer turno con límite de tokens guardó `server.py`, `index.html`, `style.css`; la reanudación desde checkpoint (285 s) completó `game.js`, `records.db` y la verificación de navegador. HTTP independiente: `GET /` 200, `GET /api/records` 200, `POST /api/records` 201 persistido; SQLite `records(id, name, time_ms, laps, created_at)`. Capturas: `docs/capturas_qt/fase4_juego_captura.png` (TURBOKART con récords) y panel en vivo `fase4_juego_constructor_*.png`, `fase4_chat_panel.png`. El runner Playwright del agente devolvió un traceback de UI pese a generar capturas; queda corregirlo (no afecta al juego ni a la API).
- **RAM en vivo**: reposo ~62 MB privada / ~99 MB RSS; Chat con panel abierto ~90 MB privada / ~172 MB RSS.
- **Pruebas**: `tests.test_qt_agente`, `tests.test_qt_compacto` y `tests.test_lectura_externa` → 10/10 OK. La suite completa mantiene los 5 fallos previos de backend documentados en la sección 13.

## 15. App Python con botones, venv y requirements (Fase 5)

- **PASS**: el Constructor API creó `app.py` con **customtkinter** (`Contador Fase4`, etiqueta y botones `+1`/`Reiniciar`), `requirements.txt` (`customtkinter>=5.2.2`), `.venv` e instaló las dependencias.
- Verificación independiente con el intérprete del proyecto: título `Contador Fase4`, valor inicial `0`, botones `+1` y `Reiniciar`, tras dos clics `2`, tras reiniciar `0`; `customtkinter 6.0.0` importado desde `.venv`.
- Capturas reales del agente: `fase5_contador_inicial.png`, `fase5_contador_dos.png` (2), `fase5_contador_reiniciado.png` (0). Informe: `docs/capturas_qt/fase5_python_app.json`.
- **Fallo corregido**: `finalizar_proceso` por nombre `python.exe` podía incluir al propio intérprete del agente y colgar el turno. Ahora excluye el proceso actual y sus ancestros; cubierto por `tests/test_finalizar_proceso.py`.
- Nota: el primer turno quedó esperando en `finalizar_proceso` (checkpoint conservado); la app, el entorno y las capturas ya estaban completos. El modo local no se probó, según indicación.

