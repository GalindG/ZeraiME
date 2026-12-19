import subprocess
import requests
import time
import os
import re
import shutil
import json

from model.constantes import MODELO_CHAT, MODELO_CODIGO

MODELOS_REQUERIDOS = (MODELO_CHAT, MODELO_CODIGO)

RUTA_OLLAMA_EXE = r"C:\Ollama\ollama.exe"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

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


def detectar_gpus():
    """Informativo. Ollama elige el backend según controladores y memoria."""
    try:
        if os.name == "nt":
            cmd = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                   "(Get-CimInstance Win32_VideoController).Name"]
        else:
            cmd = ["lspci", "-nn"]
        lines = subprocess.check_output(cmd, timeout=8, text=True, errors="replace",
                                        creationflags=CREATE_NO_WINDOW).splitlines()
        return [n.strip() for n in lines if n.strip()
                and (os.name == "nt" or re.search("VGA|3D controller|Display controller", n, re.I))
                and not re.search("virtual|parsec|remote display", n, re.I)]
    except (OSError, subprocess.SubprocessError):
        return []


def _listar_gpus_amd():
    return [n for n in detectar_gpus() if re.search("amd|radeon", n, re.I)]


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
    env.setdefault("OLLAMA_KEEP_ALIVE", "2m")
    config_gpu = detectar_gpus()
    cwd = os.path.dirname(ejecutable) if os.path.isabs(ejecutable) and os.path.exists(ejecutable) else None

    ruta_log = os.path.join(os.environ.get("APPDATA") or os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "ZeraiME", "ollama_server.log")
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
    if re.search(r"(?:-|:)cloud(?:$|-)", nombre, re.I):
        raise ValueError("Selecciona un modelo instalado localmente, sin sufijo cloud.")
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
        if ejecutable == "ollama" and not shutil.which("ollama"):
            from services.ollama_runtime import instalar
            ejecutable = instalar(callback_progreso, amd=bool(_listar_gpus_amd()))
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
