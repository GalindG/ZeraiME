import tempfile
import unittest
from pathlib import Path

from services.run_context import RunContext, usar
from services.tools.evidencia_plan import EvidenciasPlan, validar_html


class EvidenciaTests(unittest.TestCase):
    def test_referencias_html_y_prueba_caducada(self):
        with tempfile.TemporaryDirectory() as carpeta, usar(RunContext("evidencia", carpeta)):
            index, js = Path(carpeta) / "index.html", Path(carpeta) / "app.js"
            index.write_text('<script src="app.js?m=1"></script>', encoding="utf-8")
            self.assertIn("falta", validar_html(index))
            js.write_text("console.log('hola');", encoding="utf-8")
            self.assertFalse(validar_html(index))
            evidencias = EvidenciasPlan()
            evidencias.registrar("crear", {}, {"ruta": str(js)}, "", None, 1)
            datos = {"exit": 0, "stdout": "1 prueba aprobada"}
            evidencias.registrar("ejecutar", {"comando": "python -m unittest"}, datos, "1 prueba", None, 2)
            self.assertTrue(evidencias.buscar("verificacion", {"texto": "prueba"}, [])[0])
            js.write_text("console.log('adiós');", encoding="utf-8")
            self.assertIsNone(evidencias.buscar("verificacion", {"texto": "prueba"}, [])[0])
            self.assertIsNone(evidencias.buscar("apertura", {"texto": "abrir"}, [])[0])
