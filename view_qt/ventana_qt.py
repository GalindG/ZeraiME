"""Ventana base flotante: frameless, translúcida, acrílico y esquinas reales.

El fondo es transparente (deja ver el acrílico DWM). NO se pinta un rectángulo
redondeado propio como fondo: el recorte redondeado real lo hace SetWindowRgn +
DWMWCP_ROUND sobre la ventana completa (incluido el blur).
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QApplication

from view_qt import acrilico_qt


class VentanaAero(QWidget):
    def __init__(self, tema, parent=None, stays_on_top=True):
        super().__init__(parent)
        self.tema = tema
        self._drag_pos = None
        flags = Qt.FramelessWindowHint | Qt.Tool
        if stays_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.raiz = QVBoxLayout(self)
        self.raiz.setContentsMargins(12, 12, 12, 12)
        self.raiz.setSpacing(6)

    def showEvent(self, e):
        super().showEvent(e)
        acrilico_qt.preparar_nativa(self, self.tema.get("claro", False))
        acrilico_qt.modo_oscuro(self, not self.tema.get("claro", False))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        acrilico_qt.redondear_region(self, self.tema.get("radio", 14))

    def set_tema(self, tema):
        self.tema = tema
        acrilico_qt.redondear_region(self, tema.get("radio", 14))
        self.update()

    def paintEvent(self, e):
        # Fondo transparente: el acrílico y las esquinas reales los pone DWM/region.
        pass

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            wh = self.windowHandle()
            if wh is not None:
                try:
                    wh.startSystemMove()
                    return
                except Exception:
                    pass
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        super().mouseReleaseEvent(e)