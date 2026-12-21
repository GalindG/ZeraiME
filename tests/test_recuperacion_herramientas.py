import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.api_client import ClienteAPIOnline
from services.generation import ResultadoGeneracion, formato_herramientas
from services.run_context import RunContext, usar
from services.tools import bucle, cache_proyecto, ejecutar, entorno, pruebas
from tests.test_generation_runtime import SSE


class Recuperacion(unittest.TestCase):
    def test_suma_las_suites_de_cargo(self):
        salida = (
            "test result: ok. 3 passed; 0 failed\ntest result: ok. 2 passed; 0 failed"
        )
        self.assertEqual(pruebas.resumir_salida(salida, 0)["passed"], 5)

    def test_sin_cargo_usa_wasi(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch("services.entrega_directa.buscar_rustc", return_value="rustc"),
            patch(
                "services.pruebas_rust.ejecutar", return_value=(True, "ok")
            ) as ejecutar_wasi,
        ):
            Path(td, "a.rs").write_text(
                "#[test] fn dos() { assert_eq!(1+1,2); }", encoding="utf8"
            )
            resultado = pruebas.probar_rust_independiente(
                {"raiz": td, "archivos": ["a.rs"]}
            )
            self.assertTrue(resultado.startswith("OK"))
            ejecutar_wasi.assert_called_once()

    def test_reintenta_con_diagnostico_y_sin_duplicar_la_escritura(self):
        turnos = []

        def generar(mensajes):
            turnos.append((formato_herramientas.get(), str(mensajes)))
            if len(turnos) > 2:
                return "Guardado y verificado."
            argumentos = json.dumps({"nombre": "nota.txt", "contenido": "café"})
            return ResultadoGeneracion(
                tool_calls=[
                    {
                        "id": "prueba",
                        "function": {
                            "name": "crear",
                            "arguments": argumentos[:-1]
                            if len(turnos) == 1
                            else argumentos,
                        },
                    }
                ]
            )

        with (
            tempfile.TemporaryDirectory() as td,
            patch("utils.workspace.ruta_base", return_value=td),
            patch.object(bucle, "_puerta_de_calidad", return_value=[]),
        ):
            sid = cache_proyecto.nueva_sesion("Crear nota", canal="tecnico")
            with usar(RunContext.crear(sid, td, {})):
                resultado = bucle.ejecutar_tarea(
                    [],
                    generar,
                    es_api=True,
                    es_codigo=True,
                    objetivo="Crea nota.txt",
                    max_pasos=6,
                )
            self.assertEqual(
                Path(td, "nota.txt").read_text(encoding="utf8").strip(), "café"
            )
            self.assertEqual(
                sum(e.get("tipo") == "tool_inicio" for e in resultado["eventos"]), 1
            )
        self.assertEqual(turnos[1][0], "completo")
        self.assertIn("fragmento", turnos[1][1])
        self.assertIn("posición", turnos[1][1])
        self.assertEqual(turnos[2][0], "normal")
        self.assertNotIn("Argumentos JSON inválidos", turnos[2][1])

    def test_no_expone_clixml_historico(self):
        cierre = bucle._cierre_con_problemas(
            ["a.rs"],
            [
                "Los tests fallaron. Corrige y vuelve a probar:\ncomando: cargo test\nSalida:\n#< CLIXML\n<Objs>interno</Objs>"
            ],
            "",
        )
        self.assertIn("cargo test", cierre)
        self.assertNotIn("CLIXML", cierre)

    def test_el_bucle_no_consume_200_pasos(self):
        modos = []

        def generar(_):
            modos.append(formato_herramientas.get())
            return ResultadoGeneracion(
                tool_calls=[
                    {
                        "id": "m",
                        "function": {
                            "name": "crear",
                            "arguments": '{"nombre":"x.txt","contenido":',
                        },
                    }
                ]
            )

        with (
            tempfile.TemporaryDirectory() as td,
            patch("utils.workspace.ruta_base", return_value=td),
        ):
            sid = cache_proyecto.nueva_sesion("Crea un archivo", canal="tecnico")
            with usar(RunContext.crear(sid, td, {})):
                bucle.ejecutar_tarea(
                    [],
                    generar,
                    es_api=True,
                    es_codigo=True,
                    objetivo="Crea un archivo",
                    max_pasos=200,
                )
                self.assertFalse(Path(td, "x.txt").exists())
        self.assertEqual(modos, ["normal", "completo", "bloques"])
        self.assertEqual(formato_herramientas.get(), "normal")

    def test_argumentos_paralelos_sin_indice(self):
        cliente = ClienteAPIOnline("", "http://localhost:1234/v1", "test")
        llamadas = [
            {
                "id": i,
                "function": {"name": "leer", "arguments": json.dumps({"nombre": i})},
            }
            for i in ("á", "b")
        ]
        respuesta = SSE(
            [
                {
                    "choices": [
                        {
                            "delta": {"tool_calls": llamadas},
                            "finish_reason": "tool_calls",
                        }
                    ]
                }
            ]
        )
        with patch.object(cliente._sesion, "post", return_value=respuesta):
            res = cliente.stream([], lambda _: None)
        self.assertEqual([x["params"]["nombre"] for x in res.llamadas()], ["á", "b"])

    def test_cargo_requiere_manifiesto(self):
        for archivos in (["lib.rs"], ["lib.rs", "doc.html"]):
            receta = entorno._elegir_receta(
                ".",
                archivos,
                ["rust"],
                {},
                "web" if len(archivos) > 1 else "cli",
                "doc.html",
            )
            self.assertNotIn("cargo", str(receta))
        self.assertEqual(
            entorno._receta_rust(".", ["Cargo.toml"])["probar"], ["cargo test"]
        )

    @unittest.skipUnless(os.name == "nt", "PowerShell en Windows")
    def test_error_de_powershell_es_texto(self):
        proceso = subprocess.run(
            ejecutar._argv("throw 'diagnostico breve'"),
            capture_output=True,
            timeout=15,
            check=False,
        )
        self.assertNotEqual(proceso.returncode, 0)
        self.assertIn(b"diagnostico breve", proceso.stderr)
        self.assertNotIn(b"CLIXML", proceso.stderr)
