from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class RankTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rank = importar("services.websearch.rank", cls)

    def test_trocear_genera_fragmentos_solapados(self):
        texto = " ".join(f"palabra{i}" for i in range(500))
        frags = self.rank.trocear(texto, palabras=100, solape=20)
        self.assertGreater(len(frags), 1)
        self.assertTrue(all(len(f.split()) <= 100 for f in frags))

    def test_trocear_texto_vacio(self):
        self.assertEqual(self.rank.trocear(""), [])

    def test_rankear_prefiere_fragmento_relevante(self):
        fragmentos = [
            {"texto": "historia de roma y sus emperadores", "url": "https://a"},
            {"texto": "la fotosintesis ocurre en las plantas verdes",
             "url": "https://b"},
        ]
        with patch.object(self.rank, "_embedder", return_value=False):
            top = self.rank.rankear("fotosintesis plantas", fragmentos, k=2)
        self.assertEqual(top[0]["url"], "https://b")
        self.assertIn("score", top[0])

    def test_rankear_sin_fragmentos(self):
        self.assertEqual(self.rank.rankear("x", [], k=3), [])

    def test_rankear_degrada_sin_bm25(self):
        fragmentos = [{"texto": "contenido de prueba", "url": "https://a"}]
        with patch.object(self.rank, "_orden_bm25", return_value=None), \
             patch.object(self.rank, "_embedder", return_value=False):
            top = self.rank.rankear("prueba", fragmentos, k=1)
        self.assertEqual(len(top), 1)
        self.assertEqual(top[0]["url"], "https://a")

    def test_embeddings_solo_sobre_top_20(self):
        fragmentos = [
            {"texto": f"fragmento numero {i} sobre tecnologia", "url": f"u{i}"}
            for i in range(40)
        ]
        capturados = {}

        def fake_orden(consulta, textos):
            capturados["n"] = len(textos)
            return list(range(len(textos)))

        with patch.object(self.rank, "USAR_EMBEDDINGS", True), \
             patch.object(self.rank, "_orden_embeddings", side_effect=fake_orden):
            self.rank.rankear("tecnologia fragmento", fragmentos, k=5)
        self.assertLessEqual(capturados.get("n", 0), 20)
        self.assertGreater(capturados.get("n", 0), 0)

