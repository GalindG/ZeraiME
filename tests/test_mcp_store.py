import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services.mcp import config, store


class StoreTests(TestCase):
    def test_catalogo_categoriza_y_busca(self):
        respuesta = type("R", (), {
            "status_code": 200,
            "json": lambda self: {"servers": [
                {"server": {"name": "io.github.x/godot-mcp", "title": "Godot MCP",
                            "description": "Controla el editor Godot",
                            "version": "1.0",
                            "packages": [{"registryType": "npm",
                                          "identifier": "godot-mcp",
                                          "version": "1.0"}]}},
                {"server": {"name": "io.github.x/pdf-mcp", "title": "PDF MCP",
                            "description": "Lee documentos y OCR",
                            "version": "2.0",
                            "remotes": [{"type": "streamable-http",
                                         "url": "https://x/mcp"}]}},
            ]},
        })()
        with tempfile.TemporaryDirectory() as td:
            store._ULTIMO["actualizando"] = False
            with patch.object(config, "raiz", return_value=Path(td)), \
                    patch.object(store.requests, "get", return_value=respuesta):
                datos = store.actualizar(forzar=True)
                self.assertEqual(len(datos["servidores"]), 2)
                self.assertEqual(store.buscar("godot")[0]["categoria"], "juegos")
                self.assertEqual(store.buscar("pdf")[0]["categoria"], "documentos")
                self.assertIn("2 servidores", store.resumen())

    def test_sin_red_usa_cache(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(config, "raiz", return_value=Path(td)):
                store._guardar({"actualizado": 1, "servidores": [
                    {"id": "x", "titulo": "X", "categoria": "otros"}]})
                self.assertEqual(store.buscar("X")[0]["id"], "x")
