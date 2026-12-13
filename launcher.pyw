"""Punto de entrada sin consola para ZeraiME (usado por los accesos directos).

Si algo falla al iniciar, guarda el detalle en
``%APPDATA%\\ZeraiME\\launcher_error.log`` y muestra un mensaje, porque al
correr con pythonw.exe no hay terminal donde ver el error.
"""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import traceback

RAIZ = os.path.dirname(os.path.abspath(__file__))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from utils.instancia import ARG_REINICIO

LOG_ERROR = os.path.join(
    os.getenv("APPDATA", os.path.expanduser("~")), "ZeraiME", "launcher_error.log"
)


def _es_administrador():
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _relanzar_sin_administrador():
    if os.environ.get("ZERAI_REINICIAR_SIN_ADMIN") != "1":
        return False
    if os.environ.get("ZERAI_MANTENER_ADMIN") == "1":
        return False
    try:
        subprocess.Popen(
            [
                "runas",
                "/trustlevel:0x20000",
                f'"{sys.executable}" "{os.path.abspath(__file__)}" {ARG_REINICIO}',
            ],
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return True
    except Exception as exc:
        try:
            os.makedirs(os.path.dirname(LOG_ERROR), exist_ok=True)
            with open(os.path.join(os.path.dirname(LOG_ERROR),
                                   "deelevate_error.log"),
                      "w", encoding="utf-8") as f:
                f.write(f"{type(exc).__name__}: {exc}")
        except Exception:
            pass
        return False


def relanzar_como_administrador():
    """Reabre ZeraiME con UAC, conservando este proceso hasta que arranque."""
    if sys.platform != "win32" or _es_administrador():
        return False
    try:
        resultado = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", sys.executable,
            f'"{os.path.abspath(__file__)}" {ARG_REINICIO}', RAIZ, 1)
        return int(resultado) > 32
    except Exception:
        return False


def relanzar_sin_administrador():
    if sys.platform != "win32" or not _es_administrador():
        return False
    try:
        os.environ["ZERAI_REINICIAR_SIN_ADMIN"] = "1"
        subprocess.Popen(
            [
                "runas",
                "/trustlevel:0x20000",
                f'"{sys.executable}" "{os.path.abspath(__file__)}" {ARG_REINICIO}',
            ],
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return True
    except Exception:
        return False


def main():
    if (_es_administrador()
            and os.environ.get("ZERAI_REINICIAR_SIN_ADMIN") == "1"
            and _relanzar_sin_administrador()):
        return
    navegador_incluido = Path(RAIZ).parent / "browsers"
    if navegador_incluido.is_dir():
        os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(navegador_incluido))
    try:
        import main_qt
        main_qt.main()
    except ImportError:
        import main as app_main
        app_main.iniciar_app()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        detalle = traceback.format_exc()
        try:
            os.makedirs(os.path.dirname(LOG_ERROR), exist_ok=True)
            with open(LOG_ERROR, "w", encoding="utf-8") as f:
                f.write(detalle)
        except Exception:
            pass
        try:
            ctypes.windll.user32.MessageBoxW(
                0,
                "ZeraiME no pudo iniciarse.\n\nEl detalle del error quedó en:\n"
                + LOG_ERROR,
                "Error de ZeraiME",
                0x10,
            )
        except Exception:
            pass
        sys.exit(1)
