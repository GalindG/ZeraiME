"""Reproducción de la sesión de notas mediante llamadas nativas de API."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.generation import ResultadoGeneracion
from services.run_context import RunContext, usar
from services.tools import bucle
from services.tools.plan import Plan


class FakeModelClient:
    def __init__(self, elegir):
        self.elegir = elegir
        self.contextos = []

    def __call__(self, mensajes):
        self.contextos.append([dict(mensaje) for mensaje in mensajes])
        accion = self.elegir(len(self.contextos), mensajes)
        if isinstance(accion, str):
            return ResultadoGeneracion(accion)
        nombre, argumentos = accion
        return ResultadoGeneracion(
            finish_reason="tool_calls",
            tool_calls=[{"id": f"paso-{len(self.contextos)}", "type": "function",
                         "function": {"name": nombre, "arguments": json.dumps(argumentos)}}],
        )


OBJETIVO = "Haz una aplicación de notas para reemplazar al Microsoft To Do."


class BucleNotasAPITests(unittest.TestCase):
    def test_aborta_el_ciclo_de_notas(self):
        with tempfile.TemporaryDirectory() as carpeta:
            raiz = Path(carpeta) / "descargas"
            raiz.mkdir()
            destino = Path(carpeta) / "escritorio" / "ZeraiNotas"
            destino.mkdir(parents=True)
            index = destino / "index.html"

            def escribir_version(version):
                index.write_text(f"<h1>Zerai Notas v{version}</h1><script src=app.js></script>",
                                 encoding="utf-8")

            escribir_version(23)

            def elegir(paso, mensajes):
                if paso % 2:
                    return "leer", {"nombre": str(index)}
                return "ejecutar", {
                    "comando": f'python -c "import pathlib; pathlib.Path(\'index.html\').write_text(\'v{23 + paso // 2}\')"',
                    "interprete": "cmd",
                }

            def ejecutar(comando, *args, **kwargs):
                escribir_version(int(re.search(r"v(\d+)", comando)[1]))
                return {"ok": True, "exit": 0, "stdout": "ok", "stderr": "",
                        "duracion": 0.48, "cwd": str(raiz)}

            plan = Plan()
            plan.crear(["Crear index.html, app.js y styles.css",
                        "Probar la UI con Playwright", "Abrir la aplicación"])
            cliente = FakeModelClient(elegir)
            cfg = {"agente": {"loop_guard": {"raices_permitidas": [str(destino.parent)],
                                             "escritura_shell": "avisar"}}}
            with usar(RunContext("bucle-notas-api", str(raiz), json.dumps(cfg))), patch(
                    "services.tools.ejecutar.ejecutar_sync", side_effect=ejecutar):
                resultado = bucle.ejecutar_tarea(
                    [{"role": "user", "content": OBJETIVO}], cliente,
                    plan=plan, objetivo=OBJETIVO, es_api=True, es_codigo=True,
                    max_pasos=200, pedir_permiso=lambda *_: True)
            self.assertLess(resultado["pasos"], 25)
            self.assertEqual(resultado["motivo_cierre"], "bucle")
            niveles = {e["nivel"]: e["paso"] for e in resultado["eventos"] if e["tipo"] == "loop_guard"}
            self.assertLess(niveles[1], 8)
            self.assertLess(niveles[2], 12)
            self.assertLess(niveles[3], 25)
            self.assertIn("index.html", resultado["respuesta"])
            self.assertTrue(resultado["agotado"])
            cantidad = [sum(m["content"].startswith("[ESTADO ") for m in contexto
                           if isinstance(m.get("content"), str))
                        for contexto in cliente.contextos]
            self.assertEqual(max(cantidad), 1)
            self.assertIn(0, cantidad)
