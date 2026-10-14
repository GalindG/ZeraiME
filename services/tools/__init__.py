"""Sistema de tools de ZeraiME (estilo opencode), agnóstico al motor.

El catálogo es idéntico para el modelo local (protocolo de texto) y la API
(mismo protocolo hoy; el esquema formal queda listo para function-calling
nativo en el futuro). No toca Tkinter: solo lógica y strings.
"""

from services.tools.registro import (
    Tool, registrar, obtener, todos, catalogo_texto, esquemas_nativos,
    CANONICO_POR_ALIAS,
)

__all__ = [
    "Tool", "registrar", "obtener", "todos", "catalogo_texto",
    "esquemas_nativos", "CANONICO_POR_ALIAS",
]
