"""
services/piston_launcher.py

Antes 'piston_packages/' vivía dentro del proyecto e 'instalar_lenguajes.py'
lo poblaba a mano con requests.post() sueltos. Igual que con el modelo de
Whisper, eso da problemas en producción: la carpeta del .exe es de solo
lectura, y tampoco tiene sentido distribuir los paquetes de lenguaje dentro
del instalador (pesan mucho y no todos los usuarios usan todos).

Este archivo envuelve todo el ciclo de vida de Piston para que app_window.py
solo tenga que llamar a una función, igual que main.py hace con Ollama:

    1) Los paquetes de Piston se guardan en AppData (no en el proyecto),
       vía un volumen de Docker que apunta ahí en vez de a una ruta
       relativa del repo.
    2) docker-compose.yml SÍ viaja empaquetado con el .exe (es solo
       config, no datos), así que se resuelve con ruta_recurso_empaquetado().
    3) Si es la primera vez que se corre en esta máquina (o falta algún
       paquete), se instalan los lenguajes configurados y se reporta el
       progreso via callback -- mismo patrón "indeterminado" que
       descargar_modelo_voz(), porque Piston tampoco da un porcentaje
       exacto fácil de leer mientras instala cada paquete.

IMPORTANTE sobre versiones: a diferencia de consultar runtimes existentes,
INSTALAR un paquete en Piston requiere la versión EXACTA tal cual aparece
en su catálogo (GET /api/v2/packages te da la lista completa). No acepta
comodines como "*".
"""

import os
import subprocess
import time
import requests

from utils.paths_utils import carpeta_datos, ruta_recurso_empaquetado

PISTON_URL = "http://localhost:2000"
TIMEOUT_ARRANQUE_SEGUNDOS = 60
INTERVALO_PING_SEGUNDOS = 1.5

# Paquetes reales del catálogo de Piston. El "language" aquí es el
# identificador del PAQUETE (no siempre coincide con el lenguaje que luego
# se usa en /execute -- ej. C# se ejecuta pidiendo "csharp", pero el
# paquete que hay que instalar se llama "mono").
LENGUAJES_REQUERIDOS = [
    ("java", "15.0.2"),
    ("mono", "6.12.0"),   # motor para C#
    ("gcc", "10.2.0"),    # motor para C/C++
    ("python", "3.10.0"),
    ("sqlite3", "3.36.0"),
]

CARPETA_PISTON_PACKAGES = carpeta_datos("piston_packages")


class ErrorPiston(Exception):
    """Se lanza si Docker/Piston no arrancan o no se pueden instalar los
    lenguajes, para que quien llame (app_window.py) decida cómo avisar."""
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
    """Ping simple: si el contenedor ya está arriba, /runtimes responde."""
    try:
        resp = requests.get(f"{PISTON_URL}/api/v2/runtimes", timeout=2)
        return resp.status_code == 200
    except Exception:
        return False


def _levantar_contenedor() -> None:
    """Arranca (o reutiliza, si ya está corriendo) el contenedor de Piston
    vía docker-compose, apuntando el volumen de paquetes a AppData en vez
    de a una ruta relativa del proyecto empaquetado."""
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
    """Verifica si Docker está instalado y corriendo. Público (antes era
    _docker_disponible) porque app_window.py necesita consultarlo ANTES de
    intentar nada, para decidir si muestra el aviso de instalación o
    procede directo a levantar el contenedor."""
    try:
        resultado = subprocess.run(
            ["docker", "info"], capture_output=True, timeout=10
        )
        return resultado.returncode == 0
    except Exception:
        return False


# Alias interno por compatibilidad con el resto del archivo.
_docker_disponible = docker_disponible

def _esperar_a_que_piston_responda() -> None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < TIMEOUT_ARRANQUE_SEGUNDOS:
        if _piston_responde():
            return
        time.sleep(INTERVALO_PING_SEGUNDOS)
    raise ErrorPiston("Piston no respondió a tiempo tras levantar el contenedor.")


def _lenguajes_instalados() -> set:
    """Devuelve el set de (language, version) YA instalados en el
    contenedor -- Piston distingue paquetes por versión exacta, así que
    la comparación también debe ser exacta."""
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
    """Verifica SOLO estado local (sin instalar nada): ¿el contenedor
    responde Y ya tiene todos los paquetes requeridos? Se usa para decidir
    si hace falta mostrar el diálogo de instalación o no."""
    if not _piston_responde():
        return False
    faltantes = set(LENGUAJES_REQUERIDOS) - _lenguajes_instalados()
    return not faltantes


def iniciar_piston(callback_progreso=None) -> None:
    """Levanta Docker+Piston y, si hace falta, instala los paquetes que
    todavía no estén presentes. callback_progreso(mensaje: str) se llama
    en cada etapa relevante para que la UI muestre un diálogo de carga en
    vez de congelarse -- mismo contrato que descargar_modelo_voz()."""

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
                timeout=300,  # los paquetes grandes (java, gcc) tardan
            )
            if resp.status_code not in (200, 201):
                raise ErrorPiston(f"Piston rechazó instalar '{lang} {ver}': {resp.text}")
        except requests.RequestException as e:
            raise ErrorPiston(f"Fallo instalando '{lang} {ver}': {e}")

    avisar("Motor de verificación listo.")