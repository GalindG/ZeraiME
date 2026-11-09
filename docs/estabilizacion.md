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
