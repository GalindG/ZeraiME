"""Envío real de imágenes al modelo API (contenido multimodal)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.messages import HumanMessage, SystemMessage
from PIL import Image

from services import ai_agent
from services import image_vision as iv
from services.api_client import ClienteAPIOnline, convertir_mensajes
from services.context_budget import estimar_tokens, preparar_contexto


class ImagenMultimodalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.imagen = Path(self.tmp.name) / "foto.png"
        Image.new("RGB", (80, 60), "blue").save(self.imagen)

    def tearDown(self):
        self.tmp.cleanup()

    def test_contenido_multimodal_lleva_data_url(self):
        partes = iv.contenido_multimodal("Mira esto", [str(self.imagen)])
        self.assertEqual(partes[0], {"type": "text", "text": "Mira esto"})
        self.assertEqual(partes[1]["type"], "image_url")
        self.assertTrue(
            partes[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))

    def test_solo_se_adjunta_si_el_perfil_api_tiene_vision(self):
        with patch("model.provider_config.perfil_vision_api",
                   return_value={"vision": True}):
            contenido = ai_agent._contenido_con_imagenes(
                "Mira esto", [str(self.imagen)], "chat")
        self.assertIsInstance(contenido, list)
        with patch("model.provider_config.perfil_vision_api",
                   return_value=None):
            contenido = ai_agent._contenido_con_imagenes(
                "Mira esto", [str(self.imagen)], "chat")
        self.assertEqual(contenido, "Mira esto")

    def test_el_cuerpo_api_conserva_la_imagen(self):
        partes = iv.contenido_multimodal("Mira esto", [str(self.imagen)])
        cliente = ClienteAPIOnline("clave", "https://api.deepseek.com",
                                   "deepseek-flash")
        cuerpo = cliente._cuerpo([HumanMessage(content=partes)])
        self.assertIsInstance(cuerpo["messages"][0]["content"], list)
        self.assertEqual(cuerpo["messages"][0]["content"][1]["type"],
                         "image_url")

    def test_el_presupuesto_no_cuenta_el_base64(self):
        partes = [{"type": "text", "text": "Mira esto"},
                  {"type": "image_url",
                   "image_url": {"url": "data:image/jpeg;base64," + "A" * 500000}}]
        self.assertLess(estimar_tokens({"role": "user", "content": partes}), 2000)
        preparado = preparar_contexto(
            convertir_mensajes([SystemMessage(content="sistema"),
                                HumanMessage(content=partes)]),
            4096, 400)
        self.assertIsInstance(preparado[-1]["content"], list)


if __name__ == "__main__":
    unittest.main()
