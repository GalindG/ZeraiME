# Plan de sesiones avanzadas

Estado: implementado y verificado.
Rama: `feature/advanced-sessions`.
Fecha: 2026-11-14.

## Objetivo

ZeraiME debe guardar sesiones completas en AppData y permitir retomarlas mejor
que el almacenamiento ligero actual. La ventana de sesiones se abre desde el
chat, no como una pestaÃ±a nueva. La bifurcaciÃ³n es prioritaria y los archivos
antiguos se comprimen sin perder informaciÃ³n.

## Decisiones cerradas

- Las sesiones viven en `%APPDATA%\ZeraiME\sessions`.
- La ventana se abre desde el chat con un botÃ³n/menÃº, no con otra pestaÃ±a.
- El historial completo no se corta a 400 mensajes.
- Los archivos antiguos se comprimen con gzip.
- Bifurcar una sesiÃ³n es una funciÃ³n de primera clase.
- La compatibilidad con `<workspace>/cache` se mantiene para no romper el
  agente, las tools ni la suite existente.

## Problema actual

- `cache/sesiones.json` guarda un resumen ligero y poda a 60 sesiones.
- `cache/mensajes/<id>.json` corta a 400 mensajes.
- Plan, notas, pensamiento, checkpoint y resumen de contexto viven en archivos
  distintos.
- `cache/context/<id>/estado.json` no estÃ¡ enlazado al historial de sesiones.
- No hay bÃºsqueda, etiquetas, pin, archivo, exportaciÃ³n, importaciÃ³n ni fork.
- Retomar recupera una parte, pero no garantiza que plan, notas, archivos,
  resumen y confirmaciones pendientes estÃ©n sincronizados.
- Las sesiones no sobreviven si cambia la carpeta del proyecto.

## Arquitectura

```text
services/sessions/
  __init__.py
  store.py        # almacenamiento atÃ³mico, JSONL, gzip, Ã­ndices
  manager.py      # ciclo de vida, fork, retomar, migrar, exportar
  hooks.py        # puentes seguros desde cache_proyecto/contexto/traza
  search.py       # bÃºsqueda FTS5 con fallback textual
view_qt/
  sesiones_qt.py  # ventana de sesiones abierta desde el chat
tests/
  test_sessions_manager.py
  test_sessions_ui.py
```

## Almacenamiento

```text
%APPDATA%\ZeraiME\sessions\
  index.json
  sessions.db
  <session_id>\
    session.json
    messages.jsonl
    events.jsonl
    summaries.json
    plan.json
    notas.json
    files.json
    checkpoint.json
    artifacts.json
    tool_results\
      <hash>.txt
```

### `session.json`

```json
{
  "version": 1,
  "id": "20261114_...",
  "title": "PDF de Frutiger Aero",
  "objective": "...",
  "created_at": 0,
  "updated_at": 0,
  "workspace": "C:\\...",
  "profile": "Zerai",
  "provider": "api",
  "model": "deepseek-flash",
  "status": "activa|pausada|completada|error",
  "pinned": false,
  "archived": false,
  "compressed": false,
  "tags": [],
  "parent_id": null,
  "forked_from": null,
  "stats": {
    "mensajes": 0,
    "tokens_estimados": 0,
    "tokens_reales": 0,
    "tools": 0,
    "archivos": 0
  },
  "plan_progress": {"hechos": 0, "total": 0},
  "last_preview": "..."
}
```

### Datos que se guardan

- ConversaciÃ³n completa en `messages.jsonl`, sin lÃ­mite de 400.
- Eventos de tools, plan, verificaciones, diffs, subagentes y contexto en
  `events.jsonl`.
- Resumen acumulado, resÃºmenes de fase y resumen de cierre en
  `summaries.json`.
- Plan y notas: copia dentro de la sesiÃ³n y sincronizaciÃ³n con el workspace.
- Archivos tocados con ruta relativa, absoluta y hash.
- Checkpoints y confirmaciones pendientes.
- Uso real y estimado de tokens.
- ImÃ¡genes: ruta, anÃ¡lisis y hash; nunca base64.
- Salidas grandes de tools: archivos separados en `tool_results/` con hash.
- Secretos: nunca en claro.

## Escritura segura

- Usar `utils.atomic_store.escribir_json` y `escribir_texto`.
- Lock por sesiÃ³n y lock global para el Ã­ndice.
- `messages.jsonl` y `events.jsonl` se reemplazan de forma atÃ³mica para evitar
  duplicados y lÃ­neas rotas.
- Journal de recuperaciÃ³n para operaciones a medias.
- Backup de `session.json` antes de cambios destructivos.
- Toda funciÃ³n de persistencia degrada a `False` sin lanzar excepciones al
  flujo del agente.

## Autosave

Guardar cuando:

- El usuario envÃ­a un mensaje.
- La IA termina una respuesta.
- Cambia el plan.
- Cambian las notas.
- Empieza y termina una tool.
- Se crea un archivo.
- Se produce un resumen o compactaciÃ³n.
- Se registra `usage` real.
- Se actualiza un checkpoint.
- Se cierra la app.
- Se cancela una generaciÃ³n.

## Retomar

Tres modos:

1. `exacto`: restaura el historial visible completo. Al modelo le llega el
   resumen + Ãºltimos N mensajes + plan + notas + archivos + pendientes.
2. `resumido`: restaura resumen, plan, notas, archivos y pendientes. No manda
   historial antiguo al modelo.
3. `plan`: restaura solo objetivo, plan, notas, archivos y pendientes.

La restauraciÃ³n debe:

- Activar la sesiÃ³n en el workspace actual.
- Restaurar `cache/sesion.json`, `cache/plan.json` y mensajes.
- Restaurar el resumen de contexto y el factor de calibraciÃ³n.
- Restaurar checkpoints y confirmaciones pendientes.
- No mezclar notas ni archivos de otra sesiÃ³n.
- Avisar si el workspace original ya no existe.

## BifurcaciÃ³n

- Crear una sesiÃ³n nueva con `parent_id` y `forked_from`.
- Copiar metadatos, resumen, plan, notas, archivos y checkpoint.
- Copiar mensajes hasta el punto elegido.
- La sesiÃ³n original no se modifica.
- La UI permite bifurcar desde el estado actual o desde un mensaje concreto.
- Si se bifurca una sesiÃ³n comprimida, se lee y se crea la nueva sin comprimir.

## CompresiÃ³n

ConfiguraciÃ³n:

```json
{
  "sessions": {
    "compress_after_days": 30,
    "compress_inactive_only": true,
    "compress_tool_results": true
  }
}
```

- `messages.jsonl` -> `messages.jsonl.gz`.
- `events.jsonl` -> `events.jsonl.gz`.
- `tool_results/*.txt` antiguos -> `.gz`.
- La sesiÃ³n activa y las fijadas no se comprimen por defecto.
- Lectura transparente de `.gz`.
- La bÃºsqueda sigue funcionando desde SQLite FTS.
- Backup antes de comprimir.

## BÃºsqueda

`%APPDATA%\ZeraiME\sessions\sessions.db` con SQLite FTS5:

- tÃ­tulo
- objetivo
- resumen
- notas
- mensajes
- archivos
- etiquetas
- workspace

Resultados con fragmento, fecha, estado y acciÃ³n de retomar. Si FTS5 no estÃ¡
disponible, fallback a bÃºsqueda textual sobre los archivos de sesiÃ³n.

## Ventana de sesiones

No se crea pestaÃ±a nueva.

En `PanelChat`:

- BotÃ³n `Sesiones` junto al selector actual.
- AcciÃ³n `Administrar sesiones...` en el menÃº del chat.
- `DialogoSesiones(QDialog)` no modal, hijo del chat.
- El combo del chat sigue mostrando las sesiones del proyecto activo.
- La ventana muestra todas las sesiones globales de AppData.

### Izquierda

- Buscador.
- Filtros: Todas, Fijadas, Con pendientes, Completadas, Archivadas, Workspace.
- Lista de sesiones.
- Orden por fecha, nombre o progreso.

### Derecha

- TÃ­tulo y estado.
- Resumen acumulado.
- Progreso del plan.
- Notas.
- Archivos.
- Ãšltimas actividades.
- Confirmaciones pendientes.
- Tokens y modelo.
- Vista previa de los Ãºltimos mensajes.

### Acciones

- Retomar exacto.
- Retomar resumido.
- Retomar solo plan/notas.
- Bifurcar.
- Renombrar.
- Fijar/desfijar.
- Etiquetar.
- Archivar/desarchivar.
- Abrir workspace.
- Exportar Markdown.
- Exportar JSON.
- Importar.
- Eliminar con confirmaciÃ³n.

## MigraciÃ³n

Migrar desde:

- `cache/sesiones.json`
- `cache/mensajes/*.json`
- `cache/sesion.json`
- `cache/plan.json`
- `cache/notas.json`
- `cache/checkpoints/*`
- `cache/context/*`

Reglas:

- Idempotente.
- Backup antes de migrar.
- No borrar datos antiguos hasta confirmaciÃ³n.
- Compatibilidad temporal con `cache_proyecto`.
- Las sesiones migradas aparecen en la ventana global.

## IntegraciÃ³n con el cÃ³digo existente

- `services/tools/cache_proyecto.py`: espejo seguro hacia el store global.
- `services/ai_agent.py`: restaurar historial y resumen desde la sesiÃ³n.
- `services/context_manager.py`: persistir resÃºmenes, compactaciones y usage.
- `services/session_checkpoint.py`: persistir checkpoints y pendientes.
- `services/tools/traza.py`: persistir eventos de tools y verificaciones.
- `view_qt/tabs_qt.py`: botÃ³n/menÃº y apertura de la ventana.
- `view_qt/app_window_qt.py`: activar sesiÃ³n global y refrescar el chat.

## Pruebas

- Crear, guardar, cerrar y reabrir sesiÃ³n.
- Persistir mensaje, tool, plan, notas, resumen y checkpoint.
- Retomar exacto, resumido y solo plan.
- Bifurcar desde estado actual y desde mensaje.
- Comprimir y leer `.gz` sin pÃ©rdida.
- Buscar en sesiones comprimidas.
- Exportar e importar JSON y Markdown.
- Migrar sesiones antiguas.
- Simular crash y recuperar journal.
- Confirmar que no se guarda base64.
- Confirmar que una sesiÃ³n nueva no ve otra.
- Ejecutar suite completa.

## Orden de implementaciÃ³n

1. Store global y migraciÃ³n.
2. Manager de sesiones, mensajes, plan, notas y resÃºmenes.
3. Checkpoints, eventos y compresiÃ³n.
4. Fork, bÃºsqueda, exportaciÃ³n e importaciÃ³n.
5. Puentes con `cache_proyecto`, contexto, traza y checkpoint.
6. Ventana de sesiones y botÃ³n en el chat.
7. Pruebas y suite completa.
8. Actualizar este documento con el resultado real.

## Estado de implementaciÃ³n

Completado:

- Store global en `%APPDATA%\ZeraiME\sessions` con `session.json`,
  `messages.jsonl`, `events.jsonl`, `summaries.json`, `plan.json`,
  `notas.json`, `files.json`, `checkpoint.json`, `tool_results/` e Ã­ndice.
- Historial completo sin el lÃ­mite de 400 mensajes.
- CompresiÃ³n gzip transparente de mensajes, eventos y tool results antiguos.
- Manager con crear, actualizar, retomar exacto/resumido/solo plan, bifurcar,
  exportar JSON/Markdown, importar, buscar y migrar sesiones legacy.
- BifurcaciÃ³n desde el estado actual o desde un nÃºmero de mensaje.
- Borrado con tombstone global y purga del cache del workspace para que la
  migraciÃ³n no vuelva a crear la sesiÃ³n eliminada.
- BÃºsqueda SQLite FTS5 con fallback textual.
- Hooks desde `cache_proyecto`, `context_manager`, `session_checkpoint` y
  `Traza`.
- Ventana `DialogoSesiones` abierta desde el chat, sin pestaÃ±a nueva.
- BotÃ³n `Sesiones` y acciÃ³n en el menÃº del chat.
- MigraciÃ³n y compresiÃ³n al iniciar `main_qt.py`.
- Pruebas nuevas de manager, compresiÃ³n, fork, migraciÃ³n, bÃºsqueda y UI.
- Suite completa: 1083 tests, 1074 OK, 0 fallos, 0 errores, 9 omitidos live.

Pendiente de una segunda pasada, no bloqueante:

- Adjuntar capturas de la ventana real.
- Validar la migraciÃ³n con una copia real de sesiones antiguas de gran tamaÃ±o.
- AÃ±adir un botÃ³n explÃ­cito para reindexar FTS desde la ventana.
