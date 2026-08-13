import tempfile
from pathlib import Path
from unittest import TestCase

from .helpers import importar


class FileReaderTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("utils.file_reader", cls)

    def test_extraer_txt(self):
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / "prueba.txt"
            ruta.write_text("Hola\nMundo", encoding="utf-8")
            self.assertEqual(
                self.mod.extraer_texto_archivo(str(ruta)),
                "Hola\nMundo",
            )

    def test_extension_no_soportada_devuelve_vacio(self):
        with tempfile.TemporaryDirectory() as td:
            ruta = Path(td) / "prueba.xyz"
            ruta.write_text("contenido", encoding="utf-8")
            with self.assertRaises(ValueError):
                self.mod.extraer_texto_archivo(str(ruta))
