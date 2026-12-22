import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.run_context import RunContext, usar
from services.tools import bucle, modulos_web
from tests.test_agent_loop_api import FakeModelClient


class ModulosWebTests(unittest.TestCase):
    def test_plan_repetido_reanuda_por_recurso_y_lenguaje_omitido(self):
        objetivo = "Hazme en Rust un contador y un index html para abrirlo"
        html = '<!doctype html><html lang="es"><head><title>Contador</title></head><body><output>0</output><script src="contador.js"></script></body></html>'
        plan = ("plan", {"items": ["Crear index.html", "Crear contador.js"]})
        acciones = iter([("crear", {"nombre": "index.html", "contenido": html}), plan, plan])

        def elegir(paso, mensajes):
            if paso <= 3:
                return next(acciones)
            if mensajes[-1]["content"].endswith("Entrega ahora contador.js."):
                return "document.querySelector('output').value = 1;"
            if mensajes[-1]["content"].endswith("Entrega ahora main.rs."):
                return 'fn main() { println!("1"); }'
            return "Listo."

        with tempfile.TemporaryDirectory() as td, usar(RunContext("prueba-modulos", td)), patch.object(
                bucle, "_puerta_de_calidad", return_value=[]), patch.object(bucle, "QUALITY_GATE_ACTIVO", False):
            resultado = bucle.ejecutar_tarea(
                [{"role": "user", "content": objetivo}], FakeModelClient(elegir),
                objetivo=objetivo, es_api=False, es_codigo=True, max_pasos=9, pedir_permiso=lambda *_: True)
            from services.documento_web import MARCA
            guardado = (Path(td) / "index.html").read_text("utf8")
            self.assertEqual(guardado.count('id="zeraime-visual"'), 1)
            self.assertEqual(MARCA.sub("", guardado).strip(), html)
            for nombre in ("contador.js", "main.rs"):
                self.assertTrue((Path(td) / nombre).is_file(), resultado["respuesta"])

    def test_recursos_externos_y_archivos_existentes(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "index.html").write_text(
                '<script src="../externo.js"></script><script src="//host/x.js"></script>'
                '<script src="lib/a.js?v=2"></script><script src="b.js"></script>', "utf8")
            for nombre in ("b.js", "programa.rs"):
                (Path(td) / nombre).write_text("existente", "utf8")
            self.assertEqual(list(modulos_web.pendientes(td, ["index.html"], "En Rust un visor")), ["lib/a.js"])
