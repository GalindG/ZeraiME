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
