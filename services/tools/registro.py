"""Registro de tools: definición, esquema formal y catálogo para el prompt.

Cada tool declara sus parámetros con metadatos para poder exportar un
JSON-schema (listo para function-calling nativo de OpenAI/DeepSeek) sin
reescribir el handler. El protocolo de texto (services/tools/protocolo.py)
se apoya en este mismo registro.
"""

from dataclasses import dataclass, field


@dataclass
class Tool:
    nombre: str
    descripcion: str
    handler: object                       # callable(params: dict) -> str
    params: dict = field(default_factory=dict)
    aliases: tuple = ()
    riesgo: str = "auto"                  # "auto" | "confirmar"
    umbral: float = 0.62                  # umbral fuzzy propio (desempate)

    def esquema_json(self) -> dict:
        """JSON-schema formal (formato OpenAI tools.function)."""
        props = {}
        requeridos = []
        for nombre, meta in (self.params or {}).items():
            tipo = meta.get("tipo", "string")
            props[nombre] = {
                "type": "string" if tipo == "range" else tipo,
                "description": meta.get("descripcion", ""),
            }
            if tipo == "range":
                props[nombre]["pattern"] = r"^\d+\s*-\s*\d+$"
            if meta.get("requerido"):
                requeridos.append(nombre)
        return {
            "type": "function",
            "function": {
                "name": self.nombre,
                "description": self.descripcion,
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": requeridos,
                },
            },
        }


_REGISTRO: dict[str, Tool] = {}
CANONICO_POR_ALIAS: dict[str, str] = {}


def registrar(tool: Tool) -> Tool:
    if tool.nombre in _REGISTRO:
        raise ValueError(f"Tool duplicada: {tool.nombre}")
    _REGISTRO[tool.nombre] = tool
    CANONICO_POR_ALIAS[tool.nombre] = tool.nombre
    for alias in (tool.aliases or ()):
        a = str(alias).strip().lower()
        if a:
            CANONICO_POR_ALIAS[a] = tool.nombre
    return tool


def obtener(nombre: str):
    return _REGISTRO.get(nombre)


def todos() -> list:
    return list(_REGISTRO.values())


def catalogo_texto() -> str:
    """Una línea por tool para el prompt (compacto)."""
    lineas = []
    for t in _REGISTRO.values():
        params = ", ".join((t.params or {}).keys())
        lineas.append(f"- {t.nombre}({params}): {t.descripcion}")
    return "\n".join(lineas)


def esquemas_nativos() -> list:
    return [t.esquema_json() for t in _REGISTRO.values()]
