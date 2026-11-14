import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services import subagents
from services.generation import ResultadoGeneracion


class FakeAPI:
    def __init__(self, *a, **k):
        self.n = 0

    def invoke(self, mensajes):
        self.n += 1
        if self.n == 1:
            return ResultadoGeneracion("", tool_calls=[{
                "id": "c1", "type": "function",
                "function": {"name": "leer", "arguments": json.dumps(
                    {"nombre": "demo.py"})}}])
        return ResultadoGeneracion("Hallazgos: demo.py existe. Riesgo: ninguno.")


class SubagentTests(TestCase):
    def test_explorador_usa_solo_lectura(self):
        with tempfile.TemporaryDirectory() as td:
            Path(td, "demo.py").write_text("valor = 1\n", encoding="utf-8")
            with patch("utils.workspace.ruta_base", return_value=td), \
                    patch.object(subagents, "_api_activa", return_value=True), \
                    patch.object(subagents, "_perfil", return_value={
                        "api_key": "x", "base_url": "https://x/v1",
                        "modelo_codigo": "m", "max_tokens": 1000,
                        "context_window": 100000}), \
                    patch("services.api_client.ClienteAPIOnline", FakeAPI):
                res = subagents.ejecutar("explorador", "lee demo.py",
                                         ["demo.py"], max_pasos=2)
            self.assertTrue(res["ok"], res)
            self.assertIn("demo.py", res["resumen"])

    def test_rol_desconocido(self):
        res = subagents.ejecutar("root", "haz algo")
        self.assertFalse(res["ok"])
        self.assertIn("Rol desconocido", res["error"])
