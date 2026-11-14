"""Lectura externa con autorización; escrituras siguen confinadas."""

import tempfile
from pathlib import Path
from unittest import TestCase

from services.tools.catalogo import _h_leer, _h_listar
from utils.workspace import resolver_seguro


class LecturaExternaTests(TestCase):
    def test_lee_y_lista_fuera_del_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            archivo = base / "externo.txt"
            archivo.write_text("contenido externo", encoding="utf-8")
            (base / "sub").mkdir()
            leido = _h_leer({"nombre": str(archivo)})
            self.assertIn("contenido externo", leido)
            listado = _h_listar({"subcarpeta": str(base)})
            self.assertIn("externo.txt", listado)
            self.assertIn("sub", listado)

    def test_escritura_absoluta_sigue_rechazada(self):
        with tempfile.TemporaryDirectory() as td:
            ruta, _ = resolver_seguro(str(Path(td) / "x.txt"))
            self.assertIsNone(ruta)
