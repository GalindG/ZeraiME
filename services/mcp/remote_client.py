"""Cliente MCP remoto para streamable-http/SSE simple."""
from __future__ import annotations

import json
import threading
import time

import requests


class MCPRemoteError(RuntimeError):
    pass


class MCPRemoteClient:
    tipo = "remote"

    def __init__(self, url, *, headers=None, timeout=30, transport="streamable-http",
                 token_provider=None):
        self.url = str(url or "").strip()
        self.headers = {"Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream",
                        **(headers or {})}
        self.timeout = max(1, int(timeout or 30))
        self.transport = transport
        self.token_provider = token_provider
        self.session_id = ""
        self._next_id = 0
        self._lock = threading.RLock()
        self._logs = []
        self.proc = None

    def start(self):
        if not self.url:
            raise MCPRemoteError("El MCP remoto no tiene URL.")
        return self

    def _post(self, payload, *, reintento=True):
        if not self.url:
            raise MCPRemoteError("El MCP remoto no tiene URL.")
        headers = dict(self.headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.token_provider:
            try:
                token = self.token_provider(False)
                if token:
                    headers["Authorization"] = "Bearer " + token
            except Exception:
                pass
        try:
            resp = requests.post(self.url, headers=headers, json=payload,
                                 timeout=self.timeout, stream=True)
        except requests.RequestException as exc:
            raise MCPRemoteError(f"No se pudo conectar al MCP remoto: {exc}") from exc
        if resp.status_code == 401 and reintento and self.token_provider:
            try:
                token = self.token_provider(True)
                if token:
                    headers["Authorization"] = "Bearer " + token
                    resp.close()
                    return self._post(payload, reintento=False)
            except Exception:
                pass
        sid = resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid
        if resp.status_code >= 400:
            raise MCPRemoteError(f"HTTP {resp.status_code}: {resp.text[:500]}")
        tipo = (resp.headers.get("Content-Type") or "").lower()
        try:
            if "text/event-stream" in tipo:
                for linea in resp.iter_lines(decode_unicode=True):
                    if not linea:
                        continue
                    linea = (linea.decode("utf-8") if isinstance(linea, bytes)
                             else linea)
                    if not linea.startswith("data:"):
                        continue
                    dato = linea[5:].strip()
                    if dato in ("", "[DONE]"):
                        continue
                    try:
                        objeto = json.loads(dato)
                    except ValueError:
                        continue
                    if isinstance(objeto, dict) and (
                            objeto.get("id") is not None or "result" in objeto
                            or "error" in objeto):
                        return objeto
                return {}
            texto = resp.text
            try:
                return json.loads(texto) if texto else {}
            except ValueError as exc:
                raise MCPRemoteError("Respuesta remota no es JSON válido") from exc
        finally:
            resp.close()

    def request(self, method, params=None, *, timeout=None):
        with self._lock:
            self._next_id += 1
            rid = self._next_id
        respuesta = self._post({
            "jsonrpc": "2.0", "id": rid, "method": method,
            "params": dict(params or {}),
        })
        if isinstance(respuesta, dict) and respuesta.get("error"):
            error = respuesta["error"]
            raise MCPRemoteError(str(error.get("message") if isinstance(error, dict)
                                     else error))
        result = respuesta.get("result") if isinstance(respuesta, dict) else None
        return result

    def notify(self, method, params=None):
        self._post({"jsonrpc": "2.0", "method": method,
                    "params": dict(params or {})})

    def initialize(self):
        result = self.request("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "ZeraiME", "version": "1.0"},
        })
        try:
            self.notify("notifications/initialized")
        except Exception:
            pass
        return result

    def list_tools(self):
        from services.mcp.client import MCPTool
        resultado = self.request("tools/list", {})
        tools = []
        for item in (resultado or {}).get("tools", []):
            if isinstance(item, dict) and item.get("name"):
                tools.append(MCPTool(
                    name=str(item["name"]),
                    description=str(item.get("description") or ""),
                    input_schema=item.get("inputSchema") or {},
                    annotations=item.get("annotations") or {},
                ))
        return tools

    def call_tool(self, nombre, argumentos=None):
        resultado = self.request("tools/call", {
            "name": nombre, "arguments": dict(argumentos or {}),
        })
        partes = []
        for item in (resultado or {}).get("content", []):
            if isinstance(item, dict):
                if item.get("type") == "text":
                    partes.append(str(item.get("text") or ""))
                else:
                    partes.append(f"[{item.get('type')} MCP omitido del historial]")
            else:
                partes.append(str(item))
        if resultado and resultado.get("isError"):
            return "ERROR MCP: " + ("\n".join(partes) or "error sin detalle")
        return "\n".join(p for p in partes if p).strip() or "(sin contenido)"

    def close(self):
        self.session_id = ""

    def logs(self):
        return list(self._logs)
