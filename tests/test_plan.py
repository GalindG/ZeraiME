from unittest import TestCase

from .helpers import importar


class PlanTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.plan", cls).Plan

    def test_actualizar_conserva_hechos_y_pendientes(self):
        p = self.mod()
        p.crear("a; b; c")
        self.assertTrue(p.marcar("a"))
        p.actualizar("a; b; d")
        textos = [it["texto"] for it in p.items]
        self.assertEqual(textos, ["a", "b", "c", "d"])
        hechos = {it["texto"]: it["hecho"] for it in p.items}
        self.assertTrue(hechos["a"])
        self.assertFalse(hechos["b"])
        self.assertFalse(hechos["d"])

    def test_actualizar_marca_hecho_si_llega_con_x(self):
        p = self.mod()
        p.crear("a; b")
        p.actualizar("[x] a; b")
        self.assertTrue(p.items[0]["hecho"])

    def test_reemplazar_y_eliminar(self):
        p = self.mod()
        p.crear("a; b")
        p.reemplazar("x")
        self.assertEqual([it["texto"] for it in p.items], ["x"])
        p.eliminar()
        self.assertEqual(p.items, [])

    def test_dict_roundtrip(self):
        p = self.mod()
        p.crear([{"texto": "a", "hecho": True},
                 {"texto": "b", "hecho": False}])
        q = self.mod.from_dict(p.to_dict())
        self.assertEqual(q.items, p.items)
        self.assertEqual(p.to_dict()["pendientes"], 1)


class ToolResultadoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = importar("services.tools.bucle", cls)

    def test_ejecutar_con_exit_no_es_ok(self):
        self.assertFalse(self.mod._tool_resultado_ok(
            "ejecutar", "exit 1 · 0.2s · cwd: x"))
        self.assertTrue(self.mod._tool_resultado_ok(
            "ejecutar", "exit 0 · 0.2s · cwd: x"))
        self.assertFalse(self.mod._tool_resultado_ok(
            "ejecutar", "TIMEOUT · 1s · cwd: x"))

    def test_ui_web_fallo_no_es_ok(self):
        self.assertFalse(self.mod._tool_resultado_ok(
            "ui_web", "FALLÓ UI web · 3 paso(s)"))
        self.assertTrue(self.mod._tool_resultado_ok(
            "ui_web", "OK UI web · 3 paso(s)"))
        self.assertFalse(self.mod._tool_resultado_ok(
            "probar", "FALLÓ · pytest · exit 1"))


class PlanTipadoTests(TestCase):
    def test_lista_serializada_y_transiciones(self):
        from services.tools.plan import Plan

        plan = Plan.from_dict('["Crear index.html", "Probar la UI"]')
        self.assertEqual([it["id"] for it in plan.items], [1, 2])
        self.assertFalse(plan.transicion(1, "hecho", "creacion")[0])
        self.assertTrue(plan.transicion(1, "en_progreso", "creacion")[0])
        evidencia = {"ruta": "index.html"}
        self.assertTrue(plan.transicion(1, "hecho", "creacion", evidencia)[0])
        self.assertEqual(plan.items[0]["evidencia"], evidencia)
        self.assertIn("[x] 1. Crear index.html", plan.texto())
