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
    started: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event, compare=False)
    pregunta_cb: object = field(default=None, compare=False)
    _api_lock: object = field(default_factory=threading.Lock, compare=False, repr=False)
    _api_usadas: list = field(default_factory=list, compare=False, repr=False)

    def reservar_api(self):
        """Una reserva por POST, incluidos reintentos y continuaciones."""
        cfg = self.config
        modo = cfg.get("modo_motor")
        if modo == "Local":
            return False
        if modo not in ("Híbrido", "API"):
            return True
        ajustes = cfg.get("agente") or {}
        limite = (ajustes.get("consultas_api", 3) if modo == "Híbrido"
                  else ajustes.get("limite_api", 200))
        with self._api_lock:
            if len(self._api_usadas) >= int(limite):
                return False
            self._api_usadas.append(time.monotonic())
        return True

    @classmethod
    def crear(cls, session_id, workspace, config, pregunta_cb=None):
        snapshot = dict(config)
        if '_proveedores' not in snapshot:
            from model.provider_config import obtener_config_api
            snapshot['_proveedores'] = {role: obtener_config_api(role) for role in ('chat', 'codigo', 'vision')}
        return cls(str(session_id), str(Path(workspace).resolve()),
                   json.dumps(snapshot, ensure_ascii=False), pregunta_cb=pregunta_cb)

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


def comunicar(proc, timeout, matar, *, debe_detenerse=None):
    """Drena pipes y observa cancelación durante la espera, sin perder salida."""
    end = time.monotonic() + timeout
    while True:
        if cancelado() or (debe_detenerse and debe_detenerse()):
            matar(proc)
            raise OperacionCancelada('Proceso cancelado')
        left = end - time.monotonic()
        if left <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        try:
            return proc.communicate(timeout=min(0.1, left))
        except subprocess.TimeoutExpired:
            continue


def con_ejecucion(function):
    import functools
    @functools.wraps(function)
    def wrapped(*args, ejecucion=None, **kwargs):
        from model.config_manager import cargar_configuracion
        from services.tools import cache_proyecto
        from utils.workspace import ruta_base
        from services import session_checkpoint as checkpoint
        own = ejecucion is None and actual() is None
        run = ejecucion or actual()
        if run is None:
            cfg = cargar_configuracion()
            sid = cache_proyecto.sesion_activa_id() or cache_proyecto.nueva_sesion()
            run = RunContext.crear(sid, ruta_base(), cfg)
        external_stop = kwargs.get('debe_detenerse')
        kwargs['debe_detenerse'] = lambda: run.cancel_event.is_set() or bool(external_stop and external_stop())
        with usar(run):
            if kwargs['debe_detenerse']():
                return ''
            objective = str(args[0] if args else kwargs.get('mensaje_usuario', ''))
            if own:
                cache_proyecto.agregar_mensaje_sesion(run.session_id, 'usuario', objective, 'usuario', 'tecnico' if kwargs.get('modo_codigo') else 'chat')
            modo = run.config.get('_interaccion')
            checkpoint.actualizar(estado='generando', objetivo=objective,
                **({'modo': modo} if modo else {}),
                backend={role: {'perfil': value.get('perfil'), 'modelo': value.get('modelo_codigo' if role == 'codigo' else 'modelo_chat')}
                         for role, value in run.config.get('_proveedores', {}).items()})
            callback = kwargs.get('on_token')
            if callback:
                last_save = [0.0]
                def token(snapshot):
                    if not run.cancel_event.is_set() and time.monotonic() - last_save[0] >= 1:
                        checkpoint.actualizar(respuesta_parcial=snapshot)
                        last_save[0] = time.monotonic()
                    callback(snapshot)
                kwargs['on_token'] = token
            try:
                response = function(*args, **kwargs)
                data = checkpoint.cargar()
                state = 'interrumpido' if kwargs['debe_detenerse']() else data.get('estado')
                if state in ('generando', 'ejecutando herramienta', None):
                    state = 'terminado'
                checkpoint.actualizar(estado=state, **({"respuesta_parcial": str(response)} if response else {}))
                if own and response:
                    cache_proyecto.agregar_mensaje_sesion(run.session_id, "ia", str(response), "ia", "tecnico" if kwargs.get("modo_codigo") else "chat")
                return response
            except Exception as exc:
                checkpoint.actualizar(estado='interrumpido' if kwargs['debe_detenerse']() else 'error', error=type(exc).__name__)
                raise
    return wrapped
