"""Pruebas de widgets reales con proveedores/voz aislados (sin inferencia ni audio)."""
import tempfile
import threading
import time
from unittest import TestCase, SkipTest
from unittest.mock import patch


class ChatUITests(TestCase):
    def setUp(self):
        import customtkinter as ctk
        from view.tabs import chat_tab
        from model.config_manager import DEFAULT_CONFIG
        self.mod = chat_tab
        try:
            self.root = ctk.CTk()
            self.root.withdraw()
        except Exception as exc:
            raise SkipTest(f'Tk no disponible: {exc}')
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        for target in ('SystemMonitor', 'ClipboardWatcher'):
            p = patch.object(chat_tab, target)
            p.start(); self.addCleanup(p.stop)
        for target in ('_precalentar_ubicacion', '_hilo_preparar_voz'):
            p = patch.object(chat_tab.ChatTab, target, return_value=None)
            p.start(); self.addCleanup(p.stop)
        p = patch('utils.workspace.ruta_base', return_value=self.temp.name)
        p.start(); self.addCleanup(p.stop)
        config = dict(DEFAULT_CONFIG, ruta_archivos=self.temp.name)
        self.chat = chat_tab.ChatTab(self.root, config)
        self.chat.voz_activada = False
        self.chat.pack(fill='both', expand=True)
        self.callback_errors = []
        self.root.report_callback_exception = lambda *error: self.callback_errors.append(error)

    def tearDown(self):
        self.chat._cancelar_actual()
        for job in self.root.tk.call('after', 'info'):
            self.root.tk.call('after', 'cancel', job)
        self.root.destroy()

    def pump(self, condition, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.root.update()
            if condition():
                self.assertFalse(self.callback_errors)
                return
            time.sleep(0.01)
        self.fail('La interfaz no completó el estado esperado')

    def send(self, text):
        self.chat.entry_mensaje.insert(0, text)
        self.chat._enviar_mensaje()

    def test_stream_final_response_is_saved_and_can_be_reloaded(self):
        from services.tools import cache_proyecto as cache
        def fake(message, **kwargs):
            kwargs['on_token']('Respuesta parcial')
            return 'Respuesta completa.'
        with patch.object(self.mod, 'invocar_ia', side_effect=fake):
            self.send('hola')
            self.pump(lambda: self.chat.btn_enviar.cget('state') == 'normal')
        sid = cache.sesion_activa_id()
        messages = cache.cargar_mensajes_sesion(sid)
        self.assertTrue(any(m['rol'] == 'usuario' and 'hola' in m['texto'] for m in messages))
        self.assertEqual(messages[-1]['texto'], 'Respuesta completa.')
        session = cache.retomar_sesion(sid)
        self.chat._cargar_sesion_en_chat(session)
        self.assertTrue(any('Respuesta completa.' in text for text in self.chat.transcript_lines))

    def test_stop_then_send_ignores_late_worker(self):
        started = threading.Event()
        def fake(message, **kwargs):
            if 'first' in message:
                started.set()
                while not kwargs['debe_detenerse']():
                    time.sleep(0.005)
                time.sleep(0.04)
                kwargs['on_token']('stale result')
                return 'stale result'
            return 'current result'
        with patch.object(self.mod, 'invocar_ia', side_effect=fake):
            self.send('first')
            self.pump(started.is_set)
            old = self.chat._run_actual
            self.chat._detener_generacion()
            self.send('second')
            self.pump(lambda: self.chat.btn_enviar.cget('state') == 'normal')
            self.assertTrue(old.cancel_event.is_set())
            self.assertNotIn('stale result', '\n'.join(self.chat.transcript_lines))
            self.assertIn('current result', '\n'.join(self.chat.transcript_lines))

    def test_provider_settings_open_without_network(self):
        window = self.chat._abrir_config_api()
        window.withdraw()
        self.root.update()
        self.assertEqual(window.title(), 'Proveedores de IA')
        self.assertTrue(window.winfo_exists())
        window.destroy()

    def test_legacy_worker_callbacks_use_the_queue_and_ignore_a_replaced_run(self):
        from services.run_context import RunContext, usar
        old = RunContext.crear('old', self.temp.name, {})
        current = RunContext.crear('current', self.temp.name, {})
        values, errors = [], []
        def schedule(run, value):
            try:
                with usar(run):
                    self.chat.after(0, values.append, value)
            except Exception as exc:
                errors.append(exc)
        self.chat._stream_sesion = old.run_id
        first = threading.Thread(target=schedule, args=(old, 'stale'))
        first.start(); first.join(timeout=0.5)
        self.assertFalse(first.is_alive(), 'El worker intentó entrar en Tk en vez de encolar')
        self.assertEqual(values, [])
        self.chat._stream_sesion = current.run_id
        second = threading.Thread(target=schedule, args=(current, 'current'))
        second.start(); second.join(timeout=0.5)
        self.assertFalse(second.is_alive())
        self.pump(lambda: bool(values))
        self.assertEqual(values, ['current'])
        self.assertEqual(errors, [])

    def test_delayed_worker_callback_is_checked_again_when_the_timer_fires(self):
        from services.run_context import RunContext, usar
        old = RunContext.crear('old-timer', self.temp.name, {})
        values = []
        self.chat._stream_sesion = old.run_id
        def worker():
            with usar(old):
                self.chat.after(60, values.append, 'stale timer')
        thread = threading.Thread(target=worker)
        thread.start(); thread.join(timeout=0.5)
        self.assertFalse(thread.is_alive())
        self.chat._cola_ui_trabajo.drenar(old.run_id)
        self.chat._stream_sesion = 'replacement'
        deadline = time.monotonic() + 0.12
        self.pump(lambda: time.monotonic() >= deadline)
        self.assertEqual(values, [])
