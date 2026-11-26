# Diagnóstico del bucle de notas

La traza de la sesión llegó a 200 pasos. Entre los pasos 116 y 155 ejecutó 33 comandos y 7 lecturas. El cliente simulado reproduce 200 pasos sin avisos, con solo `index.html`. El fallo inmediato es que cada versión y cada comando distinto alimentan el contador de progreso.

| Hipótesis | Veredicto y evidencia de la base |
| --- | --- |
| H1 | **Refutada.** `catalogo.py:1166–1175` registra crear y editar. `categorias.py:9–21,83–114` permite que el API no técnico las omita. La traza no conserva el catálogo histórico. La reconstrucción con la petición original sí las expone en API técnico, texto sin filtro y JSON guiado. |
| H2 | **Parcial.** `bucle.py:2890–2928` reemplaza el recordatorio, pero lo guarda en el historial temporal. `asistente_local.py:31–49` copia el resultado anterior. |
| H3 | **Parcial.** `plan.py:6–106` y `catalogo.py:1432–1447` ofrecen marcas binarias. La lista JSON serializada de la traza terminó como un solo pendiente. |
| H4 | **Parcial.** `bucle.py:3294–3358,3403–3417,3849–3858` tiene controles locales que clasifican lecturas y comandos distintos como progreso. |
| H5 | **Parcial.** `ai_agent.py:2388–2419,2514–2521` prepara el contexto con presupuestos diferentes para API y local. La traza no demuestra truncado por el backend. |
| H6 | **Refutada para el pie observado.** `catalogo.py:67–69,106–108` contiene los literales corruptos. `ejecutar.py:219–228` intenta UTF‑8 primero. |
| H7 | **Parcial.** `ejecutar.py:257–264` usa el workspace. `workspace.py:32–44` explica Descargas cuando falta configuración. El proyecto real estaba en el Escritorio. |
| H8 | **Confirmada como presentación.** `panel_agente_qt.py:303–310` recorta valores. El JSONL conserva los argumentos y se comprobaron los protocolos nativo y textual con comas, barras, espacios y comillas. |
| H9 | **Parcial.** `context_manager.py:255–271` usa promedio exponencial y muestra aciertos y fallos de caché. El único evento de 68 653 tokens precede a la acción del paso 125. El registro de esa sesión tiene 200 usos y ningún evento de compactación. La causa del salto sigue indeterminada. |

Las líneas corresponden a la base de diagnóstico. La validación del agente se limita a API.
