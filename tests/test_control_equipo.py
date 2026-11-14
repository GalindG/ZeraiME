"""Pruebas de A1: registro de control total y helpers puros."""

import unittest

from services.tools import catalogo, registro, permisos
from services.tools import control_equipo as ce


class TestRegistroControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalogo.registrar_catalogo()

    def test_tools_presentes(self):
        for nombre in ("volumen", "abrir_carpeta", "abrir_programa", "abrir",
                       "buscar_programa", "registrar_programa",
                       "red", "diagnosticar", "recordatorio", "excel",
                       "organizar_archivos", "control_sistema", "investigar"):
            self.assertIsNotNone(registro.obtener(nombre), nombre)

    def test_esquemas_nativos(self):
        esquemas = registro.esquemas_nativos()
        nombres = {e["function"]["name"] for e in esquemas}
        self.assertIn("control_sistema", nombres)
        self.assertIn("investigar", nombres)


class TestPermisosControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalogo.registrar_catalogo()

    def test_excel_crear_auto(self):
        self.assertFalse(permisos.requiere_confirmacion(
            "excel", {"accion": "crear"}))

    def test_excel_modificar_confirma(self):
        self.assertTrue(permisos.requiere_confirmacion(
            "excel", {"accion": "modificar"}))

    def test_control_wifi_auto(self):
        self.assertFalse(permisos.requiere_confirmacion(
            "control_sistema", {"accion": "wifi"}))

    def test_control_apagar_confirma(self):
        self.assertTrue(permisos.requiere_confirmacion(
            "control_sistema", {"accion": "apagar"}))

    def test_organizar_confirma(self):
        self.assertTrue(permisos.requiere_confirmacion(
            "organizar_archivos", {"carpeta": "C:\\Users\\galin\\Downloads"}))


class TestHelpersVolumen(unittest.TestCase):
    def test_maximo(self):
        self.assertEqual(ce._parsear_volumen_texto("ponlo al máximo", 0.3),
                         {"nivel": 100})

    def test_minimo(self):
        self.assertEqual(ce._parsear_volumen_texto("al mínimo", 0.3),
                         {"nivel": 0})

    def test_silenciar(self):
        self.assertEqual(ce._parsear_volumen_texto("silencia el sonido", 0.3),
                         {"mute": True})

    def test_en_20(self):
        self.assertEqual(ce._parsear_volumen_texto("ponlo en 20", 0.3),
                         {"nivel": 20.0})

    def test_sube_10(self):
        self.assertEqual(ce._parsear_volumen_texto("sube 10", 0.3),
                         {"delta": 10.0})

    def test_un_poquito(self):
        self.assertEqual(ce._parsear_volumen_texto("súbelo un poquito", 0.3),
                         {"delta": 10})


class TestHelpersExcel(unittest.TestCase):
    def test_datos_json(self):
        self.assertEqual(ce._parsear_datos('[["a",1],["b",2]]'),
                         [["a", 1], ["b", 2]])

    def test_datos_lista(self):
        self.assertEqual(ce._parsear_datos([["x"]]), [["x"]])

    def test_datos_none(self):
        self.assertEqual(ce._parsear_datos(None), [])


class TestOrganizarRollback(unittest.TestCase):
    def test_organizar_y_deshacer(self):
        import tempfile
        from pathlib import Path
        from services.confirmaciones import confirmaciones
        with tempfile.TemporaryDirectory() as td:
            Path(td, "a.pdf").write_text("x")
            Path(td, "b.jpg").write_text("x")
            Path(td, "c.pdf").write_text("x")
            with confirmaciones(lambda accion, detalles: True):
                r = ce._h_organizar_archivos({"carpeta": td})
                self.assertIn("OK organicé", r)
                self.assertTrue(Path(td, "pdf", "a.pdf").exists())
                self.assertTrue(Path(td, "jpg", "b.jpg").exists())
                self.assertFalse(Path(td, "a.pdf").exists())
                d = ce._h_organizar_archivos({"accion": "deshacer"})
                self.assertIn("OK deshecha", d)
                self.assertTrue(Path(td, "a.pdf").exists())
                self.assertTrue(Path(td, "b.jpg").exists())
                self.assertTrue(Path(td, "c.pdf").exists())

    def test_organizar_sin_permiso_cancela(self):
        import tempfile
        from pathlib import Path
        from services.confirmaciones import confirmaciones
        with tempfile.TemporaryDirectory() as td:
            Path(td, "a.pdf").write_text("x")
            with confirmaciones(lambda accion, detalles: False):
                r = ce._h_organizar_archivos({"carpeta": td})
                self.assertIn("CANCELADO", r)
                self.assertTrue(Path(td, "a.pdf").exists())


if __name__ == "__main__":
    unittest.main()