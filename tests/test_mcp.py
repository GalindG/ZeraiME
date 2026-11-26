import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services.mcp import config, discovery
from services.mcp.client import MCPClient

FAKE_SERVER = r'''
import json, sys
for line in sys.stdin:
    try:
        req = json.loads(line)
    except Exception:
        continue
    method = req.get("method")
    rid = req.get("id")
    if method == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {},
                  "serverInfo": {"name": "fake", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{"name": "echo", "description": "Echo",
                             "inputSchema": {"type": "object", "properties": {
                                 "texto": {"type": "string"}}}}]}
    elif method == "tools/call":
        result = {"content": [{"type": "text",
                               "text": "eco:" + str((req.get("params") or {}).get("arguments", {}).get("texto", ""))}]}
    elif method == "shutdown":
        result = {}
    elif rid is None:
        continue
    else:
        continue
    if rid is not None:
        print(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}), flush=True)
'''


class RegistryTests(TestCase):
    def test_candidato_npm_del_registro(self):
        servidor = {
            "name": "io.github.demo/Godot MCP", "title": "Godot MCP",
            "description": "Controla Godot", "version": "1.2.3",
            "repository": {"url": "https://github.com/demo/godot"},
            "packages": [{"registryType": "npm", "identifier": "godot-mcp",
                          "version": "1.2.3", "transport": {"type": "stdio"}}],
        }
        candidato = discovery._candidato_desde_registro(servidor)
        self.assertEqual(candidato["install_kind"], "npm")
        self.assertEqual(candidato["runtime"], "node")
        self.assertEqual(candidato["identifier"], "godot-mcp")
        self.assertTrue(candidato["oficial"])

    def test_busqueda_no_se_detiene_antes_de_github(self):
        ruido = [{"id": f"ruido-{i}", "titulo": f"ruido-{i}",
                  "server_name": f"ruido-{i}", "descripcion": "MCP genérico",
                  "fuente": "npmjs.com", "install_kind": "npm",
                  "repositorio": "", "version": "1", "oficial": False}
                 for i in range(8)]
        real = {"id": "proteus-mcp", "titulo": "proteus-mcp",
                "server_name": "Fretzzz/proteus-mcp",
                "descripcion": "MCP server for Labcenter Proteus 8",
                "fuente": "github.com", "install_kind": "manual",
                "repositorio": "https://github.com/Fretzzz/proteus-mcp",
                "version": "?", "oficial": False}
        with patch.object(discovery, "_buscar_registro", return_value=ruido), \
                patch.object(discovery, "_buscar_npm", return_value=ruido), \
                patch.object(discovery, "_buscar_github", return_value=[real]):
            resultados = discovery.buscar("proteus", 3)
        self.assertEqual(resultados[0]["server_name"], "Fretzzz/proteus-mcp")

    def test_busqueda_usa_registro_y_no_inventa(self):
        respuesta = type("R", (), {
            "status_code": 200,
            "json": lambda self: {"servers": [{"server": {
                "name": "io.github.demo/godot", "title": "Godot",
                "description": "MCP de Godot", "version": "1.0",
                "packages": [{"registryType": "npm", "identifier": "godot-mcp",
                              "version": "1.0"}]}}]},
        })()
        with patch.object(discovery.requests, "get", return_value=respuesta):
            resultados = discovery.buscar("godot")
        self.assertEqual(len(resultados), 1)
        self.assertEqual(resultados[0]["titulo"], "Godot")


class CategoriasMCPTests(TestCase):
    def test_objetivo_menciona_servidor_instalado_activa_mcp(self):
        from services.tools import categorias
        with patch("services.mcp.catalog.listar",
                   return_value=[{"titulo": "Proteus MCP",
                                 "server_name": "proteus-mcp"}]):
            cats = categorias.categorias_para_objetivo(
                "Crea un circuito en Proteus")
        self.assertIn("mcp", cats)


class ClientTests(TestCase):
    def test_handshake_lista_y_llamada(self):
        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "fake_mcp.py"
            script.write_text(FAKE_SERVER, encoding="utf-8")
            cliente = MCPClient(sys.executable, ["-u", str(script)], timeout=5)
            try:
                cliente.initialize()
                tools = cliente.list_tools()
                self.assertEqual([t.name for t in tools], ["echo"])
                self.assertEqual(cliente.call_tool("echo", {"texto": "hola"}),
                                 "eco:hola")
            finally:
                cliente.close()

    def test_api_solo_para_mcp(self):
        with patch("services.mcp.config.api_activa", return_value=False):
            from services.mcp import manager
            with self.assertRaises(Exception):
                manager._api_ok()


class CatalogTests(TestCase):
    def test_guardar_listar_y_eliminar(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(config, "raiz", return_value=Path(td)):
                from services.mcp import catalog
                catalog.guardar({"id": "godot", "titulo": "Godot",
                                 "version": "1", "enabled": True})
                self.assertEqual(catalog.listar()[0]["id"], "godot")
                self.assertIn("Godot", catalog.formatear_lista())
                catalog.eliminar("godot")
                self.assertEqual(catalog.listar(), [])

    def test_instalador_remote_aislado(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(config, "raiz", return_value=Path(td)):
                from services.mcp import catalog, installer
                res = installer.instalar({
                    "id": "demo-remote", "titulo": "Demo remoto",
                    "version": "1.0", "fuente": "registry",
                    "install_kind": "remote", "runtime": "",
                    "remote": {"type": "streamable-http", "url": "https://x/mcp"},
                }, confirmar=lambda _d: True)
                self.assertTrue(res["ok"], res)
                self.assertEqual(catalog.listar()[0]["tipo"], "remote")


class RemoteClientTests(TestCase):
    def test_handshake_remoto_http(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                req = json.loads(self.rfile.read(n) or b"{}")
                method = req.get("method")
                rid = req.get("id")
                if method == "tools/list":
                    result = {"tools": [{"name": "echo", "description": "Echo"}]}
                elif method == "tools/call":
                    result = {"content": [{"type": "text", "text": "remoto"}]}
                elif method == "initialize":
                    result = {"protocolVersion": "2025-06-18", "capabilities": {}}
                else:
                    result = {}
                body = json.dumps({"jsonrpc": "2.0", "id": rid,
                                   "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *a):
                pass
        server = HTTPServer(("127.0.0.1", 0), Handler)
        hilo = threading.Thread(target=server.serve_forever, daemon=True)
        hilo.start()
        try:
            from services.mcp.remote_client import MCPRemoteClient
            cliente = MCPRemoteClient(f"http://127.0.0.1:{server.server_port}/mcp")
            cliente.initialize()
            self.assertEqual([t.name for t in cliente.list_tools()], ["echo"])
            self.assertEqual(cliente.call_tool("echo"), "remoto")
        finally:
            server.shutdown()
            server.server_close()
