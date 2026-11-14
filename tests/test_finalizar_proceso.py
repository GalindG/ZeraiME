"""El cierre de procesos nunca debe matar al propio agente."""

import os
from unittest import TestCase

from services.tools.catalogo import _h_finalizar_proceso


class FinalizarProcesoTests(TestCase):
    def test_no_cierra_el_propio_proceso(self):
        resultado = _h_finalizar_proceso({"pid": os.getpid()})
        self.assertIn("propio agente", resultado)
