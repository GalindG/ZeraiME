"""Ejecuta casos en carpetas temporales. Revisa los archivos antes de evaluarlos."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

CASES = {
    "tramos": ("Crea tramos.py con compactar(nums). Devuelve una lista de tuplas (inicio, fin) "
               "de enteros consecutivos, ordenados, sin duplicados. No modifiques la lista original.", {}),
    "lotes": ("Corrige lotes.py para que dividir(xs, n) incluya el último lote parcial y lance "
              "ValueError si n es cero o negativo. Conserva las demás funciones.",
              {"lotes.py": "def version():\n    return 7\n\ndef dividir(xs, n):\n"
                           "    return [xs[i:i+n] for i in range(0, len(xs)-n+1, n)]\n"}),
    "saldo": ("Crea saldo.py con saldos(movimientos). Cada movimiento es una tupla (nombre, centavos). "
              "Devuelve un diccionario con el total por nombre, normalizado con strip y casefold, "
              "omitiendo nombres vacíos y saldos finales cero.", {}),
    "etiquetas": ("Corrige etiquetas.py para que unicos(xs) ignore duplicados sin distinguir mayúsculas "
                  "usando casefold, conserve el orden y la grafía de la primera aparición y no cambie la entrada. "
                  "Mantén intacta la interfaz restante.",
                  {"etiquetas.py": 'SEPARADOR = "|"\n\ndef unicos(xs):\n    return sorted(set(xs))\n'}),
    "reloj": ("Crea reloj.py con minutos(hora) que acepte solo cadenas HH:MM de 00:00 a 23:59 con "
              "dígitos ASCII y devuelva los minutos desde medianoche. Para cualquier valor inválido lanza ValueError.", {}),
    "paquete": ("Crea medidas.py con celsius(f) para convertir Fahrenheit a Celsius y crea informe.py "
                "con mostrar(f) que use celsius de medidas y devuelva el valor con un decimal seguido de ' °C'.", {}),
}
MODEL = "ministral-3:8b"
HOST = "http://127.0.0.1:11578"
CLIENTS = ("zeraime", "opencode", "codex")


def local(prompt):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from services.ai_agent import invocar_ia
    from services.run_context import RunContext, usar
    from services.tools import cache_proyecto
    from model.config_manager import DEFAULT_CONFIG
    cfg = dict(DEFAULT_CONFIG, modo_motor="Local", modo_api_chat=False, modo_api_codigo=False,
               ruta_archivos=os.getcwd(), _interaccion="constructor",
               agente=dict(pasos_local=8, codigo_ctx=12288, codigo_salida=1536, lote_local=512,
                           constructor_local=True, modelo_codigo=MODEL, modelo_chat=MODEL))
    ctx = RunContext.crear(cache_proyecto.nueva_sesion(), os.getcwd(), cfg)
    with usar(ctx):
        print(invocar_ia(prompt, modo_codigo=True, ejecucion=ctx, permiso_cb=lambda *_: False,
                         traza_cb=lambda e: print(e.get("tipo"), e.get("nombre") or e.get("texto") or "", flush=True),
                         debe_detenerse=ctx.cancel_event.is_set))


def command(client, prompt, env):
    if client == "zeraime":
        return [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--worker", prompt]
    if client == "codex":
        env.update(CODEX_OSS_BASE_URL=HOST + "/v1", CODEX_OSS_PORT="11578", OLLAMA_BASE_URL=HOST)
        return ["codex", "exec", "--oss", "--local-provider", "ollama", "-m", MODEL,
                "--sandbox", "workspace-write", "--skip-git-repo-check", "--ephemeral", prompt]
    exe = shutil.which("opencode")
    if os.name == "nt":
        exe = str(Path(os.environ["APPDATA"]) / "npm/node_modules/opencode-ai/bin/opencode.exe")
    env.update(OPENCODE_DISABLE_MODELS_FETCH="true", OPENCODE_DISABLE_AUTOUPDATE="true",
               OPENCODE_CONFIG_CONTENT=json.dumps({
                   "provider": {"localbench": {"npm": "@ai-sdk/openai-compatible",
                                "options": {"baseURL": HOST + "/v1"}, "models": {
                                    MODEL: {"name": MODEL, "limit": {"context": 12288, "output": 1536}}}}},
                   "permission": {"bash": "deny", "external_directory": "deny", "webfetch": "deny",
                                  "websearch": "deny", "edit": "allow"}}))
    return [exe, "run", "-m", "localbench/" + MODEL, prompt]


def run(base, case, client, timeout):
    folder = base / case / client
    work = folder / "work"
    work.mkdir(parents=True)
    home = folder / "config"
    (home / "ZeraiME").mkdir(parents=True)
    (home / "ZeraiME/config_modelos.json").write_text(json.dumps(dict(MODELO_CHAT=MODEL, MODELO_CODIGO=MODEL)))
    env = dict(os.environ, APPDATA=str(home), CODEX_HOME=str(home), XDG_CONFIG_HOME=str(home),
               XDG_DATA_HOME=str(home), OLLAMA_HOST=HOST, ZERAI_EMBEDDINGS="0", PYTHONUTF8="1")
    task, files = CASES[case]
    for filename, data in files.items():
        (work / filename).write_text(data, encoding="utf8")
    prompt = (task + " Trabaja en el directorio actual " + str(work) +
              ". Usa únicamente herramientas de lectura y edición de archivos (apply_patch si está disponible). "
              "Sin terminal, red ni instalaciones. "
              "Solo modifica los archivos solicitados. Usa Python 3.12 y la biblioteca estándar.")
    args = command(client, prompt, env)
    import psutil
    start = time.monotonic()
    peak = 0
    memory_stop = False
    with (folder / "output.log").open("wb") as log:
        with subprocess.Popen(args, cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=log,
                              stderr=subprocess.STDOUT, start_new_session=os.name != "nt") as proc:
            process = psutil.Process(proc.pid)
            while proc.poll() is None:
                try:
                    rss = process.memory_info().rss
                    peak = max(peak, rss)
                    if rss > 8 * 1024**3 and psutil.virtual_memory().available < 2200000 * 1024:
                        memory_stop = True
                        break
                except psutil.Error:
                    pass
                remaining = timeout - (time.monotonic() - start)
                if remaining <= 0:
                    break
                try:
                    proc.wait(timeout=min(remaining, 0.5))
                except subprocess.TimeoutExpired:
                    continue
            status = proc.poll()
            if status is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], check=False)
                else:
                    import signal
                    os.killpg(proc.pid, signal.SIGKILL)
                status = "memory" if memory_stop else "timeout"
    result = dict(case=case, client=client, model=MODEL, status=status, peak_rss_bytes=peak,
                  seconds=round(time.monotonic()-start, 1), files=sorted(p.name for p in work.iterdir()))
    (folder / "result.json").write_text(json.dumps(result), encoding="utf8")
    print(result, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    parser.add_argument("--clients", nargs="+", choices=CLIENTS, default=CLIENTS)
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    if args.worker:
        local(args.worker)
    else:
        import requests
        response = requests.get(HOST + "/api/tags", timeout=5, allow_redirects=False)
        response.raise_for_status()
        if MODEL not in {item["name"] for item in response.json()["models"]}:
            parser.error(f"Se requiere {MODEL} instalado en {HOST}")
        base = Path(tempfile.mkdtemp(prefix="zeraime-arena-"))
        print(base, flush=True)
        for index, case in enumerate(args.cases):
            for client in args.clients[index % len(args.clients):] + args.clients[:index % len(args.clients)]:
                run(base, case, client, args.timeout)
