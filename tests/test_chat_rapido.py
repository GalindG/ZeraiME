from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from services import chat_internet as web, chat_rapido as chat


class ChatRapido(unittest.TestCase):
    @patch.object(chat, "_clima", (0, ""))
    def test_datos_directos(self):
        clima = Mock(return_value="Nublado, 16.0 °C")
        lugar = Mock(return_value={"ciudad": "Colima", "region": "Colima", "pais": "México"})
        def pedir(texto):
            return chat.datos(texto, clima, lugar, datetime(2026, 1, 1, 12, 41))
        self.assertEqual(pedir("¿Qué hora es?"), "12:41 PM")
        clima.assert_not_called()
        lugar.assert_not_called()
        self.assertEqual(pedir("Dime hora y clima"), "12:41 PM a 16 °C")
        self.assertEqual(pedir("¿Qué temperatura hace?"), "16 °C")
        clima.assert_called_once()
        self.assertEqual(pedir("¿Dónde estoy?"), "Colima, México")
        self.assertIsNone(pedir("¿Qué hora me dijiste antes?"))
        self.assertIsNone(pedir("¿Qué hora es en Tokio?"))

    def test_gesto_y_prosa(self):
        self.assertEqual(chat.gesto("¡Buenos días!"), "saludar")
        self.assertIsNone(chat.gesto("12:41 PM"))
        self.assertEqual(chat.conversacion("*Saluda* Bien. ¿Y tú?", "¿Cómo estás? En una frase"), "Bien.")
        self.assertEqual(chat.conversacion("f(x) * 2", "Explica esta función"), "f(x) * 2")

    def test_transiciones(self):
        self.assertEqual(chat.ruta("Crea una calculadora en Rust"), "constructor")
        self.assertEqual(chat.ruta("Añádele un diseño bonito", "constructor", True), "constructor")
        self.assertEqual(chat.ruta("Crea un Excel", "constructor", True), "chat")
        self.assertEqual(chat.ruta("¿Cómo funciona Python?", "", True), "simple")
        self.assertEqual(chat.ruta("Abre Notepad", "constructor", True), "chat")

    def test_memoria(self):
        with TemporaryDirectory() as tmp, patch.object(web, "archivo", return_value=Path(tmp)/"web.json"), \
                patch("services.web_search.obtener_contexto_factual", return_value="Texto https://example.org/") as buscar:
            modelo = Mock(return_value="A. B. C.")
            self.assertIsNone(web.responder("¿Cómo estás hoy?", {}, modelo))
            self.assertEqual(web.responder("Busca en internet qué es la fotosíntesis. Resúmelo en dos frases.",
                                           {}, modelo), "A. B.")
            self.assertIn("Búsqueda en internet guardada", web.responder("¿Qué es la fotosíntesis?", {}, modelo))
            buscar.assert_called_once_with("qué es la fotosíntesis")
            modelo.assert_called_once()
            self.assertIsNone(web.recordar(web.archivo(None), "¿Qué es la fotosíntesis hoy?"))
            self.assertIsNone(web.recordar(web.archivo(None), "¿Qué es la fotosíntesis artificial?"))
