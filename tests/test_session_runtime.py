from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from services.run_context import RunContext, usar, OperacionCancelada
from services import session_checkpoint as checkpoint
from services.tools import cache_proyecto as cache


class SessionRuntimeTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = self.temp.name
        self.patch = patch('utils.workspace.ruta_base', return_value=self.root)
        self.patch.start(); self.addCleanup(self.patch.stop)

    def test_config_is_a_snapshot_including_nested_values(self):
        cfg = {'agente': {'codigo_ctx': 8192}}
        run = RunContext.crear('s', self.root, cfg)
        cfg['agente']['codigo_ctx'] = 65536
        copy = run.config
        copy['agente']['codigo_ctx'] = 4096
        self.assertEqual(run.config['agente']['codigo_ctx'], 8192)

    def test_original_project_goal_survives_new_turns_and_session_reload(self):
        sid = cache.nueva_sesion()
        original = 'Crea la API con POST /api/items y persistencia SQLite.'
        cache.agregar_mensaje_sesion(sid, 'usuario', original, 'usuario', 'tecnico')
        first = RunContext.crear(sid, self.root, {})
        with usar(first):
            self.assertEqual(checkpoint.objetivo_proyecto('Corrige el GET'), original)
        second = RunContext.crear(sid, self.root, {})
        with usar(second):
            checkpoint.actualizar(objetivo='Añade filtros')
            self.assertEqual(checkpoint.objetivo_proyecto('Añade filtros'), original)

    def test_cancelled_generation_cannot_write(self):
        from utils.workspace import crear_archivo_ws
        run = RunContext.crear('s', self.root, {})
        run.cancel()
        with usar(run), self.assertRaises(OperacionCancelada):
            crear_archivo_ws('late.txt', 'data')
        self.assertFalse((Path(self.root) / 'late.txt').exists())

    def test_concurrent_message_updates_are_not_lost(self):
        sid = cache.nueva_sesion()
        def add(number):
            return cache.agregar_mensaje_sesion(sid, 'usuario', str(number))
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertTrue(all(pool.map(add, range(60))))
        messages = cache.cargar_mensajes_sesion(sid)
        self.assertEqual(len(messages), 60)
        self.assertEqual(len({m['texto'] for m in messages}), 60)

    def test_old_checkpoint_cannot_replace_new_generation(self):
        old = replace(RunContext.crear('s', self.root, {}), started=100)
        new = replace(RunContext.crear('s', self.root, {}), started=200)
        with usar(old): checkpoint.actualizar(estado='generando', respuesta_parcial='old')
        with usar(new): checkpoint.actualizar(estado='generando', respuesta_parcial='new')
        with usar(old): self.assertFalse(checkpoint.actualizar(respuesta_parcial='late'))
        self.assertEqual(checkpoint.cargar(self.root, 's')['respuesta_parcial'], 'new')

    def test_worker_stays_attached_to_original_session(self):
        first = cache.nueva_sesion('first')
        run = RunContext.crear(first, self.root, {})
        second = cache.nueva_sesion('second')
        with usar(run):
            cache.guardar_sesion({'objetivo': 'first updated', 'resumen': 'worker A'})
            self.assertEqual(cache.sesion_activa_id(), first)
        self.assertEqual(cache.sesion_activa_id(), second)
        self.assertEqual(cache.cargar_sesion()['objetivo'], 'second')
        self.assertEqual(cache.cargar_sesion_por_id(first)['resumen'], 'worker A')

    def test_uncertain_write_survives_restart_without_replay(self):
        from services.tools.registro import Tool
        sid = cache.nueva_sesion('work')
        old = RunContext.crear(sid, self.root, {})
        params = {'comando': 'python mutate.py'}
        with usar(old): checkpoint.antes_tool('ejecutar', params)
        recovered = cache.retomar_sesion(sid)
        self.assertEqual(recovered['checkpoint']['pendiente']['tool'], 'ejecutar')
        new = RunContext.crear(sid, self.root, {})
        handler = Mock(return_value='OK')
        with usar(new):
            checkpoint.actualizar(estado='generando')
            result = Tool('ejecutar', '', handler, {'comando': {'tipo': 'string'}}).ejecutar(params)
        self.assertFalse(result.ok)
        self.assertIn('no se repite', str(result))
        handler.assert_not_called()

    def test_confirmed_tool_has_no_pending_operation(self):
        from services.tools.registro import Tool
        sid = cache.nueva_sesion('work')
        run = RunContext.crear(sid, self.root, {})
        with usar(run):
            result = Tool('leer', '', lambda _: 'contents').ejecutar({})
        saved = checkpoint.cargar(self.root, sid)
        self.assertTrue(result.ok)
        self.assertIsNone(saved['pendiente'])
        self.assertTrue(saved['ultima_operacion']['ok'])

    def test_session_id_cannot_escape_storage(self):
        with self.assertRaises(ValueError):
            cache._ruta_mensajes('../outside')

    def test_ui_drops_callbacks_from_old_runs(self):
        from services.ui_dispatch import ColaUI
        ui, callback = ColaUI(), Mock()
        ui.enviar('old', callback, 'stale')
        ui.enviar('new', callback, 'current')
        ui.drenar('new')
        callback.assert_called_once_with('current')

    def test_ui_persists_to_captured_session_instead_of_current_selector(self):
        from view.tabs.chat_tab import ChatTab
        sid = cache.nueva_sesion('first')
        run = RunContext.crear(sid, self.root, {})
        cache.nueva_sesion('second')
        owner = SimpleNamespace(_cargando_sesion=False, _run_actual=run,
            _canal_sesion='tecnico', _historial_sesion=[], _mostrar_toast=Mock())
        ChatTab._persistir_mensaje(owner, 'ia', 'saved answer', 'ia')
        self.assertEqual(cache.cargar_mensajes_sesion(sid)[-1]['texto'], 'saved answer')
        owner._mostrar_toast.assert_not_called()

    def test_interrupted_tool_protocol_is_not_restored_as_a_final_answer(self):
        from services import ai_agent
        ai_agent.restaurar_historial_sesion([
            {'rol': 'usuario', 'texto': 'crea el programa', 'canal': 'tecnico'},
            {'rol': 'ia', 'texto': '[TOOL] contenido parcial', 'tipo': 'interrumpido', 'canal': 'tecnico'}])
        self.assertEqual(len(ai_agent._historial_tecnico), 1)
        ai_agent.reiniciar_memoria()

    def test_permission_wait_cancels_without_90_second_delay(self):
        from view.tabs.chat_tab import ChatTab
        run = RunContext.crear('s', self.root, {})
        owner = SimpleNamespace(_encolar_ui=Mock(), _stream_sesion=run.run_id)
        timer = threading.Timer(0.05, run.cancel)
        timer.start(); started = time.monotonic()
        try:
            with usar(run):
                result = ChatTab._pedir_permiso_tool(owner, 'instalar', {})
            self.assertFalse(result)
            self.assertLess(time.monotonic() - started, 1)
        finally: timer.cancel()

    def test_runtime_uses_captured_workspace_after_profile_change(self):
        import utils.workspace as workspace
        run = RunContext.crear('s', self.root, {'ruta_archivos': self.root})
        # Acceso a la implementación sin el patch de setUp.
        self.patch.stop()
        with usar(run), patch.object(workspace, 'cargar_configuracion', return_value={'ruta_archivos': str(Path.home())}):
            self.assertEqual(workspace.ruta_base(), str(Path(self.root).resolve()))
