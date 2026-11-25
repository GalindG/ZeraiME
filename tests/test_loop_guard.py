import unittest

from model.agent_loop_settings import DEFAULTS
from services.tools.loop_guard import Accion, LoopGuard, firma


class LoopGuardTests(unittest.TestCase):
    def test_periodos_y_repeticiones(self):
        for periodo in (1, 2, 3):
            with self.subTest(periodo=periodo):
                guard = LoopGuard(DEFAULTS)
                patron = [Accion(nombre, {}) for nombre in ("leer", "ejecutar", "listar")[:periodo]]
                decisiones = [guard.observar(paso, [accion])
                             for paso, accion in enumerate(patron * 3, 1)]
                self.assertEqual(next(d for d in decisiones if d).nivel, 1)
                self.assertIn(str(periodo), guard._patron()[0])
        self.assertEqual(firma("editar", {"nuevo": "v23"}), firma("editar", {"nuevo": "v24"}))

    def test_error_progreso_y_restriccion(self):
        guard = LoopGuard(DEFAULTS)
        for paso in range(1, 4):
            accion = Accion("ejecutar", {"comando": ("ls", "pwd", "whoami")[paso - 1]},
                            "No se encontró el archivo", True)
            decision = guard.observar(paso, [accion])
        self.assertIn("Mismo error", decision.motivo)
        for paso in range(4, 7):
            decision = guard.observar(paso, [accion])
        self.assertEqual(decision.nivel, 2)
        self.assertEqual(guard.restringida(7), "ejecutar")
        self.assertFalse(guard.restringida(11))
        guard.observar(8, [Accion("crear", {})], progreso=True)
        self.assertIsNone(guard.decision)
        self.assertTrue(guard.bloquear_escritura)

    def test_similitud_y_ausencia_de_avance(self):
        guard = LoopGuard(DEFAULTS)
        for paso, sufijo in enumerate(("actor", "autor", "actriz"), 1):
            decision = guard.observar(paso, [Accion("buscar", {"patron": "componente principal " + sufijo})])
        self.assertIn("Variaciones", decision.motivo)
        guard = LoopGuard(DEFAULTS)
        for paso in range(1, 9):
            decision = guard.observar(paso, [Accion(str(paso), {})], construccion=True)
        self.assertIn("Falta de avance", decision.motivo)
        for paso in range(9, 20):
            decision = guard.observar(paso, [Accion("leer", {})])
        self.assertEqual(decision.nivel, 3)
