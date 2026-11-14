from unittest import TestCase

from services.ai_agent import extraer_gestos, quitar_gestos


class GestosTests(TestCase):
    def test_quita_gesto_al_inicio_y_lo_devuelve(self):
        texto, gestos = extraer_gestos("[gesto:saludar] Hola, ¿qué tal?")
        self.assertEqual(texto, "Hola, ¿qué tal?")
        self.assertEqual(gestos, ["saludar"])

    def test_quita_gesto_en_cualquier_posicion(self):
        self.assertEqual(
            quitar_gestos("Hola [gesto:molesta] mundo"),
            "Hola mundo")

    def test_no_toca_texto_normal(self):
        self.assertEqual(quitar_gestos("Hola mundo"), "Hola mundo")
