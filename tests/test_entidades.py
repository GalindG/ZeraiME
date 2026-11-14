"""Pruebas de canonicalización de títulos con Wikipedia."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from services import entidades


class CanonicalizarTests(unittest.TestCase):
    def setUp(self):
        entidades.limpiar_cache()

    def test_busqueda_completa_corrige_frase(self):
        vacia = SimpleNamespace(
            status_code=200,
            json=lambda: ["leyend of zelda ocarina of time", [], [], []],
        )
        buscador = SimpleNamespace(
            status_code=200,
            json=lambda: {"query": {"search": [
                {"title": "The Legend of Zelda: Ocarina of Time"},
                {"title": "The Legend of Zelda"},
            ]}},
        )
        with patch.object(entidades.requests, "get",
                          side_effect=[vacia, buscador]):
            self.assertEqual(
                entidades.canonicalizar_tema("leyend of zelda ocarina of time"),
                "The Legend of Zelda: Ocarina of Time")

    def test_opensearch_corrige_typo(self):
        respuesta = SimpleNamespace(
            status_code=200,
            json=lambda: ["leyend of zeldaa", ["Legend of Zelda"], [], []],
        )
        with patch.object(entidades.requests, "get", return_value=respuesta):
            self.assertEqual(entidades.canonicalizar_tema("leyend of zeldaa"),
                             "Legend of Zelda")

    def test_no_cambia_nombres_por_parecido_lejano(self):
        respuesta = SimpleNamespace(
            status_code=200,
            json=lambda: ["miguel garza", ["Miguel Grau"], [], []],
        )
        with patch.object(entidades.requests, "get", return_value=respuesta):
            self.assertEqual(entidades.canonicalizar_tema("miguel garza"),
                             "miguel garza")


if __name__ == "__main__":
    unittest.main()
