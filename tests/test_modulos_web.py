import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.run_context import RunContext, usar
from services.tools import bucle, modulos_web
from tests.test_agent_loop_api import FakeModelClient


class ModulosWebTests(unittest.TestCase):
    def test_recuperar_rust_y_reintentar_javascript(self):
        objetivo = "Hazme en Rust un contador y un index html para abrirlo"
        html = '<html><head><title>Contador</title></head><body><output>0</output><script src="ui.js"></script></body></html>'
        saludo = 'fn main() { println!("Hello, world!"); }'
        acciones = iter([("crear", {"nombre": "conteo.rs", "contenido": saludo}),
                         ("plan", {"items": ["Crear index.html", "Implementar conteo.rs"]}),
                         ("crear", {"nombre": "index.html", "contenido": html})])
        borrador = 'fn main() { let cuenta: usize = "uno"; println!("{cuenta}"); }'
        listo = borrador.replace('"uno"', '1')
        js = "document.querySelector('output').value = 1;"
        solicitudes = []

        def elegir(paso, mensajes):
            if paso <= 3:
                return next(acciones)
            mensaje = mensajes[-1]["content"]
            if mensaje.endswith("Entrega ahora ui.js."):
                solicitudes.append(mensaje)
                return "```rust\n" + borrador + "\n```" if len(solicitudes) == 1 else js
            if mensaje.endswith("Entrega ahora conteo.rs."):
                solicitudes.append(mensaje)
                return listo
            return "Listo."

        def validar(codigo):
            if os.environ.get("ZERAI_TEST_DOCKER") == "1":
                return validar_real(codigo)
            return "error[E0308]: mismatched types" if codigo == borrador else ""

        validar_real = modulos_web.validar_rust
        with tempfile.TemporaryDirectory() as td, usar(RunContext("reubicar", td)), patch.object(
                modulos_web, "validar_rust", side_effect=validar), patch.object(
                bucle, "_puerta_de_calidad", return_value=[]), patch.object(bucle, "QUALITY_GATE_ACTIVO", False):
            bucle.ejecutar_tarea([{"role":"user","content":objetivo}], FakeModelClient(elegir),
                                objetivo=objetivo, es_api=False, es_codigo=True, max_pasos=10,
                                pedir_permiso=lambda *_:True)
            self.assertNotIn("en rust", solicitudes[0].lower())
            self.assertIn(borrador, solicitudes[1])
            self.assertIn("E0308", solicitudes[1])
            self.assertEqual((Path(td)/"conteo.rs").read_text("utf8").strip(), listo)
            self.assertEqual((Path(td)/"ui.js").read_text("utf8").strip(), js)
            self.assertFalse((Path(td)/"main.rs").exists())

    def test_no_sustituye_codigo_real_ni_saludo_pedido(self):
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "index.html").write_text('<script src="app.js"></script>', "utf8")
            programa = Path(td) / "app.rs"
            archivos = ["index.html", "app.rs"]
            for codigo, pedido in [
                    ('fn main() { println!("Hello, world!"); }', "Haz en Rust un Hello World"),
                    ('fn main() { println!("{}", 3 + 4); }', "Haz en Rust un programa")]:
                programa.write_text(codigo, "utf8")
                opciones = modulos_web.pendientes(td, archivos, pedido)
                self.assertNotIn("app.rs", opciones)
                self.assertFalse(modulos_web.asignar("app.js", opciones, [("rust", "fn main() {}")], pedido))
            programa.write_text('use std::io::{self, Write};\nfn main() { io::stdout().write_all(b"Hello, world!\\n").unwrap(); }', "utf8")
            self.assertIn("app.rs", modulos_web.pendientes(td, archivos, "Haz en Rust un visor"))

    def test_destinos_ambiguos_y_codigo_sin_etiqueta(self):
        rs = "fn main() { let x = 42; }"
        for destinos in (["ui.js"], ["ui.js", "a.rs", "b.rs"]):
            self.assertEqual(modulos_web.asignar("ui.js", destinos, [("", rs)], ""), {})
        self.assertEqual(modulos_web.asignar("ui.js", ["ui.js","a.rs"], [("", rs)], ""), {"a.rs":rs})
        self.assertFalse(modulos_web.saludo_rust('fn main(){println!("Hello, world!");}', "Haz un Hello World"))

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
