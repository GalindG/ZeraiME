"""Pruebas del lector de Google IA / Modo IA."""
from unittest import TestCase
from unittest.mock import patch

from services import investigacion as inv


class _Page:
    def __init__(self, texto=""):
        self._texto = texto
        self.clicks = 0

    def evaluate(self, js):
        if "const labels" in js and "modo ia" in js.lower():
            self.clicks += 1
            return True
        if "AI Overview" in js or "Vista general" in js:
            return self._texto
        return False

    def wait_for_timeout(self, _ms):
        pass


class _Context:
    def __init__(self, pages):
        self.pages = list(pages)

    def close(self):
        pass


class GoogleAITests(TestCase):
    def test_lee_el_texto_estable(self):
        texto = "Firefox usa Gecko y no Chromium. " * 10
        pagina = _Page(texto)
        with patch.object(inv, "_expandir_resumen_ia"):
            leido = inv._leer_texto_ia_estable(pagina, timeout=1.0)
        self.assertEqual(leido, texto)

    def test_abre_modo_ia_cuando_no_hay_bloque(self):
        pagina = _Page("")
        contexto = _Context([pagina])
        with patch.object(inv, "_texto_resumen_ia", return_value=""):
            resultado = inv._abrir_modo_ia(pagina, contexto)
        self.assertIs(resultado, pagina)
        self.assertEqual(pagina.clicks, 1)

    def test_usa_pestana_nueva_de_modo_ia(self):
        original = _Page("")
        nueva = _Page("respuesta de modo IA")
        contexto = _Context([original])

        def evaluar(js):
            if "modo ia" in js.lower():
                contexto.pages.append(nueva)
                return True
            return ""

        original.evaluate = evaluar
        resultado = inv._abrir_modo_ia(original, contexto)
        self.assertIs(resultado, nueva)

    def test_buscar_resumen_reintenta_modo_ia(self):
        pagina = _Page("")
        contexto = _Context([pagina])
        texto = "Google IA: Firefox usa Gecko por decisiones tecnicas y de gobernanza. " * 3
        with patch.object(inv, "_lanzar", return_value=contexto), \
                patch.object(inv, "_buscar", return_value=pagina), \
                patch.object(inv, "_es_captcha", return_value=False), \
                patch.object(inv, "_leer_texto_ia_estable", side_effect=["", texto]), \
                patch.object(inv, "_abrir_modo_ia", return_value=pagina), \
                patch.object(inv, "time") as reloj:
            resultado = inv.buscar_resumen_google("Firefox y Chromium")
        self.assertEqual(resultado.strip(), texto.strip())
        self.assertTrue(reloj.sleep.called)
