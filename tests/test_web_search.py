from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class WebSearchPureTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.web_search", cls)

    def tearDown(self):
        self.mod._cache_contexto.clear()

    def test_termino_invalido(self):
        self.assertFalse(self.mod._termino_parece_valido(""))
        self.assertFalse(self.mod._termino_parece_valido("??"))
        self.assertFalse(self.mod._termino_parece_valido("ab"))

    def test_termino_valido(self):
        self.assertTrue(self.mod._termino_parece_valido("Python"))
        self.assertTrue(self.mod._termino_parece_valido("Torreón"))

    def test_limpieza_de_termino(self):
        resultado = self.mod._limpiar_termino(
            "  Hola Zerai, ¿qué es Python?  "
        )
        self.assertTrue(resultado)
        self.assertNotIn("zerai", resultado.lower())

    def test_detecta_opinion_personal(self):
        self.assertTrue(
            self.mod._parece_opinion_personal("En mi opinión, esto es mejor.")
        )
        self.assertFalse(
            self.mod._parece_opinion_personal("Python es un lenguaje.")
        )

    def test_detecta_spam(self):
        self.assertTrue(
            self.mod._parece_spam_o_anuncio(
                "Atención por WhatsApp 24/7"
            )
        )
        self.assertFalse(
            self.mod._parece_spam_o_anuncio(
                "La ciudad tiene 500000 habitantes."
            )
        )

    def test_detecta_boilerplate(self):
        self.assertTrue(
            self.mod._es_boilerplate_navegacion(
                "jump to content | main menu | community portal"
            )
        )
        self.assertFalse(
            self.mod._es_boilerplate_navegacion(
                "La información principal está aquí."
            )
        )

    def test_cache_guardar_y_obtener(self):
        self.mod._cache_guardar("prueba", "valor", 60)
        self.assertEqual(
            self.mod._cache_obtener("prueba"),
            "valor",
        )

    def test_cache_expirada(self):
        self.mod._cache_guardar("prueba", "valor", -1)
        self.assertIsNone(self.mod._cache_obtener("prueba"))

    def test_cache_no_crece_sin_limite(self):
        for i in range(self.mod.MAX_ENTRADAS_CACHE + 5):
            self.mod._cache_guardar(f"k{i}", i, 60)
        self.assertLessEqual(
            len(self.mod._cache_contexto),
            self.mod.MAX_ENTRADAS_CACHE,
        )

    def test_conversion_km_a_m(self):
        self.assertEqual(
            self.mod._convertir_unidad(10, "kilometros", "metros"),
            "10 kilometros equivale(n) a 10,000 metros.",
        )

    def test_conversion_masa_a_longitud_no_se_hace(self):
        self.assertEqual(
            self.mod._convertir_unidad(10, "kilogramos", "metros"),
            "",
        )

    def test_intentar_conversion_de_unidad_no_usa_red(self):
        with patch.object(
            self.mod.requests,
            "get",
            side_effect=AssertionError("No debe usar red"),
        ):
            resultado = self.mod.intentar_conversion("10 kilometros a metros")
        self.assertIn("10,000", resultado)
        self.assertIn("metros", resultado)

    def test_intentar_conversion_sin_patron(self):
        self.assertEqual(
            self.mod.intentar_conversion("hola mundo"),
            "",
        )

    def test_parsear_ingredientes(self):
        texto = (
            "Ingredientes\n"
            "2 tazas de harina\n"
            "1 cucharadita de sal\n"
            "\n"
            "1. Mezcla todo."
        )
        resultado = self.mod._parsear_ingredientes(texto)
        self.assertTrue(resultado)
        self.assertTrue(
            any("harina" in x.lower() for x in resultado)
        )

    def test_parsear_pasos(self):
        texto = (
            "1. Mezcla la harina.\n"
            "2. Agrega agua.\n"
            "3. Hornea durante 20 minutos."
        )
        resultado = self.mod._parsear_pasos(texto)
        self.assertEqual(len(resultado), 3)

    def test_receta_estructurada_reconoce_ingredientes_y_pasos(self):
        texto = (
            "Ingredientes\n"
            "2 tazas de harina\n"
            "1 taza de huevo líquido\n"
            "1 cucharadita de sal\n"
            "Pasos\n"
            "1. Mezcla todo.\n"
            "2. Agrega el agua.\n"
            "3. Hornea durante 20 minutos."
        )
        resultado = self.mod._parsear_receta_estructurada(texto)
        self.assertIsInstance(resultado, dict)
        self.assertTrue(resultado.get("ingredientes"))
        self.assertTrue(resultado.get("pasos"))
