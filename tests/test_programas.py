"""Pruebas de búsqueda y registro de programas instalados."""

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.tools import programas as prg


@unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 no disponible")
class PanelProgramasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_lista_compacta_con_scroll_vertical(self):
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QScrollArea
        from view_qt.tabs_qt import PanelProgramas
        programas = {
            f"programa_{i:02d}": rf"C:\Program Files\Aplicacion {i}\app_{i}.exe"
            for i in range(12)
        }
        with patch("view_qt.tabs_qt.cargar_configuracion",
                   return_value={"programas": programas}):
            panel = PanelProgramas("Frutiger Aero")
        panel.resize(360, 600)
        panel.show()
        self.app.processEvents()
        scroll = panel.findChild(QScrollArea)
        filas = [panel.lista.itemAt(i).widget()
                 for i in range(panel.lista.count())]
        filas = [w for w in filas if w is not None]
        self.assertEqual(len(filas), 12)
        self.assertTrue(scroll.verticalScrollBar().isVisible())
        self.assertFalse(scroll.horizontalScrollBar().isVisible())
        self.assertEqual(scroll.horizontalScrollBarPolicy(),
                         Qt.ScrollBarAlwaysOff)
        self.assertTrue(all(w.height() < 100 for w in filas))
        panel.close()


class ProgramaTests(unittest.TestCase):
    def _exe(self, carpeta, nombre):
        ruta = Path(carpeta) / nombre
        ruta.write_bytes(b"MZ")
        return str(ruta)

    def test_detecta_peticiones_de_busqueda_y_registro(self):
        casos = (
            ("encuentra el ejecutable de Discord y agrégalo a programas",
             {"accion": "registrar", "nombre": "Discord"}),
            ("agrega Discord a programas",
             {"accion": "registrar", "nombre": "Discord"}),
            ("añade a programas el programa Visual Studio Code",
             {"accion": "registrar", "nombre": "Visual Studio Code"}),
            ("busca el ejecutable de Discord para agregarlo a programas",
             {"accion": "registrar", "nombre": "Discord"}),
            ("busca el ejecutable de Chrome",
             {"accion": "buscar", "nombre": "Chrome"}),
            ("busca recetas de cocina", None),
        )
        for texto, esperado in casos:
            with self.subTest(texto=texto):
                self.assertEqual(prg.detectar_peticion_programa(texto), esperado)

    def test_busqueda_prefiere_coincidencia_exacta(self):
        with tempfile.TemporaryDirectory() as td:
            discord = self._exe(td, "Discord.exe")
            ptb = self._exe(td, "Discord PTB.exe")
            with patch.object(prg, "_candidatos_config", return_value=[]), \
                    patch.object(prg, "_candidatos_inicio", return_value=[
                        ("Discord", discord, "menú Inicio"),
                        ("Discord PTB", ptb, "menú Inicio")]), \
                    patch.object(prg, "_candidatos_registro", return_value=[]), \
                    patch.object(prg, "_candidatos_path", return_value=[]), \
                    patch.object(prg, "_candidatos_arbol", return_value=[]):
                candidatos = prg.buscar_programas("discord", config={})
        self.assertEqual(candidatos[0]["nombre"], "Discord")
        self.assertEqual(candidatos[0]["ruta"], discord)

    def test_registra_la_mejor_coincidencia(self):
        with tempfile.TemporaryDirectory() as td:
            discord = self._exe(td, "Discord.exe")
            with patch.object(prg, "_candidatos_config", return_value=[]), \
                    patch.object(prg, "_candidatos_inicio", return_value=[
                        ("Discord", discord, "menú Inicio")]), \
                    patch.object(prg, "_candidatos_registro", return_value=[]), \
                    patch.object(prg, "_candidatos_path", return_value=[]), \
                    patch.object(prg, "_candidatos_arbol", return_value=[]), \
                    patch.object(prg, "cargar_configuracion_disco",
                                 return_value={"programas": {
                                     "firefox": r"C:\Program Files\Mozilla Firefox\firefox.exe"}}), \
                    patch.object(prg, "agregar_programa") as agregar:
                respuesta = prg._h_registrar_programa({"nombre": "Discord"})
        self.assertIn("OK agregué 'discord'", respuesta)
        self.assertIn("abre discord", respuesta)
        agregar.assert_called_once()
        self.assertEqual(agregar.call_args.args[1], "discord")
        self.assertEqual(agregar.call_args.args[2], discord)
        self.assertIn("firefox", agregar.call_args.args[0]["programas"])

    def test_no_registra_si_hay_empate(self):
        with tempfile.TemporaryDirectory() as td:
            code = self._exe(td, "Visual Studio Code.exe")
            insiders = self._exe(td, "Visual Studio Code Insiders.exe")
            with patch.object(prg, "_candidatos_config", return_value=[]), \
                    patch.object(prg, "_candidatos_inicio", return_value=[
                        ("Visual Studio Code", code, "menú Inicio"),
                        ("Visual Studio Code Insiders", insiders, "menú Inicio")]), \
                    patch.object(prg, "_candidatos_registro", return_value=[]), \
                    patch.object(prg, "_candidatos_path", return_value=[]), \
                    patch.object(prg, "_candidatos_arbol", return_value=[]), \
                    patch.object(prg, "cargar_configuracion_disco",
                                 return_value={"programas": {}}), \
                    patch.object(prg, "agregar_programa") as agregar:
                respuesta = prg._h_registrar_programa({"nombre": "studio"})
        self.assertIn("No lo agregué", respuesta)
        agregar.assert_not_called()

    def test_invocar_ia_registra_antes_del_modo_explicito(self):
        from services import ai_agent
        with patch.object(ai_agent, "cargar_configuracion",
                          return_value={"_interaccion": "chat", "programas": {}}), \
                patch.object(ai_agent, "_invocar_modo_explicito") as modo, \
                patch.object(prg, "_h_registrar_programa",
                             return_value="OK PRUEBA") as registrar:
            respuesta = ai_agent.invocar_ia.__wrapped__("agrega Discord a programas")
        self.assertEqual(respuesta, "OK PRUEBA")
        registrar.assert_called_once_with({"nombre": "Discord"})
        modo.assert_not_called()

    def test_abrir_programa_acepta_accesos_directos_lnk(self):
        from utils import system_tools
        ruta = r"C:\Users\galin\AppData\Roaming\Microsoft\Windows\Start Menu\Discord.lnk"
        with patch.object(system_tools, "cargar_configuracion",
                          return_value={"programas": {"discord": ruta}}), \
                patch.object(system_tools.os.path, "exists", return_value=True), \
                patch.object(system_tools.os, "startfile") as startfile:
            respuesta = system_tools.abrir_programa.invoke({"nombre": "discord"})
        self.assertIn("He ejecutado discord", respuesta)
        startfile.assert_called_once_with(ruta)

    def test_ruta_explicita_y_extension_invalida(self):
        with tempfile.TemporaryDirectory() as td:
            exe = self._exe(td, "Mi App.exe")
            txt = Path(td) / "notas.txt"
            txt.write_text("x", encoding="utf-8")
            with patch.object(prg, "cargar_configuracion_disco",
                              return_value={"programas": {}}), \
                    patch.object(prg, "agregar_programa") as agregar:
                respuesta = prg._h_registrar_programa(
                    {"nombre": "Mi App", "ruta": exe, "alias": "miapp"})
                invalida = prg._h_registrar_programa(
                    {"nombre": "Notas", "ruta": str(txt)})
        self.assertIn("OK agregué 'miapp'", respuesta)
        self.assertIn("ERROR", invalida)
        agregar.assert_called_once()
        self.assertEqual(agregar.call_args.args[2], exe)


if __name__ == "__main__":
    unittest.main()
