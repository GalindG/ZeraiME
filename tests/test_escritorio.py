from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class EscritorioTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.escritorio", cls)

    def tearDown(self):
        self.mod.cerrar_todos()

    def test_sin_acciones(self):
        salida = self.mod._h_ui_escritorio({})
        self.assertIn("ERROR", salida)

    def test_json_invalido(self):
        salida = self.mod._h_ui_escritorio({"acciones": "{no es json"})
        self.assertIn("ERROR", salida)

    def test_sin_sesion_no_actua(self):
        with self.assertRaises(self.mod._ErrorGUI):
            self.mod._ejecutar_accion({"click": {"x": 1, "y": 1}})

    def test_formato_ok_con_mock(self):
        with patch.object(self.mod, "_ejecutar_accion",
                          return_value={"accion": "focus", "ok": True,
                                        "titulo": "Mi App"}):
            salida = self.mod._h_ui_escritorio({
                "acciones": [{"focus": True}]})
        self.assertIn("OK UI escritorio", salida)
        self.assertIn("focus", salida)

    def test_formato_fallo_con_mock(self):
        with patch.object(self.mod, "_ejecutar_accion",
                          side_effect=self.mod._ErrorGUI("ventana no encontrada")):
            salida = self.mod._h_ui_escritorio({
                "acciones": [{"focus": True}]})
        self.assertIn("FALLÓ", salida)
        self.assertIn("ventana no encontrada", salida)

    def test_titulo_coincide(self):
        self.assertTrue(self.mod._titulo_coincide("Mi App - v1", "mi app"))
        self.assertFalse(self.mod._titulo_coincide("Otra", "mi app"))

    def test_permiso_siempre_confirma(self):
        permisos = importar("services.tools.permisos", self)
        self.assertTrue(permisos.requiere_confirmacion("ui_escritorio", {}))
