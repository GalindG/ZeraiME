# Validación de ZeraiME en Windows y Ubuntu

Pruebas de diciembre de 2026 sobre una Radeon RX 9060 XT con 8 GiB de VRAM y 32 GiB de RAM. Ollama encontró el backend ROCm y anunció la GPU como dispositivo discreto. Los modelos se descargaron en un disco distinto del sistema. Las mediciones incluyen tráfico de disco concurrente.

## Sonda de Ollama

Se usó `run/benchmark_local.py` con contexto de 4096, temperatura cero y salida JSON restringida. Son cuatro preguntas cortas con respuestas verificables. La primera incluye la carga. Las velocidades de las tres siguientes son aproximaciones para salidas breves.

| Modelo | Respuestas correctas | Primera respuesta | Generación posterior |
| --- | ---: | ---: | ---: |
| Qwen 3.5 9B | 4 de 4 | 129 s en la primera carga con JSON libre, 1.66 s con el modelo residente y esquema | 19–20 tokens/s |
| Ministral 3 8B | 3 de 4 | 196 s | 53–54 tokens/s |
| Gemma 4 12B | 4 de 4 | 124 s | 9–13 tokens/s |

Qwen falló las cuatro comprobaciones con la configuración inicial. La segunda pasada combinó un esquema explícito y razonamiento desactivado. No se aisló el efecto de cada cambio. El tiempo de la primera fila no permite comparar tiempos de carga en igualdad de condiciones.

## Una tarea de código

Se pidió a cada modelo crear únicamente `suma.py` con una función que sumara dos números. Se usaron carpetas temporales, cinco pasos, una ventana de 4096 tokens y permisos para escribir dentro del proyecto. Se denegó la terminal del agente durante esta prueba.

Los tres modelos generaron la función. Tras revisar los archivos, se comprobaron por separado cero, positivos, negativos y decimales. Las funciones pasaron esos cuatro casos. ZeraiME conservó el estado pendiente porque su propia verificación no se completó. La prueba con Gemma se interrumpió por tiempo al compartir servidor con otra ejecución.

Al principio Qwen repetía la creación y el plan. Tras limitar las herramientas del turno siguiente todavía hubo lecturas sin cambios. Se ajustó el constructor local para que, en una entrega única sin plan, una lectura completa deje paso a la edición, la comprobación o la respuesta. La denegación de un comando de verificación deja la tarea pendiente sin repetir la solicitud de permiso al cierre.

La última ejecución de Qwen 3.5 9B terminó en tres pasos. Creó el archivo, lo leyó y solicitó ejecutar el comando una sola vez. El agente informó de la verificación pendiente y conservó el archivo. Las cuatro comprobaciones externas pasaron. El resultado corresponde a esta tarea pequeña.

Con la misma solicitud, OpenCode 1.19.3 y Gemma 4 12B intentaron escribir en una ruta de Linux fuera del directorio temporal de Windows. La restricción de directorio lo impidió. Esta comparación aislada, con contextos y clientes distintos, no establece superioridad frente a OpenCode o Codex.

## Qué queda por medir

- Ejecuciones equivalentes de proyectos de varios archivos con el mismo contexto, permisos y presupuesto, en sesiones separadas.
- El coste y el rendimiento del híbrido con una cuenta API real. Las pruebas de proveedores usaron respuestas simuladas.
- Interacción de escritorio en una sesión gráfica de Linux y efectos nativos del compositor. El arranque Qt en CI usa la plataforma virtual offscreen.
- El consumo sostenido durante conversaciones extensas. La vista previa de ajustes usó entre 118 y 137 MiB del proceso Python según la escala. Esa cifra excluye Ollama y contenedores.
