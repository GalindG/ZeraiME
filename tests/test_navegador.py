import json
import os
import tempfile
from unittest import SkipTest, TestCase
from unittest.mock import patch

from .helpers import importar


def _escribir(raiz, rel, texto=""):
    ruta = os.path.join(raiz, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(ruta) or raiz, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)


PAGINA = """<!doctype html>
<html><head><meta charset="utf-8"><title>Prueba</title></head>
<body>
  <h1>Hola</h1>
  <button id="b">Cambiar</button>
  <p id="out">inicio</p>
  <input id="name" value="">
  <script>
    document.getElementById("b").addEventListener("click", function () {
      document.getElementById("out").textContent = "cambiado";
    });
  </script>
</body></html>
"""


class NavegadorTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.navegador", cls)
        try:
            from playwright.sync_api import sync_playwright
            pw = sync_playwright().start()
            browser = pw.chromium.launch(headless=True)
            browser.close()
            pw.stop()
        except Exception as e:
            raise SkipTest(f"Playwright/Chromium no disponible: {e}")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch = patch("utils.workspace.ruta_base",
                           return_value=self.tmp.name)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_click_fill_asserts_y_captura(self):
        _escribir(self.tmp.name, "index.html", PAGINA)
        acciones = [
            {"click": "#b"},
            {"fill": {"selector": "#name", "valor": "Zerai"}},
            {"assert_text": {"selector": "#out", "texto": "cambiado"}},
            {"assert_value": {"selector": "#name", "valor": "Zerai"}},
            {"assert_visible": "#out"},
            {"screenshot": "prueba_click"},
        ]
        salida = self.mod._h_ui_web({
            "archivo": "index.html",
            "acciones": json.dumps(acciones),
            "analizar": "false",
        })
        self.assertIn("OK UI web", salida)
        self.assertIn("assert_text", salida)
        self.assertIn("assert_value", salida)
        self.assertIn("Capturas:", salida)

    def test_smoke_automatico(self):
        _escribir(self.tmp.name, "index.html", PAGINA)
        salida = self.mod._h_ui_web({"archivo": "index.html"})
        self.assertIn("OK UI web", salida)
        self.assertIn("auto:", salida)

    def test_click_con_selector_objeto(self):
        _escribir(self.tmp.name, "index.html", PAGINA)
        acciones = [
            {"click": {"selector": "#b"}},
            {"assert_text": {"selector": "#out", "texto": "cambiado"}},
        ]
        salida = self.mod._h_ui_web({
            "archivo": "index.html",
            "acciones": json.dumps(acciones),
        })
        self.assertIn("OK UI web", salida)
        self.assertIn("assert_text", salida)

    def test_detecta_error_de_consola(self):
        _escribir(self.tmp.name, "index.html",
                  "<!doctype html><title>x</title>"
                  "<script>console.error('boom de prueba');</script>")
        salida = self.mod._h_ui_web({
            "archivo": "index.html",
            "acciones": json.dumps([{"assert_no_console_errors": True}]),
        })
        self.assertIn("FALLÓ", salida)
        self.assertIn("boom de prueba", salida)

    def test_auto_ignora_tablero_y_pulsa_boton_real(self):
        _escribir(self.tmp.name, "index.html", """<!doctype html>
<html><head><meta charset="utf-8"><title>Tablero</title></head>
<body>
  <div id="tablero" role="grid">
    <div role="button" data-sq="a8">A8</div>
    <div role="button" data-sq="a7">A7</div>
  </div>
  <button id="real">Real</button>
  <p id="out">inicio</p>
  <script>
    document.getElementById("real").onclick = function () {
      document.getElementById("out").textContent = "real";
    };
  </script>
</body></html>""")
        salida = self.mod._h_ui_web({"archivo": "index.html"})
        self.assertIn("OK UI web", salida)
        self.assertIn("auto:click", salida)
        self.assertNotIn("ERROR auto:click", salida)

    def test_capturar_pagina_usa_playwright(self):
        _escribir(self.tmp.name, "index.html", PAGINA)
        from services.tools import catalogo
        with patch("services.tools.navegador._analizar", return_value=[]):
            salida = catalogo._h_capturar_pagina({
                "archivo": "index.html", "pregunta": "¿Se ve?"})
        self.assertIn("UI web", salida)
        self.assertIn("Capturas:", salida)
        self.assertNotIn("no pude tomar la captura", salida)

    def test_archivo_inexistente(self):
        salida = self.mod._h_ui_web({"archivo": "no-existe.html"})
        self.assertIn("ERROR", salida)
