import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from .helpers import importar


class SesionesMensajesTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cache = importar("services.tools.cache_proyecto", cls)
        cls.agent = importar("services.ai_agent", cls)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.patch = patch("utils.workspace.ruta_base",
                           return_value=self.tmp.name)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.addCleanup(self.agent.reiniciar_memoria)

    def test_nueva_sesion_guarda_objetivo(self):
        sid = self.cache.nueva_sesion("Haz un juego", canal="tecnico")
        mensajes = self.cache.cargar_mensajes_sesion(sid)
        self.assertEqual(len(mensajes), 1)
        self.assertEqual(mensajes[0]["rol"], "usuario")
        self.assertEqual(mensajes[0]["texto"], "Haz un juego")
        self.assertEqual(mensajes[0]["canal"], "tecnico")

    def test_agregar_actualizar_y_retomar(self):
        sid = self.cache.nueva_sesion("Hola")
        self.assertTrue(self.cache.agregar_mensaje_sesion(
            sid, "ia", "respuesta", "ia", "chat"))
        self.assertTrue(self.cache.actualizar_ultimo_mensaje_sesion(
            sid, "respuesta final", "ia"))
        s = self.cache.retomar_sesion(sid)
        self.assertEqual(len(s["mensajes"]), 2)
        self.assertEqual(s["mensajes"][-1]["texto"], "respuesta final")

    def test_registrar_archivo_en_sesion(self):
        sid = self.cache.nueva_sesion("Proyecto")
        self.assertTrue(self.cache.registrar_archivo_sesion("PROY/a.js"))
        s = self.cache.cargar_sesion_por_id(sid)
        self.assertIn("PROY/a.js", s["archivos"])
        self.assertIn("PROY/a.js", s["rutas"])
        self.assertTrue(os.path.isabs(s["rutas"]["PROY/a.js"]))

    def test_plan_y_pensamiento_se_guardan_con_la_sesion(self):
        Plan = importar("services.tools.plan", self).Plan
        sid = self.cache.nueva_sesion("Proyecto")
        p = Plan()
        p.crear("a; b")
        p.marcar("a")
        self.assertTrue(self.cache.actualizar_plan_sesion(p))
        self.assertTrue(self.cache.guardar_pensamiento_sesion(
            "Estoy verificando el dashboard."))
        s = self.cache.retomar_sesion(sid)
        self.assertEqual(len(s["plan"]["items"]), 2)
        self.assertEqual(s["plan"]["items"][0]["hecho"], True)
        self.assertIn("verificando", s["ultimo_pensamiento"])

    def test_restaurar_historial(self):
        self.agent.reiniciar_memoria()
        mensajes = [
            {"rol": "usuario", "texto": "hola", "canal": "chat"},
            {"rol": "ia", "texto": "hey", "canal": "chat"},
            {"rol": "usuario", "texto": "crea un juego", "canal": "tecnico"},
            {"rol": "ia", "texto": "hecho", "canal": "tecnico"},
        ]
        self.agent.restaurar_historial_sesion(mensajes)
        self.assertEqual(len(self.agent._historial_chat), 2)
        self.assertEqual(len(self.agent._historial_tecnico), 2)
        self.assertTrue(self.agent._ultimo_turno_tecnico)
        self.assertEqual(self.agent._historial_chat[0].content, "hola")
        self.assertEqual(self.agent._historial_tecnico[-1].content, "hecho")
