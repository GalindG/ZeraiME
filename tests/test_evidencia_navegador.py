import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.chat_rapido import ruta
from services.tools import ejecutar, catalogo
from services.tools.evidencia_plan import EvidenciasPlan


class PruebaNavegador(unittest.TestCase):
    def test_script_con_argumentos_y_navegador_instalado(self):
        with tempfile.TemporaryDirectory() as td:
            archivo = Path(td) / "prueba.py"
            archivo.write_text(
                "from playwright.sync_api import sync_playwright\n"
                "with sync_playwright() as p:\n"
                "    p.chromium.launch(channel='chrome').new_page().goto('about:blank')\n",
                encoding="utf8")
            cmd = '& "C:\\Program Files\\Python\\python.exe" prueba.py "file:///index.html" salida.png'
            plan = EvidenciasPlan()
            item = {"texto": "Probar la UI con Playwright"}
            with patch.object(ejecutar, "resolver_seguro", return_value=(str(archivo), td)):
                self.assertEqual(ejecutar._script_navegador(cmd, td, "powershell"), str(archivo))
                self.assertIsNone(ejecutar._script_navegador(cmd + "; echo ok", td, "powershell"))
                archivo.write_text("print('playwright')", encoding="utf8")
                self.assertIsNone(ejecutar._script_navegador(cmd, td, "powershell"))
            datos = dict(script=str(archivo), verificacion="playwright", stdout="OK", exit=1)
            plan.registrar("ejecutar", {"comando": cmd}, datos, "fallo", None, 1)
            self.assertIsNone(plan.buscar("verificacion", item, [])[0])
            datos["exit"] = 0
            plan.registrar("ejecutar", {"comando": cmd}, datos, "OK", None, 2)
            self.assertEqual(plan.buscar("verificacion", item, [])[0]["paso"], 2)

    def test_continuacion_y_marcadores(self):
        self.assertEqual(ruta("osea pero termínalo porfa, continúa", "constructor", True), "constructor")
        self.assertEqual(ruta("continúa el cuento", "constructor", True), "chat")
        self.assertTrue(catalogo._solo_marcador("// Tu código del proyecto aquí"))
        self.assertFalse(catalogo._solo_marcador("// Tu código aquí\nfn main() {}"))
