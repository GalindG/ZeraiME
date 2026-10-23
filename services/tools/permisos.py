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


def shell_requiere_confirmacion(comando: str) -> bool:
    cmd = (comando or "").strip().lower()
    if not cmd:
        return True
    return not any(cmd.startswith(p) for p in ALLOWLIST_SHELL)
