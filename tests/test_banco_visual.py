import unittest
from services.banco_visual import insertar, tema
from services.pruebas_calculo import preparar, caso, coincide
from services.teclado_cientifico import montar


class BancoVisual(unittest.TestCase):
    def test_eleccion_y_prioridad(self):
        t = tema("botones verdes", "<!-- z-kit: coral capsula mate -->")
        self.assertEqual(t[2:], ("999px","mate"))
        self.assertEqual(tema("verde", "<!-- z-kit: coral -->"), tema("menta"))
        self.assertIn("--ac:", insertar("<head></head><button class='z-btn'>a</button>", "azul"))
        self.assertNotIn("eval(", montar("azul", "", []))

    def test_corregir_expectativa_sin_debilitar_casos(self):
        casos = preparar("5^2=7\n2^8=2\n3+5=8\nmalformed\n1^99999=0")
        self.assertEqual(casos["5^2"]["esperado"], 25)
        self.assertTrue(casos["5^2"]["corregido"])
        self.assertFalse(casos["3+5"]["corregido"])
        self.assertEqual(casos["2^8"]["esperado"], 256)
        self.assertNotIn("1^99999", casos)
        self.assertFalse(coincide("9/0","Error"))
        self.assertTrue(coincide("División por cero","Error"))
        self.assertEqual(caso("sqrt(9)")[1], 3)
