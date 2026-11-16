"""Checkpoint por sesión: resultados confirmados y operaciones en vuelo separadas."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import time
import uuid

from services.run_context import actual
from utils.atomic_store import escribir_json

WRITES = {'crear', 'editar', 'agregar', 'mover', 'mkdir', 'eliminar', 'sql_ejecutar', 'ejecutar', 'instalar', 'descargar', 'ui_escritorio', 'finalizar_proceso'}


def _path(workspace, session_id):
    if not re.fullmatch(r'[\w-]{1,80}', str(session_id)):
        raise ValueError('Identificador de sesión inválido')
    return Path(workspace) / 'cache' / 'checkpoints' / (str(session_id) + '.json')


def cargar(workspace=None, session_id=None):
    run = actual()
    if run:
        workspace, session_id = workspace or run.workspace, session_id or run.session_id
    if not workspace or not session_id:
        return {}
    try:
        return json.loads(_path(workspace, session_id).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def actualizar(**fields):
    run = actual()
    if not run:
        return False
    from services.tools.cache_proyecto import _lock
    with _lock:
        data = cargar()
        if data.get('run_started', 0) > run.started:
            return False
        if data.get('run_id') != run.run_id:
            if data.get('pendiente'):
                data.setdefault('por_revisar', []).append(data['pendiente'])
            data['pendiente'] = None
        data.update(version=2, run_id=run.run_id, run_started=run.started,
                    sesion=run.session_id, workspace=run.workspace, actualizado=time.time())
        data.update(fields)
        escribir_json(_path(run.workspace, run.session_id), data, backup=True)
        try:
            from services.sessions import hooks
            hooks.checkpoint(run.session_id, data)
        except Exception:
            pass
        return True


def es_vigente():
    run = actual()
    return not run or cargar().get('run_started', 0) <= run.started


def objetivo_proyecto(actual_request):
    """Conservar el contrato inicial entre correcciones, reinicios y recortes."""
    run = actual()
    if not run:
        return actual_request
    from services.tools import cache_proyecto as cache
    data = cargar()
    original = data.get('objetivo_proyecto')
    if not original:
        # Migrar sesiones anteriores desde su primera petición técnica guardada.
        technical = [message.get('texto') for message in cache.cargar_mensajes_sesion(run.session_id)
                     if message.get('rol') == 'usuario' and message.get('canal') == 'tecnico' and message.get('texto')]
        original = technical[0] if technical else (cache.cargar_sesion() or {}).get('objetivo') or actual_request
        actualizar(objetivo_proyecto=original)
    return original


def _firma(tool, params):
    return hashlib.sha256(json.dumps([tool, {k: v for k, v in params.items() if not k.startswith('_')}], sort_keys=True, default=str).encode()).hexdigest()


def antes_tool(tool, params):
    run = actual()
    if not run:
        return
    data = cargar()
    signature = _firma(tool, params)
    uncertain = list(data.get('por_revisar') or []) + ([data['pendiente']] if data.get('pendiente') else [])
    if tool in WRITES and any(op.get('firma') == signature for op in uncertain):
        raise ValueError('Operación previa sin resultado confirmado: inspecciona archivos/procesos antes de decidir una nueva acción; no se repite automáticamente.')
    # El contenido de código y las credenciales no se duplican en el journal.
    paths = {key: str(params[key]) for key in ('nombre', 'origen', 'destino', 'cwd', 'base') if key in params}
    actualizar(estado='ejecutando herramienta', pendiente={
        'id': uuid.uuid4().hex, 'tool': tool, 'firma': signature, 'rutas': paths,
        'escritura': tool in WRITES, 'inicio': time.time()})


def despues_tool(result):
    if not actual():
        return
    from services.tools.ejecutar import _redactar
    pending = cargar().get('pendiente')
    actualizar(estado='interrumpido' if actual().cancel_event.is_set() else 'generando',
        pendiente=None, ultima_operacion={**(pending or {}), 'ok': result.ok,
        'estado': result.estado, 'resultado': _redactar(str(result))[:4000]})


def contexto_recuperacion():
    data = cargar()
    pending = list(data.get('por_revisar') or []) + ([data['pendiente']] if data.get('pendiente') else [])
    if not pending:
        return ''
    return ('RECUPERACIÓN: hay operaciones cuyo resultado no fue confirmado. No las repitas. '
            'Inspecciona archivos y procesos; verifica el estado real y comunica lo que siga incierto.\n' +
            json.dumps(pending, ensure_ascii=False))
