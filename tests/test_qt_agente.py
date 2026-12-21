"""Regresiones del panel de agente y del selector Simple/Constructor."""

import importlib.util
import os
from unittest import TestCase, skipUnless
from unittest.mock import patch


@skipUnless(importlib.util.find_spec("PySide6"), "PySide6 no disponible")
class QtAgenteTests(TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        from view_qt.app_window_qt import ZeraiApp
        self.cfg = {"modo_api_codigo": True, "modo_api_chat": True,
                    "ruta_archivos": r"E:\Proyecto", "agente": {}}
        # Los botones y las señales del cierre también guardan el perfil.
        # Mantener los dobles hasta después de tearDown y processEvents.
        for modulo in ("view_qt.app_window_qt", "view_qt.tabs_qt", "model.config_manager"):
            self.enterContext(patch(modulo + ".cargar_configuracion", return_value=self.cfg))
            self.enterContext(patch(modulo + ".guardar_configuracion"))
        with patch("services.voice.voice_output.suscribirse_a_habla"):
            self.z = ZeraiApp()
        self.z._atajo_timer.stop()
        self.panel = self.z.cajones["chat"][1]

    def tearDown(self):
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

    def test_panel_visible_and_selector_sincronizado(self):
        self.assertFalse(self.panel.panel_agente.isHidden())
        self.assertEqual(self.panel.combo_modo.currentText(), "Híbrido")
        self.assertEqual(self.panel.modo_actual(), "auto")
        self.assertEqual(self.panel.combo_submodo.currentText(), "Constructor")
        self.assertFalse(self.panel.combo_submodo.isEnabled())
        self.panel.combo_modo.setCurrentText("Código")
        self.assertTrue(self.panel.combo_submodo.isEnabled())
        self.panel.combo_submodo.setCurrentText("Constructor")
        self.assertEqual(self.panel.modo_actual(), "constructor")
        self.panel.combo_submodo.setCurrentText("Simple")
        self.assertEqual(self.panel.modo_actual(), "simple")
        self.panel.combo_modo.setCurrentText("Chat")
        self.assertEqual(self.panel.modo_actual(), "chat")

    def test_chat_se_abre_ancho_para_el_panel(self):
        self.z.toggle("chat")
        self.app.processEvents()
        v, _ = self.z.cajones["chat"]
        self.assertGreaterEqual(v.width(), 560)
        self.assertFalse(self.panel.panel_agente.isHidden())

    def test_lado_libre_prefiere_izquierda(self):
        q = self.z.quick
        q.move(400, 200)
        q.resize(300, 150)
        x, y = self.z._lado_libre(q)
        self.assertLessEqual(x + self.z.avatar.width(), 400)

    def test_constructor_local_activo_por_defecto_y_desactivable(self):
        cfg = {"modo_api_codigo": False, "agente": {"constructor_local": False}}
        with patch("view_qt.tabs_qt.cargar_configuracion", return_value=cfg):
            self.panel.combo_modo.setCurrentText("Código")
            self.panel.chk_api.setCurrentText("Local")
            self.panel.combo_submodo.setCurrentIndex(1)
            self.panel._actualizar_submodo()
            self.assertEqual(self.panel.combo_submodo.currentText(), "Simple")
            self.assertFalse(self.panel.combo_submodo.model().item(1).isEnabled())
        cfg2 = {"modo_api_codigo": False, "agente": {}}
        with patch("view_qt.tabs_qt.cargar_configuracion", return_value=cfg2):
            self.panel._actualizar_submodo()
            self.assertTrue(self.panel.combo_submodo.model().item(1).isEnabled())

    def test_eventos_llenan_etapas_actividad_diffs_archivos_capturas(self):
        p = self.panel.panel_agente
        p.reiniciar()
        p.evento({"tipo": "plan", "items": [
            {"texto": "Crear index.html", "hecho": True},
            {"texto": "Crear base SQLite", "hecho": False}]})
        self.assertIn("Crear index.html", p.lbl_etapas.toPlainText())
        p.evento({"tipo": "tool_inicio", "nombre": "crear",
                  "params": {"nombre": "app.js"}})
        p.evento({"tipo": "tool_fin", "nombre": "crear", "ok": True,
                  "resultado": "OK", "segundos": 0.2})
        self.assertIn("crear", p.txt_actividad.toPlainText())
        p.evento({"tipo": "diff", "archivo": "app.js",
                  "lineas": ["+const x = 1", "-viejo"]})
        self.assertIn("app.js", p.txt_diffs.toPlainText())
        p.evento({"tipo": "archivo", "accion": "crear", "nombre": "app.js",
                  "agregadas": 10, "eliminadas": 0})
        p.evento({"tipo": "archivo", "accion": "captura",
                  "nombre": "cache/capturas/final.png"})
        self.assertGreater(p.lst_archivos.count(), 1)
        self.assertGreater(p.lst_capturas.count(), 1)

    def test_proyecto_emite_y_actualiza(self):
        from PySide6.QtWidgets import QFileDialog
        capturado = []
        self.panel.proyecto_cambiado.connect(capturado.append)
        with patch.object(QFileDialog, "getExistingDirectory", return_value=r"E:\Nuevo"):
            self.panel.btn_proyecto.click()
        self.assertEqual(capturado, [r"E:\Nuevo"])
        self.assertIn("Nuevo", self.panel.btn_proyecto.toolTip())
        self.assertIn("Nuevo", self.panel.lbl_proyecto.text())

    def test_sincroniza_programas_desde_el_disco(self):
        programas = {"firefox": r"C:\Firefox\firefox.exe"}
        with patch("view_qt.app_window_qt.cargar_configuracion",
                   return_value={"programas": programas}):
            self.z._sincronizar_programas()
        self.assertEqual(self.z.config["programas"], programas)

    def test_si_el_permiso_no_abre_no_bloquea_al_worker(self):
        import threading
        ev = threading.Event()
        res = {}
        with patch("view_qt.app_window_qt.QMessageBox",
                   side_effect=RuntimeError("sin ventana")):
            self.z._ask_permiso("crear", (ev, res, {"nombre": "x"}))
        self.assertTrue(ev.is_set())
        self.assertFalse(res.get("ok"))

    def test_investigacion_pdf_se_ve_paso_a_paso_en_el_panel(self):
        import tempfile
        from pathlib import Path
        from services import tareas_documentos as td

        def latex_falso(ruta, **kwargs):
            Path(ruta).write_bytes(b"%PDF-1.4 prueba")
            return {"ok": True, "pdf": ruta}

        agente = self.panel.panel_agente
        with tempfile.TemporaryDirectory() as carpeta, \
                patch.object(td, "carpeta_escritorio", return_value=Path(carpeta)), \
                patch.object(td, "canonicalizar_tema", side_effect=lambda s: s), \
                patch("services.investigacion.investigar",
                      return_value="[1] Fuente\nURL: https://example.com\nTexto"), \
                patch("services.tools.latex_pdf.crear_pdf_latex",
                      side_effect=latex_falso):
            td.ejecutar_investigacion_pdf(
                {"tema": "Zelda", "titulo": "Zelda", "escritorio": True},
                traza_cb=agente.evento)
        self.assertIn("Investigar Zelda", agente.lbl_etapas.toPlainText())
        self.assertIn("noticias recientes", agente.lbl_etapas.toPlainText())
        self.assertIn("investigar", agente.txt_actividad.toPlainText())
        self.assertIn("pdf_latex_crear", agente.txt_actividad.toPlainText())
        self.assertGreaterEqual(agente.lst_archivos.count(), 1)
