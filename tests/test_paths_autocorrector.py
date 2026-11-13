"""Pruebas de A0: normalizar_ruta, ruta_peligrosa y autocorrector auto."""

import os
import unittest

from utils.paths_utils import normalizar_ruta, ruta_peligrosa
from services.tools import autocorrector, catalogo


class TestNormalizarRuta(unittest.TestCase):
    def test_comillas_sobrantes(self):
        self.assertEqual(normalizar_ruta('"C:\\Users\\galin\\file.txt"'),
                         "C:\\Users\\galin\\file.txt")
        self.assertEqual(normalizar_ruta("'C:\\a\\b'"), "C:\\a\\b")

    def test_separadores(self):
        self.assertEqual(normalizar_ruta("C:/Users/galin/file.txt"),
                         "C:\\Users\\galin\\file.txt")

    def test_barras_repetidas(self):
        self.assertEqual(normalizar_ruta("C:\\\\Users\\\\galin"),
                         "C:\\Users\\galin")

    def test_unc_preservado(self):
        self.assertEqual(normalizar_ruta("\\\\server\\share\\x"),
                         "\\\\server\\share\\x")

    def test_expanduser(self):
        esperado = os.path.join(os.path.expanduser("~"), "x.txt")
        self.assertEqual(normalizar_ruta("~/x.txt"), esperado)

    def test_vacio(self):
        self.assertEqual(normalizar_ruta(None), "")
        self.assertEqual(normalizar_ruta("   "), "")
        self.assertEqual(normalizar_ruta('""'), "")


class TestRutaPeligrosa(unittest.TestCase):
    def test_windows(self):
        self.assertTrue(ruta_peligrosa("C:\\Windows\\System32"))

    def test_raiz_unidad(self):
        self.assertTrue(ruta_peligrosa("C:\\"))

    def test_unc(self):
        self.assertTrue(ruta_peligrosa("\\\\server\\share"))

    def test_usuario_seguro(self):
        self.assertFalse(ruta_peligrosa("C:\\Users\\galin\\Downloads"))


class TestAutocorrectorAuto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalogo.registrar_catalogo()

    def test_fuzzy_sin_auto_es_error(self):
        r = autocorrector.autocorregir({"nombre": "leerr",
                                        "params": {"nombre": "a.txt"}})
        self.assertFalse(r["ok"])

    def test_fuzzy_con_auto_aplica(self):
        r = autocorrector.autocorregir({"nombre": "leerr",
                                        "params": {"nombre": "a.txt"}},
                                       auto=True)
        self.assertTrue(r["ok"])
        self.assertEqual(r["nombre"], "leer")


if __name__ == "__main__":
    unittest.main()