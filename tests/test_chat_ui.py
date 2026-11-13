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
        # Los mocks guardan callbacks ligados a widgets. Liberarlos antes de
        # recoger ciclos evita destruir Font de un intérprete anterior desde
        # el trabajador de la siguiente prueba (update no ejecuta mainloop).
        self.doCleanups()
        self.chat = self.root = None
        import gc
        gc.collect()

    def pump(self, condition, timeout=5):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.root.update()
            if condition():
                self.assertFalse(self.callback_errors)
                return
            time.sleep(0.01)
        import sys
        import traceback
        frames = sys._current_frames()
        workers = '\n'.join(thread.name + ': ' + ''.join(traceback.format_stack(frames[thread.ident], limit=4))
            for thread in threading.enumerate() if thread.ident in frames and thread is not threading.main_thread())
        self.fail('La interfaz no completó el estado esperado; '
            f'cola={self.chat._cola_ui_trabajo.events.qsize()}, '
            f'generando={self.chat._stream_generando}, errores={self.callback_errors}\n{workers}')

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

    def test_overflow_can_copy_visible_conversation_during_generation(self):
        from tkinter import Menu
        self.chat.transcript_lines[:] = ["Tú: Primera pregunta"]
        self.chat._stream_generando = True
        self.chat._bloquear_ui()
        self.chat._stream_texto = "Texto parcial"
        with patch.object(Menu, "tk_popup", autospec=True) as popup, patch.object(
                self.chat, "_copiar_texto") as copiar:
            self.chat.btn_overflow.invoke()
            menu = popup.call_args.args[0]
            self.assertEqual(menu.entrycget(0, "state"), "disabled")
            self.assertEqual(menu.entrycget(2, "state"), "disabled")
            menu.invoke(1)
        texto = copiar.call_args.args[0]
        self.assertIn("Primera pregunta", texto)
        self.assertIn("(en curso): Texto parcial", texto)

    def test_authorize_all_applies_to_later_turns_until_leaving_the_session(self):
        from services.run_context import usar
        from services.tools import cache_proyecto

        self.root.deiconify()
        decisiones = []

        def pedir(run, nombre):
            def worker():
                with usar(run):
                    decisiones.append(self.chat._pedir_permiso_tool(nombre, {"comando": "echo prueba"}))
            hilo = threading.Thread(target=worker, daemon=True)
            hilo.start()
            return hilo

        def elegir(texto):
            self.pump(lambda: bool(self.chat._dialogos_tools))
            ventana = self.chat._dialogos_tools[-1]
            for fila in ventana.winfo_children():
                for boton in fila.winfo_children():
                    if isinstance(boton, self.mod.ctk.CTkButton) and texto == boton.cget("text"):
                        boton.invoke()
                        return
            self.fail(f"No aparece el botón {texto}")

        primera = self.chat._crear_ejecucion()
        pedir(primera, "ejecutar")
        elegir("✓ Autorizar")
        self.pump(lambda: len(decisiones) == 1)
        pedir(primera, "instalar")
        elegir("Autorizar todo")
        self.pump(lambda: len(decisiones) == 2)

        siguiente = self.chat._crear_ejecucion()
        self.assertEqual(primera.session_id, siguiente.session_id)
        pedir(siguiente, "eliminar")
        self.pump(lambda: len(decisiones) == 3)
        self.assertEqual(decisiones, [True, True, True])
        self.assertFalse(self.chat._dialogos_tools)

        self.chat._elegir_sesion("＋ Nueva sesión")
        distinta = self.chat._crear_ejecucion()
        self.assertNotEqual(primera.session_id, distinta.session_id)
        pedir(distinta, "ejecutar")
        elegir("✕ Denegar")
        self.pump(lambda: len(decisiones) == 4)

        self.chat._mapa_sesiones["Primera"] = {"id": primera.session_id}
        self.assertTrue(cache_proyecto.cargar_sesion_por_id(primera.session_id))
        self.chat._elegir_sesion("Primera")
        recuperada = self.chat._crear_ejecucion()
        self.assertEqual(primera.session_id, recuperada.session_id)
        pedir(recuperada, "ejecutar")
        elegir("✕ Denegar")
        self.pump(lambda: len(decisiones) == 5)
        self.assertEqual(decisiones, [True, True, True, False, False])

    def test_restoring_a_legacy_constructor_checkpoint_sets_the_send_mode(self):
        self.chat._cargar_sesion_en_chat({
            "mensajes": [{"rol": "usuario", "texto": "Crea el juego", "canal": "tecnico"},
                         {"rol": "ia", "texto": "Trabajo pendiente", "canal": "tecnico"}],
            "checkpoint": {"estado": "pendiente", "paso": 3, "objetivo_proyecto": "Crea el juego",
                           "respuesta_parcial": "Trabajo pendiente"},
        })
        with patch.object(self.chat, "enviar_turno", return_value=False) as enviar:
            self.send("Continúa con este proyecto porfa")
        self.assertEqual(enviar.call_args.args[2], "constructor")
        self.assertEqual(sum("Trabajo pendiente" in linea for linea in self.chat.transcript_lines), 1)

    def test_quick_panel_sends_and_copies_each_block_while_chat_is_hidden(self):
        from view.cuadro_rapido import CuadroRapido
        from model.markdown_blocks import bloques_markdown

        self.root.config = self.chat.config
        with patch("view.cuadro_rapido.AtajoGlobal"):
            cuadro = CuadroRapido(self.root, self.chat, 250, 100)
        self.chat.caja_rapida_externa = cuadro
        self.chat.pack_forget()
        cuadro.mostrar()
        cuadro.modo.set("Código")
        cuadro._actualizar_modo()
        cuadro.api.set(True)
        fence = chr(96) * 3
        respuesta = f"Dos ejemplos\n{fence}c++\n  int n = 2;\n{fence}\n~~~python\n  n = 2\n\n~~~\n"
        recibido = []

        def fake(message, **kwargs):
            recibido.append((message, kwargs["ejecucion"].config))
            kwargs["on_token"](respuesta)
            return respuesta

        with patch.object(self.mod, "invocar_ia", side_effect=fake):
            cuadro.enviar("Escribe dos ejemplos")
            cuadro.api.set(False)
            self.pump(lambda: cuadro.respuesta == respuesta)
        self.assertEqual(recibido[0][1]["_interaccion"], "simple")
        self.assertTrue(recibido[0][1]["modo_api_codigo"])
        self.assertFalse(self.chat.winfo_ismapped())
        bloques = [b for b in bloques_markdown(cuadro.respuesta) if b.lenguaje is not None]
        self.assertEqual([(b.lenguaje, b.texto) for b in bloques],
                         [("c++", "  int n = 2;\n"), ("python", "  n = 2\n\n")])
        tarjeta = cuadro.lectura.winfo_children()[-1]
        copiar = tarjeta.winfo_children()[0].winfo_children()[-1]
        copiar.invoke()
        self.assertEqual(cuadro.ventana.clipboard_get(), "  n = 2\n\n")
        cuadro.cerrar()

    def test_quick_panel_runs_research_in_place_with_the_full_answer(self):
        from view.cuadro_rapido import CuadroRapido
        from services.tools import cache_proyecto
        self.root.config = self.chat.config
        with patch("view.cuadro_rapido.AtajoGlobal"):
            cuadro = CuadroRapido(self.root, self.chat, 250, 100)
        self.chat.caja_rapida_externa = cuadro
        self.chat.pack_forget()
        informe = {"ok": True, "datos": {"resumen": "Resumen", "analisis": "Detalle de la página",
                                        "contexto_general": "Contexto del modelo"},
                   "fuentes": [{"id": 1, "titulo": "Manual", "url": "https://example.com/manual"}],
                   "respuesta_voz": "Resumen de voz"}
        with patch.object(self.mod, "generar_investigacion_profunda", return_value=informe) as generar:
            cuadro.investigar()
            self.assertTrue(cuadro._investigacion_pendiente)
            cuadro.enviar("SQLite WAL")
            self.pump(lambda: "Fuentes consultadas" in cuadro.respuesta)
        self.assertTrue(generar.call_args.kwargs["api"])
        self.assertFalse(self.chat.winfo_ismapped())
        self.assertIn("Detalle de la página", cuadro.respuesta)
        self.assertIn("https://example.com/manual", cuadro.respuesta)
        mensajes = cache_proyecto.cargar_mensajes_sesion(cache_proyecto.sesion_activa_id())
        self.assertEqual(mensajes[-1]["texto"], cuadro.respuesta)
        cuadro.cerrar()

    def test_avatar_input_keeps_draft_when_the_theme_changes_or_constructor_opens(self):
        import sys
        from types import SimpleNamespace
        from customtkinter import CTkToplevel
        from view.cuadro_rapido import CuadroRapido
        from view.entrada_avatar import EntradaAvatar
        from view.temas import TEMAS, aplicar_chat

        if sys.platform != "win32":
            raise SkipTest("La transparencia del avatar usa Windows.")
        self.root.config = self.chat.config
        self.root.esc = int
        self.root._ancho_pantalla = self.root.winfo_screenwidth()
        self.root._alto_pantalla = self.root.winfo_screenheight()
        avatar = SimpleNamespace(ventana=CTkToplevel(self.root), _sprite=None)
        avatar.ventana.geometry("220x220+30+30")
        with patch("view.cuadro_rapido.AtajoGlobal"):
            cuadro = CuadroRapido(self.root, self.chat, 250, 100)
        campo = cuadro.entrada_avatar = EntradaAvatar(self.root, avatar, cuadro)
        try:
            campo.mostrar()
            borrador = "Primera línea\n" + "Otra línea\n" * 8
            campo.entrada.insert("1.0", borrador)
            self.pump(lambda: campo.entrada.cget("height") == 123)
            aplicar_chat(self.root, TEMAS["Aero azul"])
            self.assertEqual(campo.entrada.cget("fg_color"), TEMAS["Aero azul"].fondo)
            self.assertEqual(cuadro.submodo.cget("text_color"), TEMAS["Aero azul"].texto)
            campo._escape(None)
            self.assertFalse(campo.visible)
            self.assertEqual(campo._texto(), borrador)
            campo._alternar_modo()
            campo._abrir_codigo("Constructor")
            self.assertEqual(cuadro.modo_elegido(), "constructor")
            self.assertEqual(cuadro.entrada.get("1.0", "end-1c"), borrador)
            self.assertFalse(self.callback_errors)
        finally:
            cuadro.cerrar()

    def test_quick_actions_are_embedded_and_stop_without_capture_permission(self):
        from view.cuadro_rapido import CuadroRapido
        self.root.config = self.chat.config
        self.root._despachar_ui = lambda fn, *args: self.chat._encolar_ui(None, fn, *args)
        with patch("view.cuadro_rapido.AtajoGlobal"):
            cuadro = CuadroRapido(self.root, self.chat, 250, 100)
        self.chat.caja_rapida_externa = cuadro
        cuadro.abrir_acciones("CMD literal")
        self.assertIs(cuadro.acciones.ventana.winfo_toplevel(), cuadro.ventana)
        cuadro.mirar_pantalla()
        self.assertIsNone(cuadro.acciones)
        self.assertIs(cuadro.pantalla.ventana.winfo_toplevel(), cuadro.ventana)

        def denegar(_, __, ev, holder, **___):
            holder["ok"] = False
            ev.set()

        with patch.object(self.chat, "_confirmar_permiso_tool", side_effect=denegar), \
                patch("view.pantalla_panel.observar_pantalla") as observar:
            cuadro.pantalla.iniciar(False)
            self.pump(lambda: cuadro.pantalla.run is None)
            observar.assert_not_called()
        cuadro.cerrar()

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
