"""Pruebas de B0: contraste WCAG del motor de temas."""

import unittest

from view import temas


class TestContraste(unittest.TestCase):
    def test_blanco_negro(self):
        self.assertAlmostEqual(temas.contraste("#FFFFFF", "#000000"), 21.0, places=1)

    def test_mismo_color(self):
        self.assertAlmostEqual(temas.contraste("#808080", "#808080"), 1.0, places=2)

    def test_texto_legible_sobre_claro(self):
        tema = temas.TEMAS["Aero azul"]
        color = temas.texto_legible("#F6FCFF", tema)
        self.assertGreaterEqual(temas.contraste(color, "#F6FCFF"), 4.5)

    def test_texto_legible_sobre_oscuro(self):
        tema = temas.TEMAS["Morado"]
        color = temas.texto_legible("#171224", tema)
        self.assertGreaterEqual(temas.contraste(color, "#171224"), 4.5)

    def test_aero_texto_legible(self):
        colores = temas.colores_tema(temas.TEMAS["Aero azul"])
        self.assertGreaterEqual(temas.contraste(colores["texto"], colores["fondo"]), 4.5)
        self.assertGreaterEqual(temas.contraste(colores["texto"], colores["superficie"]), 4.5)

    def test_asegurar_contraste_corrige_claro_sobre_claro(self):
        malo = {"fondo": "#F6FCFF", "superficie": "#FFFFFF",
                "texto": "#F0F0F0", "tenue": "#E0E0E0"}
        corregido = temas.asegurar_contraste(malo)
        self.assertGreaterEqual(temas.contraste(corregido["texto"], "#F6FCFF"), 4.5)
        self.assertGreaterEqual(temas.contraste(corregido["tenue"], "#FFFFFF"), 4.5)

    def test_temas_oscuros_legibles(self):
        for nombre in ("Morado", "Oscuro minimalista"):
            colores = temas.colores_tema(temas.TEMAS[nombre])
            self.assertGreaterEqual(
                temas.contraste(colores["texto"], colores["fondo"]), 4.5, nombre)


if __name__ == "__main__":
    unittest.main()