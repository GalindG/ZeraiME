import asyncio
from pathlib import Path
import tempfile
import threading
import time
from unittest import TestCase
from unittest.mock import Mock, patch

from services.context_budget import preparar_contexto, estimar_tokens, contexto_archivos
from services.intent import detectar


class ContextBudgetTests(TestCase):
    def test_long_history_stays_inside_budget_and_preserves_request(self):
        messages = [{'role': 'system', 'content': 'instructions'}]
        for i in range(20):
            messages += [{'role': 'user', 'content': str(i) * 300}, {'role': 'assistant', 'content': 'data' * 300}]
        messages.append({'role': 'user', 'content': 'Implementa la siguiente tarea'})
        result = preparar_contexto(messages, 4096, 1024)
        self.assertLess(sum(estimar_tokens(m) for m in result) + 1024, 4096)
        self.assertEqual(result[-1], messages[-1])
        self.assertEqual(result[0], messages[0])

    def test_native_call_and_all_results_are_indivisible(self):
        messages = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'goal'}]
        messages += [{'role': 'assistant', 'content': '', 'tool_calls': [{'id': 'a'}, {'id': 'b'}]},
                     {'role': 'tool', 'tool_call_id': 'a', 'content': 'x' * 10000},
                     {'role': 'tool', 'tool_call_id': 'b', 'content': 'y'}]
        result = preparar_contexto(messages, 2048, 512)
        self.assertFalse(any(m.get('tool_call_id') for m in result))
        result = preparar_contexto(messages, 8192, 512)
        self.assertEqual([m['tool_call_id'] for m in result if m.get('tool_call_id')], ['a', 'b'])

    def test_oversized_request_is_explicit_instead_of_silent_truncation(self):
        with self.assertRaises(ValueError):
            preparar_contexto([{'role': 'user', 'content': 'x' * 16000}], 4096, 1024)

    def test_source_selection_has_real_line_numbers_and_hard_bound(self):
        source = 'import sqlite3\n' + '\n'.join(f'def symbol_{i}():\n    return {i}' for i in range(200))
        result = contexto_archivos(['app.py'], lambda _: source, 'symbol_180', max_total=1300, max_por_archivo=1300)
        self.assertLessEqual(len(result), 1300)
        self.assertIn('Símbolos:', result)
        self.assertIn('def symbol_180()', result)
        self.assertIn('usa leer', result)

    def test_context_has_no_project_specific_names(self):
        for request in ('crea un juego de astronomía', 'implementa una API de inventario', 'desarrolla una aplicación para músicos'):
            self.assertEqual(detectar(request).capacidad, 'codigo')
        self.assertEqual(detectar('corrige los autos').capacidad, 'chat')
        self.assertTrue(detectar('corrígelo', sesion={'archivos': ['a.py']}).seguimiento)
        self.assertFalse(detectar('crea una nueva web', sesion={'archivos': ['a.py']}).seguimiento)

    def test_chat_content_and_format_survive(self):
        from services.ai_agent import limpiar_formato_chat
        text = 'Zerai: **Hola** (a mi manera). 😊\n\n¿En qué puedo ayudarte?'
        self.assertEqual(limpiar_formato_chat(text, 'Zerai'), text.removeprefix('Zerai: '))

    def test_quality_does_not_invent_business_logic(self):
        from services.tools import bucle
        from services.tools.traza import Traza
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            html = '<div id="c"></div><script src="app.js"></script>'
            js = "document.getElementById('c').getContext('2d');"
            (Path(td) / 'index.html').write_text(html, encoding='utf-8')
            (Path(td) / 'app.js').write_text(js, encoding='utf-8')
            with patch.object(bucle, 'VISUAL_GATE_ACTIVO', False):
                issues = bucle._puerta_de_calidad(['index.html', 'app.js'], Traza(guardar_log=False), 1)
            self.assertTrue(issues)
            self.assertEqual((Path(td) / 'index.html').read_text(encoding='utf-8'), html)
            self.assertEqual((Path(td) / 'app.js').read_text(encoding='utf-8'), js)


class LocalLifecycleTests(TestCase):
    def test_cancel_silent_local_stream_closes_async_generator(self):
        from services.local_model import ClienteLocal
        closed = threading.Event()
        class Backend:
            async def astream(self, messages):
                try:
                    await asyncio.sleep(10)
                    yield None
                finally:
                    closed.set()
        model = ClienteLocal(Backend(), lambda **_: Backend(), {'base_url': 'http://local-test', 'model': 'coder'}, 'chat')
        with patch('services.local_model.requests.post', return_value=Mock(status_code=200)):
            stream = model.stream([])
            started = time.monotonic()
            next(stream)
            stream.close()
        self.assertTrue(closed.wait(1))
        self.assertLess(time.monotonic() - started, 2)

    def test_default_resource_budget(self):
        from model.runtime_settings import obtener_ajustes
        settings = obtener_ajustes({})
        self.assertEqual(settings['chat_ctx'], 4096)
        self.assertEqual(settings['codigo_ctx'], 8192)
        self.assertLess(settings['codigo_salida'], settings['codigo_ctx'] // 2)
        self.assertFalse(settings['revision_visual'])
