import os
import subprocess
import sys
import tempfile
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import TestCase, skipUnless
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


@skipUnless(os.name == "nt", "Instancia de escritorio de Windows")
class InstanciaUnicaTests(TestCase):
    def test_segundo_proceso_no_entra_y_puede_arrancar_al_cerrar_el_primero(self):
        from utils.instancia import instancia_unica

        codigo = ("from utils.instancia import instancia_unica\n"
                  "with instancia_unica() as primera:\n"
                  "    print('primera' if primera else 'ocupada')\n")

        def arrancar():
            return subprocess.check_output(
                [sys.executable, "-c", codigo], text=True, timeout=10).strip()

        with tempfile.TemporaryDirectory() as base, patch.dict(os.environ, {"APPDATA": base}):
            with instancia_unica() as primera:
                self.assertTrue(primera)
                self.assertEqual(arrancar(), "ocupada")
            self.assertEqual(arrancar(), "primera")

    def test_entrada_de_qt_descarta_el_segundo_arranque_antes_de_crear_la_ventana(self):
        import main_qt
        from utils.instancia import instancia_unica

        with tempfile.TemporaryDirectory() as base, patch.dict(os.environ, {"APPDATA": base}):
            with instancia_unica(), patch.object(main_qt, "_ejecutar_qt") as ejecutar:
                main_qt.main()
            ejecutar.assert_not_called()
