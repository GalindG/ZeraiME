import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from services.tools.patch import _h_patch, aplicar_patch


class PatchTests(TestCase):
    def test_reemplaza_y_agrega_lineas(self):
        original = "uno\ndos\ntres\n"
        parche = (
            "--- a/demo.txt\n"
            "+++ b/demo.txt\n"
            "@@ -2,1 +2,1 @@\n"
            "-dos\n"
            "+DOS\n"
            "@@ -3,1 +3,2 @@\n"
            " tres\n"
            "+cuatro\n"
        )
        nuevo, cambios = aplicar_patch(original, parche)
        self.assertEqual(cambios, 2)
        self.assertEqual(nuevo, "uno\nDOS\ntres\ncuatro\n")

    def test_no_aplica_si_no_coincide(self):
        with self.assertRaises(ValueError):
            aplicar_patch("uno\ndos\n", "@@ -2,1 +2,1 @@\n-OTRA\n+dos\n")

    def test_handler_guarda_en_workspace(self):
        with tempfile.TemporaryDirectory() as td, \
                patch("utils.workspace.ruta_base", return_value=td):
            Path(td, "demo.txt").write_text("uno\ndos\n", encoding="utf-8")
            r = _h_patch({"nombre": "demo.txt",
                          "patch": "@@ -2,1 +2,1 @@\n-dos\n+DOS\n"})
            self.assertIn("OK demo.txt", r)
            self.assertEqual(Path(td, "demo.txt").read_text(encoding="utf-8"),
                             "uno\nDOS\n")
