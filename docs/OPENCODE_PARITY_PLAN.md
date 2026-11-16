# Plan de paridad con OpenCode: MCP, LSP y subagentes

Rama: `feature/opencode-parity`  
Base: `feature/context-management`  
Entrega: una sola rama, commits por fase, solo push a GitHub, sin PR por ahora.

## Objetivo

Llevar ZeraiME a un nivel de madurez comparable al de OpenCode en ejecuciÃ³n de
agentes, y superarlo en la experiencia de instalaciÃ³n de servidores MCP.

Prioridades:

1. MCP fÃ¡cil: instalar desde el chat con lenguaje natural.
2. MCP aislado y seguro.
3. LSP real para diagnÃ³sticos de cÃ³digo.
4. Subagentes API con contexto y permisos separados.
5. PestaÃ±a MCP visible con estado, tools, logs y actualizaciones.

## Restricciones decididas

- MCP y subagentes funcionan solo con API por ahora.
- La configuraciÃ³n queda preparada para modelos locales en el futuro.
- LSP puede funcionar con API y con modelos locales.
- La instalaciÃ³n de MCP es aislada en `%APPDATA%\ZeraiME\mcp`.
- Si falta Node, Python o Docker, Zerai debe ofrecer instalarlo y pedir confirmaciÃ³n.
- Nunca instalar en global sin avisar.
- No se abre PR: solo se sube la rama.
- No romper tools, rutas directas, PDFs, avatar ni contexto existentes.

## Fase 1: MCP

### 1.1 Cliente MCP

Archivo: `services/mcp/client.py`.

Responsabilidades:

- JSON-RPC 2.0 por stdio.
- `initialize`.
- `notifications/initialized`.
- `tools/list`.
- `tools/call`.
- `shutdown`.
- Timeout configurable.
- CancelaciÃ³n y cierre limpio del subproceso.
- stderr separado del protocolo.
- Preparado para transporte `streamable-http`/SSE.

### 1.2 ConfiguraciÃ³n y catÃ¡logo

Archivos:

- `services/mcp/config.py`
- `services/mcp/catalog.py`

CatÃ¡logo de instalados:

```json
{
  "servers": {
    "godot": {
      "id": "godot",
      "titulo": "Godot MCP Runtime",
      "version": "4.0.0",
      "fuente": "registry.modelcontextprotocol.io",
      "repositorio": "https://github.com/...",
      "tipo": "npm",
      "comando": "node",
      "args": ["..."],
      "env": {},
      "enabled": true,
      "estado": "ok",
      "tools": ["run_project", "render_movie"],
      "instalado": "2026-11-14T00:00:00Z",
      "ultimo_error": ""
    }
  }
}
```

UbicaciÃ³n:

```text
%APPDATA%\ZeraiME\mcp\installed.json
```

### 1.3 Descubrimiento

Archivo: `services/mcp/discovery.py`.

Fuente principal:

```text
GET https://registry.modelcontextprotocol.io/v0.1/servers?search=<tema>&version=latest
```

Campos usados del registro:

- `name`, `title`, `description`, `version`
- `repository`
- `packages[]` (`registryType`, `identifier`, `version`, `transport`,
  `runtimeHint`, `environmentVariables`)
- `remotes[]` (`streamable-http`, `sse`)
- `_meta` oficial (estado, `isLatest`)

Fallback:

- GitHub API.
- npm search.
- PyPI.
- bÃºsqueda web existente.

Ranking:

1. Coincidencia exacta de nombre/tÃ­tulo.
2. Registro oficial.
3. Tipo de instalaciÃ³n soportado.
4. Actividad reciente.
5. Estrellas del repositorio.
6. VersiÃ³n estable.
7. Fuente verificable.

### 1.4 Instalador aislado

Archivo: `services/mcp/installer.py`.

Destino:

```text
%APPDATA%\ZeraiME\mcp\<slug>\
```

MÃ©todos:

- npm: instalaciÃ³n local, nunca global.
- pypi: venv aislado.
- mcpb: descarga con validaciÃ³n SHA-256 cuando exista.
- remoto: solo URL/headers.
- docker/oci: solo si Docker existe y el usuario confirma.

Runtimes faltantes:

- Detectar Node, Python y Docker.
- Ofrecer instalaciÃ³n.
- Pedir confirmaciÃ³n.
- Instalar con `winget`/equivalente.
- Refrescar PATH.
- Reintentar la instalaciÃ³n del MCP automÃ¡ticamente.

### 1.5 Flujo natural

Ejemplos:

- â€œDescarga un MCP de Godotâ€.
- â€œInstala un MCP de Proteusâ€.
- â€œBusca un MCP para Blenderâ€.
- â€œMuÃ©strame los MCP instaladosâ€.

Reglas:

1. No usar el bucle de 200 pasos.
2. Buscar candidatos reales.
3. Mostrar top 3 con fuente, versiÃ³n, comando y runtime.
4. Preguntar cuÃ¡l instalar.
5. Instalar solo tras confirmaciÃ³n.
6. Validar con `initialize` y `tools/list`.
7. Si falla, limpiar y explicar.
8. Si no hay MCP oficial, no inventarlo: mostrar alternativas reales.

### 1.6 Tools MCP

Tools nuevas:

- `mcp_buscar`
- `mcp_instalar`
- `mcp_listar`
- `mcp_estado`
- `mcp_actualizar`
- `mcp_desinstalar`

Las tools MCP instaladas se registran dinÃ¡micamente como:

```text
mcp__<servidor>__<tool>
```

Salidas MCP:

- Pasan por `GestorContexto.limitar_salida`.
- ImÃ¡genes/base64 no se guardan en historial.
- Errores y timeouts se reportan claramente.

### 1.7 Seguridad

- ConfirmaciÃ³n obligatoria antes de instalar.
- Mostrar comando exacto, fuente y versiÃ³n.
- Hash cuando estÃ© disponible.
- Secretos enmascarados.
- Logs sin credenciales.
- Sin instalaciÃ³n global.
- Sin scripts postinstall silenciosos.
- DesinstalaciÃ³n limpia.
- Servidor desconocido: advertencia fuerte.

### 1.8 Modo API

```json
{
  "mcp": {
    "enabled": true,
    "provider": "api",
    "allow_local": false,
    "confirm_before_install": true,
    "confirm_runtime_install": true,
    "max_candidates": 3,
    "timeout": 30
  }
}
```

Si no hay API:

> MCP requiere API por ahora. La configuraciÃ³n queda preparada para local.

## Fase 2: pestaÃ±a MCP

Archivo: `view_qt/mcp_qt.py`.

PestaÃ±a visible: `MCP`.

Contenido:

- Lista de servidores instalados.
- Estado: activo, error, deshabilitado.
- VersiÃ³n y fuente.
- NÃºmero de tools.
- Botones:
  - Activar/desactivar.
  - Probar conexiÃ³n.
  - Ver tools.
  - Ver logs.
  - Actualizar.
  - Desinstalar.
- Buscador y botÃ³n â€œAÃ±adir MCPâ€.
- Estado de runtimes.
- Aviso si falta API.

IntegraciÃ³n:

- `view_qt/app_window_qt.py`
- `view_qt/motor_aero.py`
- `_layout_pestanas()`
- temas
- menÃº contextual
- posiciones de pestaÃ±as

La pestaÃ±a debe ser fÃ¡cil de ver y tener indicador de estado.

## Fase 3: LSP

Archivos:

- `services/lsp/client.py`
- `services/lsp/manager.py`
- `services/lsp/diagnostics.py`

Tools:

- `lsp_diagnosticos(archivo)`
- `lsp_definicion(archivo, linea, columna)`
- `lsp_referencias(archivo, linea, columna)`

DetecciÃ³n:

- Python: `pyright-langserver --stdio` o `pylsp`.
- TypeScript/JavaScript: `typescript-language-server --stdio`.
- Fallback: `verificar`, `py_compile`, Node.

IntegraciÃ³n:

- La puerta de calidad recibe diagnÃ³sticos reales.
- Si no hay LSP, no se bloquea la tarea.

ConfiguraciÃ³n:

```json
{
  "lsp": {
    "enabled": true,
    "servers": {
      "python": {
        "command": "pyright-langserver",
        "args": ["--stdio"],
        "extensiones": [".py"]
      }
    }
  }
}
```

## Fase 4: subagentes

Archivo: `services/subagents.py`.

Roles:

- `explorador`: lectura, bÃºsqueda, sÃ­mbolos, LSP.
- `revisor`: lectura, diagnÃ³sticos y pruebas.
- `investigador`: web y cachÃ©, sin sistema.

Tool:

```text
delegar(rol, tarea, archivos)
```

Reglas:

- API solamente por ahora.
- Sin subagentes anidados.
- Sin escritura.
- Allowlist real en `bucle.ejecutar_tarea`.
- Presupuesto propio.
- MÃ¡ximo de pasos configurable.
- MÃ¡ximo de dos subagentes en paralelo.
- Resultado estructurado:
  - hallazgos
  - riesgos
  - archivos
  - recomendaciÃ³n
- Resultado truncado antes del historial padre.
- CachÃ© por objetivo + hash de archivos.

ConfiguraciÃ³n:

```json
{
  "subagents": {
    "enabled": true,
    "provider": "api",
    "allow_local": false,
    "max_steps": 12,
    "max_concurrency": 2,
    "max_tokens": 6000
  }
}
```

## Fase 5: pruebas

MCP:

- Registro falso: bÃºsqueda, ranking, sin resultados, fallback.
- Instalador falso: npm, PyPI, mcpb, remoto.
- Runtime faltante: oferta, confirmaciÃ³n, instalaciÃ³n simulada, reintento.
- Servidor falso: handshake, tools/list, tools/call, error, timeout, cierre.
- CatÃ¡logo: instalar, listar, activar, actualizar, desinstalar.
- PestaÃ±a MCP: lista y acciones.

LSP:

- Servidor falso con `Content-Length`.
- DiagnÃ³sticos, definiciÃ³n y referencias.
- Fallback sin servidor.

Subagentes:

- Allowlist.
- No escritura.
- No recursiÃ³n.
- Presupuesto.
- Paralelismo.
- Resultado resumido.

RegresiÃ³n:

- PDFs.
- Contexto.
- Avatar.
- Tools actuales.
- Rutas directas.
- Saludos sin tools.

## Fase 6: commits

1. `feat(mcp): cliente JSON-RPC y registro dinamico`
2. `feat(mcp): descubrimiento e instalador aislado`
3. `feat(mcp): catalogo, runtimes y herramientas`
4. `feat(ui): pestana MCP con estado y actualizaciones`
5. `feat(lsp): cliente stdio y diagnosticos`
6. `feat(subagents): delegacion API con allowlist`
7. `test(parity): servidores falsos y regresion`
8. `docs(parity): configuracion MCP, LSP y subagentes`

Al final:

```bash
git push -u origin feature/opencode-parity
```

Sin PR.


## Estado de esta rama

Implementado en `feature/opencode-parity`:

- ConfiguraciÃ³n aislada de MCP en `services/mcp/`.
- Cliente MCP stdio con handshake, listado y ejecuciÃ³n de tools.
- CatÃ¡logo de MCP instalados.
- Descubrimiento desde el registro oficial con fallback npm/GitHub.
- Instalador aislado para npm, PyPI, MCPB y remotos.
- DetecciÃ³n/oferta de runtimes faltantes.
- Rutas directas de lenguaje natural para buscar, instalar y listar MCP.
- Tools `mcp_*`, `lsp_*` y `delegar`.
- PestaÃ±a MCP visible con bÃºsqueda, instalaciÃ³n, estado, tools, actualizaciÃ³n
  y desinstalaciÃ³n.
- Cliente LSP stdio y diagnÃ³sticos/definiciÃ³n/referencias.
- Subagentes API de solo lectura con allowlist, cachÃ© y ejecuciÃ³n paralela.
- Pruebas de MCP, LSP, subagentes, parches, pestaÃ±a MCP y regresiÃ³n.


## Ampliacion: MCP Store con catalogo automatico

Decision aprobada: al abrir ZeraiME, si hay internet, descargar un catalogo de
servidores MCP y mostrarlo en la pestana MCP como una tienda navegable.

### Backend

- `services/mcp/store.py`
- Cache local: `%APPDATA%/ZeraiME/mcp/store.json`.
- Fuente principal: registro oficial MCP.
- Consulta inicial:
  `GET /v0.1/servers?version=latest&limit=100`.
- Actualizacion en segundo plano al arrancar la app, sin bloquear la UI.
- TTL configurable; si falla la red, se usa la cache anterior.
- Categorias por palabras clave y metadatos:
  juegos, desarrollo, web, documentos, datos, sistema, IA, productividad.
- Busqueda local instantanea sobre la cache.
- Boton "Actualizar catalogo".
- Estado de ultima actualizacion y numero de servidores.

### UI

- La pestana MCP tendra dos vistas:
  - **Tienda**: catalogo/categorias/buscador.
  - **Instalados**: estado, tools, logs, actualizar, desinstalar.
- Cada tarjeta de la tienda muestra:
  - titulo
  - descripcion
  - version
  - fuente
  - categoria
  - runtime
  - boton Instalar
- Instalacion con confirmacion y progreso.
- Si falta un runtime, ofrecer instalarlo y continuar.

### Arranque

- `ZeraiApp` lanza un hilo de actualizacion del catalogo si hay internet.
- Nunca bloquea el arranque.
- Si no hay internet, muestra la cache y un aviso discreto.
- Si no hay cache, muestra un estado vacio con boton Reintentar.

### Seguridad

- El catalogo es informativo; instalar sigue requiriendo confirmacion.
- No se ejecuta nada al descargar el catalogo.
- Los datos de la cache no incluyen secretos.


### Estado de la MCP Store

Implementado en la rama:

- Cache `store.json`.
- Actualizacion automatica al abrir la app.
- Categorias y busqueda local.
- Catalogo visible en la pestana MCP.
- Boton Actualizar catalogo.
- Instalacion desde las tarjetas del catalogo.
- Fallback a cache si falla internet.


### Estado del runtime remoto y secretos

Implementado:

- `MCPRemoteClient` para streamable-http/SSE bÃ¡sico.
- Headers y sesiÃ³n remota.
- Secretos MCP con DPAPI de Windows.
- Descifrado de variables al arrancar servidores.
- Fallback a texto plano si DPAPI no estÃ¡ disponible.


### Estado adicional

- Instalador MCP transaccional con backup y rollback.
- Lockfile bÃ¡sico por servidor.
- LSP aislado para Python/TypeScript con `lsp_instalar`.
- Auto-delegaciÃ³n de subagente explorador en repos grandes.
- Registro de usage real de API en el gestor de contexto.
- Autocorrector: `rid` vuelve a resolver a `leer`; `abrir_archivo`
  conserva el alias histÃ³rico de lectura.


## Iteracion final: OAuth, MCP real, LSP, tokens y UI

Estado: en ejecucion.

1. OAuth/SSE MCP con PKCE, refresh, DPAPI y reconexion.
2. Instalacion real end-to-end de un MCP Godot desde la Store.
3. LSP con autoinstalacion y diagnostico tras edicion.
4. Calibracion automatica de tokens con usage real.
5. UI MCP con logs, secretos, tools y progreso.
6. Cierre de los 3 tests fallidos y suite completa.
7. Push final de la rama, sin PR.


## Cierre de la iteraciÃ³n

Completado y verificado:

- OAuth PKCE + refresh + DPAPI.
- SSE remoto con reconexiÃ³n bÃ¡sica.
- InstalaciÃ³n real de `better-godot-mcp` v1.24.4.
- 17 tools MCP reales registradas y invocables.
- Instalador transaccional con rollback.
- AutoinstalaciÃ³n LSP y herramientas hover/code actions/format.
- CalibraciÃ³n de tokens con usage real.
- UI MCP con catÃ¡logo, logs, variables, progreso, actualizar y desinstalar.
- Auto-delegaciÃ³n de subagentes y progreso en panel.
- Suite completa: 1033 tests, 1024 OK, 0 fallos, 9 omitidos live.


## Sesiones avanzadas (rama feature/advanced-sessions)

Plan detallado: `docs/sesiones-avanzadas-plan.md`.

Implementado:

- Sesiones globales en `%APPDATA%\ZeraiME\sessions`, no solo en el workspace.
- Historial completo, plan, notas, resumen, archivos, checkpoints, eventos y
  tool results grandes.
- CompresiÃ³n gzip de archivos antiguos.
- Retomar en modo exacto, resumido o solo plan/notas.
- BifurcaciÃ³n de sesiones desde el estado actual o desde un mensaje.
- BÃºsqueda FTS5 con fallback textual.
- Ventana de sesiones abierta desde el chat, sin pestaÃ±a nueva.
- MigraciÃ³n idempotente de `cache/sesiones.json`, mensajes, contexto y
  checkpoints.
- Suite completa: 1083 tests, 1074 OK, 0 fallos, 0 errores, 9 omitidos live.
