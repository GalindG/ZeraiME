from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class AIAgentPureTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.ai_agent", cls)

    def test_quitar_etiqueta_voz(self):
        casos = [
            (
                "Hola mundo *(Estás hablando con Galin)*",
                "Hola mundo",
            ),
            (
                "Hola mundo *(Quien te habla NO es Galin)*",
                "Hola mundo",
            ),
            (
                "Hola mundo",
                "Hola mundo",
            ),
        ]

        for mensaje, esperado in casos:
            with self.subTest(mensaje=mensaje):
                resultado = self.mod._quitar_etiqueta_voz(mensaje)
                self.assertEqual(resultado, esperado)

    def test_quitar_saludo_vocativo(self):
        self.assertEqual(
            self.mod._quitar_saludo_vocativo(
                "Hola Zerai, ¿qué haces?",
                "Zerai",
            ),
            "¿qué haces?",
        )

        self.assertEqual(
            self.mod._quitar_saludo_vocativo(
                "Zerai, hola",
                "Zerai",
            ),
            "hola",
        )

    def test_consulta_ubicacion(self):
        self.assertTrue(
            self.mod._es_consulta_ubicacion(
                "¿Dónde estoy?"
            )
        )

        self.assertFalse(
            self.mod._es_consulta_ubicacion(
                "¿Qué es Python?"
            )
        )

    def test_detectar_apertura_directa(self):
        programas = {
            "chrome": "C:/Chrome/chrome.exe",
            "discord": "C:/Discord.exe",
        }

        self.assertEqual(
            self.mod._detectar_apertura_directa(
                "abre chrome",
                programas,
            ),
            "chrome",
        )

        self.assertIsNone(
            self.mod._detectar_apertura_directa(
                "qué es chrome",
                programas,
            )
        )

    def test_pregunta_factual(self):
        self.assertTrue(
            self.mod._es_pregunta_factual(
                "¿Cuál es la capital de Francia?"
            )
        )

        self.assertFalse(
            self.mod._es_pregunta_factual(
                "¿Qué opinas de esto?"
            )
        )

    def test_consulta_bateria(self):
        self.assertTrue(
            self.mod._es_consulta_bateria(
                "¿Cuánta batería tengo?"
            )
        )

        self.assertFalse(
            self.mod._es_consulta_bateria(
                "abre la configuración de batería"
            )
        )

    def test_consulta_clima(self):
        self.assertTrue(
            self.mod._es_consulta_clima(
                "¿Qué clima hace?"
            )
        )

        self.assertFalse(
            self.mod._es_consulta_clima(
                "¿Qué es Python?"
            )
        )

    def test_indicio_de_codigo(self):
        self.assertTrue(
            self.mod._contiene_indicio_de_codigo(
                "```python\nprint('hola')\n```"
            )
        )

        self.assertFalse(
            self.mod._contiene_indicio_de_codigo(
                "hola, ¿cómo estás?"
            )
        )

    def test_mensaje_tecnico(self):
        self.assertTrue(
            self.mod._es_mensaje_tecnico(
                "Tengo un error en Python"
            )
        )

        self.assertFalse(
            self.mod._es_mensaje_tecnico(
                "Cuéntame un chiste"
            )
        )

    def test_comando_os(self):
        self.assertTrue(
            self.mod._es_comando_os(
                "abre el administrador de tareas"
            )
        )

        self.assertFalse(
            self.mod._es_comando_os(
                "explícame qué hace Windows"
            )
        )

    def test_texto_contiene_palabra_no_hace_substring(self):
        self.assertFalse(
            self.mod._texto_contiene_palabra(
                "chromium",
                ("chrome",),
            )
        )

        self.assertTrue(
            self.mod._texto_contiene_palabra(
                "abre Chrome",
                ("chrome",),
            )
        )

    def test_respuestas_similares(self):
        self.assertTrue(
            self.mod._respuestas_son_similares(
                "Hola mundo.",
                "Hola mundo.",
            )
        )

        self.assertFalse(
            self.mod._respuestas_son_similares(
                "",
                "Hola mundo.",
            )
        )

    def test_peticion_receta(self):
        self.assertTrue(
            self.mod._es_peticion_de_receta(
                "Dame una receta de brownies"
            )
        )

        self.assertFalse(
            self.mod._es_peticion_de_receta(
                "¿Qué es un brownie?"
            )
        )

    def test_construir_query_receta(self):
        resultado = self.mod._construir_query_receta(
            "dame una receta de brownies"
        )

        self.assertIn(
            "brownies",
            resultado.lower(),
        )

        self.assertIn(
            "receta",
            resultado.lower(),
        )

    def test_quiere_respuesta_larga(self):
        self.assertTrue(
            self.mod._quiere_respuesta_larga(
                "dame una receta de brownies"
            )
        )

    def test_forzar_brevedad_limita_oraciones(self):
        resultado = self.mod._forzar_brevedad(
            "Una. Dos. Tres.",
            maximo_oraciones=2,
        )

        self.assertEqual(
            resultado,
            "Una. Dos.",
        )

    def test_limpiar_respuesta_chat_quita_basura(self):
        with patch.object(
                self.mod,
                "cargar_configuracion",
                return_value={
                    "mensaje_exito": "Listo, completado."
                },
        ):
            resultado = self.mod._limpiar_respuesta_chat(
                "Zerai: [Neutral] Listo, completado. Hola.",
                "Zerai",
                "Usuario",
                "Neutral",
                mensaje_usuario="hola",
            )

        self.assertNotIn(
            "Listo, completado",
            resultado,
        )

        self.assertNotIn(
            "Zerai:",
            resultado,
        )