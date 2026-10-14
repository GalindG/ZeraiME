"""Arranque de SearXNG en Docker (espejo de piston_launcher).

Reutiliza ``docker_disponible`` de piston_launcher para no duplicar lógica y
sube el servicio ``searxng`` del mismo docker-compose.yml. Degradación total:
si Docker no está o SearXNG no responde, la búsqueda cae al fallback.
"""

import os
import subprocess
import threading
import time

import requests

from services.piston_launcher import (  # noqa: F401 (reutilizado)
    docker_disponible, CARPETA_PISTON_PACKAGES,
)
from model.constantes import obtener_config_busqueda
from utils.paths_utils import ruta_recurso_empaquetado

TIMEOUT_ARRANQUE_SEGUNDOS = 30
INTERVALO_PING_SEGUNDOS = 1.5


class ErrorSearchEngine(Exception):
    pass


def searxng_url() -> str:
    try:
        url = (obtener_config_busqueda().get("searxng_url") or "").strip()
    except Exception:
        url = ""
    return url.rstrip("/") or "http://localhost:8888"


def searxng_responde(timeout: float = 5.0) -> bool:
    try:
        resp = requests.get(
            f"{searxng_url()}/search",
            params={"q": "test", "format": "json"},
            timeout=timeout,
        )
        return resp.status_code == 200
    except Exception:
        return False


def _ruta_compose() -> str:
    return ruta_recurso_empaquetado("docker-compose.yml")


def levantar_searxng() -> None:
    if not docker_disponible():
        raise ErrorSearchEngine(
            "Docker no está instalado o no está corriendo.")
    ruta_compose = _ruta_compose()
    if not ruta_compose or not os.path.exists(ruta_compose):
        raise ErrorSearchEngine(
            f"No se encontró docker-compose.yml en '{ruta_compose}'.")
    # docker compose interpola TODO el archivo: hay que darle la variable que
    # usa el servicio piston aunque solo levantemos searxng.
    entorno = os.environ.copy()
    entorno.setdefault("PISTON_PACKAGES_DIR", CARPETA_PISTON_PACKAGES)
    try:
        subprocess.run(
            ["docker", "compose", "-f", ruta_compose, "up", "-d", "searxng"],
            env=entorno, check=True, capture_output=True, timeout=120,
        )
    except subprocess.CalledProcessError as e:
        detalle = e.stderr.decode(errors="ignore") if e.stderr else str(e)
        raise ErrorSearchEngine(
            f"Docker no pudo levantar SearXNG: {detalle}")
    except Exception as e:
        raise ErrorSearchEngine(f"Fallo al ejecutar docker compose: {e}")


def _esperar_a_searxng() -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < TIMEOUT_ARRANQUE_SEGUNDOS:
        if searxng_responde():
            return
        time.sleep(INTERVALO_PING_SEGUNDOS)
    raise ErrorSearchEngine("SearXNG no respondió a tiempo.")


def asegurar_searxng(callback_progreso=None) -> None:
    def avisar(mensaje: str):
        print(f"[SEARCH] {mensaje}")
        if callback_progreso:
            try:
                callback_progreso(mensaje)
            except Exception:
                pass

    if searxng_responde():
        return
    avisar("Levantando SearXNG (Docker)...")
    levantar_searxng()
    _esperar_a_searxng()
    avisar("SearXNG listo.")


_arrancando_lock = threading.Lock()
_arrancando = False


def asegurar_searxng_fondo() -> None:
    """Lanza el aseguramiento en un hilo daemon (no bloquea la consulta)."""
    global _arrancando

    def _tarea():
        global _arrancando
        try:
            if not docker_disponible() or searxng_responde():
                return
            asegurar_searxng()
        except Exception as e:
            print(f"[SEARCH] SearXNG caído: {e}")
        finally:
            with _arrancando_lock:
                _arrancando = False

    with _arrancando_lock:
        if _arrancando:
            return
        _arrancando = True
    threading.Thread(target=_tarea, daemon=True).start()
