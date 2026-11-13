"""Punto de entrada sin consola para ZeraiME (usado por los accesos directos).

Si algo falla al iniciar, guarda el detalle en
``%APPDATA%\\ZeraiME\\launcher_error.log`` y muestra un mensaje, porque al
correr con pythonw.exe no hay terminal donde ver el error.
"""
import os
import sys
import traceback

RAIZ = os.path.dirname(os.path.abspath(__file__))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

LOG_ERROR = os.path.join(
    os.getenv("APPDATA", os.path.expanduser("~")), "ZeraiME", "launcher_error.log"
)


def main():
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
            import ctypes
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
