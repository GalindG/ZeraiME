from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from services.control_entrega import comprobar_entrega


class ControlEntrega(TestCase):
    def test_repetir_fallo_no_descarta_el_programa(self):
        with TemporaryDirectory() as td, patch("services.pruebas_calculo.rust") as ejecutar:
            ejecutar.return_value = {"4+7":{"ok":False, "salida":"12"}}
            resultado, estado = comprobar_entrega(
                Path(td),"main.rs","fn main() {}", "", lambda *a:"", False,
                lambda *a:True, None, "rustc", None)
            self.assertEqual(resultado, "fn main() {}")
            self.assertIn("(1)", estado)
            self.assertGreater(ejecutar.call_count, 1)
            self.assertEqual(next(Path(td).glob("tests/*/*.original.txt")).read_text(), resultado)

    def test_reparar_y_volver_a_ejecutar_todos_los_casos(self):
        with TemporaryDirectory() as td, patch("services.pruebas_calculo.rust") as ejecutar, \
                patch("services.entrega_directa.reparar_rust", return_value=("corregido", "")):
            ejecutar.side_effect = [{"4+7":{"ok":False, "salida":"12"}},{"4+7":{"ok":True,"salida":"11"}}]
            resultado, estado = comprobar_entrega(
                Path(td), "main.rs", "original", "", lambda *a:"\x60\x60\x60rust\ncorregido\n\x60\x60\x60", False,
                lambda *a:True, None, "rustc", None)
            self.assertEqual(resultado,"corregido")
            self.assertEqual(ejecutar.call_args_list[0].args[1], ejecutar.call_args_list[1].args[1])
            self.assertEqual(len(list(Path(td).glob("tests/*/main.rs.*.json"))), 2)
