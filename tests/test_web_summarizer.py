import json
import tempfile
from pathlib import Path
from unittest import TestCase

from services.web_summarizer import WebSummarizer


class WebSummarizerTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.llamadas = []

    def _extraer(self, texto, objetivo, max_palabras):
        self.llamadas.append((texto, objetivo, max_palabras))
        return ("EXTRACTO:\nDato útil con 2004 y Windows Vista.\n"
                "CONTRADICCIONES:\nninguna\nPENDIENTES:\nconfirmar fecha")

    def test_guarda_texto_completo_y_solo_devuelve_extracto(self):
        resumen = WebSummarizer(
            workspace=self.tmp.name, objetivo="historia",
            extraer_cb=self._extraer)
        resultado = resumen.extraer("https://example.com/a", texto="x" * 20000,
                                    titulo="Fuente")
        self.assertIn("2004", resultado.extracto)
        self.assertIn("URL: https://example.com/a", resultado.para_historial())
        self.assertIn("[cache web:", resultado.para_historial())
        cache = Path(self.tmp.name) / "cache" / "web" / f"{resultado.cache_id}.txt"
        self.assertTrue(cache.is_file())
        self.assertEqual(len(cache.read_text(encoding="utf-8")), 20000)
        self.assertTrue((Path(self.tmp.name) / "cache" / "research_notes.json").is_file())

    def test_segunda_llamada_reutiliza_extracto(self):
        resumen = WebSummarizer(
            workspace=self.tmp.name, objetivo="historia",
            extraer_cb=self._extraer)
        primero = resumen.extraer("https://example.com/a", texto="texto útil",
                                  titulo="Fuente")
        segundo = resumen.extraer("https://example.com/a", texto="otro texto",
                                  titulo="Fuente")
        self.assertEqual(primero.extracto, segundo.extracto)
        self.assertEqual(len(self.llamadas), 1)

    def test_fragmenta_paginas_largas(self):
        resumen = WebSummarizer(
            workspace=self.tmp.name, objetivo="historia",
            extraer_cb=self._extraer)
        resumen.max_tokens_fragmento = 100
        resumen.extraer("https://example.com/largo",
                        texto="\n\n".join(["párrafo " + "y" * 300] * 10))
        self.assertGreaterEqual(len(self.llamadas), 2)

    def test_notas_compactas_sobreviven_en_notas_json(self):
        resumen = WebSummarizer(
            workspace=self.tmp.name, objetivo="historia",
            extraer_cb=self._extraer)
        resumen.extraer("https://example.com/a", texto="texto", titulo="Fuente")
        notas = json.loads((Path(self.tmp.name) / "cache" / "notas.json")
                           .read_text(encoding="utf-8"))
        self.assertIn("research_notes", notas)
        self.assertIn("https://example.com/a", notas["research_notes"]["valor"])
