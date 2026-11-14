"""Cliente LSP mínimo con framing Content-Length."""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time


class LSPError(RuntimeError):
    pass


class LSPClient:
    def __init__(self, command, args=None, *, cwd=None, timeout=20):
        self.command = command
        self.args = list(args or [])
        self.cwd = cwd
        self.timeout = max(1, int(timeout or 20))
        self.proc = None
        self._next_id = 0
        self._lock = threading.RLock()
        self._respuestas = queue.Queue()
        self._notificaciones = queue.Queue()
        self._hilo = None

    def start(self):
        if self.proc is not None and self.proc.poll() is None:
            return self
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            self.proc = subprocess.Popen(
                [self.command, *self.args],
                cwd=self.cwd or None,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise LSPError(f"No se pudo iniciar LSP: {exc}") from exc
        self._hilo = threading.Thread(target=self._leer, daemon=True,
                                      name="zeraime-lsp")
        self._hilo.start()
        return self

    def _leer(self):
        while self.proc and self.proc.poll() is None:
            try:
                cabecera = b""
                while not cabecera.endswith(b"\r\n\r\n"):
                    byte = self.proc.stdout.read(1)
                    if not byte:
                        return
                    cabecera += byte
                longitud = 0
                for linea in cabecera.decode("ascii", "ignore").splitlines():
                    if linea.lower().startswith("content-length:"):
                        longitud = int(linea.split(":", 1)[1].strip())
                cuerpo = self.proc.stdout.read(longitud)
                if not cuerpo:
                    return
                datos = json.loads(cuerpo.decode("utf-8", "replace"))
                if "id" in datos and datos["id"] is not None:
                    self._respuestas.put(datos)
                elif datos.get("method"):
                    self._notificaciones.put(datos)
            except Exception:
                return

    def _enviar(self, payload):
        if not self.proc or self.proc.poll() is not None:
            raise LSPError("El servidor LSP no está en ejecución")
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        with self._lock:
            self.proc.stdin.write(
                f"Content-Length: {len(data)}\r\n\r\n".encode("ascii") + data)
            self.proc.stdin.flush()

    def request(self, method, params=None, timeout=None):
        self.start()
        with self._lock:
            self._next_id += 1
            rid = self._next_id
        self._enviar({"jsonrpc": "2.0", "id": rid, "method": method,
                      "params": params or {}})
        limite = time.monotonic() + (timeout or self.timeout)
        while time.monotonic() < limite:
            try:
                datos = self._respuestas.get(timeout=min(0.2, limite - time.monotonic()))
            except queue.Empty:
                continue
            if datos.get("id") == rid:
                if "error" in datos:
                    raise LSPError(str((datos.get("error") or {}).get("message") or datos["error"]))
                return datos.get("result")
        raise LSPError(f"Timeout LSP esperando {method}")

    def notify(self, method, params=None):
        self._enviar({"jsonrpc": "2.0", "method": method,
                      "params": params or {}})

    def initialize(self, root):
        result = self.request("initialize", {
            "processId": os.getpid(),
            "rootUri": root,
            "capabilities": {"textDocument": {
                "publishDiagnostics": {"relatedInformation": True}}},
            "workspaceFolders": [{"uri": root, "name": "workspace"}],
        })
        self.notify("initialized", {})
        return result

    def did_open(self, uri, texto, lenguaje):
        self.notify("textDocument/didOpen", {
            "textDocument": {"uri": uri, "languageId": lenguaje,
                             "version": 1, "text": texto},
        })

    def esperar_diagnosticos(self, uri, timeout=None):
        limite = time.monotonic() + (timeout or self.timeout)
        while time.monotonic() < limite:
            try:
                datos = self._notificaciones.get(timeout=min(0.2, limite - time.monotonic()))
            except queue.Empty:
                continue
            if (datos.get("method") == "textDocument/publishDiagnostics"
                    and (datos.get("params") or {}).get("uri") == uri):
                return (datos.get("params") or {}).get("diagnostics") or []
        return []

    def close(self):
        proc = self.proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    self.request("shutdown", {}, timeout=2)
                    self.notify("exit", {})
                except Exception:
                    pass
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
        finally:
            self.proc = None
            for flujo in (proc.stdin, proc.stdout):
                try:
                    flujo.close()
                except Exception:
                    pass
        if self._hilo:
            self._hilo.join(timeout=1)
