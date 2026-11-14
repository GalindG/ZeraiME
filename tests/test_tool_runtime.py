import base64
import io
from pathlib import Path
import sys
import tempfile
import threading
from unittest import TestCase
from unittest.mock import Mock, patch

from services.run_context import RunContext, usar


class ToolRuntimeTests(TestCase):
    def test_legacy_tool_results_keep_cancel_timeout_and_artifact_states(self):
        from services.tools.result import ResultadoHerramienta
        self.assertEqual(ResultadoHerramienta.de_legacy('CANCELADO: detenido').estado, 'cancelado')
        self.assertEqual(ResultadoHerramienta.de_legacy({'ok': False, 'timed_out': True}).estado, 'timeout')
        self.assertFalse(ResultadoHerramienta.de_legacy({'ok': True, 'estado': 'completo', 'timed_out': True}).ok)
        self.assertEqual(ResultadoHerramienta.de_legacy({'ok': True, 'capturas': ['capture.png']}).artefactos, ('capture.png',))

    def test_nonexistent_executable_is_not_success(self):
        from services.tools.ejecutar import ejecutar_sync
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            result = ejecutar_sync('zeraime_definitely_missing_executable_abc', timeout=5)
            self.assertFalse(result['ok'])
            self.assertNotEqual(result['exit'], 0)

    def test_powershell_cmdlet_failure_is_not_success(self):
        from services.tools.ejecutar import ejecutar_sync
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            result = ejecutar_sync("Get-Item -LiteralPath './does-not-exist'", timeout=5)
            self.assertFalse(result['ok'])

    def test_running_process_cancels_and_keeps_output(self):
        from services.tools.ejecutar import ejecutar_sync
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            run = RunContext.crear('session', td, {})
            timer = threading.Timer(0.7, run.cancel)
            timer.start()
            try:
                with usar(run):
                    result = ejecutar_sync('python -u -c "import time; print(17); time.sleep(10)"', timeout=15)
                self.assertFalse(result['ok'])
                self.assertTrue(result['cancelled'])
                self.assertFalse(result['timed_out'])
            finally:
                timer.cancel()

    def test_unknown_tool_is_a_suggestion_and_never_a_write(self):
        from services.tools import autocorrector, catalogo
        catalogo.registrar_catalogo()
        result = autocorrector.autocorregir({'nombre': 'edtiar', 'params': {'nombre': 'a', 'nuevo': 'x'}})
        self.assertFalse(result['ok'])
        self.assertEqual(result['sugerencia'], 'editar')

    def test_invalid_native_types_and_cancelled_calls_do_not_reach_handler(self):
        from services.tools.registro import Tool
        handler = Mock(return_value='OK')
        tool = Tool('test', '', handler, {'flag': {'tipo': 'boolean'}})
        self.assertFalse(tool.ejecutar({'flag': 'perhaps'}).ok)
        with tempfile.TemporaryDirectory() as td:
            run = RunContext.crear('s', td, {})
            run.cancel()
            with usar(run):
                self.assertEqual(tool.ejecutar({'flag': True}).estado, 'cancelado')
        handler.assert_not_called()

    def test_json_schemas_of_every_tool_are_valid(self):
        from services.tools import registro, catalogo
        catalogo.registrar_catalogo()
        self.assertGreaterEqual(len(registro.todos()), 43)
        try:
            from jsonschema import Draft7Validator
        except ImportError:
            self.skipTest('jsonschema no instalado para validar los esquemas formalmente')
        for schema in registro.esquemas_nativos():
            Draft7Validator.check_schema(schema['function']['parameters'])

    def test_edit_requires_a_target_in_native_schema_and_before_handler(self):
        from jsonschema import Draft7Validator, ValidationError
        from services.tools import registro, catalogo
        catalogo.registrar_catalogo()
        tool = registro.obtener('editar')
        args = {'nombre': 'module.py', 'nuevo': 'value = 2'}
        with self.assertRaises(ValidationError):
            Draft7Validator(tool.esquema_json()['function']['parameters']).validate(args)
        Draft7Validator(tool.esquema_json()['function']['parameters']).validate({**args, 'anterior': 'value = 1'})
        with patch.object(tool, 'handler') as handler:
            self.assertEqual(tool.ejecutar(args).estado, 'invalido')
            handler.assert_not_called()

    def test_process_with_same_basename_is_not_owned(self):
        from services.tools.ejecutar import _mismo_proyecto
        with patch('services.tools.ejecutar._info_proceso', return_value={'cmdline': 'python other/app/main.py', 'cwd': '/other/app'}):
            self.assertFalse(_mismo_proyecto(1, '/my/app'))

    def test_vision_mime_matches_actual_encoded_bytes(self):
        from PIL import Image
        from services import image_vision
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'input.png'
            Image.new('RGB', (8, 8), 'red').save(path)
            config = {'vision': True, 'api_key': 'fake', 'base_url': 'http://localhost/v1', 'modelo_vision': 'image-model'}
            with patch('services.api_client.ClienteAPIOnline.stream') as invoke:
                invoke.return_value = type('R', (), {'content': 'red image'})()
                self.assertEqual(image_vision._descripcion_via_api(str(path), perfil=config), 'red image')
            image_url = invoke.call_args.args[0][0]['content'][1]['image_url']['url']
            self.assertTrue(image_url.startswith('data:image/jpeg;base64,'))
            self.assertTrue(base64.b64decode(image_url.split(',', 1)[1]).startswith(b'\xff\xd8'))

    def test_invalid_capture_is_not_accepted(self):
        from services.tools.verificador_visual import imagen_valida
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'fake.png'
            path.write_bytes(b'PNG')
            self.assertFalse(imagen_valida(path))

    def test_download_stream_keeps_the_file_only_after_verification(self):
        import hashlib
        from services.confirmaciones import confirmaciones
        from services.tools import catalogo, registro

        catalogo.registrar_catalogo()
        datos = b"un recurso binario\x00"
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear("descarga", td, {})):
            destino = Path(td) / "assets" / "recurso.bin"
            solicitud = {"url": "https://example.com/recurso.bin", "destino": "assets/recurso.bin"}
            with patch("services.tools.descargas.requests.get") as get:
                respuesta = get.return_value.__enter__.return_value
                respuesta.iter_content.return_value = [datos[:4], datos[4:]]
                with confirmaciones(lambda *_: False):
                    self.assertFalse(registro.obtener("descargar").ejecutar(solicitud).ok)
                get.assert_not_called()
                with confirmaciones(lambda *_: True):
                    tool = registro.obtener("descargar")
                    self.assertFalse(tool.ejecutar({**solicitud, "sha256": "a" * 64}).ok)
                    self.assertFalse(destino.exists())
                    self.assertEqual(list(destino.parent.iterdir()), [])
                    resultado = tool.ejecutar({**solicitud, "sha256": hashlib.sha256(datos).hexdigest()})
                    self.assertTrue(resultado.ok, resultado)
                    self.assertEqual(resultado.artefactos, ("assets/recurso.bin",))
                    self.assertEqual(destino.read_bytes(), datos)

    def test_vision_unavailable_does_not_download_a_model(self):
        from services import image_vision
        with patch.object(image_vision, '_api_vision_activa', return_value=False), patch.object(image_vision, '_asegurar_modelo_vision_descargado') as download, patch('model.runtime_settings.obtener_ajustes', return_value={'vision_local': False}):
            self.assertEqual(image_vision.analizar_con_pregunta('missing.png', 'describe'), '')
            download.assert_not_called()

    def test_local_vision_cancellation_closes_stream_and_releases_lock(self):
        from services import image_vision, ai_agent
        from services.run_context import OperacionCancelada
        closed = []
        with tempfile.TemporaryDirectory() as td:
            run = RunContext.crear('vision', td, {})
            def chunks():
                try:
                    run.cancel()
                    yield Mock(content='partial')
                finally:
                    closed.append(True)
            local = Mock()
            local.stream.return_value = chunks()
            with usar(run), patch.object(image_vision, '_liberar_modelos_texto'), patch.object(
                image_vision, '_codificar_imagen_base64', return_value='bytes'
            ), patch('langchain_ollama.ChatOllama'), patch('services.local_model.ClienteLocal', return_value=local):
                with self.assertRaises(OperacionCancelada):
                    image_vision.analizar_imagen('image.png')
            self.assertTrue(closed)
            self.assertTrue(ai_agent._generacion_lock.acquire(blocking=False))
            ai_agent._generacion_lock.release()

    def test_vision_does_not_unload_models_owned_by_other_applications(self):
        from services import image_vision
        from model.constantes import MODELO_CHAT, MODELO_CODIGO
        response = Mock()
        response.json.return_value = {'models': [{'name': MODELO_CHAT}, {'name': MODELO_CODIGO}, {'name': 'unrelated:latest'}]}
        with patch.object(image_vision.requests, 'get', return_value=response):
            self.assertEqual(set(image_vision._modelos_cargados_ajenos_a_vision()), {MODELO_CHAT, MODELO_CODIGO})

