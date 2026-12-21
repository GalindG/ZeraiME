import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from services.pruebas_web import evaluar, explorar, revisar, validar


class Plan(unittest.TestCase):
    def test_rechaza_acciones_y_planes_sin_asercion(self):
        for plan in (
            [],
            [[["click", "#x"]]],
            [[["eval", "x"], ["count", "a", "1"]]],
            [[["text", "#x", 1]]],
        ):
            with self.assertRaises(ValueError):
                validar(plan)


class Navegador(unittest.TestCase):
    def setUp(self):
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError:
            self.skipTest("Falta Playwright")
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        try:
            self.browser = pw.chromium.launch(
                channel="msedge" if os.name == "nt" else None, chromium_sandbox=True
            )
        except Error as exc:
            self.skipTest(str(exc))
        self.addCleanup(self.browser.close)

    def test_descubre_dinamicos_y_errores(self):
        html = """<button onclick="document.getElementById('b').hidden=false">Mostrar</button>
        <button hidden id=b onclick="throw Error('fallo')">Más</button>
        <button>Sin acción</button>"""
        datos = {n: e for n, e, _ in explorar(self.browser, html)}
        self.assertEqual(
            datos,
            {
                "Mostrar": "efecto",
                "Más": "error",
                "Sin acción": "sin cambio observable",
            },
        )

    def test_recarga_y_aislamiento(self):
        html = """<button onclick="localStorage.x='1'">X</button><p></p>
        <script>document.querySelector('p').textContent=localStorage.x||'0'</script>"""
        plan = [
            [["click", "button"], ["reload"], ["text", "p", "1"]],
            [["text", "p", "0"]],
        ]
        self.assertEqual(evaluar(self.browser, html, plan), [])


class Reparacion(unittest.TestCase):
    def test_no_acepta_regresiones_y_continua(self):
        import json
        from unittest.mock import Mock, patch

        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            self.skipTest("Falta Playwright")
        html = "<script>inicial()</script>"
        bien = lambda n: [n, "efecto", ""]
        mal = lambda n: [n, "error", "fallo"]
        pasos = [
            [mal("A"), mal("B"), bien("C")],
            [bien("A"), mal("B"), bien("C")],
            [bien("A"), bien("B"), mal("C")],
            [bien("A"), bien("B"), bien("C")],
        ]
        modelo = Mock(
            side_effect=[
                "```js\n" + n + "()\n```" for n in ("primero", "regresion", "ultimo")
            ]
        )
        with (
            TemporaryDirectory() as td,
            patch("playwright.sync_api.sync_playwright"),
            patch("services.pruebas_web.explorar", side_effect=pasos),
        ):
            salida, _estado = revisar(Path(td), html, "pedido", modelo, False, None)
            self.assertIn("ultimo()", salida)
            self.assertIn("primero()", modelo.call_args.args[1])
            self.assertNotIn("regresion()", modelo.call_args.args[1])
            informe = json.loads(
                Path(td, "tests/resultado-web-0.json").read_text(encoding="utf8")
            )
            self.assertFalse(informe["fallos_finales"])
