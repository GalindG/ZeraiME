"""Entry point PySide6 de ZeraiME (migración desde CustomTkinter).

Solo QtWidgets/QtCore/QtGui. Ejecutar: python main_qt.py
"""

import ctypes
import os
import sys
from pathlib import Path


def _dpi():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def _identidad_windows():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "GalindG.ZeraiME")
    except Exception:
        pass


def main():
    from utils.instancia import instancia_unica

    with instancia_unica() as primera:
        if primera:
            sys.exit(_ejecutar_qt())


def _ejecutar_qt(al_iniciar=None):
    _dpi()
    _identidad_windows()
    try:
        from services.sessions import manager as sessions_manager
        sessions_manager.iniciar()
    except Exception:
        pass
    try:
        from services.web_search import configurar_llm
        def reescribir(prompt):
            from services.ai_agent import reescribir_consulta_busqueda
            return reescribir_consulta_busqueda(prompt)
        configurar_llm(reescribir)
    except Exception:
        pass
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from services.tesseract_runtime import iniciar_preparacion
    from utils.paths_utils import ICONO_APP
    from view_qt.app_window_qt import ZeraiApp
    from view_qt import acrilico_qt
    app = QApplication(sys.argv)
    acrilico_qt.instalar_filtro(app)
    app.setApplicationName("ZeraiME")
    app.setApplicationDisplayName("ZeraiME")
    app.setApplicationVersion(Path(__file__).with_name("VERSION").read_text(encoding="utf-8").strip())
    if os.path.isfile(ICONO_APP):
        app.setWindowIcon(QIcon(ICONO_APP))
    app.setQuitOnLastWindowClosed(False)
    zerai = ZeraiApp()
    if al_iniciar is not None:
        al_iniciar(zerai)
    iniciar_preparacion()
    return app.exec()


if __name__ == "__main__":
    main()
