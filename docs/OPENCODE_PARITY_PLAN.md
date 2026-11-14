# Plan de paridad con OpenCode: MCP, LSP y subagentes

Rama: `feature/opencode-parity`  
Base: `feature/context-management`  
Entrega: una sola rama, commits por fase, solo push a GitHub, sin PR por ahora.

## Objetivo

Llevar ZeraiME a un nivel de madurez comparable al de OpenCode en ejecución de
agentes, y superarlo en la experiencia de instalación de servidores MCP.

Prioridades:

1. MCP fácil: instalar desde el chat con lenguaje natural.
2. MCP aislado y seguro.
3. LSP real para diagnósticos de código.
4. Subagentes API con contexto y permisos separados.
5. Pestaña MCP visible con estado, tools, logs y actualizaciones.

## Restricciones decididas

- MCP y subagentes funcionan solo con API por ahora.
- La configuración queda preparada para modelos locales en el futuro.
- LSP puede funcionar con API y con modelos locales.
- La instalación de MCP es aislada en `%APPDATA%\ZeraiME\mcp`.
- Si falta Node, Python o Docker, Zerai debe ofrecer instalarlo y pedir confirmación.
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
- Cancelación y cierre limpio del subproceso.
- stderr separado del protocolo.
- Preparado para transporte `streamable-http`/SSE.

### 1.2 Configuración y catálogo

Archivos:

- `services/mcp/config.py`
- `services/mcp/catalog.py`

Catálogo de instalados:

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

Ubicación:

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
- búsqueda web existente.

Ranking:

1. Coincidencia exacta de nombre/título.
2. Registro oficial.
3. Tipo de instalación soportado.
4. Actividad reciente.
5. Estrellas del repositorio.
6. Versión estable.
7. Fuente verificable.

### 1.4 Instalador aislado

Archivo: `services/mcp/installer.py`.

Destino:

```text
%APPDATA%\ZeraiME\mcp\<slug>\
```

Métodos:

- npm: instalación local, nunca global.
- pypi: venv aislado.
- mcpb: descarga con validación SHA-256 cuando exista.
- remoto: solo URL/headers.
- docker/oci: solo si Docker existe y el usuario confirma.

Runtimes faltantes:

- Detectar Node, Python y Docker.
- Ofrecer instalación.
- Pedir confirmación.
- Instalar con `winget`/equivalente.
- Refrescar PATH.
- Reintentar la instalación del MCP automáticamente.

### 1.5 Flujo natural

Ejemplos:

- “Descarga un MCP de Godot”.
- “Instala un MCP de Proteus”.
- “Busca un MCP para Blender”.
- “Muéstrame los MCP instalados”.

Reglas:

1. No usar el bucle de 200 pasos.
2. Buscar candidatos reales.
3. Mostrar top 3 con fuente, versión, comando y runtime.
4. Preguntar cuál instalar.
5. Instalar solo tras confirmación.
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

Las tools MCP instaladas se registran dinámicamente como:

```text
mcp__<servidor>__<tool>
```

Salidas MCP:

- Pasan por `GestorContexto.limitar_salida`.
- Imágenes/base64 no se guardan en historial.
- Errores y timeouts se reportan claramente.

### 1.7 Seguridad

- Confirmación obligatoria antes de instalar.
- Mostrar comando exacto, fuente y versión.
- Hash cuando esté disponible.
- Secretos enmascarados.
- Logs sin credenciales.
- Sin instalación global.
- Sin scripts postinstall silenciosos.
- Desinstalación limpia.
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

> MCP requiere API por ahora. La configuración queda preparada para local.

## Fase 2: pestaña MCP

Archivo: `view_qt/mcp_qt.py`.

Pestaña visible: `MCP`.

Contenido:

- Lista de servidores instalados.
- Estado: activo, error, deshabilitado.
- Versión y fuente.
- Número de tools.
- Botones:
  - Activar/desactivar.
  - Probar conexión.
  - Ver tools.
  - Ver logs.
  - Actualizar.
  - Desinstalar.
- Buscador y botón “Añadir MCP”.
- Estado de runtimes.
- Aviso si falta API.

Integración:

- `view_qt/app_window_qt.py`
- `view_qt/motor_aero.py`
- `_layout_pestanas()`
- temas
- menú contextual
- posiciones de pestañas

La pestaña debe ser fácil de ver y tener indicador de estado.

## Fase 3: LSP

Archivos:

- `services/lsp/client.py`
- `services/lsp/manager.py`
- `services/lsp/diagnostics.py`

Tools:

- `lsp_diagnosticos(archivo)`
- `lsp_definicion(archivo, linea, columna)`
- `lsp_referencias(archivo, linea, columna)`

Detección:

- Python: `pyright-langserver --stdio` o `pylsp`.
- TypeScript/JavaScript: `typescript-language-server --stdio`.
- Fallback: `verificar`, `py_compile`, Node.

Integración:

- La puerta de calidad recibe diagnósticos reales.
- Si no hay LSP, no se bloquea la tarea.

Configuración:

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

- `explorador`: lectura, búsqueda, símbolos, LSP.
- `revisor`: lectura, diagnósticos y pruebas.
- `investigador`: web y caché, sin sistema.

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
- Máximo de pasos configurable.
- Máximo de dos subagentes en paralelo.
- Resultado estructurado:
  - hallazgos
  - riesgos
  - archivos
  - recomendación
- Resultado truncado antes del historial padre.
- Caché por objetivo + hash de archivos.

Configuración:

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

- Registro falso: búsqueda, ranking, sin resultados, fallback.
- Instalador falso: npm, PyPI, mcpb, remoto.
- Runtime faltante: oferta, confirmación, instalación simulada, reintento.
- Servidor falso: handshake, tools/list, tools/call, error, timeout, cierre.
- Catálogo: instalar, listar, activar, actualizar, desinstalar.
- Pestaña MCP: lista y acciones.

LSP:

- Servidor falso con `Content-Length`.
- Diagnósticos, definición y referencias.
- Fallback sin servidor.

Subagentes:

- Allowlist.
- No escritura.
- No recursión.
- Presupuesto.
- Paralelismo.
- Resultado resumido.

Regresión:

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

- Configuración aislada de MCP en `services/mcp/`.
- Cliente MCP stdio con handshake, listado y ejecución de tools.
- Catálogo de MCP instalados.
- Descubrimiento desde el registro oficial con fallback npm/GitHub.
- Instalador aislado para npm, PyPI, MCPB y remotos.
- Detección/oferta de runtimes faltantes.
- Rutas directas de lenguaje natural para buscar, instalar y listar MCP.
- Tools `mcp_*`, `lsp_*` y `delegar`.
- Pestaña MCP visible con búsqueda, instalación, estado, tools, actualización
  y desinstalación.
- Cliente LSP stdio y diagnósticos/definición/referencias.
- Subagentes API de solo lectura con allowlist, caché y ejecución paralela.
- Pruebas de MCP, LSP, subagentes, parches, pestaña MCP y regresión.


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

- `MCPRemoteClient` para streamable-http/SSE básico.
- Headers y sesión remota.
- Secretos MCP con DPAPI de Windows.
- Descifrado de variables al arrancar servidores.
- Fallback a texto plano si DPAPI no está disponible.


### Estado adicional

- Instalador MCP transaccional con backup y rollback.
- Lockfile básico por servidor.
- LSP aislado para Python/TypeScript con `lsp_instalar`.
- Auto-delegación de subagente explorador en repos grandes.
- Registro de usage real de API en el gestor de contexto.
- Autocorrector: `rid` vuelve a resolver a `leer`; `abrir_archivo`
  conserva el alias histórico de lectura.


## Iteracion final: OAuth, MCP real, LSP, tokens y UI

Estado: en ejecucion.

1. OAuth/SSE MCP con PKCE, refresh, DPAPI y reconexion.
2. Instalacion real end-to-end de un MCP Godot desde la Store.
3. LSP con autoinstalacion y diagnostico tras edicion.
4. Calibracion automatica de tokens con usage real.
5. UI MCP con logs, secretos, tools y progreso.
6. Cierre de los 3 tests fallidos y suite completa.
7. Push final de la rama, sin PR.


## Cierre de la iteración

Completado y verificado:

- OAuth PKCE + refresh + DPAPI.
- SSE remoto con reconexión básica.
- Instalación real de `better-godot-mcp` v1.24.4.
- 17 tools MCP reales registradas y invocables.
- Instalador transaccional con rollback.
- Autoinstalación LSP y herramientas hover/code actions/format.
- Calibración de tokens con usage real.
- UI MCP con catálogo, logs, variables, progreso, actualizar y desinstalar.
- Auto-delegación de subagentes y progreso en panel.
- Suite completa: 1033 tests, 1024 OK, 0 fallos, 9 omitidos live.
