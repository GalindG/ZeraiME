import os
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


def _cmd(code):
    if os.name == "nt":
        return f'& "{sys.executable}" -c "{code}"'
    return f'"{sys.executable}" -c "{code}"'


def _escribir(raiz, rel, texto=""):
    ruta = os.path.join(raiz, rel.replace("/", os.sep))
    os.makedirs(os.path.dirname(ruta) or raiz, exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(texto)


class ResumenTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.pruebas", cls)

    def test_pytest(self):
        d = self.mod.resumir_salida(
            "FAILED tests/test_x.py::test_a\n2 passed, 1 failed in 0.2s", 1)
        self.assertEqual(d["marco"], "pytest")
        self.assertEqual((d["passed"], d["failed"]), (2, 1))
        self.assertFalse(d["ok"])
        self.assertTrue(d["fallos"])

    def test_unittest(self):
        d = self.mod.resumir_salida(
            "Ran 3 tests in 0.1s\n\nFAILED (failures=1, errors=0)", 1)
        self.assertEqual(d["marco"], "unittest")
        self.assertEqual(d["total"], 3)
        self.assertEqual(d["failed"], 1)

    def test_zero_tests_or_all_skipped_is_not_a_successful_verification(self):
        for text in ('Ran 0 tests in 0.0s\nOK', 'Ran 2 tests in 0.0s\nOK (skipped=2)'):
            result = self.mod.resumir_salida(text, 0)
            self.assertFalse(result['ok'])
            self.assertEqual(result['passed'], 0)

    def test_skipped_tests_are_reported_separately(self):
        result = self.mod.resumir_salida('Ran 3 tests in 0.1s\nOK (skipped=1)', 0)
        self.assertEqual(result['passed'], 2)
        self.assertEqual(result['skipped'], 1)

    def test_jest(self):
        d = self.mod.resumir_salida(
            "Tests: 1 failed, 4 passed, 5 total", 1)
        self.assertEqual(d["marco"], "jest/vitest")
        self.assertEqual((d["passed"], d["failed"]), (4, 1))

    def test_cargo(self):
        d = self.mod.resumir_salida(
            "test result: FAILED. 2 passed; 1 failed; 0 ignored", 101)
        self.assertEqual(d["marco"], "cargo")
        self.assertEqual((d["passed"], d["failed"]), (2, 1))

    def test_dotnet(self):
        d = self.mod.resumir_salida(
            "Passed!  - Failed: 0, Passed: 5, Skipped: 0, Total: 5", 0)
        self.assertEqual(d["marco"], "dotnet")
        self.assertEqual(d["passed"], 5)
        self.assertTrue(d["ok"])

    def test_go(self):
        d = self.mod.resumir_salida("--- FAIL: TestX\nFAIL\tpkg\t0.1s", 1)
        self.assertEqual(d["marco"], "go")
        self.assertFalse(d["ok"])

    def test_exito_sin_marco(self):
        d = self.mod.resumir_salida("todo bien", 0)
        self.assertEqual(d["marco"], "comando")
        self.assertTrue(d["ok"])


class ProbarHandlerTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.pruebas", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch = patch("utils.workspace.ruta_base",
                           return_value=self.tmp.name)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_comando_explicito_ok(self):
        salida = self.mod._h_probar({"comando": _cmd("print('ok')")})
        self.assertIn("OK", salida)
        self.assertIn("exit 0", salida)

    def test_comando_explicito_falla(self):
        salida = self.mod._h_probar({
            "comando": _cmd("raise SystemExit(2)")})
        self.assertIn("FALLÓ", salida)
        self.assertIn("exit 2", salida)

    def test_proyecto_python_usa_unittest_si_no_hay_pytest(self):
        _escribir(self.tmp.name, "main.py", "print('hola')")
        _escribir(self.tmp.name, "tests/__init__.py", "")
        _escribir(self.tmp.name, "tests/test_ok.py", (
            "import unittest\n"
            "class T(unittest.TestCase):\n"
            "    def test_ok(self):\n"
            "        self.assertTrue(True)\n"))
        salida = self.mod._h_probar({})
        self.assertIn("OK", salida)
        self.assertIn("unittest", salida)

    def test_sin_tests_web_sugiere_ui_web(self):
        _escribir(self.tmp.name, "index.html", "<h1>Hola</h1>")
        salida = self.mod._h_probar({})
        self.assertIn("ui_web", salida)
