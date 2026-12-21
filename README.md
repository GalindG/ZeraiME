<p align="center">
  <a href="docs/identidad/zeraime-morado.png"><img src="docs/identidad/zeraime-morado.png" alt="Icono morado de ZeraiME" width="144"></a>
  &nbsp;
  <a href="docs/identidad/zeraime-variada-aero-dark-naranja.png"><img src="docs/identidad/zeraime-variada-aero-dark-naranja.png" alt="Icono Aero Dark naranja de ZeraiME" width="144"></a>
</p>

<p align="center">
  <a href="https://github.com/GalindG/ZeraiME/releases/download/v2026.12.13/ZeraiME-2026.12.13-Setup-x64.exe"><strong>⬇ Descargar ZeraiME para Windows (64 bits)</strong></a>
</p>

# ZeraiME

ZeraiME es un asistente de escritorio con chat y un agente de programación. Trabaja sobre una carpeta, usa herramientas para editar archivos y ejecutar pruebas, y conserva el estado de la tarea para poder retomarla. La interfaz es nativa de Qt y funciona sin un navegador integrado.

> El instalador de Windows enlazado arriba corresponde a la versión publicada el 13 de diciembre. Para probar las mejoras de esta rama, usa el código fuente. El soporte de Linux está en pruebas.

## Elige dónde ejecutar los modelos

| Modo | Inferencia | Verificación | Cuándo elegirlo |
| --- | --- | --- | --- |
| Local | Ollama | Herramientas del equipo e imagen Docker opcional | Programar sin enviar la conversación a un proveedor |
| API | Proveedor compatible con Chat Completions | Archivos, terminal y herramientas del equipo | Trabajar sin cargar modelos locales ni usar Docker para validar código |
| Híbrido | Chat local, código simple por API y constructor con asistencia remota limitada | Herramientas del equipo y Docker opcional | Reservar consultas remotas para planificación o bloqueos |

Abre **Personalización → Modelos y recursos** y elige los modelos, el contexto y los límites. El chat se inicia en **Híbrido** con el constructor local habilitado y el motor **Local** en instalaciones nuevas. Chat usa Gemma 2 2B RPMax y Código usa Qwen2.5 Coder 3B. Si la carpeta guardada desaparece se usa una carpeta dedicada dentro de tu directorio personal. Selecciona una carpeta dedicada y revisa las solicitudes de autorización.

En híbrido, el constructor empieza con herramientas locales y puede consultar la API al reconocer una tarea compleja o lecturas repetidas sin progreso. Deja al menos dos pasos locales entre esas consultas. El límite inicial es de seis peticiones por tarea híbrida y 200 por tarea API. Cada reintento HTTP de generación consume presupuesto. El límite se mide en peticiones, no en dinero. Una solicitud remota puede incluir fragmentos de código y resultados de herramientas.

La inferencia local permite trabajar sin conexión después de preparar los modelos y recursos. Las descargas iniciales, las búsquedas web y los conectores de red requieren conexión. Desactiva las herramientas externas cuando quieras mantener el trabajo en el equipo.

Consulta los [resultados y límites de las pruebas](docs/validacion-multiplataforma.md) para comparar los modelos en una Radeon de 8 GiB.

## ZeraiME en acción

### Chat y agente de programación

El selector **Chat / Código / Híbrido** controla la conversación. En **Híbrido**, pide un programa y después escribe «añádele un diseño». El segundo turno conserva el contexto de programación. Al preguntar la hora vuelves a Chat. Los avisos centrados indican el modo y el motor de cada transición y se guardan con el identificador `cambio_modo`. El selector **Local / API / Híbrido** controla dónde se ejecutan los modelos.

Chat responde directamente a preguntas sobre la hora, el clima y la ubicación aproximada. La hora procede del equipo. El clima, la ubicación y la investigación pueden consultar servicios de internet incluso con inferencia local. Las búsquedas de Chat guardan resúmenes por perfil y fecha. Pide información actual para renovar una consulta. Las descripciones de imágenes quedan en la carpeta temporal `ZeraiME/vision`.

Para ver una conversación automatizada en el cliente Qt, ejecuta `python run/flujo_visible.py`. Crea una carpeta temporal nueva, abre el proyecto y el libro de Excel y guarda `turnos.json` y `chat.txt`. Usa `--imagen` para analizar una imagen del repositorio con Moondream ya instalado, `--api` para enviar el código generado al proveedor configurado y `--abrir` para abrir Notepad en Windows y la página oficial de Rust. Con `--captura` y visión local activada se analiza una captura real del escritorio. En combinación con `--api` se comparte también la paleta de colores del fondo, sin adjuntar la imagen. La comprobación de la calculadora web requiere Playwright con Edge en Windows o Chromium en Linux. El resultado queda en `prueba-web.txt`. Con `--sin-api` se simula una desconexión antes de enviar una petición al proveedor. El modo por defecto crea el diseño localmente. El recorrido deja la ventana abierta. Los registros pueden incluir tu ubicación aproximada. Revísalos antes de compartirlos.

[Comparación local reproducible con OpenCode](docs/comparativa-local.md)


El tema Aero Violet muestra la conversación junto a las etapas y la actividad del agente.

<p align="center">
  <a href="docs/capturas_qt/fase4_chat_panel.png"><img src="docs/capturas_qt/fase4_chat_panel.png" alt="Chat de ZeraiME junto a las etapas de un proyecto de ejemplo y el panel de actividad del agente" width="700"></a>
</p>

### Personalización

Elige **Sistema** para seguir el modo claro u oscuro del escritorio. También puedes fijar un tema, ajustar la transparencia y probar una paleta personalizada. Qt dibuja los reflejos y el relieve. El desenfoque del escritorio depende de Windows o del compositor Linux. Estas capturas muestran el panel sin el fondo del escritorio.

<p align="center">
  <img src="docs/identidad/cristal-naranja.png" width="340" alt="Personalización con cristal oscuro e iluminación naranja">
  <img src="docs/identidad/cristal-claro.png" width="340" alt="Personalización con cristal claro y texto oscuro">
</p>

## Arranque

### Instalador de Windows

Abre el instalador descargado y, al terminar, inicia **ZeraiME** desde el menú Inicio. El instalador es para Windows 10 y 11 de 64 bits e incluye Python, las dependencias de escritorio, Chromium para las funciones de navegador y los cinco avatares. Puedes crear también un acceso directo en el escritorio durante la instalación.

- **Con tu API.** Abre **Configuración API**, escribe un nombre para el perfil y agrega la URL base, la clave si tu proveedor la pide y el nombre del modelo. Marca **Chat** o **Código**, guarda el perfil y cambia el selector de **Local** a **API** para ese modo.
- **Con modelos locales.** Abre o instala [Ollama para Windows](https://ollama.com/download/windows), selecciona **Local** en ZeraiME y envía tu primer mensaje. Si falta el modelo de Chat o Código seleccionado, ZeraiME lo descarga al usar ese modo por primera vez. La descarga necesita internet y espacio en disco.

Los avatares se conservan en `%APPDATA%\ZeraiME\Avatares` después de desinstalar la aplicación.

### Compilar el instalador

Usa CPython 3.12 de 64 bits e Inno Setup. El resultado se genera en `dist\`.

```powershell
.\.venv\Scripts\python.exe scripts\build_windows_installer.py --iscc "C:\ruta\a\ISCC.exe"
```

### Windows desde el código

Python 3.12 y un entorno virtual:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe main_qt.py
```

Ollama se necesita para los roles locales. La interfaz de Qt descarga el modelo faltante en el primer turno local que lo necesite. La interfaz sigue disponible si falla el motor local, para configurar una API o corregir la conexión. Los compiladores, dependencias de cada proyecto, Piston, Docker y visión son opcionales y se habilitan cuando se necesitan.

Al abrir ZeraiME en Windows, la aplicación prepara OCR en segundo plano. Reutiliza Tesseract si ya está instalado o lo instala mediante WinGet. Descarga los datos faltantes de español, inglés y orientación en `%APPDATA%\ZeraiME\ocr\tessdata`. Si la preparación falla, la aplicación sigue disponible y el menú PDF muestra el motivo al intentar usar OCR.

### Linux desde el código

Usa Python 3.12 con venv, las bibliotecas de Qt de tu distribución y PortAudio para la voz. En Ubuntu 24.04 puedes instalar las dependencias del sistema y luego crear el entorno de usuario.

```bash
sudo apt install python3.12-venv python3-tk libegl1 libgl1 libxkbcommon0 libdbus-1-3 libportaudio2 libxcb-cursor0
sh scripts/install_linux.sh
.venv/bin/python main_qt.py
```

El instalador crea un acceso en el menú de aplicaciones. Ejecuta `sh scripts/build_appimage.sh` desde un clon limpio en Linux x86-64 para generar la AppImage. También está en los artefactos de [GitHub Actions](https://github.com/GalindG/ZeraiME/actions/workflows/portable.yml). La AppImage instala las dependencias en un entorno de usuario durante el primer arranque. Necesita Python 3.12, venv, internet y las bibliotecas del sistema.

Los perfiles se almacenan en `$XDG_CONFIG_HOME/ZeraiME` o `~/.config/ZeraiME`. Se respeta el archivo de modelos antiguo en `~/.zeraime`. En Linux el atajo Ctrl+Alt+Espacio funciona dentro de la aplicación. KWin en X11 puede aplicar desenfoque con xprop. La integración de Office mediante COM y otras acciones específicas de Windows no están disponibles en Linux.

## Modelos locales y equipos de 8 GB

ZeraiME reutiliza el servidor o el ejecutable instalado de Ollama. Si falta, busca el paquete oficial de GitHub para el sistema y la arquitectura, comprueba SHA-256 y lo extrae en el directorio de usuario. No necesita la interfaz gráfica de Ollama. Para AMD intenta incluir el complemento ROCm si está disponible. Ollama elige la aceleración según los controladores. Comprueba la carga real con `ollama ps`. Activa **Usar solo CPU** para deshabilitar la descarga de capas a GPU.

En **Modelos y recursos → Ver instalados** puedes consultar el servidor de Ollama activo. Los modelos instalados aparecen primero en ambas listas y se conserva tu selección. Si falla la consulta, ZeraiME evita iniciar una descarga por error.

En **Carpeta de modelos** puedes seleccionar un directorio que contenga los subdirectorios `blobs` y `manifests`. Este ajuste se aplica al iniciar un servidor propio. Si ya hay un servidor activo, se respeta su configuración.

Para comparar modelos ya instalados, ejecuta `python run/benchmark_local.py qwen3.5:9b ministral-3:8b gemma4:12b`. Esta sonda evalúa respuestas JSON breves y velocidad. Usa las pruebas de aceptación para evaluar proyectos completos.


El perfil inicial admite 4096 tokens de chat, 8192 de código, 2048 de salida de código y 64 pasos locales. Puedes indicar una URL con `OLLAMA_HOST`. El lote local inicial es 128. Las acciones JSON guiadas son opcionales y se adaptan al protocolo textual. Solo uno de los dos modelos de texto se mantiene residente al cambiar de rol. El chat conserva su modelo y personalidad; responde brevemente por defecto y puede ampliar cuando se pide.

Qwen Coder recibe herramientas, archivos relevantes con líneas y símbolos, contratos y resultados de pruebas. Trabaja por módulos y ediciones pequeñas. El presupuesto incluye instrucciones, historial, archivos, herramientas y reserva de respuesta. Si el contexto o los pasos se agotan, se conserva el checkpoint y se informa lo pendiente. Una comprobación de sintaxis no se presenta como prueba de funcionamiento.

El servidor que inicia Zerai limita la caché adicional de copias de prompts con `LLAMA_ARG_CACHE_RAM` (0 MB inicialmente). En los motores llama-server recientes, esa caché puede ocupar hasta 8 GB adicionales por defecto. Cambiar este ajuste se aplica al iniciar un servidor nuevo; Zerai no mata un Ollama externo para cambiar su entorno. Si usas Ollama de la bandeja, configura esa variable en su entorno y reinícialo tú, o selecciona un puerto local libre para que Zerai inicie su propio servidor al arrancar. El historial y el caché KV del turno actual se conservan.

```powershell
$env:LLAMA_ARG_CACHE_RAM='0'
$env:OLLAMA_MAX_LOADED_MODELS='1'
$env:OLLAMA_NUM_PARALLEL='1'
ollama serve
```

Fuente de la opción: [documentación del motor llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md). Con RAM baja, el agente puede descargar su modelo de texto antes de abrir Playwright; la siguiente generación lo vuelve a cargar.

8 GB de RAM total no significan 8 GB disponibles: cerrar aplicaciones pesadas o reducir el contexto puede ser necesario. La medición local real y sus límites se registran en [estabilización](docs/estabilizacion.md).

## Configurar una API

En **Configuración API → OpenAI** se rellenan la URL y dos nombres de modelo editables. Puedes dejar la clave vacía si exportaste `OPENAI_API_KEY`. La variable solo se usa con el endpoint oficial de OpenAI. **Probar conexión** consulta la lista de modelos sin generar texto. [La facturación de la API es independiente de ChatGPT](https://help.openai.com/en/articles/8156019).

Para otros proveedores, crea un perfil con estos datos.

- URL base del proveedor (por ejemplo, la raíz `/v1` que espera su API).
- Credencial, si el servidor la exige; los servidores locales pueden usar clave vacía.
- Modelo de chat, código y, opcionalmente, visión. Se puede consultar la lista de modelos y probar la conexión.
- Ventana de contexto, límite de salida, timeout y parámetro de tokens (`max_tokens` o `max_completion_tokens`).
- Herramientas nativas: automático, sí o no; visión solo cuando el proveedor/modelo la soporte.
- Parámetros JSON adicionales del proveedor, por ejemplo `{"thinking":{"type":"disabled"}}` cuando esté documentado por ese proveedor.

Asigna un perfil por rol y selecciona el modo API. No se exige conexión a una web pública para usar un endpoint local. Los perfiles y sesiones tienen versión y migración con respaldo. Las claves se guardan en la configuración local; no deben copiarse a logs, capturas ni al repositorio.

El cliente conserva motivo de finalización, consumo, razonamiento y llamadas nativas. Un corte `length` o una desconexión conserva el parcial; solo se ejecutan argumentos completos. Los errores transitorios tienen un máximo de tres intentos con espera cancelable. Tras agotar el presupuesto se muestra el error y se guarda la recuperación.

### Pruebas de programas Rust de consola

Con el motor Local, pide «Repara en un solo archivo programa.rs el programa de Rust y ejecuta las pruebas». El archivo debe estar en la raíz del proyecto, pesar menos de 24 000 bytes e incluir pruebas con `#[test]`. La verificación usa `rustc`, el destino `wasm32-wasip1` y el paquete Python `wasmtime`. El compilador se ejecuta en el equipo. El programa de prueba se ejecuta en WASI sin acceso a carpetas ni a la red, con límites de instrucciones y memoria.

Puedes añadir un caso de aceptación independiente en `tests/entrada_salida.json`. Usa dos cadenas UTF-8 en un JSON de hasta 8 KiB. Por ejemplo, para comprobar un conversor a mayúsculas, guarda `{"entrada":"árbol\nsol\n","salida":"ÁRBOL\nSOL\n"}`. Se envía toda la entrada al mismo proceso y se comparan las líneas de salida en orden.

Si falla una prueba, el agente puede pedir hasta dos correcciones al modelo. Para reparar un archivo existente, solo reemplaza el original si la nueva versión pasa las comprobaciones y el archivo no ha cambiado mientras se ejecutaban. Al crear un programa nuevo puede guardar la primera versión compilable e indicar que las pruebas fallaron.

### Banco de diseño local y pruebas de la calculadora

Ejecuta `python run/galeria_visual.py` y abre `galeria.html`. El banco combina 18 paletas, seis materiales y cuatro formas. Incluye selectores de opciones, interruptores, casillas, grupos de radio, deslizadores, barras de progreso y paneles desplegables. Al crear un HTML autónomo el modelo puede elegir controles locales. Para una calculadora científica, si la propuesta no soporta teclado o usa evaluación dinámica de código, ZeraiME puede incorporar el teclado científico del banco. La interfaz HTML es autónoma e independiente del ejecutable Rust.

El recorrido pide una carpeta `tests/`. El modelo propone expresiones aritméticas y Python contrasta los resultados esperados. ZeraiME agrega casos de regresión y guarda cada intento. Para ejecutar la batería de Rust se necesita `wasmtime` y la biblioteca estándar de Rust para `wasm32-wasip1`. La compilación nativa se realiza aparte. La ejecución WebAssembly tiene límites de memoria y de instrucciones y no recibe carpetas ni conexiones de red. Las comprobaciones de botones y teclado usan Playwright. Desde el proyecto generado se repite la batería con `python tests/probar_calculadora.py`.

### Creación y edición de páginas

Para una página HTML autónoma puedes indicar el nombre del archivo. Si lo omites, ZeraiME usa `index.html` y avisa si ya existe. El [banco de lenguajes](services/banco_lenguajes.py) aporta indicaciones según el pedido. Para documentos informativos, el modelo redacta el contenido y el [banco visual](services/documento_web.py) aporta estilos adaptables. Si ya tienes tu propio diseño puedes pedir «conserva mi CSS» o «sin banco».

Para cambiar solo el estilo, indica el nombre de la página del proyecto y el aspecto que buscas. ZeraiME sustituye la capa de estilos generada, compara el texto antes de escribir y conserva el archivo anterior si detecta pérdida de contenido. El cambio de tema no verifica la exactitud de los datos. El envío de un HTML a la papelera requiere un nombre explícito y permiso.

En Local, las entregas HTML con JavaScript pueden probarse en un navegador aislado con Playwright. El recorrido busca controles visibles y registra excepciones y acciones sin cambios observables. Para verificar resultados concretos admite un plan opcional en `tests/interacciones.json`. Cada caso es una lista de pasos con una comprobación final. Las acciones disponibles son `fill`, `select`, `click` y `reload`. Las comprobaciones son `text`, `value` y `count`. Los informes se guardan en `tests/resultado-web-*.json`. La exploración tiene límites de profundidad y de controles. Un cambio visible por sí solo no demuestra que el cálculo sea correcto.

### Ejemplo de bloc de notas Aero azul

Con el cliente cerrado, `python run/bloc_visible.py` abre el chat Qt y encarga al modelo local primero el editor y luego el servidor de Rust. Usa Híbrido de Chat/Código, motor Local y constructor activo. El recorrido selecciona una carpeta nueva del escritorio y guarda los mensajes, tiempos y uso de API en `cache/recorrido.json`.

ZeraiME intenta completar manejadores vacíos y continuar archivos Rust truncados. Si el editor TXT o el servidor de estadísticas quedan incompletos, puede reconstruirlos con [componentes locales](services/componentes). La sesión indica cuándo intervino el banco. Es una recuperación específica para estas funciones. Añade «sin componentes» al pedido para desactivarla.

La demostración autoriza la compilación y la prueba visual de los componentes revisados en el puerto 18762. Requiere Rust, Playwright para Python y Edge en Windows o Chromium de Playwright en Linux. Solo se ejecuta el par que coincide con el banco. La prueba comprueba el manejo de archivos, los controles y las estadísticas con Unicode, guarda el informe y una captura en `tests/` y detiene el servidor temporal. Para volver a abrir el resultado, inicia el ejecutable desde la carpeta del proyecto junto a `index.html` y visita [el editor de la demostración](http://127.0.0.1:18762/).

El [ejemplo revisado](examples/bloc_aero) incluye las correcciones manuales de la prueba. Para reproducirlo desde la raíz del repositorio, ejecuta `python examples/bloc_aero/preparar.py MiBloc` con Rust instalado. Inicia `MiBloc/BlocAero.exe` en Windows o `./MiBloc/BlocAero` en Linux. Abre [el editor local](http://127.0.0.1:18761/) y ejecuta `python MiBloc/tests/prueba_visual.py --visible` con Playwright. El servidor procesa las estadísticas en memoria. Guardar descarga una copia TXT. También puedes abrir `index.html` directamente para usar el editor con estadísticas calculadas en el navegador.

## Comprobaciones con Docker

El agente escribe pruebas nuevas cuando las pides. Por defecto ZeraiME usa los analizadores, las pruebas existentes y las comprobaciones del navegador. El motor API sigue usando herramientas ligeras sin arrancar Docker.

| Qué se revisa | Qué puede detectar |
| --- | --- |
| Python | Ruff, pytest y doctest. Hypothesis explora funciones y métodos con anotaciones simples y muestra ejemplos que producen excepciones o retornos incompatibles. Una entrada generada puede estar fuera del dominio válido. |
| Rust y Go | Pruebas de Cargo sin red, pruebas de archivos Rust independientes, Go test y vet. |
| C y C++ | Compilación, Cppcheck y, en las ejecuciones con entradas, AddressSanitizer y UndefinedBehaviorSanitizer. |
| JavaScript, TypeScript y HTML | Node, TypeScript, Biome, DOM y Chromium con Playwright. |
| Otros | Java, PHP, Lua, Ruby y ShellCheck. |

Para probar un programa de consola de un solo archivo en la raíz, guarda en `tests/<nombre sin extensión>.io.json` un objeto como `{"entrada":"7\n","salida":"14\n"}` o una lista de hasta 16 objetos. Si solo hay un candidato, también sirve `tests/entrada_salida.json`. El verificador compara la salida completa por líneas. Sin una expectativa conocida, una compilación correcta no demuestra que el resultado sea el esperado.

### Llevar la imagen a otro equipo

Desde la raíz del repositorio, con Docker en modo contenedores Linux y Python 3.12, ejecuta estos comandos. La construcción inicial requiere conexión.

```sh
python run/imagen_zerai.py --construir
python run/probar_imagen.py
python run/imagen_zerai.py --exportar ZeraiME.tar.gz
```

Copia el archivo y su `.sha256` junto con la misma versión del proyecto a otro equipo de la misma arquitectura. Ejecuta `python run/imagen_zerai.py --importar ZeraiME.tar.gz` y luego `python run/probar_imagen.py`. La importación comprueba la suma y la versión. Usa solo imágenes de confianza. Para otra arquitectura, vuelve a construir en el destino.

Con Docker en ejecución y el modo Local o Híbrido seleccionado, el verificador intenta descargar `ghcr.io/galindg/zeraime-quality:src-<huella>` en la primera revisión. La etiqueta depende de los archivos de la imagen. Si la descarga falla, intenta compilar el Dockerfile incluido. Si no puede iniciar el contenedor, comunica que usará verificaciones parciales del equipo.

El contenedor recibe el proyecto en modo de solo lectura, sin red, con dos CPU y 2 GiB de memoria. La revisión completa detecta pruebas Python y Node, proyectos TypeScript y páginas web. También incluye Rust y Cargo, Go, PHP, Ruby, Lua, C, C++ y Java. Las dependencias de cada proyecto deben estar disponibles. El aislamiento de esta imagen solo cubre la verificación en Docker. Los comandos de terminal del agente se ejecutan en el equipo.

## Herramientas y proyectos

Las 42 herramientas comparten registro, validación y resultados estructurados para el protocolo local y las llamadas nativas. Un nombre aproximado produce una sugerencia. El intérprete de Python se toma del entorno real del proyecto o de la aplicación; los códigos de salida de PowerShell se propagan.

Procesos, puertos y logs pertenecen a una ejecución. Una herramienta no debe atribuirse un servidor ajeno porque use un puerto habitual. Las capturas web usan Playwright y archivos únicos, validados; las de escritorio tienen timeout y alternativas. Una imagen válida sigue disponible aunque no exista un modelo visual. La revisión visual humana es opcional y está desactivada inicialmente.

La reparación asistida se basa en evidencia: el modelo propone cambios; el código comprueba y revierte propuestas que no pasan. No se inventan funciones, canvas, reinicios ni retornos para ocultar un error.

## Bucle del agente, presupuesto y diagnóstico

El plan de implementación está en [docs/plan-fix-agent-loop.md](docs/plan-fix-agent-loop.md) y el incidente en [docs/diagnostico.md](docs/diagnostico.md). El flujo consiste en inspeccionar, ejecutar cambios, comprobar el comportamiento y continuar desde el último paso confirmado. Las escrituras directas de archivos por shell se bloquean inicialmente. Usa `crear` y `editar` para texto, y las herramientas de documentos, conversión o aplicaciones para formatos estructurados y binarios.

Los valores iniciales viven en `model/agent_loop_defaults.json`. Sobre ellos se aplica `agente.loop_guard` del perfil y, finalmente, `ZERAI_LOOP_<CAMPO>`. Las listas y booleanos de entorno usan JSON. Las rutas relativas se resuelven en el workspace o en el proyecto activo. Las raíces admitidas incluyen el workspace, el Escritorio de Windows y cada ruta de `raices_permitidas`.

| Campos | Valores iniciales |
| --- | --- |
| `ventana`, `repeticiones`, `pasos_sin_avance`, `similitud` | 10, 3, 8, 0,90 |
| `pasos_aviso`, `pasos_restriccion`, `pasos_aborto` | 3 pasos hasta restringir, 4 de restricción y 8 desde la restricción hasta abortar |
| `lectura_lineas`, `lectura_bytes`, `salida_bytes` | 400 líneas, 20 480 bytes por lectura y 24 000 por flujo del comando |
| `escritura_shell`, `timeout_comando`, `tool_choice_escritura` | `bloquear`, 120 s y `false` |
| `compactacion`, `pasos_estado` | 70 % de la ventana efectiva y recordatorio cada 5 pasos si no cambia el estado |
| `temperatura`, `repeat_penalty` | 0,2 para código y 1,05 para repetición en Ollama |

Para cambiar la ventana local usa `agente.codigo_ctx` y `agente.chat_ctx`. En API usa `context_window`, el límite de salida y, si el proveedor los acepta, `frequency_penalty` y `presence_penalty` en los parámetros JSON del perfil. La traza JSONL por sesión se guarda en `%APPDATA%/ZeraiME/trazas`. Los resultados omitidos de herramientas se pueden recuperar por rangos desde el caché de sesión.

Con el Python del proyecto activado, puedes reproducir la regresión y ejecutar el E2E de notas simulado sin acceder a un proveedor:

```powershell
python -m pytest -q tests/test_agent_loop_api.py tests/test_loop_guard.py
```

La prueba real utiliza el perfil API de código configurado y crea un workspace temporal vacío por defecto. Necesita conexión al proveedor, Playwright y Chromium en el intérprete de prueba. Abre la app generada como parte de la comprobación.

```powershell
python scripts/e2e_notas.py --segundos 240
```

## Detener y retomar

Cada envío captura sesión, proyecto, configuración y UUID. **Detener** cancela esa ejecución; los callbacks anteriores no pueden alterar un envío nuevo. Los estados distinguen generación, herramienta, permiso, reconexión, interrupción y finalización.

Se guardan checkpoints antes y después de las herramientas, con objetivo, plan, archivos, verificación y respuesta parcial. Al seleccionar una sesión del historial se recupera ese estado y se trabaja sobre los archivos actuales. Una operación de escritura cuyo resultado se desconoce no se repite automáticamente: primero se inspecciona y verifica lo ocurrido. Los archivos del proyecto son la fuente real del estado del código.

Datos del usuario: `%APPDATA%/ZeraiME`. Checkpoints y caché de proyecto: `cache/` dentro de la carpeta de trabajo seleccionada. Los JSON se escriben de forma atómica; las migraciones conservan un respaldo `.pre-v2.json`.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe run\verify.py
```

Las pruebas aíslan AppData, credenciales, perfiles y workspace. Se omiten explícitamente Piston cuando no está disponible y las búsquedas externas que requieren `ZERAI_LIVE_TESTS=1`. Los servidores y navegadores necesitan permisos para conexiones de loopback; un bloqueo del entorno no demuestra un fallo del producto.

Aceptación real del agente, con una carpeta vacía fuera de proyectos personales:

```powershell
.\.venv\Scripts\python.exe run\acceptance_agent.py --backend api --output C:/pruebas/api --stage create
.\.venv\Scripts\python.exe run\acceptance_agent.py --backend api --output C:/pruebas/api --stage extend
.\.venv\Scripts\python.exe run\acceptance_agent.py --backend local --output C:/pruebas/local --stage create --ollama-url http://127.0.0.1:11434
```

Este runner no contiene código de la app evaluada: lo escribe el modelo mediante herramientas. Comprueba FastAPI/SQLite, CRUD, validación, reinicio, migración y navegador real. `extend` retoma la sesión; `verify --extended` vuelve a comprobarla. Los reportes separan fallos del agente de fallos del validador. Un archivo `STOP` en la carpeta de evaluación solicita cancelación. No se autorizan instalaciones durante este recorrido; FastAPI, uvicorn y httpx están en las dependencias de desarrollo.

## Código

- `services/ai_agent.py`: entrada compatible `invocar_ia` y coordinación del agente.
- `services/generation.py`, `api_client.py`, `continuation.py`, `local_model.py`: generación y proveedores.
- `services/context_budget.py`, `intent.py`: contexto y capacidad requerida.
- `services/tools/`: registro, ejecución, navegación, verificaciones y herramientas.
- `services/run_context.py`, `session_checkpoint.py`, `ui_dispatch.py`: aislamiento, recuperación y cola de UI.
- `model/provider_config.py`, `runtime_settings.py`: perfiles y presupuestos versionados.
- `services/hybrid.py` decide qué pasos consultar al proveedor.
- `services/ollama_runtime.py` instala Ollama y `services/quality_image.py` administra la imagen de validación.
- `view_qt/` contiene la interfaz principal. Los controles de modelos viven en `engine_settings.py` y el material de los botones en `cristal.py`.

Resultados por fase y restricciones pendientes: [docs/estabilizacion.md](docs/estabilizacion.md).
