"""Resultado común; sigue siendo str para conservar los consumidores existentes."""
from __future__ import annotations

import json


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
        for call in self.tool_calls:
            function = call.get("function") or {}
            args = function.get("arguments", "{}")
            try:
                args = json.loads(args) if isinstance(args, str) else args
            except (ValueError, TypeError) as exc:
                raise ValueError("Argumentos JSON incompletos de herramienta") from exc
            if not isinstance(args, dict) or not function.get("name") or not call.get("id"):
                raise ValueError("Llamada nativa sin nombre, identificador o argumentos válidos")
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
