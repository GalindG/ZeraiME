import subprocess
import requests
import time
import os
import re
import glob
import shutil
import json

from model.constantes import MODELO_CHAT, MODELO_CODIGO

MODELOS_REQUERIDOS = (MODELO_CHAT, MODELO_CODIGO)

RUTA_OLLAMA_EXE = r"C:\Ollama\ollama.exe"

CREATE_NO_WINDOW = 0x08000000

PATRONES_GPU_INTEGRADA = (
    re.compile(r"AMD Radeon\(TM\) Graphics", re.IGNORECASE),
    re.compile(r"AMD Radeon Graphics", re.IGNORECASE),
    re.compile(r"Radeon\s*\(?TM\)?\s*Vega\s*\d+\s*Graphics", re.IGNORECASE),
    re.compile(r"\b\d{3}M\b", re.IGNORECASE),
)

TABLA_GFX_OVERRIDE = (
    (re.compile(r"RX\s*90\d{2}", re.IGNORECASE), None),
    (re.compile(r"RX\s*7\d{3}", re.IGNORECASE), "11.0.0"),
    (re.compile(r"RX\s*6[89]00", re.IGNORECASE), None),
    (re.compile(r"RX\s*6\d{3}", re.IGNORECASE), "10.3.0"),
    (re.compile(r"RX\s*5[5-7]00", re.IGNORECASE), "10.1.0"),
    (re.compile(r"Radeon VII", re.IGNORECASE), None),
    (re.compile(r"Vega\s*(56|64)", re.IGNORECASE), "9.0.0"),
    (re.compile(r"Instinct MI\d+", re.IGNORECASE), None),
    (re.compile(r"Radeon Pro W\d+", re.IGNORECASE), None),
)


def _resolver_ejecutable_ollama() -> str:
    if os.path.exists(RUTA_OLLAMA_EXE):
        return RUTA_OLLAMA_EXE
    ruta_path = shutil.which("ollama")
    if ruta_path:
        return ruta_path
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        ruta_instalada = os.path.join(local_appdata, "Programs", "Ollama", "ollama.exe")
        if os.path.isfile(ruta_instalada):
            return ruta_instalada
    return "ollama"


def _listar_gpus_amd() -> list:
    try:
        salida = subprocess.check_output(
            ["wmic", "path", "win32_VideoController", "get", "name"],
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            text=True,
        )
    except Exception:
        return []

    nombres = [l.strip() for l in salida.splitlines() if l.strip() and l.strip().lower() != "name"]
    return [n for n in nombres if "amd" in n.lower() or "radeon" in n.lower()]


def _carpeta_rocm(ejecutable: str) -> str:
    if not os.path.isabs(ejecutable) or not os.path.exists(ejecutable):
        return ""
    base = os.path.dirname(ejecutable)
    candidatos = glob.glob(os.path.join(base, "lib", "ollama", "rocm_v*"))
    return os.path.basename(candidatos[0]) if candidatos else ""


def _config_gpu_amd(ejecutable: str):
    carpeta_rocm = _carpeta_rocm(ejecutable)
    if not carpeta_rocm:
        return None

    for nombre in _listar_gpus_amd():
        if any(p.search(nombre) for p in PATRONES_GPU_INTEGRADA):
            continue
        for patron, override in TABLA_GFX_OVERRIDE:
            if patron.search(nombre):
                env = {"OLLAMA_LLM_LIBRARY": carpeta_rocm}
                if override:
                    env["HSA_OVERRIDE_GFX_VERSION"] = override
                return env
    return None


def _pid_escuchando_puerto(puerto: int):
    try:
        salida = subprocess.check_output(
            ["netstat", "-ano", "-p", "TCP"],
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            text=True,
        )
    except Exception:
        return None

    for linea in salida.splitlines():
        partes = linea.split()
        if len(partes) < 4:
            continue
        proto, local, estado = partes[0], partes[1], partes[3]
        pid_str = partes[-1]
        if proto == "TCP" and estado == "LISTENING" and local.endswith(f":{puerto}") and pid_str.isdigit():
            return int(pid_str)
    return None


def _ruta_ejecutable_por_pid(pid: int) -> str:
    try:
        salida = subprocess.check_output(
            ["wmic", "process", "where", f"ProcessId={pid}", "get", "ExecutablePath", "/format:csv"],
            stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
            text=True,
        )
    except Exception:
        return ""

    lineas = [l for l in salida.strip().splitlines() if l.strip()]
    if len(lineas) < 2:
        return ""
    encabezado = lineas[0].split(",")
    try:
        idx_ruta = encabezado.index("ExecutablePath")
    except ValueError:
        return ""
    partes = lineas[1].split(",")
    if len(partes) <= idx_ruta:
        return ""
    return partes[idx_ruta].strip()


def _liberar_puerto_si_es_incorrecto(ejecutable: str, puerto: int = 11434):
    if not os.path.isabs(ejecutable) or not os.path.exists(ejecutable):
        return

    pid = _pid_escuchando_puerto(puerto)
    if pid is None:
        return

    ruta = _ruta_ejecutable_por_pid(pid)

    if ruta and os.path.normcase(ruta) == os.path.normcase(ejecutable):
        return

    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F", "/T"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
    except Exception:
        pass

    time.sleep(1.5)


def _iniciar_ollama_en_segundo_plano(ejecutable: str, url_base=None):
    env = os.environ.copy()
    from model.runtime_settings import obtener_ajustes
    settings = obtener_ajustes()
    env["OLLAMA_HOST"] = url_base or settings["ollama_url"]
    # El runner llama-server reciente admite hasta 8 GiB de copias de prompts
    # por defecto, además del modelo/KV; un agente con muchos turnos los llena.
    env['LLAMA_ARG_CACHE_RAM'] = str(settings['cache_prompts_mb'])
    env.setdefault("OLLAMA_MAX_LOADED_MODELS", "1")
    env.setdefault("OLLAMA_NUM_PARALLEL", "1")
    env.pop("HSA_OVERRIDE_GFX_VERSION", None)
    env.pop("OLLAMA_LLM_LIBRARY", None)

    config_gpu = _config_gpu_amd(ejecutable)
    if config_gpu:
        env.update(config_gpu)
    else:
        env["OLLAMA_VULKAN"] = "0"

    cwd = os.path.dirname(ejecutable) if os.path.isabs(ejecutable) and os.path.exists(ejecutable) else None

    ruta_log = os.path.join(os.environ.get("APPDATA", "."), "ZeraiME", "ollama_server.log")
    os.makedirs(os.path.dirname(ruta_log), exist_ok=True)
    log_file = open(ruta_log, "a", encoding="utf-8")
    log_file.write(
        f"\n----- Arranque {time.strftime('%Y-%m-%d %H:%M:%S')} "
        f"(ejecutable={ejecutable}, cwd={cwd}, config_gpu={config_gpu}) -----\n"
    )
    log_file.flush()

    try:
        return subprocess.Popen(
            [ejecutable, "serve"],
            creationflags=CREATE_NO_WINDOW,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            env=env,
            cwd=cwd,
        )
    finally:
        log_file.close()


def verificar_modelos_descargados(
        url_base: str = "http://localhost:11434", modelos=MODELOS_REQUERIDOS) -> list:
    try:
        resp = requests.get(f"{url_base}/api/tags", timeout=3)
        resp.raise_for_status()
        modelos_instalados = {m["name"] for m in resp.json().get("models", [])}
    except Exception as e:
        print(f"[ERROR] No se pudo consultar los modelos instalados en Ollama: {e}")
        return list(modelos)

    faltantes = [m for m in modelos if m not in modelos_instalados]
    if faltantes:
        print(f"[SISTEMA] Modelos faltantes en Ollama: {faltantes}")
    else:
        print("[SISTEMA] Todos los modelos requeridos ya están descargados.")
    return faltantes


def descargar_modelo(nombre_modelo: str, url_base: str = "http://localhost:11434",
                     callback_progreso=None, debe_detenerse=None) -> bool:
    print(f"[SISTEMA] Descargando modelo '{nombre_modelo}'...")
    if callback_progreso:
        callback_progreso(None, f"Descargando '{nombre_modelo}'...")

    try:
        with requests.post(
                f"{url_base}/api/pull",
                json={"model": nombre_modelo, "stream": True},
                stream=True,
                timeout=1800,
        ) as resp:
            resp.raise_for_status()
            ultimo_porcentaje = -1
            for linea in resp.iter_lines():
                if debe_detenerse and debe_detenerse():
                    return False
                if not linea:
                    continue
                try:
                    datos = json.loads(linea)
                except json.JSONDecodeError:
                    continue

                if "error" in datos:
                    print(f"[ERROR] Falló la descarga de '{nombre_modelo}': {datos['error']}")
                    if callback_progreso:
                        callback_progreso(None, f"Error descargando '{nombre_modelo}'")
                    return False

                if datos.get("status") == "success":
                    break
                completado = datos.get("completed")
                total = datos.get("total")
                if completado and total:
                    porcentaje = round((completado / total) * 100)
                    if porcentaje != ultimo_porcentaje:
                        ultimo_porcentaje = porcentaje
                        print(f"[SISTEMA] '{nombre_modelo}': {porcentaje}%")
                        if callback_progreso:
                            callback_progreso(porcentaje, f"Descargando '{nombre_modelo}'... {porcentaje}%")
            else:
                return False

        print(f"[SISTEMA] Modelo '{nombre_modelo}' descargado con éxito.")
        if callback_progreso:
            callback_progreso(100, f"'{nombre_modelo}' listo.")
        return True
    except Exception as e:
        print(f"[ERROR] Falló la descarga de '{nombre_modelo}': {e}")
        if callback_progreso:
            callback_progreso(None, f"Error descargando '{nombre_modelo}'")
        return False


def preparar_modelo_para_turno(nombre, url_base, callback_progreso=None, debe_detenerse=None):
    """Prepara solamente el modelo necesario para el turno local actual."""
    if debe_detenerse and debe_detenerse():
        return
    estado = asegurar_ollama_activo(callback_progreso=callback_progreso, url_base=url_base)
    if estado == "no_instalado":
        raise RuntimeError("Instala Ollama desde https://ollama.com/download/windows "
                           "y vuelve a enviar el mensaje, o selecciona el modo API.")
    if estado is not True:
        raise RuntimeError("No se pudo conectar con Ollama. Comprueba que esté abierto "
                           "y revisa su URL en los ajustes.")
    if not verificar_modelos_descargados(url_base, (nombre,)):
        return
    if debe_detenerse and debe_detenerse():
        return
    exito = descargar_modelo(nombre, url_base, callback_progreso, debe_detenerse)
    if not exito and not (debe_detenerse and debe_detenerse()):
        raise RuntimeError(f"No se pudo descargar el modelo local «{nombre}». "
                           "Revisa la conexión y el espacio disponible y vuelve a intentar.")


def asegurar_modelos_descargados(url_base: str = "http://localhost:11434", callback_progreso=None) -> bool:
    faltantes = verificar_modelos_descargados(url_base)
    if not faltantes:
        return True

    exito_total = True
    for modelo in faltantes:
        if not descargar_modelo(modelo, url_base, callback_progreso=callback_progreso):
            exito_total = False

    return exito_total


def asegurar_ollama_activo(callback_progreso=None, descargar=False, url_base=None):
    from model.runtime_settings import obtener_ajustes
    url_base = url_base or obtener_ajustes()["ollama_url"]
    ejecutable = _resolver_ejecutable_ollama()


    try:
        resp = requests.get(f"{url_base}/", timeout=1)
        if resp.status_code == 200:
            print("[SISTEMA] Ollama ya se encuentra activo en segundo plano.")
            if callback_progreso:
                callback_progreso(None, "Verificando modelos...")
            if descargar:
                asegurar_modelos_descargados(url_base, callback_progreso=callback_progreso)
            return True
    except requests.RequestException:
        pass

    print("[SISTEMA] Ollama no está activo. Iniciando servidor automáticamente...")
    if callback_progreso:
        callback_progreso(None, "Iniciando servidor de Ollama...")

    try:
        from urllib.parse import urlsplit
        if urlsplit(url_base).hostname not in ('localhost', '127.0.0.1', '::1'):
            return False
        _iniciar_ollama_en_segundo_plano(ejecutable, url_base)

        for intento in range(1, 11):
            try:
                resp = requests.get(f"{url_base}/", timeout=1)
                if resp.status_code == 200:
                    print(f"[SISTEMA] Ollama iniciado con éxito (Intento {intento}/10).")
                    if callback_progreso:
                        callback_progreso(None, "Verificando modelos...")
                    if descargar:
                        asegurar_modelos_descargados(url_base, callback_progreso=callback_progreso)
                    return True
            except requests.RequestException:
                time.sleep(1)

        print("[ERROR] El servidor de Ollama tardó demasiado tiempo en responder.")
        if callback_progreso:
            callback_progreso(None, "Error: Ollama tardó demasiado en responder.")
        return False

    except FileNotFoundError:
        print("[ERROR CRÍTICO] No se encontró el ejecutable 'ollama'. ¿Está agregado al PATH del sistema?")
        if callback_progreso:
            callback_progreso(None, "Error: no se encontró Ollama.")
        return "no_instalado"
    except Exception as e:
        print(f"[ERROR CRÍTICO] Falló el arranque automático de Ollama: {e}")
        if callback_progreso:
            callback_progreso(None, f"Error: {e}")
        return False
