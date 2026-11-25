# ZeraiME como agente generalista de Windows

## Preparación y diagnóstico

- Consultar este plan antes de cada fase, al retomar después de una compactación y cuando haya dudas. Registrar el avance y las decisiones que cambien.
- Trabajar en `fix/agent-loop` en un worktree aislado. Incorporar el reintento de compactación local y sus pruebas en un commit de base. Conservar los demás cambios locales y hacer un commit por fase, sin push.
- Documentar H1–H9 en `docs/diagnostico.md`, guardar los pasos 116–155 en `tests/fixtures/log_bucle_notas.txt` y demostrar el fallo con un cliente falso antes de la corrección. Convertir la reproducción en regresión al integrar el guard.

## Archivos, programas y prompts

1. Mantener `crear`, `editar`, `leer` y `listar` como herramientas canónicas con alias compartidos. Respetar nombres explícitos y formatos de texto. Usar los generadores, conversores, aplicaciones o conectores existentes para formatos estructurados y binarios, y validar el artefacto. Añadir escritura atómica UTF-8, reemplazo exacto, lectura numerada limitada a 400 líneas y 20 KB, relectura por hash y errores estructurados. Corregir el mojibake.
2. Detectar el entorno y usar ejecución, LSP, MCP, documentos, navegador y escritorio según la tarea. Verificar el punto de entrada y los flujos solicitados. Exponer crear, editar, probar y abrir en la ruta API de construcción aunque se clasifique como no técnica.
3. Unificar la guía de inspección, acción, verificación y recuperación y adaptar únicamente el formato a funciones nativas, JSON guiado o texto. Mostrar el catálogo efectivo. Usar como referencia [Codex](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex), [OpenCode](https://opencode.ai/docs/compaction/) y [Claude Code](https://code.claude.com/docs/en/how-claude-code-works).

## Ejecución, guard y evidencia

4. Resolver rutas con el workspace o proyecto y las raíces permitidas, incluido el Escritorio, con validación de symlinks, junctions y directorios protegidos. Mantener cmd, PowerShell y segundo plano. Añadir Python para scripts o código temporal, UTF-8, límite de salida por bytes, terminación del árbol y las claves anteriores de resultado. Bloquear por defecto las escrituras directas de shell en raíces permitidas, con modo optativo de aviso. El Nivel 1 fuerza bloqueo. Conservar autorizaciones y verificaciones.
5. Separar decisiones puras de observación del disco. Vigilar el workspace y los directorios permitidos de archivos escritos, editados, leídos o abiertos. Tratar lecturas externas autorizadas como evidencia del archivo concreto. Detectar tres firmas en diez pasos, ciclos de períodos 1–3, similitud superior a 0,90, tres errores iguales y ocho pasos sin avance en construcción. Ignorar cambios puramente numéricos. Avisar, restringir tras tres pasos sin progreso durante cuatro pasos y abortar ocho pasos después de iniciar la restricción si persiste. Mantener disponibles las herramientas de escritura y ejecución de pruebas. Permitir tool_choice de escritura optativo en proveedores compatibles. Conservar checkpoint y omitir reintentos automáticos tras el aborto.
6. Implementar `actualizar_plan(id, estado, tipo, nota=None)` con tipo creación, verificación o apertura. Migrar strings y listas serializadas, conservar las interfaces existentes. Exigir ejecución observada y comprobación estructural para creación, una prueba posterior al último cambio para verificación y éxito de abrir para apertura. Los src y href locales en index.html deben existir y contener datos. Verificar paquete y Chromium en el intérprete de Playwright antes de lanzar la prueba.

## Compactación y trazas

7. Ampliar GestorContexto y conservar la recuperación local. Compactar antes del 70 % configurable reservando salida y contando los esquemas una vez. Preservar petición, decisiones, plan, permisos, rutas, contratos, evidencia y pares recientes. Podar salidas voluminosas o repetidas, recuperables por rangos. Resumir incrementalmente sin perder el historial persistido. Usar checkpoint y resultados como respaldo, reintentar de forma acotada ante longitud y guardar pendientes cuando el contenido fijo no cabe.
8. Inyectar el estado como vista transitoria ante cambios o cada cinco pasos y avisar al 80 %. Etiquetar generaciones por origen. Calibrar con mediana de diez llamadas del bucle, excluyendo valores superiores a 1,5 veces la mediana. Guardar trazas JSONL por sesión con argumentos originales completos. Acortar la consola por pares completos. Documentar configuración, sampling y reproducción.

## Pruebas y entrega

- Validar el agente únicamente por API. Usar una API compatible simulada para la regresión y el perfil API configurado para la prueba real. Las pruebas unitarias se ejecutan sin modelo. Dejar la aceptación de Ollama pendiente.
- Probar destino externo permitido, aviso antes de 8, restricción antes de 12, aborto antes de 25 y recuperación. Ejecutar el caso de notas en menos de 30 pasos simulados y medir el objetivo de menos de 60 contra API real con `scripts/e2e_notas.py`. Cubrir Python ejecutable, un documento estructurado y recuperación tras varias compactaciones.
- Ejecutar las pruebas API y unitarias seleccionadas con pytest en Windows y medir 85 % de líneas por módulo nuevo. Reportar pruebas pendientes, fallos preexistentes de segundo plano y comandos para repetirlas. Entregar plan, diagnóstico, fixture y README, con lista de archivos y resumen de hasta 15 líneas.

## Avance

- Plan registrado antes de los cambios de implementación.

- Fase 0 comprobada. La reproducción falla como estaba previsto en la base.
- Fase 1 implementada. Las herramientas canónicas conservan alias y la edición histórica aproximada queda disponible en el protocolo anterior.
- Fase 2 implementada. Las pruebas usan el intérprete del proyecto y la salida se limita desde archivos temporales para acotar memoria.
- Fase 3 comprobada con API simulada. El caso externo activa los tres niveles y conserva el archivo para reanudar.
- Fase 4 implementada. El estado se emite en una copia del contexto y se conservan las marcas antiguas en los datos del plan.
- Fase 5 implementada. La evidencia vincula el estado del plan con el archivo, la ejecución o la apertura observados.
- Fase 6 implementada sobre GestorContexto. Se cuentan argumentos de herramientas, se conserva el historial persistido y se acota el resumen por grupos indivisibles.
- Fase 7 implementada. Los argumentos originales y los eventos de contexto comparten la traza de sesión.
- Fase 8 implementada. Las instrucciones muestran el catálogo efectivo y los parámetros opcionales rechazados por la API se retiran una vez.
- Verificación final documentada en [entrega-bucle.md](entrega-bucle.md). La API real queda pendiente de autorización de red.
