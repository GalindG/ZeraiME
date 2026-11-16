# Plan de investigación fiable con Gemini/Google IA

## Objetivo

- Priorizar Google IA / Modo IA como fuente principal.
- Leer la respuesta completa antes de cerrar Google.
- Buscar fuentes adicionales fiables y reintentar antes de rendirse.
- Generar el título final desde la investigación, no desde el prompt.
- No crear PDFs con material irrelevante o con avisos de "no se pudo completar".
- Avisar y no crear PDF solo cuando el tema no exista o no sea investigable después de agotar las rondas.

## Flujo

1. Planificar tema, consultas y necesidad de actualidad con el modelo.
2. Abrir Google y leer el bloque de IA.
3. Si no aparece, pulsar "Modo IA" a la izquierda y leer la respuesta.
4. Esperar texto estable; expandir "Mostrar más"; no cerrar antes de guardar.
5. Usar esperas aleatorias antes y después de Modo IA, y antes de Bing, para reducir CAPTCHA.
6. Buscar fuentes adicionales con las consultas planificadas.
7. Evaluar cobertura y relevancia; generar consultas nuevas si falta algo.
8. Reintentar Google IA/Modo IA y búsqueda normal.
9. Generar título final desde las fuentes.
10. Crear el PDF, verificarlo y corregir/reinvestigar si falla.

## Presupuesto

- Máximo 4 rondas.
- Máximo ~4 minutos.
- Parada anticipada si la cobertura es suficiente.
- Esperas aleatorias en Google/Modo IA y antes de Bing.
- Solo se declara "sin información" cuando no hay ninguna fuente que mencione el tema tras agotar las rondas.

## Archivos

- `services/investigacion.py`: planificador, Google IA, Modo IA, rondas.
- `services/web_search.py`: consultas, relevancia, presupuesto y parada.
- `services/tareas_documentos.py`: tema, título final, preflight y fallo sin PDF.
- `services/entidades.py`: no canonicalizar preguntas largas.
- `tests/test_investigacion.py`, `tests/test_web_search.py`, `tests/test_tareas_documentos.py`, `tests/test_google_ai.py`.

## Criterios de aceptación

- El tema no conserva "pon el pdf", el autor ni instrucciones.
- Se lee Google IA antes de cerrar.
- Se pulsa Modo IA si el bloque no aparece.
- No se salta a Bing antes de intentar Google IA/Modo IA.
- No se añaden noticias ni consultas genéricas a preguntas conceptuales.
- Se rechazan fuentes de otro tema.
- Con evidencia parcial real se genera PDF conservador.
- Sin evidencia real no se genera PDF y se avisa.
- El título final no es el prompt y se usa en portada y nombre de archivo.
- Un PDF de "no se pudo completar" se rechaza.
- Suite completa en verde.
