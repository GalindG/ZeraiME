import json
from pathlib import Path
import tempfile
import threading
import time
from unittest import TestCase
from unittest.mock import patch

from services.api_client import ClienteAPIOnline, ErrorAPI, convertir_mensajes
from services.continuation import completar_generacion
from services.generation import ResultadoGeneracion


class SSE:
    status_code = 200

    def __init__(self, items, done=True):
        self.items, self.done, self.closed = items, done, False

    def iter_lines(self, **kwargs):
        for item in self.items:
            if isinstance(item, Exception):
                raise item
            yield "data: " + json.dumps(item)
        if self.done:
            yield "data: [DONE]"

    def close(self):
        self.closed = True


class GenerationRuntimeTests(TestCase):
    def client(self):
        return ClienteAPIOnline("", "http://localhost:1234/v1", "test")

    def test_reasoning_length_empty_preserves_metadata(self):
        response = SSE([{"choices": [{"delta": {"reasoning_content": "working"}}]},
                        {"choices": [{"delta": {}, "finish_reason": "length"}], "usage": {"completion_tokens": 8}}])
        client = self.client()
        with patch.object(client._sesion, "post", return_value=response):
            result = client.stream([], lambda _: None)
        self.assertEqual(result.estado, "truncado")
        self.assertEqual(result.reasoning_content, "working")
        self.assertEqual(result.usage["completion_tokens"], 8)
        self.assertTrue(response.closed)

    def test_native_arguments_assembled_without_executing_partial(self):
        response = SSE([
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "leer", "arguments": '{"nombre":'}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"a.py"}'}}]}, "finish_reason": "tool_calls"}]},
        ])
        client = self.client()
        with patch.object(client._sesion, "post", return_value=response):
            result = client.stream([], lambda _: None)
        self.assertEqual(result.llamadas()[0]["params"], {"nombre": "a.py"})
        result.estado = "truncado"
        self.assertEqual(result.llamadas(), [])

    def test_disconnect_keeps_partial_and_is_not_success(self):
        client = self.client()
        response = SSE([{"choices": [{"delta": {"content": "partial"}}]}, ConnectionError()], done=False)
        with patch.object(client._sesion, "post", return_value=response):
            result = client.stream([], lambda _: None)
        self.assertEqual(str(result), "partial")
        self.assertEqual(result.estado, "desconectado")

    def test_cancel_silent_server_returns_promptly(self):
        client = self.client()
        release, cancel = threading.Event(), threading.Event()
        class Silent(SSE):
            def iter_lines(self, **kwargs):
                release.wait(2)
                return iter([])
            def close(self):
                release.set()
        timer = threading.Timer(0.06, cancel.set)
        timer.start()
        started = time.monotonic()
        try:
            with patch.object(client._sesion, "post", return_value=Silent([])):
                result = client.stream([], lambda _: None, cancel.is_set)
            self.assertLess(time.monotonic() - started, 1)
            self.assertEqual(result.estado, "cancelado")
        finally:
            release.set(); timer.cancel()

    def test_continuation_merges_overlap_and_keeps_usage(self):
        values = iter([ResultadoGeneracion("abc", finish_reason="length", usage={"completion_tokens": 2}),
                       ResultadoGeneracion("bcdef", finish_reason="stop", usage={"completion_tokens": 3})])
        result = completar_generacion(lambda _: next(values), [])
        self.assertEqual(result, "abcdef")
        self.assertEqual(result.usage["completion_tokens"], 5)

    def test_continuation_budget_does_not_claim_completion(self):
        calls = []
        def generate(messages):
            calls.append(1)
            return ResultadoGeneracion("", finish_reason="length")
        result = completar_generacion(generate, [])
        self.assertEqual(len(calls), 3)
        self.assertTrue(result.incompleto)
        self.assertIn("límite de tokens", result.error)

    def test_deepseek_recovery_keeps_the_request_and_switches_thinking_for_the_run(self):
        from services.ai_agent import _invocar_con_stream
        client = ClienteAPIOnline("fixture", "https://api.deepseek.com", "deepseek-flash",
                                  max_tokens=400, parametros={"reasoning_effort": "high"})
        cortada = SSE([{"choices": [{"delta": {"reasoning_content": "partial"}, "finish_reason": "length"}]}])
        completa = lambda: SSE([{"choices": [{"delta": {"content": "Resultado"}, "finish_reason": "stop"}]}])
        request = {"role": "user", "content": "Crea el primer módulo del proyecto."}
        ajustes = {}
        with patch.object(client._sesion, "post", side_effect=[cortada, completa(), completa()]) as post:
            result = _invocar_con_stream(client, [request], lambda _: None, parametros_continuacion=ajustes)
            _invocar_con_stream(client, [request], lambda _: None, parametros_continuacion=ajustes)
        self.assertEqual(result, "Resultado")
        primera, reintento, siguiente = [call.kwargs["json"] for call in post.call_args_list]
        self.assertEqual(primera["thinking"], {"type": "enabled"})
        self.assertEqual(reintento["thinking"], {"type": "disabled"})
        self.assertEqual(siguiente["thinking"], reintento["thinking"])
        self.assertEqual(reintento["max_tokens"], primera["max_tokens"])
        self.assertEqual([m for m in reintento["messages"] if m["role"] == "user"], [request])
        self.assertFalse(any(m["role"] == "assistant" for m in reintento["messages"]))
        self.assertNotIn("thinking", client.parametros)

    def test_exhausted_native_continuation_keeps_the_partial_but_cannot_execute_it(self):
        call = {'id': 'partial', 'function': {'name': 'crear', 'arguments': '{"nombre":'}}
        result = completar_generacion(lambda _: ResultadoGeneracion('fragment',
            finish_reason='length', tool_calls=[call], reasoning_content='working'), [])
        self.assertTrue(result.incompleto)
        self.assertEqual(result, 'fragment')
        self.assertEqual(result.tool_calls, [call])
        self.assertEqual(result.reasoning_content, 'working')
        self.assertEqual(result.llamadas(), [])

    def test_disconnected_guided_json_is_regenerated_instead_of_concatenated(self):
        from types import SimpleNamespace
        from services.ai_agent import _invocar_con_stream
        class Guided:
            num_ctx, num_predict, format = 8192, 512, {'type': 'object'}
            def __init__(self): self.histories = []
            def stream(self, messages):
                self.histories.append(messages)
                if len(self.histories) == 1:
                    yield SimpleNamespace(content='{"herramienta":', response_metadata={}, usage_metadata={})
                    raise ConnectionError('stream interrupted')
                yield SimpleNamespace(content='{"herramienta":"responder","argumentos":{},"respuesta":"pending"}',
                    response_metadata={'done_reason': 'stop'}, usage_metadata={})
        client = Guided()
        result = _invocar_con_stream(client, [], lambda _: None)
        self.assertEqual(len(client.histories), 2)
        self.assertFalse(result.incompleto)
        self.assertEqual(json.loads(result)['respuesta'], 'pending')

    def test_empty_stop_is_retried_and_reported_as_incomplete(self):
        for reason in ('stop', None):
            calls = []
            def generate(messages):
                calls.append(messages)
                return ResultadoGeneracion('', finish_reason=reason, reasoning_content='reasoning only')
            result = completar_generacion(generate, [])
            self.assertEqual(len(calls), 3)
            self.assertEqual(result.estado, 'vacio')
            self.assertTrue(result.incompleto)

    def test_native_clone_preserves_code_profile_context_and_capabilities(self):
        client = ClienteAPIOnline('', 'http://localhost/v1', 'coder',
            context_window=65536, rol='codigo', tools_mode='si')
        clone = client.con_tools([{'type': 'function'}])
        self.assertEqual(clone.rol, 'codigo')
        self.assertEqual(clone.context_window, 65536)
        self.assertEqual(clone.tools_mode, 'si')

    def test_native_roles_survive_serialization(self):
        messages = [{"role": "assistant", "content": "", "tool_calls": [{"id": "x"}], "reasoning_content": "r"},
                    {"role": "tool", "tool_call_id": "x", "content": "done"}]
        self.assertEqual(convertir_mensajes(messages), messages)
        self.assertNotIn("Authorization", self.client()._cabeceras())

    def test_deepseek_tools_can_include_a_recovered_transcript(self):
        client = ClienteAPIOnline("fixture", "https://api.deepseek.com", "deepseek-flash",
                                  tools=[{"type": "function"}])
        historico = {"role": "assistant", "content": "Trabajo pendiente."}
        actual = {"role": "assistant", "reasoning_content": "reasoning",
                  "tool_calls": [{"id": "1"}], "content": ""}
        resultado = {"role": "tool", "tool_call_id": "1", "content": "resultado"}
        textual = {"role": "tool", "content": "resultado textual"}
        enviados = client._cuerpo([historico, actual, resultado, textual])["messages"]
        self.assertEqual(enviados[0]["role"], "user")
        self.assertIn(historico["content"], enviados[0]["content"])
        self.assertEqual(enviados[1:3], [actual, resultado])
        self.assertEqual(enviados[3]["role"], "user")

    def test_retry_classification_uses_status(self):
        self.assertFalse(ErrorAPI("bad", 401).reintentable)
        self.assertTrue(ErrorAPI("busy", 429).reintentable)

    def test_provider_abort_and_resource_cut_do_not_execute_complete_looking_tools(self):
        for reason in ('aborted', 'insufficient_system_resource'):
            response = SSE([{'choices': [{'delta': {'tool_calls': [{'index': 0, 'id': 'x',
                'function': {'name': 'crear', 'arguments': '{"nombre":"a.py","contenido":"value=1"}'}}]},
                'finish_reason': reason}]}])
            client = self.client()
            with patch.object(client._sesion, 'post', return_value=response):
                result = client.stream([], lambda _: None)
            self.assertEqual(result.estado, 'desconectado')
            self.assertIn(reason, result.error)
            self.assertEqual(result.llamadas(), [])

    def test_resource_cut_has_bounded_continuation_and_keeps_the_real_reason(self):
        calls = []
        def generate(_):
            calls.append(1)
            return ResultadoGeneracion('partial', finish_reason='insufficient_system_resource')
        result = completar_generacion(generate, [])
        self.assertEqual(len(calls), 3)
        self.assertTrue(result.incompleto)
        self.assertIn('insufficient_system_resource', result.error)

    def test_provider_content_filter_is_reported_without_retry_or_tool_execution(self):
        generate = lambda _: ResultadoGeneracion('partial', finish_reason='content_filter',
            tool_calls=[{'id': 'x', 'function': {'name': 'crear', 'arguments': '{}'}}])
        with patch('services.continuation.normalizar_resultado', wraps=lambda value: value) as count:
            result = completar_generacion(generate, [])
        self.assertEqual(count.call_count, 1)
        self.assertEqual(result.estado, 'rechazado')
        self.assertEqual(result.llamadas(), [])


class ProviderConfigurationTests(TestCase):
    def test_legacy_deepseek_flash_is_available_for_images_by_default(self):
        from model import provider_config
        from services.image_vision import preparar_vision
        profile = provider_config._normalizar({
            "base_url": "https://api.deepseek.com", "api_key": "fixture-key",
            "modelo_chat": "deepseek-flash", "modelo_codigo": "deepseek-v4-pro",
        })
        with patch.object(provider_config, "obtener_config_api", return_value=profile):
            self.assertEqual(preparar_vision("chat", True)["modelo_vision"], "deepseek-flash")
            self.assertEqual(preparar_vision("codigo", True)["modelo_vision"], "deepseek-flash")
            profile["vision"] = False
            with self.assertRaises(ValueError):
                preparar_vision("chat", True)

    def test_profile_output_limit_caps_requested_tokens_but_allows_smaller_requests(self):
        from services import ai_agent
        profile = {'api_key': 'fixture-key', 'base_url': 'http://127.0.0.1:1234/v1',
            'modelo_chat': 'chat', 'modelo_codigo': 'coder', 'max_tokens': 512}
        ai_agent.invalidar_cache_llm()
        try:
            with patch.object(ai_agent, '_rol_api_para_modelo', return_value='codigo'), patch.object(
                ai_agent, 'obtener_config_api', return_value=profile):
                self.assertEqual(ai_agent._obtener_llm('coder', 0, max_tokens=5000).max_tokens, 512)
                self.assertEqual(ai_agent._obtener_llm('coder', 0, max_tokens=64).max_tokens, 64)
        finally:
            ai_agent.invalidar_cache_llm()

    def test_basic_chat_tools_use_chat_profile_and_do_not_require_code_files(self):
        from langchain_core.messages import HumanMessage
        from services import ai_agent
        from services.tools import bucle
        client = ClienteAPIOnline('', 'http://localhost/v1', 'chat', rol='chat', tools_mode='no', max_tokens=128)
        roles = []
        def profile(role):
            roles.append(role)
            return {'tools_nativas': 'no' if role == 'chat' else 'si', 'context_window': 8192}
        def task(messages, generate, **kwargs):
            self.assertFalse(kwargs['es_codigo'])
            generate(messages)
            return {'respuesta': 'Recordatorio registrado correctamente.'}
        with patch.object(ai_agent, 'obtener_config_api', side_effect=profile), patch.object(
            ai_agent, '_construir_llm_alterno', return_value=None), patch.object(
            ai_agent, '_invocar_con_stream', return_value=ResultadoGeneracion('Respuesta.')), patch.object(
            bucle, 'ejecutar_tarea', side_effect=task), patch.object(client, 'con_tools', wraps=client.con_tools) as native:
            result = ai_agent._invocar_con_tools(client, [HumanMessage(content='Crea un recordatorio.')],
                False, lambda _: None, {}, None, 'Crea un recordatorio.', requiere_cambios=True)
        self.assertEqual(result, 'Recordatorio registrado correctamente.')
        self.assertEqual(set(roles), {'chat'})
        native.assert_not_called()

    def test_focused_api_turn_keeps_tools_for_files_downloads_and_installation(self):
        from langchain_core.messages import HumanMessage
        from services import ai_agent
        from services.tools import bucle

        client = ClienteAPIOnline("", "http://localhost/v1", "coder", max_tokens=512)
        disponibles = []

        def capturar(llm, *_args, **_kwargs):
            disponibles.append({t["function"]["name"] for t in llm.tools})
            return ResultadoGeneracion("Respuesta")

        def tarea(mensajes, generar, **_kwargs):
            generar(mensajes)
            generar([*mensajes, {"role": "system", "content": "CONTROL DE PROGRESO: resuelve el archivo pendiente."}])
            return {"respuesta": "Archivo guardado."}

        with patch.object(ai_agent, "obtener_config_api", return_value={"tools_nativas": "si"}), \
                patch.object(ai_agent, "_invocar_con_stream", side_effect=capturar), \
                patch.object(bucle, "ejecutar_tarea", side_effect=tarea):
            ai_agent._invocar_con_tools(client, [HumanMessage(content="Crea un launcher")],
                True, None, {}, None, "Crea un launcher", requiere_cambios=True)
        normal, enfocado = disponibles
        self.assertIn("leer", normal)
        self.assertNotIn("leer", enfocado)
        self.assertTrue({"crear", "descargar", "instalar", "probar"} <= enfocado)

    def test_migration_and_role_selection_preserve_legacy(self):
        from model import constantes
        from model.provider_config import guardar_perfil_api, obtener_config_api
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config_modelos.json"
            path.write_text(json.dumps({"API_KEY": "legacy", "MODELO_CHAT": "unchanged"}), encoding="utf-8")
            with patch.object(constantes, "_CONFIG_PATH", path):
                guardar_perfil_api("local", {"base_url": "http://127.0.0.1:1234/v1", "api_key": "", "requiere_clave": False}, roles={"codigo": "local"})
                profile = obtener_config_api("codigo")
                self.assertEqual(profile["perfil"], "local")
                self.assertEqual(profile["api_key"], "")
                self.assertTrue(path.with_suffix(".pre-v2.json").exists())
                self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["MODELO_CHAT"], "unchanged")

    def test_invalid_profile_is_not_written(self):
        from model import constantes
        from model.provider_config import guardar_perfil_api
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "config_modelos.json"
            with patch.object(constantes, "_CONFIG_PATH", path):
                with self.assertRaises(ValueError):
                    guardar_perfil_api("bad", {"base_url": "file:///a"})
                self.assertFalse(path.exists())


class NativeAgentTests(TestCase):
    def test_pending_plan_is_reused_when_resuming_before_the_first_file(self):
        from services.run_context import RunContext, usar
        from services.tools import bucle, cache_proyecto
        from services.tools.plan import Plan
        with tempfile.TemporaryDirectory() as td, patch("utils.workspace.ruta_base", return_value=td):
            sid = cache_proyecto.nueva_sesion("Crea el juego", canal="tecnico")
            with usar(RunContext.crear(sid, td, {})):
                cache_proyecto.guardar_sesion({"objetivo": "Crea el juego", "archivos": []})
                plan = Plan()
                plan.crear("Crear el módulo principal")
                cache_proyecto.guardar_plan(plan)
                res = bucle.ejecutar_tarea([], lambda _: ResultadoGeneracion(
                    finish_reason="length", error="Límite de tokens"), es_codigo=True,
                    objetivo="Continúa con este proyecto", max_pasos=1)
            self.assertEqual(res["plan"].items[0]["texto"], "Crear el módulo principal")
            visible = res["respuesta"].lower()
            self.assertNotIn("límite de tokens", visible)
            self.assertNotIn("limite de tokens", visible)
            self.assertNotIn("reanudar", visible)
            self.assertNotIn("trabajo quedó pendiente", visible)
            self.assertNotIn("clave", visible)

    def test_truncated_generation_compacts_silently_and_finishes(self):
        from services.run_context import RunContext, usar
        from services.tools import bucle

        class Gestor:
            def __init__(self):
                self.compactaciones = 0
                self.ultimos = []

            def preparar(self, mensajes, tools=None, objetivo="", forzar=False):
                self.compactaciones += 1
                self.ultimos = list(mensajes)
                return [*mensajes, {"role": "system",
                                    "content": "RESUMEN ACUMULADO: evidencia"}]

            def registrar_usage(self, usage):
                pass

        gestor = Gestor()
        llamadas = []

        def generate(mensajes):
            llamadas.append(mensajes)
            if len(llamadas) == 1:
                return ResultadoGeneracion(
                    "respuesta cortada", finish_reason="length",
                    error="La generación alcanzó el límite de tokens tras los reintentos")
            return "El proyecto tiene 199 componentes y 897 cables."

        with tempfile.TemporaryDirectory() as td, patch(
                "utils.workspace.ruta_base", return_value=td), usar(
                RunContext.crear("compact", td, {})):
            res = bucle.ejecutar_tarea(
                [{"role": "user", "content": "analiza el proyecto"}], generate,
                es_api=True, es_codigo=False, gestor_contexto=gestor,
                objetivo="analiza el proyecto", max_pasos=1)
        self.assertEqual(gestor.compactaciones, 1)
        self.assertEqual(len(llamadas), 2)
        self.assertIn("respuesta cortada",
                      "\n".join(str(m.get("content", ""))
                                for m in gestor.ultimos))
        self.assertIn("199 componentes", res["respuesta"])
        visible = res["respuesta"].lower()
        self.assertNotIn("límite de tokens", visible)
        self.assertNotIn("reanudar", visible)

    def test_exhausted_truncation_hides_technical_limit_from_user(self):
        from services.run_context import RunContext, usar
        from services.tools import bucle

        class Gestor:
            def preparar(self, *args, **kwargs):
                raise ValueError("no cabe")

            def registrar_usage(self, usage):
                pass

        def generate(mensajes):
            return ResultadoGeneracion(
                "respuesta parcial", finish_reason="length",
                error="La generación alcanzó el límite de tokens tras los reintentos")

        eventos = []
        with tempfile.TemporaryDirectory() as td, patch(
                "utils.workspace.ruta_base", return_value=td), usar(
                RunContext.crear("sin-token", td, {})):
            res = bucle.ejecutar_tarea(
                [{"role": "user", "content": "analiza"}], generate,
                emitir=eventos.append, es_api=True, es_codigo=False,
                gestor_contexto=Gestor(), objetivo="analiza", max_pasos=1)
        visible = (res["respuesta"] + "\n" + json.dumps(eventos, ensure_ascii=False)).lower()
        self.assertNotIn("límite de tokens", visible)
        self.assertNotIn("reanudar", visible)
        self.assertNotIn("trabajo quedó pendiente", visible)

    def test_tool_result_is_paired_by_id(self):
        from services.tools import bucle
        with tempfile.TemporaryDirectory() as td, patch("utils.workspace.ruta_base", return_value=td):
            seen = []
            def generate(messages):
                seen.append(list(messages))
                if len(seen) == 1:
                    return ResultadoGeneracion(tool_calls=[{"id": "list_1", "function": {"name": "listar", "arguments": "{}"}}], finish_reason="tool_calls")
                return "Inspección terminada."
            bucle.ejecutar_tarea([{"role": "user", "content": "inspecciona"}], generate, objetivo="inspecciona", max_pasos=2)
            tool = [m for m in seen[1] if m.get("role") == "tool"][-1]
            self.assertEqual(tool["tool_call_id"], "list_1")
            self.assertTrue(tool["content"])

    def test_truncated_native_write_is_never_executed(self):
        from services.tools import bucle
        with tempfile.TemporaryDirectory() as td, patch("utils.workspace.ruta_base", return_value=td):
            result = ResultadoGeneracion(finish_reason="length", tool_calls=[{"id": "x", "function": {"name": "crear", "arguments": '{"nombre":"a.txt"'}}])
            bucle.ejecutar_tarea([], lambda _: result, objetivo="crea archivo", max_pasos=2)
            self.assertFalse((Path(td) / "a.txt").exists())
