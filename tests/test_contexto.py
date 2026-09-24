from unittest import TestCase

from .helpers import importar


class ContextoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.context_injector", cls)

    def test_identidad_en_con_quien_hablas(self):
        resultado = self.mod.inyectar_identidad_oculta("con quién estás hablando")
        self.assertIn("*(Estas hablando con", resultado)

    def test_identidad_en_me_llamo(self):
        resultado = self.mod.inyectar_identidad_oculta("me llamo galin g")
        self.assertIn("*(Estas hablando con", resultado)

    def test_sin_etiqueta_en_factual(self):
        resultado = self.mod.inyectar_identidad_oculta("¿quién es el presidente de Francia?")
        self.assertNotIn("*(Estas hablando con", resultado)

    def test_sin_etiqueta_en_saludo(self):
        resultado = self.mod.inyectar_identidad_oculta("hola")
        self.assertNotIn("*(Estas hablando con", resultado)

    def test_no_duplica_etiqueta(self):
        con_etiqueta = "hola *(Estás hablando con GalindG)*"
        self.assertEqual(
            self.mod.inyectar_identidad_oculta(con_etiqueta), con_etiqueta)

    def test_preguntas_sin_signo_reciben_etiqueta(self):
        for caso in ("cómo estás", "por qué me dijiste eso", "qué haces"):
            with self.subTest(caso=caso):
                self.assertIn(
                    "*(Estas hablando con",
                    self.mod.inyectar_identidad_oculta(caso))

    def test_comandos_sin_etiqueta(self):
        for caso in ("gracias", "qué hora es", "dime el clima",
                     "cuéntame un chiste", "abre youtube"):
            with self.subTest(caso=caso):
                self.assertNotIn(
                    "*(Estas hablando con",
                    self.mod.inyectar_identidad_oculta(caso))
