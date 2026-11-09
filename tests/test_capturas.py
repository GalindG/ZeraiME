import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class CapturaPantallaTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vv = importar("services.tools.verificador_visual", cls)
        cls.cat = importar("services.tools.catalogo", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch = patch("utils.workspace.ruta_base",
                           return_value=self.tmp.name)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_fallback_pillow_si_pyautogui_falla(self):
        def fake_pil(ruta):
            from PIL import Image
            Image.new("RGB", (4, 4), "red").save(ruta)
            return True

        with patch("pyautogui.screenshot",
                   side_effect=RuntimeError("sin pantalla")), \
             patch.object(self.vv, "_capturar_pantalla_pil",
                          side_effect=fake_pil):
            ruta = os.path.join(self.tmp.name, "prueba.png")
            ok = self.vv._capturar_pantalla_local(ruta)
        self.assertTrue(ok)
        self.assertTrue(os.path.exists(ruta))
        self.assertGreater(os.path.getsize(ruta), 0)

    def test_error_real_si_todo_falla(self):
        with patch("pyautogui.screenshot",
                   side_effect=RuntimeError("sin pantalla")), \
             patch.object(self.vv, "_capturar_pantalla_pil",
                          return_value=False):
            ok = self.vv._capturar_pantalla_local(os.path.join(self.tmp.name, "prueba.png"))
        self.assertFalse(ok)
        self.assertIn("pyautogui", self.vv._ULTIMO_ERROR_CAPTURA)

    def test_handler_muestra_motivo_real(self):
        with patch.object(self.vv, "capturar_pantalla_real", return_value=""), \
             patch.object(self.vv, "_ULTIMO_ERROR_CAPTURA",
                          "sesión bloqueada", create=True):
            salida = self.cat._h_capturar_pantalla({})
        self.assertIn("no pude capturar", salida)
        self.assertIn("sesión bloqueada", salida)
