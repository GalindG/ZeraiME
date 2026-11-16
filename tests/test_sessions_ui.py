import importlib.util
import os
import tempfile
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from services.sessions import manager


@skipUnless(importlib.util.find_spec("PySide6"), "PySide6 no disponible")
class SessionsUiTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.env = patch.dict(os.environ, {
            "ZERAIME_SESSIONS_DIR": str(self.root / "sessions")
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.ws = patch("utils.workspace.ruta_base", return_value=str(self.work))
        self.ws.start()
        self.addCleanup(self.ws.stop)
        manager.activar(False)
        self.addCleanup(manager.activar, False)

    def test_ventana_lista_detalle_y_acciones(self):
        from view_qt.sesiones_qt import DialogoSesiones
        from PySide6.QtCore import Qt
        sid = manager.crear(titulo="Proyecto UI", objetivo="Ver ventana",
                            workspace=str(self.work))["id"]
        manager.agregar_mensaje(sid, "usuario", "hola")
        manager.guardar_resumen(sid, "resumen visible", tokens=2)
        ventana = DialogoSesiones()
        try:
            self.assertTrue(ventana.windowFlags() & Qt.WindowStaysOnTopHint)
            self.assertGreaterEqual(ventana.lista.count(), 1)
            for i in range(ventana.lista.count()):
                if ventana.lista.item(i).data(Qt.UserRole) == sid:
                    ventana.lista.setCurrentRow(i)
                    break
            self.assertEqual(ventana._sid(), sid)
            detalle = ventana.detalle.toPlainText()
            self.assertIn("Proyecto UI", detalle)
            self.assertIn("resumen visible", detalle)
            self.assertIn("#f2fbff", ventana.styleSheet())
            self.assertIn("color:#f2fbff", ventana._qss_caja())
            self.assertTrue(ventana.b_fork.isEnabled())
            self.assertTrue(ventana.b_exacto.isEnabled())
        finally:
            ventana.close()
            ventana.deleteLater()
            self.app.processEvents()

    def test_boton_sesiones_del_chat_abre_la_ventana(self):
        from view_qt.tabs_qt import PanelChat
        with patch("view_qt.tabs_qt.cargar_configuracion",
                   return_value={"ruta_archivos": str(self.work)}):
            panel = PanelChat("Frutiger Aero")
        try:
            self.assertIsNotNone(panel.btn_sesiones)
            panel._abrir_sesiones()
            self.assertIsNotNone(panel._dialogo_sesiones)
            self.assertTrue(panel._dialogo_sesiones.isVisible())
        finally:
            if panel._dialogo_sesiones is not None:
                panel._dialogo_sesiones.close()
                panel._dialogo_sesiones.deleteLater()
            panel.close()
            panel.deleteLater()
            self.app.processEvents()
