"""Registro de tools: definición, esquema formal y catálogo para el prompt.

Cada tool declara sus parámetros con metadatos para poder exportar un
JSON-schema (listo para function-calling nativo de OpenAI/DeepSeek) sin
reescribir el handler. El protocolo de texto (services/tools/protocolo.py)
se apoya en este mismo registro.
"""

from dataclasses import dataclass, field
import json
import re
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
    requiere_uno: tuple = ()              # al menos uno de estos parámetros

    def ejecutar(self, params):
        """Un punto de validación para llamadas textuales y nativas."""
        try:
            comprobar()
            unknown = set(params) - set(self.params)
            if any(not key.startswith("_") for key in unknown):
                return ResultadoHerramienta(False, "ERROR: parámetros desconocidos: " + ", ".join(sorted(unknown)), "invalido")
            if self.requiere_uno and not any(params.get(name) for name in self.requiere_uno):
                return ResultadoHerramienta(False, 'ERROR: falta uno de: ' + ', '.join(self.requiere_uno), 'invalido')
            for name, meta in self.params.items():
                value = params.get(name)
                if meta.get('requerido') and (value is None or (value == '' and not meta.get('permitir_vacio'))):
                    return ResultadoHerramienta(False, f'ERROR: falta {name}', 'invalido')
                if value is None:
                    continue
                tipo = meta.get('tipo', 'string')
                if tipo == "range" and isinstance(value, str):
                    match = re.fullmatch(r"\s*(\d{1,9})\s*-\s*(\d{1,9})\s*", value)
                    if not match:
                        return ResultadoHerramienta(False, f"ERROR: tipo inválido para {name}. Usa inicio-fin numérico, sin expresiones regulares. Lee el archivo actualizado.", "invalido")
                    value = tuple(map(int,match.groups()))
                    params = {**params, name:value}
                valid = ((isinstance(value, str) or name in ('acciones', 'entorno', 'items')) if tipo == 'string'
                         else isinstance(value, bool) if tipo == 'boolean'
                         else isinstance(value, (tuple, list)) and len(value) == 2
                         and all(type(n) is int for n in value) and 1 <= value[0] <= value[1] if tipo == 'range'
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
            if meta.get("enum"):
                props[nombre]["enum"] = list(meta["enum"])
            if tipo == "range":
                props[nombre]["pattern"] = r"^\d+\s*-\s*\d+$"
            if meta.get("requerido"):
                requeridos.append(nombre)
        parametros = {"type": "object", "properties": props, "required": requeridos}
        if self.requiere_uno:
            parametros['anyOf'] = [{'required': [name]} for name in self.requiere_uno]
        return {
            "type": "function",
            "function": {
                "name": self.nombre,
                "description": self.descripcion,
                "parameters": parametros,
            },
        }


_REGISTRO: dict[str, Tool] = {}
CANONICO_POR_ALIAS: dict[str, str] = {}


def quitar(nombre: str) -> None:
    """Desregistra una tool dinámica (MCP) sin tocar las estáticas."""
    _REGISTRO.pop(str(nombre), None)
    for alias, canon in list(CANONICO_POR_ALIAS.items()):
        if canon == nombre or alias == nombre:
            CANONICO_POR_ALIAS.pop(alias, None)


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


def _filtrar(categorias=None):
    if categorias is None:
        return list(_REGISTRO.values())
    from services.tools.categorias import nombres_para
    permitidos = nombres_para(categorias)
    mcp = "mcp" in {str(c).lower() for c in (categorias or ())}
    return [t for t in _REGISTRO.values()
            if t.nombre in permitidos or (mcp and t.nombre.startswith("mcp__"))]


def catalogo_texto(categorias=None, *, solo=None, excluidas=()) -> str:
    """Una línea por tool para el prompt (compacto)."""
    lineas = []
    for t in _filtrar(categorias):
        if t.nombre in excluidas or (solo is not None and t.nombre not in solo):
            continue
        params = ", ".join((t.params or {}).keys())
        descripcion = str(t.descripcion or "").split("\n", 1)[0][:120]
        lineas.append(f"- {t.nombre}({params}): {descripcion}")
    return "\n".join(lineas)


def esquemas_nativos(categorias=None) -> list:
    return [t.esquema_json() for t in _filtrar(categorias)]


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
