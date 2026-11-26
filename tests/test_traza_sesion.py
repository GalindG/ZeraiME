import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.context_manager import GestorContexto
from services.run_context import RunContext, usar
from services.tools.traza import Traza, resumir_parametros


class TrazaSesionTests(unittest.TestCase):
    def test_jsonl_conserva_argumentos_y_une_contexto(self):
        with tempfile.TemporaryDirectory() as carpeta, patch(
                "services.tools.traza._carpeta_trazas", return_value=carpeta), usar(
                RunContext("sesion-api", carpeta)):
            traza = Traza()
            argumentos = {"comando": 'print("ñ, 😺")\n' * 90,
                          "entorno": {"PRUEBA": "uno,dos | tres"}}
            traza.tool_inicio("ejecutar", {"comando": "normalizado"}, 1,
                              argumentos=argumentos, id_llamada="id-original")
            traza.tool_fin("ejecutar", True, "salida completa", 0.12, 1)
            gestor = GestorContexto(workspace=carpeta, session_id="sesion-api")
            gestor.traza = traza
            gestor.registrar_usage({"prompt_tokens": 200}, origen="bucle", paso=1)
            Traza().aviso("Otro turno", 2)
            archivos = list(Path(carpeta).glob("*.jsonl"))
            self.assertEqual(len(archivos), 1)
            resultado = [json.loads(l) for l in archivos[0].read_text(encoding="utf-8").splitlines()]
            self.assertEqual([e["tipo"] for e in resultado], ["tool_inicio", "tool_fin", "usage", "aviso"])
            self.assertEqual(resultado[0]["argumentos"], argumentos)
            self.assertEqual(resultado[1]["argumentos"], argumentos)
            self.assertEqual(resultado[1]["id_llamada"], "id-original")
            self.assertEqual(resultado[2]["session_id"], "sesion-api")
            self.assertIn("entorno={'PRUEBA': 'uno,dos | tres'}",
                          resumir_parametros(argumentos, limite=100))
