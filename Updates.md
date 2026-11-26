# Corrección: investigación + PDF en el escritorio

## Problema observado

ZeraiME respondió como un chat normal, diciendo que no podía crear archivos, en vez de ejecutar la investigación y generar el PDF en el escritorio.

## Causa

La petición:

> Hazme una investigación de Umamusume en un pdf y ponlo en mi escritorio

no llegaba al pipeline de documentos porque:

1. `_limpiar_tema()` cortaba el texto en el verbo inicial `hazme`, dejando el tema vacío.
2. `_extraer_tema()` reconocía `investiga ...` y `sobre ...`, pero no la variante
   `investigación de ...` / `investigación sobre ...` seguida de `en un pdf`.
3. Sin tema, `detectar_tarea_investigacion_pdf()` devolvía `None` y el mensaje
   terminaba en la ruta de chat normal.
4. La ruta de “petición de formato” también podía capturar frases con `ponlo en`
   si el detector fallaba, reforzando el comportamiento de chat.

## Corrección prevista

- Extraer el tema directamente de `investigación de/del/sobre ...` antes del
  saneamiento genérico, respetando el final del tema cuando aparece `en un pdf`
  o una acción como `y ponlo`.
- Evitar que `_es_peticion_formato_o_aclaracion()` capture peticiones nuevas de
  PDF/investigación/documento.
- Mantener intactas las variantes que ya funcionan:
  - `investigacion y creame el archivo pdf ... sobre Zelda`
  - `investiga sobre la luna y necesito un pdf`
  - `Hazme un pdf y ponlo en el escritorio sobre ...`
  - `Elabora un documento PDF ...`
- Añadir pruebas de regresión para:
  - `Hazme una investigación de Umamusume en un pdf y ponlo en mi escritorio`
  - La misma petición sin tilde.
  - Que la petición llegue al pipeline de documentos y no al chat.

## Restricciones

- No cambiar el comportamiento de investigación/PDF que ya funciona.
- No tocar la generación de PDF, LaTeX ni la ruta del escritorio.
- Ejecutar pruebas dirigidas y después la suite completa.

## Resultado

- `detectar_tarea_investigacion_pdf()` ahora reconoce
  `investigación de/del/sobre ... en un pdf`.
- La petición se deriva al pipeline de investigación/PDF y no al chat.
- Se conservaron las variantes anteriores.
- Suite completa: 1126 tests, 1118 correctos, 8 omitidos por red, 0 fallos.
