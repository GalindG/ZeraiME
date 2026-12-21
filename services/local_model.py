"""Ciclo de vida local: un modelo residente y streams cancelables sin tokens."""
import asyncio
import queue
import threading

import requests

from services.generation import ResultadoGeneracion

_active = {}
_lock = threading.Lock()


def preparar_herramienta_pesada():
    """Liberar nuestro modelo de texto antes de abrir un navegador con poca RAM."""
    import psutil
    from model.runtime_settings import obtener_ajustes
    from services.ai_agent import _generacion_lock
    from services.run_context import comprobar
    settings = obtener_ajustes()
    url = settings['ollama_url']
    if psutil.virtual_memory().available >= 768 * 2 ** 20 or url not in _active:
        return False
    comprobar()
    if not _generacion_lock.acquire(timeout=0.05):
        return False
    try:
        with _lock:
            model = _active.get(url)
            if not model:
                return False
            comprobar()
            response = requests.post(url + '/api/generate', json={'model': model, 'keep_alive': 0}, timeout=3)
            response.raise_for_status()
            _active.pop(url, None)
            return True
    except requests.RequestException:
        return False
    finally:
        _generacion_lock.release()


class ClienteLocal:
    def __init__(self, backend, factory, kwargs, other_model):
        self.backend, self.factory, self.kwargs = backend, factory, dict(kwargs)
        self.other_model = other_model

    def __getattr__(self, name):
        return getattr(self.backend, name)

    def con_formato(self, schema):
        kwargs = {**self.kwargs, 'format': schema}
        if str(kwargs.get('model', '')).lower().startswith(('qwen3', 'gemma4')):
            kwargs['reasoning'] = False
        return type(self)(self.factory(**kwargs), self.factory, kwargs, self.other_model)

    def para_entrega(self):
        """Reserva la salida para el archivo, sin mutar el cliente compartido con el chat."""
        if "qwen3.5" not in self.kwargs["model"].lower():
            return self
        kwargs = {**self.kwargs, "reasoning": False}
        return type(self)(self.factory(**kwargs), self.factory, kwargs, self.other_model)

    def opciones_peticion(self):
        # ChatOllama no expone todas las opciones de Ollama como campos.
        # Pasarlas explícitamente evita que Pydantic ignore num_batch.
        from ollama import Options
        return {key: value for key, value in self.kwargs.items()
                if key in Options.model_fields and value is not None}

    def _activate(self):
        url, model = self.kwargs['base_url'], self.kwargs['model']
        with _lock:
            if _active.get(url) == model or model == self.other_model:
                _active[url] = model
                return
            response = requests.post(url + '/api/generate',
                json={'model': self.other_model, 'keep_alive': 0}, timeout=3)
            # Un modelo no instalado tampoco puede ocupar memoria.
            if response.status_code not in (200, 404):
                response.raise_for_status()
            _active[url] = model

    def invoke(self, messages):
        self._activate()
        options = self.opciones_peticion()
        return self.backend.invoke(messages, **({'options': options} if options else {}))

    def stream(self, messages):
        self._activate()
        events = queue.Queue()
        ready = threading.Event()
        control = {}

        async def read():
            # Clientes HTTP de vida acotada; no reutilizar pools entre event loops.
            backend = self.factory(**self.kwargs)
            options = self.opciones_peticion()
            generator = backend.astream(messages, **({'options': options} if options else {}))
            try:
                async for chunk in generator:
                    events.put(('chunk', chunk))
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                events.put(('error', exc))
            finally:
                await generator.aclose()
                client = getattr(getattr(backend, '_async_client', None), '_client', None)
                if client is not None:
                    await client.aclose()
                events.put(('done', None))

        def worker():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            task = loop.create_task(read())
            control.update(loop=loop, task=task)
            ready.set()
            try:
                loop.run_until_complete(task)
            except BaseException as exc:
                if not isinstance(exc, asyncio.CancelledError):
                    events.put(('error', exc))
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                finally:
                    events.put(('done', None))
                    loop.close()
        thread = threading.Thread(target=worker, daemon=True, name='zeraime-local-stream')
        thread.start()
        try:
            while True:
                try:
                    kind, value = events.get(timeout=0.05)
                except queue.Empty:
                    # Permite al consumidor observar cancelación y watchdog sin bytes.
                    yield ResultadoGeneracion('')
                    continue
                if kind == 'done':
                    break
                if kind == 'error':
                    raise value
                yield value
        finally:
            if ready.wait(0.2):
                loop, task = control['loop'], control['task']
                if not loop.is_closed() and not task.done():
                    loop.call_soon_threadsafe(task.cancel)
            thread.join(timeout=1)
