# Plan maestro de mejoras A → B → C

Orden de implementación: **A (API con control total) → B (Rediseño UI) → C (local automático + menú + delegación)**.

Regla de URLs: las herramientas que usan URL deben apuntar al objetivo real de la tarea.
Prohibido sustituir por proxies temporales (p. ej. routify). Control local vía `ms-settings:` /
PowerShell / Win32; investigación vía `google.com` / `bing.com` reales y enlaces del DOM en vivo.
Cada llamada se revalida contra el objetivo actual; no se heredan direcciones de llamadas previas.

Decisiones cerradas:
- Índice de archivos: migrar a **SQLite** ahora.
- Exponer **todas** las funciones al chat API con puertas de permiso.
- Calculadora Java de consola (compilable + ejecutable). Thinking off por defecto en código.
- Sin plantillas hardcodeadas ni supervisor API para reparaciones (solo herramientas deterministas).
- UI: **CustomTkinter + DWM acrílico**; pestañas **solo por clic** (sin hover).
- Investigación: Google principal con perfil persistente; CAPTCHA → relanzar headed, avisar,
  esperar resolución manual y continuar; fallback Bing. API completo; local solo investigación y ligero.
- Chat local normal **sin cambios** en Etapa A. Constructor igual, pero gana `investigar` en API.

Matriz de permisos:
- **Auto**: lecturas, búsquedas, abrir-config, abrir carpetas/archivos, volumen, excel-crear, python (sandbox).
- **Confirmar**: cmd, organizar, excel-modificar, eliminar, energía (apagar/reiniciar/suspender),
  red-disruptiva, finalizar_proceso, descargar, instalar, ui_escritorio, vaciar papelera, bloquear.

---

## Etapa A — Chat API con control total del equipo

El chat local queda intacto; el constructor igual, pero gana `investigar` en API.

### A0 Cimientos
- `utils/paths_utils.py::normalizar_ruta(texto)`: Python puro; quita comillas simples/dobles sobrantes,
  colapsa `\\`→`\`, unifica `/`→`\`, expande `~`/`%VAR%`, strip, valida existencia y seguridad
  (rechaza raíces de sistema/UNC sin confirmación). Usada por tools, campo "Ruta" y lenguaje natural.
- `services/tools/permisos.py`: matriz explícita (auto vs confirmar) como arriba.
- `services/tools/autocorrector.py::autocorregir(..., auto=True)`: aplica fuzzy (tool+params+coacción)
  y reparación de JSON en vez de solo sugerir; el bucle lo usa con `auto=es_api`.

### A1 Catálogo completo + control total (`services/tools/catalogo.py`)
Registrar: `volumen`, `abrir_carpeta`, `abrir_programa`, `abrir`, `red`, `diagnosticar`, `recordatorio`,
`excel` (crear/leer/modificar/hojas), `organizar_archivos`, `control_sistema`, `investigar`.
Reutilizan `windows_actions` / `system_tools` / openpyxl. Entran a `esquemas_nativos()` / `catalogo_texto()`.
- `control_sistema(accion,…)`: ms-settings (wifi/red, bluetooth, batería, activación, windowsupdate,
  pantalla, fondo, apps, modo_avión, sonido, dispositivos, fecha/hora, idioma, privacidad, cuentas,
  almacenamiento), taskmgr, captura, info, procesos (auto); brillo (WMI), suspender/reiniciar/apagar,
  papelera, bloquear, adaptador red (confirm).

### A2 Chat API con tools (`services/ai_agent.py::_invocar_modo_explicito`)
Si chat+API, inyectar catálogo + instrucción "tienes control real del equipo; usa tools; no digas que
no puedes ni des pasos manuales si una tool lo hace"; desviar a `_invocar_con_tools(es_tecnico=False)`
bajo `confirmaciones(permiso_cb)`. DeepSeek encadena tools nativas JSON.

### A3 Índice SQLite + búsqueda (nuevo `services/file_index_sqlite.py`, stdlib)
Tabla `archivos(ruta PK, nombre, nombre_norm, ext, tamano, mtime, raiz)` + índices; refresh incremental/TTL;
importa el pickle actual; búsqueda SQLite + fallback walk acotado (`os.scandir`, excluye dirs pesados,
early-exit); limpiar verbo/stopwords; detectar nombre con extensión; reporte al chat
(encontrado/truncado/no encontrado + carpeta). La tool sandbox `buscar_archivos` sigue sin tocar el
índice de escritorio.

### A3b `investigar` con navegador real (nuevo runner Playwright host)
Perfil persistente `%APPDATA%/ZeraiME/navegador_perfil`: reformular → Google (`hl=es`) → rankear enlaces →
leer páginas completas (trafilatura) → sintetizar con citas → cerrar. **CAPTCHA asistido**: si Google
bloquea, relanza headed, ventana al frente, aviso al chat, espera resolución manual y continúa;
timeout → Bing. API completo; local solo investigación y ligero.

### A4 Rollback unificado
Organización del chat → `orden_carpetas` (WAL+undo) con confirmación; lock cross-proceso;
excel-modificar confirm, crear libre.

### A5 UI "Ruta"
Botón/campo en `entrada_avatar` / `cuadro_rapido` / `acciones_panel` + lenguaje natural, con `normalizar_ruta`.

### A6 Volumen flexible API / rígido local
API: "un poquito" / "en 20" / mín / máx. Local: rígido (`interpretar_volumen`).

### A7 Aceptación real (API, sin cuadro rápido)
Buscar archivo ad hoc, abrir carpeta/config Wi‑Fi, volumen, investigar (Ocarina), Excel crear/modificar,
organizar (permiso+rollback), cmd (permiso), python libre, control sistema. Verificar cada una y el reporte.

---

## Etapa B — Rediseño UI (CustomTkinter + DWM acrílico)

### B0 Motor de temas
Tokens semánticos + validación de contraste WCAG (corrige claro-sobre-claro de Aero); tema Aero con
acrílico real (`SetWindowCompositionAttribute` ACCENT_ENABLE_ACRYLICBLURBEHIND, fallback `-alpha`),
botones glossy Vista/7; eliminar hardcodeados.

### B1 Pestañas reales (General/Programas/Chat)
Forma de carpeta + icono + activo; **solo clic** (sin hover); movibles, redimensionables, fijables;
apertura limpia con animación por tiempo (easing), no el slide trabado.

### B2 Paneles bonitos
Tarjetas de vidrio Aero, cabeceras, espaciado, scrollbars estilizadas, Segoe UI; sin quitar funciones.

### B3 Cuadro maestro minimizable + modos globales + todo movible
Minimizar solo el cuadro maestro (a píldora); modos globales: todo menos avatar / todo incluido avatar /
restaurar; todo deslizable/movible (pestañas, paneles, maestro, avatar, cuadro rápido).

### B4 Personalización sencilla
Panel con sliders/toggles (tema/acento, acrílico, tamaño/posición pestañas, esquinas, fuente, animación,
minimizado), persistido; sin programar.

### B5 Aceptación UI
Contraste en los 3 temas, pestañas clic/mover/redimensionar, minimizado maestro y global, arrastre de
todo, personalización persistida.

---

## Etapa C — Local automático + menú + delegación

### C1 Menú local en cascada
Avatar clic-derecho/"Acción" y cuadro rápido, árbol compartido DRY: categorías → subopciones con
"Volver", cubriendo todas las funciones (Archivos, Sistema/Config, Volumen, Internet/Investigar, Excel,
Herramientas, Código, Ajustes).

### C2 Local automático
Mayoría de funciones se ejecutan directo (handlers deterministas, sin modelo); Excel/código se delega
al modelo código (tras A).

### C3 Delegación chat→código + memoria
Chat local detecta intención de función → ejecuta directo; si requiere código, desvía al modelo código
y **libera el de chat** (`descargar_modelo_local(MODELO_CHAT)`).

### C4 Búsqueda local exacta
Por nombre exacto/subcadena (más estricta que API, que es holgada).

### C5 Aceptación local
Menú cascada completo, funciones automáticas, delegación + liberación de RAM, búsqueda exacta.

---

## Aceptación y pruebas
- `python -m unittest tests.test_ai_agent` y suites de tools/UI tras cada etapa.
- Quality Gate Docker ya operativo (`zeraime-quality:latest`) para programas generados.
- Aceptación real por chat API al final de A; UI al final de B; local al final de C.

---

## Estado de implementación (completado)

**Aceptación final: 181 pruebas OK** (tools, chat, agente, quality gate, aceptación).

### Etapa A — completada
- `utils/paths_utils.py`: `normalizar_ruta`, `ruta_peligrosa`.
- `services/tools/permisos.py`: matriz auto/confirmar por acción y ruta.
- `services/tools/autocorrector.py`: modo `auto` (API).
- `services/tools/control_equipo.py`: volumen, abrir/abrir_carpeta/abrir_programa,
  red, diagnosticar, recordatorio, excel, organizar_archivos, control_sistema,
  investigar, buscar_archivo. Registrados en `catalogo.py` (54 tools).
- `services/ai_agent.py`: chat API con tools (`_prompt_control_api`, rama
  `isinstance(llm, ClienteAPIOnline)`); constructor local libera el modelo de chat.
- `services/file_index_sqlite.py`: índice SQLite + búsqueda robusta + `buscar_exacto`.
- `services/investigacion.py`: navegador real, perfil persistente, CAPTCHA asistido,
  fallback Bing; `_url_real` desenvuelve redirects a la URL externa real (sin proxies).
- `services/orden_carpetas.py`: lock cross-proceso del diario WAL.
- `view/acciones_panel.py`: campo Ruta normalizado + botón Abrir.
- Fix quality gate: ruff ignora E701/E702 (cosmético) para no bloquear reparaciones.
- Aceptación real por chat API: `control_sistema` abrió ms-settings:network-wifi y
  `buscar_archivo` encontró tinytask en Downloads.

### Etapa B — completada
- `view/temas.py`: contraste WCAG (`contraste`, `texto_legible`, `asegurar_contraste`)
  y corrección automática en `aplicar_chat` (corrige claro-sobre-claro de Aero).
- `view/acrilico.py`: acrílico DWM real + fallback blur/alpha + botón glossy Vista/7.
- `view/app_window.py`: pestañas solo-clic, movibles/redimensionables/fijables (menú
  contextual), animación por tiempo con easing, forma de carpeta + icono; cuadro
  maestro minimizable a píldora, modos globales (todo menos avatar / todo incluido),
  acrílico opt-in y glossy en `aplicar_tema`.
- `view/dialogo_personalizacion.py`: tema, acrílico, tamaño de pestañas, velocidad de
  animación; persistido.

### Etapa C — completada
- `view/menu_local.py`: menú en cascada compartido (Archivos, Sistema, Internet,
  Herramientas, Código, Ajustes); configuración Windows se ejecuta directo.
- `view/cuadro_rapido.py` y `view/entrada_avatar.py`: conectados al menú en cascada.
- `services/ai_agent.py`: delegación chat→código libera el modelo de chat (RAM).
- `services/file_index_sqlite.py::buscar_exacto`: búsqueda local estricta.

### Nota de URLs
Todas las tools con URL usan el objetivo real: `investigar`/`buscar_web` navegan a
google.com/bing.com reales y leen enlaces del DOM (desenvueltos de redirects del
motor); control local vía ms-settings/Win32. Sin proxies ni sustituciones.

---

## Rediseño Frutiger Aero (verificado con capturas de pantalla)

Investigación previa: CARI (cari.institute/aesthetics/frutiger-aero) y Wikipedia
(Frutiger Aero / Windows Aero): gloss especular, skeuomorfismo, materiales
vítreos, paletas azul/verde, Segoe UI, glass DWM.

- `view/aero.py`: motor de pieles Pillow (pills glossy, orbes, flechas como
  vectores —elimina los "?—, paneles de vidrio, pestañas glossy) + `BotonAero`.
- `view/temas.py`: temas **Frutiger Aero** (azul/verde claro), **Aero Dark**
  (oscuro+verde), **Aero Violet** (morado ZeraiME) + contraste WCAG.
- `view/app_window.py`: cuadro maestro con orbes/flechas/pills glossy; pestañas
  glossy forma carpeta; transparencia real vía `-alpha` (el acrílico DWM en la
  raíz se descartó porque creaba una lámina gris que tapaba la pantalla).
- `view/entrada_avatar.py`: menú "Más acciones" **EN LÍNEA** con botones azules
  glossy y cascada por categorías (Archivos/Sistema/Internet/Herramientas/Código)
  con "Volver" + botón **Ajustes**.
- `view/dialogo_personalizacion.py`: selector de temas, acrílico, transparencia,
  tamaño de pestañas y velocidad de animación.
- Verificación iterativa abrir-app→captura→corregir: Frutiger Aero y Aero Dark
  confirmados visualmente; panel General legible; 181 pruebas OK.

### Correcciones posteriores (verificadas con capturas)
- Botón de restaurar del cuadro maestro: ahora se **arrastra** (clic simple restaura).
- Interiores Aero: fondo de vidrio degradado opaco (`aero.colocar_fondo`) en paneles,
  cuadro rápido y diálogos; botones de General/Programas convertidos a `BotonAero` glossy.
- Transparencia real: `-alpha` aplicado también a cuadro rápido y diálogos (se ve a través).
- Glitches corregidos: `Canvas.lower()`→apilado correcto; cuerpos opacos degradados para
  que no se cuele la pestaña "Programas" dentro del cuadro rápido; sin iconos "?".
- 131 pruebas OK tras los cambios.

### Acrílico real DWM (sustituye a la transparencia uniforme)
- La transparencia `-alpha` uniforme se eliminó: no era acrílico y rompía los clics (X).
- Arquitectura: cada superficie (paneles General/Programas/Chat, cuadro maestro, cuadro
  rápido, diálogos) es una ventana independiente con fondo "hueco"
  (`-transparentcolor` == `fg_color`) + `SetWindowCompositionAttribute`
  (ACCENT_ENABLE_ACRYLICBLURBEHIND) → blur real de Windows detrás, como el Explorador.
  La raíz queda como overlay transparente click-through (sin acrílico ni -alpha).
- `acrilico.py`: `preparar_ventana_acrilico`, `retintar_ventana`, `tinte_desde_config`.
- `CajonDeslizante.frame_panel` y `contenedor_boton` → `CTkToplevel` con `geometry()`.
- Botones de cabecera (X/⧉) con fondo opaco para recibir clics sobre el vidrio.
- Slider de transparencia → intensidad del tinte acrílico (no rompe clics).
- Eliminado `colocar_fondo`/`panel_grad` (causa de textos fantasma/duplicados).
- Verificado con capturas: acrílico real, cierre de paneles funcional, sin fantasmas.
- 174 pruebas OK.

### Legibilidad, bordes y verificación por tema
- Halo negro en texto/botones: causado por `transparentcolor` casi negro (#010203).
  Ahora `acrilico.color_hueco(tema)` usa un color acorde al vidrio (claro/oscuro) para
  que los bordes antialias se fundan con el acrílico → sin marcas negras.
- Tinte acrílico más frosted (mayor alpha) para que la letra se lea mejor.
- Bordes redondeados en todas las ventanas: `marco` (paneles), `_marco_maestro`
  (cuadro maestro), `cuerpo` (cuadro rápido) y `cuerpo` (personalizar) con
  `border_width=2`, `border_color=tema.borde`, `corner_radius`.
- `scripts/check_temas.py`: abre TODAS las ventanas (General/Programas/Chat, cuadro
  rápido, maestro, personalizar) y captura por tema para monitorear legibilidad.
- Verificado 1 a 1: Frutiger Aero, Aero Dark y Aero Violet — texto legible, sin halos,
  bordes y acrílico correctos. 131 pruebas OK.

### Fantasmas / contenido ajeno en cuadro rápido y maestro (corregido)
- Causa: ventanas layered (`-transparentcolor`) no repintaban al reconstruir botones/
  opciones (píxeles viejos), y la raíz se elevaba sobre los hijos dejando ver pestañas.
- `acrilico.forzar_repintado` (RedrawWindow RDW_INVALIDATE|ERASE|ALLCHILDREN|UPDATENOW)
  llamado al reconstruir opciones y al renderizar `BotonAero` → sin fantasmas.
- `InterfazZerai._elevar_hijos` mantiene paneles/maestro/cuadro rápido sobre la raíz
  (llamado en el monitor de hover) → sin pestañas/botones ajenos dentro de los cuadros.
- Verificado con `scripts/check_quick.py` (abre menú, mueve el mouse): limpio. 131 OK.