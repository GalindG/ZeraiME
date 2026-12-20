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
    def test_cache_opcional_respeta_cpu_y_entorno_del_servidor(self):
        from model.runtime_settings import DEFAULTS
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, APPDATA=td), patch.object(
                ollama_launcher, "detectar_gpus", return_value=[]), patch.object(
                ollama_launcher.subprocess, "Popen") as iniciar:
            os.environ.pop("OLLAMA_FLASH_ATTENTION", None)
            os.environ.pop("OLLAMA_KV_CACHE_TYPE", None)
            def entorno(**cfg):
                with patch("model.runtime_settings.obtener_ajustes", return_value={**DEFAULTS, **cfg}):
                    ollama_launcher._iniciar_ollama_en_segundo_plano("ollama")
                    return iniciar.call_args.kwargs["env"]
            self.assertNotIn("OLLAMA_KV_CACHE_TYPE", entorno())
            self.assertNotIn("OLLAMA_KV_CACHE_TYPE", entorno(kv_q8=True, solo_cpu=True))
            self.assertEqual(entorno(kv_q8=True)["OLLAMA_KV_CACHE_TYPE"], "q8_0")
            self.assertNotIn("OLLAMA_KV_CACHE_TYPE", os.environ)
            os.environ["OLLAMA_FLASH_ATTENTION"] = "0"
            self.assertNotIn("OLLAMA_KV_CACHE_TYPE", entorno(kv_q8=True))

    def test_biblioteca_acepta_latest_sin_confundir_otras_etiquetas(self):
        with patch.object(ollama_launcher.requests, "get") as get:
            get.return_value.json.return_value = {"models": [{"name": "local:latest"}]}
            self.assertEqual(ollama_launcher.verificar_modelos_descargados(
                modelos=["local", "local:latest", "local:8b"]), ["local:8b"])

    def test_biblioteca_invalida_no_dispara_descargas(self):
        with patch.object(ollama_launcher.requests, "get") as get, patch.object(
                ollama_launcher, "asegurar_ollama_activo", return_value=True), patch.object(
                ollama_launcher, "descargar_modelo") as descargar:
            for respuesta in ({}, {"models": None}, {"models": [{}]}):
                get.return_value.json.return_value = respuesta
                with self.assertRaises(RuntimeError):
                    ollama_launcher.preparar_modelo_para_turno("local", "http://localhost")
            descargar.assert_not_called()

    def test_perfil_danado_recupera_contexto_sin_habilitar_gasto(self):
        import json
        from model.runtime_settings import obtener_ajustes
        for agente in [[], None, {"codigo_ctx": None, "codigo_salida": "oops",
                                "ollama_url": [], "limite_api": True, "consultas_api": "oops"}]:
            cfg = {"modo_motor": "Híbrido", "agente": agente}
            ajustes = obtener_ajustes(cfg)
            self.assertEqual(ajustes["codigo_ctx"], 8192)
            self.assertEqual(ajustes["codigo_salida"], 2048)
            self.assertFalse(RutaHibrida(cfg, "refactor").delegar(True))
            for modo in ("Híbrido", "API"):
                cfg["modo_motor"] = modo
                self.assertFalse(RunContext("r", ".", json.dumps(cfg)).reservar_api())

    def test_limites_coinciden_con_los_controles_del_perfil(self):
        from model.runtime_settings import obtener_ajustes
        cfg = obtener_ajustes({"agente": {"codigo_ctx": "2048", "codigo_salida": 8192,
                                         "consultas_api": 300, "limite_api": -1}})
        self.assertEqual((cfg["codigo_salida"], cfg["consultas_api"], cfg["limite_api"]), (1024, 20, 0))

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
