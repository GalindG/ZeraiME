import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.run_context import RunContext, usar
from services.tools.ejecutar import _h_ejecutar, ejecutar_sync, escritura_directa


class EjecucionAgenteTests(unittest.TestCase):
    def test_detecta_escritura_directa_y_admite_verificacion(self):
        self.assertTrue(escritura_directa("echo hola >> notas.txt"))
        self.assertTrue(escritura_directa('Set-Content -Path "una nota.txt" -Value hola'))
        self.assertTrue(escritura_directa("python -c \"Path('a').write_text('x')\""))
        self.assertFalse(escritura_directa("python -m unittest"))
        self.assertFalse(escritura_directa('echo "9 > 1"'))
        self.assertFalse(escritura_directa("programa 2>nul"))
        with patch("services.tools.ejecutar.ejecutar_sync") as ejecutar:
            salida = _h_ejecutar({"comando": "echo hola > archivo.txt", "_bloquear_escritura": True})
            self.assertIn("crear", salida)
            self.assertEqual(salida.datos["codigo"], "escritura_shell")
            ejecutar.assert_not_called()

    def test_python_utf8_cwd_y_recorte_en_bytes(self):
        with tempfile.TemporaryDirectory() as carpeta, patch("services.confirmaciones.autorizar", return_value=True):
            proyecto = Path(carpeta) / "proyecto con espacios"
            proyecto.mkdir()
            script = proyecto / "test_notas.py"
            script.write_text("print('ñ' * 50)\n", encoding="utf-8")
            cfg = {"agente": {"loop_guard": {"salida_bytes": 20}}}
            with usar(RunContext("ejecutar", carpeta, json.dumps(cfg))):
                salida = ejecutar_sync("test_notas.py", cwd=str(proyecto), interprete="python")
                self.assertTrue(salida["ok"], salida)
                self.assertEqual(salida["exit_code"], salida["exit"])
                self.assertEqual(Path(salida["cwd"]), proyecto)
                self.assertIn("omitidos", salida["stdout"])
                self.assertGreaterEqual(salida["truncado_bytes"], 80)
                temporal = ejecutar_sync("print('niño')", cwd=str(proyecto), interprete="python")
                self.assertEqual(temporal["stdout"].strip(), "niño")
