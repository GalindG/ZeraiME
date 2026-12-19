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
        self.z.avatar.move(500, 130)
        self.app.processEvents()

    def tearDown(self):
        self.z._cerrar_burbuja()
        self.z.quick.hide()
        self.z.avatar.hide()
        for ventana, _ in self.z.cajones.values():
            ventana.close()
        for ventana in (self.z.quick, self.z.burbuja, self.z.avatar, self.z.maestro,
                        self.z.overlay, self.z.personalizar, self.z.adjuntos_ventana,
                        self.z.actividad_avatar, self.z.avatar.globo):
            ventana.close()
            ventana.deleteLater()
        self.z.deleteLater()
        self.app.processEvents()

    def test_borrar_cache_mantiene_la_interfaz_activa(self):
        from pathlib import Path
        from shutil import rmtree
        from tempfile import TemporaryDirectory
        from threading import Event

        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QMessageBox

        panel = self.z.cajones["general"][1]
        boton = panel.btn_borrar_cache
        leyendo, terminar = Event(), Event()

        def borrar_despacio(ruta):
            leyendo.set()
            if not terminar.wait(5):
                raise OSError("La interfaz no siguió procesando eventos.")
            rmtree(ruta)

        with TemporaryDirectory() as temporal:
            base = Path(temporal)
            cache = base / "cache_documental"
            cache.mkdir()
            (cache / "temporal.txt").write_text("temporal", encoding="utf-8")
            original = base / "original.txt"
            original.write_text("original", encoding="utf-8")
            with patch.dict(os.environ, {"ZERAIME_SESSIONS_DIR": str(base / "sessions")}), \
                    patch("services.pdf_sesion.shutil.rmtree", side_effect=borrar_despacio):
                try:
                    boton.click()
                    dialogo = panel.findChild(QMessageBox)
                    self.assertEqual(dialogo.icon(), QMessageBox.Question)
                    self.assertEqual(dialogo.defaultButton(), dialogo.button(QMessageBox.No))
                    self.assertIn("¿Eliminar los archivos temporales de documentos?", dialogo.text())
                    QTest.keyClick(dialogo, Qt.Key_Return)
                    self.assertTrue(boton.isEnabled())
                    self.assertTrue(cache.exists())
                    self.app.processEvents()

                    boton.click()
                    dialogo = self.app.activeModalWidget()
                    QTest.mouseClick(dialogo.button(QMessageBox.Yes), Qt.LeftButton)
                    self.assertTrue(leyendo.wait(2))
                    self.assertFalse(boton.isEnabled())
                    pulso = []
                    QTimer.singleShot(0, lambda: pulso.append(True))
                    self.app.processEvents()
                    self.assertEqual(pulso, [True])
                finally:
                    terminar.set()
                    for _ in range(100):
                        if boton.isEnabled():
                            break
                        QTest.qWait(10)

                self.assertTrue(boton.isEnabled())
                self.assertEqual(panel.lbl_cache_documental.text(), "Caché documental eliminada.")
                self.assertFalse(cache.exists())
                self.assertEqual(original.read_text(encoding="utf-8"), "original")

    def test_aviso_conserva_contraste_icono_y_texto(self):
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtGui import QPalette
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel, QMessageBox
        from view_qt.acciones_qt import DialogoConvertir

        padre = DialogoConvertir()
        padre.show()
        self.addCleanup(padre.deleteLater)
        self.addCleanup(padre.close)
        texto = "Conversión no soportada: imágenes → audio."
        vistos = []

        def revisar():
            aviso = self.app.activeModalWidget()
            etiqueta = aviso.findChild(QLabel, "qt_msgbox_label")
            color = etiqueta.palette().color(QPalette.WindowText)
            fondo = aviso.grab().toImage().pixelColor(4, 4)
            vistos.append((aviso.text(), aviso.icon(), color.name(), fondo.lightness()))
            QTest.mouseClick(aviso.button(QMessageBox.Ok), Qt.LeftButton)

        QTimer.singleShot(0, revisar)
        self.assertEqual(QMessageBox.warning(padre, "Advertencia", texto), QMessageBox.Ok)
        leido, icono, color, claridad = vistos[0]
        self.assertEqual((leido, icono, color), (texto, QMessageBox.Warning, "#202020"))
        self.assertGreater(claridad, 220)

    def test_aclaracion_acepta_texto_unicode_y_escape_cancela(self):
        from threading import Event
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtTest import QTest

        pregunta = "¿Qué edición quieres aplicar? Página 2 → sección A"
        respuesta = "Edición nº 2 — año 2026"
        vistos = []

        def interactuar(tecla):
            cuadro = self.app.activeModalWidget()
            vistos.append((cuadro.windowTitle(), cuadro.labelText()))
            cuadro.setTextValue(respuesta)
            QTest.keyClick(cuadro, tecla)

        for tecla, esperado in ((Qt.Key_Return, respuesta), (Qt.Key_Escape, "")):
            aviso, salida = Event(), {}
            QTimer.singleShot(0, lambda: interactuar(tecla))
            self.z._ask_pregunta(pregunta, (aviso, salida, None))
            self.assertTrue(aviso.is_set())
            self.assertEqual(salida["respuesta"], esperado)
        self.assertEqual(vistos, [("Zerai necesita una aclaración", pregunta)] * 2)

    def test_cuadros_quedan_sobre_el_avatar_y_general_en_windows(self):
        import ctypes
        from ctypes.wintypes import HWND, UINT
        from PySide6.QtWidgets import QInputDialog, QMessageBox

        if self.app.platformName() != "windows":
            self.skipTest("Requiere ventanas nativas de Windows")
        anterior = ctypes.windll.user32.GetWindow
        anterior.argtypes = [HWND, UINT]
        anterior.restype = HWND
        general, panel = self.z.cajones["general"]
        general.show()
        self.z.avatar.show()
        self.z.avatar.raise_()
        cuadros = [QMessageBox(QMessageBox.Warning, "Advertencia", "Ruta inválida",
                               QMessageBox.Ok, panel), QInputDialog()]
        for cuadro in cuadros:
            with self.subTest(cuadro=type(cuadro).__name__):
                try:
                    cuadro.open()
                    self.app.processEvents()
                    for ventana in (general, self.z.avatar):
                        hwnd = int(ventana.winId())
                        encima = set()
                        while hwnd := anterior(hwnd, 3):  # GW_HWNDPREV
                            encima.add(hwnd)
                        self.assertIn(int(cuadro.winId()), encima)
                    self.assertIs(self.app.activeModalWidget(), cuadro)
                finally:
                    cuadro.close()

    def test_hover_shows_only_text_and_right_click_toggles_actions(self):
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QCursor
        from PySide6.QtTest import QTest
        z = self.z
        z._mostrar_burbuja()
        self.assertLessEqual(z.burbuja.height(), 60)
        self.assertFalse(z.burbuja_menu.isVisible())
        self.assertEqual(z.burbuja_nueva.text(), "Nueva sesi\u00f3n")
        self.assertEqual(z.burbuja_actividad.text(), "Abrir actividad")

        QTest.mouseClick(z.avatar, Qt.RightButton)
        self.assertTrue(z.burbuja_menu.isVisible())
        self.assertFalse(z.quick.isVisible())
        QTest.mouseClick(z.avatar, Qt.RightButton)
        self.assertFalse(z.burbuja_menu.isVisible())
        self.assertLessEqual(z.burbuja.height(), 60)

        z.burbuja_entrada.setPlainText("Borrador")
        self.assertLessEqual(z.burbuja.height(), 60)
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

    def test_preguntar_desde_el_avatar_abre_al_lado_y_deja_el_cuadro_fijo(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QPushButton

        z = self.z
        z.avatar.detener_caminata()
        z._alternar_menu_burbuja()
        preguntar = next(boton for boton in z.burbuja_menu.findChildren(QPushButton)
                         if boton.text() == "Preguntar")
        z.burbuja_entrada.setPlainText("Borrador del avatar")
        junto_al_sprite = z._junto_avatar(usar_sprite=True)

        with patch.object(z.avatar, "caminar_hasta", wraps=z.avatar.caminar_hasta) as caminar:
            QTest.mouseClick(preguntar, Qt.LeftButton)
            self.assertTrue(z.quick.isVisible())
            self.assertEqual(z.quick_entrada.toPlainText(), "Borrador del avatar")
            posicion = z.quick.pos()
            self.assertEqual((posicion.x(), posicion.y()), junto_al_sprite)
            z.avatar.move(z.avatar.x() - 75, z.avatar.y() + 30)
            self.assertNotEqual((posicion.x(), posicion.y()), z._junto_avatar(usar_sprite=True))
            QTest.qWait(350)
            self.assertEqual(z.quick.pos(), posicion)
            z.quick.hide()
            caminar.assert_not_called()

            QTest.mouseClick(z.b_preguntar, Qt.LeftButton)
            self.assertTrue(z.quick.isVisible())
            caminar.assert_called_with(*z._lado_libre(z.quick), al_llegar="abrir",
                                       pantalla=z.quick.screen())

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
            a.caminar_hasta(400, 130, al_llegar="abrir")
            self.assertEqual(a._indice, ("caminar", "derecha", 1))
            a.detener_caminata()
            self.assertEqual(a._indice, ("caminar", "derecha", 0))
            self.assertIsNone(a._llegada)
            a.caminar_hasta(136, 130, al_llegar="abrir")
            for _ in range(20):
                if not a._walk.isActive():
                    break
                a._paso_caminar()
            self.assertEqual((a.x(), a.y()), (136, 130))
            self.assertEqual(a._indice, ("caminar", "izquierda", 0))
            reloj.return_value = 0.5
            a._tick()
            self.assertEqual(a._indice[0], "abrir")
            reloj.return_value = 1.18
            a._tick()
            self.assertEqual(a._indice, ("abrir", "izquierda", 3))
            a.gesto("abrir")
            self.assertEqual(a._inicio, 0.5)
            reloj.return_value = 1.36
            a._tick()
            self.assertEqual(a._indice, ("abrir", "izquierda", 2))
            reloj.return_value = 2.2
            a._tick()
            t = 2.2

            def siguiente():
                nonlocal t
                t += .06
                reloj.return_value = t
                a._tick()

            for idx in (0, 1):
                siguiente()
                self.assertEqual(a._indice, ("girar", "izquierda", idx))
            siguiente()
            izquierda = a.label.pixmap().cacheKey()
            self.assertEqual(a._indice, ("reposo", "izquierda", 3))
            cursor.return_value = QPoint(500, 130)
            a._tick()
            self.assertEqual(a._indice, ("reposo", "izquierda", 3))
            siguiente()
            self.assertEqual(a._indice, ("girar", "izquierda", 1))
            cursor.return_value = QPoint(30, 130)
            a._tick()
            self.assertEqual(a._indice, ("girar", "izquierda", 1))
            siguiente()
            self.assertEqual(a._indice, ("reposo", "izquierda", 3))
            cursor.return_value = QPoint(500, 130)
            a._tick()
            for esperado in (("girar", "izquierda", 1), ("girar", "izquierda", 0),
                              ("reposo", "derecha", 1), ("girar", "derecha", 0),
                              ("girar", "derecha", 1), ("reposo", "derecha", 3)):
                siguiente()
                self.assertEqual(a._indice, esperado)
            derecha = a.label.pixmap().cacheKey()
            self.assertEqual(a._indice, ("reposo", "derecha", 3))
            self.assertNotEqual(izquierda, derecha)
            reloj.return_value = 12
            a._tick()
            self.assertEqual(a.label.pixmap().cacheKey(), derecha)

    def test_atlas_device_pixels_keep_logical_size_and_refresh_on_dpi_change(self):
        a = self.z.avatar
        with patch.object(a, "devicePixelRatioF", return_value=1.0):
            a._tick()
            accion, lado, idx = a._indice
            self.assertEqual(a._cuadros(accion, lado)[idx][0].width(), a._tam)
            fig = a.rect_sprite()
        with patch.object(a, "devicePixelRatioF", return_value=1.25):
            a._tick()
            accion, lado, idx = a._indice
            pix = a._cuadros(accion, lado)[idx][0]
            self.assertEqual(pix.width(), round(a._tam * 1.25))
            self.assertEqual(pix.deviceIndependentSize().width(), a._tam)
            self.assertLessEqual(abs(a.rect_sprite().height() - fig.height()), 2)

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

    def test_mcp_busqueda_y_agrandar_funcionan(self):
        self.z.toggle("mcp")
        self.app.processEvents()
        panel = self.z.cajones["mcp"][1]
        ventana = self.z.cajones["mcp"][0]
        self.assertGreaterEqual(panel.ed_buscar.width(), 120)
        antes = ventana.geometry()
        self.z._maximizar_cajon("mcp")
        self.app.processEvents()
        self.assertTrue(ventana._agrandado)
        self.assertGreater(ventana.width(), antes.width())
        self.z._maximizar_cajon("mcp")
        self.app.processEvents()
        self.assertFalse(ventana._agrandado)
        self.assertEqual(ventana.geometry(), antes)

    def test_actividad_flotante_junto_al_avatar(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        z = self.z
        for ventana, _ in z.cajones.values():
            ventana.hide()
        z.quick.hide()
        z.avatar.move(500, 300)
        z.avatar.show()
        z._actividad_avatar_manual = False
        z._actividad_avatar_solicitada = True
        z._sincronizar_actividad_avatar()
        self.assertTrue(z.actividad_avatar.isVisible())
        self.assertLessEqual(z.actividad_avatar.width(), 260)
        x, _y = z._junto_actividad_avatar()
        self.assertLess(x + z.actividad_avatar.width(),
                        z.avatar.rect_sprite().left())
        self.assertAlmostEqual(z.actividad_avatar.windowOpacity(), 0.45, places=2)
        QApplication.sendEvent(z.actividad_avatar, QEvent(QEvent.Enter))
        self.assertAlmostEqual(z.actividad_avatar.windowOpacity(), 1.0, places=2)
        QApplication.sendEvent(z.actividad_avatar, QEvent(QEvent.Leave))
        self.assertAlmostEqual(z.actividad_avatar.windowOpacity(), 0.45, places=2)
        z._on_traza({"tipo": "plan", "items": [
            {"texto": "Investigar el tema", "hecho": True},
            {"texto": "Crear el PDF", "hecho": False},
        ]})
        z._on_razonamiento("Estoy revisando las fuentes.")
        self.assertIn("Investigar el tema",
                      z.actividad_avatar.panel.lbl_etapas.toPlainText())
        self.assertIn("revisando las fuentes",
                      z.actividad_avatar.panel.txt_razon.toPlainText())
        self.assertIn("Plan actualizado",
                      z.actividad_avatar.panel.txt_actividad.toPlainText())
        z.actividad_avatar._cerrar()
        self.assertFalse(z.actividad_avatar.isVisible())
        self.assertTrue(z._actividad_avatar_manual)
        z._sincronizar_actividad_avatar()
        self.assertFalse(z.actividad_avatar.isVisible())

    def test_actividad_hace_espacio_y_restaura_al_cerrar(self):
        z = self.z
        for ventana, _ in z.cajones.values():
            ventana.hide()
        z.quick.hide()
        z.avatar.move(5, 160)
        z.avatar.show()
        original = z.avatar.pos()
        z._actividad_avatar_solicitada = True
        z._sincronizar_actividad_avatar()
        self.app.processEvents()
        self.assertTrue(z.actividad_avatar.isVisible())
        x, _y = z._junto_actividad_avatar()
        self.assertGreaterEqual(x, z.avatar.screen().availableGeometry().left())
        self.assertLessEqual(x + z.actividad_avatar.width(),
                             z.avatar.rect_sprite().left())
        z._actividad_avatar_cerrada()
        self.app.processEvents()
        self.assertFalse(z.actividad_avatar.isVisible())
        self.assertEqual(z.avatar.pos(), original)

    def test_burbuja_crea_nueva_sesion_sin_abrir_chat(self):
        z = self.z
        z.quick.hide()
        z.burbuja_entrada.setPlainText("Borrador")
        with patch("services.tools.cache_proyecto.nueva_sesion") as nueva, \
                patch("services.ai_agent.reiniciar_memoria") as reiniciar:
            z.burbuja_nueva.click()
        nueva.assert_called_once_with("", "chat")
        reiniciar.assert_called_once()
        self.assertEqual(z.burbuja_entrada.toPlainText(), "")
        self.assertIn("Nueva sesi\u00f3n", z.burbuja_aviso.text())

    def test_tarea_abre_actividad_y_cierre_restaura_posicion(self):
        z = self.z
        for ventana, _ in z.cajones.values():
            ventana.hide()
        z.quick.hide()
        z.avatar.move(5, 160)
        z.avatar.show()
        original = z.avatar.pos()
        with patch("view_qt.app_window_qt.threading.Thread"):
            z._enviar_chat("Hola", False, [], "chat")
        self.app.processEvents()
        self.assertFalse(z.actividad_avatar.isVisible())
        z._on_traza({"tipo": "plan", "items": [
            {"texto": "Investigar el tema", "hecho": False},
        ]})
        self.app.processEvents()
        self.assertTrue(z.actividad_avatar.isVisible())
        self.assertNotEqual(z.avatar.pos(), original)
        self.assertLessEqual(z.actividad_avatar.x() + z.actividad_avatar.width(),
                             z.avatar.rect_sprite().left())
        z._actividad_avatar_cerrada()
        self.app.processEvents()
        self.assertFalse(z.actividad_avatar.isVisible())
        self.assertEqual(z.avatar.pos(), original)

    def test_preguntar_no_abre_la_actividad(self):
        z = self.z
        for ventana, _ in z.cajones.values():
            ventana.hide()
        z._actividad_avatar_solicitada = False
        z._actividad_avatar_manual = False
        z.quick_show()
        self.app.processEvents()
        self.assertTrue(z.quick.isVisible())
        self.assertFalse(z.actividad_avatar.isVisible())

    def test_escucha_continua_inicia_y_actualiza_estado(self):
        class FakeListener:
            def __init__(self, **kwargs):
                self.kwargs = kwargs
                self.activo = False
            def iniciar(self, **kwargs):
                self.iniciado = True
            def set_activo(self, activo):
                self.activo = bool(activo)
        with patch("services.voice.wake_word.WakeWordListener", FakeListener), \
                patch("services.voice.voice_input.reiniciar_microfono",
                      return_value={}):
            self.z._set_escucha(True)
        self.assertIsNotNone(self.z.listener)
        self.assertTrue(getattr(self.z.listener, "iniciado", False))
        self.assertTrue(self.z.listener.activo)
        self.z._set_escucha(False)
        self.assertFalse(self.z.listener.activo)

    def test_panel_general_muestra_medidor_y_estado_del_microfono(self):
        from view_qt.tabs_qt import PanelGeneral
        panel = PanelGeneral("Frutiger Aero")
        try:
            self.assertTrue(hasattr(panel, "medidor_mic"))
            self.assertTrue(hasattr(panel, "lbl_mic_estado"))
            panel._actualizar_nivel_mic(0.6)
            self.assertAlmostEqual(panel.medidor_mic._nivel, 0.6, places=2)
            panel.mostrar_estado_mic("Escuchando prueba")
            self.assertEqual(panel.lbl_mic_estado.text(), "Escuchando prueba")
        finally:
            panel.close()
            panel.deleteLater()

    def test_eliminar_memoria_usa_la_entrada_seleccionada(self):
        from view_qt.tabs_qt import PanelGeneral
        panel = PanelGeneral("Frutiger Aero")
        try:
            panel.lista_mem.clear()
            panel.lista_mem.addItem("gustos: dise?o")
            panel.lista_mem.setCurrentRow(0)
            with patch("model.memory_manager.eliminar_nota") as eliminar, \
                    patch.object(panel, "_recargar_mem"):
                panel._mem_del()
            eliminar.assert_called_once_with("gustos")
        finally:
            panel.close()
            panel.deleteLater()

    def test_perfiles_aislan_personalidad_y_renombran(self):
        import tempfile
        from pathlib import Path as _Path
        import model.config_manager as cm
        from view_qt.tabs_qt import PanelGeneral

        with tempfile.TemporaryDirectory() as td:
            with patch.object(cm, "PERFILES_DIR", str(_Path(td) / "perfiles")), \
                    patch.object(cm, "ACTIVO_PATH", str(_Path(td) / "activo.txt")):
                cm.crear_perfil("A", {"personalidad": "personalidad A",
                                      "nombre_ia": "A"})
                cm.crear_perfil("B", {"personalidad": "personalidad B",
                                      "nombre_ia": "B"})
                cm.establecer_perfil_activo("A")
                panel = PanelGeneral("Frutiger Aero")
                panel._cambiar_perfil(panel.combo_perfil.findText("B"))
                self.assertEqual(cm.obtener_perfil_activo(), "B")
                self.assertEqual(panel.ed_personalidad.toPlainText(),
                                 "personalidad B")
                panel.ed_personalidad.setPlainText("B editada")
                panel._guardar_identidad()
                self.assertEqual(cm.cargar_configuracion("A")["personalidad"],
                                 "personalidad A")
                self.assertEqual(cm.cargar_configuracion("B")["personalidad"],
                                 "B editada")

                panel._nuevo()
                self.assertEqual(cm.obtener_perfil_activo(),
                                 panel.combo_perfil.currentText())
                self.assertNotIn(cm.obtener_perfil_activo(), ("A", "B"))

                panel._duplicar()
                copia = cm.obtener_perfil_activo()
                self.assertTrue(copia.endswith("_copia"))
                self.assertEqual(panel.combo_perfil.currentText(), copia)

                with patch("view_qt.tabs_qt.QInputDialog.getText",
                           return_value=("Nombre nuevo", True)):
                    panel._renombrar()
                self.assertEqual(cm.obtener_perfil_activo(), "Nombre_nuevo")
                self.assertEqual(panel.combo_perfil.currentText(),
                                 "Nombre_nuevo")
                self.assertNotIn(copia, cm.listar_perfiles())
                panel.deleteLater()
                self.app.processEvents()

    def test_roleplay_se_sincroniza_y_no_abre_actividad(self):
        z = self.z
        chat = z.cajones["chat"][1]
        chat.btn_roleplay.setChecked(True)
        self.assertTrue(z.config.get("roleplay_activo"))
        self.assertTrue(z.burbuja_roleplay.isChecked())
        self.assertEqual(chat.btn_roleplay.text(), "Roleplay ON")
        z._on_traza({"tipo": "plan", "items": [
            {"texto": "Paso que no debe abrir actividad", "hecho": False},
        ]})
        self.assertFalse(z.actividad_avatar.isVisible())
        z.burbuja_roleplay.setChecked(False)
        self.assertFalse(z.config.get("roleplay_activo"))
        self.assertFalse(chat.btn_roleplay.isChecked())

    def test_globo_dura_mas_y_se_cierra_con_x(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        z = self.z
        z.avatar.show()
        z.avatar.decir("Hola, esto es una respuesta normal.")
        self.assertTrue(z.avatar.globo.isVisible())
        self.assertTrue(z.avatar.globo.cerrar.isVisible())
        self.assertGreaterEqual(z.avatar._globo_timer.interval(), 12000)
        QTest.mouseClick(z.avatar.globo.cerrar, Qt.LeftButton)
        self.assertFalse(z.avatar.globo.isVisible())
        self.assertFalse(z.avatar._globo_timer.isActive())

        z.avatar.decir("Texto largo. " * 30)
        self.assertTrue(z.avatar.globo.isVisible())
        self.assertFalse(z.avatar._globo_timer.isActive())
        self.assertTrue(z.avatar.globo.cerrar.isVisible())

    def test_tooltip_con_alto_contraste(self):
        from view_qt import motor_aero as M
        qss = M.qss("Frutiger Aero")
        self.assertIn("QToolTip", qss)
        self.assertIn("background:#101820", qss)
        self.assertIn("color:#ffffff", qss)

    def test_combo_avatar_popup_tiene_contraste_en_claro_y_oscuro(self):
        from view_qt import motor_aero as M
        from view_qt.tabs_qt import PanelGeneral, _estilizar_combo
        panel = PanelGeneral("Frutiger Aero")
        try:
            qss = panel.combo_avatar.view().styleSheet()
            self.assertIn("#eaf6ff", qss)
            self.assertIn("#0e3a5c", qss)
            _estilizar_combo(panel.combo_avatar, M.tok("Aero Dark"))
            qss = panel.combo_avatar.view().styleSheet()
            self.assertIn("#10201a", qss)
            self.assertIn("#eafff0", qss)
        finally:
            panel.close()
            panel.deleteLater()

    def test_ventana_maestra_usa_el_icono_de_zeraime(self):
        from pathlib import Path
        from PySide6.QtGui import QIcon
        from model.avatar_assets import icono_avatar

        carpeta = self.z.avatar.carpeta_avatar
        preferido = None
        if carpeta is not None and Path(carpeta).name == "ZeraiMiniVariada":
            preferido = self.z.config.get("icono_variante")
        esperado = QIcon(str(icono_avatar(carpeta, preferido))).pixmap(32, 32)
        actual = self.z.maestro.windowIcon().pixmap(32, 32)
        self.assertFalse(actual.isNull())
        self.assertEqual(actual.toImage(), esperado.toImage())

    def test_boton_voz_del_maestro_comparte_el_estado_con_el_chat(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from model import config_manager
        from view_qt import motor_aero as M

        z = self.z
        chat = z.cajones["chat"][1]
        fila = z.maestro.raiz.itemAt(0).layout()
        self.assertIs(fila.itemAt(fila.indexOf(z.o_gear) + 1).widget(), z.o_voz)
        self.assertEqual(z.o_voz.toolTip(), chat.btn_voz.toolTip())

        with TemporaryDirectory() as carpeta, \
                patch.object(config_manager, "PERFILES_DIR", str(Path(carpeta) / "perfiles")), \
                patch.object(config_manager, "ACTIVO_PATH", str(Path(carpeta) / "perfil.txt")), \
                patch("services.voice.voice_output.detener_habla") as detener:
            z.config = config_manager.cargar_configuracion()
            QTest.mouseClick(z.o_voz, Qt.LeftButton)
            detener.assert_called_once_with()
            z.aplicar_tema("Aero Dark")
            self.assertFalse(config_manager.cargar_configuracion()["voz_activada"])
            self.assertEqual((z.o_voz._color, chat.btn_voz._color), ("#7a7a7a", "#7a7a7a"))

            z.toggle("chat")
            QTest.mouseClick(chat.btn_voz, Qt.LeftButton)
            self.assertTrue(config_manager.cargar_configuracion()["voz_activada"])
            color = M.tok("Aero Dark")["orb"]
            self.assertEqual((z.o_voz._color, chat.btn_voz._color), (color, color))
            detener.assert_called_once_with()

    def test_icono_de_ventana_sigue_el_avatar_seleccionado(self):
        from pathlib import Path

        from PIL import Image
        from PySide6.QtGui import QIcon

        from model.avatar_assets import INCLUIDO, icono_avatar
        from utils.paths_utils import ICONO_APP
        from view_qt.avatar_qt import AvatarQt

        cfg = {}
        maestro = self.z.maestro
        avatar = self.z.avatar
        hwnd_avatar = int(avatar.winId())
        combo = self.z.cajones["general"][1].combo_avatar
        original = Path(ICONO_APP)
        esperados = {
            "Zerai_Mini": original,
            "ZeraiMiniVariada": icono_avatar(INCLUIDO.parent / "ZeraiMiniVariada",
                                             self.z.config.get("icono_variante")),
            **{nombre: INCLUIDO.parent / nombre / "icono.ico" for nombre in (
                "ZeraiMiniBlanco", "ZeraiMiniLavanda", "ZeraiMiniNaranja")},
        }
        vistos = []
        icono_nativo = None
        if self.app.platformName() == "windows":
            import ctypes
            from ctypes import wintypes

            leer_icono = ctypes.WinDLL("user32").SendMessageW
            leer_icono.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            leer_icono.restype = ctypes.c_ssize_t
            hwnd = int(maestro.winId())
        with patch("view_qt.tabs_qt.cargar_configuracion", side_effect=cfg.copy), \
                patch("view_qt.tabs_qt.guardar_configuracion", side_effect=cfg.update), \
                patch("view_qt.avatar_qt.cargar_configuracion", side_effect=cfg.copy):
            combo.setCurrentIndex(-1)
            for nombre, ruta in esperados.items():
                with self.subTest(avatar=nombre):
                    with Image.open(ruta) as archivo:
                        self.assertTrue({(16, 16), (32, 32), (256, 256)} <= archivo.ico.sizes())
                    combo.setCurrentText(nombre)
                    self.app.processEvents()
                    self.assertEqual([w for w in self.app.topLevelWidgets()
                                      if isinstance(w, AvatarQt) and w.isVisible()], [avatar])
                    self.assertEqual(int(avatar.winId()), hwnd_avatar)
                    actual = maestro.windowIcon().pixmap(32, 32).toImage()
                    self.assertFalse(actual.isNull())
                    self.assertEqual(actual, QIcon(str(ruta)).pixmap(32, 32).toImage())
                    self.assertEqual(actual, self.z.cajones["chat"][0].windowIcon().pixmap(32, 32).toImage())
                    self.assertTrue(all(otro != actual for otro in vistos))
                    vistos.append(actual)
                    if self.app.platformName() == "windows":
                        # WM_GETICON con ICON_SMALL comprueba el icono de la ventana nativa.
                        nuevo = leer_icono(hwnd, 0x007F, 0, 0)
                        self.assertTrue(nuevo)
                        self.assertNotEqual(nuevo, icono_nativo)
                        icono_nativo = nuevo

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
        self.z.avatar.move(500, 130)
        self.z.personalizar_show()
        self.z._seg_timer.stop()
        self.z.avatar.move(600, 40)
        self.z.personalizar.hide()
        self._completar_caminata(self.z.avatar)
        self.assertEqual((self.z.avatar.x(), self.z.avatar.y()), (500, 130))

    def test_preguntar_y_personalizar_restauran_en_orden_correcto(self):
        z = self.z
        z._seg_timer.stop()
        z.avatar.move(500, 130)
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
        self.assertEqual((z.avatar.x(), z.avatar.y()), (500, 130))

    def test_personalizar_y_preguntar_restauran_en_orden_inverso(self):
        z = self.z
        z._seg_timer.stop()
        z.avatar.move(500, 130)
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
        self.assertEqual((z.avatar.x(), z.avatar.y()), (500, 130))

    def _completar_caminata(self, avatar):
        for _ in range(1000):
            if not avatar._walk.isActive():
                break
            avatar._paso_caminar()
