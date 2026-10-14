from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class FetcherTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fetcher = importar("services.websearch.fetcher", cls)

    def test_dominio_bloqueado_devuelve_none(self):
        with patch.object(self.fetcher, "_descargar_http") as http:
            self.assertIsNone(
                self.fetcher.descargar("https://www.linkedin.com/in/x")
            )
        http.assert_not_called()

    def test_sin_http_y_sin_js_devuelve_none(self):
        with patch.object(self.fetcher, "_descargar_http", return_value=""):
            self.assertIsNone(
                self.fetcher.descargar("https://example.com/x", permitir_js=False)
            )

    def test_extrae_texto_de_html(self):
        html = (
            "<html><body><article>"
            + ("Texto principal de la noticia sobre Torreón. " * 20)
            + "</article></body></html>"
        )
        with patch.object(self.fetcher, "_descargar_http", return_value=html):
            texto = self.fetcher.descargar(
                "https://example.com/noticia", permitir_js=False
            )
        self.assertIsNotNone(texto)
        self.assertIn("Torreón", texto)

    def test_texto_corto_usa_fallback_js(self):
        html_js = (
            "<html><body><article>"
            + ("Contenido renderizado por JavaScript en detalle. " * 20)
            + "</article></body></html>"
        )
        with patch.object(self.fetcher, "_descargar_http", return_value="<html></html>"), \
             patch.object(self.fetcher.Navegador, "render",
                          return_value=html_js) as render:
            texto = self.fetcher.descargar("https://example.com/js")
        render.assert_called_once()
        self.assertIsNotNone(texto)
        self.assertIn("JavaScript", texto)

    def test_cerrar_navegador_no_lanza_sin_arrancar(self):
        self.fetcher.cerrar_navegador()

    def test_render_devuelve_vacio_si_playwright_falla(self):
        with patch.object(
            self.fetcher.Navegador, "_render",
            side_effect=RuntimeError("sin playwright"),
        ):
            self.assertEqual(self.fetcher.Navegador.render("https://example.com"), "")
