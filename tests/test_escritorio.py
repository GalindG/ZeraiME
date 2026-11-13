from unittest import TestCase
from unittest.mock import Mock, patch
from services.run_context import RunContext, usar
import tempfile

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

    def test_old_run_cannot_select_a_desktop_session(self):
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('desktop', td, {})):
            with patch.object(self.mod, '_SESIONES', {'old': {'id': 'old', 'titulo': 'Mi App', 'run_id': 'previous'}}):
                with self.assertRaises(self.mod._ErrorGUI):
                    self.mod._resolver_sesion({'sesion': 'old'})

    def test_screenshots_use_the_validated_cancellable_capture(self):
        from services.screen_capture import Ventana
        with tempfile.TemporaryDirectory() as td, \
                patch('services.tools.verificador_visual._carpeta_capturas', return_value=td), \
                patch('services.screen_capture.capturar_en_subproceso') as capture, \
                patch.object(self.mod, '_pid_ventana', return_value=42):
            ruta = self.mod._capturar('screen', Mock(_hWnd=17, title='Proyecto'))
        self.assertIn('gui_screen_', ruta)
        capture.assert_called_once_with(ruta, 'ventana', Ventana(17, 42, 'Proyecto'))

    def test_same_title_from_another_process_cannot_be_used(self):
        ajena = Mock(title='Proyecto', visible=True, isMinimized=False)
        propia = Mock(title='Proyecto', visible=True, isMinimized=False)
        with patch.object(self.mod, '_pygetwindow') as windows, \
                patch.object(self.mod, '_procesos', return_value={42}), \
                patch.object(self.mod, '_pid_ventana', side_effect=[34, 42]):
            windows.return_value.getAllWindows.return_value = [ajena, propia]
            self.assertIs(self.mod._ventana_propia({}, 'Proyecto'), propia)

    def test_automatic_start_has_to_be_authorized_before_launch(self):
        from services.confirmaciones import confirmaciones
        with tempfile.TemporaryDirectory() as td, usar(RunContext('desktop', td)), \
                patch.object(self.mod, '_ejecutar_accion') as accion:
            permiso = Mock(return_value=False)
            with confirmaciones(permiso):
                resultado = self.mod.ejecutar_ui({'comando': 'python launcher.py', 'cwd': td}, verificacion=True)
            self.assertEqual(resultado.estado, 'denegado')
            accion.assert_not_called()
            self.assertIn(td.replace('\\', '\\\\'), permiso.call_args.args[1]['acciones'])
            self.assertIn('launcher.py', permiso.call_args.args[1]['acciones'])
