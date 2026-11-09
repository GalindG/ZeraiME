"""Cola de callbacks: solo el hilo de Tk drena eventos de la ejecución vigente."""
import queue


class ColaUI:
    def __init__(self):
        self.events = queue.Queue()

    def enviar(self, run_id, callback, *args):
        self.events.put((run_id, callback, args))

    def drenar(self, vigente, limite=100):
        for _ in range(limite):
            try:
                run_id, callback, args = self.events.get_nowait()
            except queue.Empty:
                break
            if run_id is None or run_id == vigente:
                callback(*args)


def trabajo_ui(function):
    import functools
    from services.run_context import actual, usar
    @functools.wraps(function)
    def wrapped(self, *args, ejecucion=None, **kwargs):
        run = ejecucion or actual()
        if run is None:
            self._encolar_ui(None, self._iniciar_trabajo, function, args, kwargs)
            return
        if run.cancel_event.is_set() or run.run_id != self._stream_sesion:
            return
        with usar(run):
            return function(self, *args, **kwargs)
    return wrapped
