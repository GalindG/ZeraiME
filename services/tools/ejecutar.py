"""Ejecución controlada de comandos dentro del workspace.

El agente puede compilar, instalar, correr tests y levantar servidores, pero
siempre con el ``cwd`` enjaulado en la carpeta de trabajo. Los comandos se
clasifican en tres niveles:

* ``auto``      -> build/test/run/lint dentro del workspace.
* ``confirmar`` -> instalar, red, borrar, matar procesos o tocar el sistema.
* ``denegado``  -> operaciones destructivas evidentes.

La UI decide si muestra el diálogo para ``confirmar``; aquí solo se clasifica
y se ejecuta. No toca Tkinter.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
from pathlib import Path

from model.agent_loop_settings import obtener as ajustes_bucle
from services.tools.archivos import TextoArchivo, error as error_herramienta
from services.run_context import actual, cancelado, comprobar, comunicar, OperacionCancelada
import sys
import time
import uuid

from utils.workspace import resolver_seguro

MAX_SALIDA = 60_000
TIMEOUT_DEFAULT = 120
TIMEOUT_MAX = 900
ESPERA_MAX = 30.0

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_CREATE_NEW_PROCESS_GROUP = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

# Procesos en segundo plano lanzados por el agente (pid -> datos).
_PROCESOS: dict[str, dict] = {}

# ---------------------------------------------------------------- seguridad

_DENEGADOS = (
    r"^\s*format(\.com)?\b",
    r"^\s*diskpart\b",
    r"^\s*bcdedit\b",
    r"^\s*(shutdown|restart-computer|stop-computer)\b",
    r"^\s*clear-disk\b",
    r"^\s*initialize-disk\b",
    r"^\s*remove-partition\b",
    r"\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+/(\s|$)",
    r"\brm\s+-[a-z]*f[a-z]*r[a-z]*\s+/(\s|$)",
    r"\bmkfs(\.\w+)?\b",
    r"\bdd\s+if=",
    r":\(\)\s*\{\s*:\|:&\s*\};:",
)

_CONFIRMAR_CRITICOS = (
    r"^\s*(del|erase|remove-item|rm)\b",
    r"^\s*(rmdir|rd)\b",
    r"\breg\s+(add|delete)\b",
    r"\bnet\s+user\b",
    r"\btakeown\b",
    r"\bicacls\b",
    r"\bcipher\s+/w\b",
)

_CONFIRMAR = (
    # gestores de paquetes / instalaciones
    r"\b(winget|choco|scoop)\b",
    r"\b(pip|pip3)\s+install\b",
    r"\bpython(3)?\s+-m\s+pip\s+install\b",
    r"\b(npm|yarn|pnpm)\s+(i|install|add|remove|uninstall|update|up)\b",
    r"\bnpx\s+.*\b(install|create|add)\b",
    r"\bdotnet\s+(add|tool|nuget|restore|workload)\b",
    r"\bcargo\s+(install|add|update)\b",
    r"\bgo\s+(get|install)\b",
    r"\b(gem|bundle|composer)\s+(install|add|update|require)\b",
    r"\b(apt|apt-get|brew|dnf|yum|pacman)\b",
    r"\brustup\b",
    # red / repositorios
    r"\bgit\s+(push|clone|pull|fetch|remote|submodule)\b",
    r"\b(curl|wget|invoke-webrequest|iwr|start-bitstransfer)\b",
    r"\b(ssh|scp|sftp|ftp)\b",
    # contenedores y sistema
    r"\b(docker|docker-compose)\b",
    r"\b(taskkill|stop-process|kill|pkill)\b",
    r"\b(start-process|saps|schtasks|setx)\b",
    r"\b(set-environment|setenvironmentvariable)\b",
    r"\b(sudo|runas)\b",
    r"\b(reg|sc)\s+(add|delete|config|create|start|stop)\b",
)

_AUTO = (
    r"^\s*(python|python3|py|node|npm|npx|tsc|java|javac|dotnet|go|cargo|"
    r"rustc|gcc|g\+\+|clang|make|cmake|pytest|ruff|black|mypy|eslint|"
    r"prettier|php|ruby|bundle|rspec|phpunit|mvn|mvnw|gradle|gradlew|"
    r"flutter|dart)\b",
    r"^\s*git\s+(status|diff|log|show|branch|rev-parse|ls-files)\b",
    r"^\s*(dir|ls|type|cat|find|where|which|echo|pwd|cd|head|tail|wc|"
    r"tree|mkdir|md|copy|cp|move|mv|ren|rename)\b",
    r"^\s*(pip|pip3|python(3)?\s+-m\s+pip)\s+(list|show|freeze|--version)\b",
    # Intérpretes del venv/entorno del proyecto (build/test/run seguro).
    r"^\s*(?:\"[^\"]+\"|'[^']+'|\S+)\s+-m\s+"
    r"(py_compile|compileall|pytest|unittest)\b",
    r"^\s*(?:\"[^\"]+\"|'[^']+'|\S+)[\\/]"
    r"(?:python|python3|pytest|node|npm|npx|uvicorn)(?:\.exe|\.cmd)?\b",
)


def _sin_mayus(texto: str) -> str:
    return str(texto or "").strip().lower()


def es_admin() -> bool:
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def evaluar_riesgo(comando: str, cwd: str | None = None) -> dict:
    """Clasifica un comando: auto, confirmar o denegado.

    ``critico`` significa que el usuario debe autorizar esa orden exacta,
    incluso si antes pulsó «Autorizar todo».
    """
    cmd = _sin_mayus(comando)
    if not cmd:
        return {"nivel": "denegado", "motivo": "comando vacío"}
    for patron in _DENEGADOS:
        if re.search(patron, cmd, re.IGNORECASE):
            return {"nivel": "denegado",
                    "motivo": "operación catastrófica bloqueada por seguridad"}
    for patron in _CONFIRMAR_CRITICOS:
        if re.search(patron, cmd, re.IGNORECASE):
            return {"nivel": "confirmar", "critico": True,
                    "motivo": "borra, cambia permisos o modifica el registro"}
    for patron in _CONFIRMAR:
        if re.search(patron, cmd, re.IGNORECASE):
            return {"nivel": "confirmar", "critico": False,
                    "motivo": "instala, usa red, toca el sistema o cierra procesos"}
    for patron in _AUTO:
        if re.search(patron, cmd, re.IGNORECASE):
            return {"nivel": "auto", "critico": False,
                    "motivo": "build/test/run dentro del workspace"}
    return {"nivel": "confirmar", "critico": False,
            "motivo": "comando no reconocido: requiere confirmación"}


def _detalles_autorizacion(comando, ruta, interprete, riesgo, extra=None):
    detalles = {
        "comando": comando,
        "interprete": interprete,
        "cwd": ruta,
        "nivel": riesgo.get("nivel"),
        "critico": bool(riesgo.get("critico")),
        "motivo": riesgo.get("motivo"),
        "admin": es_admin(),
    }
    if extra:
        detalles.update(extra)
    return detalles


def comando_requiere_confirmacion(comando: str, cwd: str | None = None) -> bool:
    return evaluar_riesgo(comando, cwd).get("nivel") == "confirmar"


def comando_denegado(comando: str, cwd: str | None = None) -> bool:
    return evaluar_riesgo(comando, cwd).get("nivel") == "denegado"


# ---------------------------------------------------------------- utilidades

def _argv(comando: str, interprete="powershell"):
    if os.name == "nt":
        if interprete == "cmd":
            # CMD interpreta su propia línea, no el escape de argumentos
            # de MSVCRT. /s elimina solo las comillas envolventes de /c.
            exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
            return f'"{exe}" /d /s /c "chcp 65001 >nul & {comando}"'
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        if powershell:
            # Un ejecutable entre comillas ("C:\...\python.exe") necesita '&'
            # en PowerShell; si no, se interpreta como texto y falla.
            if comando.lstrip().startswith('"'):
                comando = "& " + comando
            # Propaga el código de salida real del proceso nativo (sin esto,
            # PowerShell devuelve 1 para cualquier fallo y se pierde el detalle).
            guion = ("$ProgressPreference = 'SilentlyContinue'\n$ErrorActionPreference = 'Stop'\n$global:LASTEXITCODE = 0\n"
                     "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)\n"
                     "$OutputEncoding = [Console]::OutputEncoding\ntry {\n" + comando
                     + "\n$zerai_ok = $?\nif ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }\n"
                     + "if (-not $zerai_ok) { exit 1 }\nexit 0\n} catch {\n[Console]::Error.WriteLine($_.Exception.Message)\nexit 1\n}")
            return [powershell, "-NoProfile", "-NonInteractive",
                    "-ExecutionPolicy", "Bypass", "-OutputFormat", "Text", "-EncodedCommand",
                    base64.b64encode(guion.encode("utf-16le")).decode("ascii")]
        return _argv(comando, "cmd")
    shell = shutil.which("bash") or "/bin/sh"
    return [shell, "-lc", comando]


def _entorno_base(extra: dict | None = None) -> dict:
    env = os.environ.copy()
    cargo = Path.home() / ".cargo" / "bin"
    if (cargo / ("cargo.exe" if os.name == "nt" else "cargo")).is_file():
        env["PATH"] = os.pathsep.join((env.get("PATH", os.defpath), str(cargo)))
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("NO_COLOR", "1")
    if extra:
        for k, v in extra.items():
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,60}", str(k)):
                env[str(k)] = str(v)
    return env


def _decodificar(datos: bytes, alternativa=None) -> str:
    if alternativa and datos:
        lineas = []
        for linea in datos.splitlines(keepends=True):
            try:
                lineas.append(linea.decode("utf-8"))
            except UnicodeDecodeError:
                lineas.append(linea.decode(alternativa, errors="replace"))
        return "".join(lineas)
    return (datos or b"").decode("utf-8", errors="replace")


def _salida_limitada(flujo, limite, alternativa=None):
    tamano = flujo.seek(0, os.SEEK_END)
    flujo.seek(0)
    if tamano <= limite:
        return _decodificar(flujo.read(), alternativa), 0
    inicio = (limite + 1) // 2
    final = limite - inicio
    cabeza = flujo.read(inicio)
    flujo.seek(tamano - final)
    cola = flujo.read(final)
    omitidos = tamano - limite
    return (f"{_decodificar(cabeza, alternativa)}\n... [omitidos {omitidos} bytes] ...\n"
            f"{_decodificar(cola, alternativa)}"), omitidos


def _recortar(texto: str, maximo: int = MAX_SALIDA) -> str:
    texto = str(texto or "")
    if len(texto) <= maximo:
        return texto
    cabeza = int(maximo * 0.7)
    cola = maximo - cabeza
    return (texto[:cabeza]
            + f"\n... [recortado {len(texto) - maximo} caracteres] ...\n"
            + texto[-cola:])


def _redactar(texto: str) -> str:
    """Evita devolver claves accidentally incluidas en un comando/salida."""
    texto = str(texto or "")
    patrones = (
        (r"sk-[A-Za-z0-9_-]{8,}", "sk-***"),
        (r"ghp_[A-Za-z0-9]{20,}", "ghp_***"),
        (r"AKIA[0-9A-Z]{16}", "AKIA***"),
        (r"(?i)(password|passwd|token|secret|api[_-]?key)\s*[=:]\s*\S+",
         r"\1=***"),
    )
    for patron, reemplazo in patrones:
        texto = re.sub(patron, reemplazo, texto)
    return texto


def _resolver_cwd(cwd: str | None):
    rel = str(cwd or ".").strip() or "."
    ruta, base = resolver_seguro(rel, permitir_raices=True)
    if not ruta:
        return None, base, "el 'cwd' intenta salir de la carpeta de trabajo"
    if not os.path.isdir(ruta):
        return None, base, f"el 'cwd' no existe o no es una carpeta: {rel}"
    return ruta, base, ""


def _matar_arbol(proc: subprocess.Popen) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=5, check=True, creationflags=_CREATE_NO_WINDOW)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        if os.name == "nt":
            try:
                import psutil
            except ImportError:
                psutil = None
            if psutil is not None:
                _matar_hijos(proc.pid, psutil)
        try:
            proc.kill()
        except OSError:
            if proc.poll() is None:
                raise
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=2)


def _matar_hijos(pid, psutil):
    try:
        hijos = psutil.Process(pid).children(recursive=True)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return
    for hijo in reversed(hijos):
        try:
            hijo.kill()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    psutil.wait_procs(hijos, timeout=2)


def _tail_log(ruta: str, maximo: int = 4000) -> str:
    try:
        with open(ruta, "rb") as f:
            f.seek(0, os.SEEK_END)
            tam = f.tell()
            f.seek(max(0, tam - maximo * 2))
            return _decodificar(f.read())[-maximo:]
    except Exception:
        return ""


# ---------------------------------------------------------------- ejecución

def escritura_directa(comando):
    """Detecta escrituras explícitas. Los artefactos del proceso siguen su flujo."""
    texto = str(comando or "")
    if re.search(r"\b(?:write_text|write_bytes|set-content|add-content|out-file)\b", texto, re.I):
        return True
    if re.search(r"\bopen\s*\([^,]+,\s*[\"'][wax][^\"']*[\"']", texto, re.I):
        return True
    sin_cadenas = re.sub(r"""(?:"(?:\\.|[^"\\])*"|'(?:''|[^'])*')""", " «texto» ", texto)
    return any(destino.lower() not in ("nul", "$null", "/dev/null", "&1", "&2")
               for destino in re.findall(r"(?<![=>])>>?\s*([^\s;|>]+)", sin_cadenas))


def _python_proyecto(raiz):
    return resolver_python("python", raiz).strip('"')


def _script_navegador(comando, ruta, interprete):
    """Reconoce un script directo con argumentos sin reinterpretar el comando."""
    import ast
    import shlex
    if re.search(r"[;|<>`$\r\n&]", re.sub(r"^\s*&\s+", "", comando)):
        return None
    try:
        partes = shlex.split(re.sub(r"^\s*&\s+", "", comando), posix=False)
        if interprete != "python":
            if not partes or not re.fullmatch(r"(?:python(?:3(?:\.\d+)?)?|py)(?:\.exe)?",
                    Path(partes.pop(0).strip("\"'")).name, re.I):
                return None
        if not partes:
            return None
        archivo = Path(ruta) / partes[0].strip("\"'")
        if archivo.suffix.lower() != ".py":
            return None
        destino, _ = resolver_seguro(str(archivo), permitir_raices=True)
        if not destino or Path(destino).stat().st_size > 512_000:
            return None
        nodos = list(ast.walk(ast.parse(Path(destino).read_bytes())))
        importa = any(isinstance(n, ast.ImportFrom) and n.module in
                      ("playwright.sync_api", "playwright.async_api") for n in nodos)
        acciones = {n.func.attr for n in nodos if isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute)}
        if importa and acciones & {"launch", "launch_persistent_context", "connect_over_cdp"} and acciones & {
                "goto", "set_content"}:
            return str(destino)
    except (OSError, ValueError, SyntaxError, RuntimeError):
        return None


def _validar_playwright(python, ruta, entorno):
    sonda = (
        "import os, sys\n"
        "try:\n from playwright.sync_api import sync_playwright\n"
        "except ImportError:\n sys.exit(2)\n"
    )
    try:
        res = subprocess.run([python, "-X", "utf8", "-c", sonda], cwd=ruta,
                             env=_entorno_base(entorno), capture_output=True, timeout=20,
                             creationflags=_CREATE_NO_WINDOW if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"No se pudo comprobar Playwright: {exc}."
    if res.returncode == 2:
        return f'Falta Playwright. Instálalo con "{python}" -m pip install playwright.'
    if res.returncode != 0:
        return f"No se pudo comprobar Playwright: {_decodificar(res.stderr).strip()}"
    return ""


def ejecutar_sync(comando: str, cwd: str | None = None,
                  timeout: int | float = TIMEOUT_DEFAULT,
                  entorno: dict | None = None, *, interprete="powershell",
                  verificacion=None) -> dict:
    """Ejecuta una orden autorizada y conserva la salida observada."""
    comprobar()
    ruta, _base, error = _resolver_cwd(cwd)
    res = {"ok": False, "exit": None, "exit_code": None, "stdout": "", "stderr": "",
           "timed_out": False, "duracion": 0.0, "duracion_s": 0.0, "cwd": ruta or cwd,
           "comando": comando, "truncado_bytes": 0, "error": error}
    if not ruta:
        return res
    timeout = _flotante(timeout, TIMEOUT_DEFAULT, 1, TIMEOUT_MAX)
    if interprete not in ("powershell", "cmd", "python") or (interprete == "cmd" and os.name != "nt"):
        return {**res, "error": "Intérprete no disponible."}
    if interprete == "powershell":
        comando = resolver_python(comando, ruta)
    riesgo = evaluar_riesgo(comando, ruta)
    if riesgo["nivel"] == "denegado":
        return {**res, "error": "Comando bloqueado: " + riesgo["motivo"], "riesgo": riesgo}
    from services.confirmaciones import autorizar
    detalles = _detalles_autorizacion(comando, ruta, interprete, riesgo,
                                     {"timeout": timeout, "entorno": entorno or {}})
    if not autorizar("ejecutar", detalles, obligatoria=bool(riesgo.get("critico"))):
        return {**res, "permiso_denegado": True, "error": "El usuario no autorizó el comando."}
    script = _script_navegador(comando, ruta, interprete)
    if script:
        res["script"] = script
        verificacion = "playwright"
    if verificacion == "playwright" and interprete != "python" and not script:
        return {**res, "error": "Para verificar Playwright usa el intérprete python y la ruta del script."}
    if interprete != "python":
        return _ejecutar_proceso(_argv(comando, interprete), {**res, "verificacion": verificacion},
                                timeout, entorno, alternativa="oem" if interprete == "cmd" else None)
    python = _python_proyecto(ruta)
    proyecto = None
    if "\n" not in comando and comando.strip("\"'").lower().endswith((".py", ".pyw")):
        proyecto, _ = resolver_seguro(str(Path(ruta) / comando.strip("\"'")), permitir_raices=True)
        if not proyecto or not Path(proyecto).is_file():
            return {**res, "error": "El script Python no existe o sale de las raíces permitidas."}
    if verificacion == "playwright":
        if not proyecto and not script:
            return {**res, "error": "Guarda el script Playwright con crear e indica su ruta en comando."}
        error = _validar_playwright(python, ruta, entorno)
        if error:
            return {**res, "error": error}
    if proyecto or script:
        import shlex
        argumentos = [s.strip("\"'") for s in shlex.split(comando, posix=False)[1:]] if not proyecto else []
        return _ejecutar_proceso([python, "-X", "utf8", proyecto or script, *argumentos],
                                 {**res, "script": proyecto or script, "verificacion": verificacion},
                                 timeout, entorno)
    with tempfile.TemporaryDirectory(prefix="zerai-python-") as carpeta:
        archivo = Path(carpeta) / "script.py"
        archivo.write_text(comando, encoding="utf-8")
        return _ejecutar_proceso([python, "-X", "utf8", str(archivo)], res, timeout, entorno)


def _ejecutar_proceso(argv, resultado, timeout, entorno, *, alternativa=None):
    inicio = time.monotonic()
    with tempfile.TemporaryFile() as salida, tempfile.TemporaryFile() as errores:
        try:
            proc = subprocess.Popen(
                argv, cwd=resultado["cwd"], stdin=subprocess.DEVNULL,
                stdout=salida, stderr=errores, env=_entorno_base(entorno),
                creationflags=(_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0,
                start_new_session=os.name != "nt")
        except OSError as exc:
            return {**resultado, "error": f"No pude iniciar el comando: {exc}"}
        timed_out = cancelled = False
        try:
            comunicar(proc, timeout, _matar_arbol)
        except (subprocess.TimeoutExpired, OperacionCancelada) as exc:
            cancelled = isinstance(exc, OperacionCancelada)
            timed_out = not cancelled
            try:
                _matar_arbol(proc)
            except (OSError, subprocess.SubprocessError) as fallo:
                resultado["error"] = f"No se pudo confirmar la terminación del proceso: {fallo}"
        limite = ajustes_bucle()["salida_bytes"]
        stdout, fuera_stdout = _salida_limitada(salida, limite, alternativa)
        stderr, fuera_stderr = _salida_limitada(errores, limite, alternativa)
    duracion = time.monotonic() - inicio
    codigo = proc.returncode
    return {**resultado, "ok": codigo == 0 and not timed_out and not cancelled,
            "cancelled": cancelled, "exit": codigo, "exit_code": codigo,
            "stdout": stdout, "stderr": stderr, "timed_out": timed_out,
            "duracion": duracion, "duracion_s": duracion,
            "truncado_bytes": fuera_stdout + fuera_stderr}


def _formatear_resultado(res: dict, limite: int = MAX_SALIDA) -> str:
    if res.get("error"):
        return f"ERROR: {res['error']}"
    estado = "CANCELADO" if res.get("cancelled") else "TIMEOUT" if res.get("timed_out") else f"exit {res.get('exit')}"
    cabecera = (f"{estado} · {res.get('duracion', 0):.2f}s · "
                f"cwd: {res.get('cwd')}")
    partes = [cabecera]
    salida = _recortar(_redactar(res.get("stdout", "")), limite)
    errores = _recortar(_redactar(res.get("stderr", "")), limite)
    if salida.strip():
        partes.append("STDOUT:\n" + salida.rstrip())
    if errores.strip():
        partes.append("STDERR:\n" + errores.rstrip())
    if res.get("exit") and re.search(r"(?i)\|\s*select-object\s+-first\b", str(res.get("comando", ""))):
        partes.append("El filtro puede interrumpir el proceso. Repite la prueba sin la tubería ni redirecciones. La salida se recorta automáticamente.")
    if not salida.strip() and not errores.strip():
        partes.append("(sin salida)")
    if res.get("timed_out"):
        partes.append("El comando excedió el tiempo y fue detenido.")
    return "\n".join(partes)


def _bool(valor) -> bool:
    if isinstance(valor, bool):
        return valor
    return str(valor or "").strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def _entero(valor, defecto: int, minimo: int, maximo: int) -> int:
    if isinstance(valor, str) and re.fullmatch(r"\d+s", valor):
        valor = valor[:-1]
    try:
        return max(minimo, min(int(valor), maximo))
    except (TypeError, ValueError):
        return defecto


def _flotante(valor, defecto: float, minimo: float, maximo: float) -> float:
    try:
        return max(minimo, min(float(valor), maximo))
    except (TypeError, ValueError):
        return defecto


def _puerto_abierto(host: str, puerto: int, timeout: float = 0.3) -> bool:
    try:
        with socket.create_connection((host, int(puerto)), timeout=timeout):
            return True
    except Exception:
        return False


def _pid_en_puerto(puerto: int):
    """PID que ESCUCHA en el puerto (None si no se puede saber)."""
    try:
        import psutil
        for con in psutil.net_connections(kind="inet"):
            try:
                if (con.status == psutil.CONN_LISTEN and con.laddr
                        and int(con.laddr.port) == int(puerto) and con.pid):
                    return int(con.pid)
            except Exception:
                continue
    except Exception:
        pass
    return None


def _info_proceso(pid):
    if not pid:
        return {"pid": pid, "cmdline": "", "cwd": "", "name": ""}
    try:
        import psutil
        p = psutil.Process(int(pid))
        try:
            cmd = " ".join(p.cmdline())
        except Exception:
            cmd = ""
        try:
            cwd = p.cwd()
        except Exception:
            cwd = ""
        return {"pid": int(pid), "cmdline": cmd, "cwd": cwd,
                "name": p.name()}
    except Exception:
        return {"pid": pid, "cmdline": "", "cwd": "", "name": ""}


def _mismo_proyecto(pid, ruta: str) -> bool:
    info = _info_proceso(pid)
    objetivo = os.path.normcase(os.path.abspath(ruta)).lower()
    cwd = str(info.get("cwd") or "")
    return bool(cwd and objetivo == os.path.normcase(os.path.abspath(cwd)).lower())


def _puerto_libre(preferido=None) -> int:
    if preferido:
        try:
            p = int(preferido)
            if not _puerto_abierto("127.0.0.1", p):
                return p
        except (TypeError, ValueError):
            pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])
    except OSError as exc:
        raise OSError('No se pudo reservar un puerto local libre') from exc


def _sustituir_puerto(comando: str, puerto: int) -> str:
    cmd = str(comando or "")
    cmd = cmd.replace("{puerto}", str(puerto)).replace(
        "%PUERTO%", str(puerto))
    cmd = re.sub(r"(--port[= ]+)(?:\d+|auto|libre)(?=\s|$)", rf"\g<1>{puerto}", cmd, flags=re.I)
    cmd = re.sub(r"(\s-p[= ]+)(?:\d+|auto|libre)(?=\s|$)", rf"\g<1>{puerto}", cmd, flags=re.I)
    return cmd


def _matar_pid(pid) -> None:
    if not pid:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=8,
                           creationflags=_CREATE_NO_WINDOW)
        else:
            import psutil
            proc = psutil.Process(int(pid))
            for hijo in proc.children(recursive=True):
                try:
                    hijo.kill()
                except Exception:
                    pass
            proc.kill()
    except Exception:
        pass


def iniciar_segundo_plano(comando: str, cwd: str | None = None,
                          entorno: dict | None = None,
                          esperar: float | None = None,
                          puerto=None, reusar: bool = True,
                          reiniciar: bool = False,
                          persistente: bool = True, *, interprete="powershell") -> dict:
    comprobar()
    ruta, base, error = _resolver_cwd(cwd)
    if not ruta:
        return {"ok": False, "error": error}

    auto = str(puerto).strip().lower() in ("auto", "libre", "0", "")
    if auto:
        try:
            puerto = _puerto_libre()
        except OSError as exc:
            return {'ok': False, 'error': str(exc), 'puerto_listo': False}
        comando = _sustituir_puerto(comando, int(puerto))
    else:
        try:
            puerto = int(puerto)
        except (TypeError, ValueError):
            puerto = None

    if interprete not in ("powershell", "cmd") or (interprete == "cmd" and os.name != "nt"):
        return {"ok": False, "error": "Intérprete no disponible."}
    if interprete != "cmd":
        comando = resolver_python(comando, ruta)
    riesgo = evaluar_riesgo(comando, ruta)
    if riesgo.get("nivel") == "denegado":
        return {"ok": False, "error": "Comando bloqueado: " + str(riesgo.get("motivo")),
                "riesgo": riesgo}
    from services.confirmaciones import autorizar
    detalles = _detalles_autorizacion(
        comando, ruta, interprete, riesgo,
        {"segundo_plano": True, "puerto": puerto, "reiniciar": reiniciar,
         "persistente": persistente, "entorno": entorno or {}})
    if not autorizar("ejecutar", detalles,
                     obligatoria=bool(riesgo.get("critico"))):
        return {"ok": False, "permiso_denegado": True, "error": "El usuario no autorizó el comando."}

    # --------------------------------------------------- puerto ya ocupado
    if puerto and _puerto_abierto("127.0.0.1", int(puerto)):
        pid_ocupado = _pid_en_puerto(int(puerto))
        info = _info_proceso(pid_ocupado)
        propio = bool(pid_ocupado and _mismo_proyecto(pid_ocupado, ruta))
        if propio and reusar and not reiniciar:
            return {
                "ok": True, "reuse": True, "pid": pid_ocupado,
                "comando": comando, "cwd": ruta, "log": "",
                "estado": "ya en ejecución (reutilizado)",
                "puerto_listo": True, "puerto": puerto,
                "info": info, "persistente": persistente, "tail": "",
            }
        if propio and reiniciar:
            _matar_pid(pid_ocupado)
            limite = time.monotonic() + 8
            while time.monotonic() < limite and _puerto_abierto(
                    "127.0.0.1", int(puerto)):
                time.sleep(0.2)
        elif not propio:
            try:
                sugerido = _puerto_libre()
            except OSError:
                sugerido = None
            return {
                "ok": False,
                "error": (f"el puerto {puerto} está ocupado por PID "
                          f"{pid_ocupado or '?'} ({info.get('name') or '?'}: "
                          f"{str(info.get('cmdline') or '')[:180]}). "
                          f"Usa puerto: auto para elegir libre o pide "
                          f"cerrarlo. Puerto libre sugerido: {sugerido}."),
                "puerto": puerto, "pid_ocupado": pid_ocupado,
                "info": info, "sugerido": sugerido,
            }
        elif not reusar and not reiniciar:
            return {
                "ok": False,
                "error": (f"el proyecto ya está en ejecución en el puerto "
                          f"{puerto} (PID {pid_ocupado}). Usa reusar: true "
                          f"o reiniciar: true."),
                "puerto": puerto, "pid_ocupado": pid_ocupado,
                "info": info,
            }

    carpeta = os.path.join(base, "cache", "procesos")
    try:
        os.makedirs(carpeta, exist_ok=True)
    except OSError as e:
        return {"ok": False, "error": f"no pude crear cache/procesos: {e}"}
    marca = uuid.uuid4().hex[:8]
    log = os.path.join(carpeta, f"proc_{marca}.log")
    try:
        with open(log, 'wb') as archivo:
            proc = subprocess.Popen(
                _argv(comando, interprete), cwd=ruta, stdin=subprocess.DEVNULL,
                stdout=archivo, stderr=subprocess.STDOUT,
                env=_entorno_base(entorno),
                creationflags=(_CREATE_NO_WINDOW | _CREATE_NEW_PROCESS_GROUP)
                if os.name == "nt" else 0,
                start_new_session=(os.name != "nt"))
    except FileNotFoundError:
        return {"ok": False, "error": "no encontré el ejecutable del comando"}
    except Exception as e:
        return {"ok": False, "error": f"no pude iniciar el comando: {e}"}

    _PROCESOS[str(proc.pid)] = {
        "pid": proc.pid, "proc": proc, "comando": comando, "cwd": ruta,
        "log": log, "inicio": time.time(), "puerto": puerto,
        "persistente": bool(persistente),
        "run_id": actual().run_id if actual() else None,
    }
    esperar = _flotante(esperar, 10.0 if puerto else 0.6, 0.0, ESPERA_MAX)
    limite = time.monotonic() + max(esperar, 0.1)
    listo = False
    while time.monotonic() < limite:
        if cancelado():
            _matar_arbol(proc)
            raise OperacionCancelada("Proceso cancelado")
        if proc.poll() is not None:
            break
        if puerto and _puerto_abierto("127.0.0.1", int(puerto)):
            listo = True
            break
        time.sleep(0.15)
    if puerto and not listo and proc.poll() is None:
        listo = _puerto_abierto("127.0.0.1", int(puerto))

    # El proceso nuevo pudo morir (p. ej. 10048) aunque el puerto esté abierto
    # por el servidor viejo. Nunca reportar OK en ese caso.
    if proc.poll() is not None:
        _PROCESOS.pop(str(proc.pid), None)
        return {
            "ok": False, "pid": proc.pid, "comando": comando, "cwd": ruta,
            "log": log, "estado": f"terminó (exit {proc.returncode})",
            "puerto_listo": False, "puerto": puerto,
            "tail": _tail_log(log),
            "error": (f"el proceso terminó (exit {proc.returncode}) antes de "
                      f"quedar listo. Revisa el log."),
        }
    if puerto and not listo:
        _matar_arbol(proc)
        _PROCESOS.pop(str(proc.pid), None)
        return {'ok': False, 'pid': proc.pid, 'comando': comando, 'cwd': ruta,
                'log': log, 'estado': 'timeout', 'timed_out': True,
                'puerto': puerto, 'puerto_listo': False, 'tail': _tail_log(log),
                'error': f'El proceso no abrió el puerto {puerto} en {esperar:g}s y fue detenido.'}
    if puerto and listo:
        pid_owner = _pid_en_puerto(int(puerto))
        if pid_owner:
            try:
                import psutil
                p = psutil.Process(int(pid_owner))
                padres = {x.pid for x in p.parents()}
                if pid_owner != proc.pid and proc.pid not in padres:
                    _matar_arbol(proc)
                    _PROCESOS.pop(str(proc.pid), None)
                    return {
                        "ok": False, "pid": proc.pid,
                        "comando": comando, "cwd": ruta, "log": log,
                        "estado": "puerto ocupado por otro proceso",
                        "puerto_listo": True, "puerto": puerto,
                        "pid_ocupado": pid_owner,
                        "info": _info_proceso(pid_owner),
                        "tail": _tail_log(log),
                        "error": (f"el puerto {puerto} lo ocupa PID "
                                  f"{pid_owner}, no el proceso nuevo. "
                                  f"Reutiliza o reinicia el servidor correcto."),
                    }
            except Exception:
                pass
    estado = "en ejecución"
    return {
        "ok": True, "pid": proc.pid, "comando": comando, "cwd": ruta,
        "log": log, "estado": estado, "puerto_listo": listo,
        "puerto": puerto, "persistente": bool(persistente),
        "tail": _tail_log(log),
    }


def _formatear_fondo(datos: dict, base: str) -> str:
    if not datos.get("ok"):
        prefix = 'TIMEOUT' if datos.get('timed_out') else 'ERROR'
        partes = [f"{prefix}: {datos.get('error')}"]
        if datos.get("sugerido"):
            partes.append(f"puerto libre sugerido: {datos['sugerido']}")
        if datos.get("info"):
            info = datos["info"]
            partes.append(
                f"proceso en el puerto: PID {info.get('pid')} "
                f"{info.get('name') or ''} | {str(info.get('cmdline') or '')[:200]}")
        cola = (datos.get("tail") or "").strip()
        if cola:
            partes.append("log:\n" + _recortar(_redactar(cola), 4000))
        return "\n".join(partes)
    log_rel = ""
    if datos.get("log"):
        try:
            log_rel = os.path.relpath(datos["log"], base).replace("\\", "/")
        except Exception:
            log_rel = datos["log"]
    if datos.get("reuse"):
        cabecera = (f"OK · YA EN EJECUCIÓN (reutilizado) · "
                    f"PID {datos['pid']} · {datos.get('estado')}")
    else:
        cabecera = (f"OK en segundo plano · PID {datos['pid']} · "
                    f"{datos.get('estado')}")
    partes = [cabecera, f"comando: {datos.get('comando')}",
              f"cwd: {datos.get('cwd')}"]
    if log_rel:
        partes.append(f"log: {log_rel}")
    if datos.get("puerto"):
        partes.append(f"puerto {datos['puerto']}: "
                      + ("escuchando" if datos.get("puerto_listo")
                         else "aún no responde (revisa el log)"))
    if datos.get("persistente"):
        partes.append("(servidor persistente: sigue vivo entre turnos; "
                      "usa procesos_agente/finalizar_proceso para detenerlo)")
    if datos.get("info"):
        info = datos["info"]
        partes.append(f"proceso dueño: PID {info.get('pid')} "
                      f"{info.get('name') or ''}")
    cola = (datos.get("tail") or "").strip()
    if cola:
        partes.append("salida inicial:\n" + _recortar(_redactar(cola), 6000))
    return "\n".join(partes)


# ---------------------------------------------------------------- handlers

def _h_ejecutar(p: dict) -> str:
    comando = (p.get("comando") or p.get("cmd") or p.get("command")
               or p.get("ejecutar") or "")
    comando = str(comando).strip()
    if not comando:
        return ("ERROR: falta 'comando'. Ejemplo: "
                "[TOOL: ejecutar | comando: npm test]")
    interprete = str(p.get("interprete") or "powershell").lower()
    if os.name == "nt" and interprete == "powershell":
        # El modelo a veces usa sintaxis de cmd; en PowerShell 5.1 '&&' no
        # existe y '2>nul' crea un archivo. Se normaliza sin cambiar el fondo.
        comando = re.sub(r"\s*&&\s*", "; ", comando)
        comando = re.sub(r"([12])>\s*nul\b", r"\1>$null", comando,
                         flags=re.IGNORECASE)
    cwd = p.get("cwd") or p.get("ruta") or p.get("dir") or "."
    escritura = escritura_directa(comando)
    modo = "bloquear" if p.get("_bloquear_escritura") else ajustes_bucle()["escritura_shell"]
    advertencia = "Usa crear para guardar archivos y editar para modificarlos."
    if escritura and modo == "bloquear":
        return error_herramienta("escritura_shell", advertencia)
    riesgo = evaluar_riesgo(comando, cwd)
    if riesgo.get("nivel") == "denegado":
        return f"ERROR: comando bloqueado por seguridad ({riesgo.get('motivo')})."
    entorno = p.get("entorno") or p.get("env")
    if isinstance(entorno, str):
        try:
            entorno = json.loads(entorno) if entorno.strip() else None
        except ValueError:
            return "ERROR: 'entorno' debe ser un objeto JSON."
    if entorno is not None and not isinstance(entorno, dict):
        return "ERROR: 'entorno' debe ser un objeto JSON."

    timeout = _entero(p.get("timeout"), ajustes_bucle()["timeout_comando"], 1, TIMEOUT_MAX)
    if _bool(p.get("segundo_plano") or p.get("fondo")):
        puerto_raw = p.get("puerto")
        if str(puerto_raw).strip().lower() in ("auto", "libre"):
            puerto = "auto"
        elif puerto_raw in (None, ""):
            puerto = None
        else:
            try:
                puerto = int(puerto_raw)
            except (TypeError, ValueError):
                return ("ERROR: 'puerto' debe ser un número o 'auto'.")
        esperar = _flotante(p.get("esperar"), 10.0 if puerto else 0.6, 0.0, ESPERA_MAX)
        datos = iniciar_segundo_plano(
            comando, cwd, entorno, esperar, puerto,
            reusar=_bool(p.get("reusar", True)),
            reiniciar=_bool(p.get("reiniciar") or p.get("forzar")),
            persistente=_bool(p.get("persistente", False)), interprete=interprete)
        _ruta, base, _err = _resolver_cwd(cwd)
        texto = _formatear_fondo(datos, base)
        if escritura:
            texto += "\nAVISO: " + advertencia
        return TextoArchivo(texto, datos)

    opciones = {"interprete": interprete}
    if p.get("verificacion"):
        opciones["verificacion"] = p["verificacion"]
    res = ejecutar_sync(comando, cwd, timeout, entorno, **opciones)
    texto = _formatear_resultado(res)
    if escritura:
        texto += "\nAVISO: " + advertencia
    return TextoArchivo(texto, res)


def _h_procesos_agente(p: dict) -> str:
    if not _PROCESOS:
        return "No hay procesos en segundo plano lanzados por el agente."
    lineas = []
    for pid, datos in list(_PROCESOS.items()):
        if actual() and datos.get("run_id") != actual().run_id:
            continue
        proc = datos.get("proc")
        vivo = bool(proc and proc.poll() is None)
        if not vivo:
            _PROCESOS.pop(pid, None)
            continue
        try:
            log_rel = os.path.relpath(datos["log"], os.getcwd())
        except Exception:
            log_rel = datos["log"]
        puerto = datos.get("puerto")
        persistente = "sí" if datos.get("persistente") else "no"
        lineas.append(f"PID {pid} | puerto {puerto or '-'} | "
                      f"persistente={persistente} | {datos['comando']} | "
                      f"{log_rel}")
    if not lineas:
        return "No hay procesos en segundo plano lanzados por el agente."
    return "Procesos del agente:\n" + "\n".join(lineas)


def listar_procesos() -> list[dict]:
    vivos = []
    for pid, datos in list(_PROCESOS.items()):
        if actual() and datos.get("run_id") != actual().run_id:
            continue
        proc = datos.get("proc")
        if proc and proc.poll() is None:
            vivos.append({"pid": proc.pid, "comando": datos.get("comando"),
                          "cwd": datos.get("cwd"), "log": datos.get("log"),
                          "puerto": datos.get("puerto"),
                          "persistente": bool(datos.get("persistente"))})
        else:
            _PROCESOS.pop(pid, None)
    return vivos


def detener_todos(incluir_persistentes: bool = False) -> None:
    """Cierra procesos temporales; los servidores persistentes se conservan."""
    for pid, datos in list(_PROCESOS.items()):
        if actual() and datos.get("run_id") != actual().run_id:
            continue
        if datos.get("persistente") and not incluir_persistentes:
            continue
        proc = datos.get("proc")
        try:
            _matar_arbol(proc)
        except Exception:
            pass
        try:
            if proc is not None:
                proc.wait(timeout=3)
        except Exception:
            pass
        _PROCESOS.pop(pid, None)


def resolver_python(comando, raiz):
    match = re.match(r'^\s*python(?:3|\.exe)?(?=\s|$)', comando, re.IGNORECASE)
    if not match:
        return comando
    candidates = [os.path.join(raiz, rel) for rel in ('.venv/Scripts/python.exe', 'venv/Scripts/python.exe', '.venv/bin/python', 'venv/bin/python')]
    interpreter = next((p for p in candidates if os.path.isfile(p)), sys.executable)
    if Path(interpreter).name.lower() == "pythonw.exe":
        consola = Path(interpreter).with_name("python.exe")
        if consola.is_file():
            interpreter = str(consola)
    return '"' + interpreter + '"' + comando[match.end():]
