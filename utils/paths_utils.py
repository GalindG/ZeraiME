import os
import sys


def get_appdata_dir() -> str:
    base = os.getenv("APPDATA") or os.path.expanduser("~/.config")
    ruta = os.path.join(base, "ZeraiME")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def carpeta_datos(*subcarpetas: str) -> str:
    """Devuelve (y crea si hace falta) una subcarpeta dentro de la carpeta
    de datos de la app (ver get_appdata_dir). Ej: carpeta_datos('piston_packages')."""
    ruta = os.path.join(get_appdata_dir(), *subcarpetas)
    os.makedirs(ruta, exist_ok=True)
    return ruta


def ruta_recurso_empaquetado(*partes: str) -> str:
    """Resuelve la ruta a un archivo que viaja EMPAQUETADO con el .exe
    (ej. docker-compose.yml), no uno que se genera en runtime.

    Con PyInstaller, esos archivos se desempaquetan en una carpeta
    temporal accesible via sys._MEIPASS -- NO junto al .exe ni en el
    directorio de trabajo actual, que es el error típico ('me funciona
    en desarrollo pero el .exe no encuentra el archivo')."""
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, *partes)


# ============================================================================
# AVISO DE DOCKER FALTANTE -- para no repetirlo en cada arranque si el
# usuario ya lo vio y decidió no instalar Docker por ahora.
# ============================================================================
_ARCHIVO_AVISO_DOCKER = "aviso_docker_visto.flag"


def aviso_docker_ya_visto() -> bool:
    ruta = os.path.join(get_appdata_dir(), _ARCHIVO_AVISO_DOCKER)
    return os.path.exists(ruta)


def marcar_aviso_docker_visto() -> None:
    ruta = os.path.join(get_appdata_dir(), _ARCHIVO_AVISO_DOCKER)
    try:
        with open(ruta, "w", encoding="utf-8") as f:
            f.write("visto")
    except Exception:
        pass  # no es crítico si falla; en el peor caso se vuelve a mostrar