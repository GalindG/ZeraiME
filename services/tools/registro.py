"""Registro de tools: definición, esquema formal y catálogo para el prompt.

Cada tool declara sus parámetros con metadatos para poder exportar un
JSON-schema (listo para function-calling nativo de OpenAI/DeepSeek) sin
reescribir el handler. El protocolo de texto (services/tools/protocolo.py)
se apoya en este mismo registro.
"""

from dataclasses import dataclass, field
import json
import functools
import threading

from services.run_context import comprobar, OperacionCancelada
from services.tools.result import ResultadoHerramienta


@dataclass
class Tool:
    nombre: str
    descripcion: str
    handler: object                       # callable(params: dict) -> str
    params: dict = field(default_factory=dict)
    aliases: tuple = ()
    riesgo: str = "auto"                  # "auto" | "confirmar"
    umbral: float = 0.62                  # umbral fuzzy propio (desempate)

    def ejecutar(self, params):
        """Un punto de validación para llamadas textuales y nativas."""
        try:
            comprobar()
            unknown = set(params) - set(self.params)
            if any(not key.startswith("_") for key in unknown):
                return ResultadoHerramienta(False, "ERROR: parámetros desconocidos: " + ", ".join(sorted(unknown)), "invalido")
            for name, meta in self.params.items():
                value = params.get(name)
                if meta.get('requerido') and (value is None or value == ''):
                    return ResultadoHerramienta(False, f'ERROR: falta {name}', 'invalido')
                if value is None:
                    continue
                tipo = meta.get('tipo', 'string')
                valid = ((isinstance(value, str) or name in ('acciones', 'entorno', 'items')) if tipo == 'string'
                         else isinstance(value, bool) if tipo == 'boolean'
                         else isinstance(value, (tuple, list)) and len(value) == 2 if tipo == 'range'
                         else isinstance(value, (int, float)))
                if not valid:
                    return ResultadoHerramienta(False, f'ERROR: tipo inválido para {name}', 'invalido')
            from services.session_checkpoint import antes_tool, despues_tool
            antes_tool(self.nombre, params)
            try:
                result = ResultadoHerramienta.de_legacy(self.handler(params))
            except OperacionCancelada:
                result = ResultadoHerramienta(False, 'CANCELADO: ejecución detenida', 'cancelado')
            except Exception as exc:
                result = ResultadoHerramienta(False, f'ERROR: {type(exc).__name__}: {exc}', 'error')
            despues_tool(result)
            return result
        except OperacionCancelada:
            return ResultadoHerramienta(False, 'CANCELADO: ejecución detenida', 'cancelado')
        except Exception as exc:
            return ResultadoHerramienta(False, f'ERROR: {type(exc).__name__}: {exc}', 'error')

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
            if nombre == 'acciones':
                props[nombre].update(type=['string', 'array', 'object'], items={'type': 'object'})
            elif nombre == 'items':
                props[nombre].update(type=['string', 'array'], items={'type': 'string'})
            elif nombre == 'entorno':
                props[nombre]['type'] = ['string', 'object']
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


_catalog_lock = threading.RLock()


def catalogo_atomico(function):
    @functools.wraps(function)
    def wrapped(*args, **kwargs):
        with _catalog_lock:
            before, aliases = dict(_REGISTRO), dict(CANONICO_POR_ALIAS)
            try:
                return function(*args, **kwargs)
            except Exception:
                _REGISTRO.clear(); _REGISTRO.update(before)
                CANONICO_POR_ALIAS.clear(); CANONICO_POR_ALIAS.update(aliases)
                raise
    return wrapped
