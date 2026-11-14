# RecuperaciÃ³n funcional de ZeraiME en PySide6

GuÃ­a de implementaciÃ³n y revisiÃ³n para OpenCode. **La entrega conserva la interfaz nueva en PySide6, el motor Frutiger Aero, el acrÃ­lico, las esquinas redondeadas, los orbes, los botones de cristal y la estÃ©tica de `CambioUI`.** Recupera el comportamiento de `CambiosGPT` dentro de esa interfaz. La densidad de controles se resuelve con grupos compactos y menÃºs desplegables, manteniendo accesibles todas las funciones.

## 1. Base de comparaciÃ³n y alcance

| Referencia | Uso |
| --- | --- |
| `CambioUI` en `13e4e3f` | Estado del rediseÃ±o auditado. Ya contiene la recuperaciÃ³n parcial R4b. |
| `CambiosGPT` y `origin/CambiosGPT` en `65756e5` | Respaldo inmediato antes de PySide6. Referencia principal de funciones, controles y comportamiento. |
| `main3` en `8c9e755` | Antecedente de voz, micrÃ³fono, perfiles, programas, investigaciÃ³n y modo cÃ³digo. Las ampliaciones posteriores se toman de `65756e5`. |
| `main` en `1644748` y las ramas histÃ³ricas de investigaciÃ³n y optimizaciÃ³n | Referencias para localizar el origen de funciones antiguas cuando haga falta. Usar el respaldo mÃ¡s reciente para restaurar su comportamiento. |
| `dc03f31`, `74e6fc4`, `3db30ce`, `6d77ff3`, `5a107d8`, `13e4e3f` | MigraciÃ³n inicial, motor Aero y restauraciones parciales de avatar, cuadro y chat. |

La comparaciÃ³n de `view/`, `services/`, `model/` y `tests/` entre el respaldo y el commit auditado dio **cero diferencias**. La migraciÃ³n agregÃ³ `view_qt/` y cambiÃ³ `launcher.pyw` para iniciar `main_qt.py` cuando PySide6 estÃ¡ disponible. PySide6 estaba instalado en este entorno. Las funciones anteriores siguen en los archivos de referencia. Los huecos que se describen aquÃ­ estÃ¡n en el camino que ejecuta el acceso directo.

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

El inventario describe el comportamiento encontrado en el respaldo y marca las propuestas para integrarlo en Qt. Una acciÃ³n se considera recuperada cuando se puede llegar a ella desde la interfaz nueva, responde al clic o atajo, llama al servicio correcto y muestra su resultado. Un botÃ³n visible, una seÃ±al declarada o una funciÃ³n conservada en Tk por sÃ­ solos no demuestran esa recuperaciÃ³n.

## 2. Superficies que deben coexistir

| Superficie | Comportamiento de referencia |
| --- | --- |
| Cuadro maestro | Controles globales, escucha continua, vistas de visibilidad, Preguntar, Inicio, minimizar, restaurar y cerrar. |
| PestaÃ±as General, Programas y Chat | Cajones accesibles desde los bordes de la pantalla, con apertura y cierre. MenÃº de tamaÃ±o, posiciÃ³n y fijaciÃ³n. Posibilidad de ampliar y regresar al cajÃ³n. |
| Entrada compacta junto al avatar | Aparece al pasar el cursor, ofrece una peticiÃ³n breve y acciones contextuales. Se desplaza **con** el avatar. |
| Cuadro completo de Preguntar | Ventana flotante con editor, Chat/CÃ³digo, Local/API, Simple/Constructor, adjuntos, actividad, proyecto y reanudaciÃ³n. **Zerai camina junto a esta ventana** cuando se abre o se mueve. |
| Globo de Zerai | Muestra respuesta o progreso junto a la figura. Ofrece cierre y acceso a la respuesta completa. Sigue a la figura. |
| Chat principal | ConversaciÃ³n, herramientas del chat, configuraciÃ³n de API y panel de actividad. Puede separarse y regresar a la pestaÃ±a con el mismo estado. |

El usuario puede completar una peticiÃ³n desde la entrada junto al avatar o desde Preguntar con la pestaÃ±a Chat cerrada. Chat, Preguntar y entrada compacta comparten sesiÃ³n, proveedor por rol y ejecuciÃ³n. Cada superficie tiene su propÃ³sito y su geometrÃ­a.

## 3. Inventario de la pestaÃ±a Chat

Referencia principal en [`view/tabs/chat_tab.py`](../view/tabs/chat_tab.py). Revisar `_construir_widgets`, `_abrir_menu_overflow`, `_abrir_menu_extra` y `enviar_turno`. Mantener el diseÃ±o de [`view_qt/tabs_qt.py`](../view_qt/tabs_qt.py), con las acciones accesibles en vista estrecha y ampliada.

### Barra superior

| Control anterior | Comportamiento que debe recuperar Qt |
| --- | --- |
| Estado del modelo | Indicador con Dormido, Despertando, Listo, Pensando, Investigando, Generando, Ejecutando herramienta, Esperando permiso, Reconectando, Interrumpido, Pendiente y Terminado. Los estados proceden de la ejecuciÃ³n real. |
| Escuchando | Indica la escucha continua y explica la palabra de activaciÃ³n en el tooltip. |
| âš¡ Despertar | Carga el modelo de chat local en memoria y muestra progreso o error. |
| ðŸ’¤ Apagar | Descarga el modelo y actualiza su estado. |
| â¹ Detener | Cancela la ejecuciÃ³n activa, guarda el estado recuperable y desbloquea el compositor. Se habilita durante el trabajo. |
| ðŸ§¹ Liberar RAM/VRAM | Invoca la liberaciÃ³n real de recursos y muestra el resultado. |
| ðŸ”Š/ðŸ”‡ Voz | Habilita o silencia la voz sintetizada, guarda la preferencia y detiene la reproducciÃ³n activa al silenciar. Mostrar el estado tambiÃ©n al iniciar y al cambiar de perfil. |
| ðŸŒ API Chat | Cambia Ãºnicamente el rol Chat. Muestra el estado y lo sincroniza con Preguntar y el avatar. |
| ðŸ§© API CÃ³digo | Cambia el rol CÃ³digo, compartido por Simple y Constructor. Mantenerlo independiente de Chat. |
| âš™ ConfiguraciÃ³n API | Acceso visible desde Chat al editor de proveedores y recursos. Puede estar en un menÃº accesible al reducir la ventana. |
| â‹¯ superior | **Nuevo chat**, **Copiar chat completo**, **Regenerar Ãºltima respuesta** y, cuando corresponde, **Volver a pedir permisos**. Copiar permanece disponible durante la generaciÃ³n y puede incluir el parcial visible. Nuevo/regenerar se controlan segÃºn la ejecuciÃ³n activa. |
| Sesiones | Â«ï¼‹ Nueva sesiÃ³nÂ» y sesiones existentes con etiquetas legibles. Seleccionar cambia la sesiÃ³n real, recupera mensajes, proyecto, plan, pendientes y parcial. |
| Separar, volver a pestaÃ±a y ocultar | Mantener la mejora Qt de separar. Conservar conversaciÃ³n, posiciÃ³n de lectura, borrador, adjuntos, modo y actividad al cambiar de tamaÃ±o o superficie. |

Dar tooltip y nombre accesible a todos los orbes y botones de icono. Usar `setToolTip` y `setAccessibleName` con textos concretos y, cuando aplique, actualizados al cambiar el estado. Ejemplos: Â«Detener generaciÃ³nÂ», Â«Silenciar voz de ZeraiÂ», Â«Proveedores de IAÂ», Â«Mostrar actividad del agenteÂ», Â«Copiar chat completoÂ». La barra debe envolver o usar un menÃº de desbordamiento cuando no quepa. **Enviar**, los selectores y los indicadores de modo y proveedor deben seguir legibles.

### ConversaciÃ³n y compositor

- El estado vacÃ­o tenÃ­a una bienvenida. Cada burbuja distingue usuario, asistente y sistema, con autor, hora y alineaciÃ³n. Conservar el ajuste de ancho, scroll y las actualizaciones de un mismo mensaje durante el streaming. El nombre del asistente proviene del perfil. Mantener la selecciÃ³n de texto que permite el renderer Qt.
- Acciones por mensaje del historial: copiar el texto exacto, repetir en voz alta con la voz/velocidad/tono/dinamismo configurados y editar el mensaje guardado. Regenerar usa la Ãºltima peticiÃ³n y su modo/contexto. La copia completa usa los mensajes reales con hora/autor y el parcial visible si lo hay.
- Interpretar **todos** los bloques cercados de Markdown en orden, con lenguaje separado, saltos en blanco y sangrÃ­a intacta. Cada bloque tiene **Copiar cÃ³digo**. Mostrar cercas abiertas como parciales; conservar el texto y mantenerlo copiable. Usar el anÃ¡lisis de bloques de [`view/markdown_view.py`](../view/markdown_view.py) y `model/code_editor.py` como referencia. El HTML de Qt debe escapar texto y mantener espacios. Ofrecer **Copiar Markdown** y **Ampliar** en la respuesta flotante.
- ðŸ“Ž Adjuntar abre un selector mÃºltiple. Aceptar arrastrar documentos e imÃ¡genes, mostrar chips, retirar cada adjunto y ofrecer vista previa de imagen donde correspondÃ­a. Permitir enviar solo adjuntos. El respaldo admite hasta ocho archivos y evita duplicar una ruta. Entre los formatos estÃ¡n PDF, DOCX, XLSX, Markdown, texto, CSV, JSON, archivos de cÃ³digo e imÃ¡genes PNG/JPEG/GIF/WebP/BMP. Resolver y leer los documentos con `utils/file_reader.py`. El argumento `texto_adjunto` contiene el **contenido** con el nombre del archivo. Usar la ruta relativa al proyecto cuando procede. Mostrar errores de lectura sin inventar contenido.
- Las imÃ¡genes usan `preparar_vision` y `analizar_imagen_elegida` del backend. El rol, modelo y capacidad deben respetar el perfil elegido. Local sigue sujeto al interruptor de visiÃ³n local y a un modelo instalado. Ante proveedor incompatible, mostrar el motivo y una vÃ­a a ConfiguraciÃ³n API.
- ðŸŽ™ **Hablar ahora** inicia y termina la grabaciÃ³n manual y transcribe con el micrÃ³fono elegido. Recuperar estados de grabaciÃ³n y transcripciÃ³n, y el diÃ¡logo de confirmaciÃ³n para dictado dudoso, con texto editable, **Enviar** y **Cancelar**. Las correcciones pueden alimentar el vocabulario.
- âž¤ **Enviar** y Enter envÃ­an. Mantener los chips y el borrador hasta que el envÃ­o haya sido aceptado. Deshabilitar envÃ­os simultÃ¡neos o definir explÃ­citamente una sustituciÃ³n que cancele el turno anterior; mantener Copiar chat disponible. Preguntar y la entrada compacta conservan MayÃºs + Enter para salto de lÃ­nea.
- **â‹¯ de la entrada**, distinto del superior: Modo cÃ³digo, CÃ³digo simple, Constructor, Buscar en internet (investigaciÃ³n), Enviar imagenâ€¦, Buscador de archivosâ€¦ y Depurador de cÃ³digoâ€¦. El chip de CÃ³digo deja visible el modo elegido y permite cambiarlo.
- **Depurador**: instrucciÃ³n, lenguaje (`java`, `python`, `cpp`, `csharp`), editor para pegar cÃ³digo y Enviar a Zerai. TambiÃ©n existÃ­a reparaciÃ³n rÃ¡pida desde bloques. Encauzar la peticiÃ³n como revisiÃ³n/soluciÃ³n copiable o Constructor segÃºn la intenciÃ³n elegida.
- **Enviar imagenâ€¦**: pregunta opcional, selector, vista previa y envÃ­o al proveedor compatible. El flujo de adjuntos puede compartir componentes con este diÃ¡logo.
- **Buscador de archivos**: carpeta y estado de indexado, Ã¡rbol con nombre/tamaÃ±o/detalle, apertura de carpetas, copiar ruta, filtro rÃ¡pido por nombre sin IA y consulta semÃ¡ntica (nombre, tipo, fecha o tamaÃ±o) con selector de modelo. Restaurar alcance y realimentaciÃ³n; el Ã­ndice general queda fuera de las consultas internas normales del Constructor.
- **InvestigaciÃ³n**: flujo dedicado con tema y estado, bÃºsqueda, fuentes y resultado con estructura, citas y confianza cuando estÃ¡n disponibles. Copia del informe y apertura de enlaces segÃºn el renderer. Mantener el flujo con API explÃ­cita desde el avatar y Preguntar y la investigaciÃ³n configurada desde Chat. Abrir la pÃ¡gina de Google con una consulta es otra acciÃ³n.
- **Tarjetas de archivos y artefactos**: mostrar nombre, operaciÃ³n, diff cuando lo haya, abrir archivo/carpeta y vista de capturas. Resolver rutas en el proyecto de la ejecuciÃ³n para evitar abrir un archivo homÃ³nimo de otra sesiÃ³n.

## 4. QuÃ© significa cada modo y quÃ© mostraba Â«PensamientoÂ»

### Modos

| Modo | Local | API | Contrato |
| --- | --- | --- | --- |
| **Chat** | Modelo local de conversaciÃ³n configurado. | Perfil del rol Chat. | ConversaciÃ³n y roleplay con nombre del usuario, personaje, personalidad y tono. Respeta la libertad del modelo local. Acciones bÃ¡sicas explÃ­citas, como hora, clima o un control del equipo, mantienen su ruta propia y permisos cuando corresponda. |
| **CÃ³digo â†’ Simple** | Qwen Coder o el modelo de cÃ³digo local configurado. | Perfil del rol CÃ³digo. | Explicar, escribir o revisar fragmentos. Devuelve Markdown copiable. Pedir Fibonacci permite comprobar que la salida estÃ¡ completa. El modo no modifica el proyecto. |
| **CÃ³digo â†’ Constructor** | Agente asistido con contexto acotado, archivos relevantes, acciones estructuradas y verificaciones. La aceptaciÃ³n integral local queda pendiente en el equipo de escritorio. | Agente que usa las capacidades del perfil, con herramientas nativas cuando son compatibles y protocolo textual cuando corresponde. | Inspecciona el proyecto, organiza el plan, cambia archivos, muestra diff y ejecuta las comprobaciones. Puede reanudar con el contexto guardado. |

En `65756e5` la entrada normal de las superficies pasaba `_interaccion=chat/simple/constructor` en la configuraciÃ³n capturada por turno. El valor booleano `modo_codigo` queda como compatibilidad para entradas antiguas. Para portar a Qt, pasar el modo explÃ­cito junto con el proveedor, perfil, carpeta, ID de sesiÃ³n y adjuntos. Usar `RunContext.crear` en el controlador y entregarlo a `invocar_ia(..., ejecucion=run)`. Llamar a `actual()` en el hilo Qt no permite cancelar un contexto creado dentro del trabajador.

**Constructor en detalle.** Mantener el flujo de [`services/tools/bucle.py`](../services/tools/bucle.py) y [`services/ai_agent.py`](../services/ai_agent.py): conserva el objetivo original, prioriza la peticiÃ³n actual, localiza archivos/sÃ­mbolos y contratos, selecciona evidencia dentro del presupuesto de contexto, planifica, aplica cambios pequeÃ±os y verifica con la receta del proyecto. Las herramientas reportan resultados concretos. Los diagnÃ³sticos reales vuelven al agente para que corrija. Agotar pasos, falta de progreso, cancelaciÃ³n o problema del proveedor deja un pendiente con estado recuperable. Consultas o auditorÃ­as que no requieren escritura pueden entregar su informe sin inventar cambios.

El entorno de proyecto conserva Python del entorno virtual, instalaciÃ³n de dependencias, descargas autorizadas, consola con cÃ³digos de salida, procesos/puertos, pruebas y artefactos. La verificaciÃ³n web usa Playwright y la de escritorio abre la app del proyecto, comprueba la ventana, captura y cierra. Puede realizar clics, teclado y aserciones, y pedir anÃ¡lisis visual si estÃ¡ disponible. Un fallo de arranque devuelve la salida real y puede activar rondas de reparaciÃ³n. Una prueba de sintaxis o la mera apertura de la ventana solo acredita lo que efectivamente comprobÃ³.

### Capas de informaciÃ³n que se veÃ­an durante el trabajo

1. **Estado resumido** en la pÃ­ldora del chat y en Preguntar. Â«Pensandoâ€¦Â» e Â«Investigandoâ€¦Â» tenÃ­an animaciÃ³n de espera. El estado cambiaba con el trabajo, las herramientas, los permisos, la reconexiÃ³n y el cierre.
2. **Burbuja de respuesta en vivo**. Se preparaba al iniciar y se actualizaba con el Ãºltimo snapshot, con marcador de herramienta cuando procedÃ­a. El protocolo crudo y los JSON de control se excluyen de la respuesta visible. El mismo parcial se reflejaba en Preguntar.
3. **Panel Agente Zerai** fijo al lado de la conversaciÃ³n. Control manual de mostrar/ocultar, detener, plegar y conmutar detalle de razonamiento. Estado, contador de tiempo, contexto/razonamiento, **Etapas** con checklist numerado, **Actividad** y **Archivos**. El plan aparecÃ­a al emitirlo y se restauraba al retomar. Mostrar herramienta y parÃ¡metros pertinentes, inicio, fin, duraciÃ³n, error, paso, diff y verificaciÃ³n; nunca enseÃ±ar secretos en la traza.
4. **Texto de razonamiento expuesto por el proveedor**. `on_reasoning_cb` recibe deltas aparte y acumula solo los del `run_id` actual. El panel mostraba el progreso y el tramo reciente cuando estaba visible. En proveedores que no exponen ese canal, mostrar fase, actividad y respuesta pÃºblica en curso con su etiqueta correspondiente. No atribuir contenido inventado a un pensamiento interno.
5. **CÃ³digo y diffs durante el trabajo**. El panel mostraba lenguaje, lÃ­neas y tasa aproximada, resaltaba cambios y conservaba la salida al terminar; una cerca incompleta se indicaba como tal. Las tarjetas de archivos y capturas se podÃ­an abrir desde el panel. Referencias en [`view/tabs/panel_agente.py`](../view/tabs/panel_agente.py) y [`view/tabs/agent_trace.py`](../view/tabs/agent_trace.py).

### Continuidad, estado y permisos

- Conservar `ResultadoGeneracion`, motivo de cierre, uso, texto, razonamiento expuesto y llamadas. `services/api_client.py` reÃºne SSE fragmentado y argumentos por llamada. `services/continuation.py` y el bucle manejan lÃ­mite de tokens, razonamiento sin respuesta, desconexiÃ³n, salida vacÃ­a, rechazo y cancelaciÃ³n. Hacen reintentos acotados, unen texto sin repetir y evitan ejecutar llamadas truncadas. Mantener el tratamiento de DeepSeek cuando agota el presupuesto pensando y la informaciÃ³n real del error.
- Mantener plan, objetivo original, archivos, verificaciÃ³n, respuesta parcial y pendientes en los checkpoints de `services/session_checkpoint.py`. Al retomar, conciliar el disco y las operaciones en vuelo. Una escritura sin resultado confirmado se inspecciona antes de repetir. Una prueba pendiente de escritorio puede reproducirse al iniciar la reanudaciÃ³n.
- La GUI conserva el objeto de ejecuciÃ³n, usa colas/seÃ±ales de Qt y verifica `run_id` en texto, razonamiento, traza, permisos, resultado y eventos de voz. Cerrar, cancelar o cambiar de sesiÃ³n invalida las actualizaciones tardÃ­as. El historial y la carpeta se toman de ese turno, no de lo que muestre el selector despuÃ©s.
- **Autorizar**, **Autorizar todo** y **Denegar**. Presentar herramienta y detalles efectivos: comando, directorio, fuente de captura, alcance, lista de acciones o dispositivo. Autorizar todo aplica a la pareja carpeta/sesiÃ³n activa, dura en memoria y se puede revocar en ambos menÃºs. Cerrar, cancelar, vencer el plazo o cambiar de sesiÃ³n debe despertar al trabajador con denegaciÃ³n. Reutilizar `services/confirmaciones.py`, `services/tools/permisos.py` y los ejecutores con confirmaciÃ³n interna. Revisar las llamadas directas del menÃº Qt para que las acciones sensibles utilicen la ruta autorizada.
- La revisiÃ³n visual humana es opcional en recursos del agente. Si se habilita, el diÃ¡logo presenta la captura de esa ejecuciÃ³n y permite aprobar o pedir cambios con un motivo. Las pruebas, capturas y diagnÃ³sticos propios del agente siguen formando parte del Constructor.

## 5. ConfiguraciÃ³n API y recursos

Portar el contenido de [`view/api_settings.py`](../view/api_settings.py) y [`view/agent_settings.py`](../view/agent_settings.py) a diÃ¡logos PySide6, reutilizando `model/provider_config.py` y `model/runtime_settings.py`.

- Selector y nombre de perfil; crear otro proveedor escribiendo un nombre nuevo. URL base compatible con OpenAI, clave enmascarada, requisito de clave configurable, modelos Chat/CÃ³digo/VisiÃ³n, ventana de contexto, mÃ¡ximo de salida, timeout y parÃ¡metro de tokens compatible. Preservar perfiles existentes y endpoints locales que admiten uso sin clave.
- Capacidad visual automÃ¡tica/activada/desactivada; herramientas nativas auto/sÃ­/no; parÃ¡metros adicionales JSON validados; proveedor asignado independientemente a Chat, CÃ³digo y VisiÃ³n.
- Modos activos de API para Chat, CÃ³digo, clima, reacciones e investigaciÃ³n. **Guardar perfil**, **Probar conexiÃ³n** y listado opcional de modelos. Pruebas asÃ­ncronas, estado visible y errores accionables. Invalidar clientes cuando cambie el perfil y mantener inmutable una generaciÃ³n en curso.
- Recursos locales: URL Ollama, contexto de Chat y CÃ³digo, tokens por cambio, lote de inferencia, cachÃ© adicional, pasos locales y API, solo CPU, clasificaciÃ³n de intenciÃ³n ambigua, acciones de cÃ³digo guiadas por JSON, revisiÃ³n visual y visiÃ³n local. VisiÃ³n local desactivada inicialmente en este equipo. Conservar presupuestos, validaciones y aplicaciÃ³n al siguiente turno.
- El selector de proveedor del Chat y el botÃ³n del cuadro usan una sola fuente de verdad por perfil/rol. Al pasar de Chat a CÃ³digo deben reflejar la preferencia del otro rol. Cambiar Local/API se hace visible antes de enviar, con espacio para ambos textos. Verificar el modelo que recibiÃ³ la llamada mediante un stub o el registro del backend, ademÃ¡s de revisar la etiqueta.

## 6. Inventario de la pestaÃ±a General

Referencia principal en [`view/tabs/general_tab.py`](../view/tabs/general_tab.py). Construir secciones con scroll. Qt ya ofrece parte de Perfil, Avatar e Identidad. Conservar el scroll del panel y ampliar el contenido siguiendo esta tabla.

| SecciÃ³n | Controles y conducta de `65756e5` | IntegraciÃ³n y prueba |
| --- | --- | --- |
| Perfil activo | Selector con activaciÃ³n real. **Nuevo**, **Duplicar** y **Eliminar**, diÃ¡logos de nombre, avisos. Nuevo hereda datos del usuario, voz y micrÃ³fono con `crear_perfil_heredando`. Duplicar copia la configuraciÃ³n. Impedir borrar el Ãºnico perfil. | Usar `establecer_perfil_activo` y recargar datos de General, avatar, voz, Programas y opciones de proveedor. Probar alternar entre dos perfiles de prueba con datos distintos. |
| Avatar | Elegir avatares instalados. Texto que explica la carpeta y los archivos por capas: cuerpo, fondo de ojos, pupilas y bocas. Slider **TamaÃ±o del avatar**, 55â€“160 %, valor visible. Persistencia al soltar y aplicaciÃ³n en pantalla. | `avatar_escala` se guarda como factor (`1.0` = 100 %), con normalizaciÃ³n al leer perfiles existentes. El slider Qt puede usar enteros como representaciÃ³n visual. Convertir una sola vez. Cargar el factor y el avatar real del perfil. |
| Identidad | Nombre de la IA, tu nombre, sexo/gÃ©nero gramatical del asistente y usuario, editor de personalidad, tono de respuesta. | Mantener campos y persistencia. Confirmar que el nombre y el tono llegan a un turno nuevo, incluido roleplay, y que el cambio de perfil actualiza los controles. |
| Mensajes automÃ¡ticos | Textos para acciÃ³n completada, baterÃ­a baja y recordatorio. | Guardar `mensaje_exito`, `mensaje_bateria` y `mensaje_recordatorio`. Verificar el mensaje local inmediato y las alertas en la interfaz/voz cuando corresponda. |
| Voz de la IA | Selector de voces offline Piper, **Actualizar voces**, advertencia de voces incompletas, **Reparar**, estado de instalaciÃ³n y progreso. Archivos por voz `.onnx` y `.onnx.json`. | Usar `services/voice/voice_output.py` y `services/voice/voice_model_downloader.py`. Escaneo, descarga y reparaciÃ³n en trabajador, feedback en Qt y selecciÃ³n persistida. Mantener voces instaladas por el usuario. |
| Tono y velocidad de voz | **Velocidad** de 0,5Ã— a 2,0Ã—, **Tono** de âˆ’6 a +6 semitonos, **Dinamismo** de 0 a 1,5, valor de cada deslizador y **Probar voz**. Aviso de FFmpeg cuando falta para el tono. | Guardar `voz_velocidad`, `voz_tono`, `voz_dinamismo`, `voz_tts`. Hacer audible la prueba con el dispositivo de salida y la voz elegida. Aplicar la misma configuraciÃ³n a respuestas y a Repetir. |
| Escucha continua | Interruptor, explicaciÃ³n nombre + peticiÃ³n, sensibilidad Baja/Media/Alta, palabra propia opcional con botÃ³n de guardar y palabra efectiva (nombre de la IA cuando el campo queda vacÃ­o). | Restaurar el listener con `services/voice/wake_word.py`, sincronizar icono del maestro y pÃ­ldora del chat. El micrÃ³fono manual es otra funciÃ³n. |
| Pruebas de voz de entrada | **Probar micrÃ³fono (4s)** con nivel/RMS y transcripciÃ³n. **Probar activaciÃ³n (10s)** con estados y diagnÃ³stico. | Probar con micrÃ³fono de prueba o fuente aislada. Indicar falta de seÃ±al/modelo y detener el trabajo al cerrar. |
| MicrÃ³fono de entrada | Selector del dispositivo y opciÃ³n predeterminada, actualizar dispositivos, dispositivo en uso, nivel de audio, aviso de falta de seÃ±al o micrÃ³fono virtual. | Usar el dispositivo elegido en grabaciÃ³n, escucha continua y perfil de voz. Aplicar el cambio de forma asÃ­ncrona y actualizar estado. |
| Carpeta de trabajo (Archivos) | Campo de ruta, **Examinarâ€¦** y confirmaciÃ³n al guardar. Carpeta de operaciones de archivos y de proyecto segÃºn el flujo. | Mantener `ruta_archivos`, el selector de proyecto en Preguntar y el aislamiento por ejecuciÃ³n. Seleccionar otra carpeta despuÃ©s de enviar conserva la carpeta del turno en curso. |
| Perfil de voz (micrÃ³fono) | **Configurar mi voz**, grabaciÃ³n de muestra, estado y resultado. Sirve para identificar al usuario en comandos de voz. | Recuperar la ruta de grabaciÃ³n de referencia. Separar claramente esta muestra del selector de voz sintÃ©tica. |
| Vocabulario aprendido | Lista, **Actualizar lista**, campo para palabra nueva, **Agregar** y eliminar entradas. IncorporaciÃ³n de nombres y palabras corregidas durante el dictado. | Reutilizar `vocabulario_extra` y la integraciÃ³n de voz existente. Probar agregar, refrescar, eliminar y que el reconocimiento reciba el vocabulario. |
| Memoria personal | **Lo que recuerda de ti**, **Actualizar lista**, clave/valor, **Agregar dato** y eliminar cada dato. | Usar el servicio de memoria que ya emplea el chat. Probar con datos ficticios y verificar persistencia y borrado. |
| Guardado y avisos | **Guardar cambios**, estado temporal, recarga del perfil y actualizaciÃ³n de las preferencias dependientes. | La UI Qt puede separar guardado inmediato de deslizadores y guardado explÃ­cito. Cada control debe tener realimentaciÃ³n y conservar sus datos al reiniciar. |

### Ajustes adicionales accesibles desde el escritorio

- **Ajustes del avatar** en Preguntar: importar GIF, importar carpeta de sprites, vista previa, escala, movimiento reducido y **Usar avatar**. Leer avatares de la carpeta de datos del usuario y los recursos distribuidos. Conservar el formato antiguo por capas y los manifiestos de Zerai Mini. Importar una variante no requiere sustituir el avatar original.
- **Personalizar interfaz** en el maestro y los menÃºs: selector de tema, acrÃ­lico de Windows, transparencia, tamaÃ±o de pestaÃ±as y velocidad de animaciÃ³n. **Tema y atajo**: tema y atajo global de Preguntar, con validaciÃ³n, aviso de colisiÃ³n y persistencia.
- El respaldo tenÃ­a Frutiger Aero, Aero Dark, Aero Violet, Morado, Aero azul, Oscuro minimalista y Personalizado. Mantener el motor visual Qt para las variantes y resolver las preferencias existentes mediante mapeo explÃ­cito o temas equivalentes. Recuperar **Personalizado** con `tema_personalizado.json` sobre un estilo base, propuesta de colores con API, contraste, vista previa, **Aplicar**, **Deshacer** y **Restaurar paleta base**. Referencias en [`view/dialogo_personalizacion.py`](../view/dialogo_personalizacion.py), [`view/personalizado_panel.py`](../view/personalizado_panel.py) y `model/paleta_usuario.py`.
- Al cambiar tema deben actualizarse maestro, pestaÃ±as, paneles, botones, burbuja, cuadro, controles y diÃ¡logos ya abiertos. Mantener el borrador y las ejecuciones. El deslizador de transparencia debe cambiar el efecto real. Medirlo con una captura antes y despuÃ©s.

## 7. Inventario de la pestaÃ±a Programas

Referencia en [`view/tabs/programs_tab.py`](../view/tabs/programs_tab.py) y `model/config_manager.py`.

1. **Agregar nuevo programa**: nombre corto/alias y ruta. Ejemplos visibles como Godot, Edge y Discord. **Examinarâ€¦** selecciona ejecutable y sugiere el nombre del archivo si el alias estÃ¡ vacÃ­o. Qt ya admite seleccionar `.lnk`; puede conservarse si la ejecuciÃ³n lo admite.
2. **Agregar Programa**: requiere ambos campos y ruta existente. Muestra error en caso de dato incompleto o ruta invÃ¡lida, y Ã©xito con el alias. Guarda por perfil mediante `agregar_programa` y actualiza la lista sin reiniciar.
3. **Programas configurados**: lista desplazable, ordenada, con inicial/avatar de fila, alias **y ruta completa legible**, mÃ¡s **Eliminar** por entrada. Mostrar Â«AÃºn no has agregado ningÃºn programaÂ» en el estado vacÃ­o. Eliminar quita el alias, conserva el ejecutable y refresca.
4. **Uso posterior del alias**: el alias lo consume el asistente para abrir programas, ademÃ¡s de la acciÃ³n de Windows Â«Abrir programaÂ». Mantener la confirmaciÃ³n con objetivo concreto y respetar el perfil seleccionado. La pestaÃ±a de referencia era un administrador de alias. La acciÃ³n de apertura estaba en el asistente y las utilidades.
5. Al cambiar de perfil, refrescar automÃ¡ticamente. Probar una lista larga en el panel estrecho, una ruta con espacios, un alias con ruta que no existe y una apertura autorizada de un programa de prueba.

## 8. Maestro, pestaÃ±as, avatar y seguimiento

### Cuadro maestro y pestaÃ±as

Tomar como referencia [`view/app_window.py`](../view/app_window.py), en especial `_construir_boton_maestro`, `_menu_minimizar`, `_construir_avatar`, `_cambiar_vista` y `CajonDeslizante`.

- **MicrÃ³fono** para pausar/reanudar escucha continua, con icono/tooltip que explique el estado. El maestro se puede arrastrar. Doble clic en el orbe central alterna avatar. Flechas anterior/siguiente navegan por las vistas.
- **Minimizar todo** y **Minimizar solo este cuadro**. En el menÃº contextual del primero: solo maestro, todo menos avatar, todo incluido avatar, restaurar, personalizar. El maestro reducido se recupera desde su orbe/pÃ­ldora. Restaurar devuelve los controles y las superficies segÃºn el estado. Cerrar detiene escucha, trabajo y timers y libera recursos.
- **Preguntar** abre el cuadro completo y enfoca su editor. **Inicio** devuelve a Zerai a su posiciÃ³n inicial y guarda la posiciÃ³n. Dejar separaciÃ³n visible entre botones.
- El respaldo tenÃ­a cuatro estados en `_cambiar_vista`. Orden: (0) pestaÃ±as y avatar, (1) pestaÃ±as con avatar oculto, (2) pestaÃ±as y avatar ocultos, (3) avatar visible con pestaÃ±as ocultas. El tercer avance desde 0 entra a la vista centrada en el avatar. En esa vista el maestro se atenÃºa al apartar el cursor y se vuelve sÃ³lido al pasar sobre Ã©l. Aplicar la opacidad a la ventana Qt del maestro; su avatar y cuadro conservan su propia opacidad.
- **Maestro compacto**: la rama Qt auditada llama a `resize(250, 210)` aunque el contenido ocupa bastante menos en altura. Ajustar al `sizeHint()` del layout una vez medido, con mÃ¡rgenes compactos y una fila de acciones cÃ³moda. No usar el espacio sobrante para ocultar controles. Todos los orbes/pÃ­ldoras tienen tooltip. Los orbes nuevos `play` y `gear` deben hacer su acciÃ³n explicada; si reemplazan un control, asegurar la equivalencia en el inventario.
- Cajones de General, Programas y Chat en sus bordes. MenÃº de clic derecho con tamaÃ±os PequeÃ±a, Mediana y Grande, mover a izquierda/derecha/abajo, fijar/desfijar, abrir/cerrar. Recuperar los botones de ampliar/restaurar y de cerrar cada cajÃ³n. La vista ampliada permite trabajar cÃ³modo y vuelve al cajÃ³n conservando estado.
- Al iniciar, comprobar disponibilidad de Ollama para los roles locales sin bloquear la GUI, reflejar problemas de dependencias, activar escucha si estÃ¡ configurada y preparar la integraciÃ³n con Docker/Piston segÃºn la configuraciÃ³n. La UI sigue disponible si el motor local falla. Al cerrar, recuperar los pasos de `_cerrar_aplicacion`: cancelar, cerrar superficies y atajos, detener procesos registrados y cerrar el navegador de trabajo.

### Avatar y lÃ­mites de pantalla

Referencias en [`view/avatar_widget.py`](../view/avatar_widget.py), [`view/sprite_avatar.py`](../view/sprite_avatar.py) y `model/avatar_assets.py`. En Qt se implementa en [`view_qt/avatar_qt.py`](../view_qt/avatar_qt.py).

- **Centralizar todos los movimientos** en un mÃ©todo de colocaciÃ³n que calcule el rectÃ¡ngulo permitido. El Tk anterior limitaba x/y en `_ubicar`. En Qt seleccionar pantalla segÃºn puntero o rectÃ¡ngulo de referencia, usar `QScreen.availableGeometry()` y coordenadas globales lÃ³gicas, con origen real del monitor. Ajustar el avatar completo dentro del Ã¡rea. Si la figura no cabe a la escala elegida, limitar su tamaÃ±o efectivo o indicar el ajuste. Aplicar tambiÃ©n al restaurar posiciÃ³n, escalar, iniciar, animar, mover de monitor y cambiar geometrÃ­a/DPI. Probar un monitor con origen negativo y barra de tareas a un lado.
- **Guardar posiciÃ³n por perfil** al terminar un arrastre del usuario y al usar Inicio. Una caminata temporal junto a Preguntar no debe sobrescribir la posiciÃ³n elegida. Al escalar, conservar el pie como ancla cuando haya espacio. Si desaparece un monitor, recolocar.
- Restaurar avatar por capas, GIF, sprites/atlas, cachÃ© acotada de frames, posiciÃ³n y escala, mirada, parpadeo, boca sincronizada con voz y gestos. Usar el frame de mirada del manifiesto y mantenerlo una vez completado para izquierda/derecha. Los gestos que requieren parpadeo conservan sus ciclos. En Qt conviene comparar `(acciÃ³n, lado, frame)`, ya que dos direcciones pueden tener el mismo nÃºmero de frame y requerir un pixmap distinto. Limitar FPS y pausar al ocultar. Movimiento reducido conserva la colocaciÃ³n funcional.
- Gestos conservados en el respaldo: reposo, caminar, abrir, hablar, cÃ³digo, saludo, bÃºsqueda, ordenar, volumen, Ã©xito, error y molestia. Para volumen, acercarse a la zona de la barra del sistema. Para ordenar o acompaÃ±ar una ventana, elegir un lateral libre de esa ventana. Usar el manifiesto existente y un gesto de respaldo cuando falte un recurso.
- **Globo de respuesta/progreso** asociado al personaje, con posiciÃ³n limitada, legibilidad, cierre y acceso a ampliar. Respuestas breves visibles ahÃ­, cÃ³digos y diffs completos en Preguntar. Voz y globo deben poder funcionar de forma independiente. Emitir seÃ±ales Qt para cambios que nacen en trabajadores de voz y de agente.

### Movimiento A Â· la entrada compacta sigue al avatar

Referencia en [`view/entrada_avatar.py`](../view/entrada_avatar.py), `actualizar_hover`, `_rect_avatar`, `_colocar` y `mostrar`.

1. Pasar sobre la silueta visible muestra una burbuja discreta, redondeada, con contorno transparente y el tema activo. Aparece sin tomar el foco de la app que el usuario estÃ© usando. Un clic posterior permite escribir. Usar lÃ­mites de la figura, incluyendo transparencias del sprite donde se pueda.
2. Ubicar a la derecha de Zerai cuando quepa, a la izquierda cuando falte espacio y limitar x/y al Ã¡rea de trabajo. El mismo posicionamiento se actualiza cuando **se arrastra el avatar**, camina, cambia de tamaÃ±o o cambia de monitor. El globo tambiÃ©n se recoloca. En Qt conectar una seÃ±al de geometrÃ­a del avatar o su `moveEvent`/`resizeEvent` a la colocaciÃ³n del overlay. `quick_show` por sÃ­ sola solo calcula una posiciÃ³n al abrir.
3. Pasar el cursor del avatar al editor sin que desaparezca. Dar una breve tolerancia al cruzar el espacio entre ambos. Al salir del avatar y de la burbuja, plegarla aunque tenga un borrador o el menÃº desplegado. El borrador reaparece en el siguiente hover. Evitar que Esc o Ã— la vuelvan a abrir de inmediato mientras el cursor siga sobre la figura.
4. Editor de una lÃ­nea inicial que crece hasta seis y despuÃ©s desplaza internamente. Al crecer aparece **Ã—** y se mantiene mientras se escribe. **Enter** envÃ­a, **MayÃºs + Enter** inserta lÃ­nea, **Esc** y **Ã—** pliegan conservando borrador.
5. El hover muestra solo el editor y **Ã—**. El primer clic derecho sobre Zerai despliega opciones debajo y el segundo vuelve al campo compacto. Ambos estados se pliegan cuando el cursor sale. **Chat/CÃ³digo** y **API/Local** se muestran en las opciones. CÃ³digo desde la burbuja usa **Simple**. **Preguntar** lleva el borrador al cuadro completo. Doble clic tambiÃ©n puede abrir Preguntar.

### Movimiento B Â· Zerai acompaÃ±a al cuadro completo

Referencia en [`view/cuadro_rapido.py`](../view/cuadro_rapido.py), `mostrar`, `ocultar`, `_al_mover_ventana`, `_seguir_con_avatar`, y `view/avatar_widget.py::caminar_junto_a`.

1. **Preguntar**, doble clic en el avatar o **Ctrl + Alt + Espacio** abren el cuadro completo. El atajo es global, configurable, y alterna mostrar/plegar. Abrir guarda la posiciÃ³n anterior del avatar, muestra el editor y le da foco. Zerai camina hacia el lateral libre del cuadro y hace el gesto de apertura.
2. Mover **el cuadro completo** actualiza el destino de Zerai. El respaldo agrupaba cambios de posiciÃ³n en un plazo de unos 160 ms, escogÃ­a lado y alineaba cerca del borde inferior del cuadro. En Qt usar `moveEvent` con `QTimer` de disparo Ãºnico, reusar la animaciÃ³n y limitar los dos rectÃ¡ngulos a la pantalla. Filtrar eventos de resize si la posiciÃ³n y el destino no cambiaron.
3. Si el usuario **arrastra a Zerai** mientras escribe en una superficie anclada a ella, la entrada compacta o el compositor en modo anclado se recoloca con la figura. Si el cuadro completo queda en modo independiente, al volver a moverlo toma el control del destino del avatar. Mantener una sola direcciÃ³n de seguimiento por evento (arrastre de avatar â†’ overlay anclado; arrastre del cuadro completo â†’ destino de Zerai). Evitar un bucle de movimientos recÃ­procos y que la animaciÃ³n interrumpa un arrastre manual.
4. Plegar cancela el seguimiento pendiente y, cuando corresponde, devuelve a Zerai al punto que tenÃ­a antes de abrir. Con movimiento reducido el avatar puede colocarse directamente en el destino. El borrador, adjuntos y resultados se conservan. Cerrar el chat principal no debe cerrar el cuadro ni impedir usarlo.
5. El cuadro completo tenÃ­a **Ajustes**, **Plegar**, editor multilÃ­nea, **Chat/CÃ³digo**, **API**, **Simple/Constructor**, **Acciones**, **Adjuntarâ€¦**, **Enviar** y **Detener**. En Constructor mostraba carpeta, **Proyectoâ€¦**, **Sesiones**, **Reanudar**. Al responder ofrecÃ­a **Copiar Markdown**, **Ampliar**, **Actividad**, **Plegar respuesta** y copia exacta por bloque. Paneles de acciones incrustados permitÃ­an volver al compositor. Replicar capacidades dentro del diseÃ±o Qt.

### Puntos de integraciÃ³n en Qt

| Evento | DueÃ±o del movimiento | Cambio que debe producir |
| --- | --- | --- |
| Hover sobre avatar | Avatar | Mostrar editor compacto con geometrÃ­a derivada de la figura. |
| Arrastre o animaciÃ³n del avatar | Avatar | Recolocar entrada y globo. Si el cuadro estÃ¡ anclado a la figura, moverlo sin programar una caminata de vuelta. |
| Abrir Preguntar desde el maestro o el atajo | Cuadro completo | Mostrar y enfocar, guardar posiciÃ³n previa y emitir un destino de caminata para Zerai. |
| Arrastrar Preguntar por su cabecera | Cuadro completo | Recalcular el lateral libre y actualizar el destino de la animaciÃ³n con un timer cancelable. |
| Inicio, plegar o ocultar | Controlador de ventanas | Cancelar seguimiento y aplicar el destino correspondiente. Conservar el borrador y recolocar los overlays visibles. |

Para limitar un rectÃ¡ngulo en Qt, usar el mÃ­nimo del Ã¡rea en cada eje y como mÃ¡ximo el extremo exclusivo del Ã¡rea menos el tamaÃ±o de la ventana. Si el tamaÃ±o supera el Ã¡rea, ajustar el tamaÃ±o primero. Para elegir lateral, evaluar candidatos a derecha e izquierda usando la figura o cuadro completos, preferir el que quepa y ajustar el candidato si ambos rebasan. Reutilizar ese cÃ¡lculo para hover, globo y destino de caminata. Mantener separado el estado de geometrÃ­a temporal y el de posiciÃ³n persistida.

## 9. Acciones del avatar y utilidades

Restaurar la jerarquÃ­a de [`view/entrada_avatar.py`](../view/entrada_avatar.py), [`view/cuadro_rapido.py`](../view/cuadro_rapido.py) y [`view/menu_local.py`](../view/menu_local.py). En vista compacta mostrar pocas opciones contextuales y un nivel Â«MÃ¡s accionesÂ». El catÃ¡logo completo permanece accesible sin exigir que el usuario abra Chat.

| Entrada | FunciÃ³n y resultado |
| --- | --- |
| Chat â†’ **Volumen** | Escribir en el mismo campo. `40` fija el 40 %, `+10` o `-10` ajustan puntos, y una peticiÃ³n explÃ­cita de volumen tambiÃ©n se puede interpretar. Enter aplica al dispositivo predeterminado y muestra el nivel. Limitar a 0â€“100 y conservar la entrada invÃ¡lida. El panel completo permite elegir dispositivo. Abrir configuraciÃ³n de sonido es una acciÃ³n distinta. |
| Chat â†’ **Mirar pantalla** | Escribir una pregunta, conservar el objetivo de ventana obtenido antes de dar foco a Zerai, identificar fuente y proveedor, mostrar Autorizar/Cancelar, capturar y entregar anÃ¡lisis. |
| **Opciones de pantalla** | Ventana activa, monitor o escritorio completo, **Capturar y analizar**, **Seguir 60 s** y **Detener**. SesiÃ³n visible, hasta 60 segundos por activaciÃ³n, mÃ¡ximo una captura cada tres segundos, una inferencia a la vez y omisiÃ³n de imÃ¡genes idÃ©nticas. Validar archivo y capacidad, mostrar errores. [Referencia](../view/pantalla_panel.py). |
| CÃ³digo â†’ **Revisar archivo** | Abre Preguntar en Simple y selecciona el archivo que se va a leer. |
| CÃ³digo â†’ **Constructor** | Abre Preguntar en Constructor, conserva borrador, muestra proyecto y permisos. |
| CÃ³digo â†’ **Investigar con API** | Usa el tema escrito, ejecuta investigaciÃ³n con el perfil de CÃ³digo y presenta fuentes e informe sin cambiar la preferencia del resto de mensajes. |
| **Archivos** | Buscar archivos, abrir carpeta elegida, ordenar y recuperar carpetas, crear Excel. Buscar puede filtrar por nombre, tipo, fecha o contenido segÃºn el flujo; mostrar resultados copiables y abrir ubicaciÃ³n. |
| **Ordenar carpeta** | Elegir carpeta y escribir reglas, vista previa, validar rutas y colisiones, guardar inventario inicial JSON y registrar cada movimiento. **Aplicar**, **Conservar**, **Deshacer** y recuperar un diario tras reiniciar. Mostrar conflictos de cambios externos. [Panel](../view/orden_panel.py) y [diario](../services/orden_carpetas.py). |
| **Sistema** | Volumen, diagnÃ³stico de RAM/disco/procesos/puertos/conectividad/Git segÃºn alcance, administrador de tareas y adaptadores. |
| **ConfiguraciÃ³n de Windows** | WiFi, Bluetooth, baterÃ­a, pantalla, sonido, Windows Update, modo aviÃ³n, aplicaciones, fecha y hora, almacenamiento, privacidad y cuentas. |
| **Adaptador de red / Reconectar** | Elegir adaptador y mostrar efecto. Guardar estado al desactivar y ofrecer **Reconectar** local aunque la API ya no estÃ© disponible. Respetar elevaciÃ³n de Windows. |
| **Internet** | BÃºsqueda directa en Google con la consulta del usuario e investigaciÃ³n con API como operaciÃ³n separada. |
| **Herramientas** | Recordatorios, pantalla, CMD literal, liberar memoria del modelo e instalar/activar Quality Gate (Docker) segÃºn disponibilidad y permisos. |
| **Abrir programa / preparar espacio** | Revisar alias, aplicaciÃ³n y carpeta antes de abrir. Una propuesta API pasa por validaciÃ³n de acciÃ³n y parÃ¡metros. |
| **CMD literal** | Mostrar el comando exacto y la carpeta antes de ejecutar, resultado, salida de error, cÃ³digo de salida, plazo y Detener. Conservar PowerShell en los flujos que ya lo usan. |
| **Ajustes** | Avatar, tema y atajo, personalizaciÃ³n de interfaz, y revocaciÃ³n de permisos cuando corresponda. |

El [panel de acciones](../view/acciones_panel.py) ofrecÃ­a **Proponer con API**, **CMD literal**, **Buscar nombre**, **Abrir programa**, **DiagnÃ³stico**, **Volumen**, **Adaptador de red**, **Recordatorio** y **Reconectar**. Tiene selector de carpeta/dispositivo donde aplica, vista previa de acciÃ³n, permiso, cancelar, salida copiable y apertura de ubicaciÃ³n. Reusar [`services/windows_actions.py`](../services/windows_actions.py) y el registro; limitarse a propuestas validadas con sus parÃ¡metros concretos. Preservar la confirmaciÃ³n para acciones sensibles y el caso de volumen explÃ­cito aceptado desde el propio campo con Enter.

### CatÃ¡logo del backend de referencia

El registro de `65756e5` tiene **55 declaraciones de herramientas** en [`services/tools/catalogo.py`](../services/tools/catalogo.py). La cifra de 42 del README describe un momento anterior. Los nombres siguientes corresponden al respaldo auditado. El catÃ¡logo se expone segÃºn el modo, los permisos y las capacidades del proveedor.

| Ãrea | Herramientas |
| --- | --- |
| Archivos del proyecto | `leer`, `listar`, `crear`, `editar`, `agregar`, `mover`, `mkdir`, `eliminar`, `buscar`, `localizar`, `simbolos`, `buscar_archivos`. |
| EjecuciÃ³n, entornos y datos | `verificar`, `ejecutar_python`, `ejecutar`, `procesos_agente`, `entorno`, `instalar`, `descargar`, `probar`, `sql_ejecutar`. |
| Equipo y UI | `procesos`, `info_sistema`, `finalizar_proceso`, `capturar_pagina`, `capturar_pantalla`, `ui_web`, `ui_escritorio`. |
| Memoria, tareas, datos actuales | `memoria_leer`, `memoria_guardar`, `tarea_crear`, `tarea_listar`, `hora`, `clima`. |
| Internet y recursos | `buscar_web`, `leer_web`, `buscar_imagenes`. |
| Plan y notas | `plan`, `plan_marcar`, `plan_eliminar`, `plan_leer`, `notas_guardar`, `notas_leer`. |
| Acciones de escritorio | `volumen`, `abrir_carpeta`, `abrir_programa`, `abrir`, `red`, `diagnosticar`, `recordatorio`, `excel`, `organizar_archivos`, `control_sistema`, `investigar`, `buscar_archivo`. |

Mantener una validaciÃ³n de parÃ¡metros comÃºn para herramientas textuales y nativas. Mostrar denegaciÃ³n, cancelaciÃ³n, timeout, fallo y Ã©xito como resultados distintos. Mantener sugerencias ante nombres invÃ¡lidos. Los artefactos de la herramienta se vinculan con su ejecuciÃ³n y proyecto. Los botones de utilidades reutilizan servicios deterministas cuando la peticiÃ³n no necesita un modelo.

## 10. Plan de restauraciÃ³n para OpenCode

### Fase 1 Â· Controlador de turnos y correcciones inmediatas

1. Trabajar sobre `CambioUI`, usando los widgets de `view_qt` y el motor visual actual. Inventariar las seÃ±ales conectadas y extraer las que deban compartir Chat, entrada compacta y Preguntar.
2. Corregir el botÃ³n Local/API con `setText` y `update` cuando corresponda al pintado personalizado. Darle ancho basado en su texto, tamaÃ±o mÃ­nimo y `sizePolicy`. Cargar las preferencias actuales y volver a leerlas al cambiar de rol/perfil. Hacer que el selector de Chat afecte el envÃ­o. Probar ambos roles con un proveedor simulado.
3. Crear un controlador de turno que reciba modo explÃ­cito, backend, carpeta, sesiÃ³n y adjuntos y cree un `RunContext`. Pasar callbacks con ID a Qt. Conservar el objeto para Detener y filtrar seÃ±ales tardÃ­as. Portar preparaciÃ³n de adjuntos y distinguir los tres modos.
4. Corregir la altura del maestro, separaciÃ³n de Preguntar/Inicio y tooltips. AÃ±adir ConfiguraciÃ³n API a Chat y restaurar el menÃº superior con Copiar chat disponible durante streaming.
5. Portar selecciÃ³n real de sesiones, persistencia y permisos con detalles, autorizaciÃ³n Ãºnica/total y cancelaciÃ³n. Prueba mÃ­nima de dos turnos y de detener y reenviar.

### Fase 2 Â· Avatar, entrada compacta y Preguntar

1. Implementar el mÃ©todo comÃºn de lÃ­mites de pantalla y seÃ±ales de geometrÃ­a. Probar extremos, cambios de tamaÃ±o y monitores antes de habilitar el seguimiento.
2. Crear una burbuja Qt compacta junto al avatar, con editor expandible, foco bajo demanda, borrador y menÃº contextual. Conectar movimiento A y globo.
3. Portar cuadro completo con contenido y modo dinÃ¡micos, atajo global, foco y borrador. Conectar movimiento B, retorno al plegar y posicionamiento del modo anclado. Confirmar ambas direcciones de movimiento sin realimentaciÃ³n.
4. Integrar importaciÃ³n, escala y posiciÃ³n de avatar y gestos, estado de voz, modo de movimiento reducido y pausa del timer. Restaurar vistas de visibilidad, maestro reducido y retorno a Inicio.

### Fase 3 Â· Paridad de los paneles y utilidades

1. Completar Chat, Markdown y las acciones de ambos menÃºs. Renderizar actividad estructurada, pensamiento cuando lo exponga el proveedor, progreso, diffs y capturas.
2. Portar el editor API y recursos del agente, ademÃ¡s de General con todas sus secciones de voz, micrÃ³fono, memoria, carpeta y perfiles. Completar Programas con validaciones y una lista utilizable.
3. Conectar menÃºs y paneles de Windows, pantalla, orden reversible y reanudaciÃ³n de diarios. Probar autorizaciÃ³n y denegaciÃ³n con dobles de servicio antes de acciones sobre el equipo.
4. Integrar personalizaciÃ³n y temas en el motor Aero, incluida la paleta por JSON. Verificar ventanas abiertas, estado de los controles y contraste en todos los temas.

### Fase 4 Â· Constructor real y entrega

1. Con un proyecto de prueba, enviar desde Preguntar con Chat cerrado. Probar flujo local simple de Fibonacci y un proyecto real con API. Comprobar que Simple no cambia archivos y que Constructor crea o edita, muestra diff, ejecuta pruebas y entrega artefactos.
2. Validar continuaciÃ³n por corte, salida vacÃ­a, reconexiÃ³n y cancelaciÃ³n con proveedor simulado. Probar una ediciÃ³n real con API y reanudar desde el mismo checkpoint. Confirmar que no se repiten escrituras confirmadas o inciertas.
3. Para escritorio, reproducir un error de lanzador y corregirlo en el mismo turno. Probar la interacciÃ³n, aserciÃ³n, captura y cierre. Para web, verificar recorrido real, cambios, persistencia y consola. Si el entorno omite una prueba, registrar el motivo.
4. Ejecutar regresiÃ³n de backend y recorridos PySide6. Adjuntar resultados por secciÃ³n y capturas de General, Programas, Chat, maestro compacto, hover, Preguntar y seguimiento, en vista estrecha y ampliada.

### Matriz mÃ­nima de aceptaciÃ³n

| ID | Prueba | Resultado verificable |
| --- | --- | --- |
| Q01 | Iniciar desde el acceso directo. | Se usa Qt y se ven los temas nuevos. Los iconos tienen tooltip y nombres accesibles. Maestro sin hueco inferior innecesario. |
| Q02 | Hover, mover avatar, pasar al campo, escribir mÃ¡s de seis lÃ­neas, plegar y reabrir. | Sigue la figura y permanece en pantalla. El hover preserva el foco ajeno. Se conserva el borrador y el scroll interno. |
| Q03 | Abrir Preguntar por botÃ³n, doble clic y atajo; arrastrarlo a dos lados. | Zerai camina al lado disponible, sigue el cuadro, no se sale y retorna al plegarlo. |
| Q04 | Arrastrar avatar hacia cuatro bordes y entre monitores; ajustar escala. | La figura permanece visible y la ubicaciÃ³n y escala sobreviven al reinicio. Probar escala de Windows de 125 %. |
| Q05 | Clic derecho en Zerai y vistas del maestro. | MenÃº compacto contextual. Tercer avance oculta pestaÃ±as y recupera avatar. El maestro cambia de opacidad con hover. |
| Q06 | Cambiar Local/API en Chat y CÃ³digo desde las tres superficies. | Estado sincronizado por rol. La llamada usa el modelo correspondiente y un cambio posterior no afecta el turno en curso. |
| Q07 | Abrir ConfiguraciÃ³n API, guardar dos perfiles y probar conexiÃ³n. | Se respetan Chat/CÃ³digo/VisiÃ³n, credenciales enmascaradas, endpoint local opcional y los recursos de agente. |
| Q08 | Chat con identidad, CÃ³digo Simple y Constructor desde el cuadro. | Roleplay con identidad del perfil; Markdown completo copiable; Constructor muestra proyecto, actividad, diff y prueba. |
| Q09 | Enviar dos bloques y una cerca parcial; copiar bloque y chat durante streaming. | Copia exacta sin etiqueta de lenguaje dentro del cÃ³digo, sin perder lÃ­neas, y parcial visible. |
| Q10 | Arrastrar documentos e imagen; retirar uno y enviar. | Se usa el contenido y el proveedor visual vÃ¡lido, sin enviar el adjunto retirado. |
| Q11 | Detener, cambiar sesiÃ³n, reabrir y reanudar. | Sin seÃ±ales de trabajadores anteriores. Contexto, conversaciÃ³n, permisos y operaciones se asignan a su sesiÃ³n. |
| Q12 | Denegar, Autorizar y Autorizar todo; cambiar de sesiÃ³n. | Solo se ejecutan las acciones aprobadas. Se ven los parÃ¡metros reales. La autorizaciÃ³n total se puede revocar. |
| Q13 | Abrir General, cambiar perfil y probar voz, micrÃ³fono y activaciÃ³n. | Los campos se actualizan. Se conservan voz, tono, dinamismo, velocidad, dispositivo, vocabulario, memoria y carpeta. |
| Q14 | Agregar/retirar programa, validar ruta inexistente y abrir alias autorizado. | Lista desplazable con rutas y estado correcto, persistencia por perfil. |
| Q15 | Volumen, pantalla, CMD, bÃºsqueda y orden reversible. | Volumen informa nivel; pantalla pide permiso; CMD informa cÃ³digo; bÃºsqueda muestra resultados; orden restaura desde el diario. |
| Q16 | Cambiar tema con ventanas abiertas y una peticiÃ³n escrita. | Colores y efectos se actualizan; el borrador y el funcionamiento se conservan. Personalizado puede aplicarse, deshacerse y restaurarse. |
| Q17 | Constructor API con fallo de arranque y captura. | Guarda error, repara y verifica. La captura corresponde a la ventana del proyecto. Cierra procesos y conserva evidencia. |

### Criterios de tamaÃ±o y animaciÃ³n aÃ±adidos tras la Fase 4

- Mantener cristal y colores de Aero con dimensiones compactas en pÃ­xeles lÃ³gicos de Qt. Referencias de la implementaciÃ³n: burbuja inicial de 246 Ã— 34; menÃº contextual de 246 Ã— 84; Cuadro rÃ¡pido vacÃ­o de 360 Ã— 150; cajones de 308 Ã— 370; Chat de 600 Ã— 450 con panel de agente; pestaÃ±as laterales de 28 Ã— 156 e inferior de 90 Ã— 26. El contenido largo crece hasta el lÃ­mite de su editor o se desplaza. Ampliar Chat queda como acciÃ³n explÃ­cita.
- Ampliar Q02 y Q05 con el ciclo completo: hover â†’ clic derecho â†’ segundo clic derecho â†’ salir. Comprobar que Cerrar, Ã— y Esc pliegan y conservan el borrador. **Preguntar abre el Cuadro rÃ¡pido** (ventana independiente); se pliega con Cerrar, Ã— o Esc.
- Verificar que el desplazamiento activo usa la secuencia caminar orientada hacia el destino y que pasa a abrir al llegar a Preguntar. Comprobar que las poses de izquierda/derecha mantienen su cuadro final, mientras la mirada central puede parpadear. Probar tambiÃ©n hablar, saludo, molestia, bÃºsqueda, cÃ³digo, orden, volumen, Ã©xito y error.

Usar como referencia `tests/test_chat_ui.py`, `tests/test_session_runtime.py`, `tests/test_generation_runtime.py`, `tests/test_avatar_y_orden.py`, `tests/test_acciones_windows.py`, `tests/test_escritorio.py`, `tests/test_acceptance_regressions.py` y `run/acceptance_panel.py`. Los recorridos histÃ³ricos de UI prueban principalmente Tk. Agregar pruebas Qt para las conexiones nuevas y un recorrido Windows con el acceso directo. Las pruebas con mocks sirven para casos deterministas y deben distinguirse de las comprobaciones de ventana, audio o proveedor en vivo.

## 11. AuditorÃ­a final Â· quÃ© se perdiÃ³ en el camino Qt

**Lectura de cÃ³digo de `13e4e3f`.** Los defectos observados por el usuario se atribuyen aquÃ­ a conexiones o flujos concretos. AdemÃ¡s se reprodujo el error de Local/API con widgets PySide6 en modo offscreen y el guardado simulado. La preferencia cambiÃ³ a API, ocurriÃ³ `AttributeError` por `set_text` y la etiqueta siguiÃ³ mostrando Â«LocalÂ». La matriz anterior define cÃ³mo verificar cada flujo una vez portado.

| Ãrea | Lo que existe en Qt | PÃ©rdida o regresiÃ³n confirmada por cÃ³digo |
| --- | --- | --- |
| Arranque | `launcher.pyw` inicia PySide6 y el motor nuevo. | Las pantallas de Tk siguen guardadas y ya no estÃ¡n en el camino del usuario cuando Qt inicia. Un arreglo hecho Ãºnicamente en `view/` no arregla ese acceso. |
| Maestro y tooltips | Orbes, Preguntar, Iniciar, cierre, 250Ã—210. | `o_mic`, `o_play`, `o_gear`, `o_left`, `o_star` y `o_right` carecen de sus conexiones funcionales en `ZeraiApp._construir`. Altura fija, sin ciclo de visibilidad, atenuaciÃ³n, menÃºs completos de minimizar/restaurar ni tooltips equivalentes. |
| PestaÃ±as | Tres pestaÃ±as y cajones. Chat se puede ampliar y volver. | Falta el menÃº de fijar, mover y tamaÃ±o, y la paridad de maximizar/cerrar en las otras pestaÃ±as. |
| Avatar | Lee atlas, mueve la ventana, tiene mirada, parpadeo y timer. | `mouseMoveEvent` llama a `move` sin lÃ­mites; `cargar` ignora escala y posiciÃ³n persistida, y `escala` no estÃ¡ conectada al slider. El slider escribe enteros donde el respaldo usa factores. Falta flujo de importaciÃ³n, capas, movimiento reducido y gestos de acompaÃ±amiento. |
| Entrada compacta | Clic derecho y doble clic abren `quick_show`. | No existe la superficie de hover, borrador creciente ni ancla con seÃ±ales de geometrÃ­a. Clic derecho abre un cuadro independiente en vez del menÃº compacto. |
| Preguntar | `self.quick` es un compositor bÃ¡sico con menÃºs en lÃ­nea. | `quick_show` coloca el cuadro una vez junto al avatar. No hay `moveEvent` de seguimiento, destino de caminata, retorno al plegar ni atajo. Faltan opciones de Constructor, proyecto, adjuntos, sesiones, reanudar, actividad, detener, respuesta/copia y gestiÃ³n de borrador. |
| Proveedor del cuadro | BotÃ³n Â«LocalÂ» y preferencia escrita. | `_quick_toggle_api` guarda la preferencia y llama `self.quick_api.set_text`. `BotonGel` hereda de `Pill`/`QPushButton`, cuyo mÃ©todo es `setText`. El fallo sucede despuÃ©s de guardar, por lo que etiqueta y configuraciÃ³n pueden divergir. TambiÃ©n falta refrescar el valor al entrar o cambiar de rol. |
| Chat y ConfiguraciÃ³n API | Combo Chat/CÃ³digo, combo Local/API y algunos iconos recuperados. | `chk_api` no participa en el envÃ­o ni tiene conexiÃ³n a preferencias. El worker solo recibe `es_codigo` y falta el modo explÃ­cito. El editor de proveedores y los controles por rol no se exponen en Qt. |
| Chat y permisos | Ventana SÃ­/No para una acciÃ³n. | `_permiso` recibe detalles y emite solo el nombre. Faltan alcance, comando/ruta, Autorizar todo y revocaciÃ³n. Algunas acciones rÃ¡pidas ejecutan servicios directamente y deben revisarse. |
| Copia y herramientas del chat | Voz, detener, panel, adjunto, separar, combo y Enviar estÃ¡n visibles. | Faltan ambos menÃºs â‹¯, copiar chat, nuevo/regenerar, micrÃ³fono manual, acciones por mensaje, recursos, bÃºsquedas, investigaciÃ³n, depurador y envÃ­o visual completo. |
| Streaming y pensamiento | Puente `token`, `traza`, `respuesta`; Ã¡rea de agente. | `_on_token` solo asigna `_buf` y no repinta. No se pasa `on_reasoning_cb`. `set_traza` agrega `str(evento)`: el plan, pensamiento, checklist, duraciones, diffs, artefactos y estados no tienen representaciÃ³n funcional equivalente. |
| CancelaciÃ³n | BotÃ³n Detener conectado. | `_detener` consulta `actual()` en el hilo de UI, mientras la generaciÃ³n crea su contexto en el trabajador. No conserva un `RunContext` que pueda cancelar. TambiÃ©n faltan ID en las seÃ±ales y filtrado de eventos tardÃ­os. |
| Adjuntos y Markdown | Un selector de archivo y un renderer de cercas bÃ¡sico. | Se pasa una ruta como `texto_adjunto`. Faltan extracciÃ³n de contenido, vista previa, arrastre, adjuntos mÃºltiples y visiÃ³n. La cerca se parte por texto literal, sin parser de lenguaje/parcial ni copia por bloque. |
| Sesiones | Combo y lectura de mensajes por ID. | `_cargar_sesion` repinta; no activa ni retoma el contexto. Faltan estado real de proyecto, plan, parcial, permisos y Reanudar. |
| General | Perfil, avatar, escala visual, nombres, gÃ©neros y personalidad. | El selector de perfil carece de conexiÃ³n a activaciÃ³n. El avatar se lista desde recursos y su escala no llega a la vista. Faltan tono, textos automÃ¡ticos, TTS, voz de entrada, wake word, pruebas, dispositivos, carpeta de trabajo, perfil de voz, vocabulario y memoria. |
| Programas | Agregar, Examinar, listar alias y Eliminar. | Faltan validaciÃ³n de ruta, sugerencia de alias, avisos, ruta visible, estado vacÃ­o, orden y scroll de lista. |
| Acciones de Windows | Volumen abre ajustes de sonido; Pantalla abre ajustes; Internet abre Google y Archivos abre Descargas. | Los botones son accesos bÃ¡sicos. Faltan entrada de volumen real, captura/seguimiento, consulta web, bÃºsqueda de archivos, orden reversible, diagnÃ³stico, red con recuperaciÃ³n, programas, recordatorios, CMD y sus permisos/resultados desde el avatar. |
| PersonalizaciÃ³n | Tres temas Aero y slider de transparencia. | El slider guarda un valor pero el acrÃ­lico Qt recibe una opacidad fija en el fallback. Faltan ajuste funcional del efecto, paleta Personalizado, tamaÃ±o de pestaÃ±as, velocidad, atajo y propagaciÃ³n de preferencias antiguas. |
| Respuesta junto a Zerai | Hay clase `Globo` y callbacks de animaciÃ³n de voz. | `_on_respuesta` solo aÃ±ade al chat; el globo no recibe la respuesta/progreso normal. Las llamadas de voz deben pasar por el hilo UI. |
| VerificaciÃ³n del Constructor | Los servicios y herramientas permanecen en la rama. | La vista Qt no ofrece la orquestaciÃ³n completa de modo, proyecto, controles, aprobaciÃ³n, captura, diffs, resultados y reanudaciÃ³n para usar y verificar esas capacidades. |

### InstrucciÃ³n lista para OpenCode

> Implementa este documento en `CambioUI` con PySide6. Conserva el diseÃ±o Frutiger Aero actual y toma `65756e5` como fuente del comportamiento. Empieza por el controlador compartido, los controles sin conexiÃ³n y los dos movimientos de seguimiento. DespuÃ©s porta cada secciÃ³n de Chat, General, Programas y las utilidades con sus servicios reales. Recorre Q01â€“Q17 y registra quÃ© comprobaste y quÃ© requiere un dispositivo o proveedor real. La entrega se evalÃºa desde el acceso directo que inicia Qt.

## 12. Recorrido Q01â€“Q17 (CambioUI, PySide6)

Comprobado con `scripts/check_qt.py`, capturas en `docs/capturas_qt/` y el script offscreen de verificaciÃ³n (`Q01â€“Q16` simulados salvo nota). RAM en reposo ~54 MB privada; con General+Programas+Chat+cuadro+personalizar abiertos ~95 MB privada (aviso >70 MB solo con todo abierto).

| Q | Estado | ComprobaciÃ³n | Requiere dispositivo/proveedor real |
| --- | --- | --- | --- |
| Q01 | PASS | `launcher.pyw`/`main_qt.main()` inician Qt; tooltips y nombres accesibles; maestro compacto. | No |
| Q02 | PASS (simulado) | Entrada multilinea con autoaltura y borrador conservado al ocultar/mostrar. | Hover/foco y scroll fino en vivo |
| Q03 | PASS (simulado) | `quick_show`, arrastre y `_lado_libre` devuelven posiciones distintas dentro de pantalla. | Caminata visible y dos monitores |
| Q04 | Parcial | LÃ­mites y persistencia de avatar implementados. | Arrastre a 4 bordes, multimonitor y DPI 125 % |
| Q05 | PASS (simulado) | Vistas del maestro ocultan pestaÃ±as/avatar; toggle de avatar. | MenÃº contextual y opacidad hover en vivo |
| Q06 | PASS (simulado) | Local/API sincronizado por rol desde cuadro y chat; turno en curso aislado por `run_id`. | Llamada real al proveedor |
| Q07 | Parcial | `DialogoApiQt` construye y guarda perfiles. | Probar conexiÃ³n con credenciales reales |
| Q08 | PASS (simulado) | Chat/CÃ³digo/Constructor desde cuadro; fila de proyecto en Constructor. | Roleplay/Constructor con proveedor |
| Q09 | PASS (simulado) | `_md` conserva cercas completas y parciales; copia por bloques en menÃº â‹¯. | Copiar al portapapeles durante streaming en vivo |
| Q10 | PASS (simulado) | Adjuntos mÃºltiples, chips y retiro; drag&drop aceptado. | VisiÃ³n con proveedor y archivos reales |
| Q11 | PASS (simulado) | Sesiones listadas/retomadas; `_detener` cancela `RunContext` y filtra seÃ±ales tardÃ­as. | Reanudar tras cierre real con trabajo largo |
| Q12 | PASS (simulado) | Permiso con Autorizar/Autorizar todo/Denegar y revocaciÃ³n. | DiÃ¡logo en vivo con acciÃ³n riesgosa |
| Q13 | PASS (simulado) | General guarda identidad, voz, mic, carpeta, vocabulario y memoria. | Pruebas de voz/micrÃ³fono/activaciÃ³n con audio |
| Q14 | PASS (simulado) | Ruta inexistente rechazada, alias sugerido, lista con ruta y estado vacÃ­o. | Abrir alias autorizado en vivo |
| Q15 | Parcial | Captura, orden reversible y bÃºsqueda conectados a servicios. | Volumen/CMD/orden sobre archivos reales |
| Q16 | PASS (simulado) | Cambio de tema con ventanas abiertas; Personalizado aplica/deshace/restaura. | PeticiÃ³n escrita a API de cÃ³digo |
| Q17 | Pendiente | Servicios de verificaciÃ³n disponibles. | Constructor API con fallo de arranque y captura real |

## 13. Fase 4 Â· resultados en vivo (CambioUI)

Entorno: Windows, DPR 1.25, 1 monitor, perfil API `deepseek-flash`, `vision_local=False`. Scripts reproducibles: `scripts/fase4_check.py`, `scripts/fase4_constructor_smoke.py`, `scripts/fase4_web_smoke.py`.

### Recorridos

- **Hover y foco (Q02â€“Q03, en vivo).** Burbuja compacta en 150 ms sin robar foco (Bloc de notas siguiÃ³ en primer plano), sigue al avatar, conserva el borrador al plegarse y el clic le da foco. El cuadro completo enfoca el editor y Zerai camina al abrirlo y al moverlo. Captura: `docs/capturas_qt/fase4_hover.png`.
- **Voz (Q13, en vivo).** Piper `es-hikari-medium` listo y reproducciÃ³n sin errores; micrÃ³fono captura (RMS 0.00011 en silencio); dictado por tuberÃ­a real estado `confirmar` con audio sintetizado; wake con voz sintÃ©tica poco fiable. Falta voz humana real para dictado/wake.
- **VisiÃ³n y API (Q07, Q10, en vivo).** Perfiles chat/cÃ³digo/visiÃ³n disponibles. La imagen de prueba (cuadrado rojo, cÃ­rculo azul) se describe correctamente por API. `vision_local` permanece desactivado.
- **Constructor API de escritorio (Q08, Q11, Q17, en vivo headless).** Proyecto aislado con `lanzador.bat` roto: error real `ModuleNotFoundError: config_app`; el agente creÃ³ `config_app.py`, reescribiÃ³ `app.py`, abriÃ³ la app real, pulsÃ³ el botÃ³n, guardÃ³ `captura_verificacion.png` y cerrÃ³ el proceso. Checkpoint con plan 8/8 y `ui_escritorio` completo. InterrupciÃ³n a los 25 s con estado `interrumpido`; reanudaciÃ³n en 84 s con `run_id` nuevo, objetivo conservado y sin bloqueo de repeticiÃ³n. Evidencia: `docs/capturas_qt/fase4_constructor_smoke.json`, `fase4_constructor_smoke.log` y `fase4_constructor_capture.png`.
- **Web FastAPI+SQLite (Q08/Q11/Q17 web, en vivo).** Se crearon `app.py`, estÃ¡ticos, pruebas y `tareas.db`; prioridad y filtros por estado/prioridad presentes en cÃ³digo y en navegador (`fase4_web_capture.png`). La migraciÃ³n `init_db()` se ejecutÃ³ dos veces (idempotente): aÃ±adiÃ³ `prioridad` y conservÃ³ la fila existente con `media`. El turno de reanudaciÃ³n alcanzÃ³ el lÃ­mite de 300 s y quedÃ³ interrumpido, por lo que la migraciÃ³n de `tareas.db` no se aplicÃ³ sola antes del corte. Evidencia: `docs/capturas_qt/fase4_web_smoke.json`, `fase4_web_smoke.log`.
- **Escala, bordes y DPI (Q04).** DPR real 1.25; lÃ­mites de avatar y posiciÃ³n persistida verificados. La posiciÃ³n guardada acepta la clave antigua `avatar_posicion`. Multimonitor queda pendiente (1 monitor).

### RAM (medida en vivo)

| Estado | RSS | Privada |
| --- | --- | --- |
| Reposo | ~99 MB | ~55 MB |
| General + Programas + Chat | ~171 MB | ~88 MB |
| Todos + cuadro + personalizar | ~181 MB | ~92 MB |

La voz/wake no estaban cargados durante la mediciÃ³n. Con todos los paneles abiertos se supera el aviso de 70 MB privada; en reposo se mantiene cerca del objetivo. El JSON `fase4_check.json` guarda ademÃ¡s una mediciÃ³n offscreen (47,6 MB privada en reposo) que no sustituye a la mediciÃ³n en vivo.

### RegresiÃ³n

- `scripts/fase4_check.py`: 17/17 PASS (Qt offscreen + servicios deterministas).
- Suite completa: 922 tests, 917 OK, 5 fallos **previos** confirmados con `git stash` en `374bf19` (no introducidos por Fase 4): `test_api_mode` (2 historiales tÃ©cnicos), `test_tool_runtime` (esquemas 55 != 43), `test_tools` (typos y cirugÃ­a puntual). El modo local se dejÃ³ funcionando sin pruebas locales, segÃºn indicaciÃ³n.
- Commits: `a853f4b` (burbuja), `84a06c6` (regiÃ³n DPI + captura hover), `fbddf3f` (visiÃ³n API), `374bf19` (escala avatar); el commit de verificaciÃ³n Fase 4 aÃ±ade scripts, informes y capturas.

### Q01â€“Q17 actualizado

| Q | En vivo | SimulaciÃ³n | Pendiente |
| --- | --- | --- | --- |
| Q01 | Lanzador Qt y captura | â€” | â€” |
| Q02 | Hover sin robar foco, borrador, foco al clic | Altura multilÃ­nea | Bordes de burbuja en multimonitor |
| Q03 | Camina al abrir y mover | Anclaje por geometrÃ­a | â€” |
| Q04 | DPI 125 % y lÃ­mites | PosiciÃ³n persistida | Multimonitor |
| Q05 | â€” | Vistas y avatar | Opacidad hover y menÃº contextual en vivo |
| Q06 | API por rol disponible | Toggle Local/API | Turno real desde UI |
| Q07 | Perfiles chat/cÃ³digo/visiÃ³n OK | DiÃ¡logo y guardado | Credenciales reales del usuario |
| Q08 | Constructor desde cuadro con Chat cerrado | Fila de proyecto | Diff visual en chat |
| Q09 | â€” | Cercas completas/parciales | Copia durante streaming |
| Q10 | VisiÃ³n API real | Adjuntos y chips | Imagen del usuario con su proveedor |
| Q11 | Corte y reanudaciÃ³n (84 s) | Checkpoint no repite escritura | Reanudar web bajo lÃ­mite |
| Q12 | â€” | Autorizar todo/revocar | DiÃ¡logo con acciÃ³n riesgosa |
| Q13 | Piper, mic, dictado sintetizado | Prueba de activaciÃ³n | Voz humana y wake real |
| Q14 | â€” | ValidaciÃ³n y lista | Abrir alias real |
| Q15 | Orden reversible real en temporal | Captura/volumen | CMD y archivos del usuario |
| Q16 | Cambio de tema en vivo | Personalizado/deshacer | PeticiÃ³n API de paleta |
| Q17 | Constructor de escritorio con captura y cierre | MigraciÃ³n web manual | MigraciÃ³n automÃ¡tica al reanudar web |

## 14. Chat con panel de agente y Constructor API (Fase 4+)

- **Chat 600Ã—450 con split derecho** (`QSplitter`): historial a la izquierda y `PanelAgenteQt` visible por defecto a la derecha, con tarjetas desplazables de **Etapas**, **Razonamiento** (colapsable), **Actividad**, **Archivos**, **Diffs** y **Capturas**. El botÃ³n de panel lo oculta/muestra; al plegar permanece el estado.
- **Selector Simple/Constructor arriba-derecha** en la cabecera del Chat, con el mismo estilo compacto. `Simple` produce markdown copiable sin herramientas; `Constructor` entrega herramientas, proyecto y verificaciÃ³n. El selector se sincroniza con Chat/CÃ³digo.
- **Constructor local desactivado por defecto** (`config["agente"]["constructor_local"]=False`). En Local+Constructor se deshabilita la opciÃ³n y, como salvaguarda, el envÃ­o cae a Simple con aviso. Existe un switch **Constructor local (GPU potente)** en Personalizar. API y Constructor no requieren el switch.
- **Proyectoâ€¦** en Chat abre la carpeta de trabajo y actualiza `ruta_archivos`; el Constructor escribe ahÃ­. `leer`/`listar` aceptan rutas absolutas fuera del proyecto **con autorizaciÃ³n** (solo lectura); las escrituras siguen confinadas.
- **Prueba API del juego**: primer turno con lÃ­mite de tokens guardÃ³ `server.py`, `index.html`, `style.css`; la reanudaciÃ³n desde checkpoint (285 s) completÃ³ `game.js`, `records.db` y la verificaciÃ³n de navegador. HTTP independiente: `GET /` 200, `GET /api/records` 200, `POST /api/records` 201 persistido; SQLite `records(id, name, time_ms, laps, created_at)`. Capturas: `docs/capturas_qt/fase4_juego_captura.png` (TURBOKART con rÃ©cords) y panel en vivo `fase4_juego_constructor_*.png`, `fase4_chat_panel.png`. El runner Playwright del agente devolviÃ³ un traceback de UI pese a generar capturas; queda corregirlo (no afecta al juego ni a la API).
- **RAM en vivo**: reposo ~62 MB privada / ~99 MB RSS; Chat con panel abierto ~90 MB privada / ~172 MB RSS.
- **Pruebas**: `tests.test_qt_agente`, `tests.test_qt_compacto` y `tests.test_lectura_externa` â†’ 10/10 OK. La suite completa mantiene los 5 fallos previos de backend documentados en la secciÃ³n 13.

## 15. App Python con botones, venv y requirements (Fase 5)

- **PASS**: el Constructor API creÃ³ `app.py` con **customtkinter** (`Contador Fase4`, etiqueta y botones `+1`/`Reiniciar`), `requirements.txt` (`customtkinter>=5.2.2`), `.venv` e instalÃ³ las dependencias.
- VerificaciÃ³n independiente con el intÃ©rprete del proyecto: tÃ­tulo `Contador Fase4`, valor inicial `0`, botones `+1` y `Reiniciar`, tras dos clics `2`, tras reiniciar `0`; `customtkinter 6.0.0` importado desde `.venv`.
- Capturas reales del agente: `fase5_contador_inicial.png`, `fase5_contador_dos.png` (2), `fase5_contador_reiniciado.png` (0). Informe: `docs/capturas_qt/fase5_python_app.json`.
- **Fallo corregido**: `finalizar_proceso` por nombre `python.exe` podÃ­a incluir al propio intÃ©rprete del agente y colgar el turno. Ahora excluye el proceso actual y sus ancestros; cubierto por `tests/test_finalizar_proceso.py`.
- Nota: el primer turno quedÃ³ esperando en `finalizar_proceso` (checkpoint conservado); la app, el entorno y las capturas ya estaban completos. El modo local no se probÃ³, segÃºn indicaciÃ³n.


## 16. MCPDEFINITIVO · control total local (rama MCPDEFINITIVO)

- **Menú de acciones reemplazado**: Internet, Documentos, Convertir, Archivos, Office en vivo y Sistema, con submenús y acciones útiles; el menú del Chat también abre “Acciones avanzadas”.
- **Internet**: buscar, investigar con fuentes, leer página, descargar URL/archivo, imágenes y descarga de vídeo/audio con yt-dlp. Ya no abre solo Google.
- **Documentos**: creación real de Word (python-docx), Excel (openpyxl), PowerPoint (python-pptx), PDF simple (reportlab), edición de DOCX/PPTX/XLSX y extracción de texto.
- **PDF con LaTeX**: MiKTeX 25.12 instalado y configurado; `pdf_latex_crear` genera portada, índice, secciones y fuentes; `pdf_latex_editar` cambia título/autor/márgenes/interlineado y recompila. Si el agente pasa un texto plano se normaliza a una sección (corregido el bug que generaba una sección por carácter).
- **Office en vivo**: COM con Office instalado; crear/editar PowerPoint, Word y Excel abiertos, exportar a PDF y PNG; copia `.bak` antes de editar y permiso explícito.
- **Conversión**: imágenes (PNG/JPG/ICO/WEBP/BMP/TIFF/GIF), PDF↔imagen/texto, imágenes↔PDF, unir/dividir/rotar/comprimir PDF, audio/vídeo con ffmpeg (MP3/WAV/OGG/FLAC/M4A/AAC/MP4/AVI/MKV/WEBM/GIF), CSV↔XLSX, JSON→XLSX, Office→PDF y ZIP.
- **Archivos**: duplicados por hash, renombrado en lote, ZIP/extracción, hash, uso de disco.
- **Gating**: `config["agente"]["herramientas_avanzadas_local"]` por defecto `False`; en Local los submenús y handlers avanzados se bloquean; switch “Herramientas avanzadas en modo local” en Personalizar. API queda activo por defecto.
- **Dependencias**: `python-pptx`, `pywin32`, `yt-dlp`, `reportlab`; MiKTeX por winget; ffmpeg y Office ya presentes. `requirements.txt` actualizado.
- **Pruebas**: `tests/test_mcp_acciones.py` (menú/gating, diálogos, DOCX/XLSX/PPTX/PDF, conversión de imágenes/PDF, LaTeX si está disponible) y `tests/test_finalizar_proceso.py`; Office COM verificado en vivo (PPTX→PDF, Word→PDF, Excel→PDF y edición). Prueba API real: el agente creó `mcp_informe.pdf` de 3 páginas con portada, lo editó a autor Beatriz y márgenes 3cm, y ejecutó sus propias pruebas; evidencias `docs/capturas_qt/mcp_informe.pdf`, `mcp_informe.tex`, `mcp_informe_pagina1.png`, `mcp_latex_api.json`. Menú y diálogos: `mcp_menu.png`, `mcp_documento.png`. El informe de conectores pendientes está en `docs/plan-mcp-conectores.md`.
- **Pendiente**: servidor/cliente MCP real, conectores OAuth, OCR y conversión PDF→Office con maquetación. La conversión PDF→DOCX/PPTX actual conserva texto, no diseño.

