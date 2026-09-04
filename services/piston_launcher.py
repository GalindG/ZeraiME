import os
import subprocess
import time
import requests

from utils.paths_utils import carpeta_datos, ruta_recurso_empaquetado

PISTON_URL = "http://localhost:2000"
TIMEOUT_ARRANQUE_SEGUNDOS = 60
INTERVALO_PING_SEGUNDOS = 1.5

LENGUAJES_REQUERIDOS = [
    ("java", "15.0.2"),
    ("mono", "6.12.0"),   
    ("gcc", "10.2.0"),    
    ("python", "3.10.0"),
    ("sqlite3", "3.36.0"),
]

CARPETA_PISTON_PACKAGES = carpeta_datos("piston_packages")


class ErrorPiston(Exception):
    pass


def _docker_disponible() -> bool:
    try:
        resultado = subprocess.run(
            ["docker", "info"], capture_output=True, timeout=10
        )
        return resultado.returncode == 0
    except Exception:
        return False


def _piston_responde() -> bool:
    try:
        resp = requests.get(f"{PISTON_URL}/api/v2/runtimes", timeout=2)
        return resp.status_code == 200
    except Exception:
        return False


def _levantar_contenedor() -> None:
    ruta_compose = ruta_recurso_empaquetado("docker-compose.yml")
    if not os.path.exists(ruta_compose):
        raise ErrorPiston(f"No se encontró docker-compose.yml en '{ruta_compose}'.")

    entorno = os.environ.copy()
    entorno["PISTON_PACKAGES_DIR"] = CARPETA_PISTON_PACKAGES

    try:
        subprocess.run(
            ["docker", "compose", "-f", ruta_compose, "up", "-d"],
            env=entorno, check=True, capture_output=True, timeout=120,
        )
    except subprocess.CalledProcessError as e:
        detalle = e.stderr.decode(errors="ignore") if e.stderr else str(e)
        raise ErrorPiston(f"Docker no pudo levantar el contenedor de Piston: {detalle}")
    except Exception as e:
        raise ErrorPiston(f"Fallo al ejecutar docker compose: {e}")

def docker_disponible() -> bool:
    try:
        resultado = subprocess.run(
            ["docker", "info"], capture_output=True, timeout=10
        )
        return resultado.returncode == 0
    except Exception:
        return False


_docker_disponible = docker_disponible

def _esperar_a_que_piston_responda() -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < TIMEOUT_ARRANQUE_SEGUNDOS:
        if _piston_responde():
            return
        time.sleep(INTERVALO_PING_SEGUNDOS)
    raise ErrorPiston("Piston no respondió a tiempo tras levantar el contenedor.")


def _lenguajes_instalados() -> set:
    try:
        resp = requests.get(f"{PISTON_URL}/api/v2/packages", timeout=5)
        resp.raise_for_status()
        return {
            (p["language"], p["language_version"])
            for p in resp.json()
            if p.get("installed")
        }
    except Exception:
        return set()


def piston_ya_listo() -> bool:
    if not _piston_responde():
        return False
    faltantes = set(LENGUAJES_REQUERIDOS) - _lenguajes_instalados()
    return not faltantes


def iniciar_piston(callback_progreso=None) -> None:

    def avisar(mensaje: str):
        if callback_progreso:
            callback_progreso(mensaje)
        print(f"[PISTON] {mensaje}")

    if not _docker_disponible():
        raise ErrorPiston(
            "Docker no está instalado o no está corriendo. "
            "Instala Docker Desktop y asegúrate de que esté activo."
        )

    avisar("Iniciando el motor de verificación de código (Docker)...")
    _levantar_contenedor()
    _esperar_a_que_piston_responda()

    instalados = _lenguajes_instalados()
    faltantes = [(lang, ver) for lang, ver in LENGUAJES_REQUERIDOS if (lang, ver) not in instalados]

    if not faltantes:
        avisar("Motor de verificación listo.")
        return

    for lang, ver in faltantes:
        avisar(f"Instalando soporte para {lang} {ver}...")
        try:
            resp = requests.post(
                f"{PISTON_URL}/api/v2/packages",
                json={"language": lang, "version": ver},
                timeout=300,  
            )
            if resp.status_code not in (200, 201):
                raise ErrorPiston(f"Piston rechazó instalar '{lang} {ver}': {resp.text}")
        except requests.RequestException as e:
            raise ErrorPiston(f"Fallo instalando '{lang} {ver}': {e}")

    avisar("Motor de verificación listo.")