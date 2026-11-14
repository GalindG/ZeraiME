"""Regresiones de la burbuja y el avatar que no cubre la UI de Tk."""

import importlib.util
import os
from unittest import TestCase, skipUnless
from unittest.mock import patch


@skipUnless(importlib.util.find_spec("PySide6"), "PySide6 no disponible")
class QtCompactoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from view_qt.app_window_qt import ZeraiApp
        with patch("view_qt.app_window_qt.cargar_configuracion", return_value={}), \
                patch("view_qt.app_window_qt.guardar_configuracion"), \
                patch("services.voice.voice_output.suscribirse_a_habla"):
            self.z = ZeraiApp()
        self.z._atajo_timer.stop()
        self.z.avatar.move(110, 130)
        self.app.processEvents()

    def tearDown(self):
        self.z._cerrar_burbuja()
        self.z.quick.hide()
        self.z.avatar.hide()
        for ventana, _ in self.z.cajones.values():
            ventana.close()
        for ventana in (self.z.quick, self.z.burbuja, self.z.avatar, self.z.maestro,
                        self.z.overlay, self.z.personalizar, self.z.adjuntos_ventana,
                        self.z.avatar.globo):
            ventana.close()
            ventana.deleteLater()
        self.z.deleteLater()
        self.app.processEvents()

    def test_hover_shows_only_text_and_right_click_toggles_actions(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QCursor
        from PySide6.QtTest import QTest
        z = self.z
        z._mostrar_burbuja()
        self.assertLessEqual(z.burbuja.height(), 38)
        self.assertFalse(z.burbuja_menu.isVisible())

        QTest.mouseClick(z.avatar, Qt.RightButton)
        self.assertTrue(z.burbuja_menu.isVisible())
        self.assertFalse(z.quick.isVisible())
        QTest.mouseClick(z.avatar, Qt.RightButton)
        self.assertFalse(z.burbuja_menu.isVisible())
        self.assertLessEqual(z.burbuja.height(), 38)

        z.burbuja_entrada.setPlainText("Borrador")
        self.assertLessEqual(z.burbuja.height(), 38)
        with patch("view_qt.app_window_qt.QCursor.pos", return_value=QPoint(0, 0)):
            z._ocultar_burbuja()
        self.assertFalse(z.burbuja.isVisible())
        self.assertEqual(z.burbuja_entrada.toPlainText(), "Borrador")
        z._mostrar_burbuja()
        QTest.keyClick(z.burbuja_entrada, Qt.Key_Escape)
        self.assertFalse(z.burbuja.isVisible())

    def test_preguntar_opens_cuadro_rapido_compacto_and_keeps_draft(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        z = self.z
        z.b_preguntar.click()
        self.assertTrue(z.quick.isVisible())
        self.assertFalse(z.burbuja.isVisible())
        self.assertEqual(z.quick.windowTitle(), "Cuadro rápido")
        self.assertGreaterEqual(z.quick.width(), 340)
        self.assertGreaterEqual(z.quick.height(), 140)
        self.assertLessEqual(z.quick.height(), 300)
        z.quick_entrada.setPlainText("Uno\nDos")
        self.app.processEvents()
        self.assertGreater(z.quick_entrada.height(), 26)
        QTest.keyClick(z.quick_entrada, Qt.Key_Escape)
        self.assertFalse(z.quick.isVisible())
        z.quick_show(anclado=True)
        self.assertEqual(z.quick_entrada.toPlainText(), "Uno\nDos")

    def test_walk_cycles_and_lateral_gaze_holds_its_final_frame(self):
        from PySide6.QtCore import QPoint
        a = self.z.avatar
        a.move(240, 130)
        with patch("view_qt.avatar_qt.time.monotonic", return_value=0) as reloj, \
                patch("view_qt.avatar_qt.QCursor.pos", return_value=QPoint(30, 130)) as cursor:
            a.caminar_hasta(136, 130, al_llegar="abrir")
            self.assertEqual(a._indice, ("caminar", "izquierda", 0))
            reloj.return_value = 0.25
            a._tick()
            self.assertEqual(a._indice, ("caminar", "izquierda", 1))
            for _ in range(20):
                if not a._walk.isActive():
                    break
                a._paso_caminar()
            self.assertEqual((a.x(), a.y()), (136, 130))
            self.assertEqual(a._indice[0], "abrir")
            reloj.return_value = 2
            a._tick()
            izquierda = a.label.pixmap().cacheKey()
            self.assertEqual(a._indice, ("reposo", "izquierda", 3))
            cursor.return_value = QPoint(500, 130)
            a._tick()
            derecha = a.label.pixmap().cacheKey()
            self.assertEqual(a._indice, ("reposo", "derecha", 3))
            self.assertNotEqual(izquierda, derecha)
            reloj.return_value = 12
            a._tick()
            self.assertEqual(a.label.pixmap().cacheKey(), derecha)

    def test_pensando_mantiene_su_cuadro_hasta_cambiar_de_gesto(self):
        a = self.z.avatar
        with patch("view_qt.avatar_qt.time.monotonic", return_value=0):
            a.gesto("pensando")
            a._tick()
            self.assertEqual(a._gesto, "pensando")
            self.assertEqual(a._indice[0], "pensando")
        with patch("view_qt.avatar_qt.time.monotonic", return_value=30):
            a._tick()
            self.assertEqual(a._gesto, "pensando")
            self.assertEqual(a._indice[0], "pensando")
        a.gesto("reposo")
        self.assertEqual(a._gesto, "reposo")

    def test_pestana_mcp_visible_y_con_panel(self):
        self.assertTrue(hasattr(self.z, "tab_mcp"))
        self.assertIn("mcp", self.z.cajones)
        self.assertEqual(self.z.cajones["mcp"][1].__class__.__name__, "PanelMCP")
        self.assertIn("MCP", self.z.tab_mcp._texto)

    def test_ventana_maestra_usa_el_icono_de_zeraime(self):
        self.assertFalse(self.z.maestro.windowIcon().isNull())

    def test_drop_nativo_sobre_el_sprite_del_avatar(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
        from PySide6.QtGui import QDragEnterEvent, QDropEvent
        from PySide6.QtWidgets import QApplication
        with tempfile.TemporaryDirectory() as td:
            logo = Path(td, "logo.png")
            Image.new("RGB", (32, 32), "blue").save(logo)
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(logo))])
            enter = QDragEnterEvent(QPoint(5, 5), Qt.CopyAction, mime,
                                    Qt.LeftButton, Qt.NoModifier)
            QApplication.sendEvent(self.z.avatar.label, enter)
            self.assertTrue(enter.isAccepted())
            drop = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime,
                              Qt.LeftButton, Qt.NoModifier)
            QApplication.sendEvent(self.z.avatar.label, drop)
            self.assertTrue(drop.isAccepted())
            self.assertIn(str(logo),
                          self.z.cajones["chat"][1].adjuntos_actuales())

    def test_drop_en_la_capa_transparente_sobre_el_avatar(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
        from PySide6.QtGui import QDropEvent
        from PySide6.QtWidgets import QApplication
        with tempfile.TemporaryDirectory() as td:
            logo = Path(td, "logo.png")
            Image.new("RGB", (32, 32), "blue").save(logo)
            mime = QMimeData()
            mime.setUrls([QUrl.fromLocalFile(str(logo))])
            centro = self.z.avatar.frameGeometry().center()
            with patch("view_qt.app_window_qt.QCursor.pos", return_value=centro):
                drop = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime,
                                  Qt.LeftButton, Qt.NoModifier)
                self.z.overlay.dropEvent(drop)
            self.assertTrue(drop.isAccepted())
            self.assertIn(str(logo),
                          self.z.cajones["chat"][1].adjuntos_actuales())

    def test_imagenes_soltadas_en_avatar_abren_ventana_adjunta(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            logo = Path(td, "logo.png")
            rio = Path(td, "rio.png")
            Image.new("RGB", (32, 32), "blue").save(logo)
            Image.new("RGB", (32, 32), "green").save(rio)
            with patch.object(self.z.avatar, "gesto") as gesto:
                self.z._soltar_archivos_avatar([str(logo), str(rio)])
            panel = self.z.cajones["chat"][1]
            self.assertEqual(panel.adjuntos_actuales(), [str(logo), str(rio)])
            self.assertEqual(self.z.adjuntos_ventana.rutas,
                             [str(logo), str(rio)])
            self.assertTrue(self.z.adjuntos_ventana.isVisible())
            gesto.assert_called_with("exito")
            self.z._quitar_adjunto_avatar(str(logo))
            self.assertEqual(panel.adjuntos_actuales(), [str(rio)])
            self.assertEqual(self.z.adjuntos_ventana.rutas, [str(rio)])
            self.z._vaciar_adjuntos()
            self.assertFalse(self.z.adjuntos_ventana.isVisible())

    def test_personalizar_devuelve_el_avatar_a_su_posicion_anterior(self):
        self.z._seg_timer.stop()
        self.z.avatar.move(110, 130)
        self.z.personalizar_show()
        self.z._seg_timer.stop()
        self.z.avatar.move(600, 40)
        self.z.personalizar.hide()
        self._completar_caminata(self.z.avatar)
        self.assertEqual((self.z.avatar.x(), self.z.avatar.y()), (110, 130))

    def test_preguntar_y_personalizar_restauran_en_orden_correcto(self):
        z = self.z
        z._seg_timer.stop()
        z.avatar.move(110, 130)
        z.quick_show()
        z._seg_timer.stop()
        lado_ajustes = z.avatar._ubicar(*z._lado_libre(z.personalizar),
                                        pantalla=z.personalizar.screen())
        z.avatar.move(*lado_ajustes)
        z.personalizar_show()
        z._seg_timer.stop()
        z.quick.hide()
        z._seg_timer.stop()
        self._completar_caminata(z.avatar)
        self.assertEqual((z.avatar.x(), z.avatar.y()), lado_ajustes)
        z.personalizar.hide()
        z._seg_timer.stop()
        self._completar_caminata(z.avatar)
        self.assertEqual((z.avatar.x(), z.avatar.y()), (110, 130))

    def test_personalizar_y_preguntar_restauran_en_orden_inverso(self):
        z = self.z
        z._seg_timer.stop()
        z.avatar.move(110, 130)
        z.quick_show()
        z._seg_timer.stop()
        lado_quick = z.avatar._ubicar(*z._lado_libre(z.quick),
                                      pantalla=z.quick.screen())
        z.avatar.move(*lado_quick)
        z.personalizar_show()
        z._seg_timer.stop()
        z.avatar.move(*z.avatar._ubicar(*z._lado_libre(z.personalizar),
                                        pantalla=z.personalizar.screen()))
        z.personalizar.hide()
        z._seg_timer.stop()
        self._completar_caminata(z.avatar)
        self.assertEqual((z.avatar.x(), z.avatar.y()), lado_quick)
        z.quick.hide()
        z._seg_timer.stop()
        self._completar_caminata(z.avatar)
        self.assertEqual((z.avatar.x(), z.avatar.y()), (110, 130))

    def _completar_caminata(self, avatar):
        for _ in range(1000):
            if not avatar._walk.isActive():
                break
            avatar._paso_caminar()
