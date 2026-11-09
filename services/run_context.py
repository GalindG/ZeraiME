"""Identidad y cancelación de una ejecución, compartidas por sus herramientas."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import json
from pathlib import Path
import subprocess
import threading
import time
import uuid

_current = ContextVar('zeraime_run', default=None)


@dataclass(frozen=True)
class RunContext:
    session_id: str
    workspace: str
    config_json: str = '{}'
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    cancel_event: threading.Event = field(default_factory=threading.Event, compare=False)

    @classmethod
    def crear(cls, session_id, workspace, config):
        return cls(str(session_id), str(Path(workspace).resolve()), json.dumps(config, ensure_ascii=False))

    @property
    def config(self):
        return json.loads(self.config_json)

    def cancel(self):
        self.cancel_event.set()


def actual():
    return _current.get()


@contextmanager
def usar(context):
    token = _current.set(context)
    try:
        yield context
    finally:
        _current.reset(token)


def cancelado():
    context = actual()
    return bool(context and context.cancel_event.is_set())


class OperacionCancelada(Exception):
    pass


def comprobar():
    if cancelado():
        raise OperacionCancelada('Ejecución cancelada')


def comunicar(proc, timeout, matar):
    """Drena pipes y observa cancelación durante la espera, sin perder salida."""
    end = time.monotonic() + timeout
    while True:
        if cancelado():
            matar(proc)
            raise OperacionCancelada('Proceso cancelado')
        left = end - time.monotonic()
        if left <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        try:
            return proc.communicate(timeout=min(0.1, left))
        except subprocess.TimeoutExpired:
            continue
