import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from services import quality_rules, quality_gate, docker_control

HTML_ROTO = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>T</title></head>
<body>
<div class="board">
<div class="cell" id="cell1"></div>
<div class="cell" id="cell2"></div>
<div class="cell" id="cell3"></div>
</div>
<script>
let board = ['', '', ''];
let currentPlayer = 'X';
function handleClick(event) {
  const cell = event.target;
  const cellIndex = cell.id.charAt(cell.id.length - 1);
  board[cellIndex] = currentPlayer;
  cell.textContent = currentPlayer;
}
</script>
</body></html>
"""


class QualityRulesTests(TestCase):
    def test_repara_handler_sin_enlazar_e_indice_de_texto(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "juego.html").write_text(HTML_ROTO, encoding="utf-8")
            reps = quality_rules.reparar(root)
            self.assertTrue(reps, "debe proponer al menos una reparación")
            texto = (root / "juego.html").read_text(encoding="utf-8")
            self.assertIn("addEventListener('click', handleClick)", texto)
            self.assertIn("Number(", texto)
            self.assertIn("- 1", texto)

    def test_no_duplica_listener_si_ya_enlazado(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            enlazado = HTML_ROTO.replace(
                "</script>",
                "document.querySelectorAll('.cell').forEach(function(el){"
                "el.addEventListener('click', handleClick);});\n</script>")
            (root / "juego.html").write_text(enlazado, encoding="utf-8")
            reps = quality_rules.reparar(root)
            self.assertFalse([r for r in reps if "enlazar" in r["descripcion"]])
            texto = (root / "juego.html").read_text(encoding="utf-8")
            self.assertEqual(texto.count("addEventListener('click', handleClick)"), 1)


class QualityGateTests(TestCase):
    def test_parseo_marcador(self):
        salida = ("ruido\n" + quality_gate.MARCA + "\n" +
                  json.dumps({"ok": True, "problemas": []}) + "\n" +
                  quality_gate.FIN + "\nmas ruido")
        datos = quality_gate._parsear(salida)
        self.assertIsNotNone(datos)
        self.assertTrue(datos["ok"])

    def test_parseo_sin_marcador_devuelve_none(self):
        self.assertIsNone(quality_gate._parsear("solo texto"))

    def test_fallback_host_detecta_html_roto(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "juego.html").write_text(HTML_ROTO, encoding="utf-8")
            datos = quality_gate._fallback_host(root, ["juego.html"], "fast")
            self.assertFalse(datos["ok"])
            self.assertTrue(datos["problemas"])

    def test_fallback_host_no_revisa_html_ajeno_al_archivo_actual(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "registro.ps1").write_text("$ErrorActionPreference = 'Stop'\n",
                                               encoding="utf-8")
            (root / "Viejo.html").write_text(HTML_ROTO, encoding="utf-8")
            datos = quality_gate._fallback_host(root, ["registro.ps1"], "fast")
            self.assertTrue(datos["ok"])
            self.assertFalse(any("Viejo.html" in p for p in datos["problemas"]))


class DockerControlTests(TestCase):
    def test_asegurar_docker_ya_disponible(self):
        with patch.object(docker_control, "docker_disponible", return_value=True):
            self.assertTrue(docker_control.asegurar_docker(timeout=1))

    def test_asegurar_docker_no_arranca(self):
        with patch.object(docker_control, "docker_disponible", return_value=False), \
             patch.object(docker_control, "_iniciar_desktop", return_value=False):
            self.assertFalse(docker_control.asegurar_docker(timeout=1))
