"""Confirmación en el punto de ejecución y con los parámetros resueltos."""
from contextlib import contextmanager
from contextvars import ContextVar

from services.run_context import comprobar


_sin_politica = object()
_callback = ContextVar("zeraime_confirmacion", default=_sin_politica)


@contextmanager
def confirmaciones(callback):
    token = _callback.set(callback)
    try:
        yield
    finally:
        _callback.reset(token)


def politica_activa():
    return _callback.get() is not _sin_politica


def autorizar(accion, detalles, *, obligatoria=False):
    comprobar()
    callback = _callback.get()
    if callback is _sin_politica:
        return not obligatoria
    aprobado = bool(callback and callback(accion, dict(detalles)))
    comprobar()
    return aprobado
