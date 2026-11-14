"""Pruebas de canonicalización de títulos con Wikipedia OpenSearch."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from services import entidades


class CanonicalizarTests(unittest.TestCase):
    def setUp(self):
        entidades.limpiar_cache()

    def test_alias_de_zelda_no_usa_red(self):
        with patch.object(entidades.requests, "get") as get:
            self.assertEqual(entidades.canonicalizar_tema("leyend of zelda"),
                             "The Legend of Zelda")
            self.assertEqual(
                entidades.canonicalizar_tema("zelda ocarina of time"),
                "The Legend of Zelda: Ocarina of Time")
        get.assert_not_called()

    def test_opensearch_corrige_typo(self):
        respuesta = SimpleNamespace(
            status_code=200,
            json=lambda: ["leyend of zeldaa", ["Legend of Zelda"], [], []],
        )
        with patch.object(entidades.requests, "get", return_value=respuesta):
            self.assertEqual(entidades.canonicalizar_tema("leyend of zeldaa"),
                             "The Legend of Zelda")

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
