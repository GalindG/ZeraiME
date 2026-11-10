# ZeraiME

Asistente de escritorio para Windows con chat local, agente de programación y proveedores API compatibles con Chat Completions de OpenAI. El chat y el código usan modelos y presupuestos separados; los cambios de esta rama no añaden filtros al modelo de chat.

## Arranque

Python 3.12 y un entorno virtual:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe main.py
```

Ollama se necesita para los roles locales. Descarga explícitamente los modelos elegidos en Ajustes; el arranque y las capturas no descargan modelos ni inician Docker. La interfaz sigue disponible si falla el motor local, para configurar una API o corregir la conexión. Los compiladores, dependencias de cada proyecto, Piston, Docker y visión son opcionales y se habilitan cuando se necesitan.

## Modelos locales y equipos de 8 GB

En **Recursos del agente** se configuran URL de Ollama, CPU, contexto, salida, pasos y visión. Valores iniciales: chat 4096 tokens, código 8192, salida de código 1536, 64 pasos locales. El lote local inicial es 128. Las acciones JSON guiadas son opcionales y se adaptan al protocolo textual. Solo uno de los dos modelos de texto se mantiene residente al cambiar de rol. El chat conserva su modelo y personalidad; responde brevemente por defecto y puede ampliar cuando se pide.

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

En **Configuración API** crea un perfil con:

- URL base del proveedor (por ejemplo, la raíz `/v1` que espera su API).
- Credencial, si el servidor la exige; los servidores locales pueden usar clave vacía.
- Modelo de chat, código y, opcionalmente, visión. Se puede consultar la lista de modelos y probar la conexión.
- Ventana de contexto, límite de salida, timeout y parámetro de tokens (`max_tokens` o `max_completion_tokens`).
- Herramientas nativas: automático, sí o no; visión solo cuando el proveedor/modelo la soporte.
- Parámetros JSON adicionales del proveedor, por ejemplo `{"thinking":{"type":"disabled"}}` cuando esté documentado por ese proveedor.

Asigna un perfil por rol y activa el modo API de chat/código. Se pueden combinar roles locales y remotos. No se exige conexión a una web pública para usar un endpoint local. Los perfiles y sesiones tienen versión y migración con respaldo. Las claves se guardan en la configuración local; no deben copiarse a logs, capturas ni al repositorio.

El cliente conserva motivo de finalización, consumo, razonamiento y llamadas nativas. Un corte `length` o una desconexión conserva el parcial; solo se ejecutan argumentos completos. Los errores transitorios tienen un máximo de tres intentos con espera cancelable. Tras agotar el presupuesto se muestra el error y se guarda la recuperación.

## Herramientas y proyectos

Las 42 herramientas comparten registro, validación y resultados estructurados para el protocolo local y las llamadas nativas. Un nombre aproximado produce una sugerencia. El intérprete de Python se toma del entorno real del proyecto o de la aplicación; los códigos de salida de PowerShell se propagan.

Procesos, puertos y logs pertenecen a una ejecución. Una herramienta no debe atribuirse un servidor ajeno porque use un puerto habitual. Las capturas web usan Playwright y archivos únicos, validados; las de escritorio tienen timeout y alternativas. Una imagen válida sigue disponible aunque no exista un modelo visual. La revisión visual humana es opcional y está desactivada inicialmente.

La reparación asistida se basa en evidencia: el modelo propone cambios; el código comprueba y revierte propuestas que no pasan. No se inventan funciones, canvas, reinicios ni retornos para ocultar un error.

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
- `view/api_settings.py`, `agent_settings.py`, `tabs/chat_tab.py`: configuración y chat.

Resultados por fase y restricciones pendientes: [docs/estabilizacion.md](docs/estabilizacion.md).
