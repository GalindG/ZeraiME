# Estabilización en CambiosGPT

Base: `main3`, `8c9e755`. Referencia: Windows, Python 3.12, 8 GB RAM, CPU.
Se conservan el modelo de chat local y su personalidad, sin filtros nuevos.

## Fase 1 — línea base

Auditoría inicial: 696 pruebas, 685 aprobadas, 2 fallidas y 9 omitidas.
Las dos pruebas de contexto API no aislaban las credenciales de la máquina.
El paquete de tests ahora usa AppData temporal y credenciales ficticias.
Verificación de cierre: 696 pruebas, 687 aprobadas, 0 fallos, 0 errores,
9 omisiones (Piston y búsqueda live); 73,25 segundos.

Defectos reproducidos: código de salida 0 para un comando inexistente;
tipos `range` inválidos en JSON Schema; metadatos de generación descartados;
imagen JPEG enviada con MIME de la extensión original. El registro real
contiene `finish_reason=length`, `chars=0`.

Las conexiones locales del sandbox impiden probar Playwright y servidores:
esas comprobaciones se ejecutan fuera del sandbox, con datos temporales.
Las omisiones de servicios y pruebas live se reportan como omisiones.

Regresión compacta: `.venv\Scripts\python.exe run\verify.py`.
Pruebas detalladas: `.venv\Scripts\python.exe run_tests.py`.

## Fases siguientes

2. Resultados de generación, continuidad, configuración y protocolo API.
3. Presupuesto de contexto y asistencia genérica para Qwen.
4. Herramientas, procesos y capturas.
5. Cancelación, interfaz y checkpoints de sesión.
6. Aceptación integral local/API, documentación y publicación.

Cada fase debe cerrar sus pruebas específicas y la regresión completa.

## Fase 2 — generación y API

Resultados compatibles con str que conservan fin, consumo, llamadas y cortes.
Continuación máxima de tres generaciones; llamadas parciales nunca ejecutadas.
SSE conserva la salida ante desconexión y permite cancelar servidores silenciosos.
El bucle usa tres intentos interrumpibles para errores transitorios; no reintenta
errores permanentes de autenticación. Roles e identificadores nativos se conservan.
Perfiles API por rol en la UI, capacidades, parámetros y límites editables,
listado de modelos/prueba de conexión en segundo plano. Endpoint local sin
sonda pública de Internet ni clave obligatoria. Migración v2 con copia de respaldo.

Verificación: 12 regresiones nuevas aprobadas; suite completa 708 pruebas,
699 aprobadas, 0 fallos/errores y 9 omisiones; 53,22 segundos.

## Fase 3 — recursos e inteligencia asistida

Contextos iniciales: chat 4096, código 8192; cambios de 1536 tokens, CPU y
64 pasos locales configurables desde Recursos del agente. Todo prompt, también
el de continuación, reserva salida y cuenta herramientas e historial. Los pares
de llamadas/resultados nativos se conservan juntos. Los archivos se seleccionan
por relevancia, imports y símbolos con límites reales de tamaño.

Enrutado estructurado por capacidad y sesión; peticiones ambiguas se resuelven
con una clasificación corta del modelo de chat. No hay reglas por nombres de
juegos. Se retiraron las reparaciones que inventaban canvas, referencias,
reinicios o guardas null. Los errores se devuelven al modelo; las ediciones que
propone se verifican y pueden revertirse. La verificación ejecutable también
se exige al modelo local. Las pruebas de los reparadores retirados se sustituyeron
por pruebas que exigen diagnóstico sin mutación ni falso éxito.

El chat conserva contenido, formato y conversación (incluidos temas creativos)
sin el filtro de frases ni el truncamiento por oraciones en su flujo principal.
La gramática automática pasa a ser optativa. Un adaptador local descarga el otro
modelo de texto al cambiar de rol y cierra streams asíncronos cancelados.

Verificación: 704 pruebas, 695 aprobadas, 0 fallos/errores y 9 omisiones;
96,28 segundos. Incluye límites de contexto, símbolos, ausencia de cambios
semánticos automáticos y cancelación de un servidor local silencioso.

## Fase 4 — herramientas y capturas

Las 42 herramientas comparten validación de argumentos y resultado estructurado.
Un nombre aproximado devuelve sugerencia, no ejecuta otra herramienta. Los esquemas
se verifican con JSON Schema (`requirements-dev.txt`). Registro de catálogo atómico.
PowerShell propaga fallos de ejecutables y cmdlets; Python se resuelve desde el
venv del proyecto o el intérprete de la app. Procesos y Playwright observan
cancelación; limpieza por ejecución y sin asumir propiedad por el nombre de carpeta.

Capturas web mediante el mismo runner Playwright, con archivos únicos. La pantalla
se captura en un proceso con timeout y alternativas pyautogui/Pillow. Se comprueba
que la imagen sea decodificable. El MIME de visión coincide con los bytes JPEG.
La visión requiere capacidad explícita; no descarga modelos automáticamente para
verificar una captura. Capturar y analizar son resultados independientes.

Verificación: 10 regresiones nuevas aprobadas; suite 714 pruebas, 705 aprobadas,
0 fallos/errores y 9 omisiones; 74,42 segundos.

## Fase 5 — interfaz y recuperación

Cada ejecución captura UUID, sesión, workspace, configuración y proveedores.
La cancelación es permanente para ese UUID. La UI drena callbacks en el hilo
de Tk y descarta eventos de ejecuciones anteriores. Stop conserva el parcial,
cierra diálogos y no descarga modelos de una generación nueva. El cierre
elimina callbacks pendientes, monitor y watcher. Revisión visual opcional,
sin aprobación implícita por timeout o por cerrar el diálogo.

Checkpoints v2 atómicos antes/después de tools, con plan, archivos, verificación,
estado y parcial. Operaciones sin resultado confirmado quedan por revisar y
no se repiten automáticamente. No se guardan credenciales ni cuerpos de código
en el journal de operaciones. Lectura/modificación/escritura de mensajes y
metadatos protegidas por una misma transacción. Respaldo al migrar JSON.
Un worker viejo no puede reemplazar el checkpoint de uno más reciente ni
cambiar los archivos de una ejecución cancelada. Se restaura el parcial en UI,
sin tratar el protocolo incompleto como respuesta concluida en el prompt.

Verificación: 730 pruebas, 721 aprobadas, 0 fallos/errores y 9 omisiones;
72,05 segundos. Incluye 13 pruebas de sesiones/concurrencia y 3 pruebas con
widgets Tk reales (enviar, parar/reenviar, retomar y configuración de proveedor).


## Fase 6 — aceptación integral (en curso)

Se añadió `run/acceptance_agent.py`: peticiones y validación independiente, sin
plantillas de código de la app. Trabaja en carpetas de evaluación, aisla AppData,
conserva mensajes/checkpoints, usa el proveedor real sin guardar su credencial y
registra RAM/tiempo. Comprueba CRUD, validación, reinicio SQLite, migración de una
base anterior y recorrido Playwright con capturas, prioridad y filtros.

API real (deepseek-flash): creación 326,77 s, ampliación sobre la misma sesión
252,06 s. La comprobación independiente pasó ambas. Una auditoría posterior
retomó la sesión, ejecutó 28 unittest del proyecto y UI reales sin editar sus
archivos (117,28 s incluido el validador). La migración conserva filas previas
con prioridad normal; el filtro se probó tanto en API como desde la UI.

El primer recorrido Qwen local no pasó aceptación: dejó cuatro archivos,
agotó 1800 s de generación y GET / devolvió 404. No se considera una app válida.
La prueba descubrió fallos adicionales del producto y del motor:

- La receta de entorno proponía crear un venv y después usaba ese intérprete
  inexistente para probar. Ahora separa instalación propuesta de runtime real
  y elige unittest/pytest por evidencia en los tests.
- El DOM simulado de Node produjo falsos errores en selectores/templates.
  La sintaxis se comprueba con Node; la ejecución de UI exige Playwright real.
- Los comandos textuales perdían la comilla final o el punto de cwd. Solo se
  quitan comillas externas emparejadas; la coincidencia difusa tampoco puede
  ejecutarse por una ruta lateral del parser.
- Un módulo creado permitía marcar otros archivos inexistentes. Cada archivo
  necesita evidencia propia; al retomar, los pasos se reconcilian con disco.
- El motor instalado (Ollama 0.32.6, llama-server) archivaba copias de prompts
  con un techo de 8192 MiB. El registro mostró 952,487 MiB en seis copias,
  además de modelo, contexto y cómputo. El servidor iniciado por Zerai usa
  `LLAMA_ARG_CACHE_RAM=0` inicialmente (configurable). Un servidor externo
  necesita aplicar ese entorno al reiniciarse; Zerai no lo mata.
- ChatOllama 1.1.0 ignora `num_batch` en el constructor. Se envía mediante
  `options` en la petición. El motor real confirmó `-b 128 -ub 128`.
- Acciones JSON guiadas opcionales, con argumentos obligatorios por herramienta
  desde el mismo registro. Código y comandos no se vuelven a parsear como
  protocolo. Los patrones regex del esquema formal se validan en el registro,
  pero se omiten en la gramática GBNF: este motor no admite escapes como `\d`.
  Smoke real: Qwen emitió `listar` con argumentos válidos en 6,48 s.
- Recordatorio de estado único y compacto, consultas separadas de modificaciones,
  resultados de pruebas sin contar omisiones como aprobaciones y cancelación de
  verificaciones finales. Captura de escritorio por el worker común validado.

La máquina tiene 7896 MiB utilizables. En los intentos con aplicaciones y
regresión concurrentes hubo mínimos de 1–17 MiB disponibles: esos recorridos
no demuestran el criterio de memoria. El monitor distingue RSS de Python
(aproximadamente 100 MiB en el runner sin voz/Whisper) de memoria total disponible; no atribuye toda la RAM
al proceso Python. La evaluación final local se repite sin suite completa concurrente.

Fuentes del motor: [opciones de llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md),
[caché de prompts reportada en Ollama](https://github.com/ollama/ollama/issues/18264),
[paso de NumBatch a llama-server](https://github.com/ollama/ollama/blob/main/llm/llama_server.go).

Última regresión completa: 753 pruebas, 744 aprobadas, 0 fallos/errores y
9 omisiones (74,95 s); siguen verificaciones específicas de los hallazgos nuevos.


Cierre de la regresión de código: 767 pruebas, 758 aprobadas, 0 fallos/errores,
9 omisiones justificadas, 70,34 s. En la repetición con lote 128 y caché de
prompts desactivada: Qwen conservó los ocho archivos esperados durante 1200 s,
RSS del runner 108 MiB y mínimo 246 MiB libres. Aún dejó implementación
incompleta; ese recorrido tampoco se presenta como aceptación aprobada.
Se fijó después el objetivo inicial en el checkpoint y en el presupuesto del
prompt, se eliminaron los recordatorios duplicados y la reparación dejó de
imponer dibujo/ausencia de fetch. Un borrador vacío puede recibir una propuesta
concreta del mismo modelo, comprobada sin sustituirlo por plantillas de la app.

Regresión final de las correcciones anteriores: 768 pruebas, 759 aprobadas,
0 fallos/errores y 9 omisiones; 66,72 s. El contexto de archivos se fragmenta
por módulo para conservar el más relevante aunque el proyecto completo no quepa.
El objetivo original permanece fijado también en un segundo recorte de contexto.

### Continuación: progreso y argumentos ejecutables

Las lecturas con el mismo resultado ya no cuentan como progreso, aunque cambie
el rango solicitado. Tras dos repeticiones se solicita una acción verificable;
el esquema local permite modificar, comprobar o finalizar con un bloqueo real.
Una petición de modificación sin cambios confirmados se conserva pendiente.
Los resultados de herramientas preservan cancelación, timeout y capturas como
artefactos, incluso si un handler heredado devuelve un `ok` contradictorio.

El smoke de Qwen descubrió dos huecos adicionales: crear admitía omitir contenido
y editar admitía omitir la región a reemplazar. El registro compartido exige
contenido explícito y anterior o líneas, respectivamente. Los archivos vacíos
siguen disponibles explícitamente por la herramienta pública. La gramática local
usa alternativas completas para imponer los mismos contratos. Se quitó el único
ejemplo de lectura del prompt porque sesgaba al modelo hacia leer continuamente.

Smoke real con Qwen 2.5 Coder 3B, CPU, contexto 8192, lote 128: modificó un módulo
sintético mediante `editar`, con texto anterior y nuevo completos; la herramienta
aplicó el cambio y la función pasó de devolver 6 a devolver 9 para la entrada 3.
79,95 s, incluyendo carga y procesamiento de las instrucciones reales del agente.
Esta prueba pequeña no sustituye la aceptación de la aplicación completa.

Regresión: 775 pruebas, 766 aprobadas, 0 fallos/errores y las mismas 9 omisiones
(92,47 s). La revalidación independiente API volvió a pasar CRUD, reinicio,
migración de prioridad, filtros y flujo real de navegador/capturas (9,72 s).
La receta Python usa pytest cuando hay suites mixtas para no entregar un éxito
parcial de unittest ignorando funciones de test; 32 pruebas específicas aprobadas
tras incorporar este caso.

La revisión adicional de interfaz encontró llamadas heredadas a `after` desde
workers de voz/precarga/imagen. ChatTab las encola sin entrar en Tk desde esos
hilos; conserva la ejecución de origen y vuelve a comprobarla al disparar un
timer diferido. Cinco pruebas con widgets Tk reales aprobadas (13,39 s),
incluyendo callbacks tardíos tanto antes de drenar la cola como tras programar
el timer. La evaluación local corre separada de estas modificaciones de UI.

En la evaluación enfocada del backend, Qwen intentó copiar el archivo completo
en anterior/nuevo, alcanzó el límite de salida y reemitió una lectura. Se detuvo
con STOP a los 594,47 s para ajustar la estrategia, con checkpoint conservado;
no se confirmó ninguna edición. Mínimo libre 107 MiB, RSS de Python 105 MiB.
El formato guiado local usa ahora la primera alternativa declarada del registro:
para editar, líneas y nuevo. La API y el protocolo público conservan anterior
o líneas. Esto reduce la duplicación del código dentro de la llamada.

Una desconexión de JSON guiado ahora regenera la acción completa, igual que un
corte length, en vez de concatenar dos objetos. Al agotar continuaciones, el
resultado conserva parcial, llamadas y razonamiento con estado incompleto;
esas llamadas siguen sin ser ejecutables. 45 pruebas específicas aprobadas.

Regresión completa tras estas correcciones: 780 pruebas, 771 aprobadas,
0 fallos/errores, 9 omisiones justificadas; 74,86 s.

El siguiente intento se canceló con checkpoint a los 534,44 s (mínimo libre
457 MiB, RSS de Python 106 MiB): seguía copiando el código completo como nuevo.
La gramática emitía el cuerpo antes de seleccionar el rango; el registro se
reordenó para decidir archivo y líneas antes del código. En los turnos guiados
la petición actual se coloca después del contexto de archivos, sin duplicarla.
Una prueba del pipeline completo con backend aislado verifica ese orden y el
presupuesto real; 40 pruebas específicas aprobadas.

Regresión completa de esta continuación: 781 pruebas, 772 aprobadas, 0 fallos/
errores y 9 omisiones; 74,23 s.

### Cierre prematuro heredado y recetas de ejecución

La auditoría API con el esquema actualizado ejecutó 28 unittest aprobadas y el
validador independiente volvió a pasar CRUD, migración, prioridad, persistencia
y navegador (48,45 s en total). Descubrió que el bucle podía cerrar tras una
escritura al ver completo el plan histórico, aunque la petición actual todavía
no hubiera terminado. Se elimina ese criterio; el modelo puede seguir
trabajando, verificar y responder dentro del presupuesto configurable.

El caso mínimo aplica dos cambios y una comprobación real antes de la respuesta
final. Reveló otra pérdida de comillas en contenido inline del protocolo textual;
ahora todas las claves usan comillas externas emparejadas, sin amputar las de
código. 189 pruebas específicas de herramientas aprobadas después de corregirlo.

`--port auto` y `--port=auto` se sustituyen por el puerto reservado, igual que
`{puerto}`. La receta Python identifica por AST la instancia FastAPI y su módulo
sin importar el proyecto, incluidos alias, y propone Uvicorn con puerto dinámico.
La entrada HTML deja de usarse como script Python. Una prueba inicia un backend
real y comprueba HTTP con ambas variantes; 46 pruebas específicas aprobadas.

Regresión completa: 783 pruebas, 774 aprobadas, 0 fallos/errores y 9 omisiones
justificadas; 88,84 s.

### Asistencia directa por módulo ante acciones truncadas

La evaluación siguiente se detuvo a los 289,05 s sin una edición confirmada;
Qwen todavía copiaba código. El orden de `required` de la gramática también se
alinea con archivo, rango y contenido. Ese recorrido empezó con solo 715 MiB
disponibles y llegó a 39 MiB libres; no satisface la aceptación de memoria.
Al descargar únicamente el modelo del servidor de evaluación se midieron
2224 MiB disponibles. No se cerraron aplicaciones del usuario.

Si una acción local de escritura sobre un módulo existente agota continuaciones,
se permite una propuesta independiente del mismo modelo, una vez por archivo y
ejecución. No se ejecutan los argumentos parciales. El prompt de propuesta recibe
la fuente, diagnóstico, objetivo y contexto de módulos relacionados. Se rechazan
propuestas incompletas, idénticas o con sintaxis inválida; el registro aplica la
escritura validada y conserva el journal. No se activa con cancelación ni con
escrituras de resultado desconocido. La comprobación funcional sigue pendiente
de los tests y del recorrido real. 50 pruebas específicas aprobadas.

Regresión completa: 786 pruebas, 777 aprobadas, 0 fallos/errores y 9 omisiones
justificadas; 86,14 s.

La auditoría real también detectó que «no escribas archivos» activaba la intención
de crear por una palabra negada. La operación distingue negación directa y
coordinada de una petición afirmativa; no altera modelo ni personalidad del chat.
118 pruebas específicas aprobadas. Repetida con la API, la auditoría produjo su
informe final con 28 pruebas aprobadas y sin escrituras de código; el validador
independiente pasó de nuevo CRUD, migración, persistencia y UI (24,48 s total).
Regresión completa: 787 pruebas, 778 aprobadas, 0 fallos/errores y 9 omisiones;
89,86 s. La aceptación integral Qwen local sigue pendiente.

### Feedback real, fuentes actuales y cortes sin causa aparente

En el siguiente recorrido local se observaron dos ediciones idénticas con error
de indentación, ambas revertidas. Se detuvo con checkpoint a los 514,77 s
(mínimo disponible 24 MiB, RSS de Python 100 MiB); no se considera aceptado.
La revisión encontró que el historial de llamadas nativas enviaba solo el OK
inicial del handler y descartaba el diagnóstico posterior y la reversión.
Ahora devuelve todo el resultado de cada llamada, y una reversión queda
registrada como error en el checkpoint. El modelo recibe que el cambio no está
aplicado. Una prueba reproduce la edición inválida, verifica ese feedback y
aplica después una corrección válida.

El contexto incluía el rango prefabricado 45-50, que coincidió con las ediciones
erróneas de Qwen. Se retiraron los rangos numéricos de ejemplo. Las fuentes y
sus números de línea se refrescan entre pasos, sin acumular copias antiguas;
la búsqueda prioriza la petición actual. La propuesta de módulo recibe su fuente
completa o se descarta si la lectura está truncada: no se reemplaza un archivo
basándose en sus primeros 6000 caracteres.

También se eliminó el detector de frases que cortaba streams al encontrar
«no puedo»/«esqueleto básico», incluso dentro de código. Una prueba del cliente
local guiado escribe ese texto como literal sin cancelar ni omitir la acción.
La falta de acciones se evalúa por evidencia y presupuestos, sin listas de frases.

Los motivos `aborted` e `insufficient_system_resource` son interrupciones
recuperables; `content_filter` se informa como decisión del proveedor, sin
reintentar ni ejecutar sus tools. La aplicación no añade un filtro al chat local.
Se verificaron contra la [documentación de DeepSeek](https://api-docs.deepseek.com/api/create-chat-completion/)
y el [contrato de respuesta de Ollama](https://docs.ollama.com/api/chat).

La regresión encontró dos expectativas obsoletas sobre los prompts y tres fallos
de arranque/limpieza que no se reprodujeron en las 17 pruebas de procesos aisladas.
Se reforzó el caso real: si un servidor no escucha en el puerto solicitado dentro
del plazo, devuelve timeout y se detiene su árbol; el log queda liberado. Espera
inicial de servidor 10 s, cancelable y configurable. No se adivina 8000 si falla
reservar un puerto, y el handle de log se cierra incluso si falla Popen.
251 pruebas específicas de agente/tools y 64 de procesos/contexto aprobadas.

Regresión completa: 796 pruebas, 787 aprobadas, 0 fallos/errores y 9 omisiones;
133,06 s. Después se verificó que una respuesta vacía también sea incompleta
cuando el servidor omite finish_reason: 120 pruebas específicas aprobadas.

### Propuestas por módulo y configuración por rol

Después de dos ediciones locales que fallen su validación, el agente puede pedir
una propuesta independiente del módulo al mismo modelo. No ejecuta argumentos
parciales ni inventa reparaciones. Comprueba sintaxis, conserva las pruebas
funcionales pendientes y limita esta alternativa a una propuesta por archivo y
ejecución. Si el archivo cambia durante la generación, descarta la propuesta.
Una edición revertida no cuenta como cambio confirmado.

Las herramientas de chat API toman el perfil de chat y no exigen archivos de
código para completar servicios básicos. El máximo de salida del perfil limita
las peticiones; se conservan los límites menores solicitados. El precalentamiento
de ubicación se hace fuera del hilo de interfaz.

Cinco regresiones nuevas cubren propuesta tras errores repetidos, cambios
concurrentes, edición revertida y configuración API por rol/límite. Regresión
completa: **801 pruebas, 792 aprobadas, 0 fallos/errores y 9 omisiones**, 119,84 s.
Las omisiones siguen siendo Piston no disponible y ocho búsquedas externas
opcionales. Antes de la nueva medición local se confirmaron 2685 MiB disponibles
y ningún modelo residente en el servidor aislado.

### Medición con RAM liberada y estancamiento del agente

El siguiente recorrido retomó la sesión local con 2497 MiB disponibles. Duró
894,03 s; mínimo disponible 278 MiB, RSS máximo de Python 104 MiB (el proceso
de inferencia separado ocupó aproximadamente 2210 MiB). Qwen leyó backend,
almacenamiento y tests, pero terminó repitiendo el plan sin modificar código.
El contrato independiente falló en GET /. **Este recorrido no está aceptado**;
la RAM estable permite distinguir este estancamiento de los intentos anteriores.

Se amplió la asistencia existente: si una tarea de modificación local se estanca,
puede pedir al mismo modelo una propuesta para el último archivo que realmente
leyó. Mantiene los límites por archivo, la comprobación de sintaxis, la guarda
contra cambios concurrentes y la obligación de verificar funcionalidad. Las
propuestas cortadas por longitud usan hasta tres fragmentos sin aplicar ninguno
antes de completar y validar el resultado. El cierre sin modificaciones siempre
conserva el pendiente y no entrega el JSON interno de una llamada nativa.

Se retiró otro ejemplo fijo de archivo/rango del reintento de protocolo textual.
Tres regresiones nuevas cubren continuación de código sin aplicación parcial,
propuesta tras planes repetidos y cierre sin JSON. El primer pase detectó una
indentación introducida al editar, corregida antes de continuar; repetición de
las 242 pruebas específicas: todas aprobadas, 87,00 s.

Regresión completa: 804 pruebas, 795 aprobadas, 0 fallos/errores y 9 omisiones;
140,09 s. La prueba de continuidad se verificó además con el cliente del agente
(tres casos, 1,91 s), aprovechando su presupuesto existente de tres generaciones
sin añadir una segunda capa de reintentos.

### Feedback funcional durante la modificación local

El siguiente recorrido local se detuvo con checkpoint a los 723,36 s (2455 MiB
al iniciar, mínimo 245 MiB, Python 104 MiB). Aplicó dos ediciones sintácticamente
válidas que copiaban el backend y duplicaban el arranque, sin implementar el
contrato. No está aceptado. La asistencia no intervenía porque los fallos se
buscaban al entregar y entre pasos solo se verificaba sintaxis.

Al modificar un proyecto local retomado, si tiene receta de tests, el agente
ejecuta ahora sus pruebas tras editar cada módulo. Usa el intérprete/runner
detectado y el timeout cancelable de probar; no instala ni arranca servidores.
Devuelve al modelo los fallos reales. Tras dos ediciones con pruebas fallidas
puede proponer el módulo mediante el canal de código limpio, y vuelve a ejecutar
las pruebas después. Ningún resultado de sintaxis sustituye este feedback.

Una regresión ejecuta unittest reales: dos propuestas parsean pero fallan el
contrato, el modelo recibe AssertionError y propone una tercera que pasa la
prueba. 17,86 s. Se corrigió también una referencia residual al detector de
negativas eliminado, dentro del rescate de código.

Regresión completa: **805 pruebas, 796 aprobadas, 0 fallos/errores y 9
omisiones**, 196,33 s. Incluye la ejecución real de las pruebas después de las
ediciones, además de las verificaciones completas anteriores.

### Raíz mixta y dependencias sin editar

La siguiente medición se detuvo con checkpoint a los 403,77 s (2451 MiB
iniciales, mínimo 342 MiB, Python 106 MiB). La primera edición empezó a leer
TASK_DB, pero no cumplía aún el contrato. El registro no mostraba pruebas entre
ediciones: al calcular la carpeta común se descartaban los archivos en raíz.
Con main.py y static/app.js se elegía incorrectamente static/, ocultando los
tests del backend. Se incluyeron las carpetas vacías en el cálculo; la raíz
correcta es ahora el directorio del proyecto. Dos pruebas específicas pasaron,
incluida la regresión ejecutable con recursos en assets/ (16,92 s).

La puerta final revisa además los archivos de la sesión que no se editaron,
para comprobar sus contratos y la conexión con la UI. Un test con una dependencia
Python rota y sin tocar impide entregar solo por haber compilado el archivo
editado; no altera la dependencia para ocultar el error (1,27 s).

Dos regresiones completas detectaron el mismo timeout de widgets (807 pruebas,
un fallo en cada una; 234,91 y 205,62 s). El diagnóstico de hilos mostró que
Font.__del__ de un intérprete Tk anterior se ejecutaba durante el checkpoint
del trabajador de la siguiente prueba. Los mocks conservaban callbacks ligados
a widgets. Su teardown libera ahora mocks y referencias y recoge los ciclos
desde el hilo principal; no se amplió el timeout ni se desactivó el recolector.
Repetidas las 41 pruebas de aceptación/widgets en secuencia: todas aprobadas,
78,56 s. La comprobación completa debe repetirse antes de retomar la aceptación.
