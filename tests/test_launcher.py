import os
import sys
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch


class LauncherAdminTests(TestCase):
    @classmethod
    def setUpClass(cls):
        ruta = Path(__file__).resolve().parents[1] / "launcher.pyw"
        cls.mod = SourceFileLoader("launcher_test", str(ruta)).load_module()

    def _main_qt(self):
        modulo = types.ModuleType("main_qt")
        modulo.main = lambda: None
        return modulo

    def test_admin_se_mantiene_por_defecto(self):
        entorno = {k: v for k, v in os.environ.items()
                   if k != "ZERAI_REINICIAR_SIN_ADMIN"}
        with patch.dict(os.environ, entorno, clear=True), \
                patch.object(self.mod, "_es_administrador", return_value=True), \
                patch.object(self.mod, "_relanzar_sin_administrador") as de, \
                patch.dict(sys.modules, {"main_qt": self._main_qt()}):
            self.mod.main()
        de.assert_not_called()

    def test_solo_deeleva_si_se_pide_explicitamente(self):
        with patch.dict(os.environ, {"ZERAI_REINICIAR_SIN_ADMIN": "1"},
                        clear=False), \
                patch.object(self.mod, "_es_administrador", return_value=True), \
                patch.object(self.mod, "_relanzar_sin_administrador",
                             return_value=True) as de:
            self.mod.main()
        de.assert_called_once()
