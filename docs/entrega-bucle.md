# Entrega de la corrección del bucle

La rama local `fix/agent-loop` tiene un commit de base y un commit por fase. El worktree principal conserva sus cambios locales. La rama se mantuvo sin push según el plan.

## Verificación en Windows

- Selección API simulada y unitaria con pytest, 114 pruebas y 24 subpruebas aprobadas. Se excluyó una prueba del adaptador local guiado de la selección final. Pytest faltaba en el entorno virtual y se instaló temporalmente fuera del repositorio.
- La regresión de notas alcanza los tres niveles dentro de los umbrales y conserva el checkpoint. El E2E de notas pasó en menos de 30 pasos con Playwright simulado. También pasaron la ejecución de Python, la creación de un PDF válido y la reapertura tras varias compactaciones.
- La aceptación con Ollama sigue pendiente por alcance. El intento de API real configurada devolvió `ConnectionError` dentro del sandbox. La revisión automática bloqueó el reintento con red porque durante la prueba se podían enviar resultados del workspace a DeepSeek. Queda pendiente medir el objetivo de menos de 60 pasos con esa API.

### Fallos observados antes de los cambios

La prueba de regresión fallaba como estaba previsto porque el bucle llegaba al paso 200. Cuatro pruebas de ejecución en segundo plano fallaron en puertos o limpieza en el sandbox. Pasaron después con loopback disponible:

- `test_puerto_auto_elige_uno_libre`
- `test_puerto_ocupado_por_otro_proyecto_no_es_ok`
- `test_reutiliza_servidor_del_mismo_proyecto`
- `test_servidor_sin_puerto_listo_es_timeout_y_libera_proceso_y_log`

### Cobertura de líneas en módulos nuevos

Medición con trazado de la biblioteca estándar durante la ejecución de 15 pruebas. Se contabilizaron las líneas ejecutables de cada módulo.

| Módulo | Cobertura |
| --- | ---: |
| `model/agent_loop_settings.py` | 100,0 % |
| `utils/project_paths.py` | 89,1 % |
| `services/tools/archivos.py` | 90,9 % |
| `services/tools/loop_guard.py` | 99,0 % |
| `services/tools/progreso.py` | 89,3 % |
| `services/tools/evidencia_plan.py` | 87,8 % |

### Reproducción

Con el entorno virtual del proyecto activado en Windows:

```powershell
python -m pip install pytest
$pruebasBucle = @(
    'tests/test_agent_loop_api.py', 'tests/test_agent_api_options.py',
    'tests/test_agent_files.py', 'tests/test_agent_shell.py', 'tests/test_evidencia_plan.py',
    'tests/test_loop_guard.py', 'tests/test_traza_sesion.py', 'tests/test_context_manager.py',
    'tests/test_context_budget.py', 'tests/test_ejecutar.py', 'tests/test_workspace.py',
    'tests/test_lectura_externa.py', 'tests/test_plan.py',
    'tests/test_generation_runtime.py::NativeAgentTests'
)
python -m pytest -q $pruebasBucle -k 'not guided_turn and not structured_local and not ollama'
python scripts/e2e_notas.py --segundos 240
```

El último comando requiere el perfil API de código, Playwright, Chromium y conexión al proveedor.

## Archivos

- `README.md` documenta la configuración y la reproducción.
- `docs/diagnostico.md` registra los veredictos H1–H9.
- `docs/entrega-bucle.md` enumera los cambios, las pruebas y lo pendiente.
- `docs/plan-fix-agent-loop.md` conserva el plan aprobado y su avance.
- `model/agent_loop_defaults.json` contiene los valores iniciales.
- `model/agent_loop_settings.py` aplica las opciones de perfil y entorno.
- `model/provider_config.py` actualiza el umbral inicial de compactación.
- `scripts/e2e_notas.py` ejecuta y evalúa el caso contra la API configurada.
- `services/ai_agent.py` integra los prompts, el catálogo efectivo, el presupuesto y el cierre del guard.
- `services/api_client.py` reintenta una vez si el proveedor rechaza un parámetro opcional.
- `services/context_budget.py` cuenta argumentos nativos y razonamiento en el presupuesto.
- `services/context_manager.py` compacta por grupos, guarda deltas y calibra la estimación.
- `services/local_actions.py` conserva el catálogo guiado y habilita los nombres canónicos.
- `services/tools/archivos.py` numera, limita y abrevia lecturas sin cambios.
- `services/tools/asistente_local.py` construye el recordatorio transitorio.
- `services/tools/autocorrector.py` resuelve alias y conserva argumentos vacíos válidos.
- `services/tools/bucle.py` integra el estado, la evidencia y el escalado del guard.
- `services/tools/catalogo.py` registra y describe las herramientas canónicas.
- `services/tools/categorias.py` expone herramientas de construcción para peticiones de aplicaciones.
- `services/tools/control_equipo.py` abre archivos o URLs y confirma el resultado.
- `services/tools/ejecutar.py` ejecuta con UTF-8, salida limitada y timeout del árbol.
- `services/tools/evidencia_plan.py` verifica artefactos, pruebas y aperturas.
- `services/tools/loop_guard.py` detecta repeticiones, ciclos y falta de avance.
- `services/tools/plan.py` migra y persiste planes tipados.
- `services/tools/progreso.py` observa el workspace y otros directorios permitidos.
- `services/tools/registro.py` expone enums y catálogos filtrados.
- `services/tools/result.py` conserva metadatos estructurados junto al texto.
- `services/tools/traza.py` registra los argumentos completos y los eventos por sesión.
- `tests/fixtures/log_bucle_notas.txt` contiene los pasos 116–155 de la sesión original.
- `tests/test_agent_api_options.py` comprueba compatibilidad API, progreso y documentos.
- `tests/test_agent_files.py` prueba UTF-8, escritura atómica, relecturas, rutas y truncamiento.
- `tests/test_agent_loop_api.py` reproduce el bucle y prueba la recuperación de la app.
- `tests/test_agent_shell.py` cubre escrituras por shell, Python y límites de salida.
- `tests/test_context_manager.py` comprueba compactaciones sucesivas y mediana.
- `tests/test_evidencia_plan.py` comprueba referencias HTML y pruebas caducadas.
- `tests/test_generation_runtime.py` conserva las pruebas locales previas de recuperación con API simulada.
- `tests/test_loop_guard.py` cubre períodos, similitud, errores y escalado.
- `tests/test_plan.py` comprueba migración y transiciones con evidencia.
- `tests/test_traza_sesion.py` verifica argumentos intactos y archivo por sesión.
- `utils/project_paths.py` centraliza resolución, raíces y validación de rutas.
- `utils/workspace.py` usa rutas canónicas y escritura atómica.
- `view/tabs/agent_trace.py` abrevia la traza por pares completos.
- `view/tabs/panel_agente.py` abrevia la actividad sin partir valores.
- `view_qt/panel_agente_qt.py` aplica el mismo formato abreviado en Qt.
