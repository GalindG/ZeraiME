import json
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services.lsp import manager

FAKE_LSP = r'''
import json, sys

def read_msg():
    headers = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        k, v = line.decode().split(":", 1)
        headers[k.lower()] = v.strip()
    n = int(headers.get("content-length", "0"))
    return json.loads(sys.stdin.buffer.read(n).decode())

def send(obj):
    data = json.dumps(obj).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(data)}\r\n\r\n".encode() + data)
    sys.stdout.buffer.flush()

while True:
    msg = read_msg()
    if msg is None:
        break
    method = msg.get("method")
    rid = msg.get("id")
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": rid, "result": {"capabilities": {}}})
    elif method == "textDocument/didOpen":
        uri = (msg.get("params") or {}).get("textDocument", {}).get("uri")
        send({"jsonrpc": "2.0", "method": "textDocument/publishDiagnostics",
              "params": {"uri": uri, "diagnostics": [{
                  "range": {"start": {"line": 1, "character": 2}},
                  "severity": 1, "message": "error de prueba"}]}})
    elif method == "shutdown":
        send({"jsonrpc": "2.0", "id": rid, "result": None})
    elif method == "exit":
        break
'''


class LSPTests(TestCase):
    def test_diagnosticos_reales_con_servidor_falso(self):
        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "fake_lsp.py"
            script.write_text(FAKE_LSP, encoding="utf-8")
            archivo = Path(td) / "demo.py"
            archivo.write_text("valor = 1\n", encoding="utf-8")
            with patch.object(manager, "_config",
                              return_value={"enabled": True, "timeout": 5}), \
                    patch.object(manager, "_servidor",
                                 return_value=(sys.executable,
                                               ["-u", str(script)], "python")):
                resultado = manager.diagnosticar(archivo)
            self.assertTrue(resultado["ok"], resultado)
            self.assertIn("error de prueba", resultado["texto"])
            self.assertIn("ERROR 2:3", resultado["texto"])

    def test_sin_servidor_lsp_usa_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            archivo = Path(td) / "demo.xyz"
            archivo.write_text("x", encoding="utf-8")
            with patch.object(manager, "_config", return_value={"enabled": True}), \
                    patch.object(manager, "_servidor", return_value=None):
                resultado = manager.diagnosticar(archivo)
            self.assertFalse(resultado["ok"])
            self.assertIn("No hay servidor LSP", resultado["error"])
