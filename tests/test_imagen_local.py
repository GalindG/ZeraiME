import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from services import politica_pruebas as politica
from services import quality_gate


class Imagen(unittest.TestCase):
    def test_solo_integra_la_funcion_que_fallo(self):
        from services.revision_aislada import integrar_funcion

        original = "class Objeto:\n    def suma(self, x: int) -> int:\n        return x+2\n\na=Objeto()\n"
        propuesta = "def suma(self, x: int) -> int:\n    return x+1\n\ndef test_extra(): pass\ntest_extra()\n"
        informe = "Hypothesis archivo.py: Objeto.suma:3 AssertionError"
        self.assertEqual(
            integrar_funcion(original, propuesta, informe),
            original.replace("x+2", "x+1"),
        )
        self.assertFalse(
            integrar_funcion(original, propuesta.replace("x: int", "x"), informe)
        )

    def test_ia_solo_si_se_piden(self):
        for pedido in (
            "Haz una aplicación",
            "sin pruebas",
            "no generes tests",
            "carpeta de prueba",
        ):
            self.assertFalse(politica.solicitaron_pruebas(pedido))
        for pedido in ("incluye tests", "escribe pruebas unitarias"):
            self.assertTrue(politica.solicitaron_pruebas(pedido))
        self.assertTrue(politica.archivo_pruebas("tests/a.py"))
        self.assertFalse(politica.archivo_pruebas("latest.py"))

    def test_contenedor_sin_red(self):
        informe = '__ZERAI_QUALITY__\n{"ok":true,"pasos":[]}\n__ZERAI_END__'
        with (
            patch.object(quality_gate, "imagen_instalada", return_value=True),
            patch.object(
                quality_gate.docker_control, "docker_disponible", return_value=True
            ),
            patch.object(
                quality_gate.docker_control,
                "ejecutar_docker",
                return_value=subprocess.CompletedProcess([], 0, informe, ""),
            ) as lanzar,
        ):
            datos = quality_gate._ejecutar_contenedor(Path.cwd(), ["a.py"], "complete")
            cmd = lanzar.call_args.args[0]
            self.assertEqual(cmd[cmd.index("--network") + 1], "none")
            self.assertIn("--pull=never", cmd)
            self.assertIn("--read-only", cmd)
            self.assertIn("/workspace/a.py", cmd)
            self.assertTrue(datos["docker"])

    def test_reparacion_no_cambia_original_hasta_validar(self):
        from services.revision_aislada import revisar
        from services.run_context import RunContext, usar

        mal = {
            "docker": True,
            "ok": False,
            "pasos": [{"ok": False}],
            "problemas": ["f:2 división por cero"],
        }
        bien = {
            "docker": True,
            "ok": True,
            "pasos": [{"nombre": "Hypothesis", "ok": True}],
        }

        def generar(orden, material, remoto):
            self.assertIn("f:2", material)
            self.assertFalse(remoto)
            return "\x60\x60\x60python\ndef f(x): return 2\n\x60\x60\x60"

        with (
            TemporaryDirectory() as td,
            usar(RunContext.crear("imagen", td, {"modo_motor": "Local"})),
            patch.object(quality_gate, "gate_completo", side_effect=[mal, bien]),
        ):
            fuente, estado = revisar(
                Path(td), "ejemplo.py", "def f(x): return 2/0", "ajusta", generar, None
            )
            self.assertIn("return 2", fuente)
            self.assertNotIn("/0", fuente)
            self.assertIn("Hypothesis", estado)
            self.assertFalse((Path(td) / "ejemplo.py").exists())
