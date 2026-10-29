import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class CarpetaProyectoTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bucle = importar("services.tools.bucle", cls)
        cls.cat = importar("services.tools.catalogo", cls)
        cls.cache = importar("services.tools.cache_proyecto", cls)
        cls.cat.registrar_catalogo()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch = patch("utils.workspace.ruta_base",
                           return_value=self.tmp.name)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.visual_previo = self.bucle.VISUAL_GATE_ACTIVO
        self.bucle.VISUAL_GATE_ACTIVO = False
        self.addCleanup(setattr, self.bucle, "VISUAL_GATE_ACTIVO",
                        self.visual_previo)

    def test_helper_prefija_solo_nombres_simples(self):
        p = self.bucle._aplicar_carpeta_activa(
            "crear", {"nombre": "motor.js"}, "PROY")
        self.assertEqual(p["nombre"], "PROY/motor.js")
        p = self.bucle._aplicar_carpeta_activa(
            "crear", {"nombre": "PROY/motor.js"}, "PROY")
        self.assertEqual(p["nombre"], "PROY/motor.js")
        p = self.bucle._aplicar_carpeta_activa(
            "crear", {"nombre": "./README.md"}, "PROY")
        self.assertEqual(p["nombre"], "./README.md")
        p = self.bucle._aplicar_carpeta_activa(
            "mover", {"origen": "a.js", "destino": "b.js"}, "PROY")
        self.assertEqual((p["origen"], p["destino"]),
                         ("PROY/a.js", "PROY/b.js"))
        p = self.bucle._aplicar_carpeta_activa("listar", {}, "PROY")
        self.assertEqual(p["subcarpeta"], "PROY")
        p = self.bucle._aplicar_carpeta_activa("probar", {}, "PROY")
        self.assertEqual(p["cwd"], "PROY")

    def test_mkdir_y_crear_quedan_dentro(self):
        self.assertIn("OK", self.cat._h_mkdir({"nombre": "PROY"}))
        params = self.bucle._aplicar_carpeta_activa(
            "crear", {"nombre": "nota.txt", "contenido": "hola"}, "PROY")
        salida = self.cat._h_crear(params)
        self.assertIn("OK PROY", salida)
        self.assertIn("nota.txt", salida)
        self.assertTrue(os.path.isfile(
            os.path.join(self.tmp.name, "PROY", "nota.txt")))
        self.assertFalse(os.path.isfile(
            os.path.join(self.tmp.name, "nota.txt")))

    def test_rescate_de_codigo_respeta_carpeta(self):
        from services.tools.traza import Traza
        os.makedirs(os.path.join(self.tmp.name, "PROY"), exist_ok=True)
        codigo = "```js\n" + "\n".join(
            f"const valor{i} = {i};" for i in range(14)) + "\n```"
        guardados = self.bucle._rescatar_codigo(
            codigo, "crea un proyecto", Traza(guardar_log=False), 1, [],
            carpeta_activa="PROY")
        self.assertTrue(guardados)
        self.assertTrue(all(g.startswith("PROY/") for g in guardados))
        for rel in guardados:
            self.assertTrue(os.path.isfile(
                os.path.join(self.tmp.name, rel.replace("/", os.sep))))

    def test_bucle_pone_los_archivos_en_la_carpeta(self):
        respuestas = [
            "[TOOL: mkdir | nombre: PROY]",
            "[TOOL: crear | archivo: nota.txt | contenido: hola]",
            "Listo.",
        ]

        def generar(_msgs):
            return respuestas.pop(0) if respuestas else "Listo."

        self.bucle.ejecutar_tarea(
            [{"role": "user", "content": "crea un proyecto en una carpeta"}],
            generar,
            objetivo="crea un proyecto en una carpeta",
            max_pasos=6,
        )
        self.assertTrue(os.path.isfile(
            os.path.join(self.tmp.name, "PROY", "nota.txt")))
        self.assertFalse(os.path.isfile(
            os.path.join(self.tmp.name, "nota.txt")))
        sesion = self.cache.cargar_sesion() or {}
        self.assertTrue(any("PROY/nota.txt" in str(a)
                            for a in (sesion.get("archivos") or [])))
