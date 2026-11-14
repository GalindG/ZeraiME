"""Cliente MCP mínimo sobre JSON-RPC 2.0/stdio."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
from dataclasses import dataclass


class MCPError(RuntimeError):
    pass


@dataclass
class MCPTool:
    name: str
    description: str = ""
    input_schema: dict | None = None
    annotations: dict | None = None


class MCPClient:
    def __init__(self, command, args=None, *, cwd=None, env=None, timeout=30):
        self.command = command
        self.args = list(args or [])
        self.cwd = cwd
        self.env = {**(os.environ.copy()), **(env or {})}
        self.timeout = max(1, int(timeout or 30))
        self.proc = None
        self._eventos = queue.Queue()
        self._lock = threading.RLock()
        self._next_id = 0
        self._stderr = []
        self._lectores = []

    def start(self):
        if self.proc is not None and self.proc.poll() is None:
            return self
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            self.proc = subprocess.Popen(
                [self.command, *self.args],
                cwd=self.cwd or None,
                env=self.env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise MCPError(f"No se pudo iniciar MCP: {exc}") from exc
        self._lectores = [
            threading.Thread(target=self._leer_stdout, daemon=True,
                             name="zeraime-mcp-out"),
            threading.Thread(target=self._leer_stderr, daemon=True,
                             name="zeraime-mcp-err"),
        ]
        for hilo in self._lectores:
            hilo.start()
        return self

    def _leer_stdout(self):
        try:
            for linea in self.proc.stdout:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    self._eventos.put(json.loads(linea))
                except ValueError:
                    self._stderr.append(linea[:1000])
        finally:
            self._eventos.put({"_eof": True})

    def _leer_stderr(self):
        try:
            for linea in self.proc.stderr:
                if linea:
                    self._stderr.append(linea.strip()[:1000])
                    self._stderr = self._stderr[-200:]
        except Exception:
            pass

    def _enviar(self, payload):
        if not self.proc or self.proc.poll() is not None:
            raise MCPError("El servidor MCP no está en ejecución")
        with self._lock:
            try:
                self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
                self.proc.stdin.flush()
            except (OSError, ValueError) as exc:
                raise MCPError(f"No se pudo escribir al MCP: {exc}") from exc

    def request(self, method, params=None, *, timeout=None):
        self.start()
        with self._lock:
            self._next_id += 1
            request_id = self._next_id
        self._enviar({
            "jsonrpc": "2.0", "id": request_id, "method": method,
            "params": dict(params or {}),
        })
        limite = time.monotonic() + (timeout or self.timeout)
        while time.monotonic() < limite:
            try:
                evento = self._eventos.get(timeout=min(0.25, max(0.01, limite - time.monotonic())))
            except queue.Empty:
                continue
            if evento.get("_eof"):
                raise MCPError("El servidor MCP cerró la conexión")
            if evento.get("id") != request_id:
                continue
            if "error" in evento:
                error = evento.get("error") or {}
                raise MCPError(f"{error.get('message') or error}")
            return evento.get("result")
        raise MCPError(f"Timeout esperando {method}")

    def notify(self, method, params=None):
        self._enviar({"jsonrpc": "2.0", "method": method,
                      "params": dict(params or {})})

    def initialize(self):
        resultado = self.request("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "ZeraiME", "version": "1.0"},
        })
        self.notify("notifications/initialized")
        return resultado

    def list_tools(self):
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
            if not isinstance(item, dict):
                partes.append(str(item))
            elif item.get("type") == "text":
                partes.append(str(item.get("text") or ""))
            elif item.get("type") in ("image", "audio"):
                partes.append(f"[{item.get('type')} MCP omitido del historial]")
            else:
                partes.append(str(item))
        if resultado and resultado.get("isError"):
            return "ERROR MCP: " + ("\n".join(partes) or "error sin detalle")
        return "\n".join(p for p in partes if p).strip() or "(sin contenido)"

    def close(self):
        proc = self.proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    self._enviar({"jsonrpc": "2.0", "id": 0, "method": "shutdown"})
                except Exception:
                    pass
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
        finally:
            for flujo in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    flujo.close()
                except Exception:
                    pass
        for hilo in self._lectores:
            hilo.join(timeout=1)

    def logs(self):
        return list(self._stderr)
