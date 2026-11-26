from unittest import TestCase
from unittest.mock import patch

from services.mcp import assistant


class MCPAssistantTests(TestCase):
    def test_detecta_instalacion_y_lista(self):
        self.assertEqual(assistant.detectar("Descarga un MCP de Godot"),
                         "buscar")
        self.assertEqual(assistant.detectar("Muéstrame los MCP instalados"),
                         "listar")
        self.assertEqual(assistant.detectar("Hola Zerai"), "")

    def test_lista_instalados(self):
        with patch("services.mcp.catalog.formatear_lista",
                   return_value="MCP instalados: Godot"):
            res = assistant.procesar("Muéstrame los MCP instalados")
        self.assertTrue(res["manejado"])
        self.assertIn("Godot", res["texto"])

    def test_consultar_termino_ignora_instruccion_extra(self):
        self.assertEqual(
            assistant._consultar_termino(
                "Busca un MCP de proteus y dime para que versión de proteus es"),
            "proteus")
        self.assertEqual(assistant._consultar_termino(
            "Descarga un MCP de Godot"), "Godot")
        self.assertEqual(assistant._consultar_termino(
            "Busca un MCP de Labcenter Proteus"), "Labcenter Proteus")

    def test_buscar_muestra_candidatos_y_pide_confirmacion(self):
        candidato = {"id": "godot", "titulo": "Godot", "version": "1",
                     "fuente": "registry", "install_kind": "npm",
                     "descripcion": "MCP", "repositorio": "https://x"}
        with patch.object(assistant.discovery, "buscar",
                          return_value=[candidato]), \
                patch.object(assistant.config, "guardar_pendiente"):
            res = assistant.buscar("Descarga un MCP de Godot")
        self.assertTrue(res["manejado"])
        self.assertIn("¿Cuál instalo?", res["texto"])
