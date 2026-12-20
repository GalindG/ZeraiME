from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from services import edicion_estatica, session_checkpoint
from services.run_context import RunContext, usar
from services.tools import bucle, cache_proyecto


class EdicionEstaticaTests(TestCase):
    def test_gate_local_no_escribe_bytecode_en_el_proyecto(self):
        from services.quality_gate import _fallback_host
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "dato.py").write_text("raise RuntimeError")
            self.assertTrue(_fallback_host(root, ["dato.py"], "fast")["ok"])
            self.assertFalse((root / "__pycache__").exists())
            (root / "dato.py").write_text("return 1")
            self.assertFalse(_fallback_host(root, ["dato.py"], "fast")["ok"])

    def test_restriccion_explicita(self):
        for texto in ("Sin terminal.", "No ejecutes el código", "No uses la consola", "Do not run tests"):
            self.assertTrue(edicion_estatica.sin_terminal(texto))
        for texto in ("Abre la terminal", "Prueba la función", "No uses la API", "Sin red",
                      "Anteriormente sin terminal. Petición actual:\nEjecuta las pruebas"):
            self.assertFalse(edicion_estatica.sin_terminal(texto))

    def test_compila_sin_importar_ni_crear_cache(self):
        with tempfile.TemporaryDirectory() as td:
            ruta = str(Path(td, "x.py"))
            self.assertTrue(edicion_estatica.revisar(ruta, "raise RuntimeError")[0])
            self.assertFalse(edicion_estatica.revisar(ruta, "return 1")[0])
            self.assertEqual(list(Path(td).iterdir()), [])

    def test_no_invoca_comandos_ni_gate_incluso_si_lo_pide_el_modelo(self):
        with tempfile.TemporaryDirectory() as td, patch("utils.workspace.ruta_base", return_value=td):
            ctx = RunContext.crear(cache_proyecto.nueva_sesion(), td, {})
            turns = iter(["[TOOL: crear | archivo: extra.txt | contenido: texto]",
                          "[TOOL: ejecutar | comando: python dato.py]",
                          "[TOOL: crear | archivo: dato.py | contenido: n = 1]", "Listo"])
            with usar(ctx), patch("services.tools.ejecutar.ejecutar_sync") as ejecutar, patch(
                    "services.quality_gate.verificar_tras_escritura") as pre, patch.object(
                    bucle, "_puerta_de_calidad", return_value=[]) as gate:
                result = bucle.ejecutar_tarea([], lambda _: next(turns, "Fin"),
                    objetivo="Crea dato.py sin terminal. Solo modifica los archivos solicitados.",
                    es_codigo=True, max_pasos=5)
                ejecutar.assert_not_called()
                pre.assert_not_called()
                gate.assert_not_called()
                self.assertEqual(Path(td, "dato.py").read_text().strip(), "n = 1")
                self.assertFalse(Path(td, "extra.txt").exists())
                self.assertIn("pendiente", result["respuesta"])
                self.assertEqual(session_checkpoint.cargar()["estado"], "pendiente")

    def test_cierra_tras_el_ultimo_modulo_y_no_antes(self):
        with tempfile.TemporaryDirectory() as td, patch("utils.workspace.ruta_base", return_value=td):
            ctx = RunContext.crear(cache_proyecto.nueva_sesion(), td, {})
            turns = iter(["[TOOL: crear | archivo: base.py | contenido: n = 1]",
                          "[TOOL: crear | archivo: app.py | contenido: import base]"])
            with usar(ctx):
                result = bucle.ejecutar_tarea([], lambda _: next(turns, "Fin"),
                    objetivo="Crea base.py y app.py sin terminal. Solo modifica los archivos solicitados.",
                    es_codigo=True, max_pasos=5)
                self.assertEqual(result["pasos"], 2)
                self.assertEqual(set(result["archivos"]), {"base.py", "app.py"})
                self.assertIn("pendiente", result["respuesta"])
