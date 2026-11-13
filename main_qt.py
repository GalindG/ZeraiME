"""Entry point PySide6 de ZeraiME (migración desde CustomTkinter).

Solo QtWidgets/QtCore/QtGui. Ejecutar: python main_qt.py
"""

import ctypes
import sys


def _dpi():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def main():
    _dpi()
    from PySide6.QtWidgets import QApplication
    from view_qt.app_window_qt import ZeraiApp
    from view_qt import acrilico_qt
    app = QApplication(sys.argv)
    acrilico_qt.instalar_filtro(app)
    app.setApplicationName("ZeraiME")
    app.setQuitOnLastWindowClosed(False)
    zerai = ZeraiApp()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()