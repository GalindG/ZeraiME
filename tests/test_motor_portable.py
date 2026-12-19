import os
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from model import provider_config as pc
from services import quality_gate, ollama_launcher, ollama_runtime
from services.hybrid import RutaHibrida
from services.run_context import RunContext, usar


class MotorPortableTests(TestCase):
    def test_escala_con_limite_y_espacio_para_trabajo_local(self):
        ruta = RutaHibrida({"modo_motor": "Híbrido", "agente": {"consultas_api": 2}}, "refactor")
        self.assertEqual([ruta.delegar(True) for _ in range(8)],
                         [True, False, False, True, False, False, False, False])
        for modo in ["Local", "API"]:
            self.assertFalse(RutaHibrida({"modo_motor": modo}, "backend").delegar(True))

    def test_api_no_sondea_docker(self):
        with usar(RunContext("api", ".", '{"modo_motor":"API"}')), patch.object(
                quality_gate.docker_control, "docker_disponible", side_effect=AssertionError), patch.object(
                quality_gate, "_fallback_host", return_value={"ok": True, "pasos": []}):
            self.assertTrue(quality_gate.gate(".")["ok"])

    def test_presupuesto_incluye_reintentos(self):
        from services.api_client import ClienteAPIOnline, ErrorAPI
        cliente = ClienteAPIOnline("", "https://example.invalid", "test")
        with patch.object(cliente._sesion, "post") as send:
            with usar(RunContext("h", ".", '{"modo_motor":"Híbrido","agente":{"consultas_api":1}}')):
                cliente._post("https://example.invalid")
                with self.assertRaises(ErrorAPI):
                    cliente._post("https://example.invalid")
            with usar(RunContext("l", ".", '{"modo_motor":"Local"}')):
                with self.assertRaises(ErrorAPI):
                    cliente._post("https://example.invalid")
            self.assertEqual(send.call_count, 1)

    def test_clave_de_entorno_solo_para_openai(self):
        with patch.dict(os.environ, OPENAI_API_KEY="prueba"):
            for url, key in [("https://api.openai.com/v1", "prueba"),
                             ("https://api.openai.com.example/v1", "")]:
                perfil = pc._normalizar(dict(base_url=url, modelo_codigo="a", modelo_chat="b"))
                self.assertEqual(pc.credenciales(perfil)["api_key"], key)
                self.assertEqual(perfil["api_key"], "")
                self.assertEqual(perfil["context_window"], 32768)

    def test_rechaza_descarga_corrupta_antes_de_extraer(self):
        asset = dict(name="ollama.zip", size=3, digest="sha256:" + "a" * 64,
                     browser_download_url="https://github.com/ollama/ollama/releases/download/v1/ollama.zip")
        with tempfile.TemporaryDirectory() as d, patch.object(ollama_runtime.requests, "get") as get:
            get.return_value.__enter__.return_value.iter_content.return_value = [b"bad"]
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                ollama_runtime._extraer(asset, Path(d) / "stage", None)
            self.assertFalse((Path(d) / "stage").exists())

    def test_gpu_discreta_y_virtual(self):
        with patch.object(ollama_launcher.subprocess, "check_output",
                          return_value="VGA compatible controller: AMD Radeon RX 9060 XT\nVGA: Parsec Virtual"):
            self.assertEqual(ollama_launcher._listar_gpus_amd(), ["VGA compatible controller: AMD Radeon RX 9060 XT"])

    def test_perfiles_roles_y_vision_desactivada(self):
        from model import constantes
        from PySide6.QtWidgets import QApplication
        from view_qt.api_settings_qt import DialogoApiQt
        app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d, patch.object(constantes, "_CONFIG_PATH", Path(d) / "config.json"):
            dialog = DialogoApiQt()
            dialog._openai()
            dialog.cb_vision.setCurrentText("desactivada")
            dialog._guardar()
            self.assertEqual(pc.obtener_config_api("codigo")["perfil"], "OpenAI")
            self.assertIs(pc.obtener_config_api("chat")["vision"], False)
            self.assertEqual(pc.obtener_config_api("chat")["token_param"], "max_completion_tokens")
            dialog.close()

    def test_vidrio_oscuro_no_tiene_fondo_naranja_solido(self):
        from view_qt import motor_aero as m
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtCore import QRectF
        t = m.tok("Aero Dark Orange")
        alphas = []
        for trans in [0, .5, 1]:
            image = QImage(220, 120, QImage.Format_ARGB32)
            image.fill(0)
            with QPainter(image) as painter:
                m.glass_panel(painter, QRectF(0, 0, 220, 120), t, transparencia=trans)
            c = image.pixelColor(110, 80)
            self.assertLess(c.red() - c.blue(), 35)
            alphas.append(c.alpha())
        self.assertGreater(alphas[0], alphas[1])
        self.assertGreater(alphas[1], alphas[2])
        self.assertEqual(m.contraste("#111111", "#111111"), "#ffffff")
        self.assertEqual(m.contraste("#ffffff", "#eeeeee"), "#08090b")
