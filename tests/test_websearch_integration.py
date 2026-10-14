"""Tests de aceptación de la búsqueda (usan red: opt-in).

Ejecutar con:
    set ZERAI_LIVE_TESTS=1
    .venv\\Scripts\\python.exe -m unittest tests.test_websearch_integration -v
"""

import os
import time
from unittest import TestCase, skipUnless
from unittest.mock import patch

from .helpers import importar

LIVE = os.environ.get("ZERAI_LIVE_TESTS", "0") == "1"
motivo = "requiere red; activa ZERAI_LIVE_TESTS=1"


@skipUnless(LIVE, motivo)
class AceptacionBusquedaLiveTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = importar("services.web_search", cls)

    def test_01_mundial_2022_menciona_argentina(self):
        contexto = self.web.obtener_contexto_factual("quien gano el mundial 2022")
        self.assertIn("argentina", contexto.lower())

    def test_02_dolar_usa_conversion_no_busqueda(self):
        with patch.object(self.web, "verificar_conexion",
                          side_effect=AssertionError("no debe buscar")):
            resultado = self.web.intentar_conversion("a cuanto esta el dolar hoy")
        # La conversión de moneda consulta open.er-api (no búsqueda web); si no
        # hay red puede devolver "", pero nunca debe pasar por la búsqueda web.
        self.assertIsInstance(resultado, str)

    def test_03_receta_pozole_estructurada(self):
        receta = self.web.obtener_receta_estructurada("receta de pozole rojo")
        if receta:
            self.assertTrue(receta.get("ingredientes"))
            self.assertTrue(receta.get("pasos"))

    def test_04_efecto_invernadero_coherente(self):
        contexto = self.web.obtener_contexto_factual("que es el efecto invernadero")
        self.assertTrue(contexto)
        self.assertIn("invernadero", contexto.lower())

    def test_05_noticias_torreon(self):
        contexto = self.web.obtener_contexto_factual("ultimas noticias de torreon")
        self.assertIsInstance(contexto, str)

    def test_06_funciona_con_searxng_apagado(self):
        with patch("services.search_launcher.searxng_responde", return_value=False), \
             patch("services.search_launcher.asegurar_searxng_fondo"):
            contexto = self.web.obtener_contexto_factual("capital de francia")
        self.assertIsInstance(contexto, str)

    def test_07_tiempo_modo_rapido(self):
        t0 = time.time()
        self.web.obtener_contexto_factual("cuantos habitantes tiene monterrey")
        print(f"[ACEPTACION] tiempo modo rápido: {time.time() - t0:.1f}s")

    def test_08_sin_evidencia_no_inventa(self):
        contexto = self.web.obtener_contexto_factual("zxqwvbn asdfghjkl qwerty")
        print(f"[ACEPTACION] sin evidencia -> {contexto!r}")
        self.assertEqual(contexto, "")
