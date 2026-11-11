"""Permisos de tools: qué se ejecuta solo y qué pide confirmación.

La UI es quien muestra el diálogo; aquí solo se decide el tier. Las escrituras
(crear/editar/agregar/mover/mkdir) están enjauladas en el sandbox del
workspace por utils.workspace.resolver_seguro → se auto-aprueban: si pidieran
confirmación, el timeout del diálogo las denegaba y el modelo "no podía"
crear archivos. Solo eliminar (destructivo) sigue pidiendo permiso.
"""

from services.tools import registro

# Por defecto: lecturas, utilidades y escrituras sandboxeadas → auto.
AUTO = {
    "leer", "listar", "buscar", "localizar", "simbolos", "símbolos",
    "buscar_archivos", "buscar_web", "leer_web", "buscar_imagenes",
    "memoria_leer",
    "memoria_guardar", "tarea_listar", "tarea_crear", "hora", "clima",
    "plan", "plan_marcar", "plan_leer", "verificar", "ejecutar_python",
    "notas_guardar", "notas_leer",
    "crear", "editar", "agregar", "mover", "renombrar", "mkdir",
    # Nuevas tools de ejecución/entorno/UI. El riesgo real de 'ejecutar' y
    # 'probar' se decide por comando en ``requiere_confirmacion``.
    "ejecutar", "probar", "entorno", "procesos_agente", "ui_web",
}

# Únicas tools que SIEMPRE piden confirmación (destructivas).
CONFIRMAR = {"eliminar"}

# Comandos shell que no requieren confirmación (solo lectura/inocuos).
ALLOWLIST_SHELL = (
    "dir", "type ", "git status", "git diff", "git log", "git branch",
    "python --version", "python3 --version", "where ", "echo ",
    "cd ", "pwd", "tree",
)


def tool_requiere_confirmacion(nombre: str) -> bool:
    if nombre in CONFIRMAR:
        return True
    tool = registro.obtener(nombre)
    if tool is not None:
        return getattr(tool, "riesgo", "auto") == "confirmar"
    return nombre not in AUTO


def requiere_confirmacion(nombre: str, params: dict | None = None) -> bool:
    """Riesgo real de una llamada concreta (no solo del nombre de la tool).

    ``ejecutar`` y ``probar`` pueden ser seguros (build/test/run) o riesgosos
    (instalar, red, borrar). El comando decide; el resto usa el tier estático.
    """
    params = params or {}
    from services.confirmaciones import politica_activa
    if politica_activa() and nombre in ("capturar_pantalla", "ejecutar_python"):
        return True
    if nombre in ("ejecutar", "probar"):
        if politica_activa():
            # El ejecutor pedirá permiso por la orden exacta, incluso para
            # las pruebas detectadas y los comandos internos de verificación.
            return False
        comando = (params.get("comando") or params.get("cmd")
                   or params.get("command") or params.get("ejecutar") or "")
        if not str(comando).strip():
            return False
        try:
            from services.tools.ejecutar import comando_requiere_confirmacion
            return comando_requiere_confirmacion(
                str(comando), params.get("cwd") or params.get("ruta"))
        except Exception:
            return True
    if nombre in ("instalar", "ui_escritorio"):
        return True
    return tool_requiere_confirmacion(nombre)


def shell_requiere_confirmacion(comando: str) -> bool:
    cmd = (comando or "").strip().lower()
    if not cmd:
        return True
    try:
        from services.tools.ejecutar import comando_requiere_confirmacion
        return comando_requiere_confirmacion(comando)
    except Exception:
        return True
