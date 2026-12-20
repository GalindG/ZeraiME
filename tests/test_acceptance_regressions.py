"""Defectos observados al crear y retomar un proyecto real con el agente."""
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

from services.run_context import RunContext, usar


class AcceptanceRegressions(TestCase):
    def test_denied_check_preserves_single_file_without_reprompting(self):
        from services.confirmaciones import confirmaciones
        from services import session_checkpoint
        from services.tools import bucle, cache_proyecto as cache
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            requests = []
            turns = iter(['[TOOL: crear | archivo: suma.py | contenido: x = 1]',
                          '[TOOL: ejecutar | comando: python suma.py]'])
            with usar(RunContext.crear(sid, td, {})), confirmaciones(
                    lambda action, _: requests.append(action) or False), patch.object(
                    bucle, '_puerta_de_calidad', return_value=[]) as gate:
                result = bucle.ejecutar_tarea([], lambda _: next(turns, 'Fin'),
                    objetivo='Crea suma.py', es_codigo=True, max_pasos=5)
                self.assertEqual(requests, ['ejecutar'])
                self.assertEqual(result['motivo_cierre'], 'permiso')
                self.assertEqual(result['pasos'], 2)
                self.assertEqual(session_checkpoint.cargar()['estado'], 'pendiente')
                self.assertEqual(Path(td, 'suma.py').read_text().strip(), 'x = 1')
                gate.assert_not_called()

    def test_desktop_gate_launches_and_captures_even_with_passing_unit_tests(self):
        from services.tools import bucle, traza
        from services.tools.result import ResultadoHerramienta
        receta = {'ok': True, 'ui': 'desktop', 'receta': {'probar': ['tests'], 'ejecutar': ['python launcher.py']}}
        with tempfile.TemporaryDirectory() as td, usar(RunContext('desktop', td)), \
                patch('services.tools.entorno.detectar', return_value=receta), \
                patch('services.tools.pruebas._h_probar', return_value='OK 2 pruebas'), \
                patch('services.tools.escritorio.ejecutar_ui',
                      return_value=ResultadoHerramienta(True, 'OK', artefactos=('inicio.png',))) as ui:
            Path(td, 'launcher.py').write_text('pass\n')
            Path(td, 'inicio.png').touch()
            registro = traza.Traza(guardar_log=False)
            self.assertEqual(bucle._verificacion_ejecutable(['launcher.py'], registro, 1), [])
            self.assertEqual(bucle._verificacion_ejecutable(['launcher.py'], registro, 2), [])
            ui.assert_called_once_with({'comando': 'python launcher.py', 'cwd': '.'}, verificacion=True)
            self.assertTrue(any(e.get('accion') == 'captura' for e in registro.eventos))
            registro.evento('flujo_escritorio', ok=False, detalle='assert_title falló')
            self.assertIn('assert_title falló',
                          bucle._verificacion_ejecutable(['launcher.py'], registro, 3)[0])

    def test_desktop_failure_at_last_step_gives_constructor_a_repair_round(self):
        from services.tools import bucle
        from services.tools.result import ResultadoHerramienta
        mensajes = [{'role': 'user', 'content': 'Construye una app de escritorio'}]
        visto = []

        def generar(historial):
            visto.append(historial[:])
            if len(visto) == 1:
                return "[TOOL: crear | nombre: launcher.py | contenido: import tkinter; tkinter.Tk().mainloop()][/TOOL]"
            if len(visto) == 2:
                return "[TOOL: agregar | nombre: launcher.py | contenido: # arreglo de prueba]"
            return "Comprobado."

        with tempfile.TemporaryDirectory() as td, usar(RunContext('desktop', td)), \
                patch('services.tools.escritorio.ejecutar_ui', side_effect=[
                    ResultadoHerramienta(False, 'AttributeError: Kart.mesh', 'error'),
                    ResultadoHerramienta(True, 'OK', artefactos=('inicio.png',)),
                ]) as ui:
            Path(td, 'inicio.png').touch()
            resultado = bucle.ejecutar_tarea(mensajes, generar, max_pasos=1,
                objetivo=mensajes[0]['content'], es_codigo=True, es_api=True)
        self.assertGreater(len(visto), 1, resultado['respuesta'])
        self.assertTrue(any('AttributeError: Kart.mesh' in m['content'] for m in visto[1]))
        self.assertEqual(ui.call_count, 2)
        self.assertFalse(resultado['agotado'])

    def test_resuming_pending_desktop_reproduces_the_startup_failure_first(self):
        from services import session_checkpoint as checkpoint
        from services.tools import bucle, cache_proyecto as cache
        from services.tools.result import ResultadoHerramienta
        mensajes = [{'role': 'user', 'content': 'Continúa con el proyecto'}]
        entradas = []

        def generar(historial):
            entradas.append(historial[:])
            return 'Queda pendiente.'

        with tempfile.TemporaryDirectory() as td, usar(RunContext('desktop-resume', td)), \
                patch('services.tools.escritorio.ejecutar_ui',
                      return_value=ResultadoHerramienta(False, 'TclError: invalid color', 'error')) as ui:
            Path(td, 'launcher.py').write_text('import tkinter\n')
            cache.guardar_sesion({'objetivo': 'Crea una app', 'archivos': ['launcher.py']})
            checkpoint.actualizar(estado='pendiente')
            self.assertTrue(cache.retomar_sesion('desktop-resume'))
            self.assertTrue(cache.cargar_sesion()['agotado'])
            resultado = bucle.ejecutar_tarea(mensajes, generar, max_pasos=1,
                objetivo=mensajes[0]['content'], es_codigo=True, es_api=True)
        self.assertTrue(any('TclError: invalid color' in m['content'] for m in entradas[0]))
        ui.assert_called_once()
        self.assertTrue(resultado['agotado'])

    def test_project_root_includes_root_files_alongside_static_subdirectories(self):
        from services.tools.bucle import _raiz_proyecto
        self.assertEqual(_raiz_proyecto(['main.py', 'static/app.js', 'test_app.py']), '.')
        self.assertEqual(_raiz_proyecto(['project/main.py', 'project/static/app.js']), 'project')
        self.assertEqual(_raiz_proyecto(['one/main.py', 'other/app.py']), '.')

    def test_final_gate_checks_an_untouched_broken_dependency_in_the_existing_project(self):
        from services.tools import bucle, traza, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('entry.py', 'import dependency\n')
                crear_archivo_ws('dependency.py', 'value = (\n')
                cache.guardar_sesion({'archivos': ['entry.py', 'dependency.py']})
                problems = bucle._puerta_de_calidad(['entry.py'], traza.Traza(guardar_log=False), 1)
                self.assertTrue(any('dependency.py' in problem for problem in problems), problems)
                self.assertEqual(leer_archivo_ws('dependency.py')['texto'], 'value = (\n')

    def test_install_suggestion_does_not_replace_actual_test_interpreter(self):
        from services.tools.entorno import _receta_python
        with tempfile.TemporaryDirectory() as td:
            Path(td, 'test_app.py').write_text('import unittest\nclass Tests(unittest.TestCase):\n    pass\n')
            recipe = _receta_python(td, ['requirements.txt', 'test_app.py'], 'main.py', True)
            self.assertIn('venv', recipe['instalar'][0])
            self.assertEqual(recipe['probar'], ['python -m unittest discover -q'])
            self.assertEqual(recipe['runtime'], 'python')

    def test_templates_are_syntax_checked_without_a_fake_dom(self):
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('s', td, {})):
            crear_archivo_ws('app.js', 'document.querySelector("form").addEventListener("submit", () => {});')
            with patch('services.tools.verificador_js.verificar_js') as simulated, patch(
                'services.tools.verificador_js.verificar_sintaxis_js', return_value=(True, 'syntax only')
            ):
                self.assertTrue(bucle._verificar_archivo('app.js', traza.Traza(guardar_log=False), 1)[0])
                self.assertTrue(bucle._verificar_silencioso('app.js')[0])
            simulated.assert_not_called()

    def test_mixed_suite_never_passes_by_ignoring_pytest_functions(self):
        from services.tools.pruebas import _h_probar
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('mixed-tests', td, {})):
            Path(td, 'test_mixed.py').write_text(
                'import unittest\nclass Unit(unittest.TestCase):\n'
                '    def test_ok(self): self.assertTrue(True)\n'
                'def test_function():\n    assert False, "must not be ignored"\n', encoding='utf-8')
            result = _h_probar({})
            # Tanto el fallo real como la ausencia de pytest son fallos;
            # ejecutar solo TestCase daría un éxito parcial engañoso.
            self.assertTrue(result.startswith('FALLÓ'), result)
            self.assertIn('pytest', result)

    def test_query_strings_do_not_make_real_scripts_look_missing(self):
        from services.tools import bucle
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('s', td, {})):
            crear_archivo_ws('index.html', '<script src="app.js?v=2"></script>')
            crear_archivo_ws('app.js', 'console.log("loaded");')
            self.assertEqual(bucle._chequear_consistencia_proyecto(['index.html', 'app.js']), [])

    def test_server_mounts_are_verified_over_http_not_guessed_from_disk(self):
        from services.tools import bucle
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('s', td, {})):
            crear_archivo_ws('main.py', 'from fastapi import FastAPI\napp = FastAPI()\n')
            crear_archivo_ws('static/index.html', '<script src="static/app.js"></script>')
            crear_archivo_ws('static/app.js', 'console.log("loaded");')
            self.assertEqual(bucle._chequear_consistencia_proyecto(['main.py', 'static/index.html', 'static/app.js']), [])

    def test_unknown_server_is_never_selected_by_port_guessing(self):
        from services.tools import bucle
        with patch('services.tools.ejecutar.listar_procesos', return_value=[]), patch(
            'services.tools.ejecutar._puerto_abierto', return_value=True
        ) as probe:
            self.assertEqual(bucle._url_servidor_activo(), '')
            probe.assert_not_called()

    def test_constructor_search_never_loads_the_desktop_file_index(self):
        from services.tools.catalogo import _h_buscar_archivos
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('buscar', td, {})), patch(
            'services.file_search_engine.FileIndexer.cargar_cache', side_effect=AssertionError('índice externo'),
        ), patch('services.file_search_engine.FileIndexer._guardar_cache') as guardar:
            Path(td, 'documento_privado.txt').touch()
            resultado = _h_buscar_archivos({'consulta': 'documento_privado'})
            self.assertIn('documento_privado.txt', resultado)
            guardar.assert_not_called()

    def test_text_commands_preserve_shell_quotes_and_current_directory(self):
        from services.tools.protocolo import extraer_llamadas
        for command in ('python -c "print(1)"', 'python -m compileall -q .'):
            result = extraer_llamadas('[TOOL: ejecutar | comando: ' + command + ']')
            self.assertEqual(result[0]['params']['comando'], command)

    def test_asgi_recipe_starts_the_real_backend_with_an_automatic_port(self):
        import requests
        from services.tools import entorno, ejecutar
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('asgi-recipe', td, {})):
            Path(td, 'backend.py').write_text(
                'from fastapi import FastAPI as Server\napplication = Server()\n'
                '@application.get("/health")\ndef health(): return {"status": "ready"}\n', encoding='utf-8')
            recipe = entorno._receta_python(td, ['backend.py', 'static/index.html'], 'static/index.html', True)
            command = recipe['ejecutar'][0]
            for flag in ('{puerto}', 'auto'):
                try:
                    result = ejecutar.iniciar_segundo_plano(command.replace('{puerto}', flag),
                        puerto='auto', esperar=8, persistente=False)
                    self.assertTrue(result.get('ok') and result.get('puerto_listo'), result)
                    response = requests.get(f"http://127.0.0.1:{result['puerto']}/health", timeout=3)
                    self.assertEqual(response.json(), {'status': 'ready'})
                finally:
                    ejecutar.detener_todos(True)

    def test_plan_tracks_style_and_documentation_files_too(self):
        from services.tools.bucle import _archivos_en_paso
        self.assertEqual(_archivos_en_paso('Crear static/style.css y README.md'), ['static/style.css', 'README.md'])

    def test_plan_resolves_unique_nested_files_and_requires_exact_explicit_paths(self):
        from services.tools.bucle import _archivo_del_plan
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('plan', td, {})):
            for carpeta in ('static', 'admin'):
                Path(td, carpeta).mkdir()
                Path(td, carpeta, 'style.css').touch()
            archivos = ['static/style.css', 'admin/style.css']
            self.assertTrue(_archivo_del_plan('style.css', archivos[:1]))
            self.assertTrue(_archivo_del_plan('static/style.css', archivos))
            self.assertIsNone(_archivo_del_plan('style.css', archivos))
            self.assertIsNone(_archivo_del_plan('wrong/style.css', archivos))

    def test_server_restart_remains_current_after_writing_verification_script(self):
        from services.tools import bucle, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('main.py', 'from fastapi import FastAPI\napp = FastAPI()\n')
                cache.guardar_sesion({'archivos': ['main.py']})
                turns = iter([
                    '[TOOL: agregar | nombre: main.py | contenido: version = 2]',
                    '[TOOL: ejecutar | comando: python -m uvicorn main:app | segundo_plano: true | puerto: auto]',
                    '[TOOL: crear | nombre: cache/check.py | contenido: print(2)]',
                    'Cambios verificados.',
                ])
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]), patch(
                    'services.tools.ejecutar.iniciar_segundo_plano',
                    return_value={'ok': True, 'pid': 3, 'puerto': 8000, 'puerto_listo': True},
                ):
                    result = bucle.ejecutar_tarea([], lambda _: next(turns), objetivo='edita main.py',
                        es_codigo=True, es_api=True, max_pasos=4, pedir_permiso=lambda *_: True)
                self.assertEqual(result['respuesta'], 'Cambios verificados.')
                self.assertIn('cache/check.py', result['archivos'])

    def test_a_comment_is_not_a_javascript_implementation(self):
        from services.tools import bucle
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('empty', td, {})):
            crear_archivo_ws('app.js', '// Código para app.js')
            self.assertTrue(bucle._chequear_completitud(['app.js']))

    def test_module_repair_preserves_fetch_and_has_no_game_constraints(self):
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('module', td, {})):
            crear_archivo_ws('client.js', '// pendiente')
            proposal = 'async function load() { return await fetch("/api/items"); }\nload();\n'
            prompts = []
            def generate(messages):
                prompts.extend(messages)
                return proposal
            applied = bucle._regenerar_archivo_completo('client.js', 'sin implementación',
                'Consultar los elementos de la API existente', generate, '<button id="load">Leer</button>',
                traza.Traza(guardar_log=False), 1, presupuesto={'max_candidatos': 1})
            self.assertTrue(applied)
            self.assertEqual(leer_archivo_ws('client.js')['texto'], proposal)
            instructions = '\n'.join(m['content'] for m in prompts)
            self.assertNotIn('requestAnimationFrame', instructions)
            self.assertNotIn('sin depender de fetch', instructions)
            self.assertIn('contratos', instructions)

    def test_invalid_python_proposal_does_not_replace_the_original(self):
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('module', td, {})):
            original = '# módulo pendiente\n'
            crear_archivo_ws('data.py', original)
            applied = bucle._regenerar_archivo_completo('data.py', 'sin implementación',
                'Procesar datos', lambda _: 'def broken(:\n    return 1', '',
                traza.Traza(guardar_log=False), 1, presupuesto={'max_candidatos': 1})
            self.assertFalse(applied)
            self.assertEqual(leer_archivo_ws('data.py')['texto'], original)

    def test_a_truncated_action_can_receive_a_separate_validated_module_proposal(self):
        from services.generation import ResultadoGeneracion
        from services.tools import bucle, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                turns = iter([ResultadoGeneracion('{"herramienta":"editar","argumentos":{"nombre":"value.py","nuevo":"value = 999', finish_reason='length'),
                    'value = 2\n', 'Cambio guardado; queda comprobar su comportamiento.'])
                seen = []
                def generate(messages):
                    seen.append(messages)
                    return next(turns)
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], generate, objetivo='corrige value.py', es_codigo=True, max_pasos=3)
                self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 2\n')
                self.assertEqual(len(seen), 3)
                self.assertIn('value.py', result['archivos'])
                self.assertTrue(any('acción parcial NO se ejecutó' in m.get('content', '') for m in seen[-1]))

    def test_an_incomplete_module_proposal_never_replaces_a_parseable_original(self):
        from services.generation import ResultadoGeneracion
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('partial-proposal', td, {})):
            crear_archivo_ws('value.py', 'value = 1\n')
            response = ResultadoGeneracion('value = 2\n', finish_reason='length')
            self.assertFalse(bucle._regenerar_archivo_completo('value.py', 'acción cortada', 'corrige value.py',
                lambda _: response, '', traza.Traza(guardar_log=False), 1, {'max_candidatos': 1}))
            self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 1\n')

    def test_module_proposal_receives_the_complete_source_including_late_contracts(self):
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('complete-source', td, {})):
            original = 'padding = 1\n' * 700 + 'def late_contract():\n    return 1\n'
            crear_archivo_ws('module.py', original)
            proposal = 'padding = 2\ndef late_contract():\n    return 1\n'
            def generate(messages):
                self.assertIn(original, messages[-1]['content'])
                return proposal
            self.assertTrue(bucle._regenerar_archivo_completo('module.py', 'actualiza padding', 'conserva contratos',
                generate, '', traza.Traza(guardar_log=False), 1, {'max_candidatos': 1}))
            self.assertEqual(leer_archivo_ws('module.py')['texto'], proposal)

    def test_module_proposal_continues_length_without_applying_partial_code(self):
        from types import SimpleNamespace
        from services.ai_agent import _invocar_con_stream
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('continue-proposal', td, {})):
            crear_archivo_ws('value.py', 'value = 1\n')
            turns = iter([('def update():\n    return ', 'length'), ('return 2\n', 'stop')])
            calls = []
            owner = self
            class Client:
                num_ctx, num_predict, format = 8192, 1536, None
                def stream(self, messages):
                    owner.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 1\n')
                    calls.append(messages)
                    content, reason = next(turns)
                    yield SimpleNamespace(content=content, response_metadata={'done_reason': reason})
            def generate(messages):
                return _invocar_con_stream(Client(), messages, lambda _: None)
            self.assertTrue(bucle._regenerar_archivo_completo('value.py', 'corrige', 'conserva contratos',
                generate, '', traza.Traza(guardar_log=False), 1, {'max_candidatos': 1}))
            self.assertEqual(len(calls), 2)
            self.assertEqual(leer_archivo_ws('value.py')['texto'], 'def update():\n    return 2\n')
            self.assertEqual(calls[1][-2].type, 'ai')

    def test_stagnating_local_agent_can_propose_the_module_it_actually_read(self):
        from services.tools import bucle, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                turns = iter(['[TOOL: leer | nombre: value.py]',
                    '[TOOL: plan | items: Revisar módulo]',
                    '[TOOL: plan | items: Revisar módulo]',
                    '[TOOL: plan | items: Revisar módulo]',
                    'value = 2\n', 'Cambio aplicado y comprobado.'])
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], lambda _: next(turns), objetivo='actualiza value.py',
                        es_codigo=True, max_pasos=5)
                self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 2\n')
                self.assertEqual(result['archivos'], ['value.py'])
                self.assertEqual(result['respuesta'], 'Cambio aplicado y comprobado.')

    def test_stagnation_without_confirmed_changes_preserves_pending_without_native_json(self):
        import json
        from services.generation import ResultadoGeneracion
        from services.tools import bucle, cache_proyecto as cache
        from services import session_checkpoint
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('stalled-native', td, {})):
            result = ResultadoGeneracion('{"herramienta":"plan","argumentos":{"items":"Revisar"},"respuesta":""}',
                tool_calls=[{'id': 'p', 'type': 'function', 'function': {
                    'name': 'plan', 'arguments': json.dumps({'items': 'Revisar'})}}])
            response = bucle.ejecutar_tarea([], lambda _: result, objetivo='crea un módulo', es_codigo=True, max_pasos=3)
            self.assertTrue(response['agotado'])
            self.assertNotIn('herramienta', response['respuesta'])
            self.assertIn('pendiente', response['respuesta'])
            self.assertEqual(session_checkpoint.cargar()['estado'], 'pendiente')

    def test_module_proposal_does_not_overwrite_an_edit_made_during_generation(self):
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('concurrent-source', td, {})):
            crear_archivo_ws('value.py', 'value = 1\n')
            def generate(_):
                crear_archivo_ws('value.py', 'value = 3\n', sobrescribir=True)
                return 'value = 2\n'
            self.assertFalse(bucle._regenerar_archivo_completo('value.py', 'corrige', 'conserva trabajo',
                generate, '', traza.Traza(guardar_log=False), 1, {'max_candidatos': 1}))
            self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 3\n')

    def test_unknown_write_outcome_blocks_automatic_module_proposal(self):
        from services.generation import ResultadoGeneracion
        from services import session_checkpoint as checkpoint
        from services.tools import bucle, traza
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, usar(RunContext.crear('unknown-proposal', td, {})):
            crear_archivo_ws('value.py', 'value = 1\n')
            checkpoint.actualizar(por_revisar=[{'escritura': True, 'tool': 'editar'}])
            generate = Mock()
            partial = ResultadoGeneracion('{"herramienta":"editar","argumentos":{"nombre":"value.py"', finish_reason='length')
            self.assertIsNone(bucle._proponer_tras_accion_cortada(partial, 'corrige', generate, generate,
                traza.Traza(guardar_log=False), 1, {}, None))
            generate.assert_not_called()

    def test_native_tools_receive_rollback_diagnostics_instead_of_a_stale_ok(self):
        import json
        from services.generation import ResultadoGeneracion
        from services import session_checkpoint as checkpoint
        from services.tools import bucle, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                seen = []
                def generate(messages):
                    seen.append(messages)
                    if len(seen) == 2:
                        feedback = next(m['content'] for m in messages if m.get('tool_call_id') == 'bad')
                        self.assertIn('SyntaxError', feedback)
                        self.assertIn('NO está aplicado', feedback)
                        self.assertTrue(checkpoint.cargar()['ultima_operacion']['revertido'])
                        self.assertFalse(checkpoint.cargar()['ultima_operacion']['ok'])
                    if len(seen) <= 2:
                        return ResultadoGeneracion(tool_calls=[{'id': 'bad' if len(seen) == 1 else 'fixed',
                            'function': {'name': 'editar', 'arguments': json.dumps({'nombre': 'value.py',
                                'lineas': '1-1', 'nuevo': 'if:' if len(seen) == 1 else 'value = 2'})}}], finish_reason='tool_calls')
                    return 'Cambio corregido y aplicado.'
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], generate, objetivo='corrige value.py', es_codigo=True, max_pasos=4)
                self.assertEqual(len(seen), 3)
                self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 2\n')
                self.assertEqual(result['respuesta'], 'Cambio corregido y aplicado.')

    def test_repeated_invalid_edits_can_yield_a_validated_independent_proposal(self):
        from services.tools import bucle, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                turns = iter(['[TOOL: editar | nombre: value.py | lineas: 1-1 | nuevo: if:]',
                    '[TOOL: editar | nombre: value.py | lineas: 1-1 | nuevo: if:]',
                    'value = 2\n', 'Cambio guardado para comprobar.'])
                calls = []
                def generate(messages):
                    calls.append(messages)
                    return next(turns)
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], generate, objetivo='corrige value.py', es_codigo=True, max_pasos=4)
                self.assertEqual(len(calls), 4)
                self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 2\n')
                self.assertIn('Dos ediciones fallaron', calls[2][-1]['content'])
                self.assertEqual(result['respuesta'], 'Cambio guardado para comprobar.')

    def test_local_module_edits_receive_real_test_failures_before_trying_another_copy(self):
        from services.tools import bucle, cache_proyecto as cache
        from services import session_checkpoint
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                crear_archivo_ws('test_value.py', 'import unittest\nimport value\n'
                    'class Values(unittest.TestCase):\n'
                    '    def test_contract(self):\n        self.assertEqual(value.value, 2)\n')
                crear_archivo_ws('assets/style.css', 'body { color: black; }\n')
                cache.guardar_sesion({'archivos': ['value.py', 'test_value.py', 'assets/style.css']})
                cache.marcar_continuacion()
                turns = iter(['[TOOL: editar | nombre: value.py | lineas: 1-1 | nuevo: value = 300]',
                    '[TOOL: editar | nombre: value.py | lineas: 1-1 | nuevo: value = 4000]',
                    'value = 2\n', 'Valor corregido y pruebas aprobadas.'])
                calls = []
                def generate(messages):
                    calls.append(list(messages))
                    return next(turns)
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], generate, objetivo='value.py debe devolver el valor 2',
                        es_codigo=True, max_pasos=4)
                self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 2\n')
                self.assertIn('AssertionError', '\n'.join(m.get('content', '') for m in calls[1]))
                self.assertIn('Diagnóstico ejecutable', calls[2][-1]['content'])
                self.assertTrue(session_checkpoint.cargar()['verificacion_modulo']['ok'])
                self.assertEqual(result['respuesta'], 'Valor corregido y pruebas aprobadas.')

    def test_editing_context_refreshes_line_numbers_after_a_change(self):
        from services.tools import bucle, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'a = 1\nb = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                cache.marcar_continuacion()
                seen = []
                def generate(messages):
                    seen.append(messages)
                    if len(seen) == 1:
                        return '[TOOL]\nnombre: editar\narchivo: value.py\nlineas: 1-1\nnuevo:\na = 2\ninserted = True\n[/TOOL]'
                    if len(seen) == 2:
                        sources = [m['content'] for m in messages if str(m.get('content', '')).startswith('--- value.py')]
                        self.assertEqual(len(sources), 1)
                        self.assertIn('3| b = 1', sources[0])
                        self.assertIn('1| a = 2', sources[0])
                        self.assertFalse(any('ejemplo lineas:' in m.get('content', '') for m in messages))
                        return '[TOOL: editar | nombre: value.py | lineas: 3-3 | nuevo: b = 2]'
                    return 'Ambos cambios guardados.'
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], generate, objetivo='corrige value.py', es_codigo=True, max_pasos=4)
                self.assertEqual(leer_archivo_ws('value.py')['texto'], 'a = 2\ninserted = True\nb = 2\n')
                self.assertEqual(result['respuesta'], 'Ambos cambios guardados.')

    def test_failed_validation_does_not_repeat_a_success_claim(self):
        from services.tools.bucle import _cierre_con_problemas
        text = _cierre_con_problemas(['app.py'], ['tests exit 1'], 'Listo, todo funciona')
        self.assertNotIn('Listo', text)
        self.assertIn('pendiente', text)
        self.assertIn('tests exit 1', text)

    def test_a_modification_without_edits_is_saved_as_pending(self):
        from services.tools import bucle, cache_proyecto as cache
        from services.tools.plan import Plan
        from services import session_checkpoint
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1')
                cache.guardar_sesion({'archivos': ['value.py']})
                plan = Plan.from_dict({'items': [{'texto': 'Crear value.py', 'hecho': True}]})
                result = bucle.ejecutar_tarea([], lambda _: 'Listo, todo cambiado.',
                    objetivo='corrige value.py', es_codigo=True, plan=plan, max_pasos=2)
                self.assertIn('pendiente', result['respuesta'])
                self.assertNotIn('Listo', result['respuesta'])
                self.assertEqual(session_checkpoint.cargar()['estado'], 'pendiente')

    def test_a_reverted_edit_is_not_reported_as_a_confirmed_change(self):
        from services.tools import bucle, cache_proyecto as cache
        from services.tools.plan import Plan
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                cache.marcar_continuacion()
                plan = Plan.from_dict({'items': [{'texto': 'Crear value.py', 'hecho': True}]})
                turns = iter(['[TOOL: editar | nombre: value.py | lineas: 1-1 | nuevo: if:]', 'Listo, modificado correctamente.'])
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], lambda _: next(turns), objetivo='corrige value.py',
                        es_codigo=True, plan=plan, max_pasos=3)
                self.assertEqual(leer_archivo_ws('value.py')['texto'], 'value = 1\n')
                self.assertEqual(result['archivos'], [])
                self.assertIn('pendiente', result['respuesta'])
                self.assertNotIn('Listo', result['respuesta'])

    def test_completed_historical_plan_does_not_end_a_new_change_after_one_write(self):
        from services.tools import bucle, cache_proyecto as cache
        from services.tools.plan import Plan
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                plan = Plan.from_dict({'items': [{'texto': 'Crear value.py', 'hecho': True}]})
                turns = iter([
                    '[TOOL: editar | nombre: value.py | lineas: 1-1 | nuevo: value = 2]',
                    '[TOOL: agregar | nombre: value.py | contenido: label = "ready"]',
                    '[TOOL: ejecutar | comando: python -c "import value; assert value.value == 2; assert value.label == \'ready\'" ]',
                    'Cambio y comprobación completados.'
                ])
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    result = bucle.ejecutar_tarea([], lambda _: next(turns),
                        objetivo='añade funcionalidad a value.py', es_codigo=True, plan=plan,
                        pedir_permiso=lambda *_: True, max_pasos=5)
                self.assertEqual(result['pasos'], 4, [e for e in result['eventos'] if e.get('tipo') in ('tool_fin', 'aviso', 'fin')])
                self.assertIn('label = "ready"', leer_archivo_ws('value.py')['texto'])
                self.assertTrue(any(e.get('tipo') == 'tool_fin' and e.get('nombre') == 'ejecutar' and e.get('ok') for e in result['eventos']))
                self.assertEqual(result['respuesta'], 'Cambio y comprobación completados.')

    def test_distinct_execution_checks_count_as_progress(self):
        from services.tools import bucle
        from services.tools import cache_proyecto as cache
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                cache.guardar_sesion({'archivos': ['existing.py']})
                turns = iter([f'[TOOL: ejecutar | comando: python -c "print({i})"]' for i in range(4)] + ['Verificación completada.'])
                events = []
                result = bucle.ejecutar_tarea([], lambda _: next(turns), objetivo='verifica', es_codigo=False,
                    pedir_permiso=lambda *_: True, max_pasos=6, emitir=events.append)
                self.assertEqual(result['respuesta'], 'Verificación completada.', [e for e in events if e['tipo'] == 'tool_fin'])
                self.assertEqual(result['pasos'], 5)
                self.assertIn('existing.py', cache.cargar_sesion()['archivos'])

    def test_unchanged_read_results_trigger_action_guidance_without_blocking_real_edits(self):
        from services.tools import bucle, cache_proyecto as cache
        from utils.workspace import crear_archivo_ws, leer_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('value.py', 'value = 1\n')
                cache.guardar_sesion({'archivos': ['value.py']})
                seen = []
                def generate(messages):
                    seen.append(list(messages))
                    if len(seen) <= 3:
                        return '[TOOL: leer | nombre: value.py]'
                    if len(seen) == 4:
                        return '[TOOL: editar | nombre: value.py | lineas: 1-1 | nuevo: value = 2]'
                    return 'Cambio aplicado y guardado.'
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    bucle.ejecutar_tarea([], generate, objetivo='corrige value.py', es_codigo=True, max_pasos=5)
                self.assertTrue(any(m.get('content', '').startswith('CONTROL DE PROGRESO:') for m in seen[3]))
                self.assertIn('value = 2', leer_archivo_ws('value.py')['texto'])

    def test_api_breaks_repeated_reads_and_targets_the_missing_launcher(self):
        from services.tools import bucle, cache_proyecto as cache
        from services.tools.plan import Plan
        from utils.workspace import crear_archivo_ws

        with tempfile.TemporaryDirectory() as td, patch("utils.workspace.ruta_base", return_value=td):
            sid = cache.nueva_sesion("Crea una aplicación", canal="tecnico")
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws("core.py", "value = 1\n")
                cache.guardar_sesion({"objetivo": "Crea una aplicación", "archivos": ["core.py"]})
                plan = Plan()
                plan.crear("Implementar core.py; Crear Iniciar.bat y launcher.py")
                cache.guardar_plan(plan)
                llamadas = []

                def generar(mensajes):
                    llamadas.append(mensajes)
                    if not any(m["content"].startswith("CONTROL DE PROGRESO:") and "launcher.py" in m["content"]
                               for m in mensajes if m["role"] == "system"):
                        return "[TOOL: leer | nombre: core.py]"
                    if not (Path(td) / "launcher.py").is_file():
                        return ("[TOOL: leer | nombre: core.py]\n"
                                "[TOOL: crear | nombre: launcher.py | contenido: print('arranque')]")
                    return "Launcher guardado."

                with patch.object(bucle, "_puerta_de_calidad", return_value=[]):
                    res = bucle.ejecutar_tarea([], generar, es_api=True, es_codigo=True,
                        objetivo="Continúa el proyecto", max_pasos=12)
                self.assertIn("launcher.py", res["archivos"])
                self.assertLess(len(llamadas), 8)
                self.assertTrue(any("Lectura aplazada" in str(e.get("resultado", "")) for e in res["eventos"]))

    def test_existing_ollama_does_not_download_or_kill_processes(self):
        from services import ollama_launcher as launcher
        with patch.object(launcher.requests, 'get', return_value=Mock(status_code=200)), patch.object(
            launcher, 'asegurar_modelos_descargados'
        ) as download, patch.object(launcher, '_iniciar_ollama_en_segundo_plano') as start:
            self.assertTrue(launcher.asegurar_ollama_activo(url_base='http://localhost:11435'))
            download.assert_not_called()
            start.assert_not_called()

    def test_owned_ollama_does_not_inherit_an_unbounded_prompt_archive(self):
        from services import ollama_launcher as launcher
        with patch.object(launcher, 'detectar_gpus', return_value=[]), patch.object(
            launcher.subprocess, 'Popen'
        ) as start:
            launcher._iniciar_ollama_en_segundo_plano('ollama', 'http://127.0.0.1:11435')
        environment = start.call_args.kwargs['env']
        self.assertEqual(environment['LLAMA_ARG_CACHE_RAM'], '0')
        self.assertEqual(environment['OLLAMA_MAX_LOADED_MODELS'], '1')
        self.assertEqual(environment['OLLAMA_HOST'], 'http://127.0.0.1:11435')

    def test_a_completed_file_step_requires_that_specific_file(self):
        from services.tools import bucle, cache_proyecto as cache
        from services.tools.plan import Plan
        from utils.workspace import crear_archivo_ws
        with tempfile.TemporaryDirectory() as td, patch('utils.workspace.ruta_base', return_value=td):
            sid = cache.nueva_sesion()
            with usar(RunContext.crear(sid, td, {})):
                crear_archivo_ws('first.py', 'print(1)')
                plan = Plan.from_dict({'items': [{'texto': 'Crear missing.py', 'hecho': False}]})
                turns = iter(['[TOOL: plan_marcar | texto: missing.py]', 'Prueba detenida.'])
                with patch.object(bucle, '_puerta_de_calidad', return_value=[]):
                    bucle.ejecutar_tarea([], lambda _: next(turns), objetivo='continúa', plan=plan, es_codigo=True, max_pasos=2)
                self.assertFalse(plan.items[0]['hecho'])

    def test_unavailable_remote_ollama_does_not_start_a_local_server(self):
        from services import ollama_launcher as launcher
        with patch.object(launcher.requests, 'get', side_effect=launcher.requests.ConnectionError()), patch.object(
            launcher, '_iniciar_ollama_en_segundo_plano'
        ) as start:
            self.assertFalse(launcher.asegurar_ollama_activo(url_base='http://host.invalid:11434'))
            start.assert_not_called()
