import os
import sys


def get_appdata_dir() -> str:
    base = os.getenv("APPDATA") or os.path.expanduser("~/.config")
    ruta = os.path.join(base, "ZeraiME")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def carpeta_datos(*subcarpetas: str) -> str:
    ruta = os.path.join(get_appdata_dir(), *subcarpetas)
    os.makedirs(ruta, exist_ok=True)
    return ruta


def ruta_recurso_empaquetado(*partes: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, *partes)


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
        pass  