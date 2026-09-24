from unittest import TestCase

from .helpers import importar


class TooltipTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("view.tooltip", cls)

    def test_reutiliza_mismo_tooltip(self):
        class FalsoWidget:
            def __init__(self):
                self.binds = []

            def bind(self, *args, **kwargs):
                self.binds.append(args)

        widget = FalsoWidget()
        primero = self.mod.aplicar(widget, "uno")
        segundo = self.mod.aplicar(widget, "dos")

        self.assertIs(primero, segundo)
        self.assertEqual(primero.texto, "dos")
        self.assertEqual(len(widget.binds), 3)

    def test_widgets_distintos_tooltips_distintos(self):
        class FalsoWidget:
            def bind(self, *args, **kwargs):
                pass

        a = self.mod.aplicar(FalsoWidget(), "a")
        b = self.mod.aplicar(FalsoWidget(), "b")
        self.assertIsNot(a, b)
