import asyncio
from pathlib import Path
import tempfile
import threading
import time
from unittest import TestCase
from unittest.mock import Mock, patch

from services.context_budget import preparar_contexto, estimar_tokens, contexto_archivos, mensajes_archivos
from services.intent import detectar


class ContextBudgetTests(TestCase):
    def test_literal_error_message_inside_generated_code_does_not_cancel_the_stream(self):
        import json
        from langchain_core.messages import AIMessageChunk, HumanMessage, SystemMessage
        from services import ai_agent
        from services.local_model import ClienteLocal
        from services.run_context import RunContext, usar
        from services.tools import cache_proyecto as cache
        code = 'MESSAGE = "No puedo crear archivos completos"\n'
        calls = []
        schemas = []
        class Backend:
            def __init__(self, **kwargs): self.__dict__.update(kwargs)
            async def astream(self, messages, **kwargs):
                calls.append(messages)
                schemas.append({variant["properties"]["herramienta"]["const"]
                                for variant in self.format["oneOf"]})
                action = ({'herramienta': 'crear', 'argumentos': {'nombre': 'messages.py', 'contenido': code}, 'respuesta': ''}
                          if len(calls) == 1 else {'herramienta': 'leer', 'argumentos': {'nombre': 'messages.py'}, 'respuesta': ''}
                          if len(calls) == 2 else {'herramienta': 'responder', 'argumentos': {}, 'respuesta': 'Módulo guardado y verificado.'})
                yield AIMessageChunk(content=json.dumps(action), response_metadata={})
                yield AIMessageChunk(content='', response_metadata={'done_reason': 'stop'})
        kwargs = {'base_url': 'http://local-test', 'model': 'coder', 'num_ctx': 8192, 'num_predict': 512}
        model = ClienteLocal(Backend(**kwargs), Backend, kwargs, 'chat')
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            config = {'ruta_archivos': td, 'agente': {'pasos_local': 3}}
            run = RunContext.crear(sid, td, config)
            with usar(run), patch.object(ClienteLocal, '_activate'), patch.object(ai_agent, '_construir_llm_alterno', return_value=None), patch(
                'services.tools.bucle._puerta_de_calidad', return_value=[]):
                result = ai_agent._invocar_con_tools(model, [SystemMessage(content='Agente de código.'),
                    HumanMessage(content='Crea messages.py con el mensaje solicitado.')], True,
                    lambda _: None, config, None, 'Crea messages.py con el mensaje solicitado.')
            self.assertFalse(run.cancel_event.is_set())
            self.assertEqual(len(calls), 3)
            self.assertIn("crear", schemas[0])
            self.assertIn("leer", schemas[1])
            self.assertNotIn("leer", schemas[2])
            self.assertIn("editar", schemas[2])
            self.assertNotIn("crear", schemas[1])
            self.assertIn("editar", schemas[1])
            self.assertIn("responder", schemas[1])
            self.assertEqual(Path(td, 'messages.py').read_text(encoding='utf-8'), code)
            self.assertEqual(result, 'Módulo guardado y verificado.')

    def test_guided_turn_keeps_current_request_after_sources_without_duplicating_it(self):
        import json
        from langchain_core.messages import AIMessageChunk, HumanMessage, SystemMessage
        from services import ai_agent
        from services.local_model import ClienteLocal
        from services.run_context import RunContext, usar
        from services.tools import cache_proyecto as cache
        seen = []
        class Backend:
            def __init__(self, **kwargs): self.__dict__.update(kwargs)
            async def astream(self, messages, **kwargs):
                seen.extend(messages)
                yield AIMessageChunk(content=json.dumps({'herramienta': 'responder',
                    'argumentos': {}, 'respuesta': 'Análisis pendiente.'}), response_metadata={'done_reason': 'stop'})
        kwargs = {'base_url': 'http://local-test', 'model': 'coder', 'num_ctx': 8192, 'num_predict': 512}
        model = ClienteLocal(Backend(**kwargs), Backend, kwargs, 'chat')
        request = 'Analiza modulo.py y explica sus contratos.'
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            config = {'ruta_archivos': td, 'agente': {'pasos_local': 2}}
            with usar(RunContext.crear(sid, td, config)):
                Path(td, 'modulo.py').write_text('value = 1\n', encoding='utf-8')
                cache.guardar_sesion({'archivos': ['modulo.py']})
                cache.marcar_continuacion()
                with patch.object(ClienteLocal, '_activate'), patch.object(ai_agent, '_construir_llm_alterno', return_value=None):
                    ai_agent._invocar_con_tools(model, [SystemMessage(content='Agente de código.'),
                        HumanMessage(content=request)], True, lambda _: None, config, None, request,
                        requiere_cambios=False)
        request_indices = [i for i, message in enumerate(seen) if message.content == request]
        self.assertEqual(len(request_indices), 1)
        source_indices = [i for i, message in enumerate(seen) if 'contenido ACTUAL' in message.content]
        self.assertTrue(source_indices)
        self.assertLess(max(source_indices), request_indices[0])

    def test_local_client_cache_respects_frozen_server_and_cpu_settings(self):
        from model.runtime_settings import DEFAULTS
        from model.constantes import MODELO_CODIGO
        from services import ai_agent
        ai_agent.invalidar_cache_llm()

        with patch.object(ai_agent, '_rol_api_para_modelo', return_value=None), patch.object(
            ai_agent, 'ChatOllama'
        ), patch.object(ai_agent, 'obtener_ajustes', return_value={**DEFAULTS, 'ollama_url': 'http://localhost:10001', 'solo_cpu': True}):
            first = ai_agent._obtener_llm(MODELO_CODIGO, 0, num_ctx=8192)
        with patch.object(ai_agent, '_rol_api_para_modelo', return_value=None), patch.object(
            ai_agent, 'ChatOllama'
        ), patch.object(ai_agent, 'obtener_ajustes', return_value={**DEFAULTS, 'ollama_url': 'http://localhost:10002', 'solo_cpu': False}):
            second = ai_agent._obtener_llm(MODELO_CODIGO, 0, num_ctx=8192)
        self.assertIsNot(first, second)
        self.assertEqual(first.kwargs['base_url'], 'http://localhost:10001')
        self.assertEqual(first.kwargs['num_gpu'], 0)
        self.assertEqual(first.kwargs['num_batch'], 128)
        self.assertEqual(second.kwargs['base_url'], 'http://localhost:10002')
        ai_agent.invalidar_cache_llm()

    def test_browser_preparation_only_unloads_a_model_owned_by_this_client(self):
        from services import ai_agent  # cargar antes de parchear dependencias importadas
        from services import local_model
        url = 'http://localhost:11435'
        with patch.object(local_model, '_active', {url: 'owned-coder'}), patch(
            'model.runtime_settings.obtener_ajustes', return_value={'ollama_url': url}
        ), patch('psutil.virtual_memory', return_value=Mock(available=128 * 2 ** 20)), patch.object(
            local_model.requests, 'post'
        ) as post:
            self.assertTrue(local_model.preparar_herramienta_pesada())
            self.assertEqual(post.call_args.kwargs['json'], {'model': 'owned-coder', 'keep_alive': 0})
            self.assertNotIn(url, local_model._active)

    def test_installed_backend_actually_sends_the_configured_batch_and_context(self):
        from langchain_ollama import ChatOllama
        from langchain_core.messages import HumanMessage
        from services.local_model import ClienteLocal
        kwargs = {'model': 'coder', 'base_url': 'http://localhost:11435', 'num_batch': 128,
                  'num_ctx': 8192, 'num_predict': 1536, 'num_gpu': 0}
        backend = ChatOllama(**kwargs)
        local = ClienteLocal(backend, ChatOllama, kwargs, 'chat')
        payload = backend._chat_params([HumanMessage(content='test')], options=local.opciones_peticion())
        self.assertEqual(payload['options']['num_batch'], 128)
        self.assertEqual(payload['options']['num_ctx'], 8192)
        self.assertEqual(payload['options']['num_gpu'], 0)
        self.assertEqual(payload['options']['num_predict'], 1536)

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

    def test_original_contract_survives_subsequent_context_trimming(self):
        original = 'POST /api/items requires only title; DELETE returns 204.'
        messages = [{'role': 'system', 'content': 'agent'}, {'role': 'system', 'content': 'style'},
                    {'role': 'user', 'content': 'corrige el último error'}]
        prepared = preparar_contexto(messages, 4096, 1024, objetivo=original)
        prepared += [{'role': 'assistant', 'content': 'x' * 8000}, {'role': 'user', 'content': 'tool output'}]
        trimmed = preparar_contexto(prepared, 4096, 1024)
        self.assertTrue(any(original in m.get('content', '') for m in trimmed))

    def test_file_context_can_keep_relevant_module_without_fitting_the_whole_project(self):
        context = contexto_archivos(['target.py', 'other.py'],
            lambda name: ('def target():\n    return 42\n' if name == 'target.py' else '# details\n' * 300),
            'target', max_total=5000, max_por_archivo=3500)
        messages = [{'role': 'system', 'content': 'agent'}, {'role': 'system', 'content': 'style'},
                    {'role': 'user', 'content': 'corrige target.py'}, *mensajes_archivos(context)]
        trimmed = preparar_contexto(messages, 2048, 1024)
        self.assertTrue(any('def target()' in m['content'] for m in trimmed))
        self.assertFalse(any('--- other.py' in m['content'] for m in trimmed))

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

    def test_code_mode_does_not_turn_a_review_into_a_write_request(self):
        self.assertEqual(detectar('Analiza main.py y verifica sus pruebas', True).operacion, 'consultar')
        self.assertEqual(detectar('Crea una API de música', True).operacion, 'crear')
        self.assertEqual(detectar('Añade filtros a la aplicación', True).operacion, 'modificar')

    def test_chat_content_and_format_survive(self):
        from services.ai_agent import limpiar_formato_chat
        text = 'Zerai: **Hola** (a mi manera). 😊\n\n¿En qué puedo ayudarte?'
        self.assertEqual(limpiar_formato_chat(text, 'Zerai'), text.removeprefix('Zerai: '))

    def test_read_only_requests_do_not_become_construction_from_negated_verbs(self):
        for text in ('Audita la aplicación sin modificar archivos.',
                     'Ejecuta pruebas. No hagas navegador ni escribas archivos.',
                     'No quiero que cambies el código; solo analiza.',
                     'Revisa sin crear ni editar archivos.'):
            self.assertEqual(detectar(text, True).operacion, 'consultar', text)
        self.assertEqual(detectar('No edites la UI; corrige el backend.', True).operacion, 'modificar')
        self.assertEqual(detectar('Corrige el backend sin cambiar el diseño.', True).operacion, 'modificar')
        self.assertEqual(detectar('Sin librerías externas crea una API.', True).operacion, 'crear')
        self.assertEqual(detectar('No olvides implementar la validación.', True).operacion, 'crear')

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
