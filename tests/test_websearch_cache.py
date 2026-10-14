import json
import os
import tempfile
import time
from unittest import TestCase

from .helpers import importar


class CacheTTLTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache = importar("services.websearch.cache", cls)

    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        self._tmp.write("{}")
        self._tmp.close()
        self.ruta = self._tmp.name

    def tearDown(self):
        try:
            os.unlink(self.ruta)
        except OSError:
            pass

    def test_normalizar_clave(self):
        self.assertEqual(
            self.cache.normalizar("  ¿Qué es  la Fotósíntesis? "),
            "que es la fotosintesis",
        )

    def test_coincidencia_exacta(self):
        datos = {"spore": "Spore es un videojuego."}
        self.assertIn("Spore", self.cache.buscar(datos, "spore") or "")

    def test_sin_coincidencia_difusa(self):
        datos = {"precio del dolar": "1 USD = 18 MXN"}
        self.assertIsNone(self.cache.buscar(datos, "precio del euro"))
        self.assertIsNone(self.cache.buscar(datos, "dolar"))

    def test_entrada_legada_sin_ttl_se_acepta(self):
        datos = {"clima torreon": "32°C"}
        self.assertEqual(self.cache.buscar(datos, "clima torreon"), "32°C")

    def test_ttl_expirado_devuelve_none(self):
        datos = {
            "dolar": {
                "valor": "18.2",
                "ts": time.time() - 10,
                "ttl": 1,
            }
        }
        self.assertIsNone(self.cache.buscar(datos, "dolar"))

    def test_ttl_vigente_devuelve_valor(self):
        entrada = self.cache.construir_entrada("18.2", ttl=3600)
        datos = {"dolar": entrada}
        self.assertEqual(self.cache.buscar(datos, "dolar"), "18.2")

    def test_guardar_y_obtener_en_disco(self):
        self.cache.guardar("receta pozole", {"pasos": 3}, intent="receta",
                           ruta=self.ruta)
        with open(self.ruta, encoding="utf-8") as f:
            crudo = json.load(f)
        self.assertIn("receta pozole", crudo)
        self.assertEqual(crudo["receta pozole"]["ttl"],
                         self.cache.ttl_para("receta"))
        self.assertEqual(self.cache.obtener("receta pozole", ruta=self.ruta),
                         {"pasos": 3})

    def test_ttl_por_intent(self):
        self.assertEqual(self.cache.ttl_para("noticia"), 1800)
        self.assertGreater(self.cache.ttl_para("hecho"),
                           self.cache.ttl_para("noticia"))

    def test_limpiar_expirados(self):
        with open(self.ruta, "w", encoding="utf-8") as f:
            json.dump({
                "viejo": {"valor": "x", "ts": time.time() - 100, "ttl": 1},
                "nuevo": {"valor": "y", "ts": time.time(), "ttl": 3600},
            }, f)
        quitadas = self.cache.limpiar_expirados(ruta=self.ruta)
        self.assertEqual(quitadas, 1)
        self.assertEqual(self.cache.obtener("nuevo", ruta=self.ruta), "y")
        self.assertIsNone(self.cache.obtener("viejo", ruta=self.ruta))
