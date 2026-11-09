"""Ciclo de vida local: un modelo residente y streams cancelables sin tokens."""
import asyncio
import queue
import threading

import requests

from services.generation import ResultadoGeneracion

_active = {}
_lock = threading.Lock()


class ClienteLocal:
    def __init__(self, backend, factory, kwargs, other_model):
        self.backend, self.factory, self.kwargs = backend, factory, dict(kwargs)
        self.other_model = other_model

    def __getattr__(self, name):
        return getattr(self.backend, name)

    def _activate(self):
        url, model = self.kwargs['base_url'], self.kwargs['model']
        with _lock:
            if _active.get(url) == model:
                return
            response = requests.post(url + '/api/generate',
                json={'model': self.other_model, 'keep_alive': 0}, timeout=3)
            # Un modelo no instalado tampoco puede ocupar memoria.
            if response.status_code not in (200, 404):
                response.raise_for_status()
            _active[url] = model

    def invoke(self, messages):
        self._activate()
        return self.backend.invoke(messages)

    def stream(self, messages):
        self._activate()
        events = queue.Queue()
        ready = threading.Event()
        control = {}

        async def read():
            # Clientes HTTP de vida acotada; no reutilizar pools entre event loops.
            backend = self.factory(**self.kwargs)
            generator = backend.astream(messages)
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
