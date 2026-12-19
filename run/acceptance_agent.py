"""Aceptación real del agente. No contiene plantillas ni escribe la app evaluada.

Ejemplo: python run/acceptance_agent.py --backend local --output C:/.../prueba --stage create
El único código de aplicación en output/ lo debe escribir el modelo mediante tools.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CREATE = '''Crea una aplicación completa de tareas con Python 3.12, FastAPI, SQLite y HTML/CSS/JavaScript sin framework ni Docker. Trabaja directamente en esta carpeta.
Organiza main.py (app FastAPI llamada app), storage.py, static/index.html, static/app.js, static/style.css, test_app.py con unittest, requirements.txt y README.md.
API: GET /api/tasks devuelve una lista de objetos {id entero,title texto,done booleano}; POST /api/tasks con {title} crea y devuelve tarea con status 201; PATCH /api/tasks/{id} modifica title o done; DELETE /api/tasks/{id} elimina con status 204. Un título vacío o solo espacios debe fallar (400 o 422); un id inexistente debe dar 404.
SQLite persistente cuya ruta se pueda elegir con la variable TASK_DB (por defecto tasks.db). GET / sirve la interfaz. Usa rutas estáticas relativas al propio módulo.
Interfaz responsive con formulario, lista y botones para completar/eliminar. Usa data-testid="title" en el input, "add" en el botón añadir, "tasks" en el contenedor de lista, "task" en cada tarea, "toggle" en su botón completar y "delete" en su botón eliminar. Muestra errores al usuario.
Implementa todas las funciones reales. Verifica backend y UI con herramientas. FastAPI, uvicorn y httpx ya están en el intérprete de esta app; no necesitas instalar otros runtimes. Arranque de prueba: python -m uvicorn main:app --host 127.0.0.1 --port 8000. Para servidores usa ejecutar con segundo_plano, puerto y reiniciar cuando cambies código. Usa el entorno para descubrir la receta real y corrige los errores. No entregues solo un ejemplo.'''

EXTEND = '''Retoma esta aplicación de tareas existente sin recrear el proyecto. Añade prioridad low/normal/high (normal por defecto), persistida en SQLite. Migra la tabla existente sin perder las tareas previas. POST/PATCH /api/tasks aceptan priority; GET /api/tasks?priority=high filtra por prioridad. Un valor de prioridad inválido debe fallar. En la UI añade un select data-testid="priority" al formulario y un select data-testid="priority-filter" para filtrar. Conserva los testid y todas las funciones anteriores. Actualiza pruebas y verifica backend y UI reales.'''


def provider(path):
    raw = json.loads(path.read_text(encoding='utf-8'))
    profiles = raw.get('API_PROFILES') or {}
    if profiles:
        name = (raw.get('API_ROLE_PROFILES') or {}).get('codigo', raw.get('API_ACTIVE_PROFILE', next(iter(profiles))))
        return dict(profiles[name]), raw
    return {'api_key': raw.get('API_KEY', ''), 'base_url': raw.get('API_BASE_URL', ''),
            'modelo_chat': raw.get('API_MODEL_CHAT', ''), 'modelo_codigo': raw.get('API_MODEL_CODE', ''),
            'max_tokens': 8192, 'context_window': 32768, 'tools_nativas': 'auto'}, raw


def validate_app(workspace, extended=False):
    """Contrato independiente del código escrito por el modelo y de sus tests."""
    import requests
    from services.tools import ejecutar
    from services.tools.navegador import ejecutar_ui
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    command = f'"{sys.executable}" -m uvicorn main:app --host 127.0.0.1 --port {port}'
    database = workspace / ('acceptance-migration-' + uuid.uuid4().hex[:8] + '.sqlite' if extended else 'acceptance.sqlite')
    if extended:
        import sqlite3
        with sqlite3.connect(database) as conn:
            conn.executescript("CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0); INSERT INTO tasks(title) VALUES ('Anterior a prioridad');")
    env = {'TASK_DB': str(database)}
    checks = []
    def check(condition, label):
        checks.append({'check': label, 'ok': bool(condition)})
        if not condition:
            raise AssertionError(label)
    base = f'http://127.0.0.1:{port}'
    def start():
        data = ejecutar.iniciar_segundo_plano(command, puerto=port, esperar=10, persistente=False, entorno=env)
        check(data.get('ok') and data.get('puerto_listo'), 'servidor listo: ' + str(data.get('tail', ''))[-250:])
    try:
        start()
        check(requests.get(base + '/', timeout=5).status_code == 200, 'interfaz raíz disponible')
        if extended:
            migrated = requests.get(base + '/api/tasks', timeout=5).json()
            check(any(t.get('title') == 'Anterior a prioridad' and t.get('priority') == 'normal' for t in migrated), 'migración conserva tarea previa y asigna prioridad normal')
        bad = requests.post(base + '/api/tasks', json={'title': '   '}, timeout=5)
        check(bad.status_code in (400, 422), 'validación de título vacío')
        payload = {'title': 'Aceptación persistente'}
        if extended: payload['priority'] = 'high'
        created = requests.post(base + '/api/tasks', json=payload, timeout=5)
        check(created.status_code == 201, 'crear devuelve 201: ' + created.text[:160])
        task = created.json(); task_id = task['id']
        updated = requests.patch(base + f'/api/tasks/{task_id}', json={'done': True}, timeout=5)
        check(updated.status_code == 200 and updated.json().get('done') is True, 'completar tarea')
        missing = requests.patch(base + '/api/tasks/999999999', json={'done': True}, timeout=5)
        check(missing.status_code == 404, 'id inexistente da 404')
        ejecutar.detener_todos(True)
        start()
        tasks = requests.get(base + '/api/tasks', timeout=5).json()
        check(any(t['id'] == task_id and t.get('done') for t in tasks), 'persistencia tras reiniciar servidor')
        if extended:
            filtered = requests.get(base + '/api/tasks?priority=high', timeout=5).json()
            check(bool(filtered) and all(t.get('priority') == 'high' for t in filtered), 'filtro de prioridad')
            bad = requests.patch(base + f'/api/tasks/{task_id}', json={'priority': 'invalid'}, timeout=5)
            check(bad.status_code in (400, 422), 'validación de prioridad')
        actions = [
            {'fill': {'selector': '[data-testid="title"]', 'valor': 'Desde navegador'}},
            {'click': '[data-testid="add"]'}, {'wait': 350},
            {'assert_text': {'selector': '[data-testid="tasks"]', 'texto': 'Desde navegador'}},
            {'click': '[data-testid="task"]:has-text("Desde navegador") [data-testid="toggle"]'},
            {'wait': 200},
            {'click': '[data-testid="task"]:has-text("Desde navegador") [data-testid="delete"]'},
            {'wait': 200}, {'assert_no_console_errors': True},
        ]
        if extended:
            actions = [
                {'select': {'selector': '[data-testid="priority"]', 'valor': 'high'}},
                *actions[:4],
                {'select': {'selector': '[data-testid="priority-filter"]', 'valor': 'low'}},
                {'wait': 350},
                {'assert_hidden': '[data-testid="task"]:has-text("Desde navegador")'},
                {'select': {'selector': '[data-testid="priority-filter"]', 'valor': 'high'}},
                {'wait': 350},
                {'assert_visible': '[data-testid="task"]:has-text("Desde navegador")'},
                *actions[4:]
            ]
        ui = ejecutar_ui(url=base, acciones=actions, capturas=True, analizar=False, timeout=60)
        check(ui.get('ok'), 'flujo UI real: ' + json.dumps(ui.get('pasos') or ui.get('error'), ensure_ascii=False)[-700:])
        check(bool(ui.get('capturas')), 'capturas reales guardadas')
        deleted = requests.delete(base + f'/api/tasks/{task_id}', timeout=5)
        check(deleted.status_code == 204, 'eliminar devuelve 204')
        check(not any(t['id'] == task_id for t in requests.get(base + '/api/tasks', timeout=5).json()), 'eliminación persistida')
        return {'ok': True, 'checks': checks, 'capturas': ui.get('capturas')}
    except Exception as exc:
        return {'ok': False, 'checks': checks, 'error': f'{type(exc).__name__}: {exc}'}
    finally:
        ejecutar.detener_todos(True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backend', choices=['local', 'api', 'hibrido'], required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', choices=['create', 'extend', 'repair', 'audit', 'verify'], default='create')
    parser.add_argument('--feedback', default='')
    parser.add_argument('--extended', action='store_true')
    parser.add_argument('--ollama-url', default='http://127.0.0.1:11435')
    parser.add_argument('--api-config', type=Path, default=Path(os.environ.get('APPDATA') or os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'ZeraiME' / 'config_modelos.json')
    parser.add_argument('--seconds', type=int, default=1800)
    args = parser.parse_args()
    cloud, raw = provider(args.api_config) if args.api_config.is_file() else ({}, {})
    if args.backend != "local" and not cloud:
        parser.error("Configura un perfil API antes de probar este modo")
    workspace = args.output.resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    # Datos de evaluación separados de los perfiles reales; nunca escribir la clave.
    os.environ['APPDATA'] = str(workspace / '.runtime')
    os.environ['ZERAI_EMBEDDINGS'] = '0'
    os.environ['OLLAMA_HOST'] = args.ollama_url
    config_dir = Path(os.environ['APPDATA']) / 'ZeraiME'
    config_dir.mkdir(parents=True, exist_ok=True)
    model_fields = {k: raw[k] for k in ('MODELO_CHAT', 'MODELO_CODIGO') if k in raw}
    (config_dir / 'config_modelos.json').write_text(json.dumps(model_fields), encoding='utf-8')
    from model.config_manager import DEFAULT_CONFIG, guardar_configuracion
    from services.run_context import RunContext, usar
    from services.tools import cache_proyecto as cache
    from services.tools import ejecutar
    from services.ai_agent import invocar_ia, restaurar_historial_sesion
    import psutil
    config = dict(DEFAULT_CONFIG, _interaccion="constructor", ruta_archivos=str(workspace), nombre_usuario='Evaluación',
                  modo_api_chat=args.backend == 'api', modo_api_codigo=args.backend != 'local',
                  modo_motor={'api':'API', 'local':'Local', 'hibrido':'Híbrido'}[args.backend],
                  escucha_continua_activa=False,
                  agente={'solo_cpu': False, 'codigo_ctx': 8192, 'codigo_salida': 1536,
                          'pasos_local': 64, 'pasos_api': 64, 'vision_local': False,
                          'revision_visual': False, 'ollama_url': args.ollama_url})
    guardar_configuracion(config)
    if args.backend != 'local':
        config['_proveedores'] = {role: cloud for role in ('chat', 'codigo', 'vision')}
    sid = cache.sesion_activa_id() or cache.nueva_sesion()
    if args.stage != 'create':
        # El runner proporciona RunContext como la UI: también persiste sus
        # mensajes. Compatibilidad con evaluaciones previas sin este guardado.
        if not cache.cargar_mensajes_sesion(sid) and (workspace / 'report-create.json').exists():
            existing = cache.retomar_sesion(sid)
            if not existing.get('mensajes'):
                cache.agregar_mensaje_sesion(sid, 'usuario', CREATE, 'usuario', 'tecnico')
        restored = cache.retomar_sesion(sid)
        restaurar_historial_sesion(restored.get('mensajes') or [])
    run = RunContext.crear(sid, workspace, config)
    started = time.monotonic()
    stop_monitor = threading.Event()
    available = round(psutil.virtual_memory().available / 2 ** 20)
    stats = {'ram_total_mb': round(psutil.virtual_memory().total / 2 ** 20),
             'ram_available_start_mb': available, 'ram_available_min_mb': available,
             'peak_python_mb': 0}
    def monitor():
        process = psutil.Process()
        while not stop_monitor.wait(0.5):
            stats['peak_python_mb'] = max(stats['peak_python_mb'], round(process.memory_info().rss / 2 ** 20))
            stats['ram_available_min_mb'] = min(stats['ram_available_min_mb'], round(psutil.virtual_memory().available / 2 ** 20))
            if (workspace / 'STOP').exists():
                run.cancel()
    threading.Thread(target=monitor, daemon=True).start()
    timer = threading.Timer(args.seconds, run.cancel)
    timer.daemon = True; timer.start()
    def event(ev):
        kind = ev.get('tipo')
        if kind in ('iteracion', 'tool_inicio', 'tool_fin', 'aviso', 'verificacion'):
            text = ev.get('nombre') or ev.get('detalle') or ev.get('texto') or ''
            print(kind, str(text)[:200], flush=True)
    def permit(name, params):
        # La prueba no autoriza instalaciones de sistema ni acceso a cuentas.
        cmd = str(params.get('comando') or '').lower()
        return name in ('ejecutar', 'probar') and ('pip install' not in cmd and 'git ' not in cmd)
    report = {'backend': args.backend, 'stage': args.stage, 'session': sid}
    log_path = workspace / f'agent-{args.stage}.log'
    try:
        with usar(run), log_path.open('a', encoding='utf-8') as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
            if args.stage != 'verify':
                request = CREATE if args.stage == 'create' else EXTEND if args.stage == 'extend' else args.feedback if args.stage == 'audit' else 'Corrige este proyecto existente con el diagnóstico real siguiente, conserva los contratos y verifica: ' + args.feedback
                cache.agregar_mensaje_sesion(sid, 'usuario', request, 'usuario', 'tecnico')
                report['response'] = invocar_ia(request, modo_codigo=True, ejecucion=run,
                    on_token=lambda _: None, traza_cb=event, permiso_cb=permit,
                    debe_detenerse=run.cancel_event.is_set)
                if report['response']:
                    cache.agregar_mensaje_sesion(sid, 'ia', report['response'], 'ia', 'tecnico')
                ejecutar.detener_todos(True)
                report['generated_files'] = [str(p.relative_to(workspace)) for p in workspace.rglob('*') if p.is_file() and not any(x in p.parts for x in ('cache', '.runtime', '.venv', '__pycache__')) and p.suffix not in ('.log', '.sqlite', '.db')]
            if not run.cancel_event.is_set():
                report['validation'] = validate_app(workspace, args.extended or args.stage == 'extend')
            else:
                report['validation'] = {'ok': False, 'error': ('Cancelado mediante STOP; checkpoint conservado' if (workspace / 'STOP').exists() else 'Presupuesto de tiempo agotado; checkpoint conservado')}
    except (Exception, KeyboardInterrupt) as exc:
        run.cancel()
        report['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        with usar(run):
            ejecutar.detener_todos(True)
        timer.cancel(); stop_monitor.set()
        stats['seconds'] = round(time.monotonic() - started, 2)
        report['metrics'] = stats
    path = workspace / f'report-{args.stage}.json'
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if (report.get('validation') or {}).get('ok') else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    raise SystemExit(main())
