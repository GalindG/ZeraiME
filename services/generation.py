"""Resultado común; sigue siendo str para conservar los consumidores existentes."""
from __future__ import annotations

import json
import re
from contextvars import ContextVar

# Por ejecución, sin cambiar el proveedor ni las demás conversaciones.
formato_herramientas = ContextVar("formato_herramientas", default="normal")


class ArgumentosInvalidos(ValueError):
    """Conserva el fragmento para reintentar, sin imprimir los datos del usuario."""
    def __init__(self, nombre, datos, error):
        self.nombre = nombre if isinstance(nombre, str) and re.fullmatch(r"[\w.-]{1,64}", nombre) else "?"
        self.datos = datos
        self.pos = error.pos
        super().__init__(f"Argumentos JSON inválidos en {self.nombre} (posición {error.pos} de {len(datos)}, {error.msg})")

    def evidencia(self):
        # Solo como datos de conversación. Nunca se extraen acciones de este mensaje.
        inicio = max(0, self.pos - 350)
        return json.dumps({"herramienta": self.nombre, "inicio": inicio,
                           "fragmento": self.datos[inicio:self.pos + 350]}, ensure_ascii=False)


class ResultadoGeneracion(str):
    def __new__(cls, content="", *, finish_reason=None, usage=None,
                tool_calls=None, reasoning_content="", estado=None, error="",
                annotations=None, server_tool_calls=None):
        obj = super().__new__(cls, content or "")
        obj.finish_reason = finish_reason
        obj.usage = dict(usage or {})
        obj.tool_calls = list(tool_calls or [])
        obj.annotations = annotations if isinstance(annotations, list) else []
        obj.server_tool_calls = server_tool_calls if isinstance(server_tool_calls, list) else []
        obj.reasoning_content = reasoning_content or ""
        interruptions = {'length': 'truncado', 'aborted': 'desconectado',
            'insufficient_system_resource': 'desconectado', 'content_filter': 'rechazado'}
        obj.estado = estado or interruptions.get(finish_reason, 'completo')
        obj.error = error or (f'El proveedor interrumpió la generación: {finish_reason}'
                             if finish_reason in interruptions and finish_reason != 'length' else '')
        return obj

    @property
    def content(self):
        return str(self)

    @property
    def incompleto(self):
        return self.estado in {"truncado", "desconectado", "cancelado", "invalido", "vacio", "rechazado"}

    def llamadas(self):
        """Solo argumentos completos y válidos pueden llegar a un handler."""
        if self.incompleto:
            return []
        llamadas = []
        ids = set()
        for call in self.tool_calls:
            function = call.get("function") or {}
            args = function.get("arguments", "{}")
            try:
                args = json.loads(args) if isinstance(args, str) else args
            except json.JSONDecodeError as exc:
                raise ArgumentosInvalidos(function.get("name"), args, exc) from exc
            if not isinstance(args, dict) or not function.get("name") or not call.get("id"):
                raise ValueError("Llamada nativa sin nombre, identificador o argumentos válidos")
            if not isinstance(call["id"],str) or call["id"] in ids:
                raise ValueError("Identificador de herramienta inválido o duplicado")
            ids.add(call["id"])
            llamadas.append({"nombre": function["name"], "params": args, "id": call["id"]})
        return llamadas


def normalizar_resultado(value):
    if isinstance(value, ResultadoGeneracion):
        return value
    metadata = getattr(value, "response_metadata", {}) or {}
    return ResultadoGeneracion(
        getattr(value, "content", value if isinstance(value, str) else ""),
        finish_reason=metadata.get("done_reason") or metadata.get("finish_reason"),
        usage=getattr(value, "usage_metadata", {}) or {},
    )
