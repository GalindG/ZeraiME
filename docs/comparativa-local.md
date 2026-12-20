# Comparación de agentes con Ollama

## Protocolo

El commit `9a64e45` fijó las tareas y las comprobaciones antes de puntuar. Cada ejecución parte de una carpeta temporal distinta. El orden de los clientes se alterna por tarea. Se mide desde que arranca el proceso hasta que sale, incluido el tiempo de inicialización del cliente. El servidor se calienta antes de la serie. El límite es de 120 segundos por cliente y tarea. El modelo solo recibe la consigna, la ruta y los archivos iniciales. Los casos de prueba se mantienen fuera de la carpeta.

La métrica principal es el número de tareas con todas las aserciones correctas al terminar dentro del límite. Para contar una tarea se requieren los archivos solicitados y conservar las interfaces en las correcciones. Los rastros de sesión de ZeraiME en `cache/` se contabilizan aparte. Un código de salida cero o una afirmación del modelo no acreditan el resultado. La duración incluye los fallos. No se compara el tiempo de un fallo rápido con el de una entrega correcta como si fueran equivalentes.

En la prueba preliminar, Codex CLI 0.178.0-alpha.5 con `--oss` y Ministral informó `sandbox: read-only` pese a solicitar `workspace-write`. No pudo escribir el archivo de control. Se excluyó de la puntuación. Este ensayo tampoco mide los modelos alojados de OpenAI.

## Reproducción

Se usó Windows, Python 3.12, Radeon RX 9060 XT de 8 GiB, 32 GiB de RAM, OpenCode 1.19.3 instalado por npm y el modelo `ministral-3:8b` de Ollama. Se ejecutó un único cliente cada vez. Cada programa conserva su propio protocolo, parámetros de muestreo e instrucciones internas. ZeraiME dispone de ocho pasos locales. OpenCode utiliza el agente build. La consigna limita las herramientas a lectura y edición.

Desde un entorno de pruebas con el modelo ya descargado, inicia un servidor independiente en un puerto libre.

```powershell
$env:OLLAMA_HOST='127.0.0.1:11578'
$env:OLLAMA_CONTEXT_LENGTH='12288'
$env:OLLAMA_NUM_PARALLEL='1'
$env:OLLAMA_KV_CACHE_TYPE='q8_0'
$env:OLLAMA_FLASH_ATTENTION='1'
$env:LLAMA_ARG_CACHE_RAM='0'
ollama serve
```

En otra terminal con las dependencias del proyecto, precarga el modelo y ejecuta la comparación.

```powershell
$env:OLLAMA_HOST='127.0.0.1:11578'
ollama run ministral-3:8b 'Responde solo OK'
py -3.12 run/arena_local.py --clients opencode zeraime
```

La primera línea impresa es el directorio de resultados. Cada subcarpeta contiene el registro, los tiempos y una carpeta `work`. Revisa los archivos generados antes de ejecutarlos en un entorno desechable. La opción `-I` aísla la ruta de importación de Python, pero no restringe el acceso al sistema de archivos ni a la red. Ejemplo para una tarea revisada.

```powershell
py -3.12 -I -B run/arena_checks.py tramos RUTA_DE_RESULTADOS/tramos/zeraime/work
```

## Resultados en Windows

Medición con Ministral 3 de 8B, 12 288 tokens de contexto y 120 segundos por tarea. Se alternó el orden de los clientes. Para contar como éxito el proceso debía terminar, superar las comprobaciones y respetar los archivos pedidos.

| Tarea | ZeraiME f952b89 | OpenCode 1.19.3 | ZeraiME 6f7c353 |
|---|---|---|---|
| tramos | Fallo en 36,7 s | Tiempo agotado | Tiempo agotado |
| lotes | Correcto en 26,3 s | Tiempo agotado | Correcto en 53,6 s |
| saldo | Correcto en 33,2 s | Tiempo agotado | Correcto en 71,4 s |
| etiquetas | Correcto en 37,1 s | Tiempo agotado | Correcto en 51,3 s |
| reloj | Tiempo agotado | Interrumpido por memoria | Tiempo agotado |
| paquete | Tiempo agotado y archivo extra | Tiempo agotado | Tiempo agotado |

En los cinco pares comparables ZeraiME completó tres tareas y OpenCode ninguna. La prueba de control de OpenCode sí creó un archivo. Excluimos reloj porque se interrumpió OpenCode a los 104,5 segundos al quedar menos de 2 GiB de memoria libre. La segunda corrida de ZeraiME conservó los tres aciertos y eliminó el archivo extra, aunque tardó más. Las pruebas funcionales de paquete pasaron después de expirar el plazo, por lo que no se cuenta como entrega correcta.

Esta muestra mide un entorno y un modelo concretos. No demuestra superioridad general. La prueba de Codex CLI con modelo local quedó en modo de solo lectura y no produjo una comparación válida con Codex.
